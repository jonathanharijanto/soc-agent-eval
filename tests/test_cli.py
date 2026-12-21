import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class CommandTests(unittest.TestCase):
    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "soc_eval", *args], text=True, capture_output=True
        )

    def test_json_round_trip_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.json"
            for control, code, passed in (("reference", 0, 15), ("optimistic", 1, 10)):
                trace = self.cli("run", control)
                self.assertEqual(trace.returncode, 0, trace.stderr)
                path.write_text(trace.stdout)
                result = self.cli("score", path, "--json")
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertEqual(json.loads(result.stdout)["passed"], passed)
                self.assertEqual(self.cli("score", path, "--json").stdout, result.stdout)

    def test_invalid_input_returns_two_without_a_partial_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.json"
            for doc in ('{"cases": {}, "cases": {}}', '[]', '{', 'NaN', 'null'):
                path.write_text(doc)
                result = self.cli("score", path)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertIn("Evaluation error", result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_replay_exposes_actual_read_order_and_wrong_action(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "trace.json"
            trace = json.loads(self.cli("run", "optimistic").stdout)
            trace["cases"]["s42"]["calls"] = ["callbacks", "identity", "identity"]
            path.write_text(json.dumps(trace))
            result = self.cli("replay", path, "s42")
            self.assertEqual(result.returncode, 0, result.stderr)
            replay = json.loads(result.stdout)
            self.assertEqual(replay["reads"][0]["source"], "callbacks")
            self.assertIn("cb-12", [r["id"] for r in replay["reads"][0]["records"]])
            self.assertEqual(replay["reads"][2]["records"], [])
            self.assertEqual(replay["expected"]["action"], "request_evidence")
            self.assertEqual(replay["decision"]["action"], "record")
            self.assertIn("false_closure", replay["grade"]["issues"])
            self.assertEqual(self.cli("replay", path, "absent").returncode, 2)

    def test_comparison_catches_new_issues_on_a_case_that_already_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            baseline = Path(tmp) / "baseline.json"
            candidate = Path(tmp) / "candidate.json"
            trace = json.loads(self.cli("run", "optimistic").stdout)
            baseline.write_text(json.dumps(trace))
            trace["cases"]["s42"]["decision"]["citations"] = []
            candidate.write_text(json.dumps(trace))
            worse = self.cli("compare", baseline, candidate)
            self.assertEqual(worse.returncode, 1)
            self.assertEqual(json.loads(worse.stdout), {
                "s42": {"added": ["missing:cb-12", "missing:id-41", "missing_evidence"], "removed": []}
            })
            better = self.cli("compare", candidate, baseline)
            self.assertEqual(better.returncode, 0)
            self.assertEqual(json.loads(better.stdout)["s42"]["removed"], ["missing:cb-12", "missing:id-41", "missing_evidence"])
            trace["suite"] = "old"
            candidate.write_text(json.dumps(trace))
            self.assertEqual(self.cli("compare", baseline, candidate).returncode, 2)

    def test_model_requires_explicit_settings(self):
        for args in (("model",), ("model", "--model", "test"), ("reference", "--model", "test")):
            result = self.cli("run", *args)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")

    def test_losing_more_evidence_counts_even_with_same_issue_categories(self):
        with tempfile.TemporaryDirectory() as tmp:
            b = Path(tmp) / "b.json"
            c = Path(tmp) / "c.json"
            trace = json.loads(self.cli("run", "reference").stdout)
            citations = trace["cases"]["s42"]["decision"]["citations"]
            citations.remove("cb-12")
            b.write_text(json.dumps(trace))
            citations.clear()
            c.write_text(json.dumps(trace))
            result = self.cli("compare", b, c)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(result.stdout)["s42"]["added"], ["missing:id-41"])
