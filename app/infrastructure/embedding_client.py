import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import OpenAIEmbeddings


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def create_embedding_model() -> OpenAIEmbeddings:
    """创建OpenAI兼容的文本向量客户端。"""

    load_dotenv(PROJECT_ROOT / ".env")

    config = {
        name: os.getenv(name, "").strip()
        for name in (
            "EMBEDDING_API_KEY",
            "EMBEDDING_BASE_URL",
            "EMBEDDING_MODEL",
        )
    }

    missing = [
        name
        for name, value in config.items()
        if not value
    ]

    if missing:
        raise ValueError(
            "缺少Embedding配置：" + "、".join(missing)
        )

    return OpenAIEmbeddings(
        api_key=config["EMBEDDING_API_KEY"],
        base_url=config["EMBEDDING_BASE_URL"],
        model=config["EMBEDDING_MODEL"],
        request_timeout=60,
        max_retries=1,
        chunk_size=10,
        check_embedding_ctx_length=False,
    )
    