"""Gathers the dashboard figures for one person, counting only the claims that person may see."""
from collections import Counter
from dataclasses import dataclass
from datetime import datetime

from claims_agent.claims.audit_log import EventType
from claims_agent.dashboard.claim_status import ClaimStatus
from claims_agent.dashboard.decision_figures import DecisionFigures, count_decisions, kind_of_past, kind_of_review
from claims_agent.dashboard.usage_figures import usage_by_day, visible_usage
from claims_agent.dashboard.visible_claims import visible_claims


@dataclass(frozen=True)
class WaitingProposal:
    """A proposal in the person's queue.

    Args:
        request: the proposal (ApprovalRequest).
        waiting_seconds: time since it was submitted (int >= 0).
    """

    request: object
    waiting_seconds: int


@dataclass(frozen=True)
class DashboardSummary:
    """Everything the dashboard shows.

    Args:
        status_counts: every ClaimStatus with its number of claims (dict).
        decisions: how claims were decided, past and present (DecisionFigures).
        average_days_to_decision: from report to decision over the past decisions, None without any (float or None).
        guardrail_flags: times the text scan flagged an instruction or data request (int).
        queue: proposals this person may decide, longest waiting first (list[WaitingProposal]).
        blocked_actions: tool calls and payments the gate stopped (int).
        usage_by_day: the model's usage per day, newest first (list[DayUsage]).
    """

    status_counts: dict
    decisions: DecisionFigures
    average_days_to_decision: float
    guardrail_flags: int
    queue: list
    blocked_actions: int
    usage_by_day: list


def build_dashboard(repository, approval_queue, audit_log, payment_ledger, review_service, usage_log, identity, now):
    """Compute the figures with one read per store, whatever the number of claims.

    Args:
        repository: claim source (ClaimRepository).
        approval_queue: waiting proposals and decisions (ApprovalQueue).
        audit_log: the audit trail (AuditLog).
        payment_ledger: issued payments (PaymentLedger).
        review_service: finds the proposals the person may decide (ReviewService).
        usage_log: what each run used (UsageLog).
        identity: the signed-in person (Identity).
        now: the current time as an ISO 8601 string (str).
    Returns:
        DashboardSummary: the figures.
    """
    claims = visible_claims(repository, approval_queue, payment_ledger, identity)
    reviews = [claim.decision for claim in claims.values() if claim.decision]
    past = [d for d in repository.past_decisions() if d.claim_id in claims]

    statuses = Counter(claim.status for claim in claims.values())
    kinds = [kind_of_past(d) for d in past] + [kind for d in reviews if (kind := kind_of_review(d))]
    days = [(d.decided_on - claims[d.claim_id].overview.reported_date).days for d in past]
    flags = sum(1 for e in audit_log.events_of_type(EventType.GUARDRAIL_FLAGGED) if e.claim_id in claims)
    usage = visible_usage(usage_log.all_usage(), claims, identity)
    current = datetime.fromisoformat(now)
    queue = [WaitingProposal(r, max(0, int((current - datetime.fromisoformat(r.submitted_at)).total_seconds())))
             for r in review_service.list_pending(identity)]
    return DashboardSummary({status: statuses[status] for status in ClaimStatus}, count_decisions(kinds),
                            sum(days) / len(days) if days else None, flags,
                            sorted(queue, key=lambda item: item.waiting_seconds, reverse=True),
                            sum(r.blocked_calls for r in usage), usage_by_day(usage))
