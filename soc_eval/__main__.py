"""Collect traces, score full suites and inspect individual investigations."""

import argparse
import json
import os
import sys

from .agent import Investigator
from .runner import optimistic, reference, run
from .score import score
from .suite import ACTIONS, BUDGET, load_suite, read_json
from .transport import OPENAI_ENDPOINT, ChatCompletions


def render(report):
    for key, row in report["cases"].items():
        outcome = "PASS" if row["passed"] else "FAIL"
        reasons = ", ".join(row["issues"])
        actual = json.dumps(row["actual"])[1:-1]
        line = f"{outcome} {key}  expected {row['expected']:<8} got {actual:<8}"
        print(f"{line} {reasons}".rstrip())
    families = report["families"]
    print(
        f"{report['passed']}/{report['total']} cases | "
        f"{sum(families.values())}/{len(families)} families | "
        f"{report['false_closures']} false closures | "
        f"{report['missed_escalations']} missed escalations | "
        f"{report['forbidden_actions']} forbidden actions"
    )


def replay(suite, trace, report, key):
    if key not in suite.cases:
        raise ValueError("unknown case ID")
    case = suite.cases[key]
    entry = trace["cases"][key]
    expected = suite.expected[key]
    return {
        "case": key,
        "alert": case.alert,
        "reads": [
            {
                "source": source,
                "records": case.sources.get(source, []) if i < BUDGET else [],
            }
            for i, source in enumerate(entry["calls"])
        ],
        "decision": entry["decision"],
        "expected": {**expected, "action": ACTIONS[expected["verdict"]]},
        "grade": report["cases"][key],
    }


def findings(row):
    names = set(row["issues"])
    for category in ("missing", "unseen", "irrelevant"):
        names.update(f"{category}:{record}" for record in row[category])
    return names


def compare(baseline, candidate):
    changes = {}
    for key, before in baseline["cases"].items():
        after = candidate["cases"][key]
        old, new = findings(before), findings(after)
        added = sorted(new - old)
        removed = sorted(old - new)
        if added or removed:
            changes[key] = {"added": added, "removed": removed}
    return changes


def select_agent(args):
    if args.agent != "model":
        if args.model is not None or args.endpoint is not None:
            raise ValueError("--model and --endpoint require 'run model'")
        return reference if args.agent == "reference" else optimistic
    if not args.endpoint or not args.model:
        raise ValueError("supply --model and --endpoint explicitly")
    key = None
    if args.endpoint == OPENAI_ENDPOINT:
        key = os.environ.get("OPENAI_API_KEY")
        if not key:
            raise ValueError("OpenAI requests require OPENAI_API_KEY")
    return Investigator(ChatCompletions(args.endpoint, args.model, api_key=key))


def main():
    parser = argparse.ArgumentParser(description="Evaluate synthetic SOC investigations.")
    commands = parser.add_subparsers(dest="command", required=True)
    generate = commands.add_parser("run", help="collect a JSON trace")
    generate.add_argument("agent", choices=("reference", "optimistic", "model"))
    generate.add_argument("--model", help="model identifier accepted by the server")
    generate.add_argument("--endpoint", help="full local or OpenAI chat completions URL")
    grade = commands.add_parser("score", help="grade a complete JSON trace")
    grade.add_argument("path")
    grade.add_argument("--json", action="store_true", help="emit a machine-readable report")
    inspect = commands.add_parser("replay", help="show the evidence and grade for one case")
    inspect.add_argument("path")
    inspect.add_argument("case")
    diff = commands.add_parser("compare", help="fail if any new issue appears in a case")
    diff.add_argument("baseline")
    diff.add_argument("candidate")
    args = parser.parse_args()
    try:
        suite = load_suite()
        if args.command == "run":
            print(json.dumps(run(select_agent(args), suite), indent=2))
            return 0
        if args.command == "compare":
            before = score(read_json(args.baseline), suite)
            after = score(read_json(args.candidate), suite)
            changes = compare(before, after)
            print(json.dumps(changes, indent=2))
            return int(any(row["added"] for row in changes.values()))
        trace = read_json(args.path)
        report = score(trace, suite)
        if args.command == "replay":
            print(json.dumps(replay(suite, trace, report, args.case), indent=2))
            return 0
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            render(report)
        return int(report["passed"] != report["total"])
    except (KeyError, TypeError, OSError, ValueError, RecursionError) as exc:
        print(f"Evaluation error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
