from pathlib import Path

from app.application.document_chunking import (
    DocumentChunkingService,
)
from app.infrastructure.document_repository import (
    DocxDocumentRepository,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def main():
    file_path = (
        PROJECT_ROOT
        / "data"
        / "private"
        / "documents"
        / "research_paper.docx"
    )

    sections = DocxDocumentRepository(
        file_path
    ).load_sections()

    service = DocumentChunkingService()
    chunks = service.split(sections)

    print(f"原始读取单元数：{len(sections)}")
    print(f"检索文本块数：{len(chunks)}")

    for number, chunk in enumerate(chunks[:3], start=1):
        print(f"\n文本块：{number}")
        print(f"字符数：{len(chunk.content)}")
        print(f"位置：{chunk.start_char}～{chunk.end_char}")
        print(f"来源：{chunk.source}")
        print(f"涉及位置：{chunk.locators}")
        print(f"规则版本：{chunk.chunk_rule_version}")
        print(f"标识前12位：{chunk.chunk_id[:12]}")
        print("内容预览：")
        print(chunk.content[:350])


if __name__ == "__main__":
    main()