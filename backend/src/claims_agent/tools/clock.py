"""The time source of write tools, a function so tests can replace it."""
from datetime import datetime


def now_iso():
    """Current local time as an ISO 8601 string without sub-seconds.

    Returns:
        str: for example "2026-12-16T09:30:00".
    """
    return datetime.now().replace(microsecond=0).isoformat()
