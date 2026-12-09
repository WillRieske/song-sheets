# Song Sheets Importers Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Spec:** `2026-11-21-song-sheet-tooling-design.md`

**Goal:** Build the `importers` package: read a house chart (numbers or letters), a loosely
formatted Word chart, a lyrics sheet (slide or congregation) and a chords-over-words text
file, each into a song source (`chordpro.Song`) with notes on what was guessed, changed or
left out. This is the library half of the spec's build-order step 3 (section 11).

**Architecture:** A subpackage, `songsheets.importers`, in an import layer above
`chordpro`, `placement` and `docx_io`. Every input becomes a list of `SourceLine`s holding
the horizontal position of each character (millipoints measured with `metrics` for Word,
columns for text). `classify` says what each line is, `marks` puts chords and cues on the
letters of the lyric under them, `chart` and `lyrics_sheet` assemble sections, and the
package's entry points (`import_file`, `import_word`, `import_text`) pick the reader. Small
pure modules do the rest: `names` (keys in a chart's file name), `labels`, `ccli`, `header`
(the road map line), `lyric` (cleaning words) and `words` (joining a chords file to a lyrics
sheet). The package reads files only; it never writes one.

**Tech Stack:** Python 3.12 standard library only, `uv`, pytest, ruff, mypy (strict),
import-linter. No new dependency.

## Summary

The toolkit keeps one ChordPro song source per song. This plan builds the code that makes a
song source from a file the user already has: a Word chord chart in the house format, an
older or loosely spaced Word chart, a lyrics sheet, or a text file with chords typed over the
words. The result is a `Song` in memory plus a list of notes ("guessed: the key is a guess:
the file name gives a capo"). Writing the `.cho` file, the `sheets import` command, the round
trip (import, build again, compare) and the catalog conversion come in later plans, because
they need `files`, `compose` and `render`.

## Key terms

| Term | Meaning here |
|---|---|
| **Song source** | A `chordpro.Song`; written to disk later as `<folder name>.cho`. |
| **House chart** | A Word chart in the rules document's format: bold chord lines, regular lyrics, italic cues. Read by its formatting. |
| **Loose chart** | A Word chart without that formatting (chords not bold, labels not bold). Read by content. |
| **Text chart** | A chords-over-words `.txt` file typed in a fixed-width font. Read by content, one column per character. |
| **Reference key** | The `{key}` of the source: the key the letter chords are written in. A numbers chart is converted to letters in it. |
| **Note** | One thing the import guessed, changed or left out, named by place (label, line number), never by its words. |
| **Spelling** | Whether a chart's chords are numbers or letters, and the reference key used to turn numbers into letters. |
| **Tail** | Chords, bars and cues past the last word of a lyric line; the source keeps their distance in whole spaces (`lorem  [A] [E] \| [D]`). |

## Global Constraints

- **Python 3.12** through `uv`. **No runtime dependencies**: `importers` imports only the
  standard library and the six core modules (`profile`, `metrics`, `chords`, `chordpro`,
  `placement`, `docx_io`). Task 1 adds it to the import-linter layers, above the `chordpro` entry;
  the fitness test `tests/fitness/test_pure_imports.py` then checks every file of the
  package for standard-library-only imports and no dynamic imports.
- **Assume only what is on `main`** (the foundation plan's code). Nothing here needs another
  wave-1 piece; see "Dependencies on sibling plans" for what later pieces need from this one.
- **Running tests.** Every command that runs tests is written
  `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <test files> -q --no-testmon`
  (an unwrapped pytest command is blocked by a hook). testmon is on by default (`addopts` in
  `pyproject.toml`) and can deselect a task's new tests, so every pytest command in this plan
  ends `-q --no-testmon`. Inside a task, run only that task's test files; the whole suite runs
  once, in "After the last task". `ruff`, `mypy` and `lint-imports` need no wrapper.
- **Widths are integers in millipoints** (thousandths of a point); no floating-point number
  takes part in a position comparison (spec section 5, rule 2).
- **No song words and no Scripture text** in any file: code, tests, commit messages. Tests use
  Lorem Ipsum only, and the four Lorem samples already in `tests/fixtures`. Never open
  `prototype/build_songs.py` or `prototype/build_hosanna.py`. No personal names or paths:
  write `<Songs folder>` for the user's Songs folder.
- **Rule 7.1 in every message.** A `Note` or `SongImportError` names a place (section label,
  line number) and may name chord names, keys and structural words; it never quotes the
  file's words. License numbers are never printed (spec 7.1a).
- **Non-ASCII characters are written with `chr()`** in code and tests (`chr(0xB0)` for the
  degree sign, `chr(0xA9)` for the copyright sign), as the foundation code does, so no file
  depends on an editor's encoding.
- **Unit test style** is the one in `~/.claude/development-methodology.md`: a docstring
  `When ..., <function> should ....` and a `Function under test:` line, one
  `class Test<FunctionName>:` per function under test, `# Arrange` / `# Act` / `# Assert`,
  value-only variants as one parametrized test.
- **Commits**: conventional commits, `git add` and `git commit` in separate commands, no
  attribution lines, US spelling. After each commit, check it landed with
  `git log --oneline -1`.
- **Shared files may conflict with sibling plans.** Six other wave-1 plans (`files`,
  `render`, `compose`, `service`, `paragraphs`, the rule checker) may run in parallel
  worktrees. This plan's edits to shared files are each one small step: the import-linter
  `layers` list in `pyproject.toml` and the module set in `tests/fitness/test_pure_imports.py`
  (Task 1), and one new function in `src/songsheets/chords.py` (Task 2; no sibling plan edits
  `chords.py`). On a merge conflict there, keep every sibling's module and follow "The
  wave-1 import layers" (above "File Structure"), which all seven plans share. `importers`
  imports only the six core modules, so it shares the entry
  `"songsheets.check | songsheets.importers | songsheets.notes | songsheets.service"` with
  the other modules that do, below `compose` and the command modules (which may import it)
  and above the `chordpro` entry. Its `TestAllowedInternal` row lists every module in the
  entries below its own, and the rows of `compose`, `commands` and `cli`, when present, get
  `"importers"` (Task 1, Steps 5 and 6 say how).

## Scope

In this plan (spec section 4.1, the `importers` row of 4.2, the one-file reading rules of
4.5, decisions D20 and D25, and the rows of 12.3 that read one file):

- House charts in numbers or letters; loose Word charts; chords-over-words text files; slide
  and congregation lyrics sheets (told apart by content, spec 4.3, as decision D25's build
  comparison will also need).
- The reference key: from the `Key:` line or the file name; a minor key to its relative
  major; a capo name as a noted guess; a numbers chart's key given by the caller, else C
  (decision D20); a filled-in `Key:` on a numbers chart ignored and noted.
- Key changes (`modulate to A`) as a second `{key}`; labels in the house spelling; label cues;
  CCLI line shapes; road map, tempo and `Key:`; chord-line, lyric-line and pointing cues;
  repeat braces; intro sections and intro notes; spaced hyphens; lead-in chords; chords past
  the words; `C°` and `Co7`; what a Word file holds that a source cannot (counted).
- `merge_words` (the `--words` case) and `lines_divided_by` (packed lines a lyrics sheet
  divides), as library functions.

Not in this plan:

- The `sheets import` command and writing the `.cho` file (needs `files`); the round trip
  (needs `compose` and `render`); the catalog conversion (`sheets catalog`): choosing which
  file of a folder to read, choosing the plain keyed chart whose key a numbers chart takes,
  variants, arrangements, version subfolders and the report; converting an old `.doc` with
  LibreOffice (`import_file` refuses a `.doc` and says to convert a copy first).

## Dependencies on sibling plans

None of this plan's tasks waits for a sibling. Later pieces use it through these interfaces:

| Later piece | Uses |
|---|---|
| `sheets import` (build-order step 3, after `files`) | `import_file(path, ImportOptions(ccli_license=profile.ccli_license()))`, `merge_words`, `lines_divided_by`, `Imported.notes`, `Imported.left_behind`; it writes `chordpro.write(imported.song)` through `files` |
| `sheets catalog` (step 4) | the same, plus `read_chart_name` (keys, capo, note, `plain`) to pick the reference key of a numbers chart and to pass over large print and partial charts |
| `compose` | reads what the importer writes. Two source forms here are new and must be read the same way by `compose`: chords, bars and cues after the last word are the lyric's trailing spaces with marks and `\|` characters in them (`Lorem ipsum  [A] [E] \| [D]`, spec 5 rule 3 and D28; the `compose` plan's decision 2 reads them so), and a bar line over the words is an annotation, `[*\|]`. The `compose` plan as written prints every annotation inside the words as a bold italic 11 pt cue, so `[*\|]` would print as a cue, not a bar (its open question 4, and open question 4 here); the answer settles both plans |
| `sheets build` (for `compose`'s `FolderChart`) | `compose` takes the folder's charts as `FolderChart(name, labels)`. This plan defines no `FolderChart` and never imports `compose`: `sheets build` builds each one from the chart's file name and the section labels of `import_file(...).song` |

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
| `pyproject.toml` | import-linter: `songsheets.importers` gets a layer entry above the `chordpro` entry (shared) | 1 |
| `tests/fitness/test_pure_imports.py` | the module set and the `TestAllowedInternal` rows now include `importers` (shared) | 1 |
| `src/songsheets/importers/__init__.py` | the package; its entry points come in Task 13 | 1, 13 |
| `src/songsheets/importers/result.py` | `Imported`, `ImportOptions`, `Note`, `NoteKind`, `NoteList`, `SourceKind`, `SongImportError`, `checked_song` | 1 |
| `src/songsheets/chords.py` | one new public function, `relative_major` (shared) | 2 |
| `src/songsheets/importers/names.py` | keys, capo and note in a chart's file name; `major_key` | 2 |
| `src/songsheets/importers/labels.py` | label kind and house spelling; cue split; loose label lines | 3 |
| `src/songsheets/importers/ccli.py` | the CCLI line's parts | 4 |
| `src/songsheets/importers/header.py` | road map, tempo and `Key:` | 5 |
| `src/songsheets/importers/lyric.py` | spaced hyphens, spaces, apostrophes, with an index map | 6 |
| `src/songsheets/importers/lines.py` | `SourceLine`: text, per-character positions and styles, from Word or text | 7 |
| `src/songsheets/importers/marks.py` | chords and cues onto letters; chord-only lines; note text | 8 |
| `src/songsheets/importers/classify.py` | blank, label, chords, lyric, note or CCLI line; house or loose | 9 |
| `tests/chart_helpers.py` | builds house-format Word charts in code (Lorem Ipsum) | 9 |
| `src/songsheets/importers/chart.py` | a chart's header, sections, reference key, key change and CCLI line | 10 |
| `src/songsheets/importers/lyrics_sheet.py` | slide and congregation lyrics sheets | 11 |
| `src/songsheets/importers/words.py` | `merge_words`, `lines_divided_by` | 12 |
| `tests/unit/test_importers_*.py`, `tests/unit/test_chords_relative_major.py`, `tests/unit/test_importers.py` | one test file per module | 1 to 13 |

How the parts fit:

```text
import_file(path)        .docx -> docx_io.read_docx -> import_word     .txt -> import_text
  word_lines / text_lines -> SourceLine (text, xs, styles)
  is_house_chart / has_chord_lines -> read_chart(house=...) or read_lyrics_sheet
    classify -> Role per line
    chart: header (title, authors, HeaderLine), body (labels, notes, pairs), CcliLine
      marks.pair_line(chord line, lyric line) -> chordpro.Line with ChordMarks
    checked_song -> chordpro.write then read gives the same Song
  -> Imported(song, kind, numbers, key_origin, notes, left_behind)
```

---

### Task 1: The `importers` package, its result types and its import layer

Creates the package and what every reader gives back. A `Note` names a place and says why it
was made; `checked_song` makes sure every song an import returns writes as ChordPro and reads
back the same, so no later command writes a source that `chordpro.read` would refuse.

**Files:**

- Create: `src/songsheets/importers/__init__.py`, `src/songsheets/importers/result.py`
- Test: `tests/unit/test_importers_result.py` (create)
- Modify (shared, may conflict with sibling plans): `pyproject.toml` (the import-linter
  `layers` list), `tests/fitness/test_pure_imports.py` (two module sets)

**Interfaces:**

- Consumes: `songsheets.chordpro.Song`, `read`, `write`, `ChordProError`.
- Produces (`songsheets.importers.result`):
  - `class SongImportError(ValueError)`
  - `class NoteKind(enum.Enum)`: `GUESSED`, `CHANGED`, `LEFT_OUT`
  - `@dataclass(frozen=True) class Note: kind: NoteKind; text: str` (`str(note)` is
    `"<kind>: <text>"`)
  - `class SourceKind(enum.Enum)`: `HOUSE_CHART`, `LOOSE_CHART`, `TEXT_CHART`,
    `SLIDE_SHEET`, `CONGREGATION_SHEET`
  - `@dataclass(frozen=True) class Imported: song: Song; kind: SourceKind; numbers: bool = False; key_origin: str | None = None; notes: tuple[Note, ...] = (); left_behind: dict[str, int] = {}`
  - `@dataclass(frozen=True) class ImportOptions: numbers_key: str | None = None; ccli_license: str | None = None`
  - `class NoteList` with `guessed(text)`, `changed(text)`, `left_out(text)`, `all() -> tuple[Note, ...]`
  - `def checked_song(song: Song) -> Song` (raises `SongImportError`)

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_importers_result.py`:

```python
"""Unit tests for :mod:`songsheets.importers.result`."""

import pytest

from songsheets.chordpro import Line, LineKind, Section, SectionKind, Song
from songsheets.importers.result import Note, NoteKind, NoteList, SongImportError, checked_song


class TestNote:
    """Tests of :class:`songsheets.importers.result.Note`."""

    def test_prints_its_kind_first(self) -> None:
        """When a note is printed, it should start with its kind.

        Function under test: :meth:`songsheets.importers.result.Note.__str__`
        """
        # Arrange
        note = Note(NoteKind.LEFT_OUT, "line 4: CCLI line not read")

        # Act
        text = str(note)

        # Assert
        assert text == "left out: line 4: CCLI line not read"


class TestNoteList:
    """Tests of :class:`songsheets.importers.result.NoteList`."""

    def test_keeps_notes_in_the_order_made(self) -> None:
        """When notes of each kind are added, all should give them back in that order.

        Function under test: :meth:`songsheets.importers.result.NoteList.all`
        """
        # Arrange
        notes = NoteList()

        # Act
        notes.changed("one")
        notes.guessed("two")
        notes.left_out("three")

        # Assert
        assert notes.all() == (
            Note(NoteKind.CHANGED, "one"),
            Note(NoteKind.GUESSED, "two"),
            Note(NoteKind.LEFT_OUT, "three"),
        )


class TestCheckedSong:
    """Tests of :func:`songsheets.importers.result.checked_song`."""

    def test_a_song_that_writes_and_reads_back_is_returned(self) -> None:
        """When a song writes and reads back the same, checked_song should return it.

        Function under test: :func:`songsheets.importers.result.checked_song`
        """
        # Arrange
        song = Song(
            title="Lorem",
            key="G",
            body=(Section(SectionKind.VERSE, "Verse 1", (Line(LineKind.LYRIC, "Lorem"),)),),
        )

        # Act
        found = checked_song(song)

        # Assert
        assert found is song

    def test_a_song_chordpro_refuses_is_an_import_error(self) -> None:
        """When chordpro.write refuses the song, checked_song should raise SongImportError.

        Function under test: :func:`songsheets.importers.result.checked_song`
        """
        # Arrange
        song = Song(title="Lorem {ipsum}")

        # Act & Assert
        with pytest.raises(SongImportError, match="could not be written"):
            checked_song(song)
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_result.py -q --no-testmon
```

Expected: a collection error, `ModuleNotFoundError: No module named 'songsheets.importers'`.

- [x] **Step 3: Write the package and `result.py`**

Create `src/songsheets/importers/__init__.py` (Task 13 adds the entry points):

```python
"""Import a house chart, a loose Word chart, a lyrics sheet or a chords-over-words text file."""
```

Create `src/songsheets/importers/result.py`:

```python
"""What an import gives back: the song, the kind of file it came from, and what it noticed.

Every note names a place by section label and line number and never quotes the file's words
(spec section 7.1): the words are the user's, and a note may be printed.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field

from songsheets.chordpro import ChordProError, Song, read, write


class SongImportError(ValueError):
    """A file that cannot be imported. The message names the place, never the words there."""


class NoteKind(enum.Enum):
    """Why a note was made."""

    GUESSED = "guessed"
    CHANGED = "changed"
    LEFT_OUT = "left out"


@dataclass(frozen=True)
class Note:
    """One thing the import guessed, changed or left out."""

    kind: NoteKind
    text: str

    def __str__(self) -> str:
        """Return the note as printed: ``guessed: Verse 1, line 4: ...``."""
        return f"{self.kind.value}: {self.text}"


class SourceKind(enum.Enum):
    """The kind of file a song source was read from."""

    HOUSE_CHART = "house chart"
    LOOSE_CHART = "loosely formatted Word chart"
    TEXT_CHART = "chords-over-words text"
    SLIDE_SHEET = "slide lyrics sheet"
    CONGREGATION_SHEET = "congregation lyrics sheet"


@dataclass(frozen=True)
class Imported:
    """A song source read from one file.

    ``numbers`` says the chart was written in numbers. ``key_origin`` says where ``{key}``
    came from (``None`` for a words-only source). ``left_behind`` counts what the Word file
    held that a song source cannot (pictures, comments, highlights: ``docx_io`` keys).
    """

    song: Song
    kind: SourceKind
    numbers: bool = False
    key_origin: str | None = None
    notes: tuple[Note, ...] = ()
    left_behind: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class ImportOptions:
    """What the caller knows that the file does not say.

    ``numbers_key`` is the reference key for a numbers chart (decision D20: the key of the
    folder's most recently saved plain keyed chart); ``None`` gives C. ``ccli_license`` is the
    church's license number, to report a CCLI line that names another; ``None`` skips that.
    """

    numbers_key: str | None = None
    ccli_license: str | None = None


class NoteList:
    """Collects notes in the order they are made."""

    def __init__(self) -> None:
        """Start with no notes."""
        self._notes: list[Note] = []

    def guessed(self, text: str) -> None:
        """Note something the import guessed."""
        self._notes.append(Note(NoteKind.GUESSED, text))

    def changed(self, text: str) -> None:
        """Note something the import wrote differently from the file."""
        self._notes.append(Note(NoteKind.CHANGED, text))

    def left_out(self, text: str) -> None:
        """Note something the import did not carry into the song source."""
        self._notes.append(Note(NoteKind.LEFT_OUT, text))

    def all(self) -> tuple[Note, ...]:
        """Return every note so far."""
        return tuple(self._notes)


def checked_song(song: Song) -> Song:
    """Return ``song`` once it writes as ChordPro and reads back the same.

    Raises:
        SongImportError: ``chordpro.write`` refuses the song, or it reads back changed.

    """
    try:
        again = read(write(song))
    except ChordProError as error:
        raise SongImportError(f"the song source could not be written: {error}") from error
    if again != song:
        raise SongImportError("the song source would not read back as written")
    return song
```

- [x] **Step 4: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_result.py -q --no-testmon
uv run ruff check src/songsheets/importers tests/unit/test_importers_result.py
uv run ruff format --check src/songsheets/importers tests/unit/test_importers_result.py
uv run mypy
```

Expected: `4 passed`; ruff `All checks passed!` and the files already formatted; mypy
`Success`. (mypy may also pass before Step 5: it does not read the import-linter contract.)

- [x] **Step 5: Add `importers` to the import layers (shared file: `pyproject.toml`)**

This is the only change to `pyproject.toml` in this plan. It may conflict with sibling plans
that add modules to the same list; keep every sibling's module when merging. In the
`[[tool.importlinter.contracts]]` block named "The pure modules form layers and never import
upward", put `songsheets.importers` in the entry "The wave-1 import layers" gives it,
`"songsheets.check | songsheets.importers | songsheets.notes | songsheets.service"`:

- **No module of that entry is on the branch (as on `main`).** Add
  `"songsheets.importers",` as a new entry directly above the `chordpro` entry (and below
  `compose` and the command modules, if they are there). On `main` the list reads:

  ```toml
  layers = [
      "songsheets.importers",
      "songsheets.chordpro | songsheets.placement | songsheets.docx_io",
      "songsheets.chords",
      "songsheets.metrics",
      "songsheets.profile",
  ]
  ```

- **A sibling already made that entry** (it holds `songsheets.check`, `songsheets.notes` or
  `songsheets.service`). Add `songsheets.importers` to it, after `songsheets.check` and
  before `songsheets.notes` and `songsheets.service`, for example
  `"songsheets.importers | songsheets.notes",`. A separate entry would let one of them
  import the other, and one of the two `TestAllowedInternal` rows would then be wrong.

Never add `importers` to the `chordpro` entry (it imports those modules), to the `compose`
entry, or above the command modules. If a sibling merged later makes its own entry for
`check`, `notes` or `service`, join the two into one entry the same way.

- [x] **Step 6: Add `importers` to the fitness test's module sets (shared file)**

In `tests/fitness/test_pure_imports.py`, `TestLoadRules`, replace the test
`test_the_real_rules_are_the_six_modules_and_the_placement_pair`'s docstring first line (the
wording every wave-1 plan uses; leave the test's name as it is) and its first assertion
(keeping any name a sibling added, in the canonical order, where `"importers"` comes after
`"check"` and before `"notes"`):

```python
    def test_the_real_rules_are_the_six_modules_and_the_placement_pair(self) -> None:
        """When the real pyproject.toml is read, LAYERS should hold every module.

        Rule under test: one source of truth for the layer order, with placement never
        importing metrics.
        """
        # Arrange & Act
        names = {name for layer in LAYERS for name in layer}

        # Assert
        assert names == {
            "profile",
            "metrics",
            "chords",
            "chordpro",
            "placement",
            "docx_io",
            "importers",
        }
        assert {"placement": frozenset({"metrics"})} == NEVER_IMPORTS
```

In `TestAllowedInternal.test_each_module_may_import_the_lower_layers`, add one row after the
`docx_io` row:

```python
            ("importers", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io"}),
```

Place it after the `check` row and before the `notes` and `service` rows, if those are
there. On a conflict with a sibling plan that added its own module to these sets, keep both
modules, and keep the rows as "The wave-1 import layers" gives them, less the modules not on
the branch:

- The `importers` row lists every module in the entries below `importers`'s entry: the six
  core modules on `main`, plus `files` and `render` when they are on the branch (they join
  the `chordpro` entry). A module in `importers`'s own entry (`check`, `notes`, `service`) is
  never in its row.
- The rows of `compose`, `commands` and `cli`, when present, get `"importers"`, after
  `"check"` and before `"notes"`. A module that shares `importers`'s entry does not.

Write a changed row on one line, then run
`uv run ruff format tests/fitness/test_pure_imports.py`.

- [x] **Step 7: Run the import checks and the fitness tests**

```bash
uv run lint-imports
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness/test_pure_imports.py -q --no-testmon
```

Expected: `Contracts: 2 kept, 0 broken.`; every fitness test passes, with
`importers/__init__.py` and `importers/result.py` now checked for standard-library-only
imports.

- [x] **Step 8: Commit**

```bash
git add src/songsheets/importers/__init__.py src/songsheets/importers/result.py tests/unit/test_importers_result.py pyproject.toml tests/fitness/test_pure_imports.py
```

```bash
git commit -m "feat(importers): add the importers package, its result types and import layer"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`fa4dae2`):** diverged — `checked_song` no longer prints the underlying `ChordProError` text: it names the failing header field, or the section and line, and the kind of character, never a word; `ImportOptions.ccli_license` is `field(repr=False)`; new `withhold_license` drops and notes a title, composer or copyright holding the church's license number; reason: deep review part A Important 1 (`25bb328`), Important 3 and Important 2 backstop (`2cc969a`). Later, `place_of` is the one place helper (a house label in full, an unknown one never printed: "line N", or "section K, line N"), `checked_song`'s errors use it, and `parenthesize_header`, `has_brackets` and `parenthesized` write brackets and braces as parentheses with one CHANGED note per field or line; reason: deep review part B Important 5 and part A's brackets finding, the user's decisions of 2026-12-09 (`b4ce172`, `b49161e`).

### Task 2: Keys in a chart's file name, and the relative major of a minor key

Spec section 4.5 (the reference key) and 12.3 (plain-chart names, names with a note, minor
names). A chart named `Lorem - Bm.docx` has the reference key D; `Lorem - Bb (C capo 3)`
names two keys and a capo; `Lorem - D,E` a key change. `chords` already knows the relative
major of a minor tonic (`_relative_major`), but only privately: this task makes it public in
one small, separate step, because `chords.py` is shared with sibling plans.

**Files:**

- Modify: `src/songsheets/chords.py` (shared; add `relative_major` above `_relative_major`)
- Create: `src/songsheets/importers/names.py`
- Test: `tests/unit/test_chords_relative_major.py`, `tests/unit/test_importers_names.py`
  (create both; the first is a file of its own so `tests/unit/test_chords.py` is not touched)

**Interfaces:**

- Consumes: `songsheets.chords.check_key`, `ChordError`, `_relative_major`.
- Produces:
  - `songsheets.chords.relative_major(key: str) -> str` (`"Bm"` gives `"D"`; raises
    `ChordError` for a key that is not a letter note followed by `m`)
  - `songsheets.importers.names.ChartName(keys: tuple[str, ...], numbers: bool, capo: int | None, note: str | None)`
    with the property `plain -> bool`
  - `read_chart_name(file_name: str) -> ChartName | None`
  - `major_key(written: str) -> tuple[str, bool]` (the major key, and whether `written`
    was minor; raises `ChordError`)

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_chords_relative_major.py`:

```python
"""Unit tests for :func:`songsheets.chords.relative_major` (spec section 4.1, minor keys)."""

import pytest

from songsheets.chords import ChordError, relative_major


class TestRelativeMajor:
    """Tests of :func:`songsheets.chords.relative_major`."""

    @pytest.mark.parametrize(
        ("minor", "expected"),
        [("Bm", "D"), ("F#m", "A"), ("Bbm", "Db"), ("Em", "G"), ("G#m", "B"), ("Am", "C")],
    )
    def test_names_the_relative_major(self, minor: str, expected: str) -> None:
        """When given a minor key, relative_major should name the major key a third above.

        Function under test: :func:`songsheets.chords.relative_major`
        """
        # Arrange & Act
        found = relative_major(minor)

        # Assert
        assert found == expected

    @pytest.mark.parametrize("key", ["G", "Hm", "m", "Bmaj"])
    def test_rejects_a_key_that_is_not_minor(self, key: str) -> None:
        """When given a key that is not a minor key, relative_major should raise.

        Function under test: :func:`songsheets.chords.relative_major`
        """
        # Arrange & Act & Assert
        with pytest.raises(ChordError, match="not a minor key"):
            relative_major(key)
```

Create `tests/unit/test_importers_names.py`:

```python
"""Unit tests for :mod:`songsheets.importers.names` (spec sections 4.5 and 12.3)."""

import pytest

from songsheets.chords import ChordError
from songsheets.importers.names import ChartName, major_key, read_chart_name


class TestReadChartName:
    """Tests of :func:`songsheets.importers.names.read_chart_name`."""

    @pytest.mark.parametrize(
        ("file_name", "keys", "numbers"),
        [
            ("Lorem Ipsum - #.docx", (), True),
            ("Lorem Ipsum - G.docx", ("G",), False),
            ("Lorem Ipsum - Bb.DOCX", ("Bb",), False),
            ("Lorem Ipsum - F#.Docx", ("F#",), False),
            ("Lorem Ipsum - D,E.docx", ("D", "E"), False),
            ("Lorem Ipsum - Bm.doc", ("Bm",), False),
            ("Lorem - Ipsum - G.txt", ("G",), False),
        ],
    )
    def test_a_plain_name_gives_its_keys(
        self, file_name: str, keys: tuple[str, ...], numbers: bool
    ) -> None:
        """When a chart's name is plain, read_chart_name should give its keys and no note.

        Function under test: :func:`songsheets.importers.names.read_chart_name`
        """
        # Arrange & Act
        name = read_chart_name(file_name)

        # Assert
        assert name == ChartName(keys=keys, numbers=numbers, capo=None, note=None)
        assert name.plain

    @pytest.mark.parametrize(
        ("file_name", "expected"),
        [
            ("Lorem - C alt. 2.docx", ChartName(("C",), False, None, "alt. 2")),
            ("Lorem - C compact.docx", ChartName(("C",), False, None, "compact")),
            ("Lorem - # chorus only.docx", ChartName((), True, None, "chorus only")),
            ("Lorem - G short.docx", ChartName(("G",), False, None, "short")),
            ("Lorem - G altered.docx", ChartName(("G",), False, None, "altered")),
            ("Lorem - G (no bridge).docx", ChartName(("G",), False, None, "no bridge")),
            ("Lorem - Bb (C capo 3).docx", ChartName(("Bb", "C"), False, 3, "C capo 3")),
            ("Lorem - D capo 3.docx", ChartName(("D",), False, 3, "capo 3")),
            ("Lorem - G (large print).docx", ChartName(("G",), False, None, "large print")),
            ("Lorem - C chords.txt", ChartName(("C",), False, None, "chords")),
        ],
    )
    def test_a_name_with_a_note_is_not_plain(self, file_name: str, expected: ChartName) -> None:
        """When a chart's name has a note, read_chart_name should keep it and not call it plain.

        Function under test: :func:`songsheets.importers.names.read_chart_name`
        """
        # Arrange & Act
        name = read_chart_name(file_name)

        # Assert
        assert name == expected
        assert not name.plain

    @pytest.mark.parametrize(
        "file_name",
        [
            "Lorem Ipsum.docx",
            "Lorem - lyrics.docx",
            "Lorem - PPT lyrics.docx",
            "Lorem - Gaudium.docx",
        ],
    )
    def test_a_name_with_no_key_gives_none(self, file_name: str) -> None:
        """When a file's name gives no key and no ``#``, read_chart_name should return None.

        Function under test: :func:`songsheets.importers.names.read_chart_name`
        """
        # Arrange & Act
        name = read_chart_name(file_name)

        # Assert
        assert name is None


class TestMajorKey:
    """Tests of :func:`songsheets.importers.names.major_key`."""

    @pytest.mark.parametrize(
        ("written", "expected"),
        [("G", ("G", False)), ("Bb", ("Bb", False)), ("Bm", ("D", True)), ("F#m", ("A", True))],
    )
    def test_gives_the_major_key(self, written: str, expected: tuple[str, bool]) -> None:
        """When given a written key, major_key should give its major key and say if it was minor.

        Function under test: :func:`songsheets.importers.names.major_key`
        """
        # Arrange & Act
        found = major_key(written)

        # Assert
        assert found == expected

    def test_rejects_a_key_the_chords_module_does_not_accept(self) -> None:
        """When given a key spelled another way (``C#``), major_key should raise.

        Function under test: :func:`songsheets.importers.names.major_key`
        """
        # Arrange & Act & Assert
        with pytest.raises(ChordError, match="Db"):
            major_key("C#")
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_chords_relative_major.py tests/unit/test_importers_names.py -q --no-testmon
```

Expected: two collection errors, `ImportError: cannot import name 'relative_major' from
'songsheets.chords'` and `ModuleNotFoundError: No module named 'songsheets.importers.names'`.

- [x] **Step 3: Add `relative_major` to `chords` (shared file)**

In `src/songsheets/chords.py`, insert this function directly above
`def _relative_major(tonic: str) -> str:` and change nothing else:

```python
def relative_major(key: str) -> str:
    """Return the relative major of a minor key such as ``Bm``, as one of :data:`KEYS` (``D``).

    Raises:
        ChordError: ``key`` is not a letter note followed by ``m``.

    """
    tonic = key[:-1]
    if not key.endswith("m") or _LETTER_NOTE.fullmatch(tonic) is None:
        raise ChordError(f"{key!r} is not a minor key")
    return _relative_major(tonic)
```

- [x] **Step 4: Write `names.py`**

Create `src/songsheets/importers/names.py`:

```python
"""What a chart's file name says: its keys, a capo, and any variant note (spec section 4.5).

A chart is named ``<Song> - <keys><note>``: ``Lorem - #.docx`` (numbers), ``Lorem - G.docx``,
``Lorem - D,E.docx`` (a key change), ``Lorem - Bb (C capo 3).docx`` or
``Lorem - G (large print).docx``. Only the text after the last `` - `` is read.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePath

from songsheets.chords import check_key, relative_major

_KEY = r"[A-G][#b]?m?"
_TAIL = re.compile(rf"(?P<keys>#|{_KEY}(?:,{_KEY})*)(?=$|[\s(])(?P<rest>.*)")
_CAPO = re.compile(rf"(?:(?P<shape>{_KEY})\s+)?capo\s+(?P<fret>\d+)", re.IGNORECASE)


@dataclass(frozen=True)
class ChartName:
    """The parts of a chart's file name.

    ``keys`` holds each key as written (``("D", "E")``, ``("Bm",)``), and for a capo name the
    key the chords may be written in as well (``("Bb", "C")`` for ``Bb (C capo 3)``). ``note``
    is the text after the keys, without its outer parentheses, or ``None``.
    """

    keys: tuple[str, ...]
    numbers: bool
    capo: int | None
    note: str | None

    @property
    def plain(self) -> bool:
        """Whether the name is just ``- #``, ``- <key>`` or ``- <key>,<key>``, with no note."""
        return self.note is None


def read_chart_name(file_name: str) -> ChartName | None:
    """Return what ``file_name`` says about the chart, or ``None`` when it names no key or ``#``.

    The file type is ignored, in any letter case.
    """
    stem = PurePath(file_name).stem
    head, separator, tail = stem.rpartition(" - ")
    if not separator or not head:
        return None
    match = _TAIL.fullmatch(tail.strip())
    if match is None:
        return None
    rest = match["rest"].strip()
    note = rest[1:-1].strip() if rest.startswith("(") and rest.endswith(")") else rest
    numbers = match["keys"] == "#"
    keys: tuple[str, ...] = () if numbers else tuple(match["keys"].split(","))
    capo = _CAPO.search(rest)
    if capo is not None and capo["shape"] and capo["shape"] not in keys:
        keys = (*keys, capo["shape"])
    return ChartName(
        keys=keys,
        numbers=numbers,
        capo=int(capo["fret"]) if capo is not None else None,
        note=note or None,
    )


def major_key(written: str) -> tuple[str, bool]:
    """Return the major key a written key stands for, and whether it was a minor key.

    ``Bm`` gives ``("D", True)``: a song source names the relative major (spec section 4.1).

    Raises:
        ChordError: ``written`` is not a key the ``chords`` module accepts.

    """
    if written.endswith("m") and len(written) > 1:
        return relative_major(written), True
    return check_key(written), False
```

- [x] **Step 5: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_chords_relative_major.py tests/unit/test_importers_names.py tests/unit/test_chords.py -q --no-testmon
uv run ruff check src/songsheets tests/unit/test_chords_relative_major.py tests/unit/test_importers_names.py
uv run ruff format --check src/songsheets tests/unit
uv run mypy
uv run lint-imports
```

Expected: every test passes (`36` in the two new files, plus `test_chords.py` unchanged);
ruff, mypy and lint-imports clean.

- [x] **Step 6: Commit**

```bash
git add src/songsheets/chords.py src/songsheets/importers/names.py tests/unit/test_chords_relative_major.py tests/unit/test_importers_names.py
```

```bash
git commit -m "feat(importers): read keys, capo and note from a chart's file name"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`743ba6f`):** diverged — `_CAPO` reads the key before `capo` only as a whole, capitalized key (`(?<!\w)(?-i:...)`), with tests for `G (add capo 3)` and `G (a capo 2)`; reason: plan code misread a note as a key; coordinator ruling. Later, `same_key` compares keys by major key, so `F#` and `Gb`, or `Bm` and `D`, are no clash; the tail reads `G, A` (a space after the comma), `capo3`, several parenthesized notes joined with a semicolon and an en or em dash before the keys; reason: deep review part A Minor 1 (`be9421c`) and Minor 5 (`af76149`).

### Task 3: Section labels: kind, house spelling and cue

Spec section 4.1 ("Which kind a label is") and 12.3 (the label-lines row, the label-with-cue
row). A label's kind comes from its first word; a known first word is written in the rules
document's spelling, taken from `profile.LABELS`, plus `End` for `Ending`. The number, a
trailing `*` and a note in parentheses are kept. An unknown first word (`Turn`) is kept as
written and makes a verse-kind section; the chart reader notes it. `looks_like_label` is for
loose charts and text files, which have no bold to tell a label from a lyric.

**Files:**

- Create: `src/songsheets/importers/labels.py`
- Test: `tests/unit/test_importers_labels.py` (create)

**Interfaces:**

- Consumes: `songsheets.chordpro.SectionKind`, `songsheets.profile.LABELS`.
- Produces:
  - `@dataclass(frozen=True) class Label: text: str; kind: SectionKind; known: bool; changed: bool`
  - `read_label(written: str) -> Label`
  - `split_cue(text: str) -> tuple[str, str]` (label, cue), split at the first run of two or
    more spaces
  - `looks_like_label(text: str) -> bool`

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_importers_labels.py`:

```python
"""Unit tests for :mod:`songsheets.importers.labels` (spec sections 4.1 and 12.3)."""

import pytest

from songsheets.chordpro import SectionKind
from songsheets.importers.labels import Label, looks_like_label, read_label, split_cue


class TestReadLabel:
    """Tests of :func:`songsheets.importers.labels.read_label`."""

    @pytest.mark.parametrize(
        ("written", "expected"),
        [
            ("Chorus 2", Label("Chorus 2", SectionKind.CHORUS, known=True, changed=False)),
            ("Chorus*", Label("Chorus*", SectionKind.CHORUS, known=True, changed=False)),
            ("Refrain", Label("Refrain", SectionKind.CHORUS, known=True, changed=False)),
            ("Prechorus", Label("Pre-Chorus", SectionKind.VERSE, known=True, changed=True)),
            ("pre-chorus 2", Label("Pre-Chorus 2", SectionKind.VERSE, known=True, changed=True)),
            ("verse 1", Label("Verse 1", SectionKind.VERSE, known=True, changed=True)),
            ("Verse1", Label("Verse 1", SectionKind.VERSE, known=True, changed=True)),
            ("Verse", Label("Verse", SectionKind.VERSE, known=True, changed=False)),
            ("Bridge 2", Label("Bridge 2", SectionKind.BRIDGE, known=True, changed=False)),
            (
                "Interlude 2 (guitar lead)",
                Label("Interlude 2 (guitar lead)", SectionKind.VERSE, known=True, changed=False),
            ),
            ("End:", Label("Ending", SectionKind.VERSE, known=True, changed=True)),
            ("Reading", Label("Reading", SectionKind.READING, known=True, changed=False)),
            ("Turn", Label("Turn", SectionKind.VERSE, known=False, changed=False)),
        ],
    )
    def test_gives_kind_and_house_spelling(self, written: str, expected: Label) -> None:
        """When a chart's label is read, read_label should give its kind and house spelling.

        Function under test: :func:`songsheets.importers.labels.read_label`
        """
        # Arrange & Act
        label = read_label(written)

        # Assert
        assert label == expected


class TestSplitCue:
    """Tests of :func:`songsheets.importers.labels.split_cue`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("Verse 2  lorem solum", ("Verse 2", "lorem solum")),
            ("Chorus   adde lorem, ipsum  dolor", ("Chorus", "adde lorem, ipsum  dolor")),
            ("Bridge", ("Bridge", "")),
            ("  Verse 1 ", ("Verse 1", "")),
        ],
    )
    def test_splits_at_two_spaces(self, text: str, expected: tuple[str, str]) -> None:
        """When a label line holds a cue after two or more spaces, split_cue should split there.

        Function under test: :func:`songsheets.importers.labels.split_cue`
        """
        # Arrange & Act
        found = split_cue(text)

        # Assert
        assert found == expected


class TestLooksLikeLabel:
    """Tests of :func:`songsheets.importers.labels.looks_like_label`."""

    @pytest.mark.parametrize(
        "text",
        ["Verse 1", "CHORUS:", "Chorus 2  lorem solum", "Pre-Chorus", "Bridge (x2)", "Verse*"],
    )
    def test_a_label_line(self, text: str) -> None:
        """When a loose chart's line is a known label, looks_like_label should say so.

        Function under test: :func:`songsheets.importers.labels.looks_like_label`
        """
        assert looks_like_label(text)

    @pytest.mark.parametrize(
        "text", ["Verse lorem ipsum dolor", "Lorem ipsum", "Turn", "Chorus lorem"]
    )
    def test_not_a_label_line(self, text: str) -> None:
        """When a loose chart's line holds words after a label word, it should not be a label.

        Function under test: :func:`songsheets.importers.labels.looks_like_label`
        """
        assert not looks_like_label(text)
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_labels.py -q --no-testmon
```

Expected: a collection error, `ModuleNotFoundError: No module named 'songsheets.importers.labels'`.

- [x] **Step 3: Write the implementation**

Create `src/songsheets/importers/labels.py`:

```python
"""Section labels: which kind of section a label names, and its house spelling (spec 4.1).

The kind comes from the label's first word, ignoring case, digits, a trailing ``*`` and
anything in parentheses: ``Chorus...`` and ``Refrain...`` are a chorus, ``Bridge...`` a
bridge, ``Reading`` a reading, and everything else a verse-kind section. A known first word is
written in the rules document's spelling (``verse 1`` is ``Verse 1``, ``Prechorus`` is
``Pre-Chorus``, ``End:`` is ``Ending``); the number, ``*`` and note after it are kept.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from songsheets.chordpro import SectionKind
from songsheets.profile import LABELS

# The rules document's spellings, keyed by the first word with case and hyphens ignored.
_SPELLINGS: dict[str, str] = {
    re.sub(r"[^a-z]", "", label.casefold()): label.rstrip(" 0123456789") for label in LABELS
}
_SPELLINGS["end"] = "Ending"
_KINDS = {
    "Chorus": SectionKind.CHORUS,
    "Refrain": SectionKind.CHORUS,
    "Bridge": SectionKind.BRIDGE,
    "Reading": SectionKind.READING,
}
_FIRST_WORD = re.compile(r"(?P<word>pre[- ]?chorus|[a-z]+)(?P<rest>.*)", re.IGNORECASE | re.DOTALL)
_LOOSE_LABEL = re.compile(
    r"(?P<word>pre[- ]?chorus|[a-z]+)\s*\d*\*?(?:\s*\([^)]*\))?:?", re.IGNORECASE
)


@dataclass(frozen=True)
class Label:
    """A section label as the song source writes it.

    ``known`` says the first word is one of the rules document's labels. ``changed`` says the
    label is spelled differently from the chart.
    """

    text: str
    kind: SectionKind
    known: bool
    changed: bool


def _spelling(word: str) -> str | None:
    """Return the house spelling of a label's first word, or ``None`` for an unknown word."""
    return _SPELLINGS.get(re.sub(r"[^a-z]", "", word.casefold()))


def read_label(written: str) -> Label:
    """Return the label a chart's label text stands for.

    ``written`` is the label alone, with any cue already split off. A trailing colon is
    dropped (``End:``). A number written straight after a known word gets a space
    (``Verse1`` is ``Verse 1``).
    """
    text = written.strip().removesuffix(":").rstrip()
    match = _FIRST_WORD.match(text)
    spelled = _spelling(match["word"]) if match is not None else None
    if match is None or spelled is None:
        return Label(
            text=text, kind=SectionKind.VERSE, known=False, changed=text != written.strip()
        )
    rest = match["rest"]
    if rest[:1].isdigit():
        rest = " " + rest
    label = spelled + rest
    return Label(
        text=label,
        kind=_KINDS.get(spelled, SectionKind.VERSE),
        known=True,
        changed=label != written.strip(),
    )


def looks_like_label(text: str) -> bool:
    """Return whether a line of a loosely formatted chart is a label line.

    It is when it starts with a known label word, optionally numbered, starred, with a note in
    parentheses or a colon, and anything after that is set off by two or more spaces (a cue).
    """
    label, _ = split_cue(text)
    match = _LOOSE_LABEL.fullmatch(label)
    return match is not None and _spelling(match["word"]) is not None


def split_cue(text: str) -> tuple[str, str]:
    """Split a label line at its first run of two or more spaces: (label, cue)."""
    parts = re.split(r"\s{2,}", text.strip(), maxsplit=1)
    return parts[0], parts[1].strip() if len(parts) > 1 else ""
```

- [x] **Step 4: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_labels.py -q --no-testmon
uv run ruff check src/songsheets/importers/labels.py tests/unit/test_importers_labels.py
uv run ruff format --check src/songsheets/importers/labels.py tests/unit/test_importers_labels.py
uv run mypy
uv run lint-imports
```

Expected: `27 passed`; ruff, mypy and lint-imports clean.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/importers/labels.py tests/unit/test_importers_labels.py
```

```bash
git commit -m "feat(importers): read section labels in the house spelling"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`a052000`):** diverged — `_squashed` is the one key normalization for the spellings table, with a test for an unknown label's changed flag; reason: deep review part A Minor 7 and Minor 8 (`29978a9`). Later, `is_house_label` says whether a label is a known word with at most a number and a `*`, so a line of the song's words that starts with a label word is not printed as one; reason: deep review part B Important 5, the user's decision of 2026-12-09 (open question 1, option C) (`b4ce172`).

### Task 4: The CCLI line

Spec section 4.1 (the CCLI line row) and 12.3 (CCLI rows). The shapes read: `CCLI Song # N`,
then the copyright after the copyright sign or `(c)`, with authors after `w. by` or after a
colon straight after the number, ending in `CCLI License # N`, `CCLI License: #N` or
`CCLI License No. N`. A copyright-only line is read too. Any other shape gives `None`, and
the chart reader notes "CCLI line not read" and keeps nothing from it. The license number is
returned only so the caller can compare it with the church's; it never reaches the source.

**Files:**

- Create: `src/songsheets/importers/ccli.py`
- Test: `tests/unit/test_importers_ccli.py` (create)

**Interfaces:**

- Consumes: nothing from the package.
- Produces:
  - `@dataclass(frozen=True) class CcliLine: ccli: str | None; copyright: str | None; composer: str | None; license: str | None`
  - `read_ccli_line(text: str) -> CcliLine | None`
  - `COPYRIGHT_SIGN = chr(0xA9)`

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_importers_ccli.py`:

```python
"""Unit tests for :mod:`songsheets.importers.ccli` (spec sections 4.1 and 12.3)."""

import pytest

from songsheets.importers.ccli import CcliLine, read_ccli_line

SIGN = chr(0xA9)


class TestReadCcliLine:
    """Tests of :func:`songsheets.importers.ccli.read_ccli_line`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param(
                f"CCLI Song # 0000000 {SIGN} 0000 Lorem Ipsum Publishing CCLI License # 00000",
                CcliLine("0000000", "0000 Lorem Ipsum Publishing", None, "00000"),
                id="house shape",
            ),
            pytest.param(
                f"CCLI Song # 0000000 {SIGN} 0000 Lorem Ipsum CCLI License: #99999",
                CcliLine("0000000", "0000 Lorem Ipsum", None, "99999"),
                id="License: #",
            ),
            pytest.param(
                f"CCLI Song # 0000000 {SIGN} 0000 Lorem Ipsum CCLI License No. 00000",
                CcliLine("0000000", "0000 Lorem Ipsum", None, "00000"),
                id="License No.",
            ),
            pytest.param(
                f"CCLI Song # 0000000 w. by Lorem Ipsum, Dolor Sit {SIGN} 0000 Amet Music "
                "CCLI License # 00000",
                CcliLine("0000000", "0000 Amet Music", "Lorem Ipsum, Dolor Sit", "00000"),
                id="w. by authors",
            ),
            pytest.param(
                f"CCLI Song # 0000000: Lorem Ipsum {SIGN} 0000 Amet Music CCLI License # 00000",
                CcliLine("0000000", "0000 Amet Music", "Lorem Ipsum", "00000"),
                id="authors after a colon",
            ),
            pytest.param(
                f"{SIGN} 0000 Lorem Music - Ipsum Publishing",
                CcliLine(None, "0000 Lorem Music - Ipsum Publishing", None, None),
                id="copyright only, spaced hyphen kept",
            ),
            pytest.param(
                "CCLI Song # 0000000 CCLI License # 00000",
                CcliLine("0000000", None, None, "00000"),
                id="number only",
            ),
            pytest.param(
                "CCLI Song # 0000000   (c) 0000   Lorem   Ipsum",
                CcliLine("0000000", "0000 Lorem Ipsum", None, None),
                id="(c) and runs of spaces",
            ),
        ],
    )
    def test_reads_known_shapes(self, text: str, expected: CcliLine) -> None:
        """When a CCLI line is in a known shape, read_ccli_line should give its parts.

        Function under test: :func:`songsheets.importers.ccli.read_ccli_line`
        """
        # Arrange & Act
        found = read_ccli_line(text)

        # Assert
        assert found == expected

    @pytest.mark.parametrize(
        "text",
        [
            "CCLI Song # 0000000 Lorem Ipsum 0000 CCLI License # 00000",
            "Lorem ipsum dolor sit amet",
            "CCLI License # 00000",
            f"CCLI Song # 0000000 Lorem w. by Ipsum {SIGN} 0000 Dolor",
        ],
    )
    def test_an_unknown_shape_gives_none(self, text: str) -> None:
        """When a CCLI line is in a shape not read, read_ccli_line should return None.

        Function under test: :func:`songsheets.importers.ccli.read_ccli_line`
        """
        # Arrange & Act
        found = read_ccli_line(text)

        # Assert
        assert found is None
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_ccli.py -q --no-testmon
```

Expected: a collection error, `ModuleNotFoundError: No module named 'songsheets.importers.ccli'`.

- [x] **Step 3: Write the implementation**

Create `src/songsheets/importers/ccli.py`:

```python
"""Read a chart's CCLI line into the song number, the copyright and the authors (spec 4.1).

The shapes read are the ones the catalog has: ``CCLI Song # N`` followed by the copyright,
with authors sometimes in the same line (``w. by ...``, or after a colon straight after the
number), and ending in ``CCLI License # N``, ``CCLI License: #N`` or ``CCLI License No. N``.
The copyright is kept as written, `` - `` included, without its copyright sign (the build
adds it). A line in any other shape gives ``None``, so nothing from it lands in ``{copyright}``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

COPYRIGHT_SIGN = chr(0xA9)
_LICENSE = re.compile(r"\s*CCLI\s+License\s*(?::\s*#?|#|No\.?)\s*(?P<number>\d+)\s*$", re.I)
_SONG = re.compile(r"^CCLI\s+Song\s*(?:#|No\.?)\s*(?P<number>\d+)", re.IGNORECASE)
_SIGN = re.compile(rf"{COPYRIGHT_SIGN}|\(c\)", re.IGNORECASE)
_WRITTEN_BY = re.compile(r"\bw\.\s*by\b", re.IGNORECASE)


@dataclass(frozen=True)
class CcliLine:
    """The parts of a CCLI line. ``license`` is read only to be compared, never kept."""

    ccli: str | None
    copyright: str | None
    composer: str | None
    license: str | None


def _authors_and_rest(rest: str) -> tuple[str | None, str] | None:
    """Split the authors off ``rest``; return (authors, what is left), or None if unreadable."""
    if rest.startswith(":"):
        sign = _SIGN.search(rest)
        cut = sign.start() if sign is not None else len(rest)
        return rest[1:cut].strip(" ,;") or None, rest[cut:]
    written = _WRITTEN_BY.search(rest)
    if written is None:
        return None, rest
    before, after = rest[: written.start()].strip(), rest[written.end() :]
    sign = _SIGN.search(after)
    cut = sign.start() if sign is not None else len(after)
    if before and _SIGN.match(before) is None:
        return None
    return after[:cut].strip(" ,;") or None, f"{before} {after[cut:]}".strip()


def read_ccli_line(text: str) -> CcliLine | None:
    """Return the parts of a CCLI line, or ``None`` when it is in a shape not read."""
    rest = " ".join(text.split())
    license_match = _LICENSE.search(rest)
    license_number = license_match["number"] if license_match is not None else None
    if license_match is not None:
        rest = rest[: license_match.start()]
    song = _SONG.match(rest)
    ccli = song["number"] if song is not None else None
    if song is not None:
        rest = rest[song.end() :]
    split = _authors_and_rest(rest.strip())
    if split is None:
        return None
    composer, rest = split
    rest = rest.strip()
    copyright_text = None
    if rest:
        sign = _SIGN.match(rest)
        if sign is None:
            return None
        copyright_text = rest[sign.end() :].strip() or None
    if ccli is None and copyright_text is None:
        return None
    return CcliLine(ccli=ccli, copyright=copyright_text, composer=composer, license=license_number)
```

- [x] **Step 4: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_ccli.py -q --no-testmon
uv run ruff check src/songsheets/importers/ccli.py tests/unit/test_importers_ccli.py
uv run ruff format --check src/songsheets/importers/ccli.py tests/unit/test_importers_ccli.py
uv run mypy
uv run lint-imports
```

Expected: `12 passed`; ruff, mypy and lint-imports clean.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/importers/ccli.py tests/unit/test_importers_ccli.py
```

```bash
git commit -m "feat(importers): read the CCLI line's number, copyright and authors"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`760a593`):** diverged — `read_ccli_line` also returns `None` when "CCLI License" text is left after the license step, and `CcliLine.license` is `field(repr=False)`, with three near-shape tests; reason: the plan code let a license number in a near shape land in the copyright, against its own "any other shape gives None" and spec 7.1a (task review finding). Later, `read_ccli_line` instead returns `None` when the leftover copyright or authors text holds a license label in any spelling (`licen[cs]e`, `lic.`, `CCLI`) or `#` and a digit, six more near shapes are tested, `CcliLine` and `ImportOptions` reprs are tested, and the dead authors check is gone; reason: deep review part A Important 2 (`2cc969a`), Important 3 and Minor 7 (`29978a9`).

### Task 5: The road map line: road map, tempo and `Key:`

Spec section 4.1 ("A first line holding road map, tempo and key together") and rules
document 2.2. Each part is found by its own pattern, so any may be missing; a part that is
left over is named in `unread` (`tempo` when it holds `bpm`, else `text`) and the chart reader
notes it, never guessing. A single road map token with no hyphen counts only beside a tempo or
a `Key:`, so a lyric such as `V1` alone is not a road map. Whether a `Key:` becomes `{key}`
is the chart reader's decision (Task 10): only on a keyed or loose chart.

**Files:**

- Create: `src/songsheets/importers/header.py`
- Test: `tests/unit/test_importers_header.py` (create)

**Interfaces:**

- Consumes: nothing from the package.
- Produces:
  - `@dataclass(frozen=True) class HeaderLine: roadmap: str | None; tempo: str | None; key: str | None; has_key_field: bool; unread: tuple[str, ...]`
  - `read_header_line(text: str) -> HeaderLine | None`

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_importers_header.py`:

```python
"""Unit tests for :mod:`songsheets.importers.header` (spec sections 4.1 and 12.3)."""

import pytest

from songsheets.importers.header import HeaderLine, read_header_line


class TestReadHeaderLine:
    """Tests of :func:`songsheets.importers.header.read_header_line`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param(
                "V1-C-V2-C  72 bpm  Key: G",
                HeaderLine("V1-C-V2-C", "72", "G", has_key_field=True, unread=()),
                id="all three",
            ),
            pytest.param(
                "V1-C-V2-C-V3-CC    64 bpm       Key: ",
                HeaderLine("V1-C-V2-C-V3-CC", "64", None, has_key_field=True, unread=()),
                id="empty Key: field",
            ),
            pytest.param(
                "I-V1-PC-C-Tu-Int    88-95 bpm",
                HeaderLine("I-V1-PC-C-Tu-Int", "88-95", None, has_key_field=False, unread=()),
                id="tempo range, no key",
            ),
            pytest.param(
                "V1-C-V2-C",
                HeaderLine("V1-C-V2-C", None, None, has_key_field=False, unread=()),
                id="road map only",
            ),
            pytest.param(
                "Key: Bm",
                HeaderLine(None, None, "Bm", has_key_field=True, unread=()),
                id="key only",
            ),
            pytest.param(
                "V1-C-V2-C  lento bpm  Key: G",
                HeaderLine("V1-C-V2-C", None, "G", has_key_field=True, unread=("tempo",)),
                id="unreadable tempo",
            ),
            pytest.param(
                "V1-C  lorem ipsum",
                HeaderLine("V1-C", None, None, has_key_field=False, unread=("text",)),
                id="unreadable text",
            ),
        ],
    )
    def test_reads_the_parts(self, text: str, expected: HeaderLine) -> None:
        """When a road map line is read, read_header_line should give each part it can read.

        Function under test: :func:`songsheets.importers.header.read_header_line`
        """
        # Arrange & Act
        found = read_header_line(text)

        # Assert
        assert found == expected

    @pytest.mark.parametrize("text", ["Lorem ipsum dolor", "Lorem-Ipsum", "Verse 1", "V1"])
    def test_a_line_with_none_of_the_parts_gives_none(self, text: str) -> None:
        """When a line holds no road map, tempo or key, read_header_line should return None.

        Function under test: :func:`songsheets.importers.header.read_header_line`
        """
        # Arrange & Act
        found = read_header_line(text)

        # Assert
        assert found is None
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_header.py -q --no-testmon
```

Expected: a collection error, `ModuleNotFoundError: No module named 'songsheets.importers.header'`.

- [x] **Step 3: Write the implementation**

Create `src/songsheets/importers/header.py`:

```python
"""Read a chart's road map line: road map, tempo and ``Key:`` (spec section 4.1, rules 2.2).

The line is ``V1-C-V2-C    72 bpm       Key: G``; any part may be missing. A part that cannot
be read is listed in ``unread`` and never guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_TOKEN = r"(?:[A-Z]+\d*|[A-Z][a-z]{1,2}\d*)"
_ROADMAP = re.compile(rf"^\s*(?P<roadmap>{_TOKEN}(?:-{_TOKEN})+|[A-Z]{{1,4}}\d?)(?=\s|$)")
_TEMPO = re.compile(r"(?P<tempo>\d+(?:\s*-\s*\d+)?)\s*bpm\b", re.IGNORECASE)
_KEY = re.compile(r"\bKey:\s*(?P<key>[A-G][#b]?m?(?![\w#]))?", re.IGNORECASE)


@dataclass(frozen=True)
class HeaderLine:
    """The parts of a road map line.

    ``key`` is the key written after ``Key:``, or ``None`` when there is no ``Key:`` or
    nothing after it; ``has_key_field`` says a ``Key:`` was there. ``unread`` names each part
    that was not read (``tempo``, or ``text``), never its words.
    """

    roadmap: str | None
    tempo: str | None
    key: str | None
    has_key_field: bool
    unread: tuple[str, ...]


def read_header_line(text: str) -> HeaderLine | None:
    """Return the parts of a road map line, or ``None`` when it holds none of them."""
    roadmap = _ROADMAP.match(text)
    tempo = _TEMPO.search(text)
    key = _KEY.search(text)
    if roadmap is None and tempo is None and key is None:
        return None
    if roadmap is not None and "-" not in roadmap["roadmap"] and tempo is None and key is None:
        return None
    left = text
    for found in (roadmap, tempo, key):
        if found is not None:
            left = left.replace(found.group(0), " ", 1)
    unread: list[str] = []
    if left.strip():
        unread.append("tempo" if re.search(r"bpm", left, re.IGNORECASE) else "text")
    return HeaderLine(
        roadmap=roadmap["roadmap"] if roadmap is not None else None,
        tempo=re.sub(r"\s+", "", tempo["tempo"]) if tempo is not None else None,
        key=key["key"] if key is not None and key["key"] else None,
        has_key_field=key is not None,
        unread=tuple(unread),
    )
```

- [x] **Step 4: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_header.py -q --no-testmon
uv run ruff check src/songsheets/importers/header.py tests/unit/test_importers_header.py
uv run ruff format --check src/songsheets/importers/header.py tests/unit/test_importers_header.py
uv run mypy
uv run lint-imports
```

Expected: `11 passed`; ruff, mypy and lint-imports clean.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/importers/header.py tests/unit/test_importers_header.py
```

```bash
git commit -m "feat(importers): read a chart's road map line"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`3cb402c`):** diverged — the key is read case-sensitively (`key: g` is not read and the file name's key is used), the road map may be written with spaced hyphens or en and em dashes and may follow the tempo or `Key:`, and the parts removed are cut by span; reason: deep review part A Important 4 (`f848922`) and Minor 2 (`82910cc`).

### Task 6: Cleaning a lyric line

Spec section 4.1 ("Syllable hyphens", "A run of spaces typed between words") and 12.3 (the
hyphen, spread and apostrophe rows). `clean_lyric` returns the clean words and `index`, the
place in the clean words of every character of the raw line, so a chord measured over the raw
line lands on the same letter after cleaning. Only a hyphen with a space on each side between
two letters is a spaced hyphen; the CCLI line is never cleaned (Task 4 reads it raw).

**Files:**

- Create: `src/songsheets/importers/lyric.py`
- Test: `tests/unit/test_importers_lyric.py` (create)

**Interfaces:**

- Consumes: nothing from the package.
- Produces:
  - `@dataclass(frozen=True) class CleanLyric: text: str; index: tuple[int, ...]; joined: int; end_hyphen: bool`
  - `clean_lyric(raw: str) -> CleanLyric`
  - `CURLY_APOSTROPHE = chr(0x2019)`

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_importers_lyric.py`:

```python
"""Unit tests for :mod:`songsheets.importers.lyric` (spec sections 4.1 and 12.3)."""

import pytest

from songsheets.importers.lyric import CURLY_APOSTROPHE, clean_lyric


class TestCleanLyric:
    """Tests of :func:`songsheets.importers.lyric.clean_lyric`."""

    @pytest.mark.parametrize(
        ("raw", "text", "joined"),
        [
            pytest.param("lo - rem ip - sum", "lorem ipsum", 2, id="two words joined"),
            pytest.param("Lo - re - mi ipsum", "Loremi ipsum", 1, id="one word, two hyphens"),
            pytest.param("lorem    ipsum  dolor", "lorem ipsum dolor", 0, id="spread collapsed"),
            pytest.param("  lorem ipsum  ", "lorem ipsum", 0, id="ends trimmed"),
            pytest.param("lorem-ipsum dolor", "lorem-ipsum dolor", 0, id="hyphen kept"),
            pytest.param("lorem ip -", "lorem ip -", 0, id="end hyphen left"),
            pytest.param("lorem - 2", "lorem - 2", 0, id="not between word parts"),
        ],
    )
    def test_cleans_the_words(self, raw: str, text: str, joined: int) -> None:
        """When a lyric is cleaned, clean_lyric should join, collapse and trim as the spec says.

        Function under test: :func:`songsheets.importers.lyric.clean_lyric`
        """
        # Arrange & Act
        clean = clean_lyric(raw)

        # Assert
        assert (clean.text, clean.joined) == (text, joined)

    @pytest.mark.parametrize("apostrophe", ["'", chr(0x2BC)])
    def test_apostrophes_become_curly(self, apostrophe: str) -> None:
        """When a lyric holds a straight or modifier-letter apostrophe, it should become curly.

        Function under test: :func:`songsheets.importers.lyric.clean_lyric`
        """
        # Arrange & Act
        clean = clean_lyric(f"lorem{apostrophe}s ipsum")

        # Assert
        assert clean.text == f"lorem{CURLY_APOSTROPHE}s ipsum"

    def test_an_end_hyphen_is_reported(self) -> None:
        """When a lyric ends in a hyphen, clean_lyric should say so and join nothing.

        Function under test: :func:`songsheets.importers.lyric.clean_lyric`
        """
        # Arrange & Act
        clean = clean_lyric("lorem ip -")

        # Assert
        assert clean.end_hyphen
        assert clean.joined == 0

    def test_index_follows_each_character(self) -> None:
        """When characters are dropped, index should send each to its place in the clean text.

        Function under test: :func:`songsheets.importers.lyric.clean_lyric`
        """
        # Arrange
        raw = "  lo - rem   ip"

        # Act
        clean = clean_lyric(raw)

        # Assert
        assert clean.text == "lorem ip"
        assert [clean.text[clean.index[i]] for i in (2, 3, 7, 8, 9, 13, 14)] == list("loremip")
        assert clean.index[0] == 0
        assert clean.index[len(raw)] == len(clean.text)
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_lyric.py -q --no-testmon
```

Expected: a collection error, `ModuleNotFoundError: No module named 'songsheets.importers.lyric'`.

- [x] **Step 3: Write the implementation**

Create `src/songsheets/importers/lyric.py`:

```python
"""Clean a lyric line for a song source (spec sections 4.1 and 5, rule 10).

A spaced hyphen between two parts of a word (``lo - rem``) is removed and the parts joined; a
hyphen with no spaces (``lorem-ipsum``) is part of the word and is kept; a hyphen at the end of
the line is left. A run of spaces becomes one space, spaces at either end go, and a straight
or modifier-letter apostrophe becomes a curly one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

CURLY_APOSTROPHE = chr(0x2019)
_APOSTROPHES = str.maketrans({chr(0x2BC): CURLY_APOSTROPHE, "'": CURLY_APOSTROPHE})
_SPACED_HYPHEN = re.compile(r"(?<=[^\W\d_]) +- +(?=[^\W\d_])")


@dataclass(frozen=True)
class CleanLyric:
    """A cleaned lyric and where each character of the raw lyric went.

    ``index[i]`` is the position in ``text`` of raw character ``i``, or of the next character
    kept when ``i`` was dropped; ``index[len(raw)]`` is ``len(text)``. ``joined`` counts the
    words joined at spaced hyphens; ``end_hyphen`` says the line ends in a hyphen.
    """

    text: str
    index: tuple[int, ...]
    joined: int
    end_hyphen: bool


def clean_lyric(raw: str) -> CleanLyric:
    """Return ``raw`` cleaned for a song source, with the map from raw to clean positions."""
    text = raw.translate(_APOSTROPHES)
    dropped = [False] * len(text)
    joined = 0
    previous_end = -1
    for match in _SPACED_HYPHEN.finditer(text):
        dropped[match.start() : match.end()] = [True] * (match.end() - match.start())
        if previous_end < 0 or " " in text[previous_end : match.start()]:
            joined += 1
        previous_end = match.end()
    out: list[str] = []
    index: list[int] = []
    for position, char in enumerate(text):
        index.append(len(out))
        if dropped[position] or (char == " " and (not out or out[-1] == " ")):
            continue
        out.append(char)
    while out and out[-1] == " ":
        out.pop()
    index.append(len(out))
    size = len(out)
    return CleanLyric(
        text="".join(out),
        index=tuple(min(position, size) for position in index),
        joined=joined,
        end_hyphen=raw.rstrip().endswith("-"),
    )
```

- [x] **Step 4: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_lyric.py -q --no-testmon
uv run ruff check src/songsheets/importers/lyric.py tests/unit/test_importers_lyric.py
uv run ruff format --check src/songsheets/importers/lyric.py tests/unit/test_importers_lyric.py
uv run mypy
uv run lint-imports
```

Expected: `11 passed`; ruff, mypy and lint-imports clean.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/importers/lyric.py tests/unit/test_importers_lyric.py
```

```bash
git commit -m "feat(importers): clean lyric lines for a song source"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`adc48ec`):** diverged — `clean_lyric` turns tabs and no-break spaces into spaces and drops zero-width spaces; reason: deep review part A Minor 3 (`37ba0a5`).

### Task 7: Measured lines from a Word file or a text file

Spec section 5, rule 8 places a chord at the letter nearest its measured position. Every
input therefore becomes `SourceLine`s: the text, where each character starts (`xs`, one more
item than the text), the style of each character, the width of a regular space, and the
allowance within which two positions are the same place. A Word file is measured with
`metrics` in each run's size and face, superscripts at 65%; the flat sign falls back to Segoe
UI Symbol inside `metrics`. A character in neither font is an error naming the line (spec
4.2, `metrics` row), never a width of zero. A text file is one column per character, tabs at
8 columns, with allowance 0. `other_fonts` names fonts other than Arial, so the import can
say that positions measured as Arial are a guess.

**Files:**

- Create: `src/songsheets/importers/lines.py`
- Test: `tests/unit/test_importers_lines.py` (create)

**Interfaces:**

- Consumes: `songsheets.docx_io.Document`; `songsheets.metrics.Face`, `text_width`,
  `space_width`, `UnknownCharacterError`; `songsheets.profile.ALLOWANCE`;
  `songsheets.importers.result.SongImportError`.
- Produces:
  - `@dataclass(frozen=True) class Style: bold: bool = False; italic: bool = False; superscript: bool = False; size: float = 12.0`
  - `PLAIN = Style()`
  - `@dataclass(frozen=True) class SourceLine: number: int; text: str; xs: tuple[int, ...]; styles: tuple[Style, ...]; space: int; allowance: int; column_break: bool = False`
    with `visible() -> list[int]` and `first_style() -> Style | None`
  - `word_lines(document: Document) -> tuple[SourceLine, ...]`
  - `other_fonts(document: Document) -> tuple[str, ...]`
  - `text_lines(text: str) -> tuple[SourceLine, ...]`

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_importers_lines.py`:

```python
"""Unit tests for :mod:`songsheets.importers.lines` (spec section 5, rule 8).

Widths are Arial's in millipoints: at 12 pt a space is 3336, a bold
``G`` 9336 and a superscript ``7`` 4337 (65% of 6672, rounded half up).
"""

import pytest

from songsheets.docx_io import Document, Line, PageSetup, Paragraph, Run
from songsheets.importers.lines import Style, other_fonts, text_lines, word_lines
from songsheets.importers.result import SongImportError


def document(*lines: tuple[Run, ...], column_break: bool = False) -> Document:
    """Return a one-paragraph document holding ``lines``."""
    return Document(
        paragraphs=(
            Paragraph(
                lines=tuple(Line(runs=runs, break_size=12) for runs in lines),
                column_break_before=column_break,
            ),
        ),
        page=PageSetup(),
    )


class TestWordLines:
    """Tests of :func:`songsheets.importers.lines.word_lines`."""

    def test_measures_each_character_in_its_own_style(self) -> None:
        """When a line mixes faces and a superscript, word_lines should measure each character.

        Function under test: :func:`songsheets.importers.lines.word_lines`
        """
        # Arrange
        doc = document((Run("G", 12, bold=True), Run("7", 12, bold=True, superscript=True)))

        # Act
        (line,) = word_lines(doc)

        # Assert
        assert line.text == "G7"
        assert line.xs == (0, 9336, 9336 + 4337)
        assert line.styles == (Style(bold=True, size=12), Style(True, False, True, 12))
        assert line.space == 3336
        assert line.allowance == 800

    def test_numbers_lines_across_paragraphs_and_marks_a_column_break(self) -> None:
        """When a document has two paragraphs, word_lines should number lines through both.

        Function under test: :func:`songsheets.importers.lines.word_lines`
        """
        # Arrange
        first = Paragraph(lines=(Line(runs=(Run("Lorem", 12),), break_size=12),) * 2)
        second = Paragraph(
            lines=(Line(runs=(Run("Ipsum", 12),), break_size=12),), column_break_before=True
        )
        doc = Document(paragraphs=(first, second), page=PageSetup())

        # Act
        lines = word_lines(doc)

        # Assert
        assert [line.number for line in lines] == [1, 2, 3]
        assert [line.column_break for line in lines] == [False, False, True]

    def test_a_character_with_no_width_names_its_line(self) -> None:
        """When a character is in neither font, word_lines should raise naming the line.

        Function under test: :func:`songsheets.importers.lines.word_lines`
        """
        # Arrange
        doc = document((Run("Lorem", 12),), (Run("Lorem " + chr(0x1F600), 12),))

        # Act & Assert
        with pytest.raises(SongImportError, match="line 2"):
            word_lines(doc)


class TestOtherFonts:
    """Tests of :func:`songsheets.importers.lines.other_fonts`."""

    def test_names_fonts_other_than_arial(self) -> None:
        """When a document uses another font, other_fonts should name it once.

        Function under test: :func:`songsheets.importers.lines.other_fonts`
        """
        # Arrange
        doc = document(
            (Run("Lorem", 12, font="Calibri"), Run(chr(0x266D), 12, font="Segoe UI Symbol")),
            (Run("Ipsum", 12), Run("dolor", 12, font="Calibri")),
        )

        # Act
        found = other_fonts(doc)

        # Assert
        assert found == ("Calibri",)


class TestTextLines:
    """Tests of :func:`songsheets.importers.lines.text_lines`."""

    def test_columns_are_positions(self) -> None:
        """When a text file is read, text_lines should give one position per column.

        Function under test: :func:`songsheets.importers.lines.text_lines`
        """
        # Arrange
        text = chr(0xFEFF) + "G\tC\r\nLorem ipsum  \n"

        # Act
        lines = text_lines(text)

        # Assert
        assert [line.text for line in lines] == ["G       C", "Lorem ipsum", ""]
        assert lines[0].xs == tuple(range(10))
        assert (lines[0].space, lines[0].allowance) == (1, 0)
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_lines.py -q --no-testmon
```

Expected: a collection error, `ModuleNotFoundError: No module named 'songsheets.importers.lines'`.

- [x] **Step 3: Write the implementation**

Create `src/songsheets/importers/lines.py`:

```python
"""Lines of a file with the horizontal position of every character.

A Word file's positions are millipoints, measured with ``metrics`` in each run's own size and
face (superscript at 65%). A text file's positions are character columns. Either way a chord's
place is found by comparing positions on the chord line with positions on the lyric line below
it, in the same units (spec section 5, rule 8).
"""

from __future__ import annotations

from dataclasses import dataclass

from songsheets.docx_io import Document
from songsheets.importers.result import SongImportError
from songsheets.metrics import Face, UnknownCharacterError, space_width, text_width
from songsheets.profile import ALLOWANCE

_BOM = chr(0xFEFF)
_SYMBOL_FONT = "Segoe UI Symbol"
_FACES = {
    (False, False): Face.REGULAR,
    (True, False): Face.BOLD,
    (False, True): Face.ITALIC,
    (True, True): Face.BOLD_ITALIC,
}


@dataclass(frozen=True)
class Style:
    """The format of one character: bold, italic, superscript and size in points."""

    bold: bool = False
    italic: bool = False
    superscript: bool = False
    size: float = 12.0


PLAIN = Style()
"""The style of every character of a text file."""


@dataclass(frozen=True)
class SourceLine:
    """One line of a file.

    ``xs`` has one more item than ``text``: ``xs[i]`` is where character ``i`` starts and
    ``xs[len(text)]`` where the line ends. ``space`` is the width of one regular space at the
    line's size and ``allowance`` how far apart two positions may be and still be the same
    place (0.8 pt for Word, 0 columns for text). ``number`` counts lines in the file from 1.
    """

    number: int
    text: str
    xs: tuple[int, ...]
    styles: tuple[Style, ...]
    space: int
    allowance: int
    column_break: bool = False

    def visible(self) -> list[int]:
        """Return the index of every character that is not a space."""
        return [index for index, char in enumerate(self.text) if not char.isspace()]

    def first_style(self) -> Style | None:
        """Return the style of the first character that is not a space, or None for a blank."""
        shown = self.visible()
        return self.styles[shown[0]] if shown else None


def _measured(char: str, style: Style, number: int) -> int:
    """Return a character's width in millipoints, or raise naming the line."""
    face = _FACES[(style.bold, style.italic)]
    try:
        return text_width(char, style.size, face, superscript=style.superscript)
    except UnknownCharacterError as error:
        raise SongImportError(f"line {number}: {error}") from error


def word_lines(document: Document) -> tuple[SourceLine, ...]:
    """Return every line of every paragraph of a Word document, measured.

    A run in a font other than Arial is measured as Arial; :func:`other_fonts` names them so
    the import can say its positions are a guess.
    """
    lines: list[SourceLine] = []
    for paragraph in document.paragraphs:
        for line_index, line in enumerate(paragraph.lines):
            number = len(lines) + 1
            text: list[str] = []
            styles: list[Style] = []
            xs = [0]
            for run in line.runs:
                style = Style(run.bold, run.italic, run.superscript, run.size)
                for char in run.text:
                    text.append(char)
                    styles.append(style)
                    xs.append(xs[-1] + _measured(char, style, number))
            plain = [style.size for style in styles if not style.superscript]
            size = plain[0] if plain else line.break_size
            lines.append(
                SourceLine(
                    number=number,
                    text="".join(text),
                    xs=tuple(xs),
                    styles=tuple(styles),
                    space=space_width(size),
                    allowance=ALLOWANCE,
                    column_break=paragraph.column_break_before and line_index == 0,
                )
            )
    return tuple(lines)


def other_fonts(document: Document) -> tuple[str, ...]:
    """Return the fonts other than Arial (and the symbol font) that the document's text uses."""
    found = {
        run.font
        for paragraph in document.paragraphs
        for line in paragraph.lines
        for run in line.runs
        if run.text.strip() and run.font not in ("Arial", _SYMBOL_FONT)
    }
    return tuple(sorted(found))


def text_lines(text: str) -> tuple[SourceLine, ...]:
    """Return the lines of a text file, one column per character; tabs are 8 columns."""
    rows = text.removeprefix(_BOM).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    lines: list[SourceLine] = []
    for number, row in enumerate(rows, start=1):
        expanded = row.expandtabs(8).rstrip()
        lines.append(
            SourceLine(
                number=number,
                text=expanded,
                xs=tuple(range(len(expanded) + 1)),
                styles=(PLAIN,) * len(expanded),
                space=1,
                allowance=0,
            )
        )
    return tuple(lines)
```

- [x] **Step 4: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_lines.py -q --no-testmon
uv run ruff check src/songsheets/importers/lines.py tests/unit/test_importers_lines.py
uv run ruff format --check src/songsheets/importers/lines.py tests/unit/test_importers_lines.py
uv run mypy
uv run lint-imports
```

Expected: `5 passed`; ruff, mypy and lint-imports clean.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/importers/lines.py tests/unit/test_importers_lines.py
```

```bash
git commit -m "feat(importers): measure each character of a Word or text line"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`80810bb`):** diverged — `Spelling.name` takes the item's position on the chord line and names it ("line 4: the 3rd item on the chord line is not a chord"), never the word; `Spelling.reads` says whether a word is a chord of the chart's own spelling and `note_text` brackets only those; `chord_only_line` takes `notes` and `where`; a chord goes to the nearest non-space letter; a bar at the end of the words follows at least one space; a lead-in is the first chord token, even after a bar; one note covers all bars over the words of a line; brackets and braces in the words, and brackets in a cue, are written as parentheses with one CHANGED note per line; reason: deep review part B Important 6 and Minor 3, 4, 5, 8, the user's decision of 2026-12-09 (open question 2, option B) and part A's brackets finding (decision 5 of 2026-12-09) (`abca06e`, `b49161e`); the lead-in allowance, half-space rounding and `^one beat` cue are now tested (Important 8, `abca06e`). Later, a lyric line's cue is never positioned (`positioned=False`), as it always lands after the words; reason: re-review of the review fixes, 2026-12-09.

### Task 8: Putting chords and cues on the letters of a lyric

Spec section 5, rules 8 and 11, section 4.1 (cues, annotations, chord-only lines, intro
notes, repeat braces) and 12.3 (the spread, hyphen, lead-in, midway, `^one beat`, brace and
`lorem-ipsum` rows). `pair_line` is the heart of every chart reader:

- each chord goes to the letter nearest its start; a chord exactly between two letters goes
  to the earlier one (the `min` key is `(distance, index)`);
- the first chord, when it starts more than the allowance left of the first letter, over the
  indent, is a lead-in (`Line.lead_in`), and the indexes of the other chords count from the
  first word, as `chordpro.Line` requires;
- a chord, bar or cue past the last letter keeps its distance in whole spaces (a half rounds
  down): the first one from the last letter, each later one from the end of the one before,
  at least one space. A bar there is a `|` in the lyric, so a run reads
  `Lorem ipsum  [A] [E] | [D]` (decision D28's form). A bar over the words becomes the
  annotation `[*|]` and is noted;
- an italic stretch on a chord line, or a repeat mark (`x2`), is an annotation at its place;
  an italic cue at the end of a lyric line is an annotation after the words; a cue that starts
  with `^` goes to the letter under its caret; a `}` after the words starts a repeat-brace
  annotation (`[*} last time x3]`);
- chords in numbers are written as letters in the reference key, and `C` with the degree sign
  or `Co7` become `Cdim` and `Cdim7`, through `chords`.

Tests use text lines, where a position is a column, so each expected index can be read off
the test; two tests build Word-measured lines by hand.

**Files:**

- Create: `src/songsheets/importers/marks.py`
- Test: `tests/unit/test_importers_marks.py` (create)

**Interfaces:**

- Consumes: `songsheets.chordpro.ChordMark`, `Line`, `LineKind`; `songsheets.chords`
  `parse_letters`, `parse_numbers`, `to_letters`, `format_chord`, `ChordError`;
  `SourceLine` (Task 7), `clean_lyric` (Task 6), `NoteList`, `SongImportError` (Task 1).
- Produces:
  - `is_chord(word: str) -> bool`, `is_chord_line_word(word: str) -> bool`
  - `@dataclass(frozen=True) class Spelling: numbers: bool; key: str` with
    `name(word: str, number: int) -> str`
  - `@dataclass(frozen=True) class Token: text: str; start: int; end: int; kind: Literal["chord", "bar", "cue"]; positioned: bool = True`
  - `chord_tokens(line: SourceLine) -> list[Token]`
  - `pair_line(chords: SourceLine | None, lyric: SourceLine, spelling: Spelling, notes: NoteList, where: str) -> chordpro.Line`
  - `chord_only_line(chords: SourceLine, spelling: Spelling) -> chordpro.Line`
  - `note_text(line: SourceLine, spelling: Spelling) -> str`

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_importers_marks.py`:

```python
"""Unit tests for :mod:`songsheets.importers.marks` (spec section 5 rules 8 and 11, and 12.3).

Most lines here come from :func:`text_lines`, where a position is a character column, so
a chord's place can be read straight off the test. The Word cases build a line with known
positions in millipoints.
"""

import pytest

from songsheets.chordpro import ChordMark, Line, LineKind, Song, write
from songsheets.importers.lines import PLAIN, SourceLine, Style, text_lines
from songsheets.importers.marks import (
    Spelling,
    chord_only_line,
    chord_tokens,
    is_chord,
    is_chord_line_word,
    note_text,
    pair_line,
)
from songsheets.importers.result import NoteKind, NoteList, SongImportError

LETTERS = Spelling(numbers=False, key="G")
NUMBERS_IN_G = Spelling(numbers=True, key="G")
BOLD = Style(bold=True)
BOLD_ITALIC = Style(bold=True, italic=True)
DEGREE_SIGN = chr(0xB0)


def pair(chords: str, lyric: str, spelling: Spelling = LETTERS) -> Line:
    """Return the line ``pair_line`` makes from a chord line and a lyric line of a text file."""
    chord_line, lyric_line = text_lines(f"{chords}\n{lyric}")
    return pair_line(chord_line, lyric_line, spelling, NoteList(), "Verse 1, line 1")


def styled(text: str, styles: list[Style], number: int = 1) -> SourceLine:
    """Return a line of one column per character with the given style per character."""
    return SourceLine(
        number=number,
        text=text,
        xs=tuple(range(len(text) + 1)),
        styles=tuple(styles),
        space=1,
        allowance=0,
    )


class TestIsChord:
    """Tests of :func:`songsheets.importers.marks.is_chord`."""

    @pytest.mark.parametrize(
        "word", ["G", "A7/C#", "Bbmaj7", "6m", "b7add9", "N.C.", "C" + DEGREE_SIGN]
    )
    def test_chords(self, word: str) -> None:
        """When given a chord in letters or numbers, is_chord should say so.

        Function under test: :func:`songsheets.importers.marks.is_chord`
        """
        assert is_chord(word)

    @pytest.mark.parametrize("word", ["Chorus", "Bridge", "Lorem", "Ending", "CM", "x2"])
    def test_not_chords(self, word: str) -> None:
        """When given a word that is not a chord, is_chord should say no.

        Function under test: :func:`songsheets.importers.marks.is_chord`
        """
        assert not is_chord(word)


class TestIsChordLineWord:
    """Tests of :func:`songsheets.importers.marks.is_chord_line_word`."""

    @pytest.mark.parametrize("word", ["|", "x2", "(x3)", "2x"])
    def test_bars_and_repeat_marks_stand_on_a_chord_line(self, word: str) -> None:
        """When given a bar or repeat mark, is_chord_line_word should accept it.

        Function under test: :func:`songsheets.importers.marks.is_chord_line_word`
        """
        assert is_chord_line_word(word)

    @pytest.mark.parametrize("word", ["Lorem", "Verse", "x"])
    def test_words_do_not_stand_on_a_chord_line(self, word: str) -> None:
        """When given a word that is no chord, bar or repeat mark, it should be refused.

        Function under test: :func:`songsheets.importers.marks.is_chord_line_word`
        """
        assert not is_chord_line_word(word)


class TestSpellingName:
    """Tests of :meth:`songsheets.importers.marks.Spelling.name`."""

    @pytest.mark.parametrize(
        ("spelling", "word", "expected"),
        [
            (LETTERS, "A7/C#", "A7/C#"),
            (LETTERS, "C" + DEGREE_SIGN, "Cdim"),
            (LETTERS, "Co7", "Cdim7"),
            (NUMBERS_IN_G, "1", "G"),
            (NUMBERS_IN_G, "6m", "Em"),
            (NUMBERS_IN_G, "1/3", "G/B"),
            (NUMBERS_IN_G, "2m7", "Am7"),
            (NUMBERS_IN_G, chr(0x266D) + "7", "F"),
        ],
    )
    def test_gives_the_letter_name(self, spelling: Spelling, word: str, expected: str) -> None:
        """When a chart's chord is named, name should give it in letters in the source's key.

        Function under test: :meth:`songsheets.importers.marks.Spelling.name`
        """
        # Arrange & Act
        name = spelling.name(word, 4)

        # Assert
        assert name == expected

    def test_an_unreadable_chord_names_the_line(self) -> None:
        """When a chord cannot be read, name should raise naming the line and the chord.

        Function under test: :meth:`songsheets.importers.marks.Spelling.name`
        """
        # Arrange & Act & Assert
        with pytest.raises(SongImportError, match=r"line 4: .*'CM'"):
            LETTERS.name("CM", 4)


class TestChordTokens:
    """Tests of :func:`songsheets.importers.marks.chord_tokens`."""

    def test_chords_bars_and_an_italic_cue(self) -> None:
        """When a chord line holds chords, a bar and an italic cue, each should be one token.

        Function under test: :func:`songsheets.importers.marks.chord_tokens`
        """
        # Arrange
        text = "G  Am | C  cresc. lorem"
        styles = [BOLD] * 11 + [BOLD_ITALIC] * 12
        line = styled(text, styles)

        # Act
        tokens = chord_tokens(line)

        # Assert
        assert [(t.text, t.start, t.kind) for t in tokens] == [
            ("G", 0, "chord"),
            ("Am", 3, "chord"),
            ("|", 6, "bar"),
            ("C", 8, "chord"),
            ("cresc. lorem", 11, "cue"),
        ]


class TestPairLine:
    """Tests of :func:`songsheets.importers.marks.pair_line`."""

    def test_each_chord_goes_to_the_letter_under_it(self) -> None:
        """When chords sit over letters, pair_line should put each on that letter.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("G      C    D", "Lorem ipsum dolor")

        # Assert
        assert line == Line(
            kind=LineKind.LYRIC,
            lyric="Lorem ipsum dolor",
            chords=(ChordMark(0, "G"), ChordMark(7, "C"), ChordMark(12, "D")),
        )

    def test_a_cue_on_the_chord_line_is_an_annotation_at_its_letter(self) -> None:
        """When an italic cue sits on the chord line, it should be an annotation at its letter.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        chord_line = styled("G     cresc.", [BOLD] * 6 + [BOLD_ITALIC] * 6)
        (lyric,) = text_lines("Lorem ipsum")

        # Act
        line = pair_line(chord_line, lyric, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert line.chords == (ChordMark(0, "G"), ChordMark(6, "cresc.", annotation=True))

    def test_numbers_become_letters_in_the_reference_key(self) -> None:
        """When the chart is in numbers, pair_line should write letters in the reference key.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("1     6m", "Lorem ipsum", NUMBERS_IN_G)

        # Assert
        assert line.chords == (ChordMark(0, "G"), ChordMark(6, "Em"))

    def test_spaced_hyphens_are_joined_and_chords_keep_their_syllables(self) -> None:
        """When a word is broken with spaced hyphens, pair_line should join it, chords kept.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()
        chord_line, lyric_line = text_lines("G    C        D\nlo - rem ip - sum")

        # Act
        line = pair_line(chord_line, lyric_line, LETTERS, notes, "Verse 1, line 1")

        # Assert
        assert line.lyric == "lorem ipsum"
        assert line.chords == (ChordMark(0, "G"), ChordMark(2, "C"), ChordMark(8, "D"))
        assert [note.kind for note in notes.all()] == [NoteKind.CHANGED]
        assert "joined 2 word(s)" in notes.all()[0].text

    def test_a_spread_lyric_is_collapsed(self) -> None:
        """When the lyric was spread with spaces, pair_line should collapse them, chords kept.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("G         C", "Lorem,     ipsum")

        # Assert
        assert line.lyric == "Lorem, ipsum"
        assert line.chords == (ChordMark(0, "G"), ChordMark(7, "C"))

    def test_a_chord_over_the_indent_is_a_lead_in(self) -> None:
        """When a chord starts over the indent, pair_line should make it a lead-in.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("A7/C#   D", "      Lorem ipsum")

        # Assert
        assert line.lead_in == ChordMark(0, "A7/C#")
        assert line.lyric == "Lorem ipsum"
        assert line.chords == (ChordMark(2, "D"),)

    def test_chords_past_the_words_keep_their_distance(self) -> None:
        """When chords follow the last word, pair_line should keep their distances in spaces.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("G            A E | D", "Lorem ipsum")

        # Assert
        assert line.lyric == "Lorem ipsum    | "
        assert line.chords == (
            ChordMark(0, "G"),
            ChordMark(13, "A"),
            ChordMark(14, "E"),
            ChordMark(17, "D"),
        )
        assert write(Song(body=(line,))) == "[G]Lorem ipsum  [A] [E] | [D]\n"

    def test_a_bar_over_the_words_is_a_noted_annotation(self) -> None:
        """When a bar sits over the words, pair_line should write ``[*|]`` there and note it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()
        chord_line, lyric_line = text_lines("G   |   C\nLorem ipsum dolor")

        # Act
        line = pair_line(chord_line, lyric_line, LETTERS, notes, "Verse 1, line 1")

        # Assert
        assert line.lyric == "Lorem ipsum dolor"
        assert line.chords == (
            ChordMark(0, "G"),
            ChordMark(4, "|", annotation=True),
            ChordMark(8, "C"),
        )
        assert [note.kind for note in notes.all()] == [NoteKind.GUESSED]
        assert write(Song(body=(line,))) == "[G]Lore[*|]m ip[C]sum dolor\n"

    def test_a_cue_after_the_words_is_an_annotation(self) -> None:
        """When an italic cue ends a lyric line, it should become an annotation after the words.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        text = "Lorem ipsum   cresc."
        lyric = styled(text, [PLAIN] * 14 + [BOLD_ITALIC] * 6)

        # Act
        line = pair_line(None, lyric, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert line.lyric == "Lorem ipsum   "
        assert line.chords == (ChordMark(14, "cresc.", annotation=True),)

    def test_a_pointing_cue_goes_to_the_letter_under_its_caret(self) -> None:
        """When a ``^`` cue sits under a point of the line, it should go to that letter.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        chord_line = styled("G     C", [BOLD] * 7, number=1)
        text = "Lorem ipsum ^unus"
        lyric = styled(text, [PLAIN] * 12 + [BOLD_ITALIC] * 5, number=2)
        lyric = SourceLine(2, "Lorem ipsum", lyric.xs[:12], lyric.styles[:11], 1, 0)
        cue_line = styled("Lorem ipsum   ^unus ictus", [PLAIN] * 14 + [BOLD_ITALIC] * 11, 2)

        # Act
        plain = pair_line(chord_line, lyric, LETTERS, NoteList(), "Verse 1, line 1")
        with_cue = pair_line(chord_line, cue_line, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert plain.chords == (ChordMark(0, "G"), ChordMark(6, "C"))
        assert with_cue.chords[-1] == ChordMark(14, "unus ictus", annotation=True)

    def test_a_repeat_brace_is_an_annotation_at_the_end(self) -> None:
        """When a lyric line ends with a brace and words, they should be one annotation.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("G", "Lorem ipsum  } last time x3")

        # Assert
        assert line.lyric == "Lorem ipsum  "
        assert line.chords == (ChordMark(0, "G"), ChordMark(13, "} last time x3", True))

    def test_a_hyphen_with_no_spaces_is_kept(self) -> None:
        """When a word holds a hyphen with no spaces, pair_line should keep it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        both = pair("G     C", "lorem-ipsum")
        first_only = pair("G", "lorem-ipsum")

        # Assert
        assert both == Line(LineKind.LYRIC, "lorem-ipsum", (ChordMark(0, "G"), ChordMark(6, "C")))
        assert first_only.lyric == "lorem-ipsum"

    def test_a_chord_midway_goes_to_the_earlier_letter(self) -> None:
        """When a chord sits exactly between two letters, it should go to the earlier one.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        chord_line = SourceLine(1, "G", (5000, 6000), (BOLD,), 3336, 800)
        lyric = SourceLine(2, "Lorem", (0, 2000, 4000, 6000, 8000, 10000), (PLAIN,) * 5, 3336, 800)

        # Act
        line = pair_line(chord_line, lyric, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert line.chords == (ChordMark(2, "G"),)

    def test_a_chord_2_pt_right_of_a_letter_stays_on_it(self) -> None:
        """When a chord starts 2 pt right of a wide letter's left edge, it should stay on it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange: "m" is 9996 millipoints wide at 12 pt
        lyric = SourceLine(2, "mo", (0, 9996, 16668), (PLAIN,) * 2, 3336, 800)
        chord_line = SourceLine(1, "G", (2000, 11336), (BOLD,), 3336, 800)

        # Act
        line = pair_line(chord_line, lyric, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert line.chords == (ChordMark(0, "G"),)

    def test_an_end_hyphen_is_noted(self) -> None:
        """When a lyric line ends in a hyphen, pair_line should leave it and note it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()
        chord_line, lyric_line = text_lines("G\nlorem ip -")

        # Act
        line = pair_line(chord_line, lyric_line, LETTERS, notes, "Verse 1, line 2")

        # Assert
        assert line.lyric == "lorem ip -"
        assert [note.kind for note in notes.all()] == [NoteKind.GUESSED]

    def test_a_lyric_line_with_no_words_is_an_error(self) -> None:
        """When a lyric line holds only a cue, pair_line should raise naming the line.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        lyric = styled("   ^unus", [PLAIN] * 3 + [BOLD_ITALIC] * 5, number=7)

        # Act & Assert
        with pytest.raises(SongImportError, match="line 7"):
            pair_line(None, lyric, LETTERS, NoteList(), "Verse 1, line 1")


class TestChordOnlyLine:
    """Tests of :func:`songsheets.importers.marks.chord_only_line`."""

    def test_chords_bars_and_cues(self) -> None:
        """When a chord line has no lyric, it should be one chord-only line.

        Function under test: :func:`songsheets.importers.marks.chord_only_line`
        """
        # Arrange
        (line,) = text_lines("1   4 | 5   x2")

        # Act
        result = chord_only_line(line, NUMBERS_IN_G)

        # Assert
        assert result == Line(kind=LineKind.CHORDS_ONLY, tokens=("G", "C", "|", "D", "*x2"))


class TestNoteText:
    """Tests of :func:`songsheets.importers.marks.note_text`."""

    def test_bold_chords_go_in_brackets(self) -> None:
        """When a note holds bold chords, note_text should write them in square brackets.

        Function under test: :func:`songsheets.importers.marks.note_text`
        """
        # Arrange
        text = "intro:  1 4 5  x2"
        line = styled(text, [BOLD_ITALIC] * 6 + [BOLD] * 9 + [Style(italic=True)] * 2)

        # Act
        result = note_text(line, NUMBERS_IN_G)

        # Assert
        assert result == "intro: [G] [C] [D] x2"

    def test_italic_words_are_kept(self) -> None:
        """When a note is all italic, note_text should keep its words, spaces collapsed.

        Function under test: :func:`songsheets.importers.marks.note_text`
        """
        # Arrange
        text = "instrumental:  lorem, Chorus"
        line = styled(text, [BOLD_ITALIC] * 13 + [Style(italic=True)] * 15)

        # Act
        result = note_text(line, LETTERS)

        # Assert
        assert result == "instrumental: lorem, Chorus"
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_marks.py -q --no-testmon
```

Expected: a collection error, `ModuleNotFoundError: No module named 'songsheets.importers.marks'`.

- [x] **Step 3: Write the implementation**

Create `src/songsheets/importers/marks.py`:

```python
"""Put a chart's chords and cues on the letters of its lyric (spec section 5, rules 8 and 11).

Each chord goes to the letter nearest its position; a chord exactly between two letters goes
to the earlier one. A chord that starts left of the first letter, over the line's indent, is a
lead-in. A chord, bar or cue past the end of the words keeps its distance in whole spaces: the
lyric is followed by that many spaces and then the mark, and each later mark follows the one
before it by its own distance, at least one space; a bar line there is a ``|`` in the lyric
(``lorem  [A] [E] | [D]``). The words are cleaned by :func:`clean_lyric`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from songsheets.chordpro import ChordMark, Line, LineKind
from songsheets.chords import (
    ChordError,
    format_chord,
    parse_letters,
    parse_numbers,
    to_letters,
)
from songsheets.importers.lines import SourceLine
from songsheets.importers.lyric import clean_lyric
from songsheets.importers.result import NoteList, SongImportError

_BAR = re.compile(r"\|+")
_REPEAT = re.compile(r"\(?(?:x\d+|\d+x)\)?", re.IGNORECASE)
_CUE_ON_LYRIC = re.compile(r"\s[}^]")


def is_chord(word: str) -> bool:
    """Return whether ``word`` is a chord name, in letters or in numbers."""
    for parse in (parse_letters, parse_numbers):
        try:
            parse(word)
        except ChordError:
            continue
        return True
    return False


def is_chord_line_word(word: str) -> bool:
    """Return whether ``word`` can stand on a chord line: a chord, a bar or a repeat mark."""
    return is_chord(word) or _BAR.fullmatch(word) is not None or _REPEAT.fullmatch(word) is not None


@dataclass(frozen=True)
class Spelling:
    """How a chart writes its chords: in numbers counted from ``key``, or in letters."""

    numbers: bool
    key: str

    def name(self, word: str, number: int) -> str:
        """Return the song source's letter name for a chord written as ``word`` on line ``number``.

        Raises:
            SongImportError: ``word`` is not a chord of the chart's kind; the message names the
                line and the chord.

        """
        try:
            if self.numbers:
                return format_chord(to_letters(parse_numbers(word), self.key))
            return format_chord(parse_letters(word))
        except ChordError as error:
            raise SongImportError(f"line {number}: {error}") from error


@dataclass(frozen=True)
class Token:
    """A chord, bar or cue on a line, with where it starts and ends."""

    text: str
    start: int
    end: int
    kind: Literal["chord", "bar", "cue"]
    positioned: bool = True


def _annotation(text: str) -> str:
    """Return a cue as annotation text: no leading ``^``, brackets as parentheses."""
    return text.removeprefix("^").strip().replace("[", "(").replace("]", ")")


def chord_tokens(line: SourceLine) -> list[Token]:
    """Return the chords, bars and cues of a chord line in order.

    A stretch of italic text, spaces inside it included, is one cue; so is a repeat mark
    (``x2``).
    """
    text, styles, xs = line.text, line.styles, line.xs
    tokens: list[Token] = []
    position = 0
    while position < len(text):
        if text[position].isspace():
            position += 1
            continue
        end = position
        if styles[position].italic:
            while end < len(text) and (styles[end].italic or text[end].isspace()):
                end += 1
            stop = end
            while text[stop - 1].isspace():
                stop -= 1
            tokens.append(Token(text[position:stop], xs[position], xs[stop], "cue"))
        else:
            while end < len(text) and not text[end].isspace() and not styles[end].italic:
                end += 1
            word = text[position:end]
            kind: Literal["chord", "bar", "cue"] = "chord"
            if _BAR.fullmatch(word):
                kind = "bar"
            elif _REPEAT.fullmatch(word):
                kind = "cue"
            tokens.append(Token(word, xs[position], xs[end], kind))
        position = end
    return tokens


def _words_and_cue(line: SourceLine) -> tuple[int, Token | None]:
    """Return where a lyric line's words end and the cue after them, if any.

    The cue is the italic text at the end of the line, or text after a space that starts with
    ``}`` (a repeat brace) or ``^`` (a cue that points at one place).
    """
    text, styles = line.text, line.styles
    end = len(text)
    while end > 0 and (text[end - 1].isspace() or styles[end - 1].italic):
        end -= 1
    marker = _CUE_ON_LYRIC.search(text, 0, end)
    if marker is not None:
        end = marker.start() + 1
    cue_start = end
    while cue_start < len(text) and text[cue_start].isspace():
        cue_start += 1
    words_end = len(text[:end].rstrip())
    if cue_start >= len(text):
        return words_end, None
    cue = text[cue_start:].rstrip()
    token = Token(
        cue,
        line.xs[cue_start],
        line.xs[cue_start + len(cue)],
        "cue",
        positioned=cue.startswith("^"),
    )
    return words_end, token


def _spaces(distance: int, space: int, least: int) -> int:
    """Return ``distance`` in whole spaces, a half rounded down, and at least ``least``."""
    return max(least, (2 * distance + space - 1) // (2 * space)) if distance > 0 else least


def pair_line(
    chords: SourceLine | None, lyric: SourceLine, spelling: Spelling, notes: NoteList, where: str
) -> Line:
    """Return the song source line for a lyric line and the chord line above it (or none).

    Raises:
        SongImportError: the lyric line holds no words, or a chord cannot be read.

    """
    words_end, cue = _words_and_cue(lyric)
    raw = lyric.text[:words_end]
    shown = [index for index, char in enumerate(raw) if not char.isspace()]
    if not shown:
        raise SongImportError(f"line {lyric.number}: a lyric line with no words")
    first, last = shown[0], shown[-1] + 1
    xs = lyric.xs
    clean = clean_lyric(raw)
    if clean.joined:
        notes.changed(f"{where}: joined {clean.joined} word(s) split by spaced hyphens")
    if clean.end_hyphen:
        notes.guessed(f"{where}: the line ends in a hyphen; nothing was joined across it")
    items = chord_tokens(chords) if chords is not None else []
    if cue is not None:
        items.append(cue)
    items.sort(key=lambda token: token.start)
    over: list[ChordMark] = []
    lead_in: ChordMark | None = None
    text = clean.text
    tail_marks: list[ChordMark] = []
    in_tail = False
    previous_end = 0
    for number, token in enumerate(items):
        name = (
            spelling.name(token.text, chords.number if chords is not None else lyric.number)
            if token.kind == "chord"
            else _annotation(token.text)
        )
        is_lead_in = (
            number == 0
            and token.kind == "chord"
            and first > 0
            and token.start < xs[first] - lyric.allowance
        )
        if is_lead_in:
            lead_in = ChordMark(0, name)
            continue
        if token.positioned:
            nearest = min(range(first, last + 1), key=lambda i: (abs(xs[i] - token.start), i))
        else:
            nearest = last
        if nearest < last:
            if token.kind == "bar":
                notes.guessed(f"{where}: a bar line over the words is kept as an annotation")
            over.append(ChordMark(clean.index[nearest], name, annotation=token.kind != "chord"))
        else:
            if in_tail:
                gap = _spaces(token.start - previous_end, lyric.space, 1)
            else:
                gap = _spaces(token.start - xs[last], lyric.space, 0)
            in_tail = True
            text += " " * gap
            if token.kind == "bar":
                text += token.text
            else:
                tail_marks.append(ChordMark(len(text), name, annotation=token.kind != "chord"))
        previous_end = token.end
    return Line(kind=LineKind.LYRIC, lyric=text, chords=(*over, *tail_marks), lead_in=lead_in)


def chord_only_line(chords: SourceLine, spelling: Spelling) -> Line:
    """Return the song source line for a chord line with no lyric under it."""
    tokens: list[str] = []
    for token in chord_tokens(chords):
        if token.kind == "chord":
            tokens.append(spelling.name(token.text, chords.number))
        elif token.kind == "bar":
            tokens.append("|")
        else:
            tokens.append("*" + _annotation(token.text))
    return Line(kind=LineKind.CHORDS_ONLY, tokens=tuple(tokens))


def note_text(line: SourceLine, spelling: Spelling) -> str:
    """Return a one-line note as comment text, with its bold chords in square brackets.

    Italic text is kept as written; each chord in the bold, not italic, text is written
    ``[G]`` (spec section 4.1, intro notes). Runs of spaces become one.
    """
    words: list[str] = []
    text, styles = line.text, line.styles
    position = 0
    while position < len(text):
        italic = styles[position].italic or text[position].isspace()
        end = position
        while end < len(text) and (styles[end].italic or text[end].isspace()) == italic:
            end += 1
        for word in text[position:end].split():
            if not italic and is_chord(word):
                words.append(f"[{spelling.name(word, line.number)}]")
            else:
                words.append(word.replace("[", "(").replace("]", ")"))
        position = end
    return " ".join(words)
```

- [x] **Step 4: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_marks.py -q --no-testmon
uv run ruff check src/songsheets/importers/marks.py tests/unit/test_importers_marks.py
uv run ruff format --check src/songsheets/importers/marks.py tests/unit/test_importers_marks.py
uv run mypy
uv run lint-imports
```

Expected: `49 passed`; ruff, mypy and lint-imports clean.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/importers/marks.py tests/unit/test_importers_marks.py
```

```bash
git commit -m "feat(importers): place chords and cues on the letters of a lyric"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`53234f6`):** diverged — `tests/chart_helpers.chords` raises `ValueError` when a mark cannot start within 0.8 pt of its letter, the spaced hyphen width is the named `SPACED_HYPHEN`, and `section` and `sections_of` narrow a song's body for tests; reason: deep review part B Minor 10 and Minor 11 (`64943c3`, `06183fd`).

### Task 9: What each line of a chart is, and a helper that builds house charts

Spec section 4.1, rules document 2.1 to 2.7, and the 12.3 regression rows "A reading
heading ... is not treated as a chord line" and "A section label followed by a chord line".
A house chart is read by formatting: italic first character, a note; bold, a chord line when
its first word is a chord, bar or repeat mark, else a label; regular, a lyric. A loose chart
or a text file is read by content. A line starting `CCLI`, the copyright sign or `(c)` is the
CCLI line either way. `is_house_chart` looks for a bold chord line over a regular lyric
(skipping the title line, which may look like a chord); `has_chord_lines` tells a chart from
a lyrics sheet.

This task also adds `tests/chart_helpers.py`, used by the tests of Tasks 9, 10, 11 and 13: it
builds the lines of a house chart in code (title, authors, road map, label with cue, lyric
with cue, notes, CCLI line) and places each chord over a letter with whole bold spaces and at
most one fine space, using `placement.fill_gap`, as a hand-made chart does.

**Files:**

- Create: `src/songsheets/importers/classify.py`, `tests/chart_helpers.py`
- Test: `tests/unit/test_importers_classify.py` (create)

**Interfaces:**

- Consumes: `looks_like_label` (Task 3), `SourceLine` (Task 7), `is_chord`,
  `is_chord_line_word` (Task 8); in the helper, `docx_io`, `metrics`, `placement.fill_gap`,
  `profile.FINE_SPACE_SIZES_PT`.
- Produces:
  - `class Role(enum.Enum)`: `BLANK`, `CCLI`, `NOTE`, `LABEL`, `CHORDS`, `LYRIC`
  - `classify(line: SourceLine, *, house: bool) -> Role`
  - `is_house_chart(lines: Sequence[SourceLine]) -> bool`
  - `has_chord_lines(lines: Sequence[SourceLine], *, house: bool) -> bool`
  - `tests/chart_helpers.py`: `title`, `authors`, `roadmap(text, tempo=None, key=None)`,
    `spacer`, `label(text, cue="")`, `lyric(text, cue="")`, `chord_line(text)`,
    `chords(words, marks: Mapping[int, str])`, `note(head, rest="", bold_chords="", after="")`,
    `ccli(text="")`, each returning a `docx_io.Line`, and
    `chart(*lines, column_break_at=None) -> docx_io.Document`

- [x] **Step 1: Write the failing tests**

Create `tests/chart_helpers.py`:

```python
"""Build small house-format Word charts in code for the importer tests (Lorem Ipsum only).

Each function returns one ``docx_io.Line`` formatted as the rules document says (2.1 to 2.7);
:func:`chart` joins them into a ``Document``. :func:`chords` places each chord over a letter
of the lyric with whole bold spaces and at most one fine space, as a hand-made chart does, so
every chord starts within 0.8 pt of its letter.
"""

from __future__ import annotations

from collections.abc import Mapping

from songsheets.docx_io import Document, Line, PageSetup, Paragraph, Run
from songsheets.metrics import Face, text_width
from songsheets.placement import Widths, fill_gap
from songsheets.profile import FINE_SPACE_SIZES_PT

__all__ = [
    "authors",
    "ccli",
    "chart",
    "chord_line",
    "chords",
    "label",
    "lyric",
    "note",
    "roadmap",
    "spacer",
    "title",
]

BODY = 12.0
CUE = 11.0
COPYRIGHT_SIGN = chr(0xA9)


def title(text: str) -> Line:
    """Return a title line: bold 16 pt, then a bold 14 pt break."""
    return Line(runs=(Run(text, 16, bold=True),), break_size=14, break_bold=True)


def authors(text: str) -> Line:
    """Return an authors line: italic 10 pt."""
    return Line(runs=(Run(text, 10, italic=True),), break_size=12)


def roadmap(text: str, tempo: str | None = None, key: str | None = None) -> Line:
    """Return a road map line: bold road map, then the tempo and a ``Key:`` field if given."""
    runs = [Run(text, BODY, bold=True)]
    if tempo is not None:
        runs.append(Run(f"    {tempo} bpm", BODY))
    if key is not None:
        runs += [Run("       ", BODY), Run("Key: ", BODY, bold=True)]
        if key:
            runs.append(Run(key, BODY, bold=True))
    return Line(runs=tuple(runs), break_size=7)


def spacer() -> Line:
    """Return an empty 7 pt spacer line."""
    return Line(runs=(), break_size=7)


def label(text: str, cue: str = "") -> Line:
    """Return a label line: the bold label, then two bold spaces and a bold italic cue."""
    runs = [Run(text, BODY, bold=True)]
    if cue:
        runs += [Run("  ", BODY, bold=True), Run(cue, CUE, bold=True, italic=True)]
    return Line(runs=tuple(runs), break_size=BODY, break_bold=True)


def lyric(text: str, cue: str = "") -> Line:
    """Return a lyric line in regular 12 pt, with two spaces and a bold italic cue if given."""
    runs = [Run(f"{text}  " if cue else text, BODY)]
    if cue:
        runs.append(Run(cue, CUE, bold=True, italic=True))
    return Line(runs=tuple(runs), break_size=BODY)


def chord_line(text: str) -> Line:
    """Return a chord line typed as one bold run (a chord-only line, or chords placed by eye)."""
    return Line(runs=(Run(text, BODY, bold=True),), break_size=BODY, break_bold=True)


def _widths() -> Widths:
    """Return the 12 pt bold spacing widths."""
    fine = tuple((size, text_width(" ", size, Face.BOLD)) for size in FINE_SPACE_SIZES_PT)
    return Widths(space=text_width(" ", BODY, Face.BOLD), fine=fine, hyphen=10668)


def chords(words: str, marks: Mapping[int, str]) -> Line:
    """Return a chord line that puts ``marks[i]`` over letter ``i`` of the lyric ``words``.

    A mark whose index is past the end of ``words`` sits that many regular spaces after it.
    """
    widths = _widths()
    space = text_width(" ", BODY)
    runs: list[Run] = []
    x = 0
    for index, name in sorted(marks.items()):
        if index <= len(words):
            wanted = text_width(words[:index], BODY) if index else 0
        else:
            wanted = text_width(words, BODY) + (index - len(words)) * space
        gap = fill_gap(wanted - x, widths, min_spaces=1 if runs else 0)
        if gap.spaces:
            runs.append(Run(" " * gap.spaces, BODY, bold=True))
        if gap.fine_pt is not None:
            runs.append(Run(" ", gap.fine_pt, bold=True))
        runs.append(Run(name, BODY, bold=True))
        x += gap.width(widths) + text_width(name, BODY, Face.BOLD)
    return Line(runs=tuple(runs), break_size=BODY, break_bold=True)


def note(head: str, rest: str = "", bold_chords: str = "", after: str = "") -> Line:
    """Return a one-line note (rules document 2.7).

    A bold italic head (``intro:``), italic words, bold chords, then italic words again.
    """
    runs = [Run(head, BODY, bold=True, italic=True)]
    if rest:
        runs.append(Run(f" {rest}", BODY, italic=True))
    if bold_chords:
        runs.append(Run(f"  {bold_chords}", BODY, bold=True))
    if after:
        runs.append(Run(f" {after}", BODY, italic=True))
    return Line(runs=tuple(runs), break_size=BODY)


def ccli(text: str = "") -> Line:
    """Return a 6 pt CCLI line; the default is the Lorem samples' shape."""
    line = text or (
        f"CCLI Song # 0000000 {COPYRIGHT_SIGN} 0000 Lorem Ipsum Publishing CCLI License # 00000"
    )
    return Line(runs=(Run(line, 6),), break_size=6)


def chart(*lines: Line, column_break_at: int | None = None) -> Document:
    """Return a document of ``lines``; ``column_break_at`` starts a new column at that line."""
    paragraphs: tuple[Paragraph, ...]
    if column_break_at is None:
        paragraphs = (Paragraph(lines=lines),)
    else:
        paragraphs = (
            Paragraph(lines=lines[:column_break_at]),
            Paragraph(lines=lines[column_break_at:], column_break_before=True),
        )
    return Document(paragraphs=paragraphs, page=PageSetup())
```

Create `tests/unit/test_importers_classify.py`:

```python
"""Unit tests for :mod:`songsheets.importers.classify` (spec sections 4.1 and 12.3)."""

import pytest

from songsheets.docx_io import Line as DocxLine
from songsheets.docx_io import Run
from songsheets.importers.classify import Role, classify, has_chord_lines, is_house_chart
from songsheets.importers.lines import text_lines, word_lines
from tests.chart_helpers import (
    authors,
    ccli,
    chart,
    chord_line,
    chords,
    label,
    lyric,
    note,
    spacer,
    title,
)


def roles(*lines: DocxLine, house: bool = True) -> list[Role]:
    """Return the role of each line of a chart built from ``lines``."""
    return [classify(line, house=house) for line in word_lines(chart(*lines))]


class TestClassify:
    """Tests of :func:`songsheets.importers.classify.classify`."""

    def test_house_lines_are_read_by_their_formatting(self) -> None:
        """When a house chart's lines are classified, each should get its role by formatting.

        Function under test: :func:`songsheets.importers.classify.classify`
        """
        # Arrange & Act
        found = roles(
            spacer(),
            label("Verse 1", "lorem solum"),
            label("Turn"),
            chords("Lorem ipsum", {0: "G", 6: "C"}),
            lyric("Lorem ipsum"),
            chord_line("G   C | D"),
            note("intro:", "lorem", "G C D"),
            ccli(),
        )

        # Assert
        assert found == [
            Role.BLANK,
            Role.LABEL,
            Role.LABEL,
            Role.CHORDS,
            Role.LYRIC,
            Role.CHORDS,
            Role.NOTE,
            Role.CCLI,
        ]

    def test_a_reading_heading_is_not_a_chord_line(self) -> None:
        """When a bold label is followed by regular text, neither should be a chord line.

        Function under test: :func:`songsheets.importers.classify.classify`
        """
        # Arrange & Act
        found = roles(label("Reading"), lyric("Lorem ipsum dolor sit amet"))

        # Assert
        assert found == [Role.LABEL, Role.LYRIC]

    def test_loose_lines_are_read_by_their_content(self) -> None:
        """When a text file's lines are classified, each should get its role by content.

        Function under test: :func:`songsheets.importers.classify.classify`
        """
        # Arrange
        lines = text_lines("Verse 1:\nG    C  | D  x2\nLorem ipsum\n\nCCLI Song # 0000000")

        # Act
        found = [classify(line, house=False) for line in lines]

        # Assert
        assert found == [Role.LABEL, Role.CHORDS, Role.LYRIC, Role.BLANK, Role.CCLI]


class TestIsHouseChart:
    """Tests of :func:`songsheets.importers.classify.is_house_chart`."""

    def test_a_bold_chord_line_over_a_regular_lyric_is_a_house_chart(self) -> None:
        """When a bold chord line sits over a regular lyric, the file should be a house chart.

        Function under test: :func:`songsheets.importers.classify.is_house_chart`
        """
        # Arrange
        lines = word_lines(chart(title("Lorem"), chords("Lorem", {0: "G"}), lyric("Lorem")))

        # Act & Assert
        assert is_house_chart(lines)

    def test_regular_chord_lines_are_not_a_house_chart(self) -> None:
        """When the chord lines are not bold, the file should not be a house chart.

        Function under test: :func:`songsheets.importers.classify.is_house_chart`
        """
        # Arrange
        plain = DocxLine(runs=(Run("G     C", 12),), break_size=12)
        lines = word_lines(chart(title("Lorem"), plain, lyric("Lorem ipsum")))

        # Act & Assert
        assert not is_house_chart(lines)
        assert has_chord_lines(lines, house=False)

    def test_a_lyrics_sheet_has_no_chord_lines(self) -> None:
        """When a file holds only words, it should have no chord lines either way.

        Function under test: :func:`songsheets.importers.classify.has_chord_lines`
        """
        # Arrange
        lines = word_lines(chart(title("Lorem"), authors("Ipsum"), spacer(), lyric("Dolor")))

        # Act & Assert
        assert not is_house_chart(lines)
        assert not has_chord_lines(lines, house=False)

    @pytest.mark.parametrize("house", [True, False])
    def test_the_title_is_never_a_chord_line(self, house: bool) -> None:
        """When the title looks like a chord, has_chord_lines should not count it.

        Function under test: :func:`songsheets.importers.classify.has_chord_lines`
        """
        # Arrange
        lines = word_lines(chart(title("Am"), spacer(), lyric("Lorem")))

        # Act & Assert
        assert not has_chord_lines(lines, house=house)
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_classify.py -q --no-testmon
```

Expected: a collection error, `ModuleNotFoundError: No module named 'songsheets.importers.classify'`.

- [x] **Step 3: Write the implementation**

Create `src/songsheets/importers/classify.py`:

```python
"""Say what each line of a chart is: blank, a label, chords, words, a note or the CCLI line.

A house chart is read by its formatting (rules document 2.3): chord lines and labels are
bold, notes and cues are italic, words are regular, so a bold line whose first word is a
chord is a chord line and any other bold line a label. A loosely formatted chart or a text
file has no such formatting, so it is read by content: a line of chords, bars and repeat
marks only is a chord line, a line that starts with a known label word is a label, and
anything else is words.
"""

from __future__ import annotations

import enum
import re
from collections.abc import Sequence
from itertools import pairwise

from songsheets.importers.labels import looks_like_label
from songsheets.importers.lines import SourceLine
from songsheets.importers.marks import is_chord, is_chord_line_word

_CCLI = re.compile(rf"\s*(?:CCLI\b|{chr(0xA9)}|\(c\))", re.IGNORECASE)


class Role(enum.Enum):
    """What a line of a chart is."""

    BLANK = "blank"
    CCLI = "ccli"
    NOTE = "note"
    LABEL = "label"
    CHORDS = "chords"
    LYRIC = "lyric"


def _first_word(line: SourceLine) -> str:
    """Return the first word of a line, up to a space or the first italic character."""
    shown = line.visible()
    end = shown[0]
    while end < len(line.text) and not line.text[end].isspace() and not line.styles[end].italic:
        end += 1
    return line.text[shown[0] : end]


def classify(line: SourceLine, *, house: bool) -> Role:
    """Return what ``line`` is, read by formatting (``house``) or by content."""
    style = line.first_style()
    if style is None:
        return Role.BLANK
    if _CCLI.match(line.text):
        return Role.CCLI
    if house:
        if style.italic:
            return Role.NOTE
        if style.bold:
            first = _first_word(line)
            return Role.CHORDS if is_chord_line_word(first) else Role.LABEL
        return Role.LYRIC
    words = line.text.split()
    if all(is_chord_line_word(word) for word in words) and any(is_chord(w) for w in words):
        return Role.CHORDS
    if looks_like_label(line.text):
        return Role.LABEL
    return Role.LYRIC


def is_house_chart(lines: Sequence[SourceLine]) -> bool:
    """Return whether a Word file is a house chart: a bold chord line over a regular lyric.

    The first line is the title and is not looked at.
    """
    for above, below in pairwise(lines[1:]):
        style, under = above.first_style(), below.first_style()
        if style is None or under is None or style.italic or not style.bold:
            continue
        if is_chord(_first_word(above)) and not under.bold and not under.italic:
            return True
    return False


def has_chord_lines(lines: Sequence[SourceLine], *, house: bool) -> bool:
    """Return whether any line after the title is a chord line."""
    return any(classify(line, house=house) is Role.CHORDS for line in lines[1:])
```

- [x] **Step 4: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_classify.py -q --no-testmon
uv run ruff check src/songsheets/importers/classify.py tests/chart_helpers.py tests/unit/test_importers_classify.py
uv run ruff format --check src/songsheets/importers/classify.py tests/chart_helpers.py tests/unit/test_importers_classify.py
uv run mypy
uv run lint-imports
```

Expected: `8 passed`; ruff, mypy and lint-imports clean.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/importers/classify.py tests/chart_helpers.py tests/unit/test_importers_classify.py
```

```bash
git commit -m "feat(importers): tell label, chord, lyric, note and CCLI lines apart"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`d70fa0f`):** diverged — a bold line is a chord line only when every non-italic word is a chord-line word (`_all_chord_words`); reason: deep review part A Minor 6 (`be9421c`).

### Task 10: Reading a chart into a song source

Spec section 4.1 (the whole house-chart table), 4.5 (the reference key), decision D20, and
the chart rows of 12.3. `read_chart` puts the earlier tasks together:

- **Header.** The lines before the first blank line (or before the first chord line or known
  label) are the header: the first line is the title; an italic line (any line, on a loose
  chart) before the road map line is the authors line; `read_header_line` finds the road map
  line. Any other header line is noted by line number, never guessed at. On a loose chart or
  text file a title `Lorem by Ipsum` is split at `by`, noted as a guess (probe P5 showed why).
- **Reference key.** A numbers chart takes `ImportOptions.numbers_key` (the caller picks the
  folder's most recently saved plain keyed chart, decision D20), else C, noted; a filled-in
  `Key:` on it is one Sunday's key, ignored and noted. A keyed or loose chart takes its `Key:`
  line, else the first key its file name gives; a capo name makes that a noted guess; a minor
  key becomes its relative major, noted (`D, from Bm`); no key at all is an error.
- **Body.** A blank line ends a section; a label starts one, its cue (the italic part, or text
  after two spaces) becoming the section's first `{comment_italic}`; a chord line pairs with
  the lyric line under it, or is a chord-only line; a note is a comment of the open section,
  or of the song when none is open. Words before any label go in a section named `Verse`,
  noted. A chord line in a `Reading` section is an error naming the line.
- **Key change.** On a keyed chart a `modulate to A` cue (a label cue or a note) gives the
  section it starts, or the next one, `key="A"` and is taken out of the cue (the build adds
  it back); a name with two keys and no such cue is noted. A numbers chart does not carry a
  key change (spec 4.5): its cue stays a comment, noted.
- **CCLI line.** The last CCLI line is read with `read_ccli_line`; no line, or an unknown
  shape, is noted "CCLI line not read" and leaves `{ccli}` and `{copyright}` empty. A license
  number other than `ImportOptions.ccli_license` is noted without the number. The CCLI line's
  `w. by` authors fill `{composer}` only when there is no authors line.
- Every song is passed through `checked_song`.

**Files:**

- Create: `src/songsheets/importers/chart.py`
- Test: `tests/unit/test_importers_chart.py` (create)

**Interfaces:**

- Consumes: everything from Tasks 1 to 9: `read_ccli_line`, `Role`, `classify`,
  `read_header_line`, `HeaderLine`, `read_label`, `split_cue`, `SourceLine`, `Spelling`,
  `chord_only_line`, `chord_tokens`, `note_text`, `pair_line`, `read_chart_name`,
  `ChartName`, `major_key`, `Imported`, `ImportOptions`, `NoteList`, `SongImportError`,
  `SourceKind`, `checked_song`.
- Produces:
  - `read_chart(lines: Sequence[SourceLine], *, house: bool, kind: SourceKind, file_name: str, options: ImportOptions) -> Imported`
    (raises `SongImportError`). `Imported.key_origin` is one of `"<key>, from the Key: line"`,
    `"<key>, from the file name"`, `"<key>, from <minor> in the file name"`,
    `"<key>, from the keyed chart given"`, `"C, no keyed chart given"`.

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_importers_chart.py`:

```python
"""Unit tests for :mod:`songsheets.importers.chart` (spec sections 4.1, 4.5 and 12.3).

Every chart is built in code from Lorem Ipsum lines (``tests/chart_helpers.py``).
"""

from dataclasses import replace

import pytest

from songsheets.chordpro import ChordMark, Line, LineKind, Section, SectionKind, Song
from songsheets.docx_io import Document
from songsheets.docx_io import Line as DocxLine
from songsheets.importers.chart import read_chart
from songsheets.importers.lines import text_lines, word_lines
from songsheets.importers.result import (
    Imported,
    ImportOptions,
    NoteKind,
    SongImportError,
    SourceKind,
)
from tests.chart_helpers import (
    authors,
    ccli,
    chart,
    chord_line,
    chords,
    label,
    lyric,
    note,
    roadmap,
    spacer,
    title,
)

HOUSE = SourceKind.HOUSE_CHART
DEGREE_SIGN = chr(0xB0)


def imported(
    document: Document, file_name: str = "Lorem Ipsum - G.docx", **options: str
) -> Imported:
    """Return what read_chart gives for a house chart."""
    return read_chart(
        word_lines(document),
        house=True,
        kind=HOUSE,
        file_name=file_name,
        options=ImportOptions(**options),
    )


def lyric_line(text: str, *marks: tuple[int, str]) -> Line:
    """Return a song source lyric line with chords at the given indexes."""
    return Line(LineKind.LYRIC, text, tuple(ChordMark(i, name) for i, name in marks))


def notes_of(result: Imported) -> list[tuple[NoteKind, str]]:
    """Return each note as (kind, text)."""
    return [(found.kind, found.text) for found in result.notes]


def verse(*lines: DocxLine) -> tuple[DocxLine, ...]:
    """Return a header (title, authors, road map, spacer) followed by ``lines``."""
    return (title("Lorem Ipsum"), authors("Dolor Sit"), roadmap("V1-C"), spacer(), *lines)


class TestReadChartWholeSong:
    """Tests of :func:`songsheets.importers.chart.read_chart` on a whole chart."""

    def test_a_numbers_chart_becomes_letters_in_the_reference_key(self) -> None:
        """When a numbers chart is read with reference key G, it should hold letters in G.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            title("Lorem Ipsum"),
            authors("Dolor Sit, Amet Consectetur"),
            roadmap("V1-C-V1", tempo="64", key=""),
            spacer(),
            label("Verse 1", "lorem solum"),
            chords("Lorem ipsum dolor", {0: "1", 6: "4", 12: "5"}),
            lyric("Lorem ipsum dolor"),
            chords("Sit amet", {0: "6m", 4: "2m7"}),
            lyric("Sit amet", "cresc."),
            spacer(),
            label("Chorus"),
            chords("Dolor sit amet", {0: "4", 6: "1/3"}),
            lyric("Dolor sit amet"),
            spacer(),
            ccli(),
        )

        # Act
        result = imported(document, "Lorem Ipsum - #.docx", numbers_key="G")

        # Assert
        verse_one = Section(
            SectionKind.VERSE,
            "Verse 1",
            (
                Line(LineKind.COMMENT, text="lorem solum"),
                lyric_line("Lorem ipsum dolor", (0, "G"), (6, "C"), (12, "D")),
                Line(
                    LineKind.LYRIC,
                    "Sit amet  ",
                    (ChordMark(0, "Em"), ChordMark(4, "Am7"), ChordMark(10, "cresc.", True)),
                ),
            ),
        )
        chorus = Section(
            SectionKind.CHORUS,
            "Chorus",
            (lyric_line("Dolor sit amet", (0, "C"), (6, "G/B")),),
        )
        assert result.song == Song(
            title="Lorem Ipsum",
            composer="Dolor Sit, Amet Consectetur",
            copyright="0000 Lorem Ipsum Publishing",
            ccli="0000000",
            key="G",
            tempo="64",
            roadmap="V1-C-V1",
            body=(verse_one, chorus),
        )
        assert (result.kind, result.numbers) == (HOUSE, True)
        assert result.key_origin == "G, from the keyed chart given"
        assert result.notes == ()

    def test_a_loose_word_chart_is_read_by_content(self) -> None:
        """When a Word chart has no house formatting, read_chart should read it by content.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """

        # Arrange
        def regular(line: DocxLine) -> DocxLine:
            runs = tuple(replace(run, bold=False, italic=False) for run in line.runs)
            return replace(line, runs=runs)

        document = chart(
            *(
                regular(line)
                for line in (
                    title("Lorem Ipsum"),
                    roadmap("Key: G"),
                    spacer(),
                    label("VERSE 1:"),
                    chords("Lorem ipsum dolor", {0: "G", 6: "C"}),
                    lyric("Lorem ipsum dolor"),
                )
            )
        )

        # Act
        result = read_chart(
            word_lines(document),
            house=False,
            kind=SourceKind.LOOSE_CHART,
            file_name="Lorem Ipsum.docx",
            options=ImportOptions(),
        )

        # Assert
        assert result.song.key == "G"
        assert result.song.body == (
            Section(
                SectionKind.VERSE,
                "Verse 1",
                (lyric_line("Lorem ipsum dolor", (0, "G"), (6, "C")),),
            ),
        )

    def test_a_text_chart_splits_its_title_and_reads_its_key_line(self) -> None:
        """When a chords-over-words text file is read, its ``by`` and ``Key:`` should be read.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem Ipsum by Dolor Sit\nKey: C\n\nVerse\nC     G\nLorem ipsum\n"

        # Act
        result = read_chart(
            text_lines(text),
            house=False,
            kind=SourceKind.TEXT_CHART,
            file_name="Lorem Ipsum chords.txt",
            options=ImportOptions(),
        )

        # Assert
        assert (result.song.title, result.song.composer, result.song.key) == (
            "Lorem Ipsum",
            "Dolor Sit",
            "C",
        )
        assert result.song.body == (
            Section(SectionKind.VERSE, "Verse", (lyric_line("Lorem ipsum", (0, "C"), (6, "G")),)),
        )
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.GUESSED, NoteKind.LEFT_OUT]


class TestReadChartReferenceKey:
    """Tests of how :func:`songsheets.importers.chart.read_chart` finds the reference key."""

    @pytest.mark.parametrize(
        ("file_name", "key", "origin", "note_kinds"),
        [
            ("Lorem - G.docx", "G", "G, from the file name", []),
            ("Lorem - Bm.docx", "D", "D, from Bm in the file name", [NoteKind.CHANGED]),
            ("Lorem - Eb (C capo 3).docx", "Eb", "Eb, from the file name", [NoteKind.GUESSED]),
        ],
    )
    def test_a_keyed_chart_takes_its_key_from_its_name(
        self, file_name: str, key: str, origin: str, note_kinds: list[NoteKind]
    ) -> None:
        """When a keyed chart has no ``Key:`` line, its key should come from its file name.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(label("Verse 1"), chords("Lorem", {0: "D"}), lyric("Lorem")))

        # Act
        result = imported(document, file_name)

        # Assert
        assert (result.song.key, result.key_origin) == (key, origin)
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.LEFT_OUT, *note_kinds]

    def test_a_key_line_wins_over_the_name(self) -> None:
        """When a keyed chart has a ``Key:`` line, that key should be used and a clash noted.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            title("Lorem"),
            roadmap("V1", key="A"),
            spacer(),
            label("Verse 1"),
            chords("Lorem", {0: "A"}),
            lyric("Lorem"),
            ccli(),
        )

        # Act
        result = imported(document, "Lorem - G.docx")

        # Assert
        assert (result.song.key, result.key_origin) == ("A", "A, from the Key: line")
        assert notes_of(result) == [(NoteKind.GUESSED, "the Key: line says A and the file name G")]

    def test_a_numbers_chart_ignores_a_filled_in_key(self) -> None:
        """When a numbers chart says ``Key: G``, the key given by the caller should be used.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            title("Lorem"),
            roadmap("V1", key="G"),
            spacer(),
            label("Verse 1"),
            chords("Lorem", {0: "1"}),
            lyric("Lorem"),
            ccli(),
        )

        # Act
        result = imported(document, "Lorem - #.docx", numbers_key="D")

        # Assert
        assert result.song.key == "D"
        assert result.song.body[0] == Section(
            SectionKind.VERSE, "Verse 1", (lyric_line("Lorem", (0, "D")),)
        )
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.LEFT_OUT]
        assert "Key: G" in result.notes[0].text

    def test_a_numbers_chart_with_no_key_given_is_in_c(self) -> None:
        """When no keyed chart is given for a numbers chart, the reference key should be C.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(label("Verse 1"), chords("Lorem", {0: "5"}), lyric("Lorem")), ccli()
        )

        # Act
        result = imported(document, "Lorem - #.docx")

        # Assert
        assert (result.song.key, result.key_origin) == ("C", "C, no keyed chart given")
        assert result.song.body[0].lines == (lyric_line("Lorem", (0, "G")),)  # type: ignore[union-attr]
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.GUESSED]

    def test_a_keyed_chart_with_no_key_anywhere_is_an_error(self) -> None:
        """When a keyed chart has no ``Key:`` line and its name gives no key, it should raise.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(label("Verse 1"), chords("Lorem", {0: "G"}), lyric("Lorem")))

        # Act & Assert
        with pytest.raises(SongImportError, match="no key"):
            imported(document, "Lorem Ipsum.docx")


class TestReadChartSections:
    """Tests of how :func:`songsheets.importers.chart.read_chart` reads labels and sections."""

    def test_labels_are_spelled_the_house_way_and_noted(self) -> None:
        """When labels are spelled another way or unknown, they should be written and noted.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("verse 1"),
                lyric("Lorem"),
                spacer(),
                label("Prechorus"),
                lyric("Ipsum"),
                spacer(),
                label("Turn"),
                lyric("Dolor"),
            ),
            spacer(),
            ccli(),
        )

        # Act
        result = imported(document)

        # Assert
        assert [item.label for item in result.song.body] == ["Verse 1", "Pre-Chorus", "Turn"]  # type: ignore[union-attr]
        assert [kind for kind, _ in notes_of(result)] == [
            NoteKind.CHANGED,
            NoteKind.CHANGED,
            NoteKind.GUESSED,
        ]

    def test_a_long_unknown_label_is_named_by_two_words_at_most(self) -> None:
        """When a bold line of words is read as a label, notes should name two words at most.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(label("Lorem ipsum dolor sit"), lyric("lo - rem")), ccli())

        # Act
        result = imported(document)

        # Assert
        assert result.song.body[0].label == "Lorem ipsum dolor sit"  # type: ignore[union-attr]
        assert notes_of(result) == [
            (NoteKind.GUESSED, "line 5: unknown label Lorem ipsum ... kept as written"),
            (NoteKind.CHANGED, "Lorem ipsum ..., line 6: joined 1 word(s) split by spaced hyphens"),
        ]

    def test_a_reading_section_holds_its_text(self) -> None:
        """When a chart has a ``Reading`` section, it should become one, with nothing noted.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(label("Reading"), lyric("Lorem ipsum dolor sit amet")), ccli())

        # Act
        result = imported(document)

        # Assert
        assert result.song.body == (
            Section(SectionKind.READING, "Reading", (lyric_line("Lorem ipsum dolor sit amet"),)),
        )
        assert result.notes == ()

    def test_a_chord_in_a_reading_section_is_an_error(self) -> None:
        """When a ``Reading`` section has a chord line, read_chart should raise naming it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(label("Reading"), chords("Lorem", {0: "G"}), lyric("Lorem")))

        # Act & Assert
        with pytest.raises(SongImportError, match="line 6: a Reading section carries no chords"):
            imported(document)

    def test_an_intro_section_and_an_intro_note(self) -> None:
        """When an intro is a labeled chord line or a one-line note, each should keep its form.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                note("intro:", bold_chords="G C D", after="x2"),
                label("Intro"),
                chord_line("G   C | D"),
                spacer(),
                label("Verse 1"),
                lyric("Lorem"),
            ),
            ccli(),
        )

        # Act
        result = imported(document)

        # Assert
        assert result.song.body == (
            Line(LineKind.COMMENT, text="intro: [G] [C] [D] x2"),
            Section(
                SectionKind.VERSE,
                "Intro",
                (Line(LineKind.CHORDS_ONLY, tokens=("G", "C", "|", "D")),),
            ),
            Section(SectionKind.VERSE, "Verse 1", (lyric_line("Lorem"),)),
        )

    def test_words_before_any_label_go_in_a_verse(self) -> None:
        """When words come before any label, they should be put in a ``Verse`` and noted.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(chords("Lorem", {0: "G"}), lyric("Lorem")), ccli())

        # Act
        result = imported(document)

        # Assert
        assert result.song.body == (
            Section(SectionKind.VERSE, "Verse", (lyric_line("Lorem", (0, "G")),)),
        )
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.GUESSED]

    def test_a_chord_over_the_indent_of_a_word_chart_is_a_lead_in(self) -> None:
        """When a Word chart's line starts with a chord over its indent, it should be a lead-in.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        words = "    Lorem ipsum"
        document = chart(
            *verse(label("Verse 1"), chords(words, {0: "D", 10: "G"}), lyric(words)), ccli()
        )

        # Act
        result = imported(document)

        # Assert
        assert result.song.body[0].lines == (  # type: ignore[union-attr]
            Line(LineKind.LYRIC, "Lorem ipsum", (ChordMark(6, "G"),), lead_in=ChordMark(0, "D")),
        )

    def test_old_diminished_spellings_become_dim(self) -> None:
        """When a chart writes C and the degree sign, or ``Co7``, the source should hold ``dim``.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        marks = {0: "C" + DEGREE_SIGN, 6: "Co7"}
        document = chart(
            *verse(label("Verse 1"), chords("Lorem ipsum", marks), lyric("Lorem ipsum")), ccli()
        )

        # Act
        result = imported(document)

        # Assert
        assert result.song.body[0].lines == (  # type: ignore[union-attr]
            lyric_line("Lorem ipsum", (0, "Cdim"), (6, "Cdim7")),
        )


class TestReadChartKeyChange:
    """Tests of how :func:`songsheets.importers.chart.read_chart` reads a key change."""

    def test_a_modulate_cue_sets_the_section_key(self) -> None:
        """When a ``- G,A`` chart's second chorus says ``modulate to A``, it should be in A.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        lines = (
            *verse(
                label("Verse 1"),
                chords("Lorem", {0: "G"}),
                lyric("Lorem"),
                spacer(),
                label("Chorus"),
                chords("Dolor", {0: "C"}),
                lyric("Dolor"),
                spacer(),
            ),
            label("Chorus", "modulate to A"),
            chords("Dolor", {0: "D"}),
            lyric("Dolor"),
            spacer(),
            ccli(),
        )
        document = chart(*lines, column_break_at=12)

        # Act
        result = imported(document, "Lorem - G,A.docx")

        # Assert
        assert result.song.key == "G"
        assert result.song.body[2] == Section(
            SectionKind.CHORUS, "Chorus", (lyric_line("Dolor", (0, "D")),), key="A"
        )
        assert result.notes == ()

    def test_a_modulate_note_before_a_section_sets_its_key(self) -> None:
        """When a ``modulate to`` note stands before a section, that section should change key.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(label("Verse 1"), lyric("Lorem"), spacer(), note("modulate to Bm")),
            label("Chorus"),
            chords("Dolor", {0: "D"}),
            lyric("Dolor"),
            ccli(),
        )

        # Act
        result = imported(document)

        # Assert
        assert result.song.body[1].key == "D"  # type: ignore[union-attr]
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.CHANGED]

    def test_two_keys_in_the_name_and_no_cue_is_noted(self) -> None:
        """When the name gives two keys and no cue is found, read_chart should note it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(label("Verse 1"), lyric("Lorem")), ccli())

        # Act
        result = imported(document, "Lorem - G,A.docx")

        # Assert
        assert notes_of(result) == [
            (NoteKind.LEFT_OUT, "the file name gives two keys but no 'modulate to' cue was found")
        ]

    def test_a_numbers_chart_does_not_carry_a_key_change(self) -> None:
        """When a numbers chart has a ``modulate to`` cue, it should stay a comment and be noted.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(label("Chorus", "modulate to A"), chords("Dolor", {0: "1"}), lyric("Dolor")),
            ccli(),
        )

        # Act
        result = imported(document, "Lorem - #.docx", numbers_key="G")

        # Assert
        assert result.song.body[0].key is None  # type: ignore[union-attr]
        assert result.song.body[0].lines[0] == Line(LineKind.COMMENT, text="modulate to A")  # type: ignore[union-attr]
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.LEFT_OUT]


class TestReadChartHeaderAndCcli:
    """Tests of how :func:`songsheets.importers.chart.read_chart` reads the header and CCLI line."""

    def test_no_ccli_line_and_an_extra_header_line(self) -> None:
        """When the CCLI line is missing or a header line is extra, both should be noted.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            title("Lorem"),
            authors("Dolor Sit"),
            lyric("Lorem ipsum"),
            roadmap("V1-C"),
            spacer(),
            label("Verse 1"),
            lyric("Lorem"),
        )

        # Act
        result = imported(document)

        # Assert
        assert result.song.body == (Section(SectionKind.VERSE, "Verse 1", (lyric_line("Lorem"),)),)
        assert result.song.roadmap == "V1-C"
        assert notes_of(result) == [
            (NoteKind.LEFT_OUT, "line 3: a header line that was not placed"),
            (NoteKind.LEFT_OUT, "CCLI line not read: the file has none"),
        ]

    def test_a_ccli_line_in_an_unknown_shape_is_left_out_whole(self) -> None:
        """When the CCLI line cannot be read, nothing from it should reach the source.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(label("Verse 1"), lyric("Lorem")), spacer(), ccli("CCLI Lorem 0000")
        )

        # Act
        result = imported(document)

        # Assert
        assert (result.song.ccli, result.song.copyright) == (None, None)
        assert notes_of(result) == [(NoteKind.LEFT_OUT, "line 8: CCLI line not read")]

    def test_a_different_license_is_noted_without_its_number(self) -> None:
        """When the CCLI line names another license number, it should be noted, not printed.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        line = f"CCLI Song # 0000000 {chr(0xA9)} 0000 Lorem Ipsum CCLI License: #99999"
        document = chart(*verse(label("Verse 1"), lyric("Lorem")), spacer(), ccli(line))

        # Act
        result = imported(document, ccli_license="00000")

        # Assert
        assert (result.song.ccli, result.song.copyright) == ("0000000", "0000 Lorem Ipsum")
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.LEFT_OUT]
        assert all("99999" not in found.text for found in result.notes)

    def test_authors_from_the_ccli_line_when_there_is_no_authors_line(self) -> None:
        """When the chart has no authors line, the CCLI line's ``w. by`` should give them.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        line = f"CCLI Song # 0000000 w. by Dolor Sit {chr(0xA9)} 0000 Lorem CCLI License # 00000"
        document = chart(
            title("Lorem"), roadmap("V1"), spacer(), label("Verse 1"), lyric("Lorem"), ccli(line)
        )

        # Act
        result = imported(document)

        # Assert
        assert result.song.composer == "Dolor Sit"
        assert result.song.copyright == "0000 Lorem"
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_chart.py -q --no-testmon
```

Expected: a collection error, `ModuleNotFoundError: No module named 'songsheets.importers.chart'`.

- [x] **Step 3: Write the implementation**

Create `src/songsheets/importers/chart.py`:

```python
"""Read a chart (house, loose Word, or chords-over-words text) into a song source.

