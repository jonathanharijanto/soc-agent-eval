import http.client
import json
import threading
import time
import unittest
from unittest.mock import patch

from soc_eval.console import Console, load_agent, server
from soc_eval.providers import PROFILES, ProviderError


SAMPLE = "examples.my_agent:investigate"


def finish(console):
    for _ in range(500):
        job = console.state()["job"]
        if not job["running"]:
            return job
        time.sleep(.01)
    raise AssertionError("worker did not finish")


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        self.https = self.enterContext(patch("soc_eval.providers.http.client.HTTPSConnection"))
        self.addCleanup(self.https.assert_not_called)
        self.console = Console({SAMPLE: load_agent(SAMPLE)})

    def test_baselines_and_scenario_counts(self):
        state = self.console.state()
        self.assertEqual([r["score"]["passed"] for r in state["runs"]], [15, 10, 2])
        self.assertEqual(state["runs"][1]["score"]["false_closures"], 5)
        for run in state["runs"]:
            by_family = run["score"]["by_family"]
            self.assertEqual(len(by_family), 5)
            for metric in ("passed", "total", "correct_verdicts", "evidence_passes"):
                self.assertEqual(sum(v[metric] for v in by_family.values()), run["score"][metric])
        self.console.submit({"kind": "demo"})
        self.assertEqual(finish(self.console)["added"], 2)

    def test_agent_selection_and_custom_run(self):
        with self.assertRaises(KeyError):
            self.console.submit({"kind": "custom", "agent": "os:system"})
        self.console.submit({"kind": "custom", "agent": SAMPLE})
        self.assertEqual(finish(self.console)["added"], 1)
        result = self.console.state()["runs"][-1]["score"]
        self.assertEqual(result["passed"], 10)
        self.assertEqual(result["false_closures"], 0)
        self.assertEqual(result["total_calls"], 30)

    def test_import_regrades_and_rejects_changed_suite(self):
        trace = json.loads(json.dumps(self.console.state()["runs"][0]["trace"]))
        trace["cases"]["s42"]["decision"]["citations"] = []
        self.console.submit({"kind": "import", "name": "local", "text": json.dumps(trace)})
        self.assertEqual(self.console.state()["runs"][-1]["score"]["passed"], 14)
        trace["suite"] = "stale"
        with self.assertRaises(ValueError):
            self.console.submit({"kind": "import", "name": "old", "text": json.dumps(trace)})

    def test_confirm_and_offline_guard(self):
        task = {"kind": "providers", "keys": {"openai": "fake"}}
        with self.assertRaises(ValueError):
            self.console.submit(task)
        task["confirmed"] = True
        with self.assertRaises(ValueError):
            Console(offline=True).submit(task)
        for keys in [{}, {"other": "fake"}, {"openai": ""}]:
            with self.assertRaises(ValueError):
                self.console.submit(dict(task, keys=keys))

    def test_three_mock_providers_and_no_key_in_results(self):
        reply = json.dumps({"verdict": "defer", "action": "request_evidence", "citations": []})
        envelopes = {
            "openai": {"choices": [{"finish_reason": "stop", "message": {"content": reply}}],
                       "usage": {"prompt_tokens": 500, "completion_tokens": 30}},
            "claude": {"stop_reason": "end_turn", "content": [{"type": "text", "text": reply}],
                       "usage": {"input_tokens": 500, "output_tokens": 30}},
            "gemini": {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": reply}]}}],
                       "usageMetadata": {"promptTokenCount": 500, "totalTokenCount": 530}},
        }
        task = {"kind": "providers", "keys": {p: "fake-" + p for p in PROFILES}, "confirmed": True}
        responses = [envelopes[p] for p in PROFILES for _ in range(15)]
        with patch("soc_eval.providers.send", side_effect=responses) as send:
            self.console.submit(task)
            self.assertEqual(finish(self.console)["added"], 3)
            self.assertEqual(send.call_count, 45)
        state = self.console.state()
        self.assertNotIn("fake-", json.dumps(state))
        for row in state["runs"][-3:]:
            self.assertEqual(row["requests"], 15)
            self.assertEqual(row["tokens"], 15 * 530)
            self.assertGreater(row["usd"], 0)
            self.assertEqual(row["score"]["passed"], 0)

    def test_incomplete_run_hidden_and_failure_sanitized(self):
        with patch("soc_eval.providers.send", side_effect=ProviderError("test-secret")):
            self.console.submit({"kind": "providers", "keys": {"gemini": "test-secret"}, "confirmed": True})
            job = finish(self.console)
        self.assertEqual(job["added"], 0)
        self.assertTrue(job["errors"])
        self.assertNotIn("test-secret", json.dumps(self.console.state()))

    def test_busy_then_cancel(self):
        started, release = threading.Event(), threading.Event()

        def pause(alert, lookup):
            started.set()
            release.wait(3)
            return load_agent(SAMPLE)(alert, lookup)

        console = Console({"pause": pause})
        console.submit({"kind": "custom", "agent": "pause"})
        try:
            self.assertTrue(started.wait(2))
            with self.assertRaises(RuntimeError):
                console.submit({"kind": "demo"})
            console.submit({"kind": "cancel"})
        finally:
            release.set()
        job = finish(console)
        self.assertTrue(job["cancelled"])
        self.assertEqual(job["added"], 0)

    def test_loopback_http(self):
        with server(0, offline=True) as httpd:
            thread = threading.Thread(target=httpd.serve_forever, args=(.02,), daemon=True)
            thread.start()

            def fetch(path, headers=None, body=None):
                conn = http.client.HTTPConnection(httpd.hostport, timeout=3)
                try:
                    conn.request("GET" if body is None else "POST", path, body, headers or {})
                    with conn.getresponse() as response:
                        return response.status, response.read()
                finally:
                    conn.close()

            try:
                headers = {"Content-Type": "application/json", "Origin": "http://" + httpd.hostport,
                           "X-Console": httpd.nonce}
                self.assertIn(httpd.nonce.encode(), fetch("/")[1])
                for path in ("/state", "/app.js", "/style.css"):
                    self.assertEqual(fetch(path)[0], 200)
                self.assertEqual(fetch("/state", {"Host": "other.invalid"})[0], 403)
                self.assertEqual(fetch("/secret")[0], 404)
                for field in headers:
                    self.assertEqual(fetch("/run", {**headers, field: "invalid"}, "{}")[0], 403)
                self.assertEqual(fetch("/run", headers, "{}")[0], 400)
                self.assertEqual(fetch("/run", headers, '{"kind":"demo"}')[0], 202)
                self.assertEqual(finish(httpd.console)["added"], 2)
                self.assertFalse(json.loads(fetch("/status")[1])["running"])
            finally:
                httpd.shutdown()
                thread.join(3)
