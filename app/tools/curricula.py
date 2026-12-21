"""课程查询、岗位课程对照和课程技能证据工具。"""

from langchain.tools import tool

from app.bootstrap import job_repository
from app.application.curriculum_services import (
    build_course_query_service,
    build_coverage_workflow,
)
from app.infrastructure.course_repository import (
    CourseDataError,
)
from app.infrastructure.course_evidence_repository import (
    ExcelCourseEvidenceRepository,
)
from app.infrastructure.curriculum_registry import (
    CURRICULA,
    get_curriculum,
)
from app.infrastructure.job_repository import JobDataError

def curriculum_options() -> list[dict]:
    return [
        {
            "major": config.major,
            "version": config.version,
        }
        for config in CURRICULA.values()
    ]

@tool
def list_supported_curricula() -> dict:
    """查询已登记的专业和入学年级。

    用户询问支持哪些专业、年级，或需要了解可查询范围时使用。
    返回注册配置，不代表所有文件已通过数据质量核验。
    """
    return {
        "status": "success",
        "school": "苏州大学",
        "curricula": curriculum_options(),
    }

@tool
def query_suda_courses(
    skill: str,
    major: str = "",
    version: str = "",
) -> dict:
    """查询苏州大学指定专业培养方案的课程技能覆盖。

    必须明确专业，不得默认使用人工智能专业。
    当前支持未来科学与工程学院四个专业的
    2024级、2025级和2026级培养方案。
    必须明确专业和入学年级，不能自行默认。
    返回课程、必选修属性和来源。

    Args:
        skill: 技能关键词，例如Python。
        major: 完整专业名称。
        version: 入学年级，例如2024或2025；不明确时留空。
    """
    if not major.strip():
        return {
            "status": "needs_major",
            "message": "请先明确专业，不能默认使用AI专业数据。",
            "available_curricula": curriculum_options(),
        }

    if not version.strip():
        return {
        "status": "needs_version",
        "message": (
            "请明确入学年级，例如2024级或2025级，"
            "不能默认使用2024级培养方案。"
        ),
        "available_curricula": curriculum_options(),
        }

    try:
        config, service = build_course_query_service(
            major=major,
            version=version,
        )
    except ValueError as exc:
        return {
            "status": "unsupported_curriculum",
            "message": str(exc),
            "available_curricula": curriculum_options(),
        }

    try:
        result = service.query(skill)
    except CourseDataError as exc:
        return {
            "status": "data_error",
            "message": str(exc),
        }

    return {
        **result,
        "major": config.major,
        "plan_version": config.version,
        "mapping_note": config.mapping_note,
    }

@tool
def analyze_school_skill_coverage(
    school: str,
    title_keyword: str = "",
    category: str = "",
    major: str = "",
    version: str = "",
    city: str = "",
    eligibility_status: str = "",
) -> dict:
    """对照苏州大学指定专业培养方案与目标岗位技能。

    必须明确专业，标题关键词和岗位类别至少提供一项。
    区分必修课程覆盖、仅选修覆盖和未找到覆盖依据。
    不评价学生个人能力。

    Args:
        school: 学校名称，当前必须为苏州大学。
        title_keyword: 职位标题关键词。
        category: 数据中的完整岗位类别名称。
        major: 完整专业名称。
        version: 入学年级，例如2024或2025；不明确时留空。
        city: 工作城市。
        eligibility_status: 学历经验字段初筛条件。
            eligible表示初筛符合，needs_review表示待核查，
            ineligible表示明确不符，留空表示不限制。
    """
    if school.strip() != "苏州大学":
        return {
            "status": "unsupported_school",
            "message": "当前仅支持苏州大学。",
        }

    if not major.strip():
        return {
            "status": "needs_major",
            "message": "请先明确需要分析的专业。",
            "available_curricula": curriculum_options(),
        }

    if not version.strip():
        return {
        "status": "needs_version",
        "message": (
            "请明确入学年级，例如2024级或2025级，"
            "不能默认使用2024级培养方案。"
        ),
        "available_curricula": curriculum_options(),
        }
    
    try:            
        config, workflow = build_coverage_workflow(
            major=major,
            version=version,
            job_repository=job_repository,
        )
    except ValueError as exc:
        return {
            "status": "unsupported_curriculum",
            "message": str(exc),
            "available_curricula": curriculum_options(),
        }

    try:
        result = workflow.run(
            school="苏州大学",
            title_keyword=title_keyword,
            category=category,
            city=city,
            eligibility_status=eligibility_status,
        )
    except (JobDataError, CourseDataError) as exc:
        return {
            "status": "data_error",
            "message": str(exc),
        }

    return {
        **result,
        "major": config.major,
        "plan_version": config.version,
        "mapping_note": config.mapping_note,
    }

@tool
def get_course_skill_evidence(
    skill: str,
    major: str = "",
    version: str = "",
    course_code: str = "",
) -> dict:
    """查看课程涉及某项技能的原文依据。

    必须明确专业和入学年级。
    用户追问课程技能的来源、理由或大纲原文时使用。
    返回证据类型、原文、来源文件和位置。
    课程名称依据不能描述成教学大纲明确教授。

    Args:
        skill: 技能名称，例如PyTorch。
        major: 完整专业名称。
        version: 入学年级，例如2024或2025。
        course_code: 可选的课程代码，例如ARIN2006。
    """
    if not major.strip():
        return {
            "status": "needs_major",
            "message": "请先明确专业。",
            "available_curricula": curriculum_options(),
        }

    if not version.strip():
        return {
            "status": "needs_version",
            "message": "请先明确入学年级。",
            "available_curricula": curriculum_options(),
        }

    try:
        config = get_curriculum(
            major=major,
            version=version,
        )
    except ValueError as exc:
        return {
            "status": "unsupported_curriculum",
            "message": str(exc),
            "available_curricula": curriculum_options(),
        }

    repository = ExcelCourseEvidenceRepository(
        config.path
    )

    try:
        result = repository.query(
            skill=skill,
            major=config.major,
            course_code=course_code.strip(),
        )
    except CourseDataError as exc:
        return {
            "status": "data_error",
            "message": str(exc),
        }

    return {
        **result,
        "major": config.major,
        "plan_version": config.version,
        "mapping_note": config.mapping_note,
    }
