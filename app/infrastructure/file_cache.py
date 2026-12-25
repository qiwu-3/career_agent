"""按文件版本缓存解析结果，不缓存用户对话。"""

from collections import OrderedDict
from copy import deepcopy
from functools import wraps
from pathlib import Path
from threading import RLock


_CACHE = OrderedDict()
_LOCK = RLock()
_MAX_ENTRIES = 32


def _file_version(path):
    stat = path.stat()
    return (
        stat.st_dev,
        stat.st_ino,
        stat.st_size,
        stat.st_mtime_ns,
        stat.st_ctime_ns,
    )


def cached_file_records(
    *,
    namespace,
    error_type,
    context_fields=(),
):
    def decorate(loader):
        @wraps(loader)
        def wrapped(repository):
            try:
                path = Path(repository.file_path).resolve()

                context = tuple(
                    getattr(repository, field)
                    for field in context_fields
                )

                key = (namespace, str(path), context)

                # 防止多个线程首次访问时重复解析同份资料。
                with _LOCK:
                    for _ in range(2):
                        version = _file_version(path)
                        cached = _CACHE.get(key)

                        if (
                            cached is not None
                            and cached[0] == version
                        ):
                            records = cached[1]
                            _CACHE.move_to_end(key)
                            break

                        records = loader(repository)

                        # 读取期间文件发生变化时，重新读取。
                        if _file_version(path) != version:
                            continue

                        _CACHE[key] = (version, records)
                        _CACHE.move_to_end(key)

                        while len(_CACHE) > _MAX_ENTRIES:
                            _CACHE.popitem(last=False)

                        break
                    else:
                        raise error_type(
                            "数据文件正在更新，请稍后再试。"
                        )

            except OSError as exc:
                raise error_type(
                    "访问数据文件失败，错误类型："
                    f"{type(exc).__name__}"
                ) from exc

            # Job 内含可变字典，不能仅复制外层列表。
            # 返回独立副本，避免一次请求修改其他请求的数据。
            return deepcopy(records)

        return wrapped

    return decorate


def clear_file_cache():
    with _LOCK:
        _CACHE.clear()