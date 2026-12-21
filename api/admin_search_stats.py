"""Read bounded search telemetry for the admin dashboard."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from psycopg_pool import ConnectionPool

_DASHBOARD_SQL = """
WITH searches AS NOT MATERIALIZED (
    SELECT id, logged_at, left(q, 240) AS q, status_code, had_error, total_ms, execute_ms,
           cache_hit, total_cards, client_fingerprint
    FROM magic.query_log
    WHERE logged_at >= now() - make_interval(hours => %(hours)s)
), newest_per_client AS (
    SELECT DISTINCT ON (client_fingerprint) *
    FROM searches
    WHERE client_fingerprint IS NOT NULL
    ORDER BY client_fingerprint, logged_at DESC, id DESC
)
SELECT
    (SELECT jsonb_build_object(
        'count', count(*),
        'cache_hits', count(*) FILTER (WHERE cache_hit),
        'errors', count(*) FILTER (WHERE had_error),
        'client_errors', count(*) FILTER (WHERE status_code BETWEEN 400 AND 499),
        'server_errors', count(*) FILTER (WHERE status_code BETWEEN 500 AND 599),
        'p50_ms', percentile_cont(0.50) WITHIN GROUP (ORDER BY total_ms),
        'p95_ms', percentile_cont(0.95) WITHIN GROUP (ORDER BY total_ms)
    ) FROM searches) AS summary,
    ARRAY(SELECT to_jsonb(s) FROM searches s WHERE NOT had_error
          ORDER BY logged_at DESC, id DESC LIMIT %(limit)s) AS successful,
    ARRAY(SELECT to_jsonb(s) FROM searches s WHERE had_error
          ORDER BY logged_at DESC, id DESC LIMIT %(limit)s) AS failed,
    ARRAY(SELECT to_jsonb(s) FROM searches s WHERE total_ms > 0
          ORDER BY total_ms DESC, id DESC LIMIT %(limit)s) AS slowest,
    ARRAY(SELECT to_jsonb(s) FROM newest_per_client s
          ORDER BY logged_at DESC, id DESC LIMIT 10) AS clients
"""

_CLIENT_SQL = """
SELECT ARRAY(
    SELECT to_jsonb(s) FROM (
        SELECT id, logged_at, left(q, 240) AS q, status_code, had_error, total_ms, execute_ms,
               cache_hit, total_cards, client_fingerprint
        FROM magic.query_log
        WHERE logged_at >= now() - make_interval(hours => %(hours)s)
          AND client_fingerprint = %(client)s
        ORDER BY logged_at DESC, id DESC
        LIMIT %(limit)s
    ) s
) AS searches
"""


def read_search_stats(pool: ConnectionPool, *, limit: int, hours: int, client: str | None) -> dict[str, Any]:
    """Read a single snapshot of the selected dashboard window or client history."""
    with pool.connection() as conn, conn.cursor() as cursor:
        cursor.execute("SET LOCAL statement_timeout = '5s'")
        if client is None:
            cursor.execute(_DASHBOARD_SQL, {"limit": limit, "hours": hours})
        else:
            cursor.execute(_CLIENT_SQL, {"limit": limit, "hours": hours, "client": client})
        return dict(cursor.fetchone())
