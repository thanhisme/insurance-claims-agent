"""Refuse an agent run that could not change anything, before it costs a model call."""
from fastapi import HTTPException, status

from claims_agent.dashboard.claim_status import agent_may_run, current_status

NOTHING_TO_RUN = "This claim is already decided or waits for a person, so the agent was not run"


def require_open_claim(state, claim_id):
    """Stop the request when the claim is closed or waits for a person.

    Args:
        state: the shared state (AppState).
        claim_id: an existing claim the caller may see, for example "CL-1002" (str).
    Raises:
        HTTPException: 409 when there is nothing left for the agent to do.
    """
    overview = next(c for c in state.repository.claim_overviews() if c.claim_id == claim_id)
    waiting = state.approval_queue.pending_for(claim_id) is not None
    paid = state.payment_service.ledger.payment_for(claim_id) is not None
    now = current_status(overview, waiting, paid, state.approval_queue.decision_for(claim_id))
    if not agent_may_run(overview, now, waiting):
        raise HTTPException(status.HTTP_409_CONFLICT, NOTHING_TO_RUN)
