import argparse
import asyncio
from contextlib import asynccontextmanager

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

from app.agents.factory import build_research_agent

from app.tools.jobs import (
    query_job_requirements,
    get_job_detail,
    query_undergraduate_jobs,
)

from app.tools.curricula import (
    query_suda_courses,
    analyze_school_skill_coverage,
    get_course_skill_evidence,
)

from app.tools.research import search_research_paper

@asynccontextmanager
async def open_tools(mode: str):
    """按模式提供工具，并管理MCP连接生命周期。"""

    if mode == "local":
        yield [
            query_suda_courses,
            query_job_requirements,
            analyze_school_skill_coverage,
            get_job_detail,
            search_research_paper,
            get_course_skill_evidence,
            query_undergraduate_jobs,
        ]
        return

    # 只在MCP模式下导入、连接适配器。
    from app.infrastructure.mcp_client import (
        connect_career_tools,
    )

    async with connect_career_tools() as remote_tools:
        expected = {
            "query_courses",
            "query_jobs",
            "analyze_coverage",
        }

        discovered = {
            tool.name
            for tool in remote_tools
        }

        missing = expected - discovered

        if missing:
            raise RuntimeError(
                "MCP服务缺少必要工具："
                + "、".join(sorted(missing))
            )

        # 明确选择需要的远程工具。
        selected = [
            tool
            for tool in remote_tools
            if tool.name in expected
        ]

        # 尚未通过MCP提供的能力继续在本地运行。
        yield [
            *selected,
            query_undergraduate_jobs,
            get_course_skill_evidence,
            get_job_detail,
            search_research_paper,
        ]
        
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

    agent = build_research_agent(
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
    print("AI 人才供需研究助手")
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

                content = chunk.content

                # 当前模型常见的纯文本返回格式。
                if isinstance(content, str):
                    if content:
                        if not text_started:
                            print(
                                "\n助手：",
                                end="",
                                flush=True,
                            )
                            text_started = True

                        print(
                            content,
                            end="",
                            flush=True,
                        )

                # 兼容以内容块列表返回文本的情况。
                elif isinstance(content, list):
                    for block in content:
                        if (
                            isinstance(block, dict)
                            and block.get("type") == "text"
                        ):
                            text = block.get("text", "")

                            if not text:
                                continue

                            if not text_started:
                                print(
                                    "\n助手：",
                                    end="",
                                    flush=True,
                                )
                                text_started = True

                            print(
                                text,
                                end="",
                                flush=True,
                            )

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
        description="AI岗位要求与培养方案覆盖分析助手"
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