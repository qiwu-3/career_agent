import re

from app.domain.skill_registry import (
    get_skill_registry,
)


def normalize_skill(value: str) -> tuple[str, str]:
    """返回技能编号与标准展示名称。"""

    identity = get_skill_registry().resolve(value)

    return identity.skill_id, identity.name


def parse_skill_list(text: str) -> dict[str, str]:
    """解析技能列表，并按技能编号去重。"""

    result = {}

    for item in re.split(
        r"[、,，;；|\n]+",
        text,
    ):
        skill_id, name = normalize_skill(item)

        if skill_id:
            result.setdefault(skill_id, name)

    return result