"""Record maintenance outcomes independently of the transactions that ran the jobs."""

from __future__ import annotations

import logging
from functools import wraps
from typing import TYPE_CHECKING, Any

import psycopg

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Concatenate

    from psycopg_pool import ConnectionPool

    from api.admin_resource import AdminResource

logger = logging.getLogger(__name__)

_SUMMARY_SQL = """
SELECT DISTINCT ON (job) job, outcome, finished_at,
       max(finished_at) FILTER (WHERE outcome = 'succeeded') OVER (PARTITION BY job) AS last_success
FROM magic.admin_job_log
WHERE finished_at >= now() - interval '30 days'
ORDER BY job, finished_at DESC, id DESC
"""


def _outcome(result: dict[str, Any]) -> str:
    if result.get("failed_is_tags", 0):
        return "partial" if result.get("imported_is_tags", 0) else "failed"
    status = result.get("status")
    if result.get("success") is False or status not in {None, "success", "skipped", "already_exists"}:
        return "failed"
    return "skipped" if status in {"skipped", "already_exists"} else "succeeded"


def record_admin_job(pool: ConnectionPool, job: str, outcome: str) -> None:
    """Append the outcome and prune expired history without changing the job's result."""
    try:
        with pool.connection(timeout=2) as conn, conn.cursor() as cursor:
            cursor.execute("SET LOCAL statement_timeout = '2s'")
            cursor.execute("INSERT INTO magic.admin_job_log (job, outcome) VALUES (%s, %s)", (job, outcome))
            cursor.execute("DELETE FROM magic.admin_job_log WHERE finished_at < now() - interval '30 days'")
    except psycopg.Error:
        logger.exception("Could not record %s outcome for admin job %s", outcome, job)


def run_admin_job(
    pool: ConnectionPool,
    job: str,
    action: Callable[[], dict[str, Any]],
    *,
    record_skips: bool = True,
) -> dict[str, Any]:
    """Run a job and record its outcome after it finishes."""
    try:
        result = action()
    except Exception:
        record_admin_job(pool, job, "failed")
        raise
    outcome = _outcome(result)
    if record_skips or outcome != "skipped":
        record_admin_job(pool, job, outcome)
    return result


def log_admin_job[**P](
    action: Callable[Concatenate[AdminResource, P], dict[str, Any]],
) -> Callable[Concatenate[AdminResource, P], dict[str, Any]]:
    """Record each invocation of a maintenance method, regardless of its caller."""

    @wraps(action)
    def logged(resource: AdminResource, /, *args: P.args, **kwargs: P.kwargs) -> dict[str, Any]:
        return run_admin_job(resource.app_context.writer_pool, action.__name__, lambda: action(resource, *args, **kwargs))

    return logged


def read_admin_jobs(pool: ConnectionPool) -> dict[str, dict[str, str | None]]:
    """Return the latest outcome and latest success for each job inside the retention window."""
    with pool.connection(timeout=2) as conn, conn.cursor() as cursor:
        cursor.execute("SET LOCAL statement_timeout = '2s'")
        cursor.execute(_SUMMARY_SQL)
        return {
            row["job"]: {
                "outcome": row["outcome"],
                "finished_at": row["finished_at"].isoformat(),
                "last_success": row["last_success"].isoformat() if row["last_success"] is not None else None,
            }
            for row in cursor
        }
