"""复用 Supabase HTTP 连接，凭证按请求传入。"""

from contextlib import asynccontextmanager

import httpx


def create_supabase_client():
    return httpx.AsyncClient(
        timeout=httpx.Timeout(
            10.0,
            connect=5.0,
            pool=2.0,
        ),
        limits=httpx.Limits(
            max_connections=16,
            max_keepalive_connections=8,
            keepalive_expiry=30.0,
        ),
        follow_redirects=False,
    )


@asynccontextmanager
async def use_supabase_client(client=None):
    if client is not None:
        yield client
        return

    # 兼容独立调用和现有离线测试。
    async with create_supabase_client() as temporary:
        yield temporary