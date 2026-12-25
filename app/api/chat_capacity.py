"""单进程内的平台问答容量控制。"""

import asyncio

from fastapi import HTTPException


class ChatCapacity:
    def __init__(
        self,
        *,
        concurrency: int = 1,
        max_waiting: int = 3,
        wait_timeout: float = 20,
    ):
        self._slots = asyncio.Semaphore(concurrency)
        self._max_requests = concurrency + max_waiting
        self._wait_timeout = wait_timeout
        self._in_system = 0

    async def acquire(self, *, is_disconnected=None):
        """等待处理名额，支持超时和客户端断开检测。"""
        if self._in_system >= self._max_requests:
            raise HTTPException(
                status_code=503,
                detail="当前排队人数较多，请稍后再试，本次未扣提问次数。",
                headers={"Retry-After": "5"},
            )

        self._in_system += 1
        acquired = False

        def cleanup():
            nonlocal acquired
            self._in_system -= 1

            if acquired:
                acquired = False
                self._slots.release()

        try:
            async with asyncio.timeout(self._wait_timeout):
                while not acquired:
                    if (
                        is_disconnected is not None
                        and await is_disconnected()
                    ):
                        raise HTTPException(
                            status_code=499,
                            detail="客户端已断开，取消等待。",
                        )

                    try:
                        # 定期醒来检查连接，不无限阻塞。
                        async with asyncio.timeout(0.25):
                            await self._slots.acquire()
                    except TimeoutError:
                        continue

                    acquired = True

                # 获得名额时，再确认用户没有离开。
                if (
                    is_disconnected is not None
                    and await is_disconnected()
                ):
                    raise HTTPException(
                        status_code=499,
                        detail="客户端已断开，取消处理。",
                    )

        except TimeoutError:
            cleanup()
            raise HTTPException(
                status_code=503,
                detail="排队等待超时，请稍后再试，本次未扣提问次数。",
                headers={"Retry-After": "5"},
            ) from None

        except BaseException:
            cleanup()
            raise

        released = False

        def release():
            nonlocal released

            if released:
                return

            released = True
            cleanup()

        return release