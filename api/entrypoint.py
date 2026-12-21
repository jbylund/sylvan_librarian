"""Main entrypoint for the api container."""

import argparse
import logging
import multiprocessing
import os
import signal
import time
from contextlib import suppress
from types import FrameType

from api.api_worker import ApiWorker
from api.utils.deployment_reporting import report_deployment

logger = logging.getLogger("api")

ALL_INTERFACES = "0.0.0.0"  # noqa: S104
DEFAULT_PORT = 8080
DEFAULT_WORKERS = max(2, int((os.cpu_count() or 1) * 0.6))
WORKER_SHUTDOWN_TIMEOUT = 5


def get_args() -> dict:
    """Argument parsing."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--workers", type=int, dest="num_workers", default=DEFAULT_WORKERS)
    return vars(parser.parse_args())


def _stop_workers(workers: list[ApiWorker]) -> None:
    for worker in workers:
        if worker.pid is not None and worker.is_alive():
            # SIGINT lets Bjoern leave its event loop.
            with suppress(ProcessLookupError):
                os.kill(worker.pid, signal.SIGINT)

    deadline = time.monotonic() + WORKER_SHUTDOWN_TIMEOUT
    for worker in workers:
        worker.join(timeout=max(0, deadline - time.monotonic()))
        if worker.is_alive():
            logger.warning("Worker %s did not stop in time, killing it", worker.name)
            worker.kill()
            worker.join()


def _all_workers_alive(workers: list[ApiWorker]) -> bool:
    for iworker in workers:
        if not iworker.is_alive():
            logger.error(
                "Worker %s (pid=%s) died with exitcode %s",
                iworker.name,
                iworker.pid,
                iworker.exitcode,
            )
            return False
    return True


def run_server(
    *,
    port: int = DEFAULT_PORT,
    num_workers: int = DEFAULT_WORKERS,
) -> None:
    """Run the server."""
    logging.basicConfig(level=logging.INFO)
    workers: list[ApiWorker] = []
    logger.info("Starting %d workers on port %d...", num_workers, port)
    exit_flag = multiprocessing.Event()
    shutdown_signal = None

    def request_shutdown(signum: int, _frame: FrameType | None) -> None:
        nonlocal shutdown_signal
        shutdown_signal = signum

    # Create shared objects for all workers
    import_guard = multiprocessing.RLock()
    last_import_time = multiprocessing.Value("d", 0.0, lock=True)
    schema_setup_event = multiprocessing.Event()
    cache_generation = multiprocessing.Value("i", 0, lock=True)
    engine_reload_guard = multiprocessing.Lock()

    signal.signal(signal.SIGTERM, request_shutdown)
    signal.signal(signal.SIGINT, request_shutdown)

    try:
        for _ in range(num_workers):
            if shutdown_signal is not None:
                break
            worker = ApiWorker(
                cache_generation=cache_generation,
                engine_reload_guard=engine_reload_guard,
                exit_flag=exit_flag,
                host=ALL_INTERFACES,
                import_guard=import_guard,
                last_import_time=last_import_time,
                port=port,
                schema_setup_event=schema_setup_event,
            )
            worker.start()
            workers.append(worker)

        while shutdown_signal is None and not exit_flag.is_set() and _all_workers_alive(workers):
            exit_flag.wait(0.05)
    finally:
        if shutdown_signal is not None:
            logger.info("Received signal %d, stopping API workers", shutdown_signal)
        _stop_workers(workers)
        logger.info("Main server process exiting")


def main() -> None:
    """Main entrypoint for the api container."""
    logging.basicConfig(level=logging.INFO)

    # Report deployment to Honeybadger if configured
    report_deployment()

    args = get_args()
    run_server(
        port=args["port"],
        num_workers=args["num_workers"],
    )


if __name__ == "__main__":
    main()
