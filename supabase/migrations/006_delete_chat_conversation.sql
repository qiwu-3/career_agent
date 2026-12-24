begin;

-- 仅供后端调用。
-- 创建函数不会删除现有数据；调用函数时才执行删除。
create or replace function public.delete_chat_conversation(
    p_user_id uuid,
    p_conversation_id uuid
)
returns boolean
language plpgsql
security definer
set search_path = ''
as $$
declare
    target_id uuid;
begin
    if p_user_id is null or p_conversation_id is null then
        raise exception 'Missing conversation identity';
    end if;

    -- 先核验归属，并锁住目标会话。
    select id
    into target_id
    from public.chat_conversations
    where id = p_conversation_id
      and user_id = p_user_id
    for update;

    if target_id is null then
        return false;
    end if;

    -- 同时清理模型用于续聊的检查点。
    delete from agent_checkpoints.checkpoint_writes
    where thread_id = p_conversation_id::text;

    delete from agent_checkpoints.checkpoint_blobs
    where thread_id = p_conversation_id::text;

    delete from agent_checkpoints.checkpoints
    where thread_id = p_conversation_id::text;

    -- chat_messages 已配置级联删除，会一起清理。
    delete from public.chat_conversations
    where id = target_id
      and user_id = p_user_id;

    return true;
end;
$$;

revoke all on function
public.delete_chat_conversation(uuid, uuid)
from public, anon, authenticated;

grant execute on function
public.delete_chat_conversation(uuid, uuid)
to service_role;

commit;