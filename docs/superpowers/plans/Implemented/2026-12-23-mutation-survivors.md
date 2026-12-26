# Closing the Old Mutation Survivors Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every one of the 105 known mutation survivors of the pure core is killed by a new
test or pardoned with a true reason, and all 17 pure-core modules have a committed record
with no survivors.

**Architecture:** One new test file checks every frozen dataclass of the pure core. Each
other survivor gets a behavior test in its module's own test file, a pardon comment in the
source, or a small code fix. Each module then gets one whole-module mutation run, which
writes its record.

**Tech Stack:** Python 3.12, uv, pytest, pytest-gremlins through `scripts/mutation_run.py`.

**Spec:** `docs/superpowers/specs/Done/2026-12-23-mutation-survivors-design.md`

> **This plan may be stale.** It was written against `main` at `26d6776`. Before executing,
> run `/review-plan` on it if `src/songsheets/` has changed since.

## Global Constraints

- Work only in the worktree `C:\dev\song-sheets\.claude\worktrees\mutation-survivors`, on
  the branch `worktree-mutation-survivors`. Never `cd` to another checkout, never switch
  branches, never touch `C:\dev\song-sheets\.claude\worktrees\mutation-pr-check`.
- Do not touch `.github/workflows/`. In `scripts/mutation_run.py` change only the `PURE_CORE`
  test lists, and only in Task 1.
- The repository is public. Tests use Lorem Ipsum and invented names only: no song words, no
  Scripture, no personal details. The commit hooks check this.
- Do not change source code only to please the tool. Allowed source changes: a pardon
  comment; an expression moved to its own line (or its own variable) for a pardon; the changes
  this plan names; a fix for a real bug or unused code, test first, named in the commit
  message.
- Test style (see `tests/unit/test_compose_text.py`): one `class Test<Function>` per function,
  a docstring that starts "When ..., <function> should ...", then a line
  `Function under test: :func:...`, and `# Arrange`, `# Act`, `# Assert` comments. American
  spelling.
- Every pytest run goes through the test lock:
  `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest --no-testmon -n auto <files>`.
- Line numbers in this plan are at `26d6776`. Earlier edits in the same file move them: find
  each survivor by the code quoted beside it.
- Commit messages follow Conventional Commits (gitlint checks them). Stage with `git add` in
  one command and commit in a separate command. After each commit run `git log --oneline -1`
  to see that it landed. Add no attribution lines. If the commit hook reports that another
  test run holds the lock, wait and retry the same commit; that is not a failure.
- Never add `reviews/` to git.

## Shared procedures

### The hand check

A new test is proved by hand before it is trusted:

1. Run the new test on the real code. It must pass.
2. Edit the source to make the mutant's change (for example `>` to `>=`).
3. Run the new test again. It must fail. If it passes, the test does not kill the mutant:
   improve the test.
4. Undo the edit. Run `git diff --stat -- src/` and check that it shows only changes you mean
   to keep.

### The pardon format

```python
# gremlin: pardon[equivalent] <why no test can tell the difference>
the_line_with_the_mutant
```

The comment goes on the mutant's line or on the line above. The code is `equivalent` (same
behavior for every input) or `untestable` (the line guards against a fault in this code, and
no input reaches it). Both the code and the explanation are required; a pardon without them is
ignored. A pardon covers every mutant on its line and a pardoned mutant is never run, so:

- Before pardoning, list the line's mutants:

  ```bash
  uv run python - <<'EOF'
  from pathlib import Path
  from pytest_gremlins.instrumentation.transformer import transform_source
  import inspect
  print(inspect.signature(transform_source))
  EOF
  ```

  Read that signature, then call `transform_source` on the module's source and print the
  line number, operator and description of each gremlin on the line in question. (The plugin
  is in `.venv/Lib/site-packages/pytest_gremlins/`.)
- If another mutant on the line is killed today or can be killed, move the pardoned
  expression to a line of its own, or to a variable of its own.
- If the mutants cannot be separated (they belong to one comparison or one `return`), pardon
  the line, keep the test that kills the other mutant, and add a row to
  `docs/mutation/hidden-by-pardons.md` (created in Task 1): module, source text, the hidden
  mutant, the test that kills it.

### The whole-module run

Run it only when the task's tests and pardons are committed and the working tree is clean.

1. Check free memory. It prints gigabytes:

   ```bash
   powershell -NoProfile -Command "[math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB,1)"
   ```

   If it is under 3, wait five minutes and check again, up to six times. If it is still under
   3, stop and report BLOCKED with the number.
