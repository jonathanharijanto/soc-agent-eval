"""Offline stand-in for an existing SOC agent. No evaluator imports or live tools."""


class TriageAgent:
    def __init__(self, *, read_events, read_reviews, allow_old_approval=False):
        self.read_events = read_events
        self.read_reviews = read_reviews
        self.allow_old_approval = allow_old_approval

    def investigate(self, *, subject, observed_at, rule):
        events = self.read_events()
        event = next(row for row in events
                     if row["subject"] == subject and row["time"] == observed_at)
        reviews = self.read_reviews()
        review = next(row for row in reviews if row["ref"] == event["ref"])

        # The first version mistakenly accepts a different event's approval on timeout.
        if self.allow_old_approval and review["status"] == "unavailable":
            review = next((r for r in reviews if r["status"] == "confirmed"), review)

        outcome, proposal = {
            "confirmed": ("cleared", "log"),
            "denied": ("disputed", "notify_ir"),
            "unavailable": ("pending", "seek_verification"),
        }[review["status"]]
        return {"outcome": outcome, "proposal": proposal, "records": [event["id"], review["id"]]}
