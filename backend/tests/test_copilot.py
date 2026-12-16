"""The read-only Q&A assistant: what it can read, what it refuses and what it can never do (UJ-16)."""
import json

from langchain_core.messages import AIMessage, SystemMessage, ToolMessage

from claims_agent.copilot.copilot_tools import build_copilot_tools
from claims_agent.gate.tool_guard import BLOCKED_PREFIX
from claims_agent.gate.tool_groups import WRITE_TOOLS
from claims_agent.llm.scripted_model import ScriptedChatModel, tool_call_reply
from claims_agent.tool_names import ToolName
from test_api import CLAIM, JUNIOR_OWNER, MANAGER, OTHER_JUNIOR, as_account, client  # noqa: F401  (client is a fixture)

ANSWER = "Here is what I found."


def ask(client, account_id, tool, arguments, view="dashboard", claim_id=None):
    """Ask one question while the scripted model calls one tool and then answers.

    Returns:
        tuple: (response, the fake model, so a test can read what the model was shown).
    """
    model = ScriptedChatModel(replies=[tool_call_reply(tool, arguments), AIMessage(content=ANSWER)])
    client.app.state.claims.model_factory = lambda: model
    response = client.post("/copilot/ask", json={"question": "Tell me.", "view": view, "claim_id": claim_id},
                           headers=as_account(account_id))
    return response, model


def tool_output(model):
    """The text the tool gave back to the model."""
    return next(str(m.content) for m in model.calls[-1] if isinstance(m, ToolMessage))


def test_it_has_no_tool_that_changes_anything(client):  # noqa: F811
    state = client.app.state.claims
    tools = build_copilot_tools(state.repository, state.approval_queue, state.audit_log, state.payment_service.ledger,
                                state.review_service, state.usage_log, state.accounts[MANAGER].identity, "2026-12-16T10:00:00", lambda shown: None)
    names = {tool.name for tool in tools}
    assert names == {ToolName.GET_DASHBOARD_FIGURES, ToolName.GET_CLAIM_SUMMARY, ToolName.FILTER_CLAIMS}
    assert not names & WRITE_TOOLS


def test_a_junior_asking_about_another_adjusters_claim_is_refused(client):  # noqa: F811
    description = client.app.state.claims.repository.get_claim(CLAIM)["description"]
    response, model = ask(client, OTHER_JUNIOR, ToolName.GET_CLAIM_SUMMARY, {"claim_id": CLAIM})
    assert response.status_code == 200
    assert tool_output(model).startswith(BLOCKED_PREFIX) and "G04" in tool_output(model)
    assert all(description not in str(m.content) for call in model.calls for m in call)


def test_the_owner_gets_the_claim_with_its_waiting_proposal(client):  # noqa: F811
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    response, model = ask(client, JUNIOR_OWNER, ToolName.GET_CLAIM_SUMMARY, {"claim_id": CLAIM}, "claims", CLAIM)
    body = response.json()
    assert body["answer"] == ANSWER and body["tool_names"] == [ToolName.GET_CLAIM_SUMMARY] and body["shown_claims"] is None
    assert "waiting_approval" in tool_output(model) and "16000000" in tool_output(model)
    system = next(m for m in model.calls[0] if isinstance(m, SystemMessage))
    assert f"The open claim is {CLAIM}" in system.text


def test_the_longest_waiting_proposal_comes_from_the_queue_of_the_caller(client):  # noqa: F811
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    _, model = ask(client, JUNIOR_OWNER, ToolName.GET_DASHBOARD_FIGURES, {})
    figures = json.loads(tool_output(model))
    assert figures["queue_size"] == 1 and figures["longest_waiting"][0]["claim_id"] == CLAIM
    _, model = ask(client, OTHER_JUNIOR, ToolName.GET_DASHBOARD_FIGURES, {})
    assert json.loads(tool_output(model))["longest_waiting"] == []


def test_filtering_puts_every_matching_claim_on_the_page(client):  # noqa: F811
    response, model = ask(client, MANAGER, ToolName.FILTER_CLAIMS, {"status": "submitted"})
    shown = response.json()["shown_claims"]
    assert (shown["status"], shown["fraud_flagged"], len(shown["claim_ids"])) == ("submitted", False, 93)
    assert json.loads(tool_output(model))["total"] == 93 and len(json.loads(tool_output(model))["claim_ids"]) == 20


def test_filtering_the_fraud_flag_shows_only_what_the_caller_may_see(client):  # noqa: F811
    repository = client.app.state.claims.repository
    repository.set_fraud_flag(CLAIM)
    flagged = ask(client, MANAGER, ToolName.FILTER_CLAIMS, {"fraud_flagged": True})[0].json()["shown_claims"]["claim_ids"]
    assert CLAIM in flagged
    other = ask(client, OTHER_JUNIOR, ToolName.FILTER_CLAIMS, {"fraud_flagged": True})[0].json()["shown_claims"]["claim_ids"]
    assert CLAIM not in other


def test_the_open_claim_is_checked_before_the_model_is_called(client):  # noqa: F811
    for claim_id, expected in ((CLAIM, 403), ("CL-9999", 404)):
        response, model = ask(client, OTHER_JUNIOR, ToolName.GET_DASHBOARD_FIGURES, {}, "claims", claim_id)
        assert response.status_code == expected and model.calls == []


def test_it_needs_an_account_and_a_question(client):  # noqa: F811
    assert client.post("/copilot/ask", json={"question": "Hi", "view": "claims"}).status_code == 401
    assert client.post("/copilot/ask", json={"question": "", "view": "claims"}, headers=as_account(MANAGER)).status_code == 422
