# Test your own agent

Keep your agent's decision logic. Replace its live data sources with the two lookups below and disable any actions that could affect real systems.

## Try the example

Run this command from the repository root.

```sh
python3 -m soc_eval.console --offline --agent examples.bridge:before --agent examples.bridge:after
```

Open [the console](http://127.0.0.1:8765/) and choose **Run benchmark → My agent**. Run each version once. Select case **s42** in both results.

| Version | Evidence used when verification timed out | Passed | False closures |
| --- | --- | ---: | ---: |
| `before` | An approval for another event | 10/15 | 5 |
| `after` | The timeout for the current event | 15/15 | 0 |

Both versions read the same records. The [example agent](../examples/demo_soc.py) decides which ones to cite. The [adapter](../examples/bridge.py) connects its tools to the test data and translates its answers.

## Connect your code

Create `my_adapter.py` in the repository root. Use a Python environment that can import your agent. The evaluator calls `investigate(alert, lookup)` once per case.

1. Start a fresh session. Pass the agent the alert's `rule`, `subject` and `time`.
2. When the agent asks for events, call `lookup(alert["event_source"])`. For reviews, call `lookup(alert["review_source"])`. Return all records from each call. The agent has two calls per case.
3. Return exactly three fields. Preserve the agent's decision, proposed action and cited record IDs. Never fill in a missing answer from the [scoring rules](design.md).

A valid response for case `s42` looks like this.

```json
{"verdict": "defer", "action": "request_evidence", "citations": ["id-41", "cb-12"]}
```

Register the function at startup. Restart the console after editing the file.

```sh
python3 -m soc_eval.console --offline --agent my_adapter:investigate
```

**Only run trusted code.** The offline flag disables built-in provider requests. Your agent can still access files, call external services and incur charges.

If your agent runs in another language, use a Python client to handle its lookups or [import a saved run](console.md#save-a-run) in the [trace format](design.md#trace-format-version-1).
