from pathlib import Path

import pandas as pd

from app.domain.courses import Course


class CourseDataError(Exception):
    """课程数据读取或格式异常。"""


class ExcelCourseRepository:
    """从 Excel 第一张工作表读取课程。"""

    def __init__(self, file_path: Path):
        self.file_path = file_path

    def list_courses(self) -> list[Course]:
        if not self.file_path.is_file():
            raise CourseDataError(
                f"课程文件不存在：{self.file_path.name}"
            )

        try:
            with pd.ExcelFile(self.file_path) as workbook:
                sheet_name = workbook.sheet_names[0]
                df = pd.read_excel(
                    workbook,
                    sheet_name=sheet_name,
                )
        except Exception as exc:
            raise CourseDataError(
                f"读取课程文件失败，错误类型："
                f"{type(exc).__name__}"
            ) from exc

        required = {"课程名称", "学分", "技能关键词"}
        missing = required - set(df.columns)

        if missing:
            raise CourseDataError(
                "课程文件缺少列：" + "、".join(sorted(missing))
            )

        credits = pd.to_numeric(df["学分"], errors="coerce")
        courses = []

        # 第一行为表头，因此数据从 Excel 第 2 行开始。
        for position, (_, row) in enumerate(
            df.iterrows(),
            start=2,
        ):
            credit = credits.iloc[position - 2]

            courses.append(
                Course(
                    name=(
                        ""
                        if pd.isna(row["课程名称"])
                        else str(row["课程名称"])
                    ),
                    credits=(
                        None if pd.isna(credit) else float(credit)
                    ),
                    skills=(
                        ""
                        if pd.isna(row["技能关键词"])
                        else str(row["技能关键词"])
                    ),
                    source=self.file_path.name,
                    sheet=sheet_name,
                    row=position,
                )
            )

        return courses