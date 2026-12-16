"""Who can act in the system."""
from enum import StrEnum


class Role(StrEnum):
    """Role of the caller of a tool; set from the signed-in account, never by the model."""

    JUNIOR = "junior"
    SENIOR = "senior"
    MANAGER = "manager"
    SYSTEM = "system"


REVIEWER_RANK = {Role.JUNIOR: 1, Role.SENIOR: 2, Role.MANAGER: 3}  # a higher rank may decide anything a lower rank may
