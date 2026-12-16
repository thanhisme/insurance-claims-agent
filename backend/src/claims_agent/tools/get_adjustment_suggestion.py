"""get_adjustment_suggestion: what past reviewers changed at this claim's garage, as a suggestion apart from the payout."""
from langchain_core.tools import StructuredTool, ToolException

from claims_agent.memory.adjustment_suggestion import NO_HABIT_REASON, SEPARATE_NOTE, adjustment_suggestion
from claims_agent.tool_names import ToolName

CLAIM_NOT_FOUND_MESSAGE = "No claim with this id exists. Check the id and try again."


def build_get_adjustment_suggestion_tool(habit_memory, repository):
    """Create get_adjustment_suggestion. It only reads, and the garage is taken from the claim.

    Args:
        habit_memory: where habits are kept (HabitMemory).
        repository: claim source (ClaimRepository).
    Returns:
        StructuredTool: the tool.
    """
    def get_adjustment_suggestion(claim_id: str) -> dict:
        """Check whether reviewers have a steady habit of changing proposals for this claim's garage, for example taking
        a share off the labour cost. The answer is a suggestion with its reason and the past claims it rests on.
        It never replaces the payout of calculate_payout.

        Args:
            claim_id: claim id, for example "CL-1002".
        Returns:
            claim_id, suggestion (null when no habit applies, else percent, reduction, payout_after_reduction, reason and
            evidence_claims) and note.
        """
        try:
            suggestion = adjustment_suggestion(habit_memory, repository, claim_id)
        except KeyError as error:
            raise ToolException(CLAIM_NOT_FOUND_MESSAGE) from error
        return {"claim_id": claim_id, "suggestion": suggestion, "note": SEPARATE_NOTE if suggestion else NO_HABIT_REASON}

    return StructuredTool.from_function(get_adjustment_suggestion, name=ToolName.GET_ADJUSTMENT_SUGGESTION, handle_tool_error=True)
