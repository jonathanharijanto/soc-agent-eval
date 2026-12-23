# A correct decision with the wrong evidence

In one run, Apple's on-device model made the right decision on all three sign-in alerts. It failed all three because it cited session references instead of record IDs.

## Inspect the saved run

You can replay the [saved decisions](../examples/on-device.json) on any supported system.

```sh
python3 -m soc_eval replay examples/on-device.json s42
python3 -m soc_eval score examples/on-device.json
```

In `s42`, the model correctly asked for more evidence. It cited `session-8` and `session-5`. The first identifies the current session and the second an earlier one. The records an analyst needs are event `id-41` and callback `cb-12`.

| Across 15 cases | Count |
| --- | ---: |
| Correct verdict | 8 |
| Correct evidence | 6 |
| Passed all checks | 2 |

The scoring command exits with code 1 because some cases failed. The model escalated seven cases unnecessarily. These results describe a single run.

## Run it on a Mac

The [Swift example](../examples/OnDevice.swift) requires Apple Intelligence and an available [on-device model](https://developer.apple.com/documentation/foundationmodels/generating-content-and-performing-tasks-with-foundation-models).

```sh
mkdir -p .build
swiftc examples/OnDevice.swift -o .build/on-device
python3 -m examples.on_device .build/on-device > local.trace.json
python3 -m soc_eval compare examples/on-device.json local.trace.json
```

The saved run used Apple silicon, macOS 27.3 and Swift 6.4.4. The model had to make two lookups and cite two records. It chose the sources, verdict, action and IDs. We kept the first answer for each case.
