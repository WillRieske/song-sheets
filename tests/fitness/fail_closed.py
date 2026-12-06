"""Fitness tests fail closed: a skip or xfail under tests/fitness/ is reported as a failure.

The commit gate and CI run tests/fitness/ in full every time, because those checks read
source files as data and are invisible to testmon. A skip there is a structural rule that
went unchecked while the run stayed green, which is the outcome the suite exists to prevent
(development methodology: "Fitness tests fail closed"). An xfail is the same thing under
another name: it either never runs the check or turns a violated rule green.

Two hooks hand reports here. The test-run hook in tests/fitness/conftest.py catches
`skip`/`skipif`/`xfail` markers and runtime `pytest.skip()` / `pytest.xfail()` calls. The
collection hook, `FailClosedCollection`, registered from tests/conftest.py, catches a
module-level `pytest.skip(allow_module_level=True)` or `pytest.importorskip`, which never
produce a test report. It is a registered plugin rather than a conftest hook because pytest
hides a folder-level skip from every conftest that is not yet loaded.
"""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest

__all__ = ["FailClosedCollection", "fail_skipped_report"]

_FAIL_CLOSED_TEXT = (
    "Fitness tests fail closed: a skip here means a structural rule went unchecked "
    "while the run stayed green. Make the test run, or remove it; do not skip it "
    "(see tests/fitness/fail_closed.py)."
)


def _skip_reason(report: pytest.TestReport | pytest.CollectReport) -> str:
    """Return the text of a skipped report's reason, without pytest's `Skipped: ` prefix."""
    longrepr = report.longrepr
    text = longrepr[2] if isinstance(longrepr, tuple) else str(longrepr)
    return text.removeprefix("Skipped: ")


def _fail(report: pytest.TestReport | pytest.CollectReport, what: str) -> None:
    """Fail `report` in place: drop its xfail mark, mark it failed, and add the guidance."""
    if hasattr(report, "wasxfail"):
        delattr(report, "wasxfail")  # pytest does not count a failed xfail report
    report.outcome = "failed"
    report.longrepr = f"{what}. {_FAIL_CLOSED_TEXT}"


def fail_skipped_report(report: pytest.TestReport | pytest.CollectReport) -> None:
    """Rewrite a skipped or xfail report into a failed one, in place.

    An xfail report, whether it skipped, failed as expected or passed unexpectedly, is
    always failed. No skip is tolerated.
    """
    xfail_reason = getattr(report, "wasxfail", None)
    if xfail_reason is not None:
        _fail(report, f"xfail during {report.when} ({xfail_reason or 'no reason'})")
    elif report.skipped:
        _fail(report, f"Skipped during {report.when}: {_skip_reason(report)}")


class FailClosedCollection:
    """Fails skipped collection reports that concern `fitness_dir`.

    That is a collector under it, or any collector whose skip was raised from a file under it.
    """

    def __init__(self, fitness_dir: Path, rootpath: Path) -> None:
        """Remember the fitness folder and the repository root the skip paths are relative to."""
        self.fitness_dir = fitness_dir.resolve()
        self.rootpath = rootpath

    def _concerns_fitness(self, collector: pytest.Collector, report: pytest.CollectReport) -> bool:
        """Return True when the collector, or the file that raised its skip, is a fitness one."""
        if collector.path.resolve().is_relative_to(self.fitness_dir):
            return True
        longrepr = report.longrepr
        if not isinstance(longrepr, tuple):
            return False
        return (self.rootpath / str(longrepr[0])).resolve().is_relative_to(self.fitness_dir)

    @pytest.hookimpl(wrapper=True)
    def pytest_make_collect_report(
        self, collector: pytest.Collector
    ) -> Generator[None, pytest.CollectReport, pytest.CollectReport]:
        """Fail a skipped collection report that concerns the fitness folder."""
        report = yield
        if report.skipped and self._concerns_fitness(collector, report):
            fail_skipped_report(report)
        return report
