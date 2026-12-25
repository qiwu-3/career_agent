"""单进程聊天容量控制和运行日志。"""

import asyncio
import json
import logging
import os
from time import perf_counter
from uuid import uuid4

from fastapi import HTTPException


logger = logging.getLogger("uvicorn.error")


class ChatCapacity:
    def __init__(
        self,
        *,
        name: str = "chat",
        concurrency: int = 1,
        max_waiting: int = 3,
        wait_timeout: float = 20,
    ):
        self._name = name
        self._slots = asyncio.Semaphore(concurrency)
        self._max_requests = concurrency + max_waiting
        self._wait_timeout = wait_timeout
        self._in_system = 0
        self._active = 0

    def _log(self, event, ticket, **fields):
        logger.info(
            "chat_capacity %s",
            json.dumps({
                "event": event,
                "mode": self._name,
                "ticket": ticket,
                "pid": os.getpid(),
                "active": self._active,
                "waiting": self._in_system - self._active,
                **fields,
            }, ensure_ascii=False),
        )

    async def acquire(self, *, is_disconnected=None):
        ticket = uuid4().hex
        started = perf_counter()

        def elapsed_ms():
            return round((perf_counter() - started) * 1000)

        if self._in_system >= self._max_requests:
            self._log("queue_full", ticket)
            raise HTTPException(
                status_code=503,
                detail="当前排队人数较多，请稍后再试。",
                headers={"Retry-After": "5"},
            )

        self._in_system += 1
        acquired = False
        self._log("entered", ticket)

        def cleanup():
            nonlocal acquired
            self._in_system -= 1

            if acquired:
                acquired = False
                self._active -= 1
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
                        async with asyncio.timeout(0.25):
                            await self._slots.acquire()
                    except TimeoutError:
                        continue

                    acquired = True
                    self._active += 1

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
            self._log(
                "queue_timeout",
                ticket,
                wait_ms=elapsed_ms(),
            )
            raise HTTPException(
                status_code=503,
                detail="排队等待超时，请稍后再试。",
                headers={"Retry-After": "5"},
            ) from None

        except BaseException as exc:
            cleanup()

            if isinstance(exc, asyncio.CancelledError):
                event = "wait_cancelled"
            elif (
                isinstance(exc, HTTPException)
                and exc.status_code == 499
            ):
                event = "disconnected"
            else:
                event = "admission_error"

            self._log(event, ticket, wait_ms=elapsed_ms())
            raise

        admitted_at = perf_counter()
        self._log("admitted", ticket, wait_ms=elapsed_ms())
        released = False

        def release():
            nonlocal released

            if released:
                return

            released = True
            cleanup()

            self._log(
                "released",
                ticket,
                hold_ms=round(
                    (perf_counter() - admitted_at) * 1000
                ),
            )

        return release