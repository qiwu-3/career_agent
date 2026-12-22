"""将论文向量索引备份到 Supabase 私有 Storage。"""

import json
import os
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

import httpx


def _request(
    method: str,
    index_path: Path,
    content: bytes | None = None,
):
    enabled = os.getenv(
        "PERSIST_RAG_INDEX", ""
    ).strip().lower()

    if enabled != "true":
        return None

    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    token = os.getenv(
        "SUPABASE_STORAGE_AUTH_TOKEN", ""
    ).strip()
    bucket = os.getenv("SUPABASE_STORAGE_BUCKET", "").strip()

    if not url or not key or not token or not bucket:
        raise RuntimeError("论文索引持久化配置不完整。")

    bucket = quote(bucket, safe="")
    filename = quote(index_path.name, safe="")

    if method == "GET":
        endpoint = (
            f"{url}/storage/v1/object/authenticated/"
            f"{bucket}/rag_indexes/{filename}"
        )
    else:
        endpoint = (
            f"{url}/storage/v1/object/"
            f"{bucket}/rag_indexes/{filename}"
        )

    try:
        with httpx.Client(
            timeout=httpx.Timeout(120.0, connect=15.0),
            headers={
                "apikey": key,
                "Authorization": f"Bearer {token}",
            },
        ) as client:
            return client.request(
                method,
                endpoint,
                content=content,
                headers={
                    "Content-Type": "application/json",
                    "x-upsert": "true",
                },
            )
    except httpx.RequestError:
        raise RuntimeError(
            "无法连接论文索引存储，请稍后重试。"
        ) from None


def restore_index(index_path: Path) -> bool:
    """恢复指定版本索引；云端不存在时返回 False。"""
    response = _request("GET", index_path)

    if response is None:
        return False

    # 部分 Storage 版本将对象不存在包装为 HTTP 400。
    try:
        details = response.json()
    except ValueError:
        details = None

    missing_object = (
        response.status_code in (400, 404)
        and isinstance(details, dict)
        and str(details.get("message", "")).casefold()
        == "object not found"
    )

    if missing_object:
        return False

    if response.status_code != 200:
        raise RuntimeError(
            "恢复论文索引失败，"
            f"HTTP {response.status_code}。"
        )

    if not isinstance(details, dict):
        raise RuntimeError("云端论文索引不是有效的 JSON 对象。")

    index_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = index_path.with_name(
        f".{index_path.name}.{uuid4().hex}.tmp"
    )

    try:
        temporary_path.write_bytes(response.content)
        temporary_path.replace(index_path)
    finally:
        temporary_path.unlink(missing_ok=True)

    return True


def persist_index(index_path: Path) -> None:
    """上传索引；失败时保留本地文件供后续重试。"""
    enabled = os.getenv(
        "PERSIST_RAG_INDEX", ""
    ).strip().lower()

    if enabled != "true":
        return

    response = _request(
        "POST",
        index_path,
        content=index_path.read_bytes(),
    )

    if response.status_code not in (200, 201):
        raise RuntimeError(
            "保存论文索引失败，"
            f"HTTP {response.status_code}。"
        )