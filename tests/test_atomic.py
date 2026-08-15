import multiprocessing as mp
import os
import time
from pathlib import Path

import pandas as pd
import pytest

from data_layer import atomic


def test_write_bytes_lands_the_whole_file(tmp_path):
    target = tmp_path / "x.csv"
    atomic.write_bytes(target, b"hello")
    assert target.read_bytes() == b"hello"


def test_write_bytes_leaves_no_temp_files_behind(tmp_path):
    atomic.write_bytes(tmp_path / "x.csv", b"hello")
    assert [p.name for p in tmp_path.iterdir()] == ["x.csv"]


def test_a_failed_write_does_not_damage_the_existing_file(tmp_path):
    target = tmp_path / "x.csv"
    atomic.write_bytes(target, b"good")

    class Boom(bytes):
        def __len__(self):                      # noqa: D105
            raise OSError("disk full")

    with pytest.raises(OSError):
        atomic.write_frame(target, _exploding_frame())
    assert target.read_bytes() == b"good"
    assert not [p for p in tmp_path.iterdir() if p.name != "x.csv"]


def _exploding_frame():
    frame = pd.DataFrame({"a": [1]})
    frame.to_csv = lambda *a, **k: (_ for _ in ()).throw(OSError("disk full"))
    return frame


def test_concurrent_writers_use_distinct_temp_names(tmp_path):
    """The old code derived one fixed .tmp name per target, so two writers of
    the same file clobbered each other's temp."""
    target = tmp_path / "x.csv"
    seen = set()
    real = os.replace

    def spy(src, dst):
        seen.add(Path(src).name)
        return real(src, dst)

    import data_layer.atomic as mod
    mod.os.replace = spy
    try:
        atomic.write_bytes(target, b"one")
        atomic.write_bytes(target, b"two")
    finally:
        mod.os.replace = real
    assert len(seen) == 2, "temp names must be unique per write"


def _hold_lock(path, started, release):
    with atomic.refresh_lock(path) as got:
        started.set()
        release.wait(timeout=5)
        return got


def test_refresh_lock_is_exclusive_across_processes(tmp_path):
    lock = tmp_path / "refresh.lock"
    started, release = mp.Event(), mp.Event()
    worker = mp.Process(target=_hold_lock, args=(lock, started, release))
    worker.start()
    try:
        assert started.wait(timeout=5), "helper never acquired the lock"
        with atomic.refresh_lock(lock, blocking=False) as got:
            assert got is False, "second refresh must not run concurrently"
    finally:
        release.set()
        worker.join(timeout=5)

    # once released, the lock is available again
    with atomic.refresh_lock(lock, blocking=False) as got:
        assert got is True
