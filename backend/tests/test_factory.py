"""Tests for the model factory."""
import pytest
from langchain_core.messages import AIMessage

from claims_agent.config import LlmSettings
from claims_agent.llm.factory import build_chat_model
from claims_agent.llm.scripted_model import ScriptedChatModel


def test_fake_provider_returns_the_scripted_model():
    model = build_chat_model(LlmSettings(provider="fake"), fake_replies=[AIMessage(content="hi")])
    assert isinstance(model, ScriptedChatModel)
    assert model.invoke("hello").content == "hi"


def test_fake_provider_without_replies_is_an_error():
    with pytest.raises(ValueError):
        build_chat_model(LlmSettings(provider="fake"))


def test_anthropic_model_gets_timeout_and_retries(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")  # constructing the client needs a key, nothing is sent
    model = build_chat_model(LlmSettings(provider="anthropic", timeout_seconds=7, max_retries=1, max_output_tokens=100))
    assert model.model == "claude-haiku-5-5"
    assert model.default_request_timeout == 7 and model.max_retries == 1 and model.max_tokens == 100
