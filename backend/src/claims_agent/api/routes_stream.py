"""The route that runs the agent and reports each step while it happens."""
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from claims_agent.api.access import require_claim_access
from claims_agent.api.auth import current_account, get_state
from claims_agent.api.routes_claims import run_agent_on_claim, run_result_out
from claims_agent.api.run_rules import require_open_claim
from claims_agent.streaming.event_callback import RunEventCallback
from claims_agent.streaming.event_stream import stream_events
from claims_agent.streaming.run_events import RunEvent, RunEventType

STARTING_TEXT = "Starting on the claim"
STREAM_MEDIA_TYPE = "text/event-stream"
STREAM_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}  # a proxy must pass each event on at once
router = APIRouter()


@router.post("/claims/{claim_id}/run-agent/stream")
def stream_agent_run(claim_id: str, account=Depends(current_account), state=Depends(get_state)):
    """Let the agent handle the claim and send what it does as server-sent events.

    A refusal (401, 403, 404, 409) is an ordinary error answer, sent before any event.
    """
    require_claim_access(state, account, claim_id)
    require_open_claim(state, claim_id)

    def work(emit):
        """Run the agent, then send the answer, the waiting proposal and the whole result."""
        emit(RunEvent(RunEventType.THINKING, {"text": STARTING_TEXT}))
        result = run_agent_on_claim(state, account, claim_id, [RunEventCallback(emit)])
        # The answer is sent only now, after the output guardrail has checked it.
        for paragraph in filter(None, (part.strip() for part in result.answer.split("\n\n"))):
            emit(RunEvent(RunEventType.TOKEN, {"text": paragraph}))
        response = run_result_out(state, claim_id, result)
        if response.proposal is not None:
            emit(RunEvent(RunEventType.AWAITING_APPROVAL, response.proposal.model_dump()))
        emit(RunEvent(RunEventType.DONE, response.model_dump()))

    return StreamingResponse(stream_events(work), media_type=STREAM_MEDIA_TYPE, headers=STREAM_HEADERS)
