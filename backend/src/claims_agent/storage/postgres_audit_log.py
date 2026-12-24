"""AuditLog kept in Postgres."""
from claims_agent.claims.audit_log import AuditEvent, EventType

INSERT_EVENT = "INSERT INTO audit_events (claim_id, event_type, actor, occurred_at, detail) VALUES (%s, %s, %s, %s::timestamp, %s)"
SELECT_EVENTS = "SELECT claim_id, event_type, actor, occurred_at, detail FROM audit_events WHERE claim_id = %s ORDER BY event_id"
SELECT_EVENTS_OF_TYPE = "SELECT claim_id, event_type, actor, occurred_at, detail FROM audit_events WHERE event_type = %s ORDER BY event_id"


class PostgresAuditLog:
    """Events are only ever added, never changed or deleted.

    Args:
        database: the connection pool (Database).
    """

    def __init__(self, database):
        self._database = database

    def record(self, event):
        """See AuditLog.record."""
        with self._database.connection() as connection:
            connection.execute(INSERT_EVENT, (event.claim_id, str(event.event_type), event.actor, event.occurred_at, event.detail))

    def atomically(self):
        """See AuditLog.atomically. Every store of this database joins the transaction."""
        return self._database.transaction()

    def events_for(self, claim_id):
        """See AuditLog.events_for."""
        with self._database.connection() as connection:
            rows = connection.execute(SELECT_EVENTS, (claim_id,)).fetchall()
        return [_to_event(row) for row in rows]

    def events_of_type(self, event_type):
        """See AuditLog.events_of_type."""
        with self._database.connection() as connection:
            rows = connection.execute(SELECT_EVENTS_OF_TYPE, (str(event_type),)).fetchall()
        return [_to_event(row) for row in rows]


def _to_event(row):
    """Turn an audit_events row into an AuditEvent.

    Args:
        row: claim_id, event_type, actor, occurred_at, detail (tuple).
    Returns:
        AuditEvent: with the time as an ISO string.
    """
    claim, kind, actor, when, detail = row
    return AuditEvent(claim, EventType(kind), actor, when.isoformat(), detail)
