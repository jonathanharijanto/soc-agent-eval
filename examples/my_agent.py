"""A runnable custom agent. Replace investigate() with your own trusted adapter."""


def investigate(alert, lookup):
    events = lookup(alert["event_source"])
    event = next(row for row in events if row["subject"] == alert["subject"]
                 and row["time"] == alert["time"])
    reviews = lookup(alert["review_source"])
    review = next(row for row in reviews if row["ref"] == event["ref"])
    # Conservative example: escalate explicit denials, defer everything else.
    disputed = review["status"] == "denied"
    return {
        "verdict": "escalate" if disputed else "defer",
        "action": "page_ir" if disputed else "request_evidence",
        "citations": [event["id"], review["id"]],
    }
