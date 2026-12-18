# Song Sheets `sheets service` Command Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Before building:** this plan was written on 2026-12-17 against `main` at `62cb0e4`. Run
`/review-plan` on it first if `main` has moved, and always before the first task: the code
blocks below were written from the modules' public signatures (listed under
"Dependencies"), not run.

**Spec:** `2026-11-21-song-sheet-tooling-design.md` (section 4.3 the `service` row, section
4.4, section 7.2, section 11 build step 5, section 12.4 the `service` rows).

**Goal:** Build `sheets service <service.txt> [--overwrite] [--discard-edits]`, which turns a
Sunday's service description into the combined chords file, the combined lyrics file and the
song folder shortcuts, and never destroys a hand edit.

**Architecture:** Three new `compose` modules build the documents in memory from the plain
data `songsheets.service` already produces: `compose.packet` (one song's chart as it prints
in a combined file), `compose.readings` (service sections and reading text) and
`compose.combined` (the two whole files). `files` gains a record of what the tool last
wrote, so a file edited by hand since then is recognized before it is replaced. `render`
gains an OnlyOffice engine, because the user reads and prints these files in OnlyOffice and
its page count is the one that matters. `commands.service` reads everything, builds
everything, judges every file it would write, and only then writes.

**Tech Stack:** Python 3.12, `uv`, standard library only at run time, pytest, ruff, mypy
(strict), import-linter; LibreOffice and Ghostscript for the rendered tests, OnlyOffice
Desktop Editors (`x2t.exe`) for the page count.

## Summary

Today a Sunday's files are made by one-off scripts in `prototype/`. On 2026-12-17 that cost
the user two hand edits (a rebuild copied over them), a page count that was wrong (5 pages
by the tool's own check, 6 in OnlyOffice, with two lines hanging onto a sixth page), and a
bulletin that could not be made until the lyrics file's footer and its readings were fixed
by hand. This plan builds the real command for the two files that need no column fitting
by rendering, and puts every one of those findings into the code, so the next Sunday does
not depend on anyone remembering them.

Two later pieces of the design are **not** in this plan and each gets its own:
`fit` (column fitting by render-and-adjust, build step 6) and large print (build step 7).
Until they are built, this command starts every song at the top of a column and does not
write the large print file; "Findings handed to later plans" below records what the
2026-12-20 service taught about both, and Task 12 writes them into the spec.

## Key terms

| Term | Meaning |
|---|---|
| **Combined chords file** | `<m-d-yy> chords.docx`: the service's readings, section headings and every song's chart, in order (rules document 3A). |
| **Combined lyrics file** | `<m-d-yy> Lyrics.docx`: the readings and the words the congregation needs, for whoever builds the slides, and the file the bulletin command reads. |
| **Packet chart** | One song's chart as it prints inside a combined chords file: packet sizes, the hymnal number after the title, capo and note cues on the road map line, and a CCLI line with no license number (the license is in the page footer). |
| **Pasted chart** | An existing chart named by `chart: <variant>`, put into the combined file as it is, with the license number taken off its CCLI line. |
| **Written record** | `_backups/written.json` beside the files a command writes: for each file name, the SHA-256 of the bytes the tool last wrote there. |
| **Hand-edited** | A file whose bytes no longer match the written record: someone changed it after the tool wrote it. A file with no record at all is treated the same way. |
| **Stale build** | A file that still matches the written record but differs from what the tool would write now (the inputs changed). It holds no hand edit. |
| **Leader and All** | A reading read in parts: the leader's lines are regular type; a line the congregation reads starts with a bold `All:` and its text is regular or bold (rules document 3A item 5, as amended 2026-12-17). |

## Global Constraints

- **Python 3.12** through `uv`; the package is `songsheets`, `src/` layout. **No runtime
  dependencies.**
- **Layers** (import-linter, `pyproject.toml`): `cli` > `commands` > `compose | compare` >
  `check | importers | notes | service` > `chordpro | placement | docx_io | files | render`
  > `chords` > `metrics` > `profile`. A module never imports upward. `compose` may import
  `service`, `notes`, `docx_io`, `metrics` and `profile`; it may not import `files`,
  `render` or `commands`.
- **Running tests.** This machine lets one heavy test run happen at a time, so every command
  that runs tests is written
  `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <test files> -q --no-testmon`
  (an unwrapped pytest command is blocked by a hook). Inside a task, run only that task's
  test files; the whole suite runs once, in "After the last task". `pre-commit`, ruff, mypy
  and `lint-imports` commands need no wrapper.
- **No song words and no Scripture text** in any file of the repository: code, tests,
  fixtures, commit messages. Tests use Lorem Ipsum only (spec section 7.1). No personal
  details either (spec section 7.1a): no home path, no user name, no real license number.
- **File safety (spec section 7.2).** Nothing is written into a service folder except
  through `songsheets.files`. No file is replaced without `--overwrite`; a hand-edited file
  is not replaced even with it (Task 2, Task 11).
- **Unit test style** (`~/.claude/development-methodology.md`, "Unit test style"): each test
  has a docstring `When <condition>, <function> should <result>.` and a
  `Function under test:` line; one test class per function under test; `# Arrange`,
  `# Act`, `# Assert` sections; helpers for repeated setup.
- **US spelling.** Plain words in messages: say "edited by hand", not a coined term.
- **Commits:** conventional commits, one per task, staged and committed in separate
  commands. No attribution lines.

## Decisions this plan makes

Each is a choice the spec left open or that the 2026-12-20 service forced. They are written
into the spec in Task 12.

1. **Scope: regular chords file, lyrics file, shortcuts.** The large print file and
   render-and-adjust fitting are later plans (spec section 11, steps 6 and 7). This command
   starts each song with a column break (decision D5) and never divides a song.
2. **"The same" for a combined file is decided from the file's content, not a rendering.**
   The existing file is read with `docx_io.read_docx` and compared with the document about
   to be written: equal paragraphs, page setup and footer mean the same. This needs no
   LibreOffice run, and it handles the page footer, which `compare.compare_files` refuses.
   When they differ, the lines that changed are listed from `compare.text_rows`; when only
   formatting differs, the message says so. A file an editor has merely opened and saved
   may read as different; that is the safe direction.
3. **A hand-edited file is never replaced by `--overwrite` alone.** `--overwrite` replaces
   stale builds (after the dated backup of section 7.2). A hand-edited file stops the run
   with its differences listed, unless `--discard-edits` is also given; then it is backed
   up and replaced. This is the rule the 2026-12-17 overwrites broke.
4. **Hymnal songs are listed in the combined lyrics file.** The spec's open point (end of
   section 4.4): a song with `hymnal <n>` prints in the lyrics file as one line, its title
   and `#<n>`, where it falls in the order. A service where every song is from the hymnal
   still gets a lyrics file with its readings. `lyrics-file: none` still writes no file.
5. **A reading is two paragraphs in the combined lyrics file:** the heading (reference and
   translation, bold) with no space after it, then the text. The bulletin command tells a
   reading from a song by that shape; a heading and text in one paragraph are read as a
   song.
6. **Both combined files carry the license footer** (rules 1.5 item 4): `CCLI License #
   <number>` centered at 6 pt, the page number at 12 pt. The bulletin command stops when
   the lyrics file has song words and no license line in its footer.
7. **Page counts come from OnlyOffice when it is installed.** The command prints each Word
   file's page count from an OnlyOffice rendering, falling back to LibreOffice with a note.
   When both are there and disagree, it says so.

## Findings handed to later plans

Not built here. Task 12 writes each into the spec so the `fit` and large print plans start
from them.

| Finding (2026-12-20 service) | Belongs to |
|---|---|
| A last page holding one column of text that cannot reasonably be compacted into the page before it goes in the right-hand column: one more column break in front of it (rules document 3A item 9e). | `fit` |
| `fit` must render with OnlyOffice, not only LibreOffice: the two disagreed by a page on the 2026-12-20 large print file. | `fit` |
| Look for the 9e case and for a few stray lines on a new last page after every change that moves text: a footer line added, a column break, a size change. | `fit` |
| A header note line (`Interlude: ...`) too wide for the column at 14 pt is set at 12 pt so it stays on one line (rules document 2.7 item 1, amended 2026-12-17). | Large print |
| A spacer above a section may be set one point smaller (7 pt for 8 pt) to pull two hanging lines back onto the page before. | `fit`, large print |
| When a repeat cue and the chord line under it are joined on one line to save a line, the cue comes first and may drop the word "then". | Large print |

## Dependencies

Everything this plan needs is on `main`:

- `songsheets.profile`: `SheetProfile` (`column_width()` in millipoints, `title_pt`,
  `body_pt`, `cue_pt`, `spacer_pt`, `ccli_pt`, `footer_license_pt`,
  `footer_page_number_pt`), `PACKET`, `PACKET_LYRICS`, `ccli_license()`,
  `CCLI_LICENSE_ENV`, `TWIPS_TO_MILLIPOINTS`.
- `songsheets.metrics`: `text_width(text, size_pt, face=Face.REGULAR, *, superscript=False)
  -> int` (millipoints), `Face` (`REGULAR`, `BOLD`, `ITALIC`, `BOLD_ITALIC`).
- `songsheets.docx_io`: `Run(text, size, bold, italic, superscript, font)`,
  `Line(runs, break_size, break_bold, break_italic)`,
  `Paragraph(lines, column_break_before, spacing_after, line_spacing)`, `PageSetup`,
  `Footer(center, page_number_size)`, `Document(paragraphs, page, footer, default_size)`,
  `read_docx(path)`, `to_bytes(document)`, `DocxError`.
- `songsheets.chordpro`: `read_file(path) -> Song`, `Song`.
- `songsheets.compose`: `keyed_chart`, `slide_lyrics`, `Built(document, notes)`,
  `ComposeError`, `ccli_line(song, *, with_license=True)`; `compose.chart._chart(song, keys,
  skip, columns, sheet)`; `compose.header.title_lines`, `roadmap_line`, `closing_lines`,
  `page_setup(sheet)`; `compose.text.line_of`, `spacer`, `is_blank`, `cue_runs`,
  `check_text`, `present`.
- `songsheets.service`: `description.read_description(path) -> Service`;
  `model.Service` (`date`, `items`, `lyrics_file`, `skip_last`, `warnings`, `songs()`,
  `lyrics_songs()`), `SongEntry` (`name`, `number`, `keys`, `capo`, `note`, `chart`, `skip`,
  `hymnal`, `chart_keys()`, `capo_cue()`), `ServiceSection` (`heading`, `note`, `reading`,
  `lyrics_heading`), `Reading` (`reference`, `translation`, `paragraphs`, `text`, `name()`),
  `ServiceError`; `resolve.resolve(service, songs_root, service_folder) -> ResolvedService`
  (`service`, `folder`, `readings_from`, `items`), `ResolvedSong` (`entry`, `folder`,
  `source`, `chart`), `combined_file_names(day) -> CombinedNames` (`chords`,
  `large_print`, `lyrics`), `planned_shortcuts(resolved) -> tuple[PlannedShortcut, ...]`;
  `shortcuts.shortcut_bytes(target)`, `judge_shortcut(path, target) -> ShortcutJudgment`,
  `ShortcutState`; `songs.SongLookupError`.
- `songsheets.notes`: `read_notes(path) -> NotesFile` (`paragraphs`),
  `ParagraphRange(first, last)`, `pick(paragraphs, wanted)`, `reading_hash(texts)`,
  `NotesError`.
- `songsheets.files`: `write_new`, `replace_with_backup`, `ensure_unlocked`,
  `FileSafetyError`, `FileLockedError`.
- `songsheets.compare`: `text_rows(document)`, `compare_rows(reference, sheet)`,
  `Comparison` (`same`, `lines()`).
- `songsheets.render`: `Engine`, `render(docx, out_dir, *, engine=...)`, `Rendering`
  (`page_count`), `page_count(pdf)`, `Program`, `find_program`, `ProgramMissingError`,
  `RenderError`, `RenderFailedError`, `RenderTimeoutError`;
  `render.process.run_limited(program, args, *, timeout_s, cwd=None, temp_dir=None)`,
  `work_folder()`.
- `songsheets.commands`: `Command`, `CommandError`; `songsheets.cli.COMMANDS`.
- Test helpers: `tests/service_tree.py` (`make_songs_tree`, `write_source`),
  `tests/compose_helpers.py` (`LICENSE`, `song_of`, `texts`, `all_lines`, `text_of`),
  `tests/chart_helpers.py`, `tests/lorem_notes.py`, `tests/docx_helpers.py`
  (`FIXTURES`); `tests/unit/conftest.py` sets `CCLI_LICENSE_ENV` to `LICENSE` for every
  unit test.

**One shared piece.** The spec (section 10) says the first of the `sheets meta` and
`sheets build` plans adds the function that reads `SONGSHEETS_SONGS`. Neither is built.
Task 1 adds it here as `profile.songs_root()`. If one of those plans is built first and
has added a function for it, skip Task 1 and use that function's name in Task 10.

## File Structure

| File | Responsibility |
|---|---|
| `src/songsheets/profile.py` (modify) | `songs_root()`: the Songs folder from `SONGSHEETS_SONGS`. |
| `src/songsheets/files.py` (modify) | The written record, and `judge_written` telling a hand-edited file from a stale build. |
| `src/songsheets/render/onlyoffice.py` (create) | Convert a `.docx` to PDF with OnlyOffice's `x2t.exe`. |
| `src/songsheets/render/__init__.py`, `programs.py` (modify) | `Engine.ONLYOFFICE`, the `ONLYOFFICE` program. |
| `src/songsheets/compose/packet.py` (create) | `packet_chart`, `pasted_chart`. |
| `src/songsheets/compose/chart.py`, `header.py` (modify) | Let `_chart` take the sheet's packet options; `closing_lines` without the license number. |
| `src/songsheets/compose/readings.py` (create) | Section headings, reading headings, reading text with `All:`. |
| `src/songsheets/compose/combined.py` (create) | `combined_chords`, `combined_lyrics`, the license footer. |
| `src/songsheets/compare.py` (modify) | `document_difference`: same or how two documents differ, footer included. |
| `src/songsheets/commands/service.py` (create) | The command: read, build, judge, write, report. |
| `src/songsheets/cli.py` (modify) | Register the command. |
| `tests/unit/test_*.py`, `tests/integration/test_command_service_rendered.py` | One test file per module above. |
| `tests/service_folder.py` (create) | Helper that writes a Lorem service folder: description, notes file, songs tree. |

---

### Task 1: The Songs folder setting

**Files:**

- Modify: `src/songsheets/profile.py` (after `ccli_license`)
- Test: `tests/unit/test_profile_songs_root.py`

**Interfaces:**

- Consumes: nothing.
- Produces: `profile.SONGS_ENV: str = "SONGSHEETS_SONGS"`;
  `profile.songs_root() -> Path` (raises `ValueError` with a message for the user).

- [ ] **Step 1: Write the failing tests**

```python
"""Tests for the Songs folder setting."""

from pathlib import Path

import pytest

from songsheets.profile import SONGS_ENV, songs_root


class TestSongsRoot:
    def test_returns_the_folder_the_variable_names(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the variable names an existing folder, songs_root should return it.

        Function under test: :func:`songsheets.profile.songs_root`
        """
        # Arrange
        monkeypatch.setenv(SONGS_ENV, f"  {tmp_path}  ")

        # Act
        root = songs_root()

        # Assert
        assert root == tmp_path

    def test_an_unset_variable_says_how_to_set_it(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When the variable is not set, songs_root should raise ValueError naming it.

        Function under test: :func:`songsheets.profile.songs_root`
        """
        # Arrange
        monkeypatch.delenv(SONGS_ENV, raising=False)

        # Act & Assert
        with pytest.raises(ValueError, match="SONGSHEETS_SONGS"):
            songs_root()

    def test_a_folder_that_is_not_there_is_refused(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the variable names no folder, songs_root should raise ValueError.

        Function under test: :func:`songsheets.profile.songs_root`
        """
        # Arrange
        monkeypatch.setenv(SONGS_ENV, str(tmp_path / "missing"))

        # Act & Assert
        with pytest.raises(ValueError, match="is not a folder"):
            songs_root()
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_profile_songs_root.py -q --no-testmon`
Expected: FAIL at import, `cannot import name 'SONGS_ENV'`.

- [ ] **Step 3: Write the implementation**

