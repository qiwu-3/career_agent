import re


# 左边是可能出现的写法，右边是统一展示名称。
# 所有左侧键都使用小写。
SKILL_ALIASES = {
    "python": "Python",
    "java": "Java",
    "javascript": "JavaScript",
    "c": "C",
    "c语言": "C",
    "c++": "C++",
    "cpp": "C++",
    "pytorch": "PyTorch",
    "tensorflow": "TensorFlow",
    "scikit-learn": "Scikit-learn",
    "sklearn": "Scikit-learn",
    "kubernetes": "Kubernetes",
    "k8s": "Kubernetes",
    "docker": "Docker",
    "linux": "Linux",
    "sql": "SQL",
    "go": "Go",
    "golang": "Go",
}


def normalize_skill(value: str) -> tuple[str, str]:
    """返回技能的比较键和展示名称。"""

    # 清理首尾空白，并将连续空白合并为一个空格。
    cleaned = " ".join(value.split())

    if not cleaned:
        return "", ""

    key = cleaned.casefold()
    display_name = SKILL_ALIASES.get(key, cleaned)

    return display_name.casefold(), display_name


def parse_skill_list(text: str) -> dict[str, str]:
    """解析技能列表，并按标准化后的比较键去重。"""

    result = {}

    for item in re.split(r"[、,，;；|\n]+", text):
        key, display_name = normalize_skill(item)

        if key:
            result.setdefault(key, display_name)

    return result