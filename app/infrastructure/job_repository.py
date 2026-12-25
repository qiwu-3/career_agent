from pathlib import Path
import hashlib
from io import BytesIO
import pandas as pd

from app.domain.jobs import Job

from app.domain.skill_validation import (
    RULE_VERSION,
    validate_extracted_skills,
)
from app.infrastructure.file_cache import cached_file_records


# 业务维度名称与 Excel 列名之间的对应关系。
SKILL_COLUMNS = {
    "编程语言": "技能_B2_编程语言",
    "AI框架与工具": "技能_B3_AI框架与工具",
    "前沿技术跟进": "技能_C1_前沿技术跟进",
    "算法设计能力": "技能_C3_算法设计能力",
    "工程化与部署": "技能_D3_工程化与部署",
    "综合项目开发": "技能_D4_综合项目开发",
}
OPTIONAL_SKILL_COLUMNS = {
    "数学基础": "技能_B1_数学基础",
    "机械与机器人技能": "技能_E1_机械与机器人技能",
    "电子与控制技能": "技能_E2_电子与控制技能",
}

class JobDataError(Exception):
    """岗位数据读取或格式异常。"""


def cell_text(value) -> str:
    """将单元格转换成文字，空值转换为空字符串。"""
    if pd.isna(value):
        return ""
    return str(value).strip()


class ExcelJobRepository:
    """读取岗位 Excel 第一张工作表。"""

    def __init__(self, file_path: Path):
        self.file_path = file_path

    @cached_file_records(
        namespace="jobs",
        error_type=JobDataError,
    )
    def list_jobs(self) -> list[Job]:
        if not self.file_path.is_file():
            raise JobDataError(
                f"岗位文件不存在：{self.file_path.name}"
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
            raise JobDataError(
                "读取岗位文件失败，错误类型："
                f"{type(exc).__name__}"
            ) from exc

        required = {
            "职位标题",
            "职位描述",
            "AI岗位类别名称",
        } | set(SKILL_COLUMNS.values())

        missing = required - set(df.columns)

        if missing:
            raise JobDataError(
                "岗位文件缺少列："
                + "、".join(sorted(missing))
            )

        jobs = []

        for position, (_, record) in enumerate(
            df.iterrows(),
            start=2,
        ):
            title = cell_text(record["职位标题"])

            # 没有职位名称时，无法可靠展示和引用该记录。
            if not title:
                raise JobDataError(
                    f"岗位文件第 {position} 行缺少职位标题。"
                )

            original_skills = {
                dimension: cell_text(record[column])
                for dimension, column in SKILL_COLUMNS.items()
            }

            original_skills.update({
                dimension: cell_text(
                    record.get(column, "")
                )
                for dimension, column
                in OPTIONAL_SKILL_COLUMNS.items()
                if column in df.columns
            })

            description = cell_text(record["职位描述"])

            skills, excluded_skills = validate_extracted_skills(
                fields=original_skills,
                original_text=f"{title}\n{description}",
            )

            jobs.append(
                Job(
                                        city=cell_text(
                        record.get("工作城市", "")
                    ),
                    location=cell_text(
                        record.get("工作地点", "")
                    ),
                    company_name=cell_text(
                        record.get("公司名称", "")
                    ),
                    company_size=cell_text(
                        record.get("公司规模", "")
                    ),
                    employer_type=cell_text(
                        record.get("单位类型", "")
                    ),
                    salary_text=cell_text(
                        record.get("薪资", "")
                    ),
                    education_text=cell_text(
                        record.get("学历要求", "")
                    ),
                    experience_text=cell_text(
                        record.get("经验要求", "")
                    ),
                    detail_url=cell_text(
                        record.get("职位详情链接", "")
                    ),
                    collected_at=cell_text(
                        record.get("数据采集时间", "")
                    ),
                    title=title,
                    category=cell_text(
                        record["AI岗位类别名称"]
                    ),
                    description=description,
                    skills=skills,
                    source=self.file_path.name,
                    sheet=sheet_name,
                    row=position,
                    original_skills=original_skills,
                    excluded_skills=excluded_skills,
                    skill_rule_version=RULE_VERSION,
                    source_sha256=source_sha256,
                )
            )

        return jobs