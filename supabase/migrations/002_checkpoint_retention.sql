-- 清理连续30天没有更新的完整会话。
-- 创建函数不会立即删除数据。

create or replace function
agent_checkpoints.cleanup_expired_conversations()
returns integer
language plpgsql
security invoker
set search_path = ''
as $$
declare
    expired_threads text[];
begin
    select array_agg(candidate.thread_id)
    into expired_threads
    from (
        select thread_id
        from agent_checkpoints.checkpoints
        group by thread_id
        having
            count(*) filter (
                where checkpoint ->> 'ts' is null
            ) = 0
            and max(
                (checkpoint ->> 'ts')::timestamptz
            ) < now() - interval '30 days'
    ) as candidate;

    if expired_threads is null then
        return 0;
    end if;

    -- 三类记录在同一事务中清理，失败会整体回滚。
    delete from agent_checkpoints.checkpoint_writes
    where thread_id = any(expired_threads);

    delete from agent_checkpoints.checkpoint_blobs
    where thread_id = any(expired_threads);

    delete from agent_checkpoints.checkpoints
    where thread_id = any(expired_threads);

    return cardinality(expired_threads);
end;
$$;

-- 不允许普通浏览器角色调用清理函数。
revoke all on function
agent_checkpoints.cleanup_expired_conversations()
from public, anon, authenticated;