"""Signal dispositions a worker sets up before serving."""

from __future__ import annotations

import signal

import pytest

from api.api_worker import ApiWorker


@pytest.fixture
def restore_signal_handlers():
    saved = {signum: signal.getsignal(signum) for signum in (signal.SIGINT, signal.SIGTERM)}
    yield
    for signum, handler in saved.items():
        signal.signal(signum, handler)


def test_run_replaces_inherited_supervisor_handlers(monkeypatch, restore_signal_handlers) -> None:
    """A forked worker must not keep the supervisor's record-only handlers."""
    del restore_signal_handlers

    def supervisor_handler(signum, frame) -> None:
        del signum, frame

    signal.signal(signal.SIGINT, supervisor_handler)
    signal.signal(signal.SIGTERM, supervisor_handler)

    def stop_before_serving(**_: object) -> None:
        raise KeyboardInterrupt

    worker = ApiWorker()
    monkeypatch.setattr(worker, "get_api", stop_before_serving)
    worker.run()

    assert signal.getsignal(signal.SIGINT) is signal.default_int_handler
    assert signal.getsignal(signal.SIGTERM) is signal.SIG_DFL
