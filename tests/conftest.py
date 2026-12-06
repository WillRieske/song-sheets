"""Shared pytest setup: the testmon coverage core, and the fail-closed collection hook."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from tests.fitness.fail_closed import FailClosedCollection

# pytest-testmon attributes coverage to each test through coverage.py dynamic contexts, which
# the `sysmon` core (coverage's default on Python 3.14) does not support: testmon then links
# most tests to nothing but their own file and misses most affected tests. testmon builds
# Coverage(config_file=False), so only the environment variable reaches it. It must be set
# before the first test; xdist workers inherit it. On 3.12, the version this project pins,
# `ctrace` is already the default: the line is kept so a move to 3.14 cannot silently break
# testmon's test selection.
os.environ.setdefault("COVERAGE_CORE", "ctrace")


def pytest_configure(config: pytest.Config) -> None:
    """Register the hook that fails a skip raised while collecting tests/fitness/.

    A module-level `pytest.skip(allow_module_level=True)` or `pytest.importorskip` never
    produces a test report, so the test-run hook in tests/fitness/conftest.py cannot see it.
    """
    config.pluginmanager.register(
        FailClosedCollection(Path(__file__).resolve().parent / "fitness", config.rootpath),
        name="fitness-fail-closed-collection",
    )
