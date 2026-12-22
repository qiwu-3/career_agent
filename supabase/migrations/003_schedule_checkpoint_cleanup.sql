-- 启用 PostgreSQL 定时任务。
create extension if not exists pg_cron;

-- 每天执行一次。
-- 默认UTC时区下，19:15对应北京时间次日03:15。
select cron.schedule(
    'career-agent-checkpoint-retention',
    '15 19 * * *',
    $$
    select agent_checkpoints.cleanup_expired_conversations();
    $$
);