"""职业问答助手的 HTTP API。"""
import asyncio
import json
import logging

from contextlib import aclosing, asynccontextmanager
from uuid import UUID

from fastapi.responses import FileResponse
from app.api.chat_stream import stream_agent_events
import os
from itsdangerous import (
    BadSignature,
    SignatureExpired,
    URLSafeTimedSerializer,
)
from dotenv import load_dotenv
from app.api.managed_stream import ManagedStreamingResponse
from starlette.background import BackgroundTask


from pathlib import Path
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.agents.factory import build_career_agent
from app.agents.tool_registry import open_tools
from app.infrastructure.model_client import create_chat_model
from app.infrastructure.model_errors import public_chat_error
from app.api.conversation_activity import ConversationActivity
from app.infrastructure.private_data import download_private_data
from app.infrastructure.checkpoints import open_checkpointer
from app.prompts.loader import load_prompt
from app.api.auth import get_current_user_id
from app.api.quota import (
    DAILY_CHAT_LIMIT,
    consume_chat_quota,
)
from app.api.conversations import (
    delete_conversation,
    ensure_conversation_exists,
    get_conversation_messages,
    list_conversations,
    save_chat_turn,
)

from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from app.api.model_options import (
    BYOK_PROMPT_NOTE,
    ModelSource,
    resolve_model_settings,
)
from app.api.chat_capacity import ChatCapacity
from app.api.admission import ApiAdmissionMiddleware
from app.infrastructure.supabase_http import create_supabase_client
from app.api.chat_observation import observe_chat_stream

limiter = Limiter(key_func=get_remote_address)

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    thread_id: str | None = Field(default=None, max_length=512)

    model_source: ModelSource = "platform"
    model_name: str = Field(
        default="kimi-k3.1-pro",
        min_length=1,
        max_length=96,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$",
    )

@asynccontextmanager
async def lifespan(app: FastAPI):
    load_dotenv(PROJECT_ROOT / ".env")
    await download_private_data()

    async with (
        open_checkpointer() as checkpointer,
        create_supabase_client() as supabase_http,
    ):
        app.state.supabase_http = supabase_http
        app.state.checkpointer = checkpointer
        app.state.conversation_activity = ConversationActivity()
        app.state.platform_capacity = ChatCapacity(
            name="platform",
            concurrency=5,
            max_waiting=3,
            wait_timeout=20,
        )

        app.state.byok_capacity = ChatCapacity(
            name="byok",
            concurrency=2,
            max_waiting=4,
            wait_timeout=20,
        )

        yield


app = FastAPI(
    title="苏州大学本科应届毕业生职业问答助手",
    lifespan=lifespan,
)
app.add_middleware(
    ApiAdmissionMiddleware,
    max_in_flight=16,
)
app.mount(
    "/static",
    StaticFiles(directory=PROJECT_ROOT / "app" / "web" / "static"),
    name="static",
)
app.state.limiter = limiter
app.add_exception_handler(
    RateLimitExceeded,
    _rate_limit_exceeded_handler,
)

def create_thread_serializer():
    secret = os.getenv("SESSION_SIGNING_SECRET", "").strip()
    if not secret:
        raise RuntimeError("缺少 SESSION_SIGNING_SECRET 配置。")

    return URLSafeTimedSerializer(
        secret,
        salt="career-agent-thread-v1",
    )

def resolve_thread_id(serializer, signed_token, user_id):
    """验证会话凭证，返回内部会话UUID。"""
    if not signed_token:
        return str(uuid4())

    try:
        data = serializer.loads(
            signed_token,
            max_age=7 * 24 * 60 * 60,
        )

        if not isinstance(data, dict):
            raise ValueError("Invalid session")

        thread_id = data.get("thread_id")

        if not isinstance(thread_id, str):
            raise ValueError("Invalid thread")

        thread_id = str(UUID(thread_id))

    except (
        BadSignature,
        SignatureExpired,
        ValueError,
        TypeError,
    ) as exc:
        raise HTTPException(
            status_code=401,
            detail="会话编号无效或已过期，请重新打开历史会话。",
        ) from exc

    if data.get("user_id") != user_id:
        raise HTTPException(
            status_code=403,
            detail="该会话不属于当前用户。",
        )

    return thread_id

