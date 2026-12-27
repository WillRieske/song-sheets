"""Tests of the changed-lines run in scripts/mutation_run.py (`--changed-since`)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

import mutation_run as driver
from tests.mutation_helpers import fake_run_mutants

MODULE = "songsheets.chords"
OTHER = "songsheets.chordpro"

#: Line 3 ends a condition that starts on line 2.
SOURCE = """def f(a, b):
    return (a < 1
            and b == 2)


def g(a):
    # A comment.
    return a > 5
"""


def _git(repo: Path, *args: str) -> None:
    """Run git in `repo` as a made-up author, with no signing, hooks or line-ending changes."""
    settings = [
        "user.name=T",
        "user.email=t@example.com",
        "core.autocrlf=false",
        "commit.gpgsign=false",
        f"core.hooksPath={repo.parent / 'no-hooks'}",
    ]
    options = [part for setting in settings for part in ("-c", setting)]
    done = subprocess.run(
        ["git", *options, *args], cwd=repo, capture_output=True, text=True, encoding="utf-8"
    )
    if done.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {done.stderr.strip()}")


def _commit(repo: Path, message: str) -> None:
    """Record every change in `repo` under `message`."""
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A git repository whose pure core is two modules with SOURCE in them, committed once."""
    for module in (MODULE, OTHER):
        path = tmp_path / driver.module_path(module)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(SOURCE, encoding="utf-8", newline="\n")
    _git(tmp_path, "init", "-q", "-b", "main")
    _commit(tmp_path, "first")
    monkeypatch.setattr(driver, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(driver, "EVIDENCE_DIR", tmp_path / "docs" / "mutation")
    monkeypatch.setattr(driver, "COVERAGE_DIR", tmp_path / "coverage")
    monkeypatch.setattr(driver, "PURE_CORE", {MODULE: ("*.md",), OTHER: ("*.md",)})
    monkeypatch.setattr(driver, "expand_subset", lambda patterns, root: ["tests/test_x.py"])
    monkeypatch.setattr(driver, "run_sanity_check", lambda: None)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    return tmp_path


def _write(repo: Path, module: str, source: str) -> None:
    """Write a module's file, in its folder, which git may have removed."""
    path = repo / driver.module_path(module)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8", newline="\n")


def _edit(repo: Path, module: str, old: str, new: str) -> None:
    """Replace the one `old` in a module's file."""
    path = repo / driver.module_path(module)
    source = path.read_text(encoding="utf-8")
    assert source.count(old) == 1
    _write(repo, module, source.replace(old, new))


def _make_a_run_fail(repo: Path, failure: str) -> tuple[str, str]:
    """Set up a run that cannot start; return the ref to ask for and the reason it will give."""
    if failure == "unknown ref":
        return "no-such-ref", "git diff failed"
    _write(repo, MODULE, "def (:\n")
    return "HEAD", "cannot be mutated"


def _commit_source(repo: Path, module: str, source: str) -> None:
    """Make `source` the committed content of a module."""
    _write(repo, module, source)
    _commit(repo, "new source")


def _survivor(before: str = "a", after: str = "b") -> driver.Survivor:
    """A survivor of `MODULE` on line 3, with the given code."""
    return driver.Survivor(driver.Mutant(MODULE, 1, 3, 3, before, after), 3)


class TestModuleChanges:
    @pytest.mark.parametrize(
        ("old", "new", "expected"),
        [
            ("return a > 5", "return a > 6", {8}),
            ("a < 1\n            and b == 2)", "a < 1)", {2}),
            ("def g(a):\n    # A comment.\n    return a > 5\n", "", set()),
            ("return a > 5\n", "return a > 5\n\nx = 1\n", {10}),
        ],
        ids=["edited line", "two lines made one", "lines deleted", "lines added at the end"],
    )
    def test_the_lines_of_code_that_were_added_or_edited_count(
        self, repo: Path, old: str, new: str, expected: set[int]
    ) -> None:
        """When a file is edited, module_changes should give its new lines of code.

        Function under test: :func:`scripts.mutation_run.module_changes`
        """
        # Arrange
        _edit(repo, MODULE, old, new)
        # Act & Assert
        assert driver.module_changes(MODULE, "HEAD") == expected

    def test_a_form_feed_does_not_shift_the_lines(self, repo: Path) -> None:
        """When a line holds a form feed, module_changes should count lines as git does.

        Function under test: :func:`scripts.mutation_run.module_changes`

        Git and `ast` end a line only at a line feed, so the form feed ahead of the edited
        line must not add a line to the count.
        """
        # Arrange
        _edit(repo, MODULE, "def g(a):\n", "def g(a):\n    x = 1\x0c\n")
        _edit(repo, MODULE, "return a > 5", "return a > 6")
        # Act & Assert
        assert driver.module_changes(MODULE, "HEAD") == {7, 9}

    def test_a_module_file_that_cannot_be_read_is_refused(self, repo: Path) -> None:
        """When the module file is missing, module_changes should name it in the error.

        Function under test: :func:`scripts.mutation_run.module_changes`
        """
        # Arrange
        (repo / driver.module_path(MODULE)).unlink()
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match=r"chords\.py"):
            driver.module_changes(MODULE, "HEAD")

    def test_a_module_file_that_is_not_text_is_refused(self, repo: Path) -> None:
        """When the module file is not valid UTF-8, module_changes should name it in the error.

        Function under test: :func:`scripts.mutation_run.module_changes`
        """
        # Arrange
        (repo / driver.module_path(MODULE)).write_bytes(b"x = '\xff'\n")
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match=r"chords\.py"):
            driver.module_changes(MODULE, "HEAD")

    def test_a_file_with_windows_line_endings_maps_an_edit_to_its_own_line(
        self, repo: Path
    ) -> None:
        """When a CRLF file is edited on one line, module_changes should give exactly that line.

        Function under test: :func:`scripts.mutation_run.module_changes`

        The file is committed with CRLF line endings, and one line is edited with its CRLF kept.
        """
        # Arrange
        path = repo / driver.module_path(MODULE)
        path.write_bytes(SOURCE.replace("\n", "\r\n").encode("utf-8"))
        _commit(repo, "windows line endings")
        path.write_bytes(path.read_bytes().replace(b"a > 5", b"a > 6"))
        # Act & Assert
        assert driver.module_changes(MODULE, "HEAD") == {8}

    def test_a_ref_that_does_not_exist_is_refused(self, repo: Path) -> None:
        """When the ref does not exist, module_changes should raise MutationRunError.

        Function under test: :func:`scripts.mutation_run.module_changes`
        """
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match="git diff failed"):
            driver.module_changes(MODULE, "no-such-ref")

    def test_an_edited_line_counts_and_a_comment_does_not(self, repo: Path) -> None:
        """When a code line and a comment are edited, module_changes should give the code line.

        Function under test: :func:`scripts.mutation_run.module_changes`
        """
        # Arrange
        _edit(repo, MODULE, "b == 2", "b == 3")
        _edit(repo, MODULE, "# A comment.", "# Another.")
        # Act & Assert
        assert driver.module_changes(MODULE, "HEAD") == {3}

    def test_a_moved_file_counts_on_every_line_of_code(self, repo: Path) -> None:
        """When a file was moved away and back, module_changes should give every code line.

        Function under test: :func:`scripts.mutation_run.module_changes`

        Commit 2 moves `chords.py` to `old.py`, and commit 3 moves it back and edits one line.
        Against commit 2 the file is new: every line that is not blank or a comment.
        """
        # Arrange
        chords = driver.module_path(MODULE)
        old = "src/songsheets/old.py"
        _git(repo, "mv", chords, old)
        _commit(repo, "move away")
        _git(repo, "mv", old, chords)
        _edit(repo, MODULE, "b == 2", "b == 3")
        _commit(repo, "move back")
        # Act & Assert
        assert driver.module_changes(MODULE, "HEAD~1") == {1, 2, 3, 6, 8}

    def test_a_file_that_is_not_yet_added_counts_on_every_line_of_code(self, repo: Path) -> None:
        """When a deleted file is written again but not added, module_changes should give all.

        Function under test: :func:`scripts.mutation_run.module_changes`

        The file is deleted and the deletion committed, then the file is written again and left
        untracked. The ref is `HEAD`.
        """
        # Arrange
        _git(repo, "rm", "-q", driver.module_path(MODULE))
        _commit(repo, "delete")
        _write(repo, MODULE, SOURCE)
        # Act & Assert
        assert driver.module_changes(MODULE, "HEAD") == {1, 2, 3, 6, 8}

    def test_a_change_on_the_refs_branch_after_this_branch_left_it_is_not_ours(
        self, repo: Path
    ) -> None:
        """When the ref's branch moved on, module_changes should not count its edits.

        Function under test: :func:`scripts.mutation_run.module_changes`

        `feature` branches off `main`, then `main` edits line 8. The ref is `main`, and the
        diff starts at the merge base, so this branch changed nothing.
        """
        # Arrange
        _git(repo, "branch", "feature")
        _edit(repo, MODULE, "return a > 5", "return a > 6")
        _commit(repo, "main moves on")
        _git(repo, "checkout", "-q", "feature")
        # Act & Assert
        assert driver.module_changes(MODULE, "main") == set()


