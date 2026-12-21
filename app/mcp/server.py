from mcp.server.fastmcp import FastMCP

from app.tools.curricula import (
    analyze_school_skill_coverage,
    query_suda_courses,
    list_supported_curricula as list_supported_curricula_tool,
    get_course_skill_evidence as get_course_skill_evidence_tool,
)

from app.tools.jobs import (
    query_job_requirements,
    list_job_filters as list_job_filters_tool,
    query_undergraduate_jobs as query_undergraduate_jobs_tool,
    get_job_detail as get_job_detail_tool,
)

from app.tools.research import (
    search_research_paper as search_research_paper_tool,
)

server = FastMCP("career-agent")

@server.tool()
def list_supported_curricula() -> dict:
    """列出已登记的苏州大学专业和入学年级。"""
    return list_supported_curricula_tool.invoke({})


@server.tool()
def list_job_filters() -> dict:
    """列出当前历史岗位样本中的类别和工作城市。"""
    return list_job_filters_tool.invoke({})

@server.tool()
def query_courses(
    skill: str,
    major: str = "",
    version: str = "",
) -> dict:
    """查询苏州大学明确专业的课程覆盖，专业不能省略。"""
    return query_suda_courses.invoke({
        "skill": skill,
        "major": major,
        "version": version,
    })


@server.tool()
def query_jobs(
    title_keyword: str = "",
    category: str = "",
    city: str = "",
    eligibility_status: str = "",
) -> dict:
    """查询历史岗位样本中的技能要求。

    标题关键词和类别至少提供一项。
    同时提供时，岗位必须同时满足两个条件。
    类别使用数据中的完整名称。
    """
    return query_job_requirements.invoke({
        "title_keyword": title_keyword,
        "category": category,
        "city": city,
        "eligibility_status": eligibility_status,
    })


@server.tool()
def analyze_coverage(
    school: str,
    title_keyword: str = "",
    category: str = "",
    major: str = "",
    version: str = "",
    city: str = "",
    eligibility_status: str = "",
) -> dict:
    """对照苏州大学指定专业的课程与岗位技能覆盖。"""
    return analyze_school_skill_coverage.invoke({
        "school": school,
        "title_keyword": title_keyword,
        "category": category,
        "major": major,
        "version": version,
        "city": city,
        "eligibility_status": eligibility_status,
    })

@server.tool()
def query_undergraduate_jobs(
    title_keyword: str = "",
    category: str = "",
    city: str = "",
    limit_per_group: int = 5,
) -> dict:
    """按学历和经验字段初筛分组查询历史岗位。"""
    return query_undergraduate_jobs_tool.invoke({
        "title_keyword": title_keyword,
        "category": category,
        "city": city,
        "limit_per_group": limit_per_group,
    })


@server.tool()
def get_job_detail(
    row: int,
    source: str = "",
    source_sha256: str = "",
) -> dict:
    """根据当前查询的来源信息核查岗位原文。"""
    return get_job_detail_tool.invoke({
        "row": row,
        "source": source,
        "source_sha256": source_sha256,
    })


@server.tool()
def get_course_skill_evidence(
    skill: str,
    major: str = "",
    version: str = "",
    course_code: str = "",
) -> dict:
    """查询指定专业和年级的课程技能证据。"""
    return get_course_skill_evidence_tool.invoke({
        "skill": skill,
        "major": major,
        "version": version,
        "course_code": course_code,
    })


@server.tool()
def search_research_paper(question: str) -> dict:
    """检索项目研究文档中的相关证据片段。"""
    return search_research_paper_tool.invoke({
        "question": question,
    })

def main():
    server.run(transport="stdio")


if __name__ == "__main__":
    main()