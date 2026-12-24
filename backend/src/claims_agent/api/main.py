"""Starts the API with real settings: `uvicorn claims_agent.api.main:create_default_app --factory`."""
import os
from pathlib import Path

from claims_agent.accounts import load_accounts
from claims_agent.agent.run_limits import load_run_limits
from claims_agent.agent.conversation import ClaimLocks
from claims_agent.api.app import create_app
from claims_agent.api.sign_in_settings import SignInMode, load_sign_in_settings
from claims_agent.api.state import AppState
from claims_agent.api.supabase_tokens import SupabaseTokenVerifier
from claims_agent.claims.payment_service import PaymentService
from claims_agent.claims.policy_clauses import PolicyClauses
from claims_agent.claims.review_service import ReviewService
from claims_agent.config import load_llm_settings
from claims_agent.llm.factory import build_chat_model
from claims_agent.guardrails.description_scan import load_scanner
from claims_agent.guardrails.nemo_rails import build_nemo_middleware, nemo_rails_enabled
from claims_agent.memory.build_habit_memory import build_habit_memory
from claims_agent.memory.settings import load_memory_settings
from claims_agent.observability import build_trace_callbacks
from claims_agent.rag.clause_search import build_clause_search
from claims_agent.rag.settings import load_embedding_settings
from claims_agent.secret_parameters import load_secret_parameters
from claims_agent.storage.settings import load_storage_settings
from claims_agent.storage.stores import build_stores

ENV_DATA_DIR = "CLAIMS_DATA_DIR"  # folder with the sample CSV tables
DEFAULT_DATA_DIR = Path(__file__).resolve().parents[4] / "data" / "csv"


def create_default_app():
    """Build the app on the sample CSV claims, with the model chosen by the CLAIMS_LLM_* variables and the storage
    chosen by CLAIMS_STORAGE (memory by default; postgres keeps state in Supabase), sign-in by CLAIMS_SIGN_IN and SUPABASE_URL, the
    run caps by the CLAIMS_RUN_* variables the clause search by the CLAIMS_EMBEDDING_* variables the reviewer-habit memory by CLAIMS_MEMORY and the NeMo rails by CLAIMS_NEMO_RAILS.

    Returns:
        FastAPI: ready to serve.
    Raises:
        FileNotFoundError: if the data folder lacks a table.
        EmbeddingError: if the clause vectors must be made and the provider fails.
        ValueError: if a CLAIMS_SIGN_IN, CLAIMS_LLM_*, CLAIMS_RUN_*, CLAIMS_EMBEDDING_*, CLAIMS_MEMORY or storage variable is invalid.
    """
    load_secret_parameters()  # first, because the settings below read the keys
    data_dir = Path(os.environ.get(ENV_DATA_DIR, DEFAULT_DATA_DIR))
    stores = build_stores(load_storage_settings(), data_dir)
    settings = load_llm_settings()
    sign_in = load_sign_in_settings()
    token_verifier = SupabaseTokenVerifier(sign_in.supabase_url) if sign_in.mode == SignInMode.SUPABASE else None
    policy = PolicyClauses(data_dir)
    clause_index = build_clause_search(load_embedding_settings(), policy, stores.database)
    habit_memory = build_habit_memory(load_memory_settings(), data_dir, stores.database)
    state = AppState(repository=stores.repository, audit_log=stores.audit_log, approval_queue=stores.approval_queue,
                     review_service=ReviewService(stores.approval_queue, stores.audit_log, stores.repository),
                     payment_service=PaymentService(stores.repository, stores.approval_queue, stores.payment_ledger, stores.audit_log,
                                                    usage_log=stores.usage_log),
                     accounts=load_accounts(data_dir), model_factory=lambda: build_chat_model(settings),
                     trace_callbacks=build_trace_callbacks, policy=policy, clause_index=clause_index, habit_memory=habit_memory,
                     scanner=load_scanner(), rails=build_nemo_middleware() if nemo_rails_enabled() else None, run_limits=load_run_limits(), checkpointer=stores.checkpointer, database=stores.database, claim_locks=ClaimLocks(stores.database), usage_log=stores.usage_log, token_verifier=token_verifier,
                     evidence_log=stores.evidence_log)
    return create_app(state)
