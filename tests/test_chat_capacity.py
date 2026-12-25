import asyncio
import unittest

from fastapi import HTTPException

from app.api.chat_capacity import ChatCapacity

from unittest.mock import AsyncMock


class ChatCapacityTests(unittest.IsolatedAsyncioTestCase):
    async def test_queue_limit_and_release(self):
        capacity = ChatCapacity(
            concurrency=1,
            max_waiting=1,
            wait_timeout=1,
        )

        release_first = await capacity.acquire()

        waiting = asyncio.create_task(capacity.acquire())
        await asyncio.sleep(0)

        self.assertFalse(waiting.done())

        # 一个运行、一个等待，再来一个应被拒绝。
        with self.assertRaises(HTTPException) as caught:
            await capacity.acquire()

        self.assertEqual(caught.exception.status_code, 503)

        release_first()
        release_second = await asyncio.wait_for(waiting, timeout=1)

        # 重复释放旧请求，不得放行第三个并发请求。
        release_first()
        self.assertEqual(capacity._in_system, 1)

        release_second()
        self.assertEqual(capacity._in_system, 0)

    async def test_timeout_does_not_leak_capacity(self):
        capacity = ChatCapacity(
            concurrency=1,
            max_waiting=1,
            wait_timeout=0.01,
        )

        release_first = await capacity.acquire()

        with self.assertRaises(HTTPException):
            await capacity.acquire()

        self.assertEqual(capacity._in_system, 1)

        release_first()

        release_next = await capacity.acquire()
        release_next()

        self.assertEqual(capacity._in_system, 0)

    async def test_cancelled_waiter_does_not_leak_capacity(self):
        capacity = ChatCapacity(
            concurrency=1,
            max_waiting=1,
            wait_timeout=1,
        )

        release_first = await capacity.acquire()

        waiting = asyncio.create_task(capacity.acquire())
        await asyncio.sleep(0)
        waiting.cancel()

        with self.assertRaises(asyncio.CancelledError):
            await waiting

        self.assertEqual(capacity._in_system, 1)

        release_first()
        self.assertEqual(capacity._in_system, 0)

    async def test_disconnected_waiter_leaves_queue(self):
        capacity = ChatCapacity(
            concurrency=1,
            max_waiting=1,
            wait_timeout=1,
        )
        release_first = await capacity.acquire()

        try:
            with self.assertRaises(HTTPException) as caught:
                await capacity.acquire(
                    is_disconnected=AsyncMock(return_value=True)
                )

            self.assertEqual(caught.exception.status_code, 499)
            self.assertEqual(capacity._in_system, 1)
        finally:
            release_first()

        self.assertEqual(capacity._in_system, 0)

    async def test_disconnect_after_acquiring_releases_slot(self):
        capacity = ChatCapacity(
            concurrency=1,
            max_waiting=1,
            wait_timeout=1,
        )

        disconnected = AsyncMock(side_effect=[False, True])

        with self.assertRaises(HTTPException) as caught:
            await capacity.acquire(
                is_disconnected=disconnected
            )

        self.assertEqual(caught.exception.status_code, 499)
        self.assertEqual(capacity._in_system, 0)

        # 如果上个请求没有释放名额，这次就无法正常获得。
        release_next = await capacity.acquire()
        release_next()


if __name__ == "__main__":
    unittest.main()