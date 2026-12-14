import os
from pathlib import Path

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.tools import tool
from langchain_core.messages import AIMessage, ToolMessage
from langchain_openai import ChatOpenAI

from test_model import show_model_error


# 以下全部是虚构数据，仅用于验证工具调用。
DEMO_COURSES = [
    {
        "school": "示例大学A",
        "course": "Python程序设计",
        "credits": 3.0,
        "skills": ["Python", "编程基础"],
    },
    {
        "school": "示例大学A",
        "course": "数据分析实践",
        "credits": 2.0,
        "skills": ["Python", "数据处理"],
    },
    {
        "school": "示例大学B",
        "course": "人工智能编程",
        "credits": 4.0,
        "skills": ["Python", "机器学习"],
    },
]


@tool
def query_demo_courses(school: str, skill: str) -> dict:
    """查询演示数据中，指定学校覆盖指定技能的课程及学分。

    Args:
        school: 学校名称，例如“示例大学A”。
        skill: 技能名称，例如“Python”。
    """
    school = school.strip()
    skill = skill.strip()

    if not school or not skill:
        return {
            "status": "invalid_input",
            "message": "学校名称和技能名称不能为空。",
        }

    rows = [
        course
        for course in DEMO_COURSES
        if course["school"] == school
        and any(
            item.casefold() == skill.casefold()
            for item in course["skills"]
        )
    ]

    return {
        "status": "success" if rows else "no_match",
        "source": "内置虚构演示数据，不代表真实高校情况",
        "school": school,
        "skill": skill,
        "courses": rows,
        "course_count": len(rows),
        "total_credits": sum(row["credits"] for row in rows),
        "note": "未找到记录不等于真实学校没有相关课程。",
    }


def main():
    env_path = Path(__file__).resolve().parent / ".env"
    load_dotenv(env_path)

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
        tools=[query_demo_courses],
        system_prompt=(
            "你是高校 AI 人才供需研究助手。"
            "涉及演示学校课程、技能覆盖和学分时，必须查询工具，"
            "根据工具实际返回的结果回答，不得编造记录。"
            "回答时必须说明数据是虚构演示数据。"
            "工具未找到记录时，应说明演示数据中未找到。"
            "学校或技能条件不明确时，先向用户澄清。"
            "使用中文简洁回答。"
        ),
    )

    question = (
        "请查询示例大学A中覆盖Python技能的课程，"
        "列出课程名称、学分和合计学分，并说明数据来源。"
    )

    print(f"用户问题：{question}")
    print("\nAgent 正在执行……")

    try:
        result = agent.invoke(
            {"messages": [{"role": "user", "content": question}]},
            config={"recursion_limit": 10},
        )
    except Exception as exc:
        show_model_error(exc, api_key)
        raise SystemExit(1)

    # 查看实际发生的工具调用。
    print("\n—— 工具执行记录 ——")

    tool_call_count = 0

    for message in result["messages"]:
        if isinstance(message, AIMessage) and message.tool_calls:
            for call in message.tool_calls:
                tool_call_count += 1
                print(f"\n工具：{call['name']}")
                print(f"参数：{call['args']}")

        elif isinstance(message, ToolMessage):
            print(f"工具返回：{message.content}")

    if tool_call_count == 0:
        print("本次没有发生工具调用，请检查模型能力和执行结果。")

    print("\n—— 最终回答 ——")
    print(result["messages"][-1].content)


if __name__ == "__main__":
    main()