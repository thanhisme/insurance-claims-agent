"""The route behind the operations dashboard."""
from fastapi import APIRouter, Depends

from claims_agent.api.auth import current_account, get_state
from claims_agent.api.converters import dashboard_out
from claims_agent.api.schemas import DashboardOut
from claims_agent.dashboard.summary import build_dashboard
from claims_agent.tools.clock import now_iso

router = APIRouter()


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(account=Depends(current_account), state=Depends(get_state)):
    """Give the figures over the claims this person may see."""
    return dashboard_out(build_dashboard(state.repository, state.approval_queue, state.audit_log, state.payment_service.ledger,
                                         state.review_service, state.usage_log, account.identity, now_iso()))
