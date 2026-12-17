"""What one agent run looked up in the policy wording and what it cited, noted by code and not by the model."""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class CitedClause:
    """One clause a proposal or an automatic approval rests on.

    Args:
        clause_id: for example "DK-6.1" (str).
        title: the clause's title (str).
        text: the clause text as it was at the time of the run (str).
        by_system: True when code put the clause there because of the rules it applied, not the model (bool).
    """

    clause_id: str
    title: str
    text: str
    by_system: bool = False


@dataclass(frozen=True)
class RetrievedClause:
    """One clause a search gave back.

    Args:
        clause_id: for example "DK-6.1" (str).
        title: the clause's title (str).
        text: the clause text as it was at the time of the search (str).
        query: what was searched for (str).
        score: how close the clause was to the query, higher is closer (float, -1 to 1).
    """

    clause_id: str
    title: str
    text: str
    query: str
    score: float


class RunEvidence:
    """Collects the evidence of one run. Use one per run; tools running side by side may add to it."""

    def __init__(self):
        self._retrieved = []
        self._cited = []
        self._by_system = set()

    def add_retrieved(self, query, matches):
        """Note what a search found.

        Args:
            query: what was searched for (str).
            matches: the hits, best first (list[ClauseMatch]).
        Returns:
            None
        """
        self._retrieved.extend(RetrievedClause(m.clause.clause_id, m.clause.title, m.clause.content, query, m.score) for m in matches)

    def add_cited(self, clause_ids, by_system=()):
        """Note the clauses a proposal or an automatic approval rests on.

        Args:
            clause_ids: ids of clauses that exist (iterable[str]).
            by_system: those of them that code added from the rules it applied (iterable[str]).
        Returns:
            None
        """
        self._cited.extend(clause_ids)
        self._by_system.update(by_system)

    @property
    def retrieved(self):
        """Every hit of every search, in the order found (tuple[RetrievedClause])."""
        return tuple(self._retrieved)

    @property
    def cited_ids(self):
        """The cited clause ids without repeats, in the order first cited (tuple[str])."""
        return tuple(dict.fromkeys(self._cited))

    @property
    def system_ids(self):
        """The cited clause ids that code added from the rules it applied (frozenset[str])."""
        return frozenset(self._by_system)


def cited_clauses(policy, evidence):
    """The clauses a run cited, with their wording.

    Args:
        policy: the clauses (PolicyClauses).
        evidence: the run's evidence (RunEvidence).
    Returns:
        tuple[CitedClause]: one per cited clause.
    """
    clauses = [policy.get(clause_id) for clause_id in evidence.cited_ids]
    return tuple(CitedClause(c.clause_id, c.title, c.content, c.clause_id in evidence.system_ids) for c in clauses)


@dataclass(frozen=True)
class EvidenceRecord:
    """What one run on one claim relied on, kept so it can be traced later.

    Args:
        occurred_at: when the run ended, ISO time (str).
        claim_id: the claim (str).
        actor: account id of who started the run (str).
        kind: what ran (RunKind).
        retrieved: the search hits of the run (tuple[RetrievedClause]).
        cited: the clauses the run cited (tuple[CitedClause]).
    """

    occurred_at: str
    claim_id: str
    actor: str
    kind: str
    retrieved: tuple
    cited: tuple


class EvidenceLog(Protocol):
    """Where evidence records are kept."""

    def record(self, record):
        """Add one record.

        Args:
            record: what a run relied on (EvidenceRecord).
        Returns:
            None
        """
        ...

    def for_claim(self, claim_id):
        """The records of one claim.

        Args:
            claim_id: the claim (str).
        Returns:
            list[EvidenceRecord]: oldest first.
        """
        ...
