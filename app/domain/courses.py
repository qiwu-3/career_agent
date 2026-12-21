from dataclasses import dataclass
from math import isfinite
from typing import Protocol

from app.domain.skills import (
    normalize_skill,
    parse_skill_list,
)

@dataclass(frozen=True)
class Course:
    """课程记录及其来源定位。"""

    name: str
    credits: float | None
    skills: str
    source: str
    sheet: str
    row: int
    source_sha256: str = ""
    is_required: bool | None = None
    major: str = ""
    plan_version: str = ""
    course_code: str = ""
    course_category: str = ""
    mapping_status: str = ""
    pdf_page: int | None = None
    pdf_source: str = ""
    pdf_source_sha256: str = ""


class CourseRepository(Protocol):
    """业务层需要的数据访问能力。"""

    def list_courses(self) -> list[Course]:
        ...


class CourseQueryService:
    """课程覆盖查询业务。"""

    def __init__(
        self,
        repository: CourseRepository,
        school: str,
    ):
        self.repository = repository
        self.school = school

    def query(self, skill: str) -> dict:
        skill = skill.strip()

        if not skill:
            return {
                "status": "invalid_input",
                "message": "技能关键词不能为空。",
            }

        courses = self.repository.list_courses()

        skill_key, skill_name = normalize_skill(skill)

        matched = [
            course
            for course in courses
            if skill_key in parse_skill_list(course.skills)
        ]

        invalid_rows = [
            course.row
            for course in matched
            if course.credits is None
            or not isfinite(course.credits)
            or course.credits < 0
        ]

        if invalid_rows:
            return {
                "status": "invalid_credits",
                "message": "匹配课程存在缺失或无效学分。",
                "rows": invalid_rows,
            }

        return {
            "status": "success" if matched else "no_match",
            "school": self.school,
            "query": skill,
            "normalized_skill": skill_name,
            "match_method": "按技能列表解析，统一大小写和明确别名后精确匹配",
            "course_count": len(matched),
            "required_course_count": sum(
                course.is_required is True
                for course in matched
            ),
            "elective_course_count": sum(
                course.is_required is False
                for course in matched
            ),
            "unknown_nature_count": sum(
                course.is_required is None
                for course in matched
            ),
            "unmapped_course_count": sum(
                not parse_skill_list(course.skills)
                for course in courses
            ),
            "total_course_credits": sum(
                course.credits for course in matched
            ),
            "courses": [
                {
                    "course_code": course.course_code,
                    "name": course.name,
                    "credits": course.credits,
                    "skills": course.skills,
                    "is_required": course.is_required,
                    "course_nature": (
                        "必修"
                        if course.is_required is True
                        else "选修"
                        if course.is_required is False
                        else "未知"
                    ),
                    "major": course.major,
                    "plan_version": course.plan_version,
                    "mapping_status": course.mapping_status,
                    "evidence": {
                        "source": course.source,
                        "sheet": course.sheet,
                        "row": course.row,
                        "source_sha256": course.source_sha256,
                        "pdf_source": course.pdf_source,
                        "pdf_page": course.pdf_page,
                        "pdf_source_sha256": (
                            course.pdf_source_sha256
                        ),
                    },
                }
                for course in matched
            ],
            "limitations": [
                "合计为课程原始学分，未进行必选修加权。",
                "课程覆盖不代表学生已经修读或掌握。",
                "未匹配到记录不代表学校实际没有相关课程。",
            ],
        }