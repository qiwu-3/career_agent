from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


class Evidence(BaseModel):
    """岗位或课程来源的基本结构。"""

    # 保留岗位标题、课程名称等其他证据字段。
    model_config = ConfigDict(extra="allow", strict=True)

    source: str = Field(min_length=1)
    sheet: str = Field(min_length=1)
    row: int = Field(ge=2)
    source_sha256: str = ""


class SkillCoverageItem(BaseModel):
    """一项岗位技能的课程覆盖情况。"""

    model_config = ConfigDict(extra="allow", strict=True)

    skill: str = Field(min_length=1)

    job_count: int = Field(gt=0)
    mention_rate: float = Field(
        ge=0,
        le=1,
        allow_inf_nan=False,
    )

    coverage_status: Literal[
        "evidence_found",
        "no_evidence_found",
    ]

    supporting_course_count: int = Field(ge=0)
    required_course_count: int = Field(ge=0)
    elective_course_count: int = Field(ge=0)
    unknown_nature_count: int = Field(ge=0)
    coverage_basis: Literal[
        "required_course", "elective_only", "nature_unconfirmed", "no_evidence_found"
    ]

    job_evidence: list[Evidence] = Field(min_length=1)
    course_evidence: list[Evidence]

    @model_validator(mode="after")
    def check_course_evidence(self):
        if self.supporting_course_count != (
            self.required_course_count
            + self.elective_course_count
            + self.unknown_nature_count
        ):
            raise ValueError("必修、选修和属性未知的数量与课程总数不一致。")

        expected_basis = (
            "required_course" if self.required_course_count
            else "nature_unconfirmed" if self.unknown_nature_count
            else "elective_only" if self.elective_course_count
            else "no_evidence_found"
        )
        if self.coverage_basis != expected_basis:
            raise ValueError("课程覆盖依据与必选修计数不一致。")

        if len(self.job_evidence) > self.job_count:
            raise ValueError("岗位证据数量超过提及该技能的岗位数。")

        if self.supporting_course_count < len(
            self.course_evidence
        ):
            raise ValueError("课程证据数量超过对应课程总数。")

        if self.coverage_status == "evidence_found":
            if (
                self.supporting_course_count == 0
                or not self.course_evidence
            ):
                raise ValueError("标记有覆盖，但缺少课程证据。")

        elif (
            self.supporting_course_count != 0
            or self.course_evidence
        ):
            raise ValueError("标记未找到覆盖，但存在课程证据。")

        return self


class SkillCoverageGroup(BaseModel):
    """报告中的一个技能分组。"""

    model_config = ConfigDict(extra="allow", strict=True)

    total: int = Field(ge=0)
    items: list[SkillCoverageItem]
    truncated: bool

    @model_validator(mode="after")
    def check_size(self):
        if len(self.items) > self.total:
            raise ValueError("展示技能数量超过该组总数。")

        if self.truncated != (len(self.items) < self.total):
            raise ValueError("截断标记与技能数量不一致。")

        return self


class CoverageReport(BaseModel):
    """成功的培养方案覆盖分析报告。"""

    # 保留已有 data_quality、data_snapshots 等信息。
    model_config = ConfigDict(extra="allow", strict=True)

    status: Literal["success"]
    school: str = Field(min_length=1)
    filters: dict

    sample_count: int = Field(gt=0)
    unique_skill_count: int = Field(gt=0)

    with_course_evidence: SkillCoverageGroup
    without_course_evidence: SkillCoverageGroup

    limitations: list[str]

    @model_validator(mode="after")
    def check_consistency(self):
        total = (
            self.with_course_evidence.total
            + self.without_course_evidence.total
        )

        if total != self.unique_skill_count:
            raise ValueError("技能分组总数与技能总数不一致。")

        groups = (
            (
                self.with_course_evidence,
                "evidence_found",
            ),
            (
                self.without_course_evidence,
                "no_evidence_found",
            ),
        )

        seen_skills = set()

        for group, expected_status in groups:
            for item in group.items:
                key = item.skill.casefold()

                if key in seen_skills:
                    raise ValueError("展示结果包含重复技能。")

                seen_skills.add(key)

                if item.coverage_status != expected_status:
                    raise ValueError("技能状态与所属分组不一致。")

                if item.job_count > self.sample_count:
                    raise ValueError("技能提及岗位数超过样本数。")

                expected_rate = round(
                    item.job_count / self.sample_count,
                    4,
                )

                if abs(item.mention_rate - expected_rate) > 0.000001:
                    raise ValueError("技能提及比例与计数不一致。")

        return self
