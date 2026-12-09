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
| Word's own lock (`~$` owner file) stops a write the same way (user decision, 2026-12-08; not in the spec) | Task 2 |
| `service` checks every output for a lock before writing any | Task 2 (`ensure_unlocked` takes many targets) |
| Every file is written under a temporary name and renamed when complete; a stopped write leaves no file of the final name and no temporary file | Task 3 |
| Song sources and `--as` targets are written only where no file exists | Task 3 (`write_new`) |
| Dated backup names: date; then date and time with no colon; then a count; a backup is never replaced; if the copy cannot be made, stop | Task 4 |
| `--overwrite` steps in order: lock check, same-check, backup, temporary write and rename; any failure leaves the original untouched | Task 5 |
| `meta`: if the final rename fails, say the file may be open and remove the backup just made (for every command, user confirmed 2026-12-08) | Task 5 |
| Every rename into place is tried again while Windows reports a file in use, up to 5 tries in about 2 seconds (user decision, 2026-12-08; not in the spec) | Task 3 (helper, `write_new`), Task 4 (backups), Task 5 (`--overwrite`) |
| `--as` takes a bare file name with the right ending that does not exist; the `(new)` name `build` proposes, with a warning from `(new 2)` on (the warning is a user decision, 2026-12-08) | Task 6 |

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
WORD_LOCK_PREFIX: str = "~$"
TEMP_PREFIX: str = "~songsheets-"
TEMP_SUFFIX: str = ".tmp"
NEW_NOTE: str = "new"
MAX_NAME_TRIES: int = 1000
RENAME_TRIES: int = 5
RENAME_WAIT: float = 0.5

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

@dataclass(frozen=True)
class ProposedName:
    name: str
    warning: str | None

def lock_path(target: Path) -> Path
def find_lock(target: Path) -> LockFile | None
def lock_message(lock: LockFile) -> str
def ensure_unlocked(targets: Iterable[Path]) -> None
def write_new(target: Path, data: bytes) -> None
def backup_names(name: str, now: datetime) -> Iterator[str]
def make_backup(original: Path, *, now: datetime | None = None) -> Path
def replace_with_backup(target: Path, data: bytes, *, now: datetime | None = None) -> Path | None
def check_as_name(name: str, *, folder: Path, suffix: str) -> Path
def proposed_name(target: Path) -> ProposedName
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

- [x] **Step 1: Write the failing tests**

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

- [x] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: collection error, `ModuleNotFoundError: No module named 'songsheets.files'`.

- [x] **Step 3: Write the module**

Create `src/songsheets/files.py`:

```python
"""The file-safety layer of spec section 7.2: every write into a song or service folder.

Three rules hold for every file this module writes:

- It is written under a temporary name in the same folder and renamed into place only when
  complete, so a stopped run never leaves half a file under the final name.
- A file that is already there is replaced only through :func:`replace_with_backup`, which
  the commands call only with ``--overwrite`` (and ``sheets meta``). It checks for a lock
  file, then copies the original into ``_backups`` under a dated name, then writes.
- A lock file beside a file, LibreOffice's (``.~lock.<name>#``) or Word's (``~$...``),
  stops every write to it. This module never deletes or opens a lock file.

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

- [x] **Step 4: List `files` in the import-linter layers contract (shared file)**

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

- [x] **Step 5: Add `files` to the import-rule fitness tests (shared file)**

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

- [x] **Step 6: Run the tests and checks**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: 7 passed.

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness/test_pure_imports.py -q --no-testmon`
Expected: all passed, `files` now among the modules whose imports are checked.

Run: `uv run ruff format src/songsheets/files.py tests/unit/test_files.py tests/fitness/test_pure_imports.py; uv run ruff check --fix src tests; uv run mypy; uv run lint-imports`
Expected: no changes after formatting, no lint errors, `Success: no issues found`, and both
import-linter contracts kept.

- [x] **Step 7: Commit**

```bash
git add src/songsheets/files.py tests/unit/test_files.py pyproject.toml tests/fitness/test_pure_imports.py
```

```bash
git commit -m "feat(files): add the file-safety module and list it in the import rules"
```

> **As built (`3c393fd`):** matches plan.

---

### Task 2: Lock files

Spec section 7.2: a `.~lock.*#` file means the document is open; stop, and say which file,
the lock's date, and that a lock left by a crash is cleared by deleting that lock file. The
tool never deletes one. Section 12.4: a lock for a different chart in the same folder does
not stop a build; `<Song> - #.docx` with `.~lock.<Song> - #.docx#` is recognized. The lock's
date is the lock file's modified time; the file's contents (which name the user and the
computer) are never read or printed.

Word's own lock is checked too (the user's answer to open question 4, 2026-12-08; the spec
names only LibreOffice's). Word marks an open document with an owner file, `~$` and the
document's name: the whole name when the part before the ending is 6 characters or fewer
(`Lorem.docx` gives `~$Lorem.docx`), the name less its first character when that part is 7
(`Lorem I.docx` gives `~$orem I.docx`), and less its first two when it is 8 or more
(`Lorem Ipsum - G.docx` gives `~$rem Ipsum - G.docx`). The check does not rely on that rule
alone: any `~$` file in the same folder whose name after `~$` is the end of the target's
name and at most two characters shorter, letter case ignored, is taken for Word's lock. Two
documents whose names differ only in their first two characters share one owner-file name;
a lock for either then stops a write to both, which errs on the safe side. Word's owner file
is never opened (it holds a user name); the message is the same as for LibreOffice's lock,
naming only the file names and the lock's modified date, plus one sentence saying the `~$`
file is hidden and how to see it in File Explorer (added 2026-12-08).

**Files:**

- Modify: `src/songsheets/files.py` (append)
- Modify: `tests/unit/test_files.py` (append)

**Interfaces:**

- Consumes: `LOCK_PREFIX`, `LOCK_SUFFIX`, `FileSafetyError` (Task 1).
- Produces:
  - `WORD_LOCK_PREFIX: str = "~$"`
  - `@dataclass(frozen=True) class LockFile: path: Path; target: Path; modified: datetime`
  - `def lock_path(target: Path) -> Path`
  - `def find_lock(target: Path) -> LockFile | None`
  - `def lock_message(lock: LockFile) -> str`
  - `class FileLockedError(FileSafetyError)` with `locks: tuple[LockFile, ...]`
  - `def ensure_unlocked(targets: Iterable[Path]) -> None`

