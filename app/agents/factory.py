from collections.abc import Sequence

from langchain.agents import create_agent
from langchain.agents.middleware import SummarizationMiddleware
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver


def build_research_agent(
    *,
    model: BaseChatModel,
    tools: Sequence[BaseTool],
    checkpointer: BaseCheckpointSaver,
    system_prompt: str,
    enable_summarization: bool = True,
):
    """统一创建岗位与培养方案分析Agent。

    模型、工具和检查点由调用方提供。
    本函数不打开数据库、不建立MCP连接、不接收终端输入。
    """
    if not system_prompt.strip():
        raise ValueError("系统提示词不能为空。")

    registered_tools = list(tools)

    if not registered_tools:
        raise ValueError("至少需要注册一个业务工具。")

    names = [tool.name for tool in registered_tools]

    if len(names) != len(set(names)):
        raise ValueError("工具名称重复，无法明确选择工具。")

    middleware = []

    if enable_summarization:
        middleware.append(
            SummarizationMiddleware(
                model=model,
                trigger=("tokens", 6000),
                keep=("messages", 12),
            )
        )

    return create_agent(
        model=model,
        tools=registered_tools,
        middleware=middleware,
        checkpointer=checkpointer,
        system_prompt=system_prompt,
    )