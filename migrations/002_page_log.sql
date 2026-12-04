-- One on-call page per conversation (rate limit for POST /api/tools/send-page).
-- The app also creates this lazily (CREATE TABLE IF NOT EXISTS); running it is optional. Safe to re-run.
CREATE TABLE IF NOT EXISTS page_log (
    conversation_id TEXT PRIMARY KEY,
    message_sid     TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL
);
