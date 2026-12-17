"""ApprovalQueue kept in Postgres."""
from psycopg.errors import UniqueViolation

from claims_agent.claims.approval_queue import ApprovalRequest
from claims_agent.claims.review_decision import ReviewDecision, ReviewOutcome

PROPOSAL_COLUMNS = "claim_id, decision, payout, approver_role, primary_rule, clause_refs, explanation, submitted_by, submitted_at"
SELECT_ONE = f"SELECT {PROPOSAL_COLUMNS} FROM pending_proposals WHERE claim_id = %s"
SELECT_ALL = f"SELECT {PROPOSAL_COLUMNS} FROM pending_proposals ORDER BY submit_order"
INSERT_PROPOSAL = f"INSERT INTO pending_proposals ({PROPOSAL_COLUMNS}) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::timestamp)"
DELETE_PROPOSAL = "DELETE FROM pending_proposals WHERE claim_id = %s"
INSERT_DECISION = ("INSERT INTO review_decisions (claim_id, outcome, reviewer_id, reviewer_role, approved_amount, proposed_amount, reason, decided_at) "
                   "VALUES (%s, %s, %s, %s, %s, %s, %s, %s::timestamp)")
LOCK_CLAIM = "SELECT pg_advisory_xact_lock(hashtext(%s))"  # held until the transaction ends
SELECT_SAME_DECISION = "SELECT 1 FROM review_decisions WHERE claim_id = %s AND outcome = %s"
SELECT_LATEST_DECISION = ("SELECT claim_id, outcome, reviewer_id, reviewer_role, approved_amount, proposed_amount, reason, decided_at "
                          "FROM review_decisions WHERE claim_id = %s ORDER BY decision_id DESC LIMIT 1")
SELECT_ALL_LATEST_DECISIONS = ("SELECT DISTINCT ON (claim_id) claim_id, outcome, reviewer_id, reviewer_role, approved_amount, proposed_amount, "
                               "reason, decided_at FROM review_decisions ORDER BY claim_id, decision_id DESC")


class PostgresApprovalQueue:
    """Waiting proposals and the person's decisions; at most one proposal waits per claim.

    Args:
        database: the connection pool (Database).
    """

    def __init__(self, database):
        self._database = database

    def pending_for(self, claim_id):
        """See ApprovalQueue.pending_for."""
        with self._database.connection() as connection:
            row = connection.execute(SELECT_ONE, (claim_id,)).fetchone()
        return None if row is None else _to_request(row)

    def submit(self, request):
        """See ApprovalQueue.submit."""
        values = (request.claim_id, request.decision, request.payout, request.approver_role, request.primary_rule,
                  list(request.clause_refs), request.explanation, request.submitted_by, request.submitted_at)
        try:
            with self._database.connection() as connection:
                connection.execute(INSERT_PROPOSAL, values)
        except UniqueViolation:
            raise ValueError(f"a proposal is already waiting on {request.claim_id}") from None

    def all_pending(self):
        """See ApprovalQueue.all_pending."""
        with self._database.connection() as connection:
            return [_to_request(row) for row in connection.execute(SELECT_ALL).fetchall()]

    def resolve(self, claim_id, decision):
        """See ApprovalQueue.resolve. The proposal is removed and the decision stored in one transaction, so two people
        deciding at once cannot both succeed."""
        with self._database.connection() as connection:
            removed = connection.execute(DELETE_PROPOSAL, (claim_id,)).rowcount
            if removed == 0:
                raise KeyError(claim_id)
            connection.execute(INSERT_DECISION, _decision_values(claim_id, decision))

    def decide_without_proposal(self, claim_id, decision):
        """See ApprovalQueue.decide_without_proposal. A lock on the claim makes two people deciding at once take turns."""
        with self._database.connection() as connection:
            connection.execute(LOCK_CLAIM, (claim_id,))
            waiting = connection.execute(SELECT_ONE, (claim_id,)).fetchone()
            same = connection.execute(SELECT_SAME_DECISION, (claim_id, str(decision.outcome))).fetchone()
            if waiting or same:
                raise ValueError(f"{claim_id} has a waiting proposal or was already decided this way")
            connection.execute(INSERT_DECISION, _decision_values(claim_id, decision))

    def decision_for(self, claim_id):
        """See ApprovalQueue.decision_for."""
        with self._database.connection() as connection:
            row = connection.execute(SELECT_LATEST_DECISION, (claim_id,)).fetchone()
        return None if row is None else _to_decision(row)

    def latest_decisions(self):
        """See ApprovalQueue.latest_decisions."""
        with self._database.connection() as connection:
            rows = connection.execute(SELECT_ALL_LATEST_DECISIONS).fetchall()
        return {row[0]: _to_decision(row) for row in rows}


def _decision_values(claim_id, decision):
    """Lay out a decision in the column order of INSERT_DECISION.

    Args:
        claim_id: the claim (str).
        decision: what the person decided (ReviewDecision).
    Returns:
        tuple: the values.
    """
    return (claim_id, str(decision.outcome), decision.reviewer_id, str(decision.reviewer_role), decision.approved_amount,
            decision.proposed_amount, decision.reason, decision.decided_at)


def _to_decision(row):
    """Turn a review_decisions row into a ReviewDecision.

    Args:
        row: claim_id, outcome, reviewer_id, reviewer_role, approved_amount, proposed_amount, reason, decided_at (tuple).
    Returns:
        ReviewDecision: with the time as an ISO string.
    """
    claim, outcome, reviewer, role, approved, proposed, reason, when = row
    return ReviewDecision(claim, ReviewOutcome(outcome), reviewer, role, approved, proposed, reason, when.isoformat())


def _to_request(row):
    """Turn a pending_proposals row into an ApprovalRequest.

    Args:
        row: the columns in PROPOSAL_COLUMNS order (tuple).
    Returns:
        ApprovalRequest: with clause_refs as a tuple and the time as an ISO string.
    """
    claim, decision, payout, approver, rule, clauses, explanation, submitter, when = row
    return ApprovalRequest(claim, decision, payout, approver, rule, tuple(clauses), explanation, submitter, when.isoformat())
