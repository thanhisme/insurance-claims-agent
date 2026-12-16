"""What one agent run looked up in the policy wording and what it cited, noted by code and not by the model."""
from dataclasses import dataclass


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

    def add_retrieved(self, query, matches):
        """Note what a search found.

        Args:
            query: what was searched for (str).
            matches: the hits, best first (list[ClauseMatch]).
        Returns:
            None
        """
        self._retrieved.extend(RetrievedClause(m.clause.clause_id, m.clause.title, m.clause.content, query, m.score) for m in matches)

    def add_cited(self, clause_ids):
        """Note the clauses a proposal or an automatic approval rests on.

        Args:
            clause_ids: ids of clauses that exist (iterable[str]).
        Returns:
            None
        """
        self._cited.extend(clause_ids)

    @property
    def retrieved(self):
        """Every hit of every search, in the order found (tuple[RetrievedClause])."""
        return tuple(self._retrieved)

    @property
    def cited_ids(self):
        """The cited clause ids without repeats, in the order first cited (tuple[str])."""
        return tuple(dict.fromkeys(self._cited))
