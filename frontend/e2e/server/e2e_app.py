"""The claims API for browser tests: all in memory, with a fake model, so a run costs nothing and needs no key.

Start it with: uvicorn e2e_app:create_e2e_app --factory --app-dir e2e/server (the backend's environment must be active).
"""
import re
from pathlib import Path

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from claims_agent.accounts import load_accounts
from claims_agent.api.app import create_app
from claims_agent.api.state import AppState
from claims_agent.claims.payment_service import PaymentService
from claims_agent.claims.policy_clauses import PolicyClauses
from claims_agent.claims.review_service import ReviewService
from claims_agent.llm.scripted_model import tool_call_reply
from claims_agent.storage.settings import StorageSettings
from claims_agent.storage.stores import build_stores
from claims_agent.tool_names import ToolName

DATA_DIR = Path(__file__).resolve().parents[3] / "data" / "csv"
CLAIM_ID_PATTERN = re.compile(r"CL-\d+")
FINAL_ANSWER = "The proposal was sent."


class ClaimScriptedModel(BaseChatModel):
    """A model that handles any claim the same way: compute the payout, send a proposal, say so.

    The claim is the one named in the last message of the person, so one server can serve many claims.
    """

    @property
    def _llm_type(self):
        """Name LangChain shows in traces."""
        return "claim-scripted-fake"

    def bind_tools(self, tools, **kwargs):
        """Accept tool binding; the script decides the tool calls.

        Args:
            tools: ignored (list).
        Returns:
            ClaimScriptedModel: self.
        """
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        """Pick the next step of the script from what this run has already done.

        Args:
            messages: the conversation so far (list[BaseMessage]).
        Returns:
            ChatResult: the model's next message.
        """
        last_request = max(i for i, message in enumerate(messages) if isinstance(message, HumanMessage))
        claim_id = CLAIM_ID_PATTERN.search(str(messages[last_request].content)).group()
        steps_done = sum(isinstance(message, AIMessage) for message in messages[last_request + 1:])
        script = [
            tool_call_reply(ToolName.CALCULATE_PAYOUT, {"claim_id": claim_id}),
            tool_call_reply(ToolName.SUBMIT_FOR_APPROVAL, {"claim_id": claim_id, "decision": "NEEDS_ADJUSTER", "primary_rule": "R12b",
                                                           "explanation": "The claim is valid.", "clause_refs": ["DK-1.1"]}),
            AIMessage(content=FINAL_ANSWER),
        ]
        return ChatResult(generations=[ChatGeneration(message=script[min(steps_done, len(script) - 1)])])


def create_e2e_app():
    """Build the API on the sample claims with in-memory stores and the scripted model.

    Returns:
        FastAPI: ready to serve; sign-in by account header, as in development.
    """
    stores = build_stores(StorageSettings(), DATA_DIR)
    state = AppState(repository=stores.repository, audit_log=stores.audit_log, approval_queue=stores.approval_queue,
                     review_service=ReviewService(stores.approval_queue, stores.audit_log, stores.repository),
                     payment_service=PaymentService(stores.repository, stores.approval_queue, stores.payment_ledger, stores.audit_log),
                     accounts=load_accounts(DATA_DIR), policy=PolicyClauses(DATA_DIR), model_factory=ClaimScriptedModel,
                     trace_callbacks=lambda: [], checkpointer=stores.checkpointer, usage_log=stores.usage_log,
                     evidence_log=stores.evidence_log)
    return create_app(state)
