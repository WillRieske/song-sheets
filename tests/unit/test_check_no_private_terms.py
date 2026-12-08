"""Tests of scripts/check_no_private_terms.py, with Lorem Ipsum stand-ins for private terms."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import check_no_private_terms as check
from tests.docx_helpers import write_docx

BACKSLASH = chr(92)
# Built up in the tests, so this file holds no home folder path for the check to find.
USERS = "Users"
HOME = "home"
RIGHT_QUOTE = chr(0x2019)  # a curly apostrophe
CORE_NAMESPACE = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
DC_NAMESPACE = "http://purl.org/dc/elements/1.1/"


@pytest.fixture(autouse=True)
def _not_a_push(monkeypatch: pytest.MonkeyPatch) -> None:
    """Clear the push refs pre-commit sets, so only the push test reads pushed messages."""
    monkeypatch.delenv("PRE_COMMIT_FROM_REF", raising=False)
    monkeypatch.delenv("PRE_COMMIT_TO_REF", raising=False)


def _terms_file(tmp_path: Path, *lines: str) -> Path:
    """Write a terms file holding `lines` and return its path."""
    path = tmp_path / ".private-terms"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _git(cwd: Path, *args: str) -> str:
    """Run git in `cwd` and return its output, stripped."""
    done = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True, encoding="utf-8"
    )
    return done.stdout.strip()


def _repo_with_commits(tmp_path: Path, *messages: str) -> tuple[Path, list[str]]:
    """Make a repository with one empty commit per message; return it and the commit IDs."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.name", "Lorem")
    _git(repo, "config", "user.email", "lorem@example.com")
    _git(repo, "config", "commit.gpgsign", "false")
    commits = []
    for message in messages:
        _git(repo, "commit", "-q", "--allow-empty", "--no-verify", "-m", message)
        commits.append(_git(repo, "rev-parse", "HEAD"))
    return repo, commits


class TestReadTerms:
    """Tests of read_terms."""

    def test_skips_blank_and_comment_lines_and_reads_case_prefix(self, tmp_path: Path) -> None:
        """When the file holds comments, blanks and a `case:` line, read_terms should keep two.

        Function under test: :func:`check_no_private_terms.read_terms`
        """
        # Arrange
        path = _terms_file(tmp_path, "# a comment", "", "  Lorem Ipsum  ", "case:Dolor")

        # Act
        terms = check.read_terms(path)

        # Assert
        assert [(term.text, term.case_sensitive, term.line) for term in terms] == [
            ("Lorem Ipsum", False, 3),
            ("Dolor", True, 4),
        ]

    def test_a_missing_file_raises_file_not_found(self, tmp_path: Path) -> None:
        """When the terms file does not exist, read_terms should raise FileNotFoundError.

        Function under test: :func:`check_no_private_terms.read_terms`
        """
        # Arrange
        path = tmp_path / ".private-terms"

        # Act
        with pytest.raises(FileNotFoundError) as raised:
            check.read_terms(path)

        # Assert
        assert ".private-terms" in str(raised.value)

    def test_a_file_with_no_terms_raises_file_not_found(self, tmp_path: Path) -> None:
        """When the terms file holds only comments, read_terms should raise FileNotFoundError.

        Function under test: :func:`check_no_private_terms.read_terms`
        """
        # Arrange
        path = _terms_file(tmp_path, "# nothing yet", "")

        # Act
        with pytest.raises(FileNotFoundError) as raised:
            check.read_terms(path)

        # Assert
        assert "no terms" in str(raised.value)

    def test_an_empty_case_line_raises_value_error_naming_the_line(self, tmp_path: Path) -> None:
        """When a line is `case:` with nothing after it, read_terms should raise naming line 2.

        Function under test: :func:`check_no_private_terms.read_terms`
        """
        # Arrange
        path = _terms_file(tmp_path, "Lorem", "case:  ")

        # Act
        with pytest.raises(ValueError) as raised:
            check.read_terms(path)

        # Assert
        assert "line 2" in str(raised.value)


