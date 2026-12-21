import asyncio

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, ToolMessage

from app.infrastructure.mcp_client import connect_career_tools
from app.infrastructure.model_client import (
    create_chat_model,
    load_model_settings,
)


async def main():
    settings = load_model_settings()
    model = create_chat_model(settings)

    async with connect_career_tools() as tools:
        names = [tool.name for tool in tools]

        print("通过MCP发现的工具：")
        for name in names:
            print(f"- {name}")

        required_tools = {
            "query_courses",
            "query_jobs",
            "analyze_coverage",
        }

        missing = required_tools - set(names)

        if missing:
            raise RuntimeError(
                "MCP服务缺少预期工具："
                + "、".join(sorted(missing))
            )

        agent = create_agent(
            model=model,
            tools=tools,
            system_prompt=(
                "你是面向高校学生的岗位与课程分析助手。"
                "当前通过MCP获得课程查询、岗位查询和覆盖分析工具。"
                "回答具体课程或岗位数据必须调用工具，不能编造。"
                "课程目前仅支持苏州大学。"
                "课程覆盖不代表学生已经掌握。"
                "查询失败与没有匹配记录分别说明。"
                "回答列出工具返回的来源位置。"
                "使用中文简洁回答。"
            ),
        )

        question = (
            "查询苏州大学覆盖Python的课程，"
            "列出课程名称、原始学分、合计学分及来源。"
        )

        print(f"\n用户问题：{question}")
        print("Agent正在通过MCP执行……")

        result = await agent.ainvoke(
            {
                "messages": [
                    {
                        "role": "user",
                        "content": question,
                    }
                ]
            },
            config={"recursion_limit": 20},
        )

        print("\n工具执行记录：")

        tool_call_count = 0
        tool_result_count = 0

        for message in result["messages"]:
            if isinstance(message, AIMessage):
                for call in message.tool_calls:
                    tool_call_count += 1
                    print(f"- 请求工具：{call['name']}")

            elif isinstance(message, ToolMessage):
                tool_result_count += 1
                print(f"- 收到工具结果：{message.name}")

                if message.status == "error":
                    raise RuntimeError(
                        "MCP工具返回执行错误，请检查连接与服务。"
                    )

        if tool_call_count == 0 or tool_result_count == 0:
            raise RuntimeError(
                "本次没有形成完整工具调用，不能视为验证成功。"
            )

        print("\n最终回答：")
        print(result["messages"][-1].content)


if __name__ == "__main__":
    asyncio.run(main())