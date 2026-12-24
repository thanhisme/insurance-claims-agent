"""The audit trail: one event for every action that changes a claim."""
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class EventType(StrEnum):
    """What happened to a claim (values match claim_events.event_type in the sample data)."""

    SUBMITTED = "submitted"
    AUTO_APPROVED = "auto_approved"
    HUMAN_DECISION = "human_decision"
    PAYMENT_ISSUED = "payment_issued"
    FRAUD_FLAGGED = "fraud_flagged"
    WITHDRAWN = "withdrawn"
    INFO_REQUESTED = "info_requested"
    SUBMITTED_FOR_APPROVAL = "submitted_for_approval"
    GUARDRAIL_FLAGGED = "guardrail_flagged"


@dataclass(frozen=True)
class AuditEvent:
    """One line of the audit trail.

    Args:
        claim_id: the claim it is about, for example "CL-1005" (str).
        event_type: what happened (EventType).
        actor: account id of who or what did it, for example "A01" or "agent" (str).
        occurred_at: ISO 8601 time, for example "2026-12-16T09:30:00" (str).
        detail: short human-readable description (str).
    """

    claim_id: str
    event_type: EventType
    actor: str
    occurred_at: str
    detail: str


class AuditLog(Protocol):
    """Where audit events are written (the claim_events table in production)."""

    def record(self, event):
        """Append one event; events are never edited or deleted.

        Args:
            event: the event to store (AuditEvent).
        """

    def atomically(self):
        """Group the writes made inside a `with` block, the events included, into one all-or-nothing unit.

        Use it where a change and its audit event belong together, so a failure never stores one without the other.
        Errors that the caller handles (a lost race, a refused write) must be caught outside the block.

        Returns:
            a context manager; the block's writes are kept when it ends and dropped when it raises.
        """

    def events_for(self, claim_id):
        """Return the events of one claim.

        Args:
            claim_id: for example "CL-1005" (str).
        Returns:
            list[AuditEvent]: in the order they were recorded; empty when there are none.
        """

    def events_of_type(self, event_type):
        """Return every event of one kind, over all claims.

        Args:
            event_type: the kind (EventType).
        Returns:
            list[AuditEvent]: in the order they were recorded.
        """
