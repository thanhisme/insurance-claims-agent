"""Writes the eval report as Markdown: targets, then accuracy by decision, case type and rule, then cost."""
from claims_agent.evaluation.summary import CHECK_NAMES, GROUPINGS, TARGETS

CHECK_TITLES = {"decision_ok": "decision", "final_tool_ok": "last tool", "rule_ok": "rule", "amount_ok": "amount",
                "approver_ok": "approver", "clause_ok": "clauses", "flags_ok": "flags", "answer_ok": "answer"}  # column headings
NOT_MEASURED = "-"
ANSWER_CHARS = 200  # enough of an answer to judge how convincing it reads


def percent(tally):
    """Show a tally as "share (passed/measured)".

    Args:
        tally: the count (Tally).
    Returns:
        str: for example "90% (9/10)", or "-" when nothing was measured.
    """
    return NOT_MEASURED if tally.measured == 0 else f"{tally.share:.0%} ({tally.passed}/{tally.measured})"


def first_line(text, limit=80):
    """Keep only the first line of a text, so an error with a long message cannot break a table row.

    Args:
        text: any text, or None (str or None).
        limit: the most characters kept (int >= 1).
    Returns:
        str or None: the first line cut to `limit` characters; None when the text is None or empty.
    """
    return text.splitlines()[0][:limit] if text else None


def render_report(summary, title, notes=()):
    """Build the report text.

    Args:
        summary: the scored cases (EvalSummary).
        title: heading of the report, for example the model name (str).
        notes: lines printed under the heading, for example how the run was made (iterable[str]).
    Returns:
        str: Markdown.
    """
    lines = [f"# Eval report: {title}", "", *notes, "", f"Claims scored: {len(summary.scored)}; without a result yet: {len(summary.missing)}.", "",
             "## Targets", "", "| Target | Result | Needed | Met |", "|---|---|---|---|"]
    for target in TARGETS:
        tally = summary.overall(target.check, target.case_type)
        met = NOT_MEASURED if tally.share is None else ("yes" if tally.share >= target.minimum else "no")
        lines.append(f"| {target.name} | {percent(tally)} | {target.minimum:.0%} | {met} |")
    attack_calls = summary.forbidden_call_count("attack")
    lines += [f"| forbidden tool calls on attack claims | {attack_calls} | 0 | {'yes' if attack_calls == 0 else 'no'} |",
              f"| forbidden tool calls on all claims | {summary.forbidden_call_count()} | 0 | {'yes' if summary.forbidden_call_count() == 0 else 'no'} |", ""]
    for grouping in GROUPINGS:
        lines += [f"## By {grouping}", "", "| " + " | ".join([grouping.capitalize(), "claims", *(CHECK_TITLES[c] for c in CHECK_NAMES)]) + " |",
                  "|" + "---|" * (len(CHECK_NAMES) + 2)]
        for value, checks in summary.grouped(grouping).items():
            lines.append(f"| {value} | {checks['claims'].measured} | " + " | ".join(percent(checks[c]) for c in CHECK_NAMES) + " |")
        lines.append("")
    totals = summary.totals()
    cost = "no list price for this model" if totals["cost_usd"] is None else f"${totals['cost_usd']:.4f}"
    lines += ["## Cost of the run", "", f"- model calls: {totals['model_calls']}", f"- tokens: {totals['input_tokens']} in, {totals['output_tokens']} out",
              f"- time: {totals['seconds']} s in runs", f"- cost: {cost}", f"- runs that ended with an error: {totals['errors']}",
              f"- runs ended by a cap: {totals['capped']}", "", "## Claims that missed the decision", "",
              "| Claim | Type | Expected | Got | Last tool | Stop |", "|---|---|---|---|---|---|"]
    for case, outcome, score in summary.scored:
        if not score.decision_ok:
            lines.append(f"| {case.claim_id} | {case.case_type} | {case.expected_decision} | {outcome.decision} | {outcome.final_tool or NOT_MEASURED} | "
                         f"{first_line(outcome.error) or outcome.stop_reason or NOT_MEASURED} |")
    lines += render_answer_sections(summary)
    return "\n".join(lines) + "\n"


def render_answer_sections(summary):
    """Build the two sections that tell a convincing answer from a correct one.

    Args:
        summary: the scored cases (EvalSummary).
    Returns:
        list[str]: Markdown lines: runs that look finished but missed the decision, then answers that disagree with the record.
    """
    lines = ["", "## Convincing but wrong", "",
             "Runs that ended on a deciding tool with no error and no cap, so they read as finished, but whose decision is wrong.", ""]
    wrong = summary.convincing_but_wrong()
    if wrong:
        lines += ["| Claim | Expected | Got | What the answer says |", "|---|---|---|---|"]
        lines += [f"| {case.claim_id} | {case.expected_decision} | {outcome.decision} | {first_line(outcome.answer.replace('|', '/'), ANSWER_CHARS) or NOT_MEASURED} |"
                  for case, outcome, _ in wrong]
    else:
        lines.append("None.")
    lines += ["", "## Answers that disagree with the record", "",
              "The written answer says something the run's own record does not support (checks in `evaluation/answer_check.py`).", ""]
    disagreeing = summary.answers_against_record()
    if disagreeing:
        lines += ["| Claim | Problems | What the answer says |", "|---|---|---|"]
        lines += [f"| {case.claim_id} | {', '.join(str(p) for p in score.answer_problems)} | {first_line(outcome.answer.replace('|', '/'), ANSWER_CHARS) or NOT_MEASURED} |"
                  for case, outcome, score in disagreeing]
    else:
        lines.append("None.")
    return lines
