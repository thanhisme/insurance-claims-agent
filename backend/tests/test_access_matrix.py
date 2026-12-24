"""Every route is tried with no sign-in, the wrong role, someone else's claim and the wrong customer; all must be refused.

The model is a fake that has nothing to say, so a refused call that still got through would show as a changed store.
"""
import pytest
from langchain_core.messages import AIMessage

from claims_agent.api.auth import CUSTOMER_HEADER
from claims_agent.claims.approval_queue import ApprovalRequest
from claims_agent.llm.scripted_model import ScriptedChatModel
from test_api import CLAIM, JUNIOR_OWNER, MANAGER, OTHER_JUNIOR, SENIOR, as_account, client  # noqa: F401  the in-memory app
from test_sign_in import bearer, signed, token  # noqa: F401  the app with sign-in turned on

UNKNOWN_CLAIM = "CL-9999"
CLAIM_OWNER_CUSTOMER, OTHER_CUSTOMER, UNKNOWN_CUSTOMER = "C01", "C02", "C99"  # C01 holds CL-1002
BODIES = {"text": {"text": "What is missing in this claim?"}, "reason": {"reason": "Not convincing"},
          "question": {"question": "How many claims are waiting?", "view": "claims"}}

# Routes that need no sign-in. The docs pages are not in the OpenAPI schema, so they are not listed.
PUBLIC_ROUTES = {("GET", "/health"), ("GET", "/accounts")}
# Routes of a claim: refused to a person who may not see the claim. (method, path, body)
CLAIM_ROUTES = [
    ("POST", "/claims/{claim_id}/run-agent", None),
    ("POST", "/claims/{claim_id}/run-agent/stream", None),
    ("POST", "/claims/{claim_id}/messages", BODIES["text"]),
    ("GET", "/claims/{claim_id}/last-run", None),
    ("GET", "/claims/{claim_id}/conversation", None),
    ("GET", "/claims/{claim_id}/events", None),
    ("GET", "/claims/{claim_id}/evidence", None),
    ("POST", "/claims/{claim_id}/reject-flagged", BODIES["reason"]),
    ("POST", "/claims/{claim_id}/retry-payment", None),
]
# Routes of the signed-in staff that name no claim in the path.
STAFF_ROUTES = [
    ("GET", "/me", None),
    ("GET", "/claims", None),
    ("GET", "/proposals", None),
    ("GET", "/dashboard", None),
    ("POST", "/copilot/ask", BODIES["question"]),
]
# Decisions on a proposal; the claim's proposal must exist for the person to be refused for the right reason.
DECISION_ROUTES = [
    ("POST", "/proposals/{claim_id}/approve", None),
    ("POST", "/proposals/{claim_id}/reject", BODIES["reason"]),
]
CUSTOMER_ROUTES = [("GET", "/my/claims", None)]
ALL_STAFF_ROUTES = CLAIM_ROUTES + STAFF_ROUTES + DECISION_ROUTES


def call(client, route, headers=None, claim_id=CLAIM):
    """Send one request of the table.

    Args:
        client: the test client.
        route: (method, path template, json body or None).
        headers: sign-in headers (dict or None).
        claim_id: put in the path where it has {claim_id} (str).
    Returns:
        the HTTP response.
    """
    method, path, body = route
    return client.request(method, path.format(claim_id=claim_id), json=body, headers=headers)


def snapshot(client):
    """What a refused call must not change: proposals, decisions, trail, payment and conversation of CLAIM.

    Args:
        client: the test client.
    Returns:
        tuple: comparable with another snapshot.
    """
    state = client.app.state.claims
    return (len(state.approval_queue.all_pending()), dict(state.approval_queue.latest_decisions()),
            list(state.audit_log.events_for(CLAIM)), state.payment_service.ledger.payment_for(CLAIM),
            client.get(f"/claims/{CLAIM}/conversation", headers=as_account(MANAGER)).json())


def silent_model(client):
    """Give the app a model that only says one thing, so no tool is ever called by accident.

    Args:
        client: the test client.
    """
    client.app.state.claims.model_factory = lambda: ScriptedChatModel(replies=[AIMessage(content="Nothing to do.")])


