"""提供 Agent 工具，并管理 MCP 连接生命周期。"""

from contextlib import asynccontextmanager

from app.tools.jobs import (
    query_job_requirements,
    get_job_detail,
    query_undergraduate_jobs,
    list_job_filters,
)
from app.tools.curricula import (
    query_suda_courses,
    analyze_school_skill_coverage,
    get_course_skill_evidence,
    list_supported_curricula,
)
from app.tools.research import search_research_paper
from app.tools.careers import compare_career_directions


@asynccontextmanager
async def open_tools(mode: str):
    """根据模式提供本地工具或 MCP 工具。"""
    if mode == "local":
        yield [
            query_suda_courses,
            query_job_requirements,
            analyze_school_skill_coverage,
            get_job_detail,
            search_research_paper,
            get_course_skill_evidence,
            query_undergraduate_jobs,
            list_supported_curricula,
            list_job_filters,
            compare_career_directions,
        ]
        return

    if mode != "mcp":
        raise ValueError(f"不支持的工具模式：{mode}")

    from app.infrastructure.mcp_client import connect_career_tools

    async with connect_career_tools() as remote_tools:
        expected = {
            "query_courses",
            "query_jobs",
            "analyze_coverage",
            "list_supported_curricula",
            "list_job_filters",
            "query_undergraduate_jobs",
            "get_job_detail",
            "get_course_skill_evidence",
            "search_research_paper",
        }
        discovered = {tool.name for tool in remote_tools}
        missing = expected - discovered

        if missing:
            raise RuntimeError(
                "MCP 服务缺少必要工具："
                + "、".join(sorted(missing))
            )

        selected = [
            tool for tool in remote_tools
            if tool.name in expected
        ]

        yield [
            *selected,
        ]
