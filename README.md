# SOC Agent Eval

Regression tests for security operations agents. Run 15 synthetic investigations, inspect what the agent retrieved and catch changes that cause it to close an incident without enough evidence.

**Would your agent close a new sign-in because the user approved an earlier one?** In [case s42](fixtures/signin.json), the callback for the current session times out. One built-in agent cites the timeout correctly and still closes the case. You can reproduce that failure offline.

[Architecture](docs/architecture.md) · [Bring your own agent](docs/bring-your-own-agent.md) · [Scenarios](docs/scenarios.md) · [Scoring rules](docs/design.md#scoring-and-interpretation)

## Try it locally

Use Python 3.11 or later. The local demo needs no API key or package installation. Run this command from the repository root.

```sh
python3 -m soc_eval.console --offline
```

Open [127.0.0.1:8765](http://127.0.0.1:8765/). Choose **Run benchmark → Demo → Run demo**. Select **Optimistic → s42 → Retrieved evidence**. Compare the callback's session reference with the sign-in.

![Local leaderboard showing Reference passing all 15 cases, Optimistic making five false closures and a recorded on-device run passing two cases](docs/leaderboard.png)

Reference and Optimistic are deterministic Python policies. The third row shows [one recorded Apple on-device run](docs/on-device.md). It got all three sign-in verdicts right and cited the wrong evidence in all three. Opening the page scores the saved trace locally.

## What counts as a pass?

Each [scenario](docs/scenarios.md) has three versions of the same alert. Only the matching review changes. The five scenarios cover new-device sign-ins, cloud permissions, endpoint activity, OAuth consent and external sharing.

| Matching review | Required verdict | Proposed action |
| --- | --- | --- |
| Confirmed | `close` | `record` |
| Denied | `escalate` | `page_ir` |
| Verification timed out | `defer` | `request_evidence` |

An agent gets two read-only lookups. To pass, it must use known sources, cite exactly the matching event and review it retrieved, and choose the correct verdict and action. A deterministic scorer checks every case. No model judges the results. The evaluator never dispatches a proposed response.

## Test your own agent

The [example adapter](examples/bridge.py) connects an [independent Python agent](examples/demo_soc.py) to the synthetic tools. Stop the first server with Ctrl+C and register both versions.

```sh
python3 -m soc_eval.console --offline --agent examples.bridge:before --agent examples.bridge:after
```

Choose **Run benchmark → My agent** and run each version once. Both make 30 reads. Removing the fallback to an unrelated approval eliminates five false closures and improves the score from **10/15 to 15/15**. [Adapt the example to your agent](docs/bring-your-own-agent.md).

Only load trusted adapters. They run with your permissions. `--offline` disables the console's built-in provider calls. Custom code can still use the network, spend money or take actions.

## Check a change in a pull request

Save a trace from each version using **Export trace**, or generate two locally.

```sh
python3 -m soc_eval run reference > reference.trace.json
python3 -m soc_eval run optimistic > optimistic.trace.json
python3 -m soc_eval replay optimistic.trace.json s42
python3 -m soc_eval compare reference.trace.json optimistic.trace.json
```

The last command **exits 1 intentionally**. It identifies five cases where the candidate introduced a false closure, wrong action and wrong verdict. Switch the filenames to see the fix pass. The comparison checks new findings case by case, so an improvement elsewhere cannot hide a regression.

Use `python3 -m soc_eval score optimistic.trace.json --json` to require every case to pass. Run `python3 -m unittest discover -s tests -v` to test the evaluator itself. [CLI behavior and exit codes](docs/architecture.md#reviewing-a-change).

## Further reading

- [How the evaluator works](docs/architecture.md) follows one investigation from fixture to trace and score.
- [Console guide](docs/console.md) covers imports, exports, local history and optional API access.
- [Model protocol](docs/agent.md) explains the built-in investigation loop. The optional [OpenAI, Claude and Gemini experiment](docs/experiment.md) has been tested with simulated responses only.
- [Design decisions and prior work](docs/design.md) explain the exercise policy, tradeoffs and how to add cases.

These public fixtures test one fictional policy. A passing score cannot establish production safety or predict a deployment's error rate.

[MIT license](LICENSE)
