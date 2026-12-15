"""The caller of a tool."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Identity:
    """Who is calling, taken from the signed-in account and never from the model.

    Args:
        user_id: account id, for example "A01" (str, non-empty).
        role: the caller's role (Role).
    """

    user_id: str
    role: str
