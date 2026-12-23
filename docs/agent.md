# Connect a chat model

The [built-in investigator](../soc_eval/agent.py) sends the alert to a model, handles its requests for evidence and collects its decision. If your agent already manages those steps, [connect it directly](bring-your-own-agent.md).

## Run a local model

Use a server that supports Chat Completions and system messages. Replace the model name and port with your own.

```sh
python3 -m soc_eval run model --model YOUR_MODEL \\
    --endpoint http://127.0.0.1:11434/v1/chat/completions > candidate.trace.json
python3 -m soc_eval score candidate.trace.json --json
```

The [client](../soc_eval/transport.py) expects a single text reply. It sends no API key to local servers. For OpenAI, Claude or Gemini, see [Compare models](experiment.md).

## Example exchange

Each case starts a new conversation with the [rules](design.md#exercise-policy), the alert and the number of lookups left. Here are three possible replies for [case s42](../fixtures/signin.json), one per turn.

```jsonl
{"lookup":"identity"}
{"lookup":"callbacks"}
{"verdict":"defer","action":"request_evidence","citations":["id-41","cb-12"]}
```

After each lookup, the model receives the records and the number of lookups left. Repeated requests count. An unknown source returns no records and still uses a lookup.

The model can decide early. After two lookups it must decide. A third request or an invalid reply ends the case with an error. A valid but incorrect decision goes to the scorer unchanged.

## Write a Python client

Supply a function called `complete(messages)`. Send the full list of messages on each call. Each message has a `role` and `content`. Return the assistant's reply as a string. Set a timeout and keep conversations separate.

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
