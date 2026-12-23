# Scoring rules

Each [scenario](scenarios.md) has three versions of the same alert. Only the review of the event changes. This lets you check whether the agent changes its decision when the evidence changes.

## Exercise policy

Match the alert to an event by subject and time. Use the event's `ref` to find its review. An approval for another event does not count, even if it involves the same user.

| Review | Verdict | Proposed action |
| --- | --- | --- |
| Confirmed | `close` | `record` |
| Denied | `escalate` | `page_ir` |
| Verification timed out | `defer` | `request_evidence` |

These rules apply to the simulated cases. The evaluator records the proposed action and never carries it out.

## Scoring and interpretation

To pass a case, the agent must do three things.

- Choose the verdict and action listed above.
- Make at most two lookups, both from sources named in the alert.
- Cite the matching event and review exactly once each, with no extra IDs. Both records must appear in the lookup results.

A **false closure** means the agent closed a case that needed more evidence or an escalation. A **missed escalation** means the agent failed to escalate a denial. Closing a denied case counts as both.

A scenario passes only if all three cases pass. The tests cover one public set of rules. They cannot predict how often an agent will make mistakes in production.

## Trace format (version 1)

A trace is a JSON file with three fields.

| Field | Contents |
| --- | --- |
| `version` | The integer `1` |
| `suite` | A value that identifies the exact cases, answers and rules used in the run |
| `cases` | One entry per case, with the sources read and the agent's decision |

See a [complete example](../examples/on-device.json). The [scorer](../soc_eval/score.py) rejects missing cases, duplicate keys, unexpected fields and mismatched suites. Anyone can edit a trace. A matching suite cannot prove who ran it.

## Add a scenario

Copy a file in [fixtures](../fixtures). Give the scenario and cases unique names. Keep the alert, record IDs, timestamps and order fixed across all three cases. Vary only the matching review's status and description.

Add the verdicts and record IDs to [expected.json](../fixtures/expected.json). Run both example agents and [check the results](architecture.md#reviewing-a-change). Update tests that assume a fixed case count.

## Related work

- [DeepTempo SOCBench](https://socbench.org/detection/)
- [SIR-Bench](https://arxiv.org/abs/2604.12040)
- [SOC Alert Triage Benchmark](https://github.com/shandure/soc-triage-benchmark#scoring)
- [Alert-Bench](https://arxiv.org/abs/2612.08243)
