"""Paying again a claim a person approved when the payment did not go out."""
from test_api import CLAIM, JUNIOR_OWNER, MANAGER, OTHER_JUNIOR, agent_replies, as_account  # noqa: F401
from test_api import client  # noqa: F401  the in-memory app

RETRY = f"/claims/{CLAIM}/retry-payment"
APPROVED_AMOUNT = 16_000_000


def approved_but_not_paid(client):  # noqa: F811
    """Put the claim where a lost connection leaves it: approved by a person, no payment made.

    Args:
        client: the test client (TestClient).
    """
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    client.app.state.claims.review_service.approve(CLAIM, client.app.state.claims.accounts[JUNIOR_OWNER].identity)


def test_an_approved_claim_whose_payment_did_not_go_out_can_be_paid_by_retrying(client):  # noqa: F811
    approved_but_not_paid(client)
    answer = client.post(RETRY, headers=as_account(JUNIOR_OWNER))
    assert answer.status_code == 200 and answer.json()["payment"] == {"status": "paid", "amount": APPROVED_AMOUNT, "message": ""}
    assert [p.amount for p in client.app.state.claims.payment_service.ledger.all_payments()] == [APPROVED_AMOUNT]


def test_retrying_twice_pays_once_and_the_second_try_is_a_conflict(client):  # noqa: F811
    approved_but_not_paid(client)
    client.post(RETRY, headers=as_account(JUNIOR_OWNER))
    again = client.post(RETRY, headers=as_account(MANAGER))
    assert again.status_code == 409 and again.json()["code"] == "nothing_to_pay"
    assert len(client.app.state.claims.payment_service.ledger.all_payments()) == 1


def test_a_claim_that_waits_for_a_decision_or_was_never_run_has_nothing_to_pay(client):  # noqa: F811
    assert client.post(RETRY, headers=as_account(JUNIOR_OWNER)).status_code == 409
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    assert client.post(RETRY, headers=as_account(JUNIOR_OWNER)).json()["code"] == "nothing_to_pay"
    assert client.app.state.claims.payment_service.ledger.all_payments() == []


def test_a_rejected_claim_is_never_paid_by_retrying(client):  # noqa: F811
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    client.post(f"/proposals/{CLAIM}/reject", json={"reason": "Not covered."}, headers=as_account(JUNIOR_OWNER))
    assert client.post(RETRY, headers=as_account(JUNIOR_OWNER)).status_code == 409
    assert client.app.state.claims.payment_service.ledger.all_payments() == []


def test_a_claim_under_fraud_check_is_not_paid_by_retrying(client):  # noqa: F811
    approved_but_not_paid(client)
    client.app.state.claims.repository.set_fraud_flag(CLAIM)
    assert client.post(RETRY, headers=as_account(MANAGER)).status_code == 409
    assert client.app.state.claims.payment_service.ledger.all_payments() == []


def test_someone_who_may_not_see_the_claim_cannot_retry_its_payment(client):  # noqa: F811
    approved_but_not_paid(client)
    assert client.post(RETRY, headers=as_account(OTHER_JUNIOR)).status_code == 403
    assert client.post(RETRY).status_code == 401
    assert client.app.state.claims.payment_service.ledger.all_payments() == []
