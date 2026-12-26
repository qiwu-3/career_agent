"""记录流式处理结果，不记录正文和用户凭证。"""

import asyncio
import json
import logging
import re
from contextlib import aclosing
from time import perf_counter
from uuid import uuid4


logger = logging.getLogger("uvicorn.error")


async def observe_chat_stream(events, *, model_source):
    started = perf_counter()
    request_id = uuid4().hex
    outcome = "incomplete"
    phase = "starting"
    error_code = None
    history_saved = None
    waiting_since = None
    wait_ms = None

    try:
        async with aclosing(events):
            async for frame in events:
                data = None

                if (
                    isinstance(frame, str)
                    and frame.startswith("data: ")
                ):
                    try:
                        data = json.loads(frame[6:])
                    except ValueError:
                        pass

                if isinstance(data, dict):
                    event_type = data.get("type")

                    if event_type == "queue":
                        stage = data.get("stage")

                        if stage == "waiting":
                            phase = "waiting"
                            waiting_since = perf_counter()

                        elif stage == "admitted":
                            phase = "admitted"

                            if waiting_since is not None:
                                wait_ms = round(
                                    (
                                        perf_counter()
                                        - waiting_since
                                    ) * 1000
                                )

                    elif event_type == "session":
                        phase = "running"

                    elif event_type == "done":
                        outcome = "answer_generated"
                        phase = "finished"

                        saved = data.get("history_saved")
                        if type(saved) is bool:
                            history_saved = saved

                    elif event_type == "error":
                        outcome = "failed"
                        code = data.get("code")

                        if (
                            isinstance(code, str)
                            and re.fullmatch(
                                r"[a-z_]{1,40}", code
                            )
                        ):
                            error_code = code

                yield frame

    except (asyncio.CancelledError, GeneratorExit):
        if outcome == "incomplete":
            outcome = "interrupted"
        raise

    except Exception:
        if outcome == "incomplete":
            outcome = "stream_error"
        raise

    finally:
        if wait_ms is None and waiting_since is not None:
            wait_ms = round(
                (perf_counter() - waiting_since) * 1000
            )

        logger.info(
            "chat_turn %s",
            json.dumps({
                "request_id": request_id,
                "model_source": model_source,
                "outcome": outcome,
                "phase": phase,
                "error_code": error_code,
                "history_saved": history_saved,
                "queue_wait_ms": wait_ms,
                "stream_ms": round(
                    (perf_counter() - started) * 1000
                ),
            }, ensure_ascii=False),
        )