import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI


# 当前文件位于 app/infrastructure/，向上定位项目根目录。
PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class ModelSettings:
    """当前聊天模型的配置。"""

    api_key: str = field(repr=False)
    base_url: str
    model_name: str
    timeout: float = 60
    max_retries: int = 1


def load_model_settings() -> ModelSettings:
    """读取并校验本地模型配置。"""
    load_dotenv(PROJECT_ROOT / ".env")

    values = {
        "LLM_API_KEY": os.getenv("LLM_API_KEY", "").strip(),
        "LLM_BASE_URL": os.getenv("LLM_BASE_URL", "").strip(),
        "LLM_MODEL": os.getenv("LLM_MODEL", "").strip(),
    }

    missing = [
        name
        for name, value in values.items()
        if not value
    ]

    if missing:
        raise ValueError(
            "缺少模型配置：" + "、".join(missing)
        )

    return ModelSettings(
        api_key=values["LLM_API_KEY"],
        base_url=values["LLM_BASE_URL"],
        model_name=values["LLM_MODEL"],
    )


def create_chat_model(settings: ModelSettings) -> ChatOpenAI:
    """创建 OpenAI 兼容聊天模型客户端。"""
    return ChatOpenAI(
        model=settings.model_name,
        api_key=settings.api_key,
        base_url=settings.base_url,
        timeout=settings.timeout,
        max_retries=settings.max_retries,
        max_tokens=3000,
        # 自建网关只提供Chat Completions，禁止根据模型或参数自动切换接口。
        use_responses_api=False,
    )
