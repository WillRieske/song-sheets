# Song Sheets `sheets service` Command Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Reviewed 2026-12-18** (/review-plan, scatter review,
`reviews/2026-12-17-song-sheets-service-command/synthesis.md`); all 52 findings applied.

**Before building:** this plan was written on 2026-12-17 against `main` at `62cb0e4`. Run
`/review-plan` on it first if `main` has moved, and always before the first task: the code
blocks below were written from the modules' public signatures (listed under
"Dependencies"), not run.

**Spec:** `2026-11-21-song-sheet-tooling-design.md` (section 4.3 the `service` row, section
4.4, section 7.2, section 11 build step 5, section 12.4 the `service` rows).

**Goal:** Build `sheets service <service.txt> [--overwrite] [--discard-edits] [--hymnal <code> | --no-hymnal]`, which turns a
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
2026-12-20 service taught about both, and Task 13 writes them into the spec.

## Key terms

| Term | Meaning |
|---|---|
| **Combined chords file** | `<m-d-yy> chords.docx`: the service's readings, section headings and every song's chart, in order (rules document 3A). |
| **Combined lyrics file** | `<m-d-yy> lyrics.docx`: the readings and the words the congregation needs, for whoever builds the slides, and the file the bulletin command reads. |
| **Packet chart** | One song's chart as it prints inside a combined chords file: packet sizes, the hymnal number after the title, capo and note cues on the road map line, and a CCLI line with no license number (the license is in the page footer). |
| **Pasted chart** | An existing chart named by `chart: <variant>`, put into the combined file as it is, with the license number taken off its CCLI line. |
| **Written record** | `_backups/written.json` beside the files a command writes: for each file name, the SHA-256 of the bytes the tool last wrote there. |
| **Hand-edited** | A file whose bytes no longer match the written record: someone changed it after the tool wrote it. A file with no record at all is treated the same way. |
| **Stale build** | A file that still matches the written record but differs from what the tool would write now (the inputs changed). It holds no hand edit. |
| **Hymnal setting** | Which hymnal a service uses, by its short code (`TWC`). Hymnal numbers are printed only when one is chosen. It comes from the first of: the command line, the service description, the church's defaults file. |
| **Church defaults file** | `service-defaults.txt`, kept in a church's own folder above its service folders. It holds `hymnal: TWC`. It is the user's file, outside the repository. |
| **Hymnal index** | `<Songs>/__About, Other/Hymnals/<CODE>.tsv`: each hymn's number, first line and tune, made from listing pages saved from hymnary.org. |
| **Leader and All** | A reading read in parts: the leader's lines are regular type; a line the congregation reads starts with a bold `All:` and its text is regular or bold (rules document 3A item 5, as amended 2026-12-17). |

## Global Constraints

- **Python 3.12** through `uv`; the package is `songsheets`, `src/` layout. **No runtime
  dependencies.**
- **Layers** (import-linter, `pyproject.toml`): `cli` > `commands` > `compose | compare` >
  `check | importers | notes | service` > `chordpro | placement | docx_io | files | render`
  > `chords` > `metrics` > `profile`. A module never imports upward. `compose` may import
  `service`, `notes`, `chordpro`, `chords`, `docx_io`, `metrics` and `profile`. `compose`
  does not read or write files: it takes and returns documents, as before. This is kept by
  review, not by import-linter (the `layers` contract puts `compose` above `files` and
  `render` and has no `forbidden` contract).
- **Properties.** Names listed in Dependencies without parentheses are properties
  (`sheet.column_width`, `reading.name`), not methods.
- **CCLI license in tests.** `tests/unit/conftest.py` offers the fixture `lorem_license`
  (sets `CCLI_LICENSE_ENV` to `LICENSE`); nothing is autouse. A test module that builds a
  chart, a combined file or a plan opts in with
  `pytestmark = pytest.mark.usefixtures("lorem_license")`. The rendered integration test
  sets the variable itself with `monkeypatch.setenv`.
- **Lint before staging.** Run `uv run ruff format <changed files>` and
  `uv run ruff check <changed files>` before `git add`, so the pre-commit hook does not
  rewrite staged files. Lines are at most 100 characters (E501 is selected and the
  formatter does not fix it).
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
  is not replaced even with `--overwrite` alone (it needs `--discard-edits` too; Task 2,
  Task 12).
- **Unit test style** (`~/.claude/development-methodology.md`, "Unit test style"): each test
  has a docstring `When <condition>, <function> should <result>.` and a
  `Function under test:` line; one test class per function under test; `# Arrange`,
  `# Act`, `# Assert` sections; helpers for repeated setup.
- **US spelling.** Plain words in messages: say "edited by hand", not a coined term.
- **Commits:** conventional commits, one per task, staged and committed in separate
  commands. No attribution lines.

## Decisions this plan makes

Each is a choice the spec left open or that the 2026-12-20 service forced. They are written
into the spec in Task 13.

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
4. **Hymnal numbers are printed only when a hymnal is chosen (decided with the user,
   2026-12-17).** The choice is a hymnal's short code and comes from the first of: the
   command line (`--hymnal TWC`, or `--no-hymnal`), a `hymnal:` line in the service
   description, the church's defaults file `service-defaults.txt` at or above the service
   folder, and otherwise nothing, which prints no numbers. A song's number in the chosen
   hymnal is the first of: the service line's `hymnal <n>`, the song source's
   `{meta: hymnal <CODE> <n>}`, the hymnal's index (Task 14), where only an exact match of
   the title to a hymn's first line sets a number (a title that only starts a first line is
   a note, decision 12). With a hymnal chosen, a song that has a number prints it after its
   title in the chords file, and in the lyrics file is one line, title and `#<n>`, in place
   of its words. That line is kept even for a hymnal song in the tail that
   `lyrics-file: skip last N` leaves out: the option governs a song's words, not its title
   line, because the bulletin command takes a hymn's printed title from that line (matched
   by number). A song with no number is treated as not in the hymnal. With no hymnal chosen, a service line's `hymnal <n>` prints
   nothing and the run says so. Task 10 holds the order as a table; Task 13 writes it into
   the spec, the README and the command's help, and the run prints which hymnal it used
   and where the choice came from.
5. **Every heading in the combined lyrics file is a one-line paragraph.** A reading is a
   bold one-line heading paragraph (reference and translation) with no space after it, then
   the text paragraph; with `lyrics-heading`, the section heading is its own bold one-line
   paragraph above the reference's. The bulletin command (`classify_lyrics`) reads an
   all-bold first line with more lines after it as a song, so a two-line heading would make
   it skip the reading's text. Task 13 records this in spec 4.4 (the `lyrics-heading` row).
6. **Both combined files carry the license footer** (rules 1.5 item 4): `CCLI License #
   <number>` centered at 6 pt, the page number at 12 pt. The bulletin command stops when
   the lyrics file has song words and no license line in its footer.
7. **Page counts come from OnlyOffice when it is installed.** The command prints each Word
   file's page count from an OnlyOffice rendering, falling back to LibreOffice with a note.
   When both are there and disagree, it says so.
8. **A pasted chart is pasted as it is.** Only the license number is taken off its CCLI
   line; it is not given the chosen hymnal number (its number is whatever it already shows),
   and the run notes "song N, name: the pasted chart is not given the hymnal number". The
   caller owns its first paragraph's column break and the page setup. Task 13 records it in
   spec 4.4 (the `chart:` option).
9. **In the combined chords file a reading's heading and text share one paragraph,** as the
   prototype does (rules document 3A item 2 reads as two paragraphs; Task 13 records the
   difference in the spec). The lyrics file is different: decision 5.
10. **`Difference.lines` holds only the lines that differ,** never a "the same" summary; it
    is empty only when the documents are the same (Task 9). Task 12 prints a legend once per
    stopped file ("added: in your file only; removed: in the new build only").
11. **A shortcut that points elsewhere is replaced under `--overwrite`,** after a dated
    backup, as spec 4.3 says ("shortcuts included"). Without `--overwrite` it stops the run
    and the message names the remedy. Shortcuts are not in the written record, so
    `--discard-edits` is not needed for them. Task 13 records it in the spec's 4.3 row.
12. **An index match on a title's start alone is a note, not a number.** Only an exact
    title-to-first-line match sets a hymnal number from the index, because a number changes
    what the congregation reads in both combined files. A start-only match adds the note
    "song N, <name>: might be hymn 133; add `{meta: hymnal TWC 133}` to the song source to
    use it" (Task 14).
13. **A file that is the same by content but has different bytes is not recorded as
    written.** `read_docx` models only part of a Word file, so a file re-saved by an editor
    or edited in ways the model drops reads as "the same". Recording it would make the next
    run call it a stale build and replace it without `--discard-edits`. Only bytes the tool
    itself produced are recorded (Task 12).

## Findings handed to later plans

Not built here. Task 13 writes each into the spec so the `fit` and large print plans start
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

