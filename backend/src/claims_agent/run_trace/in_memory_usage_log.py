"""UsageLog that keeps records in a list, for development and tests."""


class InMemoryUsageLog:
    """Stores records in the order they were made."""

    def __init__(self):
        self._records = []

    def record(self, usage):
        """See UsageLog.record."""
        self._records.append(usage)

    def all_usage(self):
        """See UsageLog.all_usage."""
        return list(self._records)