@app.get("/", include_in_schema=False)
async def home():
    return FileResponse(
        PROJECT_ROOT / "app" / "web" / "index.html"
    )


@app.get("/auth/config")
async def auth_config():
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()

    if not url or not key:
        raise HTTPException(
            status_code=503,
            detail="登录服务尚未配置。",
        )

    return {
        "url": url,
        "publishable_key": key,
    }
@app.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/conversations")
async def get_conversations(
    request: Request,
    user_id: str = Depends(get_current_user_id),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
):
    return await list_conversations(
        user_id=user_id,
        limit=limit,
        offset=offset,
        client=request.app.state.supabase_http,
    )

@app.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: UUID,
    request: Request,
    user_id: str = Depends(get_current_user_id),
):
    conversation_id = str(conversation_id)
    result = await get_conversation_messages(
        user_id=user_id,
        conversation_id=conversation_id,
        client=request.app.state.supabase_http,
    )

    serializer = create_thread_serializer()

    result["thread_id"] = serializer.dumps({
        "thread_id": conversation_id,
        "user_id": user_id,
    })

    return result


@app.delete("/conversations/{conversation_id}")
async def delete_user_conversation(
    request: Request,
    conversation_id: UUID,
    user_id: str = Depends(get_current_user_id),
):
    with request.app.state.conversation_activity.reserve(str(conversation_id)):
        deleted = await delete_conversation(
            user_id=user_id,
            conversation_id=str(conversation_id),
            client=request.app.state.supabase_http,
        )
        if deleted and not os.getenv("CHECKPOINT_DATABASE_URL", "").strip():
            await request.app.state.checkpointer.adelete_thread(str(conversation_id))

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="没有找到属于当前用户的会话。",
        )

    return {"deleted": True}

def chat_user_key(request: Request) -> str:
    user_id = getattr(request.state, "user_id", None)

    if not isinstance(user_id, str) or not user_id:
        raise HTTPException(
            status_code=401,
            detail="请先登录。",
        )

    return f"user:{user_id}"


