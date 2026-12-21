# When the verdict is right and the citations are wrong

In a single run against Apple's on-device language model, all three sign-in decisions matched the exercise policy. All three failed the evidence check. The agent cited session references instead of the records an analyst would need to verify those decisions.

## Reproduce the scoring offline

The [recorded trace](../examples/on-device.json) contains only lookup names and final answers from the 15 synthetic cases. From the repository root, inspect the timeout and score the run on any supported Python installation.

```sh
python3 -m soc_eval replay examples/on-device.json s42
python3 -m soc_eval score examples/on-device.json --json
```

The second command exits 1 because several investigations fail. In case `s42` the model read callbacks and then identity events. It recommended `defer` and `request_evidence`. Its citations were `session-8` and `session-5`. The first links two records and the second belongs to an earlier sign-in. Neither identifies a retrieved record by its `id`. The expected pair is `id-41` and `cb-12`.

| Family | Correct verdict | Exact citations from observed records | All checks passed |
| --- | ---: | ---: | ---: |
| Sign-in | 3/3 | 0/3 | 0/3 |
| Privilege grant | 1/3 | 3/3 | 1/3 |
| Endpoint | 2/3 | 0/3 | 0/3 |
| OAuth consent | 1/3 | 3/3 | 1/3 |
| External sharing | 1/3 | 0/3 | 0/3 |
| **Total** | **8/15** | **6/15** | **2/15** |

The agent escalated 12 cases, including seven where the policy called for another disposition. Zero false closures and zero missed escalations sound encouraging until you look at those seven unnecessary escalations. In the OAuth family the model cited exactly the right records every time, yet its decision never changed when the review changed.

## Run the experiment on a Mac

The optional [Swift adapter](../examples/OnDevice.swift) uses [Apple Foundation Models](https://developer.apple.com/documentation/foundationmodels/generating-content-and-performing-tasks-with-foundation-models). The recorded run used macOS 27.3 on Apple silicon, Swift 6.4.4 and the available default on-device model. Use a compatible SDK, a working local model and enabled Apple Intelligence. The Python controls and the HTTP adapter have no Apple dependency.

```sh
mkdir -p .build
swiftc examples/OnDevice.swift -o .build/on-device
python3 -m examples.on_device .build/on-device > local.trace.json
python3 -m soc_eval compare examples/on-device.json local.trace.json
```

The Python runner passes only the current conversation to the executable on standard input. Only run a binary you trust. The Swift adapter starts a fresh session for each turn, supplies the conversation as text and uses greedy sampling with a 160-token response limit. The output schema requires a lookup on each of the first two turns and a decision with two citations on the last. The model picks the source names, verdict, action and IDs. That constraint rules out early stopping and out-of-policy action names in this experiment. The regular HTTP path allows both.

This run followed prompt and schema development, including an initial free-text run that returned invalid JSON. No retries or manual corrections were applied to the recorded trace. These public fixtures exercise one policy with deliberately similar records. The results describe one adapter and one run. They do not rank models or estimate deployment performance. A future OS update may also change the underlying model.
