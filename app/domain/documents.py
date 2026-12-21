from dataclasses import dataclass


@dataclass(frozen=True)
class DocumentSection:
    """从文档中读取的一段可定位内容。"""

    content: str
    source: str
    source_sha256: str
    locator: str
    kind: str

@dataclass(frozen=True)
class DocumentChunk:
    """供检索使用的文本块及来源。"""

    chunk_id: str
    content: str
    source: str
    source_sha256: str
    locators: tuple[str, ...]
    start_char: int
    end_char: int
    chunk_rule_version: str