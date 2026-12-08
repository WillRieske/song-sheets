"""Pre-commit check: no tracked file or commit message holds a private term or home folder path.

Two things are looked for. **Private terms** are listed, one per line, in the untracked file
`.private-terms` in the repository root: the user's name, user name, church names, license
numbers, private folder names. A term matches in any capitals, with either slash or an escaped
backslash in a path, and with any kind of apostrophe, but never inside a longer word or number
(`12345` does not match in `123456`). A line starting `case:` is a term that matches only in
its own capitals (`case:Lorem` passes `lorem`). Blank lines and lines starting `#` are skipped.
**Home folder paths** need no list: a path such as `C:\\Users\\<name>`, `/Users/<name>` or
`/home/<name>` fails unless the name is a placeholder (`<you>`, `%USERNAME%`, `$USER`,
`{user}`) or a shared folder (`Public`, `Default`).

`.docx` files are read through their text and properties (see `check_no_song_words.read_lines`);
pictures and other media are skipped; any other file that cannot be read as text fails.

The hook runs at commit (staged files), on the commit message, and at push (the files the
pushed commits change, and every pushed commit's message, from the `PRE_COMMIT_FROM_REF` and
`PRE_COMMIT_TO_REF` that pre-commit sets), so a commit made by a merge, a cherry-pick or in
another clone is still checked before it leaves the machine. CI has no `.private-terms`; it
runs the home folder path check over every tracked file instead
(tests/fitness/test_no_home_paths.py).

The check never prints a term: it names the file and line, and the term's line number in
`.private-terms`.

Exit status: 0 clean; 1 a file or message holds a term or home path, or could not be checked;
2 the setup is wrong (`.private-terms` is missing, holds no terms, or has an empty `case:`
line).
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import NamedTuple

from check_no_song_words import APOSTROPHE_TABLE, MEDIA_KINDS, READ_ERRORS, read_lines

__all__ = [
    "TERMS_FILE_NAME",
    "Term",
    "find_problems",
    "main",
    "pushed_messages",
    "read_terms",
]

TERMS_FILE_NAME = ".private-terms"
REPO_ROOT = Path(__file__).resolve().parents[1]
CASE_PREFIX = "case:"
NO_COMMIT = "0" * 40
"""The commit ID git gives a ref that does not exist yet (a new branch on the remote)."""

# A home folder path, after `_normalize` has made every slash a `/`. The name stops at a slash,
# space, quote or character a file name cannot hold. `/Users` and `/home` count only where no
# word, dot or tilde comes before them, so `api.github.com/users/x` and `~/x` pass.
_HOME_PATH = re.compile(
    r"(?:\b[a-z]:/users|(?<![\w.~])/users|(?<![\w.~])/home)/([^/\s\"'`<>|*?:]*)", re.IGNORECASE
)
_PLACEHOLDER_STARTS = ("<", "%", "$", "{")
_SHARED_HOMES = frozenset({"", "public", "default", "all users"})
_SLASHES = re.compile(r"[\\/]+")
_WORD_CHAR = "0-9A-Za-z"


class Term(NamedTuple):
    """One private term, as read from line `line` of the terms file."""

    text: str
    case_sensitive: bool
    line: int
    pattern: re.Pattern[str]


def _normalize(text: str) -> str:
    """Return `text` with every apostrophe made `'` and every run of slashes made one `/`."""
    return _SLASHES.sub("/", text.translate(APOSTROPHE_TABLE))


def _term_pattern(text: str, *, case_sensitive: bool) -> re.Pattern[str]:
    """Return the pattern that finds `text` where no letter or digit adjoins it."""
    body = re.escape(_normalize(text))
    flags = 0 if case_sensitive else re.IGNORECASE
    return re.compile(rf"(?<![{_WORD_CHAR}]){body}(?![{_WORD_CHAR}])", flags)


def read_terms(path: Path) -> list[Term]:
    """Return the terms listed in `path`.

    Raises `FileNotFoundError` when the file is missing or holds no terms, and `ValueError`
    naming the line when a `case:` line has nothing after it.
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


def find_problems(lines: Iterable[str], terms: Sequence[Term]) -> list[tuple[int, str]]:
    """Return `(line number, reason)` for each line holding a term or a home folder path.

    A reason names the term by its line number in the terms file, never by its text.
    """
    problems = []
    for number, line in enumerate(lines, start=1):
        text = _normalize(line)
        for term in terms:
            if term.pattern.search(text):
                problems.append(
                    (number, f"holds the term on line {term.line} of {TERMS_FILE_NAME}")
                )
        if any(_names_a_user(match.group(1)) for match in _HOME_PATH.finditer(text)):
            problems.append((number, "holds a home folder path that names a user"))
    return problems


def pushed_messages(
    from_ref: str, to_ref: str, *, cwd: Path | None = None
) -> list[tuple[str, str]]:
    """Return `(commit ID, message)` for each commit a push sends: in `to_ref`, not `from_ref`.

    A `from_ref` that is empty or all zeros (a new branch on the remote) means every commit
    in `to_ref` that no remote-tracking branch holds.
    """
    new_branch = not from_ref.strip("0")
    revisions = [to_ref, "--not", "--remotes"] if new_branch else [f"{from_ref}..{to_ref}"]
    done = subprocess.run(
        ["git", "log", "--format=%H%n%B%x00", *revisions],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    found = []
    for entry in done.stdout.split("\x00"):
        commit, _, message = entry.strip("\n").partition("\n")
        if commit:
            found.append((commit, message.strip("\n")))
    return found


def _check_file(path: Path, terms: Sequence[Term]) -> bool:
    """Print each problem in `path`; return True when it has one or cannot be checked."""
    if not path.is_file():
        print(f"{path}: is not a file, so it was not checked", file=sys.stderr)
        return True
    if path.suffix.lower() in MEDIA_KINDS:
        return False
    try:
        lines = read_lines(path)
    except READ_ERRORS:
        print(f"{path}: could not be read, so it was not checked", file=sys.stderr)
        return True
    problems = find_problems(lines, terms)
    for number, reason in problems:
        print(f"{path}:{number}: {reason}")
    return bool(problems)


def _check_pushed_messages(terms: Sequence[Term]) -> bool:
    """Print each problem in a pushed commit's message; return True when there is one."""
    from_ref = os.environ.get("PRE_COMMIT_FROM_REF", "")
    to_ref = os.environ.get("PRE_COMMIT_TO_REF", "")
    if not to_ref or to_ref == NO_COMMIT:
        return False
    failed = False
    for commit, message in pushed_messages(from_ref, to_ref):
        for number, reason in find_problems(message.splitlines(), terms):
            print(f"commit {commit[:10]} message line {number}: {reason}")
            failed = True
    return failed


def main(argv: Sequence[str] | None = None) -> int:
    """Check the files named in `argv`, and at push the pushed commits' messages.

    Returns 0 when nothing holds a term or home path, 1 when something does or cannot be
    checked, and 2 when the setup is wrong.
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
    except (ValueError, UnicodeDecodeError) as error:
        print(f"no-private-terms: cannot run. {error}", file=sys.stderr)
        return 2

    failed = False
    for path in args.files:
        failed = _check_file(path, terms) or failed
    failed = _check_pushed_messages(terms) or failed
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
