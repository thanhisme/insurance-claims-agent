"""Storage settings are read from the environment and refuse bad values."""
import pytest

from claims_agent.storage.settings import DEFAULT_SCHEMA, StorageBackend, StorageSettings, load_storage_settings


def test_defaults_to_memory_without_any_variable():
    settings = load_storage_settings({})
    assert (settings.backend, settings.schema) == (StorageBackend.MEMORY, DEFAULT_SCHEMA)


def test_postgres_reads_url_and_schema():
    settings = load_storage_settings({"CLAIMS_STORAGE": "postgres", "SUPABASE_DB_URL": "postgresql://u:p@h/db", "CLAIMS_DB_SCHEMA": "demo"})
    assert (settings.backend, settings.database_url, settings.schema) == (StorageBackend.POSTGRES, "postgresql://u:p@h/db", "demo")


def test_postgres_without_a_url_is_refused_and_the_message_names_only_the_variable():
    with pytest.raises(ValueError, match="SUPABASE_DB_URL"):
        load_storage_settings({"CLAIMS_STORAGE": "postgres"})


def test_unknown_backend_is_refused():
    with pytest.raises(ValueError):
        load_storage_settings({"CLAIMS_STORAGE": "sqlite"})


@pytest.mark.parametrize("schema", ["Bad Name", "a;drop table x", "1abc", "", "x" * 64])
def test_schema_must_be_a_plain_lower_case_identifier(schema):
    with pytest.raises(ValueError):
        StorageSettings(schema=schema)
