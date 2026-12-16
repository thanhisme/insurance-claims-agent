"""EvidenceLog kept in Postgres."""
import json
from dataclasses import asdict

from claims_agent.run_trace.evidence import CitedClause, EvidenceRecord, RetrievedClause
from claims_agent.run_trace.usage import RunKind

INSERT_EVIDENCE = ("INSERT INTO run_evidence (occurred_at, claim_id, actor, kind, retrieved, cited) "
                   "VALUES (%s::timestamp, %s, %s, %s, %s::jsonb, %s::jsonb)")
SELECT_EVIDENCE = ("SELECT occurred_at, claim_id, actor, kind, retrieved, cited "
                   "FROM run_evidence WHERE claim_id = %s ORDER BY evidence_id")


class PostgresEvidenceLog:
    """Records are only ever added.

    Args:
        database: the connection pool (Database).
    """

    def __init__(self, database):
        self._database = database

    def record(self, record):
        """See EvidenceLog.record."""
        with self._database.connection() as connection:
            connection.execute(INSERT_EVIDENCE, (record.occurred_at, record.claim_id, record.actor, str(record.kind),
                                                 json.dumps([asdict(c) for c in record.retrieved]),
                                                 json.dumps([asdict(c) for c in record.cited])))

    def for_claim(self, claim_id):
        """See EvidenceLog.for_claim."""
        with self._database.connection() as connection:
            rows = connection.execute(SELECT_EVIDENCE, (claim_id,)).fetchall()
        return [EvidenceRecord(when.isoformat(), claim, actor, RunKind(kind),
                               tuple(RetrievedClause(**c) for c in retrieved), tuple(CitedClause(**c) for c in cited))
                for when, claim, actor, kind, retrieved, cited in rows]
