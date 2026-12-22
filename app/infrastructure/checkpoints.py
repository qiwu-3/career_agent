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

    if not database_url:
        runtime_dir = PROJECT_ROOT / "runtime"
        runtime_dir.mkdir(parents=True, exist_ok=True)

        async with AsyncSqliteSaver.from_conn_string(
            str(runtime_dir / "checkpoints.sqlite")
        ) as checkpointer:
            yield checkpointer

        return

    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from psycopg import AsyncConnection
    from psycopg.rows import dict_row

    async with await AsyncConnection.connect(
        database_url,
        autocommit=True,
        prepare_threshold=None,
        row_factory=dict_row,
        connect_timeout=15,
    ) as connection:
        # 使用独立 schema，避免会话表出现在默认 public 中。
        await connection.execute(
            "CREATE SCHEMA IF NOT EXISTS agent_checkpoints"
        )
        await connection.execute(
            "REVOKE ALL ON SCHEMA agent_checkpoints "
            "FROM PUBLIC, anon, authenticated"
        )
        await connection.execute(
            "SET search_path TO agent_checkpoints"
        )

        checkpointer = AsyncPostgresSaver(connection)

        # 初始化库所需的检查点表及迁移。
        await checkpointer.setup()

        yield checkpointer