- `songsheets.profile`: `SheetProfile` (`column_width`, a property in millipoints: 273 600
  for `PACKET`; `title_pt`,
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
  `model.Service` (`date`, `items`, `lyrics_file`, `skip_last`, `warnings`; properties
  `songs` and `lyrics_songs`; `hymnal`, the `hymnal:` line's code, is added by Task 10),
  `SongEntry` (`name`, `number`, `keys`, `capo`, `note`, `chart`, `skip`, `hymnal`;
  properties `chart_keys` and `capo_cue`), `ServiceSection` (`heading`, `note`, `reading`,
  `lyrics_heading`), `Reading` (`reference`, `translation`, `text`; property `name`;
  `paragraphs` is a `Paragraphs(first, last, hash)` record, not a range),
  `ServiceError`; `resolve.resolve(service, songs_root, service_folder) -> ResolvedService`
  (`service`, `folder`, `readings_from`, `items`; properties `songs` and `lyrics_songs`,
  which return the same `ResolvedSong` objects as `items`), `ResolvedSong` (`entry`, `folder`,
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
  (`FIXTURES`); `tests/unit/conftest.py` offers the fixture `lorem_license` (sets
  `CCLI_LICENSE_ENV` to `LICENSE`). Nothing is autouse: a test module that builds a chart,
  combined file or plan opts in with `pytestmark = pytest.mark.usefixtures("lorem_license")`.

**One shared piece.** The spec (section 10) says the first of the `sheets meta` and
`sheets build` plans adds the function that reads `SONGSHEETS_SONGS`. Neither is built.
Task 1 adds it here as `profile.songs_root()`. If one of those plans is built first and
has added a function for it, skip Task 1 and use that function's name in Task 11.

## File Structure

| File | Responsibility |
|---|---|
| `src/songsheets/profile.py` (modify) | `songs_root()`: the Songs folder from `SONGSHEETS_SONGS`. |
| `src/songsheets/files.py` (modify) | The written record, and `judge_written` telling a hand-edited file from a stale build. |
| `src/songsheets/render/onlyoffice.py` (create) | Convert a `.docx` to PDF with OnlyOffice's `x2t.exe`. |
| `src/songsheets/render/__init__.py`, `programs.py` (modify) | `Engine.ONLYOFFICE`, the `ONLYOFFICE` program. |
| `src/songsheets/compose/packet.py` (create) | `packet_chart`, `pasted_chart`. |
| `src/songsheets/compose/chart.py`, `header.py` (modify) | Let `_chart` take the sheet's packet options; `closing_lines` without the license number. |
| `src/songsheets/compose/lyrics.py` (modify) | `slide_lyrics(..., with_license=True)`: a combined lyrics file passes `False` so a song's words come without the CCLI license number (Task 4). |
| `src/songsheets/compose/readings.py` (create) | Section headings, reading headings, reading text with `All:`. |
| `src/songsheets/compose/combined.py` (create) | `combined_chords`, `combined_lyrics`, the license footer. |
| `src/songsheets/service/hymnal.py` (create) | The hymnal setting: the order of precedence, the church defaults file, a song's number. |
| `src/songsheets/service/hymnal_index.py`, `commands/hymnal_index.py` (create) | A hymnal's index from saved hymnary.org pages, and matching a title to it. |
| `src/songsheets/compare.py` (modify) | `document_difference`: same or how two documents differ, footer included. |
| `src/songsheets/commands/service.py` (create) | The command: read, build, judge, write, report. |
| `src/songsheets/cli.py` (modify) | Register the command. |
| `tests/unit/test_*.py`, `tests/integration/test_command_service_rendered.py` | Tests for each module above: a new module gets its own test file; a change to an existing module goes into that module's existing test file (Task 1's go into `tests/unit/test_profile.py`; Task 3's dispatch test into `tests/unit/test_render_render.py`; Task 5's into `tests/unit/test_compose_packet.py`). The exception is Task 2: `tests/unit/test_files.py` is large, so the written record gets `tests/unit/test_files_written_record.py`. New test files start with `from __future__ import annotations`. |
| `tests/integration/test_render_onlyoffice.py` (create) | Runs the real `x2t.exe` (marked `local`). There is no stand-in converter: Task 3's failure-path tests stub `run_limited` instead. |
| `tests/unit/test_hymnal_precedence_documented.py` (create) | Holds the spec, the README and the command's help to the same hymnal order (Task 13). |
| `tests/service_folder.py` (create) | Helper that writes a Lorem service folder: description, notes file, songs tree. |
| `tests/service_tree.py` (modify) | `write_source` takes an optional `body` so a Lorem song can have chords and words (Task 11). |
| `tests/hymnal_pages.py` (create) | `listing_page(rows)`: a Lorem hymnary.org listing page built in code, so no `.html` fixture is needed (Task 14). |
| `tests/compose_helpers.py` (modify) | `license_words_in(texts)`: true when any text holds "CCLI License" (Tasks 4, 8, 11). |

---

### Task 1: The Songs folder setting

**Files:**

- Modify: `src/songsheets/profile.py` (`SONGS_ENV` beside `CCLI_LICENSE_ENV`; `songs_root`
  after `ccli_license`)
- Test: `tests/unit/test_profile.py` (modify: a new `TestSongsRoot` class beside
  `TestCcliLicense`)

**Interfaces:**

- Consumes: nothing.
- Produces: `profile.SONGS_ENV: str = "SONGSHEETS_SONGS"`;
  `profile.songs_root() -> Path` (raises `ValueError` with a message for the user).

- [x] **Step 1: Write the failing tests**

`tests/unit/test_profile.py` already has `import pytest` and `from songsheets import profile`.
Add `from pathlib import Path` to its imports (after `import dataclasses`), and add this
class right after `TestCcliLicense`:

```python
class TestSongsRoot:
    """Tests for :func:`songsheets.profile.songs_root`."""

    def test_returns_the_folder_the_variable_names(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the variable names an existing folder, songs_root should return it.

        Function under test: :func:`songsheets.profile.songs_root`
        """
        # Arrange
        monkeypatch.setenv(profile.SONGS_ENV, f"  {tmp_path}  ")

        # Act
        root = profile.songs_root()

        # Assert
        assert root == tmp_path

    @pytest.mark.parametrize("value", [None, "", "   "], ids=["unset", "empty", "blank"])
    def test_an_unset_variable_says_how_to_set_it(
        self, value: str | None, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the variable is unset, empty or blank, songs_root should raise naming it.

        Function under test: :func:`songsheets.profile.songs_root`
        """
        # Arrange
        if value is None:
            monkeypatch.delenv(profile.SONGS_ENV, raising=False)
        else:
            monkeypatch.setenv(profile.SONGS_ENV, value)

        # Act & Assert
        with pytest.raises(ValueError, match="SONGSHEETS_SONGS"):
            profile.songs_root()

    def test_a_folder_that_is_not_there_is_refused(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the variable names no folder, songs_root should raise ValueError.

        Function under test: :func:`songsheets.profile.songs_root`
        """
        # Arrange
        monkeypatch.setenv(profile.SONGS_ENV, str(tmp_path / "missing"))

        # Act & Assert
        with pytest.raises(ValueError, match="is not a folder"):
            profile.songs_root()

    def test_a_file_is_refused(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """When the variable names a file, songs_root should raise ValueError.

        Function under test: :func:`songsheets.profile.songs_root`
        """
        # Arrange
        file = tmp_path / "a.txt"
        file.write_text("lorem", encoding="utf-8")
        monkeypatch.setenv(profile.SONGS_ENV, str(file))

        # Act & Assert
        with pytest.raises(ValueError, match="is not a folder"):
            profile.songs_root()
```

- [x] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_profile.py -q --no-testmon -k TestSongsRoot`
Expected: FAIL, `AttributeError: module 'songsheets.profile' has no attribute 'SONGS_ENV'`.

- [x] **Step 3: Write the implementation**

In `src/songsheets/profile.py`, put `SONGS_ENV` right after `CCLI_LICENSE_ENV` (with its
docstring):

```python
SONGS_ENV: str = "SONGSHEETS_SONGS"
"""The user environment variable that holds the Songs folder's path (spec section 10)."""
```

and add `songs_root` after `ccli_license`:

```python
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

Add `from pathlib import Path` to the module's imports (`profile.py` has no such import now;
put it after `from dataclasses import dataclass`).

- [x] **Step 4: Run the tests to see them pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_profile.py -q --no-testmon`
Expected: all pass.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/profile.py tests/unit/test_profile.py
```

```bash
git commit -m "feat(profile): read the Songs folder from SONGSHEETS_SONGS"
```

---

> **As built (`1ad17be`):** matches plan.

### Task 2: The written record

The tool must know whether a file it is about to replace still holds what the tool last
wrote. `_backups` is already on the list of folders no command reads as a song, so the
record lives there.

**Files:**

- Modify: `src/songsheets/files.py` (new section at the end; one sentence added to the module
  docstring)
- Test: `tests/unit/test_files_written_record.py` (a separate file: `tests/unit/test_files.py`
  is already about 2,000 lines)

**Interfaces:**

- Consumes: nothing new.
- Produces:
  - `files.RECORD_NAME: str = "written.json"`
  - `files.record_written(target: Path, data: bytes) -> None`
  - `files.Written` (enum): `NEVER` (no record for this file), `UNCHANGED` (the file is the
    bytes last written), `EDITED` (it is not).
  - `files.judge_written(target: Path) -> Written`
  - A `WriteError` from `record_written` means "the file was written, but its record was not
    saved"; the command (Task 12) reports it that way.

- [x] **Step 1: Write the failing tests**

```python
"""Tests for the record of what the tool last wrote, and for judging a file against it."""

from __future__ import annotations

from pathlib import Path

import pytest

from songsheets.files import (
    RECORD_NAME,
    WriteError,
    Written,
    judge_written,
    record_written,
)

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
        written_file(tmp_path, "1-4-26 lyrics.docx", b"dolor")

        # Assert
        assert judge_written(first) is Written.UNCHANGED

    def test_a_second_record_replaces_the_first(self, tmp_path: Path) -> None:
        """When a file is recorded again, record_written should keep only the newer bytes.

        Function under test: :func:`songsheets.files.record_written`
        """
        # Arrange
        target = written_file(tmp_path)

        # Act
        newer = written_file(tmp_path, data=b"dolor sit")

        # Assert
        assert newer == target
        assert judge_written(target) is Written.UNCHANGED

    def test_a_corrupt_record_is_replaced_by_the_next_record(self, tmp_path: Path) -> None:
        """When the record cannot be read, record_written should write a good one.

        Function under test: :func:`songsheets.files.record_written`
        """
        # Arrange
        target = written_file(tmp_path)
        (tmp_path / "_backups" / RECORD_NAME).write_text("{not json", encoding="utf-8")

        # Act
        record_written(target, DATA)

        # Assert
        assert judge_written(target) is Written.UNCHANGED

    def test_a_file_in_the_way_of_the_backups_folder_raises_write_error(
        self, tmp_path: Path
    ) -> None:
        """When _backups cannot be made, record_written should raise WriteError.

        Function under test: :func:`songsheets.files.record_written`
        """
        # Arrange
        (tmp_path / "_backups").write_text("lorem", encoding="utf-8")
        target = tmp_path / "1-4-26 chords.docx"
        target.write_bytes(DATA)

        # Act & Assert
        with pytest.raises(WriteError, match="could not be saved"):
            record_written(target, DATA)

    def test_a_failed_rename_leaves_no_temporary_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the record cannot be renamed into place, record_written should clean up.

        Function under test: :func:`songsheets.files.record_written`
        """
        # Arrange
        target = tmp_path / "1-4-26 chords.docx"
        target.write_bytes(DATA)

        def refuse(move: object, destination: Path, before_try: object = None) -> None:
            raise PermissionError("lorem")

        monkeypatch.setattr("songsheets.files._rename_patiently", refuse)

        # Act
        with pytest.raises(WriteError):
            record_written(target, DATA)

        # Assert
        assert list((tmp_path / "_backups").iterdir()) == []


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

    @pytest.mark.parametrize(
        "text",
        ["{not json", "[1, 2]", '"lorem"', "null"],
        ids=["not json", "a list", "a string", "null"],
    )
    def test_a_record_that_cannot_be_read_counts_as_no_record(
        self, tmp_path: Path, text: str
    ) -> None:
        """When the record is not valid JSON or not an object, judge_written should say NEVER.

        Function under test: :func:`songsheets.files.judge_written`
        """
        # Arrange
        target = written_file(tmp_path)
        (tmp_path / "_backups" / RECORD_NAME).write_text(text, encoding="utf-8")

        # Act
        judged = judge_written(target)

        # Assert
        assert judged is Written.NEVER

    def test_a_missing_file_raises_oserror(self, tmp_path: Path) -> None:
        """When a recorded file is gone, judge_written should raise OSError.

        Function under test: :func:`songsheets.files.judge_written`
        """
        # Arrange
        target = written_file(tmp_path)
        target.unlink()

        # Act & Assert
        with pytest.raises(OSError):
            judge_written(target)
```

- [x] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_files_written_record.py -q --no-testmon`
Expected: FAIL at import, `cannot import name 'RECORD_NAME'`.

- [x] **Step 3: Write the implementation**

First, add `import enum`, `import hashlib` and `import json` to the imports of
`src/songsheets/files.py` (ruff's isort fixes the order: `enum` and `hashlib` after
`ctypes`, `json` after `itertools`), and add one sentence to the end of the module docstring:
"A small record of SHA-256 hashes, kept in ``_backups``, says what a command last wrote, so
a later run can tell a hand edit from an old build."

Then add at the end of the module:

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


def _record_not_saved(path: Path, error: OSError) -> str:
    """Return the message for a record that could not be written."""
    return f"{path}: the record of written files could not be saved: {error}"


def record_written(target: Path, data: bytes) -> None:
    """Note that ``target`` now holds ``data``, written by a command.

    The record is the tool's own file and is rewritten freely (spec section 7.2 covers the
    user's files, not this one). It is written under a temporary name and renamed.

    Raises:
        WriteError: The record could not be written; no temporary file is left. The command
            treats this as "the file was written, but its record was not saved".

    """
    record = _read_record(target)
    record[target.name] = hashlib.sha256(data).hexdigest()
    path = _record_path(target)
    text = json.dumps(record, indent=2, sort_keys=True) + "\n"
    try:
        path.parent.mkdir(exist_ok=True)
        temporary = _write_temp(path.parent, text.encode("utf-8"))
    except OSError as error:
        raise WriteError(_record_not_saved(path, error)) from error
    try:
        _rename_patiently(temporary.replace, path)
    except OSError as error:
        _remove_quietly(temporary)
        raise WriteError(_record_not_saved(path, error)) from error
    except BaseException:
        _remove_quietly(temporary)
        raise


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

- [x] **Step 4: Run the tests to see them pass**

Run: the Step 2 command. Expected: all pass.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/files.py tests/unit/test_files_written_record.py
```

```bash
git commit -m "feat(files): record what a command wrote, to recognize a hand edit"
```

---

> **As built (`ff7e963`):** diverged — record_written uses BACKUPS_FOLDER, raises WriteError instead of rewriting when an existing written.json cannot be read (a missing or corrupt one is still replaced), and has three more tests; reason: Minor findings of the Task 2 review, controller ruling (fix minors now).

### Task 3: The OnlyOffice engine

The user opens and prints every sheet in OnlyOffice Desktop Editors. Its converter,
`x2t.exe`, takes one argument: an XML file naming the input, the output, the output format
(513 is PDF) and the folder that holds its font index `AllFonts.js`. Called with two bare
paths it fails with `error code="open"`, because it has no fonts.

**Files:**

- Create: `src/songsheets/render/onlyoffice.py`
- Modify: `src/songsheets/render/programs.py` (the `ONLYOFFICE` program, `__all__`),
  `src/songsheets/render/__init__.py` (`Engine.ONLYOFFICE`, the branch in `render`, the
  imports, `__all__`, the two docstrings)
- Test: `tests/unit/test_render_onlyoffice.py` (create: the parameter file, the font index,
  the failure paths with `run_limited` stubbed as `tests/unit/test_render_libreoffice.py`
  does, and that `SONGSHEETS_X2T` is honored),
  `tests/unit/test_render_render.py` (modify: `render(..., engine=Engine.ONLYOFFICE)` calls
  `onlyoffice_to_pdf`),
  `tests/integration/test_render_onlyoffice.py` (create: runs the real converter; marked
  `local`, so it fails, never skips, where OnlyOffice is missing, and CI runs
  `-m "not local"`)

**Interfaces:**

- Consumes: `render.process.run_limited`, `work_folder`, `copy_to_new_file`, `output_tail`;
  `render.programs.Program`, `find_program`; `render.errors.RenderFailedError`,
  `ProgramMissingError`.
- Produces:
  - `render.programs.ONLYOFFICE: Program`
  - `render.onlyoffice.ONLYOFFICE_TIMEOUT_S: float = 120.0`
  - `render.onlyoffice.fonts_folder(environ: Mapping[str, str] | None = None) -> Path`
  - `render.onlyoffice.params_xml(source: Path, target: Path, fonts: Path) -> str`
  - `render.onlyoffice.onlyoffice_to_pdf(docx: Path, out_dir: Path, *,
    timeout_s: float = ONLYOFFICE_TIMEOUT_S) -> Path`
  - `render.Engine.ONLYOFFICE`; `render.render(..., engine=Engine.ONLYOFFICE)` uses it.

A stand-in `x2t.exe` is not written: a `.py` file cannot be started as the converter (the
program is run directly, not through Python), so the failure paths are tested with
`run_limited` replaced by a function that reads the parameter file and writes (or does not
write) the PDF it names.

- [x] **Step 1: Write the failing unit tests**

```python
"""Unit tests for songsheets.render.onlyoffice, with the converter's process stubbed out."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from xml.etree import ElementTree

import pytest

from songsheets.render import onlyoffice
from songsheets.render.errors import ProgramMissingError, RenderFailedError, RenderTimeoutError
from songsheets.render.onlyoffice import fonts_folder, onlyoffice_to_pdf, params_xml
from songsheets.render.process import Finished
from songsheets.render.programs import ONLYOFFICE, find_program


class _FakeX2t:
    """A stand-in for ``run_limited``: reads the parameter file, writes the PDF it names."""

    def __init__(self, *, write_pdf: bool = True, raises: Exception | None = None) -> None:
        self.write_pdf = write_pdf
        self.raises = raises
        self.calls = 0
        self.timeout_s = 0.0
        self.temp_dir: Path | None = None
        self.temp_dir_existed = False
        self.work: Path | None = None

    def __call__(
        self,
        program: str,
        args: Sequence[str],
        *,
        timeout_s: float,
        cwd: Path | None = None,
        temp_dir: Path | None = None,
    ) -> Finished:
        self.calls += 1
        self.timeout_s = timeout_s
        self.temp_dir = temp_dir
        self.temp_dir_existed = temp_dir is not None and temp_dir.is_dir()
        params = Path(args[1])
        self.work = params.parent
        if self.raises is not None:
            raise self.raises
        if self.write_pdf:
            made = ElementTree.parse(params).getroot().findtext("m_sFileTo")
            Path(str(made)).write_bytes(b"%PDF-lorem")
        return Finished("", "", 0.0)


@pytest.fixture
def installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point OnlyOffice at a stand-in converter file and a font index; return a .docx to use."""
    converter = tmp_path / "x2t.exe"
    converter.write_bytes(b"")
    monkeypatch.setenv("SONGSHEETS_X2T", str(converter))
    fonts = tmp_path / "appdata" / "ONLYOFFICE" / "DesktopEditors" / "data" / "fonts"
    fonts.mkdir(parents=True)
    (fonts / "AllFonts.js").write_text("", encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    docx_folder = tmp_path / "in"
    docx_folder.mkdir()
    docx = docx_folder / "lorem.docx"
    docx.write_bytes(b"lorem")
    return docx


def _out_folder(tmp_path: Path) -> Path:
    """Make and return an empty output folder."""
    folder = tmp_path / "out"
    folder.mkdir()
    return folder


class TestParamsXml:
    def test_names_the_files_the_format_and_the_fonts(self, tmp_path: Path) -> None:
        """When given the three paths, params_xml should name each and ask for a PDF.

        Function under test: :func:`songsheets.render.onlyoffice.params_xml`
        """
        # Arrange
        source = tmp_path / "in put.docx"
        target = tmp_path / "out.pdf"
        fonts = tmp_path / "fonts"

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
        with pytest.raises(ProgramMissingError, match="Open OnlyOffice once"):
            fonts_folder({"LOCALAPPDATA": str(tmp_path)})


class TestOnlyofficeProgram:
    def test_the_environment_variable_names_the_converter(self, tmp_path: Path) -> None:
        """When SONGSHEETS_X2T names a file, find_program should return it for OnlyOffice.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange
        converter = tmp_path / "x2t.exe"
        converter.write_bytes(b"")

        # Act
        found = find_program(ONLYOFFICE, environ={"SONGSHEETS_X2T": str(converter)})

        # Assert
        assert found == converter


class TestOnlyofficeToPdf:
    def test_writes_the_pdf_and_leaves_the_input_folder_alone(
        self, tmp_path: Path, installed: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the converter makes a PDF, onlyoffice_to_pdf should copy it to out_dir.

        Function under test: :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`
        """
        # Arrange
        fake = _FakeX2t()
        monkeypatch.setattr(onlyoffice, "run_limited", fake)
        out_dir = _out_folder(tmp_path)

        # Act
        pdf = onlyoffice_to_pdf(installed, out_dir)

        # Assert
        assert pdf == out_dir / "lorem.pdf"
        assert pdf.read_bytes() == b"%PDF-lorem"
        assert [path.name for path in installed.parent.iterdir()] == ["lorem.docx"]
        assert fake.work is not None
        assert not fake.work.exists()
        assert fake.temp_dir_existed
        assert fake.temp_dir is not None
        assert fake.temp_dir.parent == fake.work

    def test_passes_the_time_limit_on(
        self, tmp_path: Path, installed: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When given timeout_s, onlyoffice_to_pdf should hand it to the process runner.

        Function under test: :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`
        """
        # Arrange
        fake = _FakeX2t()
        monkeypatch.setattr(onlyoffice, "run_limited", fake)

        # Act
        onlyoffice_to_pdf(installed, _out_folder(tmp_path), timeout_s=1.0)

        # Assert
        assert fake.timeout_s == 1.0

    def test_an_existing_target_is_refused_and_kept(
        self, tmp_path: Path, installed: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the target exists, onlyoffice_to_pdf should raise FileExistsError, run nothing.

        Function under test: :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`
        """
        # Arrange
        fake = _FakeX2t()
        monkeypatch.setattr(onlyoffice, "run_limited", fake)
        out_dir = _out_folder(tmp_path)
        existing = out_dir / "lorem.pdf"
        existing.write_bytes(b"dolor")

        # Act
        with pytest.raises(FileExistsError):
            onlyoffice_to_pdf(installed, out_dir)

        # Assert
        assert existing.read_bytes() == b"dolor"
        assert fake.calls == 0

    def test_a_target_that_appears_during_the_run_is_not_overwritten(
        self, tmp_path: Path, installed: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the target appears after the first check, onlyoffice_to_pdf should keep it.

        Function under test: :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`
        """
        # Arrange
        out_dir = _out_folder(tmp_path)
        appeared = out_dir / "lorem.pdf"
        fake = _FakeX2t()

        def run_and_appear(
            program: str,
            args: Sequence[str],
            *,
            timeout_s: float,
            cwd: Path | None = None,
            temp_dir: Path | None = None,
        ) -> Finished:
            finished = fake(program, args, timeout_s=timeout_s, cwd=cwd, temp_dir=temp_dir)
            appeared.write_bytes(b"dolor")
            return finished

        monkeypatch.setattr(onlyoffice, "run_limited", run_and_appear)

        # Act
        with pytest.raises(FileExistsError):
            onlyoffice_to_pdf(installed, out_dir)

        # Assert
        assert appeared.read_bytes() == b"dolor"

    def test_no_pdf_made_is_a_render_failure(
        self, tmp_path: Path, installed: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the converter exits 0 but writes no PDF, onlyoffice_to_pdf should raise.

        Function under test: :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`
        """
        # Arrange
        monkeypatch.setattr(onlyoffice, "run_limited", _FakeX2t(write_pdf=False))
        out_dir = _out_folder(tmp_path)

        # Act
        with pytest.raises(RenderFailedError, match="wrote no PDF for lorem.docx"):
            onlyoffice_to_pdf(installed, out_dir)

        # Assert
        assert list(out_dir.iterdir()) == []

    def test_a_timeout_leaves_nothing_behind(
        self, tmp_path: Path, installed: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the converter runs too long, onlyoffice_to_pdf should raise and leave no files.

        Function under test: :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`
        """
        # Arrange
        fake = _FakeX2t(raises=RenderTimeoutError("OnlyOffice", 1.0))
        monkeypatch.setattr(onlyoffice, "run_limited", fake)
        out_dir = _out_folder(tmp_path)

        # Act
        with pytest.raises(RenderTimeoutError):
            onlyoffice_to_pdf(installed, out_dir, timeout_s=1.0)

        # Assert
        assert list(out_dir.iterdir()) == []
        assert fake.work is not None
        assert not fake.work.exists()
        assert [path.name for path in installed.parent.iterdir()] == ["lorem.docx"]

    def test_a_missing_input_is_refused(self, tmp_path: Path, installed: Path) -> None:
        """When the .docx does not exist, onlyoffice_to_pdf should raise FileNotFoundError.

        Function under test: :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`
        """
        # Arrange
        out_dir = _out_folder(tmp_path)

        # Act & Assert
        with pytest.raises(FileNotFoundError):
            onlyoffice_to_pdf(tmp_path / "missing.docx", out_dir)

    def test_an_output_folder_that_is_not_there_is_refused(
        self, tmp_path: Path, installed: Path
    ) -> None:
        """When out_dir is not a folder, onlyoffice_to_pdf should raise NotADirectoryError.

        Function under test: :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`
        """
        # Arrange & Act & Assert
        with pytest.raises(NotADirectoryError, match="is not a folder"):
            onlyoffice_to_pdf(installed, tmp_path / "missing")
```

- [x] **Step 2: Run them to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_render_onlyoffice.py -q --no-testmon`
Expected: FAIL at import, `cannot import name 'onlyoffice' from 'songsheets.render'`.

- [x] **Step 3: Add the program**

In `src/songsheets/render/programs.py`, beside `LIBREOFFICE`, and add `"ONLYOFFICE"` to
`__all__`, between `"LIBREOFFICE"` and `"POWERSHELL"` (RUF022 keeps `__all__` sorted):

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

- [x] **Step 4: Write `src/songsheets/render/onlyoffice.py`**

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
from .process import copy_to_new_file, output_tail, run_limited, work_folder
from .programs import ONLYOFFICE, find_program

__all__ = ["ONLYOFFICE_TIMEOUT_S", "fonts_folder", "onlyoffice_to_pdf", "params_xml"]

ONLYOFFICE_TIMEOUT_S = 120.0
_PDF_FORMAT = 513  # x2t's format code for PDF output
_FONT_INDEX = "AllFonts.js"
_XML_HEADER = '<?xml version="1.0" encoding="utf-8"?>'


def fonts_folder(environ: Mapping[str, str] | None = None) -> Path:
    """Return the folder holding OnlyOffice's font index, which it writes on first start.

    Raises:
        ProgramMissingError: The index is not there.

    """
    environ = os.environ if environ is None else environ
    base = Path(environ.get("LOCALAPPDATA", ""))
    folder = base / "ONLYOFFICE" / "DesktopEditors" / "data" / "fonts"
    if not (folder / _FONT_INDEX).is_file():
        raise ProgramMissingError(
            "OnlyOffice's font index",
            [str(folder / _FONT_INDEX)],
            "Open OnlyOffice once so it writes the index.",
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
    return f"{_XML_HEADER}<TaskQueueDataConvert>{body}</TaskQueueDataConvert>"


def onlyoffice_to_pdf(
    docx: Path, out_dir: Path, *, timeout_s: float = ONLYOFFICE_TIMEOUT_S
) -> Path:
    """Convert ``docx`` with OnlyOffice and return ``out_dir / <docx stem>.pdf``.

    OnlyOffice works on a copy in a temporary folder, so nothing is written next to
    ``docx``.

    Raises:
        FileNotFoundError: ``docx`` does not exist.
        NotADirectoryError: ``out_dir`` is not a folder.
        FileExistsError: The target already exists, before the converter runs or when it
            appeared during the run; render never replaces a file.
        ProgramMissingError: ``x2t.exe`` or its font index is not found.
        RenderTimeoutError: The converter did not finish in ``timeout_s``.
        RenderFailedError: The converter exited with an error, or exited 0 and wrote no PDF.

    """
    if not docx.is_file():
        raise FileNotFoundError(f"{docx} does not exist")
    if not out_dir.is_dir():
        raise NotADirectoryError(f"{out_dir} is not a folder")
    target = out_dir / f"{docx.stem}.pdf"
    if target.exists():
        raise FileExistsError(f"{target} already exists; render never replaces a file")
    converter = find_program(ONLYOFFICE)
    fonts = fonts_folder()
    with work_folder(quiet_removal=True) as work:
        copy = work / "input.docx"
        shutil.copyfile(docx, copy)
        made = work / "output.pdf"
        temp = work / "temp"
        temp.mkdir()
        params = work / "params.xml"
        params.write_text(params_xml(copy, made, fonts), encoding="utf-8")
        finished = run_limited(
            ONLYOFFICE.name,
            [str(converter), str(params)],
            timeout_s=timeout_s,
            cwd=work,
            temp_dir=temp,
        )
        if not made.is_file():
            raise RenderFailedError(
                ONLYOFFICE.name,
                0,
                f"wrote no PDF for {docx.name}: {output_tail(finished.stdout, finished.stderr)}",
            )
        copy_to_new_file(made, target)
    return target
```

`run_limited` already raises `RenderFailedError` for a non-zero exit code. The raise above is
for exit zero with no PDF, as in `render/libreoffice.py`. `copy_to_new_file` opens the target
with mode `xb`, so a file that appeared since the `exists()` check is never overwritten.

- [x] **Step 5: Add the engine**

In `src/songsheets/render/__init__.py`:

- Add `ONLYOFFICE = "OnlyOffice"` to `Engine`, and add OnlyOffice to its docstring (the
  `Engine` docstring says which program turns the `.docx` into a PDF).
- Change the module docstring's last sentence to "LibreOffice is the reference renderer
  (decision D4); Word and OnlyOffice are optional second opinions." and its first line to
  "Run LibreOffice, Ghostscript and (when asked) Word or OnlyOffice on a ``.docx``."
- Add `ONLYOFFICE` to the existing line
  `from .programs import GHOSTSCRIPT, LIBREOFFICE, ONLYOFFICE, POWERSHELL, Program, find_program`
  (wrap it as ruff format does if it passes 100 columns) and add
  `from .onlyoffice import ONLYOFFICE_TIMEOUT_S, onlyoffice_to_pdf` (after the `.libreoffice`
  import line, before `.positions`).
- In `__all__`, keep the list sorted: `"ONLYOFFICE"` and `"ONLYOFFICE_TIMEOUT_S"` after
  `"LIBREOFFICE_TIMEOUT_S"` and before `"POWERSHELL"`; `"onlyoffice_to_pdf"` after
  `"libreoffice_profile"` and before `"page_count"`.
- Replace the dispatch in `render`. The real code is `if engine is Engine.LIBREOFFICE: ...
  else: word_to_pdf(...)`, so an `elif` goes between them, never after the `else`:

```python
    if engine is Engine.LIBREOFFICE:
        pdf = convert(docx, out_dir, "pdf", profile=profile)
    elif engine is Engine.ONLYOFFICE:
        pdf = onlyoffice_to_pdf(docx, out_dir)
    else:
        pdf = word_to_pdf(docx, out_dir, host=word_host)
```

Add this test class to `tests/unit/test_render_render.py` (it imports `Engine` with the other
names from `songsheets.render`; add `Engine` to that import):

```python
class TestRenderEngines:
    """Tests of which converter render calls for each engine."""

    def test_the_onlyoffice_engine_converts_with_onlyoffice(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the engine is ONLYOFFICE, render should convert with onlyoffice_to_pdf.

        Function under test: :func:`songsheets.render.render`
        """
        # Arrange
        pdf = tmp_path / "lorem.pdf"
        pdf.write_bytes(b"%PDF-lorem")
        calls: list[tuple[Path, Path]] = []

        def fake_convert(docx: Path, out_dir: Path) -> Path:
            calls.append((docx, out_dir))
            return pdf

        monkeypatch.setattr(render_package, "onlyoffice_to_pdf", fake_convert)
        monkeypatch.setattr(render_package, "convert", _no_program)
        monkeypatch.setattr(render_package, "page_count", lambda _pdf, **_k: 1)
        monkeypatch.setattr(render_package, "characters", lambda _pdf, **_k: ("page",))

        # Act
        rendering = render(SOURCE, tmp_path, engine=Engine.ONLYOFFICE)

        # Assert
        assert calls == [(SOURCE, tmp_path)]
        assert rendering.pdf == pdf
        assert rendering.page_count == 1
```

- [x] **Step 6: Write the integration test**

`tests/integration/test_render_onlyoffice.py`. The user's machine has OnlyOffice, so a
missing install is a failure to see, not a skip: the module is marked `local` (see
`pyproject.toml`; CI runs `-m "not local"`), like the tests that read the user's own files.

```python
"""Tests that run OnlyOffice's converter on a real file (local: OnlyOffice must be installed)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from songsheets import render
from songsheets.render import Engine
from songsheets.render.onlyoffice import onlyoffice_to_pdf
from songsheets.render.programs import ONLYOFFICE, find_program
from tests.integration.render_helpers import KEYED_SAMPLE

pytestmark = [pytest.mark.local, pytest.mark.xdist_group(name="render")]


class TestFindProgram:
    def test_onlyoffice_is_found(self) -> None:
        """When OnlyOffice Desktop Editors is installed, find_program should find x2t.exe.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        assert find_program(ONLYOFFICE).name == "x2t.exe"


class TestRenderWithOnlyOffice:
    def test_draws_the_keyed_sample_on_one_page(self, tmp_path: Path) -> None:
        """When the engine is OnlyOffice, render should return the sample's one page.

        Function under test: :func:`songsheets.render.render`
        """
        # Arrange & Act
        rendering = render.render(KEYED_SAMPLE, tmp_path, engine=Engine.ONLYOFFICE)

        # Assert
        assert rendering.page_count == 1
        assert rendering.pdf.is_file()

    def test_leaves_nothing_new_next_to_the_input(self, tmp_path: Path) -> None:
        """When a .docx is converted, onlyoffice_to_pdf should write only the PDF in out_dir.

        Function under test: :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`
        """
        # Arrange
        source_dir = tmp_path / "in"
        source_dir.mkdir()
        source = source_dir / KEYED_SAMPLE.name
        shutil.copyfile(KEYED_SAMPLE, source)
        out_dir = tmp_path / "out"
        out_dir.mkdir()

        # Act
        pdf = onlyoffice_to_pdf(source, out_dir)

        # Assert
        assert pdf.read_bytes().startswith(b"%PDF-")
        assert [path.name for path in source_dir.iterdir()] == [KEYED_SAMPLE.name]
        assert list(out_dir.iterdir()) == [pdf]
```

- [x] **Step 7: Run the test files**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_render_onlyoffice.py tests/unit/test_render_render.py tests/unit/test_render_programs.py tests/integration/test_render_onlyoffice.py -q --no-testmon`
Expected: all pass. The integration tests run on this machine (they fail, not skip, if
OnlyOffice or its font index is missing).

- [x] **Step 8: Commit**

Run `uv run ruff format` and `uv run ruff check` on the changed files first, so the hook
does not rewrite staged files.

```bash
git add src/songsheets/render/onlyoffice.py src/songsheets/render/programs.py src/songsheets/render/__init__.py tests/unit/test_render_onlyoffice.py tests/unit/test_render_render.py tests/integration/test_render_onlyoffice.py
```

```bash
git commit -m "feat(render): draw a sheet with OnlyOffice, the editor the user prints from"
```

---

> **As built (`77e0702`):** matches plan.

### Task 4: The packet chart

A song's chart inside a combined chords file differs from its own chart file in four ways
(rules document 3A items 6, 6a, 6b; spec section 4.4): packet sizes; the hymnal number after
the title; the capo cue and any note on the road map line; and a CCLI line with no license
number.

**Files:**

- Create: `src/songsheets/compose/packet.py`
- Modify: `src/songsheets/compose/chart.py` (`_chart` takes `PacketOptions`),
  `src/songsheets/compose/header.py` (`closing_lines(..., with_license=True)`, `with_hymnal`,
  `with_cues`), `src/songsheets/compose/model.py` (`PacketOptions`),
  `src/songsheets/compose/lyrics.py` (`slide_lyrics(..., with_license=True)` and `_built`),
  `src/songsheets/compose/__init__.py` (export), `tests/compose_helpers.py`
  (`license_words_in`)
- Test: `tests/unit/test_compose_packet.py` (create; Task 5 adds its tests here too),
  `tests/unit/test_compose_header.py` (modify), `tests/unit/test_compose_lyrics.py` (modify)

**Interfaces:**

- Consumes: `compose.chart._chart`, `header.title_lines`, `roadmap_line`, `closing_lines`,
  `text.cue_runs`, `line_of`; `metrics.text_width`, `Face`; `profile.PACKET`;
  `SheetProfile.column_width` (a property: millipoints; 273 600 for `PACKET`).
- Produces:
  - `compose.model.PacketOptions(hymnal: str | None = None, cues: tuple[str, ...] = ())`
    (frozen dataclass)
  - `compose.packet.packet_chart(song: Song, keys: tuple[str, ...], *, skip: tuple[str, ...] = (), hymnal: str | None = None, cues: tuple[str, ...] = (), sheet: SheetProfile = PACKET) -> Built`
  - `compose.header.closing_lines(lines, song, sheet, *, with_license: bool = True)`
  - `compose.header.with_hymnal(header, hymnal, sheet)` and
    `compose.header.with_cues(roadmap, cues, sheet)`
  - `compose.lyrics.slide_lyrics(song, *, skip=(), folder_charts=(), with_license: bool = True)`.
    Task 8 and Task 11 consume it with `with_license=False`: the license number of a combined
    lyrics file is in its footer, like a combined chords file's.
  - `tests/compose_helpers.license_words_in(texts: Iterable[str]) -> bool`: whether any text
    holds `CCLI License`. Not `LICENSE in text`: the Lorem song number `0000000` contains
    `LICENSE` (`00000`), so that test is true of a correct build.

- [x] **Step 1: Write the failing tests**

First the helper. In `tests/compose_helpers.py` add `from collections.abc import Iterable` to
the imports, `"license_words_in"` to `__all__` (after `"chord_starts"`), and:

```python
def license_words_in(texts: Iterable[str]) -> bool:
    """Whether any of ``texts`` holds the words ``CCLI License``, as a license number follows.

    Tests of a CCLI line without its license number use this, not ``LICENSE in text``: the
    Lorem song number ``0000000`` contains ``LICENSE``, so that test is true of a correct build.
    """
    return any("CCLI License" in text for text in texts)
```

Then create `tests/unit/test_compose_packet.py` with the packet chart tests. Task 5 adds its
class `TestPastedChart` to the same file.

```python
"""Tests for a song's chart as it prints inside a combined chords file."""

import pytest

from songsheets.compose import ComposeError, keyed_chart
from songsheets.compose.header import page_setup
from songsheets.compose.packet import packet_chart
from songsheets.docx_io import Line
from songsheets.metrics import Face, text_width
from songsheets.profile import CHART, PACKET
from tests.compose_helpers import (
    all_lines,
    license_words_in,
    song_of,
    text_of,
    texts,
    with_format,
)

pytestmark = pytest.mark.usefixtures("lorem_license")

BODY = (
    "{copyright: 0000 Lorem Ipsum Publishing}",
    "{meta: ccli 0000000}",
    "{key: G}",
    "{start_of_verse: Verse 1}",
    "[G]Lorem ipsum [C]dolor",
    "{end_of_verse}",
)
KEY_CHANGE = (
    "{title: Lorem Ipsum}",
    "{key: G}",
    "{start_of_chorus}",
    "[C]Dolor sit [D]amet",
    "{end_of_chorus}",
    "{key: A}",
    "{start_of_chorus}",
    "[D]Dolor sit [E]amet",
    "{end_of_chorus}",
)
TITLE_THAT_FITS_WITH_A_NUMBER = "Lorem Ipsum Dolor Sit Amet"
TITLE_TOO_WIDE_WITH_A_NUMBER = "Lorem Ipsum Dolor Sit Amet Elit"
LONG_TITLE = "Lorem Ipsum Dolor Sit Amet Consectetur"


def source_of(
    *,
    title: str = "Lorem Ipsum",
    composer: str | None = "Dolor Sit",
    roadmap: str | None = "V1",
    tempo: str | None = None,
) -> tuple[str, ...]:
    """Return a Lorem song source with the given header directives, then ``BODY``."""
    header = [f"{{title: {title}}}"]
    if composer is not None:
        header.append(f"{{composer: {composer}}}")
    if roadmap is not None:
        header.append(f"{{x_roadmap: {roadmap}}}")
    if tempo is not None:
        header.append(f"{{tempo: {tempo}}}")
    return (*header, *BODY)


def lines_of(
    source: tuple[str, ...] | None = None,
    *,
    hymnal: str | None = None,
    cues: tuple[str, ...] = (),
) -> list[Line]:
    """Return the lines of the packet chart of ``source`` (the Lorem source by default) in G."""
    song = song_of(*(source or source_of()))
    return all_lines(packet_chart(song, ("G",), hymnal=hymnal, cues=cues).document)


class TestPacketChart:
    """Tests of :func:`songsheets.compose.packet.packet_chart`."""

    def test_uses_the_packet_sizes_and_page(self) -> None:
        """When a chart is built for a combined file, packet_chart should use the packet's.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        built = packet_chart(song_of(*source_of()), ("G",))

        # Assert
        first = all_lines(built.document)[0].runs[0]
        assert (first.size, first.bold) == (16, True)
        assert built.document.page == page_setup(PACKET)
        assert (built.document.page.margin_right, built.document.page.margin_bottom) == (720, 720)

    def test_the_ccli_line_has_no_license_number(self) -> None:
        """When a chart is built for a combined file, packet_chart should leave the license out.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        song = song_of(*source_of())
        control = texts(keyed_chart(song, ("G",)).document)

        # Act
        printed = texts(packet_chart(song, ("G",)).document)

        # Assert
        assert license_words_in(control)
        assert "CCLI Song # 0000000 \u00a9 0000 Lorem Ipsum Publishing" in printed
        assert not license_words_in(printed)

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

    def test_a_number_that_fits_stays_on_the_title_line(self) -> None:
        """When title and number fit the column together, packet_chart should keep them there.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        title = TITLE_THAT_FITS_WITH_A_NUMBER
        assert text_width(title, 16, Face.BOLD) + text_width("  (130)", 12) <= PACKET.column_width

        # Act
        lines = lines_of(source_of(title=title), hymnal="130")

        # Assert
        assert text_of(lines[0]) == f"{title}  (130)"
        assert text_of(lines[1]) == "Dolor Sit"

    def test_a_number_that_does_not_fit_moves_to_the_authors_line(self) -> None:
        """When title and number are wider than the column, packet_chart should move the number.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        title = TITLE_TOO_WIDE_WITH_A_NUMBER
        alone = text_width(title, 16, Face.BOLD)
        assert alone <= PACKET.column_width < alone + text_width("  (130)", 12)

        # Act
        lines = lines_of(source_of(title=title), hymnal="130")

        # Assert
        assert (text_of(lines[0]), lines[0].runs[0].size) == (title, 16)
        assert [(run.text, run.size, run.italic) for run in lines[1].runs] == [
            ("(130) ", 12, False),
            ("Dolor Sit", 10, True),
        ]

    def test_a_number_that_does_not_fit_and_has_no_authors_line_gets_one(self) -> None:
        """When a wide title has no composer, packet_chart should put the number on its own line.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        source = source_of(title=TITLE_TOO_WIDE_WITH_A_NUMBER, composer=None)

        # Act
        lines = lines_of(source, hymnal="130")

        # Assert
        assert text_of(lines[0]) == TITLE_TOO_WIDE_WITH_A_NUMBER
        assert [(run.text, run.size) for run in lines[1].runs] == [("(130)", 12)]

    def test_a_title_too_wide_alone_is_set_at_fourteen_points(self) -> None:
        """When the title alone is wider than the column, packet_chart should set it at 14 pt.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        assert text_width(LONG_TITLE, 16, Face.BOLD) > PACKET.column_width

        # Act
        lines = lines_of(source_of(title=LONG_TITLE), hymnal="130")

        # Assert
        assert (lines[0].runs[0].text, lines[0].runs[0].size) == (LONG_TITLE, 14)
        assert lines[1].runs[0].text == "(130) "

    def test_no_hymnal_number_leaves_the_title_alone(self) -> None:
        """When the hymnal number is None, packet_chart should print the title as it is.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act & Assert
        assert lines_of(hymnal=None) == lines_of()
        assert text_of(lines_of()[0]) == "Lorem Ipsum"

    @pytest.mark.parametrize("hymnal", ["14o", "\u0663", "", " 3", "-3", "1.5"])
    def test_a_hymnal_number_that_is_not_digits_is_refused(self, hymnal: str) -> None:
        """When the hymnal number is not a number, packet_chart should raise ComposeError.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="hymnal"):
            lines_of(hymnal=hymnal)

    def test_cues_follow_the_road_map_in_bold_italic(self) -> None:
        """When the song line has a capo or a note, packet_chart should print each as a cue.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        roadmap = lines_of(cues=("capo 3 (Bb)", "lorem"))[2]

        # Assert
        assert [(run.text, run.bold, run.italic) for run in roadmap.runs] == [
            ("V1  ", True, False),
            ("capo 3 (Bb); lorem", True, True),
        ]

    def test_a_cue_after_a_tempo_has_a_gap_run_of_its_own(self) -> None:
        """When the road map line ends in the tempo, packet_chart should add the gap in bold.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        roadmap = lines_of(source_of(tempo="90"), cues=("capo 3 (Bb)",))[2]

        # Assert
        assert [(run.text, run.bold, run.italic) for run in roadmap.runs] == [
            ("V1", True, False),
            ("    90 bpm", False, False),
            ("  ", True, False),
            ("capo 3 (Bb)", True, True),
        ]

    def test_a_cue_with_no_road_map_is_a_line_of_its_own(self) -> None:
        """When the song has no road map, packet_chart should print the cues alone on that line.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        roadmap = lines_of(source_of(roadmap=None), cues=("capo 3 (Bb)",))[2]

        # Assert
        assert [(run.text, run.bold, run.italic) for run in roadmap.runs] == [
            ("capo 3 (Bb)", True, True)
        ]

    def test_no_cues_leave_the_road_map_alone(self) -> None:
        """When the cues are an empty tuple, packet_chart should print the road map as it is.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act & Assert
        assert lines_of(cues=()) == lines_of()
        assert text_of(lines_of()[2]) == "V1"

    def test_a_cue_a_word_file_cannot_hold_is_refused(self) -> None:
        """When a cue holds a control character, packet_chart should raise ComposeError.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="a cue"):
            lines_of(cues=("lorem\x0bipsum",))

    @pytest.mark.parametrize("keys", [(), ("G", "A", "B")])
    def test_one_or_two_keys_only(self, keys: tuple[str, ...]) -> None:
        """When no key or three keys are given, packet_chart should raise ComposeError.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        song = song_of(*source_of())

        # Act & Assert
        with pytest.raises(ComposeError, match="give one key"):
            packet_chart(song, keys)

    def test_a_song_that_changes_key_is_one_paragraph(self) -> None:
        """When a song changes key, packet_chart should print it as one paragraph, no break.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        built = packet_chart(song_of(*KEY_CHANGE), ("G", "A"))

        # Assert
        assert len(built.document.paragraphs) == 1
        assert not built.document.paragraphs[0].column_break_before
        assert "Chorus  modulate to A" in texts(built.document)

    def test_the_chart_is_otherwise_the_keyed_chart(self) -> None:
        """When no option is given, packet_chart should print the keyed chart's lines.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        song = song_of(*source_of(tempo="90"))
        keyed = keyed_chart(song, ("G",))

        # Act
        packet = packet_chart(song, ("G",), sheet=CHART)

        # Assert
        assert with_format(packet.document)[:-2] == with_format(keyed.document)[:-2]
        assert packet.notes == keyed.notes
```

Now the direct tests of the three helpers. In `tests/unit/test_compose_header.py` add
`with_cues` and `with_hymnal` to the `songsheets.compose.header` import (alphabetical), and
`PACKET` to the `songsheets.profile` import; add `with_license=False` cases to
`TestClosingLines` and two new classes after it:

```python
    def test_a_combined_file_stops_the_ccli_line_before_the_license(self) -> None:
        """When with_license is False, closing_lines should print the CCLI line without it.

        Function under test: :func:`songsheets.compose.header.closing_lines`
        """
        # Arrange
        song = song_of("{meta: ccli 0000000}")
        body = [Line((Run("Lorem", 12),), 12)]

        # Act
        lines = closing_lines(body, song, CHART, with_license=False)

        # Assert
        assert lines[2] == Line((Run("CCLI Song # 0000000", 6),), 6)


class TestWithHymnal:
    """Tests of :func:`songsheets.compose.header.with_hymnal`."""

    def test_adds_the_number_to_the_title_when_it_fits(self) -> None:
        """When title and number fit, with_hymnal should end the title line with the number.

        Function under test: :func:`songsheets.compose.header.with_hymnal`
        """
        # Arrange
        header = title_lines(
            song_of("{title: Lorem}", "{composer: Dolor Sit}"), PACKET, authors_break_italic=False
        )

        # Act
        result = with_hymnal(header, "7", PACKET)

        # Assert
        assert [(run.text, run.size) for run in result[0].runs] == [("Lorem", 16), ("  (7)", 12)]
        assert result[1:] == header[1:]

    @pytest.mark.parametrize("hymnal", ["14o", "\u0663", "", " 3", "-3", "1.5"])
    def test_a_number_that_is_not_digits_is_refused(self, hymnal: str) -> None:
        """When the hymnal number is not a whole number, with_hymnal should raise ComposeError.

        Function under test: :func:`songsheets.compose.header.with_hymnal`
        """
        # Arrange
        header = title_lines(song_of("{title: Lorem}"), PACKET, authors_break_italic=False)

        # Act & Assert
        with pytest.raises(ComposeError, match=r"hymnal .*whole number"):
            with_hymnal(header, hymnal, PACKET)


class TestWithCues:
    """Tests of :func:`songsheets.compose.header.with_cues`."""

    def test_adds_one_cue_after_the_road_map(self) -> None:
        """When there is a road map and one cue, with_cues should add the cue in bold italic.

        Function under test: :func:`songsheets.compose.header.with_cues`
        """
        # Arrange
        roadmap = roadmap_line("V1", None, PACKET, numbers=False)

        # Act
        line = with_cues(roadmap, ("capo 3 (Bb)",), PACKET)

        # Assert
        assert [(run.text, run.size, run.bold, run.italic) for run in line.runs] == [
            ("V1  ", 12, True, False),
            ("capo 3 (Bb)", 11, True, True),
        ]

    def test_a_cue_with_a_control_character_is_refused(self) -> None:
        """When a cue holds a character a Word file cannot hold, with_cues should refuse it.

        Function under test: :func:`songsheets.compose.header.with_cues`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="a cue"):
            with_cues(None, ("lorem\x0b",), PACKET)
```

(The first test method above belongs inside `TestClosingLines`; the two classes follow it.)

Then `slide_lyrics` gets `with_license` in Step 4, so add to `TestSlideLyrics` in
`tests/unit/test_compose_lyrics.py` (it imports `LICENSE` and `texts` already; add
`license_words_in` to the `tests.compose_helpers` import):

```python
    def test_the_license_number_can_be_left_out(self) -> None:
        """When with_license is False, slide_lyrics should print the CCLI line without it.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange
        song = song_of(*SOURCE)
        control = texts(slide_lyrics(song).document)

        # Act
        printed = texts(slide_lyrics(song, with_license=False).document)

        # Assert
        assert license_words_in(control)
        assert not license_words_in(printed)
        assert printed[:-2] == control[:-2]
        assert printed[-2] == "CCLI Song # 0000000 \u00a9 0000 Lorem Ipsum Publishing"
```

The two width tests rest on Arial's measured widths, checked above by the tests' own Arrange
asserts: "Lorem Ipsum Dolor Sit Amet" (216.0 pt bold 16) with `"  (130)"` (34.7 pt) is 250.7 pt, under
the packet column (`PACKET.column_width`, 273.6 pt); with `Elit` added the title is 245.4 pt
alone and 280.1 pt with the number, over it; `LONG_TITLE` alone is 313.8 pt. Do not tune the
titles: if an assert fails, a metric changed, so read the new widths with `metrics.text_width`.

- [x] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_packet.py tests/unit/test_compose_header.py tests/unit/test_compose_lyrics.py -q --no-testmon`
Expected: FAIL: `No module named 'songsheets.compose.packet'` for the first file, and an
`ImportError` on `with_cues` for the second.

- [x] **Step 3: Let `closing_lines` leave the license number out**

In `src/songsheets/compose/header.py` change the signature and the one call inside:

```python
def closing_lines(
    lines: list[Line], song: Song, sheet: SheetProfile, *, with_license: bool = True
) -> list[Line]:
```

and `text = ccli_line(song, with_license=with_license)`. Add to the docstring: "A combined
file passes ``with_license=False``: its license number is in the page footer (rules 1.5
item 4)."

- [x] **Step 4: Let `slide_lyrics` leave the license number out**

Task 8's combined lyrics file prints each song's slide lyrics with the license number left
out, and it must not cut the number out of finished lines afterward (a song whose copyright
text holds the words `CCLI License` would be cut short). So the builder takes the option, as
`closing_lines` does. In `src/songsheets/compose/lyrics.py` add `with_license: bool = True`
as the last keyword parameter of `slide_lyrics`, with this line in its docstring: "A combined
file passes ``with_license=False``: its license number is in the page footer (rules 1.5
item 4)." Pass it on in the last line of the body:

```python
    return _built(
        lines, song, sheet, notes, (0, 240), _SLIDE_DEFAULT_SIZE, with_license=with_license
    )
```

and let `_built` take it and hand it to `closing_lines`:

```python
def _built(
    lines: list[Line],
    song: Song,
    sheet: SheetProfile,
    notes: list[str],
    spacing: tuple[int, int],
    default_size: float,
    *,
    with_license: bool = True,
) -> Built:
    """Close the sheet with its CCLI line and wrap it as one paragraph."""
    paragraph = Paragraph(
        tuple(closing_lines(lines, song, sheet, with_license=with_license)),
```

(the rest of `_built` stays as it is). `congregation_lyrics` keeps its call, which prints the
license.

- [x] **Step 5: Add the options type**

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

- [x] **Step 6: Let `_chart` take them**

In `src/songsheets/compose/chart.py`, import `PacketOptions` from `songsheets.compose.model`
(beside `Built, ComposeError`), and add `with_cues` and `with_hymnal` to the header import
list in alphabetical order (after `title_lines`, since `roadmap_line`, `title_lines`,
`with_cues`, `with_hymnal` sort that way). Give `_chart` one more parameter,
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

`with_hymnal` and `with_cues` are imported from `songsheets.compose.header`, where Step 7
puts them.

- [x] **Step 7: Write the two header helpers**

Add to `src/songsheets/compose/header.py` (`Face` and `text_width` from
`songsheets.metrics`; `cue_runs` from `songsheets.compose.text`; `ComposeError`, `Run`,
`check_text` and `line_of` are already imported there; add any that are not):

```python
_HYMNAL_GAP = "  "
_CUE_GAP = "  "
_SMALL_TITLE_PT = 14.0
"""The size of a title too wide for its column even without the hymnal number (3A item 6b)."""


def with_hymnal(header: list[Line], hymnal: str, sheet: SheetProfile) -> list[Line]:
    """Return a chart's title and authors lines with the hymnal number added (3A items 6a, 6b).

    The number follows the title two spaces on, in regular body type. A title is meant to
    stay on one line: when title and number are wider than the column, the number starts the
    authors line instead (or a line of its own when the song has no composer), and when the
    title alone is wider than the column it is set at 14 pt; a title wider even then is left
    to wrap.

    Raises:
        ComposeError: ``hymnal`` is not a whole number.

    """
    if not (hymnal.isascii() and hymnal.isdigit()):
        raise ComposeError(f"hymnal {hymnal}: the hymnal number must be a whole number")
    title = header[0]
    text = title.runs[0].text
    number = f"({hymnal})"
    room = sheet.column_width  # a property, in millipoints
    title_width = text_width(text, sheet.title_pt, Face.BOLD)
    if title_width + text_width(_HYMNAL_GAP + number, sheet.body_pt) <= room:
        runs = [*title.runs, Run(_HYMNAL_GAP + number, sheet.body_pt)]
        return [line_of(runs, title.break_size, break_bold=title.break_bold), *header[1:]]
    if title_width > room:
        title = line_of(
            [Run(text, _SMALL_TITLE_PT, bold=True)], title.break_size, break_bold=title.break_bold
        )
    if len(header) > 1:
        authors = header[1]
        moved = line_of(
            [Run(number + " ", sheet.body_pt), *authors.runs],
            authors.break_size,
            break_italic=authors.break_italic,
        )
        return [title, moved, *header[2:]]
    return [title, line_of([Run(number, sheet.body_pt)], sheet.authors_break_pt)]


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

`line_of` merges the bold gap into the road map run before it (same size and format), so a
line with no tempo reads `"V1  "` then the cue. The cue run is 11 pt bold italic, so it stays
separate. After a tempo, the regular tempo run comes first and the gap stands as its own bold
run (the second cue test).

- [x] **Step 8: Write `src/songsheets/compose/packet.py`**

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
    is built as one paragraph, with no column break between the keys: where a song starts
    is the combined file's business.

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

- [x] **Step 9: Run the tests to see them pass**

Run the new and the changed tests, plus the existing chart, header, lyrics and sample tests,
which must not change (`closing_lines` and `slide_lyrics` changed signature):
`python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_packet.py tests/unit/test_compose_chart.py tests/unit/test_compose_header.py tests/unit/test_compose_lyrics.py tests/unit/test_compose_samples.py -q --no-testmon`
Expected: all pass.

- [x] **Step 10: Commit**

Run `uv run ruff format` and `uv run ruff check` on the changed files first, so the hook does
not rewrite staged files.

```bash
git add src/songsheets/compose/packet.py src/songsheets/compose/chart.py src/songsheets/compose/header.py src/songsheets/compose/model.py src/songsheets/compose/lyrics.py src/songsheets/compose/__init__.py tests/compose_helpers.py tests/unit/test_compose_packet.py tests/unit/test_compose_header.py tests/unit/test_compose_lyrics.py
```

```bash
git commit -m "feat(compose): build a song's chart for a combined chords file"
```

---

> **As built (`0099003`):** matches plan.

### Task 5: The pasted chart

`chart: <variant>` on a song line means: do not build this song; put the existing chart
whose file name carries that variant note into the combined file, with its license number
moved to the footer (spec section 4.4).

**Files:**

- Modify: `src/songsheets/compose/packet.py`, `src/songsheets/compose/__init__.py`
- Test: `tests/unit/test_compose_packet.py` (Task 4 created it; this task adds a class)

**Interfaces:**

- Consumes: `docx_io.Document`, `Paragraph`, `Footer`, `PageSetup`, `Line`, `Run`.
- Produces: `compose.packet.pasted_chart(document: Document, name: str) -> Built`. The
  caller owns the first paragraph's column break and the page setup: `pasted_chart` leaves
  both as the chart has them.

- [x] **Step 1: Write the failing tests**

Add to the imports of `tests/unit/test_compose_packet.py`: `pasted_chart` (beside
`packet_chart`), and
`from songsheets.docx_io import Document, Footer, Line, PageSetup, Paragraph, Run` (replacing
the `Line` import). `pytestmark`, `texts` and `ComposeError` are there already. Then append:

```python
CCLI = "CCLI Song # 0000000 \u00a9 0000 Lorem Ipsum Publishing"
CHART_NAME = "Lorem Ipsum - C alt. 2.docx"
FOOTER = Footer((Run("CCLI License # 00000", 6),), 12)


def chart_with(*last: Run) -> Document:
    """Return a one-paragraph chart whose last line with text is made of the runs ``last``."""
    lines = (
        Line((Run("Lorem Ipsum", 16, bold=True),), 14, break_bold=True),
        Line((Run("Lorem ipsum dolor", 12),), 12),
        Line((), 7),
        Line(last, 6),
        Line((), 7),
    )
    paragraph = Paragraph(lines, column_break_before=True, spacing_after=160, line_spacing=259)
    return Document((paragraph,), PageSetup(margin_right=720), FOOTER, default_size=12.0)


class TestPastedChart:
    """Tests of :func:`songsheets.compose.packet.pasted_chart`."""

    def test_takes_the_license_number_off_the_ccli_line(self) -> None:
        """When the chart's CCLI line ends in the license, pasted_chart should cut it there.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run(f"{CCLI} CCLI License # 00000", 6))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        assert built.document.paragraphs[0].lines[3] == Line((Run(CCLI, 6),), 6)
        assert texts(built.document)[-2] == CCLI

    def test_takes_off_a_separator_left_before_the_license(self) -> None:
        """When a semicolon stands before the license, pasted_chart should take it off too.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run(f"{CCLI}; CCLI License # 00000", 6))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        assert texts(built.document)[-2] == CCLI

    @pytest.mark.parametrize("license_text", ["CCLI LICENSE # 00000", "ccli license # 00000"])
    def test_finds_the_license_in_any_capitals(self, license_text: str) -> None:
        """When the license words are in other capitals, pasted_chart should still cut there.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run(f"{CCLI} {license_text}", 6))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        assert texts(built.document)[-2] == CCLI

    def test_cuts_a_license_split_across_two_runs(self) -> None:
        """When the license words start in a second run, pasted_chart should cut inside it.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run(f"{CCLI} CCLI", 6), Run(" License # 00000", 6, bold=True))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        assert built.document.paragraphs[0].lines[3].runs == (Run(CCLI, 6),)

    def test_a_cut_on_a_run_boundary_drops_the_empty_run(self) -> None:
        """When the license is a run of its own, pasted_chart should keep only the runs before.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run(CCLI, 6), Run(" CCLI License # 00000", 6, bold=True))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        assert built.document.paragraphs[0].lines[3].runs == (Run(CCLI, 6),)

    def test_a_last_line_of_only_the_license_is_dropped(self) -> None:
        """When the last line holds only the license, pasted_chart should drop the line.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run("CCLI License # 00000", 6))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        assert len(built.document.paragraphs[0].lines) == 4
        assert texts(built.document)[-1] == ""

    def test_keeps_every_other_line_and_the_page_as_they_are(self) -> None:
        """When a chart is pasted, pasted_chart should change only its CCLI line.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run(f"{CCLI} CCLI License # 00000", 6))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        paragraph = built.document.paragraphs[0]
        assert paragraph.lines[:3] == chart.paragraphs[0].lines[:3]
        assert paragraph.lines[4] == chart.paragraphs[0].lines[4]
        assert paragraph.lines[3].break_size == 6
        assert replace(paragraph, lines=()) == replace(chart.paragraphs[0], lines=())
        assert (built.document.page, built.document.footer) == (chart.page, FOOTER)
        assert built.document.default_size == 12.0
        assert built.notes == ()

    def test_a_chart_with_no_license_number_is_noted(self) -> None:
        """When the chart has no license on its last line, pasted_chart should say so in a note.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run("Public domain", 6))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        assert built.document == chart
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
            pasted_chart(empty, CHART_NAME)
