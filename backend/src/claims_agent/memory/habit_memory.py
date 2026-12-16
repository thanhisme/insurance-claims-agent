"""Where habits are kept. One interface, so the local store and Mem0 can be swapped."""
from typing import Protocol

from claims_agent.memory.habits import scope_for_garage


class HabitMemory(Protocol):
    """A store of reviewer habits, kept apart per garage."""

    def remember(self, habit):
        """Keep a habit, replacing an earlier habit of the same garage and kind. Saying the same thing twice changes nothing.

        Args:
            habit: the habit (ReviewerHabit).
        Raises:
            Exception: whatever the backing store raises when it cannot be reached.
        """

    def recall(self, garage):
        """Get the habits of one garage, and only that garage.

        Args:
            garage: the garage name as written in the claims (str, not empty).
        Returns:
            list[ReviewerHabit]: its habits; empty when nothing is known.
        """


class InMemoryHabitMemory:
    """Habits kept in this process. Lost on restart, so fill it again at start from the decision history."""

    def __init__(self):
        self._by_scope = {}

    def remember(self, habit):
        """See HabitMemory.remember."""
        self._by_scope.setdefault(scope_for_garage(habit.garage), {})[habit.kind] = habit

    def recall(self, garage):
        """See HabitMemory.recall."""
        return list(self._by_scope.get(scope_for_garage(garage), {}).values())


def seed_habit_memory(memory, habits):
    """Put mined habits into a memory.

    Args:
        memory: where to keep them (HabitMemory).
        habits: the habits (iterable[ReviewerHabit]).
    Returns:
        int: how many habits were given to the memory.
    """
    count = 0
    for habit in habits:
        memory.remember(habit)
        count += 1
    return count
