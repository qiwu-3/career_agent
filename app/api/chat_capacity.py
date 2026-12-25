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

    async def acquire(self):
        """获得处理名额，并返回可重复调用的释放函数。"""
        # 判断和递增之间没有await，同一事件循环内不会交叉执行。
        if self._in_system >= self._max_requests:
            raise HTTPException(
                status_code=503,
                detail="当前排队人数较多，请稍后再试，本次未扣提问次数。",
                headers={"Retry-After": "5"},
            )

        self._in_system += 1

        try:
            async with asyncio.timeout(self._wait_timeout):
                await self._slots.acquire()
        except TimeoutError:
            self._in_system -= 1
            raise HTTPException(
                status_code=503,
                detail="排队等待超时，请稍后再试，本次未扣提问次数。",
                headers={"Retry-After": "5"},
            ) from None
        except BaseException:
            # 包括请求任务取消，避免占用人数泄漏。
            self._in_system -= 1
            raise

        released = False

        def release():
            nonlocal released

            if released:
                return

            released = True
            self._in_system -= 1
            self._slots.release()

        return release