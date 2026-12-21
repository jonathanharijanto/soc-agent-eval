import http.client
import json
import unittest
from unittest.mock import patch

from soc_eval.transport import MAX_RESPONSE_BYTES, OPENAI_ENDPOINT, ChatCompletions


MESSAGES = [{"role": "user", "content": "synthetic prompt"}]
REPLY = b'{"choices":[{"message":{"role":"assistant","content":"hello"}}]}'


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.http = self.enterContext(patch("soc_eval.transport.http.client.HTTPConnection"))
        self.https = self.enterContext(patch("soc_eval.transport.http.client.HTTPSConnection"))
        for connect in (self.http, self.https):
            response = connect.return_value.getresponse.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = REPLY

    def test_openai_sends_a_single_json_request_with_authentication(self):
        send = ChatCompletions(OPENAI_ENDPOINT, "some-model", "mock-key", timeout=2.5)
        self.assertEqual(send(MESSAGES), "hello")
        self.https.assert_called_once_with("api.openai.com", 443, timeout=2.5)
        self.http.assert_not_called()
        request = self.https.return_value.request
        request.assert_called_once()
        args, options = request.call_args
        self.assertEqual(args, ("POST", "/v1/chat/completions"))
        self.assertEqual(json.loads(options["body"]), {"model": "some-model", "messages": MESSAGES})
        self.assertEqual(options["headers"]["Content-Type"], "application/json")
        self.assertEqual(options["headers"]["Authorization"], "Bearer mock-key")
        self.https.return_value.close.assert_called_once()

    def test_local_endpoints_use_direct_connections_without_authentication(self):
        endpoints = (
            ("http://localhost:11434/v1/chat/completions", "127.0.0.1", 11434),
            ("http://127.0.0.2/v1/chat/completions", "127.0.0.2", 80),
            ("http://[::1]:8000/v1/chat/completions", "::1", 8000),
        )
        for endpoint, host, port in endpoints:
            with self.subTest(endpoint=endpoint):
                send = ChatCompletions(endpoint, "some-model")
                self.assertEqual(send(MESSAGES), "hello")
                self.http.assert_called_with(host, port, timeout=60.0)
                self.assertNotIn("Authorization", self.http.return_value.request.call_args.kwargs["headers"])
        self.https.assert_not_called()

    def test_rejects_unsafe_urls_and_keys_before_connecting(self):
        for endpoint in (
            "https://example.com/v1/chat/completions",
            "https://api.openai.com.example.com/v1/chat/completions",
            "http://192.168.1.2/v1/chat/completions",
            "http://[::]/v1/chat/completions",
            "http://127.0.0.1@example.com/v1/chat/completions",
            "http://mock-key@127.0.0.1/v1/chat/completions",
            "http://127.0.0.1:99999/v1/chat/completions",
            "http://[::1]example.com/v1/chat/completions",
            "http://[::1/v1/chat/completions",
            "http://localhost//example.com/v1/chat/completions",
            "http://localhost/v1/chat/completions?token=mock-key",
            "\nhttp://localhost/v1/chat/completions",
        ):
            with self.subTest(endpoint=endpoint), self.assertRaises(ValueError) as caught:
                ChatCompletions(endpoint, "some-model", "mock-key")
            self.assertNotIn("mock-key", str(caught.exception))
        with self.assertRaisesRegex(ValueError, "only accepted for the OpenAI endpoint"):
            ChatCompletions("http://localhost/v1/chat/completions", "some-model", "mock-key")
        with self.assertRaisesRegex(ValueError, "invalid characters"):
            ChatCompletions(OPENAI_ENDPOINT, "some-model", "mock-key\r\nInjected: value")
        self.http.assert_not_called()
        self.https.assert_not_called()

    def test_redirects_and_http_errors_do_not_read_or_echo_response_bodies(self):
        response = self.https.return_value.getresponse.return_value.__enter__.return_value
        response.read.side_effect = AssertionError("read error body")
        send = ChatCompletions(OPENAI_ENDPOINT, "some-model", "mock-key")
        for status in (302, 307, 401, 429, 500):
            with self.subTest(status=status):
                response.status = status
                self.https.reset_mock()
                with self.assertRaisesRegex(ValueError, f"HTTP {status}"):
                    send(MESSAGES)
                self.https.assert_called_once()
                self.https.return_value.request.assert_called_once()
                self.https.return_value.close.assert_called_once()
        response.read.assert_not_called()

    def test_network_errors_are_sanitized(self):
        send = ChatCompletions(OPENAI_ENDPOINT, "some-model", "mock-key")
        for failure in (TimeoutError, http.client.BadStatusLine):
            with self.subTest(failure=failure):
                self.https.return_value.request.side_effect = failure("mock-key synthetic prompt")
                with self.assertRaisesRegex(ValueError, r"^The chat completions request failed\.$"):
                    send(MESSAGES)

    def test_invalid_and_excessive_responses_are_rejected(self):
        send = ChatCompletions(OPENAI_ENDPOINT, "some-model")
        response = self.https.return_value.getresponse.return_value.__enter__.return_value
        for data in (
            b"synthetic prompt mock-key",
            b'{"choices":[]}',
            b'{"choices":[{},{}]}',
            b'{"choices":[{"message":{"role":"assistant","content":null}}]}',
            b'{"choices":[{"message":{"role":"user","content":"hello"}}]}',
        ):
            with self.subTest(data=data):
                response.read.return_value = data
                with self.assertRaisesRegex(ValueError, "Expected one assistant text reply"):
                    send(MESSAGES)
        response.read.return_value = b" " * (MAX_RESPONSE_BYTES + 1)
        with self.assertRaisesRegex(ValueError, "exceeded the size limit"):
            send(MESSAGES)
        response.read.assert_called_with(MAX_RESPONSE_BYTES + 1)
