"""The fail-closed report hook for tests/fitness/ (see fail_closed.py)."""

from __future__ import annotations

from collections.abc import Generator

import pytest

from .fail_closed import fail_skipped_report

# pytest routes this hook through the node's path-scoped hook proxy, so a conftest under
# tests/fitness/ sees fitness items only; tests elsewhere keep their skips.


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item,
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    """Turn a skipped or xfail test (marker or runtime call) into a failure."""
    report = yield
    fail_skipped_report(report)
    return report
