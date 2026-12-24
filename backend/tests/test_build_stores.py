"""Choosing the set of stores: all in memory, or all in Postgres."""
import os
import uuid
from pathlib import Path

import pytest

from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.claims.in_memory_payment_ledger import InMemoryPaymentLedger
from claims_agent.run_trace.in_memory_evidence_log import InMemoryEvidenceLog
from claims_agent.run_trace.in_memory_usage_log import InMemoryUsageLog
from claims_agent.storage.postgres_approval_queue import PostgresApprovalQueue
from claims_agent.storage.postgres_audit_log import PostgresAuditLog
from claims_agent.storage.postgres_evidence_log import PostgresEvidenceLog
from claims_agent.storage.postgres_payment_ledger import PostgresPaymentLedger
from claims_agent.storage.postgres_usage_log import PostgresUsageLog
from claims_agent.storage.settings import ENV_DATABASE_URL, StorageBackend, StorageSettings
from claims_agent.storage.stores import build_stores

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "csv"


def test_the_memory_backend_gives_in_memory_stores_and_no_database():
    stores = build_stores(StorageSettings(backend=StorageBackend.MEMORY), DATA_DIR)
    assert stores.database is None
    assert isinstance(stores.audit_log, InMemoryAuditLog) and isinstance(stores.approval_queue, InMemoryApprovalQueue)
    assert isinstance(stores.payment_ledger, InMemoryPaymentLedger) and isinstance(stores.usage_log, InMemoryUsageLog)
    assert isinstance(stores.evidence_log, InMemoryEvidenceLog) and stores.checkpointer is not None


def test_two_memory_sets_share_nothing():
    first = build_stores(StorageSettings(), DATA_DIR)
    second = build_stores(StorageSettings(), DATA_DIR)
    assert first.audit_log is not second.audit_log and first.approval_queue is not second.approval_queue


def test_a_missing_data_folder_stops_the_build(tmp_path):
    with pytest.raises(FileNotFoundError):
        build_stores(StorageSettings(), tmp_path / "nothing-here")


def test_the_postgres_backend_gives_postgres_stores_in_a_schema_it_creates(database):
    schema = f"test_{uuid.uuid4().hex[:8]}"
    stores = build_stores(StorageSettings(StorageBackend.POSTGRES, os.environ[ENV_DATABASE_URL], schema), DATA_DIR)
    try:
        assert stores.database.schema == schema
        assert isinstance(stores.audit_log, PostgresAuditLog) and isinstance(stores.approval_queue, PostgresApprovalQueue)
        assert isinstance(stores.payment_ledger, PostgresPaymentLedger) and isinstance(stores.usage_log, PostgresUsageLog)
        assert isinstance(stores.evidence_log, PostgresEvidenceLog)
        with stores.database.connection() as connection:
            tables = {row[0] for row in connection.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = %s", (schema,))}
        assert {"audit_events", "pending_proposals", "review_decisions", "payments", "fraud_flags", "run_usage", "run_evidence"} <= tables
    finally:
        stores.database.drop_schema()
        stores.database.close()


def test_a_fraud_flag_set_through_the_postgres_set_is_kept_in_the_database(database):
    schema = f"test_{uuid.uuid4().hex[:8]}"
    stores = build_stores(StorageSettings(StorageBackend.POSTGRES, os.environ[ENV_DATABASE_URL], schema), DATA_DIR)
    try:
        stores.repository.set_fraud_flag("CL-1002")
        with stores.database.connection() as connection:
            assert connection.execute("SELECT count(*) FROM fraud_flags").fetchone()[0] == 1
    finally:
        stores.database.drop_schema()
        stores.database.close()
