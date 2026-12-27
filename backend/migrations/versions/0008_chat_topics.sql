-- 0008_chat_topics.sql — Add Telegram Forum Topic ID per chat session.
-- Safe to run even if 0007_chat.sql already created the column.

ALTER TABLE chat_sessions
    ADD COLUMN IF NOT EXISTS telegram_topic_id bigint;

CREATE INDEX IF NOT EXISTS idx_chat_sessions_telegram_topic
    ON chat_sessions (telegram_topic_id);
