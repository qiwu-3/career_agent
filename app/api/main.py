"""职业问答助手的 HTTP API。"""
import asyncio
import json
import logging

from contextlib import aclosing, asynccontextmanager
from uuid import UUID

from fastapi.responses import StreamingResponse
from app.api.chat_stream import stream_agent_events
import os
from itsdangerous import (
    BadSignature,
    SignatureExpired,
    URLSafeTimedSerializer,
)
from dotenv import load_dotenv
from fastapi.responses import FileResponse


from pathlib import Path
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.agents.factory import build_career_agent
from app.agents.tool_registry import open_tools
from app.infrastructure.model_client import (
    create_chat_model,
    load_model_settings,
)
from app.infrastructure.private_data import download_private_data
from app.infrastructure.checkpoints import open_checkpointer
from app.prompts.loader import load_prompt
from app.api.auth import get_current_user_id
from app.api.quota import (
    DAILY_CHAT_LIMIT,
    consume_chat_quota,
)
from app.api.conversations import (
    get_conversation_messages,
    list_conversations,
    save_chat_turn,
)

from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address


limiter = Limiter(key_func=get_remote_address)

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    thread_id: str | None = Field(default=None, max_length=512)


class ChatResponse(BaseModel):
    thread_id: str
    answer: str
    used_count: int
    remaining_count: int
    history_saved: bool

@asynccontextmanager
async def lifespan(app: FastAPI):
    load_dotenv(PROJECT_ROOT / ".env")
    await download_private_data()

    async with open_checkpointer() as checkpointer:
        app.state.checkpointer = checkpointer
        yield


app = FastAPI(
    title="苏州大学本科应届毕业生职业问答助手",
    lifespan=lifespan,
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

def extract_text(content) -> str:
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        return "".join(
            block["text"]
            for block in content
            if isinstance(block, dict)
            and block.get("type") == "text"
            and isinstance(block.get("text"), str)
        )

    return ""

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
    user_id: str = Depends(get_current_user_id),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
):
    return await list_conversations(
        user_id=user_id,
        limit=limit,
        offset=offset,
    )

@app.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    user_id: str = Depends(get_current_user_id),
):
    result = await get_conversation_messages(
        user_id=user_id,
        conversation_id=conversation_id,
    )

    serializer = create_thread_serializer()

    result["thread_id"] = serializer.dumps({
        "thread_id": conversation_id,
        "user_id": user_id,
    })

    return result

@app.post("/chat", response_model=ChatResponse)
@limiter.shared_limit("3/minute", scope="chat")
async def chat(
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

    try:
        settings = load_model_settings()
        serializer = create_thread_serializer()

        if payload.thread_id:
            try:
                signed_data = serializer.loads(
                    payload.thread_id,
                    max_age=7 * 24 * 60 * 60,
                )

                if not isinstance(signed_data, dict):
                    raise BadSignature("invalid session")

                thread_id = signed_data.get("thread_id")

                if not isinstance(thread_id, str) or not thread_id:
                    raise BadSignature("invalid thread id")

                if signed_data.get("user_id") != user_id:
                    raise HTTPException(
                        status_code=403,
                        detail="该会话不属于当前用户，请开始新会话。",
                    )

            except (BadSignature, SignatureExpired) as exc:
                raise HTTPException(
                    status_code=401,
                    detail="会话编号无效或已过期，请开始新会话。",
                ) from exc
        else:
            thread_id = str(uuid4())

        used_count = await consume_chat_quota(user_id)

        model = create_chat_model(settings)
        prompt = load_prompt(
            name="career_assistant",
            version="2.0",
        )

        async with open_tools("local") as tools:
            agent = build_career_agent(
                model=model,
                tools=tools,
                checkpointer=app.state.checkpointer,
                system_prompt=prompt.content,
            )

            result = await agent.ainvoke(
                {
                    "messages": [
                        {
                            "role": "user",
                            "content": message,
                        }
                    ]
                },
                    config={
                        "configurable": {
                            "thread_id": thread_id,
                        },
                        "recursion_limit": 8,
                    },
            )

        messages = result.get("messages", [])
        answer = (
            extract_text(messages[-1].content)
            if messages
            else ""
        )

        if not answer:
            raise HTTPException(
                status_code=502,
                detail="Agent 没有返回可显示的文字。",
            )
        
        history_saved = await save_chat_turn(
            user_id=user_id,
            conversation_id=thread_id,
            message=message,
            answer=answer,
        )
        
        return ChatResponse(
            thread_id=serializer.dumps({
                "thread_id": thread_id,
                "user_id": user_id,
            }),
            answer=answer,
            used_count=used_count,
            remaining_count=max(
                0,
                DAILY_CHAT_LIMIT - used_count,
            ),
            history_saved=history_saved,
        )

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Agent 处理失败：{type(exc).__name__}",
        ) from exc

@app.post("/chat/stream")
@limiter.shared_limit("3/minute", scope="chat")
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
    try:
        serializer = create_thread_serializer()
        thread_id = resolve_thread_id(
            serializer,
            payload.thread_id,
            user_id,
        )

        settings = load_model_settings()
        model = create_chat_model(settings)
        prompt = load_prompt(
            name="career_assistant",
            version="2.0",
        )
    except HTTPException:
        raise
    except Exception as exc:
        logging.getLogger(__name__).error(
            "流式聊天初始化失败：%s",
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=503,
            detail="聊天服务暂时不可用。",
        ) from None

    used_count = await consume_chat_quota(user_id)
    remaining_count = max(
        0,
        DAILY_CHAT_LIMIT - used_count,
    )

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
        yield encode_event({
            "type": "session",
            "thread_id": signed_thread_id,
            "used_count": used_count,
            "remaining_count": remaining_count,
        })

        try:
            # 限制这一轮处理时间，不代表每次都需要等待120秒。
            async with asyncio.timeout(120):
                async with open_tools("local") as tools:
                    agent = build_career_agent(
                        model=model,
                        tools=tools,
                        checkpointer=request.app.state.checkpointer,
                        system_prompt=prompt.content,
                    )

                    config = {
                        "configurable": {
                            "thread_id": thread_id,
                        },
                        "recursion_limit": 8,
                    }

                    events = stream_agent_events(
                        agent,
                        message,
                        config,
                    )

                    completed = False

                    async with aclosing(events):
                        async for event in events:
                            if await request.is_disconnected():
                                return

                            if event["type"] != "final":
                                yield encode_event(event)
                                continue

                            history_saved = await save_chat_turn(
                                user_id=user_id,
                                conversation_id=thread_id,
                                message=message,
                                answer=event["answer"],
                            )

                            yield encode_event({
                                "type": "done",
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

        except asyncio.CancelledError:
            # 浏览器断开时退出，不自动重新请求模型。
            raise
        except TimeoutError:
            yield encode_event({
                "type": "error",
                "message": (
                    "本轮处理超时，已停止等待。"
                    "已显示内容可能不完整，额度可能已经扣减。"
                ),
            })
        except Exception as exc:
            logging.getLogger(__name__).error(
                "流式聊天执行失败：%s",
                type(exc).__name__,
            )

            yield encode_event({
                "type": "error",
                "message": (
                    "本轮处理未完成，请保留已有内容。"
                    "额度可能已经扣减，请勿连续重复发送。"
                ),
            })

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )