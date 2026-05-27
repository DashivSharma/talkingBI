"""
Rate limiting scaffold: pluggable backend (in-memory for dev, Redis for production).

Call `check_rate_limit(key)` from middleware; returns True if allowed.
"""

from __future__ import annotations

import time
from collections import defaultdict
from threading import Lock
from typing import DefaultDict

from app.core.config import get_settings

_window: DefaultDict[str, list[float]] = defaultdict(list)
_lock = Lock()


def _prune(now: float, window_sec: float, timestamps: list[float]) -> list[float]:
    cutoff = now - window_sec
    return [t for t in timestamps if t >= cutoff]


def check_rate_limit(key: str, *, limit_per_minute: int | None = None) -> bool:
    """
    Fixed window per minute (approximate). Returns True if under limit.
    """
    settings = get_settings()
    lim = limit_per_minute or settings.rate_limit_per_minute
    now = time.time()
    with _lock:
        bucket = _window[key]
        bucket = _prune(now, 60.0, bucket)
        if len(bucket) >= lim:
            _window[key] = bucket
            return False
        bucket.append(now)
        _window[key] = bucket
        return True


def reset_for_tests() -> None:
    _window.clear()