```

Also add `from dataclasses import replace` at the top of the test file, above `import pytest`.

- [x] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_packet.py -q --no-testmon`
Expected: FAIL, `cannot import name 'pasted_chart'`.

- [x] **Step 3: Write the implementation**

Add to `src/songsheets/compose/packet.py` (`re`, `dataclasses.replace`, and `Document`,
`Line`, `Paragraph`, `Run` from `songsheets.docx_io`):

```python
_LICENSE = re.compile(r"[;,]?\s*CCLI License\b.*$", re.IGNORECASE)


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
    footer. Every other line is kept as it is, and so are the paragraphs' attributes, the page
    setup and the footer: the caller owns the first paragraph's column break and the page
    setup. A last line that held only the license is dropped. ``name`` is the chart's file
    name, for the note and the error.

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
    if cut.runs:
        lines[n] = cut
    else:
        del lines[n]
    paragraphs = list(document.paragraphs)
    paragraphs[p] = replace(paragraphs[p], lines=tuple(lines))
    return Built(replace(document, paragraphs=tuple(paragraphs)), ())
```

Export `pasted_chart` from `src/songsheets/compose/__init__.py`.

- [x] **Step 4: Run the tests to see them pass**

Run: the Step 2 command. Expected: all pass.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/compose/packet.py src/songsheets/compose/__init__.py tests/unit/test_compose_packet.py
```

```bash
git commit -m "feat(compose): paste an existing chart with its license number removed"
```

---

> **As built (`465a1af`):** matches plan.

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
  - `compose.readings.ALL_LABEL = "All:"`
  - `compose.readings.text_lines(paragraphs: Sequence[str], sheet: SheetProfile) -> list[Line]`
  - `compose.readings.section_lines(section: ServiceSection, paragraphs: Sequence[str], sheet: SheetProfile) -> list[Line]`
  - `compose.readings.lyrics_heading(reading: Reading, sheet: SheetProfile) -> Line`

- [x] **Step 1: Write the failing tests**

```python
"""Tests for service sections and reading text in a combined file."""

from __future__ import annotations

import pytest

from songsheets.compose.model import ComposeError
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

    def test_a_verse_number_after_the_label_is_superscript(self) -> None:
        """When a paragraph is All: and a verse number, text_lines should raise the number.

        Function under test: :func:`songsheets.compose.readings.text_lines`
        """
        # Arrange & Act
        (line,) = text_lines(["All: 3 Lorem ipsum."], PACKET)

        # Assert
        assert formats(line) == [
            ("All: ", 12, True, False),
            ("3", 12, False, True),
            (" Lorem ipsum.", 12, False, False),
        ]

    @pytest.mark.parametrize("label", ["ALL:", "all:", "aLl:"])
    def test_the_label_is_written_as_all_whatever_its_capitals(self, label: str) -> None:
        """When the label has other capitals, text_lines should print it as All: in bold.

        Function under test: :func:`songsheets.compose.readings.text_lines`
        """
        # Arrange & Act
        (line,) = text_lines([f"{label} Dolor sit."], PACKET)

        # Assert
        assert formats(line) == [("All: ", 12, True, False), ("Dolor sit.", 12, False, False)]

    def test_a_paragraph_that_is_only_the_label_is_the_bold_label(self) -> None:
        """When a paragraph is only All:, text_lines should print the bold label and nothing else.

        Function under test: :func:`songsheets.compose.readings.text_lines`
        """
        # Arrange & Act
        (line,) = text_lines(["All:"], PACKET)

        # Assert
        assert formats(line) == [("All: ", 12, True, False)]

    def test_text_a_word_file_cannot_hold_is_refused(self) -> None:
        """When a paragraph holds a vertical tab, text_lines should raise ComposeError.

        Function under test: :func:`songsheets.compose.readings.text_lines`
        """
        # Arrange
        paragraphs = ["Lorem\x0bipsum."]

        # Act & Assert
        with pytest.raises(ComposeError, match="a reading's text"):
            text_lines(paragraphs, PACKET)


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

    def test_a_bare_reading_prints_the_reading_label(self) -> None:
        """When a bare reading line has the heading Reading, section_lines should print it.

        A bare ``reading`` line arrives with the heading ``Reading`` (``description.py`` sets
        it), so no special case is needed here.

        Function under test: :func:`songsheets.compose.readings.section_lines`
        """
        # Arrange
        section = ServiceSection(line=3, heading="Reading", reading=READING)

        # Act
        lines = section_lines(section, [], PACKET)

        # Assert
        assert formats(lines[0])[0] == ("Reading:", 12, True, False)

    def test_a_reading_with_a_note_prints_the_note_after_the_translation(self) -> None:
        """When a section has a reading and a note, section_lines should print both on one line.

        Function under test: :func:`songsheets.compose.readings.section_lines`
        """
        # Arrange
        section = ServiceSection(line=3, heading="CTW", reading=READING, note="Dolor sit")

        # Act
        lines = section_lines(section, [], PACKET)

        # Assert
        assert formats(lines[0]) == [
            ("CTW:", 12, True, False),
            (" Lorem 9:2, 6 ", 12, False, False),
            ("ESV", 10, False, False),
            (" Dolor sit", 12, False, False),
        ]
        assert len(lines) == 1

    @pytest.mark.parametrize(
        ("section", "where"),
        [
            (ServiceSection(line=3, heading="Lorem\x0bIpsum"), "a section heading"),
            (ServiceSection(line=3, heading="CTW", note="Lorem\x0bIpsum"), "a section's note"),
            (
                ServiceSection(
                    line=3, heading="CTW", reading=Reading("Lorem\x0b1", "ESV", text="x")
                ),
                "a reading's reference",
            ),
        ],
    )
    def test_text_a_word_file_cannot_hold_is_refused(
        self, section: ServiceSection, where: str
    ) -> None:
        """When a heading, note or reference holds a vertical tab, section_lines should refuse.

        Function under test: :func:`songsheets.compose.readings.section_lines`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match=where):
            section_lines(section, [], PACKET)


class TestLyricsHeading:
    def test_the_reference_is_bold_with_a_smaller_translation(self) -> None:
        """When a reading is printed in the lyrics file, lyrics_heading should bold both parts.

        Function under test: :func:`songsheets.compose.readings.lyrics_heading`
        """
        # Arrange & Act
        line = lyrics_heading(READING, PACKET_LYRICS)

        # Assert
        assert formats(line) == [("Lorem 9:2, 6 ", 14, True, False), ("ESV", 11, True, False)]

    def test_a_reference_a_word_file_cannot_hold_is_refused(self) -> None:
        """When the reference holds a vertical tab, lyrics_heading should raise ComposeError.

        Function under test: :func:`songsheets.compose.readings.lyrics_heading`
        """
        # Arrange
        reading = Reading("Lorem\x0b1", "ESV", text="x")

        # Act & Assert
        with pytest.raises(ComposeError, match="a reading's reference"):
            lyrics_heading(reading, PACKET_LYRICS)
```

- [x] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_readings.py -q --no-testmon`
Expected: FAIL at import, `No module named 'songsheets.compose.readings'`.

- [x] **Step 3: Write `src/songsheets/compose/readings.py`**

```python
"""Service sections and reading text in a combined file (rules document 3A items 4, 5, 11)."""

from __future__ import annotations

import re
from collections.abc import Sequence

from songsheets.compose.text import check_text, line_of
from songsheets.docx_io import Line, Run
from songsheets.profile import SheetProfile
from songsheets.service.model import Reading, ServiceSection

ALL_LABEL = "All:"
"""What starts a line the congregation reads."""
TRANSLATION_PT = 10.0
"""The translation's size in a combined chords file's reading heading (3A item 4)."""
LYRICS_TRANSLATION_PT = 11.0
"""The translation's size in a combined lyrics file's reading heading.

Taken from ``prototype/build_ppt_lyrics.py`` ``heading()`` (BOLD14 reference, BOLD11
translation); it is not a rule in the rules document.
"""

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

A bare `reading` line arrives with the heading `Reading` (`service/description.py` sets it),
so `section_lines` prints `Reading:` with no special case.

- [x] **Step 4: Run the tests to see them pass**

Run: the Step 2 command. Expected: all pass.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/compose/readings.py tests/unit/test_compose_readings.py
```

```bash
git commit -m "feat(compose): print service sections and reading text, with All: lines"
```

---

> **As built (`f521b30`):** matches plan.

### Task 7: The combined chords file

**Files:**

- Create: `src/songsheets/compose/combined.py`
- Modify: `src/songsheets/compose/__init__.py` (export, and the module docstring's "Not here
  yet" sentence)
- Test: `tests/unit/test_compose_combined_chords.py`

**Interfaces:**

- Consumes: `compose.readings.section_lines`; `compose.header.page_setup`;
  `profile.PACKET`, `ccli_license`; `docx_io.Document`, `Line`, `Paragraph`, `Footer`.
- Produces:
  - `compose.combined.SectionPart(section: ServiceSection, paragraphs: tuple[str, ...] = ())`
  - `compose.combined.SongPart(entry: SongEntry, chart: Document, lyrics: Document | None = None)`
  - `compose.combined.long_date(day: date) -> str` (`January 4, 2026`)
  - `compose.combined.license_footer(sheet: SheetProfile) -> Footer`
  - `compose.combined.combined_chords(day: date, parts: Sequence[SectionPart | SongPart], sheet: SheetProfile = PACKET) -> Built`

Layout rules built here (rules document 3A items 2, 3, 6, 9a; decision D5):

- First paragraph: the date written out, regular 12 pt.
- Each service section is one paragraph. A reading's heading and its text share that
  paragraph (one line each), following the prototype; rules 3A item 2 reads as if each were a
  paragraph of its own, and the prototype is what the congregation's files have always been.
  Each song's chart is one paragraph or more.
- Every paragraph is single spaced with 8 pt (160 twips) after it.
- **Every song starts with a column break except the first song**, which follows the date
  and any sections before it on page 1. Only the song's first paragraph is forced: the
  caller owns the first paragraph's break and the page setup of every chart it hands in, so
  a chart's first paragraph break is replaced (`True` for songs after the first, `False` for
  the first), while any later paragraph of a chart (a key change's second half) keeps its
  own break.
- The footer is the license line.

- [x] **Step 1: Write the failing tests**

The `pytestmark = pytest.mark.usefixtures("lorem_license")` line after the imports sets the
CCLI license variable for every test here (the fixture is opt-in, not automatic);
`license_footer` needs it.

```python
"""Tests for the combined chords file."""

from __future__ import annotations

from datetime import date

import pytest

from songsheets.check import check_document, kind_from_name
from songsheets.compose.combined import (
    SectionPart,
    SongPart,
    combined_chords,
    license_footer,
    long_date,
)
from songsheets.compose.model import ComposeError
from songsheets.compose.packet import packet_chart
from songsheets.docx_io import Document, Line, Paragraph, Run, from_bytes, to_bytes
from songsheets.profile import CCLI_LICENSE_ENV, CHART
from songsheets.service.model import Reading, ServiceSection, SongEntry
from tests.compose_helpers import LICENSE, song_of, text_of, texts

pytestmark = pytest.mark.usefixtures("lorem_license")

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


PACKET_PAGE = chart("Lorem").page
"""The page setup of a packet chart, for charts built by hand below."""


def two_paragraph_chart(first: str, second: str, *, first_break: bool = False) -> Document:
    """Return a chart of two one-line paragraphs, the second starting a column.

    ``first_break`` sets the column break before the first paragraph. This is the shape of a
    pasted key-change chart.
    """
    paragraphs = (
        Paragraph((Line((Run(first, 12.0),), 12.0),), column_break_before=first_break),
        Paragraph((Line((Run(second, 12.0),), 12.0),), column_break_before=True),
    )
    return Document(paragraphs, PACKET_PAGE)


def breaks_by_text(document: Document) -> dict[str, bool]:
    """Return each paragraph's column break, keyed by the text of its first line."""
    return {text_of(p.lines[0]): p.column_break_before for p in document.paragraphs}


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
        wanted = [
            "January 4, 2026",
            "CTW: Lorem 1:2 ESV",
            "Lorem ipsum.",
            "Lorem",
            "Prayer Time",
            "Ipsum",
        ]
        assert [text for text in printed if text in wanted] == wanted

    def test_the_date_is_regular_twelve_point_type(self) -> None:
        """When the file is built, combined_chords should print the date in regular 12 pt.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        first = combined_chords(DAY, PARTS).document.paragraphs[0]

        # Assert
        assert [(run.text, run.size, run.bold) for run in first.lines[0].runs] == [
            ("January 4, 2026", 12.0, False)
        ]

    def test_a_reading_heading_and_its_text_share_one_paragraph(self) -> None:
        """When a section has a reading, combined_chords should print it as one paragraph.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        paragraphs = combined_chords(DAY, PARTS).document.paragraphs

        # Assert
        assert [text_of(line) for line in paragraphs[1].lines] == [
            "CTW: Lorem 1:2 ESV",
            "Lorem ipsum.",
        ]

    def test_a_first_song_directly_after_the_date_follows_it_on_the_page(self) -> None:
        """When no section comes first, combined_chords should print song 1 right after the date.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        paragraphs = combined_chords(DAY, (song(1, "Lorem"),)).document.paragraphs

        # Assert
        assert text_of(paragraphs[0].lines[0]) == "January 4, 2026"
        assert text_of(paragraphs[1].lines[0]) == "Lorem"
        assert paragraphs[1].column_break_before is False

    def test_no_parts_leaves_only_the_date(self) -> None:
        """When a service has no parts, combined_chords should print the date alone.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        paragraphs = combined_chords(DAY, ()).document.paragraphs

        # Assert
        assert [text_of(p.lines[0]) for p in paragraphs] == ["January 4, 2026"]

    def test_every_song_but_the_first_starts_a_column(self) -> None:
        """When a service has two songs, combined_chords should break a column before the second.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        breaks = breaks_by_text(combined_chords(DAY, PARTS).document)

        # Assert
        assert breaks["Lorem"] is False
        assert breaks["Ipsum"] is True
        assert breaks["Prayer Time"] is False

    def test_a_later_paragraph_of_a_chart_keeps_its_own_column_break(self) -> None:
        """When a chart has two paragraphs, combined_chords should keep the second one's break.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange
        entry = SongEntry(line=1, number=1, name="Dolor", keys=("G",))
        parts = (SongPart(entry, two_paragraph_chart("Dolor one", "Dolor two")),)

        # Act
        breaks = breaks_by_text(combined_chords(DAY, parts).document)

        # Assert
        assert breaks["Dolor one"] is False
        assert breaks["Dolor two"] is True

    def test_a_charts_own_first_break_does_not_start_song_one_with_one(self) -> None:
        """When song 1's chart starts with a column break, combined_chords should drop that break.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange
        entry = SongEntry(line=1, number=1, name="Dolor", keys=("G",))
        chart_with_break = two_paragraph_chart("Dolor one", "Dolor two", first_break=True)
        parts = (SongPart(entry, chart_with_break), song(2, "Ipsum"))

        # Act
        breaks = breaks_by_text(combined_chords(DAY, parts).document)

        # Assert
        assert breaks["Dolor one"] is False
        assert breaks["Dolor two"] is True
        assert breaks["Ipsum"] is True

    def test_a_chart_after_the_first_always_starts_a_column(self) -> None:
        """When song 2's chart has no break of its own, combined_chords should start a column.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange
        entry = SongEntry(line=2, number=2, name="Dolor", keys=("G",))
        parts = (song(1, "Lorem"), SongPart(entry, two_paragraph_chart("Dolor one", "Dolor two")))

        # Act
        breaks = breaks_by_text(combined_chords(DAY, parts).document)

        # Assert
        assert breaks["Dolor one"] is True
        assert breaks["Dolor two"] is True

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
        margins = (page.margin_top, page.margin_right, page.margin_bottom, page.margin_left)
        assert margins == (432, 720, 720, 432)

    def test_the_rule_checker_finds_nothing_wrong(self) -> None:
        """When the file is built, combined_chords should break no rule the checker knows.

        For a combined file, ``check_document`` runs only the page, footer, left-behind,
        fonts and paragraph-spacing checks, so this does not vouch for a chart's own layout.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange
        document = combined_chords(DAY, PARTS).document

        # Act
        findings = check_document(document, kind_from_name("1-4-26 chords.docx"))

        # Assert
        assert findings == []

    def test_the_built_file_survives_being_written_and_read_back(self) -> None:
        """When the file is built, combined_chords should give a document Word can hold exactly.

        Task 9 adds the check with ``document_difference``; it does not exist yet here.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange
        document = combined_chords(DAY, PARTS).document

        # Act
        read_back = from_bytes(to_bytes(document))

        # Assert
        assert read_back == document

    def test_an_unset_license_number_is_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When the license variable is not set, combined_chords should raise ComposeError.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange
        monkeypatch.delenv(CCLI_LICENSE_ENV, raising=False)

        # Act & Assert
        with pytest.raises(ComposeError, match="CCLI license number is not set"):
            combined_chords(DAY, PARTS)


class TestLicenseFooter:
    def test_a_sheet_with_no_footer_sizes_is_refused(self) -> None:
        """When the sheet has no footer sizes, license_footer should raise ComposeError.

        Function under test: :func:`songsheets.compose.combined.license_footer`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="no footer sizes"):
            license_footer(CHART)
```

- [x] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_combined_chords.py -q --no-testmon`
Expected: FAIL at import, `No module named 'songsheets.compose.combined'`.

- [x] **Step 3: Write `src/songsheets/compose/combined.py`**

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
from songsheets.docx_io import Document, Footer, Line, Paragraph, Run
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


def _paragraph(lines: Sequence[Line], *, column_break: bool = False) -> Paragraph:
    """Return a combined file's paragraph: single spaced, 8 pt after."""
    return Paragraph(
        tuple(lines),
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
    column fitting, a later piece. Only a song's first paragraph has its break set here
    (``True`` after the first song, ``False`` for the first); a later paragraph of a chart,
    such as the second half of a key change, keeps the break it came with. The caller owns
    the page setup: the one given here replaces every chart's.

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
                    column_break_before=(
                        (songs > 1) if number == 0 else paragraph.column_break_before
                    ),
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
`src/songsheets/compose/__init__.py`, and in its module docstring change the sentence "Not
here yet: combined files, large print and cutting lines wider than the column." to "The
combined chords file is built here (`combined_chords`). Not here yet: the combined lyrics
file, large print and cutting lines wider than the column." (Task 8 changes "the combined
lyrics file" when it adds `combined_lyrics`.)

- [x] **Step 4: Run the tests, and the rule checker on the result**

Run: the Step 2 command. Expected: all pass.

`test_the_rule_checker_finds_nothing_wrong` (in Step 1) holds the build to the house rules
the checker already knows (`songsheets.check.check_document`). If it reports a rule break,
the build is wrong or the checker's rule is out of date with the rules document: read the
rule in `Songs/__About, Other/Template/Song Sheet Formatting Rules.md` and fix whichever
side disagrees with it.

`test_the_built_file_survives_being_written_and_read_back` checks only that
`from_bytes(to_bytes(document)) == document`. The matching check with `document_difference`
is left to Task 9's own tests, because `document_difference` is created in Task 9, after this
task.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/compose tests/unit/test_compose_combined_chords.py
```

```bash
git commit -m "feat(compose): build a service's combined chords file"
```

---

> **As built (`b63bf5f`):** matches plan.

### Task 8: The combined lyrics file

Rules document 3A item 11 and spec section 4.4, with decisions 4, 5 and 6 of this plan.

What it prints, in the service's order:

- First paragraph: the date written out, regular 12 pt.
- A section with a reading: the heading paragraph (reference and translation, bold; no
  section label; **no space after it**), then one paragraph of the reading's text at 14 pt,
  its paragraphs as lines, `All:` lines as in Task 6. With `lyrics-heading`, the section's
  heading is printed first as a bold paragraph of its own (also with no space after it).
  **Every heading is a one-line paragraph.** The bulletin command's `classify_lyrics` reads
  a paragraph whose first line is all bold and that has more lines after it as a song, so a
  two-line heading paragraph would hide the reading's text from it.
- A section with no reading: nothing.
- A hymnal song (`hymnal <n>`): one paragraph, its title in bold 14 pt, then two spaces and `#<n>` in
  regular 14 pt. **Every song that has a hymnal number gets this line, even one in the
  skipped tail of `lyrics-file: skip last N songs`**; only a song's words are governed by that
  setting. The bulletin command takes a hymnal song's printed title from this line.
- A song with words to print (in `service.lyrics_songs`, and not a hymnal song): its
  slide lyrics, whole, starting at the top of a column, **with no bold**: only the title
  stays bold (rule changed 2026-12-10), its CCLI line without the license number (the
  caller builds the slide lyrics with `with_license=False`, Task 4), and any
  `[instrumental: blank slide]` note line left out. That last filter is defensive: the
  command's own build never makes such a note, so only a slide lyrics document handed in by
  another caller can hold one.
- The footer is the license line.

`combined_lyrics` checks with `check_text` every string it prints that no other function
has checked: the section heading, the translation and a hymnal song's name.

**Files:**

- Modify: `src/songsheets/compose/combined.py`, `src/songsheets/compose/__init__.py`
- Test: `tests/unit/test_compose_combined_lyrics.py`

**Interfaces:**

- Consumes: Task 4's `slide_lyrics(..., with_license=False)` (a document with no license
  number on its CCLI line) and `tests.compose_helpers.license_words_in`; Task 6's
  `lyrics_heading`, `text_lines`; Task 7's `SectionPart`, `SongPart`, `license_footer`,
  `_paragraph`, `long_date`; `compose.text.check_text`; `profile.PACKET_LYRICS`.
- Produces:
  - `compose.combined.lyrics_block(document: Document) -> Document` (a slide lyrics sheet,
    built with `with_license=False`, made ready for the combined file)
  - `compose.combined.combined_lyrics(day: date, parts: Sequence[SectionPart | SongPart], sheet: SheetProfile = PACKET_LYRICS) -> Built`

- [x] **Step 1: Write the failing tests**

The module sets `pytestmark = pytest.mark.usefixtures("lorem_license")` after its imports, so
every test builds with the Lorem license number set (the unit fixture is opt-in). Task 9's
tests add the round-trip check of the documents built here.

```python
"""Tests for the combined lyrics file."""

from __future__ import annotations

from datetime import date

import pytest

from songsheets.compose import ComposeError, slide_lyrics
from songsheets.compose.combined import SectionPart, SongPart, combined_lyrics, lyrics_block
from songsheets.docx_io import Document, Line, Paragraph, Run
from songsheets.profile import CCLI_LICENSE_ENV
from songsheets.service.model import Reading, ServiceSection, SongEntry
from tests.compose_helpers import LICENSE, all_lines, license_words_in, song_of, text_of, texts

pytestmark = pytest.mark.usefixtures("lorem_license")

DAY = date(2026, 1, 4)
VT = chr(0x0B)
"""A vertical tab: Word's line break when pasted, which a Word file cannot hold."""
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


def lyrics(*source: str) -> Document:
    """Return the slide lyrics sheet of the Lorem source, built as the command builds it."""
    return slide_lyrics(song_of(*(source or SOURCE)), with_license=False).document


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
TITLE = Line((Run("Lorem Ipsum", 14.0, bold=True),), 14.0)
WORDS = Line((Run("Dolor sit amet", 14.0),), 14.0)
SPACER = Line((), 12.0)
NOTE = Line((Run("[instrumental: blank slide]", 12.0, italic=True),), 12.0)
CCLI = Line((Run("CCLI Song # 0000000", 6.0),), 6.0)
HEAD = [TITLE, SPACER, WORDS, SPACER]
NOTE_CASES = {
    "between verses": (
        [*HEAD, NOTE, SPACER, WORDS, SPACER, CCLI],
        [*HEAD, WORDS, SPACER, CCLI],
    ),
    "last, then a spacer": ([*HEAD, NOTE, SPACER, CCLI], [*HEAD, CCLI]),
    "last, no spacer": ([*HEAD, NOTE, CCLI], [*HEAD, CCLI]),
}
"""Slide lyrics lines holding a blank-slide note, and the same lines without it."""
PARTS = (
    reading_part(),
    SongPart(entry(1, "Amet Consectetur", hymnal="133"), EMPTY),
    SectionPart(ServiceSection(line=3, heading="Prayer Time")),
    SongPart(entry(2, "Lorem Ipsum"), EMPTY, lyrics()),
)


def sheet_of(*lines: Line) -> Document:
    """Return a one-paragraph slide lyrics sheet made of ``lines``."""
    return Document((Paragraph(tuple(lines)),), EMPTY.page)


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

    def test_the_first_paragraph_is_the_date_in_regular_12_point(self) -> None:
        """When the file is built, combined_lyrics should start it with the date, regular 12 pt.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange & Act
        first = combined_lyrics(DAY, PARTS).document.paragraphs[0]

        # Assert
        (line,) = first.lines
        assert [(run.text, run.size, run.bold) for run in line.runs] == [
            ("January 4, 2026", 12.0, False)
        ]

    def test_a_lyrics_heading_is_a_paragraph_of_one_line_above_the_reference(self) -> None:
        """When a section asks for its heading, combined_lyrics should print it as its own line.

        The heading, the reference and the text are three paragraphs, and each heading is one
        line: the bulletin command reads a paragraph whose first line is all bold and that
        has more lines after it as a song, which would hide the reading's text.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange
        parts = (reading_part("Responsive Reading", lyrics_heading=True),)

        # Act
        paragraphs = combined_lyrics(DAY, parts).document.paragraphs

        # Assert
        heading_paragraphs = paragraphs[1:3]
        assert [text_of(p.lines[0]) for p in heading_paragraphs] == [
            "Responsive Reading",
            "Lorem 1:2, 6 ESV",
        ]
        assert all(len(p.lines) == 1 for p in heading_paragraphs)
        assert all(run.bold for p in heading_paragraphs for run in p.lines[0].runs)
        assert [p.spacing_after for p in heading_paragraphs] == [0, 0]
        text_lines = [text_of(line) for line in paragraphs[3].lines]
        assert text_lines == ["Lorem ipsum.", "All: Dolor sit."]

    def test_reading_and_hymnal_paragraphs_are_not_column_starts_and_have_8_points_after(
        self,
    ) -> None:
        """When a reading's text or a hymnal song is printed, combined_lyrics should space it.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange & Act
        paragraphs = combined_lyrics(DAY, PARTS).document.paragraphs

        # Assert
        text, hymnal = paragraphs[2], paragraphs[3]
        assert [p.column_break_before for p in (text, hymnal)] == [False, False]
        assert [p.spacing_after for p in (text, hymnal)] == [160, 160]

    @pytest.mark.parametrize("words", [None, lyrics()], ids=["skipped", "with words"])
    def test_a_hymnal_song_is_only_its_title_and_number_even_if_it_has_words(
        self, words: Document | None
    ) -> None:
        """When a song has a hymnal number, combined_lyrics should print that line and no words.

        A hymnal song in the skipped tail of ``lyrics-file: skip last N songs`` (no words
        given) still gets its line: the bulletin command reads the printed title from it.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange
        parts = (SongPart(entry(1, "Amet Consectetur", hymnal="133"), EMPTY, words),)

        # Act
        printed = texts(combined_lyrics(DAY, parts).document)

        # Assert
        assert printed == ["January 4, 2026", "Amet Consectetur  #133"]

    def test_a_song_with_no_hymnal_number_and_no_words_prints_nothing(self) -> None:
        """When a song has neither a hymnal number nor words, combined_lyrics should leave it out.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange
        parts = (SongPart(entry(1, "Lorem Ipsum"), EMPTY),)

        # Act
        printed = texts(combined_lyrics(DAY, parts).document)

        # Assert
        assert printed == ["January 4, 2026"]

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
        # Arrange: the same song built with its license kept does print the words and number
        kept = texts(slide_lyrics(song_of(*SOURCE)).document)
        assert license_words_in(kept)
        assert f"CCLI License # {LICENSE}" in " ".join(kept)

        # Act
        printed = texts(combined_lyrics(DAY, PARTS).document)

        # Assert
        ccli = [text for text in printed if text.startswith("CCLI Song # 0000000")]
        assert len(ccli) == 1
        assert "0000 Lorem Ipsum Publishing" in ccli[0]
        assert not license_words_in(printed)

    def test_the_footer_carries_the_license_line(self) -> None:
        """When the file is built, combined_lyrics should give it the license footer.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange & Act
        footer = combined_lyrics(DAY, PARTS).document.footer

        # Assert
        assert footer is not None
        assert footer.center[0].text == f"CCLI License # {LICENSE}"

    def test_a_missing_license_number_is_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When the license variable is not set, combined_lyrics should refuse to build.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange
        monkeypatch.delenv(CCLI_LICENSE_ENV, raising=False)

        # Act & Assert
        with pytest.raises(ComposeError, match="license number is not set"):
            combined_lyrics(DAY, PARTS)

    @pytest.mark.parametrize(
        "part",
        [
            reading_part(f"Respon{VT}sive", lyrics_heading=True),
            SectionPart(
                ServiceSection(
                    line=1,
                    heading="CTW",
                    reading=Reading("Lorem 1:2", f"E{VT}SV", text="x"),
                ),
                ("Lorem ipsum.",),
            ),
            SongPart(entry(1, f"Amet{VT}Consectetur", hymnal="133"), EMPTY),
        ],
        ids=["section heading", "translation", "hymnal song name"],
    )
    def test_text_a_word_file_cannot_hold_is_refused(self, part: SectionPart | SongPart) -> None:
        """When a printed string holds a control character, combined_lyrics should refuse it.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError):
            combined_lyrics(DAY, (part,))

    @pytest.mark.parametrize("case", list(NOTE_CASES))
    def test_a_note_for_the_slide_builder_is_left_out(self, case: str) -> None:
        """When a song's slide lyrics hold a blank-slide note, combined_lyrics should drop it.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange
        noted, plain = NOTE_CASES[case]
        with_note = (SongPart(entry(1, "Lorem Ipsum"), EMPTY, sheet_of(*noted)),)
        without = (SongPart(entry(1, "Lorem Ipsum"), EMPTY, sheet_of(*plain)),)

        # Act
        printed = texts(combined_lyrics(DAY, with_note).document)

        # Assert
        assert printed == texts(combined_lyrics(DAY, without).document)
        assert not any(text.startswith("[") for text in printed)
        assert "Dolor sit amet" in printed


class TestLyricsBlock:
    def test_only_the_title_stays_bold(self) -> None:
        """When a slide lyrics sheet is made ready, lyrics_block should keep only the title bold.

        Function under test: :func:`songsheets.compose.combined.lyrics_block`
        """
        # Arrange
        document = lyrics()
        assert any(run.bold for line in all_lines(document)[1:] for run in line.runs)

        # Act
        lines = all_lines(lyrics_block(document))

        # Assert
        assert all(run.bold for run in lines[0].runs)
        assert not any(run.bold for line in lines[1:] for run in line.runs)
        assert not any(line.break_bold for line in lines[1:])

    def test_the_result_is_one_paragraph_of_the_same_words(self) -> None:
        """When a slide lyrics sheet is made ready, lyrics_block should keep every line's words.

        Function under test: :func:`songsheets.compose.combined.lyrics_block`
        """
        # Arrange
        document = lyrics()

        # Act
        block = lyrics_block(document)

        # Assert
        assert len(block.paragraphs) == 1
        assert texts(block) == texts(document)

    def test_a_ccli_line_is_kept_whole_even_if_its_copyright_says_license(self) -> None:
        """When the copyright text holds "CCLI License", lyrics_block should not cut it short.

        The slide lyrics sheet is built with no license number, so nothing is cut here.

        Function under test: :func:`songsheets.compose.combined.lyrics_block`
        """
        # Arrange
        source = tuple(
            "{copyright: 0000 CCLI License Lorem}" if line.startswith("{copyright") else line
            for line in SOURCE
        )

        # Act
        printed = texts(lyrics_block(lyrics(*source)))

        # Assert
        assert any(text.endswith("0000 CCLI License Lorem") for text in printed)

    def test_a_blank_slide_note_and_the_spacer_after_it_are_dropped(self) -> None:
        """When a sheet holds a blank-slide note, lyrics_block should drop it and its spacer.

        Function under test: :func:`songsheets.compose.combined.lyrics_block`
        """
        # Arrange
        document = sheet_of(TITLE, SPACER, NOTE, SPACER, WORDS, SPACER, CCLI)

        # Act
        printed = texts(lyrics_block(document))

        # Assert
        assert printed == ["Lorem Ipsum", "", "Dolor sit amet", "", "CCLI Song # 0000000"]
```

- [x] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_combined_lyrics.py -q --no-testmon`
Expected: FAIL, `cannot import name 'lyrics_block'`.

- [x] **Step 3: Write the implementation**

Add to `src/songsheets/compose/combined.py`. Import `lyrics_heading`, `text_lines` from
`songsheets.compose.readings`; `check_text` from `songsheets.compose.text` (beside
`line_of`); `PACKET_LYRICS` from `songsheets.profile`; `re`. `Line` joins the module's
imports from `songsheets.docx_io`. Nothing is imported from `compose.packet`: the CCLI line
needs no cutting, because the caller builds the slide lyrics with `with_license=False`.

```python
_SLIDE_NOTE = re.compile(r"^\[.*\]$")
"""A note meant for whoever builds the slides, such as ``[instrumental: blank slide]``."""


def lyrics_block(document: Document) -> Document:
    """Return a slide lyrics sheet made ready for a combined lyrics file (rules 3A item 11).

    ``document`` is a sheet built with ``slide_lyrics(..., with_license=False)``, so its CCLI
    line already stops before the license number. Only the title, its first line, stays
    bold: a chorus is set like a verse there (rule changed 2026-12-10). A note for the slide
    builder is dropped with the spacer after it, so no empty block is left. The command's own
    build never makes such a note; the filter guards a sheet another caller built.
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
        kept.append(line)
    return replace(document, paragraphs=(Paragraph(tuple(kept)),))


def combined_lyrics(
    day: date, parts: Sequence[SectionPart | SongPart], sheet: SheetProfile = PACKET_LYRICS
) -> Built:
    """Build the combined lyrics file: the readings, the hymnal songs' titles, the songs' words.

    A reading is paragraphs of its own: with ``lyrics-heading``, the section's heading (bold,
    one line, no space after it); then its reference and translation (bold, one line, no
    space after it); then its text. Every heading is a one-line paragraph, because the
    bulletin command reads a paragraph whose first line is all bold and that has more
    lines after it as a song. A section with no reading is not printed.

    A song with a hymnal number is always one line of title and number, **whether or not
    it is in the skipped tail of ``lyrics-file: skip last N songs``**: only a song's words
    are governed by that setting, and the bulletin command takes a hymnal song's printed
    title from this line. A hymnal song's words are never printed. Any other song with
    ``lyrics`` is printed whole, starting a column. ``lyrics`` must be a slide lyrics sheet
    built with ``with_license=False``.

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
            check_text(reading.translation, "a reading's translation")
            if part.section.lyrics_heading:
                check_text(part.section.heading, "a section heading")
                heading = line_of([Run(part.section.heading, size, bold=True)], size)
                paragraphs.append(replace(_paragraph([heading]), spacing_after=0))
            reference = lyrics_heading(reading, sheet)
            paragraphs.append(replace(_paragraph([reference]), spacing_after=0))
            paragraphs.append(_paragraph(text_lines(part.paragraphs, sheet)))
        elif part.entry.hymnal is not None:
            check_text(part.entry.name, "a song's title")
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

A hymnal song prints the name the service description gives it (`entry.name`), which is the
song folder's name; the command (Task 11) passes a `SongEntry` whose `name` is the song
source's `{title}` when the source has one, so the printed title is the hymn's own.

Export `combined_lyrics` and `lyrics_block` from `src/songsheets/compose/__init__.py`,
beside the names Task 7 added (keep `__all__` sorted). In the module docstring of the same
file, change Task 7's sentence to "The combined chords file (`combined_chords`) and the
combined lyrics file (`combined_lyrics`) are built here. Not here yet: large print and
cutting lines wider than the column."

- [x] **Step 4: Run the tests to see them pass**

