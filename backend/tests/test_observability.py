"""Tests for the optional Langfuse tracing switch."""
from claims_agent.observability import build_trace_callbacks


def test_no_keys_means_no_callbacks():
    assert build_trace_callbacks({}) == []


def test_missing_one_key_means_no_callbacks():
    assert build_trace_callbacks({"LANGFUSE_PUBLIC_KEY": "a", "LANGFUSE_SECRET_KEY": "b"}) == []
