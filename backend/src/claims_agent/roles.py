"""Who can act in the system."""
from enum import StrEnum


class Role(StrEnum):
    """Role of the caller of a tool; set from the signed-in account, never by the model."""

    JUNIOR = "junior"
    SENIOR = "senior"
    MANAGER = "manager"
    SYSTEM = "system"
