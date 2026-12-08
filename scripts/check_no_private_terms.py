"""Pre-commit check: no tracked file or commit holds a private term or home folder path.

Two things are looked for. **Private terms** are listed, one per line, in the untracked file
`.private-terms` in the repository root: the user's name, user name, church names, license
numbers, private folder names. A term matches in any capitals, with either slash (or a doubled
backslash) in a path, with any kind of apostrophe, with its words split by any spaces, a line
break, a hyphen or an underscore, and through escapes (`%20`, an HTML character reference, a
backslash escape), but never inside a longer word or number (`12345` does not match in
`123456`). A line starting `case:` is a term that matches only in its own capitals
(`case:Lorem` passes `lorem`). Blank lines and lines starting `#` are skipped. **Home folder
paths** need no list: a path such as `C:/Users/<name>` (either slash), `/c/Users/<name>` (Git
Bash), `/mnt/c/Users/<name>` (WSL), `/Users/<name>` or `/home/<name>` fails unless the name is
a placeholder (`<you>`, `%USERNAME%`, `$USER`, `{user}`) or a shared folder (`Public`,
`Default`).

A file's name and path are checked as well as its contents. `.docx` files are read through
their text and properties (see `check_no_song_words.read_lines`); pictures and other media are
skipped; any other file that cannot be read as text fails.

When it runs:

- **At commit**, on the staged files, and on the commit message.
- **At push** (pre-commit sets `PRE_COMMIT_REMOTE_NAME`), on every commit the remote does not
  have yet: each commit reachable from the pushed ref (`PRE_COMMIT_TO_REF`), from any local
  branch or from any tag, that no remote-tracking branch of that remote holds. For each one it
  checks the message, the author and committer names and emails, and every file the commit
  adds or changes, as that commit has it. So a term added in one commit and removed in the
  next is still caught, and so is a commit from a merge, a cherry-pick, another clone or
  `--no-verify`. Checking every local branch and tag, not only the pushed ref, is deliberate:
  pre-commit runs the hook for the first ref of a push only, and a push to a new, empty remote
  passes no refs at all.

CI has no `.private-terms`; it runs the home folder path check over every tracked file instead
(tests/fitness/test_no_home_paths.py).

The check never prints a term: it names the file and line, and the term's line number in
`.private-terms`.

Exit status: 0 clean; 1 a file or commit holds a term or home path, or a file could not be
checked; 2 the check could not run (`.private-terms` is missing, unreadable, holds no terms,
or has an empty `case:` line; or git failed).
"""

from __future__ import annotations

import argparse
import bisect
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import NamedTuple

from check_no_song_words import (
    APOSTROPHE_TABLE,
    MEDIA_KINDS,
    READ_ERRORS,
    _unescape,
    read_lines,
)

__all__ = [
    "TERMS_FILE_NAME",
    "Term",
    "find_problems",
    "main",
    "pushed_commits",
    "read_terms",
]

TERMS_FILE_NAME = ".private-terms"
REPO_ROOT = Path(__file__).resolve().parents[1]
CASE_PREFIX = "case:"

# A home folder path, after `_normalize` has made every slash a `/`. The name stops at a slash,
# space, quote or character a file name cannot hold. A path not starting with a drive letter
# counts only where no word, dot or tilde comes before it, so `api.github.com/users/x` and
# `~/x` pass.
_HOME_PATH = re.compile(
    r"(?:\b[a-z]:/users|(?<![\w.~])(?:/mnt)?/[a-z]/users|(?<![\w.~])/users|(?<![\w.~])/home)"
    r"/([^/\s\"'`<>|*?:]*)",
    re.IGNORECASE,
)
_PLACEHOLDER_STARTS = ("<", "%", "$", "{")
_SHARED_HOMES = frozenset({"", "public", "default", "all users"})
_SLASHES = re.compile(r"[\\/]+")
_WORD_CHAR = "0-9A-Za-z"
_WORD_GAP = r"[\s_-]+"
_HOME_REASON = "holds a home folder path that names a user"


class Term(NamedTuple):
    """One private term, as read from line `line` of the terms file."""

    text: str
    case_sensitive: bool
    line: int
    pattern: re.Pattern[str]


class CheckError(Exception):
    """The check could not run (git failed)."""


def _normalize(text: str) -> str:
    """Return `text` with every apostrophe made `'` and every run of slashes made one `/`."""
    return _SLASHES.sub("/", text.translate(APOSTROPHE_TABLE))