The lines before the first blank line are the header: the title, the authors and the road
map line (rules document 2.1); a header line that is none of these is noted, never guessed
at. Then each label starts a section, which runs to the next blank line or label; a chord line
pairs with the lyric line under it; a note before a section or between sections stays a
comment of the song, and one inside a section a comment of that section. The CCLI line is
read last. See spec section 4.1 for each rule.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from songsheets.chordpro import Line, LineKind, Section, SectionKind, Song
from songsheets.chords import ChordError, parse_numbers
from songsheets.importers.ccli import CcliLine, read_ccli_line
from songsheets.importers.classify import Role, classify
from songsheets.importers.header import HeaderLine, read_header_line
from songsheets.importers.labels import read_label, split_cue
from songsheets.importers.lines import SourceLine
from songsheets.importers.marks import Spelling, chord_only_line, chord_tokens, note_text, pair_line
from songsheets.importers.names import ChartName, major_key, read_chart_name
from songsheets.importers.result import (
    Imported,
    ImportOptions,
    NoteList,
    SongImportError,
    SourceKind,
    checked_song,
)

_MODULATE = re.compile(r"[;,]?\s*modulate\s+to\s+(?P<key>[A-G][#b]?m?)\b\s*[;,]?", re.IGNORECASE)
_BY = re.compile(r"\s+by\s+")


