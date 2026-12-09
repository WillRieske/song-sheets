# Song Sheets Service Description Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Spec:** `2026-11-21-song-sheet-tooling-design.md`

**Goal:** Build `songsheets.service`, which reads a Sunday's service description, finds each
song's folder and song source, puts the songs, service readings and service sections in
order as plain data for `compose`, names the combined files (decision D16), and makes the
song folder shortcuts (`.lnk`).

**Architecture:** A package module, `songsheets.service`, of five small files. `model` holds
the plain data (`Service`, `SongEntry`, `ServiceSection`, `Reading`, `Paragraphs`);
`description` reads the text into that data and reports every faulty line at once; `songs`
finds a song folder by its exact name (letter case ignored), its song source, an arrangement,
and an existing chart named by `chart:`; `shortcuts` builds and reads Windows shortcut bytes;
`resolve` joins a description to the Songs folder and names the files a service run writes.
Nothing in this plan writes a file into a song or service folder: the later `sheets service`
command hands the shortcut bytes to the `files` safety layer.

**Tech Stack:** Python 3.12, `uv`, standard library only (`ctypes` for the Windows calls a
shortcut needs), pytest, ruff, mypy (strict), import-linter.

## Global Constraints

- **Python 3.12** through `uv`; the package is `songsheets`, `src/` layout. **No runtime
  dependencies**: every file of `songsheets.service` imports only the standard library and
  the lower layers `profile`, `chords` and `chordpro`, which the import rules check (Task 1).
- **Running tests.** This machine lets one heavy test run happen at a time, so every command
  that runs tests is written
  `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <test files> -q --no-testmon`
  (an unwrapped pytest command is blocked by a hook). `--no-testmon` is always passed:
  `pyproject.toml` turns testmon on by default, and a run with it may select fewer tests than
  the files named, so its pass would not prove the task's tests pass. Inside a task, run only
  that task's test files, never the whole suite; the whole suite runs once, in "After the
  last task". A wait on the machine-wide lock can be long, so run the command in the
  background when a tool call has a time limit. `pre-commit`, ruff, mypy and `lint-imports` commands
  need no wrapper.
- **No song words and no Scripture text** in any file of the repository: code, tests,
  fixtures, commit messages. Tests use Lorem Ipsum only (spec section 7.1). Song names in
  tests are Lorem Ipsum; reading references (`Psalm 1:1-2 ESV`) and hashes are made up, and a
  `text:` option holds Lorem Ipsum. The commit hooks enforce this.
- **No personal details**: no names, church names or home folder paths. Write
  `<Songs folder>` for the user's Songs folder in prose; tests make their own Songs folder
  under `tmp_path`.
- **The user's folders are never touched.** No test reads or writes the user's Songs folder
  or a service folder. Nothing in `songsheets.service` writes any file.
- **Windows only** (spec section 10): shortcuts are `.lnk` files, and
  `shortcuts.shortcut_bytes` asks Windows (`shell32.SHParseDisplayName`) for the target's
  shell item list. Some tests run Windows PowerShell's `WScript.Shell` to read a shortcut
  back; both are present on every Windows machine and on the CI runner.
- **Shortcuts are made fresh for each service, never copied** (spec section 8): a shortcut's
  bytes come from its target folder alone.
- **Unit test style** is the one in `~/.claude/development-methodology.md`: a docstring
  `When ..., <function> should ....` and a `Function under test:` line, one
  `class Test<FunctionName>:` per function under test, `# Arrange` / `# Act` / `# Assert`,
  value-only variants as one parametrized test.
- **Commits**: conventional commits, `git add` and `git commit` in separate commands, no
  attribution lines. American spelling everywhere.
- **No release steps**: no task bumps the version or creates a tag.

## Scope

