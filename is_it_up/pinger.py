from __future__ import annotations

import logging
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from typing import Sequence

import ping3

from .config import Machine

log = logging.getLogger(__name__)

PING_TIMEOUT_SECONDS = 2.0
POLL_INTERVAL_SECONDS = 10.0


@dataclass(frozen=True)
class PingResult:
    host: str
    up: bool
    checked_at: datetime


def ping_host(host: str, timeout: float = PING_TIMEOUT_SECONDS) -> bool:
    try:
        result = ping3.ping(host, timeout=timeout, unit="s")
    except Exception as exc:
        log.debug("ping error for %s: %s", host, exc)
        return False
    return bool(result)


class Poller:
    def __init__(
        self,
        machines: Sequence[Machine],
        result_queue: queue.Queue[PingResult],
        interval: float = POLL_INTERVAL_SECONDS,
    ) -> None:
        self._machines = list(machines)
        self._queue = result_queue
        self._interval = interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=PING_TIMEOUT_SECONDS + 1)

    def _run(self) -> None:
        with ThreadPoolExecutor(max_workers=max(4, len(self._machines))) as pool:
            while not self._stop.is_set():
                tick_start = time.monotonic()
                self._poll_once(pool)
                elapsed = time.monotonic() - tick_start
                remaining = max(0.0, self._interval - elapsed)
                if self._stop.wait(remaining):
                    return

    def _poll_once(self, pool: ThreadPoolExecutor) -> None:
        futures = {
            pool.submit(ping_host, m.host): m for m in self._machines
        }
        for future, machine in futures.items():
            try:
                up = future.result()
            except Exception as exc:
                log.debug("ping future failed for %s: %s", machine.host, exc)
                up = False
            self._queue.put(
                PingResult(host=machine.host, up=up, checked_at=datetime.now())
            )
