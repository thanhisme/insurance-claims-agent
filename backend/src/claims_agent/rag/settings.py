"""Which embedder the clause search uses, read from environment variables."""
import os
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

ENV_PROVIDER = "CLAIMS_EMBEDDING_PROVIDER"  # names of the environment variables read below
ENV_MODEL = "CLAIMS_EMBEDDING_MODEL"
ENV_CACHE_PATH = "CLAIMS_EMBEDDING_CACHE"
ENV_OPENROUTER_KEY = "OPENROUTER_API_KEY"

DEFAULT_MODEL = "nvidia/nemotron-3.5-embed-1b:free"
DEFAULT_CACHE_PATH = Path(__file__).resolve().parents[4] / "data" / "cache" / "clause_vectors.json"


class EmbeddingProvider(StrEnum):
    """Where clause vectors come from."""

    OPENROUTER = "openrouter"
    HASHING = "hashing"  # local, free, matches shared words only; for offline work and tests
    NONE = "none"  # the agent gets no search_policy tool


@dataclass(frozen=True)
class EmbeddingSettings:
    """How to build the clause search.

    Args:
        provider: which provider (EmbeddingProvider, or its string value).
        model: model id for the provider (str, not empty); ignored by HASHING and NONE.
        cache_path: file that keeps the clause vectors (Path or str).
        api_key: the OpenRouter key (str or None); required for OPENROUTER, never printed.
    Raises:
        ValueError: if the provider is unknown, the model is empty, or OPENROUTER has no key.
    """

    provider: str = EmbeddingProvider.OPENROUTER
    model: str = DEFAULT_MODEL
    cache_path: Path = DEFAULT_CACHE_PATH
    api_key: str = None

    def __post_init__(self):
        """Refuse a provider that cannot work, at start rather than at the first search."""
        object.__setattr__(self, "provider", EmbeddingProvider(self.provider))
        if not self.model:
            raise ValueError("model must not be empty")
        if self.provider == EmbeddingProvider.OPENROUTER and not self.api_key:
            raise ValueError(f"{ENV_OPENROUTER_KEY} is not set; set it, or set {ENV_PROVIDER}=none to run without clause search")


def load_embedding_settings(environ=None):
    """Build EmbeddingSettings from the environment.

    Args:
        environ: mapping to read from (dict[str, str] or None). None means os.environ.
    Returns:
        EmbeddingSettings: validated settings.
    Raises:
        ValueError: if the provider is unknown or OPENROUTER has no key.
    """
    env = os.environ if environ is None else environ
    return EmbeddingSettings(provider=env.get(ENV_PROVIDER, EmbeddingProvider.OPENROUTER), model=env.get(ENV_MODEL, DEFAULT_MODEL),
                             cache_path=env.get(ENV_CACHE_PATH, DEFAULT_CACHE_PATH), api_key=env.get(ENV_OPENROUTER_KEY))
