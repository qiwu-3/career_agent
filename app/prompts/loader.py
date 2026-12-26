from dataclasses import dataclass
from pathlib import Path


TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"

# 显式登记可使用的模板及版本。
PROMPT_REGISTRY = {
    ("career_assistant", "1.0"): "career_assistant_v1.txt",
    ("career_assistant", "2.0"): "career_assistant_v2.txt",
    ("career_assistant", "3.0"): "career_assistant_v3.txt",
}


@dataclass(frozen=True)
class PromptTemplate:
    """加载完成的提示词及其版本信息。"""

    name: str
    version: str
    content: str


def load_prompt(
    name: str = "career_assistant",
    version: str = "2.0",
) -> PromptTemplate:
    """加载已登记的提示词模板。"""

    filename = PROMPT_REGISTRY.get((name, version))

    if filename is None:
        raise ValueError(
            f"未登记的Prompt：{name}，版本：{version}"
        )

    path = TEMPLATE_DIR / filename

    try:
        content = path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise RuntimeError(
            f"无法读取Prompt模板：{filename}"
        ) from exc

    if not content:
        raise ValueError(
            f"Prompt模板内容为空：{filename}"
        )

    return PromptTemplate(
        name=name,
        version=version,
        content=content,
    )