"""The adjustment suggestion for a claim: what past reviewers did at this garage, worked out by code and kept apart from the payout."""
from claims_agent.claims.payout import calculate_payout
from claims_agent.memory.habits import HabitKind

NO_HABIT_REASON = "No steady reviewer pattern is known for this garage."
SEPARATE_NOTE = ("This is a suggestion from past reviews. It does not change the payout from calculate_payout, "
                 "which stays the proposed amount; show it to the reviewer separately.")


def adjustment_suggestion(habit_memory, repository, claim_id):
    """Work out what past reviewers would likely change on this claim.

    The garage comes from the claim, not from the caller, so a caller cannot ask for another garage's habits. The money
    is computed here from the claim's own labour cost; the payout of the claim is not touched.

    Args:
        habit_memory: where habits are kept (HabitMemory).
        repository: claim source (ClaimRepository).
        claim_id: the claim, for example "CL-1002" (str).
    Returns:
        dict or None: None when no habit applies. Otherwise kind, percent, reduction (VND), payout_after_reduction (VND),
        reason (str) and evidence_claims (list[str], the past claims it rests on).
    Raises:
        KeyError: if the claim does not exist.
    """
    garage = repository.get_claim(claim_id)["repair_garage"]
    habits = [h for h in habit_memory.recall(garage) if h.kind == HabitKind.LABOUR_REDUCTION] if garage else []
    if not habits:
        return None
    habit = habits[0]
    inputs = repository.get_payout_inputs(claim_id)
    reduction = round(inputs.labor_amount * habit.percent / 100)
    payout = calculate_payout(inputs).payout
    return {"kind": str(habit.kind), "percent": habit.percent, "reduction": min(reduction, payout),
            "payout_after_reduction": max(payout - reduction, 0),
            "reason": f"Reviewers took about {habit.percent}% off the labour cost of {habit.garage} on past claims "
                      f"{', '.join(habit.evidence_claims)}.",
            "evidence_claims": list(habit.evidence_claims)}


def suggestion_sentence(suggestion):
    """A line for the reviewer that states the suggestion and says it was not applied.

    Args:
        suggestion: what adjustment_suggestion returned (dict, not None).
    Returns:
        str: one sentence.
    """
    return (f"Suggestion from past reviews (not applied): reduce the labour cost by {suggestion['percent']}%, about "
            f"{suggestion['reduction']:,} VND, giving {suggestion['payout_after_reduction']:,} VND. {suggestion['reason']}")
