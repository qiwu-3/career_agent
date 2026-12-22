import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from uuid import uuid4

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import InMemoryVectorStore

from app.domain.documents import DocumentChunk
from app.application.retrieval_ranking import CandidateRanker
from app.application.document_reranking import LLMReranker
from app.infrastructure.rag_cache import (
    persist_index,
    restore_index,
)

class DocumentRetrievalService:
    """对已切分文档建立内存向量索引并检索。"""

    def __init__(
        self,
        embeddings: Embeddings,
        reranker: LLMReranker | None = None,
    ):
        self.embeddings = embeddings
        self.store = InMemoryVectorStore(
            embedding=embeddings,
        )
        self.built = False
        self.ranker = None
        self.reranker = reranker

    def build(self, chunks: list[DocumentChunk]) -> None:
        if self.built:
            raise ValueError("当前实例已建立索引，请勿重复构建。")

        if not chunks:
            raise ValueError("没有可建立索引的文本块。")

        self.ranker = CandidateRanker(chunks)

        documents = [
            Document(
                page_content=chunk.content,
                metadata={
                    "chunk_id": chunk.chunk_id,
                    "source": chunk.source,
                    "source_sha256": chunk.source_sha256,
                    "locators": list(chunk.locators),
                    "start_char": chunk.start_char,
                    "end_char": chunk.end_char,
                    "chunk_rule_version": (
                        chunk.chunk_rule_version
                    ),
                },
            )
            for chunk in chunks
        ]

        self.store.add_documents(
            documents=documents,
            ids=[chunk.chunk_id for chunk in chunks],
        )

        self.built = True

    def search(
        self,
        question: str,
        top_k: int = 3,
        rerank: bool = False,
        use_llm_rerank: bool = False,
    ) -> list[dict]:
        question = question.strip()

        if not question:
            raise ValueError("检索问题不能为空。")

        if not 1 <= top_k <= 10:
            raise ValueError("top_k必须在1到10之间。")

        if not self.built:
            raise ValueError("请先建立文档索引。")

        if rerank and self.ranker is None:
            raise ValueError("关键词检索器尚未初始化。")

        candidate_count = 10 if rerank else top_k

        matches = self.store.similarity_search_with_score(
            query=question,
            k=candidate_count,
        )

        vector_candidates = [
            {
                "content": document.page_content,
                "similarity_score": float(score),
                **document.metadata,
            }
            for document, score in matches
        ]

        if not rerank:
            return vector_candidates[:top_k]

        fused = self.ranker.fuse(
            question=question,
            vector_candidates=vector_candidates,
            lexical_k=10,
        )

        if use_llm_rerank:
            candidates = fused[:10]

            ranked = self.reranker.rerank(
                question=question,
                candidates=candidates,
            )

            return ranked[:top_k]

        return fused[:top_k]
    
    def build_or_load(
        self,
        chunks: list[DocumentChunk],
        cache_dir: Path,
        embedding_identity: dict[str, str],
    ) -> str:
        """资料和向量配置一致时复用本地索引。"""

        if self.built:
            raise ValueError("当前实例已经建立或加载索引。")

        if not chunks:
            raise ValueError("没有可建立索引的文本块。")

        self.ranker = CandidateRanker(chunks)

        # 不包含密钥，只记录影响向量结果的配置。
        identity = {
            "cache_schema_version": "1",
            "embedding": embedding_identity,
            "chunks": [
                asdict(chunk)
                for chunk in chunks
            ],
        }

        identity_text = json.dumps(
            identity,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )

        cache_key = hashlib.sha256(
            identity_text.encode("utf-8")
        ).hexdigest()

        cache_dir.mkdir(parents=True, exist_ok=True)
        index_path = cache_dir / f"{cache_key}.json"

        if not index_path.is_file():
            restore_index(index_path)

        if index_path.is_file():
            try:
                loaded_store = InMemoryVectorStore.load(
                    path=str(index_path),
                    embedding=self.embeddings,
                )
            except Exception as exc:
                # 加载失败时不静默调用API重新构建，
                # 避免用户不知道发生了额外费用。
                raise RuntimeError(
                    "本地索引加载失败，请检查或移走文件后重试："
                    f"{index_path.name}"
                ) from exc

            self.store = loaded_store
            persist_index(index_path)
            self.built = True

            return "loaded"

        self.build(chunks)

        # 先写临时文件，成功后再替换正式文件，
        # 减少写到一半留下不完整索引的风险。
        temporary_path = cache_dir / (
            f".{cache_key}.{uuid4().hex}.tmp"
        )

        try:
            self.store.dump(str(temporary_path))
            temporary_path.replace(index_path)
        finally:
            if temporary_path.exists():
                temporary_path.unlink()

        persist_index(index_path)

        return "built"