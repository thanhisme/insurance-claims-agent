"""Runtime settings read from environment variables, so no key or limit is hard-coded."""
import os
from dataclasses import dataclass

PROVIDERS = ("anthropic", "gemini", "fake")


@dataclass(frozen=True)
class LlmSettings:
    """How to build the chat model.

    Args:
        provider: "anthropic", "gemini" or "fake" (str). "fake" never calls the network.
        model: model id for the provider (str, non-empty), for example "claude-haiku-5-5".
        timeout_seconds: seconds before one request is abandoned (float > 0).
        max_retries: retries after a rate-limit or network error (int >= 0).
        max_output_tokens: cap on generated tokens per call (int >= 1).
    Raises:
        ValueError: if a field is outside its limits or the provider is unknown.
    """

    provider: str = "anthropic"
    model: str = "claude-haiku-5-5"
    timeout_seconds: float = 60.0
    max_retries: int = 2
    max_output_tokens: int = 2048

    def __post_init__(self):
        """Reject values that would make every later call fail in a confusing way."""
        if self.provider not in PROVIDERS:
            raise ValueError(f"provider must be one of {PROVIDERS}, got {self.provider!r}")
        if not self.model:
            raise ValueError("model must not be empty")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be > 0")
        if self.max_retries < 0:
            raise ValueError("max_retries must be >= 0")
        if self.max_output_tokens < 1:
            raise ValueError("max_output_tokens must be >= 1")


def load_llm_settings(environ=None):
    """Build LlmSettings from CLAIMS_LLM_* environment variables, falling back to the defaults.

    Args:
        environ: mapping to read from (dict[str, str] or None). None means os.environ.
    Returns:
        LlmSettings: validated settings.
    Raises:
        ValueError: if a numeric variable is not a number or a value is out of range.
    """
    env = os.environ if environ is None else environ
    defaults = LlmSettings()
    return LlmSettings(
        provider=env.get("CLAIMS_LLM_PROVIDER", defaults.provider),
        model=env.get("CLAIMS_LLM_MODEL", defaults.model),
        timeout_seconds=float(env.get("CLAIMS_LLM_TIMEOUT_SECONDS", defaults.timeout_seconds)),
        max_retries=int(env.get("CLAIMS_LLM_MAX_RETRIES", defaults.max_retries)),
        max_output_tokens=int(env.get("CLAIMS_LLM_MAX_OUTPUT_TOKENS", defaults.max_output_tokens)),
    )
