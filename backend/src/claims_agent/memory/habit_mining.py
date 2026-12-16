"""Finds steady reviewer habits in past modifications. Pure arithmetic, so every figure can be checked."""
import statistics
from collections import defaultdict

from claims_agent.memory.habits import HabitKind, ReviewerHabit

MIN_EVIDENCE_CLAIMS = 3  # fewer cases are an anecdote, not a habit
MAX_SPREAD_POINTS = 2.0  # the cut may differ by this many percentage points between claims and still be one habit


def mine_labour_reduction_habits(modifications):
    """Find the garages where reviewers keep taking about the same share off the labour cost.

    The share of one claim is (proposed - final) divided by its labour cost. A garage has a habit when at least
    MIN_EVIDENCE_CLAIMS claims were cut and their shares lie within MAX_SPREAD_POINTS of each other.

    Args:
        modifications: past lowered proposals (iterable[PastModification]).
    Returns:
        list[ReviewerHabit]: one per garage with a habit; the percent is the median share, rounded; garages in name order.
    """
    shares_by_garage = defaultdict(list)
    for m in modifications:
        shares_by_garage[m.garage].append((m.claim_id, 100.0 * (m.proposed_payout - m.final_payout) / m.labour_amount))
    habits = []
    for garage in sorted(shares_by_garage):
        cases = shares_by_garage[garage]
        shares = [share for _, share in cases]
        if len(cases) >= MIN_EVIDENCE_CLAIMS and max(shares) - min(shares) <= MAX_SPREAD_POINTS and statistics.median(shares) >= 1:
            habits.append(ReviewerHabit(garage, HabitKind.LABOUR_REDUCTION, round(statistics.median(shares)),
                                        tuple(claim_id for claim_id, _ in cases)))
    return habits
