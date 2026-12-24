"""Every wait on another service has a limit, and a run is always cut off before the hosting service would cut it off."""
import re
from pathlib import Path

import pytest

from claims_agent.agent.run_limits import DEFAULT_MAX_SECONDS
from claims_agent.api.supabase_tokens import FETCH_TIMEOUT_SECONDS, SupabaseTokenVerifier
from claims_agent.config import DEFAULT_MAX_RETRIES, DEFAULT_TIMEOUT_SECONDS, LlmSettings
from claims_agent.llm.factory import build_chat_model
from claims_agent.rag.embedders import REQUEST_TIMEOUT_SECONDS, OpenRouterEmbedder  # noqa: F401

VARIABLES_FILE = Path(__file__).resolve().parents[2] / "infra" / "terraform" / "variables.tf"


def terraform_default_seconds(variable):
    """Read the default of a number variable in the Terraform file.

    Args:
        variable: the variable name, for example "timeout_seconds" (str).
    Returns:
        int: the default value.
    """
    text = VARIABLES_FILE.read_text(encoding="utf-8")
    return int(re.search(rf'variable "{variable}" \{{.*?default\s*=\s*(\d+)', text, re.DOTALL).group(1))


def test_a_run_is_cut_off_before_the_function_is(monkeypatch):
    slowest_model_call = DEFAULT_TIMEOUT_SECONDS * (DEFAULT_MAX_RETRIES + 1)  # the time limit is checked only before a model call
    assert DEFAULT_MAX_SECONDS + slowest_model_call < terraform_default_seconds("timeout_seconds")


@pytest.mark.parametrize("provider,key_variable", [("anthropic", "ANTHROPIC_API_KEY"), ("gemini", "GOOGLE_API_KEY")])
def test_each_model_provider_gets_the_timeout_and_the_retries_of_the_settings(monkeypatch, provider, key_variable):
    monkeypatch.setenv(key_variable, "test-key-not-real")  # constructing the client needs a key, nothing is sent
    model = build_chat_model(LlmSettings(provider=provider, timeout_seconds=7, max_retries=1, max_output_tokens=100))
    assert 7 in (getattr(model, "default_request_timeout", None), getattr(model, "timeout", None)) and model.max_retries == 1


def test_downloading_the_sign_in_keys_gives_up_after_a_limit():
    assert SupabaseTokenVerifier("https://project.supabase.co").keys.timeout == FETCH_TIMEOUT_SECONDS <= 10


def test_the_embedding_provider_is_asked_with_a_time_limit():
    assert 0 < REQUEST_TIMEOUT_SECONDS <= 30
