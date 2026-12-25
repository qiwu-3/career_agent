import unittest

from fastapi import HTTPException

from app.api.conversation_activity import ConversationActivity


class ActivityTests(unittest.TestCase):
    def test_duplicate_release_cannot_unlock_next_request(self):
        activity = ConversationActivity()
        first = activity.acquire("thread")
        first()
        second = activity.acquire("thread")
        first()
        with self.assertRaises(HTTPException) as caught:
            activity.acquire("thread")
        self.assertEqual(caught.exception.status_code, 409)
        second()
        with activity.reserve("thread"):
            pass


if __name__ == "__main__":
    unittest.main()
