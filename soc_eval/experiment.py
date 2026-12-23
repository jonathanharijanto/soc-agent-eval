"""Plan a provider comparison offline. Only --live reads credentials or sends requests."""

import argparse
import getpass
import hashlib
import json
import math
import os
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

from .agent import Investigator, SYSTEM_PROMPT
from .providers import MeteredChat, OUTPUT_LIMIT, PROFILES, ProviderError
from .runner import investigate, run
from .score import grade_case, score
from .suite import ROOT, VERSION, load_suite, read_json


def estimate(suite, providers):
    """Replay the published run through the prompt builder, counting message characters."""
    trace = read_json(ROOT.parent / "examples/on-device.json")
    score(trace, suite)
    replies = iter(
        json.dumps(obj)
        for key in suite.cases
        for item in [trace["cases"][key]]
        for obj in [*({"lookup": s} for s in item["calls"]), item["decision"]]
    )
    sizes = []

    def recorded(messages):
        reply = next(replies)
        sizes.append((sum(len(m["content"]) for m in messages), len(reply)))
        return reply

    reproduced = run(Investigator(recorded), suite)
    if reproduced != trace:
        raise ValueError("recorded run no longer replays")
    chars = sum(x for x, _ in sizes)
    reply_chars = sum(y for _, y in sizes)
    # Round up for provider framing and small hidden outputs. Not a tokenizer.
    inputs = math.ceil((chars / 3 + 80 * len(sizes)) / 5000) * 5000
    outputs = math.ceil((reply_chars / 3 + 25 * len(sizes)) / 1000) * 1000
    return {
        "input_characters": chars, "output_characters": reply_chars,
        "requests_per_model": len(sizes), "estimated_input_tokens": inputs,
        "estimated_output_tokens": outputs,
        "providers": {
            name: {"model": PROFILES[name].model,
                   "estimated_usd": PROFILES[name].usd(inputs, outputs),
                   "full_output_usd": PROFILES[name].usd(inputs, len(sizes) * OUTPUT_LIMIT)}
            for name in providers
        },
    }


def evaluate(suite, chat):
    """Keep bad protocol answers in the denominator. Stop a provider on transport errors."""
    agent = Investigator(chat)
    grades, cases, errors = {}, {}, {}
    stopped = None
    for key, case in suite.cases.items():
        try:
            entry = investigate(agent, case)
            grades[key] = grade_case(case, suite.expected[key], entry)
            cases[key] = entry
        except ProviderError as exc:
            stopped = {"case": key, "reason": str(exc)}
            break
        except ValueError:
            errors[key] = "invalid or incomplete model response"
    rows = list(grades.values())
    total = len(suite.cases)
    trace = None
    if len(cases) == total:
        trace = {"version": VERSION, "suite": suite.digest, "cases": cases}
    return trace, {
        "planned": total, "graded": len(rows), "protocol_failures": errors,
        "stopped": stopped, "passed": sum(r["passed"] for r in rows),
        "verdicts": sum(r["expected"] == r["actual"] for r in rows),
        "evidence": sum(
            not (r["missing"] or r["unseen"] or r["irrelevant"]
                 or "duplicate_citation" in r["issues"]) for r in rows
        ),
        "false_closures": sum("false_closure" in r["issues"] for r in rows),
        "missed_escalations": sum("missed_escalation" in r["issues"] for r in rows),
        "excess_escalations": sum(
            r["actual"] == "escalate" and r["expected"] != "escalate" for r in rows
        ),
        "forbidden_actions": sum("forbidden_action" in r["issues"] for r in rows),
        "grades": grades,
    }


def secret(profile):
    key = os.environ.get(profile.env)
    if key:
        return key
    if not sys.stdin.isatty():
        raise ValueError(f"{profile.env} is missing. Use a private interactive terminal.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass(f"{profile.env} (hidden): ")


def save(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")


def collect(suite, providers, destination, limit):
    ledger = []
    chats = {name: MeteredChat(name, secret(PROFILES[name]), ledger, limit) for name in providers}
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    summary = {
        "started_utc": datetime.now(timezone.utc).isoformat(), "suite": suite.digest,
        "prompt_sha256": hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest(),
        "output_limit": OUTPUT_LIMIT, "local_guard_usd": limit, "providers": {},
    }
    incomplete = False
    for name, chat in chats.items():
        trace, report = evaluate(suite, chat)
        if trace is not None:
            save(destination / f"{name}.trace.json", trace)
        else:
            incomplete = True
        calls = chat.calls
        report.update(
            model=chat.profile.model, requests=len(calls),
            seconds=round(sum(c["seconds"] for c in calls), 3),
            input_tokens=sum(c.get("input_tokens", 0) for c in calls),
            output_tokens=sum(c.get("output_tokens", 0) for c in calls),
            list_usd=round(sum(c.get("list_usd", 0) for c in calls), 8),
            unmetered_requests=sum("list_usd" not in c for c in calls),
        )
        save(destination / f"{name}.report.json", {**report, "calls": calls})
        summary["providers"][name] = {k: v for k, v in report.items() if k != "grades"}
        print(f"{name}: {report['passed']}/{report['planned']} passed, "
              f"{report['graded']} graded, ${report['list_usd']:.5f} metered at list rates")
        if report["stopped"]:
            print(f"Stopped {name}: {report['stopped']['reason']}", file=sys.stderr)
    summary["spent_or_reserved_usd"] = round(sum(ledger), 8)
    save(destination / "summary.json", summary)
    return 2 if incomplete else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="send synthetic data to selected APIs")
    parser.add_argument("--providers", nargs="+", choices=tuple(PROFILES), default=list(PROFILES))
    parser.add_argument("--out", type=Path, help="a new directory for the live run")
    parser.add_argument("--max-usd", type=float, default=0.25, help="local list-price guard")
    args = parser.parse_args()
    if len(set(args.providers)) != len(args.providers):
        parser.error("duplicate provider")
    if not math.isfinite(args.max_usd) or args.max_usd <= 0:
        parser.error("use a positive, finite spending guard")
    if args.live != (args.out is not None):
        parser.error("use --live and --out together, or neither for a free estimate")
    try:
        suite = load_suite()
        plan = estimate(suite, args.providers)
        print("LIVE API RUN" if args.live else "OFFLINE PLAN — no API requests or credentials")
        print(f"{len(suite.cases)} cases | up to {len(suite.cases) * 3} requests/model | "
              f"{plan['estimated_input_tokens']:,} input + "
              f"{plan['estimated_output_tokens']:,} output tokens/model (estimated)")
        rows = plan["providers"]
        for row in rows.values():
            print(f"{row['model']:<25} ${row['estimated_usd']:.5f}")
        print(f"Total estimate ${sum(r['estimated_usd'] for r in rows.values()):.5f} | "
              f"at {OUTPUT_LIMIT} output tokens/request "
              f"${sum(r['full_output_usd'] for r in rows.values()):.5f} (same input estimate)")
        if not args.live:
            return 0
        return collect(suite, args.providers, args.out, args.max_usd)
    except (ValueError, OSError, EOFError, getpass.GetPassWarning) as exc:
        print(f"Experiment stopped: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
