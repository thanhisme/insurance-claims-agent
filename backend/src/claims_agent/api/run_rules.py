"""Refuse an agent run that could not change anything, before it costs a model call."""
from fastapi import HTTPException, status

from claims_agent.api.claim_standing import claim_standing
from claims_agent.dashboard.claim_status import agent_may_run

NOTHING_TO_RUN = "This claim is already decided or waits for a person, so the agent was not run"


def claim_is_open(state, claim_id):
    """Tell whether the agent could still change the claim.

    Args:
        state: the shared state (AppState).
        claim_id: an existing claim the caller may see, for example "CL-1002" (str).
    Returns:
        bool: False when the claim is closed or waits for a person.
    """
    overview, now, waiting = claim_standing(state, claim_id)
    return agent_may_run(overview, now, waiting)


def require_open_claim(state, claim_id):
    """Stop the request when the claim is closed or waits for a person.

    Args:
        state: the shared state (AppState).
        claim_id: an existing claim the caller may see, for example "CL-1002" (str).
    Raises:
        HTTPException: 409 when there is nothing left for the agent to do.
    """
    if not claim_is_open(state, claim_id):
        raise HTTPException(status.HTTP_409_CONFLICT, NOTHING_TO_RUN)
