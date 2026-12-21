"""Middleware for logging /search request performance to magic.query_log."""

from __future__ import annotations

import contextlib
import datetime
import hmac
import ipaddress
import logging
import queue
import threading
import time
from http import HTTPStatus
from typing import TYPE_CHECKING

import psycopg

from api.parsing.query_budget import MAX_QUERY_UTF8_BYTES
from api.settings import settings
from api.utils.db_utils import get_pg_creds

if TYPE_CHECKING:
    import falcon

logger = logging.getLogger(__name__)

_INSERT_SQL = """
INSERT INTO magic.query_log
    (logged_at, q, cache_hit, execute_ms, fetch_ms, total_ms, result_count, total_cards,
     had_error, orderby, unique_by, status_code, client_fingerprint)
VALUES (%(logged_at)s, %(q)s, %(cache_hit)s, %(execute_ms)s, %(fetch_ms)s, %(total_ms)s,
        %(result_count)s, %(total_cards)s, %(had_error)s, %(orderby)s, %(unique_by)s,
        %(status_code)s, %(client_fingerprint)s)
"""


def _client_fingerprint(req: falcon.Request, day: datetime.date) -> str | None:
    secret = settings.admin_password
    if not secret:
        return None
    try:
        address = ipaddress.ip_address(req.remote_addr)
    except ValueError:
        return None
    # The peer address stays in the hash, so a forged header can only split the sender's own
    # fingerprint, never land on someone else's. Behind a proxy it is what separates visitors.
    try:
        forwarded = str(ipaddress.ip_address(req.get_header("X-Real-IP", default="").strip()))
    except ValueError:
        forwarded = ""
    agent = (req.user_agent or "")[:1024]
    message = f"search-client/{day}\n{address}\n{forwarded}\n{agent}".encode()
    return hmac.digest(secret.encode(), message, "sha256").hex()[:24]


def _log_text(value: object, max_bytes: int) -> str | None:
    if isinstance(value, list):
        value = value[0] if value else None
    if not isinstance(value, str):
        return None
    return value[:max_bytes].replace("\x00", "\ufffd").encode()[:max_bytes].decode(errors="ignore")


class _QueryLogWriter:
    """Background writer: owns the DB connection, batching, and commit logic."""

    _FLUSH_EVERY_N = 50
    _FLUSH_EVERY_S = 2.0

    def __init__(self, q: queue.SimpleQueue[dict], stop: threading.Event) -> None:
        self._q = q
        self._stop = stop
        self._conn: psycopg.Connection | None = None
        self._pending: list[dict] = []
        self._last_commit = time.monotonic()

    def _connect(self) -> psycopg.Connection | None:
        creds = get_pg_creds()
        if not creds:
            return None
        return psycopg.connect(**creds)

    def _reset(self) -> None:
        with contextlib.suppress(Exception):
            if self._conn is not None:
                self._conn.close()
        self._conn = None
        self._pending.clear()
        self._last_commit = time.monotonic()

    def _flush(self) -> None:
        if not self._pending:
            return
        if self._conn is None or self._conn.closed:
            self._conn = self._connect()
        if self._conn is None:
            logger.warning("QueryLogMiddleware: no PG* env vars set — dropping %d log entries", len(self._pending))
            self._pending.clear()
            return
        with self._conn.cursor() as cur:
            cur.executemany(_INSERT_SQL, self._pending)
        self._conn.commit()
        self._pending.clear()
        self._last_commit = time.monotonic()

    def _due_for_flush(self) -> bool:
        return len(self._pending) >= self._FLUSH_EVERY_N or (time.monotonic() - self._last_commit) >= self._FLUSH_EVERY_S

    def _write(self, entry: dict) -> None:
        self._pending.append(entry)
        if self._due_for_flush():
            self._flush()

    def run(self) -> None:
        try:
            self._drain_loop()
        finally:
            with contextlib.suppress(Exception):
                self._flush()
                if self._conn is not None:
                    self._conn.close()

    def _drain_loop(self) -> None:
        while not self._stop.is_set() or not self._q.empty():
            try:
                entry = self._q.get(timeout=0.05)
            except queue.Empty:
                with contextlib.suppress(Exception):
                    self._flush()
                continue
            try:
                self._write(entry)
            except Exception:
                logger.exception("QueryLogMiddleware: failed to write log entry")
                self._reset()
                time.sleep(1)  # brief back-off before reconnect


