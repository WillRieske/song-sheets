# Song Sheets File-Safety Layer (`files`) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Spec:** `docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md` (section 7.2,
goal 4, section 4.3's `--overwrite` and `--as` rules, decision D8, and the file-safety rows
of section 12.4)

**Goal:** Build `songsheets.files`, the library module every command will use to write into a
song or service folder: write under a temporary name and rename, refuse a file that a lock
file marks as open, make dated backups in `_backups`, replace a file only through the
`--overwrite` path, and check `--as` names.

**Architecture:** One standard-library-only module, `src/songsheets/files.py`, with no
first-party imports. It offers five public operations: `ensure_unlocked` (lock check),
`write_new` (write a file that must not exist yet), `make_backup` (dated copy into
`_backups`), `replace_with_backup` (the `--overwrite` steps of section 7.2 in order) and
`check_as_name` / `proposed_name` (the `--as` rules). Each failure is a subclass of one
`FileSafetyError`, raised with the file it was for unchanged and no temporary file left.
Comparing an existing sheet with a new build needs rendering, so that step (7.2 step 2)
stays with the command; this module treats only byte-for-byte equal contents as the same.

**Tech Stack:** Python 3.12, `uv`, pytest (with hypothesis and testmon), ruff, mypy (strict),
import-linter.

## Global Constraints

- **Python 3.12** through `uv`. **No runtime dependencies**: `files` imports only the
  standard library, and no `songsheets` module. The fitness test in
  `tests/fitness/test_pure_imports.py` checks every module listed in the import-linter
  layers contract, so once Task 1 lists `files` it checks that `files` imports only the
  standard library and the layers below its entry (`profile`, `metrics`, `chords`) and makes
  no dynamic import. Importing none of those lower layers is this plan's own rule, kept by
  review, not by a test.
- **Running tests.** Every command that runs tests is written
  `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <test files> -q --no-testmon`
  (an unwrapped pytest command is blocked by a hook; `--no-testmon` makes every run select
  every test in the files named, so a pass is a real pass). Inside a task, run only that
  task's test files; the whole suite runs once, in "After the last task". A wait on the
  machine-wide lock can be long, so run the command in the background when a tool call has a
  time limit. ruff, mypy, `lint-imports` and `pre-commit` commands need no wrapper.
- **No song words and no Scripture text** in any file: code, tests, fixtures, commit
  messages. Test file names and contents use Lorem Ipsum only (`Lorem Ipsum - G.docx`,
  `b"lorem ipsum"`). No personal names or home folder paths; write `<Songs folder>` for the
  user's Songs folder.
- **Every test uses `tmp_path`.** No test reads or writes the user's Songs folder or any
  service folder. This plan adds no `local` test.
- **Windows only** (spec section 10). `write_new` relies on `Path.rename` refusing a name
  that exists, which it does on Windows. The lock tests rely on Windows file names ignoring
  letter case. CI runs on Windows.
- **Unit test style** is the one in `~/.claude/development-methodology.md`: a docstring
  `When ..., <function> should ....` then a blank line and a `Function under test:` line,
  one `class Test<FunctionName>:` per function under test, `# Arrange` / `# Act` /
  `# Assert`, value-only variants as one parametrized test.
- **Commits**: conventional commits, `git add` and `git commit` in separate commands, no
  attribution lines. American spelling everywhere.
- **No release steps**: no task bumps the version or creates a tag.
- **Parallel plans.** Sibling plans for `render`, `compose`, `importers`, `service`,
  `paragraphs` and the rule checker may run at the same time in other worktrees. This plan
  edits two shared files, each in its own step of Task 1: `pyproject.toml` (one line of the
  layers contract) and `tests/fitness/test_pure_imports.py` (the expected module set and
  the `TestAllowedInternal` rows). Both follow "The wave-1 import layers" below, which all
  seven wave-1 plans share: `files` joins the `chordpro` entry, and every module above that
  entry (`check`, `importers`, `notes`, `service`, `compose`, `commands`, `cli`) has
  `"files"` in its row. Resolve a conflict by keeping every sibling's module, not by
  choosing one side. This plan does not touch `profile.py`, `README.md` or any `cli.py`.

## Scope

In scope (spec section 7.2 and the rows of section 12.4 that a library can satisfy on its
own):

| Spec rule | Where |
|---|---|
| `_backups` is on `profile`'s list of folders never read | Task 1 (a test ties `files.BACKUPS_FOLDER` to `profile.NEVER_READ_FOLDERS`) |
| A `.~lock.<name>#` file stops a write; message names the file, the lock's date and how to clear a leftover; the lock is never deleted; a lock for another file does not stop it | Task 2 |
| `service` checks every output for a lock before writing any | Task 2 (`ensure_unlocked` takes many targets) |
| Every file is written under a temporary name and renamed when complete; a stopped write leaves no file of the final name and no temporary file | Task 3 |
| Song sources and `--as` targets are written only where no file exists | Task 3 (`write_new`) |
| Dated backup names: date; then date and time with no colon; then a count; a backup is never replaced; if the copy cannot be made, stop | Task 4 |
| `--overwrite` steps in order: lock check, same-check, backup, temporary write and rename; any failure leaves the original untouched | Task 5 |
| `meta`: if the final rename fails, say the file may be open and remove the backup just made | Task 5 |
| `--as` takes a bare file name with the right ending that does not exist; the `(new)` name `build` proposes | Task 6 |

Out of scope, for the plans that call this module:

- Any `sheets` command, argument parsing and printing (`build`, `meta`, `import`,
  `service`, `catalog`), and `compose` and `render`.
- 7.2 step 2 for Word sheets: comparing the existing chart with the new build by rendering
  both (`check --against`). The command does that before it calls `replace_with_backup`.
- Refusing `--as` on a build of more than one sheet, or in a folder with no source: the
  command knows how many sheets it builds and whether a source exists.
- The catalog report, which the tool rewrites freely: the `catalog` plan decides how (see
  "Notes for the plans that use this module").
- Naming new files from the folder's existing charts (section 4.3, "Names for new files"):
  that is `compose`'s or `build`'s job.

## Dependencies