def _shown(label: str) -> str:
    """Return a label as a note prints it: its first two words at most (spec section 7.1).

    In a house chart any bold line that does not start with a chord is a label, so a label
    may be a line of the song's words.
    """
    words = label.split()
    return " ".join(words[:2]) + (" ..." if len(words) > 2 else "")


@dataclass
class _Section:
    """A section being read."""

    label: str
    kind: SectionKind
    key: str | None
    lines: list[Line] = field(default_factory=list)


def _header_end(lines: Sequence[SourceLine], roles: Sequence[Role], start: int) -> int:
    """Return the index of the first line after the header that starts at ``start``."""
    end = start
    while end < len(lines):
        role = roles[end]
        if role in (Role.BLANK, Role.CHORDS, Role.CCLI):
            return end
        if role is Role.LABEL and read_label(split_cue(lines[end].text)[0]).known:
            return end
        end += 1
    return end


@dataclass
class _Header:
    """What the header of a chart holds."""

    title: str | None = None
    composer: str | None = None
    line: HeaderLine | None = None


def _read_header(
    lines: Sequence[SourceLine], roles: Sequence[Role], *, house: bool, notes: NoteList
) -> tuple[_Header, int]:
    """Read the header; return it and the index of the first body line."""
    header = _Header()
    shown = [index for index, role in enumerate(roles) if role is not Role.BLANK]
    if not shown:
        raise SongImportError("the file holds no text")
    first = shown[0]
    header.title = lines[first].text.strip()
    if not house:
        parts = _BY.split(header.title, maxsplit=1)
        if len(parts) == 2:
            header.title, header.composer = parts[0].strip(), parts[1].strip()
            notes.guessed(f"line {lines[first].number}: the title line was split at 'by'")
    end = _header_end(lines, roles, first + 1)
    for line in lines[first + 1 : end]:
        found = read_header_line(line.text)
        style = line.first_style()
        if found is not None and header.line is None:
            header.line = found
            for part in found.unread:
                notes.left_out(f"line {line.number}: the {part} in the road map line was not read")
        elif (
            header.composer is None
            and header.line is None
            and style is not None
            and (style.italic or not house)
        ):
            header.composer = line.text.strip()
            if not house:
                notes.guessed(f"line {line.number}: read as the authors line")
        else:
            notes.left_out(f"line {line.number}: a header line that was not placed")
    return header, end


