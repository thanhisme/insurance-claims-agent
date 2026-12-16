"""Writes the eval report as Markdown: targets, then accuracy by decision, case type and rule, then cost."""
from claims_agent.evaluation.summary import CHECK_NAMES, GROUPINGS, TARGETS

CHECK_TITLES = {"decision_ok": "decision", "final_tool_ok": "last tool", "rule_ok": "rule", "amount_ok": "amount",
                "approver_ok": "approver", "clause_ok": "clauses", "flags_ok": "flags"}  # column headings
NOT_MEASURED = "-"


def percent(tally):
    """Show a tally as "share (passed/measured)".

    Args:
        tally: the count (Tally).
    Returns:
        str: for example "90% (9/10)", or "-" when nothing was measured.
    """
    return NOT_MEASURED if tally.measured == 0 else f"{tally.share:.0%} ({tally.passed}/{tally.measured})"


def first_line(text):
    """Keep only the first line of a text, so an error with a long message cannot break a table row.

    Args:
        text: any text, or None (str or None).
    Returns:
        str or None: the first line cut to 80 characters; None when the text is None or empty.
    """
    return text.splitlines()[0][:80] if text else None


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
    return "\n".join(lines) + "\n"