- [x] **Step 1: Write the failing tests**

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


def _make_word_lock(folder: Path, lock_name: str) -> Path:
    """Write a Word-style owner file called ``lock_name`` in ``folder``, dated ``_LOCK_TIME``.

    Its contents stand in for the user name Word writes there.
    """
    lock = folder / lock_name
    lock.write_bytes(b"sit amet")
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

    @pytest.mark.parametrize(
        ("name", "lock_name"),
        [
            pytest.param("Lorem.docx", "~$Lorem.docx", id="6 characters or fewer"),
            pytest.param("Lorem I.docx", "~$orem I.docx", id="7 characters"),
            pytest.param("Lorem Ipsum - G.docx", "~$rem Ipsum - G.docx", id="8 or more"),
        ],
    )
    def test_a_word_lock_for_the_file(self, tmp_path: Path, name: str, lock_name: str) -> None:
        """When Word's owner file for the file is in the folder, find_lock should return it.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        target = tmp_path / name
        target.write_bytes(b"lorem ipsum")
        lock = _make_word_lock(tmp_path, lock_name)

        # Act
        found = find_lock(target)

        # Assert
        assert found == LockFile(path=lock, target=target, modified=_LOCK_TIME)

    @pytest.mark.parametrize(
        "lock_name",
        [
            pytest.param("~$rem Ipsum - #.docx", id="another chart's lock"),
            pytest.param("~$sum - G.docx", id="the lock of a shorter name"),
        ],
    )
    def test_an_unrelated_word_lock(self, tmp_path: Path, lock_name: str) -> None:
        """When a ``~$`` file is not the file's Word lock, find_lock should return None.

        ``~$sum - G.docx`` is Word's lock for ``Ipsum - G.docx``: the end of the target's name,
        but more than two characters shorter.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        target.write_bytes(b"lorem ipsum")
        _make_word_lock(tmp_path, lock_name)

        # Act
        found = find_lock(target)

        # Assert
        assert found is None

    def test_a_word_lock_in_other_letter_case(self, tmp_path: Path) -> None:
        """When Word's lock differs only in letter case, find_lock should still find it.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        lock = _make_word_lock(tmp_path, "~$REM IPSUM - G.DOCX")

        # Act
        found = find_lock(tmp_path / "Lorem Ipsum - G.docx")

        # Assert
        assert found is not None
        assert found.path == lock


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

    def test_a_word_lock_says_it_is_hidden(self, tmp_path: Path) -> None:
        """When Word's lock is described, it should say the lock is hidden, not its contents.

        Function under test: :func:`songsheets.files.lock_message`
        """
        # Arrange
        _make_word_lock(tmp_path, "~$rem Ipsum - G.docx")
        lock = find_lock(tmp_path / "Lorem Ipsum - G.docx")
        assert lock is not None

        # Act
        message = lock_message(lock)

        # Assert
        assert message == (
            "Lorem Ipsum - G.docx is open in another program: its lock file "
            "~$rem Ipsum - G.docx is dated 2026-12-05 14:32. If no program has it open, a "
            "crash left the lock behind; delete ~$rem Ipsum - G.docx to clear it. It is a "
            "hidden file: turn on Hidden items in File Explorer's View menu to see it."
        )
        assert "sit amet" not in message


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

- [x] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: collection error, `ImportError: cannot import name 'FileLockedError'`.

- [x] **Step 3: Write the code**

In `src/songsheets/files.py`, below `from __future__ import annotations`, add:

```python
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
```

Below `LOCK_SUFFIX` and its docstring, add:

```python
WORD_LOCK_PREFIX: str = "~$"
"""The start of Word's owner file, which marks a document open in Word."""
```

Append to `src/songsheets/files.py`:

```python
@dataclass(frozen=True)
class LockFile:
    """A LibreOffice or Word lock file found beside a file this module was asked to write.

    ``modified`` is the lock file's modified time, in local time. The lock's contents name
    the user (and, for LibreOffice, the computer), so they are never read.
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


def _is_word_lock_for(lock_name: str, target_name: str) -> bool:
    """Return whether ``lock_name`` may be Word's owner file for a file called ``target_name``.

    Word names it ``~$`` and the document's name, dropping the name's first character when
    the part before the ending is 7 characters long and its first two when it is 8 or more
    (``Lorem Ipsum - G.docx`` gives ``~$rem Ipsum - G.docx``). So a ``~$`` name counts when
    the rest of it is the end of ``target_name`` and at most two characters shorter. Letter
    case is ignored, as Windows ignores it.
    """
    if not lock_name.startswith(WORD_LOCK_PREFIX):
        return False
    rest = lock_name[len(WORD_LOCK_PREFIX) :].casefold()
    name = target_name.casefold()
    return rest != "" and len(rest) >= len(name) - 2 and name.endswith(rest)


def _word_lock_path(target: Path) -> Path | None:
    """Return Word's owner file for ``target`` in its folder, or None when there is none.

    A missing folder holds no lock. Only names are compared; no file is opened.

    Raises:
        OSError: the folder exists but cannot be listed.

    """
    try:
        entries = sorted(target.parent.iterdir())
    except FileNotFoundError:
        return None
    for entry in entries:
        if entry.name.casefold() != target.name.casefold() and _is_word_lock_for(
            entry.name, target.name
        ):
            return entry
    return None


def find_lock(target: Path) -> LockFile | None:
    """Return the lock file beside ``target``, or None when there is none.

    LibreOffice's lock (:func:`lock_path`) is looked for first, then Word's owner file: any
    ``~$`` file in the same folder whose name after ``~$`` is the end of ``target``'s name
    and at most two characters shorter, letter case ignored (Word drops up to two leading
    characters of a long name). A lock file is only looked at, never opened or deleted:
    its contents name the user.

    Raises:
        OSError: the folder cannot be read, so whether a lock exists is unknown.

    """
    for lock in (lock_path(target), _word_lock_path(target)):
        if lock is None:
            continue
        try:
            modified = lock.stat().st_mtime
        except FileNotFoundError:
            continue
        return LockFile(path=lock, target=target, modified=datetime.fromtimestamp(modified))
    return None


def lock_message(lock: LockFile) -> str:
    """Return what the user is told about ``lock``: the file, the lock's date and the fix.

    Word's owner file is hidden, so for a Word lock the message also says how to see it.
    """
    message = (
        f"{lock.target.name} is open in another program: its lock file {lock.path.name} is "
        f"dated {lock.modified:%Y-%m-%d %H:%M}. If no program has it open, a crash left the "
        f"lock behind; delete {lock.path.name} to clear it."
    )
    if lock.path.name.startswith(WORD_LOCK_PREFIX):
        message += (
            " It is a hidden file: turn on Hidden items in File Explorer's View menu to see it."
        )
    return message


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

- [x] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: all passed (7 from Task 1 and 18 new).

Run: `uv run ruff format src/songsheets/files.py tests/unit/test_files.py; uv run ruff check --fix src tests; uv run mypy`
Expected: clean.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/files.py tests/unit/test_files.py
```

```bash
git commit -m "feat(files): find lock files and stop a write to an open file"
```

> **As built (`78383a3`):** matches plan.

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

Every final rename this module makes is tried again while Windows reports a file in use
(the user's answer to open question 3, 2026-12-08, widened the same day to every rename).
Virus scanners, the Windows search indexer and cloud sync open a file for a moment, often a
file just written, and Windows then refuses the rename with a sharing violation or "access
denied", both raised as `PermissionError`. So `_rename_patiently` tries a rename up to
`RENAME_TRIES` (5) times, waiting `RENAME_WAIT` (0.5 seconds) between tries, about 2 seconds
in all. Any other error, `FileExistsError` included, ends it at once. The wait goes through
the private `_pause` helper; an autouse `pauses` fixture in the tests replaces it with a
recorder, so no test sleeps. This task uses it for `write_new`'s rename; Task 4 uses it for
the backup's rename and Task 5 for the final replace.

**Files:**

- Modify: `src/songsheets/files.py` (imports; constants; append)
- Modify: `tests/unit/test_files.py` (imports; append)

**Interfaces:**

- Consumes: `ensure_unlocked`, `FileLockedError` (Task 2); `TEMP_PREFIX`, `TEMP_SUFFIX`,
  `FileSafetyError` (Task 1).
- Produces:
  - `RENAME_TRIES: int = 5`, `RENAME_WAIT: float = 0.5`
  - `class TargetExistsError(FileSafetyError)`, `class WriteError(FileSafetyError)`
  - `def write_new(target: Path, data: bytes) -> None`
  - private helpers Tasks 4 and 5 use: `_flush_to_disk(handle: BufferedWriter) -> None`,
    `_write_temp(folder: Path, data: bytes) -> Path`, `_remove_quietly(path: Path) -> None`,
    `_pause(seconds: float) -> None`,
    `_rename_patiently(move: Callable[[Path], object], destination: Path) -> None`

- [x] **Step 1: Write the failing tests**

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


@pytest.fixture(autouse=True)
def pauses(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Record each wait between rename tries instead of sleeping, so no test waits."""
    waited: list[float] = []
    monkeypatch.setattr(files, "_pause", waited.append)
    return waited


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

    def test_a_rename_refused_once_succeeds_on_the_next_try(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pauses: list[float]
    ) -> None:
        """When the rename is refused once as in use, write_new should try again and write.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        real_rename = Path.rename
        tries: list[Path] = []

        def busy_once(self: Path, destination: Path) -> Path:
            tries.append(destination)
            if len(tries) == 1:
                return _refuse(self, destination)
            return real_rename(self, destination)

        monkeypatch.setattr(Path, "rename", busy_once)

        # Act
        write_new(target, b"lorem ipsum")

        # Assert
        assert tries == [target, target]
        assert pauses == [files.RENAME_WAIT]
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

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

- [x] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: collection error, `ImportError: cannot import name 'TargetExistsError'`.

- [x] **Step 3: Write the code**

In `src/songsheets/files.py`, make the import block below `from __future__ import annotations`:

```python
import contextlib
import os
import tempfile
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from io import BufferedWriter
from pathlib import Path
```

Below `TEMP_SUFFIX` and its docstring, add:

```python
RENAME_TRIES: int = 5
"""How many times a rename into place is tried while Windows reports a file in use (a virus
scanner, the search indexer or cloud sync holding it for a moment)."""

RENAME_WAIT: float = 0.5
"""Seconds to wait between those tries: four waits, about 2 seconds in all."""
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


def _pause(seconds: float) -> None:
    """Wait ``seconds`` between rename tries; the tests replace this so none of them sleeps."""
    time.sleep(seconds)


def _rename_patiently(move: Callable[[Path], object], destination: Path) -> None:
    """Call ``move(destination)``, trying again while Windows reports a file in use.

    ``move`` is a temporary file's bound ``rename`` or ``replace``. A sharing violation or
    "access denied" (``PermissionError``) usually means another program has a file open for
    a moment, so up to :data:`RENAME_TRIES` tries are made, :data:`RENAME_WAIT` seconds
    apart. Any other error, ``FileExistsError`` included, ends it at once.

    Raises:
        OSError: the last try failed, or the rename failed for another reason.

    """
    for _ in range(RENAME_TRIES - 1):
        try:
            move(destination)
        except PermissionError:
            _pause(RENAME_WAIT)
        else:
            return
    move(destination)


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
    rename is tried again while Windows reports a file in use (:func:`_rename_patiently`).
    The folder is not made: a missing folder is a :class:`WriteError`.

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
        _rename_patiently(temp.rename, target)
    except FileExistsError as error:
        _remove_quietly(temp)
        raise TargetExistsError(_exists_message(target)) from error
    except OSError as error:
        _remove_quietly(temp)
        raise WriteError(f"could not write {target.name}: {error}") from error
    except BaseException:
        _remove_quietly(temp)
        raise
```

- [x] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: all passed (25 earlier and 9 new).

Run: `uv run ruff format src/songsheets/files.py tests/unit/test_files.py; uv run ruff check --fix src tests; uv run mypy`
Expected: clean.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/files.py tests/unit/test_files.py
```

```bash
git commit -m "feat(files): write new files under a temporary name and rename"
```

> **As built (`0e2967d`):** diverged — cleans up on any interruption, not only OSError; reason: deep review Important 1, spec 7.2 and 12.4 (fix `03e3aa5`). Later: `_rename_patiently` takes an optional `before_try` check, called before every try (commit `5a0c0bb`).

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
runs at once. Each rename goes through `_rename_patiently` (Task 3), so a name refused
because Windows reports a file in use is tried again, while a name that exists
(`FileExistsError`) moves straight on to the next name. A backup that fails partway is
removed, and so is a `_backups` folder this call made and left empty; a backup or folder
that was already there is never touched.

Windows ignores the read-only attribute on a folder when files are made in it, so the
"backup cannot be made" tests use a `_backups` that is a file, not a folder, and a write that
fails halfway.

**Files:**

- Modify: `src/songsheets/files.py` (imports; append)
- Modify: `tests/unit/test_files.py` (imports; append)

**Interfaces:**

- Consumes: `BACKUPS_FOLDER` (Task 1); `_write_temp`, `_remove_quietly`,
  `_rename_patiently` (Task 3).
- Produces:
  - `MAX_NAME_TRIES: int = 1000`
  - `class BackupError(FileSafetyError)`
  - `def backup_names(name: str, now: datetime) -> Iterator[str]`
  - `def make_backup(original: Path, *, now: datetime | None = None) -> Path`
  - private, for Task 5: `@dataclass(frozen=True) class _Backup: path: Path; made_folder: bool`,
    `_store_backup(original: Path, data: bytes, now: datetime) -> _Backup`,
    `_discard_backup(backup: _Backup) -> None`

- [x] **Step 1: Write the failing tests**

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

    def test_a_rename_refused_once_succeeds_on_the_next_try(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pauses: list[float]
    ) -> None:
        """When the backup's rename is refused once as in use, make_backup should try again.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        original = tmp_path / "Lorem Ipsum - G.docx"
        original.write_bytes(b"lorem ipsum")
        expected = tmp_path / "_backups" / "Lorem Ipsum - G 2026-12-05.docx"
        real_rename = Path.rename
        tries: list[Path] = []

        def busy_once(self: Path, destination: Path) -> Path:
            tries.append(destination)
            if len(tries) == 1:
                return _refuse(self, destination)
            return real_rename(self, destination)

        monkeypatch.setattr(Path, "rename", busy_once)

        # Act
        backup = make_backup(original, now=_NOW)

        # Assert
        assert backup == expected
        assert tries == [expected, expected]
        assert pauses == [files.RENAME_WAIT]
        assert backup.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path / "_backups") == ["Lorem Ipsum - G 2026-12-05.docx"]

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

