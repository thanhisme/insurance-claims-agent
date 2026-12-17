"""The only route a customer uses: where their own claims stand. It changes nothing."""
from fastapi import APIRouter, Depends, HTTPException, status

from claims_agent.api.auth import NOT_A_CUSTOMER, current_customer_id, get_state
from claims_agent.api.schemas import MyClaimOut, MyClaimsOut
from claims_agent.claims.customer_status import customer_claim_statuses

router = APIRouter()


@router.get("/my/claims", response_model=MyClaimsOut)
def my_claims(customer_id=Depends(current_customer_id), state=Depends(get_state)):
    """List the calling customer's claims with their status and the amount paid."""
    try:
        record = state.repository.get_customer_claims(customer_id)
    except KeyError:
        raise HTTPException(status.HTTP_403_FORBIDDEN, NOT_A_CUSTOMER) from None
    statuses = customer_claim_statuses(record.claims, state.repository, state.approval_queue, state.payment_service.ledger)
    return MyClaimsOut(full_name=record.full_name, claims=[
        MyClaimOut(claim_id=item.claim.claim_id, incident_date=item.claim.incident_date,
                   reported_date=item.claim.reported_date, incident_type=item.claim.incident_type,
                   status=item.status, paid_amount=item.paid_amount)
        for item in statuses])