None on sibling wave-1 pieces: `files` imports only the standard library. The plans for
`sheets build`, `sheets meta`, `sheets import`, `sheets service` and `sheets catalog` depend
on the interface this plan produces (listed under "Notes for the plans that use this
module").

## The wave-1 import layers (the same text in all seven wave-1 plans)

The `files`, `render`, `compose`, `importers`, `service`, `paragraphs` (`notes`, `commands`,
`cli`) and rule checker (`check`) plans each add modules to the import-linter `layers`
contract in `pyproject.toml` and to `tests/fitness/test_pure_imports.py`. They may run in
parallel worktrees and merge in any order, or one after another on `main`. They all aim at
one final layout, so any order gives the same two files.

Once all seven have landed, the `layers` list reads:

```toml
layers = [
    "songsheets.cli",
    "songsheets.commands",
    "songsheets.compose",
    "songsheets.check | songsheets.importers | songsheets.notes | songsheets.service",
    "songsheets.chordpro | songsheets.placement | songsheets.docx_io | songsheets.files | songsheets.render",
    "songsheets.chords",
    "songsheets.metrics",
    "songsheets.profile",
]
```

Why each sits where it does: `files` and `render` import no `songsheets` module, so they join
the `chordpro` entry. `check`, `importers`, `notes` and `service` import only the six core
modules and none of each other, so they share one entry (two independent modules stacked as
two entries would wrongly let the upper one import the lower). `compose` sits above `service`:
its later combined-files work reads `service`'s `ResolvedService`. `commands` imports `notes`,
`check` and `render` now and every module later; `cli` imports `commands`.

In `tests/fitness/test_pure_imports.py`, the finished state is:

- `TestLoadRules.test_the_real_rules_are_the_six_modules_and_the_placement_pair` keeps its
  name. Its docstring's first line is
  `"""When the real pyproject.toml is read, LAYERS should hold every module.` and its
  `assert names == {...}` set names every module on the branch, in this order (the
  canonical order): `profile`, `metrics`, `chords`, `chordpro`, `placement`, `docx_io`,
  `files`, `render`, `check`, `importers`, `notes`, `service`, `compose`, `commands`, `cli`.
- `TestAllowedInternal.test_each_module_may_import_the_lower_layers` has these rows after
  the `docx_io` row, in this order, each set's names in the canonical order. A row lists
  exactly the modules in the entries below its module's entry:

  ```python
  ("files", {"profile", "metrics", "chords"}),
  ("render", {"profile", "metrics", "chords"}),
  ("check", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io", "files", "render"}),
  ("importers", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io", "files", "render"}),
  ("notes", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io", "files", "render"}),
  ("service", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io", "files", "render"}),
  ("compose", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io", "files", "render", "check", "importers", "notes", "service"}),
  ("commands", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io", "files", "render", "check", "importers", "notes", "service", "compose"}),
  ("cli", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io", "files", "render", "check", "importers", "notes", "service", "compose", "commands"}),
  ```

- `TestAllowedInternal.test_an_unknown_module_raises` asks for `"no_such_module"`, not
  `"compose"` (the `compose` plan makes this change, since `compose` becomes a real module).

**Merge recipe.** On any branch, the `layers` list and the rows are the final ones above with
every module that is not on the branch left out, and an entry left empty dropped. A module is
on the branch when its source is there or the step being carried out adds it. So the step
that adds a module:

1. puts it in the `layers` list in the entry the final list gives it, after the modules the
   final list puts before it in that entry; if no module of that entry is on the branch yet,
   it makes the entry, between the entries the final list puts around it;
2. adds its name to the `assert names == {...}` set, at its place in the canonical order;
3. adds its own row, at its place in the row order, listing only the modules on the branch
   that its final row lists;
4. adds its name, at its place in the canonical order, to the row of every module on the
   branch whose final row holds it.

Write a new or changed row on one line, then run
`uv run ruff format tests/fitness/test_pure_imports.py`, which splits the long ones. On a merge
conflict in either file, keep both sides' modules and write the lines out again from the final
layout; never pick one side.

## File Structure

| File | Responsibility | Task |
|---|---|---|
| `src/songsheets/files.py` (create) | The file-safety layer | 1 to 6 |
| `tests/unit/test_files.py` (create) | Unit tests of `files` | 1 to 6 |
| `pyproject.toml` (modify, shared) | Add `songsheets.files` to the `chordpro` entry of the import-linter layers contract | 1 |
| `tests/fitness/test_pure_imports.py` (modify, shared) | Add `files` to the real-rules test and the `allowed_internal` table | 1 |

Public interface after the last task:

```python
BACKUPS_FOLDER: str = "_backups"
LOCK_PREFIX: str = ".~lock."
LOCK_SUFFIX: str = "#"
TEMP_PREFIX: str = "~songsheets-"
TEMP_SUFFIX: str = ".tmp"
NEW_NOTE: str = "new"
MAX_NAME_TRIES: int = 1000

class FileSafetyError(Exception): ...
class FileLockedError(FileSafetyError):  # .locks: tuple[LockFile, ...]
class TargetExistsError(FileSafetyError): ...
class WriteError(FileSafetyError): ...
class BackupError(FileSafetyError): ...
class AsNameError(FileSafetyError): ...

@dataclass(frozen=True)
class LockFile:
    path: Path
    target: Path
    modified: datetime

def lock_path(target: Path) -> Path
def find_lock(target: Path) -> LockFile | None
def lock_message(lock: LockFile) -> str
def ensure_unlocked(targets: Iterable[Path]) -> None
def write_new(target: Path, data: bytes) -> None
def backup_names(name: str, now: datetime) -> Iterator[str]
def make_backup(original: Path, *, now: datetime | None = None) -> Path
def replace_with_backup(target: Path, data: bytes, *, now: datetime | None = None) -> Path | None
def check_as_name(name: str, *, folder: Path, suffix: str) -> Path
def proposed_name(target: Path) -> str
```

---

### Task 1: The `files` module, its constants and its place in the import rules

The module starts with its names and the base error. Two shared files then list it, each in
its own step so a merge conflict with a sibling plan is easy to see and settle.

**Files:**

- Create: `src/songsheets/files.py`
- Create: `tests/unit/test_files.py`
- Modify (shared): `pyproject.toml` (the first entry of the `layers` list)
- Modify (shared): `tests/fitness/test_pure_imports.py` (`test_the_real_rules_are_the_six_modules_and_the_placement_pair` and the `TestAllowedInternal` parameter table)

**Interfaces:**

- Consumes: `songsheets.profile.NEVER_READ_FOLDERS: tuple[str, ...]` (tests only).
- Produces: `BACKUPS_FOLDER`, `LOCK_PREFIX`, `LOCK_SUFFIX`, `TEMP_PREFIX`, `TEMP_SUFFIX`
  (all `str`), and `class FileSafetyError(Exception)`.

- [ ] **Step 1: Write the failing tests**

Create `tests/unit/test_files.py`:

```python
"""Unit tests for :mod:`songsheets.files`, the file-safety layer (spec section 7.2).

Every test works in pytest's ``tmp_path``; file names and contents are Lorem Ipsum.
"""

from __future__ import annotations

import pytest

from songsheets import profile
from songsheets.files import (
    BACKUPS_FOLDER,
    LOCK_PREFIX,
    LOCK_SUFFIX,
    TEMP_PREFIX,
    TEMP_SUFFIX,
)


class TestNames:
    """Tests of the folder and file names :mod:`songsheets.files` uses."""

    def test_backups_folder_is_never_read(self) -> None:
        """When profile's never-read folders are listed, they should hold the backups folder.

        Function under test: :data:`songsheets.files.BACKUPS_FOLDER`
        """
        assert BACKUPS_FOLDER in profile.NEVER_READ_FOLDERS

    @pytest.mark.parametrize("sheet_suffix", [".docx", ".cho", ".lnk", ".txt"])
    def test_temporary_files_never_look_like_sheets(self, sheet_suffix: str) -> None:
        """When a temporary file is named, its ending should be none a command reads.

        Function under test: :data:`songsheets.files.TEMP_SUFFIX`
        """
        assert TEMP_SUFFIX != sheet_suffix

    def test_lock_names_are_libreoffice_lock_names(self) -> None:
        """When a lock file name is built, it should be LibreOffice's ``.~lock.<name>#``.

        Function under test: :data:`songsheets.files.LOCK_PREFIX`
        """
        assert f"{LOCK_PREFIX}Lorem Ipsum - G.docx{LOCK_SUFFIX}" == ".~lock.Lorem Ipsum - G.docx#"

    def test_temporary_names_are_not_lock_names(self) -> None:
        """When the temporary prefix is compared with the lock prefix, they should differ.

        Function under test: :data:`songsheets.files.TEMP_PREFIX`
        """
        assert not TEMP_PREFIX.startswith(LOCK_PREFIX)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: collection error, `ModuleNotFoundError: No module named 'songsheets.files'`.

- [ ] **Step 3: Write the module**

Create `src/songsheets/files.py`:

```python
"""The file-safety layer of spec section 7.2: every write into a song or service folder.

Three rules hold for every file this module writes:

- It is written under a temporary name in the same folder and renamed into place only when
  complete, so a stopped run never leaves half a file under the final name.
- A file that is already there is replaced only through :func:`replace_with_backup`, which
  the commands call only with ``--overwrite`` (and ``sheets meta``). It checks for a lock
  file, then copies the original into ``_backups`` under a dated name, then writes.
- A LibreOffice lock file (``.~lock.<name>#``) beside a file stops every write to it. This
  module never deletes a lock file.

Step 2 of section 7.2, comparing the existing file with the new one and printing how they
differ, needs rendering, so the command does it before calling :func:`replace_with_backup`.
This module treats only byte-for-byte equal contents as the same.

Windows only, like the rest of the toolkit: :func:`write_new` relies on
:meth:`pathlib.Path.rename` refusing a name that exists, which it does on Windows.
"""

from __future__ import annotations

BACKUPS_FOLDER: str = "_backups"
"""The folder, inside a song or service folder, that holds dated backups. It is on
``profile.NEVER_READ_FOLDERS``, so no command takes a backup for a chart."""

LOCK_PREFIX: str = ".~lock."
"""LibreOffice's lock file for ``<name>`` is ``.~lock.<name>#``, beside it."""

LOCK_SUFFIX: str = "#"
"""The end of a LibreOffice lock file's name."""

TEMP_PREFIX: str = "~songsheets-"
"""The start of every temporary file this module writes."""

TEMP_SUFFIX: str = ".tmp"
"""The end of every temporary file this module writes: no command reads a ``.tmp`` file, so
one left by a killed process is never taken for a sheet."""


class FileSafetyError(Exception):
    """A write was refused or could not be finished; the file it was for is unchanged."""
```

- [ ] **Step 4: List `files` in the import-linter layers contract (shared file)**

This edit may conflict with sibling plans that add modules to the same line; keep every
module when merging, as "The wave-1 import layers" (above "File Structure") says. In
`pyproject.toml`, add `| songsheets.files` to the `chordpro` entry of the `layers` list,
after `songsheets.docx_io` and before `songsheets.render` if the `render` plan already added
it. On `main` the entry changes from:

```toml
    "songsheets.chordpro | songsheets.placement | songsheets.docx_io",
```

to:

```toml
    "songsheets.chordpro | songsheets.placement | songsheets.docx_io | songsheets.files",
```

and with `render` on the branch it is
`"songsheets.chordpro | songsheets.placement | songsheets.docx_io | songsheets.files | songsheets.render",`.
`files` imports no first-party module, so it can sit in that entry; every module that may
need it sits in an entry above. Entries sibling plans added above this line stay as they
are.

- [ ] **Step 5: Add `files` to the import-rule fitness tests (shared file)**

This edit may conflict with sibling plans too; keep every sibling's module when merging. In
`tests/fitness/test_pure_imports.py`:

1. In `TestAllowedInternal.test_each_module_may_import_the_lower_layers`, add one row
   directly after the `docx_io` row (before the `render` row, if there is one):

   ```python
            ("files", {"profile", "metrics", "chords"}),
   ```

2. In `test_the_real_rules_are_the_six_modules_and_the_placement_pair`, change the expected
   set from

   ```python
        assert names == {"profile", "metrics", "chords", "chordpro", "placement", "docx_io"}
   ```

   to

   ```python
        assert names == {
            "profile",
            "metrics",
            "chords",
            "chordpro",
            "placement",
            "docx_io",
            "files",
        }
   ```

   (with sibling modules on the branch, keep their names and put `"files"` directly after
   `"docx_io"`, the canonical order) and change its docstring's first line to
   `When the real pyproject.toml is read, LAYERS should hold every module.` (every wave-1
   plan writes this wording). Leave the test's name as it is (renaming it would make the
   merge with sibling plans harder).

3. Every module in an entry **above** `files`'s entry may import `files`, so add `"files"`,
   directly after `"docx_io"`, to the row of each of `check`, `importers`, `notes`,
   `service`, `compose`, `commands` and `cli` that is on the branch (write a changed row on
   one line). The `render` row, if there is one, does not change: `render` and `files` share
   an entry. Then run `uv run ruff format tests/fitness/test_pure_imports.py`. The rows must
   match "The wave-1 import layers" less the modules not on the branch.

- [ ] **Step 6: Run the tests and checks**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: 7 passed.

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness/test_pure_imports.py -q --no-testmon`
Expected: all passed, `files` now among the modules whose imports are checked.

Run: `uv run ruff format src/songsheets/files.py tests/unit/test_files.py tests/fitness/test_pure_imports.py; uv run ruff check --fix src tests; uv run mypy; uv run lint-imports`
Expected: no changes after formatting, no lint errors, `Success: no issues found`, and both
import-linter contracts kept.

- [ ] **Step 7: Commit**

```bash
git add src/songsheets/files.py tests/unit/test_files.py pyproject.toml tests/fitness/test_pure_imports.py
```

```bash
git commit -m "feat(files): add the file-safety module and list it in the import rules"
```

---

### Task 2: Lock files

Spec section 7.2: a `.~lock.*#` file means the document is open; stop, and say which file,
the lock's date, and that a lock left by a crash is cleared by deleting that lock file. The
tool never deletes one. Section 12.4: a lock for a different chart in the same folder does
not stop a build; `<Song> - #.docx` with `.~lock.<Song> - #.docx#` is recognized. The lock's
date is the lock file's modified time; the file's contents (which name the user and the
computer) are never read or printed.

**Files:**

- Modify: `src/songsheets/files.py` (append)
- Modify: `tests/unit/test_files.py` (append)

**Interfaces:**

- Consumes: `LOCK_PREFIX`, `LOCK_SUFFIX`, `FileSafetyError` (Task 1).
- Produces:
  - `@dataclass(frozen=True) class LockFile: path: Path; target: Path; modified: datetime`
  - `def lock_path(target: Path) -> Path`
  - `def find_lock(target: Path) -> LockFile | None`
  - `def lock_message(lock: LockFile) -> str`
  - `class FileLockedError(FileSafetyError)` with `locks: tuple[LockFile, ...]`
  - `def ensure_unlocked(targets: Iterable[Path]) -> None`

- [ ] **Step 1: Write the failing tests**

Add to the imports at the top of `tests/unit/test_files.py`:

```python
import os
from datetime import datetime
from pathlib import Path

from songsheets.files import (
    FileLockedError,
    LockFile,
    ensure_unlocked,
    find_lock,
    lock_message,
    lock_path,
)
```

Append:

```python
_LOCK_TIME = datetime(2026, 12, 5, 14, 32)
"""A lock file's modified time in the lock tests (local time)."""


def _make_lock(folder: Path, name: str) -> Path:
    """Write a LibreOffice-style lock file for ``name`` in ``folder``, dated ``_LOCK_TIME``."""
    lock = folder / f".~lock.{name}#"
    lock.write_text(",lorem,ipsum,05.12.2026 14:32,file:///lorem;", encoding="utf-8")
    stamp = _LOCK_TIME.timestamp()
    os.utime(lock, (stamp, stamp))
    return lock


class TestLockPath:
    """Tests of :func:`songsheets.files.lock_path`."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("Lorem Ipsum - G.docx", ".~lock.Lorem Ipsum - G.docx#"),
            ("Lorem Ipsum - #.docx", ".~lock.Lorem Ipsum - #.docx#"),
            ("Lorem Ipsum.cho", ".~lock.Lorem Ipsum.cho#"),
        ],
    )
    def test_names_the_lock_beside_the_file(self, tmp_path: Path, name: str, expected: str) -> None:
        """When a file's lock is named, lock_path should give ``.~lock.<name>#`` beside it.

        Function under test: :func:`songsheets.files.lock_path`
        """
        assert lock_path(tmp_path / name) == tmp_path / expected


class TestFindLock:
    """Tests of :func:`songsheets.files.find_lock`."""

    def test_no_lock(self, tmp_path: Path) -> None:
        """When no lock file sits beside a file, find_lock should return None.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        target.write_bytes(b"lorem ipsum")

        # Act
        found = find_lock(target)

        # Assert
        assert found is None

    def test_a_lock_for_the_file(self, tmp_path: Path) -> None:
        """When the file's own lock sits beside it, find_lock should return it with its date.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - #.docx"
        lock = _make_lock(tmp_path, "Lorem Ipsum - #.docx")

        # Act
        found = find_lock(target)

        # Assert
        assert found == LockFile(path=lock, target=target, modified=_LOCK_TIME)

    def test_a_lock_for_another_file(self, tmp_path: Path) -> None:
        """When only another chart's lock is in the folder, find_lock should return None.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        _make_lock(tmp_path, "Lorem Ipsum - G.docx")

        # Act
        found = find_lock(tmp_path / "Lorem Ipsum - #.docx")

        # Assert
        assert found is None

    def test_a_lock_in_other_letter_case(self, tmp_path: Path) -> None:
        """When the lock's name differs only in letter case, find_lock should still find it.

        Windows file names ignore letter case, so LibreOffice's lock is that file's lock.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        _make_lock(tmp_path, "lorem ipsum - g.docx")

        # Act
        found = find_lock(tmp_path / "Lorem Ipsum - G.docx")

        # Assert
        assert found is not None

    def test_the_lock_is_left_alone(self, tmp_path: Path) -> None:
        """When a lock is found, find_lock should leave the lock file as it was.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        lock = _make_lock(tmp_path, "Lorem Ipsum - G.docx")
        before = lock.read_bytes()

        # Act
        find_lock(tmp_path / "Lorem Ipsum - G.docx")

        # Assert
        assert lock.read_bytes() == before


class TestLockMessage:
    """Tests of :func:`songsheets.files.lock_message`."""

    def test_names_the_file_the_date_and_the_fix(self, tmp_path: Path) -> None:
        """When a lock is described, lock_message should name the file, date and the fix.

        Function under test: :func:`songsheets.files.lock_message`
        """
        # Arrange
        lock = LockFile(
            path=tmp_path / ".~lock.Lorem Ipsum - G.docx#",
            target=tmp_path / "Lorem Ipsum - G.docx",
            modified=_LOCK_TIME,
        )

        # Act
        message = lock_message(lock)

        # Assert
        assert message == (
            "Lorem Ipsum - G.docx is open in another program: its lock file "
            ".~lock.Lorem Ipsum - G.docx# is dated 2026-12-05 14:32. If no program has it "
            "open, a crash left the lock behind; delete .~lock.Lorem Ipsum - G.docx# to "
            "clear it."
        )


class TestEnsureUnlocked:
    """Tests of :func:`songsheets.files.ensure_unlocked`."""

    def test_nothing_locked(self, tmp_path: Path) -> None:
        """When no target has a lock, ensure_unlocked should return without an error.

        Function under test: :func:`songsheets.files.ensure_unlocked`
        """
        # Arrange
        targets = [tmp_path / "Lorem Ipsum - G.docx", tmp_path / "Lorem Ipsum - #.docx"]

        # Act & Assert
        ensure_unlocked(targets)

    def test_every_lock_is_named(self, tmp_path: Path) -> None:
        """When two of three targets are locked, ensure_unlocked should name both locks.

        Function under test: :func:`songsheets.files.ensure_unlocked`
        """
        # Arrange
        first = _make_lock(tmp_path, "Lorem chords.docx")
        second = _make_lock(tmp_path, "Lorem lyrics.docx")
        targets = [
            tmp_path / "Lorem chords.docx",
            tmp_path / "Lorem chords (large print).docx",
            tmp_path / "Lorem lyrics.docx",
        ]

        # Act
        with pytest.raises(FileLockedError) as caught:
            ensure_unlocked(targets)

        # Assert
        assert [lock.path for lock in caught.value.locks] == [first, second]
        assert first.name in str(caught.value)
        assert second.name in str(caught.value)
        assert first.exists()
        assert second.exists()
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: collection error, `ImportError: cannot import name 'FileLockedError'`.

- [ ] **Step 3: Write the code**

In `src/songsheets/files.py`, below `from __future__ import annotations`, add:

```python
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
```

Append to `src/songsheets/files.py`:

```python
@dataclass(frozen=True)
class LockFile:
    """A LibreOffice lock file found beside a file this module was asked to write.

    ``modified`` is the lock file's modified time, in local time. The lock's contents name
    the user and the computer, so they are never read.
    """

    path: Path
    target: Path
    modified: datetime


class FileLockedError(FileSafetyError):
    """One or more files are open in another program, so nothing was written."""

    def __init__(self, locks: tuple[LockFile, ...]) -> None:
        """Keep the locks found and describe each one, a line apiece."""
        super().__init__("\n".join(lock_message(lock) for lock in locks))
        self.locks = locks


def lock_path(target: Path) -> Path:
    """Return the path of LibreOffice's lock file for ``target``, ``.~lock.<name>#``."""
    return target.with_name(f"{LOCK_PREFIX}{target.name}{LOCK_SUFFIX}")


def find_lock(target: Path) -> LockFile | None:
    """Return the lock file beside ``target``, or None when there is none.

    The lock file is only looked at, never opened or deleted.

    Raises:
        OSError: the folder cannot be read, so whether a lock exists is unknown.

    """
    lock = lock_path(target)
    try:
        modified = lock.stat().st_mtime
    except FileNotFoundError:
        return None
    return LockFile(path=lock, target=target, modified=datetime.fromtimestamp(modified))


def lock_message(lock: LockFile) -> str:
    """Return what the user is told about ``lock``: the file, the lock's date and the fix."""
    return (
        f"{lock.target.name} is open in another program: its lock file {lock.path.name} is "
        f"dated {lock.modified:%Y-%m-%d %H:%M}. If no program has it open, a crash left the "
        f"lock behind; delete {lock.path.name} to clear it."
    )


def ensure_unlocked(targets: Iterable[Path]) -> None:
    """Check every target for a lock file before anything is written.

    ``service`` passes every file it would write, so one lock stops the whole run.

    Raises:
        FileLockedError: at least one target has a lock file; every lock found is listed.

    """
    locks = tuple(lock for target in targets if (lock := find_lock(target)) is not None)
    if locks:
        raise FileLockedError(locks)
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: all passed (7 from Task 1 and 11 new).

Run: `uv run ruff format src/songsheets/files.py tests/unit/test_files.py; uv run ruff check --fix src tests; uv run mypy`
Expected: clean.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/files.py tests/unit/test_files.py
```

```bash
git commit -m "feat(files): find lock files and stop a write to an open file"
```

---

### Task 3: Writing a new file under a temporary name

Spec section 4.3: every file is written under a temporary name and renamed when complete,
so a stopped run never leaves half a file. Section 12.4: a command stopped while writing
leaves no file of the final name and no temporary file, and a later run writes it normally.
`write_new` is the only way this module writes a file that does not exist yet: song sources,
`--as` targets, and files missing from a service folder.

The temporary file goes in the target's own folder, so the rename is within one drive and
cannot leave a copy half made. Tests make the write fail halfway by replacing the private
`_flush_to_disk` helper (the bytes are already written when it runs) and make the rename
fail by replacing `Path.rename`.

**Files:**

- Modify: `src/songsheets/files.py` (imports; append)
- Modify: `tests/unit/test_files.py` (imports; append)

**Interfaces:**

- Consumes: `ensure_unlocked`, `FileLockedError` (Task 2); `TEMP_PREFIX`, `TEMP_SUFFIX`,
  `FileSafetyError` (Task 1).
- Produces:
  - `class TargetExistsError(FileSafetyError)`, `class WriteError(FileSafetyError)`
  - `def write_new(target: Path, data: bytes) -> None`
  - private helpers Tasks 4 and 5 use: `_flush_to_disk(handle: BufferedWriter) -> None`,
    `_write_temp(folder: Path, data: bytes) -> Path`, `_remove_quietly(path: Path) -> None`

- [ ] **Step 1: Write the failing tests**

Add to the imports at the top of `tests/unit/test_files.py`:

```python
from collections.abc import Callable
from io import BufferedWriter

from songsheets import files
from songsheets.files import TargetExistsError, WriteError, write_new
```

Append:

```python
def _names(folder: Path) -> list[str]:
    """Return the names of everything in ``folder``, sorted, temporary files included."""
    return sorted(path.name for path in folder.iterdir())


def _fail_on_call(number: int) -> Callable[[BufferedWriter], None]:
    """Return a ``_flush_to_disk`` that raises on its ``number``-th call and works otherwise.

    The bytes are already written when it raises, so the write fails halfway.
    """
    real = files._flush_to_disk
    calls = 0

    def flush(handle: BufferedWriter) -> None:
        nonlocal calls
        calls += 1
        if calls == number:
            raise OSError("lorem ipsum: the disk is full")
        real(handle)

    return flush


def _refuse(self: Path, target: Path) -> Path:
    """Stand in for ``Path.rename`` or ``Path.replace`` when the file is open elsewhere."""
    raise PermissionError("lorem ipsum: the file is in use")


class TestWriteNew:
    """Tests of :func:`songsheets.files.write_new`."""

    def test_writes_the_file(self, tmp_path: Path) -> None:
        """When the name is free, write_new should write the bytes and leave nothing else.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum.cho"

        # Act
        write_new(target, b"{title: Lorem Ipsum}\n")

        # Assert
        assert target.read_bytes() == b"{title: Lorem Ipsum}\n"
        assert _names(tmp_path) == ["Lorem Ipsum.cho"]

    def test_the_temporary_file_is_in_the_same_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a file is written, write_new should rename a temporary file from its folder.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        renamed: list[Path] = []
        real_rename = Path.rename

        def record(self: Path, target: Path) -> Path:
            renamed.append(self)
            return real_rename(self, target)

        monkeypatch.setattr(Path, "rename", record)

        # Act
        write_new(tmp_path / "Lorem Ipsum - G.docx", b"lorem ipsum")

        # Assert
        assert len(renamed) == 1
        assert renamed[0].parent == tmp_path
        assert renamed[0].name.startswith("~songsheets-")
        assert renamed[0].name.endswith(".tmp")

    def test_an_existing_file_is_refused(self, tmp_path: Path) -> None:
        """When the name is taken, write_new should refuse and leave the file as it was.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        target.write_bytes(b"lorem ipsum")

        # Act
        with pytest.raises(TargetExistsError, match=r"Lorem Ipsum - G\.docx already exists"):
            write_new(target, b"dolor sit amet")

        # Assert
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_locked_name_is_refused(self, tmp_path: Path) -> None:
        """When a lock file sits beside the name, write_new should refuse and write nothing.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        lock = _make_lock(tmp_path, "Lorem chords.docx")

        # Act
        with pytest.raises(FileLockedError):
            write_new(tmp_path / "Lorem chords.docx", b"lorem ipsum")

        # Assert
        assert _names(tmp_path) == [lock.name]

    def test_a_write_that_fails_halfway_leaves_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the write fails halfway, write_new should leave no file and no temporary file.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        monkeypatch.setattr(files, "_flush_to_disk", _fail_on_call(1))

        # Act
        with pytest.raises(WriteError, match=r"could not write Lorem Ipsum - G\.docx"):
            write_new(target, b"lorem ipsum")

        # Assert
        assert _names(tmp_path) == []

    def test_a_later_run_writes_normally(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a write failed halfway, write_new should write the file on the next run.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        monkeypatch.setattr(files, "_flush_to_disk", _fail_on_call(1))
        with pytest.raises(WriteError):
            write_new(target, b"lorem ipsum")

        # Act
        write_new(target, b"lorem ipsum")

        # Assert
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_failed_rename_leaves_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the final rename fails, write_new should leave no file and no temporary file.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        monkeypatch.setattr(Path, "rename", _refuse)

        # Act
        with pytest.raises(WriteError, match=r"could not write Lorem Ipsum - G\.docx"):
            write_new(tmp_path / "Lorem Ipsum - G.docx", b"lorem ipsum")

        # Assert
        assert _names(tmp_path) == []

    def test_a_missing_folder_is_a_write_error(self, tmp_path: Path) -> None:
        """When the folder does not exist, write_new should raise WriteError, not make it.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum" / "Lorem Ipsum.cho"

        # Act
        with pytest.raises(WriteError, match=r"could not write Lorem Ipsum\.cho"):
            write_new(target, b"lorem ipsum")

        # Assert
        assert _names(tmp_path) == []
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: collection error, `ImportError: cannot import name 'TargetExistsError'`.

- [ ] **Step 3: Write the code**

In `src/songsheets/files.py`, make the import block below `from __future__ import annotations`:

```python
import contextlib
import os
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from io import BufferedWriter
from pathlib import Path
```

Append to `src/songsheets/files.py`:

```python
class TargetExistsError(FileSafetyError):
    """The file to write already exists; it was left as it was."""


class WriteError(FileSafetyError):
    """The file could not be written; the original, if any, is unchanged."""


def _flush_to_disk(handle: BufferedWriter) -> None:
    """Push ``handle``'s bytes to the disk before the file is renamed or kept."""
    handle.flush()
    os.fsync(handle.fileno())


def _remove_quietly(path: Path) -> None:
    """Delete ``path`` if it is there; a failure is ignored so the first error is the one seen.

    Only ever called on a file this module made in the same run.
    """
    with contextlib.suppress(OSError):
        path.unlink()


def _write_temp(folder: Path, data: bytes) -> Path:
    """Write ``data`` to a new temporary file in ``folder`` and return its path.

    The file is removed again if writing fails.

    Raises:
        OSError: the file could not be made or written.

    """
    descriptor, name = tempfile.mkstemp(prefix=TEMP_PREFIX, suffix=TEMP_SUFFIX, dir=folder)
    temp = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            _flush_to_disk(handle)
    except BaseException:
        _remove_quietly(temp)
        raise
    return temp


def _exists_message(target: Path) -> str:
    """Return the message for a name that is already taken."""
    return f"{target.name} already exists; nothing was written over it"


def write_new(target: Path, data: bytes) -> None:
    """Write ``data`` as the new file ``target``, which must not exist yet.

    The bytes go to a temporary file in the same folder and are renamed to ``target`` only
    when complete, so a stopped run leaves no file of that name and no temporary file. The
    folder is not made: a missing folder is a :class:`WriteError`.

    Raises:
        FileLockedError: a lock file sits beside ``target``.
        TargetExistsError: ``target`` exists; it is left as it was.
        WriteError: the file could not be written; nothing is left behind.

    """
    ensure_unlocked([target])
    if target.exists():
        raise TargetExistsError(_exists_message(target))
    try:
        temp = _write_temp(target.parent, data)
    except OSError as error:
        raise WriteError(f"could not write {target.name}: {error}") from error
    try:
        temp.rename(target)
    except FileExistsError as error:
        _remove_quietly(temp)
        raise TargetExistsError(_exists_message(target)) from error
    except OSError as error:
        _remove_quietly(temp)
        raise WriteError(f"could not write {target.name}: {error}") from error
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: all passed (18 earlier and 8 new).

Run: `uv run ruff format src/songsheets/files.py tests/unit/test_files.py; uv run ruff check --fix src tests; uv run mypy`
Expected: clean.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/files.py tests/unit/test_files.py
```

```bash
git commit -m "feat(files): write new files under a temporary name and rename"
```

---

### Task 4: Dated backups in `_backups`

Spec section 7.2 step 3: copy the original into a `_backups` folder inside the same folder,
made if it is not there, as `<name> 2026-12-05.docx`; a second backup on the same day adds
the time, `<name> 2026-12-05 1432.docx` (no colons); a third in the same minute adds a
count. A backup is never replaced. If the copy cannot be made, stop.

The count's form is not in the spec; this plan adds `(2)`, `(3)` after the time and a space
(`<name> 2026-12-05 1432 (2).docx`), the way Windows numbers copies. Like every file this
module writes (spec section 4.3), a backup is written under a temporary name inside
`_backups` and then renamed to its dated name, so a run killed partway never leaves half a
backup under a name that looks complete. `Path.rename` refuses a name that exists on
Windows, so each dated name is tried in turn and a backup is never replaced, even by two
runs at once. A backup that fails partway is removed, and so is a `_backups` folder this
call made and left empty; a backup or folder that was already there is never touched.

Windows ignores the read-only attribute on a folder when files are made in it, so the
"backup cannot be made" tests use a `_backups` that is a file, not a folder, and a write that
fails halfway.

**Files:**

- Modify: `src/songsheets/files.py` (imports; append)
- Modify: `tests/unit/test_files.py` (imports; append)

**Interfaces:**

- Consumes: `BACKUPS_FOLDER` (Task 1); `_write_temp`, `_remove_quietly` (Task 3).
- Produces:
  - `MAX_NAME_TRIES: int = 1000`
  - `class BackupError(FileSafetyError)`
  - `def backup_names(name: str, now: datetime) -> Iterator[str]`
  - `def make_backup(original: Path, *, now: datetime | None = None) -> Path`
  - private, for Task 5: `@dataclass(frozen=True) class _Backup: path: Path; made_folder: bool`,
    `_store_backup(original: Path, data: bytes, now: datetime) -> _Backup`,
    `_discard_backup(backup: _Backup) -> None`

- [ ] **Step 1: Write the failing tests**

Add to the imports at the top of `tests/unit/test_files.py`:

```python
import itertools

from hypothesis import given
from hypothesis import strategies as st

from songsheets.files import BackupError, backup_names, make_backup
```

Append:

```python
_NOW = datetime(2026, 12, 5, 14, 32, 10)
"""The time of the first backup in the backup tests."""


class TestBackupNames:
    """Tests of :func:`songsheets.files.backup_names`."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            (
                "Lorem Ipsum - G.docx",
                [
                    "Lorem Ipsum - G 2026-12-05.docx",
                    "Lorem Ipsum - G 2026-12-05 1432.docx",
                    "Lorem Ipsum - G 2026-12-05 1432 (2).docx",
                    "Lorem Ipsum - G 2026-12-05 1432 (3).docx",
                ],
            ),
            (
                "Lorem Ipsum.cho",
                [
                    "Lorem Ipsum 2026-12-05.cho",
                    "Lorem Ipsum 2026-12-05 1432.cho",
                    "Lorem Ipsum 2026-12-05 1432 (2).cho",
                    "Lorem Ipsum 2026-12-05 1432 (3).cho",
                ],
            ),
            (
                "Lorem Ipsum - D,E (blues).docx",
                [
                    "Lorem Ipsum - D,E (blues) 2026-12-05.docx",
                    "Lorem Ipsum - D,E (blues) 2026-12-05 1432.docx",
                    "Lorem Ipsum - D,E (blues) 2026-12-05 1432 (2).docx",
                    "Lorem Ipsum - D,E (blues) 2026-12-05 1432 (3).docx",
                ],
            ),
        ],
    )
    def test_date_then_time_then_count(self, name: str, expected: list[str]) -> None:
        """When names are tried in turn, backup_names should give date, time, then a count.

        Function under test: :func:`songsheets.files.backup_names`
        """
        assert list(itertools.islice(backup_names(name, _NOW), 4)) == expected

    @given(st.datetimes(min_value=datetime(2000, 1, 1), max_value=datetime(2099, 12, 31)))
    def test_names_are_distinct_and_have_no_colon(self, now: datetime) -> None:
        """When any time is used, backup_names should give distinct names with no colon.

        Function under test: :func:`songsheets.files.backup_names`
        """
        # Act
        names = list(itertools.islice(backup_names("Lorem Ipsum - G.docx", now), 6))

        # Assert
        assert len(set(names)) == 6
        assert not any(":" in name for name in names)


class TestMakeBackup:
    """Tests of :func:`songsheets.files.make_backup`."""

    def test_first_backup(self, tmp_path: Path) -> None:
        """When a file is backed up, make_backup should make _backups and copy it by date.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        original = tmp_path / "Lorem Ipsum - G.docx"
        original.write_bytes(b"lorem ipsum")

        # Act
        backup = make_backup(original, now=_NOW)

        # Assert
        assert backup == tmp_path / "_backups" / "Lorem Ipsum - G 2026-12-05.docx"
        assert backup.read_bytes() == b"lorem ipsum"
        assert original.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx", "_backups"]
        assert _names(tmp_path / "_backups") == ["Lorem Ipsum - G 2026-12-05.docx"]

    def test_three_backups_in_one_minute(self, tmp_path: Path) -> None:
        """When a file is backed up three times in a minute, none should be replaced.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        original = tmp_path / "Lorem Ipsum - G.docx"
        contents = [b"lorem", b"ipsum", b"dolor"]

        # Act
        backups = []
        for content in contents:
            original.write_bytes(content)
            backups.append(make_backup(original, now=_NOW))

        # Assert
        assert [backup.name for backup in backups] == [
            "Lorem Ipsum - G 2026-12-05.docx",
            "Lorem Ipsum - G 2026-12-05 1432.docx",
            "Lorem Ipsum - G 2026-12-05 1432 (2).docx",
        ]
        assert [backup.read_bytes() for backup in backups] == contents
        assert _names(tmp_path / "_backups") == sorted(backup.name for backup in backups)

    def test_an_existing_backups_folder_is_used(self, tmp_path: Path) -> None:
        """When _backups already holds other backups, make_backup should add one beside them.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        folder = tmp_path / "_backups"
        folder.mkdir()
        (folder / "Lorem Ipsum - # 2026-11-01.docx").write_bytes(b"sit amet")
        original = tmp_path / "Lorem Ipsum - G.docx"
        original.write_bytes(b"lorem ipsum")

        # Act
        make_backup(original, now=_NOW)

        # Assert
        assert _names(folder) == [
            "Lorem Ipsum - # 2026-11-01.docx",
            "Lorem Ipsum - G 2026-12-05.docx",
        ]
        assert (folder / "Lorem Ipsum - # 2026-11-01.docx").read_bytes() == b"sit amet"

    def test_backups_folder_cannot_be_made(self, tmp_path: Path) -> None:
        """When _backups cannot be made, make_backup should stop with BackupError.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        (tmp_path / "_backups").write_bytes(b"not a folder")
        original = tmp_path / "Lorem Ipsum - G.docx"
        original.write_bytes(b"lorem ipsum")

        # Act
        with pytest.raises(BackupError, match=r"could not back up Lorem Ipsum - G\.docx"):
            make_backup(original, now=_NOW)

        # Assert
        assert original.read_bytes() == b"lorem ipsum"
        assert (tmp_path / "_backups").read_bytes() == b"not a folder"

    def test_a_copy_that_fails_halfway_leaves_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the copy fails halfway, make_backup should remove it and the folder it made.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        original = tmp_path / "Lorem Ipsum - G.docx"
        original.write_bytes(b"lorem ipsum")
        monkeypatch.setattr(files, "_flush_to_disk", _fail_on_call(1))

        # Act
        with pytest.raises(BackupError, match=r"could not back up Lorem Ipsum - G\.docx"):
            make_backup(original, now=_NOW)

        # Assert
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_failed_copy_keeps_an_existing_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the copy fails into an existing _backups, make_backup should keep the folder.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        folder = tmp_path / "_backups"
        folder.mkdir()
        original = tmp_path / "Lorem Ipsum - G.docx"
        original.write_bytes(b"lorem ipsum")
        monkeypatch.setattr(files, "_flush_to_disk", _fail_on_call(1))

        # Act
        with pytest.raises(BackupError):
            make_backup(original, now=_NOW)

        # Assert
        assert folder.is_dir()
        assert _names(folder) == []

    def test_a_backup_that_cannot_be_renamed_leaves_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the backup's rename fails, make_backup should leave no backup or temp file.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        original = tmp_path / "Lorem Ipsum - G.docx"
        original.write_bytes(b"lorem ipsum")
        monkeypatch.setattr(Path, "rename", _refuse)

        # Act
        with pytest.raises(BackupError, match=r"could not back up Lorem Ipsum - G\.docx"):
            make_backup(original, now=_NOW)

        # Assert
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_missing_original(self, tmp_path: Path) -> None:
        """When the file to back up is not there, make_backup should raise BackupError.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        original = tmp_path / "Lorem Ipsum - G.docx"

        # Act
        with pytest.raises(BackupError, match=r"could not back up Lorem Ipsum - G\.docx"):
            make_backup(original, now=_NOW)

        # Assert
        assert _names(tmp_path) == []
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: collection error, `ImportError: cannot import name 'BackupError'`.

- [ ] **Step 3: Write the code**

In `src/songsheets/files.py`, make the import block below `from __future__ import annotations`:

```python
import contextlib
import itertools
import os
import tempfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime
from io import BufferedWriter
from pathlib import Path, PurePath
```

Below `TEMP_SUFFIX` and its docstring, add:

```python
MAX_NAME_TRIES: int = 1000
"""The most names tried for one backup or one proposed name before giving up, so a folder
that refuses every name cannot keep a command looping."""
```

Append to `src/songsheets/files.py`:

```python
class BackupError(FileSafetyError):
    """The backup could not be made; nothing was written and the original is unchanged."""


@dataclass(frozen=True)
class _Backup:
    """A backup this run made, and whether this run also made its ``_backups`` folder."""

    path: Path
    made_folder: bool


def backup_names(name: str, now: datetime) -> Iterator[str]:
    """Yield the names a backup of ``name`` made at ``now`` may take, in the order tried.

    The date alone first, ``<stem> 2026-12-05<suffix>``; then the date and the time to the
    minute, ``<stem> 2026-12-05 1432<suffix>`` (no colon, which Windows does not allow in a
    name); then that with a count, `` (2)``, `` (3)`` and on.
    """
    path = PurePath(name)
    day = f"{path.stem} {now:%Y-%m-%d}"
    minute = f"{day} {now:%H%M}"
    yield f"{day}{path.suffix}"
    yield f"{minute}{path.suffix}"
    for count in itertools.count(2):
        yield f"{minute} ({count}){path.suffix}"


def _backup_failed(original: Path, reason: object) -> str:
    """Return the message for a backup that could not be made."""
    return (
        f"could not back up {original.name} into {BACKUPS_FOLDER}, so nothing was written: {reason}"
    )


def _remove_folder_if_made(folder: Path, made: bool) -> None:
    """Remove ``folder`` if this run made it and it is empty; anything else is left alone."""
    if made:
        with contextlib.suppress(OSError):
            folder.rmdir()


def _discard_backup(backup: _Backup) -> None:
    """Remove a backup this run made, and its ``_backups`` folder if this run made that too."""
    _remove_quietly(backup.path)
    _remove_folder_if_made(backup.path.parent, backup.made_folder)


def _store_backup(original: Path, data: bytes, now: datetime) -> _Backup:
    """Write ``data`` as a new backup of ``original`` in the ``_backups`` folder beside it.

    The bytes go to a temporary file in ``_backups`` first, which is then renamed to each name
    from :func:`backup_names` in turn. ``Path.rename`` refuses a name that exists, so an
    existing backup is never replaced, and a stopped run never leaves half a backup under a
    dated name. On failure, the temporary file and a folder this call made are removed.

    Raises:
        BackupError: the folder or the copy could not be made.

    """
    folder = original.parent / BACKUPS_FOLDER
    made_folder = not folder.exists()
    try:
        folder.mkdir(exist_ok=True)
        temp = _write_temp(folder, data)
    except OSError as error:
        _remove_folder_if_made(folder, made_folder)
        raise BackupError(_backup_failed(original, error)) from error
    for name in itertools.islice(backup_names(original.name, now), MAX_NAME_TRIES):
        backup = folder / name
        try:
            temp.rename(backup)
        except FileExistsError:
            continue
        except OSError as error:
            _remove_quietly(temp)
            _remove_folder_if_made(folder, made_folder)
            raise BackupError(_backup_failed(original, error)) from error
        return _Backup(path=backup, made_folder=made_folder)
    _remove_quietly(temp)
    _remove_folder_if_made(folder, made_folder)
    raise BackupError(_backup_failed(original, f"{MAX_NAME_TRIES} backup names are taken"))


def make_backup(original: Path, *, now: datetime | None = None) -> Path:
    """Copy ``original`` into the ``_backups`` folder beside it and return the copy's path.

    The folder is made if it is not there. The name is dated (:func:`backup_names`); a
    backup is never replaced. ``now`` defaults to the current local time.

    Raises:
        BackupError: the original could not be read, or the copy could not be made; nothing
            is left behind.

    """
    try:
        data = original.read_bytes()
    except OSError as error:
        raise BackupError(_backup_failed(original, error)) from error
    return _store_backup(original, data, datetime.now() if now is None else now).path
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: all passed (26 earlier and 12 new).

Run: `uv run ruff format src/songsheets/files.py tests/unit/test_files.py; uv run ruff check --fix src tests; uv run mypy`
Expected: clean.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/files.py tests/unit/test_files.py
```

```bash
git commit -m "feat(files): make dated backups in _backups that are never replaced"
```

---

### Task 5: Replacing a file with `--overwrite`

Spec section 7.2: with `--overwrite`, the steps run in this order, and any that fails stops
the command with the original untouched: (1) check for a lock file; (2) compare, and if the
same, write nothing and make no backup; (3) back up; (4) write under a temporary name and
rename over the original. `sheets meta` follows the same steps; if its final rename fails, it
stops, says the file may be open in an editor, and removes the backup it just made.

`replace_with_backup` does steps 1, 3 and 4, and the byte-level part of step 2: when the
file already holds exactly the new bytes, it writes nothing and makes no backup (this covers
`meta`, whose source would be left the same). The command does the rendered comparison of
step 2 for Word sheets before calling it, and prints the difference.

When the temporary write or the final rename fails, the backup just made is removed for
every caller, not only `meta`: the original is unchanged, so the backup would be a second
copy of a file that is still there, and a failed run then leaves nothing behind. This is a
choice the plan makes for `build` and `service` (the spec states it only for `meta`); see
"Open questions".

**Files:**

- Modify: `src/songsheets/files.py` (append)
- Modify: `tests/unit/test_files.py` (imports; append)

**Interfaces:**

- Consumes: `ensure_unlocked` (Task 2); `WriteError`, `_write_temp`, `_remove_quietly`
  (Task 3); `_store_backup`, `_discard_backup` (Task 4).
- Produces:
  `def replace_with_backup(target: Path, data: bytes, *, now: datetime | None = None) -> Path | None`,
  which returns the backup's path, or None when nothing was written.

- [ ] **Step 1: Write the failing tests**

Add to the imports at the top of `tests/unit/test_files.py`:

```python
from songsheets.files import FileSafetyError, replace_with_backup
```

Append:

```python
class TestReplaceWithBackup:
    """Tests of :func:`songsheets.files.replace_with_backup`."""

    @staticmethod
    def _chart(folder: Path) -> Path:
        """Write the existing chart the tests replace and return its path."""
        target = folder / "Lorem Ipsum - G.docx"
        target.write_bytes(b"lorem ipsum")
        return target

    def test_a_different_file_is_backed_up_then_replaced(self, tmp_path: Path) -> None:
        """When the new bytes differ, replace_with_backup should back up, then write.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)

        # Act
        backup = replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert backup is not None
        assert backup == tmp_path / "_backups" / "Lorem Ipsum - G 2026-12-05.docx"
        assert backup.read_bytes() == b"lorem ipsum"
        assert target.read_bytes() == b"dolor sit amet"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx", "_backups"]
        assert _names(backup.parent) == ["Lorem Ipsum - G 2026-12-05.docx"]

    def test_the_same_bytes_write_nothing(self, tmp_path: Path) -> None:
        """When the file already holds the new bytes, it should write and back up nothing.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)

        # Act
        backup = replace_with_backup(target, b"lorem ipsum", now=_NOW)

        # Assert
        assert backup is None
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_locked_file_is_refused_before_any_backup(self, tmp_path: Path) -> None:
        """When a lock sits beside the file, replace_with_backup should refuse, no backup.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        lock = _make_lock(tmp_path, target.name)

        # Act
        with pytest.raises(FileLockedError):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == sorted([lock.name, target.name])

    def test_no_backup_means_no_write(self, tmp_path: Path) -> None:
        """When the backup cannot be made, replace_with_backup should stop and write nothing.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        (tmp_path / "_backups").write_bytes(b"not a folder")

        # Act
        with pytest.raises(BackupError):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx", "_backups"]

    def test_twice_in_one_day(self, tmp_path: Path) -> None:
        """When a file is replaced twice in a day, there should be two backups, neither lost.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        later = datetime(2026, 12, 5, 16, 5)

        # Act
        first = replace_with_backup(target, b"dolor sit amet", now=_NOW)
        second = replace_with_backup(target, b"consectetur", now=later)

        # Assert
        assert first is not None
        assert second is not None
        assert first.name == "Lorem Ipsum - G 2026-12-05.docx"
        assert second.name == "Lorem Ipsum - G 2026-12-05 1605.docx"
        assert first.read_bytes() == b"lorem ipsum"
        assert second.read_bytes() == b"dolor sit amet"
        assert target.read_bytes() == b"consectetur"

    def test_a_write_that_fails_halfway(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the new file's write fails halfway, the original and folder should be as before.

        The first flush is the backup's, the second the new file's.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        monkeypatch.setattr(files, "_flush_to_disk", _fail_on_call(2))

        # Act
        with pytest.raises(WriteError, match="the backup just made was removed"):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_failed_rename_removes_the_backup(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the final rename fails, it should say the file may be open and undo the backup.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        monkeypatch.setattr(Path, "replace", _refuse)

        # Act
        with pytest.raises(WriteError, match="may be open in an editor") as caught:
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert "the backup just made was removed" in str(caught.value)
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_failed_rename_keeps_older_backups(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the final rename fails, older backups and the _backups folder should stay.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        folder = tmp_path / "_backups"
        folder.mkdir()
        older = folder / "Lorem Ipsum - G 2026-11-01.docx"
        older.write_bytes(b"sit amet")
        monkeypatch.setattr(Path, "replace", _refuse)

        # Act
        with pytest.raises(WriteError):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert _names(folder) == ["Lorem Ipsum - G 2026-11-01.docx"]
        assert older.read_bytes() == b"sit amet"

    def test_a_missing_file(self, tmp_path: Path) -> None:
        """When the file to replace is not there, replace_with_backup should write nothing.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"

        # Act
        with pytest.raises(FileSafetyError, match="does not exist"):
            replace_with_backup(target, b"lorem ipsum", now=_NOW)

        # Assert
        assert _names(tmp_path) == []
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: collection error, `ImportError: cannot import name 'replace_with_backup'`.

