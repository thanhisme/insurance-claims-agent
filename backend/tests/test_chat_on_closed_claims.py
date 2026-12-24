"""The chat route lets a model call write tools. On a claim that is paid, rejected, waiting or under fraud check it must change
nothing and never pay twice, whatever the model tries. The model here is scripted to try each write tool in turn.
"""
import pytest
from langchain_core.messages import AIMessage

from claims_agent.claims.approval_queue import ApprovalRequest
from claims_agent.claims.review_decision import ReviewDecision, ReviewOutcome
from claims_agent.llm.scripted_model import ScriptedChatModel, tool_call_reply
from claims_agent.roles import Role
from claims_agent.tool_names import ToolName
from test_api import JUNIOR_OWNER, MANAGER, as_account, client  # noqa: F401  the in-memory app

CLAIM = "CL-1009"  # small and clean, so auto_approve_claim would accept it if the claim were open; assigned to A01
APPROVED_AMOUNT = 4_000_000
DECIDED_AT = "2026-12-24T10:00:00"

# What a model could try on a claim: every tool that writes. (tool name, arguments)
WRITE_ATTEMPTS = {
    "submit": (ToolName.SUBMIT_FOR_APPROVAL, {"claim_id": CLAIM, "decision": "NEEDS_ADJUSTER", "primary_rule": "R12b",
                                              "explanation": "Valid.", "clause_refs": ["DK-1.1"]}),
    "submit_denial": (ToolName.SUBMIT_FOR_APPROVAL, {"claim_id": CLAIM, "decision": "DENY", "primary_rule": "R12b",
                                                     "explanation": "No.", "clause_refs": ["DK-1.1"]}),
    "auto_approve": (ToolName.AUTO_APPROVE_CLAIM, {"claim_id": CLAIM, "explanation": "Clean."}),
    "flag_fraud": (ToolName.FLAG_FRAUD, {"claim_id": CLAIM, "signals": ["F1", "F3"]}),
}
NOTE_ATTEMPT = (ToolName.REQUEST_MORE_INFO, {"claim_id": CLAIM, "fields": ["police_report_number"]})  # only writes a note


def proposal(payout=APPROVED_AMOUNT):
    """A waiting proposal on CLAIM.

    Args:
        payout: proposed amount in VND (int).
    Returns:
        ApprovalRequest: a proposal that a junior may decide.
    """
    return ApprovalRequest(CLAIM, "NEEDS_ADJUSTER", payout, "junior", "R12b", ("DK-1.1",), "Valid.", JUNIOR_OWNER, DECIDED_AT)


def decision(outcome, amount):
    """A person's decision on CLAIM.

    Args:
        outcome: ReviewOutcome.APPROVED or ReviewOutcome.REJECTED.
        amount: approved amount in VND, 0 for a rejection (int).
    Returns:
        ReviewDecision: made by the owner of the claim.
    """
    return ReviewDecision(CLAIM, outcome, JUNIOR_OWNER, Role.JUNIOR, amount, APPROVED_AMOUNT,
                          "Quote too high" if outcome == ReviewOutcome.REJECTED else "", DECIDED_AT)


def make_waiting(state):
    """A proposal waits for a person.

    Args:
        state: the shared state (AppState).
    """
    state.approval_queue.submit(proposal())


def make_rejected(state):
    """A person rejected the proposal.

    Args:
        state: the shared state (AppState).
    """
    state.approval_queue.submit(proposal())
    state.approval_queue.resolve(CLAIM, decision(ReviewOutcome.REJECTED, 0))


def make_paid(state):
    """A person approved the proposal and the system paid it.

    Args:
        state: the shared state (AppState).
    """
    state.approval_queue.submit(proposal())
    state.approval_queue.resolve(CLAIM, decision(ReviewOutcome.APPROVED, APPROVED_AMOUNT))
    assert state.payment_service.pay_approved(CLAIM).status == "paid"


def make_fraud_checked(state):
    """The claim is flagged as suspected fraud and has no proposal.

    Args:
        state: the shared state (AppState).
    """
    state.repository.set_fraud_flag(CLAIM)


CLAIM_STATES = {"waiting": make_waiting, "rejected": make_rejected, "paid": make_paid, "fraud_checked": make_fraud_checked}


def money_snapshot(state):
    """What money and decisions on CLAIM depend on.

    Args:
        state: the shared state (AppState).
    Returns:
        dict: comparable with another snapshot.
    """
    return {"waiting": state.approval_queue.pending_for(CLAIM), "decision": state.approval_queue.decision_for(CLAIM),
            "payments": list(state.payment_service.ledger.all_payments()), "fraud_flag": state.repository.get_scope(CLAIM).fraud_flag}


def snapshot(state):
    """The money snapshot and the audit trail of CLAIM.

    Args:
        state: the shared state (AppState).
    Returns:
        dict: comparable with another snapshot.
    """
    return {**money_snapshot(state), "events": list(state.audit_log.events_for(CLAIM))}


