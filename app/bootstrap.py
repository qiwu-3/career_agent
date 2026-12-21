"""创建供工具共同使用的岗位服务。"""
import os
from functools import lru_cache
from pathlib import Path

from app.application.job_opportunities import (
    JobOpportunityService,
)
from app.application.job_queries import (
    JobQueryService,
)
from app.infrastructure.job_dataset import JOB_FILE
from app.infrastructure.job_repository import (
    ExcelJobRepository,
)


job_repository = ExcelJobRepository(JOB_FILE)

job_service = JobQueryService(
    repository=job_repository,
)

job_opportunity_service = JobOpportunityService(
    repository=job_repository,
)

@lru_cache(maxsize=1)
def get_document_retrieval():
    """首次检索时创建服务，成功后在当前进程内复用。"""

    # 延迟导入，普通岗位查询不需要初始化RAG组件。
    from app.application.document_chunking import (
        DocumentChunkingService,
    )
    from app.application.document_retrieval import (
        DocumentRetrievalService,
    )
    from app.infrastructure.document_repository import (
        DocxDocumentRepository,
    )
    from app.infrastructure.embedding_client import (
        create_embedding_model,
    )

    project_root = Path(__file__).resolve().parents[1]

    document_path = (
        project_root
        / "data"
        / "private"
        / "documents"
        / "research_paper.docx"
    )

    sections = DocxDocumentRepository(
        document_path
    ).load_sections()

    chunks = DocumentChunkingService().split(sections)

    embeddings = create_embedding_model()

    retrieval = DocumentRetrievalService(
        embeddings=embeddings,
    )

    embedding_identity = {
        "base_url": os.getenv(
            "EMBEDDING_BASE_URL", ""
        ).strip().rstrip("/"),
        "model": os.getenv(
            "EMBEDDING_MODEL", ""
        ).strip(),
        "revision": "1",
    }

    retrieval.build_or_load(
        chunks=chunks,
        cache_dir=project_root / "runtime" / "rag_indexes",
        embedding_identity=embedding_identity,
    )

    return retrieval