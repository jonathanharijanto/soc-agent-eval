"""Loopback-only benchmark console. Start with python3 -m soc_eval.console."""

import argparse
import importlib
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import monotonic

from .agent import Investigator
from .experiment import estimate
from .providers import MeteredChat, PROFILES, ProviderError
from .runner import investigate, optimistic, reference, run
from .score import grade_case, metrics, score
from .suite import ACTIONS, ROOT, VERSION, load_suite, loads_json, read_json

WEB = Path(__file__).with_name("web")
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}
CONTROLS = {"Reference": reference, "Optimistic": optimistic}
MAX_BODY = 512 * 1024
GUARD = 0.25


def load_agent(spec):
    """Only the terminal operator may register code. Never import a browser-supplied path."""
    module, _, attr = spec.partition(":")
    if not attr.isidentifier() or not all(p.isidentifier() for p in module.split(".")):
        raise ValueError("Expected module:function")
    fn = getattr(importlib.import_module(module), attr)
    if not callable(fn):
        raise ValueError("Agent must be callable")
    return fn


def completed(suite, label, kind, trace, seconds=None, calls=None):
    if len(json.dumps(trace, allow_nan=False)) > MAX_BODY:
        raise ValueError("Trace is too large")
    report = score(trace, suite)
    report["by_family"] = {
        name: metrics([r for r in report["cases"].values() if r["family"] == name])
        for name in report["families"]
    }
    return {
        "name": label, "kind": kind, "trace": trace, "score": report,
        "seconds": seconds, "usd": None if calls is None else sum(c["list_usd"] for c in calls),
        "requests": len(calls) if calls is not None else None,
        "tokens": (sum(c["input_tokens"] + c["output_tokens"] for c in calls)
                   if calls is not None else None),
    }