- [ ] **Step 3: Write the code**

Append to `src/songsheets/files.py`:

```python
def replace_with_backup(target: Path, data: bytes, *, now: datetime | None = None) -> Path | None:
    """Replace ``target`` with ``data`` after a dated backup, in the order of spec section 7.2.

    1. A lock file beside ``target`` stops it.
    2. If ``target`` already holds exactly ``data``, nothing is written, no backup is made,
       and None is returned. (A command that compares Word sheets by rendering them does
       that before calling this.)
    3. ``target`` is copied into ``_backups`` (:func:`make_backup`'s names).
    4. ``data`` is written under a temporary name and renamed over ``target``.

    If step 4 fails, the backup just made is removed, so a failed run leaves nothing behind
    and ``target`` is unchanged. ``now`` defaults to the current local time.

    Returns:
        The backup's path, or None when nothing was written.

    Raises:
        FileLockedError: a lock file sits beside ``target``; no backup is made.
        FileSafetyError: ``target`` does not exist (a missing file is written with
            :func:`write_new`).
        BackupError: the backup could not be made; nothing is written.
        WriteError: ``target`` could not be read or replaced (it may be open in an editor);
            it is unchanged and no backup is left.

    """
    ensure_unlocked([target])
    try:
        existing = target.read_bytes()
    except FileNotFoundError as error:
        raise FileSafetyError(
            f"{target.name} does not exist, so there is nothing to replace"
        ) from error
    except OSError as error:
        raise WriteError(
            f"could not read {target.name}; it may be open in an editor: {error}"
        ) from error
    if existing == data:
        return None
    backup = _store_backup(target, existing, datetime.now() if now is None else now)
    try:
        temp = _write_temp(target.parent, data)
    except OSError as error:
        _discard_backup(backup)
        raise WriteError(
            f"could not write the new {target.name}: {error}. It is unchanged, and the "
            "backup just made was removed."
        ) from error
    try:
        temp.replace(target)
    except OSError as error:
        _remove_quietly(temp)
        _discard_backup(backup)
        raise WriteError(
            f"could not replace {target.name}; it may be open in an editor ({error}). It is "
            "unchanged, and the backup just made was removed."
        ) from error
    return backup.path
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: all passed (38 earlier and 9 new).

Run: `uv run ruff format src/songsheets/files.py tests/unit/test_files.py; uv run ruff check --fix src tests; uv run mypy`
Expected: clean.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/files.py tests/unit/test_files.py
```

