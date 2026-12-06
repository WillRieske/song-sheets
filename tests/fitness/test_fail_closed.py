"""Fitness functions: a skipped or xfail test under tests/fitness/ fails the run."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.fitness.fail_closed import fail_skipped_report

TESTS = Path(__file__).resolve().parents[1]


def _report(outcome: str, longrepr: object, *, wasxfail: str | None = None) -> pytest.TestReport:
    """Build a call-phase test report with the given outcome and long representation."""
    report = pytest.TestReport(
        nodeid="tests/fitness/test_x.py::test_x",
        location=("tests/fitness/test_x.py", 1, "test_x"),
        keywords={},
        outcome=outcome,  # type: ignore[arg-type]
        longrepr=longrepr,  # type: ignore[arg-type]
        when="call",
    )
    if wasxfail is not None:
        report.wasxfail = wasxfail
    return report


class TestFailSkippedReport:
    """Tests of fail_skipped_report."""

    def test_a_skipped_report_becomes_a_failure(self) -> None:
        """When a report is skipped, fail_skipped_report should mark it failed with the reason.

        Function under test: :func:`tests.fitness.fail_closed.fail_skipped_report`
        """
        # Arrange
        report = _report("skipped", ("test_x.py", 1, "Skipped: no database"))

        # Act
        fail_skipped_report(report)

        # Assert
        assert report.outcome == "failed"
        assert "no database" in str(report.longrepr)

    @pytest.mark.parametrize(
        "outcome",
        ["skipped", "passed", "failed"],
        ids=["skipped", "passed unexpectedly", "failed as expected"],
    )
    def test_an_xfail_report_becomes_a_failure(self, outcome: str) -> None:
        """When a report is marked xfail, fail_skipped_report should mark it failed.

        Function under test: :func:`tests.fitness.fail_closed.fail_skipped_report`
        """
        # Arrange
        report = _report(outcome, ("test_x.py", 1, "XFAIL"), wasxfail="known bug")

        # Act
        fail_skipped_report(report)

        # Assert
        assert report.outcome == "failed"
        assert not hasattr(report, "wasxfail")

    def test_a_passed_report_is_left_alone(self) -> None:
        """When a report passed, fail_skipped_report should not change it.

        Function under test: :func:`tests.fitness.fail_closed.fail_skipped_report`
        """
        # Arrange
        report = _report("passed", None)

        # Act
        fail_skipped_report(report)

        # Assert
        assert report.outcome == "passed"


class TestTheHooksAreWired:
    """A throwaway copy of the real hook files, run in a child pytest."""

    def test_skips_under_a_fitness_folder_fail_the_child_run(self, tmp_path: Path) -> None:
        """When a child run holds skips, the hooks should fail those under tests/fitness/ only.

        Rule under test: the two conftest files turn skips under tests/fitness/ into failures.

        The child run holds a marked skip, a runtime skip, a module-level skip, a marked xfail,
        a runtime xfail and a runtime `importorskip` there; a test
        module outside the folder that imports a fitness helper which skips at module level
        (the collection hook's second branch); and a marked skip elsewhere that must stay a
        skip.
        """
        # Arrange
        fitness = tmp_path / "tests" / "fitness"
        fitness.mkdir(parents=True)
        for name in ("conftest.py", "fitness/conftest.py", "fitness/fail_closed.py"):
            shutil.copy(TESTS / name, tmp_path / "tests" / name)
        (tmp_path / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (fitness / "__init__.py").write_text("", encoding="utf-8")
        (fitness / "test_marked.py").write_text(
            "import pytest\n\n\n@pytest.mark.skip(reason='x')\ndef test_marked() -> None: ...\n\n\n"
            "def test_runtime() -> None:\n    pytest.skip('y')\n",
            encoding="utf-8",
        )
        (fitness / "test_xfail.py").write_text(
            "import pytest\n\n\n@pytest.mark.xfail(reason='a')\ndef test_marked_xfail() -> None:\n"
            "    assert False\n\n\ndef test_runtime_xfail() -> None:\n    pytest.xfail('b')\n\n\n"
            "def test_runtime_importorskip() -> None:\n"
            "    pytest.importorskip('no_such_module_for_fitness')\n",
            encoding="utf-8",
        )
        (fitness / "test_module.py").write_text(
            "import pytest\n\npytest.skip('z', allow_module_level=True)\n", encoding="utf-8"
        )
        (fitness / "helper.py").write_text(
            "import pytest\n\npytest.skip('w', allow_module_level=True)\n", encoding="utf-8"
        )
        (tmp_path / "tests" / "test_outside.py").write_text(
            "from tests.fitness import helper  # noqa: F401\n", encoding="utf-8"
        )
        (tmp_path / "tests" / "test_elsewhere.py").write_text(
            "import pytest\n\n\n@pytest.mark.skip(reason='kept')\ndef test_kept() -> None: ...\n",
            encoding="utf-8",
        )

        # Act
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-p",
                "no:cacheprovider",
                "-p",
                "no:testmon",
                "-q",
                "--continue-on-collection-errors",
            ],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )

        # Assert
        assert result.returncode == 1, result.stdout
        assert "1 skipped" in result.stdout  # the one outside tests/fitness/ keeps its skip
        assert "ERROR tests/fitness/test_marked.py::test_marked" in result.stdout
        assert "FAILED tests/fitness/test_marked.py::test_runtime" in result.stdout
        assert "FAILED tests/fitness/test_xfail.py::test_marked_xfail" in result.stdout
        assert "FAILED tests/fitness/test_xfail.py::test_runtime_xfail" in result.stdout
        assert "FAILED tests/fitness/test_xfail.py::test_runtime_importorskip" in result.stdout
        assert "ERROR tests/fitness/test_module.py" in result.stdout
        assert "ERROR tests/test_outside.py" in result.stdout
        assert "do not skip it" in result.stdout
