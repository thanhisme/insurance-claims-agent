"""Convert domain objects to the API's response shapes."""
from dataclasses import asdict

from claims_agent.api.schemas import DashboardOut, DayUsageOut, DecisionOut, PaymentOut, ProposalOut, WaitingProposalOut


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


def dashboard_out(summary):
    """Convert the dashboard figures to their API shape.

    Args:
        summary: the figures (DashboardSummary).
    Returns:
        DashboardOut.
    """
    queue = [WaitingProposalOut(claim_id=item.request.claim_id, decision=item.request.decision, payout=item.request.payout,
                                approver_role=item.request.approver_role, waiting_seconds=item.waiting_seconds)
             for item in summary.queue]
    decisions = summary.decisions
    return DashboardOut(status_counts={str(status): count for status, count in summary.status_counts.items()},
                        decided=decisions.total, auto_approved=decisions.auto_approved,
                        approved_by_person=decisions.approved_by_person, rejected=decisions.rejected,
                        modified_share=decisions.modified_share,
                        average_days_to_decision=summary.average_days_to_decision,
                        guardrail_flags=summary.guardrail_flags, queue=queue, blocked_actions=summary.blocked_actions,
                        usage_by_day=[DayUsageOut(**asdict(day)) for day in summary.usage_by_day])