def propose(client, approver_role="junior", payout=16_000_000):
    """Put a waiting proposal on CLAIM.

    Args:
        client: the test client.
        approver_role: the lowest role that may decide it ("junior", "senior" or "manager").
        payout: proposed amount in VND (int).
    """
    client.app.state.claims.approval_queue.submit(
        ApprovalRequest(CLAIM, "NEEDS_ADJUSTER", payout, approver_role, "R12b", ("DK-1.1",), "Valid.", JUNIOR_OWNER, "2026-12-24T10:00:00"))


def test_every_route_of_the_app_is_in_the_table_so_a_new_one_cannot_skip_the_checks(client):  # noqa: F811
    in_app = {(method.upper(), path) for path, methods in client.app.openapi()["paths"].items() for method in methods}  # the schema lists each route once
    in_table = {(method, path) for method, path, _ in ALL_STAFF_ROUTES + CUSTOMER_ROUTES} | PUBLIC_ROUTES
    assert in_app == in_table


@pytest.mark.parametrize("route", ALL_STAFF_ROUTES + CUSTOMER_ROUTES, ids=lambda r: f"{r[0]} {r[1]}")
def test_no_sign_in_is_refused_and_changes_nothing(client, route):  # noqa: F811
    silent_model(client)
    propose(client)
    before = snapshot(client)
    assert call(client, route).status_code == 401
    assert call(client, route, headers=as_account("A99")).status_code == 401
    if route not in CUSTOMER_ROUTES:  # without sign-in a customer is named by a header, so only staff routes refuse it
        assert call(client, route, headers={CUSTOMER_HEADER: OTHER_CUSTOMER}).status_code == 401
    assert snapshot(client) == before


@pytest.mark.parametrize("route", CLAIM_ROUTES + DECISION_ROUTES, ids=lambda r: f"{r[0]} {r[1]}")
def test_another_adjusters_claim_is_refused_and_changes_nothing(client, route):  # noqa: F811
    silent_model(client)
    propose(client)
    before = snapshot(client)
    response = call(client, route, as_account(OTHER_JUNIOR))
    assert response.status_code == 403
    assert snapshot(client) == before


@pytest.mark.parametrize("route", CLAIM_ROUTES, ids=lambda r: f"{r[0]} {r[1]}")
def test_a_claim_that_does_not_exist_is_not_found(client, route):  # noqa: F811
    silent_model(client)
    assert call(client, route, as_account(MANAGER), claim_id=UNKNOWN_CLAIM).status_code == 404


def test_a_question_to_the_assistant_about_another_adjusters_claim_is_refused(client):  # noqa: F811
    silent_model(client)
    body = {**BODIES["question"], "claim_id": CLAIM}
    assert client.post("/copilot/ask", json=body, headers=as_account(OTHER_JUNIOR)).status_code == 403
    assert client.post("/copilot/ask", json={**body, "claim_id": UNKNOWN_CLAIM}, headers=as_account(MANAGER)).status_code == 404


def test_a_proposal_of_another_adjusters_claim_is_not_listed(client):  # noqa: F811
    propose(client)
    assert client.get("/proposals", headers=as_account(OTHER_JUNIOR)).json() == []
    assert client.get("/claims", headers=as_account(OTHER_JUNIOR)).json() != []
    assert CLAIM not in {claim["claim_id"] for claim in client.get("/claims", headers=as_account(OTHER_JUNIOR)).json()}


@pytest.mark.parametrize("who", [JUNIOR_OWNER, SENIOR])
def test_only_a_manager_may_reject_a_claim_under_fraud_check(client, who):  # noqa: F811
    client.app.state.claims.repository.set_fraud_flag(CLAIM)
    before = snapshot(client)
    refused = client.post(f"/claims/{CLAIM}/reject-flagged", json=BODIES["reason"], headers=as_account(who))
    assert refused.status_code == 403
    assert snapshot(client) == before


def test_a_junior_cannot_decide_a_proposal_that_needs_a_senior_and_nothing_changes(client):  # noqa: F811
    propose(client, approver_role="senior", payout=30_000_000)
    before = snapshot(client)
    for route in DECISION_ROUTES:
        refused = call(client, route, as_account(JUNIOR_OWNER))
        assert refused.status_code == 403 and refused.json()["code"] in {"role_too_low", "not_permitted"}
    assert snapshot(client) == before
    assert client.post(f"/proposals/{CLAIM}/approve", headers=as_account(MANAGER)).status_code == 200


