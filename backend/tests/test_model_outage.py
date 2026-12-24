"""The model fails or times out in the middle of a run: the person hears a clear error, and nothing is half written or written twice.

A run on CL-1002 makes three model calls: the first asks for the payout, the second submits the proposal, the third writes the
answer. The model is made to fail at each of them.
"""
import pytest
from fastapi.testclient import TestClient

from claims_agent.llm.scripted_model import ScriptedChatModel
from test_api import CLAIM, JUNIOR_OWNER, MANAGER, agent_replies, as_account
from test_api import client  # noqa: F401  the in-memory app
from test_run_stream import read_events, stream

MODEL_CALLS_IN_A_RUN = 3
BEFORE_ANY_WRITE = (0, 1)  # the payout is only calculated; nothing is stored yet
AFTER_THE_PROPOSAL = 2  # the proposal is stored, the answer is not
COPILOT_QUESTION = {"question": "How many claims wait for a decision?", "view": "claims"}


class ModelOutage(Exception):
    """What a model provider raises when it times out or is unreachable."""


class FailingModel(ScriptedChatModel):
    """A scripted model that fails when it is asked for one particular call.

    Args:
        fail_at: the call that fails, counted from 0 (int).
    """

    fail_at: int

    def _generate(self, messages, stop=None, run_manager=None, **keywords):
        """Reply as scripted, or raise ModelOutage at the call that must fail.

        Args:
            messages: the conversation sent to the model (list[BaseMessage]).
        Returns:
            ChatResult: the next prepared reply.
        Raises:
            ModelOutage: at the call number `fail_at`.
        """
        if len(self.calls) == self.fail_at:
            raise ModelOutage("the provider did not answer in time")
        return super()._generate(messages, stop, run_manager, **keywords)


def fail_model_at(client, call_number):  # noqa: F811
    """Make the next runs of the app use a model that fails at one call.

    Args:
        client: the test client (TestClient).
        call_number: which call fails, counted from 0 (int).
    """
    client.app.state.claims.model_factory = lambda: FailingModel(replies=agent_replies(), fail_at=call_number)


def heal_model(client):  # noqa: F811
    """Give the app a working model again, as when the provider is back.

    Args:
        client: the test client (TestClient).
    """
    client.app.state.claims.model_factory = lambda: ScriptedChatModel(replies=agent_replies())


def writes_of(client):  # noqa: F811
    """What a run left in the stores for CL-1002.

    Args:
        client: the test client (TestClient).
    Returns:
        dict: the number of waiting proposals (0 or 1), of payments, and of audit events by type.
    """
    state = client.app.state.claims
    events = [str(event.event_type) for event in state.audit_log.events_for(CLAIM)]
    return {"proposals": len(state.approval_queue.all_pending()), "payments": len(state.payment_service.ledger.all_payments()),
            "events": sorted(events)}


@pytest.fixture
def failing_client(client):  # noqa: F811
    """The same app, whose test client answers 500 when the server code raises, as a deployed server does.

    Returns:
        TestClient: over the same app and stores as `client`.
    """
    return TestClient(client.app, raise_server_exceptions=False)


@pytest.mark.parametrize("call_number", range(MODEL_CALLS_IN_A_RUN))
def test_a_streamed_run_whose_model_fails_ends_with_a_clear_error_and_no_answer(client, call_number):  # noqa: F811
    fail_model_at(client, call_number)
    events = read_events(stream(client))
    names = [name for name, _ in events]
    assert events[-1] == ("error", {"message": "The agent run failed (ModelOutage)."})
    assert "done" not in names and "token" not in names


@pytest.mark.parametrize("call_number", BEFORE_ANY_WRITE)
def test_a_model_that_fails_before_the_proposal_leaves_nothing_behind_and_the_run_can_be_repeated(client, call_number):  # noqa: F811
    before = writes_of(client)
    fail_model_at(client, call_number)
    read_events(stream(client))
    assert writes_of(client) == before
    heal_model(client)
    body = client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER)).json()
    assert body["proposal"]["payout"] == 16_000_000
    assert writes_of(client)["proposals"] == 1 and writes_of(client)["payments"] == 0


def test_a_model_that_fails_after_the_proposal_keeps_exactly_that_one_proposal_and_a_repeat_adds_none(client):  # noqa: F811
    fail_model_at(client, AFTER_THE_PROPOSAL)
    read_events(stream(client))
    after_failure = writes_of(client)
    assert after_failure["proposals"] == 1 and after_failure["payments"] == 0
    heal_model(client)
    assert client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER)).status_code == 409  # it waits for a person
    assert writes_of(client) == after_failure


def test_the_person_can_still_decide_the_proposal_after_the_model_failed_and_it_is_paid_once(client):  # noqa: F811
    fail_model_at(client, AFTER_THE_PROPOSAL)
    read_events(stream(client))
    heal_model(client)
    assert client.post(f"/proposals/{CLAIM}/approve", headers=as_account(JUNIOR_OWNER)).json()["payment"]["status"] == "paid"
    assert client.post(f"/proposals/{CLAIM}/approve", headers=as_account(JUNIOR_OWNER)).status_code == 409
    assert writes_of(client)["payments"] == 1


def test_a_failed_run_does_not_keep_the_claim_locked(client):  # noqa: F811
    fail_model_at(client, 0)
    read_events(stream(client))
    heal_model(client)
    assert client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER)).status_code == 200


@pytest.mark.xfail(strict=True, reason="BUG: a failure that is not an HTTPException answers a bare text/plain 500, with no message "
                                       "for the page to show (the assistant on the page uses /copilot/ask)")
@pytest.mark.parametrize("route,body", [(f"/claims/{CLAIM}/run-agent", None), (f"/claims/{CLAIM}/messages", {"text": "What is missing?"}),
                                        ("/copilot/ask", COPILOT_QUESTION)])
def test_a_model_failure_on_a_plain_route_answers_with_a_message_the_page_can_show(failing_client, route, body):
    fail_model_at(failing_client, 0)
    answer = failing_client.post(route, json=body, headers=as_account(MANAGER))
    assert answer.status_code >= 500
    assert answer.headers["content-type"].startswith("application/json") and answer.json()["message"]


def test_a_failed_assistant_question_changes_nothing(failing_client):
    before = writes_of(failing_client)
    fail_model_at(failing_client, 0)
    failing_client.post("/copilot/ask", json=COPILOT_QUESTION, headers=as_account(MANAGER))
    assert writes_of(failing_client) == before

