"""Which storage to use, read from environment variables so no connection string is in the code."""
import os
import re
from dataclasses import dataclass
from enum import StrEnum

ENV_STORAGE = "CLAIMS_STORAGE"  # names of the environment variables read below
ENV_DATABASE_URL = "SUPABASE_DB_URL"
ENV_SCHEMA = "CLAIMS_DB_SCHEMA"

DEFAULT_SCHEMA = "claims_app"
SCHEMA_PATTERN = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")  # a plain lower-case identifier, so it is safe to use as a schema name


class StorageBackend(StrEnum):
    """Where state lives."""

    MEMORY = "memory"  # lost when the process stops; used by tests and quick trials
    POSTGRES = "postgres"  # Supabase


@dataclass(frozen=True)
class StorageSettings:
    """How to store state.

    Args:
        backend: where state lives (StorageBackend, or its string value).
        database_url: connection string of the database, required for POSTGRES (str).
        schema: the Postgres schema that holds this system's tables (str, lower-case letters, digits and underscores).
    Raises:
        ValueError: if the backend is unknown, the schema name is not a plain identifier, or POSTGRES has no URL.
    """

    backend: str = StorageBackend.MEMORY
    database_url: str = ""
    schema: str = DEFAULT_SCHEMA

    def __post_init__(self):
        """Reject settings that would fail later in a confusing way."""
        object.__setattr__(self, "backend", StorageBackend(self.backend))
        if not SCHEMA_PATTERN.match(self.schema):
            raise ValueError(f"schema must be a lower-case identifier, got {self.schema!r}")
        if self.backend == StorageBackend.POSTGRES and not self.database_url:
            raise ValueError(f"{ENV_DATABASE_URL} is required when {ENV_STORAGE}={StorageBackend.POSTGRES}")


def load_storage_settings(environ=None):
    """Read the storage settings from environment variables.

    Args:
        environ: a mapping to read from (dict[str, str]); defaults to os.environ. Replaced in tests.
    Returns:
        StorageSettings: MEMORY unless CLAIMS_STORAGE says otherwise.
    Raises:
        ValueError: if a value is invalid (see StorageSettings). The message never contains the connection string.
    """
    environ = os.environ if environ is None else environ
    return StorageSettings(backend=environ.get(ENV_STORAGE, StorageBackend.MEMORY),
                           database_url=environ.get(ENV_DATABASE_URL, ""),
                           schema=environ.get(ENV_SCHEMA, DEFAULT_SCHEMA))
