"""Usage per day and blocked actions on the dashboard."""
from langchain_core.messages import AIMessage

from claims_agent.llm.scripted_model import ScriptedChatModel, tool_call_reply
from claims_agent.run_trace.usage import RunKind, RunUsage
from claims_agent.tool_names import ToolName
from test_api import CLAIM, JUNIOR_OWNER, MANAGER, OTHER_JUNIOR, as_account, client  # noqa: F401  (client is a fixture)


def figures(client, account_id):
    """Read the dashboard as one account."""
    return client.get("/dashboard", headers=as_account(account_id)).json()


def scripted(client, replies):
    """Make the next runs use a fresh fake model with these replies."""
    client.app.state.claims.model_factory = lambda: ScriptedChatModel(replies=list(replies))


def test_a_claim_run_is_counted_for_those_who_may_see_the_claim(client):  # noqa: F811
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    (record,) = client.app.state.claims.usage_log.all_usage()
    assert (record.kind, record.claim_id, record.actor, record.model_calls, record.blocked_calls) == (
        RunKind.CLAIM_RUN, CLAIM, JUNIOR_OWNER, 3, 0)
    (day,) = figures(client, JUNIOR_OWNER)["usage_by_day"]
    assert (day["runs"], day["model_calls"], day["cost_usd"]) == (1, 3, None)  # the fake model has no price
    assert figures(client, OTHER_JUNIOR)["usage_by_day"] == []


def test_a_call_the_gate_stops_is_counted(client):  # noqa: F811
    scripted(client, [tool_call_reply(ToolName.GET_CLAIM_SUMMARY, {"claim_id": CLAIM}), AIMessage(content="Not permitted.")])
    client.post("/copilot/ask", json={"question": "Summarize it.", "view": "dashboard"}, headers=as_account(OTHER_JUNIOR))
    assert figures(client, OTHER_JUNIOR)["blocked_actions"] == 1
    assert figures(client, MANAGER)["blocked_actions"] == 1
    # A question to the assistant is about no claim, so another junior does not count it.
    assert figures(client, JUNIOR_OWNER)["blocked_actions"] == 0


def test_a_payment_the_gate_stops_is_counted(client):  # noqa: F811
    state = client.app.state.claims
    state.payment_service.usage_log = state.usage_log
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    state.repository.set_fraud_flag(CLAIM)
    client.post(f"/proposals/{CLAIM}/approve", json={}, headers=as_account(JUNIOR_OWNER))
    body = figures(client, MANAGER)
    assert body["blocked_actions"] == 1 and body["usage_by_day"][0]["runs"] == 1  # the payment is not a model run


def test_a_run_that_fails_is_still_counted(client):  # noqa: F811
    scripted(client, [tool_call_reply(ToolName.CALCULATE_PAYOUT, {"claim_id": CLAIM})])  # no second reply: the model call fails
    try:
        client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    except IndexError:
        pass
    (record,) = client.app.state.claims.usage_log.all_usage()
    assert record.model_calls == 2


def test_days_are_listed_newest_first_and_a_known_price_adds_up(client):  # noqa: F811
    log = client.app.state.claims.usage_log
    for when, cost in (("2026-12-15T09:00:00", 0.25), ("2026-12-16T09:00:00", 0.5), ("2026-12-16T10:00:00", 0.25)):
        log.record(RunUsage(when, RunKind.CHAT, CLAIM, JUNIOR_OWNER, 1, 10, 5, cost, 0))
    days = figures(client, MANAGER)["usage_by_day"]
    assert [(d["day"], d["runs"], d["cost_usd"]) for d in days] == [("2026-12-16", 2, 0.75), ("2026-12-15", 1, 0.25)]
