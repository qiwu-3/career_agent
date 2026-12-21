"""岗位处理流程使用的基础文本规范化。"""

import re
import unicodedata


def normalized(text):
    return (
        unicodedata.normalize(
            "NFKC",
            str(text or ""),
        )
        .replace("\u200b", "")
        .strip()
    )


def key(text):
    return re.sub(
        r"\s+",
        "",
        normalized(text),
    ).casefold()