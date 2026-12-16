"""Builds the set of stores for the chosen storage backend."""
from dataclasses import dataclass
from typing import Optional

from langgraph.checkpoint.memory import InMemorySaver

from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.claims.in_memory_fraud_flags import InMemoryFraudFlags
from claims_agent.claims.in_memory_payment_ledger import InMemoryPaymentLedger
from claims_agent.run_trace.in_memory_evidence_log import InMemoryEvidenceLog
from claims_agent.run_trace.in_memory_usage_log import InMemoryUsageLog
from claims_agent.storage.database import Database
from claims_agent.storage.postgres_approval_queue import PostgresApprovalQueue
from claims_agent.storage.postgres_audit_log import PostgresAuditLog
from claims_agent.storage.postgres_evidence_log import PostgresEvidenceLog
from claims_agent.storage.postgres_fraud_flags import PostgresFraudFlags
from claims_agent.storage.postgres_payment_ledger import PostgresPaymentLedger
from claims_agent.storage.postgres_usage_log import PostgresUsageLog
from claims_agent.storage.settings import StorageBackend


@dataclass
class Stores:
    """Everything the system writes to, plus the claim source.

    Args:
        repository: the claims (a ClaimRepository that is also a ClaimDirectory and a ClaimWriter).
        audit_log: the audit trail (AuditLog).
        approval_queue: waiting proposals and decisions (ApprovalQueue).
        payment_ledger: payments (PaymentLedger).
        checkpointer: where each claim's conversation is kept (a LangGraph checkpoint saver).
        usage_log: what each run used (UsageLog).
        evidence_log: the clauses each claim run relied on (EvidenceLog).
        database: the connection pool, None for the in-memory backend (Database or None).
    """

    repository: object
    audit_log: object
    approval_queue: object
    payment_ledger: object
    checkpointer: object
    usage_log: object
    evidence_log: object
    database: Optional[Database] = None


def build_stores(settings, data_dir):
    """Create the stores for the chosen backend. Claims themselves are still read from the sample CSV tables.

    Args:
        settings: which backend to use (StorageSettings).
        data_dir: folder with the sample CSV tables (Path or str).
    Returns:
        Stores: for POSTGRES the schema and tables are created if missing, so a fresh database works at once.
    Raises:
        FileNotFoundError: if a CSV table is missing.
        psycopg_pool.PoolTimeout: if the database cannot be reached.
    """
    if settings.backend == StorageBackend.MEMORY:
        return Stores(CsvClaimRepository(data_dir, InMemoryFraudFlags()), InMemoryAuditLog(), InMemoryApprovalQueue(),
                      InMemoryPaymentLedger(), InMemorySaver(), InMemoryUsageLog(), InMemoryEvidenceLog())
    database = Database(settings.database_url, settings.schema)
    database.apply_schema()
    return Stores(CsvClaimRepository(data_dir, PostgresFraudFlags(database)), PostgresAuditLog(database),
                  PostgresApprovalQueue(database), PostgresPaymentLedger(database),
                  database.checkpointer(), PostgresUsageLog(database), PostgresEvidenceLog(database), database)
