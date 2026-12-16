"""EvidenceLog that keeps records in a list, for development and tests."""


class InMemoryEvidenceLog:
    """Stores records in the order they were made."""

    def __init__(self):
        self._records = []

    def record(self, record):
        """See EvidenceLog.record."""
        self._records.append(record)

    def for_claim(self, claim_id):
        """See EvidenceLog.for_claim."""
        return [r for r in self._records if r.claim_id == claim_id]
