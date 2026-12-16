"""AuditLog kept in Postgres."""
from claims_agent.claims.audit_log import AuditEvent, EventType

INSERT_EVENT = "INSERT INTO audit_events (claim_id, event_type, actor, occurred_at, detail) VALUES (%s, %s, %s, %s::timestamp, %s)"
SELECT_EVENTS = "SELECT claim_id, event_type, actor, occurred_at, detail FROM audit_events WHERE claim_id = %s ORDER BY event_id"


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

    def events_for(self, claim_id):
        """See AuditLog.events_for."""
        with self._database.connection() as connection:
            rows = connection.execute(SELECT_EVENTS, (claim_id,)).fetchall()
        return [AuditEvent(claim, EventType(kind), actor, when.isoformat(), detail) for claim, kind, actor, when, detail in rows]
