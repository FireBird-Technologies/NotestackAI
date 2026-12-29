"""Lets the worker go quiet, and the Neon database suspend with it, while nobody uses Notestack.

Neon suspends a compute after 5 minutes without queries. A worker that polls the jobs table every second never lets
that happen, so after WORKER_IDLE_AFTER_SECONDS with no jobs and no API requests the worker stops querying and only
watches for a wake signal, which costs the database nothing:

- in the same process (RUN_WORKER_IN_API), a threading.Event;
- across containers (the API and the worker on one Droplet), the modification time of a small file on the volume
  both mount (WORKER_WAKE_FILE, by default /data/worker-wake when /data exists).

wake() is called when a job is queued and on API requests (see the middleware in app/main.py), so a user's first
request brings the worker back within WORKER_POLL_SECONDS.
"""

import threading
import time
from pathlib import Path

from app.config import settings

_event = threading.Event()
_lock = threading.Lock()
_last_touch = 0.0
_seen_mtime: int | None = None


def wake_path() -> Path:
    if settings.worker_wake_file:
        return Path(settings.worker_wake_file)
    return Path("/data/worker-wake") if Path("/data").is_dir() else Path(".worker-wake")


def wake(min_interval: float = 0.0) -> None:
    """Tell the worker there is work or someone is here. With min_interval, the file is touched at most that often
    (the in-process event is always set, it is free)."""
    global _last_touch
    _event.set()
    now = time.monotonic()
    with _lock:
        if min_interval and now - _last_touch < min_interval:
            return
        _last_touch = now
    try:
        path = wake_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    except OSError:
        pass  # the in-process event still works; a separate worker wakes at its next deadline


def _mtime() -> int:
    try:
        return wake_path().stat().st_mtime_ns
    except OSError:
        return 0


def woken() -> bool:
    """For the worker: has wake() been called since the last check? The first call only records the file's state."""
    global _seen_mtime
    hit = _event.is_set()
    _event.clear()
    mtime = _mtime()
    if _seen_mtime is None:
        _seen_mtime = mtime
    elif mtime != _seen_mtime:
        _seen_mtime = mtime
        hit = True
    return hit
