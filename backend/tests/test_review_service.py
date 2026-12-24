"""A person approves, rejects or modifies the agent's proposals."""
from pathlib import Path

import pytest

from claims_agent.claims.approval_queue import ApprovalRequest
from claims_agent.claims.audit_log import EventType
from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.claims.review_decision import ReviewOutcome
from claims_agent.claims.review_errors import ReviewError, ReviewErrorCode
from claims_agent.claims.review_service import ReviewService
from claims_agent.decisions import ApprovalDecision, ApproverRole
from claims_agent.identity import Identity
from claims_agent.roles import Role

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "csv"
JUNIOR_A01 = Identity("A01", Role.JUNIOR)
JUNIOR_A04 = Identity("A04", Role.JUNIOR)
SENIOR_A02 = Identity("A02", Role.SENIOR)
MANAGER_A03 = Identity("A03", Role.MANAGER)
MID_CLAIM = "CL-1002"  # assigned to A01
UNASSIGNED_CLAIM = "CL-1003"
FIXED_TIME = "2026-12-16T10:00:00"


def make_service(*requests):
    """Build a review service holding the given waiting proposals.

    Args:
        *requests: proposals to put in the queue (ApprovalRequest).
    Returns:
        tuple: (service, queue, audit log).
    """
    queue, log = InMemoryApprovalQueue(), InMemoryAuditLog()
    for request in requests:
        queue.submit(request)
    return ReviewService(queue, log, CsvClaimRepository(DATA_DIR), clock=lambda: FIXED_TIME), queue, log


def proposal(claim_id=MID_CLAIM, payout=16_000_000, approver=ApproverRole.JUNIOR, decision=ApprovalDecision.NEEDS_ADJUSTER):
    """A waiting proposal.

    Args:
        claim_id: the claim (str).
        payout: proposed amount in VND (int).
        approver: the role the proposal needs (ApproverRole).
        decision: what was proposed (ApprovalDecision).
    Returns:
        ApprovalRequest: the proposal.
    """
    return ApprovalRequest(claim_id, str(decision), payout, str(approver), "R12b", ("DK-1.1",), "Valid.", "A01", FIXED_TIME)


def refusal_code(action):
    """Run an action that must be refused.

    Args:
        action: a function that should raise ReviewError (callable).
    Returns:
        ReviewErrorCode: the reason it gave.
    """
    with pytest.raises(ReviewError) as caught:
        action()
    return caught.value.code


def test_approve_keeps_the_proposed_amount_and_records_the_decision():
    service, queue, log = make_service(proposal())
    decision = service.approve(MID_CLAIM, JUNIOR_A01)
    assert (decision.outcome, decision.approved_amount, decision.modified) == (ReviewOutcome.APPROVED, 16_000_000, False)
    assert queue.pending_for(MID_CLAIM) is None and queue.decision_for(MID_CLAIM) == decision
    [event] = log.events_for(MID_CLAIM)
    assert (event.event_type, event.actor, event.detail) == (EventType.HUMAN_DECISION, "A01", "approved 16000000")


def test_modify_changes_the_amount_and_keeps_the_original_visible():
    service, _, log = make_service(proposal())
    decision = service.approve(MID_CLAIM, JUNIOR_A01, amount=15_000_000)
    assert (decision.approved_amount, decision.proposed_amount, decision.modified) == (15_000_000, 16_000_000, True)
    assert log.events[0].detail == "approved 15000000 (proposed 16000000)"


def test_reject_needs_a_reason_and_approves_no_amount():
    service, queue, log = make_service(proposal())
    assert refusal_code(lambda: service.reject(MID_CLAIM, JUNIOR_A01, "   ")) == ReviewErrorCode.REASON_REQUIRED
    assert queue.pending_for(MID_CLAIM) is not None and log.events == []
    decision = service.reject(MID_CLAIM, JUNIOR_A01, "Quote too high")
    assert (decision.outcome, decision.approved_amount, decision.reason) == (ReviewOutcome.REJECTED, 0, "Quote too high")
    assert log.events[0].detail == "rejected 0 - Quote too high"


def test_pressing_approve_twice_decides_only_once():
    service, _, log = make_service(proposal())
    service.approve(MID_CLAIM, JUNIOR_A01)
    assert refusal_code(lambda: service.approve(MID_CLAIM, JUNIOR_A01)) == ReviewErrorCode.NO_PENDING_PROPOSAL
    assert len(log.events) == 1


def test_nothing_to_decide_is_refused():
    service, _, _ = make_service()
    assert refusal_code(lambda: service.approve(MID_CLAIM, JUNIOR_A01)) == ReviewErrorCode.NO_PENDING_PROPOSAL


def test_junior_cannot_decide_another_adjusters_claim():
    service, queue, _ = make_service(proposal())
    assert refusal_code(lambda: service.approve(MID_CLAIM, JUNIOR_A04)) == ReviewErrorCode.NOT_PERMITTED
    assert queue.pending_for(MID_CLAIM) is not None


def test_junior_cannot_decide_a_proposal_that_needs_a_senior():
    service, _, _ = make_service(proposal(UNASSIGNED_CLAIM, 30_000_000, ApproverRole.SENIOR))
    assert refusal_code(lambda: service.approve(UNASSIGNED_CLAIM, JUNIOR_A01)) == ReviewErrorCode.ROLE_TOO_LOW
    assert service.approve(UNASSIGNED_CLAIM, SENIOR_A02).approved_amount == 30_000_000


