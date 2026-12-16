"""The policy clauses (DK-x.y) and which clauses each business rule rests on."""
import csv
from dataclasses import dataclass
from pathlib import Path

PAYOUT_FORMULA_CLAUSE = "DK-6.1"  # how the amount is worked out; cited by every proposal that carries a payout
REF_SEPARATOR = "|"  # separates clause ids in the business_rules table


@dataclass(frozen=True)
class Clause:
    """One clause of the policy wording.

    Args:
        clause_id: for example "DK-6.1" (str).
        chapter: the chapter heading (str).
        title: the clause title (str).
        content: the clause text (str).
    """

    clause_id: str
    chapter: str
    title: str
    content: str


class PolicyClauses:
    """The clauses and the rule-to-clause links, loaded once from the CSV tables.

    Args:
        data_dir: folder holding policy_clauses.csv and business_rules.csv (Path or str).
    Raises:
        FileNotFoundError: if a table is missing.
    """

    def __init__(self, data_dir):
        with open(Path(data_dir) / "policy_clauses.csv", newline="", encoding="utf-8") as f:
            self._clauses = {row["clause_id"]: Clause(row["clause_id"], row["chapter"], row["title"], row["content"])
                             for row in csv.DictReader(f)}
        with open(Path(data_dir) / "business_rules.csv", newline="", encoding="utf-8") as f:
            self._refs_by_rule = {row["rule_id"]: tuple(r for r in row["clause_refs"].split(REF_SEPARATOR) if r)
                                  for row in csv.DictReader(f)}

    def all(self):
        """Every clause, in table order.

        Returns:
            list[Clause]: the clauses.
        """
        return list(self._clauses.values())

    def get(self, clause_id):
        """Look one clause up.

        Args:
            clause_id: for example "DK-6.1" (str).
        Returns:
            Clause: the clause.
        Raises:
            KeyError: if no clause has this id.
        """
        return self._clauses[clause_id]

    def unknown_ids(self, clause_ids):
        """Pick out the ids that are not clauses, which is how an invented citation shows.

        Args:
            clause_ids: ids to check (iterable[str]).
        Returns:
            list[str]: the ids that do not exist, in the order given.
        """
        return [clause_id for clause_id in clause_ids if clause_id not in self._clauses]

    def refs_for_rule(self, rule_id):
        """The clauses a business rule rests on.

        Args:
            rule_id: for example "R12b" (str).
        Returns:
            tuple[str]: clause ids; empty when the rule is unknown or has none.
        """
        return self._refs_by_rule.get(str(rule_id), ())
