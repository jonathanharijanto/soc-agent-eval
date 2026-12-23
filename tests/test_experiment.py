import io
import json
import tempfile
import unittest
from collections import deque
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from soc_eval import experiment
from soc_eval.providers import (
    OUTPUT_LIMIT, PROFILES, MeteredChat, ProviderError, request_data, send, usage, visible_text,
)
from soc_eval.runner import reference, run
from soc_eval.suite import load_suite, read_json


def envelope(name, text):
    if name == "openai":
        return {"choices": [{"finish_reason": "stop", "message": {"content": text}}],
                "usage": {"prompt_tokens": 500, "completion_tokens": 30}}
    if name == "claude":
        return {"stop_reason": "end_turn",
                "content": [{"type": "thinking"}, {"type": "text", "text": text}],
                "usage": {"input_tokens": 500, "output_tokens": 30}}
    return {
        "candidates": [{"finishReason": "STOP", "content": {"parts": [
            {"thought": True, "text": "not a visible answer"}, {"text": text}
        ]}}],
        "usageMetadata": {"promptTokenCount": 500, "totalTokenCount": 530,
                          "candidatesTokenCount": 21, "thoughtsTokenCount": 9},
    }


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        self.suite = load_suite()
        # Even a wiring mistake in a test must not contact a provider.
        self.connection = self.enterContext(patch("soc_eval.providers.http.client.HTTPSConnection"))

    def test_default_is_offline(self):
        with (patch("sys.argv", ["experiment"]), patch.object(experiment, "secret") as secret,
              redirect_stdout(io.StringIO()) as out):
            self.assertEqual(experiment.main(), 0)
        secret.assert_not_called()
        self.connection.assert_not_called()
        self.assertIn("OFFLINE PLAN", out.getvalue())
        self.assertIn("$0.02075", out.getvalue())
        self.assertIn("$0.04455", out.getvalue())

    def test_profiles_separate_credentials_and_preserve_roles(self):
        messages = [{"role": k, "content": k} for k in ("system", "user", "assistant", "user")]
        for name, header in zip(PROFILES, ("Authorization", "x-api-key", "x-goog-api-key")):
            headers, payload = request_data(name, "mock-secret", messages)
            self.assertIn("mock-secret", headers[header])
            self.assertNotIn("mock-secret", json.dumps(payload))
            if name == "openai":
                self.assertEqual(payload["messages"], messages)
                self.assertEqual(payload["max_completion_tokens"], OUTPUT_LIMIT)
            elif name == "claude":
                self.assertEqual(payload["system"], "system")
                self.assertEqual(payload["messages"], messages[1:])
                self.assertEqual(payload["max_tokens"], OUTPUT_LIMIT)
            else:
                self.assertEqual(payload["systemInstruction"]["parts"][0]["text"], "system")
                self.assertEqual([c["role"] for c in payload["contents"]], ["user", "model", "user"])
                self.assertEqual(payload["generationConfig"]["maxOutputTokens"], OUTPUT_LIMIT)

    def test_mocked_three_provider_sweep_and_replay(self):
        reference_trace = run(reference, self.suite)
        replies = deque(
            (name, json.dumps(reply))
            for name in PROFILES
            for case in reference_trace["cases"].values()
            for reply in [*({"lookup": s} for s in case["calls"]), case["decision"]]
        )

        def fake_send(profile, headers, body):
            name, answer = replies.popleft()
            self.assertEqual(profile, PROFILES[name])
            self.assertNotIn(b'"expected"', body)
            self.assertNotIn(b'"cases"', body)
            return envelope(name, answer)

        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(experiment, "secret", return_value="mock-secret"),
              patch("soc_eval.providers.send", side_effect=fake_send) as sender,
              redirect_stdout(io.StringIO())):
            folder = Path(tmp) / "run"
            self.assertEqual(experiment.collect(self.suite, PROFILES, folder, 0.25), 0)
            self.assertEqual(sender.call_count, 135)
            self.assertFalse(replies)
            for name in PROFILES:
                record = read_json(folder / f"{name}.report.json")
                self.assertEqual(record["passed"], 15)
                self.assertEqual(record["input_tokens"], 22500)
                self.assertEqual(record["output_tokens"], 1350)
                self.assertEqual(record["unmetered_requests"], 0)
                self.assertEqual(read_json(folder / f"{name}.trace.json"), reference_trace)
            for file in folder.iterdir():
                self.assertNotIn("mock-secret", file.read_text())
            with self.assertRaises(FileExistsError):
                experiment.collect(self.suite, PROFILES, folder, 0.25)
        self.connection.assert_not_called()

    def test_malformed_output_is_not_excluded_from_denominator(self):
        trace, report = experiment.evaluate(self.suite, lambda _: "invalid")
        self.assertIsNone(trace)
        self.assertEqual(report["graded"], 0)
        self.assertEqual(report["planned"], len(report["protocol_failures"]))
        self.assertEqual(report["passed"], 0)

    def test_guard_blocks_request_before_connection(self):
        chat = MeteredChat("openai", "mock", [], 0.000001)
        with self.assertRaisesRegex(ProviderError, "spending guard"):
            chat([{"role": "system", "content": "x"}])
        self.connection.assert_not_called()

    def test_failure_reserves_cost_and_stops_provider(self):
        ledger = []
        chat = MeteredChat("claude", "mock", ledger, 0.25)
        with patch("soc_eval.providers.send", side_effect=ProviderError("HTTP 429")) as call:
            trace, report = experiment.evaluate(self.suite, chat)
        call.assert_called_once()
        self.assertIsNone(trace)
        self.assertEqual(report["stopped"]["reason"], "HTTP 429")
        self.assertGreater(sum(ledger), 0)

    def test_redirect_is_not_followed_or_echoed(self):
        response = self.connection.return_value.getresponse.return_value.__enter__.return_value
        response.status = 302
        with self.assertRaisesRegex(ProviderError, "^HTTP 302$"):
            send(PROFILES["gemini"], {"x-goog-api-key": "mock"}, b"{}")
        self.connection.assert_called_once_with("generativelanguage.googleapis.com", timeout=60)
        response.read.assert_not_called()

    def test_truncation_still_records_usage(self):
        result = envelope("claude", "truncated")
        result["stop_reason"] = "max_tokens"
        self.assertEqual(usage("claude", result), (500, 30))
        with self.assertRaises(ValueError):
            visible_text("claude", result)

    def test_incomplete_provider_response_fails_closed(self):
        chat = MeteredChat("gemini", "mock", [], 0.25)
        with patch("soc_eval.providers.send", return_value={}):
            with self.assertRaises(ProviderError):
                chat([{"role": "system", "content": "synthetic"}])
