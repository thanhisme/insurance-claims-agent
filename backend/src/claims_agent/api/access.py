"""Turn the gate's view rule into HTTP errors for routes that touch one claim."""
from fastapi import HTTPException, status

from claims_agent.gate.outcomes import Outcome, Rule
from claims_agent.gate.session_guard import SessionGuard
from claims_agent.tool_names import ToolName


def require_claim_access(state, account, claim_id):
    """Stop the request unless this person may look at the claim (rule G04).

    Args:
        state: the shared state (AppState).
        account: the caller (Account).
        claim_id: the claim, for example "CL-1002" (str).
    Raises:
        HTTPException: 404 when the claim does not exist, 403 when it is assigned to someone else.
    """
    result = SessionGuard(account.identity, state.repository).authorize(ToolName.GET_CLAIM_DETAILS, claim_id)
    if result.outcome == Outcome.ALLOW:
        return
    if result.outcome == Outcome.DENY and result.rule_id == Rule.UNKNOWN_CLAIM:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Claim not found")
    raise HTTPException(status.HTTP_403_FORBIDDEN, "This claim is assigned to someone else")


def can_see_claim(state, account, claim_id):
    """Tell whether this person may look at the claim, without raising.

    Args:
        state: the shared state (AppState).
        account: the caller (Account).
        claim_id: the claim (str).
    Returns:
        bool: True when the gate allows reading it.
    """
    result = SessionGuard(account.identity, state.repository).authorize(ToolName.GET_CLAIM_DETAILS, claim_id)
    return result.outcome == Outcome.ALLOW
