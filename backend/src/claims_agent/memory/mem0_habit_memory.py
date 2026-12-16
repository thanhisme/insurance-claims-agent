"""Habits kept with Mem0, in the system's Postgres schema. Mem0 stores and scopes them; it does not write or rephrase them."""
from claims_agent.memory.habits import HabitKind, ReviewerHabit, describe_habit, scope_for_garage

METADATA_KEYS = ("garage", "kind", "percent", "evidence_claims")  # what is needed to rebuild a habit without reading the text


class Mem0HabitMemory:
    """A HabitMemory on top of a Mem0 `Memory` object.

    Habits are stored as they are (`infer=False`), so no model call writes or changes them; their numbers are kept in the
    metadata and read back from there, never parsed from the sentence. Recalling uses the scope filter, not a search,
    so it costs no embedding request.

    Args:
        memory: a mem0 Memory (or anything with add, get_all and delete of the same shape).
    """

    def __init__(self, memory):
        self._memory = memory

    def remember(self, habit):
        """Store the habit unless the same one is already there; replace an older one of the same kind.

        Args:
            habit: the habit (ReviewerHabit).
        Raises:
            Exception: whatever Mem0 raises when the database or the embedding provider fails.
        """
        scope = scope_for_garage(habit.garage)
        for item in self._items(scope):
            stored = self._habit_of(item)
            if stored and stored.kind == habit.kind:
                if stored == habit:
                    return
                self._memory.delete(item["id"])
        self._memory.add(describe_habit(habit), user_id=scope, infer=False,
                         metadata={"garage": habit.garage, "kind": str(habit.kind), "percent": habit.percent,
                                   "evidence_claims": list(habit.evidence_claims)})

    def recall(self, garage):
        """Get the habits stored for one garage.

        Args:
            garage: the garage name (str, not empty).
        Returns:
            list[ReviewerHabit]: its habits; empty when none.
        """
        habits = (self._habit_of(item) for item in self._items(scope_for_garage(garage)))
        return [habit for habit in habits if habit]

    def _items(self, scope):
        """List what Mem0 holds under a scope.

        Args:
            scope: the garage key (str).
        Returns:
            list[dict]: Mem0's memory records.
        """
        found = self._memory.get_all(filters={"user_id": scope})
        return found.get("results", []) if isinstance(found, dict) else list(found)

    @staticmethod
    def _habit_of(item):
        """Rebuild a habit from a Mem0 record's metadata.

        Args:
            item: a Mem0 memory record (dict).
        Returns:
            ReviewerHabit or None: None when the record lacks the metadata of a habit.
        """
        source = {**item, **(item.get("metadata") or {})}  # Mem0 versions differ in where they put the metadata
        if not all(key in source for key in METADATA_KEYS):
            return None
        return ReviewerHabit(source["garage"], HabitKind(source["kind"]), int(source["percent"]), tuple(source["evidence_claims"]))