```bash
git commit -m "feat(files): replace a file only after a lock check and a dated backup"
```

---

### Task 6: `--as` names and the proposed `(new)` name

Spec section 4.3: when the usual name is taken, `build` proposes the usual name with a space
and `(new)` before the file type, `<Song> - G (new).docx`. `--as` takes a bare file name
ending in `.docx` (for `build`) or `.cho` (for `import`), written in the folder the file
would go in. It refuses a name with a path in it, a name that already exists (even with
`--overwrite`), and a name with another ending; each refusal names the option.

Two choices this plan makes (see "Open questions"):

- If `(new)` is taken too (a second rebuild beside the old chart), `proposed_name` gives
  `(new 2)`, then `(new 3)`, the first that is free, so the name it proposes is always one
  `--as` accepts.
- `--as` also refuses names Windows cannot hold or would change: the characters
  `< > : " | ? *` and control characters, a leading or trailing space, a device name
  (`CON`, `NUL`, `COM1` and the like), and names that start like this module's lock or
  temporary files. The ending is matched without regard to letter case.

Refusing `--as` on a build of more than one sheet, and `import --as` in a folder with no
source, are the commands' checks: this module cannot know either.

**Files:**

- Modify: `src/songsheets/files.py` (append)
- Modify: `tests/unit/test_files.py` (imports; append)

