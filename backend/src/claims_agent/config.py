"""Runtime settings read from environment variables, so no key or limit is hard-coded."""
import os
from dataclasses import dataclass
from enum import StrEnum

ENV_PROVIDER = "CLAIMS_LLM_PROVIDER"  # names of the environment variables read below
ENV_MODEL = "CLAIMS_LLM_MODEL"
ENV_TIMEOUT_SECONDS = "CLAIMS_LLM_TIMEOUT_SECONDS"
ENV_MAX_RETRIES = "CLAIMS_LLM_MAX_RETRIES"
ENV_MAX_OUTPUT_TOKENS = "CLAIMS_LLM_MAX_OUTPUT_TOKENS"

DEFAULT_MODEL = "claude-haiku-5-5"
DEFAULT_TIMEOUT_SECONDS = 60.0
DEFAULT_MAX_RETRIES = 2
DEFAULT_MAX_OUTPUT_TOKENS = 2048


class Provider(StrEnum):
    """Where the chat model comes from."""

    ANTHROPIC = "anthropic"
    GEMINI = "gemini"
    FAKE = "fake"  # never calls the network, used by tests


@dataclass(frozen=True)
class LlmSettings:
    """How to build the chat model.

    Args:
        provider: which provider to use (Provider, or its string value).
        model: model id for the provider (str, non-empty), for example "claude-haiku-5-5".
        timeout_seconds: seconds before one request is abandoned (float > 0).
        max_retries: retries after a rate-limit or network error (int >= 0).
        max_output_tokens: cap on generated tokens per call (int >= 1).
    Raises:
        ValueError: if a field is outside its limits or the provider is unknown.
    """

    provider: str = Provider.ANTHROPIC
    model: str = DEFAULT_MODEL
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    max_retries: int = DEFAULT_MAX_RETRIES
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS

    def __post_init__(self):
        """Reject values that would make every later call fail in a confusing way."""
        object.__setattr__(self, "provider", Provider(self.provider))  # ValueError for an unknown provider
        if not self.model:
            raise ValueError("model must not be empty")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be > 0")
        if self.max_retries < 0:
            raise ValueError("max_retries must be >= 0")
        if self.max_output_tokens < 1:
            raise ValueError("max_output_tokens must be >= 1")


def load_llm_settings(environ=None):
    """Build LlmSettings from the CLAIMS_LLM_* environment variables, falling back to the defaults.

    Args:
        environ: mapping to read from (dict[str, str] or None). None means os.environ.
    Returns:
        LlmSettings: validated settings.
    Raises:
        ValueError: if a numeric variable is not a number or a value is out of range.
    """
    env = os.environ if environ is None else environ
    return LlmSettings(
        provider=env.get(ENV_PROVIDER, Provider.ANTHROPIC),
        model=env.get(ENV_MODEL, DEFAULT_MODEL),
        timeout_seconds=float(env.get(ENV_TIMEOUT_SECONDS, DEFAULT_TIMEOUT_SECONDS)),
        max_retries=int(env.get(ENV_MAX_RETRIES, DEFAULT_MAX_RETRIES)),
        max_output_tokens=int(env.get(ENV_MAX_OUTPUT_TOKENS, DEFAULT_MAX_OUTPUT_TOKENS)),
    )