- [x] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: collection error, `ImportError: cannot import name 'BackupError'`.

- [x] **Step 3: Write the code**

In `src/songsheets/files.py`, make the import block below `from __future__ import annotations`:

```python
import contextlib
import itertools
import os
import tempfile
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime
from io import BufferedWriter
from pathlib import Path, PurePath
```

Below `TEMP_SUFFIX` and its docstring (above `RENAME_TRIES`), add:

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
    dated name. A rename refused because a file is in use is tried again
    (:func:`_rename_patiently`). On failure, the temporary file and a folder this call made
    are removed, whether it failed or the run was interrupted.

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
    except BaseException:
        _remove_folder_if_made(folder, made_folder)
        raise
    for name in itertools.islice(backup_names(original.name, now), MAX_NAME_TRIES):
        backup = folder / name
        try:
            _rename_patiently(temp.rename, backup)
        except FileExistsError:
            continue
        except OSError as error:
            _remove_quietly(temp)
            _remove_folder_if_made(folder, made_folder)
            raise BackupError(_backup_failed(original, error)) from error
        except BaseException:
            _remove_quietly(temp)
            _remove_folder_if_made(folder, made_folder)
            raise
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

- [x] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: all passed (34 earlier and 13 new).

Run: `uv run ruff format src/songsheets/files.py tests/unit/test_files.py; uv run ruff check --fix src tests; uv run mypy`
Expected: clean.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/files.py tests/unit/test_files.py
```

```bash
git commit -m "feat(files): make dated backups in _backups that are never replaced"
```

> **As built (`32f021f`):** diverged — cleans up on any interruption, not only OSError; reason: deep review Important 1, spec 7.2 and 12.4 (fix `03e3aa5`). Later: `_store_backup` decides `made_folder` from `mkdir` itself (deep review Minor 3, `7fd4cc0`).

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
copy of a file that is still there, and a failed run then leaves nothing behind. The spec
states it only for `meta`; the user confirmed it for `build` and `service` too on
2026-12-08 (open question 3).

The final rename is more tolerant of brief interruptions (the user's answer to open question
3, 2026-12-08). Virus scanners, the Windows search indexer and cloud sync open a file for a
moment, and Windows then refuses the rename with a sharing violation or "access denied",
both raised as `PermissionError`. So the replace goes through Task 3's `_rename_patiently`:
up to `RENAME_TRIES` (5) tries, `RENAME_WAIT` (0.5 seconds) apart, about 2 seconds in all.
Any other error ends at once. When the last try fails, or another error comes, it ends as
before: the temporary file and the backup just made are removed, and the message says the
file may be open in an editor. The tests' autouse `pauses` fixture (Task 3) records the
waits, so none of them sleeps.

**Files:**

- Modify: `src/songsheets/files.py` (append)
- Modify: `tests/unit/test_files.py` (imports; append)

**Interfaces:**

- Consumes: `ensure_unlocked` (Task 2); `WriteError`, `RENAME_WAIT`, `_write_temp`,
  `_remove_quietly`, `_rename_patiently`, and the tests' `pauses` fixture (Task 3);
  `_store_backup`, `_discard_backup` (Task 4).
- Produces:
  `def replace_with_backup(target: Path, data: bytes, *, now: datetime | None = None) -> Path | None`,
  which returns the backup's path, or None when nothing was written.

- [x] **Step 1: Write the failing tests**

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

    def test_a_rename_refused_twice_succeeds_on_the_third_try(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pauses: list[float]
    ) -> None:
        """When the final rename is refused twice as in use, it should succeed on try three.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        real_replace = Path.replace
        tries: list[Path] = []

        def busy_twice(self: Path, destination: Path) -> Path:
            tries.append(destination)
            if len(tries) <= 2:
                return _refuse(self, destination)
            return real_replace(self, destination)

        monkeypatch.setattr(Path, "replace", busy_twice)

        # Act
        backup = replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert tries == [target, target, target]
        assert pauses == [files.RENAME_WAIT, files.RENAME_WAIT]
        assert target.read_bytes() == b"dolor sit amet"
        assert backup is not None
        assert backup.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx", "_backups"]

    def test_a_rename_refused_every_time_gives_up_after_five_tries(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pauses: list[float]
    ) -> None:
        """When every try is refused as in use, it should stop after 5 and leave nothing new.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        tries: list[Path] = []

        def always_busy(self: Path, destination: Path) -> Path:
            tries.append(destination)
            return _refuse(self, destination)

        monkeypatch.setattr(Path, "replace", always_busy)

        # Act
        with pytest.raises(WriteError, match="may be open in an editor") as caught:
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert len(tries) == 5
        assert len(pauses) == 4
        assert sum(pauses) == pytest.approx(2.0)
        assert "the backup just made was removed" in str(caught.value)
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_another_rename_error_is_not_tried_again(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pauses: list[float]
    ) -> None:
        """When the final rename fails other than as in use, it should stop after one try.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        tries: list[Path] = []

        def broken(self: Path, destination: Path) -> Path:
            tries.append(destination)
            raise OSError("lorem ipsum: the device is not ready")

        monkeypatch.setattr(Path, "replace", broken)

        # Act
        with pytest.raises(WriteError, match="may be open in an editor"):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert len(tries) == 1
        assert pauses == []
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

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

- [x] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: collection error, `ImportError: cannot import name 'replace_with_backup'`.

- [x] **Step 3: Write the code**

Append to `src/songsheets/files.py`:

Also add `import ctypes` and `import logging` to the imports and, after them,
`_log = logging.getLogger(__name__)`. `_rename_patiently` (Task 3) takes a third argument,
`before_try: Callable[[], None] | None = None`, called immediately before every try.

```python
class _TargetChangedError(Exception):
    """The file being replaced was changed or deleted by another program after it was read."""


