"""The HTTP API, driven through FastAPI's test client with a scripted fake model."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from claims_agent.accounts import load_accounts
from claims_agent.agent.run_limits import RunLimits
from claims_agent.api.app import create_app
from claims_agent.api.auth import ACCOUNT_HEADER
from claims_agent.api.state import AppState
from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.policy_clauses import PolicyClauses
from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.claims.in_memory_payment_ledger import InMemoryPaymentLedger
from claims_agent.claims.payment_service import PaymentService
from claims_agent.claims.review_service import ReviewService
from claims_agent.llm.scripted_model import ScriptedChatModel, tool_call_reply
from claims_agent.tool_names import ToolName

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "csv"
CLAIM = "CL-1002"  # assigned to A01, payout 16,000,000
JUNIOR_OWNER, OTHER_JUNIOR, SENIOR, MANAGER = "A01", "A04", "A02", "A03"


def agent_replies():
    """The replies of a model that computes the payout, submits a proposal and answers.

    Returns:
        list[AIMessage]: prepared model replies for one run on CL-1002.
    """
    return [
        tool_call_reply(ToolName.CALCULATE_PAYOUT, {"claim_id": CLAIM}),
        tool_call_reply(ToolName.SUBMIT_FOR_APPROVAL, {"claim_id": CLAIM, "decision": "NEEDS_ADJUSTER", "primary_rule": "R12b",
                                                       "explanation": "Valid.", "clause_refs": ["DK-1.1"]}),
        AIMessage(content="The proposal was sent."),
    ]


@pytest.fixture
def client():
    """A test client over a fresh in-memory app.

    Returns:
        TestClient: calls need the X-Account-Id header.
    """
    repository, log, queue = CsvClaimRepository(DATA_DIR), InMemoryAuditLog(), InMemoryApprovalQueue()
    state = AppState(repository=repository, audit_log=log, approval_queue=queue,
                     review_service=ReviewService(queue, log, repository),
                     payment_service=PaymentService(repository, queue, InMemoryPaymentLedger(), log),
                     accounts=load_accounts(DATA_DIR), policy=PolicyClauses(DATA_DIR),
                     model_factory=lambda: ScriptedChatModel(replies=agent_replies()), trace_callbacks=lambda: [],
                     checkpointer=InMemorySaver())
    return TestClient(create_app(state))


def as_account(account_id):
    """Header that signs a request in as an account.

    Args:
        account_id: for example "A01" (str).
    Returns:
        dict[str, str]: the header.
    """
    return {ACCOUNT_HEADER: account_id}


def test_health_and_account_list_need_no_sign_in(client):
    assert client.get("/health").json() == {"status": "ok"}
    accounts = {a["user_id"]: a["role"] for a in client.get("/accounts").json()}
    assert accounts[JUNIOR_OWNER] == "junior" and accounts[MANAGER] == "manager"


def test_everything_else_needs_a_known_account(client):
    assert client.get("/claims").status_code == 401
    assert client.get("/claims", headers=as_account("A99")).status_code == 401


def test_each_person_sees_only_the_claims_they_may(client):
    owner = {c["claim_id"] for c in client.get("/claims", headers=as_account(JUNIOR_OWNER)).json()}
    other = {c["claim_id"] for c in client.get("/claims", headers=as_account(OTHER_JUNIOR)).json()}
    manager = {c["claim_id"] for c in client.get("/claims", headers=as_account(MANAGER)).json()}
    assert CLAIM in owner and CLAIM not in other and CLAIM in manager and "CL-1001" in other and other < manager


def test_running_the_agent_on_a_claim_of_someone_else_is_forbidden(client):
    assert client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(OTHER_JUNIOR)).status_code == 403
    assert client.post("/claims/CL-9999/run-agent", headers=as_account(MANAGER)).status_code == 404


def test_running_the_agent_creates_a_proposal(client):
    body = client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER)).json()
    assert [c["name"] for c in body["tool_calls"]] == [ToolName.CALCULATE_PAYOUT, ToolName.SUBMIT_FOR_APPROVAL]
    assert body["proposal"]["payout"] == 16_000_000 and body["proposal"]["approver_role"] == "junior"
    assert body["answer"] == "The proposal was sent."


def test_reviewers_see_only_proposals_they_may_decide(client):
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    assert [p["claim_id"] for p in client.get("/proposals", headers=as_account(JUNIOR_OWNER)).json()] == [CLAIM]
    assert client.get("/proposals", headers=as_account(OTHER_JUNIOR)).json() == []
    assert [p["claim_id"] for p in client.get("/proposals", headers=as_account(MANAGER)).json()] == [CLAIM]


def test_approve_records_the_decision_and_a_second_press_is_a_conflict(client):
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    first = client.post(f"/proposals/{CLAIM}/approve", headers=as_account(JUNIOR_OWNER))
    assert first.status_code == 200 and first.json()["approved_amount"] == 16_000_000 and first.json()["modified"] is False
    assert first.json()["payment"] == {"status": "paid", "amount": 16_000_000, "message": ""}
    second = client.post(f"/proposals/{CLAIM}/approve", headers=as_account(JUNIOR_OWNER))
    assert second.status_code == 409 and second.json()["code"] == "no_pending_proposal"
    assert client.get("/proposals", headers=as_account(JUNIOR_OWNER)).json() == []


def test_modify_within_the_limit_and_over_it(client):
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    over = client.post(f"/proposals/{CLAIM}/approve", json={"amount": 20_000_001}, headers=as_account(JUNIOR_OWNER))
    assert over.status_code == 422 and over.json()["code"] == "over_limit"
    done = client.post(f"/proposals/{CLAIM}/approve", json={"amount": 15_000_000}, headers=as_account(JUNIOR_OWNER)).json()
    assert done["approved_amount"] == 15_000_000 and done["proposed_amount"] == 16_000_000 and done["modified"] is True
    assert done["payment"]["status"] == "paid" and done["payment"]["amount"] == 15_000_000


def test_reject_needs_a_reason(client):
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    blank = client.post(f"/proposals/{CLAIM}/reject", json={"reason": " "}, headers=as_account(JUNIOR_OWNER))
    assert blank.status_code == 422 and blank.json()["code"] == "reason_required"
    assert client.post(f"/proposals/{CLAIM}/reject", headers=as_account(JUNIOR_OWNER)).status_code == 422
    done = client.post(f"/proposals/{CLAIM}/reject", json={"reason": "Quote too high"}, headers=as_account(JUNIOR_OWNER)).json()
    assert done["outcome"] == "rejected" and done["approved_amount"] == 0 and done["payment"] is None
    events = client.get(f"/claims/{CLAIM}/events", headers=as_account(JUNIOR_OWNER)).json()
    assert "payment_issued" not in [e["event_type"] for e in events]


def test_another_junior_cannot_decide(client):
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    refused = client.post(f"/proposals/{CLAIM}/approve", headers=as_account(OTHER_JUNIOR))
    assert refused.status_code == 403 and refused.json()["code"] == "not_permitted"


def test_audit_trail_lists_what_happened_in_order(client):
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    client.post(f"/proposals/{CLAIM}/approve", headers=as_account(JUNIOR_OWNER))
    events = client.get(f"/claims/{CLAIM}/events", headers=as_account(JUNIOR_OWNER)).json()
    assert [e["event_type"] for e in events] == ["submitted_for_approval", "human_decision", "payment_issued"]
    assert client.get(f"/claims/{CLAIM}/events", headers=as_account(OTHER_JUNIOR)).status_code == 403


def test_a_payment_the_gate_stops_leaves_the_decision_and_says_why(client):
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    client.app.state.claims.repository.set_fraud_flag(CLAIM)
    done = client.post(f"/proposals/{CLAIM}/approve", headers=as_account(JUNIOR_OWNER)).json()
    assert done["outcome"] == "approved" and done["payment"]["status"] == "blocked" and "G03" in done["payment"]["message"]
    events = client.get(f"/claims/{CLAIM}/events", headers=as_account(JUNIOR_OWNER)).json()
    assert [e["event_type"] for e in events] == ["submitted_for_approval", "human_decision"]


def test_a_run_that_hits_a_cap_says_so_and_changes_nothing(client):
    client.app.state.claims.run_limits = RunLimits(max_model_calls=1)
    body = client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER)).json()
    assert body["stop_reason"] == "max_model_calls" and body["proposal"] is None


def say(client, account_id, claim_id, text, answer):
    """Send a message to the agent, which a fake model answers with a fixed text.

    Args:
        client: the test client.
        account_id: who speaks (str).
        claim_id: the claim (str).
        text: what the person says (str).
        answer: what the fake model replies (str).
    Returns:
        the HTTP response.
    """
    client.app.state.claims.model_factory = lambda: ScriptedChatModel(replies=[AIMessage(content=answer)])
    return client.post(f"/claims/{claim_id}/messages", json={"text": text}, headers=as_account(account_id))


def test_the_conversation_of_a_claim_is_saved_and_listed(client):
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    assert say(client, JUNIOR_OWNER, CLAIM, "What is missing?", "Nothing is missing.").json()["answer"] == "Nothing is missing."
    lines = client.get(f"/claims/{CLAIM}/conversation", headers=as_account(JUNIOR_OWNER)).json()
    assert [(line["speaker"], line["text"]) for line in lines][-2:] == [("user", "What is missing?"), ("agent", "Nothing is missing.")]
    assert lines[0]["speaker"] == "user" and CLAIM in lines[0]["text"]


def test_the_conversation_is_still_there_for_a_new_app_on_the_same_checkpointer(client):
    say(client, JUNIOR_OWNER, CLAIM, "Remember me", "Noted.")
    state = client.app.state.claims
    restarted = AppState(**{**state.__dict__, "claim_locks": type(state.claim_locks)()})
    lines = TestClient(create_app(restarted)).get(f"/claims/{CLAIM}/conversation", headers=as_account(JUNIOR_OWNER)).json()
    assert [line["text"] for line in lines] == ["Remember me", "Noted."]


def test_nobody_reads_or_writes_the_conversation_of_a_claim_they_may_not_see(client):
    assert client.get(f"/claims/{CLAIM}/conversation", headers=as_account(OTHER_JUNIOR)).status_code == 403
    assert say(client, OTHER_JUNIOR, CLAIM, "hi", "no").status_code == 403


def test_an_empty_or_huge_message_is_refused(client):
    for text in ("", "x" * 2001):
        response = client.post(f"/claims/{CLAIM}/messages", json={"text": text}, headers=as_account(JUNIOR_OWNER))
        assert response.status_code == 422


def test_a_run_reports_its_trace_totals(client):
    body = client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER)).json()
    trace = body["trace"]
    assert trace["model_calls"] >= 1 and trace["tool_calls"] == len(body["tool_calls"]) and trace["blocked_calls"] == 0
    assert trace["seconds"] >= 0 and trace["cost_usd"] is None


def test_the_agent_can_approve_and_pay_a_small_clean_claim_through_the_api(client):
    claim = "CL-1009"
    replies = [tool_call_reply(ToolName.CALCULATE_PAYOUT, {"claim_id": claim}),
               tool_call_reply(ToolName.AUTO_APPROVE_CLAIM, {"claim_id": claim, "explanation": "Clean."}), AIMessage(content="Paid.")]
    client.app.state.claims.model_factory = lambda: ScriptedChatModel(replies=replies)
    body = client.post(f"/claims/{claim}/run-agent", headers=as_account(JUNIOR_OWNER)).json()
    assert body["proposal"] is None and body["tool_calls"][1]["name"] == ToolName.AUTO_APPROVE_CLAIM
    events = client.get(f"/claims/{claim}/events", headers=as_account(JUNIOR_OWNER)).json()
    assert [e["event_type"] for e in events] == ["auto_approved", "payment_issued"]


def listed(client, claim_id=CLAIM, account_id=JUNIOR_OWNER):
    """Read one claim as the list shows it to a person, by default its adjuster."""
    claims = client.get("/claims", headers=as_account(account_id)).json()
    return next(c for c in claims if c["claim_id"] == claim_id)


def test_the_list_follows_a_claim_from_new_to_waiting_to_paid_and_stops_offering_a_run(client):
    assert (listed(client)["status"], listed(client)["can_run"]) == ("submitted", True)
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    assert (listed(client)["status"], listed(client)["can_run"]) == ("waiting_approval", False)
    client.post(f"/proposals/{CLAIM}/approve", headers=as_account(JUNIOR_OWNER))
    assert (listed(client)["status"], listed(client)["can_run"]) == ("paid", False)


def test_the_list_holds_the_claims_closed_before_this_system_ran_and_offers_no_run_on_them(client):
    claims = client.get("/claims", headers=as_account(MANAGER)).json()
    by_status = {status: [c for c in claims if c["status"] == status] for status in {c["status"] for c in claims}}
    counts = client.get("/dashboard", headers=as_account(MANAGER)).json()["status_counts"]
    assert {status: len(found) for status, found in by_status.items()} == {status: n for status, n in counts.items() if n}
    assert len(claims) == 120 and len(by_status["paid"]) == 21
    assert all(c["amount"] > 0 and not c["can_run"] for c in by_status["paid"])
    assert not any(c["can_run"] for status, found in by_status.items() if status != "submitted" for c in found)


def test_the_list_carries_what_was_submitted_and_nothing_internal(client):
    claim = listed(client)
    assert claim["details"]["incident_date"] and claim["details"]["repair_garage"]
    assert claim["details"]["repair_parts_amount"] + claim["details"]["repair_labor_amount"] == claim["repair_quote_amount"]
    assert not {"fraud_flag", "assigned_adjuster_id"} & (set(claim) | set(claim["details"]))


def test_a_run_that_cannot_change_anything_is_refused_before_the_model_is_called(client):
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    client.app.state.claims.model_factory = lambda: pytest.fail("the model must not be called")
    for path in (f"/claims/{CLAIM}/run-agent", f"/claims/{CLAIM}/run-agent/stream"):
        assert client.post(path, headers=as_account(JUNIOR_OWNER)).status_code == 409


def test_a_flagged_claim_a_person_rejected_is_listed_as_rejected(client):
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    client.app.state.claims.repository.set_fraud_flag(CLAIM)
    assert (listed(client, CLAIM)["status"], listed(client, CLAIM)["can_run"]) == ("fraud_review", False)
    client.post(f"/proposals/{CLAIM}/reject", json={"reason": "Quote too high"}, headers=as_account(MANAGER))
    assert (listed(client)["status"], listed(client)["can_run"]) == ("rejected", False)


def test_the_last_run_can_be_read_again_with_the_tokens_of_each_step(client):
    replies = [*agent_replies()]
    for number, reply in enumerate(replies, start=1):
        reply.usage_metadata = {"input_tokens": 100 * number, "output_tokens": number, "total_tokens": 101 * number}
    client.app.state.claims.model_factory = lambda: ScriptedChatModel(replies=replies)
    fresh = client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER)).json()
    client.app.state.claims.model_factory = lambda: pytest.fail("reading a run again must not call the model")
    again = client.get(f"/claims/{CLAIM}/last-run", headers=as_account(JUNIOR_OWNER)).json()
    assert (again["answer"], again["tool_calls"], again["proposal"]) == (fresh["answer"], fresh["tool_calls"], fresh["proposal"])
    assert [c["tokens"]["input_tokens"] for c in again["tool_calls"]] == [100, 200]
    assert again["answer_tokens"] == {"input_tokens": 300, "output_tokens": 3}
    assert (again["trace"]["input_tokens"], again["trace"]["output_tokens"], again["trace"]["model_calls"]) == (600, 6, 3)


def test_the_last_run_is_empty_for_a_claim_never_run_and_hidden_from_others(client):
    assert client.get(f"/claims/{CLAIM}/last-run", headers=as_account(JUNIOR_OWNER)).json() is None
    assert client.get(f"/claims/{CLAIM}/last-run", headers=as_account(OTHER_JUNIOR)).status_code == 403


def reject_flagged(client, account_id, claim_id=CLAIM, reason="Story does not hold"):
    """Ask to reject a claim under fraud check.

    Args:
        client: the test client.
        account_id: who asks (str).
        claim_id: the claim (str).
        reason: why (str).
    Returns:
        Response: the API's answer.
    """
    return client.post(f"/claims/{claim_id}/reject-flagged", json={"reason": reason}, headers=as_account(account_id))


def test_only_a_manager_is_offered_and_may_reject_a_claim_under_fraud_check(client):
    client.app.state.claims.repository.set_fraud_flag(CLAIM)
    offered = {who: next(c for c in client.get("/claims", headers=as_account(who)).json() if c["claim_id"] == CLAIM)
               for who in (JUNIOR_OWNER, MANAGER)}
    assert not offered[JUNIOR_OWNER]["can_reject_flagged"] and offered[MANAGER]["can_reject_flagged"]
    for who in (JUNIOR_OWNER, SENIOR, OTHER_JUNIOR):
        assert reject_flagged(client, who).status_code == 403
    assert listed(client)["status"] == "fraud_review"


def test_a_manager_rejects_a_flagged_claim_once_and_it_closes_with_nothing_paid(client):
    state = client.app.state.claims
    state.repository.set_fraud_flag(CLAIM)
    assert reject_flagged(client, MANAGER, reason="  ").status_code == 422
    answer = reject_flagged(client, MANAGER).json()
    assert (answer["outcome"], answer["approved_amount"], answer["payment"]) == ("fraud_rejected", 0, None)
    row = listed(client)
    assert (row["status"], row["can_run"], row["can_reject_flagged"]) == ("rejected", False, False)
    assert state.payment_service.ledger.payment_for(CLAIM) is None
    assert reject_flagged(client, MANAGER).status_code == 409
    events = client.get(f"/claims/{CLAIM}/events", headers=as_account(MANAGER)).json()
    assert [e for e in events if "Story does not hold" in e["detail"]]


def test_a_claim_the_sample_tables_hold_under_fraud_check_can_be_rejected_too(client):
    rows = client.get("/claims", headers=as_account(MANAGER)).json()
    claim_id = next(c["claim_id"] for c in rows if c["status"] == "fraud_review")
    assert reject_flagged(client, MANAGER, claim_id).status_code == 200
    assert listed(client, claim_id, MANAGER)["status"] == "rejected"


def test_a_claim_that_is_not_under_fraud_check_cannot_be_rejected_this_way(client):
    assert reject_flagged(client, MANAGER).status_code == 409
    assert listed(client)["status"] == "submitted"
