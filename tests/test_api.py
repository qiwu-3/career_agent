import unittest
from contextlib import ExitStack, asynccontextmanager
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from itsdangerous import URLSafeTimedSerializer
from langgraph.checkpoint.memory import InMemorySaver

from app.api.auth import get_current_user_id
from app.api.main import app


TEST_USER_ID = "00000000-0000-4000-8000-000000000001"


async def fake_user_id():
    return TEST_USER_ID


@asynccontextmanager
async def fake_checkpointer():
    yield InMemorySaver()


class ApiTests(unittest.TestCase):

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)

        previous_overrides = app.dependency_overrides.copy()

        def restore_overrides():
            app.dependency_overrides.clear()
            app.dependency_overrides.update(previous_overrides)

        self.addCleanup(restore_overrides)
        app.dependency_overrides.clear()

        # 本组测试检查登录、参数和额度，不检查IP限流。
        limiter = app.state.limiter
        self.addCleanup(setattr, limiter, "enabled", limiter.enabled)
        limiter.enabled = False

        # 不读取本机.env，不下载文件，不连接真实数据库。
        stack.enter_context(
            patch("app.api.main.load_dotenv", return_value=False)
        )
        stack.enter_context(
            patch(
                "app.api.main.download_private_data",
                new=AsyncMock(),
            )
        )
        stack.enter_context(
            patch(
                "app.api.main.open_checkpointer",
                new=fake_checkpointer,
            )
        )

        # 不依赖真实模型配置或会话签名密钥。
        stack.enter_context(
            patch(
                "app.api.main.resolve_model_settings",
                return_value=object(),
            )
        )
        stack.enter_context(
            patch(
                "app.api.main.create_thread_serializer",
                return_value=URLSafeTimedSerializer(
                    "unit-test-only-secret",
                    salt="career-agent-thread-v1",
                ),
            )
        )

        self.quota = stack.enter_context(
            patch(
                "app.api.main.consume_chat_quota",
                new=AsyncMock(
                    side_effect=AssertionError(
                        "本场景不应扣减额度"
                    )
                ),
            )
        )

        self.model = stack.enter_context(
            patch(
                "app.api.main.create_chat_model",
                return_value=object(),
            )
        )

        self.agent = stack.enter_context(
            patch(
                "app.api.main.build_career_agent",
                side_effect=AssertionError(
                    "本组测试不应运行 Agent"
                ),
            )
        )

    def test_health_endpoint(self):
        with TestClient(app) as client:
            response = client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.quota.assert_not_awaited()
        self.model.assert_not_called()

    def test_chat_requires_login(self):
        with TestClient(app) as client:
            response = client.post(
                "/chat/stream",
                json={"message": "你好"},
            )

        self.assertEqual(response.status_code, 401)
        self.quota.assert_not_awaited()
        self.model.assert_not_called()

    def test_chat_rejects_long_message(self):
        app.dependency_overrides[get_current_user_id] = fake_user_id

        with TestClient(app) as client:
            response = client.post(
                "/chat/stream",
                json={"message": "a" * 2001},
            )

        self.assertEqual(response.status_code, 422)
        self.quota.assert_not_awaited()
        self.model.assert_not_called()

    def test_chat_stops_when_quota_is_exhausted(self):
        app.dependency_overrides[get_current_user_id] = fake_user_id
        self.quota.side_effect = HTTPException(
            status_code=429,
            detail="今日使用次数已达到上限，请明天再试。",
        )

        with TestClient(app) as client:
            response = client.post(
                "/chat/stream",
                json={"message": "你好"},
            )

        self.assertEqual(response.status_code, 429)
        self.assertIn(
            "今日使用次数已达到上限",
            response.json()["detail"],
        )
        self.quota.assert_awaited_once_with(TEST_USER_ID)
        self.agent.assert_not_called()

    def test_invalid_thread_does_not_consume_quota(self):
        app.dependency_overrides[
            get_current_user_id
        ] = fake_user_id

        with TestClient(app) as client:
            response = client.post(
                "/chat/stream",
                json={
                    "message": "你好",
                    "thread_id": "invalid-session",
                },
            )

        self.assertEqual(response.status_code, 401)
        self.quota.assert_not_awaited()
        self.model.assert_not_called()

    def test_old_chat_endpoint_is_removed(self):
        with TestClient(app) as client:
            response = client.post(
                "/chat",
                json={"message": "你好"},
            )

        self.assertEqual(response.status_code, 404)
        self.quota.assert_not_awaited()
        self.model.assert_not_called()

    def test_delete_conversation_requires_login(self):
        with TestClient(app) as client:
            response = client.delete(
                "/conversations/00000000-0000-4000-8000-000000000002"
            )

        self.assertEqual(response.status_code, 401)

    def test_delete_conversation_rejects_invalid_id(self):
        app.dependency_overrides[get_current_user_id] = fake_user_id

        with TestClient(app) as client:
            response = client.delete("/conversations/not-a-uuid")

        self.assertEqual(response.status_code, 422)

if __name__ == "__main__":
    unittest.main()
