"""What a customer is told about their claims: fewer states than staff see, and no reason for a delay."""
from dataclasses import dataclass
from enum import StrEnum

from claims_agent.dashboard.claim_status import ClaimStatus, current_status


class CustomerStatus(StrEnum):
    """The states shown to a customer."""

    IN_REVIEW = "in_review"
    PAID = "paid"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


# Fraud review and a stopped or waiting approval look like any other review, so nothing internal is given away
SHOWN_AS = {
    ClaimStatus.SUBMITTED: CustomerStatus.IN_REVIEW,
    ClaimStatus.WAITING_APPROVAL: CustomerStatus.IN_REVIEW,
    ClaimStatus.APPROVED_UNPAID: CustomerStatus.IN_REVIEW,
    ClaimStatus.FRAUD_REVIEW: CustomerStatus.IN_REVIEW,
    ClaimStatus.PAID: CustomerStatus.PAID,
    ClaimStatus.REJECTED: CustomerStatus.REJECTED,
    ClaimStatus.WITHDRAWN: CustomerStatus.WITHDRAWN,
}


@dataclass(frozen=True)
class CustomerClaimStatus:
    """One claim as its customer sees it.

    Args:
        claim: the claim (CustomerClaim).
        status: what the customer is told (CustomerStatus).
        paid_amount: VND paid, None unless the status is paid (int or None).
    """

    claim: object
    status: CustomerStatus
    paid_amount: int = None


def customer_claim_statuses(claims, repository, approval_queue, payment_ledger):
    """Say where each of a customer's claims stands, with one read per store.

    Args:
        claims: the customer's claims (tuple[CustomerClaim]).
        repository: claim source (ClaimRepository).
        approval_queue: waiting proposals and decisions (ApprovalQueue).
        payment_ledger: payments issued by this system (PaymentLedger).
    Returns:
        list[CustomerClaimStatus]: in the order given.
    """
    overviews = {c.claim_id: c for c in repository.claim_overviews()}
    waiting = {request.claim_id for request in approval_queue.all_pending()}
    paid = {payment.claim_id: payment.amount for payment in payment_ledger.all_payments()}
    decisions = approval_queue.latest_decisions()
    result = []
    for claim in claims:
        status = SHOWN_AS[current_status(overviews[claim.claim_id], claim.claim_id in waiting, claim.claim_id in paid,
                                         decisions.get(claim.claim_id))]
        amount = paid.get(claim.claim_id, claim.table_paid_amount) if status == CustomerStatus.PAID else None
        result.append(CustomerClaimStatus(claim, status, amount))
    return result
