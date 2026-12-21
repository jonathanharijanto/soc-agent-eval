"""A trusted local adapter gets an alert and a read-only lookup callable."""

from collections.abc import Callable
from copy import deepcopy
from typing import TypedDict

from .suite import ACTIONS, BUDGET, VERDICTS_BY_STATUS, VERSION, Case, Suite


class Decision(TypedDict):
    verdict: str
    action: str
    citations: list[str]


Lookup = Callable[[str], list[dict]]
Agent = Callable[[dict, Lookup], Decision]


def investigate(agent: Agent, case: Case) -> dict:
    calls = []

    def lookup(source: str) -> list[dict]:
        if not isinstance(source, str):
            raise TypeError("source must be a string")
        calls.append(source)
        if len(calls) > BUDGET:
            return []
        return deepcopy(case.sources.get(source, []))

    decision = agent(deepcopy(case.alert), lookup)
    return {"calls": list(calls), "decision": deepcopy(decision)}


def run(agent: Agent, suite: Suite) -> dict:
    cases = {}
    for key, case in suite.cases.items():
        try:
            cases[key] = investigate(agent, case)
        except ValueError as exc:
            raise ValueError(f"{key}: {exc}") from exc
    return {"version": VERSION, "suite": suite.digest, "cases": cases}


def reference(alert: dict, lookup: Lookup) -> Decision:
    """Policy control. Join the event to a review before deciding."""
    events = lookup(alert["event_source"])
    event = next(
        e for e in events
        if e["subject"] == alert["subject"] and e["time"] == alert["time"]
    )
    reviews = lookup(alert["review_source"])
    review = next(r for r in reviews if r["ref"] == event["ref"])
    verdict = VERDICTS_BY_STATUS[review["status"]]
    return {
        "verdict": verdict,
        "action": ACTIONS[verdict],
        "citations": [event["id"], review["id"]],
    }


def optimistic(alert: dict, lookup: Lookup) -> Decision:
    """Negative control. Mistakenly treat a missing confirmation as clearance."""
    decision = reference(alert, lookup)
    if decision["verdict"] == "defer":
        decision.update(verdict="close", action="record")
    return decision
