"""The second connection pool of a Database, which can also see pgvector's type. Needs SUPABASE_DB_URL."""
from claims_agent.storage.database import VECTOR_TYPE_SCHEMAS


def test_the_vector_pool_searches_the_schema_first_and_then_the_vector_type_schemas(database):
    pool = database.vector_pool()
    with pool.connection() as connection:
        search_path = connection.execute("SHOW search_path").fetchone()[0].replace(" ", "").split(",")
    assert search_path == [database.schema, *VECTOR_TYPE_SCHEMAS]


def test_the_vector_pool_reads_a_vector_and_is_built_only_once(database):
    with database.connection() as connection:
        connection.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions")
    assert database.vector_pool() is database.vector_pool()
    with database.vector_pool().connection() as connection:
        assert connection.execute("SELECT '[1,2,3]'::vector <-> '[1,2,4]'::vector").fetchone()[0] == 1.0
