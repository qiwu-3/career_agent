import hashlib

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.domain.documents import (
    DocumentChunk,
    DocumentSection,
)


class DocumentChunkingService:
    """将单份文档的读取结果切分成可定位文本块。"""

    RULE_VERSION = "recursive-char-v1"

    def __init__(
        self,
        chunk_size: int = 1000,
        chunk_overlap: int = 150,
    ):
        if chunk_size <= 0:
            raise ValueError("chunk_size必须大于0。")

        if not 0 <= chunk_overlap < chunk_size:
            raise ValueError(
                "chunk_overlap必须大于等于0且小于chunk_size。"
            )

        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            length_function=len,
            add_start_index=True,
            separators=[
                "\n\n",
                "\n",
                "。",
                "；",
                "，",
                " ",
                "",
            ],
        )

    def split(
        self,
        sections: list[DocumentSection],
    ) -> list[DocumentChunk]:
        if not sections:
            return []

        sources = {
            (section.source, section.source_sha256)
            for section in sections
        }

        if len(sources) != 1:
            raise ValueError(
                "一次只能切分同一个文件快照的内容。"
            )

        source, source_sha256 = next(iter(sources))

        # 拼接文本，同时记录每个读取单元的字符区间。
        parts = []
        spans = []
        cursor = 0

        for section in sections:
            if not section.content.strip():
                continue

            if parts:
                parts.append("\n\n")
                cursor += 2

            start = cursor
            parts.append(section.content)
            cursor += len(section.content)

            spans.append(
                (start, cursor, section.locator)
            )

        full_text = "".join(parts)

        if not full_text:
            return []

        documents = self.splitter.create_documents(
            [full_text]
        )

        chunks = []

        for document in documents:
            content = document.page_content
            start = document.metadata["start_index"]
            end = start + len(content)

            # 校验切分器提供的位置，避免产生错误来源。
            if (
                start < 0
                or full_text[start:end] != content
            ):
                raise ValueError("文本块字符定位失败。")

            locators = tuple(dict.fromkeys(
                locator
                for section_start, section_end, locator in spans
                if section_start < end and section_end > start
            ))

            identity = (
                f"{source}:{source_sha256}:"
                f"{self.RULE_VERSION}:"
                f"{self.chunk_size}:{self.chunk_overlap}:"
                f"{start}:{end}"
            )

            chunk_id = hashlib.sha256(
                identity.encode("utf-8")
            ).hexdigest()

            chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    content=content,
                    source=source,
                    source_sha256=source_sha256,
                    locators=locators,
                    start_char=start,
                    end_char=end,
                    chunk_rule_version=self.RULE_VERSION,
                )
            )

        return chunks