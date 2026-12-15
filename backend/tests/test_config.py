"""Tests for the LLM settings."""
import pytest

from claims_agent.config import LlmSettings, load_llm_settings


def test_defaults_use_haiku_with_retries():
    settings = load_llm_settings({})
    assert (settings.provider, settings.model, settings.max_retries) == ("anthropic", "claude-haiku-5-5", 2)


def test_environment_overrides_defaults():
    settings = load_llm_settings({"CLAIMS_LLM_PROVIDER": "fake", "CLAIMS_LLM_TIMEOUT_SECONDS": "5", "CLAIMS_LLM_MAX_RETRIES": "0"})
    assert (settings.provider, settings.timeout_seconds, settings.max_retries) == ("fake", 5.0, 0)


@pytest.mark.parametrize("bad", [
    {"provider": "openai"}, {"model": ""}, {"timeout_seconds": 0}, {"max_retries": -1}, {"max_output_tokens": 0},
])
def test_out_of_range_values_are_rejected(bad):
    with pytest.raises(ValueError):
        LlmSettings(**bad)


def test_non_numeric_environment_value_is_rejected():
    with pytest.raises(ValueError):
        load_llm_settings({"CLAIMS_LLM_TIMEOUT_SECONDS": "soon"})
