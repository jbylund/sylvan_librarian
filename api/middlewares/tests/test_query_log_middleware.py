"""Tests for QueryLogMiddleware.process_response field population."""

from __future__ import annotations

import logging
import queue
import threading
from unittest.mock import MagicMock

import pytest

from api.middlewares.query_log_middleware import QueryLogMiddleware
from api.settings import settings

# Each case is compared against a request from this peer with no X-Real-IP header.
_BASELINE_PEER = "203.0.113.1"

_FINGERPRINT_TESTCASES = {
    "same_peer_no_header_matches": {"remote_addr": _BASELINE_PEER, "real_ip": "", "matches_baseline": True},
    "invalid_header_is_ignored": {"remote_addr": _BASELINE_PEER, "real_ip": "not-an-ip", "matches_baseline": True},
    "header_whitespace_is_ignored": {"remote_addr": _BASELINE_PEER, "real_ip": "  ", "matches_baseline": True},
    "valid_header_splits_one_peer": {"remote_addr": _BASELINE_PEER, "real_ip": "198.51.100.7", "matches_baseline": False},
    "forged_header_cannot_reach_another_peer": {
        "remote_addr": "192.0.2.10",
        "real_ip": _BASELINE_PEER,
        "matches_baseline": False,
    },
}


def _make_middleware() -> QueryLogMiddleware:
    """Create a QueryLogMiddleware without starting the background writer thread."""
    mw = QueryLogMiddleware.__new__(QueryLogMiddleware)
    mw._queue = queue.SimpleQueue()
    mw._pending_upper_bound = 0
    mw._stop = threading.Event()
    return mw


def _make_req(path: str = "/search", params: dict | None = None, start_time: float | None = None) -> MagicMock:
    req = MagicMock()
    req.path = path
    req.remote_addr = "192.0.2.10"
    req.user_agent = "test agent"
    req.params = params or {"q": "lightning bolt"}
    req.context = {"_start_time": start_time} if start_time is not None else {}
    return req


def _make_resp(media: object = None, status: str = "200 OK") -> MagicMock:
    resp = MagicMock()
    resp.media = media if media is not None else {"cards": [], "total_cards": 0}
    resp.status = status
    resp.status_code = int(status.split(maxsplit=1)[0])
    return resp


