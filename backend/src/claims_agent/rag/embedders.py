"""Turning text into vectors: the real provider (OpenRouter) and a local stand-in for tests."""
import hashlib
import math
import re
from typing import Protocol

import httpx

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
REQUEST_TIMEOUT_SECONDS = 30.0
HTTP_TOO_MANY_REQUESTS = 429


class EmbeddingError(Exception):
    """The provider could not embed the text. The message never holds the key or the text."""


class Embedder(Protocol):
    """Something that turns texts into vectors."""

    model_name: str

    def embed(self, texts):
        """Embed texts.

        Args:
            texts: the texts (list[str], not empty; no text empty).
        Returns:
            list[list[float]]: one vector per text, in the same order.
        Raises:
            EmbeddingError: if the provider fails.
        """


class OpenRouterEmbedder:
    """Embeddings from OpenRouter's OpenAI-style endpoint. The free models allow few requests per day, so batch and cache.

    Args:
        api_key: the OpenRouter key (str); sent only as a header, never logged.
        model_name: model id, for example "nvidia/nemotron-3.5-embed-1b:free" (str).
        client: an httpx.Client or None. None creates one; tests pass one with a fake transport.
    """

    def __init__(self, api_key, model_name, client=None):
        self.model_name = model_name
        self._api_key = api_key
        self._client = client or httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS)

    def embed(self, texts):
        """Embed all texts in one request.

        Args:
            texts: the texts (list[str], not empty).
        Returns:
            list[list[float]]: one vector per text, in the same order.
        Raises:
            EmbeddingError: on a network error, an HTTP error (a 429 says the request limit is reached) or an answer
                that does not hold one vector per text.
        """
        try:
            response = self._client.post(f"{OPENROUTER_BASE_URL}/embeddings", json={"model": self.model_name, "input": texts},
                                         headers={"Authorization": f"Bearer {self._api_key}"})
        except httpx.HTTPError as error:
            raise EmbeddingError(f"Embedding request failed: {type(error).__name__}") from error
        if response.status_code == HTTP_TOO_MANY_REQUESTS:
            raise EmbeddingError("Embedding request limit reached; try again later.")
        if response.status_code != httpx.codes.OK:
            raise EmbeddingError(f"Embedding request failed with HTTP {response.status_code}.")
        try:
            items = sorted(response.json()["data"], key=lambda item: item["index"])
            vectors = [item["embedding"] for item in items]
        except (KeyError, TypeError, ValueError) as error:
            raise EmbeddingError("Embedding answer has an unexpected shape.") from error
        if len(vectors) != len(texts):
            raise EmbeddingError("Embedding answer has the wrong number of vectors.")
        return vectors


class HashingEmbedder:
    """A local embedder for tests and offline runs: words are hashed into a fixed number of buckets. It matches shared
    words, not meaning, and costs nothing.

    Args:
        dimensions: vector length (int >= 8).
    Raises:
        ValueError: if dimensions is below 8.
    """

    model_name = "hashing"

    def __init__(self, dimensions=256):
        if dimensions < 8:
            raise ValueError("dimensions must be >= 8")
        self._dimensions = dimensions
        self.requests_made = 0

    def embed(self, texts):
        """Hash the words of each text into a unit-length vector.

        Args:
            texts: the texts (list[str]).
        Returns:
            list[list[float]]: one vector per text.
        """
        self.requests_made += 1
        return [self._vector(text) for text in texts]

    def _vector(self, text):
        """One text to one unit vector.

        Args:
            text: the text (str).
        Returns:
            list[float]: word counts per bucket, scaled to length 1 (all zeros when the text has no word).
        """
        counts = [0.0] * self._dimensions
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            counts[int(hashlib.sha256(word.encode()).hexdigest(), 16) % self._dimensions] += 1.0
        length = math.sqrt(sum(c * c for c in counts))
        return [c / length for c in counts] if length else counts
