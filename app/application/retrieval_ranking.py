import re
from dataclasses import asdict

import jieba
from rank_bm25 import BM25Okapi

from app.domain.documents import DocumentChunk


def tokenize(text: str) -> list[str]:
    """英文技术词保持整体，中文使用分词。"""
    tokens = []

    for part in re.findall(
        r"[A-Za-z0-9_+#.%ατ-]+|[\u4e00-\u9fff]+",
        text.casefold(),
    ):
        if re.search(r"[\u4e00-\u9fff]", part):
            tokens.extend(
                word
                for word in jieba.lcut(part)
                if word.strip()
            )
        else:
            tokens.append(part)

    return tokens


class CandidateRanker:
    """BM25独立召回，并与向量候选进行RRF融合。"""

    def __init__(self, chunks: list[DocumentChunk]):
        self.chunks = chunks

        corpus = [
            tokenize(chunk.content)
            for chunk in chunks
        ]

        if not corpus or not any(corpus):
            raise ValueError("没有可用于关键词检索的文本。")

        self.bm25 = BM25Okapi(corpus)

    def fuse(
        self,
        question: str,
        vector_candidates: list[dict],
        lexical_k: int = 10,
    ) -> list[dict]:
        """合并向量候选和BM25候选，不重复计算同一文本块。"""

        tokens = tokenize(question)
        lexical_positions = []
        lexical_scores = None

        if tokens:
            lexical_scores = self.bm25.get_scores(tokens)

            lexical_positions = sorted(
                (
                    position
                    for position, score in enumerate(
                        lexical_scores
                    )
                    if score > 0
                ),
                key=lambda position: (
                    -lexical_scores[position],
                    position,
                ),
            )[:lexical_k]

        merged = {}

        # 第一条路径：向量召回。
        for rank, candidate in enumerate(
            vector_candidates,
            start=1,
        ):
            chunk_id = candidate["chunk_id"]

            merged[chunk_id] = {
                **candidate,
                "vector_rank": rank,
                "bm25_rank": None,
                "bm25_score": None,
                "fusion_score": 1 / (60 + rank),
                "retrieval_channels": ["vector"],
            }

        # 第二条路径：BM25独立召回。
        for rank, position in enumerate(
            lexical_positions,
            start=1,
        ):
            chunk = self.chunks[position]
            chunk_id = chunk.chunk_id

            if chunk_id not in merged:
                merged[chunk_id] = {
                    **asdict(chunk),
                    "similarity_score": None,
                    "vector_rank": None,
                    "bm25_rank": None,
                    "bm25_score": None,
                    "fusion_score": 0.0,
                    "retrieval_channels": [],
                }

            item = merged[chunk_id]

            item["bm25_rank"] = rank
            item["bm25_score"] = float(
                lexical_scores[position]
            )
            item["fusion_score"] += 1 / (60 + rank)
            item["retrieval_channels"].append("bm25")

        results = list(merged.values())

        for item in results:
            item["ranking_method"] = (
                "vector-bm25-dual-rrf-v1"
            )

        return sorted(
            results,
            key=lambda item: (
                -item["fusion_score"],
                item["vector_rank"]
                if item["vector_rank"] is not None
                else float("inf"),
                item["bm25_rank"]
                if item["bm25_rank"] is not None
                else float("inf"),
                item["chunk_id"],
            ),
        )