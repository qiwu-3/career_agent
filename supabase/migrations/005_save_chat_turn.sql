begin;

create or replace function public.save_chat_turn(
    p_user_id uuid,
    p_conversation_id uuid,
    p_message text,
    p_answer text
)
returns void
language plpgsql
security definer
set search_path = ''
as $$
declare
    saved_id uuid;
begin
    if p_user_id is null or p_conversation_id is null then
        raise exception 'Missing conversation identity';
    end if;

    if p_message is null
       or char_length(btrim(p_message)) = 0
       or char_length(p_message) > 2000 then
        raise exception 'Invalid user message';
    end if;

    if p_answer is null
       or char_length(btrim(p_answer)) = 0 then
        raise exception 'Empty assistant answer';
    end if;

    -- 新会话用第一条问题作为标题，不额外调用模型。
    -- 已有会话保留原标题，只更新活动时间。
    insert into public.chat_conversations as conversation (
        id,
        user_id,
        title
    )
    values (
        p_conversation_id,
        p_user_id,
        left(btrim(p_message), 40)
    )
    on conflict (id)
    do update
        set updated_at = now()
        where conversation.user_id = excluded.user_id
    returning id into saved_id;

    -- 禁止将内容保存到其他用户的会话。
    if saved_id is null then
        raise exception 'Conversation ownership mismatch'
            using errcode = '42501';
    end if;

    insert into public.chat_messages (
        conversation_id,
        user_id,
        role,
        content
    )
    values (
        p_conversation_id,
        p_user_id,
        'user',
        p_message
    );

    insert into public.chat_messages (
        conversation_id,
        user_id,
        role,
        content
    )
    values (
        p_conversation_id,
        p_user_id,
        'assistant',
        p_answer
    );
end;
$$;

revoke all on function
public.save_chat_turn(uuid, uuid, text, text)
from public, anon, authenticated;

grant execute on function
public.save_chat_turn(uuid, uuid, text, text)
to service_role;

commit;