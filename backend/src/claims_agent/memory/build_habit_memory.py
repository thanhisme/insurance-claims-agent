"""Builds the habit memory chosen by the settings and fills it from the decision history."""
import os
from pathlib import Path

from claims_agent.memory.decision_history import load_past_modifications
from claims_agent.memory.habit_memory import InMemoryHabitMemory, seed_habit_memory
from claims_agent.memory.habit_mining import mine_labour_reduction_habits
from claims_agent.memory.mem0_habit_memory import Mem0HabitMemory
from claims_agent.memory.settings import EMBEDDING_DIMENSIONS, MEM0_LLM_MODEL, MemoryBackend
from claims_agent.rag.embedders import OPENROUTER_BASE_URL


def build_habit_memory(settings, data_dir, database=None):
    """Create the habit memory and put the habits found in the past decisions into it.

    Args:
        settings: which backend and keys (MemorySettings).
        data_dir: folder with claims.csv and claim_decisions.csv (Path or str).
        database: the Postgres connection pools (Database or None); required for the MEM0 backend.
    Returns:
        HabitMemory or None: None when the backend is NONE.
    Raises:
        ValueError: if MEM0 is chosen and there is no database (storage is in memory).
        FileNotFoundError: if a table is missing.
    """
    if settings.backend == MemoryBackend.NONE:
        return None
    if settings.backend == MemoryBackend.MEM0:
        if database is None:
            raise ValueError("CLAIMS_MEMORY=mem0 needs CLAIMS_STORAGE=postgres")
        memory = Mem0HabitMemory(_build_mem0(settings, database))
    else:
        memory = InMemoryHabitMemory()
    seed_habit_memory(memory, mine_labour_reduction_habits(load_past_modifications(data_dir)))
    return memory


def _build_mem0(settings, database):
    """Create a Mem0 Memory on the system's Postgres schema.

    Args:
        settings: keys and model names (MemorySettings).
        database: the connection pools; its vector pool is pointed at the schema (Database).
    Returns:
        mem0.Memory: ready; its vector table is created in the schema if missing.
    """
    os.environ.setdefault("MEM0_TELEMETRY", "False")  # Mem0 sends anonymous usage stats unless told not to, before import
    from mem0 import Memory

    history_path = Path(settings.history_path)
    history_path.parent.mkdir(parents=True, exist_ok=True)
    return Memory.from_config({
        "llm": {"provider": "gemini", "config": {"model": MEM0_LLM_MODEL, "api_key": settings.gemini_key}},
        "embedder": {"provider": "openai", "config": {"model": settings.embedding_model, "api_key": settings.openrouter_key,
                                                      "openai_base_url": OPENROUTER_BASE_URL}},
        "vector_store": {"provider": "pgvector", "config": {"collection_name": "reviewer_habits", "connection_pool": database.vector_pool(),
                                                            "embedding_model_dims": EMBEDDING_DIMENSIONS, "hnsw": False}},
        "history_db_path": str(history_path),
    })
