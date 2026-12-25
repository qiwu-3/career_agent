"""按专业、年级装配课程查询和覆盖分析服务。"""

from app.application.course_queries import (
    CourseQueryService,
)
from app.application.skill_gap import (
    SkillGapAnalysisService,
)
from app.domain.jobs import JobRepository
from app.infrastructure.course_repository import (
    ExcelCourseRepository,
)
from app.infrastructure.curriculum_registry import (
    get_curriculum,
)
from app.workflows.coverage_workflow import (
    CoverageWorkflow,
)


def _build_course_repository(
    *,
    major: str,
    version: str,
):
    """创建指定专业、年级的课程数据访问对象。"""

    config = get_curriculum(
        major=major,
        version=version,
    )

    repository = ExcelCourseRepository(
        file_path=config.path,
        major=config.major,
        plan_version=config.version,
    )

    return config, repository


def build_course_query_service(
    *,
    major: str,
    version: str,
):
    """只创建课程查询所需对象。"""

    config, repository = _build_course_repository(
        major=major,
        version=version,
    )

    service = CourseQueryService(
        repository=repository,
        school="苏州大学",
    )

    return config, service


def build_coverage_workflow(
    *,
    major: str,
    version: str,
    job_repository: JobRepository,
):
    """创建岗位与课程覆盖分析流程。"""

    config, repository = _build_course_repository(
        major=major,
        version=version,
    )

    service = SkillGapAnalysisService(
        job_repository=job_repository,
        course_repository=repository,
        school="苏州大学",
    )

    workflow = CoverageWorkflow(
        service=service,
    )

    return config, workflow

def build_career_comparison_service(
    *,
    major: str,
    version: str,
    job_repository: JobRepository,
):
    """按明确专业和入学年级创建职业方向对比服务。"""
    from app.application.career_coverage import (
        CareerCoverageService,
    )

    config, repository = _build_course_repository(
        major=major,
        version=version,
    )

    service = CareerCoverageService(
        job_repository=job_repository,
        course_repository=repository,
        major=config.major,
        version=config.version,
    )

    return config, service