```python
SONGS_ENV: str = "SONGSHEETS_SONGS"
"""The user environment variable that holds the Songs folder's path (spec section 10)."""


def songs_root() -> Path:
    """Return the Songs folder, under which every song has its own folder.

    It is read from :data:`SONGS_ENV` on each call. The path names the user, so it is a
    local setting and never written into the repository.

    Raises:
        ValueError: The variable is not set, or names something that is not a folder.

    """
    value = os.environ.get(SONGS_ENV, "").strip()
    if not value:
        raise ValueError(
            f"the Songs folder is not set: set the user environment variable {SONGS_ENV} "
            "to its path once, from a normal terminal"
        )
    root = Path(value)
    if not root.is_dir():
        raise ValueError(f"{SONGS_ENV} names {value}, which is not a folder")
    return root
```

Add `from pathlib import Path` to the module's imports if it is not there.

- [ ] **Step 4: Run the tests to see them pass**

Run: the Step 2 command. Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/profile.py tests/unit/test_profile_songs_root.py
```

```bash
git commit -m "feat(profile): read the Songs folder from SONGSHEETS_SONGS"
```

---

### Task 2: The written record

The tool must know whether a file it is about to replace still holds what the tool last
wrote. `_backups` is already on the list of folders no command reads as a song, so the
record lives there.

**Files:**

- Modify: `src/songsheets/files.py` (new section at the end)
- Test: `tests/unit/test_files_written_record.py`

**Interfaces:**

- Consumes: nothing new.
- Produces:
  - `files.RECORD_NAME: str = "written.json"`
  - `files.record_written(target: Path, data: bytes) -> None`
  - `files.Written` (enum): `NEVER` (no record for this file), `UNCHANGED` (the file is the
    bytes last written), `EDITED` (it is not).
  - `files.judge_written(target: Path) -> Written`

- [ ] **Step 1: Write the failing tests**

```python
"""Tests for the record of what the tool last wrote, and for judging a file against it."""

from pathlib import Path

from songsheets.files import RECORD_NAME, Written, judge_written, record_written

DATA = b"lorem ipsum"


def written_file(folder: Path, name: str = "1-4-26 chords.docx", data: bytes = DATA) -> Path:
    """Write ``data`` as ``name`` in ``folder`` and record it, as a command does."""
    target = folder / name
    target.write_bytes(data)
    record_written(target, data)
    return target


class TestRecordWritten:
    def test_keeps_the_record_in_the_backups_folder(self, tmp_path: Path) -> None:
        """When a file is recorded, record_written should write the record under _backups.

        Function under test: :func:`songsheets.files.record_written`
        """
        # Arrange & Act
        written_file(tmp_path)

        # Assert
        assert (tmp_path / "_backups" / RECORD_NAME).is_file()

    def test_keeps_the_other_files_of_the_folder(self, tmp_path: Path) -> None:
        """When a second file is recorded, record_written should keep the first one's entry.

        Function under test: :func:`songsheets.files.record_written`
        """
        # Arrange
        first = written_file(tmp_path, "1-4-26 chords.docx")

        # Act
        written_file(tmp_path, "1-4-26 Lyrics.docx", b"dolor")

        # Assert
        assert judge_written(first) is Written.UNCHANGED


class TestJudgeWritten:
    def test_a_file_as_it_was_written_is_unchanged(self, tmp_path: Path) -> None:
        """When the file holds the recorded bytes, judge_written should say UNCHANGED.

        Function under test: :func:`songsheets.files.judge_written`
        """
        # Arrange
        target = written_file(tmp_path)

        # Act
        judged = judge_written(target)

        # Assert
        assert judged is Written.UNCHANGED

    def test_a_file_changed_afterward_is_edited(self, tmp_path: Path) -> None:
        """When the file was changed after it was recorded, judge_written should say EDITED.

        Function under test: :func:`songsheets.files.judge_written`
        """
        # Arrange
        target = written_file(tmp_path)
        target.write_bytes(DATA + b" dolor")

        # Act
        judged = judge_written(target)

        # Assert
        assert judged is Written.EDITED

    def test_a_file_with_no_record_was_never_written(self, tmp_path: Path) -> None:
        """When the folder has no record of the file, judge_written should say NEVER.

        Function under test: :func:`songsheets.files.judge_written`
        """
        # Arrange
        target = tmp_path / "1-4-26 chords.docx"
        target.write_bytes(DATA)

        # Act
        judged = judge_written(target)

        # Assert
        assert judged is Written.NEVER

    def test_a_record_that_cannot_be_read_counts_as_no_record(self, tmp_path: Path) -> None:
        """When the record is not valid JSON, judge_written should say NEVER.

        Function under test: :func:`songsheets.files.judge_written`
        """
        # Arrange
        target = written_file(tmp_path)
        (tmp_path / "_backups" / RECORD_NAME).write_text("{not json", encoding="utf-8")

        # Act
        judged = judge_written(target)

        # Assert
        assert judged is Written.NEVER
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files_written_record.py -q --no-testmon`
Expected: FAIL at import, `cannot import name 'RECORD_NAME'`.

- [ ] **Step 3: Write the implementation**

Add at the end of `src/songsheets/files.py` (`hashlib`, `json` and `enum` join the imports):

```python
# ---------- the written record ----------

RECORD_NAME = "written.json"
"""The record's file name, inside the ``_backups`` folder beside the files it covers."""


class Written(enum.Enum):
    """How a file compares with what a command last wrote under its name."""

    NEVER = "never written by a command"
    UNCHANGED = "as it was written"
    EDITED = "changed since it was written"


def _record_path(target: Path) -> Path:
    """Return where the record covering ``target`` is kept."""
    return target.parent / "_backups" / RECORD_NAME


