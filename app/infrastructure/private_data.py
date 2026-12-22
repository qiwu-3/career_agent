"""启动时从 Supabase 私有 Storage 下载业务数据。"""

import os
import re
from io import BytesIO
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

import httpx
import pandas as pd

from app.infrastructure.curriculum_registry import CURRICULA
from app.infrastructure.job_dataset import JOB_FILE


PROJECT_ROOT = Path(__file__).resolve().parents[2]

MAJOR_PREFIXES = {
    "人工智能": "ai",
    "数据科学与大数据技术": "data",
    "机器人工程": "jiqiren",
    "机械电子工程": "jixie",
}

COURSE_FILENAME = re.compile(
    r"^(ai|data|jiqiren|jixie)[_-](2024|2025|2026)_kecheng\.xlsx$"
)


async def download_private_data() -> None:
    """仅在显式开启时下载；失败则阻止服务带缺失数据启动。"""
    enabled = os.getenv(
        "DOWNLOAD_PRIVATE_DATA", ""
    ).strip().lower()

    if enabled != "true":
        return

    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    secret = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    auth_token = os.getenv(
        "SUPABASE_STORAGE_AUTH_TOKEN",
        "",
    ).strip()
    bucket = os.getenv("SUPABASE_STORAGE_BUCKET", "").strip()

    if not url or not secret or not auth_token or not bucket:
        raise RuntimeError("私有数据下载配置不完整。")

    storage_url = f"{url}/storage/v1"
    bucket_path = quote(bucket, safe="")

    async with httpx.AsyncClient(
        headers={
            "apikey": secret,
            "Authorization": f"Bearer {auth_token}",
        },
        timeout=httpx.Timeout(120.0, connect=15.0),
    ) as client:
        # 列出 courses 文件夹内的对象，兼容实际文件名。
        course_objects = {}
        offset = 0

        while True:
            response = await client.post(
                f"{storage_url}/object/list/{bucket_path}",
                json={
                    "prefix": "courses",
                    "limit": 100,
                    "offset": offset,
                },
            )

            if response.status_code != 200:
                try:
                    details = response.json()
                except ValueError:
                    details = {}

                message = (
                    details.get("message") or details.get("error")
                    if isinstance(details, dict)
                    else None
                )
                message = str(message or "服务未返回错误详情")
                message = message.replace(secret, "[REDACTED]")[:300]

                raise RuntimeError(
                    "读取云端课程列表失败，"
                    f"HTTP {response.status_code}：{message}"
                )

            items = response.json()
            if not isinstance(items, list):
                raise RuntimeError("云端课程列表格式异常。")

            for item in items:
                name = item.get("name", "")
                match = COURSE_FILENAME.fullmatch(name)

                if not match:
                    continue

                key = (match.group(1), match.group(2))
                if key in course_objects:
                    raise RuntimeError(
                        f"云端存在重复课程版本：{key}"
                    )

                course_objects[key] = f"courses/{name}"

            if len(items) < 100:
                break

            offset += len(items)

        downloads = [
            (
                "jobs/processed/merged_v1/outputs/"
                "merged_v1/jobs_merged.xlsx",
                JOB_FILE,
                False,
            ),
            (
                "documents/research_paper.docx",
                PROJECT_ROOT
                / "data/private/documents/research_paper.docx",
                False,
            ),
        ]

        for (major, year), config in CURRICULA.items():
            key = (MAJOR_PREFIXES[major], year)
            object_path = course_objects.get(key)

            if object_path is None:
                raise RuntimeError(
                    f"云端缺少课程匹配表：{major} {year}。"
                )

            downloads.append((object_path, config.path, True))

        for object_path, local_path, is_course in downloads:
            encoded_path = quote(object_path, safe="/")

            response = await client.get(
                f"{storage_url}/object/authenticated/"
                f"{bucket_path}/{encoded_path}"
            )

            if response.status_code != 200:
                raise RuntimeError(
                    f"下载 {object_path} 失败，"
                    f"HTTP {response.status_code}。"
                )

            content = response.content

            if not content:
                raise RuntimeError(
                    f"云端文件为空：{object_path}"
                )

            if is_course:
                columns = set(
                    pd.read_excel(
                        BytesIO(content),
                        sheet_name=0,
                        nrows=0,
                    ).columns
                )

                required = {
                    "课程名称",
                    "学分",
                    "技能关键词",
                    "是否必修",
                }

                if not required.issubset(columns):
                    raise RuntimeError(
                        f"{object_path} 不是所需的课程技能匹配表，"
                        "请检查云端文件内容及命名。"
                    )

            local_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            temporary_path = local_path.with_name(
                f".{local_path.name}.{uuid4().hex}.tmp"
            )

            try:
                temporary_path.write_bytes(content)
                temporary_path.replace(local_path)
            finally:
                temporary_path.unlink(missing_ok=True)