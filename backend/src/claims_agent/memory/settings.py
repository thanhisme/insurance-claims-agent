"""Which habit memory to use, read from environment variables."""
import os
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from claims_agent.rag.settings import DEFAULT_MODEL as DEFAULT_EMBEDDING_MODEL, ENV_MODEL as ENV_EMBEDDING_MODEL, ENV_OPENROUTER_KEY

ENV_BACKEND = "CLAIMS_MEMORY"  # names of the environment variables read below
ENV_GEMINI_KEY = "GEMINI_API_KEY"

MEM0_LLM_MODEL = "gemini-3.1-flash-lite"  # Mem0 needs a model configured even though habits are stored without one
EMBEDDING_DIMENSIONS = 2048  # size of the vectors of DEFAULT_EMBEDDING_MODEL; must change with the model
DEFAULT_HISTORY_PATH = Path(__file__).resolve().parents[4] / "data" / "cache" / "mem0_history.db"


class MemoryBackend(StrEnum):
    """Where reviewer habits are kept."""

    LOCAL = "local"  # in this process, filled at start from the decision history
    MEM0 = "mem0"  # in Mem0 on the Postgres of the system; needs CLAIMS_STORAGE=postgres
    NONE = "none"  # no habit memory, no suggestions


@dataclass(frozen=True)
class MemorySettings:
    """How to build the habit memory.

    Args:
        backend: which backend (MemoryBackend, or its string value).
        gemini_key: Gemini key for Mem0 (str or None); required for MEM0, never printed.
        openrouter_key: OpenRouter key for Mem0's embeddings (str or None); required for MEM0, never printed.
        embedding_model: embedding model id (str, not empty).
        history_path: file where Mem0 keeps its change history (Path or str).
    Raises:
        ValueError: if the backend is unknown, the model is empty, or MEM0 lacks a key.
    """

    backend: str = MemoryBackend.LOCAL
    gemini_key: str = None
    openrouter_key: str = None
    embedding_model: str = DEFAULT_EMBEDDING_MODEL
    history_path: Path = DEFAULT_HISTORY_PATH

    def __post_init__(self):
        """Refuse a backend that cannot work, at start rather than at the first claim."""
        object.__setattr__(self, "backend", MemoryBackend(self.backend))
        if not self.embedding_model:
            raise ValueError("embedding_model must not be empty")
        if self.backend == MemoryBackend.MEM0:
            for name, value in ((ENV_GEMINI_KEY, self.gemini_key), (ENV_OPENROUTER_KEY, self.openrouter_key)):
                if not value:
                    raise ValueError(f"{name} is not set; set it, or set {ENV_BACKEND}=local")


def load_memory_settings(environ=None):
    """Build MemorySettings from the environment.

    Args:
        environ: mapping to read from (dict[str, str] or None). None means os.environ.
    Returns:
        MemorySettings: validated settings.
    Raises:
        ValueError: if the backend is unknown or MEM0 lacks a key.
    """
    env = os.environ if environ is None else environ
    return MemorySettings(backend=env.get(ENV_BACKEND, MemoryBackend.LOCAL), gemini_key=env.get(ENV_GEMINI_KEY),
                          openrouter_key=env.get(ENV_OPENROUTER_KEY),
                          embedding_model=env.get(ENV_EMBEDDING_MODEL, DEFAULT_EMBEDDING_MODEL))
