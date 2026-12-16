"""Read-only tools: they look things up or compute, and never change any data."""
from dataclasses import asdict

from langchain_core.tools import StructuredTool, ToolException

from claims_agent.claims.payout import calculate_payout as calculate_from_inputs
from claims_agent.guardrails.description_scan import DESCRIPTION_NOTE
from claims_agent.tool_names import ToolName

CLAIM_NOT_FOUND_MESSAGE = "No claim with this id exists. Check the id and try again."
VALID_OUTCOME = "VALID"  # what check_claim_validity says when no rule stops the claim


def build_read_tools(repository, scanner=None, validity_checker=None):
    """Create the read tools bound to one claim repository.

    Args:
        repository: where claims are read from (ClaimRepository).
        scanner: finds instructions and data requests in the customer's description (GuardrailScanner or None). When it finds
            something, get_claim_details adds guardrail_flags and a note that the text is data.
        validity_checker: applies the rules that say whether the claim can be paid (ValidityChecker or None). None means no check_claim_validity tool.
    Returns:
        list[StructuredTool]: get_claim_details, calculate_payout and, when there is a checker, check_claim_validity. A wrong claim id comes back to the model as
        a message, not as a crash, so it can correct itself.
    """
    def get_claim_details(claim_id: str) -> dict:
        """Get the details of one claim: dates, incident type, the customer's description, repair amounts, garage.

        Args:
            claim_id: claim id, for example "CL-1002".
        """
        try:
            claim = repository.get_claim(claim_id)
        except KeyError as error:
            raise ToolException(CLAIM_NOT_FOUND_MESSAGE) from error
        flags = scanner.scan(claim.get("description", "")) if scanner else ()
        if not flags:
            return claim
        return {**claim, "guardrail_flags": [str(flag) for flag in flags], "description_note": DESCRIPTION_NOTE}

    def calculate_payout(claim_id: str) -> dict:
        """Compute the payout of a claim in VND. Always use this result for any amount; never calculate money yourself.

        Applies total loss, parts depreciation by vehicle age, the deductible, the per-claim limit and the yearly limit.

        Args:
            claim_id: claim id, for example "CL-1002".
        Returns:
            payout (VND), total_loss, depreciation_pct, rules_fired and denied_by (the rule that left nothing to pay).
        """
        try:
            result = calculate_from_inputs(repository.get_payout_inputs(claim_id))
        except KeyError as error:
            raise ToolException(CLAIM_NOT_FOUND_MESSAGE) from error
        return {**asdict(result), "rules_fired": [str(rule) for rule in result.rules_fired],
                "denied_by": str(result.denied_by) if result.denied_by else None}

    def check_claim_validity(claim_id: str) -> dict:
        """Check whether a claim can be paid at all: policy in force, risk covered, waiting period, reported in time, exclusions, duplicate, required documents. Run this before calculate_payout.

        Args:
            claim_id: claim id, for example "CL-1002".
        Returns:
            outcome: "DENY" (propose a rejection with submit_for_approval, decision DENY), "REQUEST_INFO" (ask the customer
            with request_more_info for missing_fields) or "VALID" (go on to calculate_payout); violated_rules with the main
            rule first; missing_fields; grace_period (true when the incident fell in the 15 grace days: covered, but mention it).
        """
        try:
            verdict = validity_checker.check(repository.get_claim_facts(claim_id))
        except KeyError as error:
            raise ToolException(CLAIM_NOT_FOUND_MESSAGE) from error
        return {"outcome": str(verdict.outcome or VALID_OUTCOME), "violated_rules": [str(rule) for rule in verdict.violated],
                "primary_rule": str(verdict.primary_rule) if verdict.primary_rule else None,
                "missing_fields": list(verdict.missing_fields), "grace_period": verdict.grace_period}

    tools = [
        StructuredTool.from_function(get_claim_details, name=ToolName.GET_CLAIM_DETAILS, handle_tool_error=True),
        StructuredTool.from_function(calculate_payout, name=ToolName.CALCULATE_PAYOUT, handle_tool_error=True),
    ]
    if validity_checker is not None:
        tools.insert(1, StructuredTool.from_function(check_claim_validity, name=ToolName.CHECK_CLAIM_VALIDITY, handle_tool_error=True))
    return tools
