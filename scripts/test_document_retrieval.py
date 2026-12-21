import os

from pathlib import Path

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


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def main():
    path = (
        PROJECT_ROOT
        / "data"
        / "private"
        / "documents"
        / "research_paper.docx"
    )

    sections = DocxDocumentRepository(path).load_sections()
    chunks = DocumentChunkingService().split(sections)

    embeddings = create_embedding_model()
    retrieval = DocumentRetrievalService(embeddings)

    embedding_identity = {
        "base_url": os.getenv(
            "EMBEDDING_BASE_URL", ""
        ).strip().rstrip("/"),
        "model": os.getenv(
            "EMBEDDING_MODEL", ""
        ).strip(),
        "revision": "1",
    }

    print(f"当前文本块数：{len(chunks)}")
    print("正在检查本地索引……")

    mode = retrieval.build_or_load(
        chunks=chunks,
        cache_dir=PROJECT_ROOT / "runtime" / "rag_indexes",
        embedding_identity=embedding_identity,
    )

    if mode == "loaded":
        print("已加载本地索引，未重新向量化论文。")
    else:
        print("已完成论文向量化，并保存本地索引。")

    print("输入 /exit 退出。\n")

    while True:
        try:
            question = input("检索问题：").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n结束检索。")
            break

        if question == "/exit":
            break

        if not question:
            continue

        results = retrieval.search(
            question,
            top_k=3,
            rerank=True,
        )

        for number, item in enumerate(results, start=1):
            print(f"\n结果 {number}")
            score = item.get("similarity_score")

            if score is None:
                print("向量相似度：未返回")
            else:
                print(f"向量相似度：{score:.4f}")

            if "fusion_score" in item:
                print(
                    "融合分数："
                    f"{item['fusion_score']:.6f}"
                )
                print(
                    "召回路径："
                    + "、".join(
                        item["retrieval_channels"]
                    )
                )
            print(f"来源：{item['source']}")
            print(
                "位置："
                + "、".join(item["locators"])
            )
            print(f"文本块：{item['chunk_id'][:12]}")
            print("内容：")
            print(item["content"])

        print()


if __name__ == "__main__":
    main()