import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.bootstrap import get_document_retrieval

from app.application.document_reranking import LLMReranker
from app.infrastructure.model_client import (
    create_chat_model,
    load_model_settings,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATASET_PATH = (
    PROJECT_ROOT
    / "evals"
    / "datasets"
    / "research_retrieval.json"
)


def main():
    cases = json.loads(
        DATASET_PATH.read_text(encoding="utf-8")
    )

    if not cases:
        raise ValueError("评测集不能为空。")

    seen_ids = set()

    # 在请求Embedding之前检查评测集。
    for case in cases:
        case_id = case["id"]

        if case_id in seen_ids:
            raise ValueError(f"评测编号重复：{case_id}")

        seen_ids.add(case_id)

        if not case["question"].strip():
            raise ValueError(f"{case_id}的问题为空。")

        if not case["expected_locators"]:
            raise ValueError(
                f"{case_id}尚未填写人工核查的来源位置。"
            )

    retrieval = get_document_retrieval()
    settings = load_model_settings()
    model = create_chat_model(settings)

    retrieval.reranker = LLMReranker(model)
    results = []

    for case in cases:
        try:
            matches = retrieval.search(
                question=case["question"],
                top_k=10,
                rerank=True,
                use_llm_rerank=True,
            )

            expected_locators = set(
                case["expected_locators"]
            )

            hit_rank = next(
                (
                    rank
                    for rank, match in enumerate(
                        matches,
                        start=1,
                    )
                    if (
                        match["source"]
                        == case["expected_source"]
                        and expected_locators.intersection(
                            match["locators"]
                        )
                    )
                ),
                None,
            )

            result = {
                "retrieval_strategy": "dual-rrf-top10-llm-rerank-v1",
                "id": case["id"],
                "question": case["question"],
                "status": "success",
                "hit": hit_rank is not None,
                "first_hit_rank": hit_rank,
                "retrieved": [
                    {
                        "chunk_id": match["chunk_id"],
                        "source": match["source"],
                        "source_sha256": (
                            match["source_sha256"]
                        ),
                        "locators": match["locators"],
                        "similarity_score": (
                            match["similarity_score"]
                        ),
                        "content": match["content"],
                        "vector_rank": match.get("vector_rank"),
                        "bm25_rank": match.get("bm25_rank"),
                        "fusion_score": match.get("fusion_score"),
                        "rerank_relevance": match.get("rerank_relevance"),
                        "pre_rerank_rank": match.get("pre_rerank_rank"),              
                    }
                    for match in matches
                ],
            }

            label = (
                f"命中，第{hit_rank}条"
                if hit_rank is not None
                else "未命中"
            )

            print(f"{case['id']}：{label}")

        except Exception as exc:
            status_code = getattr(exc, "status_code", None)
            request_id = getattr(exc, "request_id", None)

            result = {
                "id": case["id"],
                "question": case["question"],
                "status": "error",
                "error_type": type(exc).__name__,
                "http_status": status_code,
                "request_id": request_id,
            }

            print(
                f"{case['id']}：执行失败，"
                f"类型={type(exc).__name__}，"
                f"HTTP={status_code}，"
                f"请求ID={request_id}"
            )

        results.append(result)

    completed = [
        item
        for item in results
        if item["status"] == "success"
    ]

    hit_at_3 = sum(
        item["first_hit_rank"] is not None
        and item["first_hit_rank"] <= 3
        for item in completed
    )

    hit_at_10 = sum(
        item["first_hit_rank"] is not None
        and item["first_hit_rank"] <= 10
        for item in completed
    )

    error_count = len(results) - len(completed)

    report = {
        "reranker_model": settings.model_name,
        "reranker_version": LLMReranker.VERSION,
        "created_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "dataset": DATASET_PATH.name,
        "top_k": 10,
        "hits_at_3": hit_at_3,
        "hits_at_10": hit_at_10,
        "hit_rate_at_3": (
            hit_at_3 / len(completed)
            if completed
            else None
        ),
        "hit_rate_at_10": (
            hit_at_10 / len(completed)
            if completed
            else None
        ),
        "results": results,
        "retrieval_strategy": "vector-bm25-dual-rrf-v1",
    }

    output_dir = (
        PROJECT_ROOT
        / "runtime"
        / "evaluations"
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / (
        f"retrieval_{uuid4().hex}.json"
    )

    output_path.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(
        f"\n完成：{len(completed)}题，"
        f"执行错误：{error_count}题"
    )

    if completed:
        print(
            f"Hit@3：{hit_at_3}/{len(completed)}，"
            f"{report['hit_rate_at_3']:.1%}"
        )
        print(
            f"Hit@10：{hit_at_10}/{len(completed)}，"
            f"{report['hit_rate_at_10']:.1%}"
        )

    print(f"报告位置：{output_path}")


if __name__ == "__main__":
    main()