This plan covers the `service` module of build-order step 5 (spec section 11): spec section
4.4, the `service` row of 4.2, decisions D16 and D18 (only as far as the description lists a
reading's paragraphs and hash), and the matching rows of section 12.

In scope:

- Reading a service description (`date:`, `readings-from:`, `song`, `item`, `reading`,
  `lyrics-file:` and every option of section 4.4), with every faulty line reported at once.
- Finding each song's folder by its exact name (letter case ignored), in the Songs folder, a
  container folder, or as a mashup inside a song folder; a name found in two places is an
  error that lists both. Finding its song source, an arrangement's source, and the chart a
  `chart:` option names. Finding the `readings-from` notes file.
- The service's songs, readings and sections in order, as plain data (`ResolvedService`).
- The combined file names, `m-d-yy chords.docx` and the rest (D16).
- The song folder shortcuts: their names, their bytes, reading an existing shortcut's target,
  and judging an existing shortcut missing, the same, or different (spec 4.3).

Out of scope, for sibling plans or later steps:

- Composing the combined chords and lyrics files (`compose`), column fitting and hymnal title
  fitting (`fit`), rendering (`render`), and the `sheets service` command, which joins all of
  them, judges the Word outputs, and writes files through `files`.
- `sheets paragraphs`, numbering the notes file's paragraphs, and computing or checking a
  reading's hash: the `paragraphs` plan (`songsheets.notes`). This plan carries the
  paragraph numbers and the hash exactly as the description gives them, and checks only
  what the text alone can show (a range written backwards, a missing or malformed hash).
  A range past the end of the notes file and a hash that no longer matches are found when
  the command checks each reading with `songsheets.notes` (see "Dependencies").
- Validating `skip` section names against the song's sections: `compose`, as for
  `build --skip` (decision D27). This plan carries the names.

## Dependencies on other plans

This plan assumes only what is on `main` today: `profile` (`CONTAINER_FOLDERS`,
`MASHUP_PREFIX`, `NEVER_READ_FOLDERS`), `chords` (`KEYS`, `check_key`, `ChordError`) and
`chordpro` (`read_file`, `ChordProError`, `Song.arrangement`). It needs nothing from a
sibling plan, and no sibling needs to land first.

What sibling and later plans take from this one, so they can be written against it now:

- **The combined-file builder** (a later plan in build step 5, spec section 11; the wave-1
  `compose` plan leaves the combined files out and builds single-song charts only) builds the
  combined files from `ResolvedService` (Task 5): `items` in service order (each a
  `ResolvedSong` or a `ServiceSection`), `songs`, `lyrics_songs`, and per song
  `entry.chart_keys`, `entry.capo_cue`, `entry.note`, `entry.skip`, `entry.hymnal`, `source`
  and `chart`. For each song it calls the wave-1 `compose` plan's
  `keyed_chart(song, entry.chart_keys, skip=entry.skip, key_change_columns=False)` and
  `ccli_line(song, with_license=False)`, which take exactly these types (`tuple[str, ...]`
  keys and skip names). `Service.warnings` are for the command to print.
- **The `sheets service` command** (a later plan) runs, in order: `read_description` (Task 2),
  `resolve` (Task 5), a check of each `Reading.paragraphs` against the notes file, then
  `combined_file_names` and `planned_shortcuts` (Task 5). For each `PlannedShortcut` it calls
  `judge_shortcut(path, target)` (Task 4): missing means write `shortcut_bytes(target)`
  through `files.write_new`; the same means leave it; different stops the run and names
  where it points, unless `--overwrite`, which goes through `files.replace_with_backup`.
  `judge_shortcut` raises `OSError` for a folder or an unreadable file where a shortcut should go: the command catches it for each shortcut, lists that shortcut with the files that block the run, and stops before writing.
- **`paragraphs` (`songsheets.notes`)** checks a reading. The interface this plan expects,
  as the `paragraphs` plan defines it: `read_notes(path).paragraphs` for the numbered
  paragraphs (it reads a `.docx`, `.txt` or `.md` notes file, reads a tab as a space, and
  raises `NotesError` naming the file for any file it cannot read), `pick(paragraphs,
  ParagraphRange(p.first, p.last))` for the texts (`NotesError` past the end), and
  `reading_hash(texts)` compared with `p.hash`, where `p` is a `Paragraphs` of this plan.
  The command must not call `numbered_paragraphs(read_docx(path))` itself: that drops tabs
  and reads only `.docx`, so its hashes would differ from the ones `sheets paragraphs`
  prints. `reading_hash` gives four lowercase hexadecimal digits, and this plan keeps
  `p.hash` in lowercase, so the two compare directly. A range is written with the digits 0
  to 9 only, in both plans (`[0-9]`, not `\d`, in Task 2's pattern), so a range one plan
  accepts the other does too. A `readings-from` file of any kind is found here; `read_notes`
  refuses a kind other than `.docx`, `.txt` or `.md`. This plan does not import `notes`, so
  either can land first.
- **`files`** writes the shortcut bytes. The interface this plan expects, as the `files`
  plan defines it: `write_new(target: Path, data: bytes) -> None` and
  `replace_with_backup(target: Path, data: bytes, *, now: datetime | None = None) -> Path | None`.

## Shared files

These plans may later be carried out in parallel worktrees. This plan edits two files that
sibling plans also edit, each in its own step:

- `pyproject.toml`: one new entry in the import-linter `layers` list (Task 1, Step 5).
- `tests/fitness/test_pure_imports.py`: one name in a set and one row in a table (Task 1,
  Step 6).

When merging with a sibling that also adds modules, keep every sibling's module, as "The
wave-1 import layers" (above "File Structure") says. `service` imports `profile`, `chords`
and `chordpro`, and nothing else in the package, so it shares the entry
`"songsheets.check | songsheets.importers | songsheets.notes | songsheets.service"` with
the other modules that import only the core ones. It sits **below** `compose` and the
command modules (`commands`, `cli`), which import it or will, and their rows gain
`"service"` (Task 1, Steps 5 and 6 say how). This plan does not touch `profile.py`, `cli.py`
or `README.md`.

## Design decisions this plan makes

The spec leaves these open; each is the simplest reading of sections 4.3 and 4.4, or the
user's ruling of 2026-12-08 where one is noted. Ask the user before changing one.

- **A shortcut opens the folder that holds the song source the service uses** (the user's
  ruling of 2026-12-08): for a `song` line with an `arrangement` whose source sits in a
  version subfolder of the song folder, that subfolder; otherwise the song folder. Either
  way the shortcut is named from the song folder, as the rules document (3A item 8) gives
  it: `<order>-<song folder name> - Shortcut.lnk`.
- **Shortcut bytes are built here, not by a script.** The prototype used PowerShell's
  `WScript.Shell`. A probe on 2026-12-08 found that Windows opens a shortcut only when it
  holds the target's shell item list; with that list (from `SHParseDisplayName`) plus a
  link-info block holding the path as text, `WScript.Shell` reads back the right folder for
  plain, container, mashup and accented folder names. The item list Windows returns holds the
  folder's times, so two shortcuts to one folder can differ in their bytes: an existing
  shortcut is judged by the folder it points at, never by comparing bytes.
- **Every `song` line needs `key`**, even with `chart:`; the combined chords file always has
  a chart in a key (confirmed by the user 2026-12-08).
- **A reading ends with a known translation code** (the user's ruling of 2026-12-08):
  `reading Psalm 1:1-2 ESV` is reference `Psalm 1:1-2`, translation `ESV`. The codes are a
  fixed list in `description.py` (`ESV`, `CSB`, `HCSB`, `NIV`, `NKJV`, `KJV`, `NASB`,
  `NASB1995`, `LSB`, `NLT`, `NET`, `NRSV`, `NRSVUE`, `RSV`, `AMP`, `CEV`, `GNT`, `MSG`,
  `ASV`, `WEB`), matched in any letter case and kept in capitals (`esv` gives `ESV`). A
  reading whose last word is not one of them is an error that asks for a translation code
  and gives examples; a reading of one word is an error too.
- **A capo stays on the same fret through a key change** (the user's answer of 2026-12-08),
  so it moves both keys, and its cue names both: `capo 3 (Bb,C)`.
- **Of the two spellings of one pitch under a capo, the one first in `chords.KEYS` is used**
  (`F#`, not `Gb`) (confirmed by the user 2026-12-08).
- **`capo` takes a fret from 1 to 11; `lyrics-file: skip last N songs` takes N from 1 to the
  number of songs** (`skip last 1 song` is accepted too).
- **A bare `reading` line is a service section headed `Reading`**, the heading the spec gives
  it (section 4.4); `compose` prints it as it prints any heading.
- **`lyrics-heading` on an item with no reading is carried, not refused**; `compose` decides
  what it prints.
- **A description with no song line is an error.**
- **Arrangement names, like song names, ignore letter case.** Song and arrangement names are
  compared after composing accents (Unicode NFC), so a name typed with a separate accent mark
  still matches.
- **A `chart:` variant** matches a `.docx` directly in the song folder whose name, less
  `.docx`, ends with a space and the note, or with the note in parentheses, letter case
  ignored. Exactly one must match.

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
| `src/songsheets/service/__init__.py` (create) | Package docstring only | 1 |
| `src/songsheets/service/model.py` (create) | The plain data: `Service`, `SongEntry`, `ServiceSection`, `Reading`, `Paragraphs`, `ServiceError` | 1 |
| `pyproject.toml` (modify, shared) | `songsheets.service` in the import-linter layers contract | 1 |
| `tests/fitness/test_pure_imports.py` (modify, shared) | The module list and the allowed-imports table | 1 |
| `src/songsheets/service/description.py` (create) | Read a description's text into `Service` | 2 |
| `src/songsheets/service/songs.py` (create) | Song folders, song sources, arrangements, `chart:` charts | 3 |
| `tests/service_tree.py` (create) | A Lorem Ipsum Songs folder for the tests | 3 |
| `src/songsheets/service/shortcuts.py` (create) | Shortcut names, bytes, targets, judging | 4 |
| `src/songsheets/service/resolve.py` (create) | `resolve`, combined file names, planned shortcuts | 5 |
| `tests/unit/test_service_<file>.py` (create) | One test file per source file | 1 to 5 |

How the pieces fit together:

```text
read_description(path)             -> Service (date, items in order, warnings)
resolve(service, songs, folder)    -> ResolvedService (each song's folder, source, chart)
combined_file_names(service.date)  -> "1-4-26 chords.docx", "... (large print)", "... lyrics"
planned_shortcuts(resolved)        -> PlannedShortcut(path, target) per song
judge_shortcut(path, target)       -> missing / same / different (and where it points)
shortcut_bytes(target)             -> the .lnk bytes, for files.write_new
```

---

### Task 1: The service data and the package's place in the import rules

Spec section 4.4. The plain data every later task fills and `compose` reads. A `SongEntry`
works out its chart keys under a capo (`key Bb | capo 3` gives a G chart) and the road map
cue (`capo 3 (Bb)`); a `Service` gives its songs alone and the songs its combined lyrics file
holds. Creating the package also puts it under the import rules, which is the one shared-file
edit of this plan.

**Files:**

- Create: `src/songsheets/service/__init__.py`, `src/songsheets/service/model.py`
- Modify (shared): `pyproject.toml` (the import-linter `layers` list)
- Modify (shared): `tests/fitness/test_pure_imports.py` (the module set and one table row)
- Test: `tests/unit/test_service_model.py` (create)

**Interfaces:**

- Consumes: `songsheets.chords.KEYS: tuple[str, ...]`.
- Produces, in `songsheets.service.model`:
  - `class ServiceError(ValueError)`, made as `ServiceError(problems: tuple[str, ...])`;
    `.problems` keeps them, and `str()` joins them with line feeds
  - `@dataclass(frozen=True) class Paragraphs: first: int; last: int; hash: str`
  - `@dataclass(frozen=True) class Reading: reference: str; translation: str;
    paragraphs: Paragraphs | None = None; text: str | None = None`, with property
    `name -> str` (`"Psalm 1:1-2 ESV"`)
  - `@dataclass(frozen=True) class ServiceSection: line: int; heading: str;
    note: str | None = None; reading: Reading | None = None; lyrics_heading: bool = False`
  - `@dataclass(frozen=True) class SongEntry: line: int; number: int; name: str;
    keys: tuple[str, ...]; arrangement: str | None = None; capo: int | None = None;
    note: str | None = None; chart: str | None = None; skip: tuple[str, ...] = ();
    hymnal: str | None = None`, with properties `chart_keys -> tuple[str, ...]` and
    `capo_cue -> str | None`
  - `@dataclass(frozen=True) class Service: date: datetime.date;
    items: tuple[SongEntry | ServiceSection, ...]; readings_from: str | None = None;
    lyrics_file: bool = True; skip_last: int = 0; warnings: tuple[str, ...] = ()`, with
    properties `songs -> tuple[SongEntry, ...]` and `lyrics_songs -> tuple[SongEntry, ...]`

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_service_model.py`:

```python
"""Unit tests for songsheets.service.model (design section 4.4). Lorem Ipsum names only."""

from __future__ import annotations

from datetime import date

import pytest

from songsheets.chords import KEYS
from songsheets.service.model import (
    Reading,
    Service,
    ServiceError,
    ServiceSection,
    SongEntry,
)


def song(number: int, keys: tuple[str, ...] = ("G",), capo: int | None = None) -> SongEntry:
    """Return song ``number`` of a service, on line ``number``, in ``keys``."""
    return SongEntry(line=number, number=number, name=f"Lorem {number}", keys=keys, capo=capo)


class TestServiceError:
    """Tests of :class:`songsheets.service.model.ServiceError`."""

    def test_message_lists_each_problem(self) -> None:
        """When made from two problems, ServiceError should keep both and list one per line.

        Function under test: :class:`songsheets.service.model.ServiceError`
        """
        # Arrange
        problems = ("line 2: lorem", "line 5: ipsum")

        # Act
        error = ServiceError(problems)

        # Assert
        assert error.problems == problems
        assert str(error) == "line 2: lorem\nline 5: ipsum"


class TestReadingName:
    """Tests of :attr:`songsheets.service.model.Reading.name`."""

    def test_reference_then_translation(self) -> None:
        """When a reading is named, name should give the reference, a space, the translation.

        Function under test: :attr:`songsheets.service.model.Reading.name`
        """
        # Arrange
        reading = Reading("Psalm 1:1-2", "ESV", text="Lorem ipsum.")

        # Act
        name = reading.name

        # Assert
        assert name == "Psalm 1:1-2 ESV"


class TestChartKeys:
    """Tests of :attr:`songsheets.service.model.SongEntry.chart_keys`."""

    @pytest.mark.parametrize(
        ("keys", "capo", "expected"),
        [
            pytest.param(("D",), None, ("D",), id="no capo: the service key"),
            pytest.param(("D", "E"), None, ("D", "E"), id="no capo: both keys"),
            pytest.param(("Bb",), 3, ("G",), id="key Bb, capo 3: a G chart"),
            pytest.param(("C",), 1, ("B",), id="below C wraps to B"),
            pytest.param(("A",), 3, ("F#",), id="F# before Gb, the KEYS order"),
            pytest.param(("Bb", "C"), 3, ("G", "A"), id="a key change moves both keys"),
            pytest.param(("Eb",), 1, ("D",), id="Eb, capo 1: D"),
        ],
    )
    def test_chart_keys(
        self, keys: tuple[str, ...], capo: int | None, expected: tuple[str, ...]
    ) -> None:
        """When a song has a capo, chart_keys should be the service keys that many steps lower.

        Function under test: :attr:`songsheets.service.model.SongEntry.chart_keys`
        """
        # Arrange
        entry = song(1, keys=keys, capo=capo)

        # Act
        chart_keys = entry.chart_keys

        # Assert
        assert chart_keys == expected

    @pytest.mark.parametrize("key", KEYS)
    def test_every_key_and_fret_gives_an_accepted_key(self, key: str) -> None:
        """When any accepted key takes any capo, chart_keys should give an accepted key.

        Function under test: :attr:`songsheets.service.model.SongEntry.chart_keys`
        """
        # Arrange
        entries = [song(1, keys=(key,), capo=fret) for fret in range(1, 12)]

        # Act
        chart_keys = {entry.chart_keys[0] for entry in entries}

        # Assert
        assert chart_keys <= set(KEYS)
        assert len(chart_keys) == 11


class TestCapoCue:
    """Tests of :attr:`songsheets.service.model.SongEntry.capo_cue`."""

    @pytest.mark.parametrize(
        ("keys", "capo", "expected"),
        [
            pytest.param(("Bb",), 3, "capo 3 (Bb)", id="one key"),
            pytest.param(("Bb", "C"), 3, "capo 3 (Bb,C)", id="a key change"),
            pytest.param(("Bb",), None, None, id="no capo, no cue"),
        ],
    )
    def test_capo_cue(self, keys: tuple[str, ...], capo: int | None, expected: str | None) -> None:
        """When a song has a capo, capo_cue should name the fret and the service key.

        Function under test: :attr:`songsheets.service.model.SongEntry.capo_cue`
        """
        # Arrange
        entry = song(1, keys=keys, capo=capo)

        # Act
        cue = entry.capo_cue

        # Assert
        assert cue == expected


class TestServiceSongs:
    """Tests of :attr:`songsheets.service.model.Service.songs`."""

    def test_songs_alone_in_order(self) -> None:
        """When songs and sections mix, songs should give the songs alone, in order.

        Function under test: :attr:`songsheets.service.model.Service.songs`
        """
        # Arrange
        first, second = song(1), song(2)
        prayer = ServiceSection(line=2, heading="Prayer")
        service = Service(date=date(2026, 1, 4), items=(first, prayer, second))

        # Act
        songs = service.songs

        # Assert
        assert songs == (first, second)


class TestServiceLyricsSongs:
    """Tests of :attr:`songsheets.service.model.Service.lyrics_songs`."""

    @pytest.mark.parametrize(
        ("lyrics_file", "skip_last", "expected"),
        [
            pytest.param(True, 0, (1, 2, 3), id="every song"),
            pytest.param(True, 2, (1,), id="skip last 2 songs"),
            pytest.param(True, 3, (), id="skip every song"),
            pytest.param(False, 0, (), id="lyrics-file: none"),
        ],
    )
    def test_lyrics_songs(
        self, lyrics_file: bool, skip_last: int, expected: tuple[int, ...]
    ) -> None:
        """When the lyrics file leaves songs off, lyrics_songs should hold the rest.

        Function under test: :attr:`songsheets.service.model.Service.lyrics_songs`
        """
        # Arrange
        service = Service(
            date=date(2026, 1, 4),
            items=(song(1), song(2), song(3)),
            lyrics_file=lyrics_file,
            skip_last=skip_last,
        )

        # Act
        numbers = tuple(entry.number for entry in service.lyrics_songs)

        # Assert
        assert numbers == expected
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_service_model.py -q --no-testmon
```

Expected: a collection error, `ModuleNotFoundError: No module named 'songsheets.service'`.

- [x] **Step 3: Write the package and the data**

Create `src/songsheets/service/__init__.py`:

```python
"""A Sunday's service description, read into plain data (design section 4.4).

``description`` reads the text; ``songs`` finds each song's folder, song source and any
existing chart; ``resolve`` joins the two and names the combined files and the shortcuts;
``shortcuts`` makes and reads the song folder shortcuts (``.lnk``). Nothing here writes a
file: the ``sheets service`` command hands the shortcut bytes to the file-safety layer.
"""
```

Create `src/songsheets/service/model.py`:

```python
"""The plain data a service description becomes (design section 4.4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from songsheets.chords import KEYS

_PITCH: dict[str, int] = {
    "C": 0,
    "Db": 1,
    "D": 2,
    "Eb": 3,
    "E": 4,
    "F": 5,
    "F#": 6,
    "Gb": 6,
    "G": 7,
    "Ab": 8,
    "A": 9,
    "Bb": 10,
    "B": 11,
}
"""The pitch of each accepted key, in half steps above C."""


class ServiceError(ValueError):
    """A service description that cannot be used.

    ``problems`` holds one line per fault, each naming the line, song or reading at fault;
    the message is those lines joined.
    """

    def __init__(self, problems: tuple[str, ...]) -> None:
        """Keep every problem; the message lists them one per line."""
        super().__init__("\n".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class Paragraphs:
    """Where a reading's text is in the ``readings-from`` file (decision D18).

    Paragraphs ``first`` to ``last``, counted from 1, and the four lowercase hexadecimal
    digits of their hash as the description gives them. Nothing here checks the hash.
    """

    first: int
    last: int
    hash: str


@dataclass(frozen=True)
class Reading:
    """A Scripture reading: its reference, its translation, and where its text comes from.

    Exactly one of ``paragraphs`` and ``text`` is set.
    """

    reference: str
    translation: str
    paragraphs: Paragraphs | None = None
    text: str | None = None

    @property
    def name(self) -> str:
        """The reading as written, reference then translation: ``Psalm 1:1-2 ESV``."""
        return f"{self.reference} {self.translation}"


@dataclass(frozen=True)
class ServiceSection:
    """A part of the service that is not a song: an ``item`` line, or a bare ``reading`` line.

    A bare ``reading`` line is a section headed ``Reading``. ``line`` is the line number in
    the description.
    """

    line: int
    heading: str
    note: str | None = None
    reading: Reading | None = None
    lyrics_heading: bool = False


@dataclass(frozen=True)
class SongEntry:
    """One ``song`` line: the song folder's name as written, and its options.

    ``number`` is the song's place among the service's songs, from 1. ``keys`` holds the
    service key, or two keys for a song that changes key.
    """

    line: int
    number: int
    name: str
    keys: tuple[str, ...]
    arrangement: str | None = None
    capo: int | None = None
    note: str | None = None
    chart: str | None = None
    skip: tuple[str, ...] = ()
    hymnal: str | None = None

    @property
    def chart_keys(self) -> tuple[str, ...]:
        """The keys the chart is written in: the service keys, ``capo`` half steps lower.

        ``key Bb | capo 3`` gives a G chart. Of the two spellings of one pitch, the one that
        comes first in :data:`songsheets.chords.KEYS` is used (``F#``, not ``Gb``).
        """
        if self.capo is None:
            return self.keys
        return tuple(_key_below(key, self.capo) for key in self.keys)

    @property
    def capo_cue(self) -> str | None:
        """The cue for the road map line, ``capo 3 (Bb)``, or ``None`` with no capo."""
        if self.capo is None:
            return None
        return f"capo {self.capo} ({','.join(self.keys)})"


def _key_below(key: str, half_steps: int) -> str:
    """Return the key ``half_steps`` below ``key``, spelled as the first match in ``KEYS``."""
    pitch = (_PITCH[key] - half_steps) % 12
    return next(name for name in KEYS if _PITCH[name] == pitch)


@dataclass(frozen=True)
class Service:
    """A whole service description, its songs and sections in the order written.

    ``readings_from`` is the notes file's name as written, relative to the service folder.
    ``lyrics_file`` is ``False`` for ``lyrics-file: none``; ``skip_last`` is the ``N`` of
    ``lyrics-file: skip last N songs``. ``warnings`` are things to tell the person that do
    not stop the run.
    """

    date: date
    items: tuple[SongEntry | ServiceSection, ...]
    readings_from: str | None = None
    lyrics_file: bool = True
    skip_last: int = 0
    warnings: tuple[str, ...] = ()

    @property
    def songs(self) -> tuple[SongEntry, ...]:
        """The songs alone, in service order."""
        return tuple(item for item in self.items if isinstance(item, SongEntry))

    @property
    def lyrics_songs(self) -> tuple[SongEntry, ...]:
        """The songs the combined lyrics file holds: none, or all but the last ``skip_last``."""
        if not self.lyrics_file:
            return ()
        songs = self.songs
        return songs[: len(songs) - self.skip_last]
```

- [x] **Step 4: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_service_model.py -q --no-testmon
uv run ruff check src/songsheets/service tests/unit/test_service_model.py
uv run ruff format --check src/songsheets/service tests/unit/test_service_model.py
uv run mypy
```

Expected: `30 passed`; ruff `All checks passed!` and `3 files already formatted`;
mypy `Success: no issues found`.

- [x] **Step 5: List `service` in the import-linter layers contract (shared file)**

This edit may conflict with sibling plans that add modules; keep every sibling's module when
merging (see "Shared files"). In `pyproject.toml`, the `layers` list of the first
`[[tool.importlinter.contracts]]` starts:

```toml
layers = [
    "songsheets.chordpro | songsheets.placement | songsheets.docx_io",
```

Add one entry above that line, so it reads:

```toml
layers = [
    "songsheets.service",
    "songsheets.chordpro | songsheets.placement | songsheets.docx_io",
```

If siblings have already added entries above the `chordpro` entry, follow "The wave-1
import layers" (above "File Structure"):

- An entry holding `songsheets.check`, `songsheets.importers` or `songsheets.notes` (the
  entry `service` shares with them): add `| songsheets.service` at its end, for example
  `"songsheets.notes | songsheets.service"`. A separate entry would let one of them import
  the other, and one `TestAllowedInternal` row would then be wrong.
- No such entry, only `songsheets.compose` or command modules (`songsheets.commands`,
  `songsheets.cli`): keep them where they are and put `"songsheets.service",` as a new entry
  directly above the `chordpro` entry, below them. Step 6 then adds `"service"` to their
  rows.

If a sibling added `songsheets.files` or `songsheets.render` to the `chordpro` entry, leave
it there.

- [x] **Step 6: Add `service` to the import-rule fitness tests (shared file)**

This edit may conflict with sibling plans too; keep every sibling's module when merging. In
`tests/fitness/test_pure_imports.py`:

1. In `TestLoadRules.test_the_real_rules_are_the_six_modules_and_the_placement_pair`,
   replace the line

   ```python
           assert names == {"profile", "metrics", "chords", "chordpro", "placement", "docx_io"}
   ```

   with (keeping any names a sibling has added, in the canonical order of "The wave-1
   import layers", where `"service"` comes after `"notes"` and before `"compose"`), and
   change the test's docstring first line to
   `"""When the real pyproject.toml is read, LAYERS should hold every module.` (the wording
   every wave-1 plan uses; leave the test's name as it is):

   ```python
           assert names == {
               "profile",
               "metrics",
               "chords",
               "chordpro",
               "placement",
               "docx_io",
               "service",
           }
   ```

2. In `TestAllowedInternal.test_each_module_may_import_the_lower_layers`, add this row after
   the `("docx_io", ...)` row (after the `check`, `importers` and `notes` rows and before the
   `compose` row, if those are there):

   ```python
               ("service", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io"}),
   ```

   The set is every module in the layers below `service`'s entry: if a sibling added a
   module to one of those layers (`files` or `render` in the `chordpro` entry), add its name
   to the set too, after `"docx_io"` (`"files"` before `"render"`).

3. Add `"service"`, after `"notes"` (or wherever the canonical order puts it), to the row of
   each of `compose`, `commands` and `cli` that is on the branch. With `compose` on the
   branch alone, its row becomes
   `("compose", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io", "service"})`.
   The rows of `check`, `importers` and `notes`, which share `service`'s entry, do not
   change. Write a changed row on one line before the `ruff format` below.

Run:

```bash
uv run ruff format tests/fitness/test_pure_imports.py
uv run lint-imports
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness -q --no-testmon
```

Expected: `lint-imports` prints `Contracts: 2 kept, 0 broken.`; every fitness test passes,
with each file of `src/songsheets/service/` now checked (standard library and lower layers
only, no dynamic imports).

- [x] **Step 7: Commit**

```bash
git add src/songsheets/service/__init__.py src/songsheets/service/model.py tests/unit/test_service_model.py pyproject.toml tests/fitness/test_pure_imports.py
```

```bash
git commit -m "feat(service): add the service description data"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`3780c7a`):** diverged — `model.py` has no pitch table; `chart_keys` reads a key's pitch from the new public `songsheets.chords.key_pitch`, which has its own tests in `tests/unit/test_chords.py`; reason: deep review Minor 6 (`75fc49b`).

### Task 2: Reading a service description

Spec section 4.4 and the description rows of table 12.4. `parse_description` reads the text
line by line: a kind, a value, then options separated by ` | `. It collects every fault,
each naming its line (and the song or reading where there is one), and raises them together
in one `ServiceError`, so the person fixes the whole file at once. A `note:` that mentions a
capo is a warning, not a fault (12.4: "the words are printed, the key is unchanged, and
`service` warns"). Paragraph ranges and hashes are read and checked for form only.

Rows covered: `song Lorem's Ipsum (Dolor) | key D`; `note: capo 2` warns; `note: lorem ipsum`
does not; `key Bb | capo 3` gives a G chart and the cue `capo 3 (Bb)`; `hymnal 140`;
`arrangement blues`; `paragraphs 2-3` with no hash; `paragraphs 3-2`; a reading with neither
`paragraphs` nor `text:`, and with both; `paragraphs 4 @<hash>` is one paragraph;
`lyrics-file: skip last 9 songs` with fewer songs; `date: 2026-01-04`. A reading must end
with a known translation code (see "Design decisions this plan makes").

**Files:**

- Create: `src/songsheets/service/description.py`
- Test: `tests/unit/test_service_description.py` (create)

**Interfaces:**

- Consumes: Task 1's `Paragraphs`, `Reading`, `Service`, `ServiceError`, `ServiceSection`,
  `SongEntry`; `songsheets.chords.check_key(key: str) -> str` and `ChordError`.
- Produces, in `songsheets.service.description`:
  - `def parse_description(text: str) -> Service` (raises `ServiceError`)
  - `def read_description(path: Path) -> Service` (UTF-8 with or without a byte order mark;
    raises `ServiceError` with each problem starting with the file name and a colon, or
    `OSError`)

Some of the messages, so later plans can rely on them (`N` is the line number; the tests
hold every message exactly):

| Fault | Message |
|---|---|
| Unknown kind | `line N: 'hymn' is not a kind of line; a line starts with date:, readings-from:, song, item, reading or lyrics-file:` |
| Option a kind does not take | `line N: song lines take key, arrangement, capo, note:, chart:, skip, hymnal; not 'tempo 120'` |
| No key | `line N: song has no key option (key D, or key D,E for a key change)` |
| Neither / both | `line N: the reading Psalm 1:1 ESV has neither paragraphs nor text:` / `... has both paragraphs and text:; give one` |
| No hash | `line N: the reading Psalm 1:1 ESV: paragraphs 2-3 has no hash; copy it from ...` (then `sheets paragraphs` in backticks) |
| No notes file named | `line N: the reading Psalm 1:1 ESV uses paragraphs, but there is no readings-from: line` |
| No translation code | `line N: the reading 'Psalm 1:1 Lorem' must end with a translation code, such as ESV or CSB (Psalm 1:1-2 ESV)` |
| Capo note (a warning) | `line N: <song>: the note 'capo 2' is printed as written and leaves the key alone; the option ... is what changes the chart`, with `capo 2` in backticks in the gap |

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_service_description.py`:

```python
"""Unit tests for songsheets.service.description (design section 4.4, test table 12.4).

Every description here is Lorem Ipsum. Reading references and hashes are made up, and no
reading text is Scripture.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from songsheets.service.description import parse_description, read_description
from songsheets.service.model import (
    Paragraphs,
    Reading,
    ServiceError,
    ServiceSection,
    SongEntry,
)

FIVE_SONGS = """\
date: 2026-01-04
readings-from: 2026-01-03 Lorem.docx

item CTW | reading Psalm 1:1-2 ESV | paragraphs 2 @3f9a
song Lorem Ipsum | key D
reading Psalm 1:3 CSB | paragraphs 5-6 @0C71
song Dolor Sit Amet | key D,E
song Consectetur (Adipiscing Elit) | key E | arrangement blues
song Sed Do Eiusmod | key G,A | note: capo 2
item Prayer
song Tempor Incididunt | key C | chart: alt. 2 | skip Bridge,Chorus#2 | hymnal 140
item Sermon | note: Lorem Ipsum, Romans 8
item Responsive Reading | reading Psalm 2 ESV | text: Lorem ipsum dolor. | lyrics-heading

lyrics-file: skip last 2 songs
"""
"""A Lorem service of five songs that uses every kind of line and option."""


def with_lines(*lines: str) -> str:
    """Return a one-song description, dated, with ``lines`` after its song line."""
    return "\n".join(["date: 2026-01-04", "song Lorem | key G", *lines]) + "\n"


def problems_of(text: str) -> tuple[str, ...]:
    """Return the problems parse_description raises for ``text``."""
    with pytest.raises(ServiceError) as caught:
        parse_description(text)
    return caught.value.problems


class TestParseDescription:
    """Tests of :func:`songsheets.service.description.parse_description`."""

    def test_header_lines(self) -> None:
        """When the Lorem service is read, parse_description should keep its header lines.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange & Act
        service = parse_description(FIVE_SONGS)

        # Assert
        assert service.date == date(2026, 1, 4)
        assert service.readings_from == "2026-01-03 Lorem.docx"
        assert (service.lyrics_file, service.skip_last) == (True, 2)

    def test_items_in_order(self) -> None:
        """When the Lorem service is read, parse_description should keep the written order.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange & Act
        service = parse_description(FIVE_SONGS)

        # Assert
        assert [(type(item).__name__, item.line) for item in service.items] == [
            ("ServiceSection", 4),
            ("SongEntry", 5),
            ("ServiceSection", 6),
            ("SongEntry", 7),
            ("SongEntry", 8),
            ("SongEntry", 9),
            ("ServiceSection", 10),
            ("SongEntry", 11),
            ("ServiceSection", 12),
            ("ServiceSection", 13),
        ]
        assert [entry.number for entry in service.songs] == [1, 2, 3, 4, 5]

    def test_songs(self) -> None:
        """When song lines carry options, parse_description should keep each one.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange & Act
        songs = parse_description(FIVE_SONGS).songs

        # Assert
        assert songs[0] == SongEntry(line=5, number=1, name="Lorem Ipsum", keys=("D",))
        assert songs[1].keys == ("D", "E")
        assert songs[2].name == "Consectetur (Adipiscing Elit)"
        assert songs[2].arrangement == "blues"
        assert (songs[3].note, songs[3].capo, songs[3].chart_keys) == ("capo 2", None, ("G", "A"))
        assert songs[4] == SongEntry(
            line=11,
            number=5,
            name="Tempor Incididunt",
            keys=("C",),
            chart="alt. 2",
            skip=("Bridge", "Chorus#2"),
            hymnal="140",
        )

    def test_sections_and_readings(self) -> None:
        """When item and reading lines carry readings, parse_description should keep them.

        A bare reading line is a section headed Reading; a hash is kept in lower case.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange & Act
        sections = [
            item for item in parse_description(FIVE_SONGS).items if isinstance(item, ServiceSection)
        ]

        # Assert
        assert sections == [
            ServiceSection(
                line=4,
                heading="CTW",
                reading=Reading("Psalm 1:1-2", "ESV", paragraphs=Paragraphs(2, 2, "3f9a")),
            ),
            ServiceSection(
                line=6,
                heading="Reading",
                reading=Reading("Psalm 1:3", "CSB", paragraphs=Paragraphs(5, 6, "0c71")),
            ),
            ServiceSection(line=10, heading="Prayer"),
            ServiceSection(line=12, heading="Sermon", note="Lorem Ipsum, Romans 8"),
            ServiceSection(
                line=13,
                heading="Responsive Reading",
                reading=Reading("Psalm 2", "ESV", text="Lorem ipsum dolor."),
                lyrics_heading=True,
            ),
        ]

    def test_name_with_apostrophe_and_parentheses(self) -> None:
        """When a name holds an apostrophe and parentheses, parse_description should keep it.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = "date: 2026-01-04\nsong Lorem's Ipsum (Dolor) | key D\n"

        # Act
        (entry,) = parse_description(text).songs

        # Assert
        assert (entry.name, entry.keys) == ("Lorem's Ipsum (Dolor)", ("D",))

    def test_capo_note_warns(self) -> None:
        """When a note mentions a capo, parse_description should warn and leave the key alone.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange & Act
        service = parse_description(FIVE_SONGS)

        # Assert
        assert service.warnings == (
            "line 9: Sed Do Eiusmod: the note 'capo 2' is printed as written and leaves the "
            "key alone; the option `capo 2` is what changes the chart",
        )

    def test_plain_note_and_capo_option_do_not_warn(self) -> None:
        """When a note does not mention a capo, parse_description should not warn.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("song Ipsum | key Bb | capo 3 | note: lorem ipsum")

        # Act
        service = parse_description(text)

        # Assert
        assert service.warnings == ()
        assert (service.songs[1].chart_keys, service.songs[1].capo_cue) == (
            ("G",),
            "capo 3 (Bb)",
        )

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            pytest.param("none", (False, 0), id="none"),
            pytest.param("skip last 1 song", (True, 1), id="one song"),
        ],
    )
    def test_lyrics_file(self, value: str, expected: tuple[bool, int]) -> None:
        """When lyrics-file: is given, parse_description should read none or skip last N.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(f"lyrics-file: {value}")

        # Act
        service = parse_description(text)

        # Assert
        assert (service.lyrics_file, service.skip_last) == expected

    def test_blank_lines_and_spaces_are_ignored(self) -> None:
        """When there are blank lines and extra spaces, parse_description should ignore them.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = "\n  date: 2026-01-04  \n\n   song Lorem   |   key G  \n\n"

        # Act
        service = parse_description(text)

        # Assert
        assert service.songs == (SongEntry(line=4, number=1, name="Lorem", keys=("G",)),)

    @pytest.mark.parametrize(
        ("lines", "expected"),
        [
            pytest.param(
                ["date: 2026-01-05"],
                "line 3: a second date: line; the first is line 1",
                id="two date lines",
            ),
            pytest.param(
                ["lyrics-file: skip last 9 songs"],
                "line 3: lyrics-file: skip last N songs takes N from 1 to 1, the number of "
                "songs; not 9",
                id="skip more songs than there are",
            ),
            pytest.param(
                ["lyrics-file: skip last 0 songs"],
                "line 3: lyrics-file: skip last N songs takes N from 1 to 1, the number of "
                "songs; not 0",
                id="skip none",
            ),
            pytest.param(
                ["lyrics-file: some"],
                "line 3: lyrics-file: takes none or skip last N songs, not 'some'",
                id="lyrics-file: something else",
            ),
            pytest.param(
                ["hymn Lorem | key G"],
                "line 3: 'hymn' is not a kind of line; a line starts with date:, "
                "readings-from:, song, item, reading or lyrics-file:",
                id="unknown kind",
            ),
            pytest.param(
                ["song Ipsum"],
                "line 3: song has no key option (key D, or key D,E for a key change)",
                id="song with no key",
            ),
            pytest.param(
                ["song Ipsum | key H"],
                "line 3: key: 'H' is not a major key; use one of C, Db, D, Eb, E, F, F#, Gb, "
                "G, Ab, A, Bb, B",
                id="not a key",
            ),
            pytest.param(
                ["song Ipsum | key Bm"],
                "line 3: key: 'Bm' is a minor key; write its relative major D instead",
                id="minor key",
            ),
            pytest.param(
                ["song Ipsum | key G,A,B"],
                "line 3: key takes one key or two, not 'G,A,B'",
                id="three keys",
            ),
            pytest.param(
                ["song Ipsum | key G | capo 0"],
                "line 3: capo takes a fret from 1 to 11, not '0'",
                id="capo 0",
            ),
            pytest.param(
                ["song Ipsum | key G | capo two"],
                "line 3: capo takes a fret from 1 to 11, not 'two'",
                id="capo in words",
            ),
            pytest.param(
                ["song Ipsum | key G | hymnal one"],
                "line 3: hymnal takes a number, not 'one'",
                id="hymnal in words",
            ),
            pytest.param(
                ["song Ipsum | key G | skip Bridge,"],
                "line 3: skip 'Bridge,' has an empty section name",
                id="skip with an empty name",
            ),
            pytest.param(
                ["song Ipsum | key G | key A"],
                "line 3: key is given twice",
                id="an option twice",
            ),
            pytest.param(
                ["song Ipsum | key G | tempo 120"],
                "line 3: song lines take key, arrangement, capo, note:, chart:, skip, hymnal; "
                "not 'tempo 120'",
                id="an option songs do not take",
            ),
            pytest.param(
                ["song Ipsum | key G | arrangement"],
                "line 3: arrangement has no value",
                id="an option with no value",
            ),
            pytest.param(
                ["song  | key G"],
                "line 3: song has no song name",
                id="song with no name",
            ),
            pytest.param(
                ["item Prayer | lyrics-heading yes"],
                "line 3: lyrics-heading takes no value, not 'yes'",
                id="lyrics-heading with a value",
            ),
            pytest.param(
                ["item Prayer | paragraphs 2 @3f9a"],
                "line 3: paragraphs needs a reading on the same line",
                id="paragraphs with no reading",
            ),
            pytest.param(
                ["item Prayer | key G"],
                "line 3: item lines take note:, reading, paragraphs, text:, lyrics-heading; "
                "not 'key G'",
                id="an option items do not take",
            ),
            pytest.param(
                ["reading Psalm 1 ESV | note: lorem"],
                "line 3: reading lines take paragraphs, text:, lyrics-heading; not 'note: lorem'",
                id="a note on a bare reading",
            ),
        ],
    )
    def test_faulty_line(self, lines: list[str], expected: str) -> None:
        """When a line is faulty, parse_description should raise, naming the line.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(*lines)

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (expected,)

    @pytest.mark.parametrize(
        ("option", "expected"),
        [
            pytest.param(
                "",
                "line 3: the reading Psalm 1:1 ESV has neither paragraphs nor text:",
                id="neither",
            ),
            pytest.param(
                " | paragraphs 2 @3f9a | text: Lorem ipsum.",
                "line 3: the reading Psalm 1:1 ESV has both paragraphs and text:; give one",
                id="both",
            ),
            pytest.param(
                " | paragraphs 2-3",
                "line 3: the reading Psalm 1:1 ESV: paragraphs 2-3 has no hash; copy it from "
                "`sheets paragraphs`",
                id="no hash",
            ),
            pytest.param(
                " | paragraphs 3-2 @3f9a",
                "line 3: the reading Psalm 1:1 ESV: paragraphs 3-2 run backwards",
                id="backwards",
            ),
            pytest.param(
                " | paragraphs 0 @3f9a",
                "line 3: the reading Psalm 1:1 ESV: paragraphs are numbered from 1, not '0 @3f9a'",
                id="paragraph 0",
            ),
            pytest.param(
                " | paragraphs 2 @3f9",
                "line 3: the reading Psalm 1:1 ESV: the hash @3f9 is not four hexadecimal digits",
                id="short hash",
            ),
            pytest.param(
                " | paragraphs 2 @3f9g",
                "line 3: the reading Psalm 1:1 ESV: the hash @3f9g is not four hexadecimal digits",
                id="not hexadecimal",
            ),
            pytest.param(
                " | paragraphs two @3f9a",
                "line 3: the reading Psalm 1:1 ESV: paragraphs takes 4 or 4-6 and a hash, not "
                "'two @3f9a'",
                id="paragraphs in words",
            ),
            pytest.param(
                " | paragraphs " + chr(0x664) + " @3f9a",
                "line 3: the reading Psalm 1:1 ESV: paragraphs takes 4 or 4-6 and a hash, not "
                "'" + chr(0x664) + " @3f9a'",
                id="a digit of another script",
            ),
        ],
    )
    def test_faulty_reading(self, option: str, expected: str) -> None:
        """When a reading is faulty, parse_description should raise, naming the reading.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(f"reading Psalm 1:1 ESV{option}", "readings-from: Lorem.docx")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (expected,)

    def test_reading_with_no_translation(self) -> None:
        """When a reading has one word, parse_description should ask for a translation.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("item Benediction | reading Psalm | text: Lorem.")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (
            "line 3: the reading 'Psalm' needs a reference and then a translation "
            "(Psalm 1:1-2 ESV)",
        )

    @pytest.mark.parametrize(
        ("written", "expected"),
        [
            pytest.param("esv", "ESV", id="lower case"),
            pytest.param("Nasb1995", "NASB1995", id="mixed case with digits"),
            pytest.param("CSB", "CSB", id="the rules document's example"),
        ],
    )
    def test_reading_with_a_translation_code(self, written: str, expected: str) -> None:
        """When a reading ends with a known code, parse_description should keep it in capitals.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(f"reading Psalm 1:1-2 {written} | text: Lorem.")

        # Act
        service = parse_description(text)

        # Assert
        assert service.items[1] == ServiceSection(
            line=3,
            heading="Reading",
            reading=Reading("Psalm 1:1-2", expected, text="Lorem."),
        )

    @pytest.mark.parametrize(
        "written",
        [
            pytest.param("Psalm 1:1-2 Lorem", id="an unknown last word"),
            pytest.param("Psalm 1:1-2", id="no translation at all"),
        ],
    )
    def test_reading_with_no_translation_code(self, written: str) -> None:
        """When a reading does not end with a known code, parse_description should ask for one.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(f"item Benediction | reading {written} | text: Lorem.")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (
            f"line 3: the reading {written!r} must end with a translation code, such as ESV "
            "or CSB (Psalm 1:1-2 ESV)",
        )

    def test_paragraphs_with_no_readings_from(self) -> None:
        """When paragraphs are used with no notes file, parse_description should raise.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("reading Psalm 1:1 ESV | paragraphs 4 @3f9a")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (
            "line 3: the reading Psalm 1:1 ESV uses paragraphs, but there is no readings-from: "
            "line",
        )

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param(
                "song Lorem | key G\n",
                "the description has no date: line (date: 2026-01-04)",
                id="no date",
            ),
            pytest.param(
                "date: 2026-02-30\nsong Lorem | key G\n",
                "line 1: date: takes a date written 2026-01-04, not '2026-02-30'",
                id="no such day",
            ),
            pytest.param(
                "date: 1-4-26\nsong Lorem | key G\n",
                "line 1: date: takes a date written 2026-01-04, not '1-4-26'",
                id="the file-name form",
            ),
            pytest.param(
                "date: 2026-01-04\nitem Prayer\n",
                "the description lists no songs",
                id="no songs",
            ),
            pytest.param(
                "date:\nsong Lorem | key G\n",
                "line 1: date: has no value",
                id="empty date",
            ),
            pytest.param(
                "date: 2026-01-04\nlyrics-file:\nsong Lorem | key G\n",
                "line 2: lyrics-file: has no value",
                id="empty lyrics-file",
            ),
        ],
    )
    def test_faulty_whole(self, text: str, expected: str) -> None:
        """When the whole description is faulty, parse_description should say what is wrong.

        Each fault is reported once: an empty date: line is not also a missing one.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange & Act
        problems = problems_of(text)

        # Assert
        assert problems == (expected,)

    def test_every_fault_is_reported(self) -> None:
        """When several lines are faulty, parse_description should report each one.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("song Ipsum", "reading Psalm 1 ESV", "song Dolor | key X")

        # Act
        problems = problems_of(text)

        # Assert
        assert [problem.split(":")[0] for problem in problems] == ["line 3", "line 4", "line 5"]


class TestReadDescription:
    """Tests of :func:`songsheets.service.description.read_description`."""

    def test_reads_a_file_with_a_byte_order_mark(self, tmp_path: Path) -> None:
        """When the file starts with a byte order mark, read_description should read past it.

        Function under test: :func:`songsheets.service.description.read_description`
        """
        # Arrange
        path = tmp_path / "service.txt"
        path.write_bytes(b"\xef\xbb\xbf" + FIVE_SONGS.encode())

        # Act
        service = read_description(path)

        # Assert
        assert len(service.songs) == 5

    def test_names_the_file_in_each_problem(self, tmp_path: Path) -> None:
        """When the file has faults, read_description should start each problem with its name.

        Function under test: :func:`songsheets.service.description.read_description`
        """
        # Arrange
        path = tmp_path / "service.txt"
        path.write_text("date: 2026-01-04\nsong Lorem\n", encoding="utf-8")

        # Act
        with pytest.raises(ServiceError) as caught:
            read_description(path)

        # Assert
        assert caught.value.problems == (
            "service.txt: line 2: song has no key option (key D, or key D,E for a key change)",
        )

    def test_not_utf8(self, tmp_path: Path) -> None:
        """When the file is not UTF-8, read_description should say so, naming the file.

        Function under test: :func:`songsheets.service.description.read_description`
        """
        # Arrange
        path = tmp_path / "service.txt"
        path.write_bytes(b"date: 2026-01-04\nsong L\xf6rem | key G\n")

        # Act & Assert
        with pytest.raises(ServiceError, match=r"^service\.txt: not UTF-8 text$"):
            read_description(path)
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_service_description.py -q --no-testmon
```

Expected: a collection error,
`ModuleNotFoundError: No module named 'songsheets.service.description'`.

- [x] **Step 3: Write the implementation**

Create `src/songsheets/service/description.py`:

```python
"""Read a service description into a :class:`~songsheets.service.model.Service` (section 4.4).

Each line is a kind (``date:``, ``readings-from:``, ``song``, ``item``, ``reading``,
``lyrics-file:``), then its value, then options separated by `` | ``. Blank lines are
ignored. Every fault in the text is collected and reported together, each naming its line.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from songsheets.chords import ChordError, check_key
from songsheets.service.model import (
    Paragraphs,
    Reading,
    Service,
    ServiceError,
    ServiceSection,
    SongEntry,
)

_HEADERS = ("date:", "readings-from:", "lyrics-file:")
_KINDS = ("song", "item", "reading")
_COLON_OPTIONS = ("note:", "chart:", "text:")
_SONG_OPTIONS = ("key", "arrangement", "capo", "note:", "chart:", "skip", "hymnal")
_ITEM_OPTIONS = ("note:", "reading", "paragraphs", "text:", "lyrics-heading")
_READING_OPTIONS = ("paragraphs", "text:", "lyrics-heading")
_SEPARATOR = " | "
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
# [0-9], not \d: \d also matches other scripts' digits, which the paragraphs plan's
# notes.parse_range refuses, so both read a range by one rule.
_PARAGRAPHS = re.compile(r"(?P<first>[0-9]+)(?:-(?P<last>[0-9]+))?(?:\s+@(?P<hash>\S*))?")
_HASH = re.compile(r"[0-9a-fA-F]{4}")
_SKIP_LAST = re.compile(r"skip last (?P<count>\d+) songs?")
_CAPO_WORD = re.compile(r"\bcapo\b\s*(?P<count>\d+)?", re.IGNORECASE)
_LOWEST_CAPO, _HIGHEST_CAPO = 1, 11
_TRANSLATIONS = (
    "ESV",
    "CSB",
    "HCSB",
    "NIV",
    "NKJV",
    "KJV",
    "NASB",
    "NASB1995",
    "LSB",
    "NLT",
    "NET",
    "NRSV",
    "NRSVUE",
    "RSV",
    "AMP",
    "CEV",
    "GNT",
    "MSG",
    "ASV",
    "WEB",
)
"""The translation codes a reading may end with, in capitals; matched in any letter case."""


@dataclass
class _Reader:
    """The state of one pass over a description's lines."""

    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    headers: dict[str, tuple[int, str]] = field(default_factory=dict)
    items: list[SongEntry | ServiceSection] = field(default_factory=list)
    song_count: int = 0

    def fail(self, number: int, message: str) -> None:
        """Record a fault on line ``number``."""
        self.problems.append(f"line {number}: {message}")


def parse_description(text: str) -> Service:
    """Read a service description's text.

    Raises:
        ServiceError: The text has one or more faults; each is listed with its line number.

    """
    reader = _Reader()
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        header = next((name for name in _HEADERS if line.startswith(name)), None)
        if header is not None:
            _header(reader, number, header, line[len(header) :].strip())
            continue
        kind, _, rest = line.partition(" ")
        if kind not in _KINDS:
            reader.fail(
                number,
                f"{kind!r} is not a kind of line; a line starts with date:, readings-from:, "
                "song, item, reading or lyrics-file:",
            )
            continue
        parts = [part.strip() for part in rest.split(_SEPARATOR)]
        if kind == "song":
            _song(reader, number, parts)
        else:
            _section(reader, number, kind, parts)
    return _finish(reader)


def read_description(path: Path) -> Service:
    """Read a service description file: UTF-8, with or without a byte order mark.

    Raises:
        ServiceError: The file is not UTF-8 or has faults; each problem starts with the
            file's name.
        OSError: The file cannot be opened or read.

    """
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as error:
        raise ServiceError((f"{path.name}: not UTF-8 text",)) from error
    try:
        return parse_description(text)
    except ServiceError as error:
        raise ServiceError(
            tuple(f"{path.name}: {problem}" for problem in error.problems)
        ) from error


def _header(reader: _Reader, number: int, name: str, value: str) -> None:
    """Record a ``date:``, ``readings-from:`` or ``lyrics-file:`` line."""
    if name in reader.headers:
        reader.fail(number, f"a second {name} line; the first is line {reader.headers[name][0]}")
        return
    # Kept even when empty, so the line is not also reported as missing.
    reader.headers[name] = (number, value)
    if not value:
        reader.fail(number, f"{name} has no value")


def _options(
    reader: _Reader, number: int, kind: str, parts: list[str], allowed: tuple[str, ...]
) -> dict[str, str] | None:
    """Return a line's options by name, or ``None`` after recording each fault in them."""
    options: dict[str, str] = {}
    ok = True
    for part in parts:
        colon = next((name for name in _COLON_OPTIONS if part.startswith(name)), None)
        if colon is not None:
            name, value = colon, part[len(colon) :].strip()
        else:
            name, _, value = part.partition(" ")
            value = value.strip()
        if name not in allowed:
            reader.fail(number, f"{kind} lines take {', '.join(allowed)}; not {part!r}")
            ok = False
        elif name in options:
            reader.fail(number, f"{name} is given twice")
            ok = False
        elif name == "lyrics-heading" and value:
            reader.fail(number, f"lyrics-heading takes no value, not {value!r}")
            ok = False
        elif name != "lyrics-heading" and not value:
            reader.fail(number, f"{name} has no value")
            ok = False
        else:
            options[name] = value
    return options if ok else None


def _song(reader: _Reader, number: int, parts: list[str]) -> None:
    """Record a ``song`` line; it is counted as a song even when it is faulty."""
    reader.song_count += 1
    name, *rest = parts
    if not name:
        reader.fail(number, "song has no song name")
        return
    options = _options(reader, number, "song", rest, _SONG_OPTIONS)
    if options is None:
        return
    before = len(reader.problems)
    keys = _keys(reader, number, options.get("key"))
    capo = _capo(reader, number, options.get("capo"))
    hymnal = options.get("hymnal")
    if hymnal is not None and not hymnal.isdecimal():
        reader.fail(number, f"hymnal takes a number, not {hymnal!r}")
    skip = tuple(part.strip() for part in options.get("skip", "").split(",") if part.strip())
    if "skip" in options and len(skip) != len(options["skip"].split(",")):
        reader.fail(number, f"skip {options['skip']!r} has an empty section name")
    if len(reader.problems) > before:
        return
    note = options.get("note:")
    if note is not None and (match := _CAPO_WORD.search(note)) is not None:
        count = match.group("count") or "N"
        reader.warnings.append(
            f"line {number}: {name}: the note {note!r} is printed as written and leaves the "
            f"key alone; the option `capo {count}` is what changes the chart"
        )
    reader.items.append(
        SongEntry(
            line=number,
            number=reader.song_count,
            name=name,
            keys=keys,
            arrangement=options.get("arrangement"),
            capo=capo,
            note=note,
            chart=options.get("chart:"),
            skip=skip,
            hymnal=hymnal,
        )
    )


def _keys(reader: _Reader, number: int, value: str | None) -> tuple[str, ...]:
    """Return the keys of a ``key`` option, recording a fault for a missing or wrong one."""
    if value is None:
        reader.fail(number, "song has no key option (key D, or key D,E for a key change)")
        return ()
    keys = tuple(part.strip() for part in value.split(","))
    if len(keys) > 2:
        reader.fail(number, f"key takes one key or two, not {value!r}")
        return ()
    for key in keys:
        try:
            check_key(key)
        except ChordError as error:
            reader.fail(number, f"key: {error}")
    return keys


def _capo(reader: _Reader, number: int, value: str | None) -> int | None:
    """Return a ``capo`` option's fret, recording a fault for one that is not 1 to 11."""
    if value is None:
        return None
    if not value.isdecimal() or not _LOWEST_CAPO <= int(value) <= _HIGHEST_CAPO:
        reader.fail(
            number, f"capo takes a fret from {_LOWEST_CAPO} to {_HIGHEST_CAPO}, not {value!r}"
        )
        return None
    return int(value)


def _section(reader: _Reader, number: int, kind: str, parts: list[str]) -> None:
    """Record an ``item`` line or a bare ``reading`` line."""
    value, *rest = parts
    if not value:
        reader.fail(number, f"{kind} has no {'heading' if kind == 'item' else 'reference'}")
        return
    allowed = _ITEM_OPTIONS if kind == "item" else _READING_OPTIONS
    options = _options(reader, number, kind, rest, allowed)
    if options is None:
        return
    heading = value if kind == "item" else "Reading"
    written = options.get("reading") if kind == "item" else value
    if written is None:
        for name in ("paragraphs", "text:"):
            if name in options:
                reader.fail(number, f"{name} needs a reading on the same line")
        reading = None
    else:
        reading = _reading(reader, number, written, options)
        if reading is None:
            return
    reader.items.append(
        ServiceSection(
            line=number,
            heading=heading,
            note=options.get("note:"),
            reading=reading,
            lyrics_heading="lyrics-heading" in options,
        )
    )


def _reading(reader: _Reader, number: int, written: str, options: dict[str, str]) -> Reading | None:
    """Return the reading a line describes, or ``None`` after recording its faults."""
    reference, _, translation = written.rpartition(" ")
    if not reference:
        reader.fail(
            number,
            f"the reading {written!r} needs a reference and then a translation (Psalm 1:1-2 ESV)",
        )
        return None
    translation = translation.upper()
    if translation not in _TRANSLATIONS:
        reader.fail(
            number,
            f"the reading {written!r} must end with a translation code, such as ESV or CSB "
            "(Psalm 1:1-2 ESV)",
        )
        return None
    name = f"the reading {written}"
    given = options.get("paragraphs"), options.get("text:")
    if given == (None, None):
        reader.fail(number, f"{name} has neither paragraphs nor text:")
        return None
    if None not in given:
        reader.fail(number, f"{name} has both paragraphs and text:; give one")
        return None
    paragraphs = None
    if given[0] is not None:
        paragraphs = _paragraphs(reader, number, name, given[0])
        if paragraphs is None:
            return None
    return Reading(reference, translation, paragraphs=paragraphs, text=given[1])


def _paragraphs(reader: _Reader, number: int, name: str, value: str) -> Paragraphs | None:
    """Return a ``paragraphs`` option, or ``None`` after recording its fault."""
    match = _PARAGRAPHS.fullmatch(value)
    if match is None:
        reader.fail(number, f"{name}: paragraphs takes 4 or 4-6 and a hash, not {value!r}")
        return None
    first = int(match.group("first"))
    last = int(match.group("last") or first)
    digest = match.group("hash")
    if first < 1:
        reader.fail(number, f"{name}: paragraphs are numbered from 1, not {value!r}")
    elif last < first:
        reader.fail(number, f"{name}: paragraphs {first}-{last} run backwards")
    elif digest is None:
        reader.fail(
            number, f"{name}: paragraphs {value} has no hash; copy it from `sheets paragraphs`"
        )
    elif _HASH.fullmatch(digest) is None:
        reader.fail(number, f"{name}: the hash @{digest} is not four hexadecimal digits")
    else:
        return Paragraphs(first, last, digest.lower())
    return None


def _finish(reader: _Reader) -> Service:
    """Check the description as a whole and return it, or raise every fault found."""
    day = _date(reader)
    lyrics_file, skip_last = _lyrics_file(reader)
    if reader.song_count == 0:
        reader.problems.append("the description lists no songs")
    readings_from = reader.headers.get("readings-from:")
    if readings_from is None:
        for item in reader.items:
            if isinstance(item, ServiceSection) and item.reading and item.reading.paragraphs:
                reader.fail(
                    item.line,
                    f"the reading {item.reading.name} uses paragraphs, but there is no "
                    "readings-from: line",
                )
    if reader.problems or day is None:
        raise ServiceError(tuple(reader.problems))
    return Service(
        date=day,
        items=tuple(reader.items),
        readings_from=None if readings_from is None else readings_from[1],
        lyrics_file=lyrics_file,
        skip_last=skip_last,
        warnings=tuple(reader.warnings),
    )


def _date(reader: _Reader) -> date | None:
    """Return the ``date:`` line's date, or ``None`` after recording its fault."""
    if "date:" not in reader.headers:
        reader.problems.append("the description has no date: line (date: 2026-01-04)")
        return None
    number, value = reader.headers["date:"]
    if not value:
        return None  # already reported as having no value
    if _DATE.fullmatch(value) is not None:
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    reader.fail(number, f"date: takes a date written 2026-01-04, not {value!r}")
    return None


def _lyrics_file(reader: _Reader) -> tuple[bool, int]:
    """Return the ``lyrics-file:`` line as (a lyrics file is made, songs left off the end)."""
    if "lyrics-file:" not in reader.headers:
        return True, 0
    number, value = reader.headers["lyrics-file:"]
    if not value:
        return True, 0  # already reported as having no value
    if value == "none":
        return False, 0
    match = _SKIP_LAST.fullmatch(value)
    if match is None:
        reader.fail(number, f"lyrics-file: takes none or skip last N songs, not {value!r}")
        return True, 0
    count = int(match.group("count"))
    if not 1 <= count <= reader.song_count:
        reader.fail(
            number,
            f"lyrics-file: skip last N songs takes N from 1 to {reader.song_count}, the number "
            f"of songs; not {count}",
        )
        return True, 0
    return True, count
```

- [x] **Step 4: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_service_description.py -q --no-testmon
uv run ruff check src/songsheets/service tests/unit/test_service_description.py
uv run ruff format --check src/songsheets/service tests/unit/test_service_description.py
uv run mypy
```

Expected: `57 passed`; ruff `All checks passed!` and
`4 files already formatted`; mypy `Success: no issues found`.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/service/description.py tests/unit/test_service_description.py
```

```bash
git commit -m "feat(service): read a service description"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`91cc327`):** diverged — after review, numbers (date, capo, hymnal, skip last) take ASCII digits only, lines split on line feeds only (not `splitlines`), a leading byte order mark is dropped in `parse_description`, and an empty option (`song Lorem |`, `| |`) is the fault `an empty option after |`; 67 tests, not 57; reason: per-task review Minor findings, fixed under the rule to fix Minors too. Later, after the deep review: a fault message shows at most an option's name, or two words of a value (a reading is named by its reference's first two words and its code) (`bca0e6c`); a line ends at CRLF, CR or LF, and a line holding a control character other than tab (Unicode category Cc: form feed, vertical tab, null, delete, U+0085 and the rest; not U+2028) is the fault `holds a control character`, naming no text (`695ab66`); a line with options and no name (`song | key D`) is the fault `has no song name` or `has no heading`, faults are listed in line order with line-less ones last, and a double space before the translation code is dropped from the reference (`7c68aaa`); reason: deep review Important 1, Important 2, Minor 2, 3 and 4. A reading's reference is printed in full in faults (white space collapsed, clipped past 60 characters), and a glued option shows only its name (`txt:`) (`d2ad671`); reason: re-review of the deep review fixes, 2026-12-09.

### Task 3: Finding song folders, song sources and charts

Spec section 4.3 ("`<song>` is a song folder's name, matched in full..."), decision D26
(mashups) and the lookup rows of table 12.4. A song folder sits directly in the Songs folder,
directly in a container folder (`Christmas songs`, `Psalms`), or, for a mashup, directly in
another song folder. A container folder is never a song; a folder whose name starts with
`__` is never one, nor a version subfolder, a never-read folder, or a mashup inside a mashup.
`build` will use the same lookup, so these functions take no service data.

Rows covered: a name that matches no folder, and one that matches two (both listed); `Lorem`
and `Lorem (Ipsum)` are two songs; `build Psalms` and `build "Christmas songs"` are "no such
song"; a `mashup-` folder inside its song folder and directly inside a container; a folder
inside a mashup folder is no song; one mashup name in two song folders lists both; `LOREM
IPSUM` finds `Lorem Ipsum`; `Lorem, Ipsum`, `Lorem's Ipsum` and an accented name; a song
with no source ("no song source; import one first"); `--arrangement blues` finds the file
holding `{x_arrangement: blues}` whatever its name, and with no such file lists the
arrangements found; `chart: alt. 2` finds `- C alt. 2.docx`.

**Files:**

- Create: `src/songsheets/service/songs.py`, `tests/service_tree.py`
- Test: `tests/unit/test_service_songs.py` (create)

**Interfaces:**

- Consumes: `songsheets.profile.CONTAINER_FOLDERS`, `MASHUP_PREFIX`, `NEVER_READ_FOLDERS`;
  `songsheets.chordpro.read_file(path: Path) -> Song` and `ChordProError`.
- Produces, in `songsheets.service.songs`:
  - `class SongLookupError(ValueError)`
  - `def song_folders(songs_root: Path, *, mashups: bool = True) -> Iterator[Path]`
  - `def find_song_folder(songs_root: Path, name: str) -> Path`
  - `def song_source(folder: Path, arrangement: str | None = None) -> Path`
  - `def find_variant_chart(folder: Path, variant: str) -> Path`
- Produces, in `tests/service_tree.py` (for Task 5's tests too):
  `SONG_FOLDERS: tuple[str, ...]`, `OTHER_FOLDERS: tuple[str, ...]`,
  `def write_source(folder: Path, name: str | None = None, arrangement: str | None = None) -> Path`,
  `def make_songs_tree(root: Path) -> Path` (returns `root / "Songs"`).

- [x] **Step 1: Write the test tree and the failing tests**

Create `tests/service_tree.py`:

```python
"""A small Songs folder of Lorem Ipsum song folders, for the service tests.

Every song folder gets its song source, ``<folder name>.cho``, holding only a title. The
tree has one folder of each kind the song lookup must tell apart (design section 4.3).
"""

from __future__ import annotations

from pathlib import Path

SONG_FOLDERS = (
    "Lorem Ipsum",
    "Lorem",
    "Lorem (Ipsum)",
    "Lorem, Ipsum",
    "Lorem's Ipsum (Dolor)",
    "L" + chr(0xF6) + "rem (Ipsum)",
    "Twice",
    "Dolor Sit",
    "Dolor Sit/mashup- Lorem + Ipsum",
    "Christmas songs/Amet Consectetur",
    "Christmas songs/mashup- Lorem + Dolor",
    "Psalms/Psalm 1 Lorem",
    "Psalms/Twice",
)
"""Song folders, relative to the Songs folder; each gets its song source."""

OTHER_FOLDERS = (
    "Dolor Sit/Lorem version",
    "Dolor Sit/_backups",
    "Dolor Sit/mashup- Lorem + Ipsum/mashup- Inner",
    "Christmas songs/mashup- Lorem + Dolor/mashup- Deeper",
    "Christmas songs/__Old",
    "__About, Other/Template",
    "__About, Other/Sed Do",
)
"""Folders that are not song folders: a version subfolder, a never-read folder, a mashup
inside a mashup (one inside a song folder's mashup, one inside a mashup that sits directly
in a container), and folders whose names start with ``__``."""


def write_source(folder: Path, name: str | None = None, arrangement: str | None = None) -> Path:
    """Write a Lorem song source in ``folder``, named ``<name or folder name>.cho``."""
    lines = [f"{{title: {folder.name}}}"]
    if arrangement is not None:
        lines.append(f"{{x_arrangement: {arrangement}}}")
    path = folder / f"{name or folder.name}.cho"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def make_songs_tree(root: Path) -> Path:
    """Make the Songs folder under ``root`` and return its path."""
    songs = root / "Songs"
    for relative in SONG_FOLDERS:
        folder = songs / relative
        folder.mkdir(parents=True)
        write_source(folder)
    for relative in OTHER_FOLDERS:
        (songs / relative).mkdir(parents=True)
    return songs
```

Create `tests/unit/test_service_songs.py`:

```python
"""Unit tests for songsheets.service.songs (design section 4.3, test table 12.4).

The Songs folder is the Lorem Ipsum tree of ``tests/service_tree.py``, made in a temporary
folder for each test.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from songsheets.service.songs import (
    SongLookupError,
    find_song_folder,
    find_variant_chart,
    song_folders,
    song_source,
)
from tests.service_tree import SONG_FOLDERS, make_songs_tree, write_source


@pytest.fixture
def songs(tmp_path: Path) -> Path:
    """Return a fresh Lorem Ipsum Songs folder."""
    return make_songs_tree(tmp_path)


class TestSongFolders:
    """Tests of :func:`songsheets.service.songs.song_folders`."""

    def test_every_song_folder_and_nothing_else(self, songs: Path) -> None:
        """When the tree is walked, song_folders should yield each song folder once.

        Container folders, ``__`` folders, version and never-read subfolders and a mashup
        inside a mashup are not song folders.

        Function under test: :func:`songsheets.service.songs.song_folders`
        """
        # Arrange & Act
        found = {folder.relative_to(songs).as_posix() for folder in song_folders(songs)}

        # Assert
        assert found == set(SONG_FOLDERS)

    def test_without_mashups(self, songs: Path) -> None:
        """When mashups are not wanted, song_folders should leave out mashups in song folders.

        A mashup directly in a container folder is still yielded: it is a song folder there.

        Function under test: :func:`songsheets.service.songs.song_folders`
        """
        # Arrange & Act
        found = {
            folder.relative_to(songs).as_posix() for folder in song_folders(songs, mashups=False)
        }

        # Assert
        assert found == set(SONG_FOLDERS) - {"Dolor Sit/mashup- Lorem + Ipsum"}


class TestFindSongFolder:
    """Tests of :func:`songsheets.service.songs.find_song_folder`."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            pytest.param("Lorem Ipsum", "Lorem Ipsum", id="exact name"),
            pytest.param("LOREM IPSUM", "Lorem Ipsum", id="letter case ignored"),
            pytest.param("Lorem", "Lorem", id="never the folder with parentheses"),
            pytest.param("Lorem (Ipsum)", "Lorem (Ipsum)", id="the folder with parentheses"),
            pytest.param("Lorem, Ipsum", "Lorem, Ipsum", id="a comma"),
            pytest.param("Lorem's Ipsum (Dolor)", "Lorem's Ipsum (Dolor)", id="an apostrophe"),
            pytest.param(
                "L" + chr(0xF6) + "rem (Ipsum)", "L" + chr(0xF6) + "rem (Ipsum)", id="an accent"
            ),
            pytest.param(
                "Lo" + chr(0x308) + "rem (ipsum)",
                "L" + chr(0xF6) + "rem (Ipsum)",
                id="an accent typed as two characters",
            ),
            pytest.param("Amet Consectetur", "Christmas songs/Amet Consectetur", id="container"),
            pytest.param("Psalm 1 Lorem", "Psalms/Psalm 1 Lorem", id="the other container"),
            pytest.param(
                "mashup- Lorem + Ipsum",
                "Dolor Sit/mashup- Lorem + Ipsum",
                id="a mashup inside its song folder",
            ),
            pytest.param(
                "MASHUP- lorem + ipsum",
                "Dolor Sit/mashup- Lorem + Ipsum",
                id="a mashup in any letter case",
            ),
            pytest.param(
                "mashup- Lorem + Dolor",
                "Christmas songs/mashup- Lorem + Dolor",
                id="a mashup directly in a container",
            ),
        ],
    )
    def test_finds(self, songs: Path, name: str, expected: str) -> None:
        """When a song folder has the name, find_song_folder should return it.

        Function under test: :func:`songsheets.service.songs.find_song_folder`
        """
        # Arrange & Act
        folder = find_song_folder(songs, name)

        # Assert
        assert folder == songs / expected

    @pytest.mark.parametrize(
        "name",
        [
            pytest.param("Psalms", id="a container folder"),
            pytest.param("Christmas songs", id="the other container folder"),
            pytest.param("Lorem version", id="a version subfolder"),
            pytest.param("_backups", id="a never-read folder"),
            pytest.param("mashup- Inner", id="a mashup inside a mashup"),
            pytest.param("mashup- Deeper", id="a mashup inside a container's mashup"),
            pytest.param("Template", id="inside a __ folder"),
            pytest.param("Sed Do", id="another folder inside a __ folder"),
            pytest.param("__Old", id="a __ folder in a container"),
            pytest.param("Lorem Ipsum Dolor", id="no folder at all"),
            pytest.param("Lorem Ips", id="only the first words"),
        ],
    )
    def test_no_such_song(self, songs: Path, name: str) -> None:
        """When no song folder has the name, find_song_folder should raise, naming the song.

        Function under test: :func:`songsheets.service.songs.find_song_folder`
        """
        # Arrange & Act & Assert
        with pytest.raises(SongLookupError, match=rf"^no such song: '{re.escape(name)}'"):
            find_song_folder(songs, name)

    def test_two_places(self, songs: Path) -> None:
        """When two song folders have the name, find_song_folder should raise, listing both.

        Function under test: :func:`songsheets.service.songs.find_song_folder`
        """
        # Arrange & Act
        with pytest.raises(SongLookupError) as caught:
            find_song_folder(songs, "twice")

        # Assert
        assert str(caught.value) == ("the song 'twice' is in 2 places: Psalms\\Twice; Twice")

    def test_one_mashup_in_two_song_folders(self, songs: Path) -> None:
        """When two song folders hold a mashup of one name, find_song_folder should list both.

        Function under test: :func:`songsheets.service.songs.find_song_folder`
        """
        # Arrange
        (songs / "Lorem" / "mashup- Lorem + Ipsum").mkdir()

        # Act
        with pytest.raises(SongLookupError) as caught:
            find_song_folder(songs, "mashup- Lorem + Ipsum")

        # Assert
        assert str(caught.value) == (
            "the song 'mashup- Lorem + Ipsum' is in 2 places: "
            "Dolor Sit\\mashup- Lorem + Ipsum; Lorem\\mashup- Lorem + Ipsum"
        )

    def test_a_container_inside_a_container_is_a_song(self, tmp_path: Path) -> None:
        """When a container folder holds a folder named like a container, it is a song.

        Function under test: :func:`songsheets.service.songs.find_song_folder`
        """
        # Arrange
        songs = tmp_path / "Songs"
        (songs / "Christmas songs" / "Psalms").mkdir(parents=True)

        # Act
        folder = find_song_folder(songs, "Psalms")

        # Assert
        assert folder == songs / "Christmas songs" / "Psalms"


class TestSongSource:
    """Tests of :func:`songsheets.service.songs.song_source`."""

    def test_own_source(self, songs: Path) -> None:
        """When no arrangement is asked for, song_source should give ``<folder name>.cho``.

        Function under test: :func:`songsheets.service.songs.song_source`
        """
        # Arrange
        folder = songs / "Lorem"

        # Act
        source = song_source(folder)

        # Assert
        assert source == folder / "Lorem.cho"

    def test_no_source(self, songs: Path) -> None:
        """When the folder has no source, song_source should say to import one first.

        Function under test: :func:`songsheets.service.songs.song_source`
        """
        # Arrange
        folder = songs / "Lorem"
        (folder / "Lorem.cho").unlink()

        # Act & Assert
        with pytest.raises(SongLookupError, match=r"^Lorem: no song source; import one first$"):
            song_source(folder)

    @pytest.mark.parametrize(
        ("place", "asked"),
        [
            pytest.param(".", "blues", id="beside the source, any file name"),
            pytest.param("Lorem version", "Lorem version", id="in a version subfolder"),
            pytest.param(".", "BLUES", id="letter case ignored"),
        ],
    )
    def test_arrangement(self, songs: Path, place: str, asked: str) -> None:
        """When an arrangement is asked for, song_source should give the file that holds it.

        Function under test: :func:`songsheets.service.songs.song_source`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        written = asked if place != "." else "blues"
        expected = write_source(folder / place, name="Dolor Sit (lorem)", arrangement=written)

        # Act
        source = song_source(folder, asked)

        # Assert
        assert source == expected

    def test_arrangement_not_found(self, songs: Path) -> None:
        """When no source holds the arrangement, song_source should list the ones found.

        Sources in never-read and mashup subfolders are not looked at.

        Function under test: :func:`songsheets.service.songs.song_source`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_source(folder, name="Dolor Sit jazz", arrangement="jazz")
        write_source(folder / "_backups", name="Dolor Sit old", arrangement="blues")
        write_source(folder / "mashup- Lorem + Ipsum", name="other", arrangement="blues")

        # Act & Assert
        with pytest.raises(
            SongLookupError,
            match=r"^Dolor Sit: no source holds the arrangement 'blues'; arrangements found: "
            r"jazz$",
        ):
            song_source(folder, "blues")

    def test_arrangement_twice(self, songs: Path) -> None:
        """When two sources hold the arrangement, song_source should list both.

        Function under test: :func:`songsheets.service.songs.song_source`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_source(folder, name="Dolor Sit blues", arrangement="blues")
        write_source(folder / "Lorem version", name="Lorem version", arrangement="Blues")

        # Act & Assert
        with pytest.raises(SongLookupError, match=r"2 sources hold the arrangement 'blues'"):
            song_source(folder, "blues")

    def test_unreadable_source(self, songs: Path) -> None:
        """When a source read while looking is broken, song_source should name it.

        Function under test: :func:`songsheets.service.songs.song_source`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        (folder / "Dolor Sit broken.cho").write_text("{start_of_verse}\n", encoding="utf-8")

        # Act & Assert
        with pytest.raises(SongLookupError, match=r"^Dolor Sit: Dolor Sit broken\.cho: line 1"):
            song_source(folder, "blues")


class TestFindVariantChart:
    """Tests of :func:`songsheets.service.songs.find_variant_chart`."""

    @pytest.mark.parametrize(
        "file_name",
        [
            pytest.param("Lorem - C alt. 2.docx", id="after a space"),
            pytest.param("Lorem - C (alt. 2).docx", id="in parentheses"),
            pytest.param("Lorem - C ALT. 2.DOCX", id="letter case ignored"),
        ],
    )
    def test_finds(self, songs: Path, file_name: str) -> None:
        """When one chart carries the note, find_variant_chart should return it.

        Function under test: :func:`songsheets.service.songs.find_variant_chart`
        """
        # Arrange
        folder = songs / "Lorem"
        for name in (
            file_name,
            "Lorem - C.docx",
            "~$rem - C alt. 2.docx",
            "Lorem - C alt. 22.docx",
        ):
            (folder / name).write_bytes(b"")

        # Act
        chart = find_variant_chart(folder, "alt. 2")

        # Assert
        assert chart == folder / file_name

    def test_none(self, songs: Path) -> None:
        """When no chart carries the note, find_variant_chart should raise, naming it.

        Function under test: :func:`songsheets.service.songs.find_variant_chart`
        """
        # Arrange
        folder = songs / "Lorem"
        (folder / "Lorem - C.docx").write_bytes(b"")

        # Act & Assert
        with pytest.raises(SongLookupError, match=r"^Lorem: no chart's name carries the note"):
            find_variant_chart(folder, "alt. 2")

    def test_two(self, songs: Path) -> None:
        """When two charts carry the note, find_variant_chart should raise, listing both.

        Function under test: :func:`songsheets.service.songs.find_variant_chart`
        """
        # Arrange
        folder = songs / "Lorem"
        for name in ("Lorem - C alt. 2.docx", "Lorem - D alt. 2.docx"):
            (folder / name).write_bytes(b"")

        # Act & Assert
        with pytest.raises(
            SongLookupError,
            match=r"^Lorem: 2 charts carry the note 'alt\. 2': Lorem - C alt\. 2\.docx; "
            r"Lorem - D alt\. 2\.docx$",
        ):
            find_variant_chart(folder, "alt. 2")
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_service_songs.py -q --no-testmon
```

Expected: a collection error, `ModuleNotFoundError: No module named 'songsheets.service.songs'`.

- [x] **Step 3: Write the implementation**

Create `src/songsheets/service/songs.py`:

```python
"""Find a song's folder, its song source and an existing chart (design section 4.3).

A song is named by its folder, matched in full without regard to capital letters, never by
its first words and never with anything in parentheses removed. Song folders sit directly in
the Songs folder, directly in a container folder named in ``profile``, or, for a mashup,
directly in another song folder. Lookup goes by folder, never by file name.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterator
from pathlib import Path

from songsheets.chordpro import ChordProError, read_file
from songsheets.profile import CONTAINER_FOLDERS, MASHUP_PREFIX, NEVER_READ_FOLDERS

_HIDDEN_PREFIX = "__"
_SOURCE_SUFFIX = ".cho"
_CHART_SUFFIX = ".docx"
_WORD_TEMP_PREFIX = "~$"


class SongLookupError(ValueError):
    """A song, song source, arrangement or chart that cannot be found, or is found twice."""


def _fold(name: str) -> str:
    """Return ``name`` in the form names are compared in: composed accents, no letter case."""
    return unicodedata.normalize("NFC", name).casefold()


def _folders(parent: Path) -> list[Path]:
    """Return the folders directly in ``parent``, in name order."""
    return sorted(path for path in parent.iterdir() if path.is_dir())


def _is_mashup(folder: Path) -> bool:
    """Say whether a folder's name starts with the mashup prefix, in any letter case."""
    return _fold(folder.name).startswith(_fold(MASHUP_PREFIX))


def song_folders(songs_root: Path, *, mashups: bool = True) -> Iterator[Path]:
    """Yield every song folder under ``songs_root``.

    That is each folder directly in it, other than a container folder and a folder whose
    name starts with ``__``; each such folder directly in a container folder; and, when
    ``mashups`` is true, each mashup folder directly in one of those that is not itself a
    mashup (mashups do not nest).
    """
    containers = {_fold(name) for name in CONTAINER_FOLDERS}
    for top in _folders(songs_root):
        if top.name.startswith(_HIDDEN_PREFIX):
            continue
        inner = (
            [song for song in _folders(top) if not song.name.startswith(_HIDDEN_PREFIX)]
            if _fold(top.name) in containers
            else [top]
        )
        for song in inner:
            yield song
            if mashups and not _is_mashup(song):
                yield from (sub for sub in _folders(song) if _is_mashup(sub))


def find_song_folder(songs_root: Path, name: str) -> Path:
    """Return the song folder called ``name``, ignoring letter case.

    Mashup folders inside song folders are searched only for a name that starts with the
    mashup prefix, since only such a folder can match.

    Raises:
        SongLookupError: No song folder has that name, or two do (both are listed).

    """
    wanted = _fold(name)
    found = [
        folder
        for folder in song_folders(songs_root, mashups=wanted.startswith(_fold(MASHUP_PREFIX)))
        if _fold(folder.name) == wanted
    ]
    if not found:
        raise SongLookupError(f"no such song: {name!r} (no song folder has that name)")
    if len(found) > 1:
        places = "; ".join(str(folder.relative_to(songs_root)) for folder in found)
        raise SongLookupError(f"the song {name!r} is in {len(found)} places: {places}")
    return found[0]


def song_source(folder: Path, arrangement: str | None = None) -> Path:
    """Return a song folder's song source, or the one that holds ``arrangement``.

    Without ``arrangement`` that is ``<folder name>.cho`` in the folder. With it, the one
    ``.cho`` in the folder or in a version subfolder whose ``{x_arrangement}`` is that name,
    ignoring letter case, whatever the file is called.

    Raises:
        SongLookupError: There is no such source, two sources hold the arrangement, or a
            ``.cho`` read while looking cannot be read as a song source.

    """
    if arrangement is None:
        source = folder / f"{folder.name}{_SOURCE_SUFFIX}"
        if not source.is_file():
            raise SongLookupError(f"{folder.name}: no song source; import one first")
        return source
    found: dict[Path, str] = {}
    for path in _sources(folder):
        try:
            written = read_file(path).arrangement
        except ChordProError as error:
            raise SongLookupError(f"{folder.name}: {error}") from error
        if written is not None:
            found[path] = written
    matches = [path for path, name in found.items() if _fold(name) == _fold(arrangement)]
    if len(matches) == 1:
        return matches[0]
    if matches:
        files = "; ".join(str(path.relative_to(folder)) for path in matches)
        raise SongLookupError(
            f"{folder.name}: {len(matches)} sources hold the arrangement {arrangement!r}: {files}"
        )
    listed = ", ".join(sorted(set(found.values()))) or "none"
    raise SongLookupError(
        f"{folder.name}: no source holds the arrangement {arrangement!r}; "
        f"arrangements found: {listed}"
    )


def _sources(folder: Path) -> list[Path]:
    """Return the ``.cho`` files in a song folder and in its version subfolders."""
    never = {_fold(name) for name in NEVER_READ_FOLDERS}
    places = [folder] + [
        sub for sub in _folders(folder) if _fold(sub.name) not in never and not _is_mashup(sub)
    ]
    return [
        path
        for place in places
        for path in sorted(place.iterdir())
        if path.is_file() and path.suffix.lower() == _SOURCE_SUFFIX
    ]


def find_variant_chart(folder: Path, variant: str) -> Path:
    """Return the chart in ``folder`` whose name carries the variant note ``variant``.

    A chart carries it when its name, less ``.docx``, ends with a space and the note, or
    with the note in parentheses, ignoring letter case: ``alt. 2`` finds ``Lorem - C alt.
    2.docx`` and ``Lorem - C (alt. 2).docx``. Word's ``~$`` owner files are passed over.

    Raises:
        SongLookupError: No chart carries the note, or more than one does (all are listed).

    """
    note = _fold(variant)
    found = [
        path
        for path in sorted(folder.iterdir())
        if path.is_file()
        and path.suffix.lower() == _CHART_SUFFIX
        and not path.name.startswith(_WORD_TEMP_PREFIX)
        and (_fold(path.stem).endswith(f" {note}") or _fold(path.stem).endswith(f"({note})"))
    ]
    if not found:
        raise SongLookupError(f"{folder.name}: no chart's name carries the note {variant!r}")
    if len(found) > 1:
        names = "; ".join(path.name for path in found)
        raise SongLookupError(
            f"{folder.name}: {len(found)} charts carry the note {variant!r}: {names}"
        )
    return found[0]
```

- [x] **Step 4: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_service_songs.py -q --no-testmon
uv run ruff check src/songsheets/service tests/service_tree.py tests/unit/test_service_songs.py
uv run ruff format --check src/songsheets/service tests/service_tree.py tests/unit/test_service_songs.py
uv run mypy
uv run lint-imports
```

Expected: `42 passed`; ruff `All checks passed!` and `6 files already formatted`;
mypy `Success: no issues found`; `Contracts: 2 kept, 0 broken.` (`songs` imports `chordpro`
and `profile`, both lower layers).

- [x] **Step 5: Commit**

```bash
git add src/songsheets/service/songs.py tests/service_tree.py tests/unit/test_service_songs.py
```

```bash
git commit -m "feat(service): find song folders, sources and charts by exact name"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`eecd152`):** matches plan.

### Task 4: Song folder shortcuts

Spec sections 4.3 (a shortcut "is the same when it already points at the right song
folder"), 8 (shortcuts are made fresh, never copied) and 10 (`.lnk` files), and the rules
document 3A item 8 (`<order>-<song folder name> - Shortcut.lnk`). A shortcut is a Windows
Shell Link file (Microsoft's MS-SHLLINK format). `shortcut_bytes` writes a 76-byte header;
the target's shell item list, which it asks Windows for with `shell32.SHParseDisplayName`
(Windows opens a shortcut only when this list is there: the probe of 2026-12-08 found that a
shortcut without it reads back empty); a link-info block that holds the path as ANSI and as
UTF-16 text; and the four-byte end block. `read_shortcut_target` reads the path back from
the link-info block, for this module's shortcuts and for ones Windows made, and turns any
cut-short or malformed shortcut into a `ValueError` (it never loops past the end of the
bytes). `judge_shortcut` compares as Windows paths, so letter case does not count.

The layout `shortcut_bytes` writes (all numbers little-endian):

| Part | Bytes |
|---|---|
| Header | size `0x4C`; class id `00021401-0000-0000-C000-000000000046`; flags `0x83` (item list, link info, Unicode); attributes `0x10` (a folder); three zero times; size, icon 0; show `1` (normal); hot key and reserved 0 |
| Item list | its length (2 bytes), then the bytes `SHParseDisplayName` returns, `ILGetSize` long |
| Link info | header size `0x24`; flag `1` (a local path); a volume block (drive type from `GetDriveTypeW`, serial 0, empty label); the path in ANSI, an empty suffix; the path in UTF-16, an empty suffix |
| End | four zero bytes |

**Files:**

- Create: `src/songsheets/service/shortcuts.py`
- Test: `tests/unit/test_service_shortcuts.py` (create)

**Interfaces:**

- Consumes: nothing from earlier tasks.
- Produces, in `songsheets.service.shortcuts`:
  - `def shortcut_name(number: int, folder_name: str) -> str`
  - `def shortcut_bytes(target: Path) -> bytes` (raises `ValueError` for a path not on a
    drive letter, `OSError` for a folder Windows cannot find)
  - `def read_shortcut_target(data: bytes) -> str | None` (raises `ValueError` for bytes
    that are not a readable shortcut; `None` for one with no local path)
  - `class ShortcutState(enum.Enum)`: `MISSING`, `SAME`, `DIFFERENT`
  - `@dataclass(frozen=True) class ShortcutJudgment: state: ShortcutState;
    points_at: str | None = None`
  - `def judge_shortcut(path: Path, target: Path) -> ShortcutJudgment`

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_service_shortcuts.py`:

```python
"""Unit tests for songsheets.service.shortcuts (design sections 4.3 and 8, test table 12.4).

Windows only, like the module. A few tests ask Windows itself, through PowerShell's
``WScript.Shell``, where a shortcut points, so the bytes are checked against the real reader
and not only against this module's own.
"""

from __future__ import annotations

import os
import struct
import subprocess
from pathlib import Path

import pytest

from songsheets.service.shortcuts import (
    ShortcutJudgment,
    ShortcutState,
    judge_shortcut,
    read_shortcut_target,
    shortcut_bytes,
    shortcut_name,
)

_POWERSHELL_TIMEOUT_S = 60
_READ_TARGET = (
    "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
    "(New-Object -ComObject WScript.Shell).CreateShortcut($env:SONGSHEETS_LNK).TargetPath"
)
_MAKE_SHORTCUT = (
    "$link = (New-Object -ComObject WScript.Shell).CreateShortcut($env:SONGSHEETS_LNK); "
    "$link.TargetPath = $env:SONGSHEETS_TARGET; $link.Save()"
)


def powershell(script: str, **env: str) -> str:
    """Run ``script`` in Windows PowerShell with ``env`` added; return its output, trimmed."""
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        env={**os.environ, **env},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=True,
        timeout=_POWERSHELL_TIMEOUT_S,
    )
    return result.stdout.decode("utf-8").strip()


def folder(tmp_path: Path, relative: str) -> Path:
    """Make the folder ``relative`` under ``tmp_path`` and return it."""
    path = tmp_path / relative
    path.mkdir(parents=True)
    return path


class TestShortcutName:
    """Tests of :func:`songsheets.service.shortcuts.shortcut_name`."""

    @pytest.mark.parametrize(
        ("number", "folder_name", "expected"),
        [
            pytest.param(1, "Lorem Ipsum", "1-Lorem Ipsum - Shortcut.lnk", id="plain"),
            pytest.param(
                12, "Lorem's Ipsum (Dolor)", "12-Lorem's Ipsum (Dolor) - Shortcut.lnk", id="two"
            ),
        ],
    )
    def test_shortcut_name(self, number: int, folder_name: str, expected: str) -> None:
        """When a song is named, shortcut_name should give the rules document's form.

        Function under test: :func:`songsheets.service.shortcuts.shortcut_name`
        """
        # Arrange & Act
        name = shortcut_name(number, folder_name)

        # Assert
        assert name == expected


class TestShortcutBytes:
    """Tests of :func:`songsheets.service.shortcuts.shortcut_bytes`."""

    @pytest.mark.parametrize(
        "relative",
        [
            pytest.param("Songs/Lorem Ipsum", id="plain"),
            pytest.param("Songs/Christmas songs/Lorem, Ipsum", id="in a container"),
            pytest.param("Songs/Dolor/mashup- Lorem + Ipsum", id="a mashup"),
            pytest.param("Songs/L" + chr(0xF6) + "rem's Ipsum (Dolor)", id="an accent"),
        ],
    )
    def test_windows_reads_the_target(self, tmp_path: Path, relative: str) -> None:
        """When Windows reads the shortcut, it should find the folder it was made for.

        Function under test: :func:`songsheets.service.shortcuts.shortcut_bytes`
        """
        # Arrange
        target = folder(tmp_path, relative)
        link = tmp_path / "1-Lorem - Shortcut.lnk"

        # Act
        link.write_bytes(shortcut_bytes(target))

        # Assert
        assert powershell(_READ_TARGET, SONGSHEETS_LNK=str(link)) == str(target)

    def test_reads_back(self, tmp_path: Path) -> None:
        """When the bytes are read back, read_shortcut_target should give the folder.

        Function under test: :func:`songsheets.service.shortcuts.shortcut_bytes`
        """
        # Arrange
        target = folder(tmp_path, "Songs/L" + chr(0xF6) + "rem (Ipsum)")

        # Act
        data = shortcut_bytes(target)

        # Assert
        assert read_shortcut_target(data) == str(target)

    @pytest.mark.parametrize(
        "target",
        [
            pytest.param(Path("Songs/Lorem"), id="relative"),
            pytest.param(Path("//server/share/Lorem"), id="a network share"),
        ],
    )
    def test_refuses_a_path_not_on_a_drive(self, target: Path) -> None:
        """When the target is not on a drive letter, shortcut_bytes should refuse it.

        Function under test: :func:`songsheets.service.shortcuts.shortcut_bytes`
        """
        # Arrange & Act & Assert
        with pytest.raises(ValueError, match="needs a folder on a drive letter"):
            shortcut_bytes(target)

    def test_refuses_a_missing_folder(self, tmp_path: Path) -> None:
        """When the folder does not exist, shortcut_bytes should raise OSError.

        Function under test: :func:`songsheets.service.shortcuts.shortcut_bytes`
        """
        # Arrange & Act & Assert
        with pytest.raises(OSError, match="no folder to point a shortcut at"):
            shortcut_bytes(tmp_path / "Lorem")


class TestReadShortcutTarget:
    """Tests of :func:`songsheets.service.shortcuts.read_shortcut_target`."""

    @pytest.mark.parametrize(
        "relative",
        [
            pytest.param("Songs/Lorem Ipsum", id="plain"),
            pytest.param("Songs/L" + chr(0xF6) + "rem (Ipsum)", id="an accent"),
        ],
    )
    def test_a_shortcut_windows_made(self, tmp_path: Path, relative: str) -> None:
        """When Windows made the shortcut, read_shortcut_target should give its folder.

        Windows may write the path as ANSI text only, so the accented name checks that
        reading too.

        Function under test: :func:`songsheets.service.shortcuts.read_shortcut_target`
        """
        # Arrange
        target = folder(tmp_path, relative)
        link = tmp_path / "old.lnk"
        powershell(_MAKE_SHORTCUT, SONGSHEETS_LNK=str(link), SONGSHEETS_TARGET=str(target))

        # Act
        points_at = read_shortcut_target(link.read_bytes())

        # Assert
        assert points_at == str(target)

    def test_no_link_info(self) -> None:
        """When a shortcut holds no link-info block, read_shortcut_target should give None.

        Function under test: :func:`songsheets.service.shortcuts.read_shortcut_target`
        """
        # Arrange
        clsid = bytes.fromhex("0114020000000000C000000000000046")
        data = struct.pack("<I16sI", 0x4C, clsid, 0x80) + bytes(0x4C - 24)

        # Act
        points_at = read_shortcut_target(data)

        # Assert
        assert points_at is None

    @pytest.mark.parametrize(
        "data",
        [
            pytest.param(b"Lorem ipsum dolor sit amet", id="not a shortcut"),
            pytest.param(b"", id="empty"),
        ],
    )
    def test_not_a_shortcut(self, data: bytes) -> None:
        """When the bytes are not a shortcut, read_shortcut_target should raise ValueError.

        Function under test: :func:`songsheets.service.shortcuts.read_shortcut_target`
        """
        # Arrange & Act & Assert
        with pytest.raises(ValueError, match="not a"):
            read_shortcut_target(data)

    def test_cut_short(self, tmp_path: Path) -> None:
        """When a shortcut is cut short, read_shortcut_target should raise ValueError.

        Function under test: :func:`songsheets.service.shortcuts.read_shortcut_target`
        """
        # Arrange
        data = shortcut_bytes(folder(tmp_path, "Songs/Lorem"))

        # Act & Assert
        with pytest.raises(ValueError, match="not a readable shortcut"):
            read_shortcut_target(data[: len(data) - 40])


class TestJudgeShortcut:
    """Tests of :func:`songsheets.service.shortcuts.judge_shortcut`."""

    def test_missing(self, tmp_path: Path) -> None:
        """When there is no shortcut, judge_shortcut should say it is missing.

        Function under test: :func:`songsheets.service.shortcuts.judge_shortcut`
        """
        # Arrange
        target = folder(tmp_path, "Songs/Lorem")

        # Act
        judgment = judge_shortcut(tmp_path / "1-Lorem - Shortcut.lnk", target)

        # Assert
        assert judgment == ShortcutJudgment(ShortcutState.MISSING)

    def test_same_in_any_letter_case(self, tmp_path: Path) -> None:
        """When the shortcut points at the folder, judge_shortcut should say it is the same.

        Windows paths ignore letter case, so a shortcut made to ``lorem`` is the same.

        Function under test: :func:`songsheets.service.shortcuts.judge_shortcut`
        """
        # Arrange
        target = folder(tmp_path, "Songs/Lorem")
        link = tmp_path / "1-Lorem - Shortcut.lnk"
        link.write_bytes(shortcut_bytes(tmp_path / "Songs" / "lorem"))

        # Act
        judgment = judge_shortcut(link, target)

        # Assert
        assert judgment == ShortcutJudgment(ShortcutState.SAME)

    def test_points_elsewhere(self, tmp_path: Path) -> None:
        """When the shortcut points at another folder, judge_shortcut should say where.

        The other folder may no longer exist, like the 2019 shortcuts (design section 8).

        Function under test: :func:`songsheets.service.shortcuts.judge_shortcut`
        """
        # Arrange
        target = folder(tmp_path, "Songs/Lorem")
        old = folder(tmp_path, "Old Drive/Lorem")
        link = tmp_path / "1-Lorem - Shortcut.lnk"
        link.write_bytes(shortcut_bytes(old))
        old.rmdir()

        # Act
        judgment = judge_shortcut(link, target)

        # Assert
        assert judgment == ShortcutJudgment(ShortcutState.DIFFERENT, str(old))

    def test_unreadable(self, tmp_path: Path) -> None:
        """When the file is not a readable shortcut, judge_shortcut should say it differs.

        Function under test: :func:`songsheets.service.shortcuts.judge_shortcut`
        """
        # Arrange
        target = folder(tmp_path, "Songs/Lorem")
        link = tmp_path / "1-Lorem - Shortcut.lnk"
        link.write_bytes(b"Lorem ipsum")

        # Act
        judgment = judge_shortcut(link, target)

        # Assert
        assert judgment == ShortcutJudgment(ShortcutState.DIFFERENT)
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_service_shortcuts.py -q --no-testmon
```

Expected: a collection error,
`ModuleNotFoundError: No module named 'songsheets.service.shortcuts'`.

- [x] **Step 3: Write the implementation**

Create `src/songsheets/service/shortcuts.py`:

```python
"""Song folder shortcuts: Windows ``.lnk`` files, made fresh for each service.

A shortcut is built from its target folder alone, never copied from an older shortcut: the
2019 service shortcuts point at a folder that no longer exists (design section 8). The bytes
follow Microsoft's Shell Link format (MS-SHLLINK): a header, the target's shell item list
from Windows itself, and a link-info block that holds the path as text. Windows needs the
item list to open the shortcut; this module reads the path back from the link-info block.
Windows only (design section 10).
"""

from __future__ import annotations

import ctypes
import enum
import re
import struct
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

_DRIVE_LETTER = re.compile(r"[A-Za-z]:")
_HEADER_SIZE = 0x4C
_LINK_CLSID = bytes.fromhex("0114020000000000C000000000000046")
_HAS_ITEM_LIST = 0x01
_HAS_LINK_INFO = 0x02
_IS_UNICODE = 0x80
_DIRECTORY = 0x10
_SHOW_NORMAL = 1
_HEADER = struct.Struct("<I16sIIQQQIiIHHII")
_INFO_HEADER_SIZE = 0x24
_INFO_FIELDS = struct.Struct("<IIIIIIIII")
_LOCAL_BASE_PATH = 0x01
_VOLUME_LABEL_OFFSET = 0x10
_ANSI = "mbcs"
"""Windows' own ANSI code page, which the link-info block's non-Unicode path is written in."""


def shortcut_name(number: int, folder_name: str) -> str:
    """Return a song shortcut's file name: ``<number>-<song folder name> - Shortcut.lnk``.

    The form is the rules document's (3A item 8). ``folder_name`` is the folder's own
    spelling, not the service description's.
    """
    return f"{number}-{folder_name} - Shortcut.lnk"


def shortcut_bytes(target: Path) -> bytes:
    """Return the bytes of a shortcut that opens the folder ``target``.

    Raises:
        ValueError: ``target`` is not an absolute path on a drive letter (``C:\\...``).
        OSError: ``target`` is not a folder Windows can find.

    """
    path = PureWindowsPath(target)
    if not path.is_absolute() or _DRIVE_LETTER.fullmatch(path.drive) is None:
        raise ValueError(f"a shortcut needs a folder on a drive letter, not {str(target)!r}")
    if not Path(target).is_dir():
        raise OSError(f"no folder to point a shortcut at: {target}")
    text = str(path)
    items = _item_list(text)
    header = _HEADER.pack(
        _HEADER_SIZE,
        _LINK_CLSID,
        _HAS_ITEM_LIST | _HAS_LINK_INFO | _IS_UNICODE,
        _DIRECTORY,
        0,
        0,
        0,
        0,
        0,
        _SHOW_NORMAL,
        0,
        0,
        0,
        0,
    )
    terminal_block = struct.pack("<I", 0)
    return (
        header
        + struct.pack("<H", len(items))
        + items
        + _link_info(text, _drive_type(path.drive))
        + terminal_block
    )


def _link_info(target: str, drive_type: int) -> bytes:
    """Return the link-info block: the volume, then the path as ANSI and as UTF-16 text."""
    volume = struct.pack("<IIII", 0x11, drive_type, 0, _VOLUME_LABEL_OFFSET) + b"\0"
    ansi = target.encode(_ANSI, errors="replace") + b"\0"
    wide = target.encode("utf-16-le") + b"\0\0"
    volume_at = _INFO_HEADER_SIZE
    base_at = volume_at + len(volume)
    suffix_at = base_at + len(ansi)
    wide_base_at = suffix_at + 1
    wide_suffix_at = wide_base_at + len(wide)
    size = wide_suffix_at + 2
    fields = _INFO_FIELDS.pack(
        size,
        _INFO_HEADER_SIZE,
        _LOCAL_BASE_PATH,
        volume_at,
        base_at,
        0,
        suffix_at,
        wide_base_at,
        wide_suffix_at,
    )
    return fields + volume + ansi + b"\0" + wide + b"\0\0"


def _item_list(target: str) -> bytes:
    """Return Windows' shell item list for ``target``, as stored in a shortcut."""
    shell32 = ctypes.WinDLL("shell32")
    ole32 = ctypes.WinDLL("ole32")
    shell32.SHParseDisplayName.argtypes = [
        wintypes.LPCWSTR,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
        wintypes.ULONG,
        ctypes.POINTER(wintypes.ULONG),
    ]
    shell32.SHParseDisplayName.restype = ctypes.c_long
    shell32.ILGetSize.argtypes = [ctypes.c_void_p]
    shell32.ILGetSize.restype = wintypes.UINT
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    item_list = ctypes.c_void_p()
    result = shell32.SHParseDisplayName(target, None, ctypes.byref(item_list), 0, None)
    if result != 0 or not item_list.value:
        raise OSError(f"Windows could not find {target} (error {result & 0xFFFFFFFF:#010x})")
    try:
        return ctypes.string_at(item_list.value, shell32.ILGetSize(item_list))
    finally:
        ole32.CoTaskMemFree(item_list)


def _drive_type(drive: str) -> int:
    """Return Windows' drive type for ``C:`` and the like (3 is a fixed disk)."""
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetDriveTypeW.restype = wintypes.UINT
    return int(kernel32.GetDriveTypeW(f"{drive}\\"))


def read_shortcut_target(data: bytes) -> str | None:
    """Return the path a shortcut's link-info block points at.

    Works on shortcuts Windows made as well as on :func:`shortcut_bytes`'s. Returns ``None``
    for a shortcut that holds no local path (one to a network share, or one with no
    link-info block).

    Raises:
        ValueError: ``data`` is not a shortcut, or is cut short.

    """
    try:
        return _read_target(data)
    except (struct.error, IndexError, ValueError) as error:
        raise ValueError(f"not a readable shortcut: {error}") from error


def _read_target(data: bytes) -> str | None:
    """Do the work of :func:`read_shortcut_target`.

    May raise ``struct.error``, ``IndexError`` or ``ValueError``, which the caller turns into
    one ``ValueError``.
    """
    size, clsid, flags = struct.unpack_from("<I16sI", data, 0)
    if size != _HEADER_SIZE or clsid != _LINK_CLSID:
        raise ValueError("not a shortcut: the header is not a Shell Link header")
    at = _HEADER_SIZE
    if flags & _HAS_ITEM_LIST:
        (length,) = struct.unpack_from("<H", data, at)
        at += 2 + length
    if not flags & _HAS_LINK_INFO:
        return None
    info = data[at:]
    _, header_size, info_flags, _, base_at, _, suffix_at = struct.unpack_from("<7I", info, 0)
    if not info_flags & _LOCAL_BASE_PATH:
        return None
    if header_size >= _INFO_HEADER_SIZE:
        wide_base_at, wide_suffix_at = struct.unpack_from("<II", info, 28)
        return _wide_text(info, wide_base_at) + _wide_text(info, wide_suffix_at)
    return _ansi_text(info, base_at) + _ansi_text(info, suffix_at)


def _ansi_text(data: bytes, start: int) -> str:
    """Return the zero-ended ANSI text at ``start``; ``ValueError`` if it never ends."""
    end = data.index(b"\0", start)
    return data[start:end].decode(_ANSI, errors="replace")


def _wide_text(data: bytes, start: int) -> str:
    """Return the zero-ended UTF-16 text at ``start``; ``IndexError`` if it never ends."""
    for end in range(start, len(data) - 1, 2):
        if data[end : end + 2] == b"\0\0":
            return data[start:end].decode("utf-16-le")
    raise IndexError("the UTF-16 text runs past the end of the shortcut")


class ShortcutState(enum.Enum):
    """How a shortcut already in the service folder compares with the one to be made."""

    MISSING = "missing"
    SAME = "same"
    DIFFERENT = "different"


@dataclass(frozen=True)
class ShortcutJudgment:
    """A judged shortcut. ``points_at`` is where a different one points, when it can be read."""

    state: ShortcutState
    points_at: str | None = None


def judge_shortcut(path: Path, target: Path) -> ShortcutJudgment:
    """Judge the shortcut at ``path`` against one that would open ``target``.

    Missing when there is no file; the same when it points at ``target`` (Windows paths, so
    letter case does not count); otherwise different, with where it points if that can be
    read.
    """
    if not path.exists():
        return ShortcutJudgment(ShortcutState.MISSING)
    try:
        points_at = read_shortcut_target(path.read_bytes())
    except ValueError:
        return ShortcutJudgment(ShortcutState.DIFFERENT)
    if points_at is not None and PureWindowsPath(points_at) == PureWindowsPath(target):
        return ShortcutJudgment(ShortcutState.SAME)
    return ShortcutJudgment(ShortcutState.DIFFERENT, points_at)
```

- [x] **Step 4: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_service_shortcuts.py -q --no-testmon
uv run ruff check src/songsheets/service tests/unit/test_service_shortcuts.py
uv run ruff format --check src/songsheets/service tests/unit/test_service_shortcuts.py
uv run mypy
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness/test_pure_imports.py -q --no-testmon
```

Expected: `20 passed` (the tests that start PowerShell take about a second
each); ruff `All checks passed!` and `6 files already formatted`; mypy
`Success: no issues found`; the fitness tests pass (`ctypes`, `struct` and `enum` are
standard library).

- [x] **Step 5: Commit**

```bash
git add src/songsheets/service/shortcuts.py tests/unit/test_service_shortcuts.py
```

```bash
git commit -m "feat(service): make and read song folder shortcuts"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`6002a23`):** diverged — after review, `shortcut_bytes` raises `ValueError` for an item list of 64 KiB or more, `read_shortcut_target` falls back to the ANSI path when the wide-path offset is 0, `judge_shortcut` documents that it lets `OSError` propagate (unchanged behavior), and six tests were added (26, not 20); reason: per-task review Minor findings. Later, after the deep review: two reader tests added (the local-path flag cleared reads as no path; a header of the right size with the wrong class id is not a shortcut), the code is unchanged (`39cf7a6`); reason: deep review Minor 5.

### Task 5: Resolving a service, the combined file names and the planned shortcuts

Spec sections 4.3 and 4.4, decision D16, and the service rows of table 12.4. `resolve` joins
a `Service` to the Songs folder: each song's folder, its song source (or the arrangement's),
and the chart a `chart:` option names, plus the `readings-from` notes file in the service
folder. It reports every song, chart or notes file it cannot find together, each naming its
line, and nothing is written. `combined_file_names` gives the D16 names;
`planned_shortcuts` gives one shortcut per song, numbered in service order and named from
the song folder. Each opens the folder that holds the song source the service uses: the song
folder, or, for an arrangement whose source sits in a version subfolder, that subfolder (the
user's ruling of 2026-12-08; see "Design decisions this plan makes").

Rows covered: "`service`: one shortcut per song, numbered in order, each pointing at the
song's folder (nested folders included)", with an arrangement's version subfolder in place
of the song folder where the song's source sits there; "Lorem service naming a song that has no source:
stops and names the song"; "`readings-from:` naming a file that is not there: stops and names
the file"; "Lorem service with `date: 2026-01-04`: `1-4-26 chords.docx` and
`1-4-26 chords (large print).docx`"; the service halves of the mashup and letter-case rows.

**Files:**

- Create: `src/songsheets/service/resolve.py`
- Test: `tests/unit/test_service_resolve.py` (create)

**Interfaces:**

- Consumes: Task 1's `Service`, `ServiceError`, `ServiceSection`, `SongEntry`; Task 2's
  `parse_description` (tests only); Task 3's `SongLookupError`, `find_song_folder`,
  `song_source`, `find_variant_chart` and `tests/service_tree.py`; Task 4's `shortcut_name`.
- Produces, in `songsheets.service.resolve`:
  - `@dataclass(frozen=True) class ResolvedSong: entry: SongEntry; folder: Path;
    source: Path; chart: Path | None = None`
  - `@dataclass(frozen=True) class ResolvedService: service: Service; folder: Path;
    readings_from: Path | None; items: tuple[ResolvedSong | ServiceSection, ...]`, with
    properties `songs` and `lyrics_songs -> tuple[ResolvedSong, ...]`
  - `def resolve(service: Service, songs_root: Path, service_folder: Path) -> ResolvedService`
    (raises `ServiceError`)
  - `@dataclass(frozen=True) class CombinedNames: chords: str; large_print: str; lyrics: str`
  - `def combined_file_names(day: datetime.date) -> CombinedNames`
  - `@dataclass(frozen=True) class PlannedShortcut: path: Path; target: Path` (`target` is
    the song folder, or the version subfolder that holds an arrangement's source)
  - `def planned_shortcuts(resolved: ResolvedService) -> tuple[PlannedShortcut, ...]`

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_service_resolve.py`:

```python
"""Unit tests for songsheets.service.resolve (design sections 4.3 and 4.4, D16, table 12.4).

The Songs folder is the Lorem Ipsum tree of ``tests/service_tree.py``.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from songsheets.service.description import parse_description
from songsheets.service.model import ServiceError, ServiceSection
from songsheets.service.resolve import (
    CombinedNames,
    PlannedShortcut,
    ResolvedService,
    combined_file_names,
    planned_shortcuts,
    resolve,
)
from tests.service_tree import make_songs_tree, write_source

SERVICE = """\
date: 2026-01-04
readings-from: notes.docx
item CTW | reading Psalm 1:1-2 ESV | paragraphs 2 @3f9a
song lorem ipsum | key D
song Dolor Sit | key G | arrangement blues
item Prayer
song mashup- Lorem + Ipsum | key G
song Amet Consectetur | key C | chart: alt. 2
lyrics-file: skip last 1 song
"""
"""A Lorem service: a song in another letter case, an arrangement, a mashup, and a song
pasted from an existing chart inside a container folder."""


@pytest.fixture
def songs(tmp_path: Path) -> Path:
    """Return the Lorem Songs folder, with a blues arrangement and an alt. 2 chart."""
    songs = make_songs_tree(tmp_path)
    write_source(songs / "Dolor Sit", name="Dolor Sit blues", arrangement="blues")
    (songs / "Christmas songs" / "Amet Consectetur" / "Amet - C alt. 2.docx").write_bytes(b"")
    return songs


@pytest.fixture
def service_folder(tmp_path: Path) -> Path:
    """Return a service folder that holds the notes file."""
    folder = tmp_path / "2026-01-04"
    folder.mkdir()
    (folder / "notes.docx").write_bytes(b"")
    return folder


def resolved_service(songs: Path, service_folder: Path, text: str = SERVICE) -> ResolvedService:
    """Return ``text`` read and resolved against the Lorem tree."""
    return resolve(parse_description(text), songs, service_folder)


class TestResolve:
    """Tests of :func:`songsheets.service.resolve.resolve`."""

    def test_finds_every_song(self, songs: Path, service_folder: Path) -> None:
        """When every song exists, resolve should give each its folder, source and chart.

        Function under test: :func:`songsheets.service.resolve.resolve`
        """
        # Arrange & Act
        resolved = resolved_service(songs, service_folder)

        # Assert
        assert [(song.folder, song.source, song.chart) for song in resolved.songs] == [
            (songs / "Lorem Ipsum", songs / "Lorem Ipsum" / "Lorem Ipsum.cho", None),
            (songs / "Dolor Sit", songs / "Dolor Sit" / "Dolor Sit blues.cho", None),
            (
                songs / "Dolor Sit" / "mashup- Lorem + Ipsum",
                songs / "Dolor Sit" / "mashup- Lorem + Ipsum" / "mashup- Lorem + Ipsum.cho",
                None,
            ),
            (
                songs / "Christmas songs" / "Amet Consectetur",
                songs / "Christmas songs" / "Amet Consectetur" / "Amet Consectetur.cho",
                songs / "Christmas songs" / "Amet Consectetur" / "Amet - C alt. 2.docx",
            ),
        ]

    def test_keeps_the_order_and_the_notes_file(self, songs: Path, service_folder: Path) -> None:
        """When resolved, the service should keep its order, sections and notes file.

        Function under test: :func:`songsheets.service.resolve.resolve`
        """
        # Arrange & Act
        resolved = resolved_service(songs, service_folder)

        # Assert
        assert [
            item.heading if isinstance(item, ServiceSection) else item.entry.number
            for item in resolved.items
        ] == ["CTW", 1, 2, "Prayer", 3, 4]
        assert resolved.readings_from == service_folder / "notes.docx"
        assert resolved.folder == service_folder
        assert [song.entry.number for song in resolved.lyrics_songs] == [1, 2, 3]

    def test_reports_every_song_it_cannot_find(self, songs: Path, service_folder: Path) -> None:
        """When songs are missing, resolve should raise, naming each line and song.

        Function under test: :func:`songsheets.service.resolve.resolve`
        """
        # Arrange
        (songs / "Lorem" / "Lorem.cho").unlink()
        text = "\n".join(
            [
                "date: 2026-01-04",
                "song Lorem | key G",
                "song Lorem Ipsum Dolor | key G",
                "song Twice | key G",
                "song Dolor Sit | key G | arrangement jazz",
                "song Lorem Ipsum | key G | chart: alt. 9",
            ]
        )

        # Act
        with pytest.raises(ServiceError) as caught:
            resolved_service(songs, service_folder, text)

        # Assert
        assert caught.value.problems == (
            "line 2: Lorem: no song source; import one first",
            "line 3: no such song: 'Lorem Ipsum Dolor' (no song folder has that name)",
            "line 4: the song 'Twice' is in 2 places: Psalms\\Twice; Twice",
            "line 5: Dolor Sit: no source holds the arrangement 'jazz'; arrangements found: blues",
            "line 6: Lorem Ipsum: no chart's name carries the note 'alt. 9'",
        )

    def test_notes_file_missing(self, songs: Path, service_folder: Path) -> None:
        """When the notes file is not in the service folder, resolve should raise, naming it.

        Function under test: :func:`songsheets.service.resolve.resolve`
        """
        # Arrange
        (service_folder / "notes.docx").unlink()

        # Act & Assert
        with pytest.raises(
            ServiceError, match=r"^readings-from: 'notes\.docx' is not in the service folder$"
        ):
            resolved_service(songs, service_folder)


class TestCombinedFileNames:
    """Tests of :func:`songsheets.service.resolve.combined_file_names`."""

    @pytest.mark.parametrize(
        ("day", "stem"),
        [
            pytest.param(date(2026, 1, 4), "1-4-26", id="no leading zeros"),
            pytest.param(date(2026, 11, 22), "11-22-26", id="two-digit month and day"),
            pytest.param(date(2030, 12, 6), "12-6-30", id="another year"),
            pytest.param(date(2105, 3, 1), "3-1-05", id="a year ending 05"),
        ],
    )
    def test_combined_file_names(self, day: date, stem: str) -> None:
        """When given a service date, combined_file_names should use the m-d-yy form (D16).

        Function under test: :func:`songsheets.service.resolve.combined_file_names`
        """
        # Arrange & Act
        names = combined_file_names(day)

        # Assert
        assert names == CombinedNames(
            chords=f"{stem} chords.docx",
            large_print=f"{stem} chords (large print).docx",
            lyrics=f"{stem} lyrics.docx",
        )


class TestPlannedShortcuts:
    """Tests of :func:`songsheets.service.resolve.planned_shortcuts`."""

    def test_one_per_song_numbered_in_order(self, songs: Path, service_folder: Path) -> None:
        """When a service is resolved, planned_shortcuts should give one shortcut per song.

        Each is numbered in service order, named from the folder's own spelling, and opens
        the song folder, a mashup's and a container song's included.

        Function under test: :func:`songsheets.service.resolve.planned_shortcuts`
        """
        # Arrange
        resolved = resolved_service(songs, service_folder)

        # Act
        planned = planned_shortcuts(resolved)

        # Assert
        assert planned == (
            PlannedShortcut(service_folder / "1-Lorem Ipsum - Shortcut.lnk", songs / "Lorem Ipsum"),
            PlannedShortcut(service_folder / "2-Dolor Sit - Shortcut.lnk", songs / "Dolor Sit"),
            PlannedShortcut(
                service_folder / "3-mashup- Lorem + Ipsum - Shortcut.lnk",
                songs / "Dolor Sit" / "mashup- Lorem + Ipsum",
            ),
            PlannedShortcut(
                service_folder / "4-Amet Consectetur - Shortcut.lnk",
                songs / "Christmas songs" / "Amet Consectetur",
            ),
        )

    def test_an_arrangement_in_a_version_subfolder(self, songs: Path, service_folder: Path) -> None:
        """When an arrangement's source is in a subfolder, planned_shortcuts should open it.

        The shortcut is still named from the song folder.

        Function under test: :func:`songsheets.service.resolve.planned_shortcuts`
        """
        # Arrange
        version = songs / "Dolor Sit" / "Lorem version"
        write_source(version, name="Dolor Sit jazz", arrangement="jazz")
        resolved = resolved_service(
            songs, service_folder, "date: 2026-01-04\nsong Dolor Sit | key G | arrangement jazz\n"
        )

        # Act
        planned = planned_shortcuts(resolved)

        # Assert
        assert planned == (PlannedShortcut(service_folder / "1-Dolor Sit - Shortcut.lnk", version),)
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_service_resolve.py -q --no-testmon
```

Expected: a collection error,
`ModuleNotFoundError: No module named 'songsheets.service.resolve'`.

- [x] **Step 3: Write the implementation**

Create `src/songsheets/service/resolve.py`:

```python
"""Join a service description to the Songs folder: the plain data ``compose`` builds from.

:func:`resolve` finds every song's folder, song source and any ``chart:`` chart, and the
notes file, and reports every one it cannot find at once. :func:`combined_file_names` and
:func:`planned_shortcuts` name the files a service run writes in the service folder.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from songsheets.service.model import Service, ServiceError, ServiceSection, SongEntry
from songsheets.service.shortcuts import shortcut_name
from songsheets.service.songs import (
    SongLookupError,
    find_song_folder,
    find_variant_chart,
    song_source,
)


@dataclass(frozen=True)
class ResolvedSong:
    """A song line with its song folder, the song source to build from, and any chart.

    ``chart`` is the existing chart a ``chart:`` option names, to be pasted instead of
    built; ``None`` without that option.
    """

    entry: SongEntry
    folder: Path
    source: Path
    chart: Path | None = None


@dataclass(frozen=True)
class ResolvedService:
    """A service whose songs and notes file have all been found.

    ``folder`` is the service folder; ``readings_from`` the notes file, or ``None`` when the
    description has no ``readings-from:`` line. ``items`` keeps the description's order.
    """

    service: Service
    folder: Path
    readings_from: Path | None
    items: tuple[ResolvedSong | ServiceSection, ...]

    @property
    def songs(self) -> tuple[ResolvedSong, ...]:
        """The songs alone, in service order."""
        return tuple(item for item in self.items if isinstance(item, ResolvedSong))

    @property
    def lyrics_songs(self) -> tuple[ResolvedSong, ...]:
        """The songs the combined lyrics file holds (see ``Service.lyrics_songs``)."""
        return self.songs[: len(self.service.lyrics_songs)]


def resolve(service: Service, songs_root: Path, service_folder: Path) -> ResolvedService:
    """Find every song of ``service`` under ``songs_root``, and its notes file.

    The notes file is looked for relative to ``service_folder``. Nothing is read beyond what
    finding needs: an ``{x_arrangement}`` is read only for a song with ``arrangement``.

    Raises:
        ServiceError: One problem per song, chart or notes file that cannot be found; each
            names the line and the song or file.

    """
    problems: list[str] = []
    readings_from = None
    if service.readings_from is not None:
        readings_from = service_folder / service.readings_from
        if not readings_from.is_file():
            problems.append(
                f"readings-from: {service.readings_from!r} is not in the service folder"
            )
    items: list[ResolvedSong | ServiceSection] = []
    for item in service.items:
        if isinstance(item, ServiceSection):
            items.append(item)
            continue
        try:
            items.append(_resolve_song(item, songs_root))
        except SongLookupError as error:
            problems.append(f"line {item.line}: {error}")
    if problems:
        raise ServiceError(tuple(problems))
    return ResolvedService(service, service_folder, readings_from, tuple(items))


def _resolve_song(entry: SongEntry, songs_root: Path) -> ResolvedSong:
    """Find one song's folder, source and chart; raises ``SongLookupError``."""
    folder = find_song_folder(songs_root, entry.name)
    source = song_source(folder, entry.arrangement)
    chart = None if entry.chart is None else find_variant_chart(folder, entry.chart)
    return ResolvedSong(entry, folder, source, chart)


@dataclass(frozen=True)
class CombinedNames:
    """The names of a service's combined files (decision D16; rules document 3A)."""

    chords: str
    large_print: str
    lyrics: str


def combined_file_names(day: date) -> CombinedNames:
    """Return the combined file names for a service date, in the ``m-d-yy`` form.

    2026-01-04 gives ``1-4-26 chords.docx``, ``1-4-26 chords (large print).docx`` and
    ``1-4-26 lyrics.docx``.
    """
    stem = f"{day.month}-{day.day}-{day.year % 100:02d}"
    return CombinedNames(
        chords=f"{stem} chords.docx",
        large_print=f"{stem} chords (large print).docx",
        lyrics=f"{stem} lyrics.docx",
    )


@dataclass(frozen=True)
class PlannedShortcut:
    """A shortcut a service run makes: where it goes and the folder it opens.

    ``target`` is the song folder, or the version subfolder that holds an arrangement's
    song source.
    """

    path: Path
    target: Path


def planned_shortcuts(resolved: ResolvedService) -> tuple[PlannedShortcut, ...]:
    """Return one shortcut per song, numbered in service order, in the service folder.

    Each opens the folder that holds the song source the service uses: the song's folder (a
    mashup's or a container song's folder included), or, for an arrangement whose source
    sits in a version subfolder, that subfolder. Each is named from the song folder's own
    spelling (rules document 3A item 8).
    """
    return tuple(
        PlannedShortcut(
            resolved.folder / shortcut_name(song.entry.number, song.folder.name),
            # The source is directly in the song folder or in one of its version
            # subfolders (``song_source``), so its parent is the folder to open.
            song.source.parent,
        )
        for song in resolved.songs
    )
```

- [x] **Step 4: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_service_resolve.py -q --no-testmon
uv run ruff check src/songsheets/service tests/unit/test_service_resolve.py
uv run ruff format --check src/songsheets/service tests/unit/test_service_resolve.py
uv run mypy
uv run lint-imports
```

Expected: `10 passed`; ruff `All checks passed!` and
`7 files already formatted`; mypy `Success: no issues found`;
`Contracts: 2 kept, 0 broken.`

- [x] **Step 5: Commit**

```bash
git add src/songsheets/service/resolve.py tests/unit/test_service_resolve.py
```

```bash
git commit -m "feat(service): resolve a service and name its files and shortcuts"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`199e52f`):** diverged — one test added after review (`lyrics-file: none` resolves no lyrics songs; 11 tests, not 10); the code is the plan's; reason: per-task review Minor finding (coverage gap). Later (`fda8ef2`): the `readings-from:` docstrings and the not-found fault now say a bare name is looked for in the service folder, a relative path is taken from it and an absolute path is used as it is, with tests for all three forms; reason: deep review Minor 1, the user's decision of 2026-12-09: paths stay allowed.

## After the last task

- [x] **Run the whole gate once, by hand, without testmon**

```bash
uv run ruff format --check .
uv run ruff check .
uv run lint-imports
uv run mypy
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest --no-testmon -n auto -q -m "not local"
```

Expected: every command passes. The five test files of this plan add 159 tests.
The code of all five tasks was joined in one scratch copy of `main` on 2026-12-08 and passed
ruff, mypy, `lint-imports`, the fitness tests and these tests; after the plan's review the
same day, the revised code passed again, all 152 tests included. (The 153rd, a digit of
another script in `paragraphs`, and the `[0-9]` pattern it tests were added when the wave-1
plans were reconciled, and have not been run. Neither have the changes for the user's
rulings of 2026-12-08: the translation codes, with five tests in Task 2, and the shortcut
that opens an arrangement's version subfolder, with one test in Task 5.)

## Spec coverage

| Spec item | Where |
|---|---|
| 4.4 grammar: kinds, values, options separated by a spaced bar | Task 2 |
| 4.4 `item` options (`note:`, `reading`, `paragraphs`, `text:`, `lyrics-heading`) and the bare `reading` line | Task 2 |
| 4.4 every reading has exactly one of `paragraphs` and `text:`; backwards range; no hash | Task 2 |
| 4.4 `paragraphs` past the end of the notes file; hash no longer matches | Not here: the `sheets service` command, with `songsheets.notes` |
| 4.4 song options (`key`, `arrangement`, `capo`, `note:`, `chart:`, `skip`, `hymnal`) and the capo-note warning | Tasks 1 and 2 |
| 4.4 `lyrics-file:` (`none`, `skip last N songs`, N too large) | Tasks 1 and 2 |
| 4.3 song lookup: exact name, letter case, containers, mashups, `__` folders, two places | Task 3 |
| 4.3 `--arrangement` lookup and its error listing the arrangements found | Task 3 |
| 4.4 `chart: <variant>` finds the existing chart | Task 3 (pasting it is `compose`) |
| 4.3 "never imports: a song with no source stops it" | Tasks 3 and 5 |
| 4.3 a shortcut is the same when it already points at the right folder | Task 4 |
| 8 shortcuts made fresh, never copied | Task 4 |
| D16 `m-d-yy chords.docx`; rules document 3A items 8, 10 and 11 names | Tasks 4 and 5 |
| 12.4 "one shortcut per song, numbered in order, each pointing at the song's folder" (an arrangement's version subfolder where its source sits there, the user's ruling of 2026-12-08) | Tasks 4 and 5 |
| 12.4 rows on printing, layout, column fitting, CCLI footers and `--overwrite` | Not here: `compose`, `fit` and the `sheets service` command |

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 1 | `3780c7a` | `model.py` has no pitch table; `chart_keys` reads a key's pitch from the new public `songsheets.chords.key_pitch`, which has its own tests in `tests/unit/test_chords.py`; reason: deep review Minor 6 (`75fc49b`). |
| 2 | `91cc327` | after review, numbers (date, capo, hymnal, skip last) take ASCII digits only, lines split on line feeds only (not `splitlines`), a leading byte order mark is dropped in `parse_description`, and an empty option (`song Lorem \|`, `\| \|`) is the fault `an empty option after \|`; 67 tests, not 57; reason: per-task review Minor findings, fixed under the rule to fix Minors too. Later, after the deep review: a fault message shows at most an option's name, or two words of a value (a reading is named by its reference's first two words and its code) (`bca0e6c`); a line ends at CRLF, CR or LF, and a line holding a control character other than tab (Unicode category Cc: form feed, vertical tab, null, delete, U+0085 and the rest; not U+2028) is the fault `holds a control character`, naming no text (`695ab66`); a line with options and no name (`song \| key D`) is the fault `has no song name` or `has no heading`, faults are listed in line order with line-less ones last, and a double space before the translation code is dropped from the reference (`7c68aaa`); reason: deep review Important 1, Important 2, Minor 2, 3 and 4. A reading's reference is printed in full in faults (white space collapsed, clipped past 60 characters), and a glued option shows only its name (`txt:`) (`d2ad671`); reason: re-review of the deep review fixes, 2026-12-09. |
| 4 | `6002a23` | after review, `shortcut_bytes` raises `ValueError` for an item list of 64 KiB or more, `read_shortcut_target` falls back to the ANSI path when the wide-path offset is 0, `judge_shortcut` documents that it lets `OSError` propagate (unchanged behavior), and six tests were added (26, not 20); reason: per-task review Minor findings. Later, after the deep review: two reader tests added (the local-path flag cleared reads as no path; a header of the right size with the wrong class id is not a shortcut), the code is unchanged (`39cf7a6`); reason: deep review Minor 5. |
| 5 | `199e52f` | one test added after review (`lyrics-file: none` resolves no lyrics songs; 11 tests, not 10); the code is the plan's; reason: per-task review Minor finding (coverage gap). Later (`fda8ef2`): the `readings-from:` docstrings and the not-found fault now say a bare name is looked for in the service folder, a relative path is taken from it and an absolute path is used as it is, with tests for all three forms; reason: deep review Minor 1, the user's decision of 2026-12-09: paths stay allowed. |

## Resume State

- Last completed task: Task 5: Resolving a service, the combined file names and the planned shortcuts
- Commit SHA: f61cac3
- Checkboxes: 28/28 ticked
- Next task: none (plan complete)
- Known-failing tests / caveats: none. Final gate (the plan's "After the last task"; the repo has no scripts/plan_end_gate.py): ruff, mypy, lint-imports clean; 2052 passed with -m "not local". Tasks 2, 4 and 5 diverged after review (see their as-built notes). The shared files (pyproject.toml layers, tests/fitness/test_pure_imports.py) hold only `service` among the wave-1 modules; on merge keep every module per "The wave-1 import layers". gate-progress.log is appended on every wave-1 branch: keep all lines on merge.
