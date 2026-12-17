"""A customer sees their own claims and nothing else, and cannot reach anything staff use."""
import csv

from claims_agent.api.auth import ACCOUNT_HEADER, CUSTOMER_HEADER
from test_api import DATA_DIR, as_account, client  # noqa: F401  the in-memory app
from test_sign_in import bearer, signed, token  # noqa: F401  the app with sign-in on

OPEN_TO_ANYONE = {"/health", "/accounts"}  # /accounts answers 404 once sign-in is on
CUSTOMER_ROUTE = "/my/claims"


def rows(table):
    """The rows of one sample table.

    Args:
        table: file name without ".csv" (str).
    Returns:
        list[dict[str, str]]: the rows.
    """
    with open(DATA_DIR / f"{table}.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def customer_of(claim_id):
    """The customer behind a claim.

    Args:
        claim_id: for example "CL-1002" (str).
    Returns:
        str: the customer id.
    """
    policy_id = next(c["policy_id"] for c in rows("claims") if c["claim_id"] == claim_id)
    return next(p["customer_id"] for p in rows("policies") if p["policy_id"] == policy_id)


def mine(client, customer_id):
    """The claims the API shows one customer, by claim id.

    Args:
        client: the test client, without sign-in.
        customer_id: for example "C01" (str).
    Returns:
        dict[str, dict]: claim answers by id.
    """
    answer = client.get(CUSTOMER_ROUTE, headers={CUSTOMER_HEADER: customer_id})
    assert answer.status_code == 200, answer.text
    return {claim["claim_id"]: claim for claim in answer.json()["claims"]}


def test_every_customer_gets_exactly_their_own_claims(client):
    policies = {p["policy_id"]: p["customer_id"] for p in rows("policies")}
    for customer in rows("customers"):
        expected = {c["claim_id"] for c in rows("claims") if policies[c["policy_id"]] == customer["customer_id"]}
        assert set(mine(client, customer["customer_id"])) == expected


def test_only_harmless_fields_are_sent(client):
    claim = next(iter(mine(client, "C01").values()))
    assert set(claim) == {"claim_id", "incident_date", "reported_date", "incident_type", "status", "paid_amount"}


def test_each_table_status_is_told_plainly(client):
    shown = {"paid": "paid", "rejected": "rejected", "withdrawn": "withdrawn", "fraud_review": "in_review", "submitted": "in_review"}
    amounts = {p["claim_id"]: int(p["amount"]) for p in rows("claim_payments")}
    for claim in rows("claims"):
        answer = mine(client, customer_of(claim["claim_id"]))[claim["claim_id"]]
        assert answer["status"] == shown[claim["status"]], claim["claim_id"]
        assert answer["paid_amount"] == (amounts[claim["claim_id"]] if claim["status"] == "paid" else None)


def test_a_waiting_proposal_stays_in_review_until_a_person_approves(client):
    customer = customer_of("CL-1002")
    client.post("/claims/CL-1002/run-agent", headers=as_account("A01"))
    assert mine(client, customer)["CL-1002"]["status"] == "in_review"
    assert mine(client, customer)["CL-1002"]["paid_amount"] is None
    approved = client.post("/proposals/CL-1002/approve", headers=as_account("A01"), json={}).json()
    after = mine(client, customer)["CL-1002"]
    assert after["status"] == "paid" and after["paid_amount"] == approved["approved_amount"]


def test_a_rejection_is_told_only_after_a_person_decides(client):
    customer = customer_of("CL-1002")
    client.post("/claims/CL-1002/run-agent", headers=as_account("A01"))
    client.post("/proposals/CL-1002/reject", headers=as_account("A01"), json={"reason": "not covered"})
    assert mine(client, customer)["CL-1002"]["status"] == "rejected"


def test_a_missing_or_unknown_customer_gets_nothing(client):
    assert client.get(CUSTOMER_ROUTE).status_code == 401
    assert client.get(CUSTOMER_ROUTE, headers={CUSTOMER_HEADER: "C999"}).status_code == 403
    assert client.get(CUSTOMER_ROUTE, headers={ACCOUNT_HEADER: "A01"}).status_code == 401


def test_a_customer_token_shows_that_customer_whatever_the_request_names(signed):
    headers = {**bearer(token(account_id=None, app_metadata={"customer_id": "C02"})), CUSTOMER_HEADER: "C01"}
    answer = signed.get(CUSTOMER_ROUTE, headers=headers)
    assert answer.json()["full_name"] == next(c["full_name"] for c in rows("customers") if c["customer_id"] == "C02")


def test_staff_and_unlinked_sign_ins_are_not_customers(signed):
    for who in ("A01", None):
        assert signed.get(CUSTOMER_ROUTE, headers=bearer(token(account_id=who))).status_code == 403
    assert signed.get(CUSTOMER_ROUTE, headers={CUSTOMER_HEADER: "C01"}).status_code == 401


def test_a_customer_token_opens_no_staff_route(signed):
    headers = bearer(token(account_id=None, app_metadata={"customer_id": "C01"}))
    checked = 0
    for path, methods in signed.app.openapi()["paths"].items():
        if path in OPEN_TO_ANYONE or path == CUSTOMER_ROUTE:
            continue
        for method in methods:
            answer = signed.request(method.upper(), path.replace("{claim_id}", "CL-1002"), headers=headers)
            assert answer.status_code == 403, (method, path, answer.status_code)
            checked += 1
    assert checked >= 13
