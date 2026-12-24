"""保存用户可见的历史问答。"""

import logging
import os

import httpx
from fastapi import HTTPException


logger = logging.getLogger(__name__)


async def delete_conversation(user_id: str, conversation_id: str) -> bool:
    """删除当前用户的一条会话及其续聊检查点。"""
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    token = os.getenv("SUPABASE_STORAGE_AUTH_TOKEN", "").strip()

    if not url or not key or not token:
        raise HTTPException(
            status_code=503,
            detail="历史会话服务尚未配置。",
        )

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{url}/rest/v1/rpc/delete_chat_conversation",
                headers={
                    "apikey": key,
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json={
                    "p_user_id": user_id,
                    "p_conversation_id": conversation_id,
                },
            )
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=503,
            detail="暂时无法删除历史对话，请稍后重试。",
        ) from exc

    if response.status_code != 200:
        logger.error(
            "删除历史会话失败：HTTP %s",
            response.status_code,
        )
        raise HTTPException(
            status_code=503,
            detail="删除历史对话失败。",
        )

    try:
        deleted = response.json()
    except ValueError as exc:
        raise HTTPException(
            status_code=502,
            detail="历史会话服务返回格式异常。",
        ) from exc

    if not isinstance(deleted, bool):
        raise HTTPException(
            status_code=502,
            detail="历史会话服务返回格式异常。",
        )

    return deleted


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

async def list_conversations(
    user_id: str,
    limit: int = 20,
    offset: int = 0,
) -> dict:
    """只查询已验证用户自己的会话目录。"""
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    token = os.getenv(
        "SUPABASE_STORAGE_AUTH_TOKEN", ""
    ).strip()

    if not url or not key or not token:
        raise HTTPException(
            status_code=503,
            detail="历史会话服务尚未配置。",
        )

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{url}/rest/v1/chat_conversations",
                headers={
                    "apikey": key,
                    "Authorization": f"Bearer {token}",
                },
                params={
                    "select": "id,title,created_at,updated_at",
                    "user_id": f"eq.{user_id}",
                    "order": "updated_at.desc,id.desc",
                    "limit": limit + 1,
                    "offset": offset,
                },
            )
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=503,
            detail="暂时无法读取历史会话，请稍后重试。",
        ) from exc

    if response.status_code != 200:
        logger.error(
            "读取历史会话失败：HTTP %s",
            response.status_code,
        )
        raise HTTPException(
            status_code=503,
            detail="读取历史会话失败。",
        )

    try:
        rows = response.json()
    except ValueError as exc:
        raise HTTPException(
            status_code=502,
            detail="历史会话服务返回格式异常。",
        ) from exc

    if (
        not isinstance(rows, list)
        or any(
            not isinstance(row, dict)
            or not {"id", "title", "created_at", "updated_at"} <= row.keys()
            for row in rows
        )
    ):
        raise HTTPException(
            status_code=502,
            detail="历史会话服务返回格式异常。",
        )

    has_more = len(rows) > limit

    return {
        "items": rows[:limit],
        "has_more": has_more,
        "next_offset": offset + limit if has_more else None,
    }

async def get_conversation_messages(
    user_id: str,
    conversation_id: str,
) -> dict:
    """读取当前用户指定会话的全部消息。"""
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    token = os.getenv(
        "SUPABASE_STORAGE_AUTH_TOKEN",
        "",
    ).strip()

    if not url or not key or not token:
        raise HTTPException(
            status_code=503,
            detail="历史会话服务尚未配置。",
        )

    headers = {
        "apikey": key,
        "Authorization": f"Bearer {token}",
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            conversation_response = await client.get(
                f"{url}/rest/v1/chat_conversations",
                headers=headers,
                params={
                    "select": "id,title,created_at,updated_at",
                    "id": f"eq.{conversation_id}",
                    "user_id": f"eq.{user_id}",
                    "limit": 1,
                },
            )

            if conversation_response.status_code != 200:
                raise HTTPException(
                    status_code=503,
                    detail="读取会话目录失败。",
                )

            conversations = conversation_response.json()

            if not isinstance(conversations, list):
                raise HTTPException(
                    status_code=502,
                    detail="会话目录返回格式异常。",
                )

            if not conversations:
                raise HTTPException(
                    status_code=404,
                    detail="没有找到属于当前用户的会话。",
                )

            messages_response = await client.get(
                f"{url}/rest/v1/chat_messages",
                headers=headers,
                params={
                    "select": "id,role,content,created_at",
                    "conversation_id": f"eq.{conversation_id}",
                    "user_id": f"eq.{user_id}",
                    "order": "id.asc",
                },
            )

            if messages_response.status_code != 200:
                raise HTTPException(
                    status_code=503,
                    detail="读取会话消息失败。",
                )

            messages = messages_response.json()

    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=503,
            detail="暂时无法读取历史会话，请稍后重试。",
        ) from exc

    if (
        not isinstance(messages, list)
        or any(
            not isinstance(item, dict)
            or item.get("role") not in {"user", "assistant"}
            or not isinstance(item.get("content"), str)
            for item in messages
        )
    ):
        raise HTTPException(
            status_code=502,
            detail="会话消息返回格式异常。",
        )

    return {
        "conversation": conversations[0],
        "messages": messages,
    }
