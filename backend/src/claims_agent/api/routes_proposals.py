"""Routes for the reviewer: see waiting proposals, approve (or modify), reject."""
from fastapi import APIRouter, Body, Depends

from claims_agent.api.auth import current_account, get_state
from claims_agent.api.converters import decision_out, proposal_out
from claims_agent.api.schemas import ApproveIn, DecisionOut, ProposalOut, RejectIn

router = APIRouter()


@router.get("/proposals", response_model=list[ProposalOut])
def list_proposals(account=Depends(current_account), state=Depends(get_state)):
    """List the proposals this person may decide."""
    return [proposal_out(request) for request in state.review_service.list_pending(account.identity)]


@router.post("/proposals/{claim_id}/approve", response_model=DecisionOut)
def approve(claim_id: str, body: ApproveIn = Body(default_factory=ApproveIn), account=Depends(current_account),
            state=Depends(get_state)):
    """Approve the proposal (send an `amount` to modify it) and pay the approved amount.

    Refusals of the approval come back as 4xx with a `code`. A payment the gate stops is not an error: the decision
    stays and `payment.status` says why nothing was paid.
    """
    decision = state.review_service.approve(claim_id, account.identity, body.amount)
    return decision_out(decision, state.payment_service.pay_approved(claim_id))


@router.post("/proposals/{claim_id}/reject", response_model=DecisionOut)
def reject(claim_id: str, body: RejectIn, account=Depends(current_account), state=Depends(get_state)):
    """Reject the proposal with a reason."""
    return decision_out(state.review_service.reject(claim_id, account.identity, body.reason))
