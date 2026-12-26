"""流式响应心跳、断开检测与资源清理。"""

import anyio

from fastapi.responses import StreamingResponse
from starlette.requests import ClientDisconnect


class ManagedStreamingResponse(StreamingResponse):
    heartbeat_interval = 10.0

    async def stream_response(self, send):
        if self.media_type != "text/event-stream":
            await super().stream_response(send)
            return

        send_lock = anyio.Lock()
        headers_sent = anyio.Event()
        ended = False

        async def send_serialized(message):
            nonlocal ended

            async with send_lock:
                await send(message)

                if message["type"] == "http.response.start":
                    headers_sent.set()
                elif (
                    message["type"] == "http.response.body"
                    and not message.get("more_body", False)
                ):
                    ended = True

        async with anyio.create_task_group() as group:

            async def heartbeat():
                await headers_sent.wait()

                try:
                    while True:
                        await anyio.sleep(
                            self.heartbeat_interval
                        )

                        async with send_lock:
                            if ended:
                                return

                            await send({
                                "type": "http.response.body",
                                "body": b": keep-alive\n\n",
                                "more_body": True,
                            })

                except (OSError, ClientDisconnect):
                    group.cancel_scope.cancel()

            group.start_soon(heartbeat)

            try:
                await super().stream_response(
                    send_serialized
                )
            except (OSError, ClientDisconnect):
                pass
            finally:
                group.cancel_scope.cancel()

    async def __call__(self, scope, receive, send):
        try:
            async with anyio.create_task_group() as group:

                async def stream():
                    try:
                        await self.stream_response(send)
                    except (OSError, ClientDisconnect):
                        pass
                    finally:
                        group.cancel_scope.cancel()

                group.start_soon(stream)

                await self.listen_for_disconnect(receive)
                group.cancel_scope.cancel()

        finally:
            with anyio.CancelScope(shield=True):
                try:
                    close = getattr(
                        self.body_iterator,
                        "aclose",
                        None,
                    )

                    if close is not None:
                        await close()
                finally:
                    if self.background is not None:
                        await self.background()