Run: the Step 2 command. Expected: all pass.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/compose tests/unit/test_compose_combined_lyrics.py
```

```bash
git commit -m "feat(compose): build a service's combined lyrics file"
```

---

> **As built (`dcb556f`):** matches plan.

### Task 9: Whether an existing combined file is the same

Decision 2. `compare.compare_files` renders both files and refuses a file with a footer.
A combined file is compared from its content instead.

**Files:**

- Modify: `src/songsheets/compare.py`
- Test: `tests/unit/test_compare_documents.py`

**Interfaces:**

- Consumes: `compare.text_rows`, `compare_rows`, `Comparison`; `docx_io.Document`; for the
  round-trip tests only, Task 7's and Task 8's `combined_chords` and `combined_lyrics`
  (and the `PARTS` of their test files).
- Produces:
  - `compare.Difference(same: bool, lines: tuple[str, ...])` (frozen dataclass).
    `Difference.lines` holds only differing lines, never a summary, and is empty only when
    `same`. A line about words is `"  line N (first two words): ..."`; `N` counts the lines of
    the **existing** file for `the line changed ...` and `line added` (lines only the
    existing file has), and the lines of the **new build** for `line removed` (lines only
    the build has). Task 12 prints a legend saying so.
  - `compare.document_difference(existing: Document, built: Document) -> Difference`

- [x] **Step 1: Write the failing tests**

```python
"""Tests for telling whether an existing file is the document about to be written."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import date

import pytest

from songsheets.compare import document_difference
from songsheets.compose.combined import SectionPart, combined_chords, combined_lyrics
from songsheets.docx_io import (
    Document,
    Footer,
    Line,
    PageSetup,
    Paragraph,
    Run,
    from_bytes,
    to_bytes,
)
from songsheets.service.model import Reading, ServiceSection
from tests.unit.test_compose_combined_chords import PARTS as CHORD_PARTS
from tests.unit.test_compose_combined_lyrics import PARTS as LYRIC_PARTS

pytestmark = pytest.mark.usefixtures("lorem_license")

DAY = date(2026, 1, 4)
NUMBERED = SectionPart(
    ServiceSection(line=1, heading="CTW", reading=Reading("Lorem 1:2", "ESV", text="x")),
    ("1 Lorem ipsum.", "All: 2 Dolor sit."),
)
"""A reading whose text starts with verse numbers, which a file holds as superscripts."""
REAL_FILES: dict[str, Callable[[], Document]] = {
    "chords": lambda: combined_chords(DAY, CHORD_PARTS).document,
    "lyrics": lambda: combined_lyrics(DAY, LYRIC_PARTS).document,
    "chords with verse numbers": lambda: combined_chords(DAY, (NUMBERED, *CHORD_PARTS)).document,
    "lyrics with verse numbers": lambda: combined_lyrics(DAY, (NUMBERED, *LYRIC_PARTS)).document,
}
"""Builders of real combined files: column breaks, spacers, superscripts, a 6 pt footer."""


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
        assert difference.lines == (
            "  line 2 (Dolor sit): the line changed; any chords on it were not compared",
        )

    def test_a_line_only_the_existing_file_has_is_added_by_its_own_number(self) -> None:
        """When the existing file has an extra line, document_difference should call it added.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        existing = document("Lorem ipsum", "Dolor sit")
        built = document("Lorem ipsum")

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert difference.lines == ("  line 2 (Dolor sit): line added",)

    def test_a_line_only_the_build_has_is_removed_by_the_builds_number(self) -> None:
        """When the build has an extra line, document_difference should call it removed.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        existing = document("Lorem ipsum")
        built = document("Lorem ipsum", "Dolor sit")

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert difference.lines == ("  line 2 (Dolor sit): line removed",)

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

    def test_a_different_footer_is_a_difference_and_never_reads_as_the_same(self) -> None:
        """When only the footers differ, document_difference should name the footer alone.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        existing = document("Lorem ipsum", license_number="11111")
        built = document("Lorem ipsum")

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert not difference.same
        assert difference.lines == ("the page footer differs",)
        assert "the same" not in difference.lines

    def test_changed_words_and_a_different_footer_are_both_listed(self) -> None:
        """When the words and the footer differ, document_difference should list both.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        existing = document("Lorem ipsum", "Dolor sit amet", license_number="11111")
        built = document("Lorem ipsum", "Dolor sit")

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert len(difference.lines) == 2
        assert "Dolor" in difference.lines[0]
        assert difference.lines[1] == "the page footer differs"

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
        assert not difference.same
        assert difference.lines == ("the page footer differs",)

    def test_a_picture_left_behind_does_not_make_a_difference(self) -> None:
        """When a file holds something the model drops, document_difference should not see it.

        ``Document.left_behind`` is left out of equality, so a file with a picture added by
        hand reads as the same. Task 12 does not report such a file as untouched.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        built = document("Lorem ipsum")
        existing = replace(built, left_behind={"drawing": 1})

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert difference.same


class TestRealCombinedFiles:
    @pytest.mark.parametrize("name", list(REAL_FILES))
    def test_a_real_combined_file_is_unchanged_by_a_write_and_a_read(self, name: str) -> None:
        """When a built combined file is written and read back, it should be the same document.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        built = REAL_FILES[name]()

        # Act
        existing = from_bytes(to_bytes(built))

        # Assert
        assert existing == built

    @pytest.mark.parametrize("name", list(REAL_FILES))
    def test_a_real_combined_file_read_back_is_the_same_as_its_build(self, name: str) -> None:
        """When a combined file is read back, document_difference should judge it the same.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        built = REAL_FILES[name]()
        existing = from_bytes(to_bytes(built))

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert difference.same
        assert difference.lines == ()
```

- [x] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compare_documents.py -q --no-testmon`
Expected: FAIL, `cannot import name 'document_difference'`.

- [x] **Step 3: Write the implementation**

Add to `src/songsheets/compare.py`:

```python
@dataclass(frozen=True)
class Difference:
    """Whether an existing file is the document about to be written, and how it differs.

    ``lines`` holds only differing lines, never a summary such as ``the same``, and is empty
    only when ``same`` is true.
    """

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

    Line numbers: ``N`` in ``line N`` counts the lines of the existing file for a changed or
    added line, and the lines of the new build for a removed line. A line the existing file
    has and the build does not is ``added``; a line only the build has is ``removed``.

    ``Document.left_behind`` is left out of equality, so a file with something the model
    drops (a picture added by hand) reads as the same.
    """
    if (
        existing.paragraphs == built.paragraphs
        and existing.page == built.page
        and existing.footer == built.footer
    ):
        return Difference(True)
    comparison = compare_rows(text_rows(built), text_rows(existing))
    # ``lines`` always ends with the summary (``the same`` or ``N lines changed``): leave it off.
    lines = [] if comparison.same else list(comparison.lines(show_all=True))[:-1]
    if existing.footer != built.footer:
        lines.append(_FOOTER)
    if not lines:
        lines.append(_FORMAT_ONLY)
    return Difference(False, tuple(lines))
```

`compare_rows(reference, sheet)` reports how `sheet` differs from `reference`. Here the new
build is the reference and the existing file is the sheet, so `lines_added` and
`lines_changed` are lines of the existing file, numbered in the existing file, and
`lines_removed` are lines only the build has, numbered in the build (`Comparison`'s own
docstring says the same). Text rows have no chords, so only the line notes appear.

- [x] **Step 4: Run the tests to see them pass**

Run: the Step 2 command. Expected: all pass. The first test also proves the round trip
`from_bytes(to_bytes(document)) == document` for a document with a footer, and
`TestRealCombinedFiles` proves it for the real combined files of Tasks 7 and 8 (column
breaks, empty spacer lines, superscript verse numbers, a 6 pt footer, 160/240 spacing). If
one fails, the fault is in `docx_io` and is fixed there, with a test in
`tests/unit/test_docx_io.py`.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/compare.py tests/unit/test_compare_documents.py
```

```bash
git commit -m "feat(compare): judge a combined file the same from its content"
```

---

> **As built (`217b744`):** diverged — docx_io's reader now counts page headers under left_behind['headers'], and document_difference compares whole documents (existing == built); reason: Task 9 opus review found a hand-added page header read as 'the same' (controller ruling: fix in docx_io).

### Task 10: The hymnal setting

Hymnal numbers are printed only when a hymnal is chosen, by its short code (`TWC`). A song's
number in that hymnal comes from the song itself. Which hymnal a service uses is decided by
the first of these that says anything (decision 4):

| Order | Where | Written as | Turns numbers off with |
|---|---|---|---|
| 1 | The command line | `--hymnal TWC` | `--no-hymnal` |
| 2 | The service description | a line `hymnal: TWC` | `hymnal: none` |
| 3 | The church's defaults file | `service-defaults.txt` in the service folder or any folder above it, holding `hymnal: TWC` | `hymnal: none` |
| 4 | Nothing says | | no numbers are printed |

The nearest defaults file wins: the one in the service folder before one in its parent.
Only one is read. `--hymnal` and `--no-hymnal` together are refused.

A song's number in the chosen hymnal is the first of: the service line's `hymnal <n>`
option; a `{meta: hymnal <CODE> <n>}` line in the song source (one line per hymnal the song
is in; the code is compared without regard to letter case); the hymnal's index file, when
there is one (the index comes from Task 14: `sheets hymnal-index` writes it, and Task 14
changes `commands/service.py` to read it, so Task 10 does not read it, and only an exact
match of the song's title to a hymn's first line sets a number from it). A song with no
number in the chosen hymnal is not in it.

**Files:**

- Create: `src/songsheets/service/hymnal.py`
- Modify: `src/songsheets/service/description.py` and `src/songsheets/service/model.py`
  (the `hymnal:` line)
- Test: `tests/unit/test_service_hymnal.py`, and tests added to the existing class
  `TestParseDescription` in `tests/unit/test_service_description.py` (the file that tests
  `parse_description`; its expected text for an unknown kind of line also changes)

**Interfaces:**

- Consumes: `chordpro.Song` (`extras`, each an `Extra` whose `text` is the directive as
  written, such as `{meta: hymnal TWC 133}`). The test file's own helpers `with_lines` and
  `problems_of` (`tests/unit/test_service_description.py`).
- Produces:
  - `service.model.Service.hymnal: str | None = None` (added by Task 10; `"none"` when the
    description says `hymnal: none`; None when it has no such line)
  - `service.hymnal.DEFAULTS_NAME = "service-defaults.txt"`
  - `service.hymnal.HymnalError(ValueError)`
  - `service.hymnal.Choice(code: str | None, source: str)` (frozen dataclass; `code` is
    upper case, None when no numbers are printed; `source` says where the choice came
    from, in words the command prints)
  - `service.hymnal.find_defaults(folder: Path) -> Path | None` (makes `folder` absolute
    first, with `.absolute()`, never `.resolve()`, so a relative `Path(".")` still finds a
    file above it, and a mapped drive is not turned into a network path)
  - `service.hymnal.read_defaults(path: Path) -> str | None` (the file's `hymnal` value)
  - `service.hymnal.choose(*, flag: str | None, no_flag: bool, described: str | None, folder: Path) -> Choice`
  - `service.hymnal.song_number(song: Song, code: str) -> str | None`

- [x] **Step 1: Write the failing tests**

```python
"""Tests for choosing a service's hymnal and finding a song's number in it."""

from pathlib import Path

import pytest

from songsheets.chordpro import read
from songsheets.service.hymnal import (
    DEFAULTS_NAME,
    Choice,
    HymnalError,
    choose,
    find_defaults,
    read_defaults,
    song_number,
)

LOREM_SOURCE = (
    "{title: Lorem Ipsum}\n"
    "{meta: hymnal TWC 133}\n"
    "{meta: hymnal abc 27}\n"
    "{start_of_verse: Verse 1}\nLorem ipsum\n{end_of_verse}\n"
)


def church(root: Path, value: str | None = "TWC") -> Path:
    """Make a church folder with a service folder two levels down; return the service folder.

    With ``value``, the church folder gets a defaults file holding ``hymnal: <value>``.
    """
    service = root / "Lorem Church" / "Worship" / "2026-01-04"
    service.mkdir(parents=True)
    if value is not None:
        (root / "Lorem Church" / DEFAULTS_NAME).write_text(f"hymnal: {value}\n", encoding="utf-8")
    return service


class TestChoose:
    @pytest.mark.parametrize(
        ("flag", "no_flag", "described", "defaults", "code", "source"),
        [
            # 1. the command line wins over everything
            ("ABC", False, "DEF", "TWC", "ABC", "--hymnal"),
            (None, True, "DEF", "TWC", None, "--no-hymnal"),
            # 2. then the service description
            (None, False, "DEF", "TWC", "DEF", "the service description"),
            (None, False, "none", "TWC", None, "the service description"),
            # 3. then the church's defaults file
            (None, False, None, "TWC", "TWC", DEFAULTS_NAME),
            (None, False, None, "none", None, DEFAULTS_NAME),
            # 4. nothing says: no numbers
            (None, False, None, None, None, "no hymnal is set"),
        ],
        ids=[
            "flag over description and defaults",
            "no-hymnal over description and defaults",
            "description over defaults",
            "description none over defaults",
            "defaults alone",
            "defaults none",
            "nothing set",
        ],
    )
    def test_the_first_place_that_says_anything_wins(
        self,
        tmp_path: Path,
        flag: str | None,
        no_flag: bool,
        described: str | None,
        defaults: str | None,
        code: str | None,
        source: str,
    ) -> None:
        """When several places name a hymnal, choose should take the first in the stated order.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, defaults)

        # Act
        choice = choose(flag=flag, no_flag=no_flag, described=described, folder=folder)

        # Assert
        assert choice.code == code
        assert source in choice.source

    def test_a_code_is_printed_in_capitals_whatever_its_case(self, tmp_path: Path) -> None:
        """When the code is typed in small letters, choose should return it in capitals.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, None)

        # Act
        choice = choose(flag="twc", no_flag=False, described=None, folder=folder)

        # Assert
        assert choice == Choice("TWC", "--hymnal")

    def test_both_flags_together_are_refused(self, tmp_path: Path) -> None:
        """When --hymnal and --no-hymnal are both given, choose should raise HymnalError.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path)

        # Act & Assert
        with pytest.raises(HymnalError, match="--hymnal and --no-hymnal"):
            choose(flag="TWC", no_flag=True, described=None, folder=folder)

    @pytest.mark.parametrize("code", ["", "T W C", "TWC!", "1TWC", "ABCDEFGHIJKLM"])
    def test_a_code_that_is_not_a_short_word_is_refused(self, tmp_path: Path, code: str) -> None:
        """When a hymnal code is not letters and digits, choose should raise HymnalError.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, None)

        # Act & Assert
        with pytest.raises(HymnalError, match="hymnal code"):
            choose(flag=code, no_flag=False, described=None, folder=folder)

    def test_the_source_names_the_defaults_file_it_read(self, tmp_path: Path) -> None:
        """When the choice comes from a defaults file, choose should say which file.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path)

        # Act
        choice = choose(flag=None, no_flag=False, described=None, folder=folder)

        # Assert
        assert choice.source == str(tmp_path / "Lorem Church" / DEFAULTS_NAME)

    @pytest.mark.parametrize(
        ("flag", "no_flag", "described", "code"),
        [("TWC", False, None, "TWC"), (None, True, None, None), (None, False, "DEF", "DEF")],
        ids=["--hymnal", "--no-hymnal", "description"],
    )
    def test_a_malformed_defaults_file_is_not_read_when_an_earlier_place_decides(
        self,
        tmp_path: Path,
        flag: str | None,
        no_flag: bool,
        described: str | None,
        code: str | None,
    ) -> None:
        """When an earlier place decides, choose should not read a malformed defaults file.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, None)
        (folder.parent.parent / DEFAULTS_NAME).write_text("color: red\n", encoding="utf-8")

        # Act
        choice = choose(flag=flag, no_flag=no_flag, described=described, folder=folder)

        # Assert
        assert choice.code == code

    def test_only_the_nearest_defaults_file_is_read(self, tmp_path: Path) -> None:
        """When a nearer file has no hymnal line, choose should not fall back to a farther one.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path)
        (folder.parent / DEFAULTS_NAME).write_text("# nothing yet\n", encoding="utf-8")

        # Act
        choice = choose(flag=None, no_flag=False, described=None, folder=folder)

        # Assert
        assert choice == Choice(None, "no hymnal is set")

    def test_hymnal_none_on_the_command_line_says_to_use_no_hymnal(self, tmp_path: Path) -> None:
        """When --hymnal none is given, choose should raise HymnalError pointing at --no-hymnal.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, None)

        # Act & Assert
        with pytest.raises(HymnalError, match="use --no-hymnal"):
            choose(flag="none", no_flag=False, described=None, folder=folder)

    def test_a_bad_code_in_the_description_is_refused(self, tmp_path: Path) -> None:
        """When the description names a code that is not a short word, choose should raise.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, None)

        # Act & Assert
        with pytest.raises(HymnalError, match="the service description: the hymnal code"):
            choose(flag=None, no_flag=False, described="T W C", folder=folder)

    @pytest.mark.parametrize("value", ["T W C", ""], ids=["spaced code", "empty value"])
    def test_a_bad_code_in_the_defaults_file_is_refused(self, tmp_path: Path, value: str) -> None:
        """When the defaults file holds a bad hymnal code, choose should raise naming the file.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, value)

        # Act & Assert
        with pytest.raises(HymnalError, match=rf"{DEFAULTS_NAME}: the hymnal code"):
            choose(flag=None, no_flag=False, described=None, folder=folder)

    def test_a_defaults_file_that_is_not_utf8_is_refused(self, tmp_path: Path) -> None:
        """When the defaults file is saved as UTF-16, choose should raise HymnalError.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, None)
        path = folder.parent.parent / DEFAULTS_NAME
        path.write_bytes("hymnal: TWC\n".encode("utf-16"))

        # Act & Assert
        with pytest.raises(HymnalError, match="cannot be read as UTF-8 text"):
            choose(flag=None, no_flag=False, described=None, folder=folder)


class TestFindDefaults:
    def test_the_nearest_file_wins(self, tmp_path: Path) -> None:
        """When two folders above hold a defaults file, find_defaults should return the nearer.

        Function under test: :func:`songsheets.service.hymnal.find_defaults`
        """
        # Arrange
        folder = church(tmp_path)
        nearer = folder.parent / DEFAULTS_NAME
        nearer.write_text("hymnal: ABC\n", encoding="utf-8")

        # Act
        found = find_defaults(folder)

        # Assert
        assert found == nearer

    def test_no_file_anywhere_above_is_none(self, tmp_path: Path) -> None:
        """When no folder above holds a defaults file, find_defaults should return None.

        Function under test: :func:`songsheets.service.hymnal.find_defaults`
        """
        # Arrange
        folder = church(tmp_path, None)

        # Act
        found = find_defaults(folder)

        # Assert
        assert found is None

    def test_a_relative_folder_still_finds_a_file_above_it(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the folder is given as "." from inside it, find_defaults should look above it.

        Function under test: :func:`songsheets.service.hymnal.find_defaults`
        """
        # Arrange
        folder = church(tmp_path)
        monkeypatch.chdir(folder)

        # Act
        found = find_defaults(Path("."))

        # Assert
        assert found is not None
        assert found.samefile(folder.parent.parent / DEFAULTS_NAME)


class TestReadDefaults:
    def test_reads_the_hymnal_line_among_comments_and_blank_lines(self, tmp_path: Path) -> None:
        """When the file has comments and a hymnal line, read_defaults should return its value.

        Function under test: :func:`songsheets.service.hymnal.read_defaults`
        """
        # Arrange
        path = tmp_path / DEFAULTS_NAME
        path.write_text("# Lorem Church\n\n  Hymnal :  TWC  \n", encoding="utf-8-sig")

        # Act
        value = read_defaults(path)

        # Assert
        assert value == "TWC"

    def test_a_file_with_no_hymnal_line_says_nothing(self, tmp_path: Path) -> None:
        """When the file has no hymnal line, read_defaults should return None.

        Function under test: :func:`songsheets.service.hymnal.read_defaults`
        """
        # Arrange
        path = tmp_path / DEFAULTS_NAME
        path.write_text("# nothing yet\n", encoding="utf-8")

        # Act
        value = read_defaults(path)

        # Assert
        assert value is None

    @pytest.mark.parametrize(
        "text", ["hymnal TWC\n", "color: red\n", "hymnal: TWC\nhymnal: ABC\n"]
    )
    def test_a_line_it_does_not_know_is_refused_with_its_number(
        self, tmp_path: Path, text: str
    ) -> None:
        """When a line is not a known setting, read_defaults should raise naming the line.

        Function under test: :func:`songsheets.service.hymnal.read_defaults`
        """
        # Arrange
        path = tmp_path / DEFAULTS_NAME
        path.write_text(text, encoding="utf-8")

        # Act & Assert
        with pytest.raises(HymnalError, match=r"line \d"):
            read_defaults(path)


class TestSongNumber:
    @pytest.mark.parametrize(("code", "number"), [("TWC", "133"), ("ABC", "27"), ("XYZ", None)])
    def test_reads_the_number_for_the_chosen_hymnal(self, code: str, number: str | None) -> None:
        """When the source lists hymnals, song_number should return the chosen one's number.

        Function under test: :func:`songsheets.service.hymnal.song_number`
        """
        # Arrange
        song = read(LOREM_SOURCE)

        # Act
        found = song_number(song, code)

        # Assert
        assert found == number

    @pytest.mark.parametrize("number", ["13b", "-3", "1.5", "\u0663"])
    def test_a_number_that_is_not_digits_is_refused(self, number: str) -> None:
        """When a hymnal line's number is not a whole number, song_number should raise.

        Function under test: :func:`songsheets.service.hymnal.song_number`
        """
        # Arrange
        song = read(f"{{title: Lorem}}\n{{meta: hymnal TWC {number}}}\n")

        # Act & Assert
        with pytest.raises(HymnalError, match="hymnal TWC"):
            song_number(song, "TWC")

    def test_a_second_line_for_the_same_hymnal_is_refused(self) -> None:
        """When two lines name the same hymnal, song_number should raise HymnalError.

        Function under test: :func:`songsheets.service.hymnal.song_number`
        """
        # Arrange
        song = read("{title: Lorem}\n{meta: hymnal TWC 133}\n{meta: hymnal twc 134}\n")

        # Act & Assert
        with pytest.raises(HymnalError, match="a second .* line for TWC"):
            song_number(song, "TWC")

    @pytest.mark.parametrize("line", ["{meta: hymnal TWC}", "{meta: hymnal}"])
    def test_a_hymnal_line_with_no_number_is_refused(self, line: str) -> None:
        """When a hymnal line has no number, song_number should raise HymnalError.

        Function under test: :func:`songsheets.service.hymnal.song_number`
        """
        # Arrange
        song = read(f"{{title: Lorem}}\n{line}\n")

        # Act & Assert
        with pytest.raises(HymnalError, match="write it as"):
            song_number(song, "TWC")

    def test_a_hymnal_line_inside_a_verse_is_not_found(self) -> None:
        """When a hymnal line sits inside a verse, song_number should not find it.

        ChordPro keeps a directive inside a section as a line of that section, not as one of
        the song's extras, so the number is looked for only among the lines before the first
        section.

        Function under test: :func:`songsheets.service.hymnal.song_number`
        """
        # Arrange
        song = read(
            "{title: Lorem}\n{start_of_verse: Verse 1}\n{meta: hymnal TWC 133}\n"
            "Lorem ipsum\n{end_of_verse}\n"
        )

        # Act
        found = song_number(song, "TWC")

        # Assert
        assert found is None
```

And in the file that tests `parse_description`, tests added to the existing class
`TestParseDescription` (one class per function under test). The file's own helpers
`with_lines` (a dated one-song description with the given lines after its song line, so the
extra lines start at line 3) and `problems_of` are used, because a description with no song
raises instead of returning a `Service`:

```python
    @pytest.mark.parametrize(
        ("line", "wanted"), [("hymnal: TWC", "TWC"), ("hymnal: none", "none"), ("", None)]
    )
    def test_reads_the_hymnal_line(self, line: str, wanted: str | None) -> None:
        """When the description has a hymnal line, parse_description should keep its value.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(line)

        # Act
        service = parse_description(text)

        # Assert
        assert service.hymnal == wanted

    def test_two_hymnal_lines_are_an_error(self) -> None:
        """When the description names a hymnal twice, parse_description should raise.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("hymnal: TWC", "hymnal: ABC")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == ("line 4: a second hymnal: line; the first is line 3",)

    def test_a_hymnal_line_with_no_value_is_an_error(self) -> None:
        """When the hymnal line has nothing after the colon, parse_description should raise.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("hymnal:")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == ("line 3: hymnal: has no value",)
```

The same file's existing `test_unknown_kind` case (the `pytest.param` with
`id="unknown kind"`, `test_service_description.py` lines 258-263) asserts the old list of line
starts. Change its expected text to
`"line 3: 'hymn' is not a kind of line; a line starts with date:, readings-from:, hymnal:, "`
followed by `"song, item, reading or lyrics-file:"`.

- [x] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_service_hymnal.py tests/unit/test_service_description.py -q --no-testmon`
Expected: FAIL. `test_service_hymnal.py` fails at import, `No module named
'songsheets.service.hymnal'`; in `test_service_description.py` the new hymnal tests and the
unknown-kind case fail.

- [x] **Step 3: Write `src/songsheets/service/hymnal.py`**

```python
"""Which hymnal a service uses, and a song's number in it (design section 4.4).

Hymnal numbers are printed only when a hymnal is chosen. The choice is the first of: the
command line, the service description, the church's defaults file, nothing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from songsheets.chordpro import Song

DEFAULTS_NAME = "service-defaults.txt"
"""A church's defaults file, kept in the church's own folder, above its service folders."""
NONE = "none"
"""The value that says: print no hymnal numbers."""

_CODE = re.compile(r"[A-Za-z][A-Za-z0-9]{0,11}")
_SETTING = re.compile(r"^\s*([A-Za-z-]+)\s*:\s*(.*?)\s*$")
_SONG_LINE = re.compile(r"^\{\s*meta\s*:\s*hymnal(?:\s+([^}]*?))?\s*\}$", re.IGNORECASE)


class HymnalError(ValueError):
    """A hymnal setting or a song's hymnal line that cannot be used; the message says why."""


@dataclass(frozen=True)
class Choice:
    """The hymnal a service uses: its code in capitals, or None for no numbers.

    ``source`` says where the choice came from, in words the command prints.
    """

    code: str | None
    source: str


def _checked(value: str, where: str, *, allow_none: bool = True) -> str | None:
    """Return a hymnal code in capitals, or None for ``none``; refuse anything else.

    ``allow_none`` is False for the command line, where ``--no-hymnal`` is the way to say it.
    """
    text = value.strip()
    if text.lower() == NONE:
        if not allow_none:
            raise HymnalError(f"{where} {NONE}: use --no-hymnal to print no hymnal numbers")
        return None
    if not _CODE.fullmatch(text):
        raise HymnalError(
            f"{where}: the hymnal code {value!r} must be a short word of letters and digits, "
            f"such as TWC, or {NONE!r}"
        )
    return text.upper()


def find_defaults(folder: Path) -> Path | None:
    """Return the nearest defaults file: in ``folder``, or in the closest folder above it.

    A relative ``folder`` is made absolute first (``.absolute()``, never ``.resolve()``: that
    can turn a mapped drive into a network path), so ``Path(".")`` from inside the service
    folder still finds a file above it.
    """
    folder = folder.absolute()
    for place in (folder, *folder.parents):
        path = place / DEFAULTS_NAME
        if path.is_file():
            return path
    return None


def read_defaults(path: Path) -> str | None:
    """Return the ``hymnal`` value of a defaults file, or None when it has no such line.

    The file is plain text, UTF-8: one ``name: value`` per line, blank lines and lines
    starting with ``#`` ignored. ``hymnal`` is the only name known today.

    Raises:
        HymnalError: A line is not ``name: value``, names a setting this command does not
            know, or sets ``hymnal`` a second time; the message gives the line's number.
        OSError: The file cannot be read.
        UnicodeDecodeError: The file is not UTF-8 text.

    """
    found: str | None = None
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        setting = _SETTING.match(line)
        if setting is None or setting.group(1).lower() != "hymnal":
            raise HymnalError(
                f"{path}, line {number}: not a setting this command knows: {line.strip()}"
            )
        if found is not None:
            raise HymnalError(f"{path}, line {number}: hymnal is set twice")
        found = setting.group(2)
    return found


def choose(*, flag: str | None, no_flag: bool, described: str | None, folder: Path) -> Choice:
    """Choose a service's hymnal from the first place that says anything.

    The order: ``--hymnal <code>`` or ``--no-hymnal`` on the command line; a ``hymnal:``
    line in the service description (``described``); the nearest defaults file at or above
    ``folder``; and when none says anything, no hymnal, so no numbers are printed.

    Raises:
        HymnalError: Both flags were given, or a code is not a short word (``--hymnal none``
            is refused: use ``--no-hymnal``), or the defaults file cannot be read as UTF-8
            text. The defaults file is read only when no earlier place decides, and only the
            nearest one is read.

    """
    if flag is not None and no_flag:
        raise HymnalError("--hymnal and --no-hymnal cannot both be given")
    if no_flag:
        return Choice(None, "--no-hymnal")
    if flag is not None:
        return Choice(_checked(flag, "--hymnal", allow_none=False), "--hymnal")
    if described is not None:
        return Choice(_checked(described, "the service description"), "the service description")
    path = find_defaults(folder)
    if path is not None:
        try:
            value = read_defaults(path)
        except UnicodeDecodeError as error:
            raise HymnalError(f"{path} cannot be read as UTF-8 text") from error
        except OSError as error:
            raise HymnalError(f"{path} cannot be read: {error}") from error
        if value is not None:
            return Choice(_checked(value, str(path)), str(path))
    return Choice(None, "no hymnal is set")


def song_number(song: Song, code: str) -> str | None:
    """Return the song's number in the hymnal ``code``, from its ``{meta: hymnal ...}`` lines.

    A song source holds one such line per hymnal the song is in:
    ``{meta: hymnal TWC 133}``. The code is compared without regard to letter case. Only lines
    before the first section are found: ChordPro keeps one inside a verse as a line of the
    verse.

    Raises:
        HymnalError: A hymnal line is not ``hymnal <code> <number>``, the line for ``code``
            has a number that is not a whole number, or two lines are for ``code``.

    """
    number: str | None = None
    for extra in song.extras:
        found = _SONG_LINE.match(extra.text.strip())
        if found is None:
            continue
        parts = (found.group(1) or "").split()
        if len(parts) != 2:
            raise HymnalError(f"{extra.text.strip()}: write it as {{meta: hymnal CODE number}}")
        if parts[0].upper() != code.upper():
            continue
        if number is not None:
            raise HymnalError(f"a second {{meta: hymnal ...}} line for {code.upper()}")
        if not (parts[1].isascii() and parts[1].isdigit()):
            raise HymnalError(
                f"{{meta: hymnal {parts[0]} {parts[1]}}}: the number must be a whole number"
            )
        number = parts[1]
    return number
```

`chordpro.read` keeps a top-level `{meta: hymnal TWC 133}` in `Song.extras` with its braces
(`chordpro.py`, `_metadata`). One inside a section becomes a
`Line(kind=LineKind.DIRECTIVE)` and is not found (see
`test_a_hymnal_line_inside_a_verse_is_not_found`).

- [x] **Step 4: Read the `hymnal:` line of a service description**

In `src/songsheets/service/model.py` add to `Service`, after `skip_last`:

```python
    hymnal: str | None = None
    """The description's ``hymnal:`` line as written (``TWC``, ``none``), or None without one."""
```

Also add `hymnal` to the `Service` class docstring's list of fields.

In `src/songsheets/service/description.py` (`_header` already rejects a second line and an
empty value for any name in `_HEADERS`):

(a) Add the name to the headers:

```python
_HEADERS = ("date:", "readings-from:", "lyrics-file:", "hymnal:")
```

(b) In `_finish`, after the `readings_from = ...` line, add
`hymnal = reader.headers.get("hymnal:")`, and in the `Service(...)` call add
`hymnal=None if hymnal is None else hymnal[1],` beside `readings_from=...`. The value is kept
as written; `service.hymnal` judges it.

(c) Extend the unknown-kind message to list the new line start. The two f-string pieces at
`description.py` lines 146-147 become:

```python
                f"{kind!r} is not a kind of line; a line starts with date:, readings-from:, "
                "hymnal:, song, item, reading or lyrics-file:",
```

Also add `hymnal:` to the module docstring's list of kinds (line 3), and to the `_header`
docstring ("Record a ``date:``, ``readings-from:``, ``lyrics-file:`` or ``hymnal:`` line.").

(d) Update the expected unknown-kind text in
`tests/unit/test_service_description.py` as set out in Step 1.

- [x] **Step 5: Run the tests to see them pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_service_hymnal.py tests/unit/test_service_description.py -q --no-testmon`
Expected: all pass.

- [x] **Step 6: Commit**

```bash
git add src/songsheets/service tests/unit/test_service_hymnal.py tests/unit/test_service_description.py
```

```bash
git commit -m "feat(service): choose a service's hymnal by flag, description or church defaults"
```

---

> **As built (`f1feac6`):** matches plan.

### Task 11: Read a service folder and build its files in memory

The first half of the command. It reads everything and builds everything, and writes
nothing. Any problem stops it here, before a file is touched.

**Files:**

- Create: `src/songsheets/commands/service.py`, `tests/service_folder.py`
- Modify: `tests/service_tree.py` (`write_source` takes a `title` and a `body`)
- Test: `tests/unit/test_command_service_build.py`

**Interfaces:**

- Consumes: Tasks 4 (`packet_chart`, `slide_lyrics(..., with_license=False)`,
  `tests.compose_helpers.license_words_in`), 5 (`pasted_chart`), 7, 8, 10 (`choose`,
  `song_number`, `Service.hymnal`, `find_defaults`);
  `service.description.read_description`, `service.resolve.resolve`,
  `combined_file_names`, `planned_shortcuts`; `service.shortcuts.shortcut_bytes`,
  `shortcut_name`; `notes.read_notes`, `pick`, `reading_hash`, `service_option`,
  `ParagraphRange`; `chordpro.read_file`; `docx_io.read_docx`, `to_bytes`. Nothing in this
  task calls `profile.songs_root()`; Task 12 does.
- Produces:
  - `commands.service.Planned(target: Path, data: bytes, document: Document | None, shortcut_target: Path | None = None)`
    (frozen dataclass; `document` is None for a shortcut)
  - `commands.service.Plan(files: tuple[Planned, ...], notes: tuple[str, ...], hymnal: Choice)`
  - `commands.service.plan_service(description: Path, songs_root: Path, *, hymnal: str | None = None, no_hymnal: bool = False) -> Plan`
    (raises `CommandError`). `hymnal` and `no_hymnal` are the command line's `--hymnal
    <code>` and `--no-hymnal`; the service description's own `hymnal:` line and the
    church's defaults file are read inside, through Task 10's `choose`. The description's
    path is made absolute first, so a relative path (the command run from inside the
    service folder) still finds the defaults file above it and plans absolute targets.
  - `commands.service._number_for(entry, source, choice, notes)`, `_song_part(song,
    in_lyrics_file, choice, notes)` and `_parts(resolved, choice, notes)`. Task 14 adds a
    `hymns` argument before `notes` in all three (no default, and no Task 11 test calls
    one directly), and inserts its index lookup into `_number_for` between the song source's
    number and the `return`.
  - `tests/service_folder.py`: `make_service(root: Path, *, lines: Sequence[str] | None = None) -> Path`
    returning the path of the service description it wrote, with a Songs tree beside it
    and a `.txt` notes file. Two of its songs have a body (chords and words) and a printed
    title that differs from the folder name; `FIRST_SONG`, `SECOND_SONG`, `BODIES` and
    `TITLES` name them.

Rules this task fixes (each has a test below):

- A song with a number in the chosen hymnal is sung from the hymnal, so the lyrics file
  prints its title and number and not its words. That title-and-number line is printed
  whether or not the song is in the skipped tail of `lyrics-file: skip last N songs`; only
  the song's words follow `skip last N`. The bulletin command reads the line (decision 4).
- A pasted chart (`chart:` option) is pasted as it is. Its number is whatever it already
  shows, so it is not given the chosen hymnal number; the plan says so in a note. The
  lyrics file still prints the number.

- [x] **Step 1: Write the test helpers**

`tests/service_tree.py` writes a song source holding only a title, so no chart or slide
lyrics can be built from it. Give `write_source` two optional keyword-only arguments, a
`title` (default: the folder's name) and a `body` (lines appended after the title and
arrangement lines). Existing callers are unchanged. Replace the function:

```python
def write_source(
    folder: Path,
    name: str | None = None,
    arrangement: str | None = None,
    *,
    title: str | None = None,
    body: Sequence[str] = (),
) -> Path:
    """Write a Lorem song source in ``folder``, named ``<name or folder name>.cho``.

    The title is ``title`` or the folder's name; ``body`` lines (chords, sections) follow.
    """
    lines = [f"{{title: {title or folder.name}}}"]
    if arrangement is not None:
        lines.append(f"{{x_arrangement: {arrangement}}}")
    lines.extend(body)
    path = folder / f"{name or folder.name}.cho"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
