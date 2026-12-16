"""ApprovalQueue that keeps proposals in a dict, for development and tests."""


class InMemoryApprovalQueue:
    """At most one waiting proposal per claim."""

    def __init__(self):
        self._pending = {}
        self._decisions = {}

    def pending_for(self, claim_id):
        """See ApprovalQueue.pending_for."""
        return self._pending.get(claim_id)

    def submit(self, request):
        """See ApprovalQueue.submit."""
        if request.claim_id in self._pending:
            raise ValueError(f"a proposal is already waiting on {request.claim_id}")
        self._pending[request.claim_id] = request

    def all_pending(self):
        """See ApprovalQueue.all_pending."""
        return list(self._pending.values())

    def resolve(self, claim_id, decision):
        """See ApprovalQueue.resolve."""
        del self._pending[claim_id]  # KeyError when nothing is waiting
        self._decisions[claim_id] = decision

    def decision_for(self, claim_id):
        """See ApprovalQueue.decision_for."""
        return self._decisions.get(claim_id)

    def latest_decisions(self):
        """See ApprovalQueue.latest_decisions."""
        return dict(self._decisions)
