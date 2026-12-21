"""职业问答助手的 HTTP API。"""

from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from pydantic import BaseModel, Field

from app.agents.factory import build_career_agent
from app.agents.tool_registry import open_tools
from app.infrastructure.model_client import (
    create_chat_model,
    load_model_settings,
)
from app.prompts.loader import load_prompt


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    thread_id: str | None = Field(default=None, max_length=128)


class ChatResponse(BaseModel):
    thread_id: str
    answer: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    runtime_dir = PROJECT_ROOT / "runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)

    database_path = runtime_dir / "checkpoints.sqlite"

    async with AsyncSqliteSaver.from_conn_string(
        str(database_path)
    ) as checkpointer:
        app.state.checkpointer = checkpointer
        yield


app = FastAPI(
    title="苏州大学本科应届毕业生职业问答助手",
    lifespan=lifespan,
)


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


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    if not request.message.strip():
        raise HTTPException(
            status_code=400,
            detail="问题不能为空。",
        )

    thread_id = (
        request.thread_id.strip()
        if request.thread_id
        else ""
    ) or str(uuid4())

    try:
        settings = load_model_settings()
        model = create_chat_model(settings)
        prompt = load_prompt(
            name="career_assistant",
            version="1.0",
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
                            "content": request.message,
                        }
                    ]
                },
                config={
                    "configurable": {
                        "thread_id": thread_id,
                    }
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

        return ChatResponse(
            thread_id=thread_id,
            answer=answer,
        )

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Agent 处理失败：{type(exc).__name__}",
        ) from exc