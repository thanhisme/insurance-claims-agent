"""Shared fixtures: a throw-away Postgres schema, used only when SUPABASE_DB_URL is set."""
import os
import uuid

import psycopg
import pytest

from claims_agent.storage.database import Database
from claims_agent.storage.settings import ENV_DATABASE_URL

ENV_REQUIRE_DATABASE = "CLAIMS_TEST_REQUIRE_DATABASE"  # set in CI, where a missing database is an error and not a skip
EXTENSIONS_SCHEMA = "extensions"  # Supabase keeps pgvector here; a plain Postgres has no such schema
TABLES = ("audit_events, pending_proposals, review_decisions, payments, fraud_flags, "
          "checkpoints, checkpoint_blobs, checkpoint_writes, run_usage, run_evidence")


@pytest.fixture(scope="session")
def database():
    """A Database on its own temporary schema, created once and dropped at the end of the test run.

    Returns:
        Database: with the tables created. The test is skipped when no database URL is set, and fails instead when
        CLAIMS_TEST_REQUIRE_DATABASE is set. The `extensions` schema is made
        first when it is missing, so the tests also run on a plain Postgres with pgvector installed.
    """
    url = os.environ.get(ENV_DATABASE_URL)
    if not url:
        message = f"{ENV_DATABASE_URL} is not set"
        if os.environ.get(ENV_REQUIRE_DATABASE):
            pytest.fail(message, pytrace=False)
        pytest.skip(message)
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute(f"CREATE SCHEMA IF NOT EXISTS {EXTENSIONS_SCHEMA}")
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
