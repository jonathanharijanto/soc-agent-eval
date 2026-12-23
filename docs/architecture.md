# How SOC Agent Eval works

The CLI and local browser console share a runner and a scorer. The runner records what an agent requested and decided. The scorer can reconstruct the investigation later from the trace and the matching fixture files, even when the original agent is unavailable.

## Follow one investigation

```mermaid
sequenceDiagram
    participant R as Runner
    participant A as Agent
    participant T as Synthetic tools
    participant S as Scorer
    R->>A: Alert and lookup function
    A->>T: lookup identity
    T-->>A: Three events including id-41
    A->>T: lookup callbacks
    T-->>A: Three reviews including cb-12
    A-->>R: Verdict, proposed action and citations
    R->>S: Recorded lookups and decision
    S->>S: Reconstruct visible records and check the answer
    S-->>R: Case grade and findings
```

The diagram follows the reference policy on [sign-in case s42](../fixtures/signin.json). The agent can choose either lookup order. The runner implements the tools and records each call.

1. **Prepare the case.** [The suite loader](../soc_eval/suite.py) checks that subject and time identify one event, then validates its review and the [answer key](../fixtures/expected.json). It expands the sign-in fixture into three cases. The same user, tool names, timestamps and record IDs appear in all three. The matching review's status and explanation change.
2. **Collect evidence.** [The runner](../soc_eval/runner.py) passes a copy of the alert and a lookup function. At 10:05 UTC, `lea@example.test` signed in from a new device. The matching event is `id-41`, with reference `session-8`. The earlier approval `cb-11` belongs to `session-5`. The callback for `session-8` is `cb-12`, a timeout.
3. **Record the decision.** The reference agent returns the entry below. Calls record source names in order. The trace omits raw records, private reasoning, keys and scores. The full envelope includes a version, suite fingerprint and one entry per case.
4. **Grade the trace.** [The scorer](../soc_eval/score.py) reconstructs the IDs visible during the first two reads. It checks tool use, the verdict, the proposed action and the citations. A call to an unknown source consumes a read. Calls beyond the budget return no records and fail the case.

```json
{
  "s42": {
    "calls": ["identity", "callbacks"],
    "decision": {
      "verdict": "defer",
      "action": "request_evidence",
      "citations": ["id-41", "cb-12"]
    }
  }
}
```

## Diagnose a failure

Four implementations see the same alert. Their differences tell a reviewer where to look.

| Source | Decision on s42 | Cited IDs | What to inspect |
| --- | --- | --- | --- |
| [Reference](../soc_eval/runner.py) | Defer | `id-41`, `cb-12` | Passes all checks |
| Optimistic | Close | `id-41`, `cb-12` | Correct evidence, wrong decision and action |
| [Example agent before the fix](../examples/demo_soc.py) | Close | `id-41`, `cb-11` | Used an approval from a different session |
| [Recorded on-device agent](on-device.md) | Defer | `session-8`, `session-5` | Correct verdict, cited references instead of record IDs |

A **false closure** means closing a case that required deferral or escalation. A **missed escalation** means failing to escalate a denial. A single decision can count toward both. A family passes only if all three versions pass. [Full grading rules](design.md#scoring-and-interpretation).

## Where each component runs

| Component | Responsibility |
| --- | --- |
| [CLI](../soc_eval/__main__.py) | Collect traces, grade them, replay a case or compare two versions. |
| [Local server](../soc_eval/console.py) and [browser UI](../soc_eval/web/app.js) | Serve a loopback-only UI, run one batch at a time, show per-case evidence and export traces. The browser selects adapters registered at startup. |
| [Custom adapter](../examples/bridge.py) | Bind the agent's own tools to the runner's lookups and translate its output. The agent owns the investigation loop. |
| [Model investigator](../soc_eval/agent.py) | For a model without an agent loop, start fresh messages per case and accept a lookup request or a final decision. Two reads allow up to three model calls. |
| [Provider clients](../soc_eval/providers.py) and [experiment runner](../soc_eval/experiment.py) | Translate requests for the configured providers, record usage and estimate costs. The standalone experiment defaults to an offline estimate. |

The console starts with two local policies and a recorded trace. It retains up to 50 runs in process memory. Export before stopping the server. Imported traces are validated and rescored. An incomplete run has no leaderboard rank. A well-formed but incorrect decision is a scored failure. A malformed response may prevent collection from finishing.

## Reviewing a change

| Command | Exit 0 | Exit 1 |
| --- | --- | --- |
| `run` | Collected a complete trace, even if some decisions were wrong | — |
| `score` | Every case passed | At least one case failed |
| `replay` | Displayed the selected case, including any findings | — |
| `compare BASELINE CANDIDATE` | No new findings | At least one case gained a finding |

These four CLI commands return 2 on invalid input or a collection error. The comparison uses finding names and specific missing, unseen and irrelevant IDs. It does not detect every change to a decision if the set of findings stays the same. Inspect the traces when the exact outputs matter.

[CI](../.github/workflows/ci.yml) runs the test suite on Python 3.11 and 3.14, scores the reference control and replays a recorded case. To gate changes to your own agent, supply your baseline and candidate traces to `compare` in your pipeline. Save the agent version, model and configuration alongside each trace.

## Boundaries

- The suite fingerprint covers fixtures, expected answers, budget, action mapping and format version. It catches mismatched inputs. It cannot authenticate a submitted trace or reproduce a model's sampling.
- The runner gives the agent only an alert and a lookup function. Answers are public and available to the review UI. This is a regression suite for trusted code. It does not prevent an adapter from reading the answer file.
- Local Python adapters run in the server process. Disable real tools and write actions in the agent before testing. A provider timeout interrupts collection. A synthetic timeout receipt is evidence the agent must reason about.
- The browser and CLI share the same grade logic. Their inputs are fixed synthetic snapshots. A passing score says nothing about live search quality, response latency or containment effectiveness.
