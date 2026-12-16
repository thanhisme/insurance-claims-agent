"""The route of the read-only Q&A assistant."""
from fastapi import APIRouter, Depends

from claims_agent.api.access import require_claim_access
from claims_agent.api.auth import current_account, get_state
from claims_agent.api.routes_claims import trace_summary_out
from claims_agent.api.schemas import CopilotQuestionIn, CopilotReplyOut, ShownClaimsOut
from claims_agent.copilot.ask_copilot import ask_copilot
from claims_agent.run_trace.usage import RunKind
from claims_agent.run_trace.usage_recording import recording_usage
from claims_agent.tools.clock import now_iso

router = APIRouter()


@router.post("/copilot/ask", response_model=CopilotReplyOut)
def ask(body: CopilotQuestionIn, account=Depends(current_account), state=Depends(get_state)):
    """Answer a question with what this person may see; nothing is changed.

    The claim open on the page is checked like any other claim (403, 404) before the model hears of it.
    """
    if body.claim_id:
        require_claim_access(state, account, body.claim_id)
    with recording_usage(state.usage_log, RunKind.ASSISTANT, account.identity.user_id) as usage:
        reply = ask_copilot(state.model_factory(), state.repository, state.approval_queue, state.audit_log,
                            state.payment_service.ledger, state.review_service, state.usage_log, account.identity, now_iso(),
                            body.question, body.view, body.claim_id, state.scanner, state.rails, state.run_limits,
                            [*state.trace_callbacks(), usage])
    shown = reply.shown and ShownClaimsOut(status=str(reply.shown.status) if reply.shown.status else None,
                                           fraud_flagged=reply.shown.fraud_flagged, claim_ids=list(reply.shown.claim_ids))
    return CopilotReplyOut(answer=reply.answer, shown_claims=shown, tool_names=list(reply.tool_names),
                           stop_reason=reply.stop_reason, trace=trace_summary_out(reply.trace))
