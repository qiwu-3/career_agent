import os
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver

from test_model import show_model_error


def main():
    load_dotenv(Path(__file__).resolve().parent / ".env")

    api_key = os.getenv("LLM_API_KEY", "").strip()
    base_url = os.getenv("LLM_BASE_URL", "").strip()
    model_name = os.getenv("LLM_MODEL", "").strip()

    if not all([api_key, base_url, model_name]):
        raise ValueError("请检查 .env 中的模型配置。")

    model = ChatOpenAI(
        model=model_name,
        api_key=api_key,
        base_url=base_url,
        timeout=60,
        max_retries=1,
    )

    agent = create_agent(
        model=model,
        checkpointer=InMemorySaver(),
        system_prompt=(
            "你是 AI 人才供需研究助手。"
            "使用中文回答，结合对话上下文理解用户的追问。"
            "目前尚未接入研究资料和数据查询工具，"
            "不能声称已经查阅论文、课程或岗位数据。"
            "涉及具体研究结论时，应说明需要相应资料支持。"
        ),
    )

    config = {
        "configurable": {"thread_id": str(uuid4())},
        "recursion_limit": 20,
    }

    print("AI 人才供需研究助手")
    print("输入 /exit 退出，输入 /new 开始新会话。\n")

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

        if question == "/new":
            config["configurable"]["thread_id"] = str(uuid4())
            print("已开始新会话。\n")
            continue

        try:
            result = agent.invoke(
                {
                    "messages": [
                        {"role": "user", "content": question}
                    ]
                },
                config=config,
            )

            print(f"\n助手：{result['messages'][-1].content}\n")

        except Exception as exc:
            show_model_error(exc, api_key)
            print()


if __name__ == "__main__":
    main()