```

Add `from collections.abc import Sequence` to the file's imports (above `from pathlib
import Path`), and change the module docstring's second sentence to "Every song folder gets
its song source, ``<folder name>.cho``, holding only a title unless a test gives it a body."

`tests/service_folder.py`:

```python
"""A Lorem service folder for tests: a description, a notes file and a Songs tree.

Tasks 12 and 14 edit the ``default_lines`` strings (the readings, the sections, the
``hymnal 133`` option): change them there, not in a copy.
"""

from collections.abc import Sequence
from pathlib import Path

from songsheets.notes import ParagraphRange, service_option, text_paragraphs
from tests.service_tree import make_songs_tree, write_source

NOTES = "Lorem ipsum dolor.\n\nAll: Sit amet consectetur.\n\nAdipiscing elit sed.\n"
DESCRIPTION_NAME = "2026-01-04 service.txt"
FIRST_SONG = "Dolor Sit"
"""The Songs folder of the first song the default description names."""
SECOND_SONG = "Lorem"
"""The Songs folder of the second song; the default description makes it a hymn."""
TITLES = ("Lorem Title One", "Lorem Title Two")
"""The printed titles of the two songs: they differ from the folder names on purpose."""
BODIES = (
    ("{key: G}", "{start_of_verse: Verse 1}", "[G]Lorem ipsum dolor", "{end_of_verse}"),
    ("{key: G}", "{start_of_verse: Verse 1}", "[G]Sit amet consectetur", "{end_of_verse}"),
)
"""The chords and words of the two songs; each has words the other lacks."""


def default_lines(song: str, hymn: str) -> list[str]:
    """Return a description of one reading, one built song, one section and one hymn."""
    option = service_option(text_paragraphs(NOTES), ParagraphRange(1, 2))
    return [
        "date: 2026-01-04",
        "readings-from: notes.txt",
        "",
        f"item CTW | reading Lorem 1:2, 6 ESV | {option}",
        f"song {song} | key G",
        "item Prayer Time",
        f"song {hymn} | key G | hymnal 133",
    ]


def make_service(root: Path, *, lines: Sequence[str] | None = None) -> Path:
    """Make a service folder and a Songs tree under ``root``; return the description's path.

    The Songs tree is ``tests.service_tree.make_songs_tree``'s, with ``FIRST_SONG`` and
    ``SECOND_SONG`` rewritten to hold a body and a title of their own. With no ``lines`` the
    description uses those two songs. The service folder is ``root/services/2026-01-04``.
    """
    songs = make_songs_tree(root)
    for folder, title, body in zip((FIRST_SONG, SECOND_SONG), TITLES, BODIES, strict=True):
        write_source(songs / folder, title=title, body=body)
    folder = root / "services" / "2026-01-04"
    folder.mkdir(parents=True)
    (folder / "notes.txt").write_text(NOTES, encoding="utf-8")
    description = folder / DESCRIPTION_NAME
    text = "\n".join(lines if lines is not None else default_lines(FIRST_SONG, SECOND_SONG))
    description.write_text(text + "\n", encoding="utf-8")
    return description
```

`FIRST_SONG` and `SECOND_SONG` are plain top-level folders of `SONG_FOLDERS`, and no other
folder's name matches either one exactly, so the song lookup finds each. Check
`ParagraphRange(1, 2)` prints as `1-2` (it does at HEAD: `service_option` builds
`paragraphs 1-2 @<hash>`).

- [x] **Step 2: Write the failing tests**

```python
"""Tests for reading a service folder and building its files in memory.

Every test builds a chart or a combined file, so the module sets the Lorem CCLI license
(``lorem_license``). An autouse fixture hides any ``service-defaults.txt`` that lies outside
the test's own temp folder, so a real file on the machine cannot change a result.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from songsheets.commands import CommandError
from songsheets.commands.service import Plan, plan_service
from songsheets.compose import keyed_chart
from songsheets.docx_io import Document, Line, Run, from_bytes, to_bytes
from songsheets.service import hymnal as hymnal_module
from songsheets.service.resolve import combined_file_names
from songsheets.service.shortcuts import shortcut_name
from tests.compose_helpers import license_words_in, song_of, texts
from tests.service_folder import (
    BODIES,
    DESCRIPTION_NAME,
    FIRST_SONG,
    SECOND_SONG,
    TITLES,
    make_service,
)

pytestmark = pytest.mark.usefixtures("lorem_license")

NAMES = combined_file_names(date(2026, 1, 4))
SHORTCUTS = [shortcut_name(1, FIRST_SONG), shortcut_name(2, SECOND_SONG)]


@pytest.fixture(autouse=True)
def defaults_only_inside_the_temp_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Ignore a ``service-defaults.txt`` found outside ``tmp_path``; keep the ones inside it."""
    real = hymnal_module.find_defaults
    inside = tmp_path.resolve()

    def find(folder: Path) -> Path | None:
        found = real(folder)
        return found if found is not None and inside in found.resolve().parents else None

    monkeypatch.setattr(hymnal_module, "find_defaults", find)


def songs_of(description: Path) -> Path:
    """Return the Songs folder ``make_service`` made beside ``description``'s services folder."""
    return description.parents[2] / "Songs"


def plan_of(description: Path, *, hymnal: str | None = None, no_hymnal: bool = False) -> Plan:
    """Plan ``description`` against the Songs folder ``make_service`` made."""
    return plan_service(description, songs_of(description), hymnal=hymnal, no_hymnal=no_hymnal)


def planned_names(description: Path) -> list[str]:
    """Return the names of the files a run would write for ``description``."""
    return [planned.target.name for planned in plan_of(description).files]


def edit_description(description: Path, old: str, new: str) -> None:
    """Replace the first ``old`` in the description with ``new``."""
    text = description.read_text(encoding="utf-8").replace(old, new, 1)
    description.write_text(text, encoding="utf-8")


def printed_of(plan: Plan, index: int) -> list[str]:
    """Return the printed lines of the ``index``-th planned file (0 chords, 1 lyrics)."""
    return texts(from_bytes(plan.files[index].data))


def lorem_chart(*, license_line: bool = True) -> Document:
    """Return an existing chart to paste: a keyed chart titled ``Pasted Lorem``.

    With ``license_line`` false a last line without the license is added, as a chart that
    never had one.
    """
    song = song_of("{title: Pasted Lorem}", "{meta: ccli 0000000}", *BODIES[0])
    document = keyed_chart(song, ("G",)).document
    if license_line:
        return document
    last = document.paragraphs[-1]
    extra = Line((Run("Lorem ipsum", 6),), 6)
    return replace(
        document,
        paragraphs=(*document.paragraphs[:-1], replace(last, lines=(*last.lines, extra))),
    )


def write_chart(description: Path, document: Document) -> None:
    """Save ``document`` in the first song's folder as the chart that ``chart: alt`` finds."""
    folder = songs_of(description) / FIRST_SONG
    (folder / f"{FIRST_SONG} - G alt.docx").write_bytes(to_bytes(document))


class TestPlanService:
    def test_plans_the_two_files_and_a_shortcut_per_song(self, tmp_path: Path) -> None:
        """When a service has two songs, plan_service should plan both files and two shortcuts.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        names = planned_names(description)

        # Assert
        assert names == [NAMES.chords, NAMES.lyrics, *SHORTCUTS]

    def test_writes_nothing(self, tmp_path: Path) -> None:
        """When a service is planned, plan_service should leave the service folder as it was.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        before = sorted(path.name for path in description.parent.iterdir())

        # Act
        plan_of(description)

        # Assert
        assert sorted(path.name for path in description.parent.iterdir()) == before

    def test_the_reading_text_comes_from_the_notes_file(self, tmp_path: Path) -> None:
        """When a reading names paragraphs, plan_service should print their text.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        printed = printed_of(plan_of(description), 0)

        # Assert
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
            plan_of(description)

    def test_a_reading_past_the_end_of_the_notes_names_the_reading(
        self, tmp_path: Path
    ) -> None:
        """When a reading names paragraphs the notes lack, plan_service should name the reading.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(
            tmp_path,
            lines=[
                "date: 2026-01-04",
                "readings-from: notes.txt",
                "",
                "item CTW | reading Lorem 1:2 ESV | paragraphs 3-9 @0000",
                f"song {FIRST_SONG} | key G",
            ],
        )

        # Act & Assert
        with pytest.raises(CommandError, match="Lorem 1:2 ESV"):
            plan_of(description)

    def test_a_typed_reading_needs_no_notes_file(self, tmp_path: Path) -> None:
        """When a reading carries its own text, plan_service should print it with no notes file.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(
            tmp_path,
            lines=[
                "date: 2026-01-04",
                "",
                "item Lorem | reading Lorem 1:2 ESV | text: Lorem ipsum.",
                f"song {FIRST_SONG} | key G",
            ],
        )

        # Act
        printed = printed_of(plan_of(description), 0)

        # Assert
        assert any("Lorem ipsum." in text for text in printed)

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
            plan_of(description)

    def test_a_song_that_cannot_be_built_names_it(self, tmp_path: Path) -> None:
        """When a song's source has no chords, plan_service should name the song's line number.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(
            tmp_path, lines=["date: 2026-01-04", "", "song Lorem Ipsum | key G"]
        )

        # Act & Assert
        with pytest.raises(CommandError, match=r"song 1, .*no chords"):
            plan_of(description)

    def test_the_printed_title_comes_from_the_song_source(self, tmp_path: Path) -> None:
        """When a source's {title} differs from its folder name, both files print the title.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        plan = plan_of(description, hymnal="TWC")

        # Assert
        chords, lyrics = printed_of(plan, 0), printed_of(plan, 1)
        assert any(text.startswith(TITLES[0]) for text in chords)
        assert any(text.startswith(TITLES[0]) for text in lyrics)
        assert f"{TITLES[1]}  #133" in lyrics
        assert SECOND_SONG not in chords + lyrics
        assert f"{SECOND_SONG}  #133" not in lyrics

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
        names = planned_names(description)

        # Assert
        assert names == [NAMES.chords, *SHORTCUTS]

    def test_the_skipped_tail_of_the_lyrics_file_keeps_a_hymns_title_line(
        self, tmp_path: Path
    ) -> None:
        """When a hymn is in the skipped tail, plan_service should keep its title and number.

        The bulletin command reads that line, so only the hymn's words are left out.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        edit_description(description, "hymnal 133", "hymnal 133\nlyrics-file: skip last 1 song")

        # Act
        plan = plan_of(description, hymnal="TWC")

        # Assert
        lyrics = printed_of(plan, 1)
        assert f"{TITLES[1]}  #133" in lyrics
        # Whole-line matches: the song's words are "Sit amet consectetur", where the reading
        # in the same file is "All: Sit amet consectetur." and so is not a match.
        assert "Sit amet consectetur" not in lyrics
        assert any(text.endswith("  (133)") for text in printed_of(plan, 0))
        assert "Lorem ipsum dolor" in lyrics

    def test_no_hymnal_chosen_prints_no_number_and_says_so(self, tmp_path: Path) -> None:
        """When no hymnal is chosen, plan_service should print no number and note the line's.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        plan = plan_of(description)

        # Assert
        assert plan.hymnal.code is None
        assert not any("(133)" in text for text in printed_of(plan, 0))
        assert not any("#133" in text for text in printed_of(plan, 1))
        assert "Sit amet consectetur" in printed_of(plan, 1)
        assert any("hymnal 133 is not printed" in note for note in plan.notes)

    def test_a_chosen_hymnal_prints_the_service_lines_number_in_both_files(
        self, tmp_path: Path
    ) -> None:
        """When a hymnal is chosen, plan_service should print the number in chords and lyrics.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        plan = plan_of(description, hymnal="TWC")

        # Assert
        assert plan.hymnal.code == "TWC"
        assert any(text.endswith("  (133)") for text in printed_of(plan, 0))
        assert any(text.endswith("  #133") for text in printed_of(plan, 1))

    def test_a_song_sources_own_number_is_used_for_the_chosen_hymnal(
        self, tmp_path: Path
    ) -> None:
        """When the song source lists the chosen hymnal, plan_service should print its number.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        source = songs_of(description) / FIRST_SONG / f"{FIRST_SONG}.cho"
        source.write_text(
            "{meta: hymnal TWC 27}\n{meta: hymnal ABC 9}\n" + source.read_text(encoding="utf-8"),
            encoding="utf-8",
        )

        # Act
        twc = plan_of(description, hymnal="TWC")
        other = plan_of(description, hymnal="XYZ")

        # Assert
        assert any(text.endswith("  (27)") for text in printed_of(twc, 0))
        assert not any("(27)" in text for text in printed_of(other, 0))

    def test_both_hymnal_flags_are_refused(self, tmp_path: Path) -> None:
        """When --hymnal and --no-hymnal are both given, plan_service should raise CommandError.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act & Assert
        with pytest.raises(CommandError, match="--no-hymnal"):
            plan_of(description, hymnal="TWC", no_hymnal=True)

    def test_the_church_defaults_file_chooses_the_hymnal(self, tmp_path: Path) -> None:
        """When a defaults file above the service names a hymnal, plan_service should use it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        (description.parent.parent / "service-defaults.txt").write_text(
            "hymnal: TWC\n", encoding="utf-8"
        )

        # Act
        chosen = plan_of(description)
        turned_off = plan_of(description, no_hymnal=True)

        # Assert
        assert chosen.hymnal.code == "TWC"
        assert "service-defaults.txt" in chosen.hymnal.source
        assert turned_off.hymnal.code is None

    def test_a_relative_description_path_still_finds_the_defaults_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the description is given as a bare file name, plan_service should still look above.

        This is how the command runs from inside the service folder. The targets it plans
        are absolute paths, whatever the working folder.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        (description.parent.parent / "service-defaults.txt").write_text(
            "hymnal: TWC\n", encoding="utf-8"
        )
        monkeypatch.chdir(description.parent)

        # Act
        plan = plan_service(Path(DESCRIPTION_NAME), songs_of(description))

        # Assert
        assert plan.hymnal.code == "TWC"
        assert all(item.target.is_absolute() for item in plan.files)

    def test_a_capo_builds_the_lower_chart_and_prints_the_cue(self, tmp_path: Path) -> None:
        """When a song line has a capo, plan_service should print the capo cue on its chart.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        edit_description(description, "| key G\n", "| key Bb | capo 3\n")

        # Act
        printed = printed_of(plan_of(description), 0)

        # Assert
        assert any("capo 3 (Bb)" in text for text in printed)

    def test_a_note_is_printed_as_a_cue(self, tmp_path: Path) -> None:
        """When a song line has a note, plan_service should print it as a cue on the chart.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        edit_description(description, "| key G\n", "| key G | note: lorem cue\n")

        # Act
        printed = printed_of(plan_of(description), 0)

        # Assert
        assert any("lorem cue" in text for text in printed)

    def test_a_chart_option_pastes_the_named_chart(self, tmp_path: Path) -> None:
        """When a song has a chart: option, plan_service should paste that chart, license cut.

        A pasted chart is pasted as it is, so it is not given the hymnal number; the plan
        says so in a note.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(
            tmp_path,
            lines=[
                "date: 2026-01-04",
                "",
                f"song {FIRST_SONG} | key G | chart: alt | hymnal 133",
            ],
        )
        chart = lorem_chart()
        write_chart(description, chart)

        # Act
        plan = plan_of(description, hymnal="TWC")

        # Assert
        printed = printed_of(plan, 0)
        assert license_words_in(texts(chart))
        assert any(text.startswith("Pasted Lorem") for text in printed)
        assert not any("(133)" in text for text in printed)
        assert not license_words_in(printed)
        assert any(
            note.startswith("song 1, ") and "pasted chart is not given the hymnal number" in note
            for note in plan.notes
        )

    @pytest.mark.parametrize(
        ("option", "with_chart", "expected"),
        [
            ("note: capo 3", False, "capo"),
            ("chart: alt", True, "no license number"),
        ],
        ids=["a warning of the description", "a note of a build"],
    )
    def test_warnings_and_build_notes_are_reported(
        self, tmp_path: Path, option: str, with_chart: bool, expected: str
    ) -> None:
        """When the description warns or a build has a note, plan_service should report it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(
            tmp_path,
            lines=["date: 2026-01-04", "", f"song {FIRST_SONG} | key G | {option}"],
        )
        if with_chart:
            write_chart(description, lorem_chart(license_line=False))

        # Act
        plan = plan_of(description)

        # Assert
        assert any(expected in note for note in plan.notes)

    @pytest.mark.parametrize("error", [OSError("no folder"), ValueError("no drive letter")])
    def test_a_shortcut_that_cannot_be_made_stops_the_run(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
    ) -> None:
        """When a shortcut cannot be made, plan_service should raise CommandError naming it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)

        def refuse(target: Path) -> bytes:
            raise error

        monkeypatch.setattr("songsheets.commands.service.shortcut_bytes", refuse)

        # Act & Assert
        with pytest.raises(CommandError, match=f"the shortcut to {FIRST_SONG}: "):
            plan_of(description)
```

- [x] **Step 3: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_service_build.py -q --no-testmon`
Expected: FAIL at import, `No module named 'songsheets.commands.service'`.

The test file's `pytestmark = pytest.mark.usefixtures("lorem_license")` is what sets the
Lorem CCLI license; without it the first build fails with "the CCLI license number is not
set". The autouse fixture `defaults_only_inside_the_temp_folder` replaces
`songsheets.service.hymnal.find_defaults` with a wrapper that ignores a defaults file
outside `tmp_path`; the defaults-file tests still work because they write theirs inside it.

- [x] **Step 4: Write the first half of `src/songsheets/commands/service.py`**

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
from songsheets.service.hymnal import Choice, HymnalError, choose, song_number
from songsheets.service.model import Reading, ServiceError, ServiceSection, SongEntry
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
    hymnal: Choice


def _number_for(
    entry: SongEntry, source: chordpro.Song, choice: Choice, notes: list[str]
) -> str | None:
    """Return the hymnal number to print for a song, or None (design section 4.4).

    With no hymnal chosen, nothing is printed, and a number typed on the service line is
    reported, not used. With one chosen, the service line's number comes first, then the
    song source's ``{meta: hymnal <CODE> <n>}`` line. A song with neither is not in the
    hymnal.
    """
    if choice.code is None:
        if entry.hymnal is not None:
            notes.append(
                f"song {entry.number}, {entry.name}: hymnal {entry.hymnal} is not printed, "
                f"because no hymnal is chosen ({choice.source})"
            )
        return None
    if entry.hymnal is not None:
        return entry.hymnal
    try:
        number = song_number(source, choice.code)
    except HymnalError as error:
        raise CommandError(f"song {entry.number}, {entry.name}: {error}") from error
    return number


def _reading_paragraphs(reading: Reading, numbered: tuple[str, ...] | None) -> tuple[str, ...]:
    """Return a reading's text as paragraphs: typed in the description, or from the notes.

    Raises:
        CommandError: The notes file is missing or was edited so the paragraphs no longer
            match the hash the description keeps; the reading is named.

    """
    if reading.text is not None:
        return (reading.text.strip(),)
    wanted = reading.paragraphs
    if wanted is None or numbered is None:
        raise CommandError(
            f"the reading {reading.name} has no text and no notes file to take it from"
        )
    try:
        texts = pick(numbered, ParagraphRange(wanted.first, wanted.last))
    except NotesError as error:
        raise CommandError(f"the reading {reading.name}: {error}") from error
    if reading_hash(texts) != wanted.hash:
        raise CommandError(
            f"the reading {reading.name}: paragraphs {wanted.first}-{wanted.last} of the notes "
            "file no longer hold the text they did when the service description was written. "
            "Run `sheets paragraphs` on the notes file and update the line."
        )
    return texts


def _song_part(
    song: ResolvedSong, in_lyrics_file: bool, choice: Choice, notes: list[str]
) -> SongPart:
    """Build one song's chart, and its slide lyrics when the lyrics file prints its words.

    A song with a number in the chosen hymnal is sung from the hymnal, so the lyrics file
    prints its title and number and not its words. The song part always carries the
    number, so that title-and-number line is printed even for a hymn in the skipped tail
    of ``lyrics-file: skip last N songs``: only the words follow ``skip last N``. A pasted
    chart is pasted as it is and is not given the number; a note says so.
    """
    entry = song.entry
    try:
        source = chordpro.read_file(song.source)
        number = _number_for(entry, source, choice, notes)
        print_words = in_lyrics_file and number is None
        if song.chart is not None:
            built = pasted_chart(read_docx(song.chart), song.chart.name)
            if number is not None:
                notes.append(
                    f"song {entry.number}, {entry.name}: the pasted chart is not given the "
                    "hymnal number"
                )
        else:
            cues = tuple(cue for cue in (entry.capo_cue, entry.note) if cue)
            built = packet_chart(
                source, entry.chart_keys, skip=entry.skip, hymnal=number, cues=cues
            )
        lyrics = None
        if print_words:
            lyrics = slide_lyrics(source, skip=entry.skip, with_license=False).document
    except (ComposeError, DocxError, chordpro.ChordProError, OSError) as error:
        raise CommandError(f"song {entry.number}, {entry.name}: {error}") from error
    notes.extend(f"song {entry.number}, {entry.name}: {note}" for note in built.notes)
    title = (source.title or "").strip() or entry.name
    return SongPart(replace(entry, name=title, hymnal=number), built.document, lyrics)


def _parts(
    resolved: ResolvedService, choice: Choice, notes: list[str]
) -> list[SectionPart | SongPart]:
    """Return the service's sections and songs in order, each built."""
    numbered: tuple[str, ...] | None = None
    if resolved.readings_from is not None:
        try:
            numbered = read_notes(resolved.readings_from).paragraphs
        except NotesError as error:
            raise CommandError(str(error)) from error
    with_words = {id(song) for song in resolved.lyrics_songs}
    parts: list[SectionPart | SongPart] = []
    for item in resolved.items:
        if isinstance(item, ServiceSection):
            reading = item.reading
            texts = _reading_paragraphs(reading, numbered) if reading is not None else ()
            parts.append(SectionPart(item, texts))
        else:
            parts.append(_song_part(item, id(item) in with_words, choice, notes))
    return parts


def plan_service(
    description: Path,
    songs_root: Path,
    *,
    hymnal: str | None = None,
    no_hymnal: bool = False,
) -> Plan:
    """Read a service description and build every file its run would write, in memory.

    Nothing is written. The Word files come first (chords, then lyrics), then one shortcut
    per song in service order. ``hymnal`` and ``no_hymnal`` are the command line's
    ``--hymnal <code>`` and ``--no-hymnal``; with neither, the hymnal is the service
    description's or the church defaults file's, or none (:func:`service.hymnal.choose`).

    ``description`` is made absolute first (never resolved, which could turn a mapped drive
    into a network path that a shortcut cannot hold), so a bare file name, as when the command
    runs from inside the service folder, still finds the defaults file above that folder and
    plans absolute targets.

    Raises:
        CommandError: The description, a song, the notes file, a reading or a shortcut cannot
            be used; the message names it.

    """
    description = description.absolute()
    try:
        service = read_description(description)
        resolved = resolve(service, songs_root, description.parent)
    except (ServiceError, SongLookupError, OSError) as error:
        raise CommandError(str(error)) from error
    try:
        choice = choose(
            flag=hymnal, no_flag=no_hymnal, described=service.hymnal, folder=description.parent
        )
    except HymnalError as error:
        raise CommandError(str(error)) from error
    notes = list(service.warnings)
    parts = _parts(resolved, choice, notes)
    names = combined_file_names(service.date)
    try:
        chords = combined_chords(service.date, parts).document
        planned = [Planned(description.parent / names.chords, to_bytes(chords), chords)]
        if service.lyrics_file:
            lyrics = combined_lyrics(service.date, parts).document
            planned.append(Planned(description.parent / names.lyrics, to_bytes(lyrics), lyrics))
    except (ComposeError, DocxError) as error:
        raise CommandError(str(error)) from error
    for shortcut in planned_shortcuts(resolved):
        try:
            data = shortcut_bytes(shortcut.target)
        except (ValueError, OSError) as error:
            raise CommandError(f"the shortcut to {shortcut.target.name}: {error}") from error
        planned.append(Planned(shortcut.path, data, None, shortcut.target))
    return Plan(tuple(planned), tuple(notes), choice)
```

The list is named `planned`, not `files`: Task 12 imports the `files` module into this
file. Likewise Task 12's `run_service` takes the Songs folder as a parameter, so it must
import the profile module (`from songsheets import profile`) and call `profile.songs_root()`
rather than import the function by name.

Facts the code relies on (checked at HEAD):

- `ResolvedService.lyrics_songs` is a property returning the same `ResolvedSong` objects as
  `items`, so `id()` finds them.
- `chordpro.read_file` raises `chordpro.ChordProError` (or `OSError`).
- `Reading.text` holds one line, so it is used as `(reading.text.strip(),)`.
- `Reading.name`, `SongEntry.capo_cue` and `SongEntry.chart_keys` are properties.
- `shortcut_bytes` raises `ValueError` (not a folder on a drive letter, or a shell item
  list of 64 KiB or more) and `OSError` (no such folder); the loop turns both into
  `CommandError`.

- [x] **Step 5: Run the tests to see them pass**

Run: the Step 3 command. Expected: all pass (the file's own tests, plus the parametrized
cases).

- [x] **Step 6: Commit**

Run `uv run ruff format` and `uv run ruff check` on the four files first, so the commit hook
does not rewrite staged files.

```bash
git add src/songsheets/commands/service.py tests/service_folder.py tests/service_tree.py tests/unit/test_command_service_build.py
```

```bash
git commit -m "feat(service): read a service folder and build its files in memory"
```

---

> **As built (`b232b04`):** matches plan.

### Task 12: Judge every file, then write

The second half of the command, and the part that protects the user's edits.

For each planned file the command decides one of:

| State | Meaning | Without `--overwrite` | With `--overwrite` | With `--overwrite --discard-edits` |
|---|---|---|---|---|
| missing | not there | write | write | write |
| same | there and the same as the build | leave; say so | leave | leave |
| stale build | differs; matches the written record | stop | back up, replace | back up, replace |
| hand-edited | differs; does not match the record, or has none | stop | **stop** | back up, replace |
| shortcut elsewhere | a shortcut of that name points at another folder | stop | back up, replace | back up, replace |

A shortcut is not in the written record, so replacing one never needs `--discard-edits`
(decision 11). "Hand-edited" covers both a file whose record says the tool wrote other bytes
and a file with no record at all; one message covers both. A Word file that cannot be read
(not a Word file, or the disk refuses it) is also "hand-edited": it is never replaced
without both flags, and it never ends in a traceback.

"Same" means two things: the file's bytes are exactly the build's, or its content is equal
to the build's (Task 9) while the bytes differ, as when an editor re-saved it. Only the
first is recorded as written (decision 13).

Rules (spec section 12.4, the `service` rows; decisions 3, 11 and 13):

- Everything is judged before anything is written. A stop writes nothing at all.
- A stop names each file that stopped it, says which state it is in, and for a Word file
  that was compared prints a legend once ("added: in your file only; removed: in the new
  build only") and how it differs (Task 9), at most 12 difference lines per file. The cap
  counts difference lines only, not the legend and not its own "and N more" line.
- Lock files are checked for every file that would be written, before anything is written.
  A lock stops the run even with `--overwrite`, and no backup is made.
- After each write the file is recorded (Task 2), with the bytes the tool wrote.
- A file whose bytes are exactly the build's, with no record or a stale one, is recorded
  too, so the next run knows it. (A run stopped after two of three files, run again,
  finds them the same.) A file that is the same by content but has different bytes is left
  unrecorded, so a later difference reads as edited by hand.
- If the record cannot be saved after a file was written, the run stops and says "wrote
  <name>, but could not record it" and what was written so far; running again finishes.
- After writing, each Word file's page count is printed, from OnlyOffice when it is
  installed and otherwise from LibreOffice with a note saying which; when both are there
  and disagree, both counts are printed.
- Results (`wrote ...`, "the same", the hymnal line, page counts) go to `echo`; stops, notes
  and errors go to `warn`, which the command sends to standard error
  (`commands/__init__.py`, "Conventions").
- Exit status 0 when everything was written or was already the same; 1 on a stop.

**Files:**

- Modify: `src/songsheets/commands/service.py`, `src/songsheets/cli.py`
- Test: `tests/unit/test_command_service_write.py`,
  `tests/integration/test_command_service_rendered.py`

**Interfaces:**

- Consumes: Tasks 2, 3, 9, 10, 11; `files.write_new`, `replace_with_backup`, `ensure_unlocked`,
  `judge_written`, `record_written`, `Written`, `FileSafetyError`;
  `service.shortcuts.judge_shortcut`, `ShortcutState`; `profile.songs_root`;
  `compare.document_difference`; `docx_io.from_bytes`; `render.convert`,
  `render.onlyoffice_to_pdf`, `render.page_count`, `render.Engine`; `commands.Command`.
- Produces:
  - `commands.service.State` (enum): `MISSING`, `SAME`, `STALE`, `EDITED`, `ELSEWHERE`
  - `commands.service.Judged(planned: Planned, state: State, differences: tuple[str, ...] = (), compared: bool = False)`
    (`compared` is True when `differences` are the difference lines of a compared Word file)
  - `commands.service.judge(planned: Planned) -> Judged`
  - `commands.service.run_service(description: Path, songs_root: Path, *, overwrite: bool, discard_edits: bool, echo: Callable[[str], None], warn: Callable[[str], None], count_pages: Callable[[Path], str | None], hymnal: str | None = None, no_hymnal: bool = False) -> int`
  - `commands.service.page_counts(docx: Path) -> str | None`
  - `commands.service.COMMAND: Command`

- [x] **Step 1: Write the failing tests**

Add `pytestmark = pytest.mark.usefixtures("lorem_license")` after the imports: every run
builds a footer, which needs the Lorem CCLI license (`tests/unit/conftest.py` offers the
fixture; nothing applies it by itself). An autouse fixture hides any real
`service-defaults.txt` above the temporary folder.

```python
"""Tests for judging a service's files and writing them without destroying an edit."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from songsheets import cli, files, render
from songsheets.commands import CommandError
from songsheets.commands import service as service_module
from songsheets.commands.service import (
    Planned,
    State,
    judge,
    page_counts,
    plan_service,
    run_service,
)
from songsheets.docx_io import Document, Line, Paragraph, Run, from_bytes, to_bytes
from songsheets.profile import SONGS_ENV
from songsheets.service import hymnal as hymnal_module
from songsheets.service.resolve import combined_file_names
from songsheets.service.shortcuts import shortcut_bytes
from tests.service_folder import make_service

pytestmark = pytest.mark.usefixtures("lorem_license")

NAMES = combined_file_names(date(2026, 1, 4))
CHORDS = NAMES.chords
LYRICS = NAMES.lyrics
REAL_FIND_DEFAULTS = hymnal_module.find_defaults


@pytest.fixture(autouse=True)
def no_defaults_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ignore any real service-defaults.txt above the temporary folder."""
    monkeypatch.setattr("songsheets.service.hymnal.find_defaults", lambda folder: None)


def run(
    description: Path,
    root: Path,
    *,
    overwrite: bool = False,
    discard: bool = False,
    count_pages: Callable[[Path], str | None] = lambda docx: None,
) -> tuple[int, list[str]]:
    """Run the command; return its exit status and everything it said, in order."""
    said: list[str] = []
    code = run_service(
        description,
        root / "Songs",
        overwrite=overwrite,
        discard_edits=discard,
        echo=said.append,
        warn=said.append,
        count_pages=count_pages,
    )
    return code, said


def with_an_edit(document: Document, text: str = "Lorem edited") -> Document:
    """Return ``document`` with one more paragraph, as a person typing in it would add."""
    extra = Paragraph((Line((Run(text, 12),), 12),))
    return replace(document, paragraphs=(*document.paragraphs, extra))


def edit_by_hand(path: Path) -> bytes:
    """Edit a written file's content as a person would; return the bytes it now holds."""
    data = to_bytes(with_an_edit(from_bytes(path.read_bytes())))
    path.write_bytes(data)
    return data


def append_trailing_bytes(path: Path) -> bytes:
    """Change a file's bytes but not its content, as an editor re-saving it might."""
    data = path.read_bytes() + b"edited"
    path.write_bytes(data)
    return data


def change_the_inputs(description: Path, verse: int = 7) -> None:
    """Change the reading's last verse, which both combined files print, so both differ."""
    text = description.read_text(encoding="utf-8")
    changed = re.sub(r"(reading Lorem 1:2, )\d+( ESV)", rf"\g<1>{verse}\g<2>", text)
    assert changed != text
    description.write_text(changed, encoding="utf-8")


def change_the_chords_only(description: Path) -> None:
    """Rename an item that only the chords file prints, so only that build differs."""
    text = description.read_text(encoding="utf-8").replace("item Prayer Time", "item Prayer")
    description.write_text(text, encoding="utf-8")


def snapshot(folder: Path) -> dict[str, int]:
    """Return each file's name and modified time (files only), to see what a run touched."""
    return {path.name: path.stat().st_mtime_ns for path in folder.iterdir() if path.is_file()}


def backups_in(description: Path) -> list[str]:
    """Return the sorted names in the service folder's ``_backups`` folder."""
    folder = description.parent / "_backups"
    return sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []


def a_shortcut(description: Path, root: Path) -> Planned:
    """Return the first planned shortcut of the service."""
    planned = plan_service(description, root / "Songs").files
    return next(item for item in planned if item.document is None)