def _stat_signature(info: os.stat_result) -> tuple[int, int]:
    """Return a file's size and modified time in nanoseconds, the pair that shows a change."""
    return (info.st_size, info.st_mtime_ns)


def _unchanged_check(target: Path, signature: tuple[int, int]) -> Callable[[], None]:
    """Return a check that raises :class:`_TargetChangedError` unless ``target`` is as read.

    The check stats ``target`` again and compares its size and modified time with
    ``signature``; a file that has vanished counts as changed.
    """

    def check() -> None:
        try:
            now = _stat_signature(target.stat())
        except FileNotFoundError as error:
            raise _TargetChangedError from error
        if now != signature:
            raise _TargetChangedError

    return check


_KEPT_ATTRIBUTES: int = stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM
"""The only attributes a replaced file keeps: Hidden and System. Read-only is refused up
front and no other attribute is copied."""


def _set_attributes(path: Path, attributes: int) -> None:
    """Set ``path``'s Windows file attributes to exactly ``attributes``.

    Raises:
        OSError: Windows refused; the error code is the call's last error.

    """
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    if not kernel32.SetFileAttributesW(str(path), attributes):
        raise ctypes.WinError(ctypes.get_last_error())


def _keep_attributes(target: Path, old_attributes: int) -> None:
    """Give the new ``target`` the Hidden and System bits the file it replaced had.

    The new file's other attributes are kept. This is best effort: the file is already
    written correctly, so a failure only logs a warning and raises nothing.
    """
    wanted = old_attributes & _KEPT_ATTRIBUTES
    if not wanted:
        return
    try:
        _set_attributes(target, target.stat().st_file_attributes | wanted)
    except OSError as error:
        _log.warning(
            "attributes not copied file=%s wanted=%#x error=%s", target.name, wanted, error
        )


