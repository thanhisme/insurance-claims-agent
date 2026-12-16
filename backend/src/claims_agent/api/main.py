"""Starts the API with real settings: `uvicorn claims_agent.api.main:create_default_app --factory`."""
import os
from pathlib import Path

from claims_agent.accounts import load_accounts
from claims_agent.api.app import create_app
from claims_agent.api.state import AppState
from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.claims.in_memory_payment_ledger import InMemoryPaymentLedger
from claims_agent.claims.payment_service import PaymentService
from claims_agent.claims.review_service import ReviewService
from claims_agent.config import load_llm_settings
from claims_agent.llm.factory import build_chat_model
from claims_agent.observability import build_trace_callbacks

ENV_DATA_DIR = "CLAIMS_DATA_DIR"  # folder with the sample CSV tables
DEFAULT_DATA_DIR = Path(__file__).resolve().parents[4] / "data" / "csv"


def create_default_app():
    """Build the app on the sample CSV data, with the model chosen by the CLAIMS_LLM_* variables.

    Returns:
        FastAPI: ready to serve. Data lives in memory, so a restart starts again from the sample data.
    Raises:
        FileNotFoundError: if the data folder lacks a table.
        ValueError: if a CLAIMS_LLM_* variable is invalid.
    """
    data_dir = Path(os.environ.get(ENV_DATA_DIR, DEFAULT_DATA_DIR))
    repository, audit_log, queue = CsvClaimRepository(data_dir), InMemoryAuditLog(), InMemoryApprovalQueue()
    settings = load_llm_settings()
    state = AppState(repository=repository, audit_log=audit_log, approval_queue=queue,
                     review_service=ReviewService(queue, audit_log, repository),
                     payment_service=PaymentService(repository, queue, InMemoryPaymentLedger(), audit_log),
                     accounts=load_accounts(data_dir),
                     model_factory=lambda: build_chat_model(settings), trace_callbacks=build_trace_callbacks)
    return create_app(state)