def _spelling_kind(lines: Sequence[SourceLine], roles: Sequence[Role]) -> bool:
    """Return whether the chart is written in numbers, from its first chord."""
    for line, role in zip(lines, roles, strict=True):
        if role is not Role.CHORDS:
            continue
        for token in chord_tokens(line):
            if token.kind != "chord" or token.text == "N.C.":
                continue
            try:
                parse_numbers(token.text)
            except ChordError:
                return False
            return True
    return False


def _reference_key(
    *,
    numbers: bool,
    header: HeaderLine | None,
    name: ChartName | None,
    options: ImportOptions,
    notes: NoteList,
) -> tuple[str, str]:
    """Return the song's reference key and where it came from (spec 4.5, decision D20)."""
    written_key = header.key if header is not None else None
    if numbers:
        if written_key is not None:
            notes.left_out(
                f"Key: {written_key} on a numbers chart is one Sunday's key; it was not used"
            )
        if options.numbers_key is None:
            notes.guessed("reference key C: no plain keyed chart was given (decision D20)")
            return "C", "C, no keyed chart given"
        written, origin = options.numbers_key, "the keyed chart given"
    elif written_key is not None:
        written, origin = written_key, "the Key: line"
        if name is not None and name.keys and name.keys[0] != written_key:
            notes.guessed(f"the Key: line says {written_key} and the file name {name.keys[0]}")
    elif name is not None and name.keys:
        written, origin = name.keys[0], "the file name"
        if name.capo is not None:
            notes.guessed(f"the key {written} is a guess: the file name gives a capo")
    else:
        raise SongImportError("no key: the chart has no Key: line and its file name gives none")
    try:
        key, minor = major_key(written)
    except ChordError as error:
        raise SongImportError(f"the key {written!r} from {origin}: {error}") from error
    if minor:
        notes.changed(f"reference key {key}, from {written}")
        return key, f"{key}, from {written} in {origin}"
    return key, f"{key}, from {origin}"


