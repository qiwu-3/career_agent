create table if not exists public.chat_daily_usage (
    user_id uuid not null
        references auth.users(id) on delete cascade,
    usage_date date not null,
    used_count integer not null
        check (used_count >= 1),
    primary key (user_id, usage_date)
);

alter table public.chat_daily_usage enable row level security;

revoke all on table public.chat_daily_usage
from public, anon, authenticated;

create or replace function public.consume_chat_quota(
    p_user_id uuid
)
returns integer
language sql
volatile
security definer
set search_path = ''
as $$
    insert into public.chat_daily_usage as quota (
        user_id,
        usage_date,
        used_count
    )
    values (
        p_user_id,
        (pg_catalog.now() at time zone 'Asia/Shanghai')::date,
        1
    )
    on conflict (user_id, usage_date)
    do update
        set used_count = quota.used_count + 1
        where quota.used_count < 3
    returning used_count;
$$;

revoke all on function public.consume_chat_quota(uuid)
from public, anon, authenticated;

grant execute on function public.consume_chat_quota(uuid)
to service_role;