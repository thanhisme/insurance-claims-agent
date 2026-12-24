"""One connection pool to Postgres, scoped to this system's schema."""
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

import psycopg

from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import sql
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

SCHEMA_FILE = Path(__file__).with_name("schema.sql")
POOL_MIN_SIZE = 1
POOL_MAX_SIZE = 4  # the Supabase session pooler allows few connections on the free plan
POOL_OPEN_TIMEOUT_SECONDS = 30
# A sleeping server (AWS Lambda) wakes with connections the database has already closed, so each one is tried first
CHECK_CONNECTION = ConnectionPool.check_connection
CHECKPOINT_POOL_MAX_SIZE = 3
ADVISORY_LOCK = "SELECT pg_advisory_lock(hashtext(%s))"  # waits until the holder lets go; a hash clash only makes two keys take turns
VECTOR_TYPE_SCHEMAS = ("extensions", "public")  # where pgvector's `vector` type may live; a missing schema in a search path is ignored


class Database:
    """Pools of connections whose search_path is the system's schema: one for the stores, one for conversation checkpoints.

    Args:
        url: connection string (str); never logged or put in an error message by this class.
        schema: the schema that holds the tables (str, a plain lower-case identifier, see StorageSettings).
    Raises:
        psycopg_pool.PoolTimeout: if no connection can be opened within POOL_OPEN_TIMEOUT_SECONDS.
    """

    def __init__(self, url, schema):
        self.schema = schema
        self._url = url
        self._checkpoint_pool = None
        self._saver = None
        self._vector_pool = None
        self._open_transaction = ContextVar("open_transaction", default=None)  # the connection of the block running in this thread
        self._pool = ConnectionPool(url, min_size=POOL_MIN_SIZE, max_size=POOL_MAX_SIZE, configure=self._use_schema, open=False,
                                    check=CHECK_CONNECTION)
        self._pool.open(wait=True, timeout=POOL_OPEN_TIMEOUT_SECONDS)

    def _use_schema(self, connection):
        """Point a new connection at the schema (runs once per connection; the schema may not exist yet)."""
        connection.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(self.schema)))
        connection.commit()

    @contextmanager
    def connection(self):
        """Borrow a connection; the work is committed when the block ends and rolled back if it raises.

        Inside `transaction()` it is that transaction's connection instead, and the work is committed with the transaction.

        Yields:
            psycopg.Connection: to run statements on.
        """
        held = self._open_transaction.get()
        if held is not None:
            yield held
            return
        with self._pool.connection() as connection:
            yield connection

    @contextmanager
    def transaction(self):
        """Make every store call in the block one all-or-nothing unit, so a lost connection never leaves a half of it.

        Inside the block each `connection()` borrows the same connection. The work is committed when the block ends and
        rolled back if it raises. A block inside a block joins the outer one. Keep the block short: it holds a connection.

        Yields:
            None: the block runs with the transaction open.
        Raises:
            psycopg.OperationalError: if no connection can be borrowed, or the connection is lost before the commit.
        """
        if self._open_transaction.get() is not None:
            yield
            return
        with self._pool.connection() as connection:
            token = self._open_transaction.set(connection)
            try:
                yield
            finally:
                self._open_transaction.reset(token)

    @contextmanager
    def hold_lock(self, key):
        """Hold a database lock for a block, so another copy of the app that asks for the same key waits its turn.

        It uses its own connection, not one of the pools, because the lock lives as long as the connection and a run can last
        a minute; waiting callers therefore cannot starve the stores of connections. Closing the connection releases the lock,
        also when this process dies.

        Args:
            key: names what is locked, for example "claim:CL-1002" (str).
        Yields:
            None: the block runs while the lock is held.
        Raises:
            psycopg.OperationalError: if no connection can be opened.
        """
        with psycopg.connect(self._url, autocommit=True) as connection:
            connection.execute(ADVISORY_LOCK, (key,))
            yield

    def vector_pool(self):
        """A pool for a library that creates `vector` columns (Mem0 does): the schema first, then where pgvector's type lives.

        `public` is on this path only for the type; the library's own table is created in the schema, which comes first.
        Use it only for a library that touches nothing but its own table, because an unqualified name that is missing from
        the schema would resolve to a table in `public`.

        Returns:
            psycopg_pool.ConnectionPool: owned by this Database and closed with it.
        Raises:
            psycopg_pool.PoolTimeout: if no connection can be opened within POOL_OPEN_TIMEOUT_SECONDS.
        """
        if self._vector_pool is None:
            def use_schema_and_vector_type(connection):
                """Search the schema first, then the schemas that may hold the vector type."""
                names = [self.schema, *VECTOR_TYPE_SCHEMAS]
                connection.execute(sql.SQL("SET search_path TO {}").format(sql.SQL(", ").join(sql.Identifier(n) for n in names)))
                connection.commit()

            self._vector_pool = ConnectionPool(self._url, min_size=1, max_size=CHECKPOINT_POOL_MAX_SIZE,
                                               configure=use_schema_and_vector_type, open=False, check=CHECK_CONNECTION)
            self._vector_pool.open(wait=True, timeout=POOL_OPEN_TIMEOUT_SECONDS)
        return self._vector_pool

    def checkpointer(self):
        """The LangGraph checkpoint store in this schema, with its tables created if missing. Built once, then reused.

        It has its own pool because PostgresSaver needs autocommit connections that return rows as dicts.

        Returns:
            PostgresSaver: pass it to `create_agent(..., checkpointer=...)`.
        Raises:
            psycopg_pool.PoolTimeout: if no connection can be opened within POOL_OPEN_TIMEOUT_SECONDS.
        """
        if self._checkpoint_pool is None:
            self._checkpoint_pool = ConnectionPool(
                self._url, min_size=1, max_size=CHECKPOINT_POOL_MAX_SIZE, configure=self._use_schema, open=False,
                kwargs={"autocommit": True, "row_factory": dict_row}, check=CHECK_CONNECTION)
            self._checkpoint_pool.open(wait=True, timeout=POOL_OPEN_TIMEOUT_SECONDS)
            self._saver = PostgresSaver(self._checkpoint_pool)
            self._saver.setup()
        return self._saver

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
        for pool in (self._checkpoint_pool, self._vector_pool):
            if pool is not None:
                pool.close()
