"""Creating sign-ins, against a pretend Supabase."""
import csv
import json
import sys

import httpx
import pytest

from claims_agent.accounts import Account, load_accounts
from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent import create_sign_ins as sign_in_script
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


def exists_then(listing, update_status=200):
    """A pretend Supabase where the email is taken, so the sign-in is looked up and updated.

    Args:
        listing: takes the page number and returns the response to a user list request (callable).
        update_status: the answer to the update (int).
    Returns:
        httpx.MockTransport: the pretend server.
    """
    def answer(request):
        if request.method == "POST":
            return httpx.Response(422, json={"error_code": "email_exists"})
        if request.method == "GET":
            return listing(int(request.url.params["page"]))
        return httpx.Response(update_status, json={"msg": "update refused"})
    return httpx.MockTransport(answer)


def save_a01(transport):
    """Try to save the sign-in of the first test account.

    Args:
        transport: the pretend Supabase.
    Returns:
        str: what save_sign_in says.
    """
    with admin_client(PROJECT, KEY, transport) as client:
        return sign_in_script.save_sign_in(client, "a01@claims.example.com", PASSWORD, staff_sign_ins(ACCOUNTS)[0])


def test_a_user_on_a_later_page_of_the_list_is_found_and_updated():
    pages = {1: [{"id": "id-x", "email": "x@claims.example.com"}], 2: [{"id": "id-a01", "email": "A01@claims.example.com"}], 3: []}
    assert save_a01(exists_then(lambda page: httpx.Response(200, json={"users": pages[page]}))) == "updated"


def test_an_email_that_is_taken_but_not_in_the_list_is_refused():
    with pytest.raises(SetupError, match="422"):
        save_a01(exists_then(lambda page: httpx.Response(200, json={"users": []})))


def test_a_refused_list_or_a_refused_update_is_reported():
    with pytest.raises(SetupError, match="403"):
        save_a01(exists_then(lambda page: httpx.Response(403, json={"msg": "no"})))
    with pytest.raises(SetupError, match="update refused"):
        save_a01(exists_then(lambda page: httpx.Response(200, json={"users": [{"id": "id-a01", "email": "a01@claims.example.com"}]}), update_status=500))


def test_an_answer_that_is_not_json_is_still_described_by_its_status():
    assert sign_in_script._refusal(httpx.Response(502, text="Bad gateway")) == "Supabase answered 502"


def run_main(monkeypatch, arguments, transport, typed):
    """Run the command line of the script against a pretend Supabase.

    Args:
        monkeypatch: pytest's patch helper.
        arguments: what follows the command name (list[str]).
        transport: the pretend Supabase.
        typed: the passwords typed, in order (list[str]).
    """
    monkeypatch.setattr(sys, "argv", ["create_sign_ins", *arguments])
    monkeypatch.setenv("SUPABASE_URL", PROJECT)
    monkeypatch.setenv("SUPABASE_SECRET_KEY", KEY)
    answers = iter(typed)
    monkeypatch.setattr(sign_in_script.getpass, "getpass", lambda prompt: next(answers))
    monkeypatch.setattr(sign_in_script, "admin_client", lambda url, key: admin_client(url, key, transport))
    sign_in_script.main()


def test_the_command_creates_the_demo_sign_in_with_its_own_email_and_skips_the_rest(monkeypatch, capsys):
    transport, received = pretend_supabase()
    staff_count = len(sign_in_script.load_accounts(DATA_DIR))
    run_main(monkeypatch, ["--email-name", "A06=demo"], transport, [""] * (staff_count - 1) + [PASSWORD])
    assert [json.loads(request.content)["email"] for request in received] == ["demo@claims.example.com"]
    assert json.loads(received[0].content)["app_metadata"] == {"account_id": "A06"}
    assert capsys.readouterr().out.strip().splitlines()[-1] == "demo@claims.example.com: created"


def test_the_command_creates_customer_sign_ins_when_asked(monkeypatch):
    transport, received = pretend_supabase()
    run_main(monkeypatch, ["--customers", "c01", "--email-domain", "example.org"], transport, [PASSWORD])
    body = json.loads(received[0].content)
    assert body["email"] == "c01@example.org" and body["app_metadata"] == {"customer_id": "C01"}


@pytest.mark.parametrize("arguments, message", [(["--customers", "C99"], "C99"), (["--email-name", "bad"], "--email-name"),
                                                 (["--email-name", "A09=demo"], "A09")])
def test_the_command_stops_with_a_clear_message_on_a_wrong_argument(monkeypatch, arguments, message):
    transport, received = pretend_supabase()
    with pytest.raises(SystemExit, match=message):
        run_main(monkeypatch, arguments, transport, [PASSWORD] * 10)
    assert received == []


def test_the_command_stops_when_supabase_refuses_and_never_shows_the_key(monkeypatch):
    transport, _ = pretend_supabase(refuse=500)
    with pytest.raises(SystemExit) as stopped:
        run_main(monkeypatch, ["--customers", "C01"], transport, [PASSWORD])
    assert "500" in str(stopped.value) and KEY not in str(stopped.value) and PASSWORD not in str(stopped.value)
