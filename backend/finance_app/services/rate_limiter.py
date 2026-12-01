"""Thread-safe in-memory sliding-window rate limiter for public API routes."""

import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Tuple


class SlidingWindowRateLimiter:
    """Tracks timestamps per (bucket, client_key) inside a sliding time window."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: Dict[Tuple[str, str], Deque[float]] = defaultdict(deque)

    def check(self, bucket: str, client_key: str, limit: int, window_seconds: int) -> Tuple[bool, int, int]:
        """Returns (allowed, remaining, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - window_seconds
        key = (bucket, client_key)

        with self._lock:
            q = self._buckets[key]
            while q and q[0] <= cutoff:
                q.popleft()

            if len(q) >= limit:
                retry_after = max(1, int(q[0] + window_seconds - now) + 1)
                return False, 0, retry_after

            q.append(now)
            remaining = max(0, limit - len(q))

            # Opportunistic pruning when map grows large
            if len(self._buckets) > 5000:
                stale_keys = [k for k, dq in self._buckets.items() if not dq or dq[-1] <= cutoff]
                for sk in stale_keys:
                    del self._buckets[sk]

            return True, remaining, 0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()
