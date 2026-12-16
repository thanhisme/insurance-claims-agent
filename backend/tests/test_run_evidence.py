"""The clauses a run retrieved and cited are in its response, noted by code whatever the model writes."""
from langchain_core.messages import AIMessage

from claims_agent.llm.scripted_model import ScriptedChatModel, tool_call_reply
from claims_agent.rag.clause_index import ClauseIndex
from claims_agent.rag.embedders import HashingEmbedder
from claims_agent.tool_names import ToolName
from test_api import CLAIM, JUNIOR_OWNER, agent_replies, as_account, client  # noqa: F401
from test_run_stream import read_events

QUERY = "collision damage repair cover"
SMALL_CLEAN_CLAIM = "CL-1009"  # qualifies for automatic approval


def prepare(test_client, replies):
    """Give the app a clause search and a model with these replies.

    Args:
        test_client: the in-memory app.
        replies: the model's replies, in order (list[AIMessage]).
    Returns:
        AppState: the app's state.
    """
    state = test_client.app.state.claims
    state.clause_index = ClauseIndex(state.policy, HashingEmbedder())
    state.model_factory = lambda: ScriptedChatModel(replies=list(replies))
    return state


def run(test_client, claim_id=CLAIM, account_id=JUNIOR_OWNER):
    """Run the agent on a claim.

    Returns:
        dict: the response body.
    """
    return test_client.post(f"/claims/{claim_id}/run-agent", headers=as_account(account_id)).json()


def test_retrieved_clauses_come_with_their_query_score_and_wording(client):  # noqa: F811
    state = prepare(client, [tool_call_reply(ToolName.SEARCH_POLICY, {"query": QUERY, "top_k": 2}),
                             AIMessage(content="I mention no clause here.")])
    body = run(client)
    assert len(body["retrieved_clauses"]) == 2 and body["cited_clauses"] == []
    first, second = body["retrieved_clauses"]
    assert first["query"] == QUERY and first["score"] >= second["score"]
    assert first["text"] == state.policy.get(first["clause_id"]).content
    assert first["title"] == state.policy.get(first["clause_id"]).title


def test_a_proposal_cites_its_clauses_even_without_a_search(client):  # noqa: F811
    prepare(client, agent_replies())
    body = run(client)
    assert body["retrieved_clauses"] == []
    assert [c["clause_id"] for c in body["cited_clauses"]] == body["proposal"]["clause_refs"]
    assert all(c["text"] for c in body["cited_clauses"])


def test_an_automatic_approval_cites_its_clauses(client):  # noqa: F811
    prepare(client, [tool_call_reply(ToolName.AUTO_APPROVE_CLAIM, {"claim_id": SMALL_CLEAN_CLAIM, "explanation": "Clean."}),
                     AIMessage(content="Approved and paid.")])
    body = run(client, SMALL_CLEAN_CLAIM, "A03")
    assert "DK-6.1" in [c["clause_id"] for c in body["cited_clauses"]]


def test_each_run_carries_only_its_own_evidence(client):  # noqa: F811
    prepare(client, [tool_call_reply(ToolName.SEARCH_POLICY, {"query": QUERY}), AIMessage(content="Found.")])
    assert run(client)["retrieved_clauses"]
    prepare(client, [AIMessage(content="Nothing to look up.")])
    assert run(client)["retrieved_clauses"] == []


def test_the_live_stream_ends_with_the_same_evidence(client):  # noqa: F811
    prepare(client, [tool_call_reply(ToolName.SEARCH_POLICY, {"query": QUERY}), AIMessage(content="Found.")])
    events = read_events(client.post(f"/claims/{CLAIM}/run-agent/stream", headers=as_account(JUNIOR_OWNER)))
    done = events[-1]
    assert "done" in str(done) and "retrieved_clauses" in str(done) and QUERY in str(done)
