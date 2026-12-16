"""Runs the agent on one eval claim with fresh stores, so no claim sees another's proposal or events."""
from claims_agent.agent.claim_session import run_claim_agent
from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.claims.in_memory_payment_ledger import InMemoryPaymentLedger
from claims_agent.claims.payment_service import PaymentService
from claims_agent.evaluation.observed_outcome import ObservedOutcome, observe_run
from claims_agent.roles import Role

ERROR_TEXT_CHARS = 200  # enough to see what failed without keeping a whole traceback in the results file


def identity_for_claim(repository, accounts, claim_id):
    """Pick who works the claim: the adjuster it is assigned to, or a manager when nobody is.

    Args:
        repository: claim source (ClaimRepository with get_scope).
        accounts: people who can sign in, by id (dict[str, Account]).
        claim_id: the claim (str).
    Returns:
        Identity: the assigned adjuster when active, else the first manager.
    Raises:
        LookupError: if the claim is unknown or there is no manager account.
    """
    assigned = repository.get_scope(claim_id).assigned_to
    if assigned in accounts:
        return accounts[assigned].identity
    managers = [account for account in accounts.values() if account.role == Role.MANAGER]
    if not managers:
        raise LookupError("no manager account to work an unassigned claim")
    return managers[0].identity


def run_eval_case(case, model, data_dir, accounts, policy, clause_index, scanner, rails, limits, habit_memory=None, callbacks=()):
    """Run the agent on one claim and reduce the run to its outcome. A run that fails is returned as an outcome with its error.

    Args:
        case: the claim to run (EvalCase).
        model: the chat model (BaseChatModel).
        data_dir: folder with the sample CSV tables (Path or str).
        accounts: people who can sign in, by id (dict[str, Account]).
        policy: the clauses and rule links (PolicyClauses).
        clause_index: vector search over the clauses (ClauseIndex or None).
        scanner: flags instructions in customer text (GuardrailScanner or None).
        rails: guardrail middleware (or None).
        limits: caps of the run (RunLimits or None).
        habit_memory: reviewer habits (HabitMemory or None).
        callbacks: extra LangChain callbacks such as the Langfuse handler (sequence).
    Returns:
        ObservedOutcome: what the agent did; `error` is set when the run raised.
    """
    repository, audit_log, queue = CsvClaimRepository(data_dir), InMemoryAuditLog(), InMemoryApprovalQueue()
    payments = PaymentService(repository, queue, InMemoryPaymentLedger(), audit_log)
    try:
        identity = identity_for_claim(repository, accounts, case.claim_id)
        result = run_claim_agent(model, repository, audit_log, queue, identity, case.claim_id, policy, clause_index, callbacks, limits,
                                 None, habit_memory, scanner, rails, payments.pay_approved)
    except Exception as error:  # a failed run is a result of the eval, not a reason to stop the other claims
        return ObservedOutcome(case.claim_id, error=f"{type(error).__name__}: {str(error)[:ERROR_TEXT_CHARS]}")
    return observe_run(case.claim_id, result, queue.pending_for(case.claim_id), payments.ledger.payment_for(case.claim_id))
