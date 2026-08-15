"""review finding 11: an unattended cloud rebuild must not install untested
versions. These tests keep the pins honest — a pin that drifts from the
environment the suite actually runs in is worse than no pin, because it
claims a guarantee it isn't providing.
"""
import importlib.metadata as md

import pytest

from config.defaults import PROJECT_ROOT

REQUIREMENTS = PROJECT_ROOT / "requirements.txt"


def _pins():
    pins = {}
    for line in REQUIREMENTS.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        pins[line.split("==")[0]] = line.split("==")[1]
    return pins


def test_every_dependency_is_pinned_exactly():
    for line in REQUIREMENTS.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        assert "==" in line, f"unpinned dependency: {line!r}"
        assert not any(op in line for op in (">=", "<=", "~=", ">", "<")), (
            f"range specifier in a pinned file: {line!r}")


def test_pins_match_the_environment_the_tests_run_in():
    mismatched = []
    for name, want in _pins().items():
        have = md.version(name)
        if have != want:
            mismatched.append(f"{name}: pinned {want}, installed {have}")
    assert not mismatched, (
        "requirements.txt claims versions the suite is not actually running "
        "against: " + "; ".join(mismatched))


def test_lock_file_exists_and_covers_the_direct_pins():
    lock = PROJECT_ROOT / "requirements-lock.txt"
    assert lock.exists(), "requirements-lock.txt is missing"
    locked = {line.split("==")[0].lower()
              for line in lock.read_text().splitlines()
              if "==" in line and not line.startswith("#")}
    for name in _pins():
        assert name.lower() in locked, f"{name} missing from the lock file"
