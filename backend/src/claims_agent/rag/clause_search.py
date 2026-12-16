"""Builds the clause search chosen by the settings."""
from claims_agent.rag.clause_index import ClauseIndex
from claims_agent.rag.embedders import HashingEmbedder, OpenRouterEmbedder
from claims_agent.rag.settings import EmbeddingProvider


def build_clause_search(settings, policy):
    """Create the clause index for the chosen provider.

    Args:
        settings: which provider and model (EmbeddingSettings).
        policy: the clauses (PolicyClauses).
    Returns:
        ClauseIndex or None: None when the provider is NONE, so the agent gets no search tool.
    Raises:
        EmbeddingError: if the clause vectors must be made and the provider fails.
    """
    if settings.provider == EmbeddingProvider.NONE:
        return None
    if settings.provider == EmbeddingProvider.HASHING:
        return ClauseIndex(policy, HashingEmbedder())
    return ClauseIndex(policy, OpenRouterEmbedder(settings.api_key, settings.model), settings.cache_path)