@app.post("/chat/stream")
@limiter.limit(
    "30/minute",
    key_func=get_remote_address,
)
@limiter.limit(
    "3/minute",
    key_func=chat_user_key,
)
async def chat_stream(
    request: Request,
    payload: ChatRequest,
    user_id: str = Depends(get_current_user_id),
):
    message = payload.message.strip()

    if not message:
        raise HTTPException(
            status_code=400,
            detail="问题不能为空。",
        )

    # 在发送流式响应前完成校验；
    # 登录、会话、额度错误仍返回正常HTTP错误状态。
    release_activity = lambda: None
    release_capacity = lambda: None

    def release_resources():
        release_capacity()
        release_activity()
    try:
        serializer = create_thread_serializer()
        thread_id = resolve_thread_id(
            serializer,
            payload.thread_id,
            user_id,
        )
        release_activity = request.app.state.conversation_activity.acquire(thread_id)
        if payload.thread_id:
            await ensure_conversation_exists(
                user_id,
                thread_id,
                client=request.app.state.supabase_http,
            )
        settings = resolve_model_settings(
            source=payload.model_source,
            model_name=payload.model_name,
            user_api_key=request.headers.get("X-Model-Api-Key"),
        )
        model = create_chat_model(settings)
        prompt = load_prompt(
            name="career_assistant",
            version="3.0",
        )

    except HTTPException:
        release_resources()
        raise
    except asyncio.CancelledError:
        release_resources()
        raise
    except Exception as exc:
        release_resources()
        logging.getLogger(__name__).error(
            "流式聊天初始化失败：%s",
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=503,
            detail="聊天服务暂时不可用。",
        ) from None

    signed_thread_id = serializer.dumps({
        "thread_id": thread_id,
        "user_id": user_id,
    })

    def encode_event(data):
        return (
            "data: "
            + json.dumps(data, ensure_ascii=False)
            + "\n\n"
        )

    async def generate():
        nonlocal release_capacity

        quota_attempted = False

        try:
            is_platform = payload.model_source == "platform"

            capacity = (
                request.app.state.platform_capacity
                if is_platform
                else request.app.state.byok_capacity
            )

            yield encode_event({
                "type": "queue",
                "stage": "waiting",
                "text": (
                    "正在等待平台模型处理名额，"
                    "此时尚未扣除本次提问次数。"
                    if is_platform
                    else "正在等待服务处理名额，"
                    "此时尚未调用你的模型。"
                ),
            })

            release_capacity = await capacity.acquire()

            yield encode_event({
                "type": "queue",
                "stage": "admitted",
                "text": (
                    "已取得处理名额，正在核对今日提问次数……"
                    if is_platform
                    else "已取得处理名额，准备使用你的 API Key 处理。"
                ),
            })

            if is_platform:
                quota_attempted = True

                try:
                    used_count = await consume_chat_quota(
                        user_id,
                        client=request.app.state.supabase_http,
                    )
                except HTTPException as exc:
                    if exc.status_code == 429:
                        quota_attempted = False
                    raise

            else:
                used_count = None

            remaining_count = (
                max(0, DAILY_CHAT_LIMIT - used_count)
                if used_count is not None
                else None
            )

            yield encode_event({
                "type": "session",
                "model_source": payload.model_source,
                "thread_id": signed_thread_id,
                "conversation_id": thread_id,
                "used_count": used_count,
                "remaining_count": remaining_count,
            })

            # 限制生成时间；排队时间另由 ChatCapacity 控制。
            # 限制这一轮处理时间，不代表每次都需要等待120秒。
            async with asyncio.timeout(120):
                async with open_tools("local") as tools:
                    selected_tools = [
                        tool
                        for tool in tools
                        if tool.name != "search_research_paper"
                    ]

                    system_prompt = (
                        prompt.content
                        + "\n\n论文检索当前未启用，"
                        + "不得声称已查询研究论文。"
                        + "岗位、课程、课程证据和技能覆盖工具仍可使用。"
                    )

                    if payload.model_source == "byok":
                        system_prompt += BYOK_PROMPT_NOTE

                    agent = build_career_agent(
                        model=model,
                        tools=selected_tools,
                        system_prompt=system_prompt,
                        checkpointer=request.app.state.checkpointer,
                    )

                    config = {
                        "configurable": {
                            "thread_id": thread_id,
                        },
                        "recursion_limit": 30,
                    }

                    events = stream_agent_events(
                        agent,
                        message,
                        config,
                    )

                    completed = False

                    async with aclosing(events):
                        async for event in events:
                            if event["type"] != "final":
                                yield encode_event(event)
                                continue

                            history_saved = await save_chat_turn(
                                user_id=user_id,
                                conversation_id=thread_id,
                                message=message,
                                answer=event["answer"],
                                client=request.app.state.supabase_http,
                            )

                            yield encode_event({
                                "type": "done",
                                "model_source": payload.model_source,
                                "thread_id": signed_thread_id,
                                "answer": event["answer"],
                                "used_count": used_count,
                                "remaining_count": remaining_count,
                                "history_saved": history_saved,
                                "duration_ms": event["duration_ms"],
                            })

                            completed = True
                            break

                    if not completed:
                        raise RuntimeError(
                            "Stream ended without final answer"
                        )

        except HTTPException as exc:
            yield encode_event({
                "type": "error",
                "code": "request_rejected",
                "status_code": exc.status_code,
                "message": (
                    exc.detail
                    if isinstance(exc.detail, str)
                    else "请求暂时无法完成，请稍后再试。"
                ),
                "quota_may_be_consumed": quota_attempted,
            })

        except asyncio.CancelledError:
            raise

        except TimeoutError:
            yield encode_event({
                "type": "error",
                "code": "timeout",
                "message": (
                    "本轮处理超时，已停止等待。"
                    "已显示内容可能不完整。"
                ),
                "quota_may_be_consumed": quota_attempted,
            })

        except Exception as exc:
            error_code, error_message = public_chat_error(exc)

            logging.getLogger(__name__).error(
                "流式聊天执行失败：%s，code=%s",
                type(exc).__name__,
                error_code,
            )

            yield encode_event({
                "type": "error",
                "code": error_code,
                "message": error_message,
                "quota_may_be_consumed": quota_attempted,
            })

        finally:
            release_resources()

    async def release_after_response():
        release_resources()

    return ManagedStreamingResponse(
        observe_chat_stream(
            generate(),
            model_source=payload.model_source,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
        background=BackgroundTask(release_after_response),
    )
