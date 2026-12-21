import hashlib
from io import BytesIO
from pathlib import Path

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.domain.documents import DocumentSection


class DocumentDataError(Exception):
    """文档读取失败或不支持。"""


class DocxDocumentRepository:
    """读取DOCX正文中的段落和表格。"""

    def __init__(self, file_path: Path):
        self.file_path = file_path

    def load_sections(self) -> list[DocumentSection]:
        if not self.file_path.is_file():
            raise DocumentDataError(
                f"文档不存在：{self.file_path.name}"
            )

        if self.file_path.suffix.lower() != ".docx":
            raise DocumentDataError(
                "当前读取器只支持.docx文件。"
            )

        try:
            file_bytes = self.file_path.read_bytes()

            source_sha256 = hashlib.sha256(
                file_bytes
            ).hexdigest()

            document = Document(BytesIO(file_bytes))

            sections = []
            paragraph_number = 0
            table_number = 0

            for block in document.iter_inner_content():
                if isinstance(block, Paragraph):
                    paragraph_number += 1
                    text = block.text.strip()

                    if not text:
                        continue

                    sections.append(
                        DocumentSection(
                            content=text,
                            source=self.file_path.name,
                            source_sha256=source_sha256,
                            locator=(
                                f"正文段落{paragraph_number}"
                            ),
                            kind="paragraph",
                        )
                    )

                elif isinstance(block, Table):
                    table_number += 1

                    for row_number, row in enumerate(
                        block.rows,
                        start=1,
                    ):
                        values = [
                            cell.text.strip()
                            for cell in row.cells
                        ]

                        if not any(values):
                            continue

                        sections.append(
                            DocumentSection(
                                content=" | ".join(values),
                                source=self.file_path.name,
                                source_sha256=source_sha256,
                                locator=(
                                    f"正文表格{table_number}"
                                    f"第{row_number}行"
                                ),
                                kind="table_row",
                            )
                        )

        except Exception as exc:
            raise DocumentDataError(
                "读取DOCX失败，错误类型："
                f"{type(exc).__name__}"
            ) from exc

        if not sections:
            raise DocumentDataError(
                "未读取到正文文字或表格内容。"
            )

        return sections