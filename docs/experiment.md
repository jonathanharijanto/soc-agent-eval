# Compare OpenAI, Claude and Gemini

Each model gets the same 15 cases, instructions and two lookups per case. The [investigator](agent.md) makes up to three requests per case, or 45 per model.

The [tests](../tests/test_experiment.py) use simulated replies. We have no live results for these providers.

## Estimate the cost offline

```sh
python3 -m soc_eval.experiment
```

The estimate uses a [saved run](on-device.md) and the rates in [providers.py](../soc_eval/providers.py). It requires no keys or API calls. Check model availability and current prices before a live run.

## Run from the console

Start `python3 -m soc_eval.console` and open [the console](http://127.0.0.1:8765/). Select **Run benchmark → API models**. Enter a key for each provider you want to test. Leave the others blank.

Review the estimate before you confirm. Each selected provider receives its own key and the synthetic case data. The console keeps keys in memory for the run.

**Live requests can cost money.** The console checks estimated spending against $0.25 across the selected models. Your bill may differ. **Stop** takes effect between cases. Providers may charge for requests already sent.

## Run from the terminal

Use a new output directory. This example sends cases to all three providers. Add `--providers gemini` to test only Gemini.

```sh
python3 -m soc_eval.experiment --live --out .build/pilot-01 --max-usd 0.25
```

The command reads `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` and `GEMINI_API_KEY` for the selected providers. It prompts for missing keys in an interactive terminal. Keep keys out of source files and command arguments.

## Read the results

Start with `summary.json`. Check how many cases each model finished. Each provider report lists scores, errors and estimated costs. Only complete runs get a trace. An incomplete run returns exit code 2.

Compare the same case across two completed runs.

```sh
python3 -m soc_eval replay .build/pilot-01/openai.trace.json s42
python3 -m soc_eval replay .build/pilot-01/claude.trace.json s42
```
