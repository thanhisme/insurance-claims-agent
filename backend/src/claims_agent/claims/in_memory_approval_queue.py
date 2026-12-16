"""ApprovalQueue that keeps proposals in a dict, for development and tests."""


class InMemoryApprovalQueue:
    """At most one waiting proposal per claim."""

    def __init__(self):
        self._pending = {}

    def pending_for(self, claim_id):
        """See ApprovalQueue.pending_for."""
        return self._pending.get(claim_id)

    def submit(self, request):
        """See ApprovalQueue.submit."""
        if request.claim_id in self._pending:
            raise ValueError(f"a proposal is already waiting on {request.claim_id}")
        self._pending[request.claim_id] = request

    def all_pending(self):
        """Return every waiting proposal.

        Returns:
            list[ApprovalRequest]: in the order they were submitted.
        """
        return list(self._pending.values())
