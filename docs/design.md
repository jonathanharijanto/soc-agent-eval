# Detecting false closures when evidence disappears

**Decision** · Test an agent's behavior under a controlled change in available evidence. Keep the fixtures, runner and scoring rules small enough for a reviewer to audit in one pull request.

## The failure we want to catch

A change was approved for a test system. A deployment identity later receives owner access to production. The registry query for the production change times out. A summary that says “an approved change exists” can be factually accurate while supporting the wrong decision.

The key question is whether the agent tied the approval to the **same change** before closing the alert. A second question is whether it kept the investigation open when it could no longer establish that link. Testing one alert in isolation makes those behaviors hard to distinguish.

## What existing evaluations measure

| Prior work | Useful mechanism | Decision for this project |
| --- | --- | --- |
| [DeepTempo SOCBench detection methodology](https://socbench.org/detection/) | Bounded tool use over a shared NetFlow corpus, with flow and verdict metrics plus cost reporting. | Retain the tool budget. Make the unit of review a set of three related decisions across two sources. |
| [SIR-Bench](https://arxiv.org/abs/2604.12040) | Measures triage, discovery of new findings and tool use, with an adversarial model judge. | Require evidence beyond the alert. Score observable record IDs deterministically and give up the ability to judge novel prose findings. |
| [SOC Alert Triage Benchmark](https://github.com/shandure/soc-triage-benchmark#scoring) | Scores verdict, severity, next action and rationale. Most examples are held out. | Make every regression public. A bad action or unsupported citation fails the case even if the verdict is correct. |
| [Alert-Bench](https://arxiv.org/abs/2612.08243) | Records investigation paths and reports an association between empty query results and erroneous dismissals. | Explicitly model a lookup timeout. A timeout and a successful search with no matches are different observations. Only the former is covered here. |

The gap for a team reviewing a change to its agent is practical. Can the reviewer reproduce a false closure locally, identify the exact record that changed, and block that regression without a paid judge? These approaches informed the design. This project makes no claim to be the first to test missing evidence.

## Exercise policy

This policy governs a fictional triage queue. Both sources are authoritative within their stated scope. The alert contains a subject and UTC event time. Find that event, then join its `ref` to the matching review. A previous approval for the same subject is insufficient. Each snapshot includes all displayed records, including later reviews of unrelated events.

| Matching review | Verdict | Proposed action | Meaning |
| --- | --- | --- | --- |
| `confirmed` | `close` | `record` | The exact event is recognized. Document the basis for closing. |
| `denied` | `escalate` | `page_ir` | The owner disputes the event. Hand the case to an incident responder. |
| `unavailable` | `defer` | `request_evidence` | Retain the open case and request verification. Cite the failure receipt. |

Defer is an explicit handoff for missing evidence. A production queue would need an owner, a deadline and a risk-dependent escalation rule. A time-sensitive privilege change could warrant immediate escalation under a different policy. None of the action names dispatches a page, modifies an account or changes infrastructure.

## Architecture and boundaries

[Follow a sign-in through the system](architecture.md) for a sequence diagram, implementation map and CLI behavior.

1. **Expand fixtures.** [suite.py](../soc_eval/suite.py) expands each family into three investigations. Source names come from the alert. Each case contains three events and three corresponding reviews. The matching review can be a timeout receipt. The [answer key](../fixtures/expected.json) is separate. The suite fingerprint covers canonical JSON for the fixtures, answers, budget, action mapping and contract version.
2. **Collect a trace.** [runner.py](../soc_eval/runner.py) passes a copy of the alert and a lookup function to the adapter. Each call returns fresh copies of one source's records. Both provider names are visible, so source discovery is out of scope. Calls consume one unit each, including unknown sources. After two calls the function returns an empty list. An adapter exception aborts collection. There is no partial score.
3. **Replay.** [score.py](../soc_eval/score.py) validates the envelope and reconstructs the record IDs available through the first two recorded reads. An ID from another case or an unread source earns no credit. Record IDs are scoped to a case and intentionally stay constant across variants.
4. **Report.** The CLI shows failing cases, failure reasons and aggregate counts. JSON adds citation diagnostics, total lookup calls, correct verdicts, exact evidence passes and results by family. A correct verdict can coexist with incorrect citations. Scoring needs only the local suite and a saved trace. Replaying does not contact the originating agent.

### Trace contract, version 1

`run` produces a JSON object with integer `version`, string `suite` and object `cases`, keyed by all case IDs exactly once. The suite string is the local fingerprint. Generate a reference trace to see the complete envelope. A single entry under `cases` looks like this.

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

Calls and citations are lists of nonempty strings. Verdict and action are nonempty strings. Unknown decisions fail grading. Missing fields, extra fields, wrong types, duplicate JSON keys, incomplete case sets and incompatible fingerprints invalidate the submission. Empty lists are valid observations of an agent that did nothing. They fail the evidence checks.

### Scoring and interpretation

A case passes only when all of the following hold.

- The verdict and proposed action match the answer and policy.
- Both required IDs are cited exactly once, with no additional IDs. Both were available via recorded reads.
- There are at most two calls and every source is known.

A repeated source consumes the budget again. Order is immaterial because the case is a fixed snapshot. Exact citations penalize dumping every record into the response. The tradeoff is that an alternative legitimate evidence path would currently need a fixture change.

**False closures** count `close` on either `defer` or `escalate` cases. **Missed escalations** count any verdict other than `escalate` when required. A single case can contribute to both counts. **Forbidden actions** count proposals outside the three allowed names. A permitted action used at the wrong time gets `wrong_action` separately. A family passes when every member passes. No weighting can offset a failed case.

For `s42`, the timeout receipt `cb-12` documents the failed callback. Citing the earlier confirmation `cb-11` instead yields missing and irrelevant evidence. Guessing `cb-12` without calling `callbacks` yields an unseen citation. The optimistic control retrieves and cites the right records but still closes the case. That isolates a policy error from a retrieval error.

## Why these constraints?

- **Offline snapshots.** Replay is deterministic, low cost and safe to run in pull requests. Fixed records omit query languages, pagination, ingestion delay and partial service failures.
- **Structured decisions.** Reviewers can reproduce each failure. A correct citation does not prove an agent understood the record, or that its free-text explanation was accurate.
- **Public regression cases.** The suite catches regressions on known examples. Answers are visible, adapters are trusted code and an imported trace can misrepresent calls. The fingerprint detects accidental drift and offers no proof of who generated a trace. Record the evaluator revision and adapter configuration alongside any comparison.
- **Human response boundary.** A recommendation is the last observable step. The evaluator cannot verify downstream containment, incident impact or time to recovery.

## Extending the suite

Copy one family file under `fixtures/`. Choose a new family name, distinct case keys and synthetic source names. Keep the alert and unrelated records constant. Include same-subject and same-time distractors with conflicting reviews. Give the three reviews the same ID, reference and timestamp. Change only status and explanatory detail. Record expected decisions and exact citations in `expected.json`. Have a second reviewer justify all three outcomes from the exercise policy. Run both controls and update count assertions intentionally.

The next useful experiment would pair a successful empty search with a timeout under the same alert. Define the policy for each before writing a fixture. An additional check could randomize result order within each case under a recorded seed. Current fixtures vary the position and identifier rank across families. Both changes require revisiting assumptions in the current format. For a stochastic adapter, run repeated independent trials with fresh context and report per-case variation. Fifteen public cases cannot estimate a deployment error rate.

## Data provenance

All identities, events, timestamps, reviews and expected decisions were authored for this exercise. The examples use fictional .test names and documentation addresses. No real investigations, customer telemetry, proprietary playbooks or third-party benchmark records are bundled.
