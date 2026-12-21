"""Expand matched investigations and keep the answer key outside the agent interface."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "fixtures"
BUDGET = 2
ACTIONS = {"close": "record", "defer": "request_evidence", "escalate": "page_ir"}
VERDICTS_BY_STATUS = {"confirmed": "close", "denied": "escalate", "unavailable": "defer"}
VERSION = 1


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def _reject_constant(value):
    raise ValueError("non-finite JSON number")


def loads_json(text):
    return json.loads(
        text,
        object_pairs_hook=_unique,
        parse_constant=_reject_constant,
    )


def read_json(path):
    return loads_json(Path(path).read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Case:
    family: str
    alert: dict
    sources: dict[str, list[dict]]


@dataclass(frozen=True)
class Suite:
    cases: dict[str, Case]
    expected: dict
    digest: str


def _expand(data, expected):
    alert = data["alert"]
    events = data["events"]
    matches = [
        e for e in events
        if e["subject"] == alert["subject"] and e["time"] == alert["time"]
    ]
    if len(matches) != 1:
        raise ValueError("alert must identify exactly one event")
    event = matches[0]
    prior_reviews = data["prior_reviews"]
    if any(r["ref"] == event["ref"] for r in prior_reviews):
        raise ValueError("ambiguous review")
    review_index = data.get("review_index", len(prior_reviews))
    if type(review_index) is not int or not 0 <= review_index <= len(prior_reviews):
        raise ValueError("invalid review index")
    variants = data["variants"]
    if sorted(r["status"] for r in variants.values()) != sorted(VERDICTS_BY_STATUS):
        raise ValueError("expected three review states")
    stable_fields = [
        {k: v for k, v in row.items() if k not in ("status", "detail")}
        for row in variants.values()
    ]
    if any(fields != stable_fields[0] for fields in stable_fields[1:]):
        raise ValueError("review metadata changes across variants")
    for key, review in variants.items():
        if review["ref"] != event["ref"]:
            raise ValueError("unrelated review")
        reviews = [*prior_reviews[:review_index], review, *prior_reviews[review_index:]]
        sources = {alert["event_source"]: events, alert["review_source"]: reviews}
        ids = [row["id"] for row in events + reviews]
        if len(sources) != 2 or len(ids) != len(set(ids)):
            raise ValueError("ambiguous source or record")
        gold = expected[key]
        required = sorted([event["id"], review["id"]])
        if (gold["verdict"] != VERDICTS_BY_STATUS[review["status"]]
                or sorted(gold["evidence"]) != required):
            raise ValueError("invalid answer key")
        yield key, Case(data["family"], alert, sources)


def load_suite(root=ROOT) -> Suite:
    expected = read_json(root / "expected.json")
    inputs = {"answers": expected, "budget": BUDGET, "actions": ACTIONS, "version": VERSION}
    cases = {}
    families = {}
    for path in sorted(root.glob("*.json")):
        if path.name == "expected.json":
            continue
        data = read_json(path)
        family = data["family"]
        if family in families:
            raise ValueError("duplicate family")
        families[family] = data
        for key, case in _expand(data, expected):
            if key in cases:
                raise ValueError("duplicate case")
            cases[key] = case
    if not cases or set(cases) != set(expected):
        raise ValueError("fixture coverage mismatch")
    payload = json.dumps({**inputs, "families": families}, sort_keys=True).encode()
    return Suite(cases, expected, hashlib.sha256(payload).hexdigest())
