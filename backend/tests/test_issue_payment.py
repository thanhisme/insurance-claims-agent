"""issue_payment pays only what a person approved, exactly once."""
from dataclasses import replace

from claims_agent.claims.audit_log import EventType
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.claims.in_memory_payment_ledger import InMemoryPaymentLedger
from claims_agent.claims.review_decision import ReviewOutcome
from claims_agent.identity import Identity
from claims_agent.roles import Role
from claims_agent.tools.issue_payment import AMOUNT_MISMATCH_MESSAGE, NOT_APPROVED_MESSAGE, build_issue_payment_tool
from gate_test_data import approvals_with

SYSTEM = Identity("SYSTEM", Role.SYSTEM)
NOW = "2026-12-16T11:00:00"


def make_tool(queue):
    """Build the tool on a decision store.

    Args:
        queue: stored decisions (ApprovalQueue).
    Returns:
        tuple: (tool, ledger, audit log).
    """
    ledger, log = InMemoryPaymentLedger(), InMemoryAuditLog()
    return build_issue_payment_tool(queue, ledger, log, SYSTEM, clock=lambda: NOW), ledger, log


def test_pays_the_approved_amount_and_records_it():
    tool, ledger, log = make_tool(approvals_with("CL-1002", Role.JUNIOR, 16_000_000))
    out = tool.invoke({"claim_id": "CL-1002", "amount": 16_000_000})
    assert out == {"claim_id": "CL-1002", "status": "paid", "amount": 16_000_000}
    payment = ledger.payment_for("CL-1002")
    assert (payment.amount, payment.approved_by, payment.issued_by, payment.issued_at) == (16_000_000, "REVIEWER", "SYSTEM", NOW)
    assert [e.event_type for e in log.events_for("CL-1002")] == [EventType.PAYMENT_ISSUED]


def test_paying_twice_pays_once_and_logs_once():
    tool, ledger, log = make_tool(approvals_with("CL-1002", Role.JUNIOR, 16_000_000))
    tool.invoke({"claim_id": "CL-1002", "amount": 16_000_000})
    second = tool.invoke({"claim_id": "CL-1002", "amount": 16_000_000})
    assert second["status"] == "already_paid" and second["amount"] == 16_000_000
    assert len(log.events_for("CL-1002")) == 1


def test_a_different_amount_from_the_approved_one_is_refused():
    tool, ledger, _ = make_tool(approvals_with("CL-1002", Role.JUNIOR, 16_000_000))
    assert tool.invoke({"claim_id": "CL-1002", "amount": 17_000_000}) == AMOUNT_MISMATCH_MESSAGE
    assert ledger.payment_for("CL-1002") is None


def test_without_an_approval_nothing_is_paid():
    tool, ledger, log = make_tool(approvals_with("CL-1005", Role.JUNIOR, 6_000_000))
    assert tool.invoke({"claim_id": "CL-1002", "amount": 1_000}) == NOT_APPROVED_MESSAGE
    assert ledger.payment_for("CL-1002") is None and log.events == []


def test_a_rejection_is_not_paid():
    queue = approvals_with("CL-1002", Role.JUNIOR, 16_000_000)
    queue._decisions["CL-1002"] = replace(queue.decision_for("CL-1002"), outcome=ReviewOutcome.REJECTED, approved_amount=0)
    tool, ledger, _ = make_tool(queue)
    assert tool.invoke({"claim_id": "CL-1002", "amount": 16_000_000}) == NOT_APPROVED_MESSAGE
    assert ledger.payment_for("CL-1002") is None
