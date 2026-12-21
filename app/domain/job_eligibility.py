import re
from dataclasses import dataclass
from typing import Literal


EligibilityStatus = Literal[
    "eligible",
    "ineligible",
    "needs_review",
]


@dataclass(frozen=True)
class RequirementCheck:
    status: EligibilityStatus
    reason: str


def clean_requirement(value: str) -> str:
    """清理空白和常见符号，不猜测招聘条件。"""
    return (
        re.sub(r"\s+", "", value)
        .replace("－", "-")
        .replace("—", "-")
        .replace("–", "-")
        .replace("～", "-")
        .replace("~", "-")
        .replace("年以上", "年及以上")
    )


def check_education(value: str) -> RequirementCheck:
    text = clean_requirement(value)

    accepted = {
        "不限",
        "学历不限",
        "本科",
        "本科及以上",
        "本科以上",
        "大学本科",
        "大学本科及以上",
        "大专",
        "大专及以上",
        "专科",
        "专科及以上",
        "高中",
        "高中及以上",
        "中专",
        "中专及以上",
    }

    rejected = {
        "硕士",
        "硕士及以上",
        "硕士以上",
        "硕士研究生",
        "硕士研究生及以上",
        "博士",
        "博士及以上",
        "博士研究生",
    }

    if text in accepted:
        return RequirementCheck(
            "eligible",
            "学历字段允许本科层次申请。",
        )

    if text in rejected:
        return RequirementCheck(
            "ineligible",
            "最低学历要求高于本科。",
        )

    return RequirementCheck(
        "needs_review",
        "学历字段缺失或未被当前规则明确识别。",
    )


def check_experience(value: str) -> RequirementCheck:
    text = clean_requirement(value)

    accepted = {
        "不限",
        "经验不限",
        "应届",
        "应届生",
        "应届毕业生",
        "无经验",
        "无需经验",
        "无需工作经验",
        "无工作经验",
        "0年",
    }

    if text in accepted:
        return RequirementCheck(
            "eligible",
            "经验字段明确接受应届生或不限制经验。",
        )

    # 只解析完整的年限字段。
    # “3年经验优先”等复杂表述不直接作为硬性门槛。
    match = re.fullmatch(
        r"(\d+)(?:-(\d+))?年(?:及以上)?",
        text,
    )

    if match:
        minimum = int(match.group(1))
        maximum_text = match.group(2)

        if maximum_text is not None:
            maximum = int(maximum_text)

            if maximum < minimum:
                return RequirementCheck(
                    "needs_review",
                    "经验年限区间无效，需要核查。",
                )

        if minimum > 1:
            return RequirementCheck(
                "ineligible",
                "最低工作经验超过1年，不纳入应届生默认推荐。",
            )

        return RequirementCheck(
            "needs_review",
            "存在年限要求，需要确认是否接受应届生。",
        )

    return RequirementCheck(
        "needs_review",
        "经验字段缺失或存在复杂表述，需要核查原文。",
    )


def assess_undergraduate_eligibility(
    *,
    education_text: str,
    experience_text: str,
) -> dict:
    """本科应届生学历与经验字段初筛。"""

    education = check_education(education_text)
    experience = check_experience(experience_text)

    statuses = {
        education.status,
        experience.status,
    }

    if "ineligible" in statuses:
        status = "ineligible"
    elif "needs_review" in statuses:
        status = "needs_review"
    else:
        status = "eligible"

    return {
        "status": status,
        "target_group": "本科应届生",
        "rule_version": "undergraduate-entry-v1",
        "education": {
            "raw": education_text,
            "status": education.status,
            "reason": education.reason,
        },
        "experience": {
            "raw": experience_text,
            "status": experience.status,
            "reason": experience.reason,
        },
        "limitations": [
            "仅检查结构化学历与经验字段。",
            "未核验岗位描述是否存在补充或冲突条件。",
            "未检查专业、毕业时间、证书等其他要求。",
            "初筛符合不代表满足全部招聘条件。",
        ],
    }