"""Which tools the gate treats alike."""
from claims_agent.roles import Role
from claims_agent.tool_names import ToolName

WRITE_TOOLS = frozenset({
    ToolName.REQUEST_MORE_INFO, ToolName.SUBMIT_FOR_APPROVAL, ToolName.AUTO_APPROVE_CLAIM, ToolName.UPDATE_CLAIM_STATUS,
    ToolName.ISSUE_PAYMENT, ToolName.FLAG_FRAUD,
})  # change data, so they count toward the per-session limit (G05)

# touch one claim, so assignment matters (G04); calculate_payout, check_claim_validity and get_adjustment_suggestion are included because their results leak the claim's facts
CLAIM_SCOPED_TOOLS = frozenset({ToolName.GET_CLAIM_DETAILS, ToolName.CHECK_CLAIM_VALIDITY, ToolName.CHECK_FRAUD_SIGNALS, ToolName.GET_CUSTOMER_PROFILE,
                                ToolName.CALCULATE_PAYOUT, ToolName.GET_CLAIM_SUMMARY,
                                ToolName.GET_ADJUSTMENT_SUGGESTION}) | WRITE_TOOLS

PAYER_ROLES = frozenset({Role.SENIOR, Role.MANAGER, Role.SYSTEM})  # may call issue_payment (G01)
UNRESTRICTED_VIEW_ROLES = frozenset({Role.MANAGER, Role.SYSTEM})  # see every claim whatever the assignment (G04)