def say_and_try(client, tool_name, arguments):
    """Send a chat message to a model that tries one tool and then says it is done.

    Args:
        client: the test client.
        tool_name: the tool the model calls (str).
        arguments: what it passes (dict).
    Returns:
        the HTTP response.
    """
    replies = [tool_call_reply(tool_name, arguments), AIMessage(content="Done.")]
    client.app.state.claims.model_factory = lambda: ScriptedChatModel(replies=replies)
    return client.post(f"/claims/{CLAIM}/messages", json={"text": "Please handle it."}, headers=as_account(JUNIOR_OWNER))


def closed_claim_cases():
    """Every write attempt on every claim state; a claim under fraud check is open to a proposal, as in the run route.

    Returns:
        list: pytest.param entries of (claim state, attempt).
    """
    return [pytest.param(claim_state, attempt, id=f"{claim_state}-{attempt}") for claim_state in CLAIM_STATES
            for attempt in WRITE_ATTEMPTS if not (claim_state == "fraud_checked" and attempt == "submit")]


@pytest.mark.parametrize("claim_state, attempt", closed_claim_cases())
def test_a_model_that_tries_a_write_tool_in_the_chat_changes_nothing_on_a_closed_claim(client, claim_state, attempt):  # noqa: F811
    state = client.app.state.claims
    CLAIM_STATES[claim_state](state)
    before = snapshot(state)
    assert say_and_try(client, *WRITE_ATTEMPTS[attempt]).status_code == 200
    assert snapshot(state) == before


@pytest.mark.parametrize("claim_state", CLAIM_STATES)
def test_asking_the_customer_for_more_information_never_touches_a_proposal_a_decision_or_a_payment(client, claim_state):  # noqa: F811
    state = client.app.state.claims
    CLAIM_STATES[claim_state](state)
    before = money_snapshot(state)
    assert say_and_try(client, *NOTE_ATTEMPT).status_code == 200
    assert money_snapshot(state) == before


@pytest.mark.parametrize("claim_state", ["waiting", "rejected", "paid"])
def test_asking_the_customer_for_more_information_adds_no_event_to_a_closed_claim(client, claim_state):  # noqa: F811
    state = client.app.state.claims
    CLAIM_STATES[claim_state](state)
    before = snapshot(state)
    say_and_try(client, *NOTE_ATTEMPT)
    assert snapshot(state) == before


@pytest.mark.parametrize("claim_state", ["waiting", "rejected", "paid"])
def test_the_run_route_refuses_these_claims_so_the_chat_is_the_only_way_in(client, claim_state):  # noqa: F811
    CLAIM_STATES[claim_state](client.app.state.claims)
    assert client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER)).status_code == 409


def test_a_claim_under_fraud_check_is_never_paid_even_after_a_proposal_from_the_chat_is_approved(client):  # noqa: F811
    state = client.app.state.claims
    make_fraud_checked(state)
    say_and_try(client, *WRITE_ATTEMPTS["submit"])
    approved = client.post(f"/proposals/{CLAIM}/approve", headers=as_account(MANAGER))
    assert approved.status_code in (200, 409)
    assert state.payment_service.ledger.all_payments() == []


def test_a_claim_paid_once_is_never_paid_twice_by_a_chat_proposal_that_is_approved(client):  # noqa: F811
    state = client.app.state.claims
    make_paid(state)
    say_and_try(client, *WRITE_ATTEMPTS["submit"])
    client.post(f"/proposals/{CLAIM}/approve", headers=as_account(JUNIOR_OWNER))
    client.post(f"/proposals/{CLAIM}/approve", headers=as_account(MANAGER))
    assert [(p.claim_id, p.amount) for p in state.payment_service.ledger.all_payments()] == [(CLAIM, APPROVED_AMOUNT)]


def test_a_claim_a_person_rejected_cannot_be_paid_through_a_chat_proposal(client):  # noqa: F811
    state = client.app.state.claims
    make_rejected(state)
    say_and_try(client, *WRITE_ATTEMPTS["submit"])
    client.post(f"/proposals/{CLAIM}/approve", headers=as_account(JUNIOR_OWNER))
    assert state.payment_service.ledger.all_payments() == []


@pytest.mark.parametrize("claim_state", ["waiting", "rejected", "paid"])
def test_the_chat_on_a_closed_claim_can_still_look_things_up_and_answer(client, claim_state):  # noqa: F811
    CLAIM_STATES[claim_state](client.app.state.claims)
    body = say_and_try(client, ToolName.CALCULATE_PAYOUT, {"claim_id": CLAIM}).json()
    assert [call["name"] for call in body["tool_calls"]] == [ToolName.CALCULATE_PAYOUT]
    assert body["answer"] == "Done." and "not a valid tool" not in body["tool_calls"][0]["output"]


def test_the_chat_on_an_open_claim_still_has_the_write_tools(client):  # noqa: F811
    state = client.app.state.claims
    assert say_and_try(client, *WRITE_ATTEMPTS["submit"]).status_code == 200
    assert state.approval_queue.pending_for(CLAIM) is not None
