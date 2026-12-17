"""What is embedded for a clause, and the mark that tells when saved vectors are out of date."""
import hashlib
import json

VECTOR_FORMAT_VERSION = 1  # change when the saved layout changes, so old vectors are not read as new ones


def embedded_text(clause):
    """The text of a clause that is embedded and searched.

    Args:
        clause: the clause (Clause).
    Returns:
        str: its id, title and content.
    """
    return f"{clause.clause_id} {clause.title}. {clause.content}"


def clause_fingerprint(model_name, clauses):
    """A hash of the model and the clause texts, so a changed clause or model makes saved vectors stale.

    Args:
        model_name: the embedding model (str).
        clauses: every clause, in table order (list[Clause]).
    Returns:
        str: hex digest.
    """
    text = json.dumps([VECTOR_FORMAT_VERSION, model_name, [embedded_text(clause) for clause in clauses]])
    return hashlib.sha256(text.encode()).hexdigest()