class TestFindProblems:
    """Tests of find_problems."""

    def test_a_term_is_found_in_any_capitals_and_apostrophe(self, tmp_path: Path) -> None:
        """When a line holds a term in other capitals and a curly apostrophe, it should be found.

        Function under test: :func:`check_no_private_terms.find_problems`
        """
        # Arrange
        terms = check.read_terms(_terms_file(tmp_path, "Lorem's Ipsum"))
        lines = ["nothing here", f"see LOREM{RIGHT_QUOTE}S IPSUM folder"]

        # Act
        problems = check.find_problems(lines, terms)

        # Assert
        assert [number for number, _ in problems] == [2]
        assert "line 1 of .private-terms" in problems[0][1]

    def test_a_term_inside_a_longer_word_is_not_found(self, tmp_path: Path) -> None:
        """When a term is part of a longer word or number, find_problems should pass the line.

        Function under test: :func:`check_no_private_terms.find_problems`
        """
        # Arrange
        terms = check.read_terms(_terms_file(tmp_path, "dolor", "12345"))
        lines = ["dolorem ipsum", "number 123456", "odolor"]

        # Act
        problems = check.find_problems(lines, terms)

        # Assert
        assert problems == []

    def test_a_case_term_matches_only_its_own_capitals(self, tmp_path: Path) -> None:
        """When a term has `case:`, only the same capitals should be found.

        Function under test: :func:`check_no_private_terms.find_problems`
        """
        # Arrange
        terms = check.read_terms(_terms_file(tmp_path, "case:Dolor"))
        lines = ["it dolor sit", "ask Dolor first", "DOLOR"]

        # Act
        problems = check.find_problems(lines, terms)

        # Assert
        assert [number for number, _ in problems] == [2]

    @pytest.mark.parametrize(
        "line",
        [
            f"C:{BACKSLASH}Lorem Files{BACKSLASH}x",
            "C:/Lorem Files/x",
            f'"C:{BACKSLASH}{BACKSLASH}Lorem Files{BACKSLASH}{BACKSLASH}x"',
        ],
        ids=["backslash", "slash", "escaped"],
    )
    def test_a_path_term_is_found_whatever_the_slashes(self, line: str, tmp_path: Path) -> None:
        """When a path term is written with either slash or escaped, it should be found.

        Function under test: :func:`check_no_private_terms.find_problems`
        """
        # Arrange
        terms = check.read_terms(_terms_file(tmp_path, f"C:{BACKSLASH}Lorem Files"))

        # Act
        problems = check.find_problems([line], terms)

        # Assert
        assert [number for number, _ in problems] == [1]

    @pytest.mark.parametrize(
        "line",
        [
            f"C:{BACKSLASH}Users{BACKSLASH}lorem{BACKSLASH}AppData",
            f"c:/{USERS.lower()}/lorem/x",
            f"D:{BACKSLASH}{BACKSLASH}Users{BACKSLASH}{BACKSLASH}lorem",
            f"/{USERS}/lorem/dev",
            f"cd /{HOME}/lorem && ls",
        ],
        ids=["windows", "lower", "escaped", "mac", "linux"],
    )
    def test_a_home_folder_path_naming_a_user_is_found(self, line: str) -> None:
        """When a line holds a home folder path with a user name, it should be found.

        Function under test: :func:`check_no_private_terms.find_problems`
        """
        # Arrange
        terms: list[check.Term] = []

        # Act
        problems = check.find_problems([line], terms)

        # Assert
        assert len(problems) == 1
        assert "home folder path" in problems[0][1]

    @pytest.mark.parametrize(
        "line",
        [
            f"C:{BACKSLASH}Users{BACKSLASH}<you>{BACKSLASH}x",
            f"C:{BACKSLASH}Users{BACKSLASH}%USERNAME%{BACKSLASH}x",
            f"/{USERS}/$USER/dev",
            f"/{HOME}/{{user}}/x",
            f"C:{BACKSLASH}Users{BACKSLASH}Public{BACKSLASH}x",
            f"https://api.github.com/{USERS.lower()}/lorem",
            "~/.claude/hooks",
        ],
        ids=["angle", "percent", "dollar", "brace", "public", "url", "tilde"],
    )
    def test_a_placeholder_or_shared_home_path_is_not_found(self, line: str) -> None:
        """When a home path names a placeholder, a shared folder or is a URL, it should pass.

        Function under test: :func:`check_no_private_terms.find_problems`
        """
        # Arrange
        terms: list[check.Term] = []

        # Act
        problems = check.find_problems([line], terms)

        # Assert
        assert problems == []

    def test_the_message_never_holds_the_term(self, tmp_path: Path) -> None:
        """When a term is found, the reason should name its line in the file, not its text.

        Function under test: :func:`check_no_private_terms.find_problems`
        """
        # Arrange
        terms = check.read_terms(_terms_file(tmp_path, "Consectetur"))

        # Act
        problems = check.find_problems(["consectetur"], terms)

        # Assert
        assert "onsectetur" not in problems[0][1]


