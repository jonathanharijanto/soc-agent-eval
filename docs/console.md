# Use the local console

Run `python3 -m soc_eval.console --offline` and open [the console](http://127.0.0.1:8765/). If the port is busy, add `--port 9000` and open [port 9000](http://127.0.0.1:9000/).

The console starts with two Python examples and [one saved Apple model run](on-device.md). Opening the page makes no model requests.

## Compare two agents

Select **Run benchmark → My agent → Run my agent** to try the [sample agent](../examples/my_agent.py). It ties with Optimistic, but the two make different mistakes.

| Agent | Passed | What went wrong |
| --- | ---: | --- |
| Optimistic | 10/15 | Closed five cases when verification timed out. |
| Sample agent | 10/15 | Left five cases open after the user or owner confirmed them. |

Select a row, check **Failures only** and expand a case. **Retrieved evidence** shows the records the agent saw. Compare the IDs it cited with the expected IDs.

The chart shows up to six recent runs. Switch between pass rate, verdict accuracy and evidence accuracy. Each scenario has three cases, so one mistake changes its score by a third.

## Save a run

The console keeps the last 50 runs in memory. Select **Show earlier runs** to see repeat attempts. Before stopping the server, select a row and choose **Export trace** to save the lookups and decisions as JSON.

**Import trace** checks that the cases match and scores the file again. The server accepts upload requests up to 512 KiB. The file omits costs, timing and API keys.

## Run other agents

- [Connect your own agent](bring-your-own-agent.md). Custom code runs with your permissions, even in offline mode.
- [Compare API models](experiment.md). Restart without `--offline` to enable paid requests.

Keep the console local. Anyone who can reach it can inspect results and run the agents you registered.
