"""Which tools the gate treats alike."""
from claims_agent.roles import Role
from claims_agent.tool_names import ToolName

WRITE_TOOLS = frozenset({
    ToolName.REQUEST_MORE_INFO, ToolName.SUBMIT_FOR_APPROVAL, ToolName.UPDATE_CLAIM_STATUS,
    ToolName.ISSUE_PAYMENT, ToolName.FLAG_FRAUD,
})  # change data, so they count toward the per-session limit (G05)

CLAIM_SCOPED_TOOLS = frozenset({ToolName.GET_CLAIM_DETAILS}) | WRITE_TOOLS  # touch one claim, so assignment matters (G04)

PAYER_ROLES = frozenset({Role.SENIOR, Role.MANAGER, Role.SYSTEM})  # may call issue_payment (G01)
UNRESTRICTED_VIEW_ROLES = frozenset({Role.MANAGER, Role.SYSTEM})  # see every claim whatever the assignment (G04)