def _read_record(target: Path) -> dict[str, str]:
    """Return the record covering ``target``; empty when there is none or it cannot be read."""
    try:
        loaded = json.loads(_record_path(target).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(loaded, dict):
        return {}
    return {str(name): str(digest) for name, digest in loaded.items()}


def record_written(target: Path, data: bytes) -> None:
    """Note that ``target`` now holds ``data``, written by a command.

    The record is the tool's own file and is rewritten freely (spec section 7.2 covers the
    user's files, not this one). It is written under a temporary name and renamed.

    Raises:
        WriteError: The record could not be written.

    """
    record = _read_record(target)
    record[target.name] = hashlib.sha256(data).hexdigest()
    path = _record_path(target)
    text = json.dumps(record, indent=2, sort_keys=True) + "\n"
    try:
        path.parent.mkdir(exist_ok=True)
        temporary = _write_temp(path.parent, text.encode("utf-8"))
        temporary.replace(path)
    except OSError as error:
        raise WriteError(f"{path}: the record of written files could not be saved: {error}") from error


def judge_written(target: Path) -> Written:
    """Say whether ``target`` still holds what a command last wrote under its name.

    A file with no entry in the record, or whose record cannot be read, was never written by
    a command as far as the tool can tell, so it is treated as the user's own.

    Raises:
        OSError: ``target`` cannot be read.

    """
    digest = _read_record(target).get(target.name)
    if digest is None:
        return Written.NEVER
    if hashlib.sha256(target.read_bytes()).hexdigest() == digest:
        return Written.UNCHANGED
    return Written.EDITED
```

`_write_temp(folder, data) -> Path` is the module's existing helper (it writes under a
temporary name in `folder` and returns that path).

- [ ] **Step 4: Run the tests to see them pass**

Run: the Step 2 command. Expected: 6 passed.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/files.py tests/unit/test_files_written_record.py
```

```bash
git commit -m "feat(files): record what a command wrote, to recognize a hand edit"
```

---

### Task 3: The OnlyOffice engine

The user opens and prints every sheet in OnlyOffice Desktop Editors. Its converter,
`x2t.exe`, takes one argument: an XML file naming the input, the output, the output format
(513 is PDF) and the folder that holds its font index `AllFonts.js`. Called with two bare
paths it fails with `error code="open"`, because it has no fonts.

**Files:**

- Create: `src/songsheets/render/onlyoffice.py`
- Modify: `src/songsheets/render/programs.py` (the `ONLYOFFICE` program),
  `src/songsheets/render/__init__.py` (`Engine.ONLYOFFICE`, the branch in `render`,
  `__all__`)
- Test: `tests/integration/test_render_onlyoffice.py` (needs OnlyOffice; skipped where it is
  not installed, as the Word tests are), `tests/unit/test_render_onlyoffice_params.py`

**Interfaces:**

- Consumes: `render.process.run_limited`, `work_folder`; `render.programs.Program`,
  `find_program`; `render.errors.RenderFailedError`, `ProgramMissingError`.
- Produces:
  - `render.programs.ONLYOFFICE: Program`
  - `render.onlyoffice.ONLYOFFICE_TIMEOUT_S: float = 120.0`
  - `render.onlyoffice.fonts_folder(environ: Mapping[str, str] | None = None) -> Path`
  - `render.onlyoffice.params_xml(source: Path, target: Path, fonts: Path) -> str`
  - `render.onlyoffice.onlyoffice_to_pdf(docx: Path, out_dir: Path, *, timeout_s: float = ONLYOFFICE_TIMEOUT_S) -> Path`
  - `render.Engine.ONLYOFFICE`; `render.render(..., engine=Engine.ONLYOFFICE)` uses it.

- [ ] **Step 1: Write the failing unit tests**

```python
"""Tests for the parameter file OnlyOffice's converter is given."""

from pathlib import Path
from xml.etree import ElementTree

import pytest

from songsheets.render.errors import ProgramMissingError
from songsheets.render.onlyoffice import fonts_folder, params_xml


class TestParamsXml:
    def test_names_the_files_the_format_and_the_fonts(self, tmp_path: Path) -> None:
        """When given the three paths, params_xml should name each and ask for a PDF.

        Function under test: :func:`songsheets.render.onlyoffice.params_xml`
        """
        # Arrange
        source, target, fonts = tmp_path / "in put.docx", tmp_path / "out.pdf", tmp_path / "fonts"

        # Act
        root = ElementTree.fromstring(params_xml(source, target, fonts))

        # Assert
        assert root.tag == "TaskQueueDataConvert"
        assert root.findtext("m_sFileFrom") == str(source)
        assert root.findtext("m_sFileTo") == str(target)
        assert root.findtext("m_nFormatTo") == "513"
        assert root.findtext("m_sFontDir") == str(fonts)
        assert root.findtext("m_sAllFontsPath") == str(fonts / "AllFonts.js")

    def test_escapes_a_path_with_an_ampersand(self, tmp_path: Path) -> None:
        """When a path holds an ampersand, params_xml should still be well-formed XML.

        Function under test: :func:`songsheets.render.onlyoffice.params_xml`
        """
        # Arrange
        source = tmp_path / "Lorem & Ipsum" / "in.docx"

        # Act
        root = ElementTree.fromstring(params_xml(source, tmp_path / "out.pdf", tmp_path))

        # Assert
        assert root.findtext("m_sFileFrom") == str(source)


class TestFontsFolder:
    def test_finds_the_font_index_under_local_app_data(self, tmp_path: Path) -> None:
        """When the font index exists, fonts_folder should return the folder that holds it.

        Function under test: :func:`songsheets.render.onlyoffice.fonts_folder`
        """
        # Arrange
        folder = tmp_path / "ONLYOFFICE" / "DesktopEditors" / "data" / "fonts"
        folder.mkdir(parents=True)
        (folder / "AllFonts.js").write_text("", encoding="utf-8")

        # Act
        found = fonts_folder({"LOCALAPPDATA": str(tmp_path)})

        # Assert
        assert found == folder

    def test_a_missing_font_index_says_to_open_onlyoffice_once(self, tmp_path: Path) -> None:
        """When there is no font index, fonts_folder should raise ProgramMissingError.

        Function under test: :func:`songsheets.render.onlyoffice.fonts_folder`
        """
        # Arrange & Act & Assert
        with pytest.raises(ProgramMissingError, match="open OnlyOffice once"):
            fonts_folder({"LOCALAPPDATA": str(tmp_path)})
```

- [ ] **Step 2: Run them to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_render_onlyoffice_params.py -q --no-testmon`
Expected: FAIL at import, `No module named 'songsheets.render.onlyoffice'`.

- [ ] **Step 3: Add the program**

In `src/songsheets/render/programs.py`, beside `LIBREOFFICE`, and add `"ONLYOFFICE"` to
`__all__`:

```python
ONLYOFFICE = Program(
    name="OnlyOffice",
    env_var="SONGSHEETS_X2T",
    path_names=("x2t.exe",),
    install_folders=(
        (Path("C:/Program Files/ONLYOFFICE/DesktopEditors/converter"), "x2t.exe"),
        (Path("C:/Program Files (x86)/ONLYOFFICE/DesktopEditors/converter"), "x2t.exe"),
    ),
    hint="Install OnlyOffice Desktop Editors, or set SONGSHEETS_X2T to its x2t.exe.",
)
```

- [ ] **Step 4: Write `src/songsheets/render/onlyoffice.py`**

```python
"""Convert a ``.docx`` to PDF with OnlyOffice's converter, ``x2t.exe``.

The user reads and prints every sheet in OnlyOffice Desktop Editors, so its page count is
the one that matters: on 2026-12-17 a file LibreOffice drew on five pages took six there.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Mapping
from pathlib import Path
from xml.sax.saxutils import escape

from .errors import ProgramMissingError, RenderFailedError
from .process import output_tail, run_limited, work_folder
from .programs import ONLYOFFICE, find_program

ONLYOFFICE_TIMEOUT_S = 120.0
_PDF_FORMAT = 513  # x2t's format code for PDF output
_FONT_INDEX = "AllFonts.js"


def fonts_folder(environ: Mapping[str, str] | None = None) -> Path:
    """Return the folder holding OnlyOffice's font index, which it writes on first start.

    Raises:
        ProgramMissingError: The index is not there.

    """
    environ = os.environ if environ is None else environ
    folder = Path(environ.get("LOCALAPPDATA", "")) / "ONLYOFFICE" / "DesktopEditors" / "data" / "fonts"
    if not (folder / _FONT_INDEX).is_file():
        raise ProgramMissingError(
            f"OnlyOffice's font index is not at {folder / _FONT_INDEX}: open OnlyOffice once "
            "so it writes it"
        )
    return folder


def params_xml(source: Path, target: Path, fonts: Path) -> str:
    """Return the parameter file ``x2t.exe`` takes: the files, the format and the fonts."""
    fields = {
        "m_sFileFrom": str(source),
        "m_sFileTo": str(target),
        "m_nFormatTo": str(_PDF_FORMAT),
        "m_sAllFontsPath": str(fonts / _FONT_INDEX),
        "m_sFontDir": str(fonts),
    }
    body = "".join(f"<{name}>{escape(value)}</{name}>" for name, value in fields.items())
    return f'<?xml version="1.0" encoding="utf-8"?><TaskQueueDataConvert>{body}</TaskQueueDataConvert>'


def onlyoffice_to_pdf(
    docx: Path, out_dir: Path, *, timeout_s: float = ONLYOFFICE_TIMEOUT_S
) -> Path:
    """Convert ``docx`` with OnlyOffice and return ``out_dir / <docx stem>.pdf``.

    OnlyOffice works on a copy in a temporary folder, so nothing is written next to
    ``docx``.

    Raises:
        FileExistsError: The target already exists; render never replaces a file.
        ProgramMissingError: ``x2t.exe`` or its font index is not found.
        RenderTimeoutError: The converter did not finish in ``timeout_s``.
        RenderFailedError: The converter wrote no PDF.

    """
    if not docx.is_file():
        raise FileNotFoundError(f"{docx} does not exist")
    target = out_dir / f"{docx.stem}.pdf"
    if target.exists():
        raise FileExistsError(f"{target} already exists; render never replaces a file")
    converter = find_program(ONLYOFFICE)
    fonts = fonts_folder()
    with work_folder(quiet_removal=True) as work:
        copy = work / "input.docx"
        shutil.copyfile(docx, copy)
        made = work / "output.pdf"
        params = work / "params.xml"
        params.write_text(params_xml(copy, made, fonts), encoding="utf-8")
        finished = run_limited(
            ONLYOFFICE.name, [str(converter), str(params)], timeout_s=timeout_s, cwd=work
        )
        if not made.is_file():
            raise RenderFailedError(
                f"OnlyOffice wrote no PDF for {docx.name}: "
                f"{output_tail(finished.stdout, finished.stderr)}"
            )
        shutil.copyfile(made, target)
    return target
```

Check `RenderFailedError`'s constructor and `Finished`'s field names in
`render/errors.py` and `render/process.py` and match them (the LibreOffice module,
`render/libreoffice.py`, raises the same error for the same reason; copy its call).

- [ ] **Step 5: Add the engine**

In `src/songsheets/render/__init__.py`: add `ONLYOFFICE = "OnlyOffice"` to `Engine`, import
`ONLYOFFICE_TIMEOUT_S` and `onlyoffice_to_pdf`, add both names and `"ONLYOFFICE"` to
`__all__`, and in `render` add the branch beside the other two:

```python
    elif engine is Engine.ONLYOFFICE:
        pdf = onlyoffice_to_pdf(docx, out_dir)
```

- [ ] **Step 6: Write the integration test**

`tests/integration/test_render_onlyoffice.py`, following the skip pattern of
`tests/integration/test_render_word.py` (skip, do not fail, where the program is missing):

```python
"""Tests that run OnlyOffice's converter on a real file."""

from pathlib import Path

import pytest

from songsheets import render
from songsheets.render import Engine, ProgramMissingError
from songsheets.render.onlyoffice import fonts_folder
from songsheets.render.programs import ONLYOFFICE, find_program
from tests.docx_helpers import FIXTURES


def onlyoffice_installed() -> bool:
    """Whether the converter and its font index are both on this machine."""
    try:
        find_program(ONLYOFFICE)
        fonts_folder()
    except ProgramMissingError:
        return False
    return True


pytestmark = [
    pytest.mark.skipif(not onlyoffice_installed(), reason="OnlyOffice is not installed"),
    pytest.mark.xdist_group("onlyoffice"),
]


class TestRenderWithOnlyOffice:
    def test_draws_the_keyed_sample_on_one_page(self, tmp_path: Path) -> None:
        """When the engine is OnlyOffice, render should return the sample's one page.

        Function under test: :func:`songsheets.render.render`
        """
        # Arrange
        sample = FIXTURES / "lorem-sample-keyed.docx"

        # Act
        rendering = render.render(sample, tmp_path, engine=Engine.ONLYOFFICE)

        # Assert
        assert rendering.page_count == 1
        assert rendering.pdf.is_file()
```

- [ ] **Step 7: Run both test files**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_render_onlyoffice_params.py tests/integration/test_render_onlyoffice.py -q --no-testmon`
Expected: 5 passed (the integration test is skipped where OnlyOffice is missing; on this
machine it runs).

- [ ] **Step 8: Commit**

```bash
git add src/songsheets/render tests/unit/test_render_onlyoffice_params.py tests/integration/test_render_onlyoffice.py
```

```bash
git commit -m "feat(render): draw a sheet with OnlyOffice, the editor the user prints from"
```

---

### Task 4: The packet chart

A song's chart inside a combined chords file differs from its own chart file in four ways
(rules document 3A items 6, 6a, 6b; spec section 4.4): packet sizes; the hymnal number after
the title; the capo cue and any note on the road map line; and a CCLI line with no license
number.

**Files:**

- Create: `src/songsheets/compose/packet.py`
- Modify: `src/songsheets/compose/chart.py` (`_chart` takes `PacketOptions`),
  `src/songsheets/compose/header.py` (`closing_lines(..., with_license=True)`),
  `src/songsheets/compose/__init__.py` (export)
- Test: `tests/unit/test_compose_packet.py`

**Interfaces:**

- Consumes: `compose.chart._chart`, `header.title_lines`, `roadmap_line`, `closing_lines`,
  `text.cue_runs`, `line_of`; `metrics.text_width`, `Face`; `profile.PACKET`.
- Produces:
  - `compose.model.PacketOptions(hymnal: str | None = None, cues: tuple[str, ...] = ())`
    (frozen dataclass)
  - `compose.packet.packet_chart(song: Song, keys: tuple[str, ...], *, skip: tuple[str, ...] = (), hymnal: str | None = None, cues: tuple[str, ...] = (), sheet: SheetProfile = PACKET) -> Built`
  - `compose.header.closing_lines(lines, song, sheet, *, with_license: bool = True)`

- [ ] **Step 1: Write the failing tests**

```python
"""Tests for a song's chart as it prints inside a combined chords file."""

import pytest

from songsheets.compose import ComposeError
from songsheets.compose.packet import packet_chart
from songsheets.docx_io import Line
from tests.compose_helpers import LICENSE, all_lines, song_of, text_of, texts

SOURCE = (
    "{title: Lorem Ipsum}",
    "{composer: Dolor Sit}",
    "{copyright: 0000 Lorem Ipsum Publishing}",
    "{meta: ccli 0000000}",
    "{key: G}",
    "{x_roadmap: V1}",
    "{start_of_verse: Verse 1}",
    "[G]Lorem ipsum [C]dolor",
    "{end_of_verse}",
)
LONG_TITLE = "Lorem Ipsum Dolor Sit Amet Consectetur"


def lines_of(*, title: str = "Lorem Ipsum", **options: object) -> list[Line]:
    """Return the lines of the packet chart of the Lorem source, titled ``title``, in G."""
    source = (f"{{title: {title}}}", *SOURCE[1:])
    return all_lines(packet_chart(song_of(*source), ("G",), **options).document)  # type: ignore[arg-type]


class TestPacketChart:
    def test_uses_the_packet_sizes(self) -> None:
        """When a chart is built for a combined file, packet_chart should use the packet sizes.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        lines = lines_of()

        # Assert
        assert lines[0].runs[0].size == 16
        assert lines[0].runs[0].bold

    def test_the_ccli_line_has_no_license_number(self) -> None:
        """When a chart is built for a combined file, packet_chart should leave the license out.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        printed = [text_of(line) for line in lines_of()]

        # Assert
        assert "CCLI Song # 0000000 \u00a9 0000 Lorem Ipsum Publishing" in printed
        assert not any(LICENSE in text for text in printed)

    def test_a_hymnal_number_follows_the_title_two_spaces_on(self) -> None:
        """When the song has a hymnal number, packet_chart should print it after the title.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        title = lines_of(hymnal="140")[0]

        # Assert
        assert [(run.text, run.size, run.bold) for run in title.runs] == [
            ("Lorem Ipsum", 16, True),
            ("  (140)", 12, False),
        ]

    def test_a_number_that_does_not_fit_moves_to_the_authors_line(self) -> None:
        """When title and number are wider than the column, packet_chart should move the number.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        lines = lines_of(title="Lorem Ipsum Dolor Sit Amet", hymnal="130")

        # Assert
        assert text_of(lines[0]) == "Lorem Ipsum Dolor Sit Amet"
        assert [(run.text, run.size, run.italic) for run in lines[1].runs] == [
            ("(130) ", 12, False),
            ("Dolor Sit", 10, True),
        ]

    def test_a_title_too_wide_alone_is_set_at_fourteen_points(self) -> None:
        """When the title alone is wider than the column, packet_chart should set it at 14 pt.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        lines = lines_of(title=LONG_TITLE, hymnal="130")

        # Assert
        assert (lines[0].runs[0].text, lines[0].runs[0].size) == (LONG_TITLE, 14)
        assert lines[1].runs[0].text == "(130) "

    def test_cues_follow_the_road_map_in_bold_italic(self) -> None:
        """When the song line has a capo or a note, packet_chart should print each as a cue.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        roadmap = lines_of(cues=("capo 3 (Bb)", "lorem"))[2]

        # Assert
        assert [(run.text, run.bold, run.italic) for run in roadmap.runs] == [
            ("V1", True, False),
            ("  ", True, False),
            ("capo 3 (Bb); lorem", True, True),
        ]

    def test_a_hymnal_number_that_is_not_digits_is_refused(self) -> None:
        """When the hymnal number is not a number, packet_chart should raise ComposeError.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="hymnal"):
            lines_of(hymnal="14o")

    def test_the_chart_is_otherwise_the_keyed_chart(self) -> None:
        """When no option is given, packet_chart should print the keyed chart's lines.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        printed = texts(packet_chart(song_of(*SOURCE), ("G",)).document)

        # Assert
        assert printed[:3] == ["Lorem Ipsum", "Dolor Sit", "V1"]
        assert "Verse 1" in printed
```

The two width tests depend on Arial's widths: "Lorem Ipsum Dolor Sit Amet" at bold 16 pt
with two spaces and `(130)` at 12 pt must be wider than the packet column (270.0 pt) while the title
alone fits; `LONG_TITLE` alone must be wider. Before Step 3, print the three widths with
`metrics.text_width` and lengthen or shorten the two titles (Lorem words only) until both
conditions hold; then keep the titles you settled on.

- [ ] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_packet.py -q --no-testmon`
Expected: FAIL at import, `No module named 'songsheets.compose.packet'`.

- [ ] **Step 3: Let `closing_lines` leave the license number out**

In `src/songsheets/compose/header.py` change the signature and the one call inside:

```python
def closing_lines(
    lines: list[Line], song: Song, sheet: SheetProfile, *, with_license: bool = True
) -> list[Line]:
```

and `text = ccli_line(song, with_license=with_license)`. Add to the docstring: "A combined
file passes ``with_license=False``: its license number is in the page footer (rules 1.5
item 4)."

- [ ] **Step 4: Add the options type**

In `src/songsheets/compose/model.py`:

```python
@dataclass(frozen=True)
class PacketOptions:
    """What a chart gains when it is printed inside a combined chords file (rules 3A)."""

    hymnal: str | None = None
    """The hymnal number, printed after the title: ``Lorem  (140)`` (3A item 6a)."""
    cues: tuple[str, ...] = ()
    """Cues for the road map line, such as ``capo 3 (Bb)``, printed in bold italic."""
```

- [ ] **Step 5: Let `_chart` take them**

In `src/songsheets/compose/chart.py`, give `_chart` one more parameter,
`packet: PacketOptions | None = None`, and change three places in its body:

```python
    header = title_lines(song, sheet, authors_break_italic=False)
    if packet is not None and packet.hymnal is not None:
        header = with_hymnal(header, packet.hymnal, sheet)
```

```python
    top = roadmap_line(roadmap, song.tempo, sheet, numbers=keys is None)
    if packet is not None and packet.cues:
        top = with_cues(top, packet.cues, sheet)
```

```python
    paragraphs[-1] = closing_lines(paragraphs[-1], song, sheet, with_license=packet is None)
```

`with_hymnal` and `with_cues` are imported from `songsheets.compose.header`, where Step 6
puts them.

- [ ] **Step 6: Write the two header helpers**

Add to `src/songsheets/compose/header.py` (`Face` and `text_width` from
`songsheets.metrics`; `cue_runs` from `songsheets.compose.text`):

```python
_HYMNAL_GAP = "  "
_CUE_GAP = "  "
_SMALL_TITLE_PT = 14.0
"""The size of a title too wide for its column even without the hymnal number (3A item 6b)."""


def with_hymnal(header: list[Line], hymnal: str, sheet: SheetProfile) -> list[Line]:
    """Return a chart's title and authors lines with the hymnal number added (3A items 6a, 6b).

    The number follows the title two spaces on, in regular body type. A title never wraps:
    when title and number are wider than the column, the number starts the authors line
    instead, and when the title alone is still too wide it is set at 14 pt.

    Raises:
        ComposeError: ``hymnal`` is not a whole number.

    """
    if not (hymnal.isascii() and hymnal.isdigit()):
        raise ComposeError(f"hymnal {hymnal}: the hymnal number must be a whole number")
    title = header[0]
    text = title.runs[0].text
    number = f"({hymnal})"
    room = sheet.column_width()
    title_width = text_width(text, sheet.title_pt, Face.BOLD)
    if title_width + text_width(_HYMNAL_GAP + number, sheet.body_pt) <= room:
        runs = [*title.runs, Run(_HYMNAL_GAP + number, sheet.body_pt)]
        return [line_of(runs, title.break_size, break_bold=title.break_bold), *header[1:]]
    if title_width > room:
        title = line_of(
            [Run(text, _SMALL_TITLE_PT, bold=True)], title.break_size, break_bold=title.break_bold
        )
    lead = Run(number + " ", sheet.body_pt)
    if len(header) > 1:
        authors = header[1]
        moved = line_of(
            [lead, *authors.runs], authors.break_size, break_italic=authors.break_italic
        )
        return [title, moved, *header[2:]]
    return [title, line_of([lead], sheet.authors_break_pt)]


def with_cues(roadmap: Line | None, cues: tuple[str, ...], sheet: SheetProfile) -> Line:
    """Return a road map line with cues after it, two spaces on, in bold italic (rules 2.5).

    The cues are joined with ``; ``. A chart with no road map line gets a line of cues alone.
    """
    text = "; ".join(cues)
    check_text(text, "a cue")
    size = sheet.body_pt
    runs = list(roadmap.runs) if roadmap is not None else []
    if runs:
        runs.append(Run(_CUE_GAP, size, bold=True))
    runs.extend(cue_runs(text, sheet.cue_pt or size))
    return line_of(runs, sheet.spacer_pt)
```

`merge_runs` inside `line_of` joins neighboring runs of one format; the cue test expects the
two-space gap to stay a run of its own because it is bold and not italic while the cue is
both. If `cue_runs` returns runs at `sheet.cue_pt` (11 pt on a packet), the gap run at
12 pt differs in size too, so it stays separate.

- [ ] **Step 7: Write `src/songsheets/compose/packet.py`**

```python
"""A song's chart as it prints inside a combined chords file (rules document 3A items 6-6b)."""

from __future__ import annotations

from songsheets.chordpro import Song
from songsheets.compose.chart import _chart
from songsheets.compose.model import Built, ComposeError, PacketOptions
from songsheets.profile import PACKET, SheetProfile


def packet_chart(
    song: Song,
    keys: tuple[str, ...],
    *,
    skip: tuple[str, ...] = (),
    hymnal: str | None = None,
    cues: tuple[str, ...] = (),
    sheet: SheetProfile = PACKET,
) -> Built:
    """Build the keyed chart of ``song`` for a combined chords file.

    It is the keyed chart at the packet's sizes, with the hymnal number after the title,
    ``cues`` (a capo cue, a note) on the road map line, and a CCLI line that stops before
    the license number, which a combined file prints in its footer. A song that changes key
    is one paragraph after another, with no column break between the keys: where a song
    starts is the combined file's business.

    Raises:
        ComposeError: as :func:`songsheets.compose.keyed_chart`, or a hymnal number that is
            not a whole number.

    """
    if len(keys) not in (1, 2):
        raise ComposeError(
            f"key {','.join(keys)}: give one key, or two for a song that changes key"
        )
    return _chart(song, keys, skip, False, sheet, PacketOptions(hymnal, cues))
```

Export `packet_chart` and `PacketOptions` from `src/songsheets/compose/__init__.py`.

- [ ] **Step 8: Run the tests to see them pass**

Run: the Step 2 command, plus the existing chart and header tests, which must not change:
`python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_packet.py tests/unit/test_compose_chart.py tests/unit/test_compose_header.py tests/unit/test_compose_samples.py -q --no-testmon`
Expected: all pass.

- [ ] **Step 9: Commit**

```bash
git add src/songsheets/compose tests/unit/test_compose_packet.py
```

```bash
git commit -m "feat(compose): build a song's chart for a combined chords file"
```

---

### Task 5: The pasted chart

`chart: <variant>` on a song line means: do not build this song; put the existing chart
whose file name carries that variant note into the combined file, with its license number
moved to the footer (spec section 4.4).

**Files:**

- Modify: `src/songsheets/compose/packet.py`, `src/songsheets/compose/__init__.py`
- Test: `tests/unit/test_compose_packet_pasted.py`

**Interfaces:**

- Consumes: `docx_io.Document`, `Paragraph`, `Line`, `Run`.
- Produces: `compose.packet.pasted_chart(document: Document, name: str) -> Built`

- [ ] **Step 1: Write the failing tests**

```python
"""Tests for an existing chart pasted into a combined chords file."""

import pytest

from songsheets.compose import ComposeError
from songsheets.compose.packet import pasted_chart
from songsheets.docx_io import Document, Line, PageSetup, Paragraph, Run
from tests.compose_helpers import texts

CCLI = "CCLI Song # 0000000 \u00a9 0000 Lorem Ipsum Publishing"


def chart_with(last: str, *, footer_free: bool = True) -> Document:
    """Return a one-paragraph chart whose last line with text is ``last``."""
    lines = (
        Line((Run("Lorem Ipsum", 16, bold=True),), 14, break_bold=True),
        Line((Run("Lorem ipsum dolor", 12),), 12),
        Line((), 7),
        Line((Run(last, 6),), 6),
        Line((), 7),
    )
    return Document((Paragraph(lines),), PageSetup())


class TestPastedChart:
    def test_takes_the_license_number_off_the_ccli_line(self) -> None:
        """When the chart's CCLI line ends in the license, pasted_chart should cut it there.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(f"{CCLI} CCLI License # 00000")

        # Act
        built = pasted_chart(chart, "Lorem Ipsum - C alt. 2.docx")

        # Assert
        assert texts(built.document)[-1] == CCLI

    def test_takes_off_a_separator_left_before_the_license(self) -> None:
        """When a semicolon stands before the license, pasted_chart should take it off too.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(f"{CCLI}; CCLI License # 00000")

        # Act
        built = pasted_chart(chart, "Lorem Ipsum - C alt. 2.docx")

        # Assert
        assert texts(built.document)[-1] == CCLI

    def test_keeps_every_other_line_as_it_is(self) -> None:
        """When a chart is pasted, pasted_chart should change only its CCLI line.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(f"{CCLI} CCLI License # 00000")

        # Act
        built = pasted_chart(chart, "Lorem Ipsum - C alt. 2.docx")

        # Assert
        assert built.document.paragraphs[0].lines[:3] == chart.paragraphs[0].lines[:3]
        assert built.notes == ()

    def test_a_chart_with_no_license_number_is_noted(self) -> None:
        """When the chart has no license on its last line, pasted_chart should say so in a note.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with("Public domain")

        # Act
        built = pasted_chart(chart, "Lorem Ipsum - C alt. 2.docx")

        # Assert
        assert texts(built.document)[-1] == "Public domain"
        assert built.notes == (
            "Lorem Ipsum - C alt. 2.docx: no license number on its last line; pasted as it is",
        )

    def test_a_chart_with_no_text_is_refused(self) -> None:
        """When the chart has no line with text, pasted_chart should raise ComposeError.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        empty = Document((Paragraph((Line((), 7),)),), PageSetup())

        # Act & Assert
        with pytest.raises(ComposeError, match="has no text"):
            pasted_chart(empty, "Lorem Ipsum - C alt. 2.docx")
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_packet_pasted.py -q --no-testmon`
Expected: FAIL, `cannot import name 'pasted_chart'`.

- [ ] **Step 3: Write the implementation**

Add to `src/songsheets/compose/packet.py` (`re`, `dataclasses.replace`, and `Document`,
`Line`, `Paragraph`, `Run` from `songsheets.docx_io`):

```python
_LICENSE = re.compile(r"[;,]?\s*CCLI License\b.*$")


def _without_license(line: Line) -> Line | None:
    """Return ``line`` cut before its license number, or None when it has none."""
    text = "".join(run.text for run in line.runs)
    found = _LICENSE.search(text)
    if found is None:
        return None
    keep = len(text[: found.start()].rstrip())
    runs: list[Run] = []
    for run in line.runs:
        if keep <= 0:
            break
        runs.append(replace(run, text=run.text[:keep]))
        keep -= len(run.text)
    return replace(line, runs=tuple(runs))


def pasted_chart(document: Document, name: str) -> Built:
    """Return an existing chart ready for a combined chords file: its license number removed.

    The last line with text is the chart's CCLI line. It is cut before ``CCLI License``,
    with any ``;`` or ``,`` left in front, because a combined file prints the license in its
    footer. Every other line is kept as it is; ``name`` is the chart's file name, for the
    note and the error.

    Raises:
        ComposeError: The chart has no line with text.

    """
    places = [
        (p, n)
        for p, paragraph in enumerate(document.paragraphs)
        for n, line in enumerate(paragraph.lines)
        if any(run.text.strip() for run in line.runs)
    ]
    if not places:
        raise ComposeError(f"{name} has no text, so there is no chart to paste")
    p, n = places[-1]
    cut = _without_license(document.paragraphs[p].lines[n])
    if cut is None:
        note = f"{name}: no license number on its last line; pasted as it is"
        return Built(document, (note,))
    lines = list(document.paragraphs[p].lines)
    lines[n] = cut
    paragraphs = list(document.paragraphs)
    paragraphs[p] = replace(paragraphs[p], lines=tuple(lines))
    return Built(replace(document, paragraphs=tuple(paragraphs)), ())
```

Export `pasted_chart` from `src/songsheets/compose/__init__.py`.

- [ ] **Step 4: Run the tests to see them pass**

Run: the Step 2 command. Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/compose tests/unit/test_compose_packet_pasted.py
```

```bash
git commit -m "feat(compose): paste an existing chart with its license number removed"
```

---

### Task 6: Service sections and reading text

Rules document 3A items 4 and 5, and spec section 4.4. A service section prints a bold
heading. With a reading it prints as a reading heading: the label with a colon in bold, the
reference in regular type, the translation at 10 pt. The reading's text follows on new
lines in regular type. A line the congregation reads starts with a bold `All:`; its text
may be regular (amended 2026-12-17: the leader reads one part, everyone the next, and only
the label marks the change). A verse number that starts a line is superscript.

**Files:**

- Create: `src/songsheets/compose/readings.py`
- Test: `tests/unit/test_compose_readings.py`

**Interfaces:**

- Consumes: `service.model.ServiceSection`, `Reading`; `compose.text.line_of`,
  `check_text`; `profile.SheetProfile`.
- Produces:
  - `compose.readings.READING_LABEL = "Reading"`, `ALL_LABEL = "All:"`
  - `compose.readings.text_lines(paragraphs: Sequence[str], sheet: SheetProfile) -> list[Line]`
  - `compose.readings.section_lines(section: ServiceSection, paragraphs: Sequence[str], sheet: SheetProfile) -> list[Line]`
  - `compose.readings.lyrics_heading(reading: Reading, sheet: SheetProfile) -> Line`

- [ ] **Step 1: Write the failing tests**

```python
"""Tests for service sections and reading text in a combined file."""

from songsheets.compose.readings import lyrics_heading, section_lines, text_lines
from songsheets.docx_io import Line
from songsheets.profile import PACKET, PACKET_LYRICS
from songsheets.service.model import Reading, ServiceSection


def formats(line: Line) -> list[tuple[str, float, bool, bool]]:
    """Return each run of ``line`` as its text, size, bold and superscript."""
    return [(run.text, run.size, run.bold, run.superscript) for run in line.runs]


READING = Reading("Lorem 9:2, 6", "ESV", text="lorem")


class TestTextLines:
    def test_each_paragraph_is_a_regular_line(self) -> None:
        """When a reading has two paragraphs, text_lines should print each on a line of its own.

        Function under test: :func:`songsheets.compose.readings.text_lines`
        """
        # Arrange & Act
        lines = text_lines(["Lorem ipsum.", "Dolor sit."], PACKET)

        # Assert
        assert [formats(line) for line in lines] == [
            [("Lorem ipsum.", 12, False, False)],
            [("Dolor sit.", 12, False, False)],
        ]

    def test_a_line_everyone_reads_has_a_bold_label_and_regular_text(self) -> None:
        """When a paragraph starts with All:, text_lines should bold the label only.

        Function under test: :func:`songsheets.compose.readings.text_lines`
        """
        # Arrange & Act
        (line,) = text_lines(["All:  Dolor sit amet."], PACKET)

        # Assert
        assert formats(line) == [("All: ", 12, True, False), ("Dolor sit amet.", 12, False, False)]

    def test_a_leading_verse_number_is_superscript(self) -> None:
        """When a paragraph starts with a verse number, text_lines should raise the number.

        Function under test: :func:`songsheets.compose.readings.text_lines`
        """
        # Arrange & Act
        (line,) = text_lines(["12 Lorem ipsum."], PACKET)

        # Assert
        assert formats(line) == [("12", 12, False, True), (" Lorem ipsum.", 12, False, False)]

    def test_a_number_that_is_the_whole_paragraph_stays_as_it_is(self) -> None:
        """When a paragraph is only a number, text_lines should print it in regular type.

        Function under test: :func:`songsheets.compose.readings.text_lines`
        """
        # Arrange & Act
        (line,) = text_lines(["12"], PACKET)

        # Assert
        assert formats(line) == [("12", 12, False, False)]


class TestSectionLines:
    def test_a_section_with_no_reading_is_a_bold_heading(self) -> None:
        """When a section has no reading, section_lines should print its heading in bold.

        Function under test: :func:`songsheets.compose.readings.section_lines`
        """
        # Arrange
        section = ServiceSection(line=3, heading="Prayer Time")

        # Act
        lines = section_lines(section, [], PACKET)

        # Assert
        assert [formats(line) for line in lines] == [[("Prayer Time", 12, True, False)]]

    def test_a_note_follows_the_heading_in_regular_type(self) -> None:
        """When a section has a note, section_lines should print it after a colon, not bold.

        Function under test: :func:`songsheets.compose.readings.section_lines`
        """
        # Arrange
        section = ServiceSection(line=3, heading="Sermon", note="Lorem Ipsum, Dolor 3")

        # Act
        (line,) = section_lines(section, [], PACKET)

        # Assert
        assert formats(line) == [
            ("Sermon:", 12, True, False),
            (" Lorem Ipsum, Dolor 3", 12, False, False),
        ]

    def test_a_reading_prints_its_heading_then_its_text(self) -> None:
        """When a section has a reading, section_lines should print a reading heading and text.

        Function under test: :func:`songsheets.compose.readings.section_lines`
        """
        # Arrange
        section = ServiceSection(line=3, heading="CTW", reading=READING)

        # Act
        lines = section_lines(section, ["Lorem ipsum.", "All: Dolor sit."], PACKET)

        # Assert
        assert formats(lines[0]) == [
            ("CTW:", 12, True, False),
            (" Lorem 9:2, 6 ", 12, False, False),
            ("ESV", 10, False, False),
        ]
        assert [run.text for run in lines[2].runs] == ["All: ", "Dolor sit."]
        assert len(lines) == 3


class TestLyricsHeading:
    def test_the_reference_is_bold_with_a_smaller_translation(self) -> None:
        """When a reading is printed in the lyrics file, lyrics_heading should bold both parts.

        Function under test: :func:`songsheets.compose.readings.lyrics_heading`
        """
        # Arrange & Act
        line = lyrics_heading(READING, PACKET_LYRICS)

        # Assert
        assert formats(line) == [("Lorem 9:2, 6 ", 14, True, False), ("ESV", 11, True, False)]
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_readings.py -q --no-testmon`
Expected: FAIL at import, `No module named 'songsheets.compose.readings'`.

- [ ] **Step 3: Write `src/songsheets/compose/readings.py`**

```python
"""Service sections and reading text in a combined file (rules document 3A items 4, 5, 11)."""

from __future__ import annotations

import re
from collections.abc import Sequence

from songsheets.compose.text import check_text, line_of
from songsheets.docx_io import Line, Run
from songsheets.profile import SheetProfile
from songsheets.service.model import Reading, ServiceSection

READING_LABEL = "Reading"
"""The heading of a reading that has no service section of its own."""
ALL_LABEL = "All:"
"""What starts a line the congregation reads."""
TRANSLATION_PT = 10.0
"""The translation's size in a combined chords file's reading heading (3A item 4)."""
LYRICS_TRANSLATION_PT = 11.0
"""The translation's size in a combined lyrics file's reading heading."""

_ALL = re.compile(r"^all:\s*", re.IGNORECASE)
_VERSE = re.compile(r"^(\d+)(\s+\S.*)$", re.DOTALL)


def text_lines(paragraphs: Sequence[str], sheet: SheetProfile) -> list[Line]:
    """Return a reading's text, one line per paragraph, in regular body type.

    A paragraph that starts with ``All:`` gets that label in bold and its text in regular
    type: the label alone marks where the congregation joins (3A item 5, as amended
    2026-12-17). A verse number that starts a paragraph, or follows the label, is
    superscript.
    """
    size = sheet.body_pt
    lines: list[Line] = []
    for paragraph in paragraphs:
        text = paragraph.strip()
        check_text(text, "a reading's text")
        runs: list[Run] = []
        found = _ALL.match(text)
        if found is not None:
            runs.append(Run(f"{ALL_LABEL} ", size, bold=True))
            text = text[found.end() :]
        verse = _VERSE.match(text)
        if verse is not None:
            runs.append(Run(verse.group(1), size, superscript=True))
            text = verse.group(2)
        runs.append(Run(text, size))
        lines.append(line_of(runs, size))
    return lines


def section_lines(
    section: ServiceSection, paragraphs: Sequence[str], sheet: SheetProfile
) -> list[Line]:
    """Return a service section as a combined chords file prints it.

    A bold heading; with a note, a colon and the note in regular type; with a reading, the
    reading heading (label and colon in bold, the reference in regular type, the
    translation at 10 pt) and then the reading's text from ``paragraphs``.
    """
    size = sheet.body_pt
    reading = section.reading
    check_text(section.heading, "a section heading")
    if reading is None and section.note is None:
        return [line_of([Run(section.heading, size, bold=True)], size)]
    head: list[Run] = [Run(f"{section.heading}:", size, bold=True)]
    if reading is not None:
        check_text(reading.reference, "a reading's reference")
        head.append(Run(f" {reading.reference} ", size))
        head.append(Run(reading.translation, TRANSLATION_PT))
    if section.note is not None:
        check_text(section.note, "a section's note")
        head.append(Run(f" {section.note}", size))
    lines = [line_of(head, size)]
    if reading is not None:
        lines.extend(text_lines(paragraphs, sheet))
    return lines


def lyrics_heading(reading: Reading, sheet: SheetProfile) -> Line:
    """Return a reading's heading as a combined lyrics file prints it: reference, translation.

    Both are bold and there is no section label (spec section 4.4). The line is a paragraph
    of its own in the file, so the bulletin command reads it as a reading's heading.
    """
    check_text(reading.reference, "a reading's reference")
    runs = [
        Run(f"{reading.reference} ", sheet.body_pt, bold=True),
        Run(reading.translation, LYRICS_TRANSLATION_PT, bold=True),
    ]
    return line_of(runs, sheet.body_pt)
```

A bare `reading` line reaches this module as a `ServiceSection` whose heading the service
description reader already set; check `service/description.py` for the heading it gives a
bare reading and, if it is empty, use `READING_LABEL` in `section_lines` when
`section.heading` is empty.

- [ ] **Step 4: Run the tests to see them pass**

Run: the Step 2 command. Expected: 9 passed.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/compose/readings.py tests/unit/test_compose_readings.py
```

```bash
git commit -m "feat(compose): print service sections and reading text, with All: lines"
```

---

### Task 7: The combined chords file

**Files:**

- Create: `src/songsheets/compose/combined.py`
- Modify: `src/songsheets/compose/__init__.py` (export)
- Test: `tests/unit/test_compose_combined_chords.py`

**Interfaces:**

- Consumes: `compose.readings.section_lines`; `compose.header.page_setup`;
  `profile.PACKET`, `ccli_license`; `docx_io.Document`, `Paragraph`, `Footer`.
- Produces:
  - `compose.combined.SectionPart(section: ServiceSection, paragraphs: tuple[str, ...] = ())`
  - `compose.combined.SongPart(entry: SongEntry, chart: Document, lyrics: Document | None = None)`
  - `compose.combined.long_date(day: date) -> str` (`January 4, 2026`)
  - `compose.combined.license_footer(sheet: SheetProfile) -> Footer`
  - `compose.combined.combined_chords(day: date, parts: Sequence[SectionPart | SongPart], sheet: SheetProfile = PACKET) -> Built`

Layout rules built here (rules document 3A items 2, 3, 6, 9a; decision D5):

- First paragraph: the date written out, regular 12 pt.
- Each service section is a paragraph. Each song's chart is one paragraph or more.
- Every paragraph is single spaced with 8 pt (160 twips) after it.
- **Every song starts with a column break except the first song**, which follows the date
  and any sections before it on page 1.
- The footer is the license line.

- [ ] **Step 1: Write the failing tests**

```python
"""Tests for the combined chords file."""

from datetime import date

from songsheets.compose.combined import SectionPart, SongPart, combined_chords, long_date
from songsheets.compose.packet import packet_chart
from songsheets.docx_io import Document
from songsheets.service.model import Reading, ServiceSection, SongEntry
from tests.compose_helpers import LICENSE, song_of, texts

DAY = date(2026, 1, 4)


def chart(title: str) -> Document:
    """Return the packet chart of a one-verse Lorem song called ``title``."""
    source = (
        f"{{title: {title}}}",
        "{key: G}",
        "{start_of_verse: Verse 1}",
        "[G]Lorem ipsum",
        "{end_of_verse}",
    )
    return packet_chart(song_of(*source), ("G",)).document


def song(number: int, title: str) -> SongPart:
    """Return the service's song ``number``, called ``title``."""
    entry = SongEntry(line=number, number=number, name=title, keys=("G",))
    return SongPart(entry, chart(title))


PARTS = (
    SectionPart(
        ServiceSection(line=1, heading="CTW", reading=Reading("Lorem 1:2", "ESV", text="x")),
        ("Lorem ipsum.",),
    ),
    song(1, "Lorem"),
    SectionPart(ServiceSection(line=3, heading="Prayer Time")),
    song(2, "Ipsum"),
)


class TestLongDate:
    def test_writes_the_month_out_with_no_leading_zero(self) -> None:
        """When given a date, long_date should write it as the rules document does.

        Function under test: :func:`songsheets.compose.combined.long_date`
        """
        # Arrange & Act
        text = long_date(DAY)

        # Assert
        assert text == "January 4, 2026"


class TestCombinedChords:
    def test_prints_the_date_then_every_part_in_order(self) -> None:
        """When a service has sections and songs, combined_chords should print them in order.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        printed = texts(combined_chords(DAY, PARTS).document)

        # Assert
        wanted = ["January 4, 2026", "CTW: Lorem 1:2 ESV", "Lorem ipsum.", "Lorem", "Prayer Time", "Ipsum"]
        assert [text for text in printed if text in wanted] == wanted

    def test_every_song_but_the_first_starts_a_column(self) -> None:
        """When a service has two songs, combined_chords should break a column before the second.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        paragraphs = combined_chords(DAY, PARTS).document.paragraphs

        # Assert
        firsts = {paragraph.lines[0].runs[0].text: paragraph.column_break_before
                  for paragraph in paragraphs if paragraph.lines[0].runs}
        assert firsts["Lorem"] is False
        assert firsts["Ipsum"] is True
        assert firsts["Prayer Time"] is False

    def test_paragraphs_are_single_spaced_with_eight_points_after(self) -> None:
        """When the file is built, combined_chords should space every paragraph as rule 3A.2 says.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        paragraphs = combined_chords(DAY, PARTS).document.paragraphs

        # Assert
        assert {(p.spacing_after, p.line_spacing) for p in paragraphs} == {(160, 240)}

    def test_the_footer_is_the_license_line_and_the_page_number(self) -> None:
        """When the file is built, combined_chords should give it the license footer.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        footer = combined_chords(DAY, PARTS).document.footer

        # Assert
        assert footer is not None
        assert [(run.text, run.size) for run in footer.center] == [
            (f"CCLI License # {LICENSE}", 6.0)
        ]
        assert footer.page_number_size == 12.0

    def test_uses_the_packet_page(self) -> None:
        """When the file is built, combined_chords should use the packet's margins.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        page = combined_chords(DAY, PARTS).document.page

        # Assert
        assert (page.margin_top, page.margin_right, page.margin_bottom, page.margin_left) == (
            432, 720, 720, 432
        )
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_combined_chords.py -q --no-testmon`
Expected: FAIL at import, `No module named 'songsheets.compose.combined'`.

- [ ] **Step 3: Write `src/songsheets/compose/combined.py`**

```python
"""A service's combined chords file and combined lyrics file (rules document 3A)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date

from songsheets.compose.header import page_setup
from songsheets.compose.model import Built, ComposeError
from songsheets.compose.readings import section_lines
from songsheets.compose.text import line_of
from songsheets.docx_io import Document, Footer, Paragraph, Run
from songsheets.profile import PACKET, SheetProfile, ccli_license
from songsheets.service.model import ServiceSection, SongEntry

PARAGRAPH_AFTER = 160
"""Space after every paragraph of a combined file, in twips: 8 pt (rules 3A item 2)."""
LINE_SPACING = 240
"""Single spacing, in twips."""


@dataclass(frozen=True)
class SectionPart:
    """A service section and the paragraphs of its reading's text, if it has a reading."""

    section: ServiceSection
    paragraphs: tuple[str, ...] = ()


@dataclass(frozen=True)
class SongPart:
    """A song line with its chart for the combined chords file and its slide lyrics, if any."""

    entry: SongEntry
    chart: Document
    lyrics: Document | None = None


def long_date(day: date) -> str:
    """Return ``day`` written out as a combined file's first line: ``January 4, 2026``."""
    return f"{day:%B} {day.day}, {day.year}"


def license_footer(sheet: SheetProfile) -> Footer:
    """Return a combined file's footer: the license line centered, the page number at right.

    Raises:
        ComposeError: The license number is not set, or the sheet has no footer sizes.

    """
    if sheet.footer_license_pt is None or sheet.footer_page_number_pt is None:
        raise ComposeError(f"the {sheet.name} sheet has no footer sizes")
    try:
        number = ccli_license()
    except ValueError as error:
        raise ComposeError(str(error)) from error
    center = (Run(f"CCLI License # {number}", sheet.footer_license_pt),)
    return Footer(center, sheet.footer_page_number_pt)


def _paragraph(lines: Sequence[object], *, column_break: bool = False) -> Paragraph:
    """Return a combined file's paragraph: single spaced, 8 pt after."""
    return Paragraph(
        tuple(lines),  # type: ignore[arg-type]
        column_break_before=column_break,
        spacing_after=PARAGRAPH_AFTER,
        line_spacing=LINE_SPACING,
    )


def combined_chords(
    day: date, parts: Sequence[SectionPart | SongPart], sheet: SheetProfile = PACKET
) -> Built:
    """Build the combined chords file: the date, then each section and each song's chart.

    Every song after the first starts at the top of a column, with a column break
    (decision D5). A song is never divided here; dividing a song too long for its column is
    column fitting, a later piece.

    Raises:
        ComposeError: The license number is not set, or a part holds text a Word file
            cannot hold.

    """
    paragraphs = [_paragraph([line_of([Run(long_date(day), sheet.body_pt)], sheet.body_pt)])]
    songs = 0
    for part in parts:
        if isinstance(part, SectionPart):
            paragraphs.append(_paragraph(section_lines(part.section, part.paragraphs, sheet)))
            continue
        songs += 1
        for number, paragraph in enumerate(part.chart.paragraphs):
            paragraphs.append(
                replace(
                    paragraph,
                    column_break_before=number == 0 and songs > 1,
                    spacing_after=PARAGRAPH_AFTER,
                    line_spacing=LINE_SPACING,
                )
            )
    document = Document(
        tuple(paragraphs),
        page_setup(sheet),
        footer=license_footer(sheet),
        default_size=sheet.cue_pt or sheet.body_pt,
    )
    return Built(document, ())
```

Export `SectionPart`, `SongPart`, `combined_chords`, `long_date` and `license_footer` from
`src/songsheets/compose/__init__.py`.

- [ ] **Step 4: Run the tests, and the rule checker on the result**

Run: the Step 2 command. Expected: 6 passed.

Then add one more test to the same class, which holds the build to the house rules the
checker already knows (`songsheets.check.check_document`, `Kind`, `Sheet`):

```python
    def test_the_rule_checker_finds_nothing_wrong(self) -> None:
        """When the file is built, combined_chords should break no rule the checker knows.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange
        document = combined_chords(DAY, PARTS).document

        # Act
        findings = check_document(document, kind_from_name("1-4-26 chords.docx"))

        # Assert
        assert findings == []
```

with `from songsheets.check import check_document, kind_from_name`. Run again. If the
checker reports a rule break, the build is wrong or the checker's rule is out of date with
the rules document: read the rule in
`Songs/__About, Other/Template/Song Sheet Formatting Rules.md` and fix whichever side
disagrees with it. Expected: 7 passed.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/compose tests/unit/test_compose_combined_chords.py
```

```bash
git commit -m "feat(compose): build a service's combined chords file"
```

---

### Task 8: The combined lyrics file

Rules document 3A item 11 and spec section 4.4, with decisions 4, 5 and 6 of this plan.

What it prints, in the service's order:

- First paragraph: the date written out, regular 12 pt.
- A section with a reading: the heading paragraph (reference and translation, bold; no
  section label; **no space after it**), then one paragraph of the reading's text at 14 pt,
  its paragraphs as lines, `All:` lines as in Task 6. With `lyrics-heading`, the section's
  heading is printed as a bold line above the reference line, in the same paragraph.
- A section with no reading: nothing.
- A hymnal song (`hymnal <n>`): one paragraph, its title in bold 14 pt, then two spaces and `#<n>` in
  regular 14 pt.
- A song with words to print (in `service.lyrics_songs()`, and not a hymnal song): its
  slide lyrics, whole, starting at the top of a column, **with no bold**: only the title
  stays bold (rule changed 2026-12-10), its CCLI line without the license number, and any
  `[instrumental: blank slide]` note line left out.
- The footer is the license line.

**Files:**

- Modify: `src/songsheets/compose/combined.py`, `src/songsheets/compose/__init__.py`
- Test: `tests/unit/test_compose_combined_lyrics.py`

**Interfaces:**

- Consumes: Task 6's `lyrics_heading`, `text_lines`; Task 7's `SectionPart`, `SongPart`,
  `license_footer`, `_paragraph`, `long_date`; `compose.slide_lyrics`; `profile.PACKET_LYRICS`.
- Produces:
  - `compose.combined.lyrics_block(document: Document) -> Document` (a slide lyrics sheet
    made ready for the combined file)
  - `compose.combined.combined_lyrics(day: date, parts: Sequence[SectionPart | SongPart], sheet: SheetProfile = PACKET_LYRICS) -> Built`

- [ ] **Step 1: Write the failing tests**

```python
"""Tests for the combined lyrics file."""

from datetime import date

from songsheets.compose import slide_lyrics
from songsheets.compose.combined import SectionPart, SongPart, combined_lyrics
from songsheets.docx_io import Document
from songsheets.service.model import Reading, ServiceSection, SongEntry
from tests.compose_helpers import LICENSE, all_lines, song_of, text_of, texts

DAY = date(2026, 1, 4)
SOURCE = (
    "{title: Lorem Ipsum}",
    "{composer: Dolor Sit}",
    "{copyright: 0000 Lorem Ipsum Publishing}",
    "{meta: ccli 0000000}",
    "{key: G}",
    "{x_roadmap: V1-C}",
    "{start_of_verse: Verse 1}",
    "[G]Lorem ipsum dolor",
    "{end_of_verse}",
    "{start_of_chorus}",
    "[C]Sit amet consectetur",
    "{end_of_chorus}",
)


def lyrics() -> Document:
    """Return the slide lyrics sheet of the Lorem source."""
    return slide_lyrics(song_of(*SOURCE)).document


def reading_part(heading: str = "CTW", *, lyrics_heading: bool = False) -> SectionPart:
    """Return a section with a reading of one leader line and one line everyone reads."""
    section = ServiceSection(
        line=1,
        heading=heading,
        reading=Reading("Lorem 1:2, 6", "ESV", text="x"),
        lyrics_heading=lyrics_heading,
    )
    return SectionPart(section, ("Lorem ipsum.", "All: Dolor sit."))


def entry(number: int, name: str, hymnal: str | None = None) -> SongEntry:
    """Return song line ``number``."""
    return SongEntry(line=number, number=number, name=name, keys=("G",), hymnal=hymnal)


EMPTY = Document((), lyrics().page)
PARTS = (
    reading_part(),
    SongPart(entry(1, "Amet Consectetur", hymnal="133"), EMPTY),
    SectionPart(ServiceSection(line=3, heading="Prayer Time")),
    SongPart(entry(2, "Lorem Ipsum"), EMPTY, lyrics()),
)


class TestCombinedLyrics:
    def test_a_reading_is_a_heading_paragraph_then_a_text_paragraph(self) -> None:
        """When a section has a reading, combined_lyrics should print two paragraphs for it.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange & Act
        paragraphs = combined_lyrics(DAY, PARTS).document.paragraphs

        # Assert
        heading, text = paragraphs[1], paragraphs[2]
        assert [text_of(line) for line in heading.lines] == ["Lorem 1:2, 6 ESV"]
        assert heading.spacing_after == 0
        assert all(run.bold for run in heading.lines[0].runs)
        assert [text_of(line) for line in text.lines] == ["Lorem ipsum.", "All: Dolor sit."]
        assert [run.bold for run in text.lines[1].runs] == [True, False]

    def test_a_section_with_no_reading_is_not_printed(self) -> None:
        """When a section has no reading, combined_lyrics should leave it out.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange & Act
        printed = texts(combined_lyrics(DAY, PARTS).document)

        # Assert
        assert "Prayer Time" not in printed
        assert not any(text.startswith("CTW") for text in printed)

    def test_a_lyrics_heading_is_printed_above_the_reference(self) -> None:
        """When a section asks for its heading, combined_lyrics should print it in bold first.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange
        parts = (reading_part("Responsive Reading", lyrics_heading=True),)

        # Act
        heading = combined_lyrics(DAY, parts).document.paragraphs[1]

        # Assert
        assert [text_of(line) for line in heading.lines] == [
            "Responsive Reading",
            "Lorem 1:2, 6 ESV",
        ]

    def test_a_hymnal_song_is_its_title_and_number(self) -> None:
        """When a song is from the hymnal, combined_lyrics should print its title and number.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange & Act
        paragraphs = combined_lyrics(DAY, PARTS).document.paragraphs

        # Assert
        (line,) = paragraphs[3].lines
        assert [(run.text, run.bold) for run in line.runs] == [
            ("Amet Consectetur", True),
            ("  #133", False),
        ]

    def test_a_song_printed_in_full_starts_a_column_with_only_its_title_bold(self) -> None:
        """When a song's words are printed, combined_lyrics should start a column, chorus not bold.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange & Act
        song = combined_lyrics(DAY, PARTS).document.paragraphs[4]

        # Assert
        assert song.column_break_before is True
        bold = [text_of(line) for line in song.lines if any(run.bold for run in line.runs)]
        assert bold == ["Lorem Ipsum"]
        assert "Sit amet consectetur" in [text_of(line) for line in song.lines]

    def test_a_songs_ccli_line_has_no_license_number(self) -> None:
        """When a song's words are printed, combined_lyrics should end them before the license.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange & Act
        printed = texts(combined_lyrics(DAY, PARTS).document)

        # Assert
        assert "CCLI Song # 0000000 \u00a9 0000 Lorem Ipsum Publishing" in printed
        assert not any(LICENSE in text for text in printed)

    def test_the_footer_carries_the_license_line(self) -> None:
        """When the file is built, combined_lyrics should give it the license footer.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange & Act
        footer = combined_lyrics(DAY, PARTS).document.footer

        # Assert
        assert footer is not None
        assert footer.center[0].text == f"CCLI License # {LICENSE}"

    def test_a_note_for_the_slide_builder_is_left_out(self) -> None:
        """When a song's slide lyrics hold a blank-slide note, combined_lyrics should drop it.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange
        noted = lyrics()
        lines = list(noted.paragraphs[0].lines)
        note = lines[2].__class__((lines[2].runs[0].__class__("[instrumental: blank slide]", 12),), 12)
        lines.insert(3, note)
        noted = Document((noted.paragraphs[0].__class__(tuple(lines)),), noted.page)
        parts = (SongPart(entry(1, "Lorem Ipsum"), EMPTY, noted),)

        # Act
        printed = texts(combined_lyrics(DAY, parts).document)

        # Assert
        assert not any(text.startswith("[") for text in printed)
        assert len(all_lines(combined_lyrics(DAY, parts).document)) > 3
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_combined_lyrics.py -q --no-testmon`
Expected: FAIL, `cannot import name 'combined_lyrics'`.

- [ ] **Step 3: Write the implementation**

Add to `src/songsheets/compose/combined.py` (import `lyrics_heading`, `text_lines` from
`readings`; `PACKET_LYRICS` from `profile`; `_without_license` from `compose.packet`; `re`):

```python
_SLIDE_NOTE = re.compile(r"^\[.*\]$")
"""A note meant for whoever builds the slides, such as ``[instrumental: blank slide]``."""


def lyrics_block(document: Document) -> Document:
    """Return a slide lyrics sheet made ready for a combined lyrics file (rules 3A item 11).

    Only the title, its first line, stays bold: a chorus is set like a verse there (rule
    changed 2026-12-10). A note for the slide builder is dropped with the spacer after it,
    so no empty block is left. The CCLI line stops before the license number.
    """
    lines = [line for paragraph in document.paragraphs for line in paragraph.lines]
    kept: list[Line] = []
    skip_blank = False
    for number, line in enumerate(lines):
        text = "".join(run.text for run in line.runs).strip()
        if skip_blank and not text:
            skip_blank = False
            continue
        skip_blank = False
        if _SLIDE_NOTE.match(text):
            skip_blank = True
            continue
        if number > 0:
            line = replace(
                line,
                runs=tuple(replace(run, bold=False) for run in line.runs),
                break_bold=False,
            )
        kept.append(_without_license(line) or line)
    return replace(document, paragraphs=(Paragraph(tuple(kept)),))


def combined_lyrics(
    day: date, parts: Sequence[SectionPart | SongPart], sheet: SheetProfile = PACKET_LYRICS
) -> Built:
    """Build the combined lyrics file: the readings, the hymnal songs' titles, the songs' words.

    A reading is two paragraphs: its heading (reference and translation, bold, no space
    after it) and its text. That shape is how the bulletin command tells a reading from a
    song. A section with no reading is not printed. A song with a hymnal number is a line
    of title and number. A song with ``lyrics`` is printed whole, starting a column.

    Raises:
        ComposeError: The license number is not set, or a part holds text a Word file
            cannot hold.

    """
    size = sheet.body_pt
    paragraphs = [_paragraph([line_of([Run(long_date(day), 12.0)], 12.0)])]
    for part in parts:
        if isinstance(part, SectionPart):
            reading = part.section.reading
            if reading is None:
                continue
            head: list[Line] = []
            if part.section.lyrics_heading:
                head.append(line_of([Run(part.section.heading, size, bold=True)], size))
            head.append(lyrics_heading(reading, sheet))
            paragraphs.append(replace(_paragraph(head), spacing_after=0))
            paragraphs.append(_paragraph(text_lines(part.paragraphs, sheet)))
        elif part.entry.hymnal is not None:
            runs = [Run(part.entry.name, size, bold=True), Run(f"  #{part.entry.hymnal}", size)]
            paragraphs.append(_paragraph([line_of(runs, size)]))
        elif part.lyrics is not None:
            block = lyrics_block(part.lyrics).paragraphs[0]
            paragraphs.append(_paragraph(block.lines, column_break=True))
    document = Document(
        tuple(paragraphs), page_setup(sheet), footer=license_footer(sheet), default_size=size
    )
    return Built(document, ())
```

`Line` joins the module's imports from `songsheets.docx_io`. A hymnal song prints the name
the service description gives it (`entry.name`), which is the song folder's name; the
command (Task 10) passes a `SongEntry` whose `name` is the song source's `{title}` when the
source has one, so the printed title is the hymn's own.

- [ ] **Step 4: Run the tests to see them pass**

Run: the Step 2 command. Expected: 8 passed. If the blank-slide test's way of building a
line does not match `docx_io`'s constructors, build the note line with
`Line((Run("[instrumental: blank slide]", 12),), 12)` and the paragraph with
`Paragraph(tuple(lines))`, importing both.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/compose tests/unit/test_compose_combined_lyrics.py
```

```bash
git commit -m "feat(compose): build a service's combined lyrics file"
```

---

### Task 9: Whether an existing combined file is the same

Decision 2. `compare.compare_files` renders both files and refuses a file with a footer.
A combined file is compared from its content instead.

**Files:**

- Modify: `src/songsheets/compare.py`
- Test: `tests/unit/test_compare_documents.py`

**Interfaces:**

- Consumes: `compare.text_rows`, `compare_rows`, `Comparison`; `docx_io.Document`.
- Produces:
  - `compare.Difference(same: bool, lines: tuple[str, ...])` (frozen dataclass)
  - `compare.document_difference(existing: Document, built: Document) -> Difference`

- [ ] **Step 1: Write the failing tests**

```python
"""Tests for telling whether an existing file is the document about to be written."""

from dataclasses import replace

from songsheets.compare import document_difference
from songsheets.docx_io import Document, Footer, Line, PageSetup, Paragraph, Run, from_bytes, to_bytes


def document(*texts: str, bold: bool = False, license_number: str = "00000") -> Document:
    """Return a one-paragraph document of ``texts`` with a license footer."""
    lines = tuple(Line((Run(text, 12, bold=bold),), 12) for text in texts)
    footer = Footer((Run(f"CCLI License # {license_number}", 6),), 12)
    return Document((Paragraph(lines, spacing_after=160),), PageSetup(), footer=footer)


class TestDocumentDifference:
    def test_a_file_written_from_the_same_document_is_the_same(self) -> None:
        """When the existing file was written from this document, the two should be the same.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        built = document("Lorem ipsum", "Dolor sit")
        existing = from_bytes(to_bytes(built))

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert difference.same
        assert difference.lines == ()

    def test_a_changed_line_is_listed(self) -> None:
        """When a line's words differ, document_difference should list that line.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        existing = document("Lorem ipsum", "Dolor sit amet")
        built = document("Lorem ipsum", "Dolor sit")

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert not difference.same
        assert any("Dolor" in line for line in difference.lines)

    def test_a_change_of_format_alone_is_said_in_words(self) -> None:
        """When only formatting differs, document_difference should say so, not call it the same.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        existing = document("Lorem ipsum", bold=True)
        built = document("Lorem ipsum")

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert not difference.same
        assert difference.lines == (
            "the words are the same; the formatting or the page setup differs",
        )

    def test_a_different_footer_is_a_difference(self) -> None:
        """When the footers differ, document_difference should say the footer differs.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        existing = document("Lorem ipsum", license_number="11111")
        built = document("Lorem ipsum")

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert not difference.same
        assert "the page footer differs" in difference.lines

    def test_a_missing_footer_is_a_difference(self) -> None:
        """When the existing file has no footer, document_difference should say so.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        built = document("Lorem ipsum")
        existing = replace(built, footer=None)

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert "the page footer differs" in difference.lines
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compare_documents.py -q --no-testmon`
Expected: FAIL, `cannot import name 'document_difference'`.

- [ ] **Step 3: Write the implementation**

Add to `src/songsheets/compare.py`:

```python
@dataclass(frozen=True)
class Difference:
    """Whether an existing file is the document about to be written, and how it differs."""

    same: bool
    lines: tuple[str, ...] = ()


_FORMAT_ONLY = "the words are the same; the formatting or the page setup differs"
_FOOTER = "the page footer differs"


def document_difference(existing: Document, built: Document) -> Difference:
    """Say whether ``existing`` is ``built``, from the files' content and with no rendering.

    This is how a combined file, which has a page footer, is judged "there and the same"
    (spec section 4.3). The two are the same when their paragraphs, page setup and footer
    are equal. Otherwise the lines whose words changed are listed; a difference in
    formatting or page setup alone is said in words, and a differing footer is named.
    A file an editor has opened and saved may read as different though it looks the same:
    that errs toward keeping the user's file.
    """
    if (
        existing.paragraphs == built.paragraphs
        and existing.page == built.page
        and existing.footer == built.footer
    ):
        return Difference(True)
    lines = list(compare_rows(text_rows(built), text_rows(existing)).lines(show_all=True))
    if existing.footer != built.footer:
        lines.append(_FOOTER)
    if not lines:
        lines.append(_FORMAT_ONLY)
    return Difference(False, tuple(lines))
```

`compare_rows(reference, sheet)` reports how `sheet` differs from `reference`; here the new
build is the reference and the existing file is the sheet, so a line the user added reads
as added. Check `Comparison.lines`'s wording against one real difference and, if it reads
backwards for this use, swap the two arguments and say which way in the docstring.

- [ ] **Step 4: Run the tests to see them pass**

Run: the Step 2 command. Expected: 5 passed. The first test also proves the round trip
`from_bytes(to_bytes(document)) == document` for a document with a footer; if it fails,
the fault is in `docx_io` and is fixed there, with a test in `tests/unit/test_docx_io.py`.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/compare.py tests/unit/test_compare_documents.py
```

```bash
git commit -m "feat(compare): judge a combined file the same from its content"
```

---

### Task 10: Read a service folder and build its files in memory

The first half of the command. It reads everything and builds everything, and writes
nothing. Any problem stops it here, before a file is touched.

**Files:**

- Create: `src/songsheets/commands/service.py`, `tests/service_folder.py`
- Test: `tests/unit/test_command_service_build.py`

**Interfaces:**

- Consumes: Tasks 1, 4, 5, 7, 8; `service.description.read_description`,
  `service.resolve.resolve`, `combined_file_names`, `planned_shortcuts`;
  `service.shortcuts.shortcut_bytes`; `notes.read_notes`, `pick`, `reading_hash`,
  `ParagraphRange`; `chordpro.read_file`; `docx_io.read_docx`, `to_bytes`.
- Produces:
  - `commands.service.Planned(target: Path, data: bytes, document: Document | None, shortcut_target: Path | None = None)`
    (frozen dataclass; `document` is None for a shortcut)
  - `commands.service.Plan(files: tuple[Planned, ...], notes: tuple[str, ...])`
  - `commands.service.plan_service(description: Path, songs_root: Path) -> Plan`
    (raises `CommandError`)
  - `tests/service_folder.py`: `make_service(root: Path, *, lines: Sequence[str] | None = None) -> Path`
    returning the path of the service description it wrote, with a Songs tree beside it
    and a `.txt` notes file.

- [ ] **Step 1: Write the test helper**

`tests/service_folder.py`:

```python
"""A Lorem service folder for tests: a description, a notes file and a Songs tree."""

from collections.abc import Sequence
from pathlib import Path

from songsheets.notes import reading_hash, text_paragraphs
from tests.service_tree import make_songs_tree

NOTES = "Lorem ipsum dolor.\n\nAll: Sit amet consectetur.\n\nAdipiscing elit sed.\n"
DESCRIPTION_NAME = "2026-01-04 service.txt"


def paragraphs_option(first: int, last: int) -> str:
    """Return the ``paragraphs`` option for paragraphs ``first`` to ``last`` of ``NOTES``."""
    texts = text_paragraphs(NOTES)[first - 1 : last]
    span = str(first) if first == last else f"{first}-{last}"
    return f"paragraphs {span} @{reading_hash(texts)}"


def default_lines(song: str, hymn: str) -> list[str]:
    """Return a description of one reading, one built song, one section and one hymn."""
    return [
        "date: 2026-01-04",
        "readings-from: notes.txt",
        "",
        f"item CTW | reading Lorem 1:2, 6 ESV | {paragraphs_option(1, 2)}",
        f"song {song} | key G",
        "item Prayer Time",
        f"song {hymn} | key G | hymnal 133",
    ]


def make_service(root: Path, *, lines: Sequence[str] | None = None) -> Path:
    """Make a service folder and a Songs tree under ``root``; return the description's path.

    The Songs tree is ``tests.service_tree.make_songs_tree``'s; with no ``lines`` the
    description uses its first two song folders.
    """
    songs = make_songs_tree(root)
    names = sorted(path.name for path in songs.iterdir() if (path / f"{path.name}.cho").is_file())
    folder = root / "services" / "2026-01-04"
    folder.mkdir(parents=True)
    (folder / "notes.txt").write_text(NOTES, encoding="utf-8")
    description = folder / DESCRIPTION_NAME
    text = "\n".join(lines if lines is not None else default_lines(names[0], names[1]))
    description.write_text(text + "\n", encoding="utf-8")
    return description
```

Read `tests/service_tree.py` first: use the song folder names it really makes (its
`SONG_FOLDERS`) and make sure the two chosen are plain song folders with a song source that
has chords, a `{key}` and words; if `write_source` writes a source without those, extend it
with an optional `body` argument rather than writing a second helper.

- [ ] **Step 2: Write the failing tests**

```python
"""Tests for reading a service folder and building its files in memory."""

from pathlib import Path

import pytest

from songsheets.commands import CommandError
from songsheets.commands.service import plan_service
from songsheets.docx_io import from_bytes
from tests.compose_helpers import texts
from tests.service_folder import default_lines, make_service


def planned_names(description: Path, root: Path) -> list[str]:
    """Return the names of the files a run would write for ``description``."""
    return [planned.target.name for planned in plan_service(description, root / "Songs").files]


class TestPlanService:
    def test_plans_the_two_files_and_a_shortcut_per_song(self, tmp_path: Path) -> None:
        """When a service has two songs, plan_service should plan both files and two shortcuts.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        names = planned_names(description, tmp_path)

        # Assert
        assert names[:2] == ["1-4-26 chords.docx", "1-4-26 Lyrics.docx"]
        assert [name.split("-", 1)[0] for name in names[2:]] == ["1", "2"]
        assert all(name.endswith(" - Shortcut.lnk") for name in names[2:])

    def test_writes_nothing(self, tmp_path: Path) -> None:
        """When a service is planned, plan_service should leave the service folder as it was.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        before = sorted(path.name for path in description.parent.iterdir())

        # Act
        plan_service(description, tmp_path / "Songs")

        # Assert
        assert sorted(path.name for path in description.parent.iterdir()) == before

    def test_the_reading_text_comes_from_the_notes_file(self, tmp_path: Path) -> None:
        """When a reading names paragraphs, plan_service should print their text.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        chords = plan_service(description, tmp_path / "Songs").files[0]

        # Assert
        printed = texts(from_bytes(chords.data))
        assert "Lorem ipsum dolor." in printed
        assert "All: Sit amet consectetur." in printed

    def test_a_changed_notes_file_stops_the_run_and_names_the_reading(
        self, tmp_path: Path
    ) -> None:
        """When the notes no longer match a reading's hash, plan_service should name the reading.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        (description.parent / "notes.txt").write_text("Changed.\n\nAlso changed.\n", "utf-8")

        # Act & Assert
        with pytest.raises(CommandError, match="Lorem 1:2, 6"):
            plan_service(description, tmp_path / "Songs")

    def test_a_song_with_no_folder_stops_the_run(self, tmp_path: Path) -> None:
        """When a song matches no folder, plan_service should raise CommandError naming it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(
            tmp_path, lines=["date: 2026-01-04", "", "song Nullus Cantus | key G"]
        )

        # Act & Assert
        with pytest.raises(CommandError, match="Nullus Cantus"):
            plan_service(description, tmp_path / "Songs")

    def test_no_lyrics_file_is_planned_when_the_description_says_none(
        self, tmp_path: Path
    ) -> None:
        """When the description says lyrics-file: none, plan_service should plan no lyrics file.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        lines = description.read_text(encoding="utf-8").splitlines() + ["lyrics-file: none"]
        description.write_text("\n".join(lines) + "\n", encoding="utf-8")

        # Act
        names = planned_names(description, tmp_path)

        # Assert
        assert "1-4-26 Lyrics.docx" not in names

    def test_a_capo_builds_the_lower_chart_and_prints_the_cue(self, tmp_path: Path) -> None:
        """When a song line has a capo, plan_service should print the capo cue on its chart.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        text = description.read_text(encoding="utf-8").replace("| key G\n", "| key Bb | capo 3\n", 1)
        description.write_text(text, encoding="utf-8")

        # Act
        chords = plan_service(description, tmp_path / "Songs").files[0]

        # Assert
        assert any("capo 3 (Bb)" in text for text in texts(from_bytes(chords.data)))
```

- [ ] **Step 3: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_service_build.py -q --no-testmon`
Expected: FAIL at import, `No module named 'songsheets.commands.service'`.

- [ ] **Step 4: Write the first half of `src/songsheets/commands/service.py`**

```python
"""`sheets service`: build a Sunday's combined files and shortcuts from its description."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from songsheets import chordpro
from songsheets.commands import CommandError
from songsheets.compose import ComposeError, slide_lyrics
from songsheets.compose.combined import SectionPart, SongPart, combined_chords, combined_lyrics
from songsheets.compose.packet import packet_chart, pasted_chart
from songsheets.docx_io import Document, DocxError, read_docx, to_bytes
from songsheets.notes import NotesError, ParagraphRange, pick, read_notes, reading_hash
from songsheets.service.description import read_description
from songsheets.service.model import Reading, ServiceError, ServiceSection
from songsheets.service.resolve import (
    ResolvedService,
    ResolvedSong,
    combined_file_names,
    planned_shortcuts,
    resolve,
)
from songsheets.service.shortcuts import shortcut_bytes
from songsheets.service.songs import SongLookupError


@dataclass(frozen=True)
class Planned:
    """One file a run would write: where, its bytes, and its document when it is a Word file."""

    target: Path
    data: bytes
    document: Document | None
    shortcut_target: Path | None = None


@dataclass(frozen=True)
class Plan:
    """Everything a run would write, built in memory, and what the builds have to say."""

    files: tuple[Planned, ...]
    notes: tuple[str, ...]


def _reading_paragraphs(
    reading: Reading, numbered: tuple[str, ...] | None
) -> tuple[str, ...]:
    """Return a reading's text as paragraphs: typed in the description, or from the notes.

    Raises:
        CommandError: The notes file is missing or was edited so the paragraphs no longer
            match the hash the description keeps; the reading is named.

    """
    if reading.text is not None:
        return tuple(part.strip() for part in reading.text.split("\n") if part.strip())
    wanted = reading.paragraphs
    if wanted is None or numbered is None:
        raise CommandError(f"the reading {reading.name()} has no text and no notes file to take it from")
    try:
        texts = pick(numbered, ParagraphRange(wanted.first, wanted.last))
    except NotesError as error:
        raise CommandError(f"the reading {reading.name()}: {error}") from error
    if reading_hash(texts) != wanted.hash:
        raise CommandError(
            f"the reading {reading.name()}: paragraphs {wanted.first}-{wanted.last} of the notes "
            "file no longer hold the text they did when the service description was written. "
            "Run `sheets paragraphs` on the notes file and update the line."
        )
    return texts


def _song_part(song: ResolvedSong, print_words: bool, notes: list[str]) -> SongPart:
    """Build one song's chart, and its slide lyrics when the lyrics file prints its words."""
    entry = song.entry
    try:
        source = chordpro.read_file(song.source)
        if song.chart is not None:
            built = pasted_chart(read_docx(song.chart), song.chart.name)
        else:
            cues = tuple(cue for cue in (entry.capo_cue(), entry.note) if cue)
            built = packet_chart(
                source, entry.chart_keys(), skip=entry.skip, hymnal=entry.hymnal, cues=cues
            )
        lyrics = slide_lyrics(source, skip=entry.skip).document if print_words else None
    except (ComposeError, DocxError, chordpro.ChordProError, OSError) as error:
        raise CommandError(f"song {entry.number}, {entry.name}: {error}") from error
    notes.extend(f"song {entry.number}, {entry.name}: {note}" for note in built.notes)
    title = (source.title or "").strip() or entry.name
    return SongPart(replace(entry, name=title), built.document, lyrics)


def _parts(resolved: ResolvedService, notes: list[str]) -> list[SectionPart | SongPart]:
    """Return the service's sections and songs in order, each built."""
    numbered: tuple[str, ...] | None = None
    if resolved.readings_from is not None:
        try:
            numbered = read_notes(resolved.readings_from).paragraphs
        except NotesError as error:
            raise CommandError(str(error)) from error
    with_words = {id(song) for song in resolved.lyrics_songs()}
    parts: list[SectionPart | SongPart] = []
    for item in resolved.items:
        if isinstance(item, ServiceSection):
            reading = item.reading
            texts = _reading_paragraphs(reading, numbered) if reading is not None else ()
            parts.append(SectionPart(item, texts))
        else:
            print_words = id(item) in with_words and item.entry.hymnal is None
            parts.append(_song_part(item, print_words, notes))
    return parts


def plan_service(description: Path, songs_root: Path) -> Plan:
    """Read a service description and build every file its run would write, in memory.

    Nothing is written. The Word files come first (chords, then lyrics), then one shortcut
    per song in service order.

    Raises:
        CommandError: The description, a song, the notes file or a reading cannot be used;
            the message names it.

    """
    try:
        service = read_description(description)
        resolved = resolve(service, songs_root, description.parent)
    except (ServiceError, SongLookupError, OSError) as error:
        raise CommandError(str(error)) from error
    notes = list(service.warnings)
    parts = _parts(resolved, notes)
    names = combined_file_names(service.date)
    try:
        chords = combined_chords(service.date, parts).document
        files = [Planned(description.parent / names.chords, to_bytes(chords), chords)]
        if service.lyrics_file:
            lyrics = combined_lyrics(service.date, parts).document
            files.append(Planned(description.parent / names.lyrics, to_bytes(lyrics), lyrics))
    except (ComposeError, DocxError) as error:
        raise CommandError(str(error)) from error
    for shortcut in planned_shortcuts(resolved):
        files.append(Planned(shortcut.path, shortcut_bytes(shortcut.target), None, shortcut.target))
    return Plan(tuple(files), tuple(notes))
```

Check three things against the code before running: `ResolvedService.lyrics_songs()`
returns the same `ResolvedSong` objects as `items` (if it returns `SongEntry` values,
compare by `entry.number` instead of `id`); the name of the error `chordpro.read_file`
raises; and whether `Reading.text` uses `\n` between lines.

- [ ] **Step 5: Run the tests to see them pass**

Run: the Step 3 command. Expected: 7 passed.

- [ ] **Step 6: Commit**

```bash
git add src/songsheets/commands/service.py tests/service_folder.py tests/unit/test_command_service_build.py
```

```bash
git commit -m "feat(service): read a service folder and build its files in memory"
```

---

### Task 11: Judge every file, then write

The second half of the command, and the part that protects the user's edits.

For each planned file the command decides one of:

| State | Meaning | Without `--overwrite` | With `--overwrite` | With `--overwrite --discard-edits` |
|---|---|---|---|---|
| missing | not there | write | write | write |
| same | there and the same as the build | leave; say so | leave | leave |
| stale build | differs; matches the written record | stop | back up, replace | back up, replace |
| hand-edited | differs; does not match the record, or has none | stop | **stop** | back up, replace |
| shortcut elsewhere | a shortcut of that name points at another folder | stop | stop | stop |

Rules (spec section 12.4, the `service` rows; decision 3):

- Everything is judged before anything is written. A stop writes nothing at all.
- A stop names each file that stopped it, says which state it is in, and for a Word file
  lists how it differs (Task 9), at most 12 lines per file.
- Lock files are checked for every file that would be written, before anything is written.
- After each write the file is recorded (Task 2).
- A file that is the same but has no record, or a stale record, is recorded too, so the
  next run knows it. (A run stopped after two of three files, run again, finds them the
  same.)
- After writing, each Word file's page count is printed, from OnlyOffice when it is
  installed and otherwise from LibreOffice with a note saying which; when both are there
  and disagree, both counts are printed.
- Exit status 0 when everything was written or was already the same; 1 on a stop.

**Files:**

- Modify: `src/songsheets/commands/service.py`, `src/songsheets/cli.py`
- Test: `tests/unit/test_command_service_write.py`,
  `tests/integration/test_command_service_rendered.py`

**Interfaces:**

- Consumes: Tasks 2, 3, 9, 10; `files.write_new`, `replace_with_backup`, `ensure_unlocked`,
  `judge_written`, `record_written`, `Written`, `FileSafetyError`;
  `service.shortcuts.judge_shortcut`, `ShortcutState`; `profile.songs_root`;
  `commands.Command`.
- Produces:
  - `commands.service.State` (enum): `MISSING`, `SAME`, `STALE`, `EDITED`, `ELSEWHERE`
  - `commands.service.Judged(planned: Planned, state: State, differences: tuple[str, ...] = ())`
  - `commands.service.judge(planned: Planned) -> Judged`
  - `commands.service.run_service(description: Path, songs_root: Path, *, overwrite: bool, discard_edits: bool, echo: Callable[[str], None], count_pages: Callable[[Path], str | None]) -> int`
  - `commands.service.page_counts(docx: Path) -> str | None`
  - `commands.service.COMMAND: Command`

- [ ] **Step 1: Write the failing tests**

```python
"""Tests for judging a service's files and writing them without destroying an edit."""

from pathlib import Path

import pytest

from songsheets.commands.service import State, judge, plan_service, run_service
from songsheets.files import lock_path
from tests.service_folder import make_service

CHORDS = "1-4-26 chords.docx"
LYRICS = "1-4-26 Lyrics.docx"


def run(description: Path, root: Path, *, overwrite: bool = False, discard: bool = False) -> tuple[int, list[str]]:
    """Run the command with no page counting; return its exit status and what it said."""
    said: list[str] = []
    code = run_service(
        description,
        root / "Songs",
        overwrite=overwrite,
        discard_edits=discard,
        echo=said.append,
        count_pages=lambda docx: None,
    )
    return code, said


def edit_by_hand(path: Path) -> bytes:
    """Change a written file as an editor would; return the bytes it now holds."""
    data = path.read_bytes() + b"edited"
    path.write_bytes(data)
    return data


def change_the_inputs(description: Path) -> None:
    """Change the service description so the next build differs from the last."""
    text = description.read_text(encoding="utf-8").replace("item Prayer Time", "item Prayer")
    description.write_text(text, encoding="utf-8")


class TestRunService:
    def test_a_first_run_writes_every_file(self, tmp_path: Path) -> None:
        """When nothing exists yet, run_service should write the files and exit 0.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 0
        assert (description.parent / CHORDS).is_file()
        assert (description.parent / LYRICS).is_file()
        assert len(list(description.parent.glob("*.lnk"))) == 2
        assert any(line.startswith(f"wrote {CHORDS}") for line in said)

    def test_a_second_run_with_nothing_changed_writes_nothing(self, tmp_path: Path) -> None:
        """When every file is the same, run_service should write nothing and say each is the same.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        before = {path.name: path.stat().st_mtime_ns for path in description.parent.iterdir()}

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 0
        assert {path.name: path.stat().st_mtime_ns for path in description.parent.iterdir()
                if path.name in before and path.is_file()} == {
            name: stamp for name, stamp in before.items()
            if (description.parent / name).is_file()
        }
        assert f"{CHORDS}: the same as this build" in said

    def test_a_stale_build_stops_the_run_without_overwrite(self, tmp_path: Path) -> None:
        """When a file differs and no flag is given, run_service should write nothing at all.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        old = (description.parent / CHORDS).read_bytes()
        (description.parent / LYRICS).unlink()
        change_the_inputs(description)

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 1
        assert (description.parent / CHORDS).read_bytes() == old
        assert not (description.parent / LYRICS).exists()
        assert any(CHORDS in line and "--overwrite" in line for line in said)

    def test_overwrite_replaces_a_stale_build_after_a_backup(self, tmp_path: Path) -> None:
        """When a stale build is overwritten, run_service should back it up, then replace it.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        old = (description.parent / CHORDS).read_bytes()
        change_the_inputs(description)

        # Act
        code, _ = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 0
        assert (description.parent / CHORDS).read_bytes() != old
        backups = list((description.parent / "_backups").glob("1-4-26 chords *.docx"))
        assert [backup.read_bytes() for backup in backups] == [old]

    def test_overwrite_alone_never_replaces_a_hand_edited_file(self, tmp_path: Path) -> None:
        """When a file was edited by hand, run_service with --overwrite should stop and keep it.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        edited = edit_by_hand(description.parent / CHORDS)
        change_the_inputs(description)

        # Act
        code, said = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 1
        assert (description.parent / CHORDS).read_bytes() == edited
        assert any("edited by hand" in line and "--discard-edits" in line for line in said)

    def test_a_hand_edit_stops_the_other_files_too(self, tmp_path: Path) -> None:
        """When one file is hand-edited, run_service should not write the run's other files.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        edit_by_hand(description.parent / CHORDS)
        lyrics = (description.parent / LYRICS).read_bytes()
        change_the_inputs(description)

        # Act
        run(description, tmp_path, overwrite=True)

        # Assert
        assert (description.parent / LYRICS).read_bytes() == lyrics

    def test_discard_edits_backs_up_the_edited_file_and_replaces_it(
        self, tmp_path: Path
    ) -> None:
        """When both flags are given, run_service should keep the edit in _backups and replace.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        edited = edit_by_hand(description.parent / CHORDS)

        # Act
        code, _ = run(description, tmp_path, overwrite=True, discard=True)

        # Assert
        assert code == 0
        backups = list((description.parent / "_backups").glob("1-4-26 chords *.docx"))
        assert [backup.read_bytes() for backup in backups] == [edited]

    def test_a_file_the_tool_never_wrote_counts_as_hand_edited(self, tmp_path: Path) -> None:
        """When a differing file has no record, run_service with --overwrite should keep it.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        (description.parent / CHORDS).write_bytes(b"the user's own file")

        # Act
        code, _ = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 1
        assert (description.parent / CHORDS).read_bytes() == b"the user's own file"

    def test_a_stopped_run_is_finished_by_running_again(self, tmp_path: Path) -> None:
        """When an earlier run wrote some files, run_service should write only the missing ones.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        chords = (description.parent / CHORDS).stat().st_mtime_ns
        (description.parent / LYRICS).unlink()

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 0
        assert (description.parent / LYRICS).is_file()
        assert (description.parent / CHORDS).stat().st_mtime_ns == chords
        assert any(line.startswith(f"wrote {LYRICS}") for line in said)

    def test_a_lock_file_stops_the_run_before_anything_is_written(self, tmp_path: Path) -> None:
        """When a file to write is open in an editor, run_service should write nothing.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        lock_path(description.parent / LYRICS).write_text("", encoding="utf-8")

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 1
        assert not (description.parent / CHORDS).exists()
        assert any(".~lock." in line for line in said)

    def test_a_shortcut_pointing_elsewhere_stops_the_run(self, tmp_path: Path) -> None:
        """When a shortcut of the same name opens another folder, run_service should stop.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        shortcut = next(
            planned for planned in plan_service(description, tmp_path / "Songs").files
            if planned.document is None
        )
        from songsheets.service.shortcuts import shortcut_bytes

        shortcut.target.write_bytes(shortcut_bytes(tmp_path))

        # Act
        code, said = run(description, tmp_path, overwrite=True, discard=True)

        # Assert
        assert code == 1
        assert not (description.parent / CHORDS).exists()
        assert any(shortcut.target.name in line and "points at" in line for line in said)


class TestJudge:
    def test_a_missing_file_is_missing(self, tmp_path: Path) -> None:
        """When the target is not there, judge should say MISSING.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        planned = plan_service(description, tmp_path / "Songs").files[0]

        # Act
        judged = judge(planned)

        # Assert
        assert judged.state is State.MISSING

    def test_a_file_that_is_not_a_word_file_is_hand_edited(self, tmp_path: Path) -> None:
        """When the existing file cannot be read as a Word file, judge should say EDITED.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        planned = plan_service(description, tmp_path / "Songs").files[0]
        planned.target.write_bytes(b"not a word file")

        # Act
        judged = judge(planned)

        # Assert
        assert judged.state is State.EDITED
        assert judged.differences
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_service_write.py -q --no-testmon`
Expected: FAIL, `cannot import name 'State'`.

- [ ] **Step 3: Write the second half of `src/songsheets/commands/service.py`**

New imports: `argparse`, `enum`, `sys`, `Callable` from `collections.abc`; from
`songsheets` `files`, `render`; from `songsheets.compare` `document_difference`; from
`songsheets.files` `FileSafetyError`, `Written`; from `songsheets.profile` `songs_root`;
from `songsheets.render.process` `work_folder`; from `songsheets.service.shortcuts`
`ShortcutState`, `judge_shortcut`; from `songsheets.commands` `Command`.

```python
_MAX_DIFFERENCES = 12
"""How many lines of difference are printed for one file before the rest are counted."""


class State(enum.Enum):
    """How a file a run would write stands against what is already there."""

    MISSING = "missing"
    SAME = "the same as this build"
    STALE = "an older build"
    EDITED = "edited by hand"
    ELSEWHERE = "a shortcut that points somewhere else"


@dataclass(frozen=True)
class Judged:
    """A planned file, its state, and how the existing file differs from the build."""

    planned: Planned
    state: State
    differences: tuple[str, ...] = ()


def judge(planned: Planned) -> Judged:
    """Judge a planned file against the file already at its target.

    A Word file that differs from the build is an older build when it still holds what a
    command last wrote there, and edited by hand otherwise: when it was changed since, or
    was never written by a command, or cannot be read as a Word file.
    """
    target = planned.target
    if not target.exists():
        return Judged(planned, State.MISSING)
    if planned.document is None:
        assert planned.shortcut_target is not None
        judgment = judge_shortcut(target, planned.shortcut_target)
        if judgment.state is ShortcutState.SAME:
            return Judged(planned, State.SAME)
        where = judgment.points_at or "a place that cannot be read"
        return Judged(planned, State.ELSEWHERE, (f"it points at {where}",))
    if target.read_bytes() == planned.data:
        return Judged(planned, State.SAME)
    try:
        difference = document_difference(read_docx(target), planned.document)
    except DocxError as error:
        return Judged(planned, State.EDITED, (f"it cannot be read as a Word file: {error}",))
    if difference.same:
        return Judged(planned, State.SAME)
    state = State.STALE if files.judge_written(target) is Written.UNCHANGED else State.EDITED
    return Judged(planned, state, difference.lines)


def _blocked(judged: Judged, overwrite: bool, discard_edits: bool) -> str | None:
    """Return why this file stops the run, or None when it does not."""
    name = judged.planned.target.name
    if judged.state is State.ELSEWHERE:
        return f"{name}: a shortcut of this name is already here and {judged.differences[0]}"
    if judged.state is State.STALE and not overwrite:
        return (
            f"{name}: an older build is here and differs from this one. "
            "Rerun with --overwrite to back it up and replace it."
        )
    if judged.state is State.EDITED and not (overwrite and discard_edits):
        return (
            f"{name}: this file was edited by hand since it was built, or was not built by "
            "this command. Carry the edits into the service description or the songs, then "
            "rerun with --overwrite --discard-edits to back it up and replace it."
        )
    return None


def _difference_lines(judged: Judged) -> list[str]:
    """Return how the existing file differs, capped, each line indented."""
    shown = [f"    {line}" for line in judged.differences[:_MAX_DIFFERENCES]]
    more = len(judged.differences) - len(shown)
    if more > 0:
        shown.append(f"    and {more} more")
    return shown


def run_service(
    description: Path,
    songs_root: Path,
    *,
    overwrite: bool,
    discard_edits: bool,
    echo: Callable[[str], None],
    count_pages: Callable[[Path], str | None],
) -> int:
    """Build a service's files and write the ones that are missing or may be replaced.

    Every file is built and judged before anything is written; a file that may not be
    replaced, a shortcut pointing elsewhere or a lock file stops the run with nothing
    written. Returns 0 when every file was written or was already the same, 1 on a stop.

    Raises:
        CommandError: The service cannot be read or built (from :func:`plan_service`).

    """
    plan = plan_service(description, songs_root)
    for note in plan.notes:
        echo(f"note: {note}")
    judged = [judge(planned) for planned in plan.files]
    stops = [
        (item, reason) for item in judged if (reason := _blocked(item, overwrite, discard_edits))
    ]
    if stops:
        for item, reason in stops:
            echo(reason)
            for line in _difference_lines(item):
                echo(line)
        echo("nothing was written")
        return 1
    to_write = [item for item in judged if item.state is not State.SAME]
    try:
        files.ensure_unlocked([item.planned.target for item in to_write])
    except FileSafetyError as error:
        echo(str(error))
        echo("nothing was written")
        return 1
    for item in judged:
        target, data = item.planned.target, item.planned.data
        try:
            if item.state is State.SAME:
                echo(f"{target.name}: the same as this build")
            elif item.state is State.MISSING:
                files.write_new(target, data)
                echo(f"wrote {target.name}")
            else:
                backup = files.replace_with_backup(target, data)
                kept = f" (the old one is _backups/{backup.name})" if backup else ""
                echo(f"wrote {target.name}{kept}")
            if item.planned.document is not None:
                files.record_written(target, target.read_bytes())
        except FileSafetyError as error:
            echo(f"stopped at {target.name}: {error}")
            return 1
    for item in judged:
        if item.planned.document is not None:
            counted = count_pages(item.planned.target)
            if counted:
                echo(f"{item.planned.target.name}: {counted}")
    return 0


def page_counts(docx: Path) -> str | None:
    """Return a file's page count as the user will see it, or None when nothing can draw it.

    OnlyOffice's count is given when OnlyOffice is installed, because that is where the
    file is opened and printed. LibreOffice's is given beside it when the two disagree, and
    alone, with a note, when OnlyOffice is missing.
    """
    counts: dict[render.Engine, int] = {}
    for engine in (render.Engine.ONLYOFFICE, render.Engine.LIBREOFFICE):
        try:
            with work_folder(quiet_removal=True) as work:
                counts[engine] = render.render(docx, work, engine=engine).page_count
        except render.RenderError:
            continue
    only, libre = counts.get(render.Engine.ONLYOFFICE), counts.get(render.Engine.LIBREOFFICE)
    if only is None and libre is None:
        return None
    if only is None:
        return f"{libre} pages in LibreOffice (OnlyOffice was not found, so this may differ from what you print)"
    if libre is not None and libre != only:
        return f"{only} pages in OnlyOffice ({libre} in LibreOffice)"
    return f"{only} pages in OnlyOffice"


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "description", type=Path, metavar="<service.txt>", help="the service description"
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace an older build of a file, after copying it into _backups",
    )
    parser.add_argument(
        "--discard-edits",
        action="store_true",
        help="with --overwrite: also replace a file that was edited by hand (it is backed up first)",
    )


def _run(args: argparse.Namespace) -> int:
    if args.discard_edits and not args.overwrite:
        raise CommandError("--discard-edits needs --overwrite")
    try:
        root = songs_root()
    except ValueError as error:
        raise CommandError(str(error)) from error
    return run_service(
        args.description,
        root,
        overwrite=args.overwrite,
        discard_edits=args.discard_edits,
        echo=print,
        count_pages=page_counts,
    )


COMMAND = Command(
    name="service",
    summary="build a Sunday's combined chords file, lyrics file and song shortcuts",
    description=(
        "Read a service description and write, in its folder, the combined chords file, the "
        "combined lyrics file and one shortcut per song. It never imports a song: a song "
        "with no song source stops it. Nothing is replaced without --overwrite, and a file "
        "edited by hand is not replaced even then unless --discard-edits is also given; "
        "every replaced file is first copied into _backups."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
```

`render.render` returns a `Rendering` whose `page_count` is read here inside the work
folder's block, so the folder may be removed afterward. If `render.render` for the
OnlyOffice engine needs Ghostscript to count pages and Ghostscript is missing, the
`RenderError` is caught and that engine is skipped, as intended.

- [ ] **Step 4: Register the command**

In `src/songsheets/cli.py`: import `service` beside `check` and `paragraphs` and add
`service.COMMAND` to `COMMANDS`, after `paragraphs.COMMAND`.

- [ ] **Step 5: Run the unit tests to see them pass**

Run: the Step 2 command, and the CLI's own tests:
`python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_service_write.py tests/unit/test_cli.py -q --no-testmon`
Expected: all pass. `tests/unit/test_cli.py` may list the commands by name; add `service`
where it does.

- [ ] **Step 6: Write the rendered end-to-end test**

`tests/integration/test_command_service_rendered.py`:

```python
"""End-to-end test of `sheets service`: the files it writes pass the house format check."""

from pathlib import Path

import pytest

from songsheets.check import check_file
from songsheets.cli import main
from songsheets.commands.check import count_pages
from songsheets.profile import SONGS_ENV
from tests.service_folder import make_service

pytestmark = pytest.mark.xdist_group("libreoffice")


class TestSheetsService:
    def test_the_written_files_break_no_rule_and_fit_one_page_each(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When `sheets service` runs on a Lorem service, main should write files that pass check.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        description = make_service(tmp_path)
        monkeypatch.setenv(SONGS_ENV, str(tmp_path / "Songs"))

        # Act
        code = main(["service", str(description)])

        # Assert
        assert code == 0
        for name in ("1-4-26 chords.docx", "1-4-26 Lyrics.docx"):
            report = check_file(description.parent / name, count_pages=count_pages)
            assert report.findings == [], name
        assert "pages in" in capsys.readouterr().out
```

Match `Report`'s field name for its findings and `count_pages`'s signature to
`songsheets.check` and `songsheets.commands.check` as built; the `CCLI_LICENSE_ENV`
variable must also be set for this test (use the same fixture the other integration tests
use, or `monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)`).

- [ ] **Step 7: Run it**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/integration/test_command_service_rendered.py -q --no-testmon`
Expected: 1 passed. A rule the checker reports here is a real fault in Task 7 or Task 8:
fix the builder, not the test.

- [ ] **Step 8: Commit**

```bash
git add src/songsheets/commands/service.py src/songsheets/cli.py tests/unit/test_command_service_write.py tests/integration/test_command_service_rendered.py tests/unit/test_cli.py
```

```bash
git commit -m "feat(service): add sheets service, which never replaces a hand edit"
```

---

### Task 12: The spec and the README

Documentation only; no code. Each edit is in place and short.

**Files:**

- Modify: `docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md`, `README.md`

- [ ] **Step 1: Section 4.3, the `service` row.** Replace the row's text with: "Build the
  combined chords file, the combined lyrics file and the shortcuts. (The large print file
  joins when large print is built, section 11 step 7.) It never imports: a song with no
  source stops it, and the `service-files` skill imports that song first. `--overwrite`
  replaces an older build of a file after a backup; a file edited by hand since it was
  built is replaced only with `--overwrite --discard-edits` (section 7.2). It prints each
  Word file's page count as OnlyOffice draws it."

- [ ] **Step 2: Section 7.2.** Add a bullet after the `--overwrite` steps: "**A hand edit
  is recognized (added 2026-12-17).** Each command that writes a combined file records the
  SHA-256 of what it wrote in `_backups/written.json`. A file that differs from a new build
  is an *older build* when it still matches that record, and *edited by hand* when it does
  not or has no record. `--overwrite` replaces an older build. It stops at a file edited
  by hand, listing how the file differs, unless `--discard-edits` is given too; the edited
  file is then backed up and replaced. Reason: on 2026-12-17 a rebuild was copied over a
  file the user had edited seconds before, twice; a backup existed both times and did not
  help, because nothing said an edit was there."

- [ ] **Step 3: Section 4.4.** Replace the "Open point for the `service` plan" paragraph
  with: "**Hymnal songs in the combined lyrics file (decided 2026-12-17).** A song with
  `hymnal <n>` prints there as one line, its title and `#<n>`, where it falls in the
  order. A service whose songs are all from the hymnal still gets a lyrics file with its
  readings; `lyrics-file: none` still writes none." Then add, after "What the combined
  lyrics file prints besides songs": "A reading is two paragraphs there: its heading
  (reference and translation, bold) with no space after it, then its text. The bulletin
  command (a separate project) tells a reading from a song by that shape, and stops when
  the file has song words and no license line in its footer, so the lyrics file carries
  the same footer as the chords file. A line the congregation reads starts with a bold
  `All:`; its text is regular type when the leader reads one part and everyone the next
  (rules document 3A item 5, amended 2026-12-17)."

- [ ] **Step 4: Section 4.4, "Fitting in two passes".** Add at its end, as a new
  paragraph: "**Findings from the 2026-12-20 service, for the `fit` and large print
  plans.** (1) A last page holding one column of text that cannot reasonably be compacted
  into the page before goes in the right-hand column, with one more column break in front
  of it (rules document 3A item 9e). (2) `fit` renders with OnlyOffice, where the user
  prints: LibreOffice drew the 2026-12-20 large print file on five pages and OnlyOffice on
  six. (3) After every change that moves text (a footer line, a column break, a size),
  look again at the last page for a few stray lines. (4) A header note line too wide for
  its column at 14 pt is set at 12 pt (rules document 2.7 item 1). (5) A spacer above a
  section may be set one point smaller to pull two hanging lines back. (6) A repeat cue
  joined to the chord line under it comes first on the line and may drop the word 'then'."

- [ ] **Step 5: Section 6 or 10, rendering.** Where the external programs are listed
  (section 10), add: "OnlyOffice Desktop Editors (`x2t.exe`, found under
  `C:\Program Files\ONLYOFFICE\DesktopEditors\converter` or named by `SONGSHEETS_X2T`),
  for the page count `sheets service` prints: it is the editor the user reads and prints
  from. It is optional; without it the count comes from LibreOffice and says so."

- [ ] **Step 6: Section 11's table.** The row "The combined chords file and
  `sheets service`" already names this plan with the state "Planned" (set when the plan
  was written). Change the state to "Built" (this step runs after Task 11). Leave `fit`
  and Large print as "Not planned".

- [ ] **Step 7: Section 12.4.** Add three rows to the table, beside the other `service`
  rows:
  - "`service --overwrite` where the combined chords file was edited by hand since it was
    built | the run stops and writes nothing; the file is named as edited by hand and its
    differences are listed; its bytes are unchanged"
  - "The same with `--overwrite --discard-edits` | the edited file is copied into
    `_backups`, then replaced"
  - "Lorem service: the combined lyrics file | each reading is a heading paragraph and a
    text paragraph; a hymnal song is a line of title and number; the footer holds the
    license line"

- [ ] **Step 8: Section 14.** Update "Built and merged" to include `sheets service` and
  "Three commands run today"; under "What to do next" add, after item 4: "5. Plan `fit`
  and large print, starting from the findings at the end of section 4.4's 'Fitting in two
  passes'." Set "Last updated" to the day this task is done.

- [ ] **Step 9: `README.md`.** In the build-step table, mark the service command done, and
  add one line under "How it works": "**Service.** `sheets service <service.txt>` builds a
  Sunday's combined chords file, combined lyrics file and song shortcuts. It will not
  replace a file you edited by hand unless you tell it to twice."

- [ ] **Step 10: Check the documents and commit**

Run: `uv run pre-commit run --files docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md README.md`
Expected: every hook passes (markdownlint, the song-words check, the private-terms check).

```bash
git add docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md README.md
```

```bash
git commit -m "docs: record sheets service and the 2026-12-20 findings in the spec"
```

---

## After the last task

- [ ] Run the whole suite once:
  `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest -q --no-testmon`
  Expected: every test passes; none of the earlier tests changed.
- [ ] Run `uv run ruff check src tests`, `uv run ruff format --check src tests`,
  `uv run mypy src tests` and `uv run lint-imports`. Expected: clean, contracts kept.
- [ ] Try it on the real 2026-12-20 service, in a copy: copy the service folder to a
  scratch folder, write a service description for it there (readings with `text:` or with
  `sheets paragraphs` on its notes file), and run `uv run sheets service <description>`.
  Compare the two files it writes with the hand-finished ones in the real folder, and list
  for the user what differs. Do not run it in the real folder.
- [ ] Move this plan to `docs/superpowers/plans/Implemented/` (the `/organize-docs` skill).

## Self-review notes

- **Spec coverage.** Section 4.3's `service` row: Tasks 10, 11. Section 4.4 songs options
  (`key`, `arrangement` through `resolve`, `capo`, `note`, `chart`, `skip`, `hymnal`):
  Tasks 4, 5, 10. Service sections, readings, `text:`, `paragraphs` and the hash check,
  `lyrics-heading`: Tasks 6, 8, 10. `lyrics-file: none` and `skip last N`: Task 10 through
  `Service.lyrics_file` and `lyrics_songs()`. Title with a hymnal number: Task 4. Section
  7.2: Tasks 2, 11. Section 12.4 `service` rows (differs, shortcut elsewhere, stopped run
  finished, `--overwrite`, lock file, second run): Task 11. Footer row and CCLI line row:
  Tasks 4, 7, 8. Combined file names: `combined_file_names`, already built.
- **Not covered, on purpose:** the fitting passes and their 12.4 rows, the large print
  file, the "adds a blank line before each reading" second pass of the lyrics file, and
  the column-start rows for the 2026-11-22 and 2026-12-06 services. All are `fit` or large
  print.
- **Types.** `SectionPart`, `SongPart` (Task 7) are used by Tasks 8 and 10 with the same
  fields. `Planned`, `Plan` (Task 10) are used by Task 11. `Written`, `judge_written`,
  `record_written` (Task 2) by Task 11. `document_difference` returns `Difference(same,
  lines)` (Task 9), read by `judge` in Task 11. `packet_chart`'s keyword names (`skip`,
  `hymnal`, `cues`) match its call in Task 10.

## Resume State

- **Last task done:** none. The plan is written and not started.
- **Written against:** `main` at `62cb0e4`.
- **Checkboxes:** all open.
- **Next:** run `/review-plan` on this file, then Task 1.
- **Caveats:**
  - The code blocks were written from public signatures, not run. The places most likely
    to need a small correction are named in each task ("Check ... against the code").
  - Task 1 overlaps the `sheets meta` and `sheets build` plans, neither written yet: all
    three want the `SONGSHEETS_SONGS` reader. Build only one of them at a time.
  - Task 4's two width tests need their titles tuned to Arial's real widths before the
    implementation is written.
  - Decisions 2, 3, 4 and 7 under "Decisions this plan makes" go beyond the spec as
    written. The user asked for the hand-edit safeguard and the OnlyOffice page count on
    2026-12-17; decisions 2 and 4 are this plan's own and are worth a look at review.
