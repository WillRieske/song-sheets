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

A third guard, `unreachable_tests`, covers a test that is never collected at all, which
produces no report for either hook: a `__test__` assignment (the documented way to switch a
class or module off) or a test function or class in a file pytest does not collect (a file
not named `test_*.py` or `*_test.py`). tests/conftest.py runs it at start-up and aborts the
run when it finds one. It reads the files as text, so it also catches a test renamed off
pytest's pattern only where that is visible from the file name or a `__test__` assignment.
"""

from __future__ import annotations

import ast
from collections.abc import Generator
from fnmatch import fnmatch
from pathlib import Path

import pytest

__all__ = ["FailClosedCollection", "fail_skipped_report", "unreachable_tests"]

# pytest's default `python_files`; pyproject.toml does not override it.
_COLLECTED_FILES = ("test_*.py", "*_test.py")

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


def _switches_a_test_off(node: ast.Assign | ast.AnnAssign | ast.AugAssign) -> bool:
    """Return True when `node` assigns `__test__` (as a name or an attribute)."""
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    return any(
        (isinstance(t, ast.Name) and t.id == "__test__")
        or (isinstance(t, ast.Attribute) and t.attr == "__test__")
        for t in targets
    )


def unreachable_tests(fitness_dir: Path) -> list[str]:
    """Return a description of each way a test under `fitness_dir` is silently not run.

    That is a `__test__` assignment anywhere in a file, and a top-level `test_*` function or
    `Test*` class in a file whose name pytest does not collect. Files are read as text, so a
    syntax error is reported too. Sorted by file and line.
    """
    found: list[str] = []
    for path in sorted(fitness_dir.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        name = path.relative_to(fitness_dir).as_posix()
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError as error:
            found.append(f"{name}: cannot be parsed ({error.msg})")
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign | ast.AnnAssign | ast.AugAssign) and (
                _switches_a_test_off(node)
            ):
                found.append(f"{name}:{node.lineno}: assigns `__test__`, which switches tests off")
        if any(fnmatch(path.name, pattern) for pattern in _COLLECTED_FILES):
            continue
        for node in tree.body:
            if (isinstance(node, ast.FunctionDef) and node.name.startswith("test")) or (
                isinstance(node, ast.ClassDef) and node.name.startswith("Test")
            ):
                found.append(
                    f"{name}:{node.lineno}: `{node.name}` is in a file pytest never collects"
                )
    return found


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
