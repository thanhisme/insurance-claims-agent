"""Finds the policy clauses closest in meaning to a question. The clause vectors are made once and kept in a file."""
import json
import math
from dataclasses import dataclass
from pathlib import Path

from claims_agent.rag.clause_documents import clause_fingerprint, embedded_text


@dataclass(frozen=True)
class ClauseMatch:
    """One search hit.

    Args:
        clause: the clause (Clause).
        score: cosine similarity, higher is closer (float, -1 to 1).
    """

    clause: object
    score: float


class ClauseIndex:
    """Vector search over the clauses.

    The clause vectors come from the cache file when it was made for the same model and the same clause texts;
    otherwise all clauses are embedded in one request and the file is rewritten. Each search costs one request.

    Args:
        policy: the clauses (PolicyClauses).
        embedder: turns text into vectors (Embedder).
        cache_path: where the clause vectors are kept (Path, str or None). None keeps them in memory only.
    Raises:
        EmbeddingError: if the clause vectors have to be made and the provider fails.
    """

    def __init__(self, policy, embedder, cache_path=None):
        self._policy = policy
        self._embedder = embedder
        self._cache_path = Path(cache_path) if cache_path else None
        self._clauses = policy.all()
        self._vectors = self._load_or_build_vectors()

    def search(self, query, top_k=3):
        """Find the clauses closest to a question.

        Args:
            query: the question or description (str, not empty).
            top_k: how many hits (int >= 1).
        Returns:
            list[ClauseMatch]: at most top_k, best first.
        Raises:
            ValueError: if the query is empty or top_k is below 1.
            EmbeddingError: if the provider fails.
        """
        if not query.strip():
            raise ValueError("query must not be empty")
        if top_k < 1:
            raise ValueError("top_k must be >= 1")
        query_vector = self._embedder.embed([query])[0]
        scored = [ClauseMatch(clause, _cosine(query_vector, vector)) for clause, vector in zip(self._clauses, self._vectors)]
        return sorted(scored, key=lambda match: match.score, reverse=True)[:top_k]

    def _load_or_build_vectors(self):
        """Read the vectors from the cache file, or make and save them.

        Returns:
            list[list[float]]: one vector per clause, in table order.
        """
        fingerprint = clause_fingerprint(self._embedder.model_name, self._clauses)
        if self._cache_path and self._cache_path.exists():
            try:
                saved = json.loads(self._cache_path.read_text(encoding="utf-8"))
                if saved["fingerprint"] == fingerprint and len(saved["vectors"]) == len(self._clauses):
                    return saved["vectors"]
            except (ValueError, KeyError, TypeError):
                pass  # a damaged cache is just made again
        vectors = self._embedder.embed([embedded_text(c) for c in self._clauses])
        if self._cache_path:
            try:
                self._cache_path.parent.mkdir(parents=True, exist_ok=True)
                self._cache_path.write_text(json.dumps({"fingerprint": fingerprint, "vectors": vectors}), encoding="utf-8")
            except OSError:
                pass  # a read-only disk only means the vectors are made again next start
        return vectors


def _cosine(a, b):
    """Cosine similarity of two vectors.

    Args:
        a: first vector (list[float]).
        b: second vector, same length (list[float]).
    Returns:
        float: similarity; 0.0 when either vector is all zeros.
    """
    length = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return sum(x * y for x, y in zip(a, b)) / length if length else 0.0
