import unittest
from unittest.mock import patch

import httpx
from fastapi import HTTPException

from app.api.conversations import ensure_conversation_exists, get_conversation_messages


USER_ID = "00000000-0000-4000-8000-000000000001"
THREAD_ID = "00000000-0000-4000-8000-000000000002"
HISTORY_ENV = {
    "SUPABASE_URL": "https://history.invalid",
    "SUPABASE_SECRET_KEY": "test-only",
    "SUPABASE_STORAGE_AUTH_TOKEN": "test-only",
}
CONVERSATION = {
    "id": THREAD_ID, "title": "测试会话",
    "created_at": "2026-01-01", "updated_at": "2026-01-01",
}


class ConversationTests(unittest.IsolatedAsyncioTestCase):
    async def test_pages_continue_even_when_server_caps_page_size(self):
        requests = []

        def handler(request):
            requests.append(request)
            self.assertEqual(request.url.params["user_id"], f"eq.{USER_ID}")
            if request.url.path.endswith("chat_conversations"):
                return httpx.Response(200, json=[CONVERSATION])
            cursor = request.url.params["id"]
            pages = {
                "gt.0": [{"id": 1, "role": "user", "content": "问题"}],
                "gt.1": [{"id": 2, "role": "assistant", "content": "回答"}],
                "gt.2": [],
            }
            return httpx.Response(200, json=pages[cursor])

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with patch.dict("os.environ", HISTORY_ENV), patch(
            "app.api.conversations.httpx.AsyncClient", return_value=client
        ):
            result = await get_conversation_messages(USER_ID, THREAD_ID)
        self.assertEqual([item["id"] for item in result["messages"]], [1, 2])
        self.assertEqual(len(requests), 4)

    async def test_missing_conversation_stops_before_message_read(self):
        paths = []

        def handler(request):
            paths.append(request.url.path)
            return httpx.Response(200, json=[])

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with patch.dict("os.environ", HISTORY_ENV), patch(
            "app.api.conversations.httpx.AsyncClient", return_value=client
        ):
            with self.assertRaises(HTTPException) as caught:
                await ensure_conversation_exists(USER_ID, THREAD_ID)
        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(paths, ["/rest/v1/chat_conversations"])

    async def test_invalid_json_is_reported_as_upstream_failure(self):
        client = httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: httpx.Response(200, text="not json")
        ))
        with patch.dict("os.environ", HISTORY_ENV), patch(
            "app.api.conversations.httpx.AsyncClient", return_value=client
        ):
            with self.assertRaises(HTTPException) as caught:
                await ensure_conversation_exists(USER_ID, THREAD_ID)
        self.assertEqual(caught.exception.status_code, 502)


if __name__ == "__main__":
    unittest.main()
