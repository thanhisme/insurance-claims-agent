"""Hybrid clause search in Postgres. Needs SUPABASE_DB_URL and is skipped without it; no request leaves the machine."""
from pathlib import Path

import pytest

from claims_agent.claims.policy_clauses import PolicyClauses
from claims_agent.rag.clause_documents import embedded_text
from claims_agent.rag.clause_search import build_clause_search
from claims_agent.rag.embedders import HashingEmbedder
from claims_agent.rag.settings import EmbeddingProvider, EmbeddingSettings
from claims_agent.storage.postgres_clause_index import PostgresClauseIndex

POLICY = PolicyClauses(Path(__file__).resolve().parents[2] / "data" / "csv")


class SameOrderEmbedder:
    """Ranks the clauses by meaning in table order whatever is asked, so only the words can change the ranking."""

    model_name = "same-order"

    def embed(self, texts):
        """Give a clause a vector further from the question the later it is in the table.

        Args:
            texts: clause texts or a question (list[str]).
        Returns:
            list[list[float]]: two numbers per text; a question gets [1, 0].
        """
        positions = {embedded_text(clause): i for i, clause in enumerate(POLICY.all())}
        return [[1.0, positions.get(text, 0) / 100] for text in texts]


@pytest.fixture
def empty_database(database):
    """The test database without saved clause vectors.

    Returns:
        Database: the same pool as `database`.
    """
    with database.connection() as connection:
        connection.execute("DROP TABLE IF EXISTS clause_vectors")
    return database


def test_the_closest_clause_is_found_with_its_similarity(empty_database):
    index = PostgresClauseIndex(POLICY, HashingEmbedder(), empty_database)
    matches = index.search("deductible the customer bears in each loss", top_k=3)
    assert matches[0].clause.clause_id == "DK-1.2" and len(matches) == 3
    assert all(-1.0 <= match.score <= 1.0 for match in matches)


def test_clause_vectors_are_saved_once(empty_database):
    first, second = HashingEmbedder(), HashingEmbedder()
    PostgresClauseIndex(POLICY, first, empty_database)
    index = PostgresClauseIndex(POLICY, second, empty_database)
    assert (first.requests_made, second.requests_made) == (1, 0)
    index.search("deductible")
    assert second.requests_made == 1  # only the question costs a request


def test_a_word_match_lifts_a_clause_that_meaning_ranks_last(empty_database):
    index = PostgresClauseIndex(POLICY, SameOrderEmbedder(), empty_database)
    first, last = POLICY.all()[0], POLICY.all()[-1]
    word = "instructions"
    assert [c.clause_id for c in POLICY.all() if word in embedded_text(c).lower()] == [last.clause_id]
    assert index.search("zzz", top_k=1)[0].clause.clause_id == first.clause_id  # no word matches: meaning decides
    assert index.search(word, top_k=1)[0].clause.clause_id == last.clause_id


def test_another_model_keeps_its_own_vectors(empty_database):
    index = PostgresClauseIndex(POLICY, HashingEmbedder(), empty_database)
    other = HashingEmbedder(dimensions=64)
    other.model_name = "other"
    PostgresClauseIndex(POLICY, other, empty_database)
    assert index.search("deductible the customer bears in each loss", top_k=1)[0].clause.clause_id == "DK-1.2"


def test_bad_input_is_refused(empty_database):
    index = PostgresClauseIndex(POLICY, HashingEmbedder(), empty_database)
    with pytest.raises(ValueError):
        index.search("  ")
    with pytest.raises(ValueError):
        index.search("grace", top_k=0)


def test_the_builder_searches_in_postgres_when_there_is_a_database(empty_database):
    settings = EmbeddingSettings(provider=EmbeddingProvider.HASHING)
    assert isinstance(build_clause_search(settings, POLICY, empty_database), PostgresClauseIndex)
