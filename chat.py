import argparse
import asyncio

from pathlib import Path
from uuid import UUID,uuid4

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langchain_core.messages import AIMessageChunk

from app.infrastructure.model_errors import show_model_error

from app.prompts.loader import load_prompt
from app.infrastructure.tool_events import ToolEventHandler
from app.infrastructure.model_client import (
    create_chat_model,
    load_model_settings,
)
from app.agents.tool_registry import open_tools

from app.agents.factory import build_career_agent

def extract_text(content) -> str:
    """从模型消息中提取可显示的文本。"""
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

async def run_chat(checkpointer, tools, tool_mode: str):
    try:
        settings = load_model_settings()
        model = create_chat_model(settings)
    except Exception as exc:
        print(f"启动失败：{type(exc).__name__}")
        print(f"详细信息：{exc}")
        return

    api_key = settings.api_key

    try:
        prompt = load_prompt(
            name="career_assistant",
            version="1.0",
        )
    except (ValueError, RuntimeError) as exc:
        print(f"提示词加载失败：{exc}")
        return

    agent = build_career_agent(
        model=model,
        tools=tools,
        checkpointer=checkpointer,
        system_prompt=prompt.content,
    )
    
    config = {
        "configurable": {
            "thread_id": str(uuid4()),
        },
        "recursion_limit": 20,
        "metadata": {
            "prompt_name": prompt.name,
            "prompt_version": prompt.version,
            "tool_mode": tool_mode,
        },
        "callbacks": [
            ToolEventHandler(
            log_path=(
                Path(__file__).resolve().parent
                / "runtime"
                / "logs"
                / "tool_events.jsonl"
            )
        )
    ],
    }

    print(f"工具模式：{tool_mode}")
    if tool_mode == "mcp":
        print("岗位、课程和覆盖分析走MCP；原文与论文检索走本地。")
    print("苏州大学本科应届毕业生职业问答助手")
    print(f"Prompt：{prompt.name} / {prompt.version}")
    print(f"当前会话：{config['configurable']['thread_id']}")
    print("输入 /id 查看会话编号。")
    print("输入 /resume 会话编号 恢复历史会话。")
    print("输入 /new 开始新会话，/exit 退出。\n")
    
    while True:
        try:
            question = (
                await asyncio.to_thread(input, "你：")
            ).strip()
        except (EOFError, KeyboardInterrupt):
            print("\n会话结束。")
            break

        if not question:
            continue

        if question == "/exit":
            break

        if question == "/id":
            print(
                "当前会话："
                f"{config['configurable']['thread_id']}\n"
            )
            continue

        if question == "/new":
            config["configurable"]["thread_id"] = str(uuid4())

            print(
                "已开始新会话："
                f"{config['configurable']['thread_id']}\n"
            )
            continue

        if question == "/resume" or question.startswith("/resume "):
            parts = question.split(maxsplit=1)

            if len(parts) != 2:
                print("用法：/resume 会话编号\n")
                continue

            try:
                thread_id = str(UUID(parts[1].strip()))
            except ValueError:
                print("会话编号格式不正确。\n")
                continue

            candidate_config = {
                **config,
                "configurable": {
                    "thread_id": thread_id,
                },
            }

            try:
                checkpoint = await checkpointer.aget_tuple(
                    candidate_config
                )
            except Exception as exc:
                print(
                    "读取会话失败："
                    f"{type(exc).__name__}：{exc}\n"
                )
                continue

            if checkpoint is None:
                print("没有找到已保存的会话。\n")
                continue

            config = candidate_config

            print(f"已切换到会话：{thread_id}")
            print("下一次提问将沿用该会话的历史。\n")
            continue

        config["metadata"] = {
            **config.get("metadata", {}),
            "thread_id": config["configurable"]["thread_id"],
            "request_id": str(uuid4()),
        }        
        
        try:

            print("\n[开始处理]", flush=True)
            text_started = False

            async for chunk, metadata in agent.astream(
                {
                    "messages": [
                        {"role": "user", "content": question}
                    ]
                },
                config=config,
                stream_mode="messages",
            ):
                # 只显示模型消息片段。
                if not isinstance(chunk, AIMessageChunk):
                    continue

                text = extract_text(chunk.content)
                if not text:
                    continue

                if not text_started:
                    print("\n助手：", end="", flush=True)
                    text_started = True

                print(text, end="", flush=True)
                
            print("\n")

        except Exception as exc:
            print("\n\n本轮回答未完成。")
            show_model_error(exc, api_key)
            print()

async def main(tool_mode: str):
    project_root = Path(__file__).resolve().parent
    runtime_dir = project_root / "runtime"

    runtime_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    database_path = runtime_dir / "checkpoints.sqlite"

    async with AsyncSqliteSaver.from_conn_string(
        str(database_path)
    ) as checkpointer:
        async with open_tools(tool_mode) as tools:
            await run_chat(
                checkpointer=checkpointer,
                tools=tools,
                tool_mode=tool_mode,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="面向苏州大学本科应届毕业生的职业问答助手"
    )

    parser.add_argument(
        "--tools",
        choices=["local", "mcp"],
        default="local",
        help="工具连接方式，默认使用local",
    )

    args = parser.parse_args()

    try:
        asyncio.run(main(args.tools))
    except KeyboardInterrupt:
        print("\n程序已退出。")
