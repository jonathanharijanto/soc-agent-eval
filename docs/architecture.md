# How SOC Agent Eval works

The browser and command line use the same Python code to run investigations and score them. A saved run, called a trace, records which sources the agent read and what it decided. You can score it again without calling the agent.

## One investigation

In [case s42](../fixtures/signin.json), a user signs in from a new device at 10:05 UTC. The agent gets the alert and a function for reading records.

```mermaid
sequenceDiagram
    participant R as Runner
    participant A as Agent
    participant S as Scorer
    R->>A: Sign-in alert
    A->>R: Read identity events
    R-->>A: Three events including id-41
    A->>R: Read callbacks
    R-->>A: Three reviews including cb-12
    A-->>R: Defer and request evidence, citing id-41 and cb-12
    R->>S: Recorded calls and decision
    S-->>R: Pass
```

1. [Load the cases](../soc_eval/suite.py). The loader checks the data and answers, then creates three versions of each alert. Only the matching review changes.
2. [Run the agent](../soc_eval/runner.py). The agent matches the user and time to event `id-41`. Its reference, `session-8`, links it to callback `cb-12`. The earlier approval belongs to `session-5`.
3. [Score the decision](../soc_eval/score.py). The scorer checks the records and decision against the [answer key](../fixtures/expected.json). The callback timed out, so the agent should keep the case open.

The [console](../soc_eval/console.py) shows the records behind each decision. Use the [command line](../soc_eval/__main__.py) to compare two runs, case by case.

## Reviewing a change

Run the reference agent first, then try a version that closes cases on timeout.

```sh
python3 -m soc_eval run reference > reference.trace.json
python3 -m soc_eval run optimistic > optimistic.trace.json
python3 -m soc_eval replay optimistic.trace.json s42
python3 -m soc_eval compare reference.trace.json optimistic.trace.json
```

The comparison exits with code 1 because the second agent introduces five false closures. Reverse the filenames to see the fix pass.

| Command | When it succeeds |
| --- | --- |
| `run` | The agent returned a complete set of decisions. |
| `replay` | The evaluator displayed the case and its grade. |
| `score` | Every case passed. |
| `compare` | No case has a new error, including a missing or incorrect citation. |

These commands return 0 on success, 1 for a failed score or comparison, and 2 for invalid input or a failed run. Two decisions can differ and still have the same errors. Use `replay` to inspect the details.

[GitHub Actions](../.github/workflows/ci.yml) runs the tests on Python 3.11 and 3.14, scores the reference agent and replays a saved case. To run the tests locally, use `python3 -m unittest discover -s tests`.
