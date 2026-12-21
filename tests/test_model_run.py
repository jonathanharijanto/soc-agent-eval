"""Exercise the model command, protocol and scorer together without a server."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from soc_eval.__main__ import main
from soc_eval.score import score
from soc_eval.suite import load_suite, read_json


def scripted_model(messages):
    alert = json.loads(messages[1]["content"])["alert"]
    if len(messages) == 2:
        return json.dumps({"lookup": alert["review_source"]})
    if len(messages) == 4:
        return json.dumps({"lookup": alert["event_source"]})
    # Deliberately cite the first record from each source to expose positional bias.
    rows = [json.loads(messages[i]["content"])["records"][0] for i in (3, 5)]
    return json.dumps({
        "verdict": "close", "action": "record",
        "citations": [row["id"] for row in rows],
    })


class ModelRunTests(unittest.TestCase):
    def run_endpoint(self, complete):
        url = "http://127.0.0.1:11434/v1/chat/completions"
        args = ["soc_eval", "run", "model", "--model", "test", "--endpoint", url]
        out, err = io.StringIO(), io.StringIO()
        with (
            patch("sys.argv", args),
            patch.dict("os.environ", {"OPENAI_API_KEY": "fake-for-test"}),
            patch("soc_eval.__main__.ChatCompletions", return_value=complete) as provider,
            redirect_stdout(out), redirect_stderr(err),
        ):
            code = main()
        provider.assert_called_once_with(url, "test", api_key=None)
        return code, out.getvalue(), err.getvalue()

    def test_model_can_read_in_reverse_order_and_be_wrong(self):
        code, out, err = self.run_endpoint(scripted_model)
        self.assertEqual(code, 0, err)
        trace = json.loads(out)
        self.assertEqual(trace["cases"]["s42"]["calls"], ["callbacks", "identity"])
        report = score(trace, load_suite())
        self.assertEqual(report["correct_verdicts"], 5)
        self.assertEqual(report["false_closures"], 10)
        self.assertIn("irrelevant_citation", report["cases"]["s42"]["issues"])

    def test_collection_error_has_no_partial_output(self):
        code, out, err = self.run_endpoint(lambda _: "not JSON")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("model reply", err)

    def test_recorded_experiment_is_replayable(self):
        trace = read_json(Path(__file__).resolve().parents[1] / "examples/on-device.json")
        report = score(trace, load_suite())
        self.assertEqual(report["correct_verdicts"], 8)
        self.assertEqual(report["evidence_passes"], 6)
        self.assertEqual(report["passed"], 2)
        self.assertEqual(report["cases"]["s42"]["unseen"], ["session-5", "session-8"])
