CREATE TABLE IF NOT EXISTS magic.admin_job_log (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job text NOT NULL,
    outcome text NOT NULL CHECK (outcome IN ('succeeded', 'failed', 'skipped', 'partial')),
    finished_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE INDEX IF NOT EXISTS idx_admin_job_log_finished_at ON magic.admin_job_log (finished_at);