class TestRunChanged:
    def test_the_sanity_check_runs_once_before_the_mutants(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When mutants are chosen, run_changed should run the sanity check once, ahead of them.

        Function under test: :func:`scripts.mutation_run.run_changed`

        Both stand-ins add to one list, which must hold the sanity check first and only once.
        """
        # Arrange
        _edit(repo, MODULE, "b == 2", "b == 3")
        events: list[str] = []
        monkeypatch.setattr(driver, "run_sanity_check", lambda: events.append("sanity"))
        fake_run_mutants(monkeypatch)
        scoring_run = driver.run_mutants

        def recording_run(*args: Any) -> dict[str, Any]:
            events.append("mutants")
            return scoring_run(*args)

        monkeypatch.setattr(driver, "run_mutants", recording_run)
        # Act
        driver.run_changed([MODULE], "HEAD")
        # Assert
        assert events == ["sanity", "mutants"]

    def test_every_pure_core_test_file_is_handed_to_the_run(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the run starts, run_changed should hand run_mutants every pure-core test file.

        Function under test: :func:`scripts.mutation_run.run_changed`

        Only one module changed, but the tests of both are used: the three patterns of the
        two modules, in one list.
        """
        # Arrange
        _edit(repo, MODULE, "b == 2", "b == 3")
        monkeypatch.setattr(driver, "PURE_CORE", {MODULE: ("a_*.py",), OTHER: ("b_*.py", "c_*.py")})
        monkeypatch.setattr(driver, "expand_subset", lambda patterns, root: list(patterns))
        tests_seen: list[list[str]] = []
        fake_run_mutants(monkeypatch, tests_seen=tests_seen)
        # Act
        driver.run_changed([MODULE], "HEAD")
        # Assert
        assert tests_seen == [["a_*.py", "b_*.py", "c_*.py"]]

    def test_an_unreadable_record_does_not_change_the_exit_code(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a record cannot be read, run_changed should still end with its own exit code.

        Function under test: :func:`scripts.mutation_run.run_changed`

        The mutants ran, and one survived, so the code is 3 and not 2.
        """
        # Arrange
        _edit(repo, MODULE, "b == 2", "b == 3")
        driver.EVIDENCE_DIR.mkdir(parents=True)
        (driver.EVIDENCE_DIR / f"{MODULE}.json").write_text("{not json", encoding="utf-8")
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(repo / "summary.md"))
        fake_run_mutants(monkeypatch, {"a < 1 or b == 3": "survived"})
        # Act & Assert
        assert driver.run_changed([MODULE], "HEAD") == driver.SURVIVORS

    def test_a_survivor_is_shown_on_the_changed_line_of_its_module(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a mutant on an edited line survives, run_changed should warn on that line.

        Function under test: :func:`scripts.mutation_run.run_changed`

        The mutant `and to or` is recorded on line 2, and only line 3 was edited. The other
        module did not change, so none of its mutants is tried.
        """
        # Arrange
        _edit(repo, MODULE, "b == 2", "b == 3")
        page = repo / "summary.md"
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(page))
        runs = fake_run_mutants(monkeypatch, {"a < 1 or b == 3": "survived"})
        # Act
        code = driver.run_changed([MODULE, OTHER], "HEAD")
        # Assert
        assert code == driver.SURVIVORS
        assert {m.module for m in runs[0]} == {MODULE}
        change = "a < 1 and b == 3  ->  a < 1 or b == 3"
        warning = "::warning file=src/songsheets/chords.py,line=3::No test notices this change: "
        assert warning + change in capsys.readouterr().out.splitlines()
        assert "`src/songsheets/chords.py:3`" in page.read_text(encoding="utf-8")

    def test_no_changed_line_means_nothing_runs(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When no pure-core line changed, run_changed should pass without starting pytest.

        Function under test: :func:`scripts.mutation_run.run_changed`
        """
        # Arrange
        monkeypatch.setattr(driver, "run_sanity_check", lambda: pytest.fail("it started"))
        # Act
        code = driver.run_changed([MODULE], "HEAD")
        # Assert
        assert code == driver.PASSED
        assert "Nothing to check" in capsys.readouterr().out

    def test_a_change_in_both_modules_is_one_run_and_each_survivor_is_in_its_own_file(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When both modules changed, run_changed should ask for one run and keep them apart.

        Function under test: :func:`scripts.mutation_run.run_changed`

        `chords` gets `b == 3` on line 3 and `chordpro` gets `a > 6` on line 8, so each has
        mutants the other lacks. The mutant `a > 7` survives, and only `chordpro` has it: the
        one warning names `chordpro.py` and line 8.
        """
        # Arrange
        _edit(repo, MODULE, "b == 2", "b == 3")
        _edit(repo, OTHER, "a > 5", "a > 6")
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(repo / "summary.md"))
        runs = fake_run_mutants(monkeypatch, {"a > 7": "survived"})
        # Act
        code = driver.run_changed([MODULE, OTHER], "HEAD")
        # Assert
        assert code == driver.SURVIVORS
        assert len(runs) == 1
        assert {m.module for m in runs[0]} == {MODULE, OTHER}
        warnings = [line for line in capsys.readouterr().out.splitlines() if "::warning" in line]
        assert len(warnings) == 1
        assert "file=src/songsheets/chordpro.py,line=8::" in warnings[0]
        assert "chords.py" not in warnings[0]

    @pytest.mark.parametrize("failure", ["unknown ref", "file that does not parse"])
    def test_a_run_that_cannot_start_leaves_its_reason_on_the_page_and_raises_again(
        self,
        repo: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        failure: str,
    ) -> None:
        """When run_changed fails, it should show the reason and raise the same error again.

        Function under test: :func:`scripts.mutation_run.run_changed`

        The summary page holds the reason, the output holds an `::error::` line, and `main`
        still gets the error to end the run with code 2. The first case names a ref that does
        not exist; the second changes a file that is not valid Python.
        """
        # Arrange
        page = repo / "summary.md"
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(page))
        ref, reason = _make_a_run_fail(repo, failure)
        # Act
        with pytest.raises(driver.MutationRunError, match=reason):
            driver.run_changed([MODULE], ref)
        # Assert
        assert reason in page.read_text(encoding="utf-8")
        assert "::error::" in capsys.readouterr().out

    def test_a_module_that_changed_but_is_not_asked_for_is_ignored(
        self, repo: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When only a module outside `modules` changed, run_changed should check nothing.

        Function under test: :func:`scripts.mutation_run.run_changed`
        """
        # Arrange
        _edit(repo, OTHER, "b == 2", "b == 3")
        # Act
        code = driver.run_changed([MODULE], "HEAD")
        # Assert
        assert code == driver.PASSED
        assert "Nothing to check" in capsys.readouterr().out

    def test_a_changed_docstring_has_no_mutant(
        self, repo: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When only a docstring line changed, run_changed should pass and count no mutant.

        Function under test: :func:`scripts.mutation_run.run_changed`
        """
        # Arrange
        _edit(repo, MODULE, "# A comment.", '"""One line."""')
        # Act
        code = driver.run_changed([MODULE], "HEAD")
        # Assert
        assert code == driver.PASSED
        assert "0 mutants on 1 changed lines" in capsys.readouterr().out

    def test_a_comment_added_inside_a_condition_chooses_nothing(
        self, repo: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a comment line is added inside a condition, run_changed should check nothing.

        Function under test: :func:`scripts.mutation_run.run_changed`

        The comment sits on a line within the span of the `and` mutant, but it is not code.
        """
        # Arrange
        _edit(repo, MODULE, "a < 1\n            and", "a < 1\n            # note\n            and")
        # Act
        code = driver.run_changed([MODULE], "HEAD")
        # Assert
        assert code == driver.PASSED
        assert "Nothing to check" in capsys.readouterr().out

    def test_an_edited_decorator_chooses_the_mutants_on_its_line_only(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a decorator line is edited, run_changed should try the mutants on that line.

        Function under test: :func:`scripts.mutation_run.run_changed`

        The function under the decorator has a mutant of its own, which stays out.
        """
        # Arrange
        _commit_source(repo, MODULE, "@wrap(x > 1)\ndef h(a):\n    return a < 2\n")
        _edit(repo, MODULE, "x > 1", "x > 2")
        runs = fake_run_mutants(monkeypatch)
        # Act
        code = driver.run_changed([MODULE], "HEAD")
        # Assert
        assert code == driver.PASSED
        assert runs[0]
        assert {(m.first_line, m.last_line) for m in runs[0]} == {(1, 1)}

    def test_a_chained_comparison_is_shown_whole_in_the_warning(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a mutant of a chained comparison survives, run_changed should show it whole.

        Function under test: :func:`scripts.mutation_run.run_changed`
        """
        # Arrange
        _commit_source(repo, MODULE, "def f(a, b):\n    return a < b < 5\n")
        _edit(repo, MODULE, "< 5", "< 4")
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(repo / "summary.md"))
        fake_run_mutants(monkeypatch, {"a <= b < 4": "survived"})
        # Act
        driver.run_changed([MODULE], "HEAD")
        # Assert
        assert "No test notices this change: a < b < 4  ->  a <= b < 4" in capsys.readouterr().out

    def test_a_mutant_that_was_never_scored_makes_the_run_untrusted_beside_a_survivor(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When one mutant survives and one is in error, run_changed should be untrusted.

        Function under test: :func:`scripts.mutation_run.run_changed`

        The survivor is still shown as a warning, and the page says the run cannot be trusted.
        """
        # Arrange
        _edit(repo, MODULE, "b == 2", "b == 3")
        _edit(repo, MODULE, "return a > 5", "return a > 6")
        page = repo / "summary.md"
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(page))
        fake_run_mutants(monkeypatch, {"a < 1 or b == 3": "survived", "a > 7": "error"})
        # Act
        code = driver.run_changed([MODULE], "HEAD")
        # Assert
        assert code == driver.UNTRUSTED
        assert "::warning file=src/songsheets/chords.py,line=3::" in capsys.readouterr().out
        assert "cannot be trusted" in page.read_text(encoding="utf-8")

    def test_a_pardoned_mutant_on_a_changed_line_passes(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When every mutant on the changed lines is pardoned, run_changed should pass.

        Function under test: :func:`scripts.mutation_run.run_changed`
        """
        # Arrange
        _edit(repo, MODULE, "b == 2", "b == 3")
        fake_run_mutants(monkeypatch, by_module={MODULE: "pardoned"})
        # Act & Assert
        assert driver.run_changed([MODULE], "HEAD") == driver.PASSED

    def test_a_run_in_which_every_mutant_is_zapped_passes_and_records_nothing(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When every mutant is zapped, run_changed should pass and write no record.

        Function under test: :func:`scripts.mutation_run.run_changed`
        """
        # Arrange
        _edit(repo, MODULE, "b == 2", "b == 3")
        fake_run_mutants(monkeypatch)
        # Act
        code = driver.run_changed([MODULE], "HEAD")
        # Assert
        assert code == driver.PASSED
        assert not driver.EVIDENCE_DIR.exists()


class TestCleanRecords:
    def test_only_records_without_an_unresolved_mutant_count(self, repo: Path) -> None:
        """When one record is clean and one is not, clean_records should count one.

        Function under test: :func:`scripts.mutation_run.clean_records`
        """
        # Arrange
        driver.EVIDENCE_DIR.mkdir(parents=True)
        for module, unresolved in ((MODULE, 0), (OTHER, 2)):
            record = {"summary": {"unresolved": unresolved}}
            path = driver.EVIDENCE_DIR / f"{module}.json"
            path.write_text(json.dumps(record), encoding="utf-8")
        # Act & Assert
        assert driver.clean_records() == 1

    def test_a_record_that_is_not_text_is_refused(self, repo: Path) -> None:
        """When a committed record is not valid UTF-8, clean_records should name the file.

        Function under test: :func:`scripts.mutation_run.clean_records`
        """
        # Arrange
        driver.EVIDENCE_DIR.mkdir(parents=True)
        (driver.EVIDENCE_DIR / f"{MODULE}.json").write_bytes(b'{"summary": "\xff"}')
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match=rf"{MODULE}\.json"):
            driver.clean_records()

    @pytest.mark.parametrize(
        "text",
        ["{not json", "{}", "[]", '{"summary": 5}'],
        ids=["corrupt JSON", "no summary", "not an object", "summary is not an object"],
    )
    def test_a_record_that_cannot_be_read_is_refused(self, repo: Path, text: str) -> None:
        """When a committed record is corrupt or has no summary, clean_records should refuse.

        Function under test: :func:`scripts.mutation_run.clean_records`

        The error names the record file.
        """
        # Arrange
        driver.EVIDENCE_DIR.mkdir(parents=True)
        (driver.EVIDENCE_DIR / f"{MODULE}.json").write_text(text, encoding="utf-8")
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match=rf"{MODULE}\.json"):
            driver.clean_records()

    def test_a_record_that_cannot_be_opened_is_refused(self, repo: Path) -> None:
        """When a record is a folder, clean_records should raise MutationRunError.

        Function under test: :func:`scripts.mutation_run.clean_records`
        """
        # Arrange
        (driver.EVIDENCE_DIR / f"{MODULE}.json").mkdir(parents=True)
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match=rf"{MODULE}\.json"):
            driver.clean_records()


