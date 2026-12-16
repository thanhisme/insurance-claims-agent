"""Convert domain objects to the API's response shapes."""
from claims_agent.api.schemas import DecisionOut, PaymentOut, ProposalOut


def proposal_out(request):
    """Convert a waiting proposal to its API shape.

    Args:
        request: the proposal (ApprovalRequest) or None.
    Returns:
        ProposalOut or None.
    """
    if request is None:
        return None
    return ProposalOut(claim_id=request.claim_id, decision=request.decision, payout=request.payout,
                       approver_role=request.approver_role, primary_rule=request.primary_rule,
                       clause_refs=list(request.clause_refs), explanation=request.explanation,
                       submitted_by=request.submitted_by, submitted_at=request.submitted_at)


def decision_out(decision, payment=None):
    """Convert a decision to its API shape.

    Args:
        decision: what the person decided (ReviewDecision).
        payment: what happened when it was paid (PaymentResult), None for a rejection.
    Returns:
        DecisionOut.
    """
    payment_out = None if payment is None else PaymentOut(status=str(payment.status), amount=payment.amount, message=payment.message)
    return DecisionOut(claim_id=decision.claim_id, outcome=str(decision.outcome), reviewer_id=decision.reviewer_id,
                       approved_amount=decision.approved_amount, proposed_amount=decision.proposed_amount,
                       modified=decision.modified, reason=decision.reason, decided_at=decision.decided_at,
                       payment=payment_out)
