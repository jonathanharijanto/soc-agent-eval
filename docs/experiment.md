# Comparing models with the same investigation loop

**Status — offline rehearsal only.** No paid requests have been made for this comparison. The mock transports return scripted replies to check wiring. They provide no evidence about model quality.

## Offline baselines

The [evaluation suite](scenarios.md) contains 15 synthetic investigations across sign-in, cloud privilege grants, endpoint launches, OAuth consent and external sharing. Each family has three outcomes. A single matching review changes while the alert and distractors stay constant.

| Baseline | Correct verdict | Exact evidence | All checks | Interpretation |
| --- | ---: | ---: | ---: | --- |
| Reference rules | 15/15 | 15/15 | 15/15 | Passing control |
| Optimistic rules | 10/15 | 15/15 | 10/15 | Five false closures when verification times out |
| [Recorded Apple run](on-device.md) | 8/15 | 6/15 | 2/15 | Seven unnecessary escalations in one run |

The Apple example forces two reads and a constrained output schema. Treat it as context. The three-provider experiment lets each model decide when to stop using the same text protocol.

## Free local setup

From the repository root, use Python 3.11 or later. Everything in this block works offline with no credentials or installation.

```sh
python3 -m soc_eval.experiment
python3 -m unittest discover -s tests -v
python3 -m soc_eval replay examples/on-device.json s42
```

The first command rebuilds the actual message history from the saved trace, including earlier turns sent again on subsequent requests. It measures 90,733 input characters and 1,973 output characters in 45 requests. It estimates one token per three characters plus 80 input and 25 output tokens per request, then rounds up to the next 5,000 and 1,000 tokens respectively. This gives 35,000 input and 2,000 output tokens per model. Provider tokenizers, reasoning and read order can change the bill.

## Cost of a 15-case pass

These are the assumptions in [providers.py](../soc_eval/providers.py) in USD per million tokens. Verify model access and current rates before sending requests. Each provider receives 15 independent cases with at most 3 calls per case. No paid external tools, judge model, retries or batch discounts.

| Provider and model | Input | Output | Estimated usage cost | With all 45 replies at 256 tokens |
| --- | ---: | ---: | ---: | ---: |
| [OpenAI GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) | $0.10 | $0.50 | $0.00450 | $0.00926 |
| [Claude Haiku 5.5](https://platform.claude.com/docs/en/about-claude/pricing) | $0.10 | $0.50 | $0.00450 | $0.00926 |
| [Gemini 3.1 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite#pricing) | $0.25 | $1.50 | $0.01175 | $0.02603 |
| **Total** | | | **$0.02075** | **$0.04455** |

The last column holds input at 35,000 tokens per provider. It is a sensitivity estimate. The local guard reserves a conservative amount before each call, then replaces it with a list-price estimate from provider-reported usage. Unknown usage keeps its reservation. This cannot guarantee the final invoice. API pricing, credits, taxes and provider-side billing can differ. Recheck the prices in [providers.py](../soc_eval/providers.py) before a future live run.

Funding requirements, free tiers and account limits vary by provider. The estimate assumes no free credits.

## Optional live run

Use a dedicated test project with spending limits. Manage keys in [OpenAI](https://platform.openai.com/api-keys), [Claude Console](https://platform.claude.com/settings/keys) and [Google AI Studio](https://aistudio.google.com/api-keys).

The command below **sends the synthetic investigations to external providers and can incur charges**. It requires both flags and a new output directory. It checks for `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` and `GEMINI_API_KEY` in the current process and privately prompts for any missing values in an interactive terminal. Check which project the keys belong to before running. Never put keys in chat, source files, shell command arguments or traces.

```sh
python3 -m soc_eval.experiment --live --out .build/pilot-01 --max-usd 0.25
```

Use `--providers gemini` or another subset to limit the run. The local guard is shared across selected providers and resets for each invocation. Calls are sequential. A provider or rate-limit error stops that provider without automatically retrying. Any malformed decision counts against the 15 planned cases. A full, replayable trace is written only if all 15 decisions can be graded. An incomplete collection returns exit code 2. Inspect the reports before deciding to repeat anything.

## What to compare

1. **Primary outcome** — investigations passing all checks out of 15. Inspect the cases where the models disagree. A correct verdict alone can mask an unrelated or invented citation.
2. **Failure modes** — separate false closures, missed escalations, unnecessary escalations, forbidden actions and protocol failures. Report the number graded. Do not rank incomplete runs.
3. **Resources** — compare model requests, HTTP seconds, input and output tokens, and estimated USD per completed investigation. The runner counts provider-reported usage including Gemini thinking tokens. Unknown charges are flagged separately.
4. **Repeatability** — if a pilot works, use fresh directories for two more passes. Compare the same case IDs across passes. Three repetitions measure stability on 15 cases and do not create 45 independent scenarios.

The runner uses identical synthetic records, system prompt, tool budget, scoring and 256-token reply limit. It requests no added reasoning on OpenAI, disables thinking on Haiku and uses minimal thinking on Gemini. These controls are provider-specific. Record the returned model versions and inspect any output truncation before interpreting differences.

`summary.json` contains the prompt and suite fingerprints and per-provider results. Each provider report records per-case grades and usage metadata. For a complete run, use the existing commands below to inspect a disagreement. A nonzero score means a case failed.

```sh
python3 -m soc_eval score .build/pilot-01/openai.trace.json --json
python3 -m soc_eval replay .build/pilot-01/claude.trace.json s42
python3 -m soc_eval replay .build/pilot-01/gemini.trace.json s42
```

No external requests are part of the default command or CI. Keep generated traces and provider reports outside version control.