def replace_with_backup(target: Path, data: bytes, *, now: datetime | None = None) -> Path | None:
    """Replace ``target`` with ``data`` after a dated backup, in the order of spec section 7.2.

    1. A lock file beside ``target`` stops it.
    2. If ``target`` already holds exactly ``data``, nothing is written, no backup is made,
       and None is returned. (A command that compares Word sheets by rendering them does
       that before calling this.) A read-only ``target`` is refused here, before any backup.
    3. ``target`` is copied into ``_backups`` (:func:`make_backup`'s names).
    4. ``data`` is written under a temporary name and renamed over ``target``; while Windows
       reports ``target`` in use, the rename is tried again (:func:`_rename_patiently`).

    If the file it replaced was Hidden or System, the new file is made so too, on the
    best-effort basis of :func:`_keep_attributes`: a failure to set them is logged as a
    warning and does not fail the replace. No other attribute is copied.

    The size and modified time of ``target`` are noted as it is read, and checked again
    immediately before every try at step 4. If another program has changed or deleted it
    since, nothing is written: the temporary file is removed, ``target`` is left as that
    program wrote it, and the backup just made is kept, as a true copy of what ``target``
    was when it was read.

    If step 4 fails or the run is interrupted before ``target`` is replaced, the backup just
    made is removed, so a stopped run leaves nothing behind and ``target`` is unchanged. ``now``
    defaults to the current local time.

    Returns:
        The backup's path, or None when nothing was written.

    Raises:
        FileLockedError: a lock file sits beside ``target``; no backup is made.
        FileSafetyError: ``target`` does not exist (a missing file is written with
            :func:`write_new`).
        BackupError: the backup could not be made; nothing is written.
        WriteError: ``target`` is read-only, or could not be read or replaced (it may be open
            in an editor); it is unchanged and no backup is left. Or ``target`` changed while
            it was being replaced; it is as the other program left it and the backup is kept.

    """
    ensure_unlocked([target])
    try:
        # Stat before reading: a change during the read then shows up as a mismatch later.
        info = target.stat()
        existing = target.read_bytes()
        read_only = bool(info.st_file_attributes & stat.FILE_ATTRIBUTE_READONLY)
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
    if read_only:
        raise WriteError(
            f"{target.name} is read-only, so nothing was written; clear Read-only in the "
            "file's Properties to replace it"
        )
    backup = _store_backup(target, existing, datetime.now() if now is None else now)
    try:
        temp = _write_temp(target.parent, data)
    except OSError as error:
        _discard_backup(backup)
        raise WriteError(
            f"could not write the new {target.name}: {error}. It is unchanged, and the "
            "backup just made was removed."
        ) from error
    except BaseException:
        _discard_backup(backup)
        raise
    try:
        _rename_patiently(temp.replace, target, _unchanged_check(target, _stat_signature(info)))
    except _TargetChangedError as error:
        _remove_quietly(temp)
        raise WriteError(
            f"{target.name} changed while it was being replaced; nothing was written. A "
            f"backup of the earlier version is in {BACKUPS_FOLDER}. Run the command again."
        ) from error
    except OSError as error:
        _remove_quietly(temp)
        _discard_backup(backup)
        raise WriteError(
            f"could not replace {target.name}; it may be open in an editor ({error}). It is "
            "unchanged, and the backup just made was removed."
        ) from error
    except BaseException:
        # An interrupt can arrive just after the replace worked. The temporary file being
        # gone is then the only proof the target was replaced, and the backup must stay.
        if temp.exists():
            _remove_quietly(temp)
            _discard_backup(backup)
        raise
    _keep_attributes(target, info.st_file_attributes)
    return backup.path
