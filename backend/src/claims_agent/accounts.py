"""The people who can sign in. Today they are read from the sample adjusters table; Supabase Auth replaces this later."""
import csv
from dataclasses import dataclass
from pathlib import Path

from claims_agent.identity import Identity

ACTIVE_FLAG = "1"


@dataclass(frozen=True)
class Account:
    """One person who can use the system.

    Args:
        user_id: account id, for example "A01" (str).
        full_name: display name (str).
        role: the person's role (Role).
    """

    user_id: str
    full_name: str
    role: str

    @property
    def identity(self):
        """The Identity the gate and the review service use for this account."""
        return Identity(self.user_id, self.role)


def load_accounts(data_dir):
    """Read the active accounts from adjusters.csv.

    Args:
        data_dir: folder holding adjusters.csv (Path or str).
    Returns:
        dict[str, Account]: accounts by id.
    Raises:
        FileNotFoundError: if adjusters.csv is missing.
    """
    with open(Path(data_dir) / "adjusters.csv", encoding="utf-8", newline="") as f:
        return {row["adjuster_id"]: Account(row["adjuster_id"], row["full_name"], row["role"])
                for row in csv.DictReader(f) if row["active"] == ACTIVE_FLAG}
