"""Routes for the reviewer: see waiting proposals, approve (or modify), reject, and finish a payment that did not go out."""
from fastapi import APIRouter, Body, Depends

from claims_agent.api.access import require_claim_access
from claims_agent.api.auth import current_account, get_state
from claims_agent.api.claim_standing import claim_standing
from claims_agent.api.converters import decision_out, proposal_out
from claims_agent.api.schemas import ApproveIn, DecisionOut, ProposalOut, RejectIn
from claims_agent.claims.review_errors import ReviewError, ReviewErrorCode
from claims_agent.dashboard.claim_status import ClaimStatus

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


@router.post("/claims/{claim_id}/retry-payment", response_model=DecisionOut)
def retry_payment(claim_id: str, account=Depends(current_account), state=Depends(get_state)):
    """Pay a claim a person approved when the payment did not go out, for example because the connection was lost.

    The amount is the one in the stored decision, and the payment still goes through the gate. Paying twice is not possible.
    A claim in any other state answers 409 with the code `nothing_to_pay`.
    """
    require_claim_access(state, account, claim_id)
    with state.claim_locks.lock_for(claim_id):
        if claim_standing(state, claim_id)[1] != ClaimStatus.APPROVED_UNPAID:
            raise ReviewError(ReviewErrorCode.NOTHING_TO_PAY, "No approved amount is waiting to be paid on this claim.")
        return decision_out(state.approval_queue.decision_for(claim_id), state.payment_service.pay_approved(claim_id))


@router.post("/proposals/{claim_id}/reject", response_model=DecisionOut)
def reject(claim_id: str, body: RejectIn, account=Depends(current_account), state=Depends(get_state)):
    """Reject the proposal with a reason."""
    return decision_out(state.review_service.reject(claim_id, account.identity, body.reason))


@router.post("/claims/{claim_id}/reject-flagged", response_model=DecisionOut)
def reject_flagged(claim_id: str, body: RejectIn, account=Depends(current_account), state=Depends(get_state)):
    """Reject a claim under fraud check that has no proposal (manager only). Nothing is paid."""
    require_claim_access(state, account, claim_id)
    if claim_standing(state, claim_id)[1] != ClaimStatus.FRAUD_REVIEW:
        raise ReviewError(ReviewErrorCode.NOT_UNDER_FRAUD_CHECK, "This claim is not under fraud check.")
    return decision_out(state.review_service.reject_flagged(claim_id, account.identity, body.reason))
