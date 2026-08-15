"""Crash- and concurrency-safe file writes, and a cross-process refresh lock.

Two dashboard sessions pressing Refresh at the same time previously raced:
NSE writers shared one fixed ``.tmp`` name per target, and the Yahoo cache was
written straight to its final path, so a reader could see a half-written CSV
or a writer could lose its temp file to the other process.
"""
from __future__ import annotations

import contextlib
import fcntl
import os
import tempfile
from pathlib import Path


def write_bytes(path: Path, content: bytes) -> None:
    """Land `content` at `path` atomically.

    The temp file is unique and lives in the destination directory, so
    `os.replace` is a same-filesystem rename and concurrent writers cannot
    collide on the temp name.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.",
                               suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def write_frame(path: Path, frame, **to_csv_kwargs) -> None:
    """Same guarantee for a DataFrame written as CSV."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.",
                               suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            frame.to_csv(handle, **to_csv_kwargs)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        # If fdopen itself failed, the raw descriptor may still be ours.
        with contextlib.suppress(OSError):
            os.close(fd)
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


@contextlib.contextmanager
def refresh_lock(lock_path: Path, *, blocking: bool = True):
    """Serialise refreshes across processes.

    Yields True when the lock was acquired. With ``blocking=False`` a busy
    lock yields False instead of waiting, so a second dashboard session can
    say "a refresh is already running" rather than interleaving writes.
    """
    lock_path = Path(lock_path)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(lock_path, "w")
    flags = fcntl.LOCK_EX if blocking else fcntl.LOCK_EX | fcntl.LOCK_NB
    acquired = False
    try:
        try:
            fcntl.flock(handle.fileno(), flags)
            acquired = True
        except OSError:
            acquired = False
        yield acquired
    finally:
        if acquired:
            with contextlib.suppress(OSError):
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()