def point_elsewhere(shortcut: Planned, folder: Path) -> bytes:
    """Overwrite a shortcut so it opens ``folder``; return the bytes it now holds."""
    data = shortcut_bytes(folder)
    shortcut.target.write_bytes(data)
    return data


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

    def test_a_first_run_records_the_word_files_it_wrote(self, tmp_path: Path) -> None:
        """When the files are written, run_service should record each Word file, not a shortcut.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        run(description, tmp_path)

        # Assert
        folder = description.parent
        assert files.judge_written(folder / CHORDS) is files.Written.UNCHANGED
        assert files.judge_written(folder / LYRICS) is files.Written.UNCHANGED
        shortcut = a_shortcut(description, tmp_path)
        assert files.judge_written(shortcut.target) is files.Written.NEVER

    def test_a_second_run_with_nothing_changed_writes_nothing(self, tmp_path: Path) -> None:
        """When every file is the same, run_service should write nothing and say each is the same.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        before = snapshot(description.parent)

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 0
        assert snapshot(description.parent) == before
        assert f"{CHORDS}: the same as this build" in said

    def test_stops_and_notes_go_to_warn_and_results_go_to_echo(self, tmp_path: Path) -> None:
        """When a run stops, run_service should send the stop to warn and the results to echo.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        change_the_inputs(description)
        said: list[str] = []
        warned: list[str] = []

        # Act
        code = run_service(
            description,
            tmp_path / "Songs",
            overwrite=False,
            discard_edits=False,
            echo=said.append,
            warn=warned.append,
            count_pages=lambda docx: None,
        )

        # Assert
        assert code == 1
        assert any("--overwrite" in line for line in warned)
        assert warned[-1] == "nothing was written"
        assert said[0].startswith("hymnal:")
        assert not any("--overwrite" in line for line in said)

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

    def test_overwrite_backs_up_only_the_file_it_replaces(self, tmp_path: Path) -> None:
        """When only one file differs, run_service should back up that file and no other.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        lyrics = (description.parent / LYRICS).read_bytes()
        change_the_chords_only(description)

        # Act
        code, _ = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 0
        names = backups_in(description)
        assert len(names) == 2
        assert files.RECORD_NAME in names
        assert any(name.startswith("1-4-26 chords ") for name in names)
        assert (description.parent / LYRICS).read_bytes() == lyrics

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
        """When one file is hand-edited, run_service should write nothing else, shortcuts included.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        edit_by_hand(description.parent / CHORDS)
        lyrics = (description.parent / LYRICS).read_bytes()
        change_the_inputs(description)
        shortcut = a_shortcut(description, tmp_path)
        elsewhere = point_elsewhere(shortcut, tmp_path)
        plan = plan_service(description, tmp_path / "Songs")
        lyrics_plan = next(item for item in plan.files if item.target.name == LYRICS)
        assert judge(lyrics_plan).state is State.STALE

        # Act
        code, _ = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 1
        assert (description.parent / LYRICS).read_bytes() == lyrics
        assert shortcut.target.read_bytes() == elsewhere
        assert backups_in(description) == [files.RECORD_NAME]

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
        built = plan_service(description, tmp_path / "Songs").files[0].data

        # Act
        code, _ = run(description, tmp_path, overwrite=True, discard=True)

        # Assert
        assert code == 0
        backups = list((description.parent / "_backups").glob("1-4-26 chords *.docx"))
        assert [backup.read_bytes() for backup in backups] == [edited]
        assert (description.parent / CHORDS).read_bytes() == built

    def test_a_readable_file_the_tool_never_wrote_counts_as_hand_edited(
        self, tmp_path: Path
    ) -> None:
        """When a differing Word file has no record, run_service with --overwrite keeps it.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        built = plan_service(description, tmp_path / "Songs").files[0]
        assert built.document is not None
        own = to_bytes(with_an_edit(built.document))
        (description.parent / CHORDS).write_bytes(own)

        # Act
        code, said = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 1
        assert (description.parent / CHORDS).read_bytes() == own
        assert any("--discard-edits" in line for line in said)

    def test_a_file_that_is_not_a_word_file_is_kept_and_named(self, tmp_path: Path) -> None:
        """When the existing file cannot be read as a Word file, run_service should keep it.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        (description.parent / CHORDS).write_bytes(b"the user's own file")

        # Act
        code, said = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 1
        assert (description.parent / CHORDS).read_bytes() == b"the user's own file"
        assert any("cannot be read as a Word file" in line for line in said)

    def test_a_folder_where_a_file_belongs_stops_the_run_without_a_traceback(
        self, tmp_path: Path
    ) -> None:
        """When a folder sits where a Word file belongs, run_service should stop, not raise.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        (description.parent / CHORDS).mkdir()

        # Act
        code, said = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 1
        assert not (description.parent / LYRICS).exists()
        assert any("it cannot be read" in line for line in said)
        assert said[-1] == "nothing was written"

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
        files.lock_path(description.parent / LYRICS).write_text("", encoding="utf-8")

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 1
        assert not (description.parent / CHORDS).exists()
        assert any(".~lock." in line for line in said)

    @pytest.mark.parametrize(
        "make_lock",
        [
            pytest.param(files.lock_path, id="LibreOffice"),
            pytest.param(lambda path: path.with_name("~$" + path.name[2:]), id="Word"),
        ],
    )
    def test_a_lock_file_stops_even_a_run_with_overwrite_and_makes_no_backup(
        self, tmp_path: Path, make_lock: Callable[[Path], Path]
    ) -> None:
        """When a file to replace is open in an editor, run_service should keep it, with no backup.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        old = (description.parent / CHORDS).read_bytes()
        change_the_inputs(description)
        make_lock(description.parent / CHORDS).write_text("", encoding="utf-8")

        # Act
        code, said = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 1
        assert (description.parent / CHORDS).read_bytes() == old
        assert backups_in(description) == [files.RECORD_NAME]
        assert said[-1] == "nothing was written"

    def test_a_shortcut_pointing_elsewhere_stops_the_run_and_names_the_remedy(
        self, tmp_path: Path
    ) -> None:
        """When a shortcut of the same name opens another folder, run_service should stop.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        shortcut = a_shortcut(description, tmp_path)
        elsewhere = point_elsewhere(shortcut, tmp_path)

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 1
        assert not (description.parent / CHORDS).exists()
        assert shortcut.target.read_bytes() == elsewhere
        assert any(
            shortcut.target.name in line and "points at" in line and "--overwrite" in line
            for line in said
        )

    def test_overwrite_replaces_a_shortcut_pointing_elsewhere_after_a_backup(
        self, tmp_path: Path
    ) -> None:
        """When --overwrite is given, run_service should back up a wrong shortcut and replace it.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        shortcut = a_shortcut(description, tmp_path)
        elsewhere = point_elsewhere(shortcut, tmp_path)

        # Act
        code, _ = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 0
        assert shortcut.target.read_bytes() == shortcut.data
        backups = [name for name in backups_in(description) if name.endswith(".lnk")]
        assert len(backups) == 1
        backup = description.parent / "_backups" / backups[0]
        assert backup.read_bytes() == elsewhere

    def test_a_deleted_record_does_not_block_the_next_replace(self, tmp_path: Path) -> None:
        """When the record is gone, run_service should record the same files and replace later.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        (description.parent / "_backups" / files.RECORD_NAME).unlink()
        code_same, said = run(description, tmp_path)
        old = (description.parent / CHORDS).read_bytes()
        change_the_inputs(description)

        # Act
        code, _ = run(description, tmp_path, overwrite=True)

        # Assert
        assert code_same == 0
        assert f"{CHORDS}: the same as this build" in said
        assert code == 0
        assert (description.parent / CHORDS).read_bytes() != old

    @pytest.mark.parametrize("after_a_hand_edit", [False, True])
    def test_a_second_replace_is_not_blocked_as_a_hand_edit(
        self, tmp_path: Path, after_a_hand_edit: bool
    ) -> None:
        """When the tool replaced a file itself, run_service should replace it again.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        if after_a_hand_edit:
            edit_by_hand(description.parent / CHORDS)
        change_the_inputs(description)
        first, _ = run(description, tmp_path, overwrite=True, discard=after_a_hand_edit)
        change_the_inputs(description, verse=8)

        # Act
        second, _ = run(description, tmp_path, overwrite=True)

        # Assert
        assert first == 0
        assert second == 0

    def test_a_file_the_same_by_content_is_not_recorded_so_a_later_edit_is_kept(
        self, tmp_path: Path
    ) -> None:
        """When a file differs only in bytes, run_service should not record it as its own work.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        resaved = append_trailing_bytes(description.parent / CHORDS)
        code_same, said = run(description, tmp_path)
        change_the_inputs(description)

        # Act
        code, _ = run(description, tmp_path, overwrite=True)

        # Assert
        assert code_same == 0
        assert f"{CHORDS}: the same as this build" in said
        assert code == 1
        assert (description.parent / CHORDS).read_bytes() == resaved

    def test_a_write_that_fails_says_where_it_stopped(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a replace fails, run_service should name the file it stopped at and return 1.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        change_the_inputs(description)

        def refuse(target: Path, data: bytes) -> Path | None:
            raise files.WriteError("lorem refused")

        monkeypatch.setattr(files, "replace_with_backup", refuse)

        # Act
        code, said = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 1
        assert f"stopped at {CHORDS}: lorem refused" in said

    def test_a_record_that_cannot_be_saved_is_said_and_a_rerun_finishes(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the record fails after a write, run_service should say so; running again finishes.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)

        def refuse(target: Path, data: bytes) -> None:
            raise files.WriteError("lorem refused")

        with monkeypatch.context() as patched:
            patched.setattr(files, "record_written", refuse)

            # Act
            first, said = run(description, tmp_path)
        second, _ = run(description, tmp_path)

        # Assert
        assert first == 1
        assert f"wrote {CHORDS}, but could not record it: lorem refused" in said
        assert (description.parent / CHORDS).is_file()
        assert not (description.parent / LYRICS).exists()
        assert second == 0
        assert (description.parent / LYRICS).is_file()
        assert files.judge_written(description.parent / CHORDS) is files.Written.UNCHANGED

    def test_a_stop_names_each_file_and_prints_a_legend_and_differences(
        self, tmp_path: Path
    ) -> None:
        """When two files stop a run, run_service should name both and give each a legend.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        edit_by_hand(description.parent / CHORDS)
        change_the_inputs(description)

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 1
        assert sum(line.startswith(f"{CHORDS}: ") for line in said) == 1
        assert sum(line.startswith(f"{LYRICS}: ") for line in said) == 1
        legends = [line for line in said if "in your file only" in line]
        assert len(legends) == 2
        assert all(line.startswith("    ") for line in legends)
        assert len([line for line in said if line.startswith("    ")]) > len(legends)

    def test_more_than_twelve_difference_lines_are_capped_and_counted(
        self, tmp_path: Path
    ) -> None:
        """When a file differs in many lines, run_service should print twelve and count the rest.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        built = from_bytes((description.parent / CHORDS).read_bytes())
        many = built
        for number in range(20):
            many = with_an_edit(many, f"Lorem edited {number}")
        (description.parent / CHORDS).write_bytes(to_bytes(many))

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 1
        indented = [line for line in said if line.startswith("    ")]
        assert len(indented) == 1 + 12 + 1
        counted = re.fullmatch(r"    and (\d+) more", indented[-1])
        assert counted is not None
        assert int(counted.group(1)) >= 8

    def test_a_file_the_same_by_content_but_holding_more_is_not_called_untouched(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a same file holds what the comparison cannot see, run_service should say so.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        append_trailing_bytes(description.parent / CHORDS)
        real = service_module.from_bytes

        def with_a_picture(data: bytes, name: str = "document") -> Document:
            return replace(real(data, name), left_behind={"pictures": 1})

        monkeypatch.setattr(service_module, "from_bytes", with_a_picture)

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 0
        assert any(
            line.startswith(f"{CHORDS}: the same as this build, but") and "pictures" in line
            for line in said
        )

    def test_page_counts_are_said_for_each_word_file_and_not_for_a_shortcut(
        self, tmp_path: Path
    ) -> None:
        """When counting works, run_service should say one count per Word file after writing.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        code, said = run(
            description, tmp_path, count_pages=lambda docx: "2 pages in OnlyOffice"
        )

        # Assert
        assert code == 0
        counted = [line for line in said if line.endswith(": 2 pages in OnlyOffice")]
        assert sorted(line.split(":")[0] for line in counted) == sorted([CHORDS, LYRICS])

    def test_says_which_hymnal_it_used_and_where_that_came_from(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a run starts, run_service should first say the hymnal and the choice's source.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        (description.parent.parent / "service-defaults.txt").write_text(
            "hymnal: TWC\n", encoding="utf-8"
        )
        monkeypatch.setattr("songsheets.service.hymnal.find_defaults", REAL_FIND_DEFAULTS)

        # Act
        _, said = run(description, tmp_path)

        # Assert
        assert said[0].startswith("hymnal: TWC (")
        assert "service-defaults.txt" in said[0]

    def test_with_nothing_set_it_says_none(self, tmp_path: Path) -> None:
        """When no hymnal is set anywhere, run_service should say none and why.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        _, said = run(description, tmp_path)

        # Assert
        assert said[0] == "hymnal: none (no hymnal is set)"

    def test_both_flags_together_stop_the_command(self, tmp_path: Path) -> None:
        """When --hymnal and --no-hymnal are both given, run_service should raise CommandError.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act & Assert
        with pytest.raises(CommandError, match="cannot both be given"):
            run_service(
                description,
                tmp_path / "Songs",
                overwrite=False,
                discard_edits=False,
                echo=lambda line: None,
                warn=lambda line: None,
                count_pages=lambda docx: None,
                hymnal="TWC",
                no_hymnal=True,
            )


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

    def test_a_file_with_the_builds_bytes_is_the_same(self, tmp_path: Path) -> None:
        """When the file holds exactly the build's bytes, judge should say SAME.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        planned = plan_service(description, tmp_path / "Songs").files[0]

        # Act
        judged = judge(planned)

        # Assert
        assert judged.state is State.SAME
        assert judged.differences == ()

    def test_a_file_with_the_builds_content_and_other_bytes_is_the_same(
        self, tmp_path: Path
    ) -> None:
        """When only the bytes differ, judge should say SAME.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        append_trailing_bytes(description.parent / CHORDS)
        planned = plan_service(description, tmp_path / "Songs").files[0]

        # Act
        judged = judge(planned)

        # Assert
        assert judged.state is State.SAME

    def test_an_older_build_is_stale(self, tmp_path: Path) -> None:
        """When the file is what a run wrote but the inputs changed, judge should say STALE.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        change_the_inputs(description)
        planned = plan_service(description, tmp_path / "Songs").files[0]

        # Act
        judged = judge(planned)

        # Assert
        assert judged.state is State.STALE
        assert judged.compared
        assert judged.differences

    def test_a_readable_file_that_was_edited_is_hand_edited(self, tmp_path: Path) -> None:
        """When a recorded file was changed after it was written, judge should say EDITED.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        edit_by_hand(description.parent / CHORDS)
        planned = plan_service(description, tmp_path / "Songs").files[0]

        # Act
        judged = judge(planned)

        # Assert
        assert judged.state is State.EDITED
        assert judged.compared
        assert judged.differences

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
        assert not judged.compared

    def test_a_file_that_cannot_be_read_is_hand_edited_not_an_error(self, tmp_path: Path) -> None:
        """When the disk refuses to read the target, judge should say EDITED, not raise.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        planned = plan_service(description, tmp_path / "Songs").files[0]
        planned.target.mkdir()

        # Act
        judged = judge(planned)

        # Assert
        assert judged.state is State.EDITED
        assert "cannot be read" in judged.differences[0]

    def test_a_shortcut_is_missing_the_same_or_elsewhere(self, tmp_path: Path) -> None:
        """When a shortcut is absent, right or wrong, judge should say MISSING, SAME or ELSEWHERE.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        shortcut = a_shortcut(description, tmp_path)
        missing = judge(shortcut).state
        shortcut.target.write_bytes(shortcut.data)
        same = judge(shortcut).state
        point_elsewhere(shortcut, tmp_path)

        # Act
        elsewhere = judge(shortcut)

        # Assert
        assert (missing, same, elsewhere.state) == (State.MISSING, State.SAME, State.ELSEWHERE)
        assert elsewhere.differences[0].startswith("it points at ")

    def test_a_folder_where_a_shortcut_belongs_is_elsewhere_not_an_error(
        self, tmp_path: Path
    ) -> None:
        """When a folder sits where a shortcut belongs, judge should say ELSEWHERE, not raise.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        shortcut = a_shortcut(description, tmp_path)
        shortcut.target.mkdir()

        # Act
        judged = judge(shortcut)

        # Assert
        assert judged.state is State.ELSEWHERE


class TestPageCounts:
    @staticmethod
    def engines(
        monkeypatch: pytest.MonkeyPatch,
        *,
        only: int | Exception,
        libre: int | Exception,
    ) -> None:
        """Make each engine give a page count, or raise the exception it is given."""

        def convert(docx: Path, out_dir: Path, extension: str, **options: object) -> Path:
            if isinstance(libre, Exception):
                raise libre
            return out_dir / "libre.pdf"

        def onlyoffice(docx: Path, out_dir: Path, **options: object) -> Path:
            if isinstance(only, Exception):
                raise only
            return out_dir / "only.pdf"

        def count(pdf: Path) -> int:
            wanted = only if pdf.name == "only.pdf" else libre
            assert isinstance(wanted, int)
            return wanted

        monkeypatch.setattr(render, "convert", convert)
        monkeypatch.setattr(render, "onlyoffice_to_pdf", onlyoffice)
        monkeypatch.setattr(render, "page_count", count)

    @staticmethod
    def missing() -> render.ProgramMissingError:
        """Return the error a program that is not installed gives."""
        return render.ProgramMissingError("Lorem", ["nowhere"], "Install it.")

    def test_two_engines_that_agree_give_one_count(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When OnlyOffice and LibreOffice agree, page_counts should give OnlyOffice's count.

        Function under test: :func:`songsheets.commands.service.page_counts`
        """
        # Arrange
        self.engines(monkeypatch, only=2, libre=2)

        # Act
        counted = page_counts(tmp_path / "lorem.docx")

        # Assert
        assert counted == "2 pages in OnlyOffice"

    def test_two_engines_that_disagree_give_both_counts(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the engines disagree, page_counts should give both counts.

        Function under test: :func:`songsheets.commands.service.page_counts`
        """
        # Arrange
        self.engines(monkeypatch, only=3, libre=2)

        # Act
        counted = page_counts(tmp_path / "lorem.docx")

        # Assert
        assert counted == "3 pages in OnlyOffice (2 in LibreOffice)"

    def test_without_onlyoffice_the_count_is_libreoffices_with_a_note(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When OnlyOffice is missing, page_counts should give LibreOffice's count and say so.

        Function under test: :func:`songsheets.commands.service.page_counts`
        """
        # Arrange
        self.engines(monkeypatch, only=self.missing(), libre=2)

        # Act
        counted = page_counts(tmp_path / "lorem.docx")

        # Assert
        assert counted is not None
        assert counted.startswith("2 pages in LibreOffice")
        assert "OnlyOffice" in counted

    def test_with_neither_engine_there_is_no_count(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When both engines fail, page_counts should give None, not raise.

        Function under test: :func:`songsheets.commands.service.page_counts`
        """
        # Arrange
        self.engines(monkeypatch, only=self.missing(), libre=OSError("lorem"))

        # Act
        counted = page_counts(tmp_path / "lorem.docx")

        # Assert
        assert counted is None


class TestMain:
    def test_the_service_command_is_registered(self) -> None:
        """When the command list is read, it should hold the service command.

        Function under test: :data:`songsheets.cli.COMMANDS`
        """
        # Arrange / Act
        names = [command.name for command in cli.COMMANDS]

        # Assert
        assert "service" in names

    def test_discard_edits_alone_is_refused(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --discard-edits is given without --overwrite, main should refuse with status 1.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        code = cli.main(["service", str(description), "--discard-edits"])

        # Assert
        assert code == 1
        assert "sheets service: --discard-edits needs --overwrite" in capsys.readouterr().err

    def test_an_unset_songs_folder_is_refused(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When the Songs folder variable is unset, main should refuse and name the variable.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        description = make_service(tmp_path)
        monkeypatch.delenv(SONGS_ENV, raising=False)

        # Act
        code = cli.main(["service", str(description)])

        # Assert
        assert code == 1
        error = capsys.readouterr().err
        assert error.startswith("sheets service: ")
        assert SONGS_ENV in error

    def test_the_hymnal_flag_is_said_first_and_a_run_writes_the_files(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When --hymnal TWC is given, main should say the hymnal first and then write.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        description = make_service(tmp_path)
        monkeypatch.setenv(SONGS_ENV, str(tmp_path / "Songs"))
        monkeypatch.setattr(service_module, "page_counts", lambda docx: None)

        # Act
        code = cli.main(["service", str(description), "--hymnal", "TWC"])

        # Assert
        assert code == 0
        assert capsys.readouterr().out.splitlines()[0] == "hymnal: TWC (--hymnal)"
        assert (description.parent / CHORDS).is_file()
```

- [x] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_service_write.py -q --no-testmon`
Expected: FAIL, `cannot import name 'State'`. These tests rely on two strings in
Task 11's `default_lines` (`reading Lorem 1:2, 6 ESV` and `item Prayer Time`); a change to
them there needs the same change in `change_the_inputs` and `change_the_chords_only`.

- [x] **Step 3: Write the second half of `src/songsheets/commands/service.py`**

Task 11 already imports `dataclass`, `Planned`, `read_docx`, `DocxError`, `CommandError`
and `from songsheets import chordpro`; add (ruff's isort fixes the order): `argparse`, `enum`,
`sys`, `Callable` from `collections.abc`; `from songsheets import files, profile, render`
(join the `chordpro` import); `from_bytes` from `songsheets.docx_io`; `document_difference` from
`songsheets.compare`; `work_folder` from
`songsheets.render.process`; `ShortcutState`, `judge_shortcut` from
`songsheets.service.shortcuts`; `Command` from `songsheets.commands`. Do not import
`songs_root` by name: `run_service` has a parameter of that name, and the function is
called as `profile.songs_root()`.

```python
_MAX_DIFFERENCES = 12
"""How many lines of difference are printed for one file before the rest are counted."""

_LEGEND = "added: in your file only; removed: in the new build only"
"""Says which way the difference lines read; printed once per stopped, compared file."""


class State(enum.Enum):
    """How a file a run would write stands against what is already there."""

    MISSING = "missing"
    SAME = "the same as this build"
    STALE = "an older build"
    EDITED = "edited by hand"
    ELSEWHERE = "a shortcut that points somewhere else"


@dataclass(frozen=True)
class Judged:
    """A planned file, its state, and why it is in that state.

    ``differences`` hold, for a Word file that was compared, only the lines that differ
    (never a summary), and ``compared`` is then True. Otherwise they hold at most one
    sentence: where a shortcut points, why a file cannot be read, or what a file that is
    "the same" by content holds that the comparison cannot see.
    """

    planned: Planned
    state: State
    differences: tuple[str, ...] = ()
    compared: bool = False


def judge(planned: Planned) -> Judged:
    """Judge a planned file against the file already at its target.

    A Word file that differs from the build is an older build when it still holds what a
    command last wrote there, and edited by hand otherwise: when it was changed since, or
    was never written by a command, or cannot be read as a Word file. A shortcut that
    points elsewhere says where.

    A file that is the same by content but has other bytes (an editor re-saved it) is the
    same; if it holds what the comparison cannot see (``Document.left_behind``, which
    equality leaves out), the sentence says so, so it is not reported as untouched.

    Returns:
        The judgment. A file or folder that cannot be read is EDITED (a Word file) or
        ELSEWHERE (a shortcut), with the reason as its one sentence: it never raises
        ``OSError``, so a locked file stops the run with a message and not a traceback.

    """
    try:
        return _judge(planned)
    except OSError as error:
        state = State.ELSEWHERE if planned.document is None else State.EDITED
        return Judged(planned, state, (f"it cannot be read: {error}",))


def _judge(planned: Planned) -> Judged:
    """Judge ``planned``; :func:`judge` turns an ``OSError`` into a state."""
    target = planned.target
    if not target.exists():
        return Judged(planned, State.MISSING)
    if planned.shortcut_target is not None:
        judgment = judge_shortcut(target, planned.shortcut_target)
        if judgment.state is ShortcutState.SAME:
            return Judged(planned, State.SAME)
        where = judgment.points_at or "a place that cannot be read"
        return Judged(planned, State.ELSEWHERE, (f"it points at {where}",))
    built = planned.document
    assert built is not None  # a planned file with no shortcut target is a Word file
    existing_bytes = target.read_bytes()
    if existing_bytes == planned.data:
        return Judged(planned, State.SAME)
    try:
        existing = from_bytes(existing_bytes, target.name)
    except DocxError as error:
        return Judged(planned, State.EDITED, (f"it cannot be read as a Word file: {error}",))
    difference = document_difference(existing, built)
    if difference.same:
        if existing.left_behind:
            held = sorted(existing.left_behind.items())
            what = ", ".join(f"{count} {kind}" for kind, count in held)
            hidden = f"it holds things this tool cannot compare ({what}), left as they are"
            return Judged(planned, State.SAME, (hidden,))
        return Judged(planned, State.SAME)
    recorded = files.judge_written(target) is files.Written.UNCHANGED
    state = State.STALE if recorded else State.EDITED
    return Judged(planned, state, difference.lines, compared=True)


def _blocked(judged: Judged, overwrite: bool, discard_edits: bool) -> str | None:
    """Return why this file stops the run, or None when it does not.

    One message covers a file edited since it was written and a file no command wrote.
    """
    name = judged.planned.target.name
    if judged.state is State.ELSEWHERE and not overwrite:
        return (
            f"{name}: a shortcut of this name is already here and {judged.differences[0]}. "
            "Run again with --overwrite to back it up and replace it."
        )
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
    """Return how a stopped Word file differs, each line indented.

    A compared file gets the legend once, then at most ``_MAX_DIFFERENCES`` difference lines
    and, when there are more, "and N more". The cap counts difference lines only, so the
    legend and the "and N more" line do not use it up. A file that could not be compared
    gets its one sentence. A shortcut gets nothing: its stop message already says where
    it points.
    """
    if judged.state is State.ELSEWHERE or not judged.differences:
        return []
    if not judged.compared:
        return [f"    {judged.differences[0]}"]
    shown = [f"    {line.strip()}" for line in judged.differences[:_MAX_DIFFERENCES]]
    more = len(judged.differences) - len(shown)
    if more > 0:
        shown.append(f"    and {more} more")
    return [f"    {_LEGEND}", *shown]


def _same_line(judged: Judged) -> str:
    """Return what is said of a file that is the same as the build."""
    line = f"{judged.planned.target.name}: the same as this build"
    return f"{line}, but {judged.differences[0]}" if judged.differences else line


def _should_record(judged: Judged) -> bool:
    """Return whether the file now holds bytes the tool produced that are not yet recorded.

    A written file does. A file that is the same only when its bytes are exactly the
    build's, and only when the record does not already say so; a file that is the same by
    content with other bytes is not recorded (decision 13).
    """
    if judged.planned.document is None:
        return False
    if judged.state is not State.SAME:
        return True
    target = judged.planned.target
    try:
        exact = target.read_bytes() == judged.planned.data
        return exact and files.judge_written(target) is not files.Written.UNCHANGED
    except OSError:
        return False


def _say_written(warn: Callable[[str], None], written: list[str]) -> None:
    """Say what a stopped run did write, so a person knows what a rerun will find."""
    if written:
        warn(f"already written in this run: {', '.join(written)}")


def run_service(
    description: Path,
    songs_root: Path,
    *,
    overwrite: bool,
    discard_edits: bool,
    echo: Callable[[str], None],
    warn: Callable[[str], None],
    count_pages: Callable[[Path], str | None],
    hymnal: str | None = None,
    no_hymnal: bool = False,
) -> int:
    """Build a service's files and write the ones that are missing or may be replaced.

    ``echo`` gets the results: the hymnal line, ``wrote ...``, "the same as this build" and
    the page counts. ``warn`` gets the notes, the stops and the errors. The first line
    echoed is the hymnal used and where that choice came from, so a number that appears or
    is missing is never a surprise.

    Every file is built and judged before anything is written; a file that may not be
    replaced, a lock file or an unreadable file stops the run with nothing written. A
    shortcut that points elsewhere stops it without ``overwrite`` and is replaced, after a
    backup, with it. After each write the Word file is recorded (decision 13 says which
    files). Returns 0 when every file was written or was already the same, 1 on a stop.

    Raises:
        CommandError: The service cannot be read or built (from :func:`plan_service`).

    """
    plan = plan_service(description, songs_root, hymnal=hymnal, no_hymnal=no_hymnal)
    echo(f"hymnal: {plan.hymnal.code or 'none'} ({plan.hymnal.source})")
    for note in plan.notes:
        warn(f"note: {note}")
    judged = [judge(planned) for planned in plan.files]
    stops = [
        (item, reason) for item in judged if (reason := _blocked(item, overwrite, discard_edits))
    ]
    if stops:
        for item, reason in stops:
            warn(reason)
            for line in _difference_lines(item):
                warn(line)
        warn("nothing was written")
        return 1
    to_write = [item for item in judged if item.state is not State.SAME]
    try:
        files.ensure_unlocked([item.planned.target for item in to_write])
    except files.FileSafetyError as error:
        warn(str(error))
        warn("nothing was written")
        return 1
    written: list[str] = []
    for item in judged:
        target, data = item.planned.target, item.planned.data
        try:
            if item.state is State.SAME:
                echo(_same_line(item))
            elif item.state is State.MISSING:
                files.write_new(target, data)
                echo(f"wrote {target.name}")
                written.append(target.name)
            else:
                backup = files.replace_with_backup(target, data)
                kept = f" (the old one is _backups/{backup.name})" if backup else ""
                echo(f"wrote {target.name}{kept}")
                written.append(target.name)
        except files.FileSafetyError as error:
            warn(f"stopped at {target.name}: {error}")
            _say_written(warn, written)
            return 1
        if _should_record(item):
            try:
                files.record_written(target, data)
            except files.FileSafetyError as error:
                warn(f"wrote {target.name}, but could not record it: {error}")
                _say_written(warn, written)
                return 1
    for item in judged:
        if item.planned.document is not None:
            counted = count_pages(item.planned.target)
            if counted:
                echo(f"{item.planned.target.name}: {counted}")
    return 0


def _pages_by(engine: render.Engine, docx: Path) -> int:
    """Return how many pages ``engine`` makes of ``docx``, drawn in a work folder.

    Only the conversion and Ghostscript's page count run: no characters are read.

    Raises:
        render.RenderError: The program is missing, timed out or failed.
        OSError: The work folder or the file could not be used.

    """
    with work_folder(quiet_removal=True) as work:
        if engine is render.Engine.ONLYOFFICE:
            pdf = render.onlyoffice_to_pdf(docx, work)
        else:
            pdf = render.convert(docx, work, "pdf")
        return render.page_count(pdf)


def page_counts(docx: Path) -> str | None:
    """Return a file's page count as the user will see it, or None when nothing can draw it.

    OnlyOffice's count is given when OnlyOffice is installed, because that is where the
    file is opened and printed. LibreOffice's is given beside it when the two disagree, and
    alone, with a note, when OnlyOffice is missing. An engine that is missing, fails or
    cannot use the disk is skipped; this never raises, because it runs after the files were
    written.
    """
    counts: dict[render.Engine, int] = {}
    for engine in (render.Engine.ONLYOFFICE, render.Engine.LIBREOFFICE):
        try:
            counts[engine] = _pages_by(engine, docx)
        except (render.RenderError, OSError):
            continue
    only, libre = counts.get(render.Engine.ONLYOFFICE), counts.get(render.Engine.LIBREOFFICE)
    if only is None and libre is None:
        return None
    if only is None:
        return (
            f"{libre} pages in LibreOffice (OnlyOffice gave no count, so this may differ "
            "from what you print)"
        )
    if libre is not None and libre != only:
        return f"{only} pages in OnlyOffice ({libre} in LibreOffice)"
    return f"{only} pages in OnlyOffice"


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the service command's arguments to its parser."""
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
        help="with --overwrite: also replace a file edited by hand (it is backed up first)",
    )
    parser.add_argument(
        "--hymnal",
        metavar="<code>",
        help="print hymnal numbers for this hymnal, such as TWC (overrides the service "
        "description and the church's service-defaults.txt)",
    )
    parser.add_argument(
        "--no-hymnal",
        action="store_true",
        help="print no hymnal numbers, whatever the service description or defaults file says",
    )


def _run(args: argparse.Namespace) -> int:
    """Check the flags, find the Songs folder, and run the service command.

    Results go to standard output; stops, notes and errors go to standard error.
    """
    if args.discard_edits and not args.overwrite:
        raise CommandError("--discard-edits needs --overwrite")
    try:
        root = profile.songs_root()
    except ValueError as error:
        raise CommandError(str(error)) from error
    return run_service(
        args.description,
        root,
        overwrite=args.overwrite,
        discard_edits=args.discard_edits,
        echo=print,
        warn=lambda text: print(text, file=sys.stderr),
        count_pages=page_counts,
        hymnal=args.hymnal,
        no_hymnal=args.no_hymnal,
    )


COMMAND = Command(
    name="service",
    summary="build a Sunday's combined chords file, lyrics file and song shortcuts",
    description=(
        "Read a service description and write, in its folder, the combined chords file, the "
        "combined lyrics file and one shortcut per song. It never imports a song: a song "
        "with no song source stops it. Nothing is replaced without --overwrite, and a file "
        "edited by hand is not replaced even with --overwrite alone: that needs "
        "--discard-edits too. Every replaced file, a shortcut that points elsewhere "
        "included, is first copied into _backups. Hymnal numbers are printed only "
        "when a hymnal is chosen, by the first of: --hymnal <code> or --no-hymnal; a "
        "'hymnal: <code>' line in the service description; a 'hymnal: <code>' line in a "
        "service-defaults.txt file in the service folder or the nearest folder above it; "
        "otherwise none. 'hymnal: none' turns numbers off at that level."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
```

`_pages_by` converts without reading characters: `render.convert` (LibreOffice) or
`render.onlyoffice_to_pdf` (Task 3) makes the PDF in a work folder, and `render.page_count`
counts its pages with Ghostscript. A missing program or Ghostscript raises `RenderError`,
which `page_counts` catches (with `OSError`), so that engine is skipped and the files already
written are never put in doubt by a failed count.

The command's own help text keeps `--hymnal` out of its first sentences on purpose: Task 13's
precedence test cuts every document at its first `--hymnal` and then expects "service
description" and "service-defaults.txt" after it, in that order.

- [x] **Step 4: Register the command**

In `src/songsheets/cli.py`: import `service` beside `check` and `paragraphs` and add
`service.COMMAND` to `COMMANDS`, after `paragraphs.COMMAND`. `tests/unit/test_cli.py` does
not list command names, so it needs no change (`TestMain.test_the_service_command_is_registered`
covers the registration).

- [x] **Step 5: Run the unit tests to see them pass**

Run: the Step 2 command, and the CLI's own tests:
`python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_service_write.py tests/unit/test_cli.py -q --no-testmon`
Expected: all pass (the CLI tests are only run to see that a new command breaks nothing).

- [x] **Step 6: Write the rendered end-to-end test**

`tests/integration/test_command_service_rendered.py`:

This test is not marked `local`. It passes with LibreOffice alone: the final
`"pages in" in out` assertion matches LibreOffice's line when OnlyOffice is missing, and
matches OnlyOffice's when it is installed. The OnlyOffice count itself is checked only by
Task 3's `local` test. The unit-test license fixture does not reach the integration folder,
so the test sets the Lorem license itself.

```python
"""End-to-end test of `sheets service`: the files it writes pass the house format check."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from songsheets.check import check_file
from songsheets.cli import main
from songsheets.commands.check import count_pages
from songsheets.profile import CCLI_LICENSE_ENV, SONGS_ENV
from songsheets.service.resolve import combined_file_names
from tests.compose_helpers import LICENSE
from tests.service_folder import make_service

pytestmark = pytest.mark.xdist_group(name="render")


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
        monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)
        names = combined_file_names(date(2026, 1, 4))

        # Act
        code = main(["service", str(description)])

        # Assert
        assert code == 0
        for name in (names.chords, names.lyrics):
            report = check_file(description.parent / name, count_pages=count_pages)
            assert report.findings == (), name
        assert "pages in" in capsys.readouterr().out
```

`Report.findings` is a tuple (`songsheets.check.Report`), so it is compared with `()`;
`count_pages` is `songsheets.commands.check.count_pages`, which returns an `int`.

- [x] **Step 7: Run it**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/integration/test_command_service_rendered.py -q --no-testmon`
Expected: all pass. A rule the checker reports here is a real fault in Task 7 or Task 8:
fix the builder, not the test.

- [x] **Step 8: Commit**

```bash
git add src/songsheets/commands/service.py src/songsheets/cli.py tests/unit/test_command_service_write.py tests/integration/test_command_service_rendered.py
```

```bash
git commit -m "feat(service): add sheets service, which never replaces a hand edit"
```

---

> **As built (`50a1c04`):** diverged — a target that cannot be read is State.UNREADABLE and always stops the run, whatever the flags; replace_with_backup takes expected= and refuses a file changed since it was judged; the shortcut replace test compares targets, not bytes (shortcut bytes are not stable); reason: Task 12 opus review (controller ruling: the plan's 'a stop writes nothing' governs).

### Task 13: The spec and the README

Documentation, and one test that holds three documents to the same text. The spec and the
README had no `service` command, no hymnal setting and no written record of hand edits
before this plan; every place that says so is corrected here, not only the places this
plan adds to. Each edit is in place and short. Line numbers below are the spec's at
`e48d2d6`; find each place by its quoted text, since earlier edits move the lines.

**Files:**

- Modify: `docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md`, `README.md`
- Create: `tests/unit/test_hymnal_precedence_documented.py`

**Interfaces:**

- Consumes: Task 12's `commands.service.COMMAND` (its `description`); Task 10's table and
  the three sentences under it.

- [x] **Step 1: Spec section 4.1 and section 6, the song source.**
  1. Line 349, "**What the file must not hold:** hymnal numbers and service keys (they
     belong to a church or a Sunday, in the service description), and anything ...": change
     the start to "**What the file must not hold:** service keys (they belong to a Sunday,
     in the service description); a hymnal number, except as `{meta: hymnal CODE n}` naming
     the hymnal it belongs to (one line per hymnal the song is in); and anything ...".
  2. In the paragraph that says `ccli` is not a known metadata name ("needs the config line
     `metadata.keys : [ append ccli ]` (probe P2)"): add "`hymnal` is not a known name
     either (not probed, but the same list applies), so the line becomes
     `metadata.keys : [ append ccli, append hymnal ]`." Add the same clause to section 6's
     "Valid ChordPro, apart from `ccli`" row, after "`{meta: ccli N}` is the one exception":
     "(`{meta: hymnal CODE n}` is the same kind of exception, added 2026-12-17)".
  3. In the table "How each part of the house format is written", add after the CCLI line
     row: "| Hymnal number | `{meta: hymnal CODE n}`, one line per hymnal the song is in (`CODE` is the hymnal's short code, compared without regard to capital letters); read only when that hymnal is chosen (section 4.4) |".

- [x] **Step 2: Section 4.3, the `service` row and the paragraph under the table.**
  1. Make the row's first cell `sheets service <service.txt> [--overwrite]
     [--discard-edits] [--hymnal <code> | --no-hymnal]` and replace its text with: "Build the
     combined chords file, the combined lyrics file and the shortcuts. (The large print file
     joins when large print is built, section 11 step 7.) It never imports: a song with no
     source stops it, and the `service-files` skill imports that song first. `--overwrite`
     replaces an older build of a file, and a shortcut that points elsewhere, after a
     backup; a file edited by hand since it was built is replaced only with `--overwrite
     --discard-edits` (section 7.2). `--hymnal <code>` or `--no-hymnal` overrides the
     hymnal setting (section 4.4). It prints each Word file's page count as OnlyOffice
     draws it."
  2. In the paragraph "`service` writes several files for one Sunday", under "there and the
     same", add: "A Word file the tool wrote is the same when its content matches; one that
     matches in content but holds other bytes (an editor saved it again) is the same too,
     but is not recorded (section 7.2)." Under "there and different", add: "(for a Word
     file, only the lines that differ, with a legend of which side each is from)".

- [x] **Step 3: Section 7.2.** Add a bullet after the `--overwrite` steps: "**A hand edit
  is recognized (added 2026-12-17).** Each command that writes a combined file records the
  SHA-256 of what it wrote in `_backups/written.json`. A file that differs from a new build
  is an *older build* when it still matches that record, and *edited by hand* when it does
  not or has no record. `--overwrite` replaces an older build. It stops at a file edited
  by hand, listing how the file differs, unless `--discard-edits` is given too; the edited
  file is then backed up and replaced. A shortcut is not in the record: one that points
  elsewhere is replaced under `--overwrite` alone, after a backup. Only bytes the tool
  produced are recorded: a file that is the same by content but holds other bytes (an
  editor saved it again, or edited it in a way the comparison cannot see) is left alone and
  not recorded, so a later difference reads as edited by hand. Reason: on 2026-12-17 a
  rebuild was copied over a file the user had edited seconds before, twice; a backup
  existed both times and did not help, because nothing said an edit was there."

- [x] **Step 4: Section 4.4, the hymnal setting.** Replace the "Open point for the
  `service` plan" paragraph (the last paragraph of 4.4) with a `####` subsection headed
  exactly `#### Which hymnal, and when numbers print (decided 2026-12-17)` (Step 12's test
  finds it by those words), holding, in this order:
  1. One sentence: hymnal numbers are printed, in either combined file, only when a hymnal
     is chosen, by its short code.
  2. The order-of-precedence table of this plan's Task 10, copied whole (every column,
     "Turns numbers off with" included: `hymnal: none` is documented only there and in the
     command help; the four rows: command line, service description, church defaults file,
     nothing), with the three sentences under it (the nearest defaults file wins; only one
     is read; `--hymnal` and `--no-hymnal` together are refused).
  3. Where a song's number comes from, in order: the service line's `hymnal <n>`; the song
     source's `{meta: hymnal <CODE> <n>}`, one line per hymnal; and this placeholder
     sentence, which Task 14 Step 9 replaces: "A hymnal index file, when Task 14 is
     built."
  4. What prints: with a hymnal chosen, a song with a number prints it after its title in
     the chords file and is a title-and-number line in the lyrics file in place of its
     words; a song with no number is not in the hymnal; with no hymnal chosen a service
     line's `hymnal <n>` prints nothing and the run says so. A hymnal song that
     `lyrics-file: skip last N` leaves out keeps its title-and-number line in the lyrics
     file (the option governs words, not the line; the bulletin command takes a hymn's
     printed title from that line, matched by number). A pasted `chart:` is pasted as it
     is: it is not given the hymnal number, and the run notes that.
  5. The defaults file's format: plain text, UTF-8, `name: value` lines, `#` comments,
     `hymnal` the one name known; kept in the church's own folder so another church's
     services are not given its hymnal; never in the repository.
  6. That every run's first line is the hymnal used and where the choice came from.
  Also: change the `hymnal 140` row of the song options table to say it is a one-off
  number for the chosen hymnal, printed only when a hymnal is chosen (and no longer implies
  `lyrics-file: none`); add to the `chart: <variant>` row "Its number is whatever it already
  shows; the hymnal number is not added"; and add `hymnal:` to the grammar's list of line
  kinds and to the example description.

- [x] **Step 5: Section 4.4, readings and the combined files.**
  1. Add, after "What the combined lyrics file prints besides songs": "Every heading
     there is a paragraph of one line: a reading is its heading (reference and
     translation, bold) with no space after it, then its text as the next paragraph; with
     `lyrics-heading`, the section heading is its own bold one-line paragraph above the
     reference's. The bulletin command (a separate project) tells a reading from a song by
     that shape (an all-bold first line with more lines after it is a song), and stops
     when the file has song words and no license line in its footer, so the lyrics file
     carries the same footer as the chords file. A line the congregation reads starts with
     a bold `All:`; its text is regular type when the leader reads one part and everyone
     the next (rules document 3A item 5, amended 2026-12-17)."
  2. In the `lyrics-heading` row of the options table add: "Printed as a bold paragraph of
     one line, above the reference's paragraph."
  3. Add after it: "In the combined chords file a reading's heading and its text share one
     paragraph, as the 2026-12-17 prototype made it; rules document 3A item 2 reads as two
     paragraphs. The rules document is final (decision D15), so the user settles which."

- [x] **Step 6: Section 4.4, "Fitting in two passes".** Add after the paragraph "The column
  starts expected of the 2026-11-22 and 2026-12-06 files ..." (the last one before
  "Laying out the combined lyrics file"), as a new paragraph: "**Findings from the 2026-12-20 service, for the `fit` and large print
  plans.** (1) A last page holding one column of text that cannot reasonably be compacted
  into the page before goes in the right-hand column, with one more column break in front
  of it (rules document 3A item 9e). (2) `fit` renders with OnlyOffice, where the user
  prints: LibreOffice drew the 2026-12-20 large print file on five pages and OnlyOffice on
  six. (3) After every change that moves text (a footer line, a column break, a size),
  look again at the last page for a few stray lines. (4) A header note line too wide for
  its column at 14 pt is set at 12 pt (rules document 2.7 item 1). (5) A spacer above a
  section may be set one point smaller to pull two hanging lines back. (6) A repeat cue
  joined to the chord line under it comes first on the line and may drop the word 'then'."

- [x] **Step 7: Sections 6, 9, 10 and 12.5: OnlyOffice, the Songs folder, and the
  record.** Each of these says something this plan makes untrue; correct it in place.
  1. Section 10, the External programs bullet: add "OnlyOffice Desktop Editors
     (`x2t.exe`, found under `C:\Program Files\ONLYOFFICE\DesktopEditors\converter` or
     named by `SONGSHEETS_X2T`), for the page count `sheets service` prints: it is the
     editor the user reads and prints from. It is optional; without it the count comes
     from LibreOffice and says so."
  2. Section 10, the `SONGSHEETS_SONGS` bullet: replace "No code reads it yet: the first of
     the `sheets meta` and `sheets build` plans to be built adds the function that does,
     and a clear message when it is not set." with "`profile.songs_root()` reads it and
     says how to set it when it is not (built with `sheets service`)."
  3. Section 6, the Renderers bullet "**OnlyOffice** is what the user edits in. Its
     command-line converter failed without extra font setup; not yet usable for checks.":
     replace with "**OnlyOffice** is what the user edits in. Its converter (`x2t.exe`)
     runs when given a font index and its own parameter file (`render.onlyoffice_to_pdf`);
     `sheets service` uses it for the page count the user sees (amended 2026-12-18).
     LibreOffice stays the checker (decision D4)."
  4. Decision D4: add under its table "**Amended 2026-12-18:** option B was done for the
     page count only. `sheets service` renders with OnlyOffice when it is installed and
     says when it and LibreOffice disagree; every check still runs on LibreOffice." In the
     row for option B, change "it failed once" to "it failed once, then worked with a font
     index (2026-12-18)".
  5. Decision D25: add under its table "**Amended 2026-12-18:** combined files keep a
     written record (`_backups/written.json`, section 7.2), because on 2026-12-17 a hand
     edit was overwritten without being noticed. Single charts still store nothing."
  6. Section 12.5, "How Word and OnlyOffice lay out the files. Word automation was
     unreliable and OnlyOffice's converter did not run (section 6).": replace the second
     sentence with "OnlyOffice's converter runs, but only the page count uses it."

- [x] **Step 8: Section 11's table, and the child-plans marker.**
  1. The row "The combined chords file, the combined lyrics file and `sheets service` (no
     large print, no render-and-adjust fitting)" already names this plan with the state
     "Planned". Change the state to "Built" (this step runs after Task 12). Leave `fit`
     and Large print as "Not planned".
  2. Line 5, the `<!-- child-plans: ... -->` comment: append
     `, 2026-12-17-song-sheets-service-command.md` before the closing `-->` (if it is not
     already there; it is bookkeeping and may have been done earlier).

- [x] **Step 9: Section 12.4.**
  1. Replace the three `hymnal` rows (`hymnal 140`, `hymnal 130` fits, `hymnal 130` too
     long) with: "Lorem service: a song with `hymnal 140` and no hymnal chosen | no number
     in either file; the run says the number was not printed"; "The same with `--hymnal
     TWC` | the title line is the title, two spaces, `(140)`; in the lyrics file a line of
     title and `#140` in place of the words"; and the two `hymnal 130` rows with "with
     `--hymnal TWC`" added to their first cells (their results are unchanged).
  2. Add rows, one each, for: a number from the song source's `{meta: hymnal TWC 27}` with
     another hymnal's line ignored; a hymnal chosen by `--hymnal`, by the description's
     `hymnal:`, by `service-defaults.txt` in a parent folder (found when the command is run
     from inside the service folder with a relative path), and by none; `--no-hymnal` and
     `hymnal: none` turning numbers off; both flags refused; a hymnal song in the
     `lyrics-file: skip last N` tail (its title-and-number line stays, its words do not);
     a `chart:` song (pasted as it is, not given the number, with a note).
  3. Change the `lyrics-heading` row ("the fourth prints its heading, then the reference
     and text") to "the fourth prints its heading, the reference and the text, each as its
     own paragraph of one line". Add to the `[instrumental: blank slide]` row: "(tested on a
     slide-lyrics document handed to the combined lyrics builder; the build itself never
     writes that line)". In the row for a shortcut pointing somewhere else, add: "with
     `--overwrite` it is backed up and replaced".
  4. Add these rows, beside the other `service` rows:
     - "`service --overwrite` where the combined chords file was edited by hand since it was
       built | the run stops and writes nothing; the file is named as edited by hand and its
       differences are listed; its bytes are unchanged"
     - "The same with `--overwrite --discard-edits` | the edited file is copied into
       `_backups`, then replaced"
     - "A combined file re-saved by an editor with the same content, then the inputs change
       and `--overwrite` is given | the file is blocked as edited by hand (it was never
       recorded)"
     - "Lorem service: the combined lyrics file | each reading is a heading paragraph of
       one line and a text paragraph; a hymnal song is a line of title and number; the
       footer holds the license line"

- [x] **Step 10: Key terms and section 14.**
  1. Key terms: add rows **Written record** (`_backups/written.json`: the SHA-256 of each
     combined file the tool last wrote), **Hand-edited file** (its bytes no longer match
     the record, or it has none), **Stale build** (it matches the record but differs from
     what the tool would write now) and **Hymnal setting** (which hymnal a service uses,
     by short code; numbers print only when one is chosen; section 4.4).
  2. Section 14: "Built and merged" gains `sheets service`; change "Two commands run
     today:" to "Three commands run today:" and add `sheets service <service.txt>
     [--overwrite] [--discard-edits] [--hymnal <code> | --no-hymnal]` to the list (if the
     text at that line says another count, make it the real count). Replace the paragraph
     "**Planned ahead of that order (2026-12-17).**" and the paragraph after it ("The same
     plan gates hymnal numbers ...") with: "**Built (2026-12-18).** `sheets service` has
     its plan, `2026-12-17-song-sheets-service-command.md`. It added the `SONGSHEETS_SONGS`
     reader, `profile.songs_root()`; `sheets meta` and `sheets build` use it and do not add
     another. It records what the 2026-12-20 service taught about column fitting and large
     print (section 4.4, 'Fitting in two passes'), for the `fit` and large print plans.
     Hymnal numbers are gated behind a hymnal setting (section 4.4)." Delete the paragraph
     "Write and build the `sheets meta` and `sheets build` plans one at a time ..." (the
     shared function exists now). Under "Found on 2026-12-10": change "**Settled
     2026-12-11: where the Songs folder is.** It is the user environment variable
     `SONGSHEETS_SONGS` (section 10). No code reads it yet." to end "Read by
     `profile.songs_root()`." and replace the "**Combined files cannot be compared yet.**"
     bullet with "**Combined files are compared (2026-12-18).** `compare.document_difference`
     reads two combined files, footer included; `sheets service` uses it."
  3. Under "What to do next" add, after item 4: "5. Plan `fit` and large print, starting
     from the findings at the end of section 4.4's 'Fitting in two passes'." Set "Last
     updated" to the day this task is done.

- [x] **Step 11: `README.md`.** Against the file as it is:
  1. Status table, the "2–10" row: after "Built as commands: `sheets check` (...) and
     `sheets paragraphs` (a piece of step 5)" write "and `sheets service` (the rest of step
     5 that needs no column fitting: the combined chords and lyrics files and the
     shortcuts)".
  2. The sentence "The planned commands are `sheets import`, `build`, `meta`, `service`,
     `paragraphs`, `catalog` and `check`." becomes "The commands still planned are `sheets
     import`, `build`, `meta` and `catalog`; the built ones are in the table below." Keep
     "Three Claude skills ..." as it is.
  3. Under "How it works" add: "- **Service.** `sheets service <service.txt>` builds a
     Sunday's combined chords file, combined lyrics file and song shortcuts. It will not
     replace a file you edited by hand unless you tell it to twice (`--overwrite
     --discard-edits`)."
  4. "Commands built so far" table: add the row "`sheets service <service.txt> [--overwrite]
     [--discard-edits] [--hymnal <code> | --no-hymnal]` | Reads a service description and
     writes the combined chords file, the combined lyrics file and one shortcut per song in
     the service's folder. Never imports a song. Judges every file first and writes only
     when none is blocked: a file edited by hand stops the run unless both flags are given,
     and every replaced file is copied into `_backups` first. Prints the hymnal used and
     each Word file's page count as OnlyOffice draws it (LibreOffice if it is missing).
     Needs `SONGSHEETS_SONGS`. Exit status 0 when it wrote or found everything the same, 1
     when it stopped |".
  5. After that table add a `## Hymnal numbers` section: the order-of-precedence table of
     Task 10 copied whole (every column); one example of a `service-defaults.txt`
     (`hymnal: TWC`, kept in the church's own folder, never in the repository); one example
     of a song source line (`{meta: hymnal TWC 133}`). Task 14 Step 9 adds a sentence on the
     index.
  6. "Rules the toolkit keeps", the bullet about files never overwritten: add "A file you
     edited by hand is not replaced even then unless you also give `--discard-edits`."
  7. The settings table: add the row "| `SONGSHEETS_SONGS` (user environment variable) |
     The path of the Songs folder, read by `profile.songs_root()` |".
  8. The Rendering programs table: add the row "| OnlyOffice (`x2t.exe`) | `SONGSHEETS_X2T`,
     the full path | `C:\Program Files\ONLYOFFICE\DesktopEditors\converter` |", and after
     the table "OnlyOffice is optional: `sheets service` takes each file's page count from
     it when it is installed."

- [x] **Step 12: One test that the three written orders agree.** Add
  `tests/unit/test_hymnal_precedence_documented.py`: it reads the hymnal part of the spec
  and of `README.md`, and the `service` command's `description`; it cuts each at its first
  `--hymnal` and asserts that each then names `--hymnal`, `service description` and
  `service-defaults.txt`, in that order. The order in code is held by `TestChoose`
  (Task 10); this test holds the documents to it, so the order cannot be changed in one
  place alone. The files are read inside the test, not when the module is imported, so a
  spec moved by `/organize-docs` fails one test with a message instead of breaking every
  test run.

```python
"""The order hymnal settings are read in is written in three places; hold them together."""

from __future__ import annotations

from pathlib import Path

import pytest

from songsheets.commands.service import COMMAND

ROOT = Path(__file__).parents[2]
SPEC_NAME = "2026-11-21-song-sheet-tooling-design.md"
HEADINGS = {
    "spec": "#### Which hymnal, and when numbers print",
    "README": "## Hymnal numbers",
}
PLACES = ("--hymnal", "service description", "service-defaults.txt")


def described_from_the_first_flag(name: str) -> str:
    """Return the part of document ``name`` that starts at its first ``--hymnal``."""
    if name == "command help":
        text = COMMAND.description
    else:
        if name == "spec":
            path = next((ROOT / "docs").rglob(SPEC_NAME))
        else:
            path = ROOT / "README.md"
        whole = path.read_text(encoding="utf-8")
        assert HEADINGS[name] in whole, f"the {name} has no {HEADINGS[name]!r}"
        text = whole[whole.index(HEADINGS[name]) :]
    assert "--hymnal" in text, f"the {name} never names --hymnal"
    return text[text.index("--hymnal") :]


class TestHymnalPrecedenceDocumented:
    @pytest.mark.parametrize("name", ["spec", "README", "command help"])
    def test_each_document_names_the_places_in_the_order_the_code_reads_them(
        self, name: str
    ) -> None:
        """When a document describes the hymnal setting, it should list the places in order.

        Function under test: :func:`songsheets.service.hymnal.choose` (its documented order)
        """
        # Arrange
        lowered = described_from_the_first_flag(name).lower()

        # Act
        missing = [place for place in PLACES if place.lower() not in lowered]
        positions = [lowered.index(place.lower()) for place in PLACES if place not in missing]

        # Assert
        assert not missing, f"the {name} does not name {missing}"
        assert positions == sorted(positions), name
```

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_hymnal_precedence_documented.py -q --no-testmon`
Expected: 3 passed (the spec and README steps above must be done first; the README
section and the spec subsection carry the words the test looks for).

- [x] **Step 13: Check the documents and commit**

Run: `uv run pre-commit run --files docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md README.md tests/unit/test_hymnal_precedence_documented.py`
Expected: every hook passes (markdownlint, the song-words check, the private-terms check,
ruff).

Two commits, each staged and committed in its own command: the documents, then the guard
test.

```bash
git add docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md README.md
```

```bash
git commit -m "docs: record sheets service and the 2026-12-20 findings in the spec"
```

```bash
git add tests/unit/test_hymnal_precedence_documented.py
```

```bash
git commit -m "test: hold the hymnal setting's written order to the code's"
```

---

> **As built (`c00ec4a`):** diverged — the spec also records the three rules the reviews added (an unreadable target stops the run; a file changed after judging is refused; page headers count as left behind), the 12.4 hymnal rows are one per source, and the precedence test bounds each text to its hymnal section; reason: Task 12 and Task 13 reviews.

### Task 14: A hymnal's index from hymnary.org

So nobody types a hymn's number: hymnary.org lists a hymnal's contents. Checked on
2026-12-17 for The Worshiping Church: its code there is `TWC`; the listing is
`https://hymnary.org/hymnal/TWC`, then `?page=1`, `?page=2` and so on, 100 hymns a page;
each row of the page's table is the number, the hymn's **first line** (not its title) and
the tune's name, and links to `/hymn/TWC/<number>`. There is no download link. (The code
`TWC1990` is a 404; a hymnal's hymnary code is found by searching hymnary for its name.)

This task is last and the command works without it: with no index, a song's number comes
from the service line or the song source (Task 10).

**What is built:**

- An index file per hymnal, `<Songs>/__About, Other/Hymnals/<CODE>.tsv`: UTF-8, one hymn a
  line, `number<TAB>first line<TAB>tune`. It is the user's file, outside the repository.
- `sheets hymnal-index <CODE> --from <saved page>...` reads listing pages saved from the
  browser (`.html`) and writes that file. It never goes on line itself: Step 1 says why.
- A lookup used by `sheets service` as the third source of a song's number: the song's
  `{title}` matched against the index's first lines.
- `sheets service` proposes, and never writes: when a number comes from the index, the run
  prints the line to add to the song source, `{meta: hymnal TWC 133}`, so the number is
  settled there once and the index is not needed for that song again.

**Matching a title to a first line (decision 12).** Both are reduced to letters and digits
in one case. Only an exact match gives a number, because a number changes what the
congregation reads in both combined files (it prints `(n)` in the chords file and takes
the song's words out of the lyrics file). Otherwise, when the reduced title is at least 8
characters long and is the start of exactly one first line, the run gives no number and
adds a note: "song N, <name>: might be hymn 133 (<its first two words>...); add
`{meta: hymnal TWC 133}` to the song source to use it". Two or more matches give no number
and a note listing their numbers. No match gives nothing. A note never quotes more than a
first line's first two words (spec rule 7.1).

**The listing page's shape, as this plan assumes it.** The page was not fetched when this
plan was written (Step 1 says why), so the parser rests on these assumptions, each checked
against a real saved page in "After the last task":

1. Each hymn is one table row (`tr`); its cells are the hymn's number, its first line
   and, optionally, its tune's name, in that order.
2. The number cell holds plain ASCII digits, possibly inside a link. A number with a
   letter after it (`133a`) is not read as a hymn; the command counts such rows and says
   how many it skipped.
3. Rows above the column headings (`Editor:`, `Publisher:`) have fewer than three cells,
   and the heading row's cells are `th`; neither is counted as skipped.

**Files:**

- Create: `src/songsheets/service/hymnal_index.py`, `src/songsheets/commands/hymnal_index.py`,
  `tests/hymnal_pages.py`
- Modify: `src/songsheets/commands/service.py` (the third source), `src/songsheets/cli.py`,
  `tests/unit/test_command_service_build.py` (one class and its imports),
  `docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md` and `README.md` (Step 9)
- Test: `tests/unit/test_service_hymnal_index.py`, `tests/unit/test_command_hymnal_index.py`,
  `tests/unit/test_command_service_build.py`
- No fixture file: `tests/fixtures` is checked by a fitness test that accepts only `.cho`,
  `.docx` and `lorem_words.txt`. The page is built by `tests/hymnal_pages.py`, in Lorem
  Ipsum by construction.

**Interfaces:**

- Consumes: Task 10's `Choice`, `song_number`; Task 11's `plan_service` and the private
  `_number_for`, `_song_part` and `_parts` it changes; Task 2's `files.write_new` and
  `files.replace_with_backup`; Task 1's `profile.songs_root`.
- Produces:
  - `service.hymnal_index.Hymn(number: str, first_line: str, tune: str)`
  - `service.hymnal_index.Listing(hymns: tuple[Hymn, ...], skipped: int)`
  - `service.hymnal_index.parse_listing(html: str) -> Listing`
  - `service.hymnal_index.index_path(songs_root: Path, code: str) -> Path`
  - `service.hymnal_index.read_index(path: Path) -> tuple[Hymn, ...]`
  - `service.hymnal_index.write_text(hymns: Sequence[Hymn]) -> str`
  - `service.hymnal_index.Match(number: str | None, guess: Hymn | None = None, note: str | None = None)`
  - `service.hymnal_index.find(title: str, hymns: Sequence[Hymn]) -> Match`
  - `service.hymnal_index.opening(first_line: str) -> str` (its first two words)
  - `commands.hymnal_index.run_index(code, pages, songs_root, *, overwrite, echo, warn) -> int`
  - `commands.hymnal_index.COMMAND: Command`
  - `commands.service._read_hymns(songs_root, choice, notes) -> tuple[Hymn, ...]`, and the
    new signatures `_number_for(entry, source, choice, hymns, notes)`,
    `_song_part(song, in_lyrics_file, choice, hymns, notes)`,
    `_parts(resolved, choice, hymns, notes)`
  - `tests/hymnal_pages.py`: `LOREM_ROWS`, `listing_page(rows) -> str`

- [x] **Step 1: The terms of hymnary.org (a step for a person)**

This step reads a web site, so it is the user's, and it is recorded under Resume State
before the task starts. The person opens `https://hymnary.org/robots.txt` and the site's
copyright and terms pages in a browser and reads what they say about automated access and
about reusing the listing. Two sentences on what they say, with the date, go on the line
that begins `Terms:` in the docstring Step 5 writes. This plan assumes the answer that
needs no permission: the tool reads pages **the user saved from their own browser** and
never requests one itself. If the terms forbid even that reuse, stop this task and tell
the user; the rest of the plan does not depend on it.

When this task runs with no one to ask, or the pages cannot be read: write `Terms: not
checked (<today's date>).` on that line, finish the task, and report DONE_WITH_CONCERNS
naming this step.

- [x] **Step 2: Make the page helper**

`tests/hymnal_pages.py`:

```python
"""A hymnary.org listing page, built in Lorem Ipsum, in the shape the parser assumes."""

from __future__ import annotations

from collections.abc import Sequence

LOREM_ROWS = (
    ("1", "Lorem ipsum dolor sit amet", "AMET"),
    ("2", "Consectetur adipiscing elit! Sed do", "ELIT"),
    ("3", "Lorem ipsum dolor sit elit", "ELIT"),
)
"""Number, first line and tune of three made-up hymns."""


def listing_page(rows: Sequence[tuple[str, str, str]], code: str = "LOR") -> str:
    """Return a listing page holding ``rows`` (number, first line, tune).

    Two rows of editor and publisher come above the column headings, as on the real page,
    and each number cell is a link to ``/hymn/<code>/<number>``.
    """
    body = "".join(
        f'<tr><td><a href="/hymn/{code}/{number}">{number}</a></td>'
        f"<td>{line}</td><td>{tune}</td></tr>"
        for number, line, tune in rows
    )
    return (
        "<html><body><table>"
        "<tr><th>Editor:</th><td>Lorem Ipsum</td></tr>"
        "<tr><th>Publisher:</th><td>Dolor, 1990</td></tr>"
        "<tr><th>#</th><th>Text</th><th>Tune</th></tr>"
        f"{body}</table></body></html>"
    )
```

- [x] **Step 3: Write the failing tests**

```python
"""Tests for a hymnal's index: reading a saved listing, the index file, matching a title."""

from __future__ import annotations

from pathlib import Path

import pytest

from songsheets.service.hymnal_index import (
    Hymn,
    Match,
    find,
    index_path,
    opening,
    parse_listing,
    read_index,
    write_text,
)
from tests.hymnal_pages import LOREM_ROWS, listing_page

HYMNS = tuple(Hymn(*row) for row in LOREM_ROWS)


class TestParseListing:
    def test_reads_each_hymn_row_and_skips_the_rest(self) -> None:
        """When a saved listing page is read, parse_listing should return its hymn rows only.

        Function under test: :func:`songsheets.service.hymnal_index.parse_listing`
        """
        # Arrange
        html = listing_page(LOREM_ROWS)

        # Act
        listing = parse_listing(html)

        # Assert
        assert listing.hymns == HYMNS
        assert listing.skipped == 0

    def test_a_page_with_no_hymn_table_gives_nothing(self) -> None:
        """When the page has no listing, parse_listing should return no hymns.

        Function under test: :func:`songsheets.service.hymnal_index.parse_listing`
        """
        # Arrange & Act
        listing = parse_listing("<html><body><p>Lorem</p></body></html>")

        # Assert
        assert listing.hymns == ()
        assert listing.skipped == 0

    def test_a_number_with_a_letter_is_skipped_and_counted(self) -> None:
        """When a row's number is not all digits, parse_listing should skip it and count it.

        Function under test: :func:`songsheets.service.hymnal_index.parse_listing`
        """
        # Arrange
        html = listing_page([*LOREM_ROWS, ("133a", "Dolor sit amet elit", "AMET")])

        # Act
        listing = parse_listing(html)

        # Assert
        assert listing.hymns == HYMNS
        assert listing.skipped == 1

    def test_a_row_with_no_first_line_is_skipped_and_counted(self) -> None:
        """When a numbered row has an empty first-line cell, parse_listing should skip it.

        Function under test: :func:`songsheets.service.hymnal_index.parse_listing`
        """
        # Arrange
        html = listing_page([("4", "", "AMET"), *LOREM_ROWS])

        # Act
        listing = parse_listing(html)

        # Assert
        assert listing.hymns == HYMNS
        assert listing.skipped == 1

    def test_the_number_may_be_plain_text_with_no_link(self) -> None:
        """When a number cell holds no link, parse_listing should still read the row.

        Function under test: :func:`songsheets.service.hymnal_index.parse_listing`
        """
        # Arrange
        html = "<table><tr><td>7</td><td>Lorem ipsum dolor</td><td>AMET</td></tr></table>"

        # Act
        listing = parse_listing(html)

        # Assert
        assert listing.hymns == (Hymn("7", "Lorem ipsum dolor", "AMET"),)

    def test_a_row_with_no_tune_gives_an_empty_tune(self) -> None:
        """When a row has no tune cell, parse_listing should leave the tune empty.

        Function under test: :func:`songsheets.service.hymnal_index.parse_listing`
        """
        # Arrange
        html = "<table><tr><td>7</td><td>Lorem ipsum dolor</td></tr></table>"

        # Act
        listing = parse_listing(html)

        # Assert
        assert listing.hymns == (Hymn("7", "Lorem ipsum dolor", ""),)


class TestIndexFile:
    def test_what_is_written_is_read_back(self, tmp_path: Path) -> None:
        """When an index is written and read, read_index should return the same hymns.

        Function under test: :func:`songsheets.service.hymnal_index.read_index`
        """
        # Arrange
        path = tmp_path / "LOR.tsv"
        path.write_text(write_text(HYMNS), encoding="utf-8")

        # Act
        hymns = read_index(path)

        # Assert
        assert hymns == HYMNS

    def test_a_line_with_one_field_is_skipped(self, tmp_path: Path) -> None:
        """When a line of the index has fewer than two fields, read_index should skip it.

        Function under test: :func:`songsheets.service.hymnal_index.read_index`
        """
        # Arrange
        path = tmp_path / "LOR.tsv"
        path.write_text("lorem\n1\tLorem ipsum\tAMET\n", encoding="utf-8")

        # Act
        hymns = read_index(path)

        # Assert
        assert hymns == (Hymn("1", "Lorem ipsum", "AMET"),)

    def test_the_index_lives_beside_the_template_folder(self, tmp_path: Path) -> None:
        """When asked where a hymnal's index is, index_path should name the Hymnals folder.

        Function under test: :func:`songsheets.service.hymnal_index.index_path`
        """
        # Arrange & Act
        path = index_path(tmp_path, "twc")

        # Assert
        assert path == tmp_path / "__About, Other" / "Hymnals" / "TWC.tsv"


class TestFind:
    @pytest.mark.parametrize(
        ("title", "number"),
        [
            ("Lorem Ipsum Dolor Sit Amet", "1"),  # the same words, other capitals
            ("lorem ipsum, dolor sit amet!", "1"),  # punctuation does not count
            ("Consectetur adipiscing elit! Sed do", "2"),  # a whole first line
        ],
    )
    def test_finds_the_hymn_a_title_names(self, title: str, number: str) -> None:
        """When a title matches one first line exactly, find should return that number.

        Function under test: :func:`songsheets.service.hymnal_index.find`
        """
        # Arrange & Act
        match = find(title, HYMNS)

        # Assert
        assert match.number == number
        assert match.note is None

    def test_a_title_that_only_starts_a_first_line_gives_a_guess_and_no_number(self) -> None:
        """When a title only starts one first line, find should give no number, only a guess.

        Function under test: :func:`songsheets.service.hymnal_index.find`
        """
        # Arrange & Act
        match = find("Consectetur Adipiscing Elit", HYMNS)

        # Assert
        assert match.number is None
        assert match.guess == HYMNS[1]

    def test_a_title_that_starts_two_first_lines_gives_no_number(self) -> None:
        """When a title starts two first lines, find should give no number and list both.

        Function under test: :func:`songsheets.service.hymnal_index.find`
        """
        # Arrange & Act
        match = find("Lorem Ipsum Dolor Sit", HYMNS)

        # Assert
        assert match.number is None
        assert match.guess is None
        assert match.note is not None and "1" in match.note and "3" in match.note

    @pytest.mark.parametrize("title", ["Lorem", "Nullus Cantus Est", "", "  !  "])
    def test_a_short_unknown_or_empty_title_gives_nothing(self, title: str) -> None:
        """When a title is under 8 letters, empty, or matches nothing, find should say nothing.

        Function under test: :func:`songsheets.service.hymnal_index.find`
        """
        # Arrange & Act
        match = find(title, HYMNS)

        # Assert
        assert match == Match(None)

    def test_a_note_quotes_no_more_than_two_words_of_a_first_line(self) -> None:
        """When find lists several hymns, its note should quote only their first two words.

        Function under test: :func:`songsheets.service.hymnal_index.find`
        """
        # Arrange & Act
        match = find("Lorem Ipsum Dolor Sit", HYMNS)

        # Assert
        assert match.note is not None
        assert "dolor" not in match.note.lower()


class TestOpening:
    def test_keeps_the_first_two_words(self) -> None:
        """When a first line is long, opening should return its first two words.

        Function under test: :func:`songsheets.service.hymnal_index.opening`
        """
        # Arrange & Act
        words = opening("Consectetur adipiscing elit! Sed do")

        # Assert
        assert words == "Consectetur adipiscing"
```

- [x] **Step 4: Run them to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_service_hymnal_index.py -q --no-testmon`
Expected: FAIL at import, `No module named 'songsheets.service.hymnal_index'`.

- [x] **Step 5: Write `src/songsheets/service/hymnal_index.py`**

```python
"""A hymnal's index: each hymn's number, first line and tune, kept in the user's Songs folder.

The index is made from listing pages the user saved from hymnary.org in a browser; this
module never requests a page itself.

Terms: <two sentences on what hymnary.org's robots.txt and terms pages say about automated
access and reuse, with the date they were read; or "not checked (<date>)", Step 1>.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

MIN_START = 8
"""A title must have this many letters and digits before it may match a first line's start."""

__all__ = [
    "MIN_START",
    "Hymn",
    "Listing",
    "Match",
    "find",
    "index_path",
    "opening",
    "parse_listing",
    "read_index",
    "write_text",
]


@dataclass(frozen=True)
class Hymn:
    """One hymn of a hymnal: its number, its first line and its tune's name."""

    number: str
    first_line: str
    tune: str


@dataclass(frozen=True)
class Listing:
    """What one saved page held: its hymns, and how many rows it had to leave out."""

    hymns: tuple[Hymn, ...]
    skipped: int


@dataclass(frozen=True)
class Match:
    """What an index says about a title.

    ``number`` is set only by an exact match of the title to a first line. ``guess`` is the
    one hymn whose first line the title only starts: a hint for the person, never a number.
    ``note`` says why a title that starts several first lines got nothing.
    """

    number: str | None
    guess: Hymn | None = None
    note: str | None = None


class _Rows(HTMLParser):
    """Collect each table row's cells as (tag, text) pairs, tag being ``td`` or ``th``."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[tuple[str, str]]] = []
        self._tag = ""
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th") and self.rows:
            self._tag = tag
            self._cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._cell is not None and self.rows:
            self.rows[-1].append((self._tag, " ".join("".join(self._cell).split())))
            self._cell = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def parse_listing(html: str) -> Listing:
    """Read one saved listing page: its hymn rows, and a count of the rows left out.

    A hymn row has an all-digit number in its first cell and a first line in its second.
    A row of three or more cells whose first cell is a ``td`` with text but is not a hymn
    (``133a``, or no first line) is counted as skipped. Heading rows (``th`` cells) and the
    short rows above them are neither.
    """
    parser = _Rows()
    parser.feed(html)
    hymns = []
    skipped = 0
    for cells in parser.rows:
        texts = [text for _, text in cells]
        if len(texts) >= 2 and texts[0].isascii() and texts[0].isdigit() and texts[1]:
            hymns.append(Hymn(texts[0], texts[1], texts[2] if len(texts) > 2 else ""))
        elif len(cells) >= 3 and cells[0][0] == "td" and texts[0]:
            skipped += 1
    return Listing(tuple(hymns), skipped)


def index_path(songs_root: Path, code: str) -> Path:
    """Return where the index of hymnal ``code`` is kept under the Songs folder."""
    return songs_root / "__About, Other" / "Hymnals" / f"{code.upper()}.tsv"


def write_text(hymns: Sequence[Hymn]) -> str:
    """Return an index file's text: one hymn a line, tab between number, first line and tune."""
    return "".join(f"{hymn.number}\t{hymn.first_line}\t{hymn.tune}\n" for hymn in hymns)


def read_index(path: Path) -> tuple[Hymn, ...]:
    """Read an index file; a line with fewer than two fields is skipped.

    Raises:
        OSError: The file cannot be read.
        UnicodeDecodeError: The file is not UTF-8 text.

    """
    hymns = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        fields = [field.strip() for field in line.split("\t")]
        if len(fields) >= 2 and fields[0]:
            tune = fields[2] if len(fields) > 2 else ""
            hymns.append(Hymn(fields[0], fields[1], tune))
    return tuple(hymns)


def _key(text: str) -> str:
    """Reduce a title or a first line to its letters and digits in one case."""
    return "".join(character for character in text.casefold() if character.isalnum())


def opening(first_line: str) -> str:
    """Return a first line's first two words: the most a message may quote (rule 7.1)."""
    return " ".join(first_line.split()[:2])


def find(title: str, hymns: Sequence[Hymn]) -> Match:
    """Find the hymn a song's title names, by the hymns' first lines.

    Only an exact match of letters and digits gives a number. A title of at least
    ``MIN_START`` letters and digits that only starts exactly one first line gives no
    number, but names that hymn as a ``guess``. A title that starts several gives no number
    and a ``note`` listing them (numbers and first two words only); anything else gives
    nothing.
    """
    key = _key(title)
    if not key:
        return Match(None)
    exact = [hymn for hymn in hymns if _key(hymn.first_line) == key]
    if len(exact) == 1:
        return Match(exact[0].number)
    starts = exact or (
        [hymn for hymn in hymns if _key(hymn.first_line).startswith(key)]
        if len(key) >= MIN_START
        else []
    )
    if len(starts) == 1:
        return Match(None, starts[0])
    if starts:
        listed = "; ".join(f"{hymn.number} ({opening(hymn.first_line)}...)" for hymn in starts)
        return Match(
            None, note=f"the title starts more than one hymn's first line, so no number: {listed}"
        )
    return Match(None)
```

- [x] **Step 6: Run the tests to see them pass**

Run: the Step 4 command. Expected: all pass.

- [x] **Step 7: The `sheets hymnal-index` command**

Write `tests/unit/test_command_hymnal_index.py` first, with these tests of
`songsheets.commands.hymnal_index.run_index(code, pages, songs_root, *, overwrite, echo,
warn) -> int` (`echo` takes what went well, `warn` takes every stop and error) and of
`COMMAND`:

```python
"""Tests for `sheets hymnal-index`: making a hymnal's index from saved listing pages."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

from songsheets.cli import build_parser
from songsheets.commands.hymnal_index import COMMAND, run_index
from songsheets.files import lock_path
from songsheets.service.hymnal_index import index_path, read_index
from tests.hymnal_pages import LOREM_ROWS, listing_page


def save_page(folder: Path, name: str, rows: Sequence[tuple[str, str, str]] = LOREM_ROWS) -> Path:
    """Write a Lorem listing page holding ``rows`` into ``folder``; return its path."""
    page = folder / name
    page.write_text(listing_page(rows), encoding="utf-8")
    return page


def run(root: Path, pages: list[Path], *, overwrite: bool = False) -> tuple[int, list[str]]:
    """Make the LOR index under ``root`` from ``pages``; return the status and every message."""
    said: list[str] = []
    code = run_index("lor", pages, root, overwrite=overwrite, echo=said.append, warn=said.append)
    return code, said


def make_old_index(root: Path) -> Path:
    """Write a one-hymn LOR index that differs from the page's; return its path."""
    path = index_path(root, "LOR")
    path.parent.mkdir(parents=True)
    path.write_text("9\tLorem\tX\n", encoding="utf-8")
    return path


class TestRunIndex:
    def test_writes_the_index_in_number_order(self, tmp_path: Path) -> None:
        """When pages are given, run_index should write the hymnal's index and say how many.

        The Songs folder here is a bare folder: run_index makes ``__About, Other/Hymnals``.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        page = save_page(tmp_path, "page0.html")

        # Act
        code, said = run(tmp_path, [page])

        # Assert
        assert code == 0
        numbers = [hymn.number for hymn in read_index(index_path(tmp_path, "LOR"))]
        assert numbers == ["1", "2", "3"]
        assert any("3 hymns" in line for line in said)

    def test_pages_in_any_order_give_a_sorted_index_with_each_hymn_once(
        self, tmp_path: Path
    ) -> None:
        """When pages come in reverse order and share a hymn, run_index should sort and dedupe.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        later = save_page(tmp_path, "page1.html", LOREM_ROWS[1:])
        earlier = save_page(tmp_path, "page0.html", LOREM_ROWS[:2])

        # Act
        code, _ = run(tmp_path, [later, earlier])

        # Assert
        assert code == 0
        numbers = [hymn.number for hymn in read_index(index_path(tmp_path, "LOR"))]
        assert numbers == ["1", "2", "3"]

    def test_numbers_sort_as_numbers_not_as_text(self, tmp_path: Path) -> None:
        """When numbers have different lengths, run_index should sort them by value.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        rows = (("10", "Lorem ipsum", "A"), ("9", "Dolor sit", "B"))
        page = save_page(tmp_path, "page0.html", rows)

        # Act
        run(tmp_path, [page])

        # Assert
        numbers = [hymn.number for hymn in read_index(index_path(tmp_path, "LOR"))]
        assert numbers == ["9", "10"]

    def test_says_how_many_rows_it_skipped(self, tmp_path: Path) -> None:
        """When a row's number is not all digits, run_index should say how many it skipped.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        rows = (*LOREM_ROWS, ("133a", "Dolor sit amet elit", "AMET"))
        page = save_page(tmp_path, "page0.html", rows)

        # Act
        code, said = run(tmp_path, [page])

        # Assert
        assert code == 0
        assert any("skipped 1" in line for line in said)

    def test_an_existing_index_is_kept_without_overwrite(self, tmp_path: Path) -> None:
        """When the index exists and differs, run_index should keep it and exit 1.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        path = make_old_index(tmp_path)
        page = save_page(tmp_path, "page0.html")

        # Act
        code, said = run(tmp_path, [page])

        # Assert
        assert code == 1
        assert path.read_text(encoding="utf-8") == "9\tLorem\tX\n"
        assert any("--overwrite" in line for line in said)

    def test_overwrite_backs_the_old_index_up(self, tmp_path: Path) -> None:
        """When --overwrite is given, run_index should copy the old index into _backups first.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        path = make_old_index(tmp_path)
        page = save_page(tmp_path, "page0.html")

        # Act
        code, _ = run(tmp_path, [page], overwrite=True)

        # Assert
        assert code == 0
        assert len(list((path.parent / "_backups").glob("LOR *.tsv"))) == 1

    def test_the_same_index_again_changes_nothing(self, tmp_path: Path) -> None:
        """When the index already holds exactly what would be written, run_index should say so.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        page = save_page(tmp_path, "page0.html")
        run(tmp_path, [page])
        path = index_path(tmp_path, "LOR")
        before = path.read_bytes()

        # Act
        code, said = run(tmp_path, [page], overwrite=True)

        # Assert
        assert code == 0
        assert path.read_bytes() == before
        assert not (path.parent / "_backups").exists()
        assert any("the same" in line for line in said)

    def test_pages_with_no_hymns_write_nothing(self, tmp_path: Path) -> None:
        """When the pages hold no hymn rows, run_index should write nothing and exit 1.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        empty = tmp_path / "empty.html"
        empty.write_text("<html></html>", encoding="utf-8")

        # Act
        code, _ = run(tmp_path, [empty])

        # Assert
        assert code == 1
        assert not index_path(tmp_path, "LOR").exists()

    def test_a_page_that_is_not_there_is_named(self, tmp_path: Path) -> None:
        """When a page cannot be read, run_index should name it and exit 1.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        missing = tmp_path / "nowhere.html"

        # Act
        code, said = run(tmp_path, [missing])

        # Assert
        assert code == 1
        assert any("nowhere.html" in line for line in said)

    def test_a_songs_folder_that_is_not_there_is_refused(self, tmp_path: Path) -> None:
        """When the Songs folder is not a folder, run_index should refuse and make nothing.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        page = save_page(tmp_path, "page0.html")
        elsewhere = tmp_path / "no Songs here"

        # Act
        code, said = run(elsewhere, [page])

        # Assert
        assert code == 1
        assert not elsewhere.exists()
        assert any("Songs folder" in line for line in said)

    def test_a_lock_file_stops_the_write_without_a_traceback(self, tmp_path: Path) -> None:
        """When a lock file sits beside the index, run_index should say so and exit 1.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        target = index_path(tmp_path, "LOR")
        target.parent.mkdir(parents=True)
        lock_path(target).write_text("", encoding="utf-8")
        page = save_page(tmp_path, "page0.html")

        # Act
        code, said = run(tmp_path, [page])

        # Assert
        assert code == 1
        assert not target.exists()
        assert said


class TestCommand:
    def test_takes_a_code_pages_and_overwrite(self) -> None:
        """When the command's arguments are parsed, COMMAND should read the code and pages.

        Function under test: :data:`songsheets.commands.hymnal_index.COMMAND`
        """
        # Arrange
        parser = build_parser([COMMAND])

        # Act
        line = ["hymnal-index", "lor", "--from", "a.html", "b.html", "--overwrite"]
        args = parser.parse_args(line)

        # Assert
        assert args.code == "lor"
        assert args.pages == [Path("a.html"), Path("b.html")]
        assert args.overwrite is True

    def test_the_pages_are_required(self) -> None:
        """When --from is missing, COMMAND's parser should refuse the command line.

        Function under test: :data:`songsheets.commands.hymnal_index.COMMAND`
        """
        # Arrange
        parser = build_parser([COMMAND])

        # Act & Assert
        with pytest.raises(SystemExit):
            parser.parse_args(["hymnal-index", "lor"])
```

Then write `src/songsheets/commands/hymnal_index.py`:

```python
"""`sheets hymnal-index`: make a hymnal's index from listing pages saved from hymnary.org."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from songsheets import files, profile
from songsheets.commands import Command, CommandError
from songsheets.service.hymnal_index import Hymn, index_path, parse_listing, write_text


def _save(target: Path, data: bytes, overwrite: bool) -> str:
    """Write ``data`` as ``target``; return what was done: ``new``, ``replaced``, ``same``.

    Raises:
        FileSafetyError: A lock, or an existing file that may not be replaced.
        OSError: The folder cannot be made or the file cannot be read.

    """
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        files.write_new(target, data)
        return "new"
    if target.read_bytes() == data:
        return "same"
    if not overwrite:
        raise files.TargetExistsError(
            f"{target.name} already exists and differs; run again with --overwrite to "
            "replace it after a backup"
        )
    files.replace_with_backup(target, data)
    return "replaced"


def run_index(
    code: str,
    pages: Sequence[Path],
    songs_root: Path,
    *,
    overwrite: bool,
    echo: Callable[[str], None],
    warn: Callable[[str], None],
) -> int:
    """Read the saved listing ``pages`` and write hymnal ``code``'s index; return the status.

    Hymns are joined across pages, a hymn already seen by number is dropped, and the index
    is sorted by number. An existing index is replaced only with ``overwrite``, after a
    backup; one already holding the same bytes is left alone. Every stop and error goes to
    ``warn``; nothing is raised.
    """
    if not songs_root.is_dir():
        warn(f"the Songs folder {songs_root} is not a folder")
        return 1
    found: dict[int, Hymn] = {}
    skipped = 0
    for page in pages:
        try:
            html = page.read_text(encoding="utf-8", errors="replace")
        except OSError as error:
            warn(f"cannot read {page.name}: {error}")
            return 1
        listing = parse_listing(html)
        skipped += listing.skipped
        for hymn in listing.hymns:
            found.setdefault(int(hymn.number), hymn)
    if not found:
        warn(
            "the pages hold no hymn rows, so nothing was written: "
            "were they saved from the listing?"
        )
        return 1
    hymns = [found[number] for number in sorted(found)]
    target = index_path(songs_root, code)
    try:
        done = _save(target, write_text(hymns).encode("utf-8"), overwrite)
    except (files.FileSafetyError, OSError) as error:
        warn(str(error))
        return 1
    count = f"{len(hymns)} hymns"
    left_out = f"; skipped {skipped} row(s) whose number is not plain digits" if skipped else ""
    if done == "same":
        echo(f"{target.name} is the same; nothing was written ({count})")
    else:
        echo(f"wrote {target.name}: {count}{left_out}")
    return 0


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add ``<code>``, ``--from <page>...`` and ``--overwrite`` to ``parser``."""
    parser.add_argument("code", help="the hymnal's code on hymnary.org, such as TWC")
    parser.add_argument(
        "--from",
        dest="pages",
        metavar="<page>",
        nargs="+",
        required=True,
        type=Path,
        help="listing pages saved from the browser (.html), in any order",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace an index that differs, after copying it into _backups",
    )


def _run(args: argparse.Namespace) -> int:
    """Run the command: the Songs folder comes from ``SONGSHEETS_SONGS``."""
    try:
        root = profile.songs_root()
    except ValueError as error:
        raise CommandError(str(error)) from error
    return run_index(
        args.code,
        args.pages,
        root,
        overwrite=args.overwrite,
        echo=print,
        warn=lambda text: print(text, file=sys.stderr),
    )


COMMAND = Command(
    name="hymnal-index",
    summary="make a hymnal's index of hymn numbers from pages saved from hymnary.org",
    description=(
        "Read listing pages you saved from hymnary.org in a browser "
        "(https://hymnary.org/hymnal/<code>, then each ?page=N) and write the hymnal's index, "
        "<Songs>/__About, Other/Hymnals/<code>.tsv, for `sheets service` to look a hymn's "
        "number up in. This command never goes on line itself. An existing index is replaced "
        "only with --overwrite, after a backup."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
```

Register it in `cli.py`: import
`hymnal_index` beside `check`, `paragraphs` and `service`, and add `hymnal_index.COMMAND`
to `COMMANDS` after `service.COMMAND`.

Check against the code before running: `profile.songs_root()` raises `ValueError` when the
variable is unset (Task 1; `_run` of Task 12 catches the same); `files.TargetExistsError`
and `files.FileSafetyError` are the names `files.py` defines; and `lock_path` is
`files.lock_path`.

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_hymnal_index.py tests/unit/test_cli.py -q --no-testmon`
Expected: all pass.

- [x] **Step 8: Use the index in `sheets service`**

The index is read once per run, so Task 11's `_number_for(entry, source, choice, notes)`,
`_song_part(song, in_lyrics_file, choice, notes)` and `_parts(resolved, choice, notes)` each
gain a `hymns` argument. Carry the new signatures exactly; they are the contract with the
tests below:

- `_read_hymns(songs_root: Path, choice: Choice, notes: list[str]) -> tuple[Hymn, ...]`
  (new)
- `_number_for(entry, source, choice, hymns, notes) -> str | None`
- `_song_part(song, in_lyrics_file, choice, hymns, notes) -> SongPart`
- `_parts(resolved, choice, hymns, notes) -> list[SectionPart | SongPart]`

`hymns` is a `tuple[Hymn, ...]`. It is `()` when no hymnal is chosen or there is no index
file, so every Task 11 test keeps passing without change: `plan_service`'s own signature is
the same.

In `commands/service.py` add the imports
`from songsheets.service.hymnal_index import Hymn, find, index_path, opening, read_index`,
then these two functions before `_number_for`:

```python
def _read_hymns(songs_root: Path, choice: Choice, notes: list[str]) -> tuple[Hymn, ...]:
    """Return the chosen hymnal's index, or ``()`` when none is chosen or it has no file.

    An index that cannot be read is a note, not an error: the service line and the song
    sources still give numbers.
    """
    if choice.code is None:
        return ()
    path = index_path(songs_root, choice.code)
    if not path.is_file():
        return ()
    try:
        return read_index(path)
    except (OSError, UnicodeDecodeError) as error:
        notes.append(
            f"the {choice.code} index, {path.name}, cannot be read and is not used: {error}"
        )
        return ()


def _number_from_index(
    entry: SongEntry,
    source: chordpro.Song,
    code: str,
    hymns: tuple[Hymn, ...],
    notes: list[str],
) -> str | None:
    """Look a song's title up in the hymnal's index; only an exact match gives a number.

    The run proposes and never writes: a number taken from the index comes with the line to
    add to the song source, and a title that only starts a first line comes with a guess.
    """
    match = find((source.title or "").strip() or entry.name, hymns)
    where = f"song {entry.number}, {entry.name}"
    if match.number is not None:
        notes.append(
            f"{where}: hymnal number {match.number} came from the {code} index. To settle it, "
            f"add this line to the song source: {{meta: hymnal {code} {match.number}}}"
        )
    elif match.guess is not None:
        guess = match.guess
        notes.append(
            f"{where}: might be hymn {guess.number} ({opening(guess.first_line)}...); add "
            f"{{meta: hymnal {code} {guess.number}}} to the song source to use it"
        )
    elif match.note is not None:
        notes.append(f"{where}: {match.note}")
    return match.number
```

Change `_number_for` to take `hymns` and end with the third source (its docstring gains
"then the hymnal's index, by an exact match of the song's title to a hymn's first line"):

```python
def _number_for(
    entry: SongEntry,
    source: chordpro.Song,
    choice: Choice,
    hymns: tuple[Hymn, ...],
    notes: list[str],
) -> str | None:
    ...
    if choice.code is None:
        ...  # unchanged
        return None
    if entry.hymnal is not None:
        return entry.hymnal
    try:
        number = song_number(source, choice.code)
    except HymnalError as error:
        raise CommandError(f"song {entry.number}, {entry.name}: {error}") from error
    if number is not None or not hymns:
        return number
    return _number_from_index(entry, source, choice.code, hymns, notes)
```

In `_song_part` add `hymns: tuple[Hymn, ...]` before `notes` and call
`_number_for(entry, source, choice, hymns, notes)`. In `_parts` add the same parameter and
pass it to `_song_part(item, id(item) in with_words, choice, hymns, notes)`. In
`plan_service`, after `notes = list(service.warnings)` write
`hymns = _read_hymns(songs_root, choice, notes)` and
`parts = _parts(resolved, choice, hymns, notes)`.

A title that merely starts a first line sets no number (decision 12): a number prints
`(n)` in the chords file and takes the song's words out of the lyrics file, so a wrong one
changes what the congregation reads.

Add to `tests/unit/test_command_service_build.py` (its existing imports plus
`from songsheets.service.hymnal_index import index_path`; the autouse `find_defaults`
fixture of Task 11 applies to this class too) these helpers after `planned_names`, and the
class at the end:

```python
def song_names(description: Path) -> list[str]:
    """Return the song folder names a service description lists, in order."""
    return [
        line[len("song ") :].split(" | ")[0]
        for line in description.read_text(encoding="utf-8").splitlines()
        if line.startswith("song ")
    ]


def retitle(root: Path, name: str, title: str, *, extra: str = "") -> None:
    """Give the song source of folder ``name`` the title ``title``, with ``extra`` lines first."""
    source = next((root / "Songs").rglob(f"{name}.cho"))
    kept = [
        line
        for line in source.read_text(encoding="utf-8").splitlines()
        if not line.startswith("{title:")
    ]
    source.write_text(f"{extra}{{title: {title}}}\n" + "\n".join(kept) + "\n", encoding="utf-8")


def write_index(root: Path, code: str, content: str | bytes) -> None:
    """Write hymnal ``code``'s index file into the Songs folder under ``root``."""
    path = index_path(root / "Songs", code)
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, str):
        path.write_text(content, encoding="utf-8")
    else:
        path.write_bytes(content)


class TestPlanServiceIndex:
    def test_a_title_that_equals_a_first_line_takes_that_hymns_number(
        self, tmp_path: Path
    ) -> None:
        """When a title equals an index first line, plan_service should print its number.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        retitle(tmp_path, song_names(description)[0], "Lorem Ipsum Dolor Sit Amet")
        write_index(tmp_path, "TWC", "7\tLorem ipsum dolor sit amet\tAMET\n")

        # Act
        plan = plan_service(description, tmp_path / "Songs", hymnal="TWC")

        # Assert
        assert any(text.endswith("  (7)") for text in texts(from_bytes(plan.files[0].data)))
        assert any(text.endswith("  #7") for text in texts(from_bytes(plan.files[1].data)))
        assert any("{meta: hymnal TWC 7}" in note for note in plan.notes)

    def test_a_title_that_only_starts_a_first_line_gets_a_note_and_no_number(
        self, tmp_path: Path
    ) -> None:
        """When a title only starts a first line, plan_service should print no number.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        retitle(tmp_path, song_names(description)[0], "Consectetur Adipiscing Elit")
        write_index(tmp_path, "TWC", "2\tConsectetur adipiscing elit! Sed do\tELIT\n")

        # Act
        plan = plan_service(description, tmp_path / "Songs", hymnal="TWC")

        # Assert
        assert not any(text.endswith("  (2)") for text in texts(from_bytes(plan.files[0].data)))
        assert not any(text.endswith("  #2") for text in texts(from_bytes(plan.files[1].data)))
        assert any("might be hymn 2" in note for note in plan.notes)
        assert any("{meta: hymnal TWC 2}" in note for note in plan.notes)

    def test_a_title_that_starts_two_first_lines_gets_a_note_listing_them(
        self, tmp_path: Path
    ) -> None:
        """When a title starts two first lines, plan_service should list both in a note.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        retitle(tmp_path, song_names(description)[0], "Lorem Ipsum Dolor Sit")
        write_index(
            tmp_path,
            "TWC",
            "1\tLorem ipsum dolor sit amet\tAMET\n3\tLorem ipsum dolor sit elit\tELIT\n",
        )

        # Act
        plan = plan_service(description, tmp_path / "Songs", hymnal="TWC")

        # Assert
        assert any("more than one hymn" in note for note in plan.notes)

    def test_a_number_on_the_service_line_wins_over_the_index(self, tmp_path: Path) -> None:
        """When the service line has a number, plan_service should keep it and say nothing.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        retitle(tmp_path, song_names(description)[1], "Lorem Ipsum Dolor Sit Amet")
        write_index(tmp_path, "TWC", "99\tLorem ipsum dolor sit amet\tAMET\n")

        # Act
        plan = plan_service(description, tmp_path / "Songs", hymnal="TWC")

        # Assert
        printed = texts(from_bytes(plan.files[0].data))
        assert any(text.endswith("  (133)") for text in printed)
        assert not any("(99)" in text for text in printed)
        assert not any("index" in note for note in plan.notes)

    def test_a_number_in_the_song_source_wins_over_the_index(self, tmp_path: Path) -> None:
        """When the song source has a number for the hymnal, plan_service should keep it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        retitle(
            tmp_path,
            song_names(description)[0],
            "Lorem Ipsum Dolor Sit Amet",
            extra="{meta: hymnal TWC 27}\n",
        )
        write_index(tmp_path, "TWC", "99\tLorem ipsum dolor sit amet\tAMET\n")

        # Act
        plan = plan_service(description, tmp_path / "Songs", hymnal="TWC")

        # Assert
        printed = texts(from_bytes(plan.files[0].data))
        assert any(text.endswith("  (27)") for text in printed)
        assert not any("(99)" in text for text in printed)

    def test_another_hymnals_index_is_not_read(self, tmp_path: Path) -> None:
        """When only another hymnal has an index, plan_service should give no number from it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        retitle(tmp_path, song_names(description)[0], "Lorem Ipsum Dolor Sit Amet")
        write_index(tmp_path, "ABC", "7\tLorem ipsum dolor sit amet\tAMET\n")

        # Act
        plan = plan_service(description, tmp_path / "Songs", hymnal="TWC")

        # Assert
        assert not any("(7)" in text for text in texts(from_bytes(plan.files[0].data)))

    def test_an_index_that_cannot_be_read_is_a_note_not_an_error(self, tmp_path: Path) -> None:
        """When the index is not UTF-8 text, plan_service should note it and carry on.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        write_index(tmp_path, "TWC", "7\tLorem ipsum\tAMET\n".encode("utf-16"))

        # Act
        plan = plan_service(description, tmp_path / "Songs", hymnal="TWC")

        # Assert
        assert any("cannot be read" in note for note in plan.notes)

    def test_no_hymnal_chosen_reads_no_index(self, tmp_path: Path) -> None:
        """When no hymnal is chosen, plan_service should not read an index at all.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        write_index(tmp_path, "TWC", "7\tLorem ipsum\tAMET\n".encode("utf-16"))

        # Act
        plan = plan_service(description, tmp_path / "Songs")

        # Assert
        assert not any("cannot be read" in note for note in plan.notes)
```

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_service_build.py -q --no-testmon`
Expected: all pass.

- [x] **Step 9: Document it and commit**

1. Spec section 4.4, in the hymnal subsection (Task 13 Step 4 item 3): replace the
   sentence "A hymnal index file, when Task 14 is built." with "The hymnal's index,
   `<Songs>/__About, Other/Hymnals/<CODE>.tsv` (UTF-8, one hymn a line: number, first
   line and tune, tab-separated; made by `sheets hymnal-index` from listing pages saved
   from hymnary.org, and the user's own file, outside the repository). A song whose
   title equals a hymn's first line, letters and digits only, takes that hymn's number,
   and the run prints the `{meta: hymnal CODE n}` line to add to the song source. A title
   that only starts a first line gets a note with a guess, never a number."
2. Spec section 4.3's command table: add the row "`sheets hymnal-index <CODE> --from
   <page>... [--overwrite]` | Make a hymnal's index from listing pages saved from
   hymnary.org in a browser (`https://hymnary.org/hymnal/<CODE>`, then each `?page=N`).
   Never goes on line itself. Writes `<Songs>/__About, Other/Hymnals/<CODE>.tsv`, sorted
   by number; replaces an index that differs only with `--overwrite`, after a backup. |"
3. Spec section 11's table: add the row "`sheets hymnal-index` (a hymnal's index from
   saved hymnary.org pages) | 5 | `2026-12-17-song-sheets-service-command.md` | Built |"
   after the `sheets service` row. Section 14: change "Three commands run today" to "Four
   commands run today" and add the `sheets hymnal-index` signature to the list.
4. `README.md`: add the `sheets hymnal-index <CODE> --from <page>... [--overwrite]` row to
   "Commands built so far" (what the spec row says, shorter); in the Status table's
   "2–10" row add `sheets hymnal-index` after `sheets service`; in "Hymnal numbers" add
   "A hymnal's index (`sheets hymnal-index`) lets the run propose a number from a song's
   title; it never prints one that only starts a hymn's first line."

Run: `uv run ruff format src/songsheets/service/hymnal_index.py src/songsheets/commands/hymnal_index.py src/songsheets/commands/service.py src/songsheets/cli.py tests/hymnal_pages.py tests/unit/test_service_hymnal_index.py tests/unit/test_command_hymnal_index.py tests/unit/test_command_service_build.py`, then the same with `ruff check`, then
`python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_service_hymnal_index.py tests/unit/test_command_hymnal_index.py tests/unit/test_command_service_build.py tests/unit/test_hymnal_precedence_documented.py tests/fitness -q --no-testmon`
Expected: no change by the formatter, no ruff finding, all pass (the fitness tests confirm
no stray fixture file was added).

```bash
git add src/songsheets/service/hymnal_index.py src/songsheets/commands/hymnal_index.py src/songsheets/commands/service.py src/songsheets/cli.py tests/hymnal_pages.py tests/unit/test_service_hymnal_index.py tests/unit/test_command_hymnal_index.py tests/unit/test_command_service_build.py docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md README.md
```

```bash
git commit -m "feat(service): take a hymn's number from a hymnal index made from hymnary.org"
```

---

> **As built (`3e96549`):** diverged — Step 1 (hymnary.org's terms) not done, recorded as 'terms not checked (2026-12-18)'; the parser is tested on Lorem pages only; reason: unattended run, a person's step (plan default).

## After the last task

- [x] Run the whole suite once:
  `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest -q --no-testmon`
  Expected: all pass; none of the earlier tests changed. This run includes the fitness
  tests (`tests/fitness/`), the hymnal precedence test and the render tests marked `local`.
- [x] Run `uv run ruff check src tests`, `uv run ruff format --check src tests`,
  `uv run mypy src tests` and `uv run lint-imports`. Expected: clean, contracts kept.
- [x] Try it on the real 2026-12-20 service, in a copy. This needs the user's service
  folder path (it is private and not in this plan). Unattended, the scheduled run does this
  check itself in a scratch copy it makes of the folder; if the path is not known, record
  the check under Resume State as pending and finish the rest. Copy the service folder to a
  scratch folder and write a service description for it there (readings with `text:` or
  with `sheets paragraphs` on its notes file). The copy already holds the finished files,
  so nothing is written without flags. Either run `uv run sheets service <description>`
  with no `--overwrite` and read the command's own difference lines (spec 7.2 step 2), or
  run it with `--overwrite --discard-edits` in the copy and compare the backup with the new
  file using a scratch script (outside the repository). List for the user what differs. A
  difference may quote song words (rules document 7.1): the report quotes no more than two
  words of any line. Do not run it in the real folder.
- [ ] Check the hymnal index parser against a real page (Task 14). The user saves page 0 of
  `TWC` from the browser into a scratch folder (the terms of hymnary.org read by a person,
  not by the run). Run `uv run sheets hymnal-index TWC --from <page>` there, check the
  count and the skipped-row count the command reports, spot-check two rows, and fix the
  parser if they are wrong. If no saved page is available, record this check as pending
  under Resume State.
- [ ] Move this plan to `docs/superpowers/plans/Implemented/` (the `/organize-docs` skill).

## Self-review notes

- **Spec coverage.** Section 4.3's `service` row: Tasks 11, 12. Section 4.4 songs options
  (`key`, `arrangement` through `resolve`, `capo`, `note`, `chart`, `skip`, `hymnal`):
  Tasks 4, 5, 10, 11. Service sections, readings, `text:`, `paragraphs` and the hash
  check, `lyrics-heading`: Tasks 6, 8, 11. `lyrics-file: none` and `skip last N`: Task 11
  through `Service.lyrics_file` and `ResolvedService.lyrics_songs`. Title with a hymnal number: Task 4.
  Section 7.2: Tasks 2, 12. Section 12.4 `service` rows (differs, shortcut elsewhere,
  stopped run finished, `--overwrite`, lock file, second run): Task 12. Footer row and
  CCLI line row: Tasks 4, 7, 8. Combined file names: `combined_file_names`, already built.
- **The hymnal setting** (decision 4, the user's request of 2026-12-17): the order is
  coded and tested in Task 10 (`TestChoose`, one case per row and override),
  carried through the command in Tasks 11 and 12 (the hymnal tests in `TestPlanService`
  and `TestRunService`), documented in the spec, the README and the command's help in
  Task 13, and the three documents are held to the same order by Task 13 Step 12.
- **Not covered, on purpose:** the fitting passes and their 12.4 rows, the large print
  file, the "adds a blank line before each reading" second pass of the lyrics file, and
  the column-start rows for the 2026-11-22 and 2026-12-06 services. All are `fit` or large
  print.
- **Types.** `SectionPart`, `SongPart` (Task 7) are used by Tasks 8 and 11 with the same
  fields. `Choice`, `choose`, `song_number`, `HymnalError` (Task 10) are used by Task 11;
  `Plan.hymnal` (Task 11) is read by Task 12. `Planned`, `Plan` (Task 11) are used by
  Task 12. `Written`, `judge_written`, `record_written` (Task 2) by Task 12.
  `document_difference` returns `Difference(same, lines)` (Task 9), where `lines` holds
  only differing lines, read by `judge` in Task 12, whose `Judged(planned, state,
  differences, compared)` marks with `compared` that `differences` are such lines.
  `packet_chart`'s keyword names
  (`skip`, `hymnal`, `cues`) match its call in Task 11. `slide_lyrics(..., with_license=
  False)` (Task 4) is called by Tasks 8 and 11. `Hymn`, `Listing`, `Match`, `find`,
  `index_path` and `read_index` (Task 14) are used by `commands/hymnal_index.py` and by
  Task 14's change to `commands/service.py`, which adds a required `hymns` argument, before
  `notes`, to `_number_for`, `_song_part` and `_parts` and a new `_read_hymns`. Names listed in Dependencies without parentheses are
  properties, and every call site in the tasks writes them that way.

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 2 | `ff7e963` | record_written uses BACKUPS_FOLDER, raises WriteError instead of rewriting when an existing written.json cannot be read (a missing or corrupt one is still replaced), and has three more tests; reason: Minor findings of the Task 2 review, controller ruling (fix minors now). |
| 9 | `217b744` | docx_io's reader now counts page headers under left_behind['headers'], and document_difference compares whole documents (existing == built); reason: Task 9 opus review found a hand-added page header read as 'the same' (controller ruling: fix in docx_io). |
| 12 | `50a1c04` | a target that cannot be read is State.UNREADABLE and always stops the run, whatever the flags; replace_with_backup takes expected= and refuses a file changed since it was judged; the shortcut replace test compares targets, not bytes (shortcut bytes are not stable); reason: Task 12 opus review (controller ruling: the plan's 'a stop writes nothing' governs). |
| 13 | `c00ec4a` | the spec also records the three rules the reviews added (an unreadable target stops the run; a file changed after judging is refused; page headers count as left behind), the 12.4 hymnal rows are one per source, and the precedence test bounds each text to its hymnal section; reason: Task 12 and Task 13 reviews. |
| 14 | `3e96549` | Step 1 (hymnary.org's terms) not done, recorded as 'terms not checked (2026-12-18)'; the parser is tested on Lorem pages only; reason: unattended run, a person's step (plan default). |

## Resume State

- **Last task done:** none. The plan is written and not started.
- **Written against:** `main` at `62cb0e4`.
- **Checkboxes:** all open.
- **Next:** the plan was reviewed on 2026-12-18 and the findings applied; start with Task 1.
- **Caveats:**
  - The code blocks were written from public signatures, not run. The places most likely
    to need a small correction are named in each task ("Check ... against the code").
  - Task 1 overlaps the `sheets meta` and `sheets build` plans, neither written yet: all
    three want the `SONGSHEETS_SONGS` reader. Build only one of them at a time.
  - Task 4's width tests carry self-checks of the measured widths in their Arrange section,
    so a wrong title fails there with a clear message, not as a guess to tune.
  - Decisions 2, 3, 4 and 7 under "Decisions this plan makes" go beyond the spec as
    written. The user asked for the hand-edit safeguard, the OnlyOffice page count and the
    hymnal setting (decision 4, with its order of precedence) on 2026-12-17; decision 2 is
    this plan's own and is worth a look at review.
  - Task 14 (the hymnal index) starts by reading hymnary.org's terms. It is last, and the
    command works without it. A person must read the terms and `robots.txt` and save a real
    listing page from the browser; an unattended run that cannot read the pages writes
    "terms not checked (<date>)" in the docstring and reports DONE_WITH_CONCERNS. The
    parser was written from a description of the table, never run against a real page, so
    the saved-page check in "After the last task" is pending until that page exists.
  - Task 13 includes the spec edits of review finding 34 (the spec contradicted itself in
    about ten places, listed in that task's steps), and the new spec text for decisions 5,
    8, 9, 10, 11 and 12.
  - "After the last task" needs the user's service folder path for the real-service check;
    the scheduled run makes its own scratch copy and does that check itself. If the path is
    unknown, the check stays pending here.
