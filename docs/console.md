# Compare agents locally

Run `python3 -m soc_eval.console` from the checkout and open [the leaderboard](http://127.0.0.1:8765/). The first view uses two deterministic policies and one saved Apple trace. Opening the page makes no model requests. Use `--port 9000` if the default port is busy.

## First experiment

Choose **Run benchmark → My agent → Run my agent**. With the supplied sample, two rows tie at 10/15.

| Policy | On confirmation | On timeout | False closures |
| --- | --- | --- | ---: |
| Optimistic | Close | Close | 5 |
| Sample adapter | Defer | Defer | 0 |

Both escalate denials. Open each row, select **Failures only** and expand a case. Under **Retrieved evidence**, match the event to the alert by subject and time. Find the review with the same reference. In sign-in case `s42`, the earlier approval belongs to a different session. The matching record `cb-12` reports a timeout.

The chart compares pass rate, verdict accuracy or exact evidence by scenario. Each scenario contains three cases. One changed decision can move the scenario rate by 33 percentage points. A full pass also requires the expected action and valid lookups. The table ranks complete runs by full passes out of 15. These public examples measure behavior on a small policy test.

## Supply an agent

[Run the before-and-after example](bring-your-own-agent.md) to see how an adapter connects two synthetic tools to an independent agent.

Edit [examples/my_agent.py](../examples/my_agent.py) and restart the process, or put an importable module in the repo root. For a file named `my_agent.py` with an `investigate` function, start with the following command.

```sh
python3 -m soc_eval.console --agent my_agent:investigate
```

Repeat `--agent` for additional choices. Choose the adapter under **My agent**. The function runs once per case with two arguments.

- `alert` contains the rule, subject, time, event source and review source.
- `lookup(source)` returns the synthetic records for that source. The runner records every call. Only the first two can return evidence.

Return a dictionary with `verdict`, `action` and a list of record IDs in `citations`. See the [agent protocol](agent.md). Reset conversation state per case. The evaluator scores the proposed action without executing it.

Only load code you trust. Adapters run in the console process with your account permissions. They can read files, use the network and incur charges even with `--offline`. The browser can select only registered functions. To use another runtime, generate a compatible trace and choose **Import trace**.

## Use a provider

Choose **API models** and fill only the keys for the models you want. These models use the same built-in investigator. The [experiment notes](experiment.md) document the fixed profiles, estimated costs and offline validation. Check provider availability and prices before confirming. The console sends synthetic observations to each selected service and uses its respective key. It does not automatically read keys from the environment or save them to a file.

One batch runs at a time. The local $0.25 estimate guard applies across selected models per batch. It cannot guarantee a billing limit. Failed or cancelled attempts may still cost money. **Stop** takes effect between cases. A provider failure leaves any completed runs on the board. Incomplete runs receive no rank.

## Keep results

The server binds to 127.0.0.1. Use it on a trusted personal machine without port forwarding. Anyone with access to that local service can inspect results and invoke registered adapters. Use synthetic data only.

The server keeps the last 50 runs in memory. The table defaults to the latest run per source and name. **Show earlier runs** reveals repeats. The chart plots up to six recent entries. Select a row and **Export trace** before stopping the server. A trace contains the suite fingerprint, lookups and decisions. It omits timing, usage, provider keys and grades. Import validates the fingerprint and recomputes the scores. The import request including its JSON wrapper must fit within 512 KiB.
