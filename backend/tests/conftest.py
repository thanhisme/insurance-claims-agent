"""Shared fixtures: a throw-away Postgres schema, used only when SUPABASE_DB_URL is set."""
import os
import uuid

import pytest

from claims_agent.storage.database import Database
from claims_agent.storage.settings import ENV_DATABASE_URL

TABLES = ("audit_events, pending_proposals, review_decisions, payments, fraud_flags, "
          "checkpoints, checkpoint_blobs, checkpoint_writes, run_usage, run_evidence")


@pytest.fixture(scope="session")
def database():
    """A Database on its own temporary schema, created once and dropped at the end of the test run.

    Returns:
        Database: with the tables created. The test is skipped when no database URL is set.
    """
    url = os.environ.get(ENV_DATABASE_URL)
    if not url:
        pytest.skip(f"{ENV_DATABASE_URL} is not set")
    db = Database(url, f"test_{uuid.uuid4().hex[:8]}")
    db.apply_schema()
    yield db
    db.drop_schema()
    db.close()


@pytest.fixture
def clean_database(database):
    """The test database with every table emptied, so a test starts from nothing.

    Returns:
        Database: the same pool as `database`.
    """
    database.checkpointer()  # makes sure the checkpoint tables exist before they are emptied
    with database.connection() as connection:
        connection.execute(f"TRUNCATE {TABLES} RESTART IDENTITY")
    return database
