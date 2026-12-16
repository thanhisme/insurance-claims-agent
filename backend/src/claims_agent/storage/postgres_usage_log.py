"""UsageLog kept in Postgres."""
from claims_agent.run_trace.usage import RunKind, RunUsage

INSERT_USAGE = ("INSERT INTO run_usage (occurred_at, kind, claim_id, actor, model_calls, input_tokens, output_tokens, cost_usd, blocked_calls) "
                "VALUES (%s::timestamp, %s, %s, %s, %s, %s, %s, %s, %s)")
SELECT_USAGE = ("SELECT occurred_at, kind, claim_id, actor, model_calls, input_tokens, output_tokens, cost_usd, blocked_calls "
                "FROM run_usage ORDER BY usage_id")


class PostgresUsageLog:
    """Records are only ever added.

    Args:
        database: the connection pool (Database).
    """

    def __init__(self, database):
        self._database = database

    def record(self, usage):
        """See UsageLog.record."""
        with self._database.connection() as connection:
            connection.execute(INSERT_USAGE, (usage.occurred_at, str(usage.kind), usage.claim_id, usage.actor, usage.model_calls,
                                              usage.input_tokens, usage.output_tokens, usage.cost_usd, usage.blocked_calls))

    def all_usage(self):
        """See UsageLog.all_usage."""
        with self._database.connection() as connection:
            rows = connection.execute(SELECT_USAGE).fetchall()
        return [RunUsage(when.isoformat(), RunKind(kind), claim, actor, calls, sent, produced, cost, blocked)
                for when, kind, claim, actor, calls, sent, produced, cost, blocked in rows]
