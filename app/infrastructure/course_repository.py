import hashlib
from io import BytesIO
from pathlib import Path

import pandas as pd

from app.domain.courses import Course
from app.infrastructure.file_cache import cached_file_records

class CourseDataError(Exception):
    """课程数据读取或格式异常。"""


def cell_text(value) -> str:
    if pd.isna(value):
        return ""
    return str(value).strip()


class ExcelCourseRepository:
    """读取课程表，并保留专业、必选修和来源信息。"""

    def __init__(
        self,
        file_path: Path,
        major: str = "",
        plan_version: str = "",
    ):
        self.file_path = file_path
        self.major = major
        self.plan_version = plan_version

    @cached_file_records(
        namespace="courses",
        error_type=CourseDataError,
        context_fields=("major", "plan_version"),
    )
    def list_courses(self) -> list[Course]:
        if not self.file_path.is_file():
            raise CourseDataError(
                f"课程文件不存在：{self.file_path.name}"
            )

        try:
            file_bytes = self.file_path.read_bytes()
            source_sha256 = hashlib.sha256(
                file_bytes
            ).hexdigest()

            with pd.ExcelFile(BytesIO(file_bytes)) as workbook:
                sheet_name = workbook.sheet_names[0]
                df = pd.read_excel(
                    workbook,
                    sheet_name=sheet_name,
                )
        except Exception as exc:
            raise CourseDataError(
                "读取课程文件失败，错误类型："
                f"{type(exc).__name__}"
            ) from exc

        required_columns = {
            "课程名称",
            "学分",
            "技能关键词",
            "是否必修",
        }

        missing = required_columns - set(df.columns)

        if missing:
            raise CourseDataError(
                "课程文件缺少列："
                + "、".join(sorted(missing))
            )

        credits = pd.to_numeric(
            df["学分"],
            errors="coerce",
        )

        required_flags = pd.to_numeric(
            df["是否必修"],
            errors="coerce",
        )

        if not required_flags.isin([0, 1]).all():
            raise CourseDataError(
                "是否必修列只能填写0或1，不能留空。"
            )

        courses = []

        for position, (_, record) in enumerate(
            df.iterrows(),
            start=2,
        ):
            index = position - 2

            record_major = cell_text(
                record.get("专业", "")
            )

            record_version = cell_text(
                record.get("培养方案版本", "")
            )

            if (
                self.major
                and record_major
                and record_major != self.major
            ):
                raise CourseDataError(
                    f"第{position}行专业与注册配置不一致。"
                )

            # Excel可能将2024读取为数字。
            if record_version.endswith(".0"):
                record_version = record_version[:-2]

            if (
                self.plan_version
                and record_version
                and record_version != self.plan_version
            ):
                raise CourseDataError(
                    f"第{position}行培养方案版本与配置不一致。"
                )

            raw_page = record.get("PDF页码")
            pdf_page = None

            if pd.notna(raw_page) and cell_text(raw_page):
                try:
                    page_number = float(raw_page)
                except (TypeError, ValueError) as exc:
                    raise CourseDataError(
                        f"第{position}行PDF页码不是有效数字。"
                    ) from exc

                if (
                    not page_number.is_integer()
                    or page_number < 1
                ):
                    raise CourseDataError(
                        f"第{position}行PDF页码必须为正整数。"
                    )

                pdf_page = int(page_number)

            credit = credits.iloc[index]

            courses.append(
                Course(
                    name=cell_text(record["课程名称"]),
                    credits=(
                        None
                        if pd.isna(credit)
                        else float(credit)
                    ),
                    skills=cell_text(record["技能关键词"]),
                    source=self.file_path.name,
                    sheet=sheet_name,
                    row=position,
                    source_sha256=source_sha256,
                    is_required=bool(
                        required_flags.iloc[index]
                    ),
                    major=self.major or record_major,
                    plan_version=(
                        self.plan_version or record_version
                    ),
                    course_code=cell_text(
                        record.get("课程代码", "")
                    ),
                    course_category=cell_text(
                        record.get("课程类别", "")
                    ),
                    mapping_status=cell_text(
                        record.get("映射状态", "")
                    ),
                    pdf_page=pdf_page,
                    pdf_source=cell_text(
                        record.get("来源文件", "")
                    ),
                    pdf_source_sha256=cell_text(
                        record.get("来源SHA256", "")
                    ),
                )
            )

        return courses