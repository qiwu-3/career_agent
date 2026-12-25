"""供 Render 访问的本地 Ollama 认证网关。"""

import asyncio
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
import anyio
from app.api.managed_stream import ManagedStreamingResponse
from starlette.background import BackgroundTask
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OLLAMA_CHAT_URL = "http://127.0.0.1:11434/v1/chat/completions"

bearer = HTTPBearer(auto_error=False)


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_dotenv(PROJECT_ROOT / ".env.ollama")

    token = os.getenv("OLLAMA_GATEWAY_TOKEN", "").strip()
    model = os.getenv("OLLAMA_GATEWAY_MODEL", "").strip()

    if len(token) < 32 or not token.isascii():
        raise RuntimeError("请配置至少32个ASCII字符的网关访问密钥。")

    if not model:
        raise RuntimeError("缺少 OLLAMA_GATEWAY_MODEL。")

    app.state.gateway_token = token
    app.state.model_name = model

    # 与本机 Ollama 的两路并行配置对应。
    app.state.model_slot = asyncio.Semaphore(2)
    
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(110.0, connect=5.0),
        trust_env=False,
    ) as client:
        app.state.ollama_client = client
        yield


app = FastAPI(
    title="Local Ollama Gateway",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


async def require_gateway_key(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
):
    valid = (
        credentials is not None
        and credentials.credentials.isascii()
        and secrets.compare_digest(
            credentials.credentials,
            request.app.state.gateway_token,
        )
    )

    if not valid:
        raise HTTPException(
            status_code=401,
            detail="无效的网关访问密钥。",
            headers={"WWW-Authenticate": "Bearer"},
        )


@app.get("/health")
async def health():
    # 这里只检查网关进程，不表示模型已经加载。
    return {"status": "ok"}


@app.post(
    "/v1/chat/completions",
    dependencies=[Depends(require_gateway_key)],
)
async def chat_completions(request: Request):
    try:
        payload = await request.json()
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="请求必须是有效JSON。",
        ) from None

    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="请求格式错误。")

    messages = payload.get("messages")

    if (
        not isinstance(messages, list)
        or not messages
        or any(not isinstance(item, dict) for item in messages)
    ):
        raise HTTPException(status_code=400, detail="messages格式错误。")

    if not isinstance(payload.get("stream", False), bool):
        raise HTTPException(status_code=400, detail="stream必须是布尔值。")

    if payload.get("n", 1) != 1:
        raise HTTPException(status_code=400, detail="仅支持生成一份回答。")

    # ChatOpenAI的新版本可能使用max_completion_tokens，不能静默忽略上限。
    limits = [
        payload[name]
        for name in ("max_tokens", "max_completion_tokens")
        if name in payload
    ] or [3000]

    if any(type(value) is not int or value < 1 for value in limits):
        raise HTTPException(status_code=400, detail="max_tokens格式错误。")

    max_tokens = min(*limits, 3000)

    # 只转发聊天和工具调用所需参数。
    allowed = {
        "messages",
        "stream",
        "stream_options",
        "temperature",
        "top_p",
        "stop",
        "tools",
        "tool_choice",
        "parallel_tool_calls",
    }

    body = {
        name: value
        for name, value in payload.items()
        if name in allowed
    }

    # 为 Qwen3 添加非思考模式提示，保留原有业务提示词。
    body["messages"] = [dict(message) for message in messages]

    if request.app.state.model_name.startswith("qwen3"):
        for message in body["messages"]:
            if (
                message.get("role") == "system"
                and isinstance(message.get("content"), str)
            ):
                message["content"] += "\n/no_think"
                break
        else:
            body["messages"].insert(
                0,
                {"role": "system", "content": "/no_think"},
            )

    # 模型固定由本机配置，外部请求不能任意切换或下载模型。
    body["model"] = request.app.state.model_name
    body["max_tokens"] = min(max_tokens, 3000)

    slot = request.app.state.model_slot

    if slot.locked():
        raise HTTPException(
            status_code=429,
            detail="本地模型正在处理其他请求，请稍后再试。",
        )

    await slot.acquire()

    client = request.app.state.ollama_client
    upstream = None
    released = False

    async def cleanup():
        nonlocal released

        if released:
            return

        released = True

        # 即使请求正在被取消，也要完成清理。
        with anyio.CancelScope(shield=True):
            try:
                if upstream is not None:
                    await upstream.aclose()
            finally:
                slot.release()

    try:
        upstream_request = client.build_request(
            "POST",
            OLLAMA_CHAT_URL,
            json=body,
        )
        upstream = await client.send(
            upstream_request,
            stream=True,
        )

        if not upstream.is_success:
            raise HTTPException(
                status_code=502,
                detail=f"Ollama返回错误，状态码：{upstream.status_code}",
            )

    except BaseException as exc:
        await cleanup()

        if isinstance(exc, httpx.RequestError):
            raise HTTPException(
                status_code=503,
                detail="暂时无法连接本机Ollama。",
            ) from None

        raise

    async def forward_response():
        try:
            async for chunk in upstream.aiter_bytes():
                yield chunk
        finally:
            await cleanup()

    return ManagedStreamingResponse(
        forward_response(),
        status_code=upstream.status_code,
        media_type=(
            "text/event-stream"
            if body.get("stream", False)
            else "application/json"
        ),
        headers={
            "Cache-Control": "no-store",
            "X-Accel-Buffering": "no",
        },
        background=BackgroundTask(cleanup),
    )