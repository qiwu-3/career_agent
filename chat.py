from pathlib import Path
from uuid import UUID,uuid4

from langgraph.checkpoint.sqlite import SqliteSaver
from langchain.agents import create_agent
from langchain_core.messages import AIMessageChunk

from test_model import show_model_error

from app.prompts.loader import load_prompt

from research_tools import (
    analyze_school_skill_coverage,
    get_job_detail,
    query_job_requirements,
    query_suda_courses,
)

from app.infrastructure.model_client import (
    create_chat_model,
    load_model_settings,
)

def run_chat(checkpointer):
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

    agent = create_agent(
        model=model,
        tools=[
            query_suda_courses,
            query_job_requirements,
            analyze_school_skill_coverage,
            get_job_detail,
        ],
        checkpointer=checkpointer,
        system_prompt=prompt.content,
    )

    config = {
        "configurable": {"thread_id": str(uuid4())},
        "recursion_limit": 20,
    }

    print("AI 人才供需研究助手")
    print(f"Prompt：{prompt.name} / {prompt.version}")
    print(f"当前会话：{config['configurable']['thread_id']}")
    print("输入 /id 查看会话编号。")
    print("输入 /resume 会话编号 恢复历史会话。")
    print("输入 /new 开始新会话，/exit 退出。\n")
    
    while True:
        try:
            question = input("你：").strip()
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
                checkpoint = checkpointer.get_tuple(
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

        try:
            print("\n助手：", end="", flush=True)

            for chunk, metadata in agent.stream(
                {
                    "messages": [
                        {"role": "user", "content": question}
                    ]
                },
                config = {
                    "configurable": {
                        "thread_id": str(uuid4()),
                    },
                    "recursion_limit": 20,
                    "metadata": {
                        "prompt_name": prompt.name,
                        "prompt_version": prompt.version,
                    },
                },
                stream_mode="messages",
            ):
                # 只显示模型消息片段。
                if not isinstance(chunk, AIMessageChunk):
                    continue

                content = chunk.content

                # 当前模型常见的纯文本返回格式。
                if isinstance(content, str):
                    print(content, end="", flush=True)

                # 兼容以内容块列表返回文本的情况。
                elif isinstance(content, list):
                    for block in content:
                        if (
                            isinstance(block, dict)
                            and block.get("type") == "text"
                        ):
                            print(
                                block.get("text", ""),
                                end="",
                                flush=True,
                            )

            print("\n")

        except Exception as exc:
            print("\n\n本轮回答未完成。")
            show_model_error(exc, api_key)
            print()

def main():
    project_root = Path(__file__).resolve().parent
    runtime_dir = project_root / "runtime"

    runtime_dir.mkdir(parents=True, exist_ok=True)

    database_path = runtime_dir / "checkpoints.sqlite"

    with SqliteSaver.from_conn_string(
        str(database_path)
    ) as checkpointer:
        run_chat(checkpointer)

if __name__ == "__main__":
    main()