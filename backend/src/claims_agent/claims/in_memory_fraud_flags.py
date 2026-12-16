"""Fraud flags kept in a set, for development and tests."""


class InMemoryFraudFlags:
    """Claims flagged by the system, on top of the flags already in the sample data."""

    def __init__(self):
        self._flagged = set()

    def flag(self, claim_id):
        """See FraudFlagStore.flag."""
        self._flagged.add(claim_id)

    def is_flagged(self, claim_id):
        """See FraudFlagStore.is_flagged."""
        return claim_id in self._flagged

    def flagged_ids(self):
        """See FraudFlagStore.flagged_ids."""
        return set(self._flagged)