```

- [x] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: all passed (47 earlier and 12 new).

Run: `uv run ruff format src/songsheets/files.py tests/unit/test_files.py; uv run ruff check --fix src tests; uv run mypy`
Expected: clean.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/files.py tests/unit/test_files.py
```

```bash
git commit -m "feat(files): replace a file only after a lock check and a dated backup"
```

> **As built (`94a198f`):** diverged — cleans up on any interruption, not only OSError; reason: deep review Important 1, spec 7.2 and 12.4 (fix `03e3aa5`). Later: a read-only target is refused up front (deep review Minor 2, `905a4a5`). Later: a change during the read itself (size or modified time differ when stat'ed again right after it) stops with nothing written and no backup made, and the changed-during-the-wait message now says a copy of the file as it was read is in `_backups` (commit `3113580`). Later: stops and writes nothing when the target changed or vanished while it was being replaced, keeping the backup (`_unchanged_check`, passed to `_rename_patiently` as `before_try`), and copies the old file's Hidden and System attributes onto the new one, best effort with a logged warning (`_keep_attributes`); reason: deep review Important 2 and Minor 2, the user's decisions of 2026-12-09 (fixes `5a0c0bb`, `67b4f5f`). The code block above shows the current code.

---

### Task 6: `--as` names and the proposed `(new)` name

Spec section 4.3: when the usual name is taken, `build` proposes the usual name with a space
and `(new)` before the file type, `<Song> - G (new).docx`. `--as` takes a bare file name
ending in `.docx` (for `build`) or `.cho` (for `import`), written in the folder the file
would go in. It refuses a name with a path in it, a name that already exists (even with
`--overwrite`), and a name with another ending; each refusal names the option.

Choices beyond the spec:

- If `(new)` is taken too (a second rebuild beside the old chart), `proposed_name` gives
  `(new 2)`, then `(new 3)`, the first that is free, so the name it proposes is always one
  `--as` accepts. The user confirmed this on 2026-12-08 (open question 2) and added a
  warning: whenever the proposed name is `(new 2)` or higher, `proposed_name` also returns a
  warning that names how many `(new)` copies of the file are already in the folder and the
  file's name, and asks the user to tidy up those file names. It never mentions any file's
  contents. So `proposed_name` returns a small `ProposedName(name, warning)` record, and
  the command prints the warning (when it is not None) after the proposed name. The count
  is every file in the folder named `<stem> (new)<suffix>` or `<stem> (new <number>)<suffix>`,
  letter case ignored, so a gap such as a deleted `(new 2)` beside a kept `(new 3)` still
  counts right.
- `--as` also refuses names Windows cannot hold or would change: the characters
  `< > : " | ? *` and control characters, a leading or trailing space, a device name
  (`CON`, `NUL`, `COM1` and the like), and names that start like this module's lock or
  temporary files or Word's lock files (`~$`, which Task 2 would then take for the lock of
  another file). The ending is matched without regard to letter case.

Refusing `--as` on a build of more than one sheet, and `import --as` in a folder with no
source, are the commands' checks: this module cannot know either.

**Files:**

- Modify: `src/songsheets/files.py` (append)
- Modify: `tests/unit/test_files.py` (imports; append)

**Interfaces:**

- Consumes: `LOCK_PREFIX`, `TEMP_PREFIX`, `FileSafetyError` (Task 1); `WORD_LOCK_PREFIX`
  (Task 2); `MAX_NAME_TRIES` (Task 4).
- Produces:
  - `NEW_NOTE: str = "new"`
  - `class AsNameError(FileSafetyError)`
  - `@dataclass(frozen=True) class ProposedName: name: str; warning: str | None`
  - `def check_as_name(name: str, *, folder: Path, suffix: str) -> Path`
  - `def proposed_name(target: Path) -> ProposedName`

- [x] **Step 1: Write the failing tests**

Add to the imports at the top of `tests/unit/test_files.py`:

