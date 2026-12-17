"""Clause search kept in Postgres: by meaning (pgvector) and by words (full text), the two rankings merged."""
from contextlib import contextmanager

from psycopg import sql

from claims_agent.rag.clause_documents import clause_fingerprint, embedded_text
from claims_agent.rag.clause_index import ClauseMatch
from claims_agent.storage.database import VECTOR_TYPE_SCHEMAS

RANK_SMOOTHING = 50  # the constant of reciprocal rank fusion, as in Supabase's hybrid search guide
TEXT_LANGUAGE = "english"

# Not in schema.sql, because the vector type needs a longer search path than the other tables use
CREATE_EXTENSION = "CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions"
# Rows are kept per fingerprint, so a server with other clauses or another model never overwrites these
CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS clause_vectors (
  fingerprint TEXT NOT NULL,
  clause_id TEXT NOT NULL,
  words TSVECTOR NOT NULL,
  embedding VECTOR NOT NULL,
  PRIMARY KEY (fingerprint, clause_id)
)
"""
COUNT_ROWS = "SELECT count(*) FROM clause_vectors WHERE fingerprint = %s"
INSERT_ROW = ("INSERT INTO clause_vectors (fingerprint, clause_id, words, embedding) "
              "VALUES (%s, %s, to_tsvector(%s::regconfig, %s), %s::vector) ON CONFLICT DO NOTHING")
# Any word of the question may match; requiring all of them would find nothing for a whole sentence
SEARCH = """
WITH asked AS (
  SELECT replace(plainto_tsquery(%(language)s::regconfig, %(query)s)::text, '&', '|')::tsquery AS words,
         %(vector)s::vector AS meaning
),
by_meaning AS (
  SELECT clause_id,
         COALESCE(NULLIF(1 - (embedding <=> meaning), 'NaN'::float8), 0) AS similarity,
         row_number() OVER (ORDER BY embedding <=> meaning, clause_id) AS place
  FROM clause_vectors, asked
  WHERE fingerprint = %(fingerprint)s
),
by_words AS (
  SELECT clause_id, row_number() OVER (ORDER BY ts_rank(saved.words, asked.words) DESC, clause_id) AS place
  FROM clause_vectors AS saved, asked
  WHERE fingerprint = %(fingerprint)s AND saved.words @@ asked.words
)
SELECT by_meaning.clause_id, by_meaning.similarity
FROM by_meaning LEFT JOIN by_words USING (clause_id)
ORDER BY 1.0 / (%(smoothing)s + by_meaning.place) + COALESCE(1.0 / (%(smoothing)s + by_words.place), 0) DESC,
         by_meaning.place
LIMIT %(top_k)s
"""


class PostgresClauseIndex:
    """Hybrid search over the clauses, with the same `search` as ClauseIndex.

    The clause vectors are saved once per model and clause texts; a start that finds them makes no request. Each search
    costs one request.

    Args:
        policy: the clauses (PolicyClauses).
        embedder: turns text into vectors (Embedder).
        database: the connection pool; the table is made in its schema if missing (Database).
    Raises:
        EmbeddingError: if the clause vectors have to be made and the provider fails.
        psycopg.Error: if the database refuses the table or the rows.
    """

    def __init__(self, policy, embedder, database):
        self._policy = policy
        self._embedder = embedder
        self._database = database
        self._fingerprint = clause_fingerprint(embedder.model_name, policy.all())
        self._save_missing_vectors()

    def search(self, query, top_k=3):
        """Find the clauses that fit a question best, by meaning and by shared words.

        Args:
            query: the question or description (str, not empty).
            top_k: how many hits (int >= 1).
        Returns:
            list[ClauseMatch]: at most top_k, best first by the merged ranking. The score is the similarity of meaning
                alone, so it need not fall from one hit to the next.
        Raises:
            ValueError: if the query is empty or top_k is below 1.
            EmbeddingError: if the provider fails.
            psycopg.Error: if the database cannot be searched.
        """
        if not query.strip():
            raise ValueError("query must not be empty")
        if top_k < 1:
            raise ValueError("top_k must be >= 1")
        values = {"language": TEXT_LANGUAGE, "query": query, "vector": _vector_text(self._embedder.embed([query])[0]),
                  "fingerprint": self._fingerprint, "smoothing": RANK_SMOOTHING, "top_k": top_k}
        with self._connection() as connection:
            rows = connection.execute(SEARCH, values).fetchall()
        return [ClauseMatch(self._policy.get(clause_id), similarity) for clause_id, similarity in rows]

    @contextmanager
    def _connection(self):
        """Borrow a connection that also sees pgvector's type, for this transaction only.

        Returns:
            a context manager that yields a psycopg Connection.
        """
        schemas = sql.SQL(", ").join(sql.Identifier(name) for name in (self._database.schema, *VECTOR_TYPE_SCHEMAS))
        with self._database.connection() as connection:
            connection.execute(sql.SQL("SET LOCAL search_path TO {}").format(schemas))
            yield connection

    def _save_missing_vectors(self):
        """Make the table, and embed all clauses in one request unless their vectors are already saved.

        Returns:
            None
        """
        clauses = self._policy.all()
        with self._connection() as connection:
            connection.execute(CREATE_EXTENSION)
            connection.execute(CREATE_TABLE)
            saved = connection.execute(COUNT_ROWS, (self._fingerprint,)).fetchone()[0]
        if saved == len(clauses):
            return
        # Outside a transaction, so no connection waits on the provider
        vectors = self._embedder.embed([embedded_text(clause) for clause in clauses])
        with self._connection() as connection:
            for clause, vector in zip(clauses, vectors):
                connection.execute(INSERT_ROW, (self._fingerprint, clause.clause_id, TEXT_LANGUAGE,
                                                embedded_text(clause), _vector_text(vector)))


def _vector_text(vector):
    """A vector written the way pgvector reads it.

    Args:
        vector: the numbers (list[float]).
    Returns:
        str: for example "[0.1,0.2]".
    """
    return "[" + ",".join(repr(float(number)) for number in vector) + "]"
