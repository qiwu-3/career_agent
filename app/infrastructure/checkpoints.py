"""管理本地 SQLite 和云端 PostgreSQL 会话检查点。"""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver


PROJECT_ROOT = Path(__file__).resolve().parents[2]


@asynccontextmanager
async def open_checkpointer():
    database_url = os.getenv(
        "CHECKPOINT_DATABASE_URL",
        "",
    ).strip()

    # 未配置云端数据库时，继续使用本地 SQLite。
    if not database_url:
        runtime_dir = PROJECT_ROOT / "runtime"
        runtime_dir.mkdir(parents=True, exist_ok=True)

        async with AsyncSqliteSaver.from_conn_string(
            str(runtime_dir / "checkpoints.sqlite")
        ) as checkpointer:
            yield checkpointer

        return

    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import AsyncConnectionPool

    async def configure_connection(connection):
        # 每条新连接都必须设置，避免检查点表写入 public。
        await connection.execute(
            "SET search_path TO agent_checkpoints"
        )

    async with AsyncConnectionPool(
        conninfo=database_url,
        name="agent-checkpoints",
        min_size=1,
        max_size=3,
        timeout=5,
        max_waiting=6,
        max_idle=300,
        open=False,
        kwargs={
            "autocommit": True,
            "prepare_threshold": None,
            "row_factory": dict_row,
            "connect_timeout": 10,
        },
        configure=configure_connection,
        check=AsyncConnectionPool.check_connection,
    ) as pool:
        # 启动时确认至少有一条可用连接。
        await pool.wait(timeout=20)

        async with pool.connection() as connection:
            await connection.execute(
                "CREATE SCHEMA IF NOT EXISTS agent_checkpoints"
            )
            await connection.execute(
                "REVOKE ALL ON SCHEMA agent_checkpoints "
                "FROM PUBLIC, anon, authenticated"
            )

        # 传入连接池，由检查点组件按需借用、归还连接。
        checkpointer = AsyncPostgresSaver(pool)

        await checkpointer.setup()

        yield checkpointer