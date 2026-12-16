"""AI usage per day and the number of blocked actions, over what a person may see."""
from dataclasses import dataclass

from claims_agent.gate.tool_groups import UNRESTRICTED_VIEW_ROLES

DAYS_SHOWN = 14  # the latest days that have any run
DATE_CHARS = len("2026-12-16")


@dataclass(frozen=True)
class DayUsage:
    """What the model was used for on one day.

    Args:
        day: the date, for example "2026-12-16" (str).
        runs: runs that called the model (int >= 1).
        model_calls: calls to the model (int >= 1).
        input_tokens: tokens sent (int >= 0).
        output_tokens: tokens produced (int >= 0).
        cost_usd: list-price cost in dollars (float), None when any run of the day used a model with no known price.
    """

    day: str
    runs: int
    model_calls: int
    input_tokens: int
    output_tokens: int
    cost_usd: float


def visible_usage(records, visible_claim_ids, identity):
    """Keep the records this person may count.

    Args:
        records: every record (list[RunUsage]).
        visible_claim_ids: the claims the person may see (container of str).
        identity: the signed-in person (Identity).
    Returns:
        list[RunUsage]: records about a visible claim; records about no claim only for the person who made them,
        or for a role that sees everything.
    """
    sees_all = identity.role in UNRESTRICTED_VIEW_ROLES
    return [r for r in records
            if (r.claim_id in visible_claim_ids if r.claim_id else sees_all or r.actor == identity.user_id)]


def usage_by_day(records):
    """Add up the model's usage per day.

    Args:
        records: the records to count (list[RunUsage]); those without a model call are left out.
    Returns:
        list[DayUsage]: newest day first, at most DAYS_SHOWN.
    """
    days = {}
    for record in records:
        if record.model_calls:
            days.setdefault(record.occurred_at[:DATE_CHARS], []).append(record)
    result = []
    for day in sorted(days, reverse=True)[:DAYS_SHOWN]:
        runs = days[day]
        costs = [r.cost_usd for r in runs]
        result.append(DayUsage(day, len(runs), sum(r.model_calls for r in runs), sum(r.input_tokens for r in runs),
                               sum(r.output_tokens for r in runs), None if None in costs else sum(costs)))
    return result
