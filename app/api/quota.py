"""按用户扣减每日聊天额度。"""

import os
import logging
import re

import httpx
from fastapi import HTTPException
from app.infrastructure.supabase_http import use_supabase_client

DAILY_CHAT_LIMIT = 10
logger = logging.getLogger(__name__)

async def consume_chat_quota(
    user_id: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> int:
    """扣减一次额度，返回当天已使用次数。"""
    base_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    api_key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    auth_token = os.getenv(
        "SUPABASE_STORAGE_AUTH_TOKEN",
        "",
    ).strip()

    if not base_url or not api_key or not auth_token:
        raise HTTPException(
            status_code=503,
            detail="额度服务尚未配置。",
        )

    try:
        async with use_supabase_client(client) as client:
            response = await client.post(
                f"{base_url}/rest/v1/rpc/consume_chat_quota",
                headers={
                    "apikey": api_key,
                    "Authorization": f"Bearer {auth_token}",
                    "Content-Type": "application/json",
                },
                json={"p_user_id": user_id},
            )
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=503,
            detail="额度服务暂时不可用。",
        ) from exc

    if response.status_code not in (200, 201):
        error_code = "unknown"

        try:
            result = response.json()
            code = (
                result.get("code")
                if isinstance(result, dict)
                else None
            )

            if (
                isinstance(code, str)
                and re.fullmatch(r"[A-Za-z0-9_]{1,32}", code)
            ):
                error_code = code

        except ValueError:
            pass

        logger.error(
            "额度服务调用失败：HTTP %s，code=%s",
            response.status_code,
            error_code,
        )

        raise HTTPException(
            status_code=503,
            detail="额度服务调用失败。",
        )

    try:
        used_count = response.json()
    except ValueError as exc:
        raise HTTPException(
            status_code=503,
            detail="额度服务返回格式异常。",
        ) from exc

    if used_count is None or used_count == []:
        raise HTTPException(
            status_code=429,
            detail="今日使用次数已达到上限，请明天再试。",
        )

    if isinstance(used_count, list) and len(used_count) == 1:
        used_count = used_count[0]

    if type(used_count) is not int or not 1 <= used_count <= DAILY_CHAT_LIMIT:
        raise HTTPException(
            status_code=503,
            detail="额度服务返回无效结果。",
        )

    return used_count
