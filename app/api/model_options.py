"""根据本次请求选择平台或用户提供的聊天模型配置。"""

from typing import Literal

from fastapi import HTTPException

from app.infrastructure.model_client import (
    ModelSettings,
    load_model_settings,
)


ModelSource = Literal["platform", "byok"]

BYOK_BASE_URL = "https://api.moonshot.cn/v1"

BYOK_PROMPT_NOTE = """

【本次请求的工具范围】
本次使用用户自行提供的 Moonshot API Key。
岗位查询、课程查询、原文证据和课程覆盖分析仍可使用。
论文检索本次未启用，不得声称已检索研究论文。
不必在普通回答中重复介绍计费方式。
"""


def resolve_model_settings(
    source: ModelSource,
    model_name: str,
    user_api_key: str | None,
) -> ModelSettings:
    """只为当前请求创建配置，不修改环境变量。"""
    if source == "platform":
        return load_model_settings()

    api_key = (user_api_key or "").strip()

    if not api_key:
        raise HTTPException(
            status_code=400,
            detail="请先在模型设置中填写自己的 Moonshot API Key。",
        )

    if (
        not 10 <= len(api_key) <= 2048
        or not api_key.isascii()
        or any(character.isspace() for character in api_key)
    ):
        raise HTTPException(
            status_code=400,
            detail="API Key 格式异常，请重新复制完整密钥。",
        )

    model_name = model_name.strip()

    if not model_name:
        raise HTTPException(
            status_code=400,
            detail="请填写支持工具调用的 Moonshot 模型名称。",
        )

    return ModelSettings(
        api_key=api_key,
        base_url=BYOK_BASE_URL,
        model_name=model_name,
        timeout=60,
        max_retries=0,
    )