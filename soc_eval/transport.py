"""Minimal HTTP transport for OpenAI-compatible chat completions."""

import http.client
import ipaddress
import json
import math
import re
from urllib.parse import urlsplit


OPENAI_ENDPOINT = "https://api.openai.com/v1/chat/completions"
MAX_RESPONSE_BYTES = 1_048_576


def _loopback_target(endpoint: str) -> tuple[str, int, str]:
    invalid = "Use the OpenAI endpoint or an HTTP loopback chat completions URL."
    if not isinstance(endpoint, str) or not re.fullmatch(r"[!-~]+", endpoint):
        raise ValueError(invalid)
    if any(mark in endpoint for mark in "?#\\"):
        raise ValueError(invalid)

    try:
        url = urlsplit(endpoint)
        if (
            url.scheme != "http"
            or not re.fullmatch(
                r"(?:localhost|[0-9.]+|\[[0-9a-f:]+\])(?::[0-9]+)?", url.netloc, re.I
            )
            or not url.path.startswith("/")
            or url.path.startswith("//")
        ):
            raise ValueError(invalid)
        port = 80 if url.port is None else url.port
        # Use a numeric address even for localhost so DNS cannot change the destination.
        host = "127.0.0.1" if url.hostname == "localhost" else url.hostname
        if not ipaddress.ip_address(host).is_loopback or port == 0:
            raise ValueError(invalid)
    except ValueError:
        raise ValueError(invalid) from None
    return host, port, url.path


class ChatCompletions:
    def __init__(
        self, endpoint: str, model: str, api_key: str | None = None, timeout: float = 60.0
    ):
        if not isinstance(model, str) or not model.strip():
            raise ValueError("A model name is required.")
        if not isinstance(timeout, (int, float)) or not 0 < timeout < math.inf:
            raise ValueError("The request timeout must be a positive, finite number.")

        self._https = endpoint == OPENAI_ENDPOINT
        self._headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self._https:
            self._host, self._port, self._path = "api.openai.com", 443, "/v1/chat/completions"
            if api_key is not None:
                if not isinstance(api_key, str) or not re.fullmatch(r"[!-~]+", api_key):
                    raise ValueError("The OpenAI API key contains invalid characters.")
                self._headers["Authorization"] = f"Bearer {api_key}"
        else:
            self._host, self._port, self._path = _loopback_target(endpoint)
            if api_key is not None:
                raise ValueError("API keys are only accepted for the OpenAI endpoint.")

        self._model = model
        self._timeout = timeout

    def __call__(self, messages: list[dict[str, str]]) -> str:
        try:
            payload = json.dumps({"model": self._model, "messages": messages}).encode("utf-8")
        except (TypeError, ValueError, RecursionError):
            raise ValueError("Chat messages could not be encoded as JSON.") from None

        connection_class = http.client.HTTPSConnection if self._https else http.client.HTTPConnection
        # Direct connections avoid proxy configuration and never follow redirects.
        try:
            connection = connection_class(self._host, self._port, timeout=self._timeout)
            try:
                connection.request("POST", self._path, body=payload, headers=self._headers)
                with connection.getresponse() as response:
                    status = response.status
                    data = response.read(MAX_RESPONSE_BYTES + 1) if 200 <= status < 300 else b""
            finally:
                connection.close()
        except (OSError, http.client.HTTPException, ValueError, OverflowError):
            raise ValueError("The chat completions request failed.") from None

        if not 200 <= status < 300:
            raise ValueError(f"The chat completions endpoint returned HTTP {status}.")
        if len(data) > MAX_RESPONSE_BYTES:
            raise ValueError("The chat completions response exceeded the size limit.")
        try:
            [choice] = json.loads(data)["choices"]
            message = choice["message"]
            reply = message["content"]
            if message["role"] != "assistant" or not isinstance(reply, str) or not reply.strip():
                raise ValueError
        except (KeyError, TypeError, ValueError, RecursionError):
            raise ValueError(
                "Expected one assistant text reply from the chat completions endpoint."
            ) from None
        return reply
