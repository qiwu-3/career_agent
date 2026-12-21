from dataclasses import dataclass
from typing import Protocol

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
