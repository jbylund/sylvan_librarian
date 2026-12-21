ALTER TABLE magic.query_log
    ADD COLUMN IF NOT EXISTS status_code smallint,
    ADD COLUMN IF NOT EXISTS client_fingerprint text;

CREATE INDEX IF NOT EXISTS idx_query_log_client_recent
    ON magic.query_log (client_fingerprint, logged_at DESC, id DESC)
    WHERE client_fingerprint IS NOT NULL;
