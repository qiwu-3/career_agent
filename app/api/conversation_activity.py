"""当前单进程内互斥执行同一会话的生成和删除。"""

from contextlib import contextmanager

from fastapi import HTTPException


class ConversationActivity:
    """拒绝并发写入，避免一轮生成时删除或交叉更新其检查点。

    这是单实例保护；多进程部署必须另接数据库或分布式锁。
    """

    def __init__(self):
        self._owners: dict[str, object] = {}

    def acquire(self, thread_id: str):
        if thread_id in self._owners:
            raise HTTPException(
                status_code=409,
                detail="该对话正在处理请求，请等待结束后再操作。",
            )

        owner = object()
        self._owners[thread_id] = owner

        def release():
            # 生成器和响应清理可能各调用一次，不能释放下一轮的锁。
            if self._owners.get(thread_id) is owner:
                self._owners.pop(thread_id)

        return release

    @contextmanager
    def reserve(self, thread_id: str):
        release = self.acquire(thread_id)
        try:
            yield
        finally:
            release()
