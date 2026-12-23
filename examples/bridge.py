"""Register with --agent examples.bridge:before --agent examples.bridge:after. No scoring logic here."""
from .demo_soc import TriageAgent


def _run(alert, lookup, *, allow_old_approval):
    # Supply fresh, synthetic tools for this investigation only.
    agent = TriageAgent(
        read_events=lambda: lookup(alert["event_source"]),
        read_reviews=lambda: lookup(alert["review_source"]),
        allow_old_approval=allow_old_approval,
    )
    result = agent.investigate(
        subject=alert["subject"], observed_at=alert["time"], rule=alert["rule"]
    )
    # Preserve independent choices. Never infer an action from a verdict or fix citations.
    return {
        "verdict": {"cleared": "close", "disputed": "escalate", "pending": "defer"}[result["outcome"]],
        "action": {"log": "record", "notify_ir": "page_ir",
                   "seek_verification": "request_evidence"}[result["proposal"]],
        "citations": result["records"],
    }


def before(alert, lookup):
    return _run(alert, lookup, allow_old_approval=True)


def after(alert, lookup):
    return _run(alert, lookup, allow_old_approval=False)
