"""What the system remembers about how people change the agent's proposals."""
import re
from dataclasses import dataclass
from enum import StrEnum


class HabitKind(StrEnum):
    """The kinds of reviewer habit the system can learn."""

    LABOUR_REDUCTION = "labour_reduction"  # reviewers cut the labour cost of a garage by a steady share


@dataclass(frozen=True)
class ReviewerHabit:
    """A steady way reviewers change proposals, seen on several past claims.

    Args:
        garage: the garage the habit belongs to, as written in the claims (str, not empty).
        kind: what the habit is (HabitKind).
        percent: for LABOUR_REDUCTION, the share of the labour cost that reviewers took off (int, 1 to 100).
        evidence_claims: the past claims it was seen on, for citing (tuple[str], not empty).
    """

    garage: str
    kind: HabitKind
    percent: int
    evidence_claims: tuple


def scope_for_garage(garage):
    """The key under which a garage's habits are kept, so one garage never sees another's.

    Args:
        garage: the garage name (str, not empty).
    Returns:
        str: for example "garage:minh-phat-garage".
    """
    return "garage:" + re.sub(r"[^a-z0-9]+", "-", garage.lower()).strip("-")


def describe_habit(habit):
    """A sentence that states the habit and its evidence.

    Args:
        habit: the habit (ReviewerHabit).
    Returns:
        str: the sentence, in English.
    """
    return (f"At {habit.garage}, reviewers took about {habit.percent}% off the labour cost on past claims "
            f"{', '.join(habit.evidence_claims)}.")