**Interfaces:**

- Consumes: `LOCK_PREFIX`, `TEMP_PREFIX`, `FileSafetyError` (Task 1); `MAX_NAME_TRIES`
  (Task 4).
- Produces:
  - `NEW_NOTE: str = "new"`
  - `class AsNameError(FileSafetyError)`
  - `def check_as_name(name: str, *, folder: Path, suffix: str) -> Path`
  - `def proposed_name(target: Path) -> str`

- [ ] **Step 1: Write the failing tests**

Add to the imports at the top of `tests/unit/test_files.py`:

```python
from songsheets.files import AsNameError, check_as_name, proposed_name
```

Append:

```python
class TestCheckAsName:
    """Tests of :func:`songsheets.files.check_as_name`."""

    @pytest.mark.parametrize(
        ("name", "suffix"),
        [
            ("Lorem Ipsum - G (new).docx", ".docx"),
            ("Lorem Ipsum - G alt.DOCX", ".docx"),
            ("Lorem Ipsum (second).cho", ".cho"),
        ],
    )
    def test_a_free_bare_name(self, tmp_path: Path, name: str, suffix: str) -> None:
        """When the name is bare, ends right and is free, check_as_name should return its path.

        Function under test: :func:`songsheets.files.check_as_name`
        """
        assert check_as_name(name, folder=tmp_path, suffix=suffix) == tmp_path / name

    @pytest.mark.parametrize(
        ("name", "message"),
        [
            pytest.param("Lorem/Lorem Ipsum.docx", "without a folder", id="forward slash"),
            pytest.param("Lorem\\Lorem Ipsum.docx", "without a folder", id="backslash"),
            pytest.param("..\\Lorem Ipsum.docx", "without a folder", id="parent folder"),
            pytest.param("C:Lorem Ipsum.docx", "Windows does not allow", id="drive"),
            pytest.param("Lorem Ipsum.doc", "must end in .docx", id="other ending"),
            pytest.param("Lorem Ipsum.docx.txt", "must end in .docx", id="ending not last"),
            pytest.param(".docx", "must end in .docx", id="ending only"),
            pytest.param("", "must end in .docx", id="empty"),
            pytest.param("Lorem Ipsum.docx ", "must end in .docx", id="trailing space"),
            pytest.param(" Lorem Ipsum.docx", "a space", id="leading space"),
            pytest.param("Lorem?.docx", "Windows does not allow", id="question mark"),
            pytest.param("Lorem\tIpsum.docx", "Windows does not allow", id="control"),
            pytest.param("CON.docx", "a device", id="device name"),
            pytest.param("com1.docx", "a device", id="device name in lower case"),
            pytest.param("~songsheets-lorem.docx", "temporary", id="temporary prefix"),
            pytest.param(".~lock.Lorem.docx", "lock", id="lock prefix"),
        ],
    )
    def test_a_bad_name_is_refused(self, tmp_path: Path, name: str, message: str) -> None:
        """When the name is not a bare, valid file name, check_as_name should refuse it.

        Function under test: :func:`songsheets.files.check_as_name`
        """
        # Act
        with pytest.raises(AsNameError) as caught:
            check_as_name(name, folder=tmp_path, suffix=".docx")

        # Assert
        assert str(caught.value).startswith("--as ")
        assert message in str(caught.value)
        assert _names(tmp_path) == []

    @pytest.mark.parametrize("name", ["Lorem Ipsum - G (new).docx", "lorem ipsum - g (new).docx"])
    def test_an_existing_name_is_refused(self, tmp_path: Path, name: str) -> None:
        """When the name exists, in any letter case, check_as_name should refuse it.

        Function under test: :func:`songsheets.files.check_as_name`
        """
        # Arrange
        existing = tmp_path / "Lorem Ipsum - G (new).docx"
        existing.write_bytes(b"lorem ipsum")

        # Act
        with pytest.raises(AsNameError, match="already exists") as caught:
            check_as_name(name, folder=tmp_path, suffix=".docx")

        # Assert
        assert "even with --overwrite" in str(caught.value)
        assert existing.read_bytes() == b"lorem ipsum"


class TestProposedName:
    """Tests of :func:`songsheets.files.proposed_name`."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("Lorem Ipsum - G.docx", "Lorem Ipsum - G (new).docx"),
            ("Lorem Ipsum - G (blues).docx", "Lorem Ipsum - G (blues) (new).docx"),
            ("Lorem Ipsum - lyrics.docx", "Lorem Ipsum - lyrics (new).docx"),
        ],
    )
    def test_the_usual_name_with_new(self, tmp_path: Path, name: str, expected: str) -> None:
        """When the name is taken, proposed_name should add `` (new)`` before the file type.

        Function under test: :func:`songsheets.files.proposed_name`
        """
        # Arrange
        target = tmp_path / name
        target.write_bytes(b"lorem ipsum")

        # Act
        proposed = proposed_name(target)

        # Assert
        assert proposed == expected

    def test_new_is_taken_too(self, tmp_path: Path) -> None:
        """When the ``(new)`` and ``(new 2)`` names are taken, it should propose ``(new 3)``.

        Function under test: :func:`songsheets.files.proposed_name`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        for name in [target.name, "Lorem Ipsum - G (new).docx", "Lorem Ipsum - G (new 2).docx"]:
            (tmp_path / name).write_bytes(b"lorem ipsum")

        # Act
        proposed = proposed_name(target)

        # Assert
        assert proposed == "Lorem Ipsum - G (new 3).docx"

    def test_the_proposed_name_passes_as(self, tmp_path: Path) -> None:
        """When the proposed name is given to ``--as``, check_as_name should accept it.

        Function under test: :func:`songsheets.files.proposed_name`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        target.write_bytes(b"lorem ipsum")
        (tmp_path / "Lorem Ipsum - G (new).docx").write_bytes(b"lorem ipsum")

        # Act
        proposed = proposed_name(target)

        # Assert
        assert check_as_name(proposed, folder=tmp_path, suffix=".docx") == tmp_path / proposed
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: collection error, `ImportError: cannot import name 'AsNameError'`.

- [ ] **Step 3: Write the code**

Below `MAX_NAME_TRIES` and its docstring in `src/songsheets/files.py`, add:

```python
NEW_NOTE: str = "new"
"""The note ``build`` adds to a taken name when it proposes another one:
``<Song> - G (new).docx``."""