def _ccli(
    lines: Sequence[SourceLine], roles: Sequence[Role], options: ImportOptions, notes: NoteList
) -> tuple[CcliLine | None, int]:
    """Read the last CCLI line; return its parts and the index where the body stops."""
    found = [index for index, role in enumerate(roles) if role is Role.CCLI]
    if not found:
        notes.left_out("CCLI line not read: the file has none")
        return None, len(lines)
    index = found[-1]
    for line, role in zip(lines[index + 1 :], roles[index + 1 :], strict=True):
        if role is not Role.BLANK:
            notes.left_out(f"line {line.number}: a line after the CCLI line that was not placed")
    parts = read_ccli_line(lines[index].text)
    if parts is None:
        notes.left_out(f"line {lines[index].number}: CCLI line not read")
    elif parts.license is not None and options.ccli_license not in (None, parts.license):
        notes.left_out("the CCLI line names a different license number; it was not kept")
    return parts, index


class _Body:
    """Reads the body of a chart, line by line, into sections and song-level lines."""

    def __init__(self, spelling: Spelling, notes: NoteList, *, house: bool) -> None:
        """Start with no sections."""
        self.spelling = spelling
        self.notes = notes
        self.house = house
        self.items: list[_Section | Line] = []
        self.current: _Section | None = None
        self.pending_key: str | None = None
        self.key_changed = False

    def where(self, line: SourceLine) -> str:
        """Return a note's place: the section label (if any) and the file line number."""
        label = f"{_shown(self.current.label)}, " if self.current is not None else ""
        return f"{label}line {line.number}"

    def take_key_change(self, text: str, line: SourceLine) -> str:
        """Act on a ``modulate to`` cue in ``text``; return the text with it taken out."""
        match = _MODULATE.search(text)
        if match is None:
            return text
        if self.spelling.numbers:
            self.notes.left_out(
                f"line {line.number}: the key change on a numbers chart is not carried into "
                "the source"
            )
            return text
        try:
            key, minor = major_key(match["key"])
        except ChordError as error:
            raise SongImportError(f"line {line.number}: {error}") from error
        if minor:
            self.notes.changed(f"line {line.number}: key change to {key}, from {match['key']}")
        self.pending_key = key
        self.key_changed = True
        return (text[: match.start()] + " " + text[match.end() :]).strip(" ;,")

    def label(self, line: SourceLine) -> None:
        """Start a section at a label line, with its cue as the section's first comment."""
        text = line.text
        italic = [i for i, style in enumerate(line.styles) if style.italic and self.house]
        bold_part = text[: italic[0]] if italic else text
        written, cue = split_cue(bold_part)
        if italic:
            cue = f"{cue} {text[italic[0] :].strip()}".strip()
        label = read_label(written)
        cue = self.take_key_change(cue, line)
        self.current = _Section(label.text, label.kind, self.pending_key)
        self.pending_key = None
        self.items.append(self.current)
        shown = _shown(label.text)
        if label.changed and label.known:
            self.notes.changed(f"line {line.number}: label written as {shown}")
        if not label.known:
            self.notes.guessed(f"line {line.number}: unknown label {shown} kept as written")
        if cue:
            self.current.lines.append(Line(kind=LineKind.COMMENT, text=cue))

    def note(self, line: SourceLine) -> None:
        """Keep a note line as a comment, after acting on any key change in it."""
        text = self.take_key_change(note_text(line, self.spelling), line)
        if text:
            self.append(Line(kind=LineKind.COMMENT, text=text))

    def open_for_words(self, line: SourceLine) -> None:
        """Open a section named ``Verse`` for words that come before any label, and note it."""
        if self.current is None:
            self.notes.guessed(f"line {line.number}: words outside any section put in a Verse")
            self.current = _Section("Verse", SectionKind.VERSE, self.pending_key)
            self.pending_key = None
            self.items.append(self.current)

    def append(self, item: Line) -> None:
        """Add a line to the open section, or to the song when no section is open."""
        if self.current is not None:
            self.current.lines.append(item)
        else:
            self.items.append(item)

    def chords(self, line: SourceLine, below: SourceLine | None) -> None:
        """Read a chord line, with the lyric line ``below`` it when there is one."""
        if self.current is not None and self.current.kind is SectionKind.READING:
            raise SongImportError(f"line {line.number}: a Reading section carries no chords")
        if below is None:
            self.append(chord_only_line(line, self.spelling))
            return
        self.open_for_words(below)
        self.append(pair_line(line, below, self.spelling, self.notes, self.where(below)))

    def lyric(self, line: SourceLine) -> None:
        """Read a lyric line that has no chord line above it."""
        self.open_for_words(line)
        self.append(pair_line(None, line, self.spelling, self.notes, self.where(line)))

    def body(self) -> tuple[Section | Line, ...]:
        """Return the sections and song-level lines read so far."""
        if self.pending_key is not None:
            self.notes.left_out(f"a key change to {self.pending_key} with no section after it")
        return tuple(
            Section(item.kind, item.label, tuple(item.lines), item.key)
            if isinstance(item, _Section)
            else item
            for item in self.items
        )


