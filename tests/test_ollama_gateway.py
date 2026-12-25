import json
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from scripts.ollama_gateway import app


class OllamaGatewayTests(unittest.TestCase):
    def setUp(self):
        self.requests = []

        def handler(request):
            body = json.loads(request.content)
            self.requests.append(body)
            if body.get("stream"):
                return httpx.Response(200, content=b'data: [DONE]\n\n')
            return httpx.Response(200, json={"choices": []})

        self.upstream = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        self.patches = [
            patch("scripts.ollama_gateway.load_dotenv", return_value=False),
            patch.dict("os.environ", {
                "OLLAMA_GATEWAY_TOKEN": "t" * 40,
                "OLLAMA_GATEWAY_MODEL": "qwen3:4b",
            }),
            patch("scripts.ollama_gateway.httpx.AsyncClient", return_value=self.upstream),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)
        self.client = TestClient(app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def post(self, payload, authorized=True):
        headers = {"Authorization": "Bearer " + "t" * 40} if authorized else {}
        return self.client.post("/v1/chat/completions", json=payload, headers=headers)

    def test_missing_key_never_reaches_ollama(self):
        response = self.post({"messages": [{"role": "user", "content": "你好"}]}, False)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(self.requests, [])

    def test_completion_limit_and_tool_arguments_are_forwarded(self):
        tools = [{"type": "function", "function": {"name": "lookup", "parameters": {"type": "object"}}}]
        response = self.post({
            "messages": [{"role": "system", "content": "业务规则"}, {"role": "user", "content": "问题"}],
            "max_completion_tokens": 123, "tools": tools, "model": "not-allowed",
        })
        self.assertEqual(response.status_code, 200)
        body = self.requests[0]
        self.assertEqual(body["max_tokens"], 123)
        self.assertEqual(body["model"], "qwen3:4b")
        self.assertEqual(body["tools"], tools)
        self.assertEqual(body["messages"][0]["content"], "业务规则\n/no_think")

    def test_invalid_limit_never_reaches_model(self):
        for value in (True, -1, "100"):
            with self.subTest(value=value):
                response = self.post({
                    "messages": [{"role": "user", "content": "问题"}],
                    "max_completion_tokens": value,
                })
                self.assertEqual(response.status_code, 400)
        self.assertEqual(self.requests, [])

    def test_stream_releases_model_slot_after_completion(self):
        for _ in range(2):
            response = self.post({
                "messages": [{"role": "user", "content": "问题"}], "stream": True,
            })
            self.assertEqual(response.status_code, 200)
            self.assertIn("data: [DONE]", response.text)
        self.assertEqual(len(self.requests), 2)


if __name__ == "__main__":
    unittest.main()