class Console:
    def __init__(self, agents=None, offline=False):
        self.suite = load_suite()
        self.agents = dict(agents or {})
        self.offline = offline
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.job = None
        self.rows = []
        self.seq = 0
        self.plan = estimate(self.suite, PROFILES)
        for name, agent in CONTROLS.items():
            self.add(completed(self.suite, name, "Control", run(agent, self.suite)))
        trace = read_json(ROOT.parent / "examples/on-device.json")
        self.add(completed(self.suite, "Apple on-device", "Recorded", trace))

    def add(self, row):
        with self.lock:
            self.seq += 1
            self.rows.append(dict(row, id=self.seq))
            del self.rows[:-50]

    def state(self):
        with self.lock:
            return {
                "runs": self.rows.copy(), "job": self.job,
                "models": self.plan["providers"], "agents": list(self.agents),
                "offline": self.offline, "guard": GUARD,
                "policy": ACTIONS, "answers": self.suite.expected,
                "sources": {k: case.sources for k, case in self.suite.cases.items()},
                "alerts": {k: case.alert for k, case in self.suite.cases.items()},
            }

    def submit(self, body):
        if not isinstance(body, dict):
            raise ValueError
        kind = body.get("kind")
        if kind == "import":
            trace = loads_json(body["text"])
            label = body["name"]
            if not isinstance(label, str) or not 0 < len(label.strip()) <= 80:
                raise ValueError
            self.add(completed(self.suite, label.strip(), "Imported", trace))
            return
        if kind == "cancel":
            self.stop.set()
            return
        ledger = []
        tasks = []
        if kind == "providers" and not self.offline and body.get("confirmed") is True:
            keys = body["keys"]
            if not isinstance(keys, dict) or not keys or not keys.keys() <= PROFILES.keys():
                raise ValueError
            for provider, key in keys.items():
                if not isinstance(key, str) or len(key) > 1024:
                    raise ValueError
                chat = MeteredChat(provider, key, ledger, GUARD)
                tasks.append((chat.profile.model, "API", Investigator(chat), chat.calls))
        elif kind == "demo":
            tasks = [(n, "Control", a, None) for n, a in CONTROLS.items()]
        elif kind == "custom":
            name = body["agent"]
            tasks.append((name, "Custom", self.agents[name], None))
        else:
            raise ValueError
        with self.lock:
            if self.job and self.job["running"]:
                raise RuntimeError("busy")
            self.stop.clear()
            self.job = {"running": True, "done": 0, "total": len(tasks) * len(self.suite.cases),
                        "current": tasks[0][0], "errors": [], "added": 0}
        threading.Thread(target=self._execute, args=(tasks,), daemon=True).start()

    def _update(self, **fields):
        with self.lock:
            self.job = {**self.job, **fields}

    def _execute(self, tasks):
        errors, done, added = [], 0, 0
        try:
            for label, kind, agent, calls in tasks:
                start = monotonic()
                cases = {}
                self._update(current=label)
                try:
                    for key, case in self.suite.cases.items():
                        if self.stop.is_set():
                            return
                        self._update(current=f"{label} / {key}")
                        entry = investigate(agent, case)
                        grade_case(case, self.suite.expected[key], entry)
                        cases[key] = entry
                        done += 1
                        self._update(done=done)
                    if self.stop.is_set():
                        return
                    trace = {"version": VERSION, "suite": self.suite.digest, "cases": cases}
                    row = completed(self.suite, label, kind, trace, monotonic() - start, calls)
                    self.add(row)
                    added += 1
                except ProviderError as exc:
                    # Return only known status codes and generic messages to the browser.
                    reason = str(exc)
                    if not (reason.startswith("HTTP ") and reason[5:].isdigit()
                            or reason == "local spending guard reached"):
                        reason = "Provider unavailable or invalid usage report"
                    errors.append(f"{label} / {key} — {reason}")
                except Exception:
                    errors.append(f"{label} / {key} — Agent failed or returned an invalid decision")
        finally:
            self._update(running=False, cancelled=self.stop.is_set(), added=added, errors=errors)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # No request history. Never log credentials, provider bodies, or trace data.
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def reply(self, code, data, mime="application/json"):
        if not isinstance(data, bytes):
            data = json.dumps(data, allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; "
                         "style-src 'self'; connect-src 'self'; frame-ancestors 'none'; "
                         "form-action 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        return self.headers.get("Host") == self.server.hostport

    def do_GET(self):
        if not self.allowed():
            return self.reply(403, {})
        if self.path == "/state":
            return self.reply(200, self.server.console.state())
        if self.path == "/status":
            return self.reply(200, self.server.console.job)
        if self.path not in ASSETS:
            return self.reply(404, {})
        name, mime = ASSETS[self.path]
        data = (WEB / name).read_bytes().replace(b"__NONCE__", self.server.nonce.encode())
        self.reply(200, data, mime)

    def do_POST(self):
        if (not self.allowed() or self.path != "/run"
                or self.headers.get("Origin") != "http://" + self.server.hostport
                or self.headers.get("X-Console") != self.server.nonce
                or self.headers.get("Content-Type") != "application/json"
                or "Transfer-Encoding" in self.headers):
            return self.reply(403, {"error": "Reload the local console and try again."})
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= MAX_BODY:
                raise ValueError
            self.server.console.submit(loads_json(self.rfile.read(size)))
        except (ValueError, KeyError, TypeError, RecursionError, AttributeError, OverflowError):
            return self.reply(400, {"error": "Invalid selection, key or trace. Check the suite version."})
        except RuntimeError:
            return self.reply(409, {"error": "Another benchmark is running."})
        self.reply(202, {"accepted": True})


def server(port=8765, agents=None, offline=False):
    console = Console(agents, offline)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.console = console
    httpd.hostport = f"127.0.0.1:{httpd.server_port}"
    httpd.nonce = secrets.token_urlsafe(32)
    return httpd


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--agent", action="append", default=[], metavar="MODULE:FUNCTION",
                   help="Register a trusted Python callable. May be repeated.")
    p.add_argument("--offline", action="store_true", help="Disable built-in provider requests")
    args = p.parse_args()
    try:
        specs = args.agent or ["examples.my_agent:investigate"]
        agents = {spec: load_agent(spec) for spec in specs}
        with server(args.port, agents, args.offline) as httpd:
            print(f"SOC Agent Eval   http://{httpd.hostport}   (Ctrl+C to stop)", flush=True)
            httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError, OverflowError, AttributeError, ImportError, ValueError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