_WINDOWS_DEVICE_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{number}" for number in range(1, 10)}
    | {f"LPT{number}" for number in range(1, 10)}
)
"""Names Windows keeps for devices, whatever ending follows them."""

_NOT_IN_A_WINDOWS_NAME = frozenset('<>:"|?*')
"""Characters Windows does not allow in a file name (slashes are checked first, as folders)."""
```

Append to `src/songsheets/files.py`:

```python
class AsNameError(FileSafetyError):
    """The name given to ``--as`` was refused; nothing was written."""


def _as_name_problem(name: str, suffix: str) -> str | None:
    """Return why ``name`` cannot be an ``--as`` name ending in ``suffix``, or None."""
    if "/" in name or "\\" in name:
        return "give a file name only, without a folder"
    if not name.lower().endswith(suffix.lower()) or len(name) <= len(suffix):
        return f"the name must end in {suffix}"
    if any(ord(character) < 32 or character in _NOT_IN_A_WINDOWS_NAME for character in name):
        return (
            "the name holds a character Windows does not allow "
            '(< > : " | ? * or a control character)'
        )
    if name != name.strip():
        return "the name starts or ends with a space"
    if name.startswith(LOCK_PREFIX):
        return "names starting .~lock. are lock files"
    if name.startswith(TEMP_PREFIX):
        return f"names starting {TEMP_PREFIX} are kept for temporary files"
    if name.split(".")[0].rstrip().upper() in _WINDOWS_DEVICE_NAMES:
        return "the name is one Windows keeps for a device"
    return None


