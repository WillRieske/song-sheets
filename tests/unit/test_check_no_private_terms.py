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
    """Clear what pre-commit sets at push, so only the push tests check pushed commits."""
    for name in ("PRE_COMMIT_FROM_REF", "PRE_COMMIT_TO_REF", "PRE_COMMIT_REMOTE_NAME"):
        monkeypatch.delenv(name, raising=False)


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


def _new_repo(tmp_path: Path) -> Path:
    """Make an empty repository on branch `main` and return it."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.name", "Lorem")
    _git(repo, "config", "user.email", "lorem@example.com")
    _git(repo, "config", "commit.gpgsign", "false")
    _git(repo, "config", "core.hooksPath", str(tmp_path / "no-hooks"))
    return repo


def _commit(
    repo: Path,
    message: str,
    files: dict[str, str] | None = None,
    author: str = "Lorem <lorem@example.com>",
) -> str:
    """Write `files`, record everything with `message` and `author`, and return the commit ID."""
    for name, text in (files or {}).items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "--allow-empty", "--no-verify", f"--author={author}", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _add_remote(repo: Path, tmp_path: Path, *, push: bool) -> None:
    """Add a bare repository as remote `origin`, and send `main` to it when `push` is set."""
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "-q", "--bare", str(remote))
    _git(repo, "remote", "add", "origin", str(remote))
    if push:
        _git(repo, "push", "-q", "--no-verify", "origin", "main")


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

    def test_a_file_named_with_a_term_fails(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a checked file's name holds a term, main should return 1 and say so.

        Function under test: :func:`check_no_private_terms.main`
        """
        # Arrange
        terms_file = _terms_file(tmp_path, "Lorem Ipsum")
        tracked = tmp_path / "Lorem Ipsum notes.md"
        tracked.write_text("dolor sit amet", encoding="utf-8")

        # Act
        status = check.main(["--terms-file", str(terms_file), str(tracked)])

        # Assert
        assert status == 1
        assert "its name holds the term" in capsys.readouterr().out

    def test_a_missing_file_fails_as_unchecked(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a named file does not exist, main should return 1 and say it was not checked.

        Function under test: :func:`check_no_private_terms.main`
        """
        # Arrange
        terms_file = _terms_file(tmp_path, "Lorem Ipsum")
        missing = tmp_path / "gone.md"

        # Act
        status = check.main(["--terms-file", str(terms_file), str(missing)])

        # Assert
        assert status == 1
        assert "is not a file" in capsys.readouterr().err

    def test_a_picture_is_not_read(self, tmp_path: Path) -> None:
        """When a picture holds a term's bytes, main should skip it and return 0.

        Function under test: :func:`check_no_private_terms.main`
        """
        # Arrange
        terms_file = _terms_file(tmp_path, "Lorem Ipsum")
        picture = tmp_path / "shot.png"
        picture.write_bytes(bytes((0x89,)) + b"PNG" + bytes(8) + b"Lorem Ipsum")

        # Act
        status = check.main(["--terms-file", str(terms_file), str(picture)])

        # Assert
        assert status == 0

    def test_a_terms_path_that_is_a_folder_stops_with_status_2(self, tmp_path: Path) -> None:
        """When the terms file path is a folder, main should return 2.

        Function under test: :func:`check_no_private_terms.main`
        """
        # Arrange
        folder = tmp_path / ".private-terms"
        folder.mkdir()
        tracked = tmp_path / "notes.md"
        tracked.write_text("dolor", encoding="utf-8")

        # Act
        status = check.main(["--terms-file", str(folder), str(tracked)])

        # Assert
        assert status == 2


class TestFindProblemsAcrossGaps:
    """Tests of find_problems on terms split by line breaks and other gaps, and escapes."""

    def test_a_term_wrapped_onto_the_next_line_is_found_on_its_first_line(
        self, tmp_path: Path
    ) -> None:
        """When a two-word term is split by a line break, it should be found on line 2.

        Function under test: :func:`check_no_private_terms.find_problems`
        """
        # Arrange
        terms = check.read_terms(_terms_file(tmp_path, "Lorem Ipsum"))
        lines = ["first line", "a note on lorem", "ipsum and more"]

        # Act
        problems = check.find_problems(lines, terms)

        # Assert
        assert [number for number, _ in problems] == [2]

    @pytest.mark.parametrize(
        "line",
        ["Lorem-Ipsum", "lorem_ipsum", "Lorem  Ipsum", f"Lorem{chr(0xA0)}Ipsum"],
        ids=["hyphen", "underscore", "two-spaces", "no-break-space"],
    )
    def test_a_term_split_by_other_gaps_is_found(self, line: str, tmp_path: Path) -> None:
        """When a term's words are joined by a hyphen, underscore or other space, it should match.

        Function under test: :func:`check_no_private_terms.find_problems`
        """
        # Arrange
        terms = check.read_terms(_terms_file(tmp_path, "Lorem Ipsum"))

        # Act
        problems = check.find_problems([line], terms)

        # Assert
        assert [number for number, _ in problems] == [1]

    @pytest.mark.parametrize(
        "line",
        [
            "Lorem&#39;s Ipsum",
            f"Lorem{BACKSLASH}u2019s Ipsum",
            "Lorem%27s%20Ipsum",
        ],
        ids=["html", "json", "url"],
    )
    def test_an_escaped_term_is_found(self, line: str, tmp_path: Path) -> None:
        """When a term is written with escapes, find_problems should decode and find it.

        Function under test: :func:`check_no_private_terms.find_problems`
        """
        # Arrange
        terms = check.read_terms(_terms_file(tmp_path, "Lorem's Ipsum"))

        # Act
        problems = check.find_problems([line], terms)

        # Assert
        assert [number for number, _ in problems] == [1]

    @pytest.mark.parametrize(
        "line",
        [f"/c/{USERS}/lorem/x", f"cd /C/{USERS}/lorem", f"/mnt/c/{USERS}/lorem/dev"],
        ids=["git-bash", "git-bash-capital", "wsl"],
    )
    def test_a_git_bash_or_wsl_home_path_is_found(self, line: str) -> None:
        """When a Git Bash or WSL path names a user's home folder, it should be found.

        Function under test: :func:`check_no_private_terms.find_problems`
        """
        # Arrange
        terms: list[check.Term] = []

        # Act
        problems = check.find_problems([line], terms)

        # Assert
        assert len(problems) == 1
        assert "home folder path" in problems[0][1]


class TestPushedCommits:
    """Tests of pushed_commits."""

    def test_lists_only_the_commits_the_remote_lacks(self, tmp_path: Path) -> None:
        """When the remote has the first commit, pushed_commits should list the later two.

        Function under test: :func:`check_no_private_terms.pushed_commits`
        """
        # Arrange
        repo = _new_repo(tmp_path)
        _commit(repo, "first")
        _add_remote(repo, tmp_path, push=True)
        second = _commit(repo, "second")
        third = _commit(repo, "third")

        # Act
        commits = check.pushed_commits("", "origin", cwd=repo)

        # Assert
        assert commits == [third, second]

    def test_a_new_empty_remote_lists_every_commit(self, tmp_path: Path) -> None:
        """When the remote has nothing yet, pushed_commits should list the whole history.

        Function under test: :func:`check_no_private_terms.pushed_commits`
        """
        # Arrange
        repo = _new_repo(tmp_path)
        first = _commit(repo, "first")
        second = _commit(repo, "second")
        _add_remote(repo, tmp_path, push=False)

        # Act
        commits = check.pushed_commits("", "origin", cwd=repo)

        # Assert
        assert sorted(commits) == sorted([first, second])

    def test_other_local_branches_and_tags_are_listed(self, tmp_path: Path) -> None:
        """When another branch and a tag hold unpushed commits, pushed_commits should list them.

        Function under test: :func:`check_no_private_terms.pushed_commits`
        """
        # Arrange
        repo = _new_repo(tmp_path)
        _commit(repo, "first")
        _add_remote(repo, tmp_path, push=True)
        _git(repo, "checkout", "-q", "-b", "side")
        side = _commit(repo, "on a side branch")
        _git(repo, "checkout", "-q", "main")
        _git(repo, "checkout", "-q", "--detach")
        tagged = _commit(repo, "tagged only")
        _git(repo, "tag", "v1")
        _git(repo, "checkout", "-q", "main")

        # Act
        commits = check.pushed_commits("", "origin", cwd=repo)

        # Assert
        assert sorted(commits) == sorted([side, tagged])


class TestMainAtPush:
    """Tests of main at push, over the commits the remote does not have."""

    @staticmethod
    def _push_env(monkeypatch: pytest.MonkeyPatch, repo: Path, to_ref: str = "") -> None:
        """Make main act as pre-commit's pre-push stage does, inside `repo`."""
        monkeypatch.chdir(repo)
        monkeypatch.setenv("PRE_COMMIT_REMOTE_NAME", "origin")
        if to_ref:
            monkeypatch.setenv("PRE_COMMIT_TO_REF", to_ref)

    def test_a_term_added_then_removed_still_fails(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When one pushed commit adds a term and the next removes it, main should return 1.

        Function under test: :func:`check_no_private_terms.main`
        """
        # Arrange
        terms_file = _terms_file(tmp_path, "Lorem Ipsum")
        repo = _new_repo(tmp_path)
        _commit(repo, "first", {"notes.md": "clean"})
        _add_remote(repo, tmp_path, push=True)
        added = _commit(repo, "add", {"notes.md": "clean" + chr(10) + "by lorem ipsum"})
        removed = _commit(repo, "remove", {"notes.md": "clean"})
        self._push_env(monkeypatch, repo, removed)

        # Act
        status = check.main(["--terms-file", str(terms_file)])

        # Assert
        assert status == 1
        assert f"commit {added[:10]} notes.md:2:" in capsys.readouterr().out

    def test_a_pushed_message_holding_a_term_fails(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When a pushed commit's message holds a term, main should name the commit and line.

        Function under test: :func:`check_no_private_terms.main`
        """
        # Arrange
        terms_file = _terms_file(tmp_path, "Lorem Ipsum")
        repo = _new_repo(tmp_path)
        _commit(repo, "first")
        _add_remote(repo, tmp_path, push=True)
        bad = _commit(repo, "fix for lorem ipsum")
        self._push_env(monkeypatch, repo, bad)

        # Act
        status = check.main(["--terms-file", str(terms_file)])

        # Assert
        assert status == 1
        assert f"commit {bad[:10]} message line 1:" in capsys.readouterr().out

    def test_an_author_name_holding_a_term_fails(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When a pushed commit's author name holds a term, main should say so.

        Function under test: :func:`check_no_private_terms.main`
        """
        # Arrange
        terms_file = _terms_file(tmp_path, "Lorem Ipsum")
        repo = _new_repo(tmp_path)
        bad = _commit(repo, "first", author="Lorem Ipsum <dolor@example.com>")
        _add_remote(repo, tmp_path, push=False)
        self._push_env(monkeypatch, repo)

        # Act
        status = check.main(["--terms-file", str(terms_file)])

        # Assert
        assert status == 1
        assert f"commit {bad[:10]} author name:" in capsys.readouterr().out

    def test_a_push_to_a_new_remote_with_no_refs_checks_the_root_commit(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When pre-commit passes no refs (a root push), main should still check every commit.

        Function under test: :func:`check_no_private_terms.main`
        """
        # Arrange
        terms_file = _terms_file(tmp_path, "Lorem Ipsum")
        repo = _new_repo(tmp_path)
        root = _commit(repo, "first", {"a.md": "lorem ipsum"})
        _commit(repo, "second", {"a.md": "clean"})
        _add_remote(repo, tmp_path, push=False)
        self._push_env(monkeypatch, repo)

        # Act
        status = check.main(["--terms-file", str(terms_file)])

        # Assert
        assert status == 1
        assert f"commit {root[:10]} a.md:1:" in capsys.readouterr().out

    def test_a_pushed_file_named_with_a_term_fails(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When a pushed commit adds a file whose name holds a term, main should say so.

        Function under test: :func:`check_no_private_terms.main`
        """
        # Arrange
        terms_file = _terms_file(tmp_path, "Lorem Ipsum")
        repo = _new_repo(tmp_path)
        _commit(repo, "first", {"Lorem Ipsum/notes.md": "clean"})
        _add_remote(repo, tmp_path, push=False)
        self._push_env(monkeypatch, repo)

        # Act
        status = check.main(["--terms-file", str(terms_file)])

        # Assert
        assert status == 1
        assert "Lorem Ipsum/notes.md: its name holds the term" in capsys.readouterr().out

    def test_a_clean_push_passes(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """When no pushed commit holds a term or home path, main should return 0.

        Function under test: :func:`check_no_private_terms.main`
        """
        # Arrange
        terms_file = _terms_file(tmp_path, "Lorem Ipsum")
        repo = _new_repo(tmp_path)
        _commit(repo, "first", {"a.md": "dolor sit amet"})
        _add_remote(repo, tmp_path, push=False)
        self._push_env(monkeypatch, repo)

        # Act
        status = check.main(["--terms-file", str(terms_file)])

        # Assert
        assert status == 0

    def test_a_git_failure_stops_with_status_2(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When git cannot list the commits (not a repository), main should return 2.

        Function under test: :func:`check_no_private_terms.main`
        """
        # Arrange
        terms_file = _terms_file(tmp_path, "Lorem Ipsum")
        outside = tmp_path / "not-a-repo"
        outside.mkdir()
        monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
        self._push_env(monkeypatch, outside)

        # Act
        status = check.main(["--terms-file", str(terms_file)])

        # Assert
        assert status == 2
        assert "cannot run" in capsys.readouterr().err
