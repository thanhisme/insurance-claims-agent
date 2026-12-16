"""Routes about claims: list, run the agent, read the audit trail."""
from fastapi import APIRouter, Depends

from claims_agent.api.access import can_see_claim, require_claim_access
from claims_agent.api.auth import current_account, get_state
from claims_agent.api.converters import proposal_out
from claims_agent.api.schemas import ClaimSummaryOut, EventOut, RunResultOut, ToolCallOut
from claims_agent.agent.claim_session import run_claim_agent

router = APIRouter()


@router.get("/claims", response_model=list[ClaimSummaryOut])
def list_claims(account=Depends(current_account), state=Depends(get_state)):
    """List the submitted claims this person may see."""
    return [ClaimSummaryOut(claim_id=c["claim_id"], incident_type=c["incident_type"], description=c["description"],
                            repair_quote_amount=int(c["repair_quote_amount"]))
            for c in state.repository.list_submitted_claims() if can_see_claim(state, account, c["claim_id"])]


@router.post("/claims/{claim_id}/run-agent", response_model=RunResultOut)
def run_agent(claim_id: str, account=Depends(current_account), state=Depends(get_state)):
    """Let the agent handle the claim for this person. May take several seconds because it calls the model."""
    require_claim_access(state, account, claim_id)
    result = run_claim_agent(state.model_factory(), state.repository, state.audit_log, state.approval_queue,
                             account.identity, claim_id, state.trace_callbacks(), state.run_limits)
    return RunResultOut(answer=result.answer, proposal=proposal_out(state.approval_queue.pending_for(claim_id)),
                        stop_reason=result.stop_reason,
                        tool_calls=[ToolCallOut(name=str(c.name), arguments=c.arguments, output=c.output) for c in result.tool_calls])


@router.get("/claims/{claim_id}/events", response_model=list[EventOut])
def claim_events(claim_id: str, account=Depends(current_account), state=Depends(get_state)):
    """Show the audit trail of a claim this person may see."""
    require_claim_access(state, account, claim_id)
    return [EventOut(event_type=str(e.event_type), actor=e.actor, occurred_at=e.occurred_at, detail=e.detail)
            for e in state.audit_log.events_for(claim_id)]