def check_as_name(name: str, *, folder: Path, suffix: str) -> Path:
    """Return the path ``--as <name>`` names in ``folder``, or refuse the name.

    The name must be a bare file name (no folder), end in ``suffix`` (``.docx`` for
    ``build``, ``.cho`` for ``import``; letter case ignored), be a name Windows can hold
    unchanged, and not exist in ``folder``. ``--as`` never replaces a file, with or without
    ``--overwrite``.

    Raises:
        AsNameError: the name is refused; the message starts ``--as`` and says why.

    """
    problem = _as_name_problem(name, suffix)
    if problem is not None:
        raise AsNameError(f"--as {name!r}: {problem}")
    target = folder / name
    if target.exists():
        raise AsNameError(
            f"--as {name!r}: {name} already exists in {folder.name}; --as never replaces a "
            "file, even with --overwrite"
        )
    return target


def proposed_name(target: Path) -> str:
    """Return the name ``build`` proposes when ``target`` is taken.

    The usual name with a space and ``(new)`` before the file type,
    ``<Song> - G (new).docx``. If that is taken too, ``(new 2)``, ``(new 3)`` and on: the
    first name not in the folder, so ``--as`` accepts it.

    Raises:
        FileSafetyError: :data:`MAX_NAME_TRIES` names are all taken.

    """
    for count in range(1, MAX_NAME_TRIES + 1):
        note = NEW_NOTE if count == 1 else f"{NEW_NOTE} {count}"
        name = f"{target.stem} ({note}){target.suffix}"
        if not (target.parent / name).exists():
            return name
    raise FileSafetyError(
        f"no free name for a new copy of {target.name}: {MAX_NAME_TRIES} names are taken"
    )
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: all passed (47 earlier and 26 new).

