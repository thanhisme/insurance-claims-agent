"""The rows of the work queue: every claim a person may see, where it stands and the money on it."""
from dataclasses import dataclass

from claims_agent.claims.review_service import may_reject_flagged
from claims_agent.dashboard.claim_status import ClaimStatus, agent_may_run
from claims_agent.dashboard.visible_claims import visible_claims

@dataclass(frozen=True)
class QueueClaim:
    """One row of the work queue.

    Args:
        claim: the agent-visible details of the claim (dict[str, str]).
        status: where the claim stands (ClaimStatus).
        can_run: another agent run could still change it (bool).
        amount: VND paid, proposed or approved, depending on the status; None when there is none (int or None).
        can_reject_flagged: this person may turn down the claim under fraud check, which has no proposal (bool).
    """

    claim: dict
    status: ClaimStatus
    can_run: bool
    amount: int
    can_reject_flagged: bool


def work_queue(repository, approval_queue, payment_ledger, identity):
    """List the claims this person may see (rule G04), with one read per store.

    Args:
        repository: claim source (ClaimRepository).
        approval_queue: waiting proposals and decisions (ApprovalQueue).
        payment_ledger: issued payments (PaymentLedger).
        identity: the signed-in person (Identity).
    Returns:
        list[QueueClaim]: in claim id order.
    """
    proposed = {request.claim_id: request.payout for request in approval_queue.all_pending()}
    paid = {payment.claim_id: payment.amount for payment in payment_ledger.all_payments()}
    rows = []
    for claim_id, seen in visible_claims(repository, approval_queue, payment_ledger, identity).items():
        if seen.status == ClaimStatus.PAID:
            amount = paid.get(claim_id, seen.overview.table_paid_amount)
        elif seen.status == ClaimStatus.APPROVED_UNPAID:
            amount = seen.decision.approved_amount
        else:
            amount = proposed.get(claim_id) or None  # a proposed denial carries no money
        flagged_open = seen.status == ClaimStatus.FRAUD_REVIEW and not seen.waiting
        rows.append(QueueClaim(repository.get_claim(claim_id), seen.status,
                               agent_may_run(seen.overview, seen.status, seen.waiting), amount,
                               flagged_open and may_reject_flagged(identity)))
    return rows
