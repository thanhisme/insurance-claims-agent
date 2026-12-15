"""Optional Langfuse tracing: on only when the application's Langfuse keys are present."""
import os

LANGFUSE_ENV_VARS = ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_BASE_URL")  # all three must be set to trace


def build_trace_callbacks(environ=None):
    """Return the LangChain callbacks that send a trace to Langfuse, or none when it is not configured.

    Args:
        environ: mapping to read from (dict[str, str] or None). None means os.environ.
    Returns:
        list: [CallbackHandler] when every variable in LANGFUSE_ENV_VARS is set, else [].
    """
    env = os.environ if environ is None else environ
    if not all(env.get(name) for name in LANGFUSE_ENV_VARS):
        return []
    from langfuse.langchain import CallbackHandler  # imported here so the fake-model tests do not start Langfuse

    return [CallbackHandler()]
