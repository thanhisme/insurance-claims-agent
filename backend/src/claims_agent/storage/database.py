"""One connection pool to Postgres, scoped to this system's schema."""
from pathlib import Path

from psycopg import sql
from psycopg_pool import ConnectionPool

SCHEMA_FILE = Path(__file__).with_name("schema.sql")
POOL_MIN_SIZE = 1
POOL_MAX_SIZE = 4  # the Supabase session pooler allows few connections on the free plan
POOL_OPEN_TIMEOUT_SECONDS = 30


class Database:
    """A pool of connections whose search_path is the system's schema.

    Args:
        url: connection string (str); never logged or put in an error message by this class.
        schema: the schema that holds the tables (str, a plain lower-case identifier, see StorageSettings).
    Raises:
        psycopg_pool.PoolTimeout: if no connection can be opened within POOL_OPEN_TIMEOUT_SECONDS.
    """

    def __init__(self, url, schema):
        self.schema = schema
        self._pool = ConnectionPool(url, min_size=POOL_MIN_SIZE, max_size=POOL_MAX_SIZE, configure=self._use_schema, open=False)
        self._pool.open(wait=True, timeout=POOL_OPEN_TIMEOUT_SECONDS)

    def _use_schema(self, connection):
        """Point a new connection at the schema (runs once per connection; the schema may not exist yet)."""
        connection.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(self.schema)))
        connection.commit()

    def connection(self):
        """Borrow a connection; the work is committed when the block ends and rolled back if it raises.

        Returns:
            a context manager that yields a psycopg Connection.
        """
        return self._pool.connection()

    def apply_schema(self):
        """Create the schema and the tables if they are missing; safe to run on every start."""
        with self.connection() as connection:
            connection.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(self.schema)))
            connection.execute(SCHEMA_FILE.read_text(encoding="utf-8"))

    def drop_schema(self):
        """Delete the schema and everything in it. Only for tests that created their own schema."""
        with self.connection() as connection:
            connection.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(self.schema)))

    def close(self):
        """Close every connection."""
        self._pool.close()