```python
from songsheets.files import AsNameError, ProposedName, check_as_name, proposed_name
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
            pytest.param("~$Lorem.docx", "lock", id="Word lock prefix"),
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
        """When the name is taken, proposed_name should add `` (new)``, with no warning.

        Function under test: :func:`songsheets.files.proposed_name`
        """
        # Arrange
        target = tmp_path / name
        target.write_bytes(b"lorem ipsum")

        # Act
        proposed = proposed_name(target)

        # Assert
        assert proposed == ProposedName(name=expected, warning=None)

    @pytest.mark.parametrize(
        ("existing", "expected_name", "expected_warning"),
        [
            pytest.param(
                ["Lorem Ipsum - G (new 2).docx"],
                "Lorem Ipsum - G (new).docx",
                None,
                id="(new) free",
            ),
            pytest.param(
                ["Lorem Ipsum - G (new).docx"],
                "Lorem Ipsum - G (new 2).docx",
                "1 (new) copy of Lorem Ipsum - G.docx already exists in this folder; "
                "consider tidying up the file names.",
                id="(new 2)",
            ),
            pytest.param(
                ["Lorem Ipsum - G (new).docx", "Lorem Ipsum - G (new 2).docx"],
                "Lorem Ipsum - G (new 3).docx",
                "2 (new) copies of Lorem Ipsum - G.docx already exist in this folder; "
                "consider tidying up the file names.",
                id="(new 3)",
            ),
            pytest.param(
                [
                    "Lorem Ipsum - G (new).docx",
                    "Lorem Ipsum - G (new 2).docx",
                    "Lorem Ipsum - G (new 4).docx",
                ],
                "Lorem Ipsum - G (new 3).docx",
                "3 (new) copies of Lorem Ipsum - G.docx already exist in this folder; "
                "consider tidying up the file names.",
                id="a gap",
            ),
            pytest.param(
                ["Lorem Ipsum - G (NEW).docx"],
                "Lorem Ipsum - G (new 2).docx",
                "1 (new) copy of Lorem Ipsum - G.docx already exists in this folder; "
                "consider tidying up the file names.",
                id="other letter case",
            ),
            pytest.param(
                [
                    "Lorem Ipsum - G (new).docx",
                    "Lorem Ipsum - # (new).docx",
                    "Lorem Ipsum - G (new) alt.docx",
                ],
                "Lorem Ipsum - G (new 2).docx",
                "1 (new) copy of Lorem Ipsum - G.docx already exists in this folder; "
                "consider tidying up the file names.",
                id="other files not counted",
            ),
        ],
    )
    def test_other_new_copies(
        self,
        tmp_path: Path,
        existing: list[str],
        expected_name: str,
        expected_warning: str | None,
    ) -> None:
        """When (new) copies exist, proposed_name should take the first free name and warn.

        The warning comes from ``(new 2)`` on and counts every ``(new)`` copy of the file.

        Function under test: :func:`songsheets.files.proposed_name`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        for name in [target.name, *existing]:
            (tmp_path / name).write_bytes(b"lorem ipsum")

        # Act
        proposed = proposed_name(target)

        # Assert
        assert proposed == ProposedName(name=expected_name, warning=expected_warning)

    def test_the_proposed_name_passes_as(self, tmp_path: Path) -> None:
        """When the proposed name is given to ``--as``, check_as_name should accept it.

        Function under test: :func:`songsheets.files.proposed_name`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        target.write_bytes(b"lorem ipsum")
        (tmp_path / "Lorem Ipsum - G (new).docx").write_bytes(b"lorem ipsum")

        # Act
        proposed = proposed_name(target).name

        # Assert
        assert check_as_name(proposed, folder=tmp_path, suffix=".docx") == tmp_path / proposed
```

- [x] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: collection error, `ImportError: cannot import name 'AsNameError'`.

- [x] **Step 3: Write the code**

In `src/songsheets/files.py`, make the import block below `from __future__ import annotations`:

```python
import contextlib
import itertools
import os
import re
import tempfile
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime
from io import BufferedWriter
from pathlib import Path, PurePath
```

Below `RENAME_WAIT` and its docstring, add:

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


@dataclass(frozen=True)
class ProposedName:
    """The name ``build`` proposes when the usual name is taken, and what to warn with it.

    ``warning`` is None for the plain ``(new)`` name. From ``(new 2)`` on it is a sentence,
    ready to print after the name, that says how many ``(new)`` copies of the file the
    folder already holds and asks the user to tidy up their names. It names only files.
    """

    name: str
    warning: str | None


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
    if name.startswith(WORD_LOCK_PREFIX):
        return f"names starting {WORD_LOCK_PREFIX} are Word's lock files"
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


def _count_new_copies(target: Path) -> int:
    """Count the files beside ``target`` named ``<stem> (new)`` or ``<stem> (new <number>)``.

    The ending must be ``target``'s; letter case is ignored, as Windows ignores it. A folder
    with such a name is not counted.

    Raises:
        OSError: the folder cannot be listed.

    """
    pattern = re.compile(
        rf"{re.escape(target.stem)} \({re.escape(NEW_NOTE)}(?: [0-9]+)?\)"
        rf"{re.escape(target.suffix)}",
        re.IGNORECASE,
    )
    return sum(
        1 for entry in target.parent.iterdir() if pattern.fullmatch(entry.name) and entry.is_file()
    )


def _new_copies_warning(target: Path, copies: int) -> str:
    """Return the warning printed with a proposed ``(new 2)`` or higher name."""
    if copies == 1:
        counted = f"1 ({NEW_NOTE}) copy of {target.name} already exists"
    else:
        counted = f"{copies} ({NEW_NOTE}) copies of {target.name} already exist"
    return f"{counted} in this folder; consider tidying up the file names."


def proposed_name(target: Path) -> ProposedName:
    """Return the name ``build`` proposes when ``target`` is taken, with any warning.

    The usual name with a space and ``(new)`` before the file type,
    ``<Song> - G (new).docx``. If that is taken too, ``(new 2)``, ``(new 3)`` and on: the
    first name not in the folder, so ``--as`` accepts it. From ``(new 2)`` on, the result
    also carries a warning naming how many ``(new)`` copies of ``target`` the folder holds
    (:class:`ProposedName`).

    Raises:
        FileSafetyError: :data:`MAX_NAME_TRIES` names are all taken.
        OSError: the folder cannot be listed.

    """
    for count in range(1, MAX_NAME_TRIES + 1):
        note = NEW_NOTE if count == 1 else f"{NEW_NOTE} {count}"
        name = f"{target.stem} ({note}){target.suffix}"
        if not (target.parent / name).exists():
            warning = None if count == 1 else _new_copies_warning(target, _count_new_copies(target))
            return ProposedName(name=name, warning=warning)
    raise FileSafetyError(
        f"no free name for a new copy of {target.name}: {MAX_NAME_TRIES} names are taken"
    )
```

- [x] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files.py -q --no-testmon`
Expected: all passed (59 earlier and 32 new).

