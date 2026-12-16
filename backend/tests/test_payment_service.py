"""After a person approves, the system pays through the gate, exactly once."""
from pathlib import Path

from claims_agent.claims.approval_queue import ApprovalRequest
from claims_agent.claims.audit_log import EventType
from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.claims.in_memory_payment_ledger import InMemoryPaymentLedger
from claims_agent.claims.payment_result import PaymentStatus
from claims_agent.claims.payment_service import PaymentService
from claims_agent.claims.review_service import ReviewService
from claims_agent.identity import Identity
from claims_agent.roles import Role

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "csv"
NOW = "2026-12-16T12:00:00"
JUNIOR_A01 = Identity("A01", Role.JUNIOR)
MANAGER_A03 = Identity("A03", Role.MANAGER)


def make_world(claim_id="CL-1002", payout=16_000_000, approver="junior"):
    """Build the stores with one proposal waiting.

    Args:
        claim_id: the claim (str).
        payout: proposed VND (int).
        approver: role the proposal needs (str).
    Returns:
        tuple: (review service, payment service, ledger, audit log, repository).
    """
    repository, queue, log, ledger = CsvClaimRepository(DATA_DIR), InMemoryApprovalQueue(), InMemoryAuditLog(), InMemoryPaymentLedger()
    queue.submit(ApprovalRequest(claim_id, "NEEDS_ADJUSTER", payout, approver, "R12b", (), "ok", "A01", NOW))
    review = ReviewService(queue, log, repository, clock=lambda: NOW)
    return review, PaymentService(repository, queue, ledger, log, clock=lambda: NOW), ledger, log, repository


def test_approved_amount_is_paid_once_with_an_audit_event():
    review, payments, ledger, log, _ = make_world()
    review.approve("CL-1002", JUNIOR_A01)
    result = payments.pay_approved("CL-1002")
    assert (result.status, result.amount) == (PaymentStatus.PAID, 16_000_000)
    assert ledger.payment_for("CL-1002").approved_by == "A01"
    assert [e.event_type for e in log.events_for("CL-1002")] == [EventType.HUMAN_DECISION, EventType.PAYMENT_ISSUED]


def test_modified_amount_is_what_gets_paid():
    review, payments, ledger, _, _ = make_world()
    review.approve("CL-1002", JUNIOR_A01, amount=12_000_000)
    assert payments.pay_approved("CL-1002").amount == 12_000_000
    assert ledger.payment_for("CL-1002").amount == 12_000_000


def test_paying_again_does_not_pay_twice():
    review, payments, ledger, log, _ = make_world()
    review.approve("CL-1002", JUNIOR_A01)
    payments.pay_approved("CL-1002")
    again = payments.pay_approved("CL-1002")
    assert again.status == PaymentStatus.ALREADY_PAID
    assert [e.event_type for e in log.events_for("CL-1002")].count(EventType.PAYMENT_ISSUED) == 1


def test_a_rejection_pays_nothing():
    review, payments, ledger, _, _ = make_world()
    review.reject("CL-1002", JUNIOR_A01, "documents do not match")
    assert payments.pay_approved("CL-1002").status == PaymentStatus.NOT_PAYABLE
    assert ledger.payment_for("CL-1002") is None


def test_a_waiting_proposal_pays_nothing():
    _, payments, ledger, _, _ = make_world()
    assert payments.pay_approved("CL-1002").status == PaymentStatus.NOT_PAYABLE
    assert ledger.payment_for("CL-1002") is None


def test_the_gate_stops_payment_when_the_claim_was_flagged_after_the_approval():
    review, payments, ledger, _, repository = make_world()
    review.approve("CL-1002", JUNIOR_A01)
    repository.set_fraud_flag("CL-1002")
    result = payments.pay_approved("CL-1002")
    assert result.status == PaymentStatus.BLOCKED and "G03" in result.message
    assert ledger.payment_for("CL-1002") is None


def test_a_large_payment_needs_the_approver_role_limit():
    review, payments, ledger, _, _ = make_world(claim_id="CL-1006", payout=60_000_000, approver="manager")
    review.approve("CL-1006", MANAGER_A03)
    assert payments.pay_approved("CL-1006").status == PaymentStatus.PAID
