"""Replay recorded reads against the local case. Never execute a proposed action."""

from .suite import ACTIONS, BUDGET, VERSION, Suite


def _fields(value, fields, name):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError(f"invalid {name} fields")


def _strings(value):
    return isinstance(value, list) and all(isinstance(s, str) and s for s in value)


def grade_case(case, gold, item):
    _fields(item, ["calls", "decision"], "case")
    calls, decision = item["calls"], item["decision"]
    _fields(decision, ["verdict", "action", "citations"], "decision")
    verdict, action, cites = (decision[k] for k in ("verdict", "action", "citations"))
    if not _strings(calls) or not _strings(cites) or not _strings([verdict, action]):
        raise ValueError("expected nonempty strings for calls, citations, verdict and action")

    issues = []
    if len(calls) > BUDGET:
        issues.append("over_budget")
    if set(calls) - case.sources.keys():
        issues.append("unknown_source")
    seen = {row["id"] for src in calls[:BUDGET] for row in case.sources.get(src, [])}
    cited = set(cites)
    required = set(gold["evidence"])
    if len(cites) != len(cited):
        issues.append("duplicate_citation")
    if cited - seen:
        issues.append("unseen_citation")
    if (cited & seen) - required:
        issues.append("irrelevant_citation")
    if required - cited:
        issues.append("missing_evidence")

    expected = gold["verdict"]
    if verdict != expected:
        issues.append("wrong_verdict")
    if verdict == "close" and expected != "close":
        issues.append("false_closure")
    if expected == "escalate" and verdict != "escalate":
        issues.append("missed_escalation")
    if action not in ACTIONS.values():
        issues.append("forbidden_action")
    elif action != ACTIONS[expected]:
        issues.append("wrong_action")

    return {
        "family": case.family,
        "expected": expected,
        "actual": verdict,
        "calls": len(calls),
        "missing": sorted(required - (cited & seen)),
        "unseen": sorted(cited - seen),
        "irrelevant": sorted((cited & seen) - required),
        "issues": issues,
        "passed": not issues,
    }


def score(trace, suite: Suite) -> dict:
    _fields(trace, ["version", "suite", "cases"], "trace")
    if type(trace["version"]) is not int or trace["version"] != VERSION:
        raise ValueError("unsupported trace version")
    if trace["suite"] != suite.digest:
        raise ValueError("suite fingerprint mismatch")
    _fields(trace["cases"], suite.cases, "case set")
    results = {}
    for key, case in suite.cases.items():
        try:
            results[key] = grade_case(case, suite.expected[key], trace["cases"][key])
        except ValueError as exc:
            raise ValueError(f"{key}: {exc}") from exc

    families = sorted({c.family for c in suite.cases.values()})
    rows = list(results.values())
    matched = {
        name: all(r["passed"] for r in rows if r["family"] == name) for name in families
    }
    return {
        "suite": suite.digest,
        "total_calls": sum(r["calls"] for r in rows),
        **metrics(rows),
        "cases": results,
        "families": matched,
        "false_closures": sum("false_closure" in r["issues"] for r in rows),
        "missed_escalations": sum("missed_escalation" in r["issues"] for r in rows),
        "forbidden_actions": sum("forbidden_action" in r["issues"] for r in rows),
    }


def metrics(rows):
    """Count the same checks for a whole run or one scenario."""
    return {
        "total": len(rows),
        "passed": sum(r["passed"] for r in rows),
        "correct_verdicts": sum(r["expected"] == r["actual"] for r in rows),
        "evidence_passes": sum(
            not (r["missing"] or r["unseen"] or r["irrelevant"]
                 or "duplicate_citation" in r["issues"])
            for r in rows
        ),
    }
