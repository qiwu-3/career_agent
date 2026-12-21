import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


PROJECT_ROOT = Path(__file__).resolve().parents[1]


async def main():
    parameters = StdioServerParameters(
        command=sys.executable,
        args=[
            "-m",
            "app.mcp.server",
        ],
        cwd=str(PROJECT_ROOT),
    )

    async with stdio_client(parameters) as (
        read_stream,
        write_stream,
    ):
        async with ClientSession(
            read_stream,
            write_stream,
        ) as session:
            await session.initialize()

            tools = await session.list_tools()

            print("发现的MCP工具：")

            for item in tools.tools:
                print(f"- {item.name}")

            print("\n调用课程查询工具：")

            result = await session.call_tool(
                "query_courses",
                arguments={
                    "skill": "Python",
                },
            )

            print(
                json.dumps(
                    result.model_dump(
                        mode="json",
                        by_alias=True,
                        exclude_none=True,
                    ),
                    ensure_ascii=False,
                    indent=2,
                )
            )


if __name__ == "__main__":
    asyncio.run(main())