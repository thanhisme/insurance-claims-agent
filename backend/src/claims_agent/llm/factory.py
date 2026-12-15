"""Builds the chat model from settings, with timeout and retries applied in one place."""
from claims_agent.config import Provider
from claims_agent.llm.scripted_model import ScriptedChatModel


def build_chat_model(settings, fake_replies=None):
    """Create the chat model for the chosen provider.

    Args:
        settings: which provider and model, plus timeout, retries and output cap (LlmSettings).
        fake_replies: prepared replies, used only when provider is Provider.FAKE (list[AIMessage] or None).
    Returns:
        BaseChatModel: a LangChain chat model. Keys come from the environment (ANTHROPIC_API_KEY or GEMINI_API_KEY).
    Raises:
        ValueError: if provider is Provider.FAKE without replies.
    """
    if settings.provider == Provider.FAKE:
        if fake_replies is None:
            raise ValueError("provider FAKE needs fake_replies")
        return ScriptedChatModel(replies=fake_replies)
    if settings.provider == Provider.ANTHROPIC:
        from langchain_anthropic import ChatAnthropic  # imported here so tests with the fake model do not need a key

        return ChatAnthropic(model=settings.model, timeout=settings.timeout_seconds,
                             max_retries=settings.max_retries, max_tokens=settings.max_output_tokens)
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(model=settings.model, timeout=settings.timeout_seconds,
                                  max_retries=settings.max_retries, max_output_tokens=settings.max_output_tokens)