def test_a_manager_may_decide_any_claim():
    service, _, _ = make_service(proposal())
    assert service.approve(MID_CLAIM, MANAGER_A03).reviewer_role == Role.MANAGER


def test_modified_amount_must_stay_within_the_reviewers_limit():
    service, queue, _ = make_service(proposal())
    assert refusal_code(lambda: service.approve(MID_CLAIM, JUNIOR_A01, amount=20_000_001)) == ReviewErrorCode.OVER_LIMIT
    assert queue.pending_for(MID_CLAIM) is not None
    assert service.approve(MID_CLAIM, JUNIOR_A01, amount=20_000_000).approved_amount == 20_000_000


def test_negative_amount_is_refused():
    service, _, _ = make_service(proposal())
    assert refusal_code(lambda: service.approve(MID_CLAIM, JUNIOR_A01, amount=-1)) == ReviewErrorCode.INVALID_AMOUNT


def test_a_rejection_proposal_cannot_be_given_an_amount():
    service, _, _ = make_service(proposal(payout=0, decision=ApprovalDecision.DENY))
    assert refusal_code(lambda: service.approve(MID_CLAIM, JUNIOR_A01, amount=1_000)) == ReviewErrorCode.INVALID_AMOUNT
    assert service.approve(MID_CLAIM, JUNIOR_A01).approved_amount == 0


def test_the_system_account_cannot_review():
    service, _, _ = make_service(proposal(UNASSIGNED_CLAIM))
    assert refusal_code(lambda: service.approve(UNASSIGNED_CLAIM, Identity("SYSTEM", Role.SYSTEM))) == ReviewErrorCode.ROLE_TOO_LOW


def test_each_person_lists_only_the_proposals_they_may_decide():
    service, _, _ = make_service(proposal(), proposal(UNASSIGNED_CLAIM, 30_000_000, ApproverRole.SENIOR))
    assert [r.claim_id for r in service.list_pending(JUNIOR_A01)] == [MID_CLAIM]
    assert [r.claim_id for r in service.list_pending(JUNIOR_A04)] == []
    assert [r.claim_id for r in service.list_pending(SENIOR_A02)] == [UNASSIGNED_CLAIM]
    assert {r.claim_id for r in service.list_pending(MANAGER_A03)} == {MID_CLAIM, UNASSIGNED_CLAIM}


FRAUD_CLAIM = "CL-034"  # under fraud check in the sample data, assigned to A02


def test_a_claim_under_fraud_check_is_rejected_once_and_a_second_try_is_refused():
    service, queue, log = make_service()
    decision = service.reject_flagged(FRAUD_CLAIM, MANAGER_A03, " Story does not hold ")
    assert decision.outcome == ReviewOutcome.FRAUD_REJECTED and decision.reason == "Story does not hold" and decision.approved_amount == 0
    assert queue.decision_for(FRAUD_CLAIM) == decision and log.events[-1].event_type == EventType.HUMAN_DECISION
    with pytest.raises(ReviewError) as second:
        service.reject_flagged(FRAUD_CLAIM, MANAGER_A03, "Again")
    assert second.value.code == ReviewErrorCode.NOT_UNDER_FRAUD_CHECK and len(log.events) == 1


def test_a_rejection_of_a_claim_under_fraud_check_needs_a_reason():
    service, queue, _ = make_service()
    for blank in ("", "   "):
        with pytest.raises(ReviewError) as error:
            service.reject_flagged(FRAUD_CLAIM, MANAGER_A03, blank)
        assert error.value.code == ReviewErrorCode.REASON_REQUIRED
    assert queue.decision_for(FRAUD_CLAIM) is None


def test_only_a_manager_who_may_see_the_claim_can_reject_it_under_fraud_check():
    service, queue, _ = make_service()
    with pytest.raises(ReviewError) as other_claim:
        service.reject_flagged(MID_CLAIM, JUNIOR_A04, "No")  # assigned to A01
    assert other_claim.value.code == ReviewErrorCode.NOT_PERMITTED
    with pytest.raises(ReviewError) as too_low:
        service.reject_flagged(FRAUD_CLAIM, SENIOR_A02, "No")  # sees it, but is not a manager
    assert too_low.value.code == ReviewErrorCode.ROLE_TOO_LOW
    with pytest.raises(ReviewError) as not_flagged:
        service.reject_flagged(UNASSIGNED_CLAIM, MANAGER_A03, "No")
    assert not_flagged.value.code == ReviewErrorCode.NOT_UNDER_FRAUD_CHECK and queue.decision_for(FRAUD_CLAIM) is None


def test_a_decision_that_loses_the_race_to_another_person_is_a_refusal_not_a_crash():
    service, queue, log = make_service(proposal())
    original = queue.resolve

    def resolved_by_someone_else_first(claim_id, decision):
        """Let another person decide just before this write, as a second copy of the app could."""
        original(claim_id, decision)
        original(claim_id, decision)  # nothing waits any more: KeyError, as the Postgres queue answers

    queue.resolve = resolved_by_someone_else_first
    with pytest.raises(ReviewError) as lost:
        service.approve(MID_CLAIM, JUNIOR_A01)
    assert lost.value.code == ReviewErrorCode.NO_PENDING_PROPOSAL
