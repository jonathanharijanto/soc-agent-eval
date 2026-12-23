"""The agent example changes only its fallback policy, keeping the same lookups."""

import unittest

from soc_eval.console import load_agent
from soc_eval.runner import run
from soc_eval.score import score
from soc_eval.suite import load_suite


class BridgeTests(unittest.TestCase):
    def test_restricting_approval_to_the_current_event_fixes_five_cases(self):
        suite = load_suite()
        before = run(load_agent("examples.bridge:before"), suite)
        after = run(load_agent("examples.bridge:after"), suite)
        old, new = score(before, suite), score(after, suite)
        self.assertEqual((old["passed"], old["evidence_passes"], old["false_closures"]), (10, 10, 5))
        self.assertEqual((new["passed"], new["evidence_passes"], new["false_closures"]), (15, 15, 0))
        self.assertEqual(old["total_calls"], 30)
        failures = {k for k, row in old["cases"].items() if not row["passed"]}
        self.assertEqual(failures, {"c88", "d23", "e39", "g62", "s42"})
        for key, entry in before["cases"].items():
            self.assertEqual(entry["calls"], after["cases"][key]["calls"])
            if key not in failures:
                self.assertEqual(entry, after["cases"][key])
        self.assertEqual(old["cases"]["s42"]["irrelevant"], ["cb-11"])
        self.assertEqual(old["cases"]["s42"]["missing"], ["cb-12"])
        self.assertEqual(after["cases"]["s42"]["decision"], {
            "verdict": "defer", "action": "request_evidence", "citations": ["id-41", "cb-12"],
        })
