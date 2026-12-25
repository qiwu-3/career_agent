"""保存用户可见的历史问答。"""

import logging
import os

import httpx
from fastapi import HTTPException
from app.infrastructure.supabase_http import use_supabase_client

logger = logging.getLogger(__name__)


def _history_connection() -> tuple[str, dict[str, str]]:
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    token = os.getenv("SUPABASE_STORAGE_AUTH_TOKEN", "").strip()
    if not url or not key or not token:
        raise HTTPException(status_code=503, detail="历史会话服务尚未配置。")
    return url, {"apikey": key, "Authorization": f"Bearer {token}"}


def _response_json(response: httpx.Response):
    try:
        return response.json()
    except ValueError:
        raise HTTPException(
            status_code=502, detail="历史会话服务返回格式异常。"
        ) from None


async def _load_owned_conversation(client, url, headers, user_id, conversation_id):
    response = await client.get(
        f"{url}/rest/v1/chat_conversations",
        headers=headers,
        params={
            "select": "id,title,created_at,updated_at",
            "id": f"eq.{conversation_id}",
            "user_id": f"eq.{user_id}",
            "limit": 1,
        },
    )
    if response.status_code != 200:
        raise HTTPException(status_code=503, detail="读取会话目录失败。")
    rows = _response_json(response)
    if not isinstance(rows, list):
        raise HTTPException(status_code=502, detail="会话目录返回格式异常。")
    if not rows:
        raise HTTPException(
            status_code=404,
            detail="会话不存在、已删除或尚未保存，请开始新对话。",
        )
    if (
        len(rows) != 1
        or not isinstance(rows[0], dict)
        or rows[0].get("id") != conversation_id
        or not {"id", "title", "created_at", "updated_at"} <= rows[0].keys()
    ):
        raise HTTPException(status_code=502, detail="会话目录返回格式异常。")
    return rows[0]


async def ensure_conversation_exists(
    user_id: str,
    conversation_id: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> None:
    """签名有效还不够，续聊前必须确认会话仍属于用户且未删除。"""
    url, headers = _history_connection()
    try:
        async with use_supabase_client(client) as client:
            await _load_owned_conversation(
                client, url, headers, user_id, conversation_id
            )
    except httpx.RequestError:
        raise HTTPException(
            status_code=503, detail="暂时无法核验历史会话，请稍后再试。"
        ) from None


async def delete_conversation(
    user_id: str,
    conversation_id: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> bool:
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
        async with use_supabase_client(client) as client:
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
    *,
    client: httpx.AsyncClient | None = None,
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
        async with use_supabase_client(client) as client:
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
    *,
    client: httpx.AsyncClient | None = None,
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
        async with use_supabase_client(client) as client:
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
    *,
    client: httpx.AsyncClient | None = None,
) -> dict:
    """核验归属后，按消息ID分页读取，避免长会话被默认行数上限截断。"""
    url, headers = _history_connection()
    messages = []
    last_id = 0

    try:
        async with use_supabase_client(client) as client:
            conversation = await _load_owned_conversation(
                client, url, headers, user_id, conversation_id
            )
            while True:
                response = await client.get(
                    f"{url}/rest/v1/chat_messages",
                    headers=headers,
                    params={
                        "select": "id,role,content,created_at",
                        "conversation_id": f"eq.{conversation_id}",
                        "user_id": f"eq.{user_id}",
                        "id": f"gt.{last_id}",
                        "order": "id.asc",
                        "limit": 500,
                    },
                )
                if response.status_code != 200:
                    raise HTTPException(status_code=503, detail="读取会话消息失败。")
                page = _response_json(response)
                if not isinstance(page, list):
                    raise HTTPException(status_code=502, detail="会话消息返回格式异常。")
                if not page:
                    break
                for item in page:
                    if (
                        not isinstance(item, dict)
                        or type(item.get("id")) is not int
                        or item["id"] <= last_id
                        or item.get("role") not in {"user", "assistant"}
                        or not isinstance(item.get("content"), str)
                    ):
                        raise HTTPException(
                            status_code=502, detail="会话消息返回格式异常。"
                        )
                    messages.append(item)
                    last_id = item["id"]
    except httpx.RequestError:
        raise HTTPException(
            status_code=503, detail="暂时无法读取历史会话，请稍后重试。"
        ) from None

    return {"conversation": conversation, "messages": messages}
