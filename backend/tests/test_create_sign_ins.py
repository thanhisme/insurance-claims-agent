"""Creating sign-ins, against a pretend Supabase."""
import csv
import json

import httpx
import pytest

from claims_agent.accounts import Account, load_accounts
from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.create_sign_ins import (DATA_DIR, SetupError, admin_client, create_sign_ins, customer_sign_ins,
                                           parse_email_names, staff_sign_ins)

PROJECT, KEY = "https://project.supabase.co", "sb_secret_test"
ACCOUNTS = [Account("A01", "First Person", "junior"), Account("A03", "Second Person", "manager")]
PASSWORD = "long-enough-password"


def pretend_supabase(existing=(), refuse=None):
    """A transport that answers like the admin API.

    Args:
        existing: emails already registered (iterable of str).
        refuse: status to answer every create with (int).
    Returns:
        tuple: the transport and the list of requests it received.
    """
    received = []

    def answer(request):
        received.append(request)
        if request.method == "GET":
            users = [{"id": f"id-{email}", "email": email} for email in existing]
            return httpx.Response(200, json={"users": users if request.url.params["page"] == "1" else []})
        if request.method == "POST":
            if refuse:
                return httpx.Response(refuse, json={"msg": "no"})
            if json.loads(request.content)["email"] in existing:
                return httpx.Response(422, json={"error_code": "email_exists"})
        return httpx.Response(200, json={})

    return httpx.MockTransport(answer), received


def run(transport, passwords):
    """Create the two sign-ins, typing the given passwords.

    Args:
        transport: the pretend Supabase.
        passwords: what is typed, in order (list[str]).
    Returns:
        list[str]: the progress lines.
    """
    lines, typed = [], iter(passwords)
    with admin_client(PROJECT, KEY, transport) as client:
        create_sign_ins(client, staff_sign_ins(ACCOUNTS), lambda prompt: next(typed), say=lines.append)
    return lines


def test_each_sign_in_is_linked_to_its_account():
    transport, received = pretend_supabase()
    assert run(transport, [PASSWORD, PASSWORD])[-1] == "a03@claims.example.com: created"
    body = json.loads(received[0].content)
    assert str(received[0].url) == f"{PROJECT}/auth/v1/admin/users"
    assert body["app_metadata"] == {"account_id": "A01"} and body["email_confirm"] is True
    assert received[0].headers["apikey"] == KEY and "authorization" not in received[0].headers


def test_an_existing_sign_in_is_updated():
    transport, received = pretend_supabase(existing=["a01@claims.example.com"])
    assert run(transport, [PASSWORD, ""]) == ["a01@claims.example.com: updated", "a03@claims.example.com: skipped"]
    assert received[-1].method == "PUT" and received[-1].url.path.endswith("/admin/users/id-a01@claims.example.com")


def test_a_short_password_is_asked_again():
    transport, received = pretend_supabase()
    run(transport, ["short", PASSWORD, ""])
    assert [json.loads(r.content)["password"] for r in received] == [PASSWORD]


def test_a_refusal_stops_without_showing_the_key():
    transport, _ = pretend_supabase(refuse=401)
    with pytest.raises(SetupError) as error:
        run(transport, [PASSWORD])
    assert str(error.value) == "Supabase answered 401 no"


@pytest.mark.parametrize("url, key", [("http://project.supabase.co", KEY), (PROJECT, "sb_publishable_x"), (PROJECT, "")])
def test_wrong_settings_are_refused(url, key):
    with pytest.raises(ValueError):
        admin_client(url, key)


def test_a_customer_sign_in_is_linked_to_the_customer_only():
    transport, received = pretend_supabase()
    people = customer_sign_ins(CsvClaimRepository(DATA_DIR), ["c01"])
    with admin_client(PROJECT, KEY, transport) as client:
        create_sign_ins(client, people, lambda prompt: PASSWORD, say=lambda line: None)
    body = json.loads(received[0].content)
    assert body["email"] == "c01@claims.example.com" and body["app_metadata"] == {"customer_id": "C01"}


def test_an_unknown_customer_is_refused_before_any_password():
    with pytest.raises(ValueError, match="C999"):
        customer_sign_ins(CsvClaimRepository(DATA_DIR), ["C01", "C999"])


def test_a_sign_in_can_use_a_name_instead_of_the_id_in_its_email():
    transport, received = pretend_supabase()
    lines, typed = [], iter(["", PASSWORD])
    with admin_client(PROJECT, KEY, transport) as client:
        create_sign_ins(client, staff_sign_ins(ACCOUNTS), lambda prompt: next(typed), say=lines.append, email_names=parse_email_names(["a03=demo"]))
    body = json.loads(received[0].content)
    assert lines == ["a01@claims.example.com: skipped", "demo@claims.example.com: created"]
    assert body["email"] == "demo@claims.example.com" and body["app_metadata"] == {"account_id": "A03"}


def test_an_email_name_for_someone_not_being_created_is_refused_before_any_password():
    transport, received = pretend_supabase()
    asked = []
    with admin_client(PROJECT, KEY, transport) as client:
        with pytest.raises(ValueError, match="A09"):
            create_sign_ins(client, staff_sign_ins(ACCOUNTS), asked.append, email_names={"A09": "demo"})
    assert asked == [] and received == []


@pytest.mark.parametrize("pair", ["A06", "A06=", "=demo", "A06=Demo Guest", "A06=demo@x"])
def test_a_badly_written_email_name_is_refused(pair):
    with pytest.raises(ValueError, match="--email-name"):
        parse_email_names([pair])


def test_the_demo_account_is_a_manager_like_a03_and_has_no_claims_of_its_own():
    accounts = load_accounts(DATA_DIR)
    assert accounts["A06"].role == accounts["A03"].role == "manager" and accounts["A06"].full_name == "Demo Manager"
    with open(DATA_DIR / "adjusters.csv", encoding="utf-8", newline="") as f:
        limits = {row["adjuster_id"]: row["approval_limit"] for row in csv.DictReader(f)}
    assert limits["A06"] == limits["A03"]
    with open(DATA_DIR / "claims.csv", encoding="utf-8", newline="") as f:
        assert all(row["assigned_adjuster_id"] != "A06" for row in csv.DictReader(f))
