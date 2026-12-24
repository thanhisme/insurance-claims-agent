"""AuditLog that keeps events in a list, for development and tests."""
from contextlib import nullcontext


class InMemoryAuditLog:
    """Stores events in the order they were recorded."""

    def __init__(self):
        self.events = []

    def record(self, event):
        """See AuditLog.record."""
        self.events.append(event)

    def atomically(self):
        """See AuditLog.atomically. Memory cannot lose a connection, so the block is just run."""
        return nullcontext()

    def events_for(self, claim_id):
        """Return the events of one claim.

        Args:
            claim_id: for example "CL-1005" (str).
        Returns:
            list[AuditEvent]: in the order they were recorded; empty when there are none.
        """
        return [event for event in self.events if event.claim_id == claim_id]

    def events_of_type(self, event_type):
        """See AuditLog.events_of_type."""
        return [event for event in self.events if event.event_type == event_type]
