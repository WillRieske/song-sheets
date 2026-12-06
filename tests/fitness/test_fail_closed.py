"""Fitness functions: a skipped or xfail test under tests/fitness/ fails the run."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.fitness.fail_closed import fail_skipped_report, unreachable_tests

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


class TestUnreachableTests:
    """Tests of unreachable_tests."""

    @pytest.mark.parametrize(
        ("name", "source"),
        [
            ("test_a.py", "__test__ = False\n"),
            ("test_a.py", "class TestA:\n    __test__ = False\n"),
            ("test_a.py", "class TestA:\n    pass\n\n\nTestA.__test__ = False\n"),
            ("test_a.py", "__test__: bool = False\n"),
            ("a_helper.py", "def test_a() -> None: ...\n"),
            ("a_helper.py", "class TestA:\n    def test_a(self) -> None: ...\n"),
            ("test_a.py", "def broken(:\n"),
        ],
        ids=[
            "module flag",
            "class flag",
            "attribute flag",
            "annotated flag",
            "test function in an uncollected file",
            "test class in an uncollected file",
            "syntax error",
        ],
    )
    def test_a_test_that_pytest_would_not_run_is_reported(
        self, tmp_path: Path, name: str, source: str
    ) -> None:
        """When a file switches a test off or hides one, unreachable_tests should report it.

        Function under test: :func:`tests.fitness.fail_closed.unreachable_tests`
        """
        # Arrange
        (tmp_path / name).write_text(source, encoding="utf-8")

        # Act
        found = unreachable_tests(tmp_path)

        # Assert
        assert len(found) == 1
        assert found[0].startswith(name)

    @pytest.mark.parametrize(
        ("name", "source"),
        [
            ("test_a.py", "class TestA:\n    def test_a(self) -> None: ...\n"),
            ("a_test.py", "def test_a() -> None: ...\n"),
            ("helper.py", "def build() -> None: ...\n\n\nclass Builder: ...\n"),
        ],
        ids=["collected module", "collected by suffix", "helper without tests"],
    )
    def test_ordinary_files_are_not_reported(self, tmp_path: Path, name: str, source: str) -> None:
        """When a file is collected, or a helper holds no test, unreachable_tests should be quiet.

        Function under test: :func:`tests.fitness.fail_closed.unreachable_tests`
        """
        # Arrange
        (tmp_path / name).write_text(source, encoding="utf-8")
        cache = tmp_path / "__pycache__"
        cache.mkdir()
        (cache / "x.py").write_text("__test__ = False\n", encoding="utf-8")

        # Act
        found = unreachable_tests(tmp_path)

        # Assert
        assert found == []

    def test_a_file_in_a_subfolder_is_read(self, tmp_path: Path) -> None:
        """When a nested file switches a test off, unreachable_tests should report its path.

        Function under test: :func:`tests.fitness.fail_closed.unreachable_tests`
        """
        # Arrange
        (tmp_path / "deep").mkdir()
        (tmp_path / "deep" / "test_a.py").write_text("__test__ = False\n", encoding="utf-8")

        # Act
        found = unreachable_tests(tmp_path)

        # Assert
        assert [line.split(":")[0] for line in found] == ["deep/test_a.py"]


def _child_project(tmp_path: Path) -> Path:
    """Copy the real hook files into `tmp_path` as a throwaway project; return its fitness dir."""
    fitness = tmp_path / "tests" / "fitness"
    fitness.mkdir(parents=True)
    for name in ("conftest.py", "fitness/conftest.py", "fitness/fail_closed.py"):
        shutil.copy(TESTS / name, tmp_path / "tests" / name)
    (tmp_path / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (fitness / "__init__.py").write_text("", encoding="utf-8")
    return fitness


def _run_child(tmp_path: Path) -> subprocess.CompletedProcess[str]:
    """Run pytest in the throwaway project, continuing past collection errors."""
    return subprocess.run(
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


class TestTheHooksAreWired:
    """A throwaway copy of the real hook files, run in a child pytest."""

    def test_skips_under_a_fitness_folder_fail_the_child_run(self, tmp_path: Path) -> None:
        """When a child run holds skips, the hooks should fail those under tests/fitness/ only.

        Rule under test: the two conftest files turn skips under tests/fitness/ into failures.

        The child run holds a marked skip, a runtime skip, a module-level skip, a marked xfail,
        a runtime xfail and a runtime `importorskip` there; a fitness module that imports a
        helper outside the folder which skips at module level (the collection hook's first
        branch: the collector is a fitness one); a test module outside the folder that imports
        a fitness helper which skips at module level (the second branch: the skip was raised
        from a fitness file); a marked skip elsewhere, and a module-level skip elsewhere,
        which must both stay skips.
        """
        # Arrange
        fitness = _child_project(tmp_path)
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
        (tmp_path / "tests" / "outside_helper.py").write_text(
            "import pytest\n\npytest.skip('v', allow_module_level=True)\n", encoding="utf-8"
        )
        (fitness / "test_imports_outside.py").write_text(
            "from tests import outside_helper  # noqa: F401\n", encoding="utf-8"
        )
        (tmp_path / "tests" / "test_outside.py").write_text(
            "from tests.fitness import helper  # noqa: F401\n", encoding="utf-8"
        )
        (tmp_path / "tests" / "test_elsewhere.py").write_text(
            "import pytest\n\n\n@pytest.mark.skip(reason='kept')\ndef test_kept() -> None: ...\n",
            encoding="utf-8",
        )
        (tmp_path / "tests" / "test_module_elsewhere.py").write_text(
            "import pytest\n\npytest.skip('x', allow_module_level=True)\n", encoding="utf-8"
        )

        # Act
        result = _run_child(tmp_path)

        # Assert
        assert result.returncode == 1, result.stdout
        # The two outside the folder keep their skips.
        assert "2 skipped" in result.stdout
        assert "ERROR tests/fitness/test_marked.py::test_marked" in result.stdout
        assert "FAILED tests/fitness/test_marked.py::test_runtime" in result.stdout
        assert "FAILED tests/fitness/test_xfail.py::test_marked_xfail" in result.stdout
        assert "FAILED tests/fitness/test_xfail.py::test_runtime_xfail" in result.stdout
        assert "FAILED tests/fitness/test_xfail.py::test_runtime_importorskip" in result.stdout
        assert "ERROR tests/fitness/test_module.py" in result.stdout
        assert "ERROR tests/fitness/test_imports_outside.py" in result.stdout
        assert "ERROR tests/test_outside.py" in result.stdout
        assert "do not skip it" in result.stdout

    @pytest.mark.parametrize(
        ("name", "source"),
        [
            (
                "test_off.py",
                "class TestOff:\n    __test__ = False\n\n    def test_a(self) -> None: ...\n",
            ),
            ("test_off.py", "__test__ = False\n\n\ndef test_a() -> None: ...\n"),
            ("off_test_helper.py", "def test_a() -> None: ...\n"),
        ],
        ids=["a class switched off", "a module switched off", "a test in an uncollected file"],
    )
    def test_a_test_that_is_never_collected_aborts_the_child_run(
        self, tmp_path: Path, name: str, source: str
    ) -> None:
        """When a fitness test is switched off or never collected, the child run should abort.

        Rule under test: `__test__` and a misnamed file drop tests with no report, so
        tests/conftest.py stops the run with a usage error naming the file.
        """
        # Arrange
        fitness = _child_project(tmp_path)
        (fitness / "test_fine.py").write_text("def test_fine() -> None: ...\n", encoding="utf-8")
        (fitness / name).write_text(source, encoding="utf-8")

        # Act
        result = _run_child(tmp_path)

        # Assert
        assert result.returncode == 4, result.stdout + result.stderr
        assert f"tests/fitness/{name}" not in result.stdout  # no test ran
        assert name in result.stderr
        assert "never collected" in result.stderr
