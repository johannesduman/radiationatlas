-- 0007_chat.sql — Creator chat sessions, messages, and persistent bot state.
-- Run: psql -d radiationatlas -f 0007_chat.sql (after 0006).

CREATE TABLE IF NOT EXISTS chat_sessions (
    id                      varchar(64)  PRIMARY KEY,
    short_code              varchar(16)  NOT NULL,
    locale                  varchar(8)   NOT NULL DEFAULT 'en',
    visitor_email           varchar(256),
    page_path               varchar(256),
    created_at              timestamptz  NOT NULL,
    updated_at              timestamptz  NOT NULL,
    last_visitor_message_at timestamptz,
    last_owner_reply_at     timestamptz,
    unanswered_since        timestamptz,
    email_escalated_at      timestamptz,
    telegram_topic_id       bigint
);

CREATE INDEX IF NOT EXISTS idx_chat_sessions_short_code
    ON chat_sessions (short_code);

CREATE INDEX IF NOT EXISTS idx_chat_sessions_telegram_topic
    ON chat_sessions (telegram_topic_id);

CREATE INDEX IF NOT EXISTS idx_chat_sessions_unanswered
    ON chat_sessions (unanswered_since, email_escalated_at);

CREATE TABLE IF NOT EXISTS chat_messages (
    id                  bigserial    PRIMARY KEY,
    session_id          varchar(64)  NOT NULL REFERENCES chat_sessions (id) ON DELETE CASCADE,
    sender              varchar(16)  NOT NULL CHECK (sender IN ('visitor', 'owner', 'system')),
    body                text         NOT NULL,
    telegram_message_id bigint,
    created_at          timestamptz  NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_chat_messages_session_id_id
    ON chat_messages (session_id, id);

CREATE INDEX IF NOT EXISTS idx_chat_messages_telegram_id
    ON chat_messages (telegram_message_id);

CREATE TABLE IF NOT EXISTS chat_state (
    key        varchar(64) PRIMARY KEY,
    value      text        NOT NULL,
    updated_at timestamptz NOT NULL
);