def test_a_junior_cannot_raise_an_approval_above_their_limit(client):  # noqa: F811
    propose(client)
    before = snapshot(client)
    refused = client.post(f"/proposals/{CLAIM}/approve", json={"amount": 20_000_001}, headers=as_account(JUNIOR_OWNER))
    assert refused.status_code == 422 and refused.json()["code"] == "over_limit"
    assert snapshot(client) == before


def test_a_customer_sees_only_their_own_claims_and_names_no_one_else(client):  # noqa: F811
    own = client.get("/my/claims", headers={CUSTOMER_HEADER: CLAIM_OWNER_CUSTOMER}).json()
    other = client.get("/my/claims", headers={CUSTOMER_HEADER: OTHER_CUSTOMER}).json()
    own_ids, other_ids = {c["claim_id"] for c in own["claims"]}, {c["claim_id"] for c in other["claims"]}
    assert CLAIM in own_ids and own_ids and other_ids and not own_ids & other_ids
    assert own["full_name"] != other["full_name"]


def test_an_unknown_customer_and_a_staff_account_see_no_customer_claims(client):  # noqa: F811
    assert client.get("/my/claims", headers={CUSTOMER_HEADER: UNKNOWN_CUSTOMER}).status_code == 403
    assert client.get("/my/claims", headers=as_account(MANAGER)).status_code == 401


@pytest.mark.parametrize("route", ALL_STAFF_ROUTES, ids=lambda r: f"{r[0]} {r[1]}")
def test_a_customer_cannot_use_any_staff_route(client, route):  # noqa: F811
    silent_model(client)
    propose(client)
    before = snapshot(client)
    assert call(client, route, {CUSTOMER_HEADER: CLAIM_OWNER_CUSTOMER}).status_code == 401
    assert snapshot(client) == before


# With sign-in turned on, the account comes from the token and no header can replace it.

@pytest.mark.parametrize("route", ALL_STAFF_ROUTES + CUSTOMER_ROUTES, ids=lambda r: f"{r[0]} {r[1]}")
def test_with_sign_in_a_missing_or_invalid_token_is_refused_whatever_the_headers_say(signed, route):  # noqa: F811
    silent_model(signed)
    propose(signed)
    before = snapshot(signed)
    named = {**as_account(MANAGER), CUSTOMER_HEADER: OTHER_CUSTOMER}
    assert call(signed, route, named).status_code == 401
    assert call(signed, route, {**named, **bearer("not-a-token")}).status_code == 401
    assert snapshot(signed) == before


@pytest.mark.parametrize("route", ALL_STAFF_ROUTES, ids=lambda r: f"{r[0]} {r[1]}")
def test_with_sign_in_a_customers_token_opens_no_staff_route(signed, route):  # noqa: F811
    silent_model(signed)
    propose(signed)
    before = snapshot(signed)
    customer = bearer(token(None, app_metadata={"customer_id": CLAIM_OWNER_CUSTOMER}))
    assert call(signed, route, {**customer, **as_account(MANAGER)}).status_code == 403
    assert snapshot(signed) == before


def test_with_sign_in_a_staff_token_opens_no_customer_route(signed):  # noqa: F811
    assert signed.get("/my/claims", headers=bearer(token("A03"))).status_code == 403


def test_with_sign_in_a_customer_cannot_name_another_customer(signed):  # noqa: F811
    mine = bearer(token(None, app_metadata={"customer_id": OTHER_CUSTOMER}))
    body = signed.get("/my/claims", headers={**mine, CUSTOMER_HEADER: CLAIM_OWNER_CUSTOMER}).json()
    assert CLAIM not in {claim["claim_id"] for claim in body["claims"]} and body["claims"]


def test_with_sign_in_an_adjuster_token_keeps_the_limits_of_the_account_not_of_the_headers(signed):  # noqa: F811
    propose(signed)
    before = snapshot(signed)
    other = bearer(token(OTHER_JUNIOR))
    assert signed.post(f"/proposals/{CLAIM}/approve", headers={**other, **as_account(MANAGER)}).status_code == 403
    assert signed.get(f"/claims/{CLAIM}/events", headers={**other, **as_account(MANAGER)}).status_code == 403
    assert snapshot(signed) == before