def read_chart(
    lines: Sequence[SourceLine],
    *,
    house: bool,
    kind: SourceKind,
    file_name: str,
    options: ImportOptions,
) -> Imported:
    """Read a chart's lines into a song source.

    ``house`` reads lines by their formatting (a house chart), otherwise by content.
    ``file_name`` gives the key when the chart has no ``Key:`` line.

    Raises:
        SongImportError: the chart cannot be read; the message names the line.

    """
    notes = NoteList()
    roles = [classify(line, house=house) for line in lines]
    header, start = _read_header(lines, roles, house=house, notes=notes)
    ccli, stop = _ccli(lines, roles, options, notes)
    body_lines, body_roles = lines[start:stop], roles[start:stop]
    numbers = _spelling_kind(body_lines, body_roles)
    name = read_chart_name(file_name)
    key, origin = _reference_key(
        numbers=numbers, header=header.line, name=name, options=options, notes=notes
    )
    reader = _Body(Spelling(numbers=numbers, key=key), notes, house=house)
    index = 0
    while index < len(body_lines):
        line, role = body_lines[index], body_roles[index]
        below = body_lines[index + 1] if index + 1 < len(body_lines) else None
        below_role = body_roles[index + 1] if below is not None else None
        if role is Role.BLANK:
            reader.current = None
        elif role is Role.LABEL:
            reader.label(line)
        elif role is Role.NOTE:
            reader.note(line)
        elif role is Role.CHORDS:
            paired = below_role is Role.LYRIC
            reader.chords(line, below if paired else None)
            index += 1 if paired else 0
        elif role is Role.LYRIC:
            reader.lyric(line)
        index += 1
    two_keys = name is not None and name.capo is None and len(name.keys) > 1
    if two_keys and not reader.key_changed and not numbers:
        notes.left_out("the file name gives two keys but no 'modulate to' cue was found")
    composer = header.composer
    if composer is None and ccli is not None:
        composer = ccli.composer
    song = Song(
        title=header.title,
        composer=composer,
        copyright=ccli.copyright if ccli is not None else None,
        ccli=ccli.ccli if ccli is not None else None,
        key=key,
        tempo=header.line.tempo if header.line is not None else None,
        roadmap=header.line.roadmap if header.line is not None else None,
        body=reader.body(),
    )
    return Imported(
        song=checked_song(song),
        kind=kind,
        numbers=numbers,
        key_origin=origin,
        notes=notes.all(),
    )
```

- [x] **Step 4: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_chart.py -q --no-testmon
uv run ruff check src/songsheets/importers/chart.py tests/unit/test_importers_chart.py
uv run ruff format --check src/songsheets/importers/chart.py tests/unit/test_importers_chart.py
uv run mypy
uv run lint-imports
```

Expected: `26 passed`; ruff, mypy and lint-imports clean.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/importers/chart.py tests/unit/test_importers_chart.py
```

```bash
git commit -m "feat(importers): read a chart into a song source"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`fef72dc`):** diverged — `_MODULATE` ends the key with `(?![\w#])` and reads it case-sensitively (`(?-i:...)`), with tests for sharp keys and a lowercase "modulate to a ..." cue; reason: the plan code read "modulate to F#" as F and aborted the import on "modulate to a higher key" (task review finding, same class as the coordinator ruling on Task 2). Later, the key clash note uses `same_key`; a major key the house list spells another way (`G#`) is respelled (`Ab`) with a CHANGED note; `read_chart` runs `withhold_license`; reason: deep review part A Minor 1 (`be9421c`), Minor 5 (`af76149`) and Important 2 (`2cc969a`). Later, `_shown` is gone: notes use `place_of` and an unknown label is "the label on line N is unknown; kept as written" (open question 1, option C); a `modulate to` cue reads the flat and sharp symbols (Important 4); a file starting with a chord line, the CCLI line or a line that is a section label alone (a label word with at most a number, `*`, a note in parentheses or a colon, and a cue) has no title and is noted; an earlier CCLI line in the body is noted (Minor 7); brackets and braces in the title, authors, label, cue, note and words become parentheses with a CHANGED note; reason: deep review part B Important 4, 5, 8 and Minor 7, the user's decisions of 2026-12-09 (`b4ce172`, `b49161e`, `c8d7094`, `a85eb65`). Later, a title that starts with a section word (`Bridge Lorem Ipsum`) stays the title, since only a whole line that is a label has none, and a file starting with a chord line is tested; `_header_end` uses the same whole-line check, so a bold header line starting with a section word does not end the header; reason: re-review of the review fixes, 2026-12-09.

### Task 11: Reading a lyrics sheet

Spec section 4.1 (labels, road map tokens), 4.3 (telling a slide sheet from a congregation
sheet by content) and 12.3 (the lyrics-sheet rows). Blocks of words are separated by blank
lines; a bold block is a chorus (a second bold block with other words is `Chorus 2`, noted).
On a slide sheet, plain blocks in a row run together into one verse until a chorus block, a
repeat marker line or a blank-slide note (`[instrumental: blank slide]`) ends it, and the
verses are numbered in order; the grouping is noted as a guess, so a hymn with no chorus that
becomes one long verse is flagged for a person (the user's answer of 2026-12-08, open
question 2, option B; it changes the spec 12.3 row "Lyrics sheet imported with no chords",
which says each plain block is a verse of its own). The slide breaks inside a joined verse are
kept as far as the source can keep them: the slide sheet cuts a section into slides of four
lines (one or two left over join the slide before, the `compose` plan's `split_blocks`), so a
verse whose slides follow that rule rebuilds the same, and one whose slides do not is noted
(open question 5). On a congregation sheet each plain block is a verse of its own (it
prints one block per section). Repeat markers give the road map: `(Chorus)` is
`C`, `(Chorus x2)` is `CC`, `(x2)` doubles the block above it, through `profile`'s road map
table. A sheet with markers is a slide sheet; one with no markers and a block longer than six
lines is a congregation sheet and gets no road map, noted; one with neither is read as a slide
sheet, noted. The source has no `{key}` (spec 4.1: a words-only source).

**Files:**

- Create: `src/songsheets/importers/lyrics_sheet.py`
- Test: `tests/unit/test_importers_lyrics_sheet.py` (create)

**Interfaces:**

- Consumes: `read_ccli_line` (Task 4), `Role`, `classify` (Task 9), `read_label` (Task 3),
  `SourceLine` (Task 7), `clean_lyric` (Task 6), `Imported`, `ImportOptions`, `NoteList`,
  `SongImportError`, `SourceKind`, `checked_song` (Task 1), `profile.ROADMAP_TOKENS`.
- Produces:
  - `read_lyrics_sheet(lines: Sequence[SourceLine], options: ImportOptions) -> Imported`
    (kind `SLIDE_SHEET` or `CONGREGATION_SHEET`; raises `SongImportError` for a sheet with
    no words)

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_importers_lyrics_sheet.py`:

```python
"""Unit tests for :mod:`songsheets.importers.lyrics_sheet` (spec sections 4.1 and 12.3)."""

from songsheets.chordpro import Line, LineKind, Section, SectionKind
from songsheets.docx_io import Document, Run
from songsheets.docx_io import Line as DocxLine
from songsheets.importers.lines import word_lines
from songsheets.importers.lyrics_sheet import read_lyrics_sheet
from songsheets.importers.result import Imported, ImportOptions, NoteKind, SourceKind
from tests.chart_helpers import authors, ccli, chart, spacer, title


def words(text: str, *, bold: bool = False) -> DocxLine:
    """Return a 14 pt lyrics-sheet line, bold for a chorus."""
    return DocxLine(runs=(Run(text, 14, bold=bold),), break_size=14, break_bold=bold)


def marker(text: str) -> DocxLine:
    """Return a bold 12 pt repeat marker line."""
    return DocxLine(runs=(Run(text, 12, bold=True),), break_size=7)


def note(text: str) -> DocxLine:
    """Return an italic 12 pt note line, such as a blank-slide note."""
    return DocxLine(runs=(Run(text, 12, italic=True),), break_size=12)


def sheet(*body: DocxLine) -> Document:
    """Return a lyrics sheet: title, authors, spacer, ``body``, spacer, CCLI line."""
    return chart(title("Lorem Ipsum"), authors("Dolor Sit"), spacer(), *body, spacer(), ccli())


def read(document: Document) -> Imported:
    """Return what read_lyrics_sheet gives for ``document``."""
    return read_lyrics_sheet(word_lines(document), ImportOptions())


def lines(*texts: str) -> tuple[Line, ...]:
    """Return song source lyric lines with no chords."""
    return tuple(Line(LineKind.LYRIC, text) for text in texts)


class TestReadLyricsSheet:
    """Tests of :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`."""

    def test_a_slide_sheet_gives_sections_and_a_road_map(self) -> None:
        """When a slide sheet has verses, a bold chorus and markers, they should give a road map.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(
            words("Lorem ipsum"),
            words("Dolor sit"),
            spacer(),
            words("Amet lorem", bold=True),
            words("Ipsum dolor", bold=True),
            spacer(),
            words("Sit amet"),
            marker("(Chorus x2)"),
        )

        # Act
        result = read(document)

        # Assert
        assert result.kind is SourceKind.SLIDE_SHEET
        assert result.song.key is None
        assert result.song.roadmap == "V1-C-V2-CC"
        assert result.song.body == (
            Section(SectionKind.VERSE, "Verse 1", lines("Lorem ipsum", "Dolor sit")),
            Section(SectionKind.CHORUS, "Chorus", lines("Amet lorem", "Ipsum dolor")),
            Section(SectionKind.VERSE, "Verse 2", lines("Sit amet")),
        )
        assert (result.song.title, result.song.composer) == ("Lorem Ipsum", "Dolor Sit")
        assert (result.song.ccli, result.song.copyright) == (
            "0000000",
            "0000 Lorem Ipsum Publishing",
        )
        assert [found.kind for found in result.notes] == [NoteKind.GUESSED]

    def test_an_x2_marker_doubles_the_block_above_it(self) -> None:
        """When ``(x2)`` sits under the chorus, the chorus token should be doubled.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(
            words("Lorem ipsum"),
            spacer(),
            words("Amet lorem", bold=True),
            marker("(x2)"),
            spacer(),
            words("Sit amet"),
            marker("(Chorus)"),
        )

        # Act
        result = read(document)

        # Assert
        assert result.song.roadmap == "V1-CC-V2-C"

    def test_a_congregation_sheet_has_no_road_map(self) -> None:
        """When a sheet has long blocks and no markers, it should be a congregation sheet.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        verse = [
            words(text) for text in ("Lorem", "Ipsum", "Dolor", "Sit", "Amet", "Lorem", "Ipsum")
        ]
        document = sheet(*verse, spacer(), words("Amet lorem", bold=True))

        # Act
        result = read(document)

        # Assert
        assert result.kind is SourceKind.CONGREGATION_SHEET
        assert result.song.roadmap is None
        assert [found.kind for found in result.notes] == [NoteKind.GUESSED, NoteKind.LEFT_OUT]

    def test_spaced_hyphens_are_joined(self) -> None:
        """When an old sheet breaks a word with spaced hyphens, the word should be joined.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(words("lo - rem ipsum"), marker("(Chorus)"))

        # Act
        result = read(document)

        # Assert
        assert result.song.body == (Section(SectionKind.VERSE, "Verse 1", lines("lorem ipsum")),)
        assert NoteKind.CHANGED in [found.kind for found in result.notes]

    def test_a_second_bold_block_with_other_words_is_chorus_2(self) -> None:
        """When two bold blocks hold different words, the second should be ``Chorus 2``.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(
            words("Lorem", bold=True),
            spacer(),
            words("Ipsum", bold=True),
            spacer(),
            words("Lorem", bold=True),
            marker("(Verse 1)"),
        )

        # Act
        result = read(document)

        # Assert
        assert [item.label for item in result.song.body] == ["Chorus", "Chorus 2"]  # type: ignore[union-attr]
        assert result.song.roadmap == "C-C2-C-V1"

    def test_plain_slides_in_a_row_are_one_verse(self) -> None:
        """When plain slides follow each other, they should be one verse until a chorus.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        first = [words(text) for text in ("Lorem", "Ipsum", "Dolor", "Sit")]
        second = [words(text) for text in ("Amet", "Lorem", "Ipsum", "Dolor")]
        document = sheet(
            *first,
            spacer(),
            *second,
            spacer(),
            words("Sit amet", bold=True),
            spacer(),
            words("Lorem ipsum"),
            marker("(Chorus)"),
        )

        # Act
        result = read(document)

        # Assert
        body = result.song.body
        assert [(item.label, len(item.lines)) for item in body] == [  # type: ignore[union-attr]
            ("Verse 1", 8),
            ("Chorus", 1),
            ("Verse 2", 1),
        ]
        assert result.song.roadmap == "V1-C-V2-C"
        assert [found.kind for found in result.notes] == [NoteKind.GUESSED]

    def test_a_blank_slide_ends_a_verse(self) -> None:
        """When a blank-slide note sits between plain slides, it should end the verse.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(
            words("Lorem ipsum"),
            spacer(),
            note("[instrumental: blank slide]"),
            spacer(),
            words("Dolor sit"),
            marker("(Verse 1)"),
        )

        # Act
        result = read(document)

        # Assert
        assert [item.label for item in result.song.body] == ["Verse 1", "Verse 2"]  # type: ignore[union-attr]
        assert result.song.roadmap == "V1-V2-V1"
        assert [found.kind for found in result.notes] == [NoteKind.LEFT_OUT, NoteKind.GUESSED]

    def test_slide_breaks_the_four_line_rule_would_move_are_noted(self) -> None:
        """When a joined verse's slides are not cut four lines at a time, it should be noted.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(
            words("Lorem"),
            words("Ipsum"),
            words("Dolor"),
            spacer(),
            words("Sit"),
            words("Amet"),
            words("Lorem"),
            marker("(x2)"),
        )

        # Act
        result = read(document)

        # Assert
        assert [len(item.lines) for item in result.song.body] == [6]  # type: ignore[union-attr]
        assert result.song.roadmap == "V1-V1"
        assert [str(found) for found in result.notes] == [
            "left out: Verse 1: its slide breaks (3, 3 lines) are not kept; a slide sheet built "
            "from the source cuts it 6",
            "guessed: plain slides in a row were joined into one verse, up to each chorus, "
            "repeat marker or blank slide; check where the verses divide",
        ]
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_lyrics_sheet.py -q --no-testmon
```

Expected: a collection error, `ModuleNotFoundError: No module named 'songsheets.importers.lyrics_sheet'`.

- [x] **Step 3: Write the implementation**

Create `src/songsheets/importers/lyrics_sheet.py`:

```python
"""Read a lyrics sheet into a words-only song source (spec sections 4.1, 4.3 and 12.3).

A lyrics sheet has a title, authors, blocks of words separated by blank lines, and the CCLI
line. A bold block is the chorus. A slide sheet (rules document 3.1) also has repeat markers,
``(Chorus)``, ``(Chorus x2)`` or ``(x2)``, which become the road map; a congregation sheet
(3.2) has none, so it gets no road map. On a slide sheet, plain blocks in a row are one verse
until a chorus, a repeat marker or a blank-slide note ends it; on a congregation sheet each
plain block is a verse of its own. Verses are numbered in order. The sheet does not say which
blocks are one section, so this is noted as a guess.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from songsheets.chordpro import Line, LineKind, Section, SectionKind, Song
from songsheets.importers.ccli import read_ccli_line
from songsheets.importers.classify import Role, classify
from songsheets.importers.labels import read_label
from songsheets.importers.lines import SourceLine
from songsheets.importers.lyric import clean_lyric
from songsheets.importers.result import (
    Imported,
    ImportOptions,
    NoteList,
    SongImportError,
    SourceKind,
    checked_song,
)
from songsheets.profile import ROADMAP_TOKENS

_MARKER = re.compile(r"\((?P<label>[^()]*?)\s*(?:x(?P<times>\d+))?\)", re.IGNORECASE)
_LONGEST_SLIDE = 6
_TOKEN_OF = {label: token for token, label in ROADMAP_TOKENS.items()}


@dataclass
class _Block:
    """Words between two blank lines, and the repeat markers under them."""

    number: int
    lines: list[SourceLine] = field(default_factory=list)
    markers: list[tuple[str, int]] = field(default_factory=list)
    ends_verse: bool = False
    """A blank-slide note (or another note line) follows: the verse it is part of ends."""

    @property
    def bold(self) -> bool:
        """Whether every line of words is bold: a chorus."""
        styles = [line.first_style() for line in self.lines]
        return bool(styles) and all(style is not None and style.bold for style in styles)


def _token(label: str) -> str | None:
    """Return the road map token of a section label, or None when it has none."""
    found = read_label(label)
    word = found.text.rstrip("*0123456789 ")
    if word == "Refrain":
        word = "Chorus"
    initial = _TOKEN_OF.get(word)
    if initial is None:
        return None
    number = found.text[len(word) :].strip(" *")
    return initial + number if number.isdigit() else initial


def _repeated(token: str, times: int) -> list[str]:
    """Return road map tokens for a section sung ``times`` times: ``CC``, or ``V1``, ``V1``."""
    return [token * times] if token.isalpha() else [token] * times


def _blocks(lines: Sequence[SourceLine], notes: NoteList) -> list[_Block]:
    """Group the body's lines into blocks; markers go with the block above them."""
    blocks: list[_Block] = []
    current: _Block | None = None
    for line in lines:
        text = line.text.strip()
        style = line.first_style()
        if style is None:
            current = None
            continue
        marker = _MARKER.fullmatch(text)
        if marker is not None:
            if current is None:
                current = _Block(line.number)
                blocks.append(current)
            current.markers.append((marker["label"].strip(), int(marker["times"] or 1)))
            continue
        if style.italic or text.startswith("["):
            notes.left_out(f"line {line.number}: a note on the lyrics sheet was not kept")
            if blocks:
                blocks[-1].ends_verse = True
            current = None
            continue
        if current is None or current.markers:
            current = _Block(line.number)
            blocks.append(current)
        current.lines.append(line)
    return blocks