class TestQueryLogMiddlewareProcessResponse:
    def test_non_search_path_is_ignored(self) -> None:
        mw = _make_middleware()
        mw.process_response(_make_req(path="/healthcheck"), _make_resp(), None, True)
        assert mw._queue.empty()

    def test_trailing_slash_path_is_logged(self) -> None:
        mw = _make_middleware()
        mw.process_response(_make_req(path="/search/"), _make_resp(), None, True)
        assert not mw._queue.empty()

    def test_non_dict_error_media_is_still_logged(self) -> None:
        mw = _make_middleware()
        mw.process_response(_make_req(), _make_resp(media="not a dict", status="503 Service Unavailable"), None, True)
        entry = mw._queue.get_nowait()
        assert entry["status_code"] == 503
        assert entry["had_error"] is True
        assert entry["result_count"] is None

    @pytest.mark.parametrize(
        argnames=sorted(next(iter(_FINGERPRINT_TESTCASES.values()))),
        argvalues=[[v for _, v in sorted(_FINGERPRINT_TESTCASES[name].items())] for name in sorted(_FINGERPRINT_TESTCASES)],
        ids=sorted(_FINGERPRINT_TESTCASES),
    )
    def test_client_fingerprint_relative_to_baseline(
        self, monkeypatch, remote_addr: str, real_ip: str, matches_baseline: bool
    ) -> None:
        monkeypatch.setattr(settings, "admin_password", "test")
        mw = _make_middleware()
        baseline = _make_req(params={"query": "dragon"})
        baseline.remote_addr = _BASELINE_PEER
        baseline.get_header.return_value = ""
        other = _make_req()
        other.remote_addr = remote_addr
        other.get_header.return_value = real_ip
        mw.process_response(baseline, _make_resp(), None, True)
        mw.process_response(other, _make_resp(), None, True)
        baseline_entry = mw._queue.get_nowait()
        fingerprint = baseline_entry["client_fingerprint"]
        assert len(fingerprint) == 24
        assert baseline_entry["q"] == "dragon"
        assert (mw._queue.get_nowait()["client_fingerprint"] == fingerprint) is matches_baseline

    def test_invalid_peer_address_yields_no_fingerprint(self, monkeypatch) -> None:
        monkeypatch.setattr(settings, "admin_password", "test")
        mw = _make_middleware()
        req = _make_req()
        req.remote_addr = "not-an-ip"
        req.get_header.return_value = "198.51.100.7"
        mw.process_response(req, _make_resp(), None, True)
        assert mw._queue.get_nowait()["client_fingerprint"] is None

    def test_basic_fields_are_populated(self) -> None:
        mw = _make_middleware()
        req = _make_req(params={"q": "dragon", "orderby": "cmc", "unique": "card"})
        resp = _make_resp(media={"cards": [1, 2, 3], "total_cards": 42})
        mw.process_response(req, resp, None, True)
        entry = mw._queue.get_nowait()
        assert entry["q"] == "dragon"
        assert entry["orderby"] == "cmc"
        assert entry["unique_by"] == "card"
        assert entry["result_count"] == 3
        assert entry["total_cards"] == 42
        assert entry["had_error"] is False

    def test_cache_hit_nulls_db_timings(self) -> None:
        """On a hit the response body is rendered bytes — fields come from req.context, not media."""
        mw = _make_middleware()
        req = _make_req()
        req.context.update({"cache_hit": True, "cached_result_count": 7, "cached_total_cards": 5})
        resp = _make_resp()
        resp.media = None
        mw.process_response(req, resp, None, True)
        entry = mw._queue.get_nowait()
        assert entry["cache_hit"] is True
        assert entry["execute_ms"] is None
        assert entry["fetch_ms"] is None
        assert entry["result_count"] == 7
        assert entry["total_cards"] == 5

    def test_timing_extraction_from_nested_structure(self) -> None:
        mw = _make_middleware()
        resp = _make_resp(
            media={
                "cards": [],
                "total_cards": 0,
                "inner_timings": {
                    "_meta": {"duration_ms": 150.0},
                    "_children": {
                        "execute_query": {"_meta": {"duration_ms": 100.0}},
                        "fetch_results": {"_meta": {"duration_ms": 50.0}},
                    },
                },
            }
        )
        mw.process_response(_make_req(), resp, None, True)
        entry = mw._queue.get_nowait()
        assert entry["execute_ms"] == 100.0
        assert entry["fetch_ms"] == 50.0

    def test_had_error_when_req_succeeded_false(self) -> None:
        mw = _make_middleware()
        mw.process_response(_make_req(), _make_resp(status="200 OK"), None, False)
        assert mw._queue.get_nowait()["had_error"] is True

    def test_had_error_on_4xx_status_with_req_succeeded_true(self) -> None:
        """Handled falcon.HTTPError leaves req_succeeded=True but status is 4xx."""
        mw = _make_middleware()
        mw.process_response(_make_req(), _make_resp(status="400 Bad Request"), None, True)
        assert mw._queue.get_nowait()["had_error"] is True

    def test_had_error_on_5xx_status(self) -> None:
        mw = _make_middleware()
        mw.process_response(_make_req(), _make_resp(status="500 Internal Server Error"), None, True)
        assert mw._queue.get_nowait()["had_error"] is True

    def test_queue_full_logs_warning_and_does_not_raise(self, caplog: object) -> None:
        mw = _make_middleware()
        for _ in range(mw._MAX_PENDING):
            mw._queue.put_nowait({"dummy": True})
        mw._pending_upper_bound = mw._MAX_PENDING
        with caplog.at_level(logging.WARNING, logger="api.middlewares.query_log_middleware"):
            mw.process_response(_make_req(), _make_resp(), None, True)
        assert "log queue full" in caplog.text

    def test_pending_upper_bound_only_resyncs_at_cap(self) -> None:
        """The common-case fast path never calls qsize(): the bound is just incremented."""
        mw = _make_middleware()
        for _ in range(5):
            mw.process_response(_make_req(), _make_resp(), None, True)
        assert mw._pending_upper_bound == 5
        assert mw._queue.qsize() == 5

    def test_pending_upper_bound_resyncs_after_writer_drains(self) -> None:
        """Once the optimistic bound hits the cap, it resyncs to the queue's real (smaller) size."""
        mw = _make_middleware()
        mw._pending_upper_bound = mw._MAX_PENDING
        mw._queue.put_nowait({"dummy": True})  # writer thread drained everything but this one
        mw.process_response(_make_req(), _make_resp(), None, True)
        assert mw._pending_upper_bound == 2  # resynced to qsize()==1, then incremented for this put
        assert mw._queue.qsize() == 2

    def test_stop_exits_drain_thread(self) -> None:
        mw = QueryLogMiddleware()
        assert mw._writer.is_alive()
        mw.stop()
        assert not mw._writer.is_alive()
