"""Routes that need no sign-in."""
from fastapi import APIRouter, Depends

from claims_agent.api.auth import get_state
from claims_agent.api.schemas import AccountOut

router = APIRouter()


@router.get("/health")
def health():
    """Tell that the server is up (used by the load balancer's health check)."""
    return {"status": "ok"}


@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(state=Depends(get_state)):
    """List the accounts that can sign in, so the interface can offer a picker during development."""
    return [AccountOut(user_id=a.user_id, full_name=a.full_name, role=str(a.role)) for a in state.accounts.values()]
