"""Where one claim stands now, read from the stores."""
from claims_agent.dashboard.claim_status import current_status


def claim_standing(state, claim_id):
    """Read one claim's state.

    Args:
        state: the shared state (AppState).
        claim_id: an existing claim, for example "CL-1002" (str).
    Returns:
        tuple: the claim's overview (ClaimOverview), its status (ClaimStatus) and whether a proposal waits (bool).
    """
    overview = next(c for c in state.repository.claim_overviews() if c.claim_id == claim_id)
    waiting = state.approval_queue.pending_for(claim_id) is not None
    paid = state.payment_service.ledger.payment_for(claim_id) is not None
    status = current_status(overview, waiting, paid, state.approval_queue.decision_for(claim_id))
    return overview, status, waiting
