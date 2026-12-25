"""在身份校验前限制业务接口的在途请求数。"""

from starlette.responses import JSONResponse


class ApiAdmissionMiddleware:
    def __init__(self, app, *, max_in_flight=16):
        if (
            type(max_in_flight) is not int
            or max_in_flight < 1
        ):
            raise ValueError(
                "max_in_flight 必须是正整数。"
            )

        self.app = app
        self.max_in_flight = max_in_flight
        self.in_flight = 0

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")

        protected = (
            scope["type"] == "http"
            and (
                path in {
                    "/chat/stream",
                    "/chat/stream/",
                    "/conversations",
                }
                or path.startswith("/conversations/")
            )
        )

        if not protected:
            await self.app(scope, receive, send)
            return

        # 检查和加一之间没有 await。
        # 此限制用于单进程、单事件循环。
        if self.in_flight >= self.max_in_flight:
            response = JSONResponse(
                status_code=503,
                content={
                    "detail": "服务当前繁忙，请稍后再试。",
                    "code": "server_busy",
                },
                headers={
                    "Retry-After": "5",
                    "Cache-Control": "no-store",
                },
            )

            await response(scope, receive, send)
            return

        self.in_flight += 1

        try:
            # 包括整个流式响应，不能发完响应头就释放。
            await self.app(scope, receive, send)
        finally:
            self.in_flight -= 1