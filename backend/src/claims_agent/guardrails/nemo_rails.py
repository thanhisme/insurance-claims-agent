"""NeMo Guardrails as agent middleware: regex rails that stop a message before the model sees it, and an answer before it leaves."""
import os
from pathlib import Path

CONFIG_DIR = Path(__file__).with_name("nemo_config")
BLOCKED_MESSAGE = "Request blocked by a safety rule."
ENV_NEMO_RAILS = "CLAIMS_NEMO_RAILS"  # "off" turns the NeMo rails off
OFF_VALUE = "off"


def nemo_rails_enabled(environ=None):
    """Whether the NeMo rails are on. They are on unless CLAIMS_NEMO_RAILS is "off".

    Args:
        environ: mapping to read from (dict[str, str] or None). None means os.environ.
    Returns:
        bool: True when the rails should be built.
    """
    env = os.environ if environ is None else environ
    return env.get(ENV_NEMO_RAILS, "").strip().lower() != OFF_VALUE


def build_nemo_middleware(config_dir=CONFIG_DIR):
    """Create the NeMo middleware. Build it once and share it; it holds no conversation.

    NeMo 0.25.0 has faults that this class works around by giving NeMo's checker only what it needs:
    - Message content that is a list of blocks (Gemini and Claude return those) makes the regex rail raise, so a harmless
      answer is blocked. The content is joined into plain text first.
    - When the conversation holds a tool call and its result, NeMo answers "modified" with empty text and the middleware
      blanks the user's message or the final answer. So the input rail sees only a fresh message of a person, and the
      output rail only the final answer (one without tool calls) with the question before it.
    Any error while checking blocks the message (fail closed).

    Args:
        config_dir: folder with config.yml (Path or str).
    Returns:
        GuardrailsMiddleware: for the `middleware` list of an agent.
    Raises:
        ValueError: if the config cannot be read.
    """
    from langchain.agents.middleware import hook_config
    from langchain_core.messages import AIMessage, HumanMessage
    from nemoguardrails.integrations.langchain.middleware import GuardrailsMiddleware
    from nemoguardrails.rails.llm.options import RailStatus, RailType

    class TextContentGuardrailsMiddleware(GuardrailsMiddleware):
        """GuardrailsMiddleware that checks only a person's new message and the final answer, as plain text."""

        def _convert_to_rails_messages(self, messages):
            """Convert messages as NeMo does, then flatten list-of-blocks content to text."""
            converted = super()._convert_to_rails_messages(messages)
            for item in converted:
                if isinstance(item.get("content"), list):
                    item["content"] = "".join(b.get("text", "") for b in item["content"] if isinstance(b, dict))
            return converted

        async def _blocked(self, messages, rail_type):
            """Ask NeMo whether these messages are blocked.

            Args:
                messages: the messages to check (list[BaseMessage]).
                rail_type: RailType.INPUT or RailType.OUTPUT.
            Returns:
                bool: True when NeMo blocks them or the check itself fails.
            """
            try:
                result = await self.rails.check_async(self._convert_to_rails_messages(messages), rail_types=[rail_type])
            except Exception:
                return True
            return result.status == RailStatus.BLOCKED

        @hook_config(can_jump_to=["end"])
        async def abefore_model(self, state, runtime):
            """Stop a fresh message of a person that a rail blocks; the model is not called."""
            messages = state.get("messages", [])
            if not messages or not isinstance(messages[-1], HumanMessage):
                return None
            if await self._blocked([messages[-1]], RailType.INPUT):
                return {"messages": [AIMessage(content=self.blocked_input_message)], "jump_to": "end"}
            return None

        async def aafter_model(self, state, runtime):
            """Replace a final answer that a rail blocks."""
            messages = state.get("messages", [])
            if len(messages) < 2 or not isinstance(messages[-1], AIMessage) or messages[-1].tool_calls:
                return None
            question = next((m for m in reversed(messages) if isinstance(m, HumanMessage)), None)
            checked = [question, messages[-1]] if question else [messages[-1]]
            if await self._blocked(checked, RailType.OUTPUT):
                return {"messages": [AIMessage(content=self.blocked_output_message, id=messages[-1].id)]}  # same id: replaces it
            return None

    # config_path, not config_yaml: NeMo 0.25.0 silently ignores config_yaml
    return TextContentGuardrailsMiddleware(config_path=str(config_dir), blocked_input_message=BLOCKED_MESSAGE,
                                           blocked_output_message=BLOCKED_MESSAGE)
