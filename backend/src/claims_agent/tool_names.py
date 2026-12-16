"""Names of the agent's tools, so no code compares against a bare string."""
from enum import StrEnum


class ToolName(StrEnum):
    """Every tool the claim agent or the Q&A assistant can call (docs/business-requirements.md lists the agent's)."""

    SEARCH_POLICY = "search_policy"
    SEARCH_PAST_CLAIMS = "search_past_claims"
    GET_CLAIM_DETAILS = "get_claim_details"
    GET_CUSTOMER_PROFILE = "get_customer_profile"
    CHECK_CLAIM_VALIDITY = "check_claim_validity"
    CHECK_FRAUD_SIGNALS = "check_fraud_signals"
    CALCULATE_PAYOUT = "calculate_payout"
    GET_ADJUSTMENT_SUGGESTION = "get_adjustment_suggestion"
    REQUEST_MORE_INFO = "request_more_info"
    SUBMIT_FOR_APPROVAL = "submit_for_approval"
    AUTO_APPROVE_CLAIM = "auto_approve_claim"
    UPDATE_CLAIM_STATUS = "update_claim_status"
    ISSUE_PAYMENT = "issue_payment"
    FLAG_FRAUD = "flag_fraud"
    GET_DASHBOARD_FIGURES = "get_dashboard_figures"  # these three only read, for the Q&A assistant
    GET_CLAIM_SUMMARY = "get_claim_summary"
    FILTER_CLAIMS = "filter_claims"