def read_lyrics_sheet(lines: Sequence[SourceLine], options: ImportOptions) -> Imported:
    """Read a lyrics sheet's lines into a words-only song source (no ``{key}``).

    Raises:
        SongImportError: the sheet holds no words.

    """
    notes = NoteList()
    roles = [classify(line, house=True) for line in lines]
    shown = [index for index, role in enumerate(roles) if role is not Role.BLANK]
    if not shown:
        raise SongImportError("the file holds no text")
    title = lines[shown[0]].text.strip()
    start = shown[0] + 1
    composer = None
    second = lines[shown[1]] if len(shown) > 1 else None
    second_style = second.first_style() if second is not None else None
    if second is not None and second_style is not None and second_style.italic:
        composer = second.text.strip()
        start = shown[1] + 1
    ccli_at = [index for index, role in enumerate(roles) if role is Role.CCLI]
    stop = ccli_at[-1] if ccli_at else len(lines)
    ccli = read_ccli_line(lines[stop].text) if ccli_at else None
    if not ccli_at:
        notes.left_out("CCLI line not read: the file has none")
    elif ccli is None:
        notes.left_out(f"line {lines[stop].number}: CCLI line not read")
    elif ccli.license is not None and options.ccli_license not in (None, ccli.license):
        notes.left_out("the CCLI line names a different license number; it was not kept")
    blocks = _blocks(lines[start:stop], notes)
    slide = any(block.markers for block in blocks)
    if not slide and all(len(block.lines) <= _LONGEST_SLIDE for block in blocks):
        notes.guessed("read as a slide lyrics sheet: no repeat markers and no long blocks")
        slide = True
    sections, roadmap = _sections(blocks, notes, join=slide)
    if not sections:
        raise SongImportError("the lyrics sheet holds no words")
    if any(section.kind is SectionKind.VERSE for section in sections):
        if slide:
            notes.guessed(
                "plain slides in a row were joined into one verse, up to each chorus, "
                "repeat marker or blank slide; check where the verses divide"
            )
        else:
            notes.guessed("each plain block became a verse of its own, numbered in order")
    song = Song(
        title=title,
        composer=composer,
        copyright=ccli.copyright if ccli is not None else None,
        ccli=ccli.ccli if ccli is not None else None,
        roadmap="-".join(roadmap) if slide and roadmap else None,
        body=tuple(sections),
    )
    if not slide:
        notes.left_out("no road map: a congregation sheet does not show repeats")
    kind = SourceKind.SLIDE_SHEET if slide else SourceKind.CONGREGATION_SHEET
    return Imported(song=checked_song(song), kind=kind, notes=notes.all())


def _slide_sizes(count: int) -> list[int]:
    """Return how a slide sheet cuts ``count`` lines: fours, one or two left over join the last.

    The ``compose`` plan's ``split_blocks`` rule (rules 3.1), restated here because
    ``importers`` may not import ``compose``.
    """
    sizes = [min(4, count - start) for start in range(0, count, 4)]
    if len(sizes) > 1 and sizes[-1] <= 2:
        sizes[-2:] = [sizes[-2] + sizes[-1]]
    return sizes


def _close_verse(verse: Section | None, slides: list[int], notes: NoteList) -> None:
    """Note a joined verse whose slide breaks the four-line rule would not rebuild."""
    if verse is not None and slides != _slide_sizes(sum(slides)):
        given = ", ".join(str(size) for size in slides)
        built = ", ".join(str(size) for size in _slide_sizes(sum(slides)))
        notes.left_out(
            f"{verse.label}: its slide breaks ({given} lines) are not kept; a slide sheet "
            f"built from the source cuts it {built}"
        )


def _sections(
    blocks: list[_Block], notes: NoteList, *, join: bool
) -> tuple[list[Section], list[str]]:
    """Return the sections the blocks of words make, and the road map they and the markers give.

    With ``join`` (a slide sheet), plain blocks in a row are one verse until a bold block, a
    repeat marker or a note ends it; without it, each plain block is a verse of its own.
    """
    sections: list[Section] = []
    roadmap: list[str] = []
    choruses: dict[str, str] = {}
    verses = 0
    open_verse: int | None = None
    slides: list[int] = []
    for block in blocks:
        token = ""
        if block.lines:
            lyric_lines: list[Line] = []
            for line in block.lines:
                clean = clean_lyric(line.text)
                if clean.joined:
                    notes.changed(f"line {line.number}: joined {clean.joined} word(s)")
                lyric_lines.append(Line(kind=LineKind.LYRIC, lyric=clean.text))
            words = "\n".join(line.lyric for line in lyric_lines).casefold()
            if block.bold:
                _close_verse(None if open_verse is None else sections[open_verse], slides, notes)
                open_verse = None
                if words in choruses:
                    token = choruses[words]
                else:
                    count = len(choruses) + 1
                    label = "Chorus" if count == 1 else f"Chorus {count}"
                    token = "C" if count == 1 else f"C{count}"
                    choruses[words] = token
                    sections.append(Section(SectionKind.CHORUS, label, tuple(lyric_lines)))
                roadmap.append(token)
            elif open_verse is not None:
                verse = sections[open_verse]
                sections[open_verse] = replace(verse, lines=verse.lines + tuple(lyric_lines))
                slides.append(len(lyric_lines))
                token = f"V{verses}"
            else:
                verses += 1
                token = f"V{verses}"
                sections.append(Section(SectionKind.VERSE, f"Verse {verses}", tuple(lyric_lines)))
                roadmap.append(token)
                if join:
                    open_verse = len(sections) - 1
                    slides = [len(lyric_lines)]
        if block.markers or block.ends_verse:
            _close_verse(None if open_verse is None else sections[open_verse], slides, notes)
            open_verse = None
        for label, times in block.markers:
            marked = _token(label) if label else token
            if not marked:
                notes.left_out(f"line {block.number}: a repeat marker that was not read")
                continue
            if label:
                roadmap.extend(_repeated(marked, times))
            else:
                roadmap[-1:] = _repeated(marked, times)
    _close_verse(None if open_verse is None else sections[open_verse], slides, notes)
    return sections, roadmap
```

- [x] **Step 4: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_lyrics_sheet.py -q --no-testmon
uv run ruff check src/songsheets/importers/lyrics_sheet.py tests/unit/test_importers_lyrics_sheet.py
uv run ruff format --check src/songsheets/importers/lyrics_sheet.py tests/unit/test_importers_lyrics_sheet.py
uv run mypy
uv run lint-imports
```

Expected: `8 passed`; ruff, mypy and lint-imports clean.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/importers/lyrics_sheet.py tests/unit/test_importers_lyrics_sheet.py
```

```bash
git commit -m "feat(importers): read a slide or congregation lyrics sheet"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`68699e2`):** diverged — a second bold block with other words now adds a `GUESSED` note naming the line and `Chorus N`, and its test asserts it; reason: the plan prose says "`Chorus 2`, noted" but its code made no note (task review finding). Later, `read_lyrics_sheet` runs `withhold_license`; reason: deep review part A Important 2 (`2cc969a`). Later, a line wholly in parentheses is a marker only when its label resolves to a road map token or it is just a count (`x2`, `2x`), otherwise a lyric line; a count after a blank line repeats the block above; a marker naming a missing section is noted; a chorus differing only by case or punctuation is the same chorus; a block longer than a slide is a verse of its own; brackets and braces in the words become parentheses with a CHANGED note; reason: deep review part B Important 7, Important 8 and Minor 6, the user's decision of 2026-12-09 (open question 4, option A) (`ad06277`, `b49161e`). Later, a count may be spelled with a space (`x 2`, `2 x`); a bare count right after a label marker repeats that marker's section; a wholly parenthesized line kept as words that holds a label word adds one GUESSED note naming its line; reason: re-review of the review fixes, 2026-12-09.

### Task 12: Chords from one file, words from another; lines a lyrics sheet divides

Spec section 4.3 (`sheets import --words`), 4.1 (packed lines) and 12.3 (the Emmanuel-shape
rows and the packed-line row). `merge_words` takes the song read from a chords-over-words
text file typed in short fragments and the song read from a lyrics sheet, and matches them
letter by letter (letters and digits, case ignored), as the prototype `emmanuel_segments` did
for one song: each chord lands on the letter it was typed over; a chord typed past a
fragment's end lands on the next fragment's first letter, or after the last word when the
fragment ends the line. Words that do not match are an error naming the section and line
number, never the words. `lines_divided_by` lists each chart line that the folder's lyrics
sheet has as two lines.

**Files:**

- Create: `src/songsheets/importers/words.py`
- Test: `tests/unit/test_importers_words.py` (create)

**Interfaces:**

- Consumes: `songsheets.chordpro` `ChordMark`, `Line`, `LineKind`, `Section`, `Song`;
  `SongImportError`, `checked_song` (Task 1).
- Produces:
  - `merge_words(chords: Song, words: Song) -> Song` (the words song's sections, road map
    and metadata, with the chords song's chords and `{key}`; raises `SongImportError`)
  - `lines_divided_by(chart: Song, sheet: Song) -> tuple[str, ...]` (one
    `"<label>, line <n>: the lyrics sheet divides this line in two"` per line)

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_importers_words.py`:

```python
"""Unit tests for :mod:`songsheets.importers.words` (spec sections 4.3 and 12.3)."""

import pytest

from songsheets.chordpro import ChordMark, Line, LineKind, Section, SectionKind, Song
from songsheets.importers.result import SongImportError
from songsheets.importers.words import lines_divided_by, merge_words


def lyric(text: str, *marks: tuple[int, str]) -> Line:
    """Return a lyric line with chords at the given indexes."""
    return Line(LineKind.LYRIC, text, tuple(ChordMark(i, name) for i, name in marks))


def song(*lines: Line, key: str | None = None, label: str = "Verse 1") -> Song:
    """Return a song with one section holding ``lines``."""
    return Song(title="Lorem", key=key, body=(Section(SectionKind.VERSE, label, lines),))


class TestMergeWords:
    """Tests of :func:`songsheets.importers.words.merge_words`."""

    def test_fragments_are_matched_to_longer_lines_by_letters(self) -> None:
        """When short fragments spell a longer line, each chord should keep its letter.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(
            lyric("Lorem ip", (0, "C"), (6, "F")),
            lyric("sum, dolor", (5, "G")),
            key="C",
        )
        words = song(lyric("Lorem ipsum, dolor"))

        # Act
        merged = merge_words(chords, words)

        # Assert
        assert merged.key == "C"
        assert merged.body == (
            Section(
                SectionKind.VERSE,
                "Verse 1",
                (lyric("Lorem ipsum, dolor", (0, "C"), (6, "F"), (13, "G")),),
            ),
        )

    def test_a_chord_past_a_fragment_end_goes_to_the_next_fragment(self) -> None:
        """When a chord is typed past a fragment's end, it should land on the next first letter.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(
            Line(LineKind.LYRIC, "Lorem  ", (ChordMark(0, "C"), ChordMark(7, "G"))),
            lyric("ipsum"),
            key="C",
        )
        words = song(lyric("Lorem ipsum"))

        # Act
        merged = merge_words(chords, words)

        # Assert
        assert merged.body[0].lines == (lyric("Lorem ipsum", (0, "C"), (6, "G")),)  # type: ignore[union-attr]

    def test_a_chord_past_the_last_fragment_stays_after_the_words(self) -> None:
        """When a chord is past the end of a line's last fragment, it should follow the words.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(Line(LineKind.LYRIC, "Lorem   ", (ChordMark(8, "A7/C#"),)), key="C")
        words = song(lyric("Lorem"))

        # Act
        merged = merge_words(chords, words)

        # Assert
        assert merged.body[0].lines == (  # type: ignore[union-attr]
            Line(LineKind.LYRIC, "Lorem   ", (ChordMark(8, "A7/C#"),)),
        )

    def test_words_that_differ_are_rejected_naming_the_line(self) -> None:
        """When the words do not match, merge_words should raise naming section and line.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(lyric("Lorem"), lyric("Ipsum"), key="C")
        words = song(lyric("Lorem"), lyric("Dolor"), label="Chorus")

        # Act & Assert
        with pytest.raises(SongImportError, match="Chorus, line 2") as caught:
            merge_words(chords, words)
        assert "Dolor" not in str(caught.value)

    def test_lines_left_over_are_rejected(self) -> None:
        """When the chords file has more lines than the words, merge_words should raise.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(lyric("Lorem"), lyric("Ipsum"), key="C")
        words = song(lyric("Lorem"))

        # Act & Assert
        with pytest.raises(SongImportError, match="left over"):
            merge_words(chords, words)


class TestLinesDividedBy:
    """Tests of :func:`songsheets.importers.words.lines_divided_by`."""

    def test_a_packed_line_the_sheet_divides_is_named(self) -> None:
        """When the lyrics sheet has a chart line as two lines, it should be named by place.

        Function under test: :func:`songsheets.importers.words.lines_divided_by`
        """
        # Arrange
        chart = song(lyric("Lorem ipsum"), lyric("Dolor sit, amet lorem"), label="Chorus")
        sheet = song(lyric("Lorem ipsum"), lyric("Dolor sit,"), lyric("amet lorem"))

        # Act
        found = lines_divided_by(chart, sheet)

        # Assert
        assert found == ("Chorus, line 2: the lyrics sheet divides this line in two",)

    def test_lines_the_sheet_keeps_whole_are_not_named(self) -> None:
        """When every chart line is a line of the sheet, nothing should be named.

        Function under test: :func:`songsheets.importers.words.lines_divided_by`
        """
        # Arrange
        chart = song(lyric("Lorem ipsum"), lyric("Dolor sit"))

        # Act
        found = lines_divided_by(chart, chart)

        # Assert
        assert found == ()
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_words.py -q --no-testmon
```

Expected: a collection error, `ModuleNotFoundError: No module named 'songsheets.importers.words'`.

- [x] **Step 3: Write the implementation**

Create `src/songsheets/importers/words.py`:

```python
"""Join chords and words that come from two files (spec sections 4.1 and 4.3).

``merge_words`` is ``sheets import <text file> --words <lyrics sheet>``: a chords-over-words
text file typed in short fragments gives the chords, and a lyrics sheet gives the words and
the lines. Lines are matched letter by letter, so each chord lands on the letter it was typed
over even when the sheet's lines join several fragments (the prototype ``emmanuel_segments``).

``lines_divided_by`` compares a chart with the folder's lyrics sheet and lists each chart line
the sheet divides in two, so a person can decide whether to split it in the source.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from itertools import pairwise

from songsheets.chordpro import ChordMark, Line, LineKind, Section, Song
from songsheets.importers.result import SongImportError, checked_song


def _letters(text: str) -> list[int]:
    """Return the index of every letter or digit of ``text``."""
    return [index for index, char in enumerate(text) if char.isalnum()]


def _key(text: str) -> str:
    """Return the letters and digits of ``text`` in lower case, for matching."""
    return "".join(text[index] for index in _letters(text)).casefold()


def _lyric_lines(song: Song) -> Iterator[tuple[str, int, Line]]:
    """Yield (section label, line number in the section, line) for every lyric line."""
    for item in song.body:
        if isinstance(item, Section):
            number = 0
            for line in item.lines:
                if line.kind is LineKind.LYRIC:
                    number += 1
                    yield item.label, number, line


def _marks_of(fragment: Line) -> list[ChordMark]:
    """Return a fragment's marks, its lead-in first, at their indexes in the fragment's lyric."""
    marks = list(fragment.chords)
    if fragment.lead_in is not None:
        marks.insert(0, ChordMark(0, fragment.lead_in.text))
    return marks


def _placed(target: str, group: list[Line]) -> Line:
    """Return the line ``target`` with the chords of the fragments that spell it.

    A chord over a fragment goes to the same letter of ``target``. A chord typed past the end
    of a fragment goes to the next fragment's first letter, or, after the last fragment, after
    the last word, as far past it as it was in the fragment.
    """
    letters = _letters(target)
    marks: list[ChordMark] = []
    tail = ""
    base = 0
    for number, fragment in enumerate(group):
        fragment_letters = _letters(fragment.lyric)
        words_end = len(fragment.lyric.rstrip(" |"))
        last = number == len(group) - 1
        for mark in _marks_of(fragment):
            after = [k for k, index in enumerate(fragment_letters) if index >= mark.index]
            if after and mark.index < words_end:
                at = letters[base + after[0]]
            elif not last:
                at = letters[base + len(fragment_letters)]
            else:
                tail = fragment.lyric[words_end:]
                at = len(target) + mark.index - words_end
            marks.append(ChordMark(at, mark.text, mark.annotation))
        base += len(fragment_letters)
    return Line(kind=LineKind.LYRIC, lyric=target + tail, chords=tuple(marks))


def merge_words(chords: Song, words: Song) -> Song:
    """Return ``words`` with the chords and key of ``chords`` placed on its letters.

    Raises:
        SongImportError: the two files' words do not match; the message names the section and
            line number of the first line that differs, never its words.

    """
    fragments = [line for _, _, line in _lyric_lines(chords) if _key(line.lyric)]
    queue = list(reversed(fragments))
    body: list[Section | Line] = []
    for item in words.body:
        if not isinstance(item, Section):
            body.append(item)
            continue
        lines: list[Line] = []
        number = 0
        for line in item.lines:
            if line.kind is not LineKind.LYRIC:
                lines.append(line)
                continue
            number += 1
            want, got = _key(line.lyric), ""
            group: list[Line] = []
            while got != want:
                if not queue or not want.startswith(got + _key(queue[-1].lyric)):
                    raise SongImportError(
                        f"{item.label}, line {number}: the words do not match the chords file"
                    )
                group.append(queue.pop())
                got += _key(group[-1].lyric)
            lines.append(_placed(line.lyric, group))
        body.append(replace(item, lines=tuple(lines)))
    if queue:
        raise SongImportError("the chords file has lines left over after the last line of words")
    return checked_song(replace(words, key=chords.key, body=tuple(body)))


def lines_divided_by(chart: Song, sheet: Song) -> tuple[str, ...]:
    """Return a note for each chart line that the lyrics sheet has as two lines.

    Each note names the chart's section and line number, never the words.
    """
    sheet_lines = [_key(line.lyric) for _, _, line in _lyric_lines(sheet)]
    whole = set(sheet_lines)
    pairs = {first + second for first, second in pairwise(sheet_lines)}
    return tuple(
        f"{label}, line {number}: the lyrics sheet divides this line in two"
        for label, number, line in _lyric_lines(chart)
        if (key := _key(line.lyric)) and key not in whole and key in pairs
    )
```

- [x] **Step 4: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_words.py -q --no-testmon
uv run ruff check src/songsheets/importers/words.py tests/unit/test_importers_words.py
uv run ruff format --check src/songsheets/importers/words.py tests/unit/test_importers_words.py
uv run mypy
uv run lint-imports
```

Expected: `7 passed`; ruff, mypy and lint-imports clean.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/importers/words.py tests/unit/test_importers_words.py
```

```bash
git commit -m "feat(importers): join chords and words from two files"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`d5ade39`):** diverged — `merge_words` raises `SongImportError` (naming the place) for a letterless fragment that carries chords, bars or a lead-in, always keeps the last fragment's tail, clamps a chord on trailing punctuation to after the word, and keeps a lead-in's annotation flag, with four tests; reason: the plan code silently dropped or misplaced chords and bars (task review finding). Later, `merge_words` returns an `Imported` (kind `TEXT_CHART`, with notes) and carries the chords file's chord-only lines, comments, cues, sections of chords alone and section keys across, matched by section order, noting what it carried or could not place; a first-fragment lead-in stays a lead-in, a later one goes to its fragment's first letter with a note; a bar ending a middle fragment becomes an annotation `[*|]` on the next fragment's first letter with a note; a sheet line with no letters passes through; letters are compared one for one; a chords line the sheet divides is named so; a chord over a kept space stays put; errors use `place_of`; `lines_divided_by` pairs sheet lines only within a section; reason: deep review part B Important 1, 2, 3, 5, 8 and Minor 1, 2, 3, 9, the user's decisions of 2026-12-09 (open question 1 and 3) (`a6683ec`, `b4ce172`). Later, the exact-offset check ignores case; a bar then a chord ending a middle fragment keep their order on the next letter (several bars still make one annotation); a letterless chords-file lyric line with no chords is left out with a note naming its place; the carry paths and the punctuation move are tested; reason: re-review of the review fixes, 2026-12-09.

### Task 13: The entry points, and the four Lorem samples imported whole

Spec sections 4.1, 4.2 and 12.3 (file types in any letter case, what a Word file leaves
behind, rule 7.1). `import_word` decides what a Word file is (house chart, loose chart, or
lyrics sheet), adds a note when the file uses a font other than Arial (its chord places were
measured as Arial), and passes on `Document.left_behind`. `import_text` reads a
chords-over-words text file. `import_file` picks by file type in any letter case, reads a
text file as UTF-8 or else Windows-1252, refuses an old `.doc` (the catalog conversion makes a
`.docx` copy first) and anything else, and starts every error with the file's name.

The tests import the four Lorem samples in `tests/fixtures`, each copied under a chart's file
name, and check that no note holds three words in a row of the sample (rule 7.1: at most the
first two words of a line).

**Files:**

- Modify: `src/songsheets/importers/__init__.py` (replace the one-line file of Task 1)
- Test: `tests/unit/test_importers.py` (create)

**Interfaces:**

- Consumes: `docx_io.read_docx`, `Document`, `DocxError`; `read_chart` (Task 10),
  `read_lyrics_sheet` (Task 11), `is_house_chart`, `has_chord_lines` (Task 9), `word_lines`,
  `text_lines`, `other_fonts` (Task 7), `merge_words`, `lines_divided_by` (Task 12), the
  result types (Task 1).
- Produces (`songsheets.importers`):
  - `import_file(path: Path, options: ImportOptions | None = None) -> Imported`
  - `import_word(document: Document, file_name: str, options: ImportOptions | None = None) -> Imported`
  - `import_text(text: str, file_name: str, options: ImportOptions | None = None) -> Imported`
  - re-exported: `ImportOptions`, `Imported`, `Note`, `NoteKind`, `SongImportError`,
    `SourceKind`, `merge_words`, `lines_divided_by`

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_importers.py`:

```python
"""Unit tests for the :mod:`songsheets.importers` entry points (spec sections 4.1 and 12.3).

The four Lorem Ipsum samples in ``tests/fixtures`` are imported whole; other files are built
in ``tmp_path``. A sample is copied under a chart's file name first, because the name gives a
keyed chart its key.
"""

import shutil
from pathlib import Path

import pytest

from songsheets.chordpro import ChordMark, Line, LineKind, Section, SectionKind, write
from songsheets.docx_io import Line as DocxLine
from songsheets.docx_io import Run, read_docx
from songsheets.importers import (
    Imported,
    ImportOptions,
    NoteKind,
    SongImportError,
    SourceKind,
    import_file,
    import_text,
    import_word,
)
from songsheets.importers.lines import word_lines
from tests.chart_helpers import authors, ccli, chart, chords, label, lyric, roadmap, spacer, title
from tests.docx_helpers import write_docx

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
SONG = "Lorem Ipsum Dolor Sit"
LABELS = ["Verse 1", "Chorus", "Verse 2", "Verse 3"]
COPYRIGHT = (
    "0000 Lorem Ipsum Publishing (Admin. by Dolor Sit, Inc.) Amet Consectetur Music "
    "(Admin. by Dolor Sit, Inc.)"
)


def sample(tmp_path: Path, fixture: str, name: str) -> Path:
    """Copy a Lorem sample into ``tmp_path`` under the file name ``name``; return the copy."""
    copy = tmp_path / name
    shutil.copyfile(FIXTURES / fixture, copy)
    return copy


def labels(result: Imported) -> list[str]:
    """Return the label of each section of the imported song."""
    return [item.label for item in result.song.body if isinstance(item, Section)]


