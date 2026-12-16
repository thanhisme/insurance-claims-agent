"""Whether a person may look at a claim, for code that shows claims outside a tool call."""
from claims_agent.gate.models import GateRequest
from claims_agent.gate.outcomes import Outcome
from claims_agent.gate.policy_gate import check_tool_call
from claims_agent.tool_names import ToolName


def may_view_claim(identity, assigned_to):
    """Apply the assignment rule G04 to a person looking at a claim.

    Args:
        identity: the signed-in person (Identity).
        assigned_to: the claim's adjuster id, None when unassigned (str or None).
    Returns:
        bool: True when the gate would let this person read the claim.
    """
    request = GateRequest(role=identity.role, tool=ToolName.GET_CLAIM_DETAILS, user_id=identity.user_id, assigned_to=assigned_to)
    return check_tool_call(request).outcome != Outcome.DENY
