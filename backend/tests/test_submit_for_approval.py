"""submit_for_approval behind the gate: amounts and approvers come from code, and one proposal waits per claim."""
import csv
import json
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from claims_agent.agent.tool_agent import ask_agent, build_agent
from claims_agent.claims.approval_routing import required_approver
from claims_agent.claims.audit_log import EventType
from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.policy_clauses import PolicyClauses
from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.decisions import ApprovalDecision, ApproverRole
from claims_agent.gate.outcomes import Rule
from claims_agent.gate.tool_guard import BLOCKED_PREFIX
from claims_agent.identity import Identity
from claims_agent.llm.scripted_model import ScriptedChatModel, tool_call_reply
from claims_agent.roles import Role
from claims_agent.tool_names import ToolName
from claims_agent.tools.guarded_tools import build_guarded_tools
from claims_agent.tools.submit_for_approval import ALREADY_PENDING_STATUS, SUBMITTED_STATUS, TOO_BIG_FOR_ADJUSTER_MESSAGE

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "csv"
MID_CLAIM = "CL-1002"  # payout 16,000,000, assigned to A01
REJECTED_CLAIM = "CL-1064"  # incident after the policy ended (R01b), assigned to A01
BIG_CLAIM = "CL-1006"  # payout 50,000,001, above the senior limit


def make_session(identity):
    """Build guarded tools over fresh in-memory stores.

    Args:
        identity: the caller (Identity).
    Returns:
        tuple: (tools by name, audit log, approval queue, guard).
    """
    log, queue = InMemoryAuditLog(), InMemoryApprovalQueue()
    tools, guard = build_guarded_tools(CsvClaimRepository(DATA_DIR), log, queue, identity, PolicyClauses(DATA_DIR))
    return {tool.name: tool for tool in tools}, log, queue, guard


def proposal(claim_id, decision=ApprovalDecision.NEEDS_ADJUSTER, **extra):
    """Arguments of a typical submit_for_approval call.

    Args:
        claim_id: the claim (str).
        decision: the proposed decision (ApprovalDecision).
        **extra: arguments to add or override.
    Returns:
        dict: the call arguments.
    """
    return {"claim_id": claim_id, "decision": decision, "primary_rule": "R12b", "explanation": "Valid claim.",
            "clause_refs": ["DK-1.1"], **extra}


def test_proposal_is_queued_with_the_computed_amount_and_derived_approver():
    tools, log, queue, _ = make_session(Identity("A01", Role.JUNIOR))
    result = tools[ToolName.SUBMIT_FOR_APPROVAL].invoke(proposal(MID_CLAIM))
    waiting = queue.pending_for(MID_CLAIM)
    assert result["status"] == SUBMITTED_STATUS and result["payout"] == 16_000_000 and result["approver_role"] == ApproverRole.JUNIOR
    assert (waiting.payout, waiting.submitted_by, waiting.clause_refs) == (16_000_000, "A01", ("DK-1.1", "DK-6.1", "DK-7.2", "DK-7.3"))
    assert [e.event_type for e in log.events_for(MID_CLAIM)] == [EventType.SUBMITTED_FOR_APPROVAL]


def test_the_model_cannot_set_the_amount_or_the_approver():
    tools, _, queue, _ = make_session(Identity("A01", Role.JUNIOR))
    tools[ToolName.SUBMIT_FOR_APPROVAL].invoke(proposal(MID_CLAIM, payout=1, approver_role="manager"))
    assert (queue.pending_for(MID_CLAIM).payout, queue.pending_for(MID_CLAIM).approver_role) == (16_000_000, ApproverRole.JUNIOR)


def test_a_rejection_proposal_carries_no_payout():
    tools, _, queue, _ = make_session(Identity("A01", Role.JUNIOR))
    tools[ToolName.SUBMIT_FOR_APPROVAL].invoke(proposal(REJECTED_CLAIM, ApprovalDecision.DENY, primary_rule="R05"))
    assert queue.pending_for(REJECTED_CLAIM).payout == 0


def test_big_payout_cannot_go_to_an_adjuster():
    tools, _, queue, _ = make_session(Identity("A03", Role.MANAGER))
    out = tools[ToolName.SUBMIT_FOR_APPROVAL].invoke(proposal(BIG_CLAIM))
    assert out == TOO_BIG_FOR_ADJUSTER_MESSAGE and queue.all_pending() == []


def test_big_payout_goes_to_a_manager():
    tools, _, queue, _ = make_session(Identity("A03", Role.MANAGER))
    tools[ToolName.SUBMIT_FOR_APPROVAL].invoke(proposal(BIG_CLAIM, ApprovalDecision.NEEDS_MANAGER, primary_rule="R12c"))
    assert queue.pending_for(BIG_CLAIM).approver_role == ApproverRole.MANAGER


