"""Builds the clause search chosen by the settings."""
from claims_agent.rag.clause_index import ClauseIndex
from claims_agent.rag.embedders import HashingEmbedder, OpenRouterEmbedder
from claims_agent.rag.settings import EmbeddingProvider
from claims_agent.storage.postgres_clause_index import PostgresClauseIndex


def build_clause_search(settings, policy, database=None):
    """Create the clause search for the chosen provider and storage.

    Args:
        settings: which provider and model (EmbeddingSettings).
        policy: the clauses (PolicyClauses).
        database: where the state is kept (Database or None). With one, the vectors are saved there and the search uses
            meaning and words; without one they are kept in a file or in memory and the search uses meaning only.
    Returns:
        PostgresClauseIndex, ClauseIndex or None: None when the provider is NONE, so the agent gets no search tool.
    Raises:
        EmbeddingError: if the clause vectors must be made and the provider fails.
    """
    if settings.provider == EmbeddingProvider.NONE:
        return None
    hashing = settings.provider == EmbeddingProvider.HASHING
    embedder = HashingEmbedder() if hashing else OpenRouterEmbedder(settings.api_key, settings.model)
    if database is not None:
        return PostgresClauseIndex(policy, embedder, database)
    return ClauseIndex(policy, embedder, None if hashing else settings.cache_path)