class TestPushedMessages:
    """Tests of pushed_messages."""

    def test_reads_the_messages_between_the_two_refs(self, tmp_path: Path) -> None:
        """When given two commits, pushed_messages should return each later commit and message.

        Function under test: :func:`check_no_private_terms.pushed_messages`
        """
        # Arrange
        repo, commits = _repo_with_commits(tmp_path, "first", "second", "third")

        # Act
        messages = check.pushed_messages(commits[0], commits[2], cwd=repo)

        # Assert
        assert messages == [(commits[2], "third"), (commits[1], "second")]

    def test_a_new_branch_reads_the_commits_no_remote_has(self, tmp_path: Path) -> None:
        """When the from-ref is all zeros, pushed_messages should read every unpushed commit.

        Function under test: :func:`check_no_private_terms.pushed_messages`
        """
        # Arrange
        repo, commits = _repo_with_commits(tmp_path, "first", "second")

        # Act
        messages = check.pushed_messages("0" * 40, commits[1], cwd=repo)

        # Assert
        assert sorted(messages) == sorted([(commits[0], "first"), (commits[1], "second")])


class TestMain:
    """Tests of main, the whole check."""

    def test_a_file_holding_a_term_fails_and_names_the_line(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a checked file holds a term on line 2, main should return 1 naming line 2.

        Function under test: :func:`check_no_private_terms.main`
        """
        # Arrange
        terms_file = _terms_file(tmp_path, "Lorem Ipsum")
        tracked = tmp_path / "notes.md"
        tracked.write_text("clean\nby lorem ipsum\n", encoding="utf-8")

        # Act
        status = check.main(["--terms-file", str(terms_file), str(tracked)])

        # Assert
        assert status == 1
        assert f"{tracked}:2:" in capsys.readouterr().out

    def test_a_clean_file_passes(self, tmp_path: Path) -> None:
        """When no checked file holds a term or home path, main should return 0.

        Function under test: :func:`check_no_private_terms.main`
        """
        # Arrange
        terms_file = _terms_file(tmp_path, "Lorem Ipsum")
        tracked = tmp_path / "notes.md"
        tracked.write_text("dolor sit amet\n", encoding="utf-8")

        # Act
        status = check.main(["--terms-file", str(terms_file), str(tracked)])

        # Assert
        assert status == 0

    def test_a_docx_property_holding_a_term_fails(self, tmp_path: Path) -> None:
        """When a `.docx` names a private term as its author, main should return 1.

        Function under test: :func:`check_no_private_terms.main`
        """
        # Arrange
        terms_file = _terms_file(tmp_path, "Lorem Ipsum")
        tracked = tmp_path / "sheet.docx"
        core = (
            f'<cp:coreProperties xmlns:cp="{CORE_NAMESPACE}" xmlns:dc="{DC_NAMESPACE}">'
            "<dc:creator>Lorem Ipsum</dc:creator></cp:coreProperties>"
        )
        write_docx(tracked, ["dolor sit amet"], parts={"docProps/core.xml": core})

        # Act
        status = check.main(["--terms-file", str(terms_file), str(tracked)])

        # Assert
        assert status == 1

    def test_a_missing_terms_file_stops_with_status_2(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the terms file is missing, main should return 2 and say how to make it.

        Function under test: :func:`check_no_private_terms.main`
        """
        # Arrange
        tracked = tmp_path / "notes.md"
        tracked.write_text("dolor\n", encoding="utf-8")

        # Act
        status = check.main(["--terms-file", str(tmp_path / ".private-terms"), str(tracked)])

        # Assert
        assert status == 2
        assert "cannot run" in capsys.readouterr().err

    def test_a_binary_file_of_unknown_kind_fails_as_unchecked(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a checked file cannot be read as text, main should return 1 and say so.

        Function under test: :func:`check_no_private_terms.main`
        """
        # Arrange
        terms_file = _terms_file(tmp_path, "Lorem Ipsum")
        tracked = tmp_path / "blob.bin"
        tracked.write_bytes(b"\x00\x01Lorem Ipsum")

        # Act
        status = check.main(["--terms-file", str(terms_file), str(tracked)])

        # Assert
        assert status == 1
        assert "could not be read" in capsys.readouterr().err

    def test_at_push_a_commit_message_holding_a_term_fails(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When a pushed commit's message holds a term, main should return 1 naming the commit.

        Function under test: :func:`check_no_private_terms.main`
        """
        # Arrange
        terms_file = _terms_file(tmp_path, "Lorem Ipsum")
        repo, commits = _repo_with_commits(tmp_path, "first", "fix for lorem ipsum")
        monkeypatch.chdir(repo)
        monkeypatch.setenv("PRE_COMMIT_FROM_REF", commits[0])
        monkeypatch.setenv("PRE_COMMIT_TO_REF", commits[1])

        # Act
        status = check.main(["--terms-file", str(terms_file)])

        # Assert
        assert status == 1
        assert f"commit {commits[1][:10]}" in capsys.readouterr().out
