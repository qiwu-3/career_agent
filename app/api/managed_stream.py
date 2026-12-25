"""流式响应断开检测与资源清理。"""

import anyio

from fastapi.responses import StreamingResponse
from starlette.requests import ClientDisconnect


class ManagedStreamingResponse(StreamingResponse):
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
            # 即使连接断开，也要关闭生成器并释放占用的名额。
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