"""基于技能词典和统一注册表提取岗位技能。"""

import re

from app.domain.skill_registry import (
    get_skill_registry,
)
from job_data_pipeline.text import (
    normalized,
    key,
)

def term_pattern(term):
    escaped=re.escape(normalized(term))
    if re.search(r'[A-Za-z]',term):
        return re.compile(r'(?<![A-Za-z0-9_])'+escaped+r'(?![A-Za-z0-9_+#])',re.I)
    return re.compile(escaped,re.I)

class SkillExtractor:

    def __init__(self, keywords, config):
        self.registry = get_skill_registry()

        excluded = {
            key(item)
            for item in config[
                "ambiguous_skills_excluded"
            ]
        }

        self.entries = {}

        for dimension, terms in keywords.items():
            entries = []
            seen = set()

            for term in terms:
                if key(term) in excluded:
                    continue

                identity = self.registry.resolve(term)

                # 当前维度已经收录该技能时，
                # 同时识别它在注册表中的明确别名。
                spellings = self.registry.names_for(term)

                for spelling in spellings:
                    if key(spelling) in excluded:
                        continue

                    entry_key = (
                        spelling.casefold(),
                        identity.skill_id,
                    )

                    if entry_key in seen:
                        continue

                    seen.add(entry_key)

                    entries.append((
                        spelling,
                        identity,
                        term_pattern(spelling),
                    ))

            self.entries[dimension] = entries

    def extract(self, title, description):
        text = (
            normalized(title)
            + "\n"
            + normalized(description)
        )

        fields = {}
        evidence = []

        for dimension, entries in self.entries.items():
            candidates = []

            for term, identity, pattern in entries:
                for match in pattern.finditer(text):
                    candidates.append((
                        match.start(),
                        match.end(),
                        identity,
                        term,
                    ))

            accepted = []
            names = {}

            for start, end, identity, term in sorted(
                candidates,
                key=lambda item: (
                    -(item[1] - item[0]),
                    item[0],
                    item[2].skill_id,
                ),
            ):
                if any(
                    start >= previous_start
                    and end <= previous_end
                    for previous_start, previous_end
                    in accepted
                ):
                    continue

                accepted.append((start, end))

                if identity.skill_id in names:
                    continue

                names[identity.skill_id] = identity.name

                evidence.append({
                    "维度": dimension,
                    "技能编号": identity.skill_id,
                    "技能名称": identity.name,
                    "技能类别": identity.category,
                    "是否正式登记": identity.registered,
                    "注册表版本": self.registry.version,
                    "命中词": term,
                    "原文命中": text[start:end],
                    "起始位置": start,
                    "结束位置": end,
                    "原文片段": text[
                        max(0, start - 65):
                        min(len(text), end + 100)
                    ],
                    "文本口径": (
                        "NFKC规范化标题+换行+描述；"
                        "仅字面提及，不判断要求强度"
                    ),
                })

            fields["技能_" + dimension] = "、".join(
                sorted(
                    names.values(),
                    key=str.casefold,
                )
            )

        return fields, evidence