import json
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from time import perf_counter

from langchain_core.callbacks import BaseCallbackHandler

from app.infrastructure.tool_result import inspect_tool_result


class ToolEventHandler(BaseCallbackHandler):
    """展示工具状态，并保存必要的执行记录。"""

    def __init__(self, log_path: Path):
        self.log_path = log_path
        self._runs = {}
        self._lock = Lock()
        self._warned = False

    def _write_event(self, event: dict):
        """日志写入失败不影响工具本身的执行。"""
        record = {
            "timestamp_utc": datetime.now(
                timezone.utc
            ).isoformat(),
            **event,
        }

        with self._lock:
            try:
                self.log_path.parent.mkdir(
                    parents=True,
                    exist_ok=True,
                )

                with self.log_path.open(
                    "a",
                    encoding="utf-8",
                ) as file:
                    file.write(
                        json.dumps(
                            record,
                            ensure_ascii=False,
                        )
                        + "\n"
                    )

            except OSError:
                if not self._warned:
                    print(
                        "\n[日志提示] 无法写入工具日志，"
                        "本次进程将继续运行。",
                        flush=True,
                    )
                    self._warned = True

    def _finish_run(self, run_id) -> dict:
        """取出并移除本次工具调用的开始记录。"""
        with self._lock:
            return self._runs.pop(
                run_id,
                {
                    "tool": "unknown",
                    "started_at": perf_counter(),
                    "thread_id": None,
                    "request_id": None,
                },
            )

    def on_tool_start(
        self,
        serialized,
        input_str,
        *,
        run_id,
        metadata=None,
        **kwargs,
    ):
        """工具即将执行时触发。"""
        tool_info = serialized or {}
        metadata = metadata or {}

        name = (
            tool_info.get("name")
            or kwargs.get("name")
            or "unknown"
        )

        run = {
            "tool": name,
            "started_at": perf_counter(),
            "thread_id": metadata.get("thread_id"),
            "request_id": metadata.get("request_id"),
        }

        with self._lock:
            self._runs[run_id] = run

        print(
            f"\n[工具开始] {name}",
            flush=True,
        )

        self._write_event({
            "event": "tool_start",
            "tool_run_id": str(run_id),
            "tool": name,
            "thread_id": run["thread_id"],
            "request_id": run["request_id"],
            "prompt_version": metadata.get("prompt_version"),
            "tool_mode": metadata.get("tool_mode"),
        })

    def on_tool_end(
        self,
        output,
        *,
        run_id,
        **kwargs,
    ):
        """工具返回结果时触发，分别记录执行和业务状态。"""
        run = self._finish_run(run_id)

        outcome = inspect_tool_result(output)

        status = outcome["business_status"]
        execution_status = outcome["execution_status"]

        duration_ms = round(
            (perf_counter() - run["started_at"]) * 1000,
            2,
        )

        label = (
            "工具返回错误"
            if execution_status == "error"
            else "工具完成"
        )

        print(
            f"\n[{label}] {run['tool']}："
            f"{status or '业务状态未知'}，"
            f"耗时{duration_ms:.0f}毫秒",
            flush=True,
        )

        self._write_event({
            "event": "tool_end",
            "tool_run_id": str(run_id),
            "tool": run["tool"],
            "thread_id": run["thread_id"],
            "request_id": run["request_id"],
            "execution_status": execution_status,
            "business_status": status,
            "duration_ms": duration_ms,
        })

    def on_tool_error(
        self,
        error,
        *,
        run_id,
        **kwargs,
    ):
        """工具抛出未处理异常时触发。"""
        run = self._finish_run(run_id)

        duration_ms = round(
            (perf_counter() - run["started_at"]) * 1000,
            2,
        )

        error_type = type(error).__name__

        print(
            f"\n[工具异常] {run['tool']}：{error_type}",
            flush=True,
        )

        self._write_event({
            "event": "tool_error",
            "tool_run_id": str(run_id),
            "tool": run["tool"],
            "thread_id": run["thread_id"],
            "request_id": run["request_id"],
            "execution_status": "exception",
            "error_type": error_type,
            "duration_ms": duration_ms,
        })