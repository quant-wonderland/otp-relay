"""Keep one code in memory until it is overwritten or expires."""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

DEFAULT_TTL_SECONDS = 300


@dataclass(frozen=True)
class CodeRecord:
    code: str = field(repr=False)
    received_at_ms: int
    expires_at_ms: int
    monotonic_deadline_ms: int = field(repr=False)


class CodeStore:
    def __init__(
        self,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
        clock_ms: Callable[[], int] | None = None,
        monotonic_ms: Callable[[], int] | None = None,
    ) -> None:
        if ttl_seconds < 1:
            raise ValueError("TTL must be positive")
        self._ttl_ms = ttl_seconds * 1000
        self._wall_clock_ms = clock_ms or (lambda: time.time_ns() // 1_000_000)
        self._monotonic_ms = monotonic_ms or (lambda: time.monotonic_ns() // 1_000_000)
        self._changed = threading.Condition()
        self._record: CodeRecord | None = None
        self._worker: threading.Thread | None = None
        self._closed = False

    def put(self, code: str) -> bool:
        with self._changed:
            if self._closed:
                return False
            if self._worker is None:
                worker = threading.Thread(target=self._expire_records, daemon=True)
                worker.start()
                self._worker = worker

            # Capture both clocks inside the same lock as the replacement.
            received_at_ms = self._wall_clock_ms()
            self._record = CodeRecord(
                code=code,
                received_at_ms=received_at_ms,
                expires_at_ms=received_at_ms + self._ttl_ms,
                monotonic_deadline_ms=self._monotonic_ms() + self._ttl_ms,
            )
            self._changed.notify()
            return True

    def get(self) -> CodeRecord | None:
        with self._changed:
            if (
                self._record is not None
                and self._monotonic_ms() >= self._record.monotonic_deadline_ms
            ):
                self._record = None
                self._changed.notify()
            return self._record

    def close(self) -> None:
        with self._changed:
            self._record = None
            self._closed = True
            self._changed.notify_all()
        if self._worker is not None:
            self._worker.join()

    def _expire_records(self) -> None:
        max_wait_ms = int(threading.TIMEOUT_MAX) * 1000
        with self._changed:
            while not self._closed:
                if self._record is None:
                    self._changed.wait()
                    continue

                remaining_ms = self._record.monotonic_deadline_ms - self._monotonic_ms()
                if remaining_ms <= 0:
                    self._record = None
                else:
                    self._changed.wait(min(remaining_ms, max_wait_ms) / 1000)