Run: `uv run ruff format src/songsheets/files.py tests/unit/test_files.py; uv run ruff check --fix src tests; uv run mypy; uv run lint-imports`
Expected: clean.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/files.py tests/unit/test_files.py
```

```bash
git commit -m "feat(files): check --as names and propose a (new) name"
```

> **As built (`420af84`):** diverged — `_count_new_copies` counts only files, not a folder with such a name (`entry.is_file()`); reason: found while covering the untested cases (fix `71a770f`); that fix left it out of the code block above, now added.

---

## After the last task

- [x] Run the whole gate once, by its parts (each line of `.claude/gate.json`):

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

- [x] Check the module against spec section 7.2 once more: no function in `files.py` deletes
  a file it did not make in the same call, and nothing in it opens a lock file.

## Notes for the plans that use this module

- **`sheets build`**: when the usual name is free, `write_new`. When it is taken and there is
  no `--overwrite`: compare by rendering (`check --against`), print the difference, print
  `proposed_name(target).name` and then its `.warning` when that is not None (from
  `(new 2)` on), write nothing. With `--as`: `check_as_name(name, folder=...,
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
  message is ready to print. Lock messages (LibreOffice's or Word's lock) name only file
  names and a date, never the lock file's contents (a Word lock's message adds that the
  `~$` file is hidden). `write_new`, `make_backup` and `replace_with_backup` may each take
  up to about 2 seconds more on a file another program briefly holds, as they try the
  rename into place again. Looking for a lock or an existing name (`find_lock`, `Path.exists`) is
  not wrapped: a folder that cannot be read at all (no permission to list it) raises a
  plain `OSError`, which the command reports like any other read error.

## Open questions for the user

1. **Third backup in one minute.** The spec says it "adds a count" without the form. This
   plan uses `<name> 2026-12-05 1432 (2).docx`. Another form is a one-line change in
   `backup_names`.
   *Answered 2026-12-08: keep `<name> 2026-12-05 1432 (2).docx` as planned; no change
   (Task 4).*
2. **`(new)` already taken.** The spec proposes `<Song> - G (new).docx`. When that exists
   (a second rebuild), this plan proposes `(new 2)`, `(new 3)`, so the suggestion always
   works with `--as`. The alternative is to always propose `(new)` and let `--as` refuse it.
   *Answered 2026-12-08: keep proposing `(new 2)`, `(new 3)`, and warn from `(new 2)` on
   that the folder already holds that many `(new)` copies of the file and its names should
   be tidied up. Folded into Task 6: `proposed_name` returns `ProposedName(name, warning)`,
   with tests; the `sheets build` note above prints the warning.*
3. **Removing the backup after a failed final rename, for `build` and `service` too.** The
   spec states it for `meta` only. This plan does it for every caller, so a failed run never
   leaves a backup of a file that was not changed.
   *Answered 2026-12-08: keep removing the backup for every command, and make the
   replacement more error-tolerant: the final rename is tried up to 5 times over about 2
   seconds while Windows reports the file in use (`PermissionError`); later the same day
   widened to every rename into place. Folded into Task 3 (`RENAME_TRIES`, `RENAME_WAIT`,
   `_pause`, `_rename_patiently`, the tests' `pauses` fixture, one `write_new` test), Task 4
   (the backup's rename, one test) and Task 5 (the final replace, three tests).*
4. **Word's own lock files.** Word marks an open document with a `~$` file, not a
   `.~lock.` file. The spec names only LibreOffice's lock, so Word's is not checked; Word
   holds the file open, so the final rename then fails with "may be open in an editor"
   instead of the lock message. Checking `~$` files too would be a small addition to Task 2.
   *Answered 2026-12-08: check Word's owner file too, without reading it. Folded into Task
   2: `WORD_LOCK_PREFIX`, `find_lock` also matches a `~$` file whose rest is the end of the
   target's name and at most two characters shorter (letter case ignored), the lock message
   says a Word lock is a hidden file and how to see it, and seven tests; Task 6's `--as`
   check also refuses `~$` names.*

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 3 | `0e2967d` | cleans up on any interruption, not only OSError; reason: deep review Important 1, spec 7.2 and 12.4 (fix `03e3aa5`). Later: `_rename_patiently` takes an optional `before_try` check, called before every try (commit `5a0c0bb`). |
| 4 | `32f021f` | cleans up on any interruption, not only OSError; reason: deep review Important 1, spec 7.2 and 12.4 (fix `03e3aa5`). Later: `_store_backup` decides `made_folder` from `mkdir` itself (deep review Minor 3, `7fd4cc0`). |
| 5 | `94a198f` | cleans up on any interruption, not only OSError; reason: deep review Important 1, spec 7.2 and 12.4 (fix `03e3aa5`). Later: a read-only target is refused up front (deep review Minor 2, `905a4a5`). Later: a change during the read itself (size or modified time differ when stat'ed again right after it) stops with nothing written and no backup made, and the changed-during-the-wait message now says a copy of the file as it was read is in `_backups` (commit `3113580`). Later: stops and writes nothing when the target changed or vanished while it was being replaced, keeping the backup (`_unchanged_check`, passed to `_rename_patiently` as `before_try`), and copies the old file's Hidden and System attributes onto the new one, best effort with a logged warning (`_keep_attributes`); reason: deep review Important 2 and Minor 2, the user's decisions of 2026-12-09 (fixes `5a0c0bb`, `67b4f5f`). The code block above shows the current code. |
| 6 | `420af84` | `_count_new_copies` counts only files, not a folder with such a name (`entry.is_file()`); reason: found while covering the untested cases (fix `71a770f`); that fix left it out of the code block above, now added. |

## Resume State

- Last completed task: Task 6: `--as` names and the proposed `(new)` name
- Commit SHA: 4df91a1
- Checkboxes: 34/34 ticked
- Next task: none (plan complete)
- Known-failing tests / caveats: full gate green at 0b77e31 (1967 passed / 51 deselected; fitness 154 passed; local 51 passed); this repo has no scripts/plan_end_gate.py, so the plan's After-the-last-task gate served as the plan-boundary backstop. Shared files pyproject.toml and tests/fitness/test_pure_imports.py list only files plus the six core modules; merge per The wave-1 import layers.
