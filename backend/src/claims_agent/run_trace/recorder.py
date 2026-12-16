"""A LangChain callback that writes down every model call and tool call of one run, in memory."""
import threading
import time

from langchain_core.callbacks import BaseCallbackHandler

from claims_agent.gate.tool_guard import BLOCKED_PREFIX
from claims_agent.run_trace.pricing import cost_usd
from claims_agent.run_trace.trace import RunTrace, StepKind, TraceStep

DETAIL_CHARS = 300  # how much of a tool's arguments and result is kept for reading


class RunRecorder(BaseCallbackHandler):
    """Collects the steps of one run. Use one recorder per run and read `trace()` when the run is over.

    Tools of one model turn may run in parallel threads, so the notes are guarded by a lock.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._started_at = time.perf_counter()
        self._open = {}  # run id -> (start time, model name or tool name, arguments)
        self._steps = []
        self._model_names = set()
        self._tool_runs = set()  # ids of tool runs that count as calls
        self._nested_tool_runs = set()  # ids of tool runs inside another tool run, left out

    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kwargs):
        """Note that a model call started."""
        name = (metadata or {}).get("ls_model_name") or (serialized or {}).get("name") or "model"
        with self._lock:
            self._open[run_id] = (time.perf_counter(), name, "")

    def on_llm_end(self, response, *, run_id, **kwargs):
        """Note that a model call ended, with its token counts."""
        started, name, _ = self._take(run_id)
        usage = {}
        for generations in response.generations:
            for generation in generations:
                usage = getattr(getattr(generation, "message", None), "usage_metadata", None) or usage
        self._add(TraceStep(StepKind.MODEL, name, time.perf_counter() - started, int(usage.get("input_tokens", 0)),
                            int(usage.get("output_tokens", 0))))
        with self._lock:
            self._model_names.add(name)

    def on_llm_error(self, error, *, run_id, **kwargs):
        """Note that a model call failed."""
        started, name, _ = self._take(run_id)
        self._add(TraceStep(StepKind.MODEL, name, time.perf_counter() - started, error=type(error).__name__))

    def on_tool_start(self, serialized, input_str, *, run_id, parent_run_id=None, inputs=None, **kwargs):
        """Note that a tool call started; a tool run inside another tool run (the gate wraps each tool) is not a second call."""
        with self._lock:
            if parent_run_id is not None and parent_run_id in self._tool_runs:
                self._nested_tool_runs.add(run_id)
                return
            self._tool_runs.add(run_id)
            self._open[run_id] = (time.perf_counter(), (serialized or {}).get("name") or kwargs.get("name") or "tool",
                                  str(inputs if inputs is not None else input_str))

    def on_tool_end(self, output, *, run_id, **kwargs):
        """Note that a tool call ended; a result that starts with BLOCKED means the gate stopped it."""
        if self._is_nested(run_id):
            return
        started, name, arguments = self._take(run_id)
        text = str(getattr(output, "content", output))
        self._add(TraceStep(StepKind.TOOL, name, time.perf_counter() - started, blocked=text.startswith(BLOCKED_PREFIX),
                            detail=f"{arguments} -> {text}"[:DETAIL_CHARS]))

    def on_tool_error(self, error, *, run_id, **kwargs):
        """Note that a tool call failed."""
        if self._is_nested(run_id):
            return
        started, name, arguments = self._take(run_id)
        self._add(TraceStep(StepKind.TOOL, name, time.perf_counter() - started, error=type(error).__name__, detail=arguments[:DETAIL_CHARS]))

    def trace(self):
        """The run so far.

        Returns:
            RunTrace: the steps, the wall-clock time since the recorder was made, and the cost when the model has a known price.
        """
        with self._lock:
            steps = tuple(self._steps)
            names = set(self._model_names)
        costs = [cost_usd(name, sum(s.input_tokens for s in steps if s.name == name), sum(s.output_tokens for s in steps if s.name == name))
                 for name in names]
        total = None if not costs or any(c is None for c in costs) else sum(costs)
        return RunTrace(steps, time.perf_counter() - self._started_at, total)

    def _is_nested(self, run_id):
        """Whether a tool run sits inside another tool run and so is not counted (bool)."""
        with self._lock:
            return run_id in self._nested_tool_runs

    def _take(self, run_id):
        """Remove and return what was noted when a call started (a call that was never seen starting counts as instant)."""
        with self._lock:
            return self._open.pop(run_id, (time.perf_counter(), "unknown", ""))

    def _add(self, step):
        """Append a finished step."""
        with self._lock:
            self._steps.append(step)
