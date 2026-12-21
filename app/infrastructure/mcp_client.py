import sys
from contextlib import asynccontextmanager
from pathlib import Path

from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools


PROJECT_ROOT = Path(__file__).resolve().parents[2]


@asynccontextmanager
async def connect_career_tools():
    """连接本项目MCP服务，并在连接期间提供工具。"""

    client = MultiServerMCPClient({
        "career": {
            "transport": "stdio",
            "command": sys.executable,
            "args": [
                "-m",
                "app.mcp.server",
            ],
            "cwd": str(PROJECT_ROOT),
        }
    })

    async with client.session("career") as session:
        tools = await load_mcp_tools(session)

        yield tools