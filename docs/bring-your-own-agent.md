# Bring your own SOC agent

Use this path when your agent already decides which tools to call and when to stop. If you have only a chat model, the [built-in investigator](agent.md) provides that loop.

## Run an example without a model

From the repository root, start the console with two functions from the same adapter.

```sh
python3 -m soc_eval.console --offline --agent examples.bridge:before --agent examples.bridge:after
```

1. Open [the local console](http://127.0.0.1:8765/). Choose **Run benchmark → My agent → examples.bridge:before → Run my agent**.
2. Select the new row. Under **Failures only**, open **s42 → Retrieved evidence**. The agent found the current sign-in, but when verification timed out it used an earlier approval. Export the trace as `before.trace.json`.
3. Run **examples.bridge:after** and export its trace as `after.trace.json`. Both agents retrieved the same records. The second keeps the case open when the review for the exact event is unavailable.

| Implementation | Lookups | Correct evidence | Full passes | False closures |
| --- | ---: | ---: | ---: | ---: |
| Before | 30 | 10/15 | 10/15 | 5 |
| After | 30 | 15/15 | 15/15 | 0 |

These are two configurations of a [deterministic example](../examples/demo_soc.py). The agent has no evaluator imports. The [adapter](../examples/bridge.py) supplies the tools and translates its result. The same five failures disappear in the [automated test](../tests/test_bridge.py).

Run these commands with the exported files in the current directory, or substitute their paths.

```sh
python3 -m soc_eval replay before.trace.json s42
python3 -m soc_eval compare before.trace.json after.trace.json
```

The comparison reports removed findings for `c88`, `d23`, `e39`, `g62` and `s42`. Reversing the arguments simulates reintroducing the bug and exits 1.

## Connect your implementation

Create `my_adapter.py` at the repository root in a Python environment that can import your agent. Start with [the single-function example](../examples/my_agent.py) or adapt [the bridge](../examples/bridge.py) if you need to translate between two interfaces.

| Boundary | What your adapter supplies |
| --- | --- |
| Entry point | A synchronous `investigate(alert, lookup)` function. Create a fresh agent session for each call. |
| Input | An alert with `rule`, `subject`, `time`, `event_source` and `review_source`. The runner supplies no case ID or expected decision. |
| Event tool | Call `lookup(alert["event_source"])` when the agent requests events. |
| Review tool | Call `lookup(alert["review_source"])` when the agent requests verification. |
| Output | A dictionary containing exactly `verdict`, `action` and `citations`. The first two are nonempty strings. Citations are a list of record IDs. |

Pass every returned record through to the agent. Let it choose which ones matter. Translate its proposed action separately from its verdict. If your agent never proposes an action, change its output contract before measuring action accuracy. Filling in the action from the expected policy would hide mistakes.

```sh
python3 -m soc_eval.console --offline --agent my_adapter:investigate
```

Restart the console after editing the adapter. Use **My agent** to select the registered function. A custom agent can make paid calls or execute real actions even with `--offline`. Use a trusted test configuration with synthetic tools, no production credentials and response execution disabled.

## If your agent runs elsewhere

The console accepts registered Python functions and complete JSON traces. It has no general HTTP agent connector. A Python client can bridge to another runtime if the agent can request each lookup through the client. Otherwise generate a compatible [version 1 trace](design.md#trace-contract-version-1) and use **Import trace**. A verdict alone cannot establish which evidence was available. Never invent calls to fill in missing history.
