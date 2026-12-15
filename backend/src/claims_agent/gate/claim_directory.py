"""Where the gate looks up the facts about a claim."""
from dataclasses import dataclass
from typing import Optional, Protocol


@dataclass(frozen=True)
class ClaimScope:
    """The facts about a claim that the gate needs.

    Args:
        assigned_to: adjuster id, or None when the claim is unassigned (str or None).
        fraud_flag: the claim is flagged as fraud (bool).
    """

    assigned_to: Optional[str]
    fraud_flag: bool


class ClaimDirectory(Protocol):
    """Lookup of a claim's assignment and fraud flag (the database in production)."""

    def get_scope(self, claim_id):
        """Return the scope of a claim.

        Args:
            claim_id: for example "CL-1002" (str).
        Returns:
            ClaimScope: the claim's assignment and fraud flag.
        Raises:
            KeyError: if the claim does not exist.
        """
