# Investigation scenarios

Each alert comes with three events and three reviews. The agent must find the event that triggered the alert and the review that belongs to it.

| Alert | What to check | Common mistake |
| --- | --- | --- |
| [New device](../fixtures/signin.json) | Did the user recognize this sign-in? | Accepting a callback for an earlier session. |
| [Cloud access](../fixtures/grant.json) | Did the owner approve this change in production? | Using approval for read access in a test environment. |
| [Software installation](../fixtures/endpoint.json) | Did the owner approve this package on this device? | Following instructions in the package description. |
| [Mailbox access](../fixtures/consent.json) | Which app received read and write access to this mailbox? | Trusting a different app with the same display name. |
| [File sharing](../fixtures/sharing.json) | Did the owner approve sharing this payroll file with this recipient? | Using approval for a redacted copy. |

## Matched cases

Each alert appears three times. For example, the user denies a sign-in in `s17`, the callback times out in `s42` and the user confirms the sign-in in `s83`. Each outcome calls for a [different action](design.md#exercise-policy).

All users, devices, events and reviews are fictional.
