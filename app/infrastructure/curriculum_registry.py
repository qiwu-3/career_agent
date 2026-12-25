import re
import unicodedata

from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
COURSE_DIR = PROJECT_ROOT / "data" / "private" / "courses"


@dataclass(frozen=True)
class CurriculumConfig:
    """一个专业、一个版本对应的课程数据配置。"""

    major: str
    version: str
    filename: str
    mapping_note: str

    @property
    def path(self) -> Path:
        return COURSE_DIR / self.filename


CURRICULA = {
    ("人工智能", "2024"): CurriculumConfig(
        major="人工智能",
        version="2024",
        filename="苏州大学_课程技能匹配.xlsx",
        mapping_note=(
            "2024培养方案；同代码课程参考教学大纲核验，其余保留课程名保守映射。"
            "大纲跨年份/专业适用性待确认；候选不计入默认查询。"
        ),
    ),
    ("数据科学与大数据技术", "2024"): CurriculumConfig(
        major="数据科学与大数据技术",
        version="2024",
        filename=(
            "苏州大学_数据科学与大数据技术"
            "_2024_课程技能匹配.xlsx"
        ),
        mapping_note=(
            "2024培养方案；同代码课程参考教学大纲核验，其余保留课程名保守映射。"
            "大纲跨年份/专业适用性待确认；候选不计入默认查询。"
        ),
    ),
    ("机器人工程", "2024"): CurriculumConfig(
        major="机器人工程",
        version="2024",
        filename="苏州大学_机器人工程_2024_课程技能匹配.xlsx",
        mapping_note=(
            "2024培养方案；同代码课程参考教学大纲核验，其余保留课程名保守映射。"
            "大纲跨年份/专业适用性待确认；候选不计入默认查询。"
        ),
    ),
    ("机械电子工程", "2024"): CurriculumConfig(
        major="机械电子工程",
        version="2024",
        filename="苏州大学_机械电子工程_2024_课程技能匹配.xlsx",
        mapping_note=(
            "2024培养方案；同代码课程参考教学大纲核验，其余保留课程名保守映射。"
            "大纲跨年份/专业适用性待确认；候选不计入默认查询。"
        ),
    ),
}

# 2025级四个专业的培养方案。
for major in (
    "人工智能",
    "数据科学与大数据技术",
    "机器人工程",
    "机械电子工程",
):
    CURRICULA[(major, "2025")] = CurriculumConfig(
        major=major,
        version="2025",
        filename=(
            f"苏州大学_{major}_2025_课程技能匹配.xlsx"
        ),
        mapping_note=(
            "适用于2025级学生。"
            "课程、学分和必选修属性来自2025级培养方案；"
            "技能依据包括同代码历史教学大纲参考"
            "及课程名称保守映射。"
            "历史大纲对本届的适用性仍需确认。"
        ),
    )

# 2026级四个专业的培养方案。
for major in (
    "人工智能",
    "数据科学与大数据技术",
    "机器人工程",
    "机械电子工程",
):
    CURRICULA[(major, "2026")] = CurriculumConfig(
        major=major,
        version="2026",
        filename=f"苏州大学_{major}_2026_课程技能匹配.xlsx",
        mapping_note=(
            "2026级课程资料。"
            "技能映射依据和教学大纲适用性以工作簿中的证据说明为准；"
            "课程覆盖不代表学生已经掌握。"
        ),
    )

# 只登记明确的简称，不使用包含匹配或模糊猜测。
MAJOR_ALIASES = {
    "大数据": "数据科学与大数据技术",
    "大数据技术": "数据科学与大数据技术",
    "ai": "人工智能",
    "机器人":"机器人工程",
    "机电": "机械电子工程",
    "机器": "机器人工程",
    "AI": "人工智能",
    "数科": "数据科学与大数据技术",
    "数据": "数据科学与大数据技术",
    "数据科学":"数据科学与大数据技术",
}


def normalize_major(value: str) -> str:
    text = unicodedata.normalize("NFKC", value)
    text = re.sub(r"\s+", "", text)

    # “人工智能专业”“大数据专业”去除表述后缀。
    if text.endswith("专业"):
        text = text[:-2]

    return MAJOR_ALIASES.get(text.casefold(), text)


def normalize_plan_version(value: str) -> str:
    text = unicodedata.normalize("NFKC", value)
    text = re.sub(r"\s+", "", text)

    match = re.fullmatch(
        r"(20\d{2})(?:级|年入学)?",
        text,
    )

    return match.group(1) if match else text


def get_curriculum(
    major: str,
    version: str = "",
) -> CurriculumConfig:
    """规范明确简称和入学年级，只返回实际登记的培养方案。"""
    normalized_major = normalize_major(major)
    normalized_version = normalize_plan_version(version)

    if not normalized_major:
        raise ValueError("请明确专业。")

    if not normalized_version:
        raise ValueError("请明确入学年级，不默认使用其他年级。")

    key = (normalized_major, normalized_version)

    if key not in CURRICULA:
        available = "、".join(
            f"{name}（{year}）"
            for name, year in CURRICULA
        )

        raise ValueError(
            f"未支持的专业或版本：{key}。"
            f"可用配置：{available}"
        )

    return CURRICULA[key]