"""通过 Supabase 验证用户的登录凭证。"""

import os
from pathlib import Path

import httpx
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from app.infrastructure.supabase_http import use_supabase_client

bearer = HTTPBearer(auto_error=False)
PROJECT_ROOT = Path(__file__).resolve().parents[2]


async def get_current_user_id(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> str:
    """验证访问令牌，返回 Supabase 用户 ID。"""
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="请先登录。",
            headers={"WWW-Authenticate": "Bearer"},
        )

    load_dotenv(PROJECT_ROOT / ".env")

    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()

    if not url or not key:
        raise HTTPException(
            status_code=503,
            detail="登录服务尚未配置。",
        )

    try:
        async with use_supabase_client(
            request.app.state.supabase_http
        ) as client:
            response = await client.get(
                f"{url}/auth/v1/user",
                headers={
                    "apikey": key,
                    "Authorization": f"Bearer {credentials.credentials}",
                },
            )
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=503,
            detail="暂时无法连接登录服务，请稍后重试。",
        ) from exc

    if response.status_code in (401, 403):
        raise HTTPException(
            status_code=401,
            detail="登录已失效，请重新登录。",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if response.status_code != 200:
        raise HTTPException(
            status_code=503,
            detail="登录服务暂不可用。",
        )

    try:
        user_id = response.json().get("id")
    except (ValueError, AttributeError) as exc:
        raise HTTPException(
            status_code=502,
            detail="登录服务返回格式异常。",
        ) from exc

    if not isinstance(user_id, str) or not user_id:
        raise HTTPException(
            status_code=502,
            detail="登录服务未返回有效用户身份。",
        )

    request.state.user_id = user_id
    return user_id