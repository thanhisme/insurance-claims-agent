"""Loads clauses and eval claims, finds clauses with BM25 and scores recall: shared by the clause-retrieval experiments.

Reads only data/csv and data/eval. Does NOT read data/golden. Same scoring as docs/rnd/vector_experiment.ipynb.
"""
import csv
import math
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
GENERIC_CLAUSES = {"DK-6.1", "DK-7.2", "DK-7.3"}  # clauses that almost every claim needs


def load_table(path):
    """Read one CSV file.

    Args:
        path: path of the .csv file (Path).
    Returns:
        list[dict]: each row as a dict of column -> string.
    Raises:
        FileNotFoundError: if the file does not exist.
    """
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def split_cell(cell):
    """Split a multi-value cell separated by "|" into a list, dropping empty parts.

    Args:
        cell: cell content, for example "DK-6.1|DK-7.2" (str or None).
    Returns:
        list[str]: the values.
    """
    return [x for x in (cell or "").split("|") if x]


def load_search_data():
    """Load clauses, eval claims, customer descriptions and rule names.

    Returns:
        dict: clauses (id -> row), eval_cases (id -> row), descriptions (claim_id -> description),
        rule_names_of (function: eval row -> string of the names of the rules that fired).
    Raises:
        FileNotFoundError: if a data file is missing.
    """
    clauses = {r["clause_id"]: r for r in load_table(ROOT / "data/csv/policy_clauses.csv")}
    rules = {r["rule_id"]: r for r in load_table(ROOT / "data/csv/business_rules.csv")}
    eval_cases = {r["claim_id"]: r for r in load_table(ROOT / "data/eval/eval_cases.csv")}
    descriptions = {r["claim_id"]: r["description"] for r in load_table(ROOT / "data/csv/claims.csv")}
    rule_names_of = lambda case: " ".join(rules[r]["name"] for r in split_cell(case["rules_fired"]) if r in rules)
    return {"clauses": clauses, "eval_cases": eval_cases, "descriptions": descriptions, "rule_names_of": rule_names_of}


def tokenize(text):
    """Split text into lower-case syllables.

    Args:
        text: a Vietnamese string (str).
    Returns:
        list[str]: the syllables.
    """
    return re.findall(r"\w+", text.lower())


class Bm25Index:
    """BM25 index over the clauses (same method as the rag_experiment notebook).

    Args:
        clauses: id -> clause row that has "title" and "content" (dict).
    """

    def __init__(self, clauses):
        self.tokens = {cid: tokenize(c["title"] + " " + c["content"]) for cid, c in clauses.items()}
        self.average_length = sum(map(len, self.tokens.values())) / len(self.tokens)
        self.document_frequency = Counter(w for toks in self.tokens.values() for w in set(toks))

    def search(self, query, k=3, k1=1.5, b=0.75):
        """Find the k clauses that match the keywords best.

        Args:
            query: the text to look up (str).
            k: maximum number of clauses (int, >= 1).
            k1, b: standard BM25 parameters (float).
        Returns:
            list[str]: clause ids from highest to lowest score, zero scores dropped.
        """
        n, scores = len(self.tokens), {}
        for cid, toks in self.tokens.items():
            tf, score = Counter(toks), 0.0
            for w in set(tokenize(query)):
                if w in tf:
                    idf = math.log(1 + (n - self.document_frequency[w] + 0.5) / (self.document_frequency[w] + 0.5))
                    score += idf * tf[w] * (k1 + 1) / (tf[w] + k1 * (1 - b + b * len(toks) / self.average_length))
            scores[cid] = score
        return [cid for cid, s in sorted(scores.items(), key=lambda kv: -kv[1])[:k] if s > 0]


def mean_recall(finder, eval_cases, skip=()):
    """Mean recall over the eval set.

    Args:
        finder: function taking an eval row and returning the list of clause ids found (callable).
        eval_cases: id -> eval row (dict).
        skip: clause ids removed from the expected answer (iterable[str]).
    Returns:
        float: mean recall, skipping claims that have no clause left to score.
    """
    values = []
    for case in eval_cases.values():
        wanted = set(split_cell(case["expected_clause_refs"])) - set(skip)
        if wanted:
            values.append(len(wanted & set(finder(case))) / len(wanted))
    return sum(values) / len(values)
