"""Experiment 3: attach Langfuse to a LangChain agent (free Gemini), then read the trace back through the API (D13).

Questions to answer: are the keys and server address right; does the trace reach Langfuse and how long does it take;
does Langfuse record tokens and cost for a Gemini model; can it be read back through the API (for the replay screen, FR9).
Run: python 03_langfuse_trace.py   (needs GEMINI_API_KEY, LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, LANGFUSE_BASE_URL)
"""
import time

from langchain.agents import create_agent
from langchain_google_genai import ChatGoogleGenerativeAI
from langfuse import get_client
from langfuse.langchain import CallbackHandler

from env_vars import require_env
from report import Report

MODEL = "gemini-3.1-flash-lite"
WAIT_SECONDS = 60  # Langfuse ingests data asynchronously, wait up to this many seconds


def add_two_numbers(a: int, b: int) -> int:
    """Add two integers.

    Args:
        a: the first number.
        b: the second number.
    """
    return a + b


def main():
    """Send one test trace to Langfuse, read it back and check the important fields."""
    for name in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_BASE_URL"):
        require_env(name)
    report = Report("Langfuse: send a trace and read it back")
    langfuse = get_client()

    with report.step("Keys and server address are valid (auth_check)") as s:
        s["ok"] = bool(langfuse.auth_check())

    trace_id = None
    with report.step("Run the agent with CallbackHandler") as s:
        llm = ChatGoogleGenerativeAI(model=MODEL, google_api_key=require_env("GEMINI_API_KEY"), max_retries=1)
        agent = create_agent(llm, [add_two_numbers], system_prompt="Use the add_two_numbers tool to add, then answer briefly.")
        t0 = time.perf_counter()
        with langfuse.start_as_current_observation(as_type="span", name="rnd-langfuse-test"):
            trace_id = langfuse.get_current_trace_id()
            agent.invoke({"messages": [("user", "Compute 17 + 25.")]}, config={"callbacks": [CallbackHandler()]})
        t1 = time.perf_counter()
        langfuse.flush()
        s["detail"] = f"agent {t1 - t0:.1f}s, flush {time.perf_counter() - t1:.1f}s, trace_id={trace_id}"

    observations = []
    with report.step(f"Read the trace's steps through the API (wait up to {WAIT_SECONDS}s)") as s:
        started = time.perf_counter()
        while time.perf_counter() - started < WAIT_SECONDS:
            try:
                response = langfuse.api.observations.get_many(trace_id=trace_id, fields="core,basic,model,usage,metrics", limit=50)
            except Exception as ex:  # waiting is pointless without read permission, report the reason right away
                body = getattr(ex, "body", None)
                reason = body.get("message") if isinstance(body, dict) else str(ex)
                s["ok"], s["detail"] = False, f"API refused: {reason}"
                break
            observations = list(response.data)
            if len(observations) >= 4:  # root span + agent chain + 2 model calls + tool: enough, stop waiting
                break
            time.sleep(3)
        if observations:
            s["detail"] = f"after {time.perf_counter() - started:.0f}s saw {len(observations)} steps"
        elif s["ok"]:
            s["ok"], s["detail"] = False, f"no steps seen after {WAIT_SECONDS}s"

    if observations:
        with report.step("Trace has the child steps (model and tool)") as s:
            kinds = sorted((o.type, o.name) for o in observations)
            s["ok"] = any(o.type == "GENERATION" for o in observations) and any(o.type == "TOOL" for o in observations)
            s["detail"] = f"{kinds}"
        generations = [o for o in observations if o.type == "GENERATION"]
        with report.step("Model steps have token counts") as s:
            usage = [g.usage_details for g in generations]
            s["ok"], s["detail"] = bool(generations) and all(usage), f"{len(generations)} model calls; usage={usage[:2]}; model={[g.model for g in generations][:2]}"
        with report.step("Model steps have a cost (USD)") as s:
            costs = [g.total_cost for g in generations]
            s["ok"] = any(c for c in costs)
            s["detail"] = f"cost={costs} (0 or None means Langfuse has no price table for this model, so cost must be computed ourselves)"
        with report.step("Each step has a latency") as s:
            latency = [(o.name, o.latency) for o in observations if o.latency is not None]
            s["ok"], s["detail"] = bool(latency), f"{latency[:4]}"
        print("View the trace in the UI:", langfuse.get_trace_url(trace_id=trace_id))
    langfuse.shutdown()
    report.finish()


if __name__ == "__main__":
    main()