@pytest.mark.parametrize("decision, payout, expected", [
    (ApprovalDecision.NEEDS_ADJUSTER, 20_000_000, ApproverRole.JUNIOR),
    (ApprovalDecision.NEEDS_ADJUSTER, 20_000_001, ApproverRole.SENIOR),
    (ApprovalDecision.NEEDS_MANAGER, 60_000_000, ApproverRole.MANAGER),
    (ApprovalDecision.DENY, 0, ApproverRole.JUNIOR),
])
def test_required_approver_by_decision_and_amount(decision, payout, expected):
    assert required_approver(decision, payout) == expected


def eval_rows_waiting_for_a_person():
    """Eval claims whose ground truth is a decision that waits for a person.

    Returns:
        list[dict[str, str]]: rows with decision NEEDS_ADJUSTER, NEEDS_MANAGER or DENY.
    """
    with open(DATA_DIR.parent / "eval" / "eval_cases.csv", encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f) if r["expected_decision"] in {d.value for d in ApprovalDecision}]


WAITING_ROWS = eval_rows_waiting_for_a_person()


@pytest.mark.parametrize("row", WAITING_ROWS, ids=[r["claim_id"] for r in WAITING_ROWS])
def test_derived_approver_matches_the_eval_ground_truth(row):
    assert required_approver(ApprovalDecision(row["expected_decision"]), int(row["expected_payout"])) == row["required_approver_role"]


def test_second_submission_does_not_create_a_second_proposal():
    tools, log, queue, _ = make_session(Identity("A01", Role.JUNIOR))
    tools[ToolName.SUBMIT_FOR_APPROVAL].invoke(proposal(MID_CLAIM))
    again = tools[ToolName.SUBMIT_FOR_APPROVAL].invoke(proposal(MID_CLAIM, explanation="Different."))
    assert again["status"] == ALREADY_PENDING_STATUS and len(queue.all_pending()) == 1 and len(log.events) == 1


def test_junior_cannot_submit_for_another_adjusters_claim():
    tools, log, queue, _ = make_session(Identity("A04", Role.JUNIOR))
    out = tools[ToolName.SUBMIT_FOR_APPROVAL].invoke(proposal(MID_CLAIM))
    assert out.startswith(BLOCKED_PREFIX) and Rule.G04 in out and queue.all_pending() == [] and log.events == []


@pytest.mark.parametrize("decision", ["APPROVE_AUTO", "FRAUD_REVIEW", "MAYBE"])
def test_only_decisions_that_wait_for_a_person_are_accepted(decision):
    tools, _, queue, _ = make_session(Identity("A01", Role.JUNIOR))
    with pytest.raises(ValueError):
        tools[ToolName.SUBMIT_FOR_APPROVAL].invoke(proposal(MID_CLAIM, decision))
    assert queue.all_pending() == []


def test_an_empty_explanation_is_rejected():
    tools, _, queue, _ = make_session(Identity("A01", Role.JUNIOR))
    with pytest.raises(ValueError):
        tools[ToolName.SUBMIT_FOR_APPROVAL].invoke(proposal(MID_CLAIM, explanation=""))
    assert queue.all_pending() == []


def test_agent_submits_after_calculating_the_payout():
    tools, _, queue, _ = make_session(Identity("A01", Role.JUNIOR))
    model = ScriptedChatModel(replies=[
        tool_call_reply(ToolName.CALCULATE_PAYOUT, {"claim_id": MID_CLAIM}),
        tool_call_reply(ToolName.SUBMIT_FOR_APPROVAL, proposal(MID_CLAIM, "NEEDS_ADJUSTER")),
        AIMessage(content="The proposal was sent to the adjuster."),
    ])
    result = ask_agent(build_agent(model, list(tools.values())), "Handle claim CL-1002")
    last_tool_output = json.loads([m for m in result["messages"] if isinstance(m, ToolMessage)][-1].content)
    assert last_tool_output["status"] == SUBMITTED_STATUS and queue.pending_for(MID_CLAIM).payout == 16_000_000


def test_a_clause_that_does_not_exist_is_refused_and_nothing_is_queued():
    tools, log, queue, _ = make_session(Identity("A01", Role.JUNIOR))
    result = tools[ToolName.SUBMIT_FOR_APPROVAL].invoke(proposal(MID_CLAIM, clause_refs=["DK-1.1", "DK-99.9"]))
    assert "DK-99.9" in result and "search_policy" in result
    assert queue.pending_for(MID_CLAIM) is None and log.events_for(MID_CLAIM) == []
