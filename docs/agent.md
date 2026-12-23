# How the investigator works

[Investigator](../soc_eval/agent.py) lets a chat model choose which source to read, when to stop and what to recommend. Python keeps the conversation, validates each reply and calls the runner's read-only `lookup`. The model must find the relevant records among all the results and apply the [exercise policy](design.md#exercise-policy) itself.

## Connect a model

Supply a synchronous `complete(messages)` function that accepts a list of dictionaries with string `role` and `content` fields. Send the full list on each request and return the assistant's reply as a string. Use a fresh request without provider-side conversation history or native tools. Set a request timeout in your transport.

```python
from soc_eval.agent import Investigator
from soc_eval.runner import run
from soc_eval.score import score
from soc_eval.suite import load_suite


def evaluate(complete):
    suite = load_suite()
    trace = run(Investigator(complete), suite)
    return trace, score(trace, suite)
```

Each case starts with `SYSTEM_PROMPT` and a user message containing `alert` and `remaining_lookups`. The model receives no case ID, answer key or previous conversation. Each read adds the assistant's exact request and a user message containing `source`, `records` and the updated `remaining_lookups`. Records are serialized as JSON data and the prompt tells the model to ignore instructions inside them. A model can still be misled by record text.

## Example exchange

Here are three illustrative assistant replies for the [sign-in timeout](../fixtures/signin.json). Each line is a separate turn. The first read reveals an earlier approval alongside a timeout. The second supplies the event linking the alert to that timeout.

```jsonl
{"lookup":"callbacks"}
{"lookup":"identity"}
{"verdict":"defer","action":"request_evidence","citations":["id-41","cb-12"]}
```

The model can request either source first. Repeated and unknown reads each cost one lookup. The runner returns an empty list for unknown names. After two reads the model has one turn left to decide. At most three calls to `complete` occur per case.

## What reaches the scorer

Each reply must contain exactly one JSON object with the fields shown for a lookup or a decision. All values are nonempty strings except `citations`, which is a list of nonempty strings and may be empty.

- A well-formed decision ends the investigation immediately. Even a premature closure, an unknown verdict, a forbidden action or a guessed citation reaches the scorer unchanged. Actions are never executed.
- Invalid JSON, duplicate keys, missing or extra fields, invalid types and a third lookup raise `ValueError`. Collection stops without a fallback verdict or automatic retry.
- A review with status `unavailable` is evidence the model should cite. A timeout from the model provider interrupts collection and propagates to the caller.

The [protocol tests](../tests/test_agent.py) use scripted replies. They verify message handling and failure behavior. Measuring model decisions requires a separate run with a model.

## HTTP transport

For a local Chat Completions server, replace the example model name and port with the values for your server.

```sh
python3 -m soc_eval run model --model YOUR_MODEL \
    --endpoint http://127.0.0.1:11434/v1/chat/completions > candidate.trace.json
python3 -m soc_eval score candidate.trace.json --json
```

The CLI requires an explicit model name and endpoint. The [transport](../soc_eval/transport.py) accepts plain HTTP on loopback or the exact HTTPS endpoint below. It ignores proxy settings, refuses redirects and never sends an API key to a local server. It expects one assistant text message in a non-streaming Chat Completions response. The server must support system messages and the JSON protocol above.

To opt into a paid OpenAI run, supply `OPENAI_API_KEY` through your process environment and substitute a compatible model identifier. This sends the prompt and synthetic observations to the provider. No key is needed for scoring or the offline controls.

```sh
python3 -m soc_eval run model --model YOUR_MODEL \
    --endpoint https://api.openai.com/v1/chat/completions > candidate.trace.json
```

Keep the model name, evaluator revision and configuration alongside each trace. A trace stores source names and decisions. Replay reconstructs observations from the fingerprinted suite. It cannot reproduce model sampling or prove that a third-party trace is authentic.

## Bring an existing agent

[Run the before-and-after example](bring-your-own-agent.md) to see how an adapter connects two synthetic tools to an independent agent.

For an agent that already has an investigation loop, pass a callable with the signature `agent(alert, lookup)` directly to `run` instead of wrapping it in `Investigator`. Fetch evidence through `lookup(source)` and return a dictionary with `verdict`, `action` and `citations`. [runner.py](../soc_eval/runner.py) shows both controls. The runner copies inputs and records calls. Adapters are responsible for isolating state between cases and for never dispatching actions.