def _term_pattern(text: str, *, case_sensitive: bool) -> re.Pattern[str]:
    """Return the pattern that finds `text`, its words split by any gap, as a whole word."""
    body = _WORD_GAP.join(re.escape(word) for word in _normalize(text).split())
    flags = 0 if case_sensitive else re.IGNORECASE
    return re.compile(rf"(?<![{_WORD_CHAR}]){body}(?![{_WORD_CHAR}])", flags)


def read_terms(path: Path) -> list[Term]:
    """Return the terms listed in `path`.

    Raises `FileNotFoundError` when the file is missing or holds no terms, `OSError` when it
    cannot be read, and `ValueError` naming the line when a `case:` line has nothing after it.
    """
    if not path.is_file():
        raise FileNotFoundError(f"{path} does not exist")
    terms = []
    for number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        case_sensitive = line.startswith(CASE_PREFIX)
        text = line.removeprefix(CASE_PREFIX).strip() if case_sensitive else line
        if not text:
            raise ValueError(f"{path}: line {number} is `case:` with no term after it")
        terms.append(
            Term(text, case_sensitive, number, _term_pattern(text, case_sensitive=case_sensitive))
        )
    if not terms:
        raise FileNotFoundError(f"{path} holds no terms")
    return terms


def _names_a_user(name: str) -> bool:
    """Return True when a home folder `name` is a real user's, not a placeholder or shared one."""
    return not name.startswith(_PLACEHOLDER_STARTS) and name.lower() not in _SHARED_HOMES


def _matches(text: str, terms: Sequence[Term]) -> Iterable[tuple[int, str]]:
    """Yield `(offset, reason)` for each term and home folder path found in `text`."""
    for term in terms:
        for match in term.pattern.finditer(text):
            yield match.start(), f"holds the term on line {term.line} of {TERMS_FILE_NAME}"
    for match in _HOME_PATH.finditer(text):
        if _names_a_user(match.group(1)):
            yield match.start(), _HOME_REASON


def find_problems(lines: Iterable[str], terms: Sequence[Term]) -> list[tuple[int, str]]:
    """Return `(line number, reason)` for each term or home folder path in `lines`.

    The lines are searched as one text, so a term wrapped onto the next line is found; it is
    reported on the line where it starts. Each line is searched as written and with its escapes
    decoded. A reason names a term by its line number in the terms file, never by its text.
    """
    raw = list(lines)
    found: set[tuple[int, str]] = set()
    for decode in (False, True):
        texts = [_normalize(_unescape(line) if decode else line) for line in raw]
        starts = [0]
        for text in texts[:-1]:
            starts.append(starts[-1] + len(text) + 1)
        for offset, reason in _matches("\n".join(texts), terms):
            found.add((bisect.bisect_right(starts, offset), reason))
    return sorted(found)


def _git(*args: str, cwd: Path | None = None) -> bytes:
    """Run git and return its output; raise `CheckError` when it fails."""
    try:
        done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", b"") or b""
        raise CheckError(
            f"git {' '.join(args[:2])} failed: {detail.decode('utf-8', 'replace').strip()}"
        ) from error
    return done.stdout


def pushed_commits(to_ref: str, remote: str, *, cwd: Path | None = None) -> list[str]:
    """Return the commits a push may send that the remote does not have yet.

    These are the commits reachable from `to_ref` (when given), any local branch or any tag,
    that no remote-tracking branch of `remote` holds (of any remote, when `remote` is empty).
    """
    include = [to_ref] if to_ref.strip("0") else []
    exclude = f"--remotes={remote}" if remote else "--remotes"
    output = _git("rev-list", *include, "--branches", "--tags", "--not", exclude, cwd=cwd)
    return output.decode("ascii").split()


def _changed_blobs(commit: str, *, cwd: Path | None = None) -> list[tuple[str, str]]:
    """Return `(path, blob ID)` for each file `commit` adds or changes, against every parent."""
    output = _git(
        "diff-tree", "-r", "-m", "--root", "--no-commit-id", "--no-renames", "-z",
        "--diff-filter=AMT", commit, cwd=cwd,
    )  # fmt: skip
    fields = output.decode("utf-8", "surrogateescape").split("\x00")
    found = {}
    for meta, path in zip(fields[0::2], fields[1::2], strict=False):
        if meta.startswith(":"):
            found[path] = meta.split()[3]
    return sorted(found.items())


def _name_problems(name: str, terms: Sequence[Term]) -> list[str]:
    """Return the reasons a file's repository path holds a term or home folder path."""
    return [f"its name {reason}" for _, reason in find_problems([name], terms)]


