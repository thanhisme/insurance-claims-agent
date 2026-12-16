"""A LangChain callback that reports each step of a run while it happens."""
import threading

from langchain_core.callbacks import BaseCallbackHandler

from claims_agent.gate.tool_guard import BLOCKED_PREFIX
from claims_agent.streaming.run_events import RunEvent, RunEventType
from claims_agent.tool_names import ToolName

PREVIEW_CHARS = 500  # a live line shows the start of a result; the final event carries the whole of it
THINKING_TEXT = "Deciding the next step"
UNNAMED_STEP_TEXT = "Working on the claim"
STEP_TEXTS = {
    ToolName.SEARCH_POLICY: "Searching the policy clauses",
    ToolName.SEARCH_PAST_CLAIMS: "Looking for similar past claims",
    ToolName.GET_CLAIM_DETAILS: "Reading the claim",
    ToolName.GET_CUSTOMER_PROFILE: "Reading the customer's history",
    ToolName.CHECK_CLAIM_VALIDITY: "Checking policy validity",
    ToolName.CHECK_FRAUD_SIGNALS: "Checking fraud signals",
    ToolName.CALCULATE_PAYOUT: "Calculating the payout",
    ToolName.GET_ADJUSTMENT_SUGGESTION: "Looking at past reviewer adjustments",
    ToolName.REQUEST_MORE_INFO: "Asking for missing information",
    ToolName.SUBMIT_FOR_APPROVAL: "Sending the proposal to a reviewer",
    ToolName.AUTO_APPROVE_CLAIM: "Checking whether the claim can be approved automatically",
    ToolName.FLAG_FRAUD: "Flagging the claim for fraud review",
}


class RunEventCallback(BaseCallbackHandler):
    """Turns model and tool callbacks of one run into events. Use one per run.

    A guarded tool runs the real tool inside itself. Only the outer call is reported: the inner result has not
    been through the gate, so it may hold personal data that must not leave the server.

    Args:
        emit: receives each event as it happens (callable taking a RunEvent); it must be safe to call from several threads.
    """

    def __init__(self, emit):
        self._emit = emit
        self._lock = threading.Lock()  # tools of one model turn may run in parallel threads
        self._calls = {}  # run id of an outer tool call -> tool name
        self._outer_runs = set()

    def on_chat_model_start(self, serialized, messages, **kwargs):
        """Report that the model is choosing what to do next."""
        self._emit(RunEvent(RunEventType.THINKING, {"text": THINKING_TEXT}))

    def on_tool_start(self, serialized, input_str, *, run_id, parent_run_id=None, inputs=None, **kwargs):
        """Report a tool call, unless it is the inner run of a guarded tool."""
        name = (serialized or {}).get("name") or kwargs.get("name") or "tool"
        with self._lock:
            if parent_run_id is not None and parent_run_id in self._outer_runs:
                return
            self._outer_runs.add(run_id)
            self._calls[run_id] = name
        arguments = inputs if isinstance(inputs, dict) else {"input": input_str}
        self._emit(RunEvent(RunEventType.THINKING, {"text": STEP_TEXTS.get(name, UNNAMED_STEP_TEXT)}))
        self._emit(RunEvent(RunEventType.TOOL_CALL, {"name": str(name), "arguments": arguments}))

    def on_tool_end(self, output, *, run_id, **kwargs):
        """Report what a tool gave back; a BLOCKED result is reported as the gate stopping the call."""
        name = self._finish(run_id)
        if name is None:
            return
        text = str(getattr(output, "content", output))
        event_type = RunEventType.GATE if text.startswith(BLOCKED_PREFIX) else RunEventType.TOOL_RESULT
        self._emit(RunEvent(event_type, {"name": str(name), "output": text[:PREVIEW_CHARS]}))

    def on_tool_error(self, error, *, run_id, **kwargs):
        """Report that a tool failed, naming only the kind of error."""
        name = self._finish(run_id)
        if name is not None:
            self._emit(RunEvent(RunEventType.TOOL_RESULT, {"name": str(name), "output": f"Failed: {type(error).__name__}"}))

    def _finish(self, run_id):
        """Name of the outer call that just ended, or None for an inner or unknown run."""
        with self._lock:
            return self._calls.pop(run_id, None)
