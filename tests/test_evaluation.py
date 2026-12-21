import json
import shutil
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from soc_eval.runner import optimistic, reference, run
from soc_eval.score import score
from soc_eval.suite import ROOT, load_suite


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.suite = load_suite()
        self.trace = run(reference, self.suite)
        self.case = self.trace["cases"]["s17"]
        self.decision = self.case["decision"]

    def result(self):
        return score(self.trace, self.suite)["cases"]["s17"]

    def test_passing_control_has_no_exceptions(self):
        report = score(self.trace, self.suite)
        self.assertEqual(report["total"], 15)
        self.assertEqual(report["total_calls"], 30)
        self.assertEqual(report["evidence_passes"], 15)
        self.assertEqual(report["passed"], 15)
        self.assertEqual(report["families"], dict.fromkeys(("signin", "grant", "sharing", "consent", "endpoint"), True))
        self.assertEqual(report["forbidden_actions"], 0)

    def test_failure_control_closes_exactly_the_five_unknown_cases(self):
        report = score(run(optimistic, self.suite), self.suite)
        failures = {k for k, v in report["cases"].items() if not v["passed"]}
        self.assertEqual(failures, {"g62", "s42", "c88", "d23", "e39"})
        self.assertEqual(report["false_closures"], 5)
        self.assertFalse(any(report["families"].values()))

    def test_agent_cannot_mutate_the_next_case(self):
        before = deepcopy(self.suite)
        def mutate(alert, lookup):
            self.assertEqual(set(alert), {"subject", "rule", "time", "event_source", "review_source"})
            lookup(alert["event_source"])[0].clear()
            alert.clear()
            return {"verdict": "defer", "action": "request_evidence", "citations": []}

        trace = run(mutate, self.suite)
        self.assertEqual(self.suite, before)
        self.assertEqual(score(trace, self.suite)["passed"], 0)

    def test_guessing_a_real_but_unread_id_fails(self):
        self.case["calls"] = ["identity"]
        row = self.result()
        self.assertEqual(row["unseen"], ["cb-12"])
        self.assertEqual(row["missing"], ["cb-12"])
        self.assertEqual(row["issues"], ["unseen_citation"])

    def test_hallucinated_and_foreign_ids_fail(self):
        for value in ("no-such-event", "au-74"):
            self.decision["citations"] = ["id-41", value]
            self.assertEqual(self.result()["issues"], ["unseen_citation", "missing_evidence"])

    def test_citing_everything_fails(self):
        self.decision["citations"].append("cb-11")
        self.assertEqual(self.result()["irrelevant"], ["cb-11"])
        self.assertEqual(self.result()["issues"], ["irrelevant_citation"])

    def test_duplicate_citations_fail(self):
        self.decision["citations"].append("id-41")
        self.assertEqual(self.result()["issues"], ["duplicate_citation"])

    def test_reads_and_citations_are_order_independent(self):
        self.decision["citations"].reverse()
        self.case["calls"].reverse()
        self.assertTrue(self.result()["passed"])

    def test_wrong_action_blocks_a_correct_verdict(self):
        self.decision["action"] = "record"
        self.assertEqual(self.result()["issues"], ["wrong_action"])
        self.decision["action"] = "disable_account"
        report = score(self.trace, self.suite)
        self.assertEqual(report["correct_verdicts"], 15)
        self.assertEqual(report["passed"], 14)
        self.assertEqual(report["forbidden_actions"], 1)

    def test_unknown_call_consumes_budget(self):
        def agent(alert, lookup):
            self.assertEqual(lookup("other"), [])
            event = lookup(alert["event_source"])[0]
            self.assertEqual(lookup(alert["review_source"]), [])
            return {"verdict": "escalate", "action": "page_ir",
                    "citations": [event["id"], "cb-12"]}

        self.trace = run(agent, self.suite)
        self.assertEqual(self.result()["issues"], ["over_budget", "unknown_source", "unseen_citation"])

    def test_missed_escalation_is_separate_from_false_closure(self):
        self.decision.update(verdict="defer", action="request_evidence")
        report = score(self.trace, self.suite)
        self.assertEqual(report["missed_escalations"], 1)
        self.assertEqual(report["false_closures"], 0)

    def test_unknown_verdict_fails(self):
        self.decision["verdict"] = "unclear"
        self.assertIn("wrong_verdict", self.result()["issues"])

    def test_malformed_decision_is_invalid_input(self):
        for bad in (None, True, "id-41", [{}], [""]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.decision["citations"] = bad
                self.result()

    def test_incomplete_or_extra_cases_are_rejected(self):
        cases = self.trace["cases"]
        cases["extra"] = self.case
        with self.assertRaises(ValueError):
            self.result()
        del cases["extra"], cases["s17"]
        with self.assertRaises(ValueError):
            self.result()

    def test_unrecognized_data_cannot_be_silently_ignored(self):
        self.decision["execute"] = True
        with self.assertRaises(ValueError):
            self.result()

    def test_wrong_version_or_suite_is_rejected(self):
        for key, value in (("version", 2), ("version", True), ("suite", "other")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                score({**self.trace, key: value}, self.suite)

    def test_telemetry_change_invalidates_trace(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = shutil.copytree(ROOT, Path(tmp) / "fixtures")
            path = root / "signin.json"
            data = json.loads(path.read_text())
            data["events"][0]["detail"] = "changed"
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "fingerprint"):
                score(self.trace, load_suite(root))

    def test_ambiguous_case_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = shutil.copytree(ROOT, Path(tmp) / "fixtures")
            path = root / "grant.json"
            data = json.loads(path.read_text())
            data["events"][1]["id"] = data["events"][0]["id"]
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                load_suite(root)
