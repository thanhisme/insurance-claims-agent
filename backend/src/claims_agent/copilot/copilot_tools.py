"""The Q&A assistant's tools: they only read, and each shows no more than the signed-in person may see."""
from dataclasses import asdict, dataclass
from typing import Optional

from langchain_core.tools import StructuredTool, ToolException

from claims_agent.dashboard.claim_status import ClaimStatus
from claims_agent.dashboard.summary import build_dashboard
from claims_agent.dashboard.visible_claims import visible_claims
from claims_agent.gate.session_guard import SessionGuard
from claims_agent.gate.tool_guard import guard_tool
from claims_agent.guardrails.description_scan import DESCRIPTION_NOTE
from claims_agent.tool_names import ToolName
from claims_agent.tools.read_tools import CLAIM_NOT_FOUND_MESSAGE

LISTED_IN_REPLY = 20  # ids and queue lines the model reads; the page gets the whole list
SECONDS_PER_MINUTE, MINUTES_PER_HOUR, HOURS_PER_DAY = 60, 60, 24


@dataclass(frozen=True)
class ShownClaims:
    """A list of claims the assistant asks the page to show.

    Args:
        status: the status filtered on, None for any (ClaimStatus or None).
        fraud_flagged: only claims flagged for fraud (bool).
        claim_ids: every matching claim the person may see, in id order (tuple[str]).
    """

    status: ClaimStatus
    fraud_flagged: bool
    claim_ids: tuple


def build_copilot_tools(repository, approval_queue, audit_log, payment_ledger, review_service, usage_log, identity, now,
                        on_show, scanner=None):
    """Create the assistant's tools for one signed-in person; none of them changes data.

    Args:
        repository: claim source (ClaimRepository that is also a ClaimDirectory).
        approval_queue: waiting proposals and decisions (ApprovalQueue).
        audit_log: the audit trail (AuditLog).
        payment_ledger: issued payments (PaymentLedger).
        review_service: finds the proposals the person may decide (ReviewService).
        usage_log: what earlier runs used (UsageLog).
        identity: the signed-in person, set by code (Identity).
        now: the current time as an ISO 8601 string (str).
        on_show: receives the list to put on the page (callable taking ShownClaims).
        scanner: finds instructions and data requests in the customer's description (GuardrailScanner or None).
    Returns:
        list[StructuredTool]: get_dashboard_figures, get_claim_summary and filter_claims, each behind the gate.
    """
    def get_dashboard_figures() -> dict:
        """Read the figures on the dashboard: claims by status, how claims were decided, guardrail flags, blocked actions, AI usage per day and the approval queue.

        Returns:
            counts and rates over the claims this person may see; queue_size and longest_waiting, the proposals this
            person may decide, the one waiting longest first.
        """
        summary = build_dashboard(repository, approval_queue, audit_log, payment_ledger, review_service, usage_log, identity, now)
        decisions = summary.decisions
        return {"claims_by_status": {str(status): count for status, count in summary.status_counts.items()},
                "decided": decisions.total, "auto_approved": decisions.auto_approved,
                "approved_by_person": decisions.approved_by_person, "rejected": decisions.rejected,
                "modified_share": decisions.modified_share, "average_days_to_decision": summary.average_days_to_decision,
                "guardrail_flags": summary.guardrail_flags, "blocked_actions": summary.blocked_actions,
                "ai_usage_by_day": [asdict(day) for day in summary.usage_by_day], "queue_size": len(summary.queue),
                "longest_waiting": [{"claim_id": item.request.claim_id, "decision": str(item.request.decision),
                                     "payout_vnd": item.request.payout, "approver_role": str(item.request.approver_role),
                                     "waiting_for": _duration_text(item.waiting_seconds)}
                                    for item in summary.queue[:LISTED_IN_REPLY]]}

    def get_claim_summary(claim_id: str) -> dict:
        """Read one claim: what the customer reported, where it stands, the proposal waiting on it and the last decision.

        Args:
            claim_id: claim id, for example "CL-1002".
        """
        claim = visible_claims(repository, approval_queue, payment_ledger, identity).get(claim_id)
        if claim is None:
            raise ToolException(CLAIM_NOT_FOUND_MESSAGE)
        details = repository.get_claim(claim_id)
        flags = scanner.scan(details.get("description", "")) if scanner else ()
        if flags:
            details = {**details, "guardrail_flags": [str(flag) for flag in flags], "description_note": DESCRIPTION_NOTE}
        proposal = approval_queue.pending_for(claim_id)
        payment = payment_ledger.payment_for(claim_id)
        return {"details": details, "status": str(claim.status), "assigned_to": claim.overview.assigned_to,
                "fraud_flag": claim.overview.fraud_flag, "reported_date": claim.overview.reported_date.isoformat(),
                "waiting_proposal": asdict(proposal) if proposal else None,
                "last_decision": asdict(claim.decision) if claim.decision else None,
                "paid_vnd": payment.amount if payment else None}

    def filter_claims(status: Optional[ClaimStatus] = None, fraud_flagged: bool = False) -> dict:
        """Put a list of claims on the page. Use it when the person asks to filter, list or show claims.

        Args:
            status: only claims in this state; leave out for any state.
            fraud_flagged: true to keep only claims flagged for fraud.
        Returns:
            total: how many claims match; claim_ids: the first of them. The page shows all of them.
        """
        matching = tuple(claim_id for claim_id, claim in visible_claims(repository, approval_queue, payment_ledger, identity).items()
                         if (status is None or claim.status == status) and (not fraud_flagged or claim.overview.fraud_flag))
        on_show(ShownClaims(status, fraud_flagged, matching))
        return {"total": len(matching), "claim_ids": list(matching[:LISTED_IN_REPLY])}

    guard = SessionGuard(identity, repository)
    tools = [
        StructuredTool.from_function(get_dashboard_figures, name=ToolName.GET_DASHBOARD_FIGURES),
        StructuredTool.from_function(get_claim_summary, name=ToolName.GET_CLAIM_SUMMARY, handle_tool_error=True),
        StructuredTool.from_function(filter_claims, name=ToolName.FILTER_CLAIMS),
    ]
    return [guard_tool(tool, guard) for tool in tools]


def _duration_text(seconds):
    """Write a waiting time so the model can quote it without computing.

    Args:
        seconds: how long (int >= 0).
    Returns:
        str: the two largest units, for example "2 days 3 hours", "3 hours 5 minutes" or "4 minutes".
    """
    minutes = seconds // SECONDS_PER_MINUTE
    hours, minutes = divmod(minutes, MINUTES_PER_HOUR)
    days, hours = divmod(hours, HOURS_PER_DAY)
    if days:
        return f"{days} days {hours} hours"
    if hours:
        return f"{hours} hours {minutes} minutes"
    return f"{minutes} minutes"
