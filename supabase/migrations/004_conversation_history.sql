begin;

-- 暂停之前的30天自动清理，保留现有历史数据。
do $$
declare
    task_id bigint;
begin
    if to_regclass('cron.job') is not null then
        for task_id in
            select jobid
            from cron.job
            where jobname = 'career-agent-checkpoint-retention'
        loop
            perform cron.unschedule(task_id);
        end loop;
    end if;
end;
$$;

-- 会话目录：用于显示历史列表和核验归属。
create table if not exists public.chat_conversations (
    id uuid primary key,
    user_id uuid not null
        references auth.users(id) on delete cascade,
    title text not null default '新对话'
        check (char_length(title) between 1 and 120),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (id, user_id)
);

create index if not exists chat_conversations_user_updated_idx
on public.chat_conversations (user_id, updated_at desc);

-- 用户可见的消息独立保存，不受模型上下文摘要影响。
create table if not exists public.chat_messages (
    id bigint generated always as identity primary key,
    conversation_id uuid not null,
    user_id uuid not null,
    role text not null check (role in ('user', 'assistant')),
    content text not null,
    created_at timestamptz not null default now(),

    foreign key (conversation_id, user_id)
        references public.chat_conversations(id, user_id)
        on delete cascade
);

create index if not exists chat_messages_conversation_order_idx
on public.chat_messages (conversation_id, id);

-- 浏览器不能直接访问这些表。
-- 后续统一经过FastAPI验证身份、检查归属后访问。
alter table public.chat_conversations enable row level security;
alter table public.chat_messages enable row level security;

revoke all on table
    public.chat_conversations,
    public.chat_messages
from public, anon, authenticated;

revoke all on sequence public.chat_messages_id_seq
from public, anon, authenticated;

grant select, insert, update, delete on table
    public.chat_conversations,
    public.chat_messages
to service_role;

grant usage, select on sequence public.chat_messages_id_seq
to service_role;

commit;