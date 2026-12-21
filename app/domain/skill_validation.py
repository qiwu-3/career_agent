import re

from app.domain.skills import normalize_skill


RULE_VERSION = "short-token-boundary-v1"

SHORT_SKILL_PATTERNS = {
    "r": re.compile(
        r"(?<![A-Za-z0-9_])R(?![A-Za-z0-9_])",
        re.IGNORECASE,
    ),
    "c": re.compile(
        r"(?<![A-Za-z0-9_])C(?![A-Za-z0-9_+#])",
        re.IGNORECASE,
    ),
    "pr": re.compile(
        r"(?<![A-Za-z0-9_])PR(?![A-Za-z0-9_])",
        re.IGNORECASE,
    ),
}


def validate_extracted_skills(
    fields: dict[str, str],
    original_text: str,
) -> tuple[dict[str, str], dict[str, list[str]]]:
    """校验已有提取结果中的特定短词。

    只排除没有基本文字边界支持的 R、C、PR。
    不重新提取技能，不判断要求强度。
    """
    cleaned_fields = {}
    excluded_fields = {}

    for dimension, text in fields.items():
        accepted = {}
        excluded = []

        for raw_skill in re.split(r"[、,，;；|\n]+", text):
            key, name = normalize_skill(raw_skill)

            if not key:
                continue

            pattern = SHORT_SKILL_PATTERNS.get(key)

            if pattern is not None and not pattern.search(
                original_text
            ):
                excluded.append(name)
                continue

            accepted.setdefault(key, name)

        cleaned_fields[dimension] = "、".join(
            accepted.values()
        )

        if excluded:
            excluded_fields[dimension] = sorted(set(excluded))

    return cleaned_fields, excluded_fields