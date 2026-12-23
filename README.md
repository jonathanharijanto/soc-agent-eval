# SOC Agent Eval

SOC Agent Eval tests how a security agent handles 15 simulated alerts. It checks the agent’s decision, the action it recommends and the records it cites.

## Run the demo

The demo runs offline with Python 3.11 or later. Run this command from the project folder. No API keys or extra packages are required.

```sh
python3 -m soc_eval.console --offline
```

Open [the local console](http://127.0.0.1:8765/) and select **Run benchmark → Demo → Run demo**.

## Read a result

The sample agent **Optimistic** passes 10 of 15 cases. In the other five, it closes the alert when it should ask for more evidence.

Open **Optimistic → s42 → Retrieved evidence**. The user confirmed an earlier sign-in. The check for the current sign-in timed out. The agent cited the correct records but closed the case anyway.

![Leaderboard showing pass rates and false closures by agent](docs/leaderboard.png)

## Guides

- [Test your own agent](docs/bring-your-own-agent.md)
- [Compare models](docs/experiment.md)
- [Inspect and save results](docs/console.md)
- [Review the cases](docs/scenarios.md) and [scoring rules](docs/design.md)
- [How the evaluator works](docs/architecture.md)

[MIT license](LICENSE)
