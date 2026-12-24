"""The embedding provider is down: a run still ends when the agent searches the policy, and a start that needs it leaves nothing half saved."""
import pytest

from claims_agent.llm.scripted_model import ScriptedChatModel, tool_call_reply
from claims_agent.rag.clause_index import ClauseIndex
from claims_agent.rag.embedders import EmbeddingError, HashingEmbedder
from claims_agent.storage.postgres_clause_index import PostgresClauseIndex
from claims_agent.tool_names import ToolName
from claims_agent.tools.search_policy import UNAVAILABLE_MESSAGE
from test_api import CLAIM, JUNIOR_OWNER, agent_replies, as_account
from test_api import client  # noqa: F401  the in-memory app
from test_postgres_clause_index import POLICY, empty_database  # noqa: F401  the test database without saved vectors


class SwitchableEmbedder(HashingEmbedder):
    """A local embedder whose provider can be taken away.

    Attributes:
        down: when True, every request fails as a provider that does not answer (bool).
    """

    down = False

    def embed(self, texts):
        """Embed the texts, or fail when the provider is down.

        Args:
            texts: the texts to embed (list[str]).
        Returns:
            list[list[float]]: one vector per text.
        Raises:
            EmbeddingError: when `down` is True.
        """
        if self.down:
            raise EmbeddingError("ConnectError")
        return super().embed(texts)


def search_first_with_the_provider_down(client):  # noqa: F811
    """Make the agent search the policy before it proposes, after the provider went down.

    Args:
        client: the test client (TestClient).
    """
    state = client.app.state.claims
    embedder = SwitchableEmbedder()
    state.clause_index = ClauseIndex(state.policy, embedder)
    embedder.down = True  # the index was built at the start; only the question needs the provider now
    replies = [tool_call_reply(ToolName.SEARCH_POLICY, {"query": "collision damage cover"}), *agent_replies()]
    state.model_factory = lambda: ScriptedChatModel(replies=list(replies))


def test_a_run_goes_on_when_the_policy_search_is_unavailable(client):  # noqa: F811
    search_first_with_the_provider_down(client)
    body = client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER)).json()
    search = body["tool_calls"][0]
    assert search["name"] == ToolName.SEARCH_POLICY and search["output"] == UNAVAILABLE_MESSAGE
    assert body["proposal"]["payout"] == 16_000_000 and body["answer"] == "The proposal was sent."


def test_a_failed_search_is_kept_as_evidence_with_no_clauses_and_adds_no_second_proposal(client):  # noqa: F811
    search_first_with_the_provider_down(client)
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    state = client.app.state.claims
    (record,) = state.evidence_log.for_claim(CLAIM)
    assert not record.retrieved and len(state.approval_queue.all_pending()) == 1


def test_a_start_that_needs_the_provider_fails_with_nothing_saved_and_the_next_start_works(empty_database):  # noqa: F811
    embedder = SwitchableEmbedder()
    embedder.down = True
    with pytest.raises(EmbeddingError):
        PostgresClauseIndex(POLICY, embedder, empty_database)
    assert saved_vectors(empty_database) == 0
    embedder.down = False
    PostgresClauseIndex(POLICY, embedder, empty_database)
    assert saved_vectors(empty_database) == len(POLICY.all())


def saved_vectors(database):
    """Count the clause vectors in the test database.

    Args:
        database: the test Database (Database).
    Returns:
        int: the number of rows, 0 when the table does not exist yet.
    """
    with database.connection() as connection:
        if connection.execute("SELECT to_regclass('clause_vectors')").fetchone()[0] is None:
            return 0
        return connection.execute("SELECT count(*) FROM clause_vectors").fetchone()[0]
