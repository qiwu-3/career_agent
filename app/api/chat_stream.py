"""将 Agent 输出转换为网页可使用的流式事件。"""

from time import perf_counter

from langchain_core.messages import AIMessage

from app.infrastructure.tool_result import inspect_tool_result

from app.infrastructure.model_errors import ModelOutputLimitError

TOOL_LABELS = {
    "query_job_requirements": "查询岗位技能",
    "query_jobs": "查询岗位技能",
    "query_undergraduate_jobs": "查询应届生岗位",
    "get_job_detail": "核查岗位原文",
    "query_suda_courses": "查询课程",
    "query_courses": "查询课程",
    "analyze_school_skill_coverage": "对照岗位与课程",
    "analyze_coverage": "对照岗位与课程",
    "get_course_skill_evidence": "核查课程证据",
    "search_research_paper": "检索研究文档",
    "list_supported_curricula": "查询可用培养方案",
    "list_job_filters": "查询岗位类别和城市",
    "compare_career_directions": "比较职业方向、薪资和课程覆盖",
}


def extract_visible_text(content) -> str:
    """只提取正文文本，不读取推理字段或其他附加信息。"""
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        return "".join(
            block["text"]
            for block in content
            if isinstance(block, dict)
            and block.get("type") == "text"
            and isinstance(block.get("text"), str)
        )

    return ""


async def stream_agent_events(agent, message: str, config: dict):
    """产生状态、正文片段和最终回答事件。"""
    started_at = perf_counter()
    tool_started = {}
    final_answer = ""
    active_model_run = None

    yield {
        "type": "status",
        "text": "正在处理问题……",
    }

    async for event in agent.astream_events(
        {"messages": [{"role": "user", "content": message}]},
        config=config,
        version="v2",
    ):
        event_type = event.get("event")
        name = event.get("name", "")
        run_id = event.get("run_id")
        metadata = event.get("metadata") or {}
        data = event.get("data") or {}

        # 只转发主模型节点的正文，不转发摘要等内部模型调用。
        is_main_model = metadata.get("langgraph_node") == "model"

        if event_type == "on_chat_model_start" and is_main_model:
            active_model_run = run_id

            # 工具调用前的说明与最终回答属于不同生成阶段。
            yield {"type": "answer_reset"}

        elif (
            event_type == "on_chat_model_stream"
            and is_main_model
            and run_id == active_model_run
        ):
            chunk = data.get("chunk")
            text = extract_visible_text(
                getattr(chunk, "content", None)
            )

            if text:
                yield {
                    "type": "text_delta",
                    "text": text,
                }

        elif (
            event_type == "on_chat_model_end"
            and is_main_model
        ):
            output = data.get("output")
            finish_reason = (
                getattr(output, "response_metadata", {}) or {}
            ).get("finish_reason")

            if finish_reason in {"length", "max_tokens"}:
                raise ModelOutputLimitError()

            if getattr(output, "tool_calls", None):
                yield {"type": "answer_reset"}

        elif event_type == "on_tool_start" and name in TOOL_LABELS:
            tool_started[run_id] = perf_counter()

            yield {
                "type": "tool_status",
                "id": run_id,
                "label": TOOL_LABELS[name],
                "state": "running",
            }

        elif event_type == "on_tool_end" and name in TOOL_LABELS:
            tool_start = tool_started.pop(run_id, None)
            outcome = inspect_tool_result(data.get("output"))

            yield {
                "type": "tool_status",
                "id": run_id,
                "label": TOOL_LABELS[name],
                "state": (
                    "error"
                    if outcome["execution_status"] == "error"
                    else "finished"
                ),
                "business_status": outcome["business_status"],
                "duration_ms": (
                    round((perf_counter() - tool_start) * 1000)
                    if tool_start is not None
                    else None
                ),
            }

        elif event_type == "on_chain_end" and not event.get(
            "parent_ids"
        ):
            # 最终回答以 Agent 最终状态为准，
            # 不把中途说明或工具返回内容保存为助手回答。
            output = data.get("output")

            if isinstance(output, dict):
                messages = output.get("messages", [])

                if messages:
                    last_message = messages[-1]

                    if (
                        isinstance(last_message, AIMessage)
                        and not last_message.tool_calls
                    ):
                        finish_reason = last_message.response_metadata.get(
                            "finish_reason"
                        )

                        if finish_reason in {"length", "max_tokens"}:
                            raise ModelOutputLimitError()

                        final_answer = extract_visible_text(
                            last_message.content
                        )

    if not final_answer.strip():
        raise RuntimeError("Agent没有返回完整的最终回答。")

    yield {
        "type": "final",
        "answer": final_answer,
        "duration_ms": round(
            (perf_counter() - started_at) * 1000
        ),
    }