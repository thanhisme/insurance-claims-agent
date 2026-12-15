"""Experiment 2: a LangChain agent running on free Gemini, writing its own trace through a callback (D13, option A).

Questions to answer: does the LangChain callback give enough hooks to record LLM calls, tool calls, tokens and timing;
where do the token counts live in the result; does Gemini return structured JSON (Mem0 needs it). Calls Gemini a few times, free tier.
Run: python 02_gemini_own_trace.py   (needs GEMINI_API_KEY)
"""
import time

from langchain.agents import create_agent
from langchain_core.callbacks import BaseCallbackHandler
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel

from env_vars import require_env
from report import Report

MODEL = "gemini-3.1-flash-lite"  # free model, cheapest of the Flash-Lite group (Google pricing page, 2026-12-15)


class TraceRecorder(BaseCallbackHandler):
    """Callback that records each model and tool call: name, time, tokens, error.

    Attributes:
        events: list of dicts, each one a finished event (kind, name, seconds, tokens, error).
    """

    def __init__(self):
        self.events = []
        self._started = {}

    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
        """Record the start time of a model call."""
        self._started[run_id] = time.perf_counter()

    def on_llm_end(self, response, *, run_id, **kwargs):
        """Record a finished model call, taking the token counts from the returned message's usage_metadata."""
        message = response.generations[0][0].message
        usage = getattr(message, "usage_metadata", None) or {}
        self.events.append({"kind": "llm", "name": MODEL, "seconds": time.perf_counter() - self._started.pop(run_id, time.perf_counter()),
                            "tokens": usage, "error": "", "tool_calls": [c["name"] for c in message.tool_calls]})

    def on_tool_start(self, serialized, input_str, *, run_id, **kwargs):
        """Record the start time of a tool call."""
        self._started[run_id] = time.perf_counter()
        self._started[("name", run_id)] = serialized.get("name", "?")

    def on_tool_end(self, output, *, run_id, **kwargs):
        """Record a finished tool call."""
        self.events.append({"kind": "tool", "name": self._started.pop(("name", run_id), "?"),
                            "seconds": time.perf_counter() - self._started.pop(run_id, time.perf_counter()), "tokens": {}, "error": ""})

    def on_tool_error(self, error, *, run_id, **kwargs):
        """Record a tool call that failed."""
        self.events.append({"kind": "tool", "name": self._started.pop(("name", run_id), "?"), "seconds": 0, "tokens": {}, "error": str(error)})


def add_two_numbers(a: int, b: int) -> int:
    """Add two integers.

    Args:
        a: the first number.
        b: the second number.
    """
    return a + b


class VehicleInfo(BaseModel):
    """Vehicle information extracted from one sentence, used to try structured output."""

    plate_number: str
    incident_type: str


def main():
    """Run the agent with the trace callback and check the points we need to know."""
    report = Report(f"Gemini ({MODEL}) + LangChain + own trace callback")
    llm = ChatGoogleGenerativeAI(model=MODEL, google_api_key=require_env("GEMINI_API_KEY"), max_retries=1)
    recorder = TraceRecorder()

    with report.step("Agent calls the tool and answers correctly (17 + 25)") as s:
        agent = create_agent(llm, [add_two_numbers], system_prompt="Use the add_two_numbers tool to add, then answer briefly.")
        result = agent.invoke({"messages": [("user", "Compute 17 + 25.")]}, config={"callbacks": [recorder]})
        answer = result["messages"][-1].content
        answer = answer if isinstance(answer, str) else str(answer)
        s["ok"], s["detail"] = "42" in answer, f"answer: {answer[:80]!r}"

    with report.step("Callback captures the model call, with token counts") as s:
        llm_events = [e for e in recorder.events if e["kind"] == "llm"]
        s["ok"] = bool(llm_events) and all(e["tokens"].get("input_tokens", 0) > 0 for e in llm_events)
        s["detail"] = f"{len(llm_events)} calls; sample usage: {llm_events[0]['tokens'] if llm_events else None}"

    with report.step("Callback captures the tool call") as s:
        tool_events = [e for e in recorder.events if e["kind"] == "tool"]
        s["ok"], s["detail"] = bool(tool_events), f"{[(e['name'], round(e['seconds'], 3)) for e in tool_events]}"

    with report.step("Structured output (JSON matching a schema)") as s:
        out = llm.with_structured_output(VehicleInfo).invoke("Xe 51A-123.45 bị ngập nước ở hầm gửi xe.")  # Vietnamese input on purpose: the product's input language
        s["ok"], s["detail"] = isinstance(out, VehicleInfo), repr(out)

    print("\nRecorded events:")
    for e in recorder.events:
        print(f"  {e['kind']:4} {e['name']:24} {e['seconds']:.2f}s tokens={e['tokens']} calls={e.get('tool_calls', '')}")
    report.finish()


if __name__ == "__main__":
    main()
