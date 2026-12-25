import unittest
from unittest.mock import patch

import httpx
from fastapi import HTTPException

from app.api.quota import consume_chat_quota


class QuotaTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_valid_integer_counts_are_accepted(self):
        environment = {
            "SUPABASE_URL": "https://quota.invalid",
            "SUPABASE_SECRET_KEY": "test-only",
            "SUPABASE_STORAGE_AUTH_TOKEN": "test-only",
        }
        cases = [
                (1, 1),
                ([2], 2),
                (10, 10),
                ([10], 10),
                (None, 429),
                ([], 429),
                (True, 503),
                (1.9, 503),
                (0, 503),
                (11, 503),
                ([1, 2], 503),
            ]
        for payload, expected in cases:
            with self.subTest(payload=payload):
                client = httpx.AsyncClient(transport=httpx.MockTransport(
                    lambda request: (
                        httpx.Response(200, content=b"null")
                        if payload is None else httpx.Response(200, json=payload)
                    )
                ))
                with patch.dict("os.environ", environment), patch(
                    "app.api.quota.httpx.AsyncClient", return_value=client
                ):
                    if expected <= 400:
                        self.assertEqual(await consume_chat_quota("user"), expected)
                    else:
                        with self.assertRaises(HTTPException) as caught:
                            await consume_chat_quota("user")
                        self.assertEqual(caught.exception.status_code, expected)


if __name__ == "__main__":
    unittest.main()