class TestChangedLines:
    @pytest.mark.parametrize(
        ("diff", "expected"),
        [
            ("@@ -3 +3 @@\n-old\n+new\n", {3}),
            ("@@ -5,0 +6,2 @@\n+a\n+b\n", {6, 7}),
            ("@@ -3,2 +2,0 @@\n-a\n-b\n", set()),
            ("@@ -1 +1 @@\n-a\n+b\n@@ -9,0 +10,2 @@\n+c\n+d\n", {1, 10, 11}),
        ],
        ids=["one line", "lines added", "lines deleted", "two hunks"],
    )
    def test_the_new_lines_of_each_hunk_count(self, diff: str, expected: set[int]) -> None:
        """When given a unified=0 diff, changed_lines should give the new line numbers.

        Function under test: :func:`scripts.mutation_run.changed_lines`
        """
        # Act & Assert
        assert driver.changed_lines(diff) == expected


class TestMainChangedSince:
    @pytest.mark.parametrize("failure", ["unknown ref", "file that does not parse"])
    def test_a_run_that_cannot_start_ends_with_code_2_and_its_reason(
        self, repo: Path, capsys: pytest.CaptureFixture[str], failure: str
    ) -> None:
        """When the changed-lines run cannot start, main should exit 2 and say why on stderr.

        Function under test: :func:`scripts.mutation_run.main`
        """
        # Arrange
        ref, reason = _make_a_run_fail(repo, failure)
        # Act
        code = driver.main(["--changed-since", ref, MODULE])
        # Assert
        assert code == driver.UNTRUSTED
        assert reason in capsys.readouterr().err

    def test_a_failed_sanity_check_ends_with_code_2_before_any_mutant_runs(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the sanity check fails, main should exit 2 and start no mutant run.

        Function under test: :func:`scripts.mutation_run.main`

        A mutant is chosen, so the check is reached. The output holds an `::error::` line with
        the reason, and stderr says it too.
        """
        # Arrange
        _edit(repo, MODULE, "b == 2", "b == 3")

        def failing_check() -> None:
            raise driver.MutationRunError("sanity check: the runner scores non-kills as kills")

        monkeypatch.setattr(driver, "run_sanity_check", failing_check)
        runs = fake_run_mutants(monkeypatch)
        # Act
        code = driver.main(["--changed-since", "HEAD", MODULE])
        # Assert
        captured = capsys.readouterr()
        assert code == driver.UNTRUSTED
        assert runs == []
        errors = [line for line in captured.out.splitlines() if line.startswith("::error::")]
        assert len(errors) == 1
        assert "sanity check" in errors[0]
        assert "sanity check" in captured.err


class TestGit:
    def test_a_git_that_cannot_be_started_is_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When git cannot be started, _git should raise MutationRunError naming git.

        Function under test: :func:`scripts.mutation_run._git`
        """

        # Arrange
        def failing_start(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            raise FileNotFoundError("no git here")

        monkeypatch.setattr(subprocess, "run", failing_start)
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match=r"could not start git.*no git here"):
            driver._git("status")


class TestAppendToSummary:
    def test_the_text_is_added_to_the_page(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When GITHUB_STEP_SUMMARY names a file, _append_to_summary should add the text to it.

        Function under test: :func:`scripts.mutation_run._append_to_summary`
        """
        # Arrange
        page = repo / "summary.md"
        page.write_text("first\n", encoding="utf-8")
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(page))
        # Act
        driver._append_to_summary("second\n")
        # Assert
        assert page.read_text(encoding="utf-8") == "first\nsecond\n"

    def test_without_a_page_it_does_nothing(self, repo: Path) -> None:
        """When GITHUB_STEP_SUMMARY is unset, _append_to_summary should write no file.

        Function under test: :func:`scripts.mutation_run._append_to_summary`
        """
        # Act
        driver._append_to_summary("text\n")
        # Assert
        assert not list(repo.glob("*.md"))


class TestAnnotation:
    @pytest.mark.parametrize(("character", "escaped"), [("%", "%25"), ("\r", "%0D"), ("\n", "%0A")])
    def test_a_character_that_would_end_the_command_is_escaped(
        self, character: str, escaped: str
    ) -> None:
        """When the code holds `%`, a carriage return or a line feed, it should be escaped.

        Function under test: :func:`scripts.mutation_run._annotation`
        """
        # Arrange
        survivor = _survivor(before=f"a{character}b")
        # Act
        line = driver._annotation(survivor)
        # Assert
        assert line.endswith(f"No test notices this change: a{escaped}b  ->  b")


class TestReportToGithub:
    def test_without_a_summary_page_it_prints_and_writes_nothing(
        self, repo: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When there is no GITHUB_STEP_SUMMARY, report_to_github should do nothing.

        Function under test: :func:`scripts.mutation_run.report_to_github`
        """
        # Act
        driver.report_to_github("headline", [_survivor()])
        # Assert
        assert capsys.readouterr().out == ""
        assert not list(repo.glob("*.md"))

    def test_a_record_that_cannot_be_read_still_leaves_the_survivor_list(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a record is corrupt, report_to_github should still list the survivors.

        Function under test: :func:`scripts.mutation_run.report_to_github`

        The page names the record file in a line that says it could not be read, in place of
        the count of clean records, and the survivor is also shown as a warning.
        """
        # Arrange
        driver.EVIDENCE_DIR.mkdir(parents=True)
        (driver.EVIDENCE_DIR / f"{MODULE}.json").write_text("{not json", encoding="utf-8")
        page = repo / "summary.md"
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(page))
        # Act
        driver.report_to_github("headline", [_survivor()])
        # Assert
        text = page.read_text(encoding="utf-8")
        assert "`src/songsheets/chords.py:3`" in text
        unreadable = [line for line in text.splitlines() if "could not be read" in line]
        assert len(unreadable) == 1
        assert f"{MODULE}.json" in unreadable[0]
        assert "pure-core modules have a record" not in text
        assert "::warning" in capsys.readouterr().out

    def test_a_clean_record_for_every_module_meets_the_first_condition(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When every module has a clean record, the page should say so.

        Function under test: :func:`scripts.mutation_run.report_to_github`
        """
        # Arrange
        driver.EVIDENCE_DIR.mkdir(parents=True)
        for module in (MODULE, OTHER):
            record = {"summary": {"unresolved": 0}}
            path = driver.EVIDENCE_DIR / f"{module}.json"
            path.write_text(json.dumps(record), encoding="utf-8")
        page = repo / "summary.md"
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(page))
        # Act
        driver.report_to_github("headline", [])
        # Assert
        text = page.read_text(encoding="utf-8")
        assert "2 of 2" in text
        assert "The first condition for blocking a merge on a survivor is met." in text.splitlines()

    def test_without_records_the_first_condition_is_not_met(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When no module has a record, the page should count 0 of 2 and not claim the condition.

        Function under test: :func:`scripts.mutation_run.report_to_github`
        """
        # Arrange
        page = repo / "summary.md"
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(page))
        # Act
        driver.report_to_github("headline", [])
        # Assert
        text = page.read_text(encoding="utf-8")
        assert "0 of 2" in text
        assert "first condition" not in text
