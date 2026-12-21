from app.application.skill_gap import SkillGapAnalysisService
from app.domain.courses import CourseQueryService
from app.domain.jobs import JobRepository
from app.infrastructure.course_repository import (
    ExcelCourseRepository,
)
from app.infrastructure.curriculum_registry import (
    get_curriculum,
)
from app.workflows.coverage_workflow import CoverageWorkflow


def build_curriculum_services(
    *,
    major: str,
    version: str,
    job_repository: JobRepository,
):
    """根据专业注册配置创建服务，不自动回退到AI专业。"""

    config = get_curriculum(
        major=major,
        version=version,
    )

    repository = ExcelCourseRepository(
        file_path=config.path,
        major=config.major,
        plan_version=config.version,
    )

    course_service = CourseQueryService(
        repository=repository,
        school="苏州大学",
    )

    analysis_service = SkillGapAnalysisService(
        job_repository=job_repository,
        course_repository=repository,
        school="苏州大学",
    )

    workflow = CoverageWorkflow(
        service=analysis_service,
    )

    return config, course_service, workflow