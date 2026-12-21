import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


REGISTRY_PATH = (
    Path(__file__).resolve().parents[1]
    / "resources"
    / "skill_registry.json"
)


def clean_skill_text(value: str) -> str:
    """统一全半角及空白，不删除C++等名称中的符号。"""
    normalized = unicodedata.normalize(
        "NFKC",
        value,
    )

    return " ".join(normalized.split())


def lookup_key(value: str) -> str:
    return clean_skill_text(value).casefold()


@dataclass(frozen=True)
class SkillIdentity:
    skill_id: str
    name: str
    category: str
    registered: bool


class SkillRegistry:

    def __init__(self, data: dict):
        self.version = data["version"]
        self.by_id = {}
        self.by_alias = {}

        for record in data["skills"]:
            skill_id = record["skill_id"].strip()
            name = clean_skill_text(record["name"])

            if not re.fullmatch(
                r"[a-z0-9][a-z0-9_.+#-]*",
                skill_id,
            ):
                raise ValueError(
                    f"无效技能编号：{skill_id}"
                )

            if skill_id in self.by_id:
                raise ValueError(
                    f"技能编号重复：{skill_id}"
                )

            identity = SkillIdentity(
                skill_id=skill_id,
                name=name,
                category=record["category"],
                registered=True,
            )

            if not name:
                raise ValueError(
                    f"{skill_id}的标准名称为空。"
                )

            self.by_id[skill_id] = identity

            names = [
                name,
                *record.get("aliases", []),
            ]

            for alias in names:
                key = lookup_key(alias)

                if not key:
                    raise ValueError(
                        f"{skill_id}存在空别名。"
                    )

                previous = self.by_alias.get(key)

                if (
                    previous is not None
                    and previous.skill_id != skill_id
                ):
                    raise ValueError(
                        f"别名冲突：{alias}同时属于"
                        f"{previous.skill_id}和{skill_id}"
                    )

                self.by_alias[key] = identity

        # 未注册技能暂时沿用的ASCII编号，
        # 不得被其他已登记技能占用。
        for alias, identity in self.by_alias.items():
            if not re.fullmatch(
                r"[a-z0-9][a-z0-9_.+#-]*",
                alias,
            ):
                continue

            other = self.by_id.get(alias)

            if (
                other is not None
                and other.skill_id != identity.skill_id
            ):
                raise ValueError(
                    f"名称与技能编号冲突：{alias}"
                )

    def resolve(self, value: str) -> SkillIdentity:
        key = lookup_key(value)

        if not key:
            return SkillIdentity(
                skill_id="",
                name="",
                category="",
                registered=False,
            )

        identity = self.by_alias.get(key)

        if identity is not None:
            return identity

        # 词典还有大量未正式登记的技能。
        # 不丢弃它们，也不猜测与其他技能同义。
        if re.fullmatch(
            r"[a-z0-9][a-z0-9_.+#-]*",
            key,
        ):
            provisional_id = key
        else:
            provisional_id = "unregistered_" + (
                hashlib.sha256(
                    key.encode("utf-8")
                ).hexdigest()[:24]
            )

        return SkillIdentity(
            skill_id=provisional_id,
            name=clean_skill_text(value),
            category="未登记",
            registered=False,
        )

    def names_for(self, value: str) -> list[str]:
        """获得一个技能的全部已登记匹配写法。"""
        identity = self.resolve(value)

        if not identity.registered:
            return [clean_skill_text(value)]

        result = {
            identity.name,
            *[
                alias
                for alias, target in self.by_alias.items()
                if target.skill_id == identity.skill_id
            ],
        }

        return sorted(result)


@lru_cache(maxsize=1)
def get_skill_registry() -> SkillRegistry:
    data = json.loads(
        REGISTRY_PATH.read_text(
            encoding="utf-8-sig"
        )
    )

    return SkillRegistry(data)