def _content_problems(path: Path, terms: Sequence[Term]) -> list[str] | None:
    """Return `line N: reason` for each problem in `path`'s contents; None if unreadable."""
    if path.suffix.lower() in MEDIA_KINDS:
        return []
    try:
        lines = read_lines(path)
    except READ_ERRORS:
        return None
    return [f"{number}: {reason}" for number, reason in find_problems(lines, terms)]


def _shown_name(path: Path) -> str:
    """Return the path to check as a file name: relative to the working folder when it can be."""
    if not path.is_absolute():
        return path.as_posix()
    try:
        return path.relative_to(Path.cwd()).as_posix()
    except ValueError:
        return path.name


def _check_file(path: Path, terms: Sequence[Term]) -> bool:
    """Print each problem in `path`; return True when it has one or cannot be checked."""
    failed = False
    for reason in _name_problems(_shown_name(path), terms):
        print(f"{path}: {reason}")
        failed = True
    if not path.is_file():
        print(f"{path}: is not a file, so it was not checked", file=sys.stderr)
        return True
    problems = _content_problems(path, terms)
    if problems is None:
        print(f"{path}: could not be read, so it was not checked", file=sys.stderr)
        return True
    for problem in problems:
        print(f"{path}:{problem}")
    return failed or bool(problems)


def _check_commit(commit: str, terms: Sequence[Term], folder: Path) -> bool:
    """Print each problem in one commit; return True when it has one."""
    short = commit[:10]
    failed = False
    meta = _git("show", "-s", "--format=%an%n%ae%n%cn%n%ce%n%B", commit)
    meta_lines = meta.decode("utf-8", "replace").splitlines()
    for number, reason in find_problems(meta_lines[:4], terms):
        role = ("author name", "author email", "committer name", "committer email")[number - 1]
        print(f"commit {short} {role}: {reason}")
        failed = True
    for number, reason in find_problems(meta_lines[4:], terms):
        print(f"commit {short} message line {number}: {reason}")
        failed = True
    for name, blob in _changed_blobs(commit):
        for reason in _name_problems(name, terms):
            print(f"commit {short} {name}: {reason}")
            failed = True
        copy = folder / f"{blob}{Path(name).suffix}"
        if not copy.exists():
            copy.write_bytes(_git("cat-file", "blob", blob))
        problems = _content_problems(copy, terms)
        if problems is None:
            print(f"commit {short} {name}: could not be read, so it was not checked")
            failed = True
            continue
        for problem in problems:
            print(f"commit {short} {name}:{problem}")
            failed = True
    return failed


def _check_push(terms: Sequence[Term]) -> bool:
    """At push, print each problem in the commits the remote lacks; return True on a problem."""
    remote = os.environ.get("PRE_COMMIT_REMOTE_NAME", "")
    to_ref = os.environ.get("PRE_COMMIT_TO_REF", "")
    if not remote and not to_ref:
        return False
    failed = False
    with tempfile.TemporaryDirectory(prefix="private-terms-") as folder:
        for commit in pushed_commits(to_ref, remote):
            failed = _check_commit(commit, terms, Path(folder)) or failed
    return failed


def main(argv: Sequence[str] | None = None) -> int:
    """Check the files named in `argv`, and at push every commit the remote does not have.

    Returns 0 when nothing holds a term or home path, 1 when something does or cannot be
    checked, and 2 when the check could not run.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0] if __doc__ else None)
    parser.add_argument("files", nargs="*", type=Path, help="files to check")
    parser.add_argument(
        "--terms-file",
        type=Path,
        default=REPO_ROOT / TERMS_FILE_NAME,
        help=f"file listing the private terms (default: {TERMS_FILE_NAME} in the repo root)",
    )
    args = parser.parse_args(argv)

    try:
        terms = read_terms(args.terms_file)
    except FileNotFoundError as error:
        print(
            f"no-private-terms: cannot run. {error}. Create {TERMS_FILE_NAME} in the "
            "repository root with one private term per line (see the README).",
            file=sys.stderr,
        )
        return 2
    except (OSError, ValueError, UnicodeDecodeError) as error:
        print(f"no-private-terms: cannot run. {error}", file=sys.stderr)
        return 2

    failed = False
    for path in args.files:
        failed = _check_file(path, terms) or failed
    try:
        failed = _check_push(terms) or failed
    except CheckError as error:
        print(f"no-private-terms: cannot run. {error}", file=sys.stderr)
        return 2
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