2. Start the run in the background (the Bash tool's `run_in_background`), with the time limit
   the task gives, and wait for it to finish. Do not edit any file in the worktree while it
   runs:

   ```bash
   timeout <seconds> python "$HOME/.claude/hooks/run_lock.py" -- uv run python scripts/mutation_run.py <module>
   ```

3. The last lines must read `PASS: <module>` and `PASSED - 1 module(s), every mutant zapped
   or pardoned`, and the `merged:` line must show `0 survived, 0 unscored, 0 error,
   0 timeout`. Exit code 124 means the time limit was reached: report BLOCKED with the module
   name; do not raise the limit yourself.
4. If a mutant survives, the output names it (`SURVIVED ... file:line operator: description`).
   A run that ends FAIL still writes `docs/mutation/<module>.json`, with the survivors in it.
   Before you edit anything, remove that record: `git checkout -- docs/mutation/<module>.json`
   if it is tracked, else `rm -f docs/mutation/<module>.json`. Then handle the survivor by the
   spec's section 1 (test, fix, or pardon), commit, and run again from a clean tree.
5. Commit the record `docs/mutation/<module>.json`.

---

### Task 1: The frozen-dataclass test

Closes group A: 25 `@dataclass(frozen=True)` mutants.

**Files:**

- Create: `tests/unit/test_frozen_dataclasses.py`
- Create: `docs/mutation/hidden-by-pardons.md`
- Modify: `scripts/mutation_run.py` (`PURE_CORE` only, lines 90-152)

**Interfaces:**

- Produces: `tests/unit/test_frozen_dataclasses.py`, on the test list of seven modules.
  `docs/mutation/hidden-by-pardons.md`, a table later tasks add rows to.

- [x] **Step 1: Write the test file**

```python
"""Every dataclass of the pure core is frozen, except the two named here.

One test covers them all: mutation testing turns each ``@dataclass(frozen=True)`` into
``frozen=False``, and nothing else notices that. The classes are found by looking, never by
their own ``frozen`` flag, which is the thing under test.
"""

from __future__ import annotations

import dataclasses
import importlib
import importlib.util
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DRIVER_PATH = REPO_ROOT / "scripts" / "mutation_run.py"

NOT_FROZEN = frozenset(
    {
        "songsheets.chordpro._Open",
        "songsheets.service.description._Reader",
    }
)
"""The dataclasses that are not frozen. Everything else in the pure core must be."""

MODULES_WITH_FROZEN_CLASSES = (
    "songsheets.chordpro",
    "songsheets.compose.arrange",
    "songsheets.compose.chordline",
    "songsheets.compose.combined",
    "songsheets.compose.model",
    "songsheets.compose.roadmap",
    "songsheets.service.model",
)
"""Modules known to hold a frozen dataclass: the search must find one in each."""


def _pure_core_modules() -> tuple[str, ...]:
    """Return the module names the mutation driver calls the pure core."""
    spec = importlib.util.spec_from_file_location("mutation_run_pure_core", DRIVER_PATH)
    assert spec is not None and spec.loader is not None
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    return tuple(driver.PURE_CORE)


def _full_name(cls: type) -> str:
    """Return a class's module and name, as ``NOT_FROZEN`` writes it."""
    return f"{cls.__module__}.{cls.__qualname__}"


def _dataclasses_of(module_name: str) -> list[type]:
    """Return every dataclass defined in a module, frozen or not."""
    module = importlib.import_module(module_name)
    return [
        value
        for value in vars(module).values()
        if isinstance(value, type)
        and dataclasses.is_dataclass(value)
        and value.__module__ == module_name
    ]


EVERY_DATACLASS = [cls for name in _pure_core_modules() for cls in _dataclasses_of(name)]
MEANT_FROZEN = [cls for cls in EVERY_DATACLASS if _full_name(cls) not in NOT_FROZEN]


def _assign_first_field(cls: type) -> None:
    """Assign to the first field of a bare instance of a dataclass."""
    instance: object = object.__new__(cls)  # no constructor arguments are needed this way
    setattr(instance, dataclasses.fields(cls)[0].name, None)


class TestFrozenDataclasses:
    """Tests that the pure core's dataclasses cannot be changed after they are made."""

    @pytest.mark.parametrize("cls", MEANT_FROZEN, ids=_full_name)
    def test_a_field_cannot_be_assigned(self, cls: type) -> None:
        """When a field of a pure-core dataclass is assigned, it should raise.

        Class under test: each dataclass of the pure core that ``NOT_FROZEN`` does not name
        """
        # Act / Assert
        with pytest.raises(dataclasses.FrozenInstanceError):
            _assign_first_field(cls)

    def test_the_search_finds_the_known_classes(self) -> None:
        """When the pure core is searched, it should find a class in each known module.

        An empty search would make the test above a skipped one, which nobody reads.
        """
        # Act
        found = {cls.__module__ for cls in MEANT_FROZEN}

        # Assert
        assert MEANT_FROZEN
        assert set(MODULES_WITH_FROZEN_CLASSES) <= found

    def test_every_exception_is_still_not_frozen(self) -> None:
        """When a class is listed as not frozen, it should exist and take an assignment.

        A listed class that was frozen or removed must leave the list.
        """
        # Arrange
        by_name = {_full_name(cls): cls for cls in EVERY_DATACLASS}

        # Act / Assert
        assert set(by_name) >= NOT_FROZEN
        for name in sorted(NOT_FROZEN):
            _assign_first_field(by_name[name])  # raises FrozenInstanceError if frozen
```

- [x] **Step 2: Run it**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest --no-testmon -n auto tests/unit/test_frozen_dataclasses.py -q`
Expected: 30 passed (28 parametrized cases and 2 others). If the count of parametrized cases
is not 28, stop and report it.

- [x] **Step 3: Hand check, four ways**

1. In `src/songsheets/compose/combined.py` change the first `@dataclass(frozen=True)` to
   `frozen=False`. Run the file: exactly one case fails. Undo.
2. In the test file change `NOT_FROZEN` to hold only `songsheets.chordpro._Open`. Run: the
   case for `_Reader` fails. Undo.
3. In the test file add `"songsheets.chords.Key"` to `NOT_FROZEN` (first check that class
   exists with `grep -n "^class " src/songsheets/chords.py`; use any frozen class there).
   Run: `test_every_exception_is_still_not_frozen` fails. Undo.
4. In the test file change `value.__module__ == module_name` to
   `value.__module__ != module_name` in `_dataclasses_of`, which empties the search. Run:
   `test_the_search_finds_the_known_classes` fails. Undo.

`git diff --stat` must then show nothing under `src/`.

- [x] **Step 4: Add the file to seven test lists**

In `scripts/mutation_run.py`, in `PURE_CORE`, add the line
`"tests/unit/test_frozen_dataclasses.py",` as the last entry of the tuple of each of:
`songsheets.chordpro`, `songsheets.compose.arrange`, `songsheets.compose.chordline`,
`songsheets.compose.combined`, `songsheets.compose.model`, `songsheets.compose.roadmap`,
`songsheets.service.model`. One-entry tuples written on one line become multi-line:

```python
    "songsheets.compose.arrange": (
        "tests/unit/test_compose_arrange.py",
        "tests/unit/test_frozen_dataclasses.py",
    ),
```

Change nothing else in the file. Check: `uv run python scripts/mutation_run.py --list` shows
the file on exactly those seven lines.

- [x] **Step 5: Create the table of hidden mutants**

Create `docs/mutation/hidden-by-pardons.md`:

```markdown
# Killed mutants hidden by a pardon

A pardon covers every mutant on its line, and a pardoned mutant is never run. Each row is a
mutant that a test kills, on a line pardoned for another mutant that could not be moved to a
line of its own. If the test named here is weakened, mutation testing will not notice.

| Module | Source line | Hidden mutant | Test that kills it |
|---|---|---|---|
```

`tests/unit/test_mutation_run.py` globs `*.json` only, so a `.md` file in `docs/mutation/`
breaks no test. A cell that holds a `|` must write it `\|`.

- [x] **Step 6: Run the gate's quick checks and commit**

```bash
uv run ruff format --check . && uv run ruff check . && uv run mypy
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest --no-testmon -n auto tests/unit/test_frozen_dataclasses.py tests/unit/test_mutation_run.py -q
git add tests/unit/test_frozen_dataclasses.py scripts/mutation_run.py docs/mutation/hidden-by-pardons.md
```

```bash
git commit -m "test: check that every pure-core dataclass is frozen"
```

- [x] **Step 7: Check that the driver reaches the test**

Do "The whole-module run" steps 1-2 for `songsheets.compose.combined`, time limit 1800
seconds. This run is expected to FAIL on combined's other survivors (lines 53, 122, 142,
146). Read only this: no `SURVIVED` line may name `combined.py:24` or `combined.py:32`.

- If neither appears: the driver reaches the test. Delete the record this run wrote, which
  holds survivors: `git status --short docs/mutation/` then
  `rm -f docs/mutation/songsheets.compose.combined.json`. Note the run's wall time in your
  report: later time limits are judged by it (35 mutants).
- If either appears: delete the record the same way, then stop. Report BLOCKED: "the frozen test does not kill the dataclass
  mutants under the driver". Do not add pardons.

> **As built (`8edb6df`):** diverged — step 7's probe of `songsheets.compose.combined` was not run, because free memory stayed under 3 GB; the whole-module run of `songsheets.service.model` (five frozen classes; 30 of 30 mutants zapped) showed instead that the driver reaches the test. Task 11's time limit is judged by the measured runs (about 7 to 16 seconds a mutant); reason: controller's ruling.

---

### Tasks 2 to 16: one module each

Every module task has the same shape. The steps are written out once here and each task
gives the values: **module**, **source file**, **test file**, **time limit**, and the table
of survivors with what to do for each.

The controller pastes Global Constraints, Shared procedures and these six steps into the
brief of every module task: an implementer sees only its own task. Task 1's report gives the
wall time of the combined run; the controller copies it into Task 11's brief.

- [x] **Step 1: Read.** Read the source functions named in the table, and the test file's
  helpers and nearest existing tests, so new tests reuse the helpers.
- [x] **Step 2: For each "test" row,** write the test in the test file (in the class of the
  function under test; add the class if there is none), run it, and do the hand check with
  the mutation in the row. If the behavior the row expects is not what the code does, the row
  is wrong, not the code: write the test for what the code does and say so in your report,
  unless the code's behavior is a bug (then fix it test-first and name it in the commit).
- [x] **Step 3: For each "pardon" row,** first try to find input that tells the mutant apart.
  Only if there is none, add the pardon by "The pardon format", with the row's reason
  corrected to what you found. If you find such input, write a test instead.
- [x] **Step 4: Check.** `uv run ruff format . && uv run ruff check . && uv run mypy`, then
  `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest --no-testmon -n auto <files> -q`,
  where the files are the module's test list, as `uv run python scripts/mutation_run.py --list`
  shows it. All pass.
- [x] **Step 5: Commit** the source, tests and any new rows of
  `docs/mutation/hidden-by-pardons.md`:
  `git commit -m "test(<short module name>): close the mutation survivors"` (use `fix(...)`
  with a body when the task fixed a bug or removed unused code).
- [x] **Step 6: Whole-module run** by "The whole-module run", then commit the record:
  `git commit -m "docs(mutation): record <module> with no survivors"`.

Report at the end of each task: each survivor and how it was closed (test name, pardon and
reason, or fix), any row of the table that turned out wrong, and the run's `merged:` line.

---

### Task 2: `songsheets.service.model`

**Files:** Modify `tests/unit/test_service_model.py`; record
`docs/mutation/songsheets.service.model.json`. Time limit: 1800 s.

| Line: code | Mutation | Do |
|---|---|---|
| 24, 41, 59, 76, 148: `@dataclass(frozen=True)` | T→F | Closed by Task 1. Nothing to do. |
| 163: `lyrics_file: bool = True` | T→F | Test, in `TestOptionDefaults` (the class for defaults): a `Service` built with only `date` and `items` (two `SongEntry` items) has `lyrics_file is True` and `lyrics_songs` equal to both songs. Build the entries as the class's other tests do. Hand check: change the default to `False`. |

> **As built (`e3625ef`):** diverged — the whole-module run was made by the controller's queue (30 zapped, 0 survived) and the record is committed together with those of Tasks 3 to 8; the test's docstring was reworded in `0963a52` after review; reason: memory was short, so runs were queued apart from the test writing.

---

### Task 3: `songsheets.compose.model`

**Files:** Modify `tests/unit/test_compose_model.py`; record
`docs/mutation/songsheets.compose.model.json`. Time limit: 1800 s.

| Line: code | Mutation | Do |
|---|---|---|
| 45, 58, 71: `@dataclass(frozen=True)` | T→F | Closed by Task 1. |
| 40: `not 1 <= int(found[1]) <= len(numbers)` | a boundary moved by one (four ways: `0 <=`, `2 <=`, `<= len-1`, `<= len+1`; also `<=`→`<`) | Test `renumbered` in `TestRenumbered`, parametrized, with `numbers=(7, 8, 9)`: `"item 1 outside the sections: lorem"` gives `"item 7 outside the sections: lorem"`; `item 3` gives `item 9`; `item 0` and `item 4` come back unchanged. Hand check each boundary change one at a time. |

> **As built (`0df3ee8`):** diverged — run by the controller's queue (17 zapped, 0 survived), record committed together with those of Tasks 2 to 8; reason: as Task 2.

---

### Task 4: `songsheets.compose.packet`

**Files:** Modify `tests/unit/test_compose_packet.py`; record
`docs/mutation/songsheets.compose.packet.json`. Time limit: 1800 s.

| Line: code | Mutation | Do |
|---|---|---|
| 68: `if keep <= 0:` in `_without_license` | boundary moved by one (`<= -1`, `<= 1`; `<=`→`<`) | Test through the public function that calls `_without_license` (find it with `grep -n "_without_license" src/songsheets/compose/packet.py`); if no public path lets a test choose the runs, test `_without_license` directly: it has real behavior. Two cases, each asserting the exact runs: (a) a line of two runs where the license text (`CCLI License # 123`, an invented number) starts exactly where the first run ends: the result holds the first run only, with no empty run after it; (b) a line of two runs where the text kept ends one character into the second run: that one character is kept. Hand check `<` and `<= 1`. |

> **As built (`082208f`):** diverged — one new test, not two: case (a) was already covered by `test_a_cut_on_a_run_boundary_drops_the_empty_run`. Run by the controller's queue (13 zapped, 0 survived), record committed together with those of Tasks 2 to 8; reason: the row was partly wrong; runs as Task 2.

---

### Task 5: `songsheets.compose.lyrics`

**Files:** Modify `src/songsheets/compose/lyrics.py`, `tests/unit/test_compose_lyrics.py`;
record `docs/mutation/songsheets.compose.lyrics.json`. Time limit: 2400 s.

| Line: code | Mutation | Do |
|---|---|---|
| 145: `if lines and is_blank(lines[-1]):` in `_add_marker` | `and`→`or` | Find every caller of `_add_marker` and decide whether a marker can be added (a) when `lines` is empty, or (b) when the last line is not blank. A road map that starts with a repeated section, or a marker straight after a line of words, would be such input: try both through the public builder the other tests of this file use. If either is reachable, test it (under the mutant (a) raises `IndexError` and (b) drops a line of words). If neither is reachable, pardon as `equivalent`: "lines always ends with a spacer: the title lines, each block and each marker end with one" (confirm each part in the code first). |

> **As built (`d091114`):** diverged — (later commits: `0963a52`) pardoned as `equivalent`; the first pardon comment spanned two lines and did not cover the mutant's line, which review caught and `0963a52` fixed. Run by the controller's queue (9 zapped, 1 pardoned, 0 survived), record committed together with those of Tasks 2 to 8; reason: review finding; runs as Task 2.

---

### Task 6: `songsheets.compose.text`

**Files:** Modify `tests/unit/test_compose_text.py`; record
`docs/mutation/songsheets.compose.text.json`. Time limit: 2400 s.

| Line: code | Mutation | Do |
|---|---|---|
| 46: `if code < 0x20 or 0xD800 <= code <= 0xDFFF or code in (0xFFFE, 0xFFFF):` in `check_text` | five boundary changes | Test `check_text`, parametrized, building each character with `chr(...)` (never paste the character): refused with `ComposeError`: `0x1F`, `0xD800`, `0xDFFF`; accepted: `0x20`, `0xD7FF`, `0xE000`. Before writing, check what the existing tests say about tab and line break (`0x09`, `0x0A`), which are below `0x20`, and do not contradict them. Hand check each of: `< 0x20`→`<= 0x20`, `< 0x1F`, `0xD800 <=`→`<`, `<= 0xDFFF`→`<`, and the two shifted bounds. |

> **As built (`09ef74c`):** diverged — run by the controller's queue (54 zapped, 0 survived), record committed together with those of Tasks 2 to 8; reason: as Task 2.

---

### Task 7: `songsheets.compose.join`

**Files:** Modify `tests/unit/test_compose_join.py`; record
`docs/mutation/songsheets.compose.join.json`. Time limit: 1800 s.

| Line: code | Mutation | Do |
|---|---|---|
| 59: `return _join(song, parents)[0]` in `joined_by` | return→`None` (survives only under this module's own test list) | Test `joined_by` directly: read a Lorem song of two `{start_of_verse: Verse 1}` sections with a `{key}` between them (as the file's tests of `joined_sections` do), call `joined_by(song, rest_of(song))`, and assert the result equals `joined_sections(song)` and holds one section. Hand check: `return None`. |

> **As built (`c7feba6`):** diverged — run by the controller's queue (9 zapped, 0 survived), record committed together with those of Tasks 2 to 8; reason: as Task 2.

---

### Task 8: `songsheets.compose.header`

**Files:** Modify `tests/unit/test_compose_header.py`, perhaps `src/songsheets/compose/header.py`;
record `docs/mutation/songsheets.compose.header.json`. Time limit: 2400 s.

| Line: code | Mutation | Do |
|---|---|---|
| 68: `return ccli, None` after `if not text:` in `_ccli_parts` | return→`None` | Test through the public function that prints the CCLI line: a song whose `{copyright}` is only a copyright sign (write it `chr(0xA9)`) prints the line as a song with no copyright does. Under the mutant the caller's unpacking raises. |
| 231: `if title_width + number_width <= room:` | `<=`→`<` | Exact fit. In the test, measure the title and the number with `text_width` exactly as lines 227-228 do, then make a sheet whose `column_width` equals their sum. `column_width` is a property: read `src/songsheets/profile.py` to see which fields it is computed from, and use `dataclasses.replace` on one of them. Assert the number stays on the title line. If no field value gives the exact sum (the property rounds), pardon as `untestable`: "the column width cannot be set to the exact sum from a sheet's fields". |
| 234: `if title_width > room:` | `>`→`>=` | Same method: a title exactly as wide as the column, with a number that therefore does not fit, keeps the title at its normal size (it is not set at 14 pt). Same fallback. |

> **As built (`c79790a`):** diverged — no pardon was needed: a column of the exact width can be built. Run by the controller's queue (51 zapped, 0 survived), record committed together with those of Tasks 2 to 8; reason: as Task 2.

---

### Task 9: `songsheets.compose.arrange`

**Files:** Modify `src/songsheets/compose/arrange.py`, `tests/unit/test_compose_arrange.py`;
record `docs/mutation/songsheets.compose.arrange.json`. Time limit: 3600 s.

| Line: code | Mutation | Do |
|---|---|---|
| 47, 134: `@dataclass(frozen=True)` | T→F | Closed by Task 1. |
| 90: `return line` after `if line.kind is not LineKind.LYRIC:` in `_move_line` | return→`None` | Test through the public function that moves a song's chords: a section that holds a line that is not a lyric, a comment or a chords-only line (an unknown directive inside a section, such as `{x_lorem: ipsum}`, is kept as a `DIRECTIVE` line) keeps that line unchanged after the move. |
| 375: `return notes` after `except ComposeError:` in `_in_source_names` | return→`None` | Find input for which `section_names(arranged.song)` raises `ComposeError` (read `section_names` in `compose/sections.py`), reach it through `chart_notes`, and assert the notes come back as given. If `section_names` cannot raise for a song that `arrange` produced, pardon as `untestable` with that reason. |
| 376: `zip(built, arranged.printed_names, strict=False)` | F→T | The lengths are equal for every `Arranged` that `_with_repeated_chorus` builds (lines 297-310). They differ only for an `Arranged` built without `printed_names` (the default `()`, line 53). Check whether any code in `src/` builds an `Arranged` without `printed_names` (`grep -rn "Arranged(" src/`). If one does, write a test of that path with unequal lengths. If none does (a search at plan time found only `arrange.py:309`), change `strict=False` to `strict=True` on line 376 (spec decision 7) and pardon the line: `# gremlin: pardon[equivalent] every Arranged src builds has one printed name per section (arrange.py 297-310)`. Run the module's tests: all pass. Say so in the commit body. |

> **As built (`0583979`):** diverged — (later commits: `17c5ebe`) line 375 got a test, not a pardon: a source with `Chorus` and a section labeled `Chorus#2` under the road map `V1-C-V2-C` makes `section_names(arranged.song)` raise (review moved the test from a hand-built `Arranged` to `repeated_for_chart`). Run by the controller's queue (52 zapped, 1 pardoned, 0 survived), record committed together with those of Tasks 10 to 13; reason: review finding; memory was short, so runs were queued apart from the test writing.

---

### Task 10: `songsheets.compose.chart`

**Files:** Modify `src/songsheets/compose/chart.py`, `tests/unit/test_compose_chart.py`;
record `docs/mutation/songsheets.compose.chart.json`. Time limit: 5400 s.

| Line: code | Mutation | Do |
|---|---|---|
| 187: `for target, flag in zip(targets, flags, strict=True)` | T→F | Line 183 asserts `len(minor) in (1, len(targets))` and line 184 builds `flags` with `len(targets)` entries. Pardon as `equivalent`: "flags is built with one entry per target two lines above". Give the `zip(...)` clause a line of its own only if the line holds another mutant. |
| 351: `elif item.kind is LineKind.LYRIC and item.lyric.strip(" \|"):` | `and`→`or` | Equivalent. A lyric line always holds a word: a line of only chords, bars or spaces is read as a chords-only line (`chordpro.py` 230-234), and every other kind has an empty `lyric`. Try for a test first (step 3); if none, pardon: `# gremlin: pardon[equivalent] a lyric line always holds a word: a line of only chords, bars or spaces is read as chords-only, and other kinds have no lyric`. The line holds no other mutant. |
| 428: `return [cue_line(line.text, sheet)]` | return→`None` | Test: a section whose first line is a lyric line and whose second line is `{comment: Lorem}` (no brackets) prints that cue line. (A bracketless comment that is the first line of a section becomes the label cue, lines 374-376, and never reaches line 428.) Assert the printed text is in the chart. Under the mutant the caller fails. |

> **As built (`977b480`):** diverged — (later commits: `e1b2b23`) the first whole-module run found four more survivors, in `_cue_keys` (lines 184 to 186), which only `test_compose_packet.py` exercised; `TestCueKeys` in `e1b2b23` tests the function directly. Second run by the controller's queue: 83 zapped, 2 pardoned, 0 survived; record committed together with those of Tasks 9 to 13; reason: survivors that show only under the module's own test list.

---

### Task 11: `songsheets.compose.combined`

**Files:** Modify `tests/unit/test_compose_combined_chords.py` and
`tests/unit/test_compose_combined_lyrics.py` (put each test with the function it tests);
record `docs/mutation/songsheets.compose.combined.json`. Time limit: 3 times the wall time
Task 1 measured, at least 1800 s.

| Line: code | Mutation | Do |
|---|---|---|
| 24, 32: `@dataclass(frozen=True)` | T→F | Closed by Task 1. |
| 53: `if sheet.footer_license_pt is None or sheet.footer_page_number_pt is None:` in `license_footer` | `or`→`and` | Test, parametrized over the two fields: a sheet with only one of the two sizes set to `None` (`dataclasses.replace`) raises `ComposeError` whose message is `the <sheet name> sheet has no footer sizes` (assert the whole message: under the mutant another `ComposeError` can be raised). |
| 122: `default_size=sheet.cue_pt or sheet.body_pt` | `or`→`and` | Test: the combined chords document's `default_size` equals the sheet's `cue_pt` for a sheet that has one. If a sheet profile has no `cue_pt`, also assert `body_pt` for it. |
| 142: `skip_blank = False` before the loop in `lyrics_block` | F→T | Test `lyrics_block`: a document whose first line is blank keeps that line. |
| 146: `skip_blank = False` inside `if skip_blank and not text:` | F→T | Test `lyrics_block`: a slide note (`[lorem: ipsum]`) followed by two blank lines loses the note and one blank line, and keeps the second. |

> **As built (`6ab4af6`):** diverged — no `body_pt` assertion for line 122: every sheet `combined_chords` can use has a `cue_pt`. Run by the controller's queue (35 zapped, 0 survived), record committed together with those of Tasks 9 to 13; reason: as Task 9.

---

### Task 12: `songsheets.compose.sections`

**Files:** Modify `src/songsheets/compose/sections.py`, `tests/unit/test_compose_sections.py`,
`docs/mutation/hidden-by-pardons.md`; record `docs/mutation/songsheets.compose.sections.json`.
Time limit: 5400 s.

- [x] **Extra step A (before the table's rows): the test for an unreadable key.** In
  `TestRestOf`, add a test: a Lorem song of two `{start_of_verse: Verse 1}` sections with
  different words and `{key: Bm}` between them gives `rest_of(song) == (None, None)`, and the
  same song with `{key: D}` between them gives `(None, 0)` (the song's own key must differ
  from D, for example `{key: C}`). Hand check: change line 128's `return False` to
  `return True`; the test fails. Undo.

- [x] **Extra step B: merge the two returns of the `try` block** in `_rest_of_before`. Replace

```python
    try:
        if key_pitch(found.key) == key_pitch(key):
            return False
    except ChordError:
        return False
```

with

```python
    try:
        same_key = key_pitch(found.key) == key_pitch(key)
    except ChordError:
        same_key = True  # a key that cannot be read changes no key
    if same_key:
        return False
```

  Run the module's tests: all pass. Hand check: `same_key = True` to `False` makes the test of
  step A fail. Undo.

- [x] **Extra step C: pardon the four `return False` lines** of `_rest_of_before` (after the
  first `if`, after the second, after `if not all(...)`, after `if same_key:`), each with:

```python
        # gremlin: pardon[equivalent] the one caller only asks yes or no, so None is False
        return False
```

  Each of these lines also has a `False`→`True` mutant that tests kill. Add four rows to
  `docs/mutation/hidden-by-pardons.md`, naming for each the test in `TestRestOf` that fails
  when that `return False` becomes `return True` (find each by hand check).

| Line: code | Mutation | Do |
|---|---|---|
| 119, 121, 123, 126, 128: `return False` | return→`None`; 128 also F→T | Extra steps A to C. |
| 94: `has_chords = line.lead_in is not None or any(not mark.annotation for mark in line.chords)` in `lyric_words` | `not x`→`x`; `or`→`and` | Tests in `TestLyricWords`: (a) a line whose only marks are annotations (`[*cresc.]`) and whose only word is a repeat count (`(x2)`) keeps its word: it has no chords; (b) a line with a lead-in chord and no other chord, whose only word is a repeat count, has no words; (c) a line with chords but no lead-in, whose only word is a repeat count, has no words. Build the lines as the class's other tests do. Hand check both mutations. |
| 152: `follows = False` before the loop in `rest_of` | F→T | Under the mutant the first section is compared with the last. Test: a song whose first section has its own `{key: D}` (after the song's `{key: C}`), and whose last section is another `Verse 1` with different words and its own `{key: E}` before it. Assert `rest_of(song)[0] is None` (under the mutant it is `-1`). If the mutant gives the same result for every song you can build, pardon as `equivalent` with the reason you found. |

> **As built (`8fd672a`):** diverged — only in how it was run: by the controller's queue (66 zapped, 8 pardoned, 0 survived), record committed together with those of Tasks 9 to 13; reason: as Task 9.

---

### Task 13: `songsheets.compose.roadmap`

**Files:** Modify `src/songsheets/compose/roadmap.py`, `tests/unit/test_compose_roadmap.py`,
`docs/mutation/hidden-by-pardons.md`; record `docs/mutation/songsheets.compose.roadmap.json`.
Time limit: 5400 s.

| Line: code | Mutation | Do |
|---|---|---|
| 36, 50, 58, 66, 359: `@dataclass(frozen=True)` | T→F | Closed by Task 1. |
| 79: `if "*" not in part or not re.fullmatch(r"(?:[A-Z]\*?){2,}", part):` in `_mixed` | `or`→`and` | Under the mutant a part with a star that does not match the pattern goes on to be split. Test `parse_roadmap` with a token such as `C2C*` (a star, one letter, but a digit so no full match): assert the exact tokens the real code gives. If no part gives a different result, pardon as `equivalent` with the reason. |
| 114: `return label.endswith("*") and _abbreviates(token[:-1], label[:-1])` | `and`→`or`; return→`None` | `and`→`or`: test through the resolver that a starred token (`PC*`) does not name an unstarred label (`Pre-Chorus`) as an abbreviation; assert what the real code does with it. return→`None`: the callers only ask yes or no. Put the expression on its own line so the pardon covers only the `return`: `return (  # gremlin: pardon[equivalent] the callers only ask yes or no` / the expression / `)`. Check with the mutant list that the `and` mutant is now on the inner line. |
| 178: `if letter == "R" and index in self._readings:` | `and`→`or` | Under the mutant a reading already taken (by a plain `R`, or by an earlier `R2`) is removed a second time (`ValueError`). Test: a road map that names a numbered reading (`R2`) after a plain `R` has taken it, or names it twice; assert the real result (an error or the sections found). |
| 345: `first[0][1] < where < first[-1][1]` | each `<`→`<=` | `where` is the place of a dropped token and the other two are places of kept tokens; one place holds one token. Pardon as `equivalent`: "a dropped token and a kept one never share a place". The line's other mutants (`<`→`>`) are killed: add them to `docs/mutation/hidden-by-pardons.md` with the test that kills them, or first move the comparison to a line of its own if the line holds unrelated mutants. |

> **As built (`275bd0a`):** diverged — only in how it was run: by the controller's queue (135 zapped, 5 pardoned, 0 survived), record committed together with those of Tasks 9 to 13; reason: as Task 9.

---

### Task 14: `songsheets.compose.chordline`

**Files:** Modify `src/songsheets/compose/chordline.py`,
`tests/unit/test_compose_chordline.py`; record
`docs/mutation/songsheets.compose.chordline.json`. Time limit: 7200 s.

| Line: code | Mutation | Do |
|---|---|---|
| 28, 89: `@dataclass(frozen=True)` | T→F | Closed by Task 1. |
| 134: `return BRACKET.search(text) is not None` in `holds_brackets` | survives only under this module's own test list | Test `holds_brackets` directly: `"Lorem [C] ipsum"` gives `True` and `"Lorem ipsum"` gives `False` (assert with `is`). |
| 145: `if width > sheet.column_width:` in `_report_if_wide` | `>`→`>=` | Exact fit, through `lyric_lines`: build a line, read the width of the printed line with `run_width` over its runs, make a sheet whose `column_width` equals it (`column_width` is a property, `(page_width - margin_left - margin_right - (columns - 1) * column_gap) * 50 // columns`, `profile.py:137-145`; set it with `dataclasses.replace` on `margin_right`), and assert no "too wide" note. If the column width cannot be set exactly, call `_report_if_wide(sheet.column_width, sheet, "Lorem", notes)` directly and assert `notes == []`. |
| 303: `if sum(run_width(run) for run in runs) > sheet.column_width:` in `chords_only_line` | `>`→`>=` | Same method through `chords_only_line`. If the width cannot be set exactly, pardon as `untestable` with that reason. |
| 206: `bars_before = [bar + 1 for bar in bars if bar < mark.index]` | `<`→`<=` | A cue typed several spaces after the words and directly before a bar: `Lorem ipsum     [*cresc.]\|`. Assert the exact runs: the spaces before the cue are the number typed. Under the mutant they shrink to the minimum. If the two agree for every line, pardon as `equivalent` with the reason. |
| 215: `Run("\|", body, bold=True)` for a bar after the words | T→F | Test: a line with a bar after its words (`[C]Lorem ipsum \|`) prints the bar bold. `line_of` merges bold neighbors, so the spaces before the bar and the bar are one run: assert that run's text and `bold=True`. |
| 252: `Run(" " * placed.gap.spaces, body, bold=True)` | T→F | Test: the gap between two chords of a chord line is a bold run of spaces. Assert the exact runs of the chord line. |
| 254: `Run(" ", placed.gap.fine_pt, bold=True)` | T→F | Test: a line whose layout gives a fine gap (find one with the existing tests that mention `fine_pt`) has that one-space run bold. |
| 251: `zip(items, layout.chords, strict=True)` | T→F | Read `layout_line` (in `src/songsheets/placement.py`): if it returns exactly one placement per chord it is given, pardon as `equivalent` citing its lines. |
| 299: `zip(items, gaps, strict=True)` | T→F | Read `layout_chord_only`: if it returns one gap per width, pardon as `equivalent` citing its lines. |
| 342: `sorted(set(labels), key=len, reverse=True)` in `_note_words` | T→F | Test through `note_line`: with the labels `Chorus` and `Chorus 2`, the note `Lorem Chorus 2 ipsum` has `Chorus 2` as one bold italic run. Under the mutant only `Chorus` is bold. |

> **As built (`f5de030`):** diverged — (later commits: `b37ec80`) the first whole-module run found five more survivors (line 99 in `_settle`, lines 205, 206 twice and 228 in the cue spacing and the marks at the end of the words); `b37ec80` closes them with two tests in `TestLyricLines`, no pardons. Second run by the controller's queue: 87 zapped, 2 pardoned, 0 survived; record committed together with that of Task 17's `compose.readings`; reason: the module's own short test list shows survivors that the trial with all 44 test files did not.

---

### Task 15: `songsheets.service.description`

**Files:** Modify `src/songsheets/service/description.py`,
`tests/unit/test_service_description.py`, `docs/mutation/hidden-by-pardons.md`; record
`docs/mutation/songsheets.service.description.json`. Time limit: 7200 s.

Use the file's helpers `with_lines` and `problems_of`.

| Line: code | Mutation | Do |
|---|---|---|
| 106: `if len(reference) > _LONGEST_REFERENCE:` | `>`→`>=` | Test through a fault message that shows a reference (find the callers of `_reference_shown`): a reference of exactly 60 characters is shown whole, with no `...`; one of 61 is cut. Build the reference from Lorem words so the length is exact (`assert len(reference) == 60` in Arrange). |
| 238: `ok = False` (given twice) | F→T | Test: `song Lorem \| capo 2 \| capo 3` gives exactly one problem, `line 2: capo is given twice` (check the real text), and not also "song has no key option". |
| 241: `ok = False` (flag with a value) | F→T | Test: a flag given a value on a line that would otherwise have a follow-on fault (`song Lorem \| repeat-chorus yes`, which has no key) gives exactly the one problem about the flag. |
| 244: `ok = False` (no value) | F→T | Test: `song Lorem \| key` gives exactly the one problem `key has no value`, not also "song has no key option". |
| 270: `if len(reader.problems) > before:` | `>`→`<` | Unused code: `_finish` raises on any fault (lines 476-477), so nothing built after a fault is returned. First prove it: remove lines 260 (`before = len(reader.problems)`) and 270-271 (`if ...: return`), and run the module's test list. If every test passes, keep the removal, and write in the commit body that the early return had no effect a caller could see. If a test fails, restore the lines, read why, and write a test of that behavior instead. |
| 322, 326, 329, 344: `return ()` in `_keys` | return→`None` | `_chart_flags` calls `len(keys)` when `no-key-change` is given. Tests, each asserting the exact problems: `song Lorem \| no-key-change` (no key); `song Lorem \| key D,E,G \| no-key-change`; `song Lorem \| key D, \| no-key-change`; `song Lorem \| key D,D \| no-key-change`. Check what `_chart_flags` adds for each and assert the list the real code gives. |
| 334: `len(text.split()) <= 2` | `<=`→`<`; two boundaries moved by one | Read `_shown` (line 86). Two tests, each asserting the exact message. (a) A key of two words with two spaces between them (`key Lorem  ipsum`): the message quotes `'Lorem  ipsum'` as typed; kills `<=`→`<` and `<= 1`. (b) A key of four words: the message quotes `'Lorem ipsum ...'`; kills `<= 3`. No pardon is needed. |
| 353: `not _LOWEST_CAPO <= int(value) <= _HIGHEST_CAPO` | two boundary changes | Test, parametrized: `capo 1` and `capo 11` are accepted (the entry's `capo` is 1 and 11); `capo 0` and `capo 12` give the capo problem. |
| 444: `if first < 1:` | `<`→`<=`; boundary moved by one | Test: `paragraphs 1 @3f9a` is accepted with `first == 1`; `paragraphs 0 @3f9a` gives "paragraphs are numbered from 1". Use a reading line as `FIVE_SONGS` does. |
| 515: `return True, 0` (no `lyrics-file:` line) | T→F | Test: a description with no `lyrics-file:` line gives `service.lyrics_file is True` and `service.skip_last == 0`. |
| 518, 524, 532: `return True, 0` after a fault | T→F | The value is never read after a fault (`_finish` raises). Pardon each as `equivalent`: "a fault is recorded, so parse_description raises and this value is never returned". Each line also has a return→`None` mutant that tests kill (`_finish` unpacks the result): add three rows to `docs/mutation/hidden-by-pardons.md`. |

> **As built (`513dc9f`):** diverged — the second key test for line 334 uses a key of three words, not four; reason: three words kill the `<= 3` mutant as well. The rest matches the plan: the unused early return in `_song` is removed, the three `return True, 0` lines after a fault are pardoned with three rows in `hidden-by-pardons.md`, and the tests are in a new class `TestParseDescriptionFaultMessages`. Run by the controller's queue: 117 zapped, 6 pardoned, 0 survived. Review of Tasks 14 to 16: approved; two wording notes fixed in the record's commit.

---

### Task 16: `songsheets.chordpro`

**Files:** Modify `src/songsheets/chordpro.py`, `tests/unit/test_chordpro.py` and
`tests/unit/test_chordpro_header.py` (each test with the function it tests),
`docs/mutation/hidden-by-pardons.md`; record `docs/mutation/songsheets.chordpro.json`.
Time limit: 14400 s.

| Line: code | Mutation | Do |
|---|---|---|
| 46, 60, 83, 97, 109, 513: `@dataclass(frozen=True)` | T→F | Closed by Task 1. |
| 165: `in_bracket = False` in `_closing_brace` | F→T | Under the mutant a `}` before any `[` does not close the directive. Test `check_value` (line ~780): a value that holds `}` and then `]`, such as `Lorem} ipsum] dolor`, is refused with `ChordProError`. Hand check: with `True` it is accepted. |
| 363: `elif name.startswith("end_of_") and word in _DIRECTIVE_WORDS:` | `and`→`or` | Test `read`: `{end_of_lorem}` outside a section is kept as an unknown directive in `song.extras`, not treated as the end of a section. |
| 436: `shown = f"meta: {field}" if name == "meta" and field is not None else name` | `and`→`or` | Test `read`: a song with `{title: Lorem}` twice raises an error whose message says `{title} appears twice`, not `{meta: title}`. |
| 590: `_HOUSE_ORDER[place + 1 :]` in `_insert_line` | `+`→`-` | Equivalent. `set_header` adds only `composer`, `copyright` and `ccli` (`HEADER_FIELDS`, line 493), so `place` is at least 1. The slice `[place - 1 :]` differs from `[place + 1 :]` only by names at or before the field. If one of those is in the file, `earlier` is not empty and `later` is not used. Confirm that `_insert_line` has no other caller, then pardon: `# gremlin: pardon[equivalent] set_header never adds title, so place >= 1; a name before the field in the file makes earlier non-empty, and later is then unused`. The line holds no other mutant. |
| 686: `zip(parser.extras, parser.extra_lines, strict=True)` | T→F | Both lists are appended to together (lines 442-443). Check that nothing else appends to either (`grep -n "extras.append\|extra_lines.append" src/songsheets/chordpro.py`). Pardon as `equivalent`: "the parser appends to both lists together". |
| 704: `return dataclasses.replace(song, extras=tuple(kept))` in `_without_hymnal`; 752: `if _without_hymnal(after, code) != _without_hymnal(before, code) or [...] != [number]:` | return→`None`; `or`→`and` | One test for both. This guard fires only if the edit itself is wrong, so make it wrong: in a test of `set_hymnal`, use `monkeypatch.setattr` on `songsheets.chordpro._replace_directive` with a function that returns the new directive plus an extra line (read `_replace_directive`'s signature first; for example return `directive + "\n{x_lorem: ipsum}"`, which adds an unknown directive and so changes `after.extras`; a second `{title}` would fail earlier, in `read`), and assert `ChordProError` with "would change more than the hymnal line". Hand check each mutation. If the guard cannot be reached even this way, pardon 752 as `untestable` and test `_without_hymnal` directly for 704. |
| 745: `last = max((line for line in stands if line < end), default=0)` | `<`→`<=` | `stands` holds header and hymnal lines, and `end` is the first body line: none of them can be the first body line. Pardon as `equivalent` with that reason. The line's `<`→`>` mutant is killed: add a row to `docs/mutation/hidden-by-pardons.md`. |
| 808: `if name.startswith(("start_of_", "end_of_")) and word in _DIRECTIVE_WORDS:`; 809: `return True` | `and`→`or`; T→F; return→`None` | `_is_known_directive` is used by `_check_unknown_directive` (line 816); find its public caller. Tests through it: `{start_of_verse}` and `{end_of_chorus}` are refused as known directives (kills T→F and return→`None`: the result decides whether the error is raised, so `None` is not equivalent here; if the return→`None` mutant still survives the hand check, pardon the `return True` line as `equivalent` and record the hidden T→F in `docs/mutation/hidden-by-pardons.md`); `{start_of_lorem}` is accepted as an unknown directive (kills `and`→`or`). |
| 812: `is_meta = name == "meta" and (head == "ccli" or head.rstrip(":") == "mode")` | `and`→`or` | Test through the same public caller: an unknown directive that is not `meta` and whose value starts with `ccli` (`{x_lorem: ccli 1}`) is accepted. |

> **As built (`c734179`):** diverged — (later commits: `8eca68d`, `81c40d1`) (1) the module's test list in `PURE_CORE` is narrowed to `tests/unit/test_chordpro*.py` plus the frozen test, and `default_label` (line 265) got a direct test, `TestDefaultLabel`; (2) the pardon reason above `_HOUSE_ORDER[place + 1 :]` was reworded after the branch review. Run by the controller's queue on the narrowed list: 249 zapped, 4 pardoned, 0 survived, in 90 minutes; reason: with the old list of 2,024 tests the driver made 12 chunks that each ran all 253 mutants (about six hours), and one such run failed at chunk 11 on a randomized import test that has nothing to do with `chordpro` (fixed on main in pull request 13). The chunk reports of that run showed the `chordpro` tests kill every mutant but the one in `default_label`.

---

### Task 17: The module with no known survivors, and a last look

**Files:** record `docs/mutation/songsheets.compose.readings.json`.

- [x] **Step 1:** Do "The whole-module run" for `songsheets.compose.readings`, time limit
  2400 s. If a mutant survives, close it by the spec's section 1 in
  `tests/unit/test_compose_readings.py` and run again. Commit the record:
  `git commit -m "docs(mutation): record songsheets.compose.readings with no survivors"`.
- [x] **Step 2:** Check that all 17 records exist and are clean:

```bash
uv run python - <<'EOF'
import json, pathlib, importlib.util
spec = importlib.util.spec_from_file_location("d", "scripts/mutation_run.py")
d = importlib.util.module_from_spec(spec); spec.loader.exec_module(d)
bad = []
for module in d.PURE_CORE:
    path = pathlib.Path("docs/mutation") / f"{module}.json"
    if not path.exists():
        bad.append(f"{module}: no record"); continue
    s = json.loads(path.read_text(encoding="utf-8"))["summary"]
    if s["unresolved"] or s["total"] == 0:
        bad.append(f"{module}: {s}")
print("\n".join(bad) or f"all {len(d.PURE_CORE)} records are clean")
EOF
```

  Expected: `all 17 records are clean`.

- [x] **Step 3:** Check that no module changed after its record was committed: the last
  commit of each record must not be older than the last commit of its source file:

```bash
for f in docs/mutation/songsheets.*.json; do m=$(basename "$f" .json); src="src/$(echo "$m" | tr . /).py"; r=$(git log --format=%ct -1 -- "$f"); s=$(git log --format=%ct -1 -- "$src"); [ "$s" -gt "$r" ] && echo "STALE: $m"; done; echo checked
```

  Expected: only `checked`. For any `STALE` module, run it again and commit its record.

> **As built (`899c7d6`):** diverged — (later commits: `d2fd4a7`) after the branch review's fixes and the merge of main, `compose.arrange`, `compose.header`, `compose.chordline`, `service.description` and `compose.text` were run again (all with no survivors); the record check finds the 17 records of this plan clean and none stale. Main brought an 18th module, `songsheets.compose.large_print`, whose first run shows 28 survivors; it has no record and is left for its own work; reason: it is newer than the 105 survivors this plan covers.

---

### Task 18: README and the full gate

**Files:** Modify `README.md` (the *Mutation testing* section only).

- [x] **Step 1:** In `README.md`, directly before the paragraph that starts `Known gap:`, add:

```markdown
Every pure-core module has a record with no survivors. To keep it that way without a long
run for each new test, check the test by hand first: make the mutant's change in the source,
see the new test fail, and undo the change. Then run the module once, at the end.
`tests/unit/test_frozen_dataclasses.py` is the one test of every `@dataclass(frozen=True)` in
the pure core. `docs/mutation/hidden-by-pardons.md` lists the killed mutants that share a
line with a pardon, which mutation testing therefore no longer tries.
```

- [x] **Step 2:** Run the full gate from `.claude/gate.json`, each line in turn:

```bash
uv run ruff format --check . && uv run ruff check . && uv run lint-imports && uv run mypy
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest --testmon-forceselect -q -m "not local"
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness/ --no-testmon -n auto -q
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest -m local --no-testmon -q
```

  Expected: all pass. If a line fails with WinError 6 or 50 (a dead input handle in this
  shell, not a code fault), add `--capture=sys` to that line and say so in the report.

- [x] **Step 3:** Commit: `git commit -m "docs: say how the mutation records are kept clean"`.
- [x] **Step 4:** Gather, from the task reports, what the pull request must say: the killed
  mutants hidden by pardons (also in `docs/mutation/hidden-by-pardons.md`); the trade in
  `_rest_of_before` (spec section 4); every bug fix or removal of unused code, with a before
  and after; the `strict=True` change in `compose/arrange.py`; and that the two survivors of
  the short test lists got direct tests because a `--tests` run writes no record. The
  controller opens the draft pull request with `/open-pr`; this plan does not.

> **As built (`75677f8`):** diverged — the README sentence says which module has no record yet; the gate's `--testmon-forceselect` line selected no tests, so the whole suite was run as well (6,356 passed) before the merge of main; reason: `compose.large_print` arrived from main, and a gate line that runs nothing proves nothing.

---

## Spec coverage

| Spec section | Task |
|---|---|
| 1. How each survivor is judged; hand check; pardon rules | Shared procedures; steps 2-3 of every module task |
| 2. Group A: frozen test, exceptions, the seven lists, the first run | Task 1 |
| 3. Group B: the five `zip` calls | Tasks 9, 10, 14 (two), 16 |
| 4. Group C and line 128 | Task 12, extra steps A to C |
| 5. Group D | Tasks 2 to 16 |
| 5. The two survivors of the short lists | Tasks 7 and 14 |
| 6. Changes outside the tests (driver lists, README, records) | Tasks 1, 18, and step 6 of each module task |
| 7. Records for all 17 modules; stale records | Step 6 of each module task; Task 17 |
| 8. Order of work | The task order |

## Plan-time departures from the spec

- The list of killed mutants hidden by pardons is kept in a file,
  `docs/mutation/hidden-by-pardons.md`, as well as named in the pull request. The spec asks
  only for the pull request; a file stays true after the pull request is merged.
- `chordpro` 704 and 752 get one test that makes the hymnal edit wrong with `monkeypatch`.
  The spec's first draft gave 704 a direct test and pardoned 752; the spec now says the same
  as this plan.
- Module tasks give, for each survivor, the input and the expected result in words, not
  finished test code. Each one needs the code read first, and a few rows may turn out wrong;
  step 2 says what to do then.

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 1 | `8edb6df` | step 7's probe of `songsheets.compose.combined` was not run, because free memory stayed under 3 GB; the whole-module run of `songsheets.service.model` (five frozen classes; 30 of 30 mutants zapped) showed instead that the driver reaches the test. Task 11's time limit is judged by the measured runs (about 7 to 16 seconds a mutant); reason: controller's ruling. |
| 2 | `e3625ef` | the whole-module run was made by the controller's queue (30 zapped, 0 survived) and the record is committed together with those of Tasks 3 to 8; the test's docstring was reworded in `0963a52` after review; reason: memory was short, so runs were queued apart from the test writing. |
| 3 | `0df3ee8` | run by the controller's queue (17 zapped, 0 survived), record committed together with those of Tasks 2 to 8; reason: as Task 2. |
| 4 | `082208f` | one new test, not two: case (a) was already covered by `test_a_cut_on_a_run_boundary_drops_the_empty_run`. Run by the controller's queue (13 zapped, 0 survived), record committed together with those of Tasks 2 to 8; reason: the row was partly wrong; runs as Task 2. |
| 5 | `d091114` | (later commits: `0963a52`) pardoned as `equivalent`; the first pardon comment spanned two lines and did not cover the mutant's line, which review caught and `0963a52` fixed. Run by the controller's queue (9 zapped, 1 pardoned, 0 survived), record committed together with those of Tasks 2 to 8; reason: review finding; runs as Task 2. |
| 6 | `09ef74c` | run by the controller's queue (54 zapped, 0 survived), record committed together with those of Tasks 2 to 8; reason: as Task 2. |
| 7 | `c7feba6` | run by the controller's queue (9 zapped, 0 survived), record committed together with those of Tasks 2 to 8; reason: as Task 2. |
| 8 | `c79790a` | no pardon was needed: a column of the exact width can be built. Run by the controller's queue (51 zapped, 0 survived), record committed together with those of Tasks 2 to 8; reason: as Task 2. |
| 9 | `0583979` | (later commits: `17c5ebe`) line 375 got a test, not a pardon: a source with `Chorus` and a section labeled `Chorus#2` under the road map `V1-C-V2-C` makes `section_names(arranged.song)` raise (review moved the test from a hand-built `Arranged` to `repeated_for_chart`). Run by the controller's queue (52 zapped, 1 pardoned, 0 survived), record committed together with those of Tasks 10 to 13; reason: review finding; memory was short, so runs were queued apart from the test writing. |
| 10 | `977b480` | (later commits: `e1b2b23`) the first whole-module run found four more survivors, in `_cue_keys` (lines 184 to 186), which only `test_compose_packet.py` exercised; `TestCueKeys` in `e1b2b23` tests the function directly. Second run by the controller's queue: 83 zapped, 2 pardoned, 0 survived; record committed together with those of Tasks 9 to 13; reason: survivors that show only under the module's own test list. |
| 11 | `6ab4af6` | no `body_pt` assertion for line 122: every sheet `combined_chords` can use has a `cue_pt`. Run by the controller's queue (35 zapped, 0 survived), record committed together with those of Tasks 9 to 13; reason: as Task 9. |
| 12 | `8fd672a` | only in how it was run: by the controller's queue (66 zapped, 8 pardoned, 0 survived), record committed together with those of Tasks 9 to 13; reason: as Task 9. |
| 13 | `275bd0a` | only in how it was run: by the controller's queue (135 zapped, 5 pardoned, 0 survived), record committed together with those of Tasks 9 to 13; reason: as Task 9. |
| 14 | `f5de030` | (later commits: `b37ec80`) the first whole-module run found five more survivors (line 99 in `_settle`, lines 205, 206 twice and 228 in the cue spacing and the marks at the end of the words); `b37ec80` closes them with two tests in `TestLyricLines`, no pardons. Second run by the controller's queue: 87 zapped, 2 pardoned, 0 survived; record committed together with that of Task 17's `compose.readings`; reason: the module's own short test list shows survivors that the trial with all 44 test files did not. |
| 15 | `513dc9f` | the second key test for line 334 uses a key of three words, not four; reason: three words kill the `<= 3` mutant as well. The rest matches the plan: the unused early return in `_song` is removed, the three `return True, 0` lines after a fault are pardoned with three rows in `hidden-by-pardons.md`, and the tests are in a new class `TestParseDescriptionFaultMessages`. Run by the controller's queue: 117 zapped, 6 pardoned, 0 survived. Review of Tasks 14 to 16: approved; two wording notes fixed in the record's commit. |
| 16 | `c734179` | (later commits: `8eca68d`, `81c40d1`) (1) the module's test list in `PURE_CORE` is narrowed to `tests/unit/test_chordpro*.py` plus the frozen test, and `default_label` (line 265) got a direct test, `TestDefaultLabel`; (2) the pardon reason above `_HOUSE_ORDER[place + 1 :]` was reworded after the branch review. Run by the controller's queue on the narrowed list: 249 zapped, 4 pardoned, 0 survived, in 90 minutes; reason: with the old list of 2,024 tests the driver made 12 chunks that each ran all 253 mutants (about six hours), and one such run failed at chunk 11 on a randomized import test that has nothing to do with `chordpro` (fixed on main in pull request 13). The chunk reports of that run showed the `chordpro` tests kill every mutant but the one in `default_label`. |
| 17 | `899c7d6` | (later commits: `d2fd4a7`) after the branch review's fixes and the merge of main, `compose.arrange`, `compose.header`, `compose.chordline`, `service.description` and `compose.text` were run again (all with no survivors); the record check finds the 17 records of this plan clean and none stale. Main brought an 18th module, `songsheets.compose.large_print`, whose first run shows 28 survivors; it has no record and is left for its own work; reason: it is newer than the 105 survivors this plan covers. |
| 18 | `75677f8` | the README sentence says which module has no record yet; the gate's `--testmon-forceselect` line selected no tests, so the whole suite was run as well (6,356 passed) before the merge of main; reason: `compose.large_print` arrived from main, and a gate line that runs nothing proves nothing. |

## Resume State

- Last completed task: Tasks 2 to 16: one module each
- Commit SHA: 7a9c5af
- Checkboxes: 23/23 ticked
- Next task: none (plan complete)
- Known-failing tests / caveats: `songsheets.compose.large_print` came from main during the run; it has 28 survivors and no record, and is not part of this plan. `scripts/plan_end_gate.py` does not exist in this repository; the whole suite was run by hand.
