import json

from langchain_core.messages import ToolMessage


def _read_business_status(value) -> str | None:
    """从明确的业务字典或JSON文字中读取状态。"""

    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return None

    if isinstance(value, dict):
        status = value.get("status")

        if isinstance(status, str):
            return status

    return None


def inspect_tool_result(output) -> dict:
    """解析展示所需状态，不修改工具原始输出。"""

    execution_status = "returned"
    business_status = None

    if isinstance(output, ToolMessage):
        if output.status == "error":
            execution_status = "error"

        # 当前MCP适配器将结构化结果放在这里。
        artifact = output.artifact

        if isinstance(artifact, dict):
            business_status = _read_business_status(
                artifact.get("structured_content")
            )

        content = output.content

    else:
        content = output

    if business_status is None:
        business_status = _read_business_status(content)

    # 兼容MCP返回的文本内容块。
    # 只有唯一、明确的状态时才采用，避免多个结果冲突。
    if business_status is None and isinstance(content, list):
        statuses = set()

        for block in content:
            if (
                isinstance(block, dict)
                and block.get("type") == "text"
            ):
                status = _read_business_status(
                    block.get("text")
                )

                if status is not None:
                    statuses.add(status)

        if len(statuses) == 1:
            business_status = next(iter(statuses))

    return {
        "execution_status": execution_status,
        "business_status": business_status,
    }