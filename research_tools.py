from pathlib import Path

from langchain.tools import tool

from app.domain.courses import CourseQueryService
from app.infrastructure.course_repository import (
    CourseDataError,
    ExcelCourseRepository,
)

from app.domain.jobs import JobQueryService
from app.infrastructure.job_repository import (
    ExcelJobRepository,
    JobDataError,
)

from app.application.skill_gap import SkillGapAnalysisService

from app.workflows.coverage_workflow import CoverageWorkflow

PROJECT_ROOT = Path(__file__).resolve().parent

COURSE_FILE = (
    PROJECT_ROOT
    / "data"
    / "private"
    / "courses"
    / "苏州大学_课程技能匹配.xlsx"
)

repository = ExcelCourseRepository(COURSE_FILE)

course_service = CourseQueryService(
    repository=repository,
    school="苏州大学",
)

JOB_FILE = (
    PROJECT_ROOT
    / "data"
    / "private"
    / "jobs"
    / "统计.xlsx"
)

job_repository = ExcelJobRepository(JOB_FILE)
job_service = JobQueryService(job_repository)

skill_gap_service = SkillGapAnalysisService(
    job_repository=job_repository,
    course_repository=repository,
    school="苏州大学",
)

coverage_workflow = CoverageWorkflow(
    service=skill_gap_service,
)

@tool
def query_suda_courses(skill: str) -> dict:
    """查询苏州大学培养方案中覆盖指定技能关键词的课程。

    返回课程名称、原始学分及来源位置。
    解析课程技能列表，统一大小写和明确别名后精确匹配。
    查询结果描述培养方案覆盖，不代表学生已掌握。

    Args:
        skill: 技能关键词，例如 Python、机器学习、Docker。
    """
    try:
        return course_service.query(skill)
    except CourseDataError as exc:
        return {
            "status": "data_error",
            "message": str(exc),
        }

@tool
def query_job_requirements(
    title_keyword: str = "",
    category: str = "",
) -> dict:
    """查询历史岗位样本，并统计已有技能字段中的提及情况。

    职位标题按关键词做不区分大小写的字面包含匹配。
    岗位类别必须使用数据中的完整类别名称。
    两项至少提供一项，同时提供时需要同时满足。
    返回样本量、分维度技能统计和来源位置。

    Args:
        title_keyword: 职位标题关键词，例如“大模型”。
        category: 完整岗位类别名称；不明确时可以先留空。
    """
    try:
        return job_service.query(
            title_keyword=title_keyword,
            category=category,
        )
    except JobDataError as exc:
        return {
            "status": "data_error",
            "message": str(exc),
        }

@tool
def analyze_school_skill_coverage(
    school: str,
    title_keyword: str = "",
    category: str = "",
) -> dict:
    """执行岗位与培养方案覆盖对照流程。

    流程包含条件校验、覆盖分析和结果一致性检查。
    当前仅支持苏州大学。
    标题关键词和岗位类别至少提供一项。
    同时提供时，岗位必须同时满足两个条件。

    Args:
        school: 学校名称，目前必须为“苏州大学”。
        title_keyword: 职位标题关键词。
        category: 数据中的完整岗位类别名称。
    """
    try:
        return coverage_workflow.run(
            school=school,
            title_keyword=title_keyword,
            category=category,
        )
    except (JobDataError, CourseDataError) as exc:
        return {
            "status": "data_error",
            "message": str(exc),
        }

@tool
def get_job_detail(row: int) -> dict:
    """查看当前岗位数据文件中指定行的岗位原文。

    应使用岗位查询或课程对照结果提供的岗位来源行号。
    当前读取的是统计.xlsx，不用于读取课程文件。
    返回岗位名称、类别、完整描述和已有技能提取结果。

    Args:
        row: 岗位来源中的 Excel 行号，从2开始。
    """
    try:
        return job_service.get_detail(row=row)
    except JobDataError as exc:
        return {
            "status": "data_error",
            "message": str(exc),
        }