"""Stops an agent run that reaches one of its caps, and records which cap it was."""
import threading
import time
from enum import StrEnum

from langchain.agents.middleware import AgentMiddleware, hook_config
from langchain_core.messages import AIMessage, ToolMessage

STOP_REASON_KEY = "claims_stop_reason"  # key in the closing message's response_metadata


class StopReason(StrEnum):
    """Which cap ended a run."""

    MAX_MODEL_CALLS = "max_model_calls"
    MAX_TOOL_CALLS = "max_tool_calls"
    MAX_SECONDS = "max_seconds"
    MAX_TOTAL_TOKENS = "max_total_tokens"


STOP_TEXT = {
    StopReason.MAX_MODEL_CALLS: "Stopped: the agent reached its limit of model calls. The claim was not finished.",
    StopReason.MAX_TOOL_CALLS: "Stopped: the agent reached its limit of tool calls. The claim was not finished.",
    StopReason.MAX_SECONDS: "Stopped: the agent ran out of time. The claim was not finished.",
    StopReason.MAX_TOTAL_TOKENS: "Stopped: the agent reached its token budget. The claim was not finished.",
}
TOOL_LIMIT_TEXT = "BLOCKED: the tool call limit of this run is reached, this call was not made."


class RunLimitMiddleware(AgentMiddleware):
    """Enforce RunLimits on one agent. Use one instance per agent; its counters restart when a run starts.

    Args:
        limits: the caps (RunLimits).
        clock: returns seconds on a steady clock (callable returning float); tests replace it.
    """

    def __init__(self, limits, clock=time.monotonic):
        super().__init__()
        self._limits = limits
        self._clock = clock
        self._lock = threading.Lock()  # tools of one model turn may run in parallel threads
        self._started_at = clock()
        self._first_message_of_run = 0  # a saved conversation holds earlier runs, which must not count
        self._tool_calls = 0
        self._tool_call_refused = False

    def before_agent(self, state, runtime):
        """Restart the clock and the counts for a new run.

        Args:
            state: the agent state (dict); its "messages" tell where this run starts.
            runtime: the LangGraph runtime, not read.
        Returns:
            None: the state is not changed.
        """
        with self._lock:
            self._started_at = self._clock()
            self._tool_calls = 0
            self._tool_call_refused = False
            self._first_message_of_run = len(state["messages"])
        return None

    @hook_config(can_jump_to=["end"])
    def before_model(self, state, runtime):
        """End the run with a stop message when a cap is reached; otherwise let the model be called.

        Args:
            state: the agent state; its "messages" hold the conversation so far (dict).
            runtime: the LangGraph runtime, not read.
        Returns:
            dict or None: a jump to the end with the stop message, or None to go on.
        """
        reason = self._reached(state["messages"])
        if reason is None:
            return None
        closing = AIMessage(content=STOP_TEXT[reason], response_metadata={STOP_REASON_KEY: str(reason)})
        return {"jump_to": "end", "messages": [closing]}

    def wrap_tool_call(self, request, handler):
        """Run the tool, or refuse before its body runs when this run already made its allowed calls.

        Args:
            request: the tool call (ToolCallRequest); its tool_call holds id and name.
            handler: runs the tool (callable).
        Returns:
            ToolMessage: the tool's result, or an error message when refused.
        """
        with self._lock:
            refused = self._tool_calls >= self._limits.max_tool_calls
            if refused:
                self._tool_call_refused = True
            else:
                self._tool_calls += 1
        if refused:
            call = request.tool_call
            return ToolMessage(content=TOOL_LIMIT_TEXT, tool_call_id=call["id"], name=call["name"], status="error")
        return handler(request)

    def _reached(self, messages):
        """Find the first cap the run has reached.

        Args:
            messages: the whole saved conversation (list[BaseMessage]); only what comes after the start of this run is counted.
        Returns:
            StopReason or None: the reason to stop, None while every cap has room.
        """
        model_messages = [m for m in messages[self._first_message_of_run:] if isinstance(m, AIMessage)]
        tokens = sum((m.usage_metadata or {}).get("total_tokens", 0) for m in model_messages)
        if self._clock() - self._started_at >= self._limits.max_seconds:
            return StopReason.MAX_SECONDS
        if tokens >= self._limits.max_total_tokens:
            return StopReason.MAX_TOTAL_TOKENS
        if self._tool_call_refused:
            return StopReason.MAX_TOOL_CALLS
        if len(model_messages) >= self._limits.max_model_calls:
            return StopReason.MAX_MODEL_CALLS
        return None


def stop_reason_of(messages):
    """Tell whether a run was ended by a cap.

    Args:
        messages: the conversation the run returned (list[BaseMessage]).
    Returns:
        StopReason or None: the cap that ended the run, None for a run that finished by itself.
    """
    for message in reversed(messages):
        if isinstance(message, AIMessage) and STOP_REASON_KEY in message.response_metadata:
            return StopReason(message.response_metadata[STOP_REASON_KEY])
    return None
