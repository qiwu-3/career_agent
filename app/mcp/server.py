from mcp.server.fastmcp import FastMCP

from app.tools.jobs import query_job_requirements

from app.tools.curricula import (
    analyze_school_skill_coverage,
    query_suda_courses,
)


server = FastMCP("career-agent")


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

def main():
    server.run(transport="stdio")


if __name__ == "__main__":
    main()