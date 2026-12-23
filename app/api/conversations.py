"""保存用户可见的历史问答。"""

import logging
import os

import httpx


logger = logging.getLogger(__name__)


async def save_chat_turn(
    user_id: str,
    conversation_id: str,
    message: str,
    answer: str,
) -> bool:
    """原子保存一轮问答，返回是否确认保存成功。"""
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    token = os.getenv(
        "SUPABASE_STORAGE_AUTH_TOKEN", ""
    ).strip()

    if not url or not key or not token:
        logger.error("历史记录服务配置不完整")
        return False

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{url}/rest/v1/rpc/save_chat_turn",
                headers={
                    "apikey": key,
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json={
                    "p_user_id": user_id,
                    "p_conversation_id": conversation_id,
                    "p_message": message,
                    "p_answer": answer,
                },
            )
    except httpx.RequestError as exc:
        logger.error(
            "历史记录保存请求失败：%s",
            type(exc).__name__,
        )
        return False

    if not response.is_success:
        logger.error(
            "历史记录保存失败：HTTP %s",
            response.status_code,
        )
        return False

    return True