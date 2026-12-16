"""Where claims flagged for fraud by the system are remembered."""
from typing import Protocol


class FraudFlagStore(Protocol):
    """Flags added by the system, on top of the flags already in the sample claims (a table in production)."""

    def flag(self, claim_id):
        """Flag a claim; flagging it again changes nothing.

        Args:
            claim_id: for example "CL-1061" (str).
        """

    def is_flagged(self, claim_id):
        """Tell whether the system flagged a claim.

        Args:
            claim_id: for example "CL-1061" (str).
        Returns:
            bool: True when it was flagged.
        """

    def flagged_ids(self):
        """Return every claim the system flagged.

        Returns:
            set[str]: claim ids.
        """
