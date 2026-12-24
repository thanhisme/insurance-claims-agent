"""Starting the API from environment variables, the way uvicorn does, for memory and for Postgres."""
import os
import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from claims_agent.api.app import create_app
from claims_agent.api.main import ENV_DATA_DIR, create_default_app
from claims_agent.storage.settings import ENV_DATABASE_URL

DATABASE_URL = os.environ.get(ENV_DATABASE_URL)  # read at collection time, before any test clears the environment
SETTING_PREFIXES = ("CLAIMS_", "SUPABASE_", "OPENROUTER_", "GEMINI_", "ANTHROPIC_", "LANGFUSE_")  # what a developer's shell may hold
FREE_AND_LOCAL = {"CLAIMS_SIGN_IN": "header", "CLAIMS_EMBEDDING_PROVIDER": "hashing", "CLAIMS_MEMORY": "local", "CLAIMS_NEMO_RAILS": "off"}


@pytest.fixture
def clean_environment(monkeypatch):
    """Remove every setting of the app from the environment, so a test starts from the defaults.

    Args:
        monkeypatch: pytest's patch helper.
    Returns:
        monkeypatch: to set what the test needs; everything is put back after the test.
    """
    for name in [name for name in os.environ if name.startswith(SETTING_PREFIXES)]:
        monkeypatch.delenv(name)
    return monkeypatch


def set_environment(monkeypatch, values):
    """Set several variables at once.

    Args:
        monkeypatch: pytest's patch helper.
        values: variable names and values (dict[str, str]).
    """
    for name, value in values.items():
        monkeypatch.setenv(name, value)


def test_the_app_starts_in_memory_from_the_defaults_and_answers_health(clean_environment):
    set_environment(clean_environment, FREE_AND_LOCAL)
    app = create_default_app()
    assert app.state.claims.database is None and app.state.claims.rails is None
    client = TestClient(app)
    assert client.get("/health").json() == {"status": "ok"}
    assert {"A01", "A03", "A06"} <= {account["user_id"] for account in client.get("/accounts").json()}


def test_the_nemo_rails_are_built_unless_they_are_turned_off(clean_environment):
    set_environment(clean_environment, {**FREE_AND_LOCAL, "CLAIMS_NEMO_RAILS": "on"})
    assert create_default_app().state.claims.rails is not None


def test_sign_in_with_supabase_is_the_default_and_refuses_a_call_without_a_token(clean_environment):
    set_environment(clean_environment, {**FREE_AND_LOCAL, "CLAIMS_SIGN_IN": "supabase", "SUPABASE_URL": "https://project.supabase.co"})
    client = TestClient(create_default_app())
    assert client.get("/health").status_code == 200
    assert client.get("/claims").status_code == 401
    assert client.get("/accounts").status_code != 200  # the account list is for header mode only


def test_a_forgotten_sign_in_setting_does_not_leave_the_api_open(clean_environment):
    set_environment(clean_environment, {key: value for key, value in FREE_AND_LOCAL.items() if key != "CLAIMS_SIGN_IN"})
    with pytest.raises(ValueError, match="SUPABASE_URL"):
        create_default_app()


@pytest.mark.parametrize("setting", [{"CLAIMS_RUN_MAX_MODEL_CALLS": "many"}, {"CLAIMS_RUN_MAX_MODEL_CALLS": "0"},
                                      {"CLAIMS_STORAGE": "postgres"}, {"CLAIMS_STORAGE": "somewhere"}, {"CLAIMS_LLM_MAX_RETRIES": "x"}])
def test_a_bad_setting_stops_the_start_with_a_clear_error(clean_environment, setting):
    set_environment(clean_environment, {**FREE_AND_LOCAL, **setting})
    with pytest.raises(ValueError):
        create_default_app()


def test_a_missing_data_folder_stops_the_start(clean_environment, tmp_path):
    set_environment(clean_environment, {**FREE_AND_LOCAL, ENV_DATA_DIR: str(tmp_path / "nothing-here")})
    with pytest.raises(FileNotFoundError):
        create_default_app()


def test_the_app_starts_on_postgres_and_saves_the_clause_vectors(database, clean_environment):
    # `database` goes first: it skips the test without a URL and makes the `extensions` schema, before the environment is cleared
    url = DATABASE_URL
    schema = f"test_{uuid.uuid4().hex[:8]}"
    set_environment(clean_environment, {**FREE_AND_LOCAL, "CLAIMS_STORAGE": "postgres", ENV_DATABASE_URL: url, "CLAIMS_DB_SCHEMA": schema})
    app = create_default_app()
    state = app.state.claims
    try:
        assert state.database is not None and state.database.schema == schema
        with state.database.connection() as connection:
            tables = {row[0] for row in connection.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = %s", (schema,))}
            vectors = connection.execute(f'SELECT count(*) FROM "{schema}".clause_vectors').fetchone()[0]
        assert {"audit_events", "pending_proposals", "payments", "clause_vectors"} <= tables
        assert vectors == len(state.policy.all())
        assert TestClient(app).get("/health").status_code == 200
    finally:
        state.database.drop_schema()
        state.database.close()


class PretendDatabase:
    """A database that only notes that it was closed."""

    def __init__(self):
        self.closed = False

    def close(self):
        """Note that the pool was closed."""
        self.closed = True


def test_the_database_is_closed_when_the_server_stops_and_not_before():
    database = PretendDatabase()
    with TestClient(create_app(SimpleNamespace(database=database))):
        assert not database.closed
    assert database.closed


def test_a_server_without_a_database_stops_cleanly():
    with TestClient(create_app(SimpleNamespace(database=None))):
        pass