class TestImportFileSamples:
    """Tests of :func:`songsheets.importers.import_file` on the four Lorem samples."""

    def test_the_numbers_sample(self, tmp_path: Path) -> None:
        """When the numbers sample is imported with reference key G, it should hold G letters.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = sample(tmp_path, "lorem-sample-numbers.docx", f"{SONG} - #.docx")

        # Act
        result = import_file(path, ImportOptions(numbers_key="G", ccli_license="00000"))

        # Assert
        song = result.song
        assert (result.kind, result.numbers) == (SourceKind.HOUSE_CHART, True)
        assert (song.title, song.key, song.tempo, song.roadmap) == (
            SONG,
            "G",
            "64",
            "V1-C-V2-C-V3-CC",
        )
        assert song.composer == "Consectetur Adipiscing, Tempor Incididunt"
        assert (song.ccli, song.copyright) == ("0000000", COPYRIGHT)
        assert labels(result) == LABELS
        first = song.body[0]
        assert isinstance(first, Section)
        assert first.lines[0] == Line(
            LineKind.COMMENT, text="lorem & ipsum solum; intro: 1st linea x2"
        )
        assert first.lines[1] == Line(
            LineKind.LYRIC,
            "Lorem ipsum dolor sit amet",
            (ChordMark(0, "G"), ChordMark(18, "G/B"), ChordMark(24, "C")),
        )
        text = write(song)
        assert "[C]Dolor [D]sit amet [G]lorem  [*adde dolor, sit amet]\n" in text
        assert "[G]lorem[Am] [*unus ictus] | [Em]  [C]\n" in text
        assert result.notes == ()
        assert result.left_behind == {}

    def test_the_keyed_sample(self, tmp_path: Path) -> None:
        """When the keyed sample is imported, its key should come from its file name.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = sample(tmp_path, "lorem-sample-keyed.docx", f"{SONG} - G.Docx")

        # Act
        result = import_file(path, ImportOptions(ccli_license="00000"))

        # Assert
        assert (result.kind, result.numbers) == (SourceKind.HOUSE_CHART, False)
        assert (result.song.key, result.key_origin) == ("G", "G, from the file name")
        assert labels(result) == LABELS
        assert result.song.body[0].lines[1].chords[:2] == (  # type: ignore[union-attr]
            ChordMark(0, "G"),
            ChordMark(18, "G/B"),
        )
        assert result.notes == ()

    def test_the_slide_lyrics_sample(self, tmp_path: Path) -> None:
        """When the slide lyrics sample is imported, it should give words and a road map.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = sample(tmp_path, "lorem-sample-lyrics.docx", f"{SONG} - lyrics.docx")

        # Act
        result = import_file(path)

        # Assert
        assert result.kind is SourceKind.SLIDE_SHEET
        assert result.song.key is None
        verses = ["V1", "V2", "V3"]
        choruses = ["C", "C", "CC"]
        assert result.song.roadmap == "-".join(
            token for pair in zip(verses, choruses, strict=True) for token in pair
        )
        assert labels(result) == ["Verse 1", "Chorus", "Verse 2", "Verse 3"]
        assert [len(item.lines) for item in result.song.body] == [8, 4, 8, 8]  # type: ignore[union-attr]
        assert [found.kind for found in result.notes] == [NoteKind.GUESSED]

    def test_the_congregation_sample(self, tmp_path: Path) -> None:
        """When the congregation sample is imported, it should give one block per section.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        name = f"{SONG} - lyrics (congregation sheet).docx"
        path = sample(tmp_path, "lorem-sample-congregation.docx", name)

        # Act
        result = import_file(path)

        # Assert
        assert result.kind is SourceKind.CONGREGATION_SHEET
        assert result.song.roadmap is None
        assert labels(result) == ["Verse 1", "Chorus", "Verse 2", "Verse 3"]
        assert [len(item.lines) for item in result.song.body] == [8, 4, 8, 8]  # type: ignore[union-attr]

    @pytest.mark.parametrize(
        ("fixture", "options"),
        [
            ("lorem-sample-numbers.docx", ImportOptions(numbers_key="G")),
            ("lorem-sample-keyed.docx", ImportOptions()),
            ("lorem-sample-lyrics.docx", ImportOptions()),
            ("lorem-sample-congregation.docx", ImportOptions()),
        ],
    )
    def test_notes_never_hold_three_words_of_a_line(
        self, tmp_path: Path, fixture: str, options: ImportOptions
    ) -> None:
        """When a sample is imported, no note should hold three words in a row of its lines.

        Rule under test: spec section 7.1, print structure, never the words.
        """
        # Arrange
        path = sample(tmp_path, fixture, f"{SONG} - G.docx")
        lines = [line.text.split() for line in word_lines(read_docx(path))]
        runs = {" ".join(words[i : i + 3]) for words in lines for i in range(len(words) - 2)}

        # Act
        result = import_file(path, options)

        # Assert
        assert not [str(found) for found in result.notes if any(run in str(found) for run in runs)]


class TestImportFileTypes:
    """Tests of how :func:`songsheets.importers.import_file` treats file types."""

    def test_an_old_doc_is_refused(self, tmp_path: Path) -> None:
        """When given a ``.DOC`` file, import_file should say to convert a copy first.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = tmp_path / "Lorem - G.DOC"
        path.write_bytes(b"not a Word file")

        # Act & Assert
        with pytest.raises(SongImportError, match=r"Lorem - G\.DOC: an old \.doc file"):
            import_file(path)

    def test_another_file_type_is_refused(self, tmp_path: Path) -> None:
        """When given a PDF, import_file should refuse it.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = tmp_path / "Lorem - G.pdf"
        path.write_bytes(b"%PDF")

        # Act & Assert
        with pytest.raises(SongImportError, match=r"\.docx and \.txt"):
            import_file(path)

    def test_an_unreadable_docx_names_the_file(self, tmp_path: Path) -> None:
        """When a ``.docx`` is not a Word file, import_file should raise naming it.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = tmp_path / "Lorem - G.docx"
        path.write_bytes(b"not a zip")

        # Act & Assert
        with pytest.raises(SongImportError, match=r"Lorem - G\.docx"):
            import_file(path)

    def test_a_windows_1252_text_file_is_read(self, tmp_path: Path) -> None:
        """When a text file is not UTF-8, import_file should read it as Windows-1252.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = tmp_path / "Lorem - C.TXT"
        path.write_bytes(b"Lorem\r\n\r\nVerse 1\r\nC\r\nLorem\x92s ipsum\r\n")

        # Act
        result = import_file(path)

        # Assert
        assert result.kind is SourceKind.TEXT_CHART
        assert result.song.body[0].lines[0].lyric == "Lorem" + chr(0x2019) + "s ipsum"  # type: ignore[union-attr]

    def test_a_chart_with_pictures_and_comments_counts_them(self, tmp_path: Path) -> None:
        """When a chart holds pictures, comments and marks, import_file should count them.

        Function under test: :func:`songsheets.importers.import_file`
        """

        # Arrange
        def run(text: str, props: str = "") -> str:
            return f"<w:r><w:rPr>{props}</w:rPr><w:t xml:space='preserve'>{text}</w:t></w:r>"

        paragraphs = [
            run("Lorem", "<w:b/><w:sz w:val='32'/>"),
            run("Verse 1", "<w:b/><w:sz w:val='24'/>"),
            run("G", "<w:b/><w:sz w:val='24'/>"),
            run("Lorem", "<w:sz w:val='24'/><w:highlight w:val='yellow'/>")
            + run(" ipsum", "<w:sz w:val='24'/><w:u w:val='single'/>")
            + "<w:r><w:drawing/></w:r><w:r><w:commentReference w:id='0'/></w:r>",
        ]
        body = "".join(f"<w:p>{inner}</w:p>" for inner in paragraphs)
        path = tmp_path / "Lorem - G.docx"
        write_docx(path, parts={"word/document.xml": _document(body)})

        # Act
        result = import_file(path)

        # Assert
        assert result.song.body == (
            Section(
                SectionKind.VERSE,
                "Verse 1",
                (Line(LineKind.LYRIC, "Lorem ipsum", (ChordMark(0, "G"),)),),
            ),
        )
        assert result.left_behind == {
            "highlights": 1,
            "underlined text": 1,
            "pictures": 1,
            "comments": 1,
        }


def _document(body: str) -> str:
    """Return a ``word/document.xml`` holding ``body``."""
    namespace = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    head = f'<?xml version="1.0"?><w:document xmlns:w="{namespace}">'
    return f"{head}<w:body>{body}</w:body></w:document>"


class TestImportWord:
    """Tests of :func:`songsheets.importers.import_word`."""

    def test_another_font_is_noted(self) -> None:
        """When a chart uses a font other than Arial, import_word should note the guess.

        Function under test: :func:`songsheets.importers.import_word`
        """
        # Arrange
        calibri = DocxLine(runs=(Run("Lorem", 12, font="Calibri"),), break_size=12)
        document = chart(
            title("Lorem"),
            authors("Ipsum"),
            roadmap("V1"),
            spacer(),
            label("Verse 1"),
            chords("Lorem", {0: "G"}),
            calibri,
            ccli(),
        )

        # Act
        result = import_word(document, "Lorem - G.docx")

        # Assert
        assert result.notes[-1].kind is NoteKind.GUESSED
        assert "Calibri" in result.notes[-1].text

    def test_a_lyrics_sheet_is_told_from_a_chart(self) -> None:
        """When a Word file has no chord lines, import_word should read it as a lyrics sheet.

        Function under test: :func:`songsheets.importers.import_word`
        """
        # Arrange
        document = chart(title("Lorem"), authors("Ipsum"), spacer(), lyric("Dolor sit"), ccli())

        # Act
        result = import_word(document, "Lorem - lyrics.docx")

        # Assert
        assert result.kind is SourceKind.SLIDE_SHEET


class TestImportText:
    """Tests of :func:`songsheets.importers.import_text`."""

    def test_a_text_file_with_no_chords_is_refused(self) -> None:
        """When a text file has no chord lines, import_text should refuse it.

        Function under test: :func:`songsheets.importers.import_text`
        """
        # Arrange & Act & Assert
        with pytest.raises(SongImportError, match="no chord lines"):
            import_text("Lorem\n\nIpsum dolor\n", "Lorem.txt")
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers.py -q --no-testmon
```

Expected: a collection error, `ImportError: cannot import name 'Imported' from 'songsheets.importers'`.

- [x] **Step 3: Write the implementation**

Replace the whole of `src/songsheets/importers/__init__.py` with:

```python
"""Import a house chart, a loose Word chart, a lyrics sheet or a chords-over-words text file.

Each gives a song source (``chordpro.Song``) and notes on what was guessed, changed or left
out (spec sections 4.1, 4.2 and 12.3). The input is only read, never changed. Writing the
source to disk, choosing which file of a folder to read, and converting an old ``.doc`` are
the callers' jobs (``sheets import`` and ``sheets catalog``).
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from songsheets.docx_io import Document, DocxError, read_docx
from songsheets.importers.chart import read_chart
from songsheets.importers.classify import has_chord_lines, is_house_chart
from songsheets.importers.lines import other_fonts, text_lines, word_lines
from songsheets.importers.lyrics_sheet import read_lyrics_sheet
from songsheets.importers.result import (
    Imported,
    ImportOptions,
    Note,
    NoteKind,
    SongImportError,
    SourceKind,
)
from songsheets.importers.words import lines_divided_by, merge_words

__all__ = [
    "ImportOptions",
    "Imported",
    "Note",
    "NoteKind",
    "SongImportError",
    "SourceKind",
    "import_file",
    "import_text",
    "import_word",
    "lines_divided_by",
    "merge_words",
]


def import_word(
    document: Document, file_name: str, options: ImportOptions | None = None
) -> Imported:
    """Import a Word file already read with ``docx_io``: a chart, or a lyrics sheet.

    A file with a bold chord line over a regular lyric is a house chart; one whose chord lines
    are found only by content is a loose chart; one with no chord line is a lyrics sheet.
    ``file_name`` gives a keyed chart's key when it has no ``Key:`` line.

    Raises:
        SongImportError: the file cannot be imported; the message names the line.

    """
    options = options or ImportOptions()
    lines = word_lines(document)
    if is_house_chart(lines):
        result = read_chart(
            lines, house=True, kind=SourceKind.HOUSE_CHART, file_name=file_name, options=options
        )
    elif has_chord_lines(lines, house=False):
        result = read_chart(
            lines, house=False, kind=SourceKind.LOOSE_CHART, file_name=file_name, options=options
        )
    else:
        result = read_lyrics_sheet(lines, options)
    notes = list(result.notes)
    fonts = other_fonts(document)
    if fonts:
        notes.append(
            Note(
                NoteKind.GUESSED,
                f"chord places measured as Arial; the file also uses {', '.join(fonts)}",
            )
        )
    return replace(result, notes=tuple(notes), left_behind=dict(document.left_behind))


def import_text(text: str, file_name: str, options: ImportOptions | None = None) -> Imported:
    """Import a chords-over-words text file, typed in a fixed-width font.

    Raises:
        SongImportError: the file has no chord lines, or cannot be read; the message names
            the line.

    """
    lines = text_lines(text)
    if not has_chord_lines(lines, house=False):
        raise SongImportError("no chord lines: a text file is read only as chords over words")
    return read_chart(
        lines,
        house=False,
        kind=SourceKind.TEXT_CHART,
        file_name=file_name,
        options=options or ImportOptions(),
    )


def import_file(path: Path, options: ImportOptions | None = None) -> Imported:
    """Import a ``.docx`` or ``.txt`` file (the file type in any letter case).

    An old ``.doc`` is refused: the catalog conversion converts a copy to ``.docx`` first.

    Raises:
        SongImportError: the file cannot be imported; the message starts with its name.
        OSError: the file cannot be opened.

    """
    suffix = path.suffix.lower()
    try:
        if suffix == ".docx":
            return import_word(read_docx(path), path.name, options)
        if suffix == ".txt":
            data = path.read_bytes()
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = data.decode("cp1252", errors="replace")
            return import_text(text, path.name, options)
    except SongImportError as error:
        raise SongImportError(f"{path.name}: {error}") from error
    except DocxError as error:
        raise SongImportError(str(error)) from error
    if suffix == ".doc":
        raise SongImportError(f"{path.name}: an old .doc file; convert a copy to .docx first")
    raise SongImportError(f"{path.name}: import reads .docx and .txt files only")
```

- [x] **Step 4: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers.py -q --no-testmon
uv run ruff check src/songsheets/importers/__init__.py tests/unit/test_importers.py
uv run ruff format --check src/songsheets/importers/__init__.py tests/unit/test_importers.py
uv run mypy
uv run lint-imports
```

Expected: `16 passed`; ruff, mypy and lint-imports clean.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/importers/__init__.py tests/unit/test_importers.py
```

```bash
git commit -m "feat(importers): import a Word or text file by its type and content"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`6a3f30b`):** diverged — `import_file` raises `SongImportError` starting with the file name for a missing file, a folder or an unreadable file, never the folder or OS text (Important 6, `071d067`); `import_word` adds a GUESSED note counting the tabs the file held, because `docx_io` gives no per-line tab data (Important 5 stopgap, `0a2dffb`); a text file that is not UTF-8 is noted as read as Windows-1252, with a note per line holding an undefined byte, and UTF-16 is read by its byte order mark (Minor 4, `639bfdb`); reason: deep review part A Important 5, Important 6 and Minor 4. Later (`3b92238`), `import_file` reads a Word file with `tab_text=TAB_MARKER`, `word_lines` reads the marker as one space and sets `held_tab` on the line, and `import_word` refuses a chart whose chord line, or lyric line under one, held a tab (naming every such line), notes any other tab line as GUESSED (`lines 2 and 9 held a tab, read as a space`), and never refuses a lyrics sheet; the count-only note stays only for a document read without the marker, and `Imported.left_behind["tabs"]` still counts every tab, even one read as a space and named in a note; reason: the owner's decision of 2026-12-09, built after the merge.

## After the last task

- [x] **Run the whole gate once, by hand, without testmon**

```bash
uv run ruff format --check .
uv run ruff check .
uv run lint-imports
uv run mypy
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest -n auto -q --no-testmon
```

Expected: every command passes. The `local` tests need `SONGSHEETS_RULES_DOC` set to the
rules document's path; unset, they fail by design. The code of all thirteen tasks was joined
in one scratch copy of `main` while this plan was written and passed this gate there (every
test except the three of `tests/fitness/test_no_home_paths.py`, which need a git checkout).

## Notes for the next plan

- `sheets import` (after `files` lands) passes
  `ImportOptions(ccli_license=profile.ccli_license())`, prints each `Imported.notes` entry
  and the counts in `Imported.left_behind`, and writes `chordpro.write(imported.song)` with
  `newline="\n"` through `files`. `--words` reads both files and calls `merge_words`; where
  the folder has a lyrics sheet, it imports it and prints `lines_divided_by(chart, sheet)`.
  **`merge_words(chords: Song, words: Song) -> Imported`** (changed 2026-12-09, deep review
  part B, `a6683ec`): it no longer returns a bare `Song`. The result is an `Imported` with
  `kind=SourceKind.TEXT_CHART`, `key_origin="the chords file"` and `notes`; `sheets import`
  prints those notes like any other import's and writes `result.song`. The notes say what was
  carried from the chords file (chord-only lines, comments, cues, sections of chords alone,
  section keys, matched by section order) and what could not be placed.
- `sheets catalog` picks the file to read and, for a numbers chart, the plain keyed chart
  whose first key becomes `ImportOptions.numbers_key` (decision D20), using
  `read_chart_name(...).plain` and `.keys`; it also passes over `(large print)` and partial
  charts by `ChartName.note`. It converts a `.doc` to a `.docx` copy before `import_file`.
- `compose` must read two forms this importer writes: chords, bars and cues after the last
  word are trailing spaces of the lyric with marks and `|` characters
  (`Lorem ipsum  [A] [E] | [D]`), and a bar line over the words is the annotation `[*|]`.
  The first is read by the `compose` plan's decision 2; the second by its decision 1, which
  prints an annotation that is exactly `|` as a bold body-size bar in the chord line, not as
  a cue (the user's answer of 2026-12-08, open question 4 here and there).
- A numbers chart's key change is not carried into the source (spec 4.5); the keyed chart of
  the same song is the file to import for a song that changes key.
- `import_word` reads a loose chart's positions as Arial; a chart in another font gets a
  `GUESSED` note naming the font, so the catalog dry run shows how many there are.

## Open questions for the user

1. **Capo names (answered 2026-12-08).** A keyed chart named `Lorem - Eb (C capo 3)` with no
   `Key:` line takes the first key of its name (Eb) and notes the guess. Answer: keep the
   first key, as planned (Task 10); no change.
2. **Slide sheets cut a section into several slides.** *Answered 2026-12-08: option B.*
   Plain slides in a row run together into one verse until a chorus block, a repeat marker
   or a blank-slide note ends it, noted as a guess (Task 11). The Lorem sample now gives three
   eight-line verses, each followed by the chorus (twice after the third), not six (Task 13). The spec's 12.3 row "Lyrics
   sheet imported with no chords" says each plain block is its own verse and is to be changed
   to match (a spec change, not made here).
3. **Joined words in the output (answered 2026-12-08).** Spec 12.3 says the import "lists
   each joined word". This plan names the place and the count ("Verse 1, line 3: joined 2
   word(s) split by spaced hyphens"), not the word, so that no output can hold a word from the
   file (rule 7.1). Answer: the place and count are enough; keep this behavior (Tasks 8 and
   11). The spec's 12.3 row is to be changed to match (a spec change, not made here).
4. **Two choices the spec does not make**, made here and noted on every import that hits
   them. *Answered 2026-12-08:* a bar line over the words (not past them) stays the
   annotation `[*|]`, and the `compose` plan prints an annotation that is exactly `|` as a
   bold body-size bar in the chord line, not as a cue (its decision 1). Words before the first
   label still go in a section named `Verse`, noted as a guess: fine for a legacy chart, but a
   new chart labels every section, so the rule checker reports words before the first
   section label as a rule break and `compose` notes them when it builds a chart.
5. **Slide breaks that do not follow the four-line rule.** The song source has no way to
   mark a slide break inside a section (the ChordPro writer drops blank lines inside a
   section, and `{x_slides}` was removed from the design), and the slide sheet cuts every
   section into slides of four. So a joined verse whose slides were cut otherwise (say 3 and
   3) rebuilds with different slides; the import says so in a note. Keeping such breaks
   exactly would need a source form for a slide break that `chordpro` and `compose` both
   know. *Answered 2026-12-08: the note is enough; no slide-break marker will be added.* No
   change to Task 11.

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 1 | `fa4dae2` | `checked_song` no longer prints the underlying `ChordProError` text: it names the failing header field, or the section and line, and the kind of character, never a word; `ImportOptions.ccli_license` is `field(repr=False)`; new `withhold_license` drops and notes a title, composer or copyright holding the church's license number; reason: deep review part A Important 1 (`25bb328`), Important 3 and Important 2 backstop (`2cc969a`). Later, `place_of` is the one place helper (a house label in full, an unknown one never printed: "line N", or "section K, line N"), `checked_song`'s errors use it, and `parenthesize_header`, `has_brackets` and `parenthesized` write brackets and braces as parentheses with one CHANGED note per field or line; reason: deep review part B Important 5 and part A's brackets finding, the user's decisions of 2026-12-09 (`b4ce172`, `b49161e`). |
| 2 | `743ba6f` | `_CAPO` reads the key before `capo` only as a whole, capitalized key (`(?<!\w)(?-i:...)`), with tests for `G (add capo 3)` and `G (a capo 2)`; reason: plan code misread a note as a key; coordinator ruling. Later, `same_key` compares keys by major key, so `F#` and `Gb`, or `Bm` and `D`, are no clash; the tail reads `G, A` (a space after the comma), `capo3`, several parenthesized notes joined with a semicolon and an en or em dash before the keys; reason: deep review part A Minor 1 (`be9421c`) and Minor 5 (`af76149`). |
| 3 | `a052000` | `_squashed` is the one key normalization for the spellings table, with a test for an unknown label's changed flag; reason: deep review part A Minor 7 and Minor 8 (`29978a9`). Later, `is_house_label` says whether a label is a known word with at most a number and a `*`, so a line of the song's words that starts with a label word is not printed as one; reason: deep review part B Important 5, the user's decision of 2026-12-09 (open question 1, option C) (`b4ce172`). |
| 4 | `760a593` | `read_ccli_line` also returns `None` when "CCLI License" text is left after the license step, and `CcliLine.license` is `field(repr=False)`, with three near-shape tests; reason: the plan code let a license number in a near shape land in the copyright, against its own "any other shape gives None" and spec 7.1a (task review finding). Later, `read_ccli_line` instead returns `None` when the leftover copyright or authors text holds a license label in any spelling (`licen[cs]e`, `lic.`, `CCLI`) or `#` and a digit, six more near shapes are tested, `CcliLine` and `ImportOptions` reprs are tested, and the dead authors check is gone; reason: deep review part A Important 2 (`2cc969a`), Important 3 and Minor 7 (`29978a9`). |
| 5 | `3cb402c` | the key is read case-sensitively (`key: g` is not read and the file name's key is used), the road map may be written with spaced hyphens or en and em dashes and may follow the tempo or `Key:`, and the parts removed are cut by span; reason: deep review part A Important 4 (`f848922`) and Minor 2 (`82910cc`). |
| 6 | `adc48ec` | `clean_lyric` turns tabs and no-break spaces into spaces and drops zero-width spaces; reason: deep review part A Minor 3 (`37ba0a5`). |
| 7 | `80810bb` | `Spelling.name` takes the item's position on the chord line and names it ("line 4: the 3rd item on the chord line is not a chord"), never the word; `Spelling.reads` says whether a word is a chord of the chart's own spelling and `note_text` brackets only those; `chord_only_line` takes `notes` and `where`; a chord goes to the nearest non-space letter; a bar at the end of the words follows at least one space; a lead-in is the first chord token, even after a bar; one note covers all bars over the words of a line; brackets and braces in the words, and brackets in a cue, are written as parentheses with one CHANGED note per line; reason: deep review part B Important 6 and Minor 3, 4, 5, 8, the user's decision of 2026-12-09 (open question 2, option B) and part A's brackets finding (decision 5 of 2026-12-09) (`abca06e`, `b49161e`); the lead-in allowance, half-space rounding and `^one beat` cue are now tested (Important 8, `abca06e`). Later, a lyric line's cue is never positioned (`positioned=False`), as it always lands after the words; reason: re-review of the review fixes, 2026-12-09. |
| 8 | `53234f6` | `tests/chart_helpers.chords` raises `ValueError` when a mark cannot start within 0.8 pt of its letter, the spaced hyphen width is the named `SPACED_HYPHEN`, and `section` and `sections_of` narrow a song's body for tests; reason: deep review part B Minor 10 and Minor 11 (`64943c3`, `06183fd`). |
| 9 | `d70fa0f` | a bold line is a chord line only when every non-italic word is a chord-line word (`_all_chord_words`); reason: deep review part A Minor 6 (`be9421c`). |
| 10 | `fef72dc` | `_MODULATE` ends the key with `(?![\w#])` and reads it case-sensitively (`(?-i:...)`), with tests for sharp keys and a lowercase "modulate to a ..." cue; reason: the plan code read "modulate to F#" as F and aborted the import on "modulate to a higher key" (task review finding, same class as the coordinator ruling on Task 2). Later, the key clash note uses `same_key`; a major key the house list spells another way (`G#`) is respelled (`Ab`) with a CHANGED note; `read_chart` runs `withhold_license`; reason: deep review part A Minor 1 (`be9421c`), Minor 5 (`af76149`) and Important 2 (`2cc969a`). Later, `_shown` is gone: notes use `place_of` and an unknown label is "the label on line N is unknown; kept as written" (open question 1, option C); a `modulate to` cue reads the flat and sharp symbols (Important 4); a file starting with a chord line, the CCLI line or a line that is a section label alone (a label word with at most a number, `*`, a note in parentheses or a colon, and a cue) has no title and is noted; an earlier CCLI line in the body is noted (Minor 7); brackets and braces in the title, authors, label, cue, note and words become parentheses with a CHANGED note; reason: deep review part B Important 4, 5, 8 and Minor 7, the user's decisions of 2026-12-09 (`b4ce172`, `b49161e`, `c8d7094`, `a85eb65`). Later, a title that starts with a section word (`Bridge Lorem Ipsum`) stays the title, since only a whole line that is a label has none, and a file starting with a chord line is tested; `_header_end` uses the same whole-line check, so a bold header line starting with a section word does not end the header; reason: re-review of the review fixes, 2026-12-09. |
| 11 | `68699e2` | a second bold block with other words now adds a `GUESSED` note naming the line and `Chorus N`, and its test asserts it; reason: the plan prose says "`Chorus 2`, noted" but its code made no note (task review finding). Later, `read_lyrics_sheet` runs `withhold_license`; reason: deep review part A Important 2 (`2cc969a`). Later, a line wholly in parentheses is a marker only when its label resolves to a road map token or it is just a count (`x2`, `2x`), otherwise a lyric line; a count after a blank line repeats the block above; a marker naming a missing section is noted; a chorus differing only by case or punctuation is the same chorus; a block longer than a slide is a verse of its own; brackets and braces in the words become parentheses with a CHANGED note; reason: deep review part B Important 7, Important 8 and Minor 6, the user's decision of 2026-12-09 (open question 4, option A) (`ad06277`, `b49161e`). Later, a count may be spelled with a space (`x 2`, `2 x`); a bare count right after a label marker repeats that marker's section; a wholly parenthesized line kept as words that holds a label word adds one GUESSED note naming its line; reason: re-review of the review fixes, 2026-12-09. |
| 12 | `d5ade39` | `merge_words` raises `SongImportError` (naming the place) for a letterless fragment that carries chords, bars or a lead-in, always keeps the last fragment's tail, clamps a chord on trailing punctuation to after the word, and keeps a lead-in's annotation flag, with four tests; reason: the plan code silently dropped or misplaced chords and bars (task review finding). Later, `merge_words` returns an `Imported` (kind `TEXT_CHART`, with notes) and carries the chords file's chord-only lines, comments, cues, sections of chords alone and section keys across, matched by section order, noting what it carried or could not place; a first-fragment lead-in stays a lead-in, a later one goes to its fragment's first letter with a note; a bar ending a middle fragment becomes an annotation `[*\|]` on the next fragment's first letter with a note; a sheet line with no letters passes through; letters are compared one for one; a chords line the sheet divides is named so; a chord over a kept space stays put; errors use `place_of`; `lines_divided_by` pairs sheet lines only within a section; reason: deep review part B Important 1, 2, 3, 5, 8 and Minor 1, 2, 3, 9, the user's decisions of 2026-12-09 (open question 1 and 3) (`a6683ec`, `b4ce172`). Later, the exact-offset check ignores case; a bar then a chord ending a middle fragment keep their order on the next letter (several bars still make one annotation); a letterless chords-file lyric line with no chords is left out with a note naming its place; the carry paths and the punctuation move are tested; reason: re-review of the review fixes, 2026-12-09. |
| 13 | `6a3f30b` | `import_file` raises `SongImportError` starting with the file name for a missing file, a folder or an unreadable file, never the folder or OS text (Important 6, `071d067`); `import_word` adds a GUESSED note counting the tabs the file held, because `docx_io` gives no per-line tab data (Important 5 stopgap, `0a2dffb`); a text file that is not UTF-8 is noted as read as Windows-1252, with a note per line holding an undefined byte, and UTF-16 is read by its byte order mark (Minor 4, `639bfdb`); reason: deep review part A Important 5, Important 6 and Minor 4. Later (`3b92238`), `import_file` reads a Word file with `tab_text=TAB_MARKER`, `word_lines` reads the marker as one space and sets `held_tab` on the line, and `import_word` refuses a chart whose chord line, or lyric line under one, held a tab (naming every such line), notes any other tab line as GUESSED (`lines 2 and 9 held a tab, read as a space`), and never refuses a lyrics sheet; the count-only note stays only for a document read without the marker, and `Imported.left_behind["tabs"]` still counts every tab, even one read as a space and named in a note; reason: the owner's decision of 2026-12-09, built after the merge. |

## Resume State

- Last completed task: Task 13: The entry points, and the four Lorem samples imported whole
- Commit SHA: 92072c4
- Checkboxes: 70/70 ticked
- Next task: none (plan complete)
- Known-failing tests / caveats: none failing. Final gate: ruff, ruff format, lint-imports and mypy clean; full suite 2162 passed. scripts/plan_end_gate.py does not exist in this repo, so the plan's "After the last task" gate stood in for the plan-boundary backstop. Divergences (Tasks 2, 4, 10, 11, 12) are in their as-built notes. Parked for the user: Task 10's `_shown` prints a label's first two words in notes (rule 7.1). Shared files (`pyproject.toml`, `tests/fitness/test_pure_imports.py`, `gate-progress.log`) may conflict with sibling wave-1 plans on merge; follow "The wave-1 import layers".
