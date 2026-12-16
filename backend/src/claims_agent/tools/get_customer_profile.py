"""get_customer_profile: who the customer of a claim is and how their earlier claims ended, with personal data masked."""
from dataclasses import asdict

from langchain_core.tools import StructuredTool, ToolException

from claims_agent.gate.redaction import redact_customer_profile
from claims_agent.tool_names import ToolName

CLAIM_NOT_FOUND_MESSAGE = "No claim with this id exists. Check the id and try again."


def build_get_customer_profile_tool(repository):
    """Create get_customer_profile.

    The customer is taken from the claim, never named by the model, so another customer's data cannot be asked for. Phone and
    national ID are masked here as well as by the gate (G06), so the tool cannot leak them even without the gate.

    Args:
        repository: where the customer and their claims are read from (ClaimRepository).
    Returns:
        StructuredTool: the tool. It still has to be wrapped by guard_tool.
    """
    def get_customer_profile(claim_id: str) -> dict:
        """Get the customer behind a claim and the history of their other claims: how many were paid, rejected or sent to fraud
        review. Phone and national ID are masked. Use it when the history of the customer matters or someone asks about it.

        Args:
            claim_id: claim id, for example "CL-1002".
        """
        try:
            profile = repository.get_customer_profile(claim_id)
        except KeyError as error:
            raise ToolException(CLAIM_NOT_FOUND_MESSAGE) from error
        return redact_customer_profile(asdict(profile))

    return StructuredTool.from_function(get_customer_profile, name=ToolName.GET_CUSTOMER_PROFILE, handle_tool_error=True)
