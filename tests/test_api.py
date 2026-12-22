import unittest
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.api.auth import get_current_user_id
from app.api.main import app


async def fake_user_id():
    return "test-user-id"


class ApiTests(unittest.TestCase):

    def setUp(self):
        app.dependency_overrides.clear()

        self.download_patch = patch(
            "app.api.main.download_private_data",
            new=AsyncMock(),
        )
        self.download_patch.start()

    def tearDown(self):
        app.dependency_overrides.clear()
        self.download_patch.stop()

    def test_health_endpoint(self):
        with TestClient(app) as client:
            response = client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_chat_requires_login(self):
        with TestClient(app) as client:
            response = client.post(
                "/chat",
                json={"message": "你好"},
            )

        self.assertEqual(response.status_code, 401)

    def test_chat_rejects_long_message(self):
        app.dependency_overrides[
            get_current_user_id
        ] = fake_user_id

        with TestClient(app) as client:
            response = client.post(
                "/chat",
                json={"message": "a" * 2001},
            )

        self.assertEqual(response.status_code, 422)

    def test_chat_stops_when_quota_is_exhausted(self):
        app.dependency_overrides[
            get_current_user_id
        ] = fake_user_id

        quota_error = HTTPException(
            status_code=429,
            detail="今日使用次数已达到上限，请明天再试。",
        )

        with patch(
            "app.api.main.consume_chat_quota",
            new=AsyncMock(side_effect=quota_error),
        ):
            with TestClient(app) as client:
                response = client.post(
                    "/chat",
                    json={"message": "你好"},
                )

        self.assertEqual(response.status_code, 429)
        self.assertIn(
            "今日使用次数已达到上限",
            response.json()["detail"],
        )


if __name__ == "__main__":
    unittest.main()