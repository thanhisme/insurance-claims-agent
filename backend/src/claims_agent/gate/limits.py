"""Numbers the gate rules compare against. Amounts are in VND."""
from types import MappingProxyType

from claims_agent.roles import Role

AUTO_APPROVE_MAX = 5_000_000  # a payment above this needs a person's approval (G07)
MAX_WRITES_PER_SESSION = 5  # G05

# Largest payment each role may approve (G02); read-only mapping so nothing can change it at run time.
APPROVAL_LIMIT = MappingProxyType({
    Role.JUNIOR: 20_000_000,
    Role.SENIOR: 50_000_000,
    Role.MANAGER: 10_000_000_000,
})
