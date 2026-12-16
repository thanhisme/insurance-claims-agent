"""The live event stream of an agent run, driven with a scripted fake model."""
import json
import threading
from uuid import uuid4

from langchain_core.messages import AIMessage

from claims_agent.llm.scripted_model import ScriptedChatModel, tool_call_reply
from claims_agent.streaming.event_callback import RunEventCallback
from claims_agent.streaming.event_stream import KEEP_ALIVE_FRAME, stream_events
from claims_agent.streaming.run_events import RunEvent, RunEventType
from claims_agent.tool_names import ToolName
from test_api import CLAIM, JUNIOR_OWNER, OTHER_JUNIOR, as_account, client  # noqa: F401  (client is a fixture)

ELSEWHERE = "CL-1004"  # assigned to A04, so the caller may not read it


def read_events(response):
    """Split a stream body into events.

    Args:
        response: the HTTP response of the stream route.
    Returns:
        list[tuple[str, dict]]: event name and data, in order; keep-alive comments are left out.
    """
    events = []
    for frame in filter(None, response.text.split("\n\n")):
        if frame.startswith(":"):
            continue
        name_line, data_line = frame.split("\n", 1)
        events.append((name_line.removeprefix("event: "), json.loads(data_line.removeprefix("data: "))))
    return events


def stream(client, account_id=JUNIOR_OWNER):
    """Run the agent on the claim through the stream route."""
    return client.post(f"/claims/{CLAIM}/run-agent/stream", headers=as_account(account_id))


def test_events_show_the_steps_in_order_and_end_with_the_result(client):  # noqa: F811
    response = stream(client)
    assert response.headers["content-type"].startswith("text/event-stream")
    events = read_events(response)
    steps = [(name, data.get("name")) for name, data in events if name in ("tool_call", "tool_result")]
    assert steps == [("tool_call", ToolName.CALCULATE_PAYOUT), ("tool_result", ToolName.CALCULATE_PAYOUT),
                     ("tool_call", ToolName.SUBMIT_FOR_APPROVAL), ("tool_result", ToolName.SUBMIT_FOR_APPROVAL)]
    assert events[0] == ("thinking", {"text": "Starting on the claim"})
    assert ("thinking", {"text": "Calculating the payout"}) in events
    assert [name for name, _ in events[-3:]] == ["token", "awaiting_approval", "done"]
    assert events[-2][1]["payout"] == 16_000_000
    assert events[-1][1]["answer"] == "The proposal was sent." and len(events[-1][1]["tool_calls"]) == 2


def test_each_paragraph_of_the_answer_is_its_own_event(client):  # noqa: F811
    client.app.state.claims.model_factory = lambda: ScriptedChatModel(replies=[AIMessage(content="First.\n\nSecond.\n\n")])
    events = read_events(stream(client))
    assert [data["text"] for name, data in events if name == "token"] == ["First.", "Second."]
    assert "awaiting_approval" not in [name for name, _ in events]


def test_a_call_the_gate_stops_is_reported_as_a_gate_event(client):  # noqa: F811
    client.app.state.claims.model_factory = lambda: ScriptedChatModel(
        replies=[tool_call_reply(ToolName.CALCULATE_PAYOUT, {"claim_id": ELSEWHERE}), AIMessage(content="Not permitted.")])
    events = read_events(stream(client))
    gate = [data for name, data in events if name == "gate"]
    assert len(gate) == 1 and gate[0]["output"].startswith("BLOCKED") and "tool_result" not in [name for name, _ in events]


def test_someone_without_access_gets_an_error_and_no_stream(client):  # noqa: F811
    assert stream(client, OTHER_JUNIOR).status_code == 403


def test_a_run_that_fails_ends_with_an_error_event_without_details(client):  # noqa: F811
    client.app.state.claims.model_factory = lambda: ScriptedChatModel(replies=[])
    events = read_events(stream(client))
    assert events[-1] == ("error", {"message": "The agent run failed (IndexError)."})


def test_the_inner_run_of_a_guarded_tool_is_never_reported():
    received = []
    callback = RunEventCallback(received.append)
    outer, inner = uuid4(), uuid4()
    callback.on_tool_start({"name": "get_customer_profile"}, "", run_id=outer, inputs={"claim_id": CLAIM})
    callback.on_tool_start({"name": "get_customer_profile"}, "", run_id=inner, parent_run_id=outer, inputs={})
    callback.on_tool_end("phone 0901234567", run_id=inner)
    callback.on_tool_end("phone ***", run_id=outer)
    assert [e.data["output"] for e in received if e.type == RunEventType.TOOL_RESULT] == ["phone ***"]


def test_a_silent_run_sends_keep_alive_comments():
    released = threading.Event()

    def work(emit):
        """Stay silent until the reader has seen a keep-alive."""
        released.wait(5)
        emit(RunEvent(RunEventType.DONE, {}))

    frames = stream_events(work, keep_alive_seconds=0.01)
    assert next(frames) == KEEP_ALIVE_FRAME
    released.set()
    assert list(frames)[-1] == "event: done\ndata: {}\n\n"
