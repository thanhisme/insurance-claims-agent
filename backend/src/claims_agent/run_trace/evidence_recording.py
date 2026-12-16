"""Keeps what a claim run relied on when it ends, whether it finished or failed."""
import logging
from contextlib import contextmanager

from claims_agent.run_trace.evidence import EvidenceRecord, RunEvidence, cited_clauses
from claims_agent.tools.clock import now_iso

logger = logging.getLogger(__name__)


@contextmanager
def recording_evidence(evidence_log, policy, kind, actor, claim_id, clock=now_iso):
    """Collect one run's evidence and add it to the log when the block ends.

    A failed run is recorded too, because an approval it made before failing still rests on these clauses. A run that
    looked nothing up and cited nothing leaves no record. A failure to store is only logged: the run already happened.

    Args:
        evidence_log: where the record goes (EvidenceLog).
        policy: the clauses, for the wording of what was cited (PolicyClauses).
        kind: what is running (RunKind).
        actor: account id of who started it (str).
        claim_id: the claim it is about (str).
        clock: returns the current time as an ISO string (callable); replaced in tests.
    Yields:
        RunEvidence: pass it to the run.
    """
    evidence = RunEvidence()
    try:
        yield evidence
    finally:
        if evidence.retrieved or evidence.cited_ids:
            try:
                evidence_log.record(EvidenceRecord(clock(), claim_id, actor, kind, evidence.retrieved,
                                                   cited_clauses(policy, evidence)))
            except Exception as error:
                logger.warning("evidence was not recorded: %s", type(error).__name__)