class QueryLogMiddleware:
    """Middleware that records /search performance to magic.query_log.

    Uses a background writer thread so the log insert never blocks request processing.
    One row is recorded per request; cache hits are included (with cache_hit=True and
    NULL DB timings) so query frequency can be analysed alongside raw latency.
    """

    _MAX_PENDING = 10_000

    def __init__(self) -> None:
        """Start the background writer thread."""
        # SimpleQueue over Queue: no maxsize support, but also no Condition/Lock wait
        # machinery -- ~28x cheaper put() in a producer/consumer microbenchmark of this
        # exact pattern. Bounding is reimplemented below via _pending_upper_bound instead.
        self._queue: queue.SimpleQueue[dict] = queue.SimpleQueue()
        # A provable upper bound on the queue's true length: it counts puts since the last
        # resync and never accounts for the writer thread's concurrent gets, so it can only
        # over-count, never under-count. That makes "is there definitely room" a plain
        # compare-and-increment in the common case -- qsize() (the only call that needs to
        # touch the queue's internal lock) is paid for only once the bound reaches the cap,
        # at which point it resyncs to the real (possibly much smaller) size.
        self._pending_upper_bound = 0
        self._stop = threading.Event()
        self._writer = threading.Thread(
            target=_QueryLogWriter(self._queue, self._stop).run,
            daemon=True,
            name="query-log-writer",
        )
        self._writer.start()

    def _enqueue(self, entry: dict) -> None:
        """Push a log entry, dropping it (with a warning) once the queue is backed up."""
        if self._pending_upper_bound >= self._MAX_PENDING:
            self._pending_upper_bound = self._queue.qsize()
            if self._pending_upper_bound >= self._MAX_PENDING:
                logger.warning("QueryLogMiddleware: log queue full, dropping entry for %s", entry.get("q"))
                return
        self._queue.put_nowait(entry)
        self._pending_upper_bound += 1

    def stop(self) -> None:
        """Signal the background writer to exit and wait for it to finish."""
        self._stop.set()
        self._writer.join(timeout=3)
        if self._writer.is_alive():
            logger.warning("QueryLogMiddleware: writer thread did not exit within 3 seconds")

    def process_response(
        self,
        req: falcon.Request,
        resp: falcon.Response,
        resource: object,
        req_succeeded: bool,
    ) -> None:
        """Enqueue a log entry for every /search request.

        Args:
            req: The incoming request.
            resp: The completed response.
            resource: The resource handler (unused).
            req_succeeded: Whether the request completed without an unhandled exception.
        """
        del resource
        if req.path.strip("/") != "search":
            return

        cache_hit = bool(req.context.get("cache_hit"))
        if cache_hit:
            # The cached response is rendered bytes; counts were captured at cache-store time.
            execute_ms = fetch_ms = None
            result_count = req.context.get("cached_result_count")
            total_cards = req.context.get("cached_total_cards")
        elif isinstance(media := resp.media, dict):
            children = (media.get("inner_timings") or {}).get("_children") or {}
            execute_ms = (children.get("execute_query") or children.get("engine_query", {})).get("_meta", {}).get("duration_ms")
            fetch_ms = children.get("fetch_results", {}).get("_meta", {}).get("duration_ms")
            if isinstance(cards := media.get("cards"), dict):
                result_count = len(next(iter(cards.values()), ()))
            else:
                result_count = len(cards) if cards is not None else None
            total_cards = media.get("total_cards")
        else:
            execute_ms = fetch_ms = result_count = total_cards = None

        start = req.context.get("_start_time")
        total_ms = (time.monotonic() - start) * 1000 if start is not None else None
        logged_at = datetime.datetime.now(datetime.UTC)
        status_code = resp.status_code

        entry: dict = {
            "logged_at": logged_at,
            "q": _log_text(req.params.get("query") or req.params.get("q"), MAX_QUERY_UTF8_BYTES),
            "cache_hit": cache_hit,
            "execute_ms": execute_ms,
            "fetch_ms": fetch_ms,
            "total_ms": total_ms,
            "result_count": result_count,
            "total_cards": total_cards,
            "had_error": not req_succeeded or status_code >= HTTPStatus.BAD_REQUEST,
            "orderby": _log_text(req.params.get("orderby"), 64),
            "unique_by": _log_text(req.params.get("unique"), 64),
            "status_code": status_code,
            "client_fingerprint": _client_fingerprint(req, logged_at.date()),
        }
        self._enqueue(entry)
