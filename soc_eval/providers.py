"""Fixed provider profiles for the three-model pilot. Nothing here runs at import."""

import http.client
import json
from dataclasses import dataclass
from time import monotonic

from .suite import loads_json

OUTPUT_LIMIT = 256


@dataclass(frozen=True)
class Profile:
    model: str
    host: str
    path: str
    env: str
    input_rate: float
    output_rate: float

    def usd(self, inputs, outputs):
        return (inputs * self.input_rate + outputs * self.output_rate) / 1_000_000


# Standard short-context USD per million tokens. See docs/experiment.md.
PROFILES = {
    "openai": Profile("gpt-6-luna", "api.openai.com", "/v1/chat/completions",
                      "OPENAI_API_KEY", 0.10, 0.50),
    "claude": Profile("claude-haiku-5-5", "api.anthropic.com", "/v1/messages",
                      "ANTHROPIC_API_KEY", 0.10, 0.50),
    "gemini": Profile("gemini-3.1-flash-lite", "generativelanguage.googleapis.com",
                      "/v1beta/models/gemini-3.1-flash-lite:generateContent",
                      "GEMINI_API_KEY", 0.25, 1.50),
}


class ProviderError(Exception):
    """Safe diagnostic for a failed attempt. Do not log provider bodies."""


def request_data(name, key, messages):
    model = PROFILES[name].model
    system = messages[0]["content"]
    if name == "openai":
        return {"Authorization": f"Bearer {key}"}, {
            "model": model, "messages": messages, "reasoning_effort": "none",
            "max_completion_tokens": OUTPUT_LIMIT, "store": False,
        }
    if name == "claude":
        return {"x-api-key": key, "anthropic-version": "2026-10-21"}, {
            "model": model, "system": system, "messages": messages[1:],
            "max_tokens": OUTPUT_LIMIT, "thinking": {"type": "disabled"},
        }
    return {"x-goog-api-key": key}, {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [
            {"role": "model" if m["role"] == "assistant" else "user",
             "parts": [{"text": m["content"]}]}
            for m in messages[1:]
        ],
        "generationConfig": {
            "maxOutputTokens": OUTPUT_LIMIT,
            "thinkingConfig": {"thinkingLevel": "minimal"},
        },
    }


def send(profile, headers, body):
    connection = http.client.HTTPSConnection(profile.host, timeout=60)
    try:
        connection.request("POST", profile.path, body=body,
                           headers={"Content-Type": "application/json", **headers})
        with connection.getresponse() as response:
            if response.status != 200:
                raise ProviderError(f"HTTP {response.status}")
            data = response.read(1_048_577)
            if len(data) > 1_048_576:
                raise ProviderError("response too large")
            return loads_json(data)
    except (OSError, http.client.HTTPException, ValueError, RecursionError):
        raise ProviderError("connection or response error") from None
    finally:
        connection.close()


def usage(name, result):
    if name == "gemini":
        counts = result["usageMetadata"]
        inputs = counts["promptTokenCount"]
        outputs = counts["totalTokenCount"] - inputs  # Includes billed thinking.
    elif name == "claude":
        counts = result["usage"]
        inputs = counts["input_tokens"] + counts.get("cache_read_input_tokens", 0)
        outputs = counts["output_tokens"]
    else:
        counts = result["usage"]
        inputs, outputs = counts["prompt_tokens"], counts["completion_tokens"]
    if type(inputs) is not int or type(outputs) is not int or inputs <= 0 or outputs < 0:
        raise ValueError("invalid usage")
    return inputs, outputs


def visible_text(name, result):
    if name == "openai":
        [choice] = result["choices"]
        if choice["finish_reason"] != "stop":
            raise ValueError("incomplete")
        return choice["message"]["content"]
    if name == "claude":
        if result["stop_reason"] != "end_turn":
            raise ValueError("incomplete")
        return "".join(p["text"] for p in result["content"] if p["type"] == "text")
    [choice] = result["candidates"]
    if choice["finishReason"] != "STOP":
        raise ValueError("incomplete")
    return "".join(p["text"] for p in choice["content"]["parts"] if not p.get("thought"))


class MeteredChat:
    def __init__(self, name, key, ledger, limit):
        if not key or not key.isascii() or not key.isprintable() or " " in key:
            raise ValueError("Missing or malformed credential")
        self.name, self.profile = name, PROFILES[name]
        self.key, self.ledger, self.limit = key, ledger, limit
        self.calls = []

    def __call__(self, messages):
        headers, payload = request_data(self.name, self.key, messages)
        body = json.dumps(payload).encode()
        # Conservative reservation before sending. This is a local estimate, not a billing cap.
        reserve = self.profile.usd(len(body) + 1024, OUTPUT_LIMIT)
        if sum(self.ledger) + reserve > self.limit:
            raise ProviderError("local spending guard reached")
        self.ledger.append(reserve)
        start = monotonic()
        row = {"reserved_usd": reserve}
        self.calls.append(row)
        try:
            result = send(self.profile, headers, body)
            inputs, outputs = usage(self.name, result)
        except (KeyError, TypeError, ValueError, AttributeError):
            raise ProviderError("provider usage unavailable") from None
        finally:
            row["seconds"] = round(monotonic() - start, 3)
        cost = self.profile.usd(inputs, outputs)
        self.ledger[-1] = cost
        row.update(input_tokens=inputs, output_tokens=outputs, list_usd=cost,
                   model=result.get("modelVersion" if self.name == "gemini" else "model"))
        try:
            text = visible_text(self.name, result)
        except (AttributeError, ValueError, KeyError, TypeError):
            raise ValueError("incomplete model answer") from None
        return text