Run: `uv run ruff format src/songsheets/files.py tests/unit/test_files.py; uv run ruff check --fix src tests; uv run mypy; uv run lint-imports`
Expected: clean.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/files.py tests/unit/test_files.py
```

```bash
git commit -m "feat(files): check --as names and propose a (new) name"
```

---

## After the last task

- [ ] Run the whole gate once, by its parts (each line of `.claude/gate.json`):

```bash
uv run ruff format --check .
uv run ruff check .
uv run lint-imports
uv run mypy
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest --no-testmon -q -m "not local"
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness/ --no-testmon -n auto -q
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest -m local --no-testmon -q
```

Expected: every line clean or passed. The `local` line needs `SONGSHEETS_RULES_DOC` set on
the machine, as for the foundation plan; this plan adds no `local` test.

- [ ] Check the module against spec section 7.2 once more: no function in `files.py` deletes
  a file it did not make in the same call, and nothing in it opens a lock file.

## Notes for the plans that use this module

- **`sheets build`**: when the usual name is free, `write_new`. When it is taken and there is
  no `--overwrite`: compare by rendering (`check --against`), print the difference, print
  `proposed_name(target)`, write nothing. With `--as`: `check_as_name(name, folder=...,
  suffix=".docx")`, then `write_new`; refuse `--as` with more than one sheet before calling
  either. With `--overwrite`: `ensure_unlocked([target])` before rendering, then compare and
  print, then `replace_with_backup` only if the rendered files differ.
- **`sheets meta`**: for the source and each arrangement it changes, `replace_with_backup`
  with the new text encoded as UTF-8. A source the change leaves the same returns None, which
  is "nothing changed".
- **`sheets import`**: `write_new(folder / f"{folder.name}.cho", ...)`; with `--as`,
  `check_as_name(name, folder=..., suffix=".cho")` and then `write_new`.
- **`sheets service`**: `ensure_unlocked(every output)` before judging any; then for each
  output, `write_new` when missing and `replace_with_backup` (only with `--overwrite`) when
  different. A shortcut is written the same way, as bytes.
- **`sheets catalog`**: the report is the tool's own file and is rewritten without a backup.
  This module has no function for that on purpose; the catalog plan adds one (for example a
  `replace_own_file` that writes under a temporary name and calls `Path.replace`) together
  with its check that a `--report` path naming any other existing file is refused.
- Every refusal and every failed write or backup is a `FileSafetyError` subclass whose
  message is ready to print. Lock messages name only file names and a date, never the lock
  file's contents. Looking for a lock or an existing name (`find_lock`, `Path.exists`) is
  not wrapped: a folder that cannot be read at all (no permission to list it) raises a
  plain `OSError`, which the command reports like any other read error.

## Open questions for the user

1. **Third backup in one minute.** The spec says it "adds a count" without the form. This
   plan uses `<name> 2026-12-05 1432 (2).docx`. Another form is a one-line change in
   `backup_names`.
2. **`(new)` already taken.** The spec proposes `<Song> - G (new).docx`. When that exists
   (a second rebuild), this plan proposes `(new 2)`, `(new 3)`, so the suggestion always
   works with `--as`. The alternative is to always propose `(new)` and let `--as` refuse it.
3. **Removing the backup after a failed final rename, for `build` and `service` too.** The
   spec states it for `meta` only. This plan does it for every caller, so a failed run never
   leaves a backup of a file that was not changed.
4. **Word's own lock files.** Word marks an open document with a `~$` file, not a
   `.~lock.` file. The spec names only LibreOffice's lock, so Word's is not checked; Word
   holds the file open, so the final rename then fails with "may be open in an editor"
   instead of the lock message. Checking `~$` files too would be a small addition to Task 2.

## Resume State

- Last completed task: none (plan not started)
- Commit SHA: none yet
- Checkboxes: 0 ticked
- Next task: Task 1: The `files` module, its constants and its place in the import rules
- Known-failing tests / caveats: Task 1 edits `pyproject.toml` and
  `tests/fitness/test_pure_imports.py`, which sibling wave-1 plans also edit; merge by keeping
  every module listed, as "The wave-1 import layers" says, and add `"files"` to the
  `TestAllowedInternal` row of every module in an entry above `files`'s (Task 1, Step 5)
