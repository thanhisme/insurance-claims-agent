"""The claims a person may see, each with where it stands now."""
from dataclasses import dataclass

from claims_agent.claims.claim_overview import ClaimOverview
from claims_agent.dashboard.claim_status import ClaimStatus, current_status
from claims_agent.gate.view_rule import may_view_claim


@dataclass(frozen=True)
class VisibleClaim:
    """One claim the person may see.

    Args:
        overview: the claim's bookkeeping facts (ClaimOverview).
        status: where the claim stands now (ClaimStatus).
        decision: the latest decision made in this system (ReviewDecision or None).
        waiting: a proposal waits for a person (bool).
    """

    overview: ClaimOverview
    status: ClaimStatus
    decision: object
    waiting: bool


def visible_claims(repository, approval_queue, payment_ledger, identity):
    """Give the claims this person may see (rule G04), with one read per store.

    Args:
        repository: claim source (ClaimRepository).
        approval_queue: waiting proposals and decisions (ApprovalQueue).
        payment_ledger: issued payments (PaymentLedger).
        identity: the signed-in person (Identity).
    Returns:
        dict[str, VisibleClaim]: by claim id, in id order.
    """
    overviews = [c for c in repository.claim_overviews() if may_view_claim(identity, c.assigned_to)]
    waiting = {request.claim_id for request in approval_queue.all_pending()}
    paid = {payment.claim_id for payment in payment_ledger.all_payments()}
    decisions = approval_queue.latest_decisions()
    return {c.claim_id: VisibleClaim(c, current_status(c, c.claim_id in waiting, c.claim_id in paid, decisions.get(c.claim_id)),
                                     decisions.get(c.claim_id), c.claim_id in waiting)
            for c in overviews}
