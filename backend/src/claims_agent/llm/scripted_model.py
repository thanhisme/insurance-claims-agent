"""A fake chat model that replays prepared replies, so tests cost nothing and need no network."""
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field


class ScriptedChatModel(BaseChatModel):
    """Return the prepared AIMessage objects one by one, in order.

    Args:
        replies: messages to return, first call gets the first one (list[AIMessage]).
    Raises:
        IndexError: from a call when every prepared reply has already been used.
    """

    replies: list[AIMessage]
    calls: list[list] = Field(default_factory=list)  # input messages of each call, for assertions in tests

    @property
    def _llm_type(self):
        """Name LangChain shows in traces."""
        return "scripted-fake"

    def bind_tools(self, tools, **kwargs):
        """Accept tool binding so structured output and agents work; the replies decide the tool calls.

        Args:
            tools: ignored (list).
        Returns:
            ScriptedChatModel: self.
        """
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        """Pop the next prepared reply.

        Args:
            messages: the conversation sent to the model (list[BaseMessage]); recorded in `calls`.
        Returns:
            ChatResult: holding the next reply.
        Raises:
            IndexError: if no prepared reply is left.
        """
        if len(self.calls) >= len(self.replies):
            raise IndexError(f"ScriptedChatModel has {len(self.replies)} replies but was called {len(self.calls) + 1} times")
        self.calls.append(list(messages))
        return ChatResult(generations=[ChatGeneration(message=self.replies[len(self.calls) - 1])])


def tool_call_reply(tool_name, arguments):
    """Prepare a reply in which the model "calls" one tool, the form structured output arrives in.

    Args:
        tool_name: name of the tool or schema the model is asked to fill (str).
        arguments: the arguments the model returns (dict).
    Returns:
        AIMessage: a message with one tool call.
    """
    return AIMessage(content="", tool_calls=[{"name": tool_name, "args": arguments, "id": f"call-{tool_name}"}])
