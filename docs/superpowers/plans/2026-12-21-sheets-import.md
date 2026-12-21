# `sheets import` Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `sheets import <file> [--words <lyrics.docx>] [--as <file name>]`, which writes
a song source from one of the user's files and reports the round trip, and correct the
importer so a chart the toolkit built comes back with every chord where it was.

**Architecture:** Three importer changes come first (key and name helpers in
`importers/names.py`; marks past the words and end-of-line cues in `importers/marks.py`; a
lyrics sheet kind hint in `ImportOptions`). Then two command modules:
`commands/round_trip.py` builds a chart again and compares it, and
`commands/import_song.py` is the command (checks, what the folder adds, reading, printing,
writing). Rendered acceptance tests and the documentation close the plan.

**Task order:** 1 to 8 in order. Task 4's tests need Task 2 (a toolkit-built chart comes
back the same only with it). Task 5 needs Tasks 1 and 3. Task 6 needs Tasks 4 and 5.
Task 7 needs Tasks 2 and 6. Task 8 documents what Task 7 measured.

**Tech Stack:** Python 3.12, uv, pytest (xdist groups, testmon, hypothesis), ruff, mypy,
import-linter; LibreOffice and Ghostscript for the render tests.

**Spec:** `2026-12-21-sheets-import-design.md` (section numbers below
are its sections unless "parent" is said). Parent spec:
`docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md`.

**Status:** implemented 2026-12-21

**Staleness:** written against `b83a868`. If the code has moved since, run `/review-plan`
on this file before executing it.

## Global Constraints

- No song words or Scripture anywhere in the repository: tests and fixtures use Lorem Ipsum
only (parent 7.1). No printed line quotes more than two words of a lyric.

- No personal details in the repository (parent 7.1a): no user names, church names, license
numbers or `C:/Users/<name>` paths, in files or commit messages.

- Never write into the user's Songs folder from a test; tests build a temporary Songs tree
(`tests/service_tree.py`, `tests/build_tree.py`) under `tmp_path`.

- `sheets import` never replaces a file: every write is `files.write_new`.
- Results go to standard output; a `CommandError` goes to standard error as
`sheets import: <message>` with exit status 1 (`cli.run`).

- Unit tests follow the repository's style: a class per function or method under test, a
docstring `When ..., ... should ...` plus `Function under test:`, and `# Arrange`,
`# Act`, `# Assert` comments (a test of one statement carries no such comment). Read two
tests in the file you are adding to before writing one.

- This plan gives each test as a case and its expected result, with one written-out test
per task as the model. Write one test per case; a parametrized test may cover the cases
of one bullet.

- Every test run names its test files and goes through the machine-wide lock:
`python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <files> -q` (no
`--no-testmon`, no `-p no:testmon`). The full gate runs once at the end
(`.claude/gate.json`).

- In the last run step of every task, before `git add`, run
`uv run ruff format src tests && uv run ruff check src tests && uv run mypy && uv run lint-imports`
and stage what it changed.

- Import layers (`pyproject.toml`, `[tool.importlinter]`): `commands` may import `compose`,
`compare`, `check`, `importers`, `service`, `files`, `render`, `docx_io`, `chordpro`,
`profile`; `importers` may import `chordpro`, `docx_io`, `chords`, `profile` only.

- US spelling in prose, names and messages.
- Printed lines are quoted in this plan without their leading spaces; the indentation
  is the implementation code's (two spaces under the folder line, four under a heading).
- Stage and commit in separate tool calls; commit only the files the task names
(`git commit -m "..." -- <paths>`); after a hooked commit, confirm it landed with
`git log --oneline -1`. Do not run `pre-commit install` in this worktree.

---

## File Structure

| File | Change | Responsibility |
|---|---|---|
| `src/songsheets/importers/names.py` | modify | `source_key`, `variant_note`, `passed_over` |
| `src/songsheets/importers/chart.py` | modify | `_reference_key` uses `source_key`; `_RESPELLED` moves out |
| `src/songsheets/importers/marks.py` | modify | marks past the words; end-of-line cue |
| `src/songsheets/importers/result.py` | modify | `ImportOptions.sheet_kind` |
| `src/songsheets/importers/lyrics_sheet.py` | modify | read a sheet as the kind given |
| `src/songsheets/service/songs.py` | modify | `version_subfolder_of` |
| `src/songsheets/commands/build.py` | modify | `MAX_DIFFERENCES` and `LEGEND` made public |
| `src/songsheets/commands/round_trip.py` | create | build a chart again and compare it |
| `src/songsheets/commands/import_song.py` | create | the `import` command |
| `src/songsheets/cli.py` | modify | register the command after `build` |
| `tests/unit/test_importers_names.py`, `test_importers_chart.py`, `test_importers_marks.py`, `test_importers_lyrics_sheet.py`, `test_importers_result.py`, `test_importers.py` | modify | the importer changes |
| `tests/import_helpers.py` | create | `OPTIONS` and `write_built`, shared by the import tests |
| `tests/unit/test_importers_round_trip.py` | create | build, import, build again (font widths) |
| `tests/unit/test_command_round_trip.py`, `tests/unit/test_command_import.py`, `tests/unit/test_command_import_run.py` | create | the command |
| `tests/integration/test_command_import_rendered.py` | create | drawn by LibreOffice |
| `README.md`, the two specs, `docs/superpowers/plans/` | modify | documentation |

---

### Task 1: Key and name helpers in `importers.names`

**Files:**

- Modify: `src/songsheets/importers/names.py`
- Modify: `src/songsheets/importers/chart.py:46-50` (`_RESPELLED`) and `:178-187` (`_reference_key`)
- Test: `tests/unit/test_importers_names.py`, `tests/unit/test_importers_chart.py`

**Interfaces:**

- Consumes: `names.major_key(written) -> tuple[str, bool]`, `names.read_chart_name`,
`chords.ChordError`.

- Produces:
- `names.source_key(written: str) -> tuple[str, bool]`: the key a song source holds for a
  written key, and whether it differs from what was written. Raises `ChordError`.
- `names.variant_note(file_name: str, folder_name: str) -> str | None`
- `names.passed_over(file_name: str, folder_name: str) -> str | None`

- [x] **Step 1: Write the failing tests** in `tests/unit/test_importers_names.py` (one class
per function). The model:

```python
class TestSourceKey:
    @pytest.mark.parametrize(
        ("written", "expected"),
        [
            ("G", ("G", False)),
            ("Bm", ("D", True)),
            ("G#", ("Ab", True)),
            ("C#", ("Db", True)),
            ("Fb", ("E", True)),
        ],
    )
    def test_a_written_key_gives_the_key_a_source_holds(
        self, written: str, expected: tuple[str, bool]
    ) -> None:
        """When a key is written on a chart, source_key should give the source's key for it.

        Function under test: :func:`songsheets.importers.names.source_key`
        """
        assert source_key(written) == expected

    def test_a_name_that_is_no_key_is_refused(self) -> None:
        """When the text is no key, source_key should raise ChordError.

        Function under test: :func:`songsheets.importers.names.source_key`
        """
        with pytest.raises(ChordError):
            source_key("H")
```

Cases for `variant_note`: `("Lorem (blues) - G.docx", "Lorem")` gives `"blues"`;
`("Forever (Johnson) - G.docx", "Forever (Johnson)")` gives `None`;
`("Lorem - G.docx", "Lorem")` gives `None`; `("Lorem (Large Print) - #.docx", "Lorem")`
gives `"Large Print"`; a name with no `-` gives `None`; the folder name is compared
without regard to letter case.

Cases for `passed_over`: each of `Lorem - G (large print).docx`,
`Lorem - # chorus only.docx`, `Lorem - G short.docx`, `Lorem - G (no bridge).docx`,
`Lorem - C compact.docx`, `Lorem - G (LARGE PRINT).docx` and
`Lorem (large print) - G.docx` (folder `Lorem`) gives a reason; the large print ones give
exactly `a large print chart: its line cuts go into the source`, the others exactly
`a partial chart: the source lacks the sections it leaves out`. `Lorem - G.docx`,
`Lorem - C alt. 2.docx`, `Lorem - Bb (C capo 3).docx` and `Lorem - lyrics.docx` give
`None`.

In `tests/unit/test_importers_chart.py` add: a keyed chart named `Lorem - C#.docx` with
no `Key:` line imports with `song.key == "Db"` and the note
`changed: reference key Db, from C#` (build the chart with `tests/chart_helpers.py`, as
the file's other key tests do; find the existing test for a `G#` name and copy its shape).

- [x] **Step 2: Run them and see them fail**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_names.py tests/unit/test_importers_chart.py -q`
Expected: FAIL, `ImportError: cannot import name 'source_key'`.

- [x] **Step 3: Implement.** In `names.py` add (and move `_RESPELLED` here from `chart.py`,
with `C#` added):

```python
# A sharp or flat major key the house list spells another way (``G#`` is ``Ab``).
_RESPELLED = {
    "G#": "Ab",
    "D#": "Eb",
    "A#": "Bb",
    "C#": "Db",
    "Cb": "B",
    "E#": "F",
    "B#": "C",
    "Fb": "E",
}
_LARGE_PRINT = "large print"
_PARTIAL = ("chorus only", "short", "no bridge", "compact")
_BEFORE_KEY = re.compile(r"\(([^()]*)\)\s*$")


def source_key(written: str) -> tuple[str, bool]:
    """Return the key a song source holds for a written key, and whether it was changed.

    A minor key gives its relative major (``Bm`` gives ``("D", True)``); a major key the
    house list spells another way is respelled (``G#`` gives ``("Ab", True)``).

    Raises:
        ChordError: ``written`` is not a key.

    """
    try:
        return major_key(written)
    except ChordError:
        if written not in _RESPELLED:
            raise
        return _RESPELLED[written], True


def variant_note(file_name: str, folder_name: str) -> str | None:
    """Return the note in parentheses just before a chart name's `` - <key>`` part.

    ``Lorem (blues) - G.docx`` in the folder ``Lorem`` gives ``blues``. Parentheses that are
    part of the folder's own name are no note (``Forever (Johnson) - G.docx`` in
    ``Forever (Johnson)``); the folder's name is compared without regard to letter case.
    """
    stem = _SEPARATOR.sub(" - ", PurePath(file_name).stem)
    head, separator, _ = stem.rpartition(" - ")
    if not separator or head.strip().casefold() == folder_name.strip().casefold():
        return None
    found = _BEFORE_KEY.search(head)
    return found[1].strip() or None if found else None


def passed_over(file_name: str, folder_name: str) -> str | None:
    """Return why the catalog conversion passes a chart over, or None (spec section 4.5).

    A large print chart would put its cut lines into the source; a partial chart lacks
    sections. The words are looked for in the note after the key and in the variant note
    before it, in any letter case.
    """
    name = read_chart_name(file_name)
    notes = " ".join(
        note
        for note in (name.note if name else None, variant_note(file_name, folder_name))
        if note
    ).casefold()
    if _LARGE_PRINT in notes:
        return "a large print chart: its line cuts go into the source"
    if any(re.search(rf"\b{re.escape(word)}\b", notes) for word in _PARTIAL):
        return "a partial chart: the source lacks the sections it leaves out"
    return None
```

In `chart.py` delete `_RESPELLED`, import `source_key` from `names`, and replace lines
178-187 of `chart.py` (from `try:` through the final `return key, f"{key}, from {origin}"`)
with:

```python
    try:
        key, changed = source_key(written)
    except ChordError as error:
        raise SongImportError(f"the key {written!r} from {origin}: {error}") from error
    if changed:
        notes.changed(f"reference key {key}, from {written}")
        return key, f"{key}, from {written} in {origin}"
    return key, f"{key}, from {origin}"
```

Keep the `major_key` import: the key-change path (about line 242) still uses it.

- [x] **Step 4: Run the tests and the checks**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_names.py tests/unit/test_importers_chart.py tests/unit/test_importers.py -q`
Expected: PASS. Then the format, lint, mypy and import checks of Global Constraints.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/importers/names.py src/songsheets/importers/chart.py tests/unit/test_importers_names.py tests/unit/test_importers_chart.py
```

```bash
git commit -m "feat: importers read a C# key, variant notes and passed-over charts" -- src/songsheets/importers/names.py src/songsheets/importers/chart.py tests/unit/test_importers_names.py tests/unit/test_importers_chart.py
```

> **As built (`524cf69`):** matches plan.

---

### Task 2: Marks past the words and end-of-line cues

**Files:**

- Modify: `src/songsheets/importers/marks.py` (`pair_line`, lines 193-263; the module
docstring)

- Test: `tests/unit/test_importers_marks.py`
- Modify: `tests/unit/test_importers.py`
- Create: `tests/unit/test_importers_round_trip.py`

**Interfaces:**

- Consumes: `profile.MIN_CHORD_GAP_SPACES` (2), `profile.TIGHT_CHORD_GAP_SPACES` (1).
- Produces: `pair_line` with the same signature, placing marks by spec section 6.

**Background.** The build wants a mark at index `i` past the words `(i - len(words))`
spaces after the last letter (`compose/chordline.py:227`), then holds it at least two
spaces after the chord before it when it is the first mark past the words (a lead-in chord
included), and one space after an earlier mark past the words (`placement.py:337-343`).
Today `pair_line` measures later marks from the mark before, and sorts a lyric-line cue in
among the chords. The rule below was run on 2026-12-21 against 4,500 random Lorem lines
with no inexact rebuild.

- [x] **Step 1: Write the failing tests** in `tests/unit/test_importers_marks.py`, class
`TestPairLine` (use the file's `styled` and `measured` helpers; `styled` gives one unit
per character and `space=1`, so distances are character counts).

The model:

```python
    def test_later_marks_past_the_words_are_measured_from_the_last_letter(self) -> None:
        """When two chords stand past the words, pair_line should measure both from the words.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange: Am starts at column 5, the last letter's right edge; D starts 6
        # columns past the last letter.
        chord_line = styled("G    Am    D", [BOLD] * 12)
        lyric = styled("Lorem", [PLAIN] * 5, number=2)

        # Act
        line = pair_line(chord_line, lyric, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert line.lyric == "Lorem      "
        assert line.chords == (ChordMark(0, "G"), ChordMark(5, "Am"), ChordMark(11, "D"))
```

Cases (chord line / lyric line, each character one unit wide, expected source line as
ChordPro text from `chordpro.write` or as `Line` fields):

- `"G    A E | D"` over `"Lorem"`: A starts at the last letter's right edge, the rest one
  space apart. Expected lyric `"Lorem  | "` and chords `A` at 5, `E` at 6, `D` at 9: the
  run form `[A] [E] | [D]`.
- Case A, first mark at the minimum gap, where the nearest count would round up. Build
  both lines as `SourceLine` values by hand: the lyric
  `SourceLine(2, "Lorem", tuple(range(0, 6000, 1000)), (PLAIN,) * 5, 1000, 800)` and the
  chords `SourceLine(1, "G D", (0, 4600, 6600, 7300), (BOLD,) * 3, 1000, 800)`. `D` is
  exactly two spaces after `G` ends and 1.6 spaces past the last letter: the nearest
  count is 2, the rule gives 1. Assert `D` at index 6.
- Case B, the same with a lead-in chord as the only chord before it, with the widths of
  `[Am7] nisi[D]` as the build draws it: the lyric
  `SourceLine(2, "  nisi", (0, 3336, 6672, 11172, 15672, 20172, 24672), (PLAIN,) * 6, 3336, 800)`
  and the chords
  `SourceLine(1, "Am7 D", (0, 8000, 16000, 23669, 30341, 31000), (BOLD,) * 5, 3336, 800)`.
  `D` is two spaces after the lead-in and 1.70 spaces past the last letter. Assert the
  lead-in is `ChordMark(0, "Am7")` and `D` is at index 5.
- A mark not at the minimum gap keeps the nearest count: `"G          D"` (D ten units
  after G ends) over `"Lorem"`: D at index 5 + 6.
- A `||` past the words: lyric ends `"||"` and one note
  `changed: Verse 1, line 1: a double bar is rebuilt as two bars a space apart`.
- An italic `x2` on the chord line after the last chord past the words: an annotation
  mark placed by its distance, and one note
  `guessed: Verse 1, line 1: a cue after the last chord moves to the end of the lyric line`.
- End-of-line cue under chords past the words: chord line `"G    Am    D"`, lyric line
  `styled("Lorem   ^unus ictus", [PLAIN] * 8 + [BOLD_ITALIC] * 11, 2)`: the last mark is
  `ChordMark(11 + 3, "^unus ictus", annotation=True)` and comes after `D`.
- End-of-line cue with no chord past the words: `"G"` over
  `"Lorem ipsum   ^unus ictus"`: `ChordMark(14, "^unus ictus", annotation=True)`.
- End-of-line cue after a bar: chord line `"G     |"`, lyric `"Lorem  ^unus"`: the cue's
  index is the bar's index + 1 + 2.
- A caret cue on the chord line over the words is unchanged (the existing test
  `test_a_pointing_cue_on_the_chord_line_goes_to_the_letter_under_its_caret` passes
  untouched).

The existing tests `test_a_bar_at_the_end_of_the_words_follows_a_space` and
`test_a_repeat_brace_is_an_annotation_at_the_end` cover a bar and a brace cue and pass
untouched.

Update the existing tests whose expectation the spec changes, and no others:
`test_a_pointing_cue_goes_to_the_letter_under_its_caret` now expects
`ChordMark(14, "^unus ictus", annotation=True)` (rename it
`test_an_end_of_line_cue_keeps_its_caret_and_its_spaces` and fix its docstring). If
another existing test fails after Step 3, read it against spec section 6: change it only
if the spec changes what it asserts, and list each such test in your report.

In `tests/unit/test_importers.py`, `TestImportFile::test_the_numbers_sample` (about line
157) expects the old placing of the cue among the chords. Change its expected line to
`"[G]lorem[Am] | [Em]            [C]    [*^unus ictus]\n"` (12 spaces between `[Em]` and
`[C]`), notes still `()`.

Create `tests/unit/test_importers_round_trip.py`:

```python
"""Build a chart, import it and build it again: the two builds are the same (spec section 6).

Drawn with the font widths; `tests/integration/test_command_import_rendered.py` holds the
same promise as LibreOffice draws it.
"""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from songsheets import chordpro, compose
from songsheets.chordpro import LineKind, Section, Song
from songsheets.docx_io import from_bytes, to_bytes
from songsheets.importers import ImportOptions, import_word
from songsheets.importers.lines import TAB_MARKER
from songsheets.profile import CCLI_LICENSE_ENV
from tests.compose_helpers import LICENSE, with_format
from tests.docx_helpers import FIXTURES

SOURCE = FIXTURES / "lorem_sample_source.cho"
HEADER = (
    "{title: Lorem Ipsum}",
    "{composer: Consectetur Adipiscing}",
    "{copyright: 0000 Lorem Ipsum Publishing}",
    "{meta: ccli 0000000}",
    "{key: G}",
    "{tempo: 60}",
    "{x_roadmap: V1}",
)


@pytest.fixture(autouse=True)
def license_number(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the CCLI license variable to the Lorem number."""
    monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)


def build(song: Song, *, numbers: bool) -> compose.Built:
    """Build the song's numbers chart, or its keyed chart in its own keys."""
    if numbers:
        return compose.numbers_chart(song)
    return compose.keyed_chart(song, compose.chart_keys(song, None))


def imported(built: compose.Built, *, numbers: bool) -> Song:
    """Write the build, read it back as a file is read, and import it."""
    name = "Lorem Ipsum - #.docx" if numbers else "Lorem Ipsum - G.docx"
    document = from_bytes(to_bytes(built.document), name, tab_text=TAB_MARKER)
    options = ImportOptions(numbers_key="G", ccli_license=LICENSE)
    return import_word(document, name, options).song


def lyric_lines(song: Song) -> list[chordpro.Line]:
    """Return the song's lyric lines in order."""
    return [
        line
        for item in song.body
        if isinstance(item, Section)
        for line in item.lines
        if line.kind is LineKind.LYRIC
    ]
```

with these tests:

- `TestSampleSource`, parametrized over `numbers in (False, True)`: build the sample
  source, import it, build again: `with_format(second.document) ==
  with_format(first.document)`;`lyric_lines(imported song) == lyric_lines(source)`; and
  importing the second build gives the same song as importing the first.
- The same three assertions for the key-change source (copy the `KEY_CHANGE` text of
  `tests/integration/test_command_build_rendered.py` into this file as a constant; do not
  import from an integration test), keyed only.
- `TestRandomLines`, the property test:

```python
WORDS = ("Lorem", "ipsum", "dolor", "sit", "amet")
CHORDS = ("A", "Em", "G/B", "Am7", "F#m", "D", "Cmaj7")
tail_item = st.tuples(st.sampled_from((*CHORDS, "|")), st.integers(min_value=0, max_value=12))


@st.composite
def source_lines(draw: st.DrawFn) -> str:
    """Draw one lyric line of a source with one to four marks past its words."""
    count = draw(st.integers(min_value=1, max_value=4))
    over_last = draw(st.sampled_from(("", "[G]", "[Cmaj7]", "[F#m7]")))
    words = [f"[C]{WORDS[0]}", *WORDS[1:count], over_last + WORDS[count]]
    text = " ".join(words)
    for name, gap in draw(st.lists(tail_item, min_size=1, max_size=4)):
        spaces = max(gap, 1) if name == "|" else gap
        text += " " * spaces + (name if name == "|" else f"[{name}]")
    if draw(st.booleans()):
        text += " " * draw(st.integers(min_value=1, max_value=4)) + "[*^unus ictus]"
    if draw(st.booleans()):
        text = f"[{draw(st.sampled_from(CHORDS))}] {text}"
    return text


class TestRandomLines:
    @settings(max_examples=300, deadline=None)
    @given(line=source_lines(), numbers=st.booleans())
    def test_a_built_line_comes_back_the_same(self, line: str, numbers: bool) -> None:
        """When a built chart is imported and built again, the two builds should be the same.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        text = "\n".join((*HEADER, "{start_of_verse: Verse 1}", line, "{end_of_verse}"))
        first = build(chordpro.read(text), numbers=numbers)

        # Act
        second = build(imported(first, numbers=numbers), numbers=numbers)

        # Assert
        assert with_format(second.document) == with_format(first.document)
```

If `chordpro.read` refuses a drawn line (two marks at one index, a bar directly after a
chord), narrow the strategy with `hypothesis.assume` rather than catching the error, and
say so in your report. If the property fails on a line the strategy is right to draw,
stop and report the line (shrunk by hypothesis): do not weaken the assertion.

- [x] **Step 2: Run them and see them fail**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_marks.py tests/unit/test_importers_round_trip.py -q`
Expected: FAIL (the new cases; the sample source test reports differing lines).

- [x] **Step 3: Implement** in `marks.py`. Add the imports
`from dataclasses import dataclass, field` and
`from songsheets.profile import MIN_CHORD_GAP_SPACES, TIGHT_CHORD_GAP_SPACES`, then:

```python
def _end_cue(text: str) -> str:
    """Return an end-of-line cue as annotation text: its ``^`` or ``}`` kept, no brackets."""
    return text.strip().replace("[", "(").replace("]", ")")


@dataclass
class _Tail:
    """The marks past a line's words, written at their distance from the last letter.

    ``text`` is the lyric so far, padded with spaces up to each mark; ``free`` is the first
    index right of every mark and bar written (the end of the words at the start).
    """

    text: str
    space: int
    marks: list[ChordMark] = field(default_factory=list)
    base: int = field(init=False)
    free: int = field(init=False)
    started: bool = False
    after_bar: bool = False

    def __post_init__(self) -> None:
        """Remember where the words end."""
        self.base = self.free = len(self.text)

    def add(self, token: Token, name: str, distance: int, gap: int | None) -> None:
        """Write one chord, bar or chord-line cue past the words (spec section 6).

        ``distance`` is from the last letter's right edge to the token's left edge; ``gap``
        is from the right edge of the mark before it (a lead-in chord included), or None
        when nothing stands before it.
        """
        count = _spaces(distance, self.space, 0)
        minimum = TIGHT_CHORD_GAP_SPACES if self.started else MIN_CHORD_GAP_SPACES
        if gap is not None and gap <= minimum * self.space:
            # At the build's minimum gap the build puts the mark back where it was, so it
            # is written as close as the source allows, never right of where it is.
            if self.started:
                count = self.free + (1 if self.after_bar else 0) - self.base
            else:
                count = max(0, distance // self.space)
        if token.kind == "bar":
            count = max(count, 1)
        index = self.base + count
        if self.started:
            index = max(index, self.free)
        self.text += " " * (index - len(self.text))
        if token.kind == "bar":
            self.text += token.text
            self.free = index + len(token.text)
        else:
            self.marks.append(ChordMark(index, name, annotation=token.kind != "chord"))
            self.free = index + 1
        self.started = True
        self.after_bar = token.kind == "bar"

    def add_end_cue(self, text: str, typed: int) -> None:
        """Write an end-of-line cue ``typed`` spaces after the last mark, bar or word."""
        start = self.free - 1 if self.started and not self.after_bar else self.free
        index = start + typed
        self.text += " " * (index - len(self.text))
        self.marks.append(ChordMark(index, _end_cue(text), annotation=True))
```

`free` after a chord at index `i` is `i + 1` (the next mark may stand one character on,
`[A] [E]`); after a bar at `i` it is `i + 1` too, and the next mark at the minimum gap
takes `free + 1` (`| [D]`). An end-of-line cue counts from the last mark's own index
(`free - 1`) or from one past the last bar (`free`), as `compose/chordline.py:198-201`
does.

Replace the body of `pair_line` from `items = chord_tokens(...)` to the end with:

```python
    items = chord_tokens(chords) if chords is not None else []
    items.sort(key=lambda token: token.start)
    cues = [*items, *([cue] if cue is not None else [])]
    if has_brackets(lyric.text[:words_end]) or any(_cue_has_brackets(token) for token in cues):
        note_parenthesized(notes, where)
    over: list[ChordMark] = []
    lead_in: ChordMark | None = None
    tail = _Tail(clean.text, lyric.space)
    bar_noted = False
    chord_seen = False
    previous_end: int | None = None
    number = chords.number if chords is not None else lyric.number
    letters = [index for index in range(first, last) if not raw[index].isspace()]
    for token in items:
        name = _name(token, spelling, number)
        is_lead_in = (
            not chord_seen
            and token.kind == "chord"
            and first > 0
            and token.start < xs[first] - lyric.allowance
        )
        chord_seen = chord_seen or token.kind == "chord"
        if is_lead_in:
            lead_in = ChordMark(0, name)
            previous_end = token.end
            continue
        nearest = min([*letters, last], key=lambda i: (abs(xs[i] - token.start), i))
        if nearest < last:
            if token.kind == "bar" and not bar_noted:
                notes.guessed(f"{where}: a bar line over the words is kept as an annotation")
                bar_noted = True
            over.append(ChordMark(clean.index[nearest], name, annotation=token.kind != "chord"))
        else:
            gap = None if previous_end is None else token.start - previous_end
            tail.add(token, name, token.start - xs[last], gap)
            if token.kind == "bar" and len(token.text) > 1:
                notes.changed(f"{where}: a double bar is rebuilt as two bars a space apart")
            if token.kind == "cue":
                notes.guessed(
                    f"{where}: a cue after the last chord moves to the end of the lyric line"
                )
        previous_end = token.end
    if cue is not None:
        cue_start = words_end
        while lyric.text[cue_start].isspace():
            cue_start += 1
        tail.add_end_cue(cue.text, cue_start - words_end)
    return Line(kind=LineKind.LYRIC, lyric=tail.text, chords=(*over, *tail.marks), lead_in=lead_in)
```

The `positioned` field of `Token` is no longer read: remove it and the argument in
`_words_and_cue`. Rewrite the module docstring's sentence on marks past the words to
state the rule of spec section 6 (distance from the last letter for every mark; the
minimum-gap exception; an end-of-line cue after every mark with its caret kept).

- [x] **Step 4: Run the tests and the checks**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_marks.py tests/unit/test_importers_round_trip.py tests/unit/test_importers.py tests/unit/test_importers_chart.py tests/unit/test_importers_words.py tests/unit/test_compose_samples.py -q`
Expected: PASS. A failure in another importer test file is handled as Step 1 says (change
only what the spec changes; report each). Then the checks of Global Constraints.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/importers/marks.py tests/unit/test_importers_marks.py tests/unit/test_importers.py tests/unit/test_importers_round_trip.py
```

```bash
git commit -m "fix: imported marks past the words keep their distance from the last letter" -- src/songsheets/importers/marks.py tests/unit/test_importers_marks.py tests/unit/test_importers.py tests/unit/test_importers_round_trip.py
```

(Add any other test file Step 4 made you change to both commands.)

> **As built (`e4e9599`):** matches plan.

---

### Task 3: A lyrics sheet's kind may be given

**Files:**

- Modify: `src/songsheets/importers/result.py` (`ImportOptions`)
- Modify: `src/songsheets/importers/lyrics_sheet.py:182-186` (`read_lyrics_sheet`)
- Test: `tests/unit/test_importers_result.py`, `tests/unit/test_importers_lyrics_sheet.py`

**Interfaces:**

- Produces: `ImportOptions(numbers_key=None, ccli_license=None, sheet_kind=None)` where
`sheet_kind: SourceKind | None` is `None`, `SourceKind.SLIDE_SHEET` or
`SourceKind.CONGREGATION_SHEET`; any other value raises `ValueError` when the options are
made.

- [x] **Step 1: Write the failing tests.**
- `test_importers_result.py`: `ImportOptions(sheet_kind=SourceKind.HOUSE_CHART)` raises
  `ValueError` whose message holds `sheet_kind`; the two lyrics kinds and `None` are
  accepted.
- `test_importers_lyrics_sheet.py` (read how the file builds sheets from lines first):
  - a sheet of two short plain blocks and no markers (the guess: slide sheet), given
    `sheet_kind=SourceKind.CONGREGATION_SHEET`: kind `CONGREGATION_SHEET`, two verse
    sections (not one joined verse), `song.roadmap is None`, the note
    `guessed: read as a congregation lyrics sheet, as its name says; its blocks and repeat markers look like a slide sheet`,
    and no note starting `read as a slide lyrics sheet: no repeat markers`;
  - a sheet with one block of eight lines and no markers (the guess: congregation
    sheet), given `SourceKind.SLIDE_SHEET`: kind `SLIDE_SHEET` and the note
    `guessed: read as a slide lyrics sheet, as its name says; it has no repeat markers and a block longer than a slide`;
  - a sheet given the kind the guess would give: the same song as with `None`, and no
    note starting `read as a`;
  - `None`: the existing tests pass untouched.

- [x] **Step 2: Run them and see them fail**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_result.py tests/unit/test_importers_lyrics_sheet.py -q`
Expected: FAIL, `TypeError: ... unexpected keyword argument 'sheet_kind'`.

- [x] **Step 3: Implement.** In `result.py`, `ImportOptions` gains the field and the check
(extend the class docstring with one sentence on `sheet_kind`):

```python
    numbers_key: str | None = None
    ccli_license: str | None = field(default=None, repr=False)
    sheet_kind: SourceKind | None = None

    def __post_init__(self) -> None:
        """Refuse a ``sheet_kind`` that is not a kind of lyrics sheet."""
        allowed = (None, SourceKind.SLIDE_SHEET, SourceKind.CONGREGATION_SHEET)
        if self.sheet_kind not in allowed:
            raise ValueError(f"sheet_kind must be a kind of lyrics sheet, not {self.sheet_kind}")
```

In `lyrics_sheet.py` replace

```python
    slide = any(block.markers for block in blocks)
    if not slide and all(len(block.lines) <= _LONGEST_SLIDE for block in blocks):
        notes.guessed("read as a slide lyrics sheet: no repeat markers and no long blocks")
        slide = True
```

with

```python
    slide = _kind(blocks, options, notes)
```

and add above `read_lyrics_sheet`:

```python
_AS_CONGREGATION = (
    "read as a congregation lyrics sheet, as its name says; its blocks and repeat markers "
    "look like a slide sheet"
)
_AS_SLIDE = (
    "read as a slide lyrics sheet, as its name says; it has no repeat markers and a block "
    "longer than a slide"
)


def _kind(blocks: Sequence[_Block], options: ImportOptions, notes: NoteList) -> bool:
    """Return whether the sheet is read as a slide sheet: the kind given, else a guess.

    The guess: repeat markers, or no block longer than a slide, mean a slide sheet. With a
    kind given, the note that explains the guess is left out, and one note says when the
    kind given is not what the guess would have been.
    """
    marked = any(block.markers for block in blocks)
    short = all(len(block.lines) <= _LONGEST_SLIDE for block in blocks)
    guess = marked or short
    if options.sheet_kind is None:
        if short and not marked:
            notes.guessed("read as a slide lyrics sheet: no repeat markers and no long blocks")
        return guess
    slide = options.sheet_kind is SourceKind.SLIDE_SHEET
    if slide != guess:
        notes.guessed(_AS_SLIDE if slide else _AS_CONGREGATION)
    return slide
```

- [x] **Step 4: Run the tests and the checks**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_importers_result.py tests/unit/test_importers_lyrics_sheet.py tests/unit/test_importers.py -q`
Expected: PASS. Then the checks of Global Constraints.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/importers/result.py src/songsheets/importers/lyrics_sheet.py tests/unit/test_importers_result.py tests/unit/test_importers_lyrics_sheet.py
```

```bash
git commit -m "feat: a lyrics sheet can be imported as the kind its name gives" -- src/songsheets/importers/result.py src/songsheets/importers/lyrics_sheet.py tests/unit/test_importers_result.py tests/unit/test_importers_lyrics_sheet.py
```

> **As built (`a7353b5`):** diverged — `tests/unit/test_importers_chart.py` also changed: its `imported()` helper takes keyword-only `numbers_key` and `ccli_license` instead of `**options: str`; reason: mypy refused `**options` once `ImportOptions` had a non-string field.

---

### Task 4: `commands/round_trip.py`

**Files:**

- Create: `src/songsheets/commands/round_trip.py`
- Modify: `src/songsheets/commands/build.py` (`_MAX_DIFFERENCES` becomes `MAX_DIFFERENCES`,
`_LEGEND` becomes `LEGEND`, at their definitions and every use)

- Create: `tests/import_helpers.py`
- Test: `tests/unit/test_command_round_trip.py`

**Interfaces:**

- Consumes: `compose.numbers_chart`, `compose.keyed_chart`, `compose.chart_keys`,
`compose.ComposeError`, `compare.compare_files(reference, sheet, *, chart, draw)`,
`compare.CompareError`, `compare.Comparison`, `render.RenderError`,
`render.process.work_folder`, `docx_io.to_bytes`, `importers.Imported`.

- Produces:

```python
@dataclass(frozen=True)
class RoundTrip:
    """What the round trip found: the line that heads it and the lines under it."""

    heading: str
    lines: tuple[str, ...] = ()
    comparison: Comparison | None = None


def not_run(reason: str) -> RoundTrip: ...


def round_trip(
    imported: Imported, original: Path, *, draw: Callable[[Path], Sequence[Page]]
) -> RoundTrip: ...
```

`heading` is `round trip: built again as a numbers chart and compared with <original
name>`(or`a keyed chart`), or`round trip: not run: <reason>`.`lines` are unindented.

- [x] **Step 1: Write the failing tests** in `tests/unit/test_command_round_trip.py`. Draw
with `tests.build_tree.font_width_draw`. Set the license variable as
`tests/unit/test_importers_round_trip.py` does. `OPTIONS` and `write_built` come from
`tests.import_helpers`, which the command tests of Tasks 4, 6 and 7 share. Create
`tests/import_helpers.py` with:

```python
"""Helpers the `sheets import` tests share: a toolkit-built Lorem chart and import options."""

from __future__ import annotations

from pathlib import Path

from songsheets import chordpro, compose
from songsheets.docx_io import to_bytes
from songsheets.importers import ImportOptions
from tests.build_tree import SAMPLE_SOURCE
from tests.compose_helpers import LICENSE

OPTIONS = ImportOptions(numbers_key="G", ccli_license=LICENSE)


def write_built(folder: Path, *, numbers: bool) -> Path:
    """Write the toolkit's chart of the Lorem sample source into ``folder``; return its path."""
    song = chordpro.read(SAMPLE_SOURCE.read_text(encoding="utf-8"))
    if numbers:
        built = compose.numbers_chart(song)
    else:
        built = compose.keyed_chart(song, compose.chart_keys(song, None))
    path = folder / ("Lorem Ipsum - #.docx" if numbers else "Lorem Ipsum - G.docx")
    path.write_bytes(to_bytes(built.document))
    return path
```

Import a written chart with `importers.import_file(path, OPTIONS)`.

The model:

```python
class TestRoundTrip:
    def test_a_chart_the_toolkit_built_comes_back_the_same(self, tmp_path: Path) -> None:
        """When a toolkit-built chart is imported, round_trip should find no chord moved.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        chart = write_built(tmp_path, numbers=False)
        imported = import_file(chart, OPTIONS)

        # Act
        result = round_trip(imported, chart, draw=font_width_draw)

        # Assert
        assert result.heading == (
            "round trip: built again as a keyed chart and compared with Lorem Ipsum - G.docx"
        )
        assert result.lines == ("the same", "largest move: 0.00 pt")
        assert result.comparison is not None and result.comparison.same
```

Cases:

- the numbers chart: heading says `a numbers chart`, lines as above;
- `last_chord_moved(chart, target)` (`tests.compare_helpers`; no `fine`; it works on a
  keyed chart built from the sample only): `result.lines == ("1 chord moved",
  "line 7 (Lorem ipsum): C moved 3.34 pt right", "largest move: 3.34 pt")` and
  `result.comparison.moved[0].place == "line 7 (Lorem ipsum)"`;
- `last_chord_moved(chart, target, fine=True)` (a 2 pt space, 0.56 pt, under the 0.8 pt
  allowance): `result.lines == ("the same", "largest move: 0.56 pt")`; no line ends
  `--all lists them`, although `Comparison.notes()` holds such a line. This is the case
  that tests the filter;
- a chart with a line the build lacks (append a lyric line to the written chart with
  `tests/chart_helpers.py` or by editing the `Document` and writing it with `to_bytes`):
  `lines[1] == LEGEND`;
- more than 12 detail lines (a chart whose every lyric line is changed: build from a
  source, then compare against an import of a different Lorem source by passing an
  `Imported` whose song has other words): the lines end `and N more` and hold 12 detail
  lines between the summary (and legend) and it;
- `ComposeError` (an `Imported` whose song has `key=None` and chords): heading starts
  `round trip: not run:`, `lines == ()`, `comparison is None`;
- a chart with a page footer (`CompareError`; find how
  `tests/unit/test_command_build_write.py` makes one), a `draw` that raises
  `render.RenderError("stopped")`, and a `draw` that raises `OSError("disk")`: each
  `not run:` with the error's text;
- `not_run("a text file has no drawn chart to compare with").heading ==
  "round trip: not run: a text file has no drawn chart to compare with"`;
- nothing is written beside the original (the folder's listing is the same before and
  after).

- [x] **Step 2: Run them and see them fail**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_round_trip.py -q`
Expected: FAIL, `ModuleNotFoundError: No module named 'songsheets.commands.round_trip'`.

- [x] **Step 3: Implement.** Rename the two constants in `build.py`. Create
`round_trip.py`:

```python
"""Build an imported chart again and compare it with the chart it came from (the round trip).

Design: ``2026-12-21-sheets-import-design.md``, section 4. `sheets import` runs this for a
chart read from a Word file; `sheets catalog` will run it for every folder. The build is
written in a temporary folder, never beside the original.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from songsheets.commands.build import LEGEND, MAX_DIFFERENCES
from songsheets.compare import CompareError, Comparison, compare_files
from songsheets.compose import ComposeError, chart_keys, keyed_chart, numbers_chart
from songsheets.docx_io import to_bytes
from songsheets.importers import Imported
from songsheets.render import Page, RenderError
from songsheets.render.process import work_folder

_NOTHING_MOVED = "largest move: 0.00 pt"


@dataclass(frozen=True)
class RoundTrip:
    """What the round trip found: the line that heads it and the lines under it."""

    heading: str
    lines: tuple[str, ...] = ()
    comparison: Comparison | None = None


def not_run(reason: str) -> RoundTrip:
    """Return the result of a round trip that was not run, with the reason."""
    return RoundTrip(f"round trip: not run: {reason}")


def _lines(comparison: Comparison) -> tuple[str, ...]:
    """Return the summary, the legend when a chord or line is in one file only, and the detail.

    The detail is ``Comparison.notes()`` without its ``--all`` line, ``MAX_DIFFERENCES`` lines
    at most, then how many more there are. A comparison with no chord moved at all says so.
    """
    detail = [
        line.strip()
        for line in comparison.notes()
        if not line.strip().endswith("--all lists them")
    ]
    if not comparison.moved:
        detail.append(_NOTHING_MOVED)
    shown = detail[:MAX_DIFFERENCES]
    if len(detail) > len(shown):
        shown.append(f"and {len(detail) - len(shown)} more")
    one_sided = (
        comparison.added or comparison.removed or comparison.lines_added or comparison.lines_removed
    )
    return (comparison.summary(), *((LEGEND,) if one_sided else ()), *shown)


def round_trip(
    imported: Imported, original: Path, *, draw: Callable[[Path], Sequence[Page]]
) -> RoundTrip:
    """Build ``imported`` again as the kind of chart it came from and compare with ``original``.

    The build is the reference and ``original`` the sheet, so every line number is the
    original's. A round trip that cannot run (the build is refused, the chart cannot be
    compared or drawn, the disk fails) is returned as not run, with the reason; nothing is
    raised for those.
    """
    song = imported.song
    try:
        if imported.numbers:
            built, what = numbers_chart(song), "a numbers chart"
        else:
            built, what = keyed_chart(song, chart_keys(song, None)), "a keyed chart"
    except ComposeError as error:
        return not_run(str(error))
    try:
        with work_folder(quiet_removal=True) as folder:
            (folder / "build").mkdir()
            again = folder / "build" / f"{original.stem}.docx"
            again.write_bytes(to_bytes(built.document))
            comparison = compare_files(again, original, chart=True, draw=draw)
    except (CompareError, RenderError) as error:
        return not_run(str(error))
    except OSError as error:
        return not_run(error.strerror or str(error))
    heading = f"round trip: built again as {what} and compared with {original.name}"
    return RoundTrip(heading, _lines(comparison), comparison)
```

- [x] **Step 4: Run the tests and the checks**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_round_trip.py tests/unit/test_command_build.py tests/unit/test_command_build_write.py -q`
Expected: PASS. Then the checks of Global Constraints.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/commands/round_trip.py src/songsheets/commands/build.py tests/import_helpers.py tests/unit/test_command_round_trip.py
```

```bash
git commit -m "feat: the round trip builds an imported chart again and compares it" -- src/songsheets/commands/round_trip.py src/songsheets/commands/build.py tests/import_helpers.py tests/unit/test_command_round_trip.py
```

> **As built (`8d18607`):** diverged — review fixes `6c88db6`, `fd5d387` and `193d950` changed `_lines` (the largest move is always the second line, outside the 12-line cap) and the not-run reasons (no temporary or full paths); reason: per-task review and the local try, recorded in spec section 4.

---

### Task 5: `sheets import`: the request, the place and what the folder adds

**Files:**

- Modify: `src/songsheets/service/songs.py` (add `version_subfolder_of`)
- Create: `src/songsheets/commands/import_song.py` (first half)
- Test: `tests/unit/test_command_import.py`, `tests/unit/test_service_songs.py` (or the
existing test file for `service/songs.py`; find it with `grep -l song_folders tests/unit`)

**Interfaces:**

- Consumes: Task 1 (`source_key`, `variant_note`), Task 3 (`ImportOptions.sheet_kind`),
`service.songs.song_folders`, `files.check_as_name`, `check.kind_from_path`,
`check.is_ppt_lyrics_name`, `check.Sheet`, `check.CheckError`,
`commands.sheet_names.folder_sheets`, `importers.names.read_chart_name`.

- Produces (all in `commands/import_song.py` unless said):

```python
# service/songs.py
def version_subfolder_of(folder: Path, songs_root: Path) -> Path | None: ...

@dataclass(frozen=True)
class Request:
    file: Path
    words: Path | None = None
    as_name: str | None = None

@dataclass(frozen=True)
class Place:
    folder: Path   # the song folder, resolved
    target: Path   # the .cho to write

def find_place(request: Request, songs_root: Path) -> Place: ...          # CommandError
def plain_keyed_charts(folder: Path) -> list[Path]: ...                   # OSError
def reference_key(folder: Path, echo: Callable[[str], None]) -> tuple[str, str] | None: ...
def sheet_hint(path: Path) -> SourceKind | None: ...
def folder_lyrics_sheet(folder: Path) -> Path | None: ...                 # OSError
```

`reference_key` returns `(key as written, chart file name)` of the newest plain keyed
chart whose key `source_key` accepts, or `None`; it echoes
`not used for the key: <name>: <reason>` for each chart it passes over, given unindented
(the caller indents it).

- [x] **Step 1: Write the failing tests** in `tests/unit/test_command_import.py`. Fixture:
the test file defines the fixture (`tests/service_tree.py`: every song folder there
already has a source; delete `Lorem Ipsum/Lorem Ipsum.cho` where a test needs a folder
with none):

```python
@pytest.fixture
def songs(tmp_path: Path) -> Path:
    """A Lorem Songs folder; every song folder in it has a source."""
    return make_songs_tree(tmp_path)
```

Put charts in folders with `tests.docx_helpers.copy_sample(folder, name,
sample)`(`sample`is`"keyed"`,`"numbers"`,`"lyrics"`,`"congregation"`; read the
helper). Set a file's saved time with `os.utime(path, (stamp, stamp))`.

The model:

```python
class TestFindPlace:
    def test_a_folder_with_no_source_gets_one_named_after_it(self, songs: Path) -> None:
        """When the song folder has no source, find_place should target <folder name>.cho.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = songs / "Lorem Ipsum"
        (folder / "Lorem Ipsum.cho").unlink()
        chart = copy_sample(folder, "Lorem Ipsum - #.docx", "numbers")

        # Act
        place = find_place(Request(chart), songs)

        # Assert
        assert place == Place(folder.resolve(), folder.resolve() / "Lorem Ipsum.cho")
```

Cases for `find_place` (each refusal: `pytest.raises(CommandError, match=...)` and the
folder's listing unchanged):

- a missing file: `no such file`; a folder given as the file: `not a file`;
- `Lorem Ipsum/notes.pdf`: `import reads .docx, .doc and .txt files only`;
- a `.DOCX`, a `.doc` and a `.txt` name are accepted;
- a file in `tmp_path` outside `songs`, in `Christmas songs` itself, in
  `Dolor Sit/_backups`, in `__About, Other/Template`, and in
  `Dolor Sit/mashup- Lorem + Ipsum/mashup- Inner`: each
  `not inside a song folder of the Songs folder`;
- a file in `Dolor Sit/Lorem version`:
  `in a version subfolder of Dolor Sit; importing an arrangement is not built yet`;
- a file in `Dolor Sit/mashup- Lorem + Ipsum` and in `Christmas songs/Amet Consectetur`
  is placed in that folder;
- a relative `file` path is resolved against the current folder (`monkeypatch.chdir`);
- `words` missing: `--words`, `no such file`; `words` a `.txt`: `--words`,
  `must be a .docx lyrics sheet`;
- a folder with a source and no `as_name`: the message holds
  `already has a song source, Lorem Ipsum.cho, which was not changed` and `--as`;
- `as_name` in a folder with no source: `--as: Lorem Ipsum has no song source yet`;
- `as_name` `sub/x.cho`, `x.txt` and an existing name: each refused with a message
  starting `--as`;
- `as_name="Lorem Ipsum (import).cho"` in a folder with a source: the target is that
  name in the folder.

Cases for `plain_keyed_charts` and `reference_key`:

- `- G.docx` (older) and `- A.docx` (newer): `("A", "Lorem Ipsum - A.docx")`;
- two saved in the same second: the later name in alphabetical order;
- `- Bm.docx` only: `("Bm", ...)`; `- D,E.docx`: `("D", ...)`; a `- G.doc`: counts;
- `- G (large print).docx`, `- C alt. 2.docx`, `Lorem Ipsum (blues) - G.docx`, `- #.docx`
  and `~$rem Ipsum - G.docx`: none is used; with only these, `None`;
- a newest plain keyed chart whose key is refused, with `- G.docx` older: `source_key`
  accepts every key `read_chart_name` reads, so use
  `monkeypatch.setattr("songsheets.commands.import_song.source_key", refuse)`, where
  `refuse` raises `ChordError` for `A` and otherwise calls the real function; with
  `- A.docx` newest the result is `("G", "Lorem Ipsum - G.docx")` and one echoed line
  starts `not used for the key: Lorem Ipsum - A.docx`.
- no chart at all: `None`.

Cases for `sheet_hint`: `- lyrics (congregation sheet).docx` gives
`CONGREGATION_SHEET`; a plain `- lyrics.docx` beside `- PPT lyrics.docx` gives
`CONGREGATION_SHEET`; `- PPT lyrics.docx` gives `SLIDE_SHEET`; a plain `- lyrics.docx`
alone gives `None`; `- G.docx`, `notes.txt` and `Odd name.docx` give `None`.

Cases for `folder_lyrics_sheet`: a slide sheet (older) and a congregation sheet (newer)
give the slide sheet; in an older folder (`- PPT lyrics` and plain `- lyrics`) the
`PPT lyrics` one; only a congregation sheet gives it; no lyrics sheet gives `None`.

Cases for `version_subfolder_of` (in the `service/songs` test file):
`Dolor Sit/Lorem version` gives `songs / "Dolor Sit"`; `Dolor Sit/_backups`,
`Dolor Sit/mashup- Lorem + Ipsum`, `Dolor Sit/mashup- Lorem + Ipsum/mashup- Inner`,
`Dolor Sit` itself and a folder outside `songs` give `None`.

- [x] **Step 2: Run them and see them fail**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_import.py -q`
Expected: FAIL, `ModuleNotFoundError: No module named 'songsheets.commands.import_song'`.

- [x] **Step 3: Implement.** In `service/songs.py`:

```python
def version_subfolder_of(folder: Path, songs_root: Path) -> Path | None:
    """Return the song folder that ``folder`` is a version subfolder of, or None.

    A version subfolder is a folder directly in a song folder that is not a mashup folder
    and not on the never-read list; a folder inside a mashup folder is not one (mashups do
    not nest, spec section 4.3).

    Raises:
        OSError: a folder cannot be listed.

    """
    never = {_fold(name) for name in NEVER_READ_FOLDERS}
    if _fold(folder.name) in never or _is_mashup(folder):
        return None
    parent = folder.resolve().parent
    for song in song_folders(songs_root):
        if song.resolve() == parent:
            return None if _is_mashup(song) else song
    return None
```

Create `commands/import_song.py` with its module docstring (`"""`sheets import`: write a
song source from one of the user's files.` ... naming the design spec and that it never
replaces a file), and:

```python
_TYPES = (".docx", ".doc", ".txt")
_SOURCE_SUFFIX = ".cho"
_WORD_TYPES = (".docx", ".doc")


@dataclass(frozen=True)
class Request:
    """What the command line asked for (spec section 1)."""

    file: Path
    words: Path | None = None
    as_name: str | None = None


@dataclass(frozen=True)
class Place:
    """Where the import goes: the song folder of the file, and the source to write."""

    folder: Path
    target: Path


def _why(error: OSError) -> str:
    """Return the operating system's reason for ``error``, or the error's own text."""
    return error.strerror or str(error)


def _song_folder(file: Path, songs_root: Path) -> Path:
    """Return the song folder ``file`` is directly in, resolved.

    Raises:
        CommandError: the file is in a version subfolder, or in no song folder, or a folder
            cannot be listed.

    """
    folder = file.resolve().parent
    try:
        if any(song.resolve() == folder for song in song_folders(songs_root)):
            return folder
        song = version_subfolder_of(folder, songs_root)
    except OSError as error:
        where = error.filename or songs_root
        raise CommandError(f"{where}: could not be listed: {_why(error)}") from error
    if song is not None:
        raise CommandError(
            f"{file.name}: in a version subfolder of {song.name}; importing an arrangement "
            "is not built yet"
        )
    raise CommandError(f"{file}: not inside a song folder of the Songs folder")


def find_place(request: Request, songs_root: Path) -> Place:
    """Check the file, the ``--words`` file and the target, reading no file's contents.

    Raises:
        CommandError: any refusal of spec section 1, steps 2 to 4; the message names the
            file or the option.

    """
    file = request.file
    if not file.exists():
        raise CommandError(f"{file}: no such file")
    if not file.is_file():
        raise CommandError(f"{file}: not a file")
    if file.suffix.lower() not in _TYPES:
        raise CommandError(f"{file.name}: import reads .docx, .doc and .txt files only")
    folder = _song_folder(file, songs_root)
    words = request.words
    if words is not None:
        if not words.is_file():
            raise CommandError(f"--words {words}: no such file")
        if words.suffix.lower() != ".docx":
            raise CommandError(f"--words {words.name}: must be a .docx lyrics sheet")
    source = folder / f"{folder.name}{_SOURCE_SUFFIX}"
    if request.as_name is None:
        if source.is_file():
            raise CommandError(
                f"{folder.name}: already has a song source, {source.name}, which was not "
                "changed; to write this import beside it for merging by hand, give "
                "--as <file name>.cho"
            )
        return Place(folder, source)
    if not source.is_file():
        raise CommandError(
            f"--as: {folder.name} has no song source yet; leave out --as and the import "
            "becomes its source"
        )
    try:
        target = files.check_as_name(request.as_name, folder=folder, suffix=_SOURCE_SUFFIX)
    except files.AsNameError as error:
        raise CommandError(str(error)) from error
    return Place(folder, target)


def plain_keyed_charts(folder: Path) -> list[Path]:
    """Return the folder's plain keyed charts (`.docx` and `.doc`), newest first.

    Plain: the name gives a key, no note after it and no variant note before it (spec
    section 2). Word's ``~$`` owner files are passed over. Saved times are compared to the
    second; of two saved in the same second the later name in alphabetical order comes
    first, ignoring letter case.

    Raises:
        OSError: the folder cannot be listed.

    """
    found: list[tuple[int, str, Path]] = []
    for path in folder.iterdir():
        if (
            path.name.startswith(files.WORD_LOCK_PREFIX)
            or path.suffix.lower() not in _WORD_TYPES
            or not path.is_file()
        ):
            continue
        name = read_chart_name(path.name)
        if name is None or name.numbers or not name.keys or not name.plain:
            continue
        if variant_note(path.name, folder.name) is not None:
            continue
        found.append((int(path.stat().st_mtime), path.name.casefold(), path))
    found.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item[2] for item in found]


def reference_key(folder: Path, echo: Callable[[str], None]) -> tuple[str, str] | None:
    """Return the key, as written, and the name of the folder's newest plain keyed chart.

    A chart whose key cannot be read is passed over with a line to ``echo``, given
    unindented. None when the folder has no such chart (decision D20: the key is then C).

    Raises:
        OSError: the folder cannot be listed.

    """
    for path in plain_keyed_charts(folder):
        name = read_chart_name(path.name)
        if name is None:  # plain_keyed_charts lists only names that read
            continue
        written = name.keys[0]
        try:
            source_key(written)
        except ChordError as error:
            echo(f"not used for the key: {path.name}: {error}")
            continue
        return written, path.name
    return None


def sheet_hint(path: Path) -> SourceKind | None:
    """Return the kind of lyrics sheet a file's name and folder say it is, or None.

    A congregation sheet by its name, or a plain ``- lyrics`` beside a ``- PPT lyrics`` sheet
    (decision B13), is a congregation sheet; ``- PPT lyrics`` is a slide sheet; a plain
    ``- lyrics`` with nothing to settle it, a chart, and a name `sheets check` refuses give
    None, and the importer guesses.
    """
    try:
        kind, _ = kind_from_path(path)
    except CheckError:
        return None
    if kind.sheet is Sheet.CONGREGATION_LYRICS:
        return SourceKind.CONGREGATION_SHEET
    if kind.sheet is Sheet.SLIDE_LYRICS and is_ppt_lyrics_name(path.name):
        return SourceKind.SLIDE_SHEET
    return None


def folder_lyrics_sheet(folder: Path) -> Path | None:
    """Return the folder's newest slide lyrics sheet, else its newest congregation sheet.

    Kinds are those of ``check.kind_from_path``, so in an older folder the slide sheet is
    the ``PPT lyrics`` one.

    Raises:
        OSError: the folder cannot be listed.

    """
    congregation: Path | None = None
    for sheet in folder_sheets(folder):
        try:
            kind, _ = kind_from_path(sheet.path)
        except CheckError:
            continue
        if kind.sheet is Sheet.SLIDE_LYRICS:
            return sheet.path
        if kind.sheet is Sheet.CONGREGATION_LYRICS and congregation is None:
            congregation = sheet.path
    return congregation
```

Imports needed: `from __future__ import annotations`,
`from collections.abc import Callable`, `from dataclasses import dataclass`,
`from pathlib import Path`, `from songsheets import files`,
`from songsheets.check import CheckError,
Sheet, is_ppt_lyrics_name, kind_from_path`,`from songsheets.chords import ChordError`,
`from songsheets.commands import CommandError`, `from songsheets.commands.sheet_names
import folder_sheets`,`from songsheets.importers import SourceKind`,
`from songsheets.importers.names import read_chart_name, source_key, variant_note`,
`from songsheets.service.songs import song_folders, version_subfolder_of`.

- [x] **Step 4: Run the tests and the checks**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_import.py <the service songs test file> -q`
Expected: PASS. Then the checks of Global Constraints.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/commands/import_song.py src/songsheets/service/songs.py tests/unit/test_command_import.py
```

```bash
git commit -m "feat: sheets import finds its song folder, target and reference key" -- src/songsheets/commands/import_song.py src/songsheets/service/songs.py tests/unit/test_command_import.py
```

(Add the `service/songs` test file to both commands.)

> **As built (`6a4bf79`):** diverged — review fixes `b25b35d`, `f6b7037` and `193d950` added `Place.entry` (the source is named after the song folder as listed), a `folder_name` parameter on `plain_keyed_charts` and `reference_key`, pairs from `plain_keyed_charts`, and refusals for a folder named like the source and for paths that cannot be read; reason: per-task and branch review, recorded in spec sections 1, 2 and 5.

---

### Task 6: `sheets import`: reading, printing, writing and the command line

**Files:**

- Modify: `src/songsheets/commands/import_song.py` (second half)
- Modify: `src/songsheets/cli.py` (import `import_song`; `COMMANDS` gets
`import_song.COMMAND` right after `build.COMMAND`)

- Test: `tests/unit/test_command_import_run.py`, `tests/unit/test_cli.py`

**Interfaces:**

- Consumes: Task 4 (`round_trip`, `not_run`, `RoundTrip`), Task 5, Task 1
(`passed_over`), `importers.import_file`, `importers.merge_words`,
`importers.lines_divided_by`, `compose.has_words`, `chordpro.write`,
`files.write_new`, `render.convert`, `render.process.work_folder`,
`commands.drawings.Drawings`, `profile.songs_root`, `profile.ccli_license`.

- Produces:

```python
def run_import(
    request: Request,
    songs_root: Path,
    *,
    license_number: str,
    echo: Callable[[str], None],
    draw: Callable[[Path], Sequence[Page]],
    to_docx: Callable[[Path, Path], Path],
) -> int: ...

COMMAND: Command   # name "import"
```

`to_docx(doc path, existing empty folder)` returns the path of a `.docx` copy in that
folder (`render.convert(source, folder, "docx")` in the command; a stand-in in tests).

- [x] **Step 1: Write the failing tests** in `tests/unit/test_command_import_run.py`. A
helper runs the command and returns the status and the printed lines:

```python
def run(
    songs: Path, file: Path, *, words: Path | None = None, as_name: str | None = None
) -> tuple[int, list[str]]:
    """Run the import of ``file`` with the font-width drawing; return status and lines."""
    printed: list[str] = []
    status = run_import(
        Request(file, words, as_name),
        songs,
        license_number=LICENSE,
        echo=printed.append,
        draw=font_width_draw,
        to_docx=copy_as_docx,
    )
    return status, printed
```

`copy_as_docx(source, folder)` copies `FIXTURES / "lorem-sample-keyed.docx"` to
`folder / f"{source.stem}.docx"` and returns it (a stand-in for LibreOffice; a `.doc`
test file is any bytes named `.doc`). Set the license variable with `monkeypatch` as in
Task 2, since the round trip builds a chart. `write_built` (and `OPTIONS`) come from
`tests.import_helpers` (Task 4); it writes a toolkit-built chart into the song folder.
Like Task 5's test file, this one defines a fixture:

```python
@pytest.fixture
def songs(tmp_path: Path) -> Path:
    """A Lorem Songs folder; every song folder in it has a source."""
    return make_songs_tree(tmp_path)
```

The model:

```python
class TestRunImport:
    def test_a_numbers_chart_becomes_the_folders_source(self, songs: Path) -> None:
        """When a numbers chart is imported into a folder with no source, it should be written.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = songs / "Lorem Ipsum"
        (folder / "Lorem Ipsum.cho").unlink()
        chart = write_built(folder, numbers=True)
        write_built(folder, numbers=False)  # Lorem Ipsum - G.docx gives the reference key
        before = chart.read_bytes()

        # Act
        status, printed = run(songs, chart)

        # Assert
        source = folder / "Lorem Ipsum.cho"
        assert status == 0
        assert printed[0] == "Lorem Ipsum/"
        assert printed[1] == "  read: Lorem Ipsum - #.docx (house chart, in numbers)"
        assert printed[2] == (
            "  key: G, from Lorem Ipsum - G.docx (the folder's newest plain keyed chart)"
        )
        assert printed[-1] == "  Lorem Ipsum.cho: written"
        assert chordpro.read(source.read_text(encoding="utf-8")).key == "G"
        assert source.read_bytes().count(b"\r") == 0
        assert chart.read_bytes() == before
```

Cases:

- the written file reads back (`chordpro.read_file`) as the song
  `importers.import_file` gives for the same file and options;
- a mashup folder and a folder in a container folder: the first line is the folder
  relative to the Songs folder with forward slashes;
- a folder with a source, `as_name="Lorem Ipsum (import).cho"`: that file is written,
  the source's bytes are unchanged, the new file holds no `x_arrangement`, the last line
  is `Lorem Ipsum (import).cho: written`;
- the `key:` line: `- Bm.docx` gives
  `key: D, from Bm, the key of Lorem Ipsum - Bm.docx (the folder's newest plain keyed chart)`;
  no keyed chart gives `key: C (the folder has no plain keyed chart)`; a keyed chart
  gives `key:` + the importer's `key_origin`; a lyrics sheet gives
  `key: none (words only)`;
- `sections:` and `chords:`: the sample's counts (compute the expected numbers in the
  test from the imported song with a few lines of code, not by calling the function
  under test); a lyrics sheet prints `sections: N; no chords`; a source with a note
  line `intro: [G] [C]` does not count those two;
- `notes:`: a chart with notes prints `notes:` and each note indented four spaces as
  `str(note)`; one with none prints `notes: none`;
- `left behind:`: a chart with a picture or comment (find how
  `tests/unit/test_importers.py` makes one) prints `left behind: <name> <count>`; `tabs`
  is never listed; with nothing left behind there is no such line;
- the kind hint: a plain `- lyrics.docx` beside `- PPT lyrics.docx` prints
  `(congregation lyrics sheet, by its name)`; a `- PPT lyrics.docx` prints
  `(slide lyrics sheet, by its name)`; a plain `- lyrics.docx` alone prints the guess
  with no `by its name`;
- the folder's lyrics sheet: a chart beside the Lorem slide sheet fixture prints either
  lines under `compared with <name>:` or `compared with <name>: no line divided`
  (assert whichever the fixtures give, and add a second case built by hand where a
  chart line is the sheet's two lines joined, expecting
  `Verse 1, line 1: the lyrics sheet divides this line in two`); a sheet that
  cannot be imported (a `.docx` holding no text) prints `not compared with <name>:`;
  a lyrics sheet as `<file>`, and `--words`, print no `compared with` line;
- the passed-over warning: `Lorem Ipsum - G (large print).docx` prints
  `warning: a large print chart: its line cuts go into the source` right after
  `read:`, is imported, and its round trip line is
  `round trip: not run: a large print chart is laid out at 14 pt, which is not built yet`;
  `Lorem Ipsum - # chorus only.docx` prints the partial warning and runs the round trip;
- the round trip: a toolkit-built chart prints `round trip: built again as ...`, then
  `the same` and `largest move: 0.00 pt`; a chart with one chord moved
  (`last_chord_moved(chart, target)`, without `fine`, on the keyed chart) prints that
  chord and status is 0; a `draw` that raises `render.RenderError("stopped")` prints
  `round trip: not run: ...`, and the source is written with status 0; a chart with a
  page footer prints `round trip: not run:`, the source is written, status 0; a chart
  with a line the build lacks prints the legend line (`LEGEND` from `commands.build`)
  under the round trip heading; a `.txt` chart prints
  `round trip: not run: a text file has no drawn chart to compare with`; a lyrics
  sheet `... not run: the source has no chords`;
- the reference key's skipped charts: a numbers chart in a folder whose newest plain keyed
  chart's key is refused (monkeypatch `source_key` as in Task 5) prints
  `not used for the key: <name>: ...` right after the `read:` line, indented two spaces; a
  keyed chart in the same folder prints no such line;
- `.doc`: `Lorem Ipsum - G.doc` prints
  `read: Lorem Ipsum - G.doc (house chart, converted from .doc by LibreOffice)` and
  writes the source; the `.doc` bytes are unchanged; a `to_docx` that raises
  `render.RenderError("stopped")`, and one that raises `OSError`, are each a
  `CommandError` matching `Lorem Ipsum - G.doc: could not be converted from .doc`, with
  nothing written; an import error on the copy names the `.doc`, not the `.docx`;
- `--words` (the Emmanuel shape: a `.txt` of chords over short fragments and a lyrics
  sheet `.docx` with longer lines; copy the shape from
  `tests/unit/test_importers_words.py`, writing the sheet with `tests/chart_helpers.py`
  or `docx_helpers.write_docx`): the merged source is written; the printed lines hold
  `notes on <chords file>:`, `notes on <words file>:` and `notes on joining them:`;
  the round trip line is
  `round trip: not run: the chords and the words came from two files`; a header field
  the sheet lacks and the chords file has prints `filled from <chords file>: tempo`
  (fields in the order title, composer, copyright, ccli, tempo, time, roadmap) and is in
  the source; words that do not match are a `CommandError` naming a section and line
  and holding none of the words; a `<file>` that is a lyrics sheet is refused with
  `holds no chords; --words takes the chords from <file> and the words from the lyrics sheet`;
  a `--words` file that is a chart is refused with
  `--words <name>: holds chord lines; it must be a lyrics sheet`;
- a write that fails (`monkeypatch.setattr(files, "write_new", ...)` raising
  `files.WriteError("could not write x")`): status 1, the last two lines are the message
  indented two spaces and `nothing was written`, and no `.cho` appears;
- rule 7.1: no printed line of any case above quotes more than the first two words of
  a fixture line. Define in the test file:

```python
def quoted_three_words(printed: list[str], lyrics: list[str]) -> list[str]:
    """Return each printed line that holds three words in a row of one lyric line."""
    triples = {
        tuple(words[index : index + 3])
        for words in (line.lower().split() for line in lyrics)
        for index in range(len(words) - 2)
    }
    return [
        line
        for line in printed
        if any(
            tuple(words[index : index + 3]) in triples
            for words in [line.lower().split()]
            for index in range(len(words) - 2)
        )
    ]
```

  and assert it returns `[]` for the printed lines of each case against the lyric lines
  of the imported song (`line.lyric` of every lyric line).

- `TestCommand` (through `cli.run(["import", ...], cli.COMMANDS)` with
  `monkeypatch.setenv`): no `SONGSHEETS_SONGS` exits 1 with `sheets import:` on standard
  error; `SONGSHEETS_CCLI_LICENSE` unset exits 1 naming the variable. Monkeypatch
  `import_song.run_import` with a stand-in that records the `Request` and returns 0, so
  no test starts LibreOffice through `Drawings`; the two missing-variable cases never
  reach it; `--as` and `--words` reach the recorded request; in `tests/unit/test_cli.py`,
  `sheets --help` lists `import`, and `import` follows `build` in `COMMANDS`.

- [x] **Step 2: Run them and see them fail**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_import_run.py tests/unit/test_cli.py -q`
Expected: FAIL, `ImportError: cannot import name 'run_import'`.

- [x] **Step 3: Implement** the second half of `import_song.py`. Add these imports (ruff
sorts them):

```python
import argparse
import contextlib
from collections.abc import Sequence
from dataclasses import replace

from songsheets import profile
from songsheets.chordpro import LineKind, Section, Song, write
from songsheets.commands import Command
from songsheets.commands.drawings import Drawings
from songsheets.commands.round_trip import RoundTrip, not_run, round_trip
from songsheets.compose import has_words
from songsheets.importers import (
    Imported,
    ImportOptions,
    SongImportError,
    import_file,
    lines_divided_by,
    merge_words,
)
from songsheets.importers.names import passed_over
from songsheets.render import Page, RenderError, convert
from songsheets.render.process import work_folder
```

Then the code:

```python
_LYRICS_KINDS = (SourceKind.SLIDE_SHEET, SourceKind.CONGREGATION_SHEET)
_FILLED = ("title", "composer", "copyright", "ccli", "tempo", "time", "roadmap")
_LARGE_PRINT_REASON = "a large print chart is laid out at 14 pt, which is not built yet"


@dataclass(frozen=True)
class _Read:
    """One file as imported: what it gave, the name shown for it, and the file compared."""

    imported: Imported
    name: str
    compared: Path
    converted: bool = False


def _read(
    path: Path,
    options: ImportOptions,
    to_docx: Callable[[Path, Path], Path],
    stack: contextlib.ExitStack,
) -> _Read:
    """Import ``path``; an old ``.doc`` is converted to a ``.docx`` copy first.

    The copy lives in a work folder that ``stack`` removes, so it outlasts the round trip.

    Raises:
        CommandError: the file cannot be converted or imported; the message names the file
            as the user gave it.

    """
    compared, converted = path, False
    if path.suffix.lower() == ".doc":
        try:
            folder = stack.enter_context(work_folder(quiet_removal=True))
            compared, converted = to_docx(path, folder), True
        except RenderError as error:
            raise CommandError(
                f"{path.name}: could not be converted from .doc: {error}"
            ) from error
        except OSError as error:
            raise CommandError(
                f"{path.name}: could not be converted from .doc: {_why(error)}"
            ) from error
    try:
        imported = import_file(compared, options)
    except SongImportError as error:
        message = str(error)
        if converted and message.startswith(f"{compared.name}:"):
            message = path.name + message[len(compared.name) :]
        raise CommandError(message) from error
    return _Read(imported, path.name, compared, converted)


def _count_chords(song: Song) -> int:
    """Count the song's chords: lead-ins and chord-only lines included, no annotations or bars."""
    count = 0
    for item in song.body:
        for line in item.lines if isinstance(item, Section) else (item,):
            if line.kind is LineKind.LYRIC:
                count += sum(not mark.annotation for mark in line.chords)
                count += line.lead_in is not None and not line.lead_in.annotation
            elif line.kind is LineKind.CHORDS_ONLY:
                count += sum(token != "|" and not token.startswith("*") for token in line.tokens)
    return count


def _read_line(read: _Read, hinted: bool) -> str:
    """Return the ``read:`` line for one file."""
    imported = read.imported
    details = [imported.kind.value]
    if imported.numbers:
        details.append("in numbers")
    if hinted and imported.kind in _LYRICS_KINDS:
        details.append("by its name")
    if read.converted:
        details.append("converted from .doc by LibreOffice")
    return f"  read: {read.name} ({', '.join(details)})"


def _key_line(imported: Imported, key_chart: tuple[str, str] | None) -> str:
    """Return the ``key:`` line: the source's key and where it came from."""
    key = imported.song.key
    if key is None:
        return "  key: none (words only)"
    if not imported.numbers:
        return f"  key: {imported.key_origin}"
    if key_chart is None:
        return f"  key: {key} (the folder has no plain keyed chart)"
    written, name = key_chart
    where = f"{name} (the folder's newest plain keyed chart)"
    if written != key:
        return f"  key: {key}, from {written}, the key of {where}"
    return f"  key: {key}, from {where}"


def _notes(heading: str, imported: Imported) -> list[str]:
    """Return a file's notes under ``heading``, and its ``left behind:`` line when it has one."""
    if imported.notes:
        lines = [f"  {heading}:", *(f"    {note}" for note in imported.notes)]
    else:
        lines = [f"  {heading}: none"]
    left = [
        f"{name} {count}"
        for name, count in imported.left_behind.items()
        if count and name != "tabs"
    ]
    if left:
        lines.append(f"  left behind: {', '.join(left)}")
    return lines


def _divided(chart: Imported, folder: Path, license_number: str) -> list[str]:
    """Return the lines on what the folder's lyrics sheet divides (spec section 2).

    Raises:
        OSError: the folder cannot be listed.

    """
    sheet = folder_lyrics_sheet(folder)
    if sheet is None:
        return []
    options = ImportOptions(ccli_license=license_number, sheet_kind=sheet_hint(sheet))
    try:
        words = import_file(sheet, options)
    except SongImportError as error:
        reason = str(error).removeprefix(f"{sheet.name}: ")
        return [f"  not compared with {sheet.name}: {reason}"]
    if words.kind not in _LYRICS_KINDS:
        return [f"  not compared with {sheet.name}: it holds chord lines"]
    divided = lines_divided_by(chart.song, words.song)
    if not divided:
        return [f"  compared with {sheet.name}: no line divided"]
    return [f"  compared with {sheet.name}:", *(f"    {line}" for line in divided)]


def _joined(chords: _Read, words: _Read) -> tuple[Imported, list[str]]:
    """Join the chords file and the words sheet; return the result and what was filled.

    Raises:
        CommandError: either file is the wrong kind, or the words do not match.

    """
    if chords.imported.kind in _LYRICS_KINDS:
        raise CommandError(
            f"{chords.name}: holds no chords; --words takes the chords from <file> and the "
            "words from the lyrics sheet"
        )
    if words.imported.kind not in _LYRICS_KINDS:
        raise CommandError(f"--words {words.name}: holds chord lines; it must be a lyrics sheet")
    try:
        merged = merge_words(chords.imported.song, words.imported.song)
    except SongImportError as error:
        raise CommandError(str(error)) from error
    filled = {
        name: getattr(chords.imported.song, name)
        for name in _FILLED
        if getattr(merged.song, name) is None and getattr(chords.imported.song, name) is not None
    }
    lines = [f"  filled from {chords.name}: {', '.join(filled)}"] if filled else []
    return replace(merged, song=replace(merged.song, **filled)), lines


def _round_trip(
    read: _Read, request: Request, folder: Path, draw: Callable[[Path], Sequence[Page]]
) -> RoundTrip:
    """Run the round trip where there is one, else say why not (spec section 4)."""
    if request.words is not None:
        return not_run("the chords and the words came from two files")
    if read.imported.kind in _LYRICS_KINDS:
        return not_run("the source has no chords")
    if read.imported.kind is SourceKind.TEXT_CHART:
        return not_run("a text file has no drawn chart to compare with")
    reason = passed_over(read.name, folder.name)
    if reason is not None and reason.startswith("a large print chart"):
        return not_run(_LARGE_PRINT_REASON)
    return round_trip(read.imported, read.compared, draw=draw)


def run_import(
    request: Request,
    songs_root: Path,
    *,
    license_number: str,
    echo: Callable[[str], None],
    draw: Callable[[Path], Sequence[Page]],
    to_docx: Callable[[Path, Path], Path],
) -> int:
    """Import the file and write the song source; print what was read and the round trip.

    Returns 0 when the source was written, 1 when the write failed (then ``nothing was
    written`` is the last line).

    Raises:
        CommandError: a refusal of spec section 1; nothing is written.

    """
    place = find_place(request, songs_root)
    folder = place.folder
    skipped: list[str] = []
    with contextlib.ExitStack() as stack:
        try:
            key_chart = reference_key(folder, skipped.append)
            hint = sheet_hint(request.file.resolve())
        except OSError as error:
            raise CommandError(f"{folder}: could not be listed: {_why(error)}") from error
        options = ImportOptions(
            numbers_key=key_chart[0] if key_chart else None,
            ccli_license=license_number,
            sheet_kind=hint,
        )
        read = _read(request.file, options, to_docx, stack)
        lines = [f"{folder.relative_to(songs_root.resolve()).as_posix()}/"]
        lines.append(_read_line(read, hint is not None))
        warning = passed_over(read.name, folder.name)
        if warning is not None and read.imported.kind not in _LYRICS_KINDS:
            lines.append(f"  warning: {warning}")
        if read.imported.numbers:
            lines += [f"  {line}" for line in skipped]
        result = read.imported
        if request.words is None:
            lines.append(_key_line(result, key_chart))
            body = _notes("notes", result)
            if result.kind not in _LYRICS_KINDS and has_words(result.song):
                try:
                    body += _divided(result, folder, license_number)
                except OSError as error:
                    raise CommandError(f"{folder}: could not be listed: {_why(error)}") from error
        else:
            words_hint = sheet_hint(request.words.resolve())
            words_options = ImportOptions(ccli_license=license_number, sheet_kind=words_hint)
            words = _read(request.words, words_options, to_docx, stack)
            lines.append(_read_line(words, words_hint is not None))
            lines.append(_key_line(read.imported, key_chart))
            result, filled = _joined(read, words)
            body = [
                *_notes(f"notes on {read.name}", read.imported),
                *_notes(f"notes on {words.name}", words.imported),
                *_notes("notes on joining them", result),
                *filled,
            ]
        song = result.song
        sections = sum(isinstance(item, Section) for item in song.body)
        chords = _count_chords(song)
        lines.append(f"  sections: {sections}; " + (f"chords: {chords}" if chords else "no chords"))
        lines += body
        trip = _round_trip(read, request, folder, draw)
        lines.append(f"  {trip.heading}")
        lines += [f"    {line}" for line in trip.lines]
    for line in lines:
        echo(line)
    data = write(song).encode("utf-8")
    try:
        files.write_new(place.target, data)
    except files.FileSafetyError as error:
        echo(f"  {error}")
        echo("nothing was written")
        return 1
    except OSError as error:
        echo(f"  {place.target.name}: could not be written: {_why(error)}")
        echo("nothing was written")
        return 1
    echo(f"  {place.target.name}: written")
    return 0
```

Notes for the implementer:

- `merge_words` returns an `Imported` whose `left_behind` is empty, so the join's group
  prints no `left behind:` line.
- `count += <bool>` adds 0 or 1; if mypy objects, wrap it in `int(...)`.
- The `.doc` conversion of a `--words` file cannot happen: `find_place` accepts only
  `.docx` there.

Then the command line:

```python
def _add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the import command's arguments to its parser."""
    parser.add_argument(
        "file",
        metavar="<file>",
        type=Path,
        help="the chart, lyrics sheet or text file to read, in its song folder",
    )
    parser.add_argument(
        "--words",
        metavar="<lyrics.docx>",
        type=Path,
        help="take the words from this lyrics sheet and the chords from <file>",
    )
    parser.add_argument(
        "--as",
        dest="as_name",
        metavar="<file name>",
        help="in a folder that has a source: write the import under this new .cho name",
    )


def _convert(source: Path, folder: Path) -> Path:
    """Convert an old ``.doc`` to a ``.docx`` copy in ``folder`` with LibreOffice."""
    return convert(source, folder, "docx")


def _run(args: argparse.Namespace) -> int:
    """Read the settings and run the import with one LibreOffice profile for the drawings."""
    request = Request(file=args.file, words=args.words, as_name=args.as_name)
    try:
        root = profile.songs_root()
        license_number = profile.ccli_license()
    except ValueError as error:
        raise CommandError(str(error)) from error
    drawings = Drawings()
    try:
        return run_import(
            request,
            root,
            license_number=license_number,
            echo=print,
            draw=lambda path: drawings.draw(path).pages,
            to_docx=_convert,
        )
    finally:
        drawings.close()


COMMAND = Command(
    name="import",
    summary="make a song source (.cho) from a chart, a lyrics sheet or a text file",
    description=(
        "Read a house chart, a loosely formatted Word chart, a lyrics sheet, an old .doc "
        "chart or a chords-over-words text file in a song folder and write the song's "
        "source, <folder name>.cho, beside it. The file read is never changed and no file "
        "is ever replaced: a folder that already has a source is refused unless --as names "
        "a second .cho to write, for merging by hand. With --words, the chords come from "
        "<file> and the words from that lyrics sheet. Prints what it guessed, changed and "
        "left out, and for a Word chart the round trip: the chart built again from the new "
        "source and compared with the original. Needs SONGSHEETS_SONGS and "
        "SONGSHEETS_CCLI_LICENSE."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
```

In `cli.py`: add `import_song` to the `from songsheets.commands import (...)` list and
`import_song.COMMAND` after `build.COMMAND` in `COMMANDS`.

- [x] **Step 4: Run the tests and the checks**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_import.py tests/unit/test_command_import_run.py tests/unit/test_cli.py tests/unit/test_command_build_write.py tests/unit/test_command_check.py -q`
Expected: PASS (a test elsewhere that pins the list of commands may need `import` added;
change only that). Then the checks of Global Constraints, and
`uv run sheets import --help` prints the description.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/commands/import_song.py src/songsheets/cli.py tests/unit/test_command_import_run.py tests/unit/test_cli.py
```

```bash
git commit -m "feat: sheets import writes a song source and reports the round trip" -- src/songsheets/commands/import_song.py src/songsheets/cli.py tests/unit/test_command_import_run.py tests/unit/test_cli.py
```

> **As built (`c460d43`):** diverged — review fixes `f6b7037` and `193d950` make the source's bytes before anything is printed, re-check the joined song, and use `names.is_large_print`; reason: per-task and branch review, recorded in spec sections 4 and 5.

---

### Task 7: Rendered acceptance: the round trip as LibreOffice draws it

**Files:**

- Create: `tests/integration/test_command_import_rendered.py`

**Interfaces:**

- Consumes: `run_import`, `Request`, `commands.drawings.Drawings`, `render.convert`,
`tests.build_tree.songs_with_sample`, `tests.compare_helpers.last_chord_moved`.

- [x] **Step 1: Write the tests.** Module setup as
`tests/integration/test_command_build_rendered.py`:
`pytestmark = pytest.mark.xdist_group(name="render")`, the autouse license fixture, and
one module-scoped `Drawings()` closed at teardown, passed as
`draw=lambda path: drawings.draw(path).pages`. `to_docx` is
`lambda source, folder: convert(source, folder, "docx")`. Each test makes its own Songs
tree with `songs_with_sample(tmp_path)` and removes `Lorem Ipsum/Lorem Ipsum.cho` after
building charts from it. Build charts with `write_built` and import options from
`OPTIONS` (`tests.import_helpers`).

- `test_a_toolkit_built_chart_comes_back_with_no_chord_moved`, parametrized over the
  keyed chart, the numbers chart (with the keyed chart beside it for the reference key)
  and the key-change chart (the `KEY_CHANGE` source, as a constant in this file; the
  chart named `Lorem Ipsum - G,A.docx`): the printed lines hold
  `largest move: 0.00 pt` and `the same`, and no line holds `moved`.
- `test_one_moved_chord_is_the_only_one_listed`: a toolkit-built keyed chart with its
  last chord moved (`last_chord_moved(...)` with no `fine`: one 12 pt space, 3.34 pt,
  since a fine space is 0.56 pt, under the allowance): exactly one printed line holds
  `moved` followed by a distance in pt (the summary line `1 chord moved` also holds the
  word, so match `pt right` or `pt left`), it names that chord, and status is 0.
- `test_the_hand_made_samples_come_back_within_the_sample_allowance`, parametrized over
  `lorem-sample-numbers.docx` (copied in as `Lorem Ipsum - #.docx`, with
  `lorem-sample-keyed.docx` as `Lorem Ipsum - G.docx` beside it) and
  `lorem-sample-keyed.docx`: get the `Comparison` by calling
  `commands.round_trip.round_trip` directly on `import_file(...)` with the same options
  the command passes, and assert `comparison.largest <= 2500`, that
  `comparison.lines_added` and `lines_removed` are empty, and that every entry of
  `lines_changed` is the CCLI line (its place starts with the last text line's number).
  Also run the command and assert status 0.
- `test_an_old_doc_chart_is_converted_and_imported`: make `Lorem Ipsum - G.doc` with
  `convert(<a toolkit-built .docx in tmp_path>, folder, "doc")`, run the command on it:
  status 0, the `read:` line ends `converted from .doc by LibreOffice)`, the `.doc`
  bytes are unchanged, and the folder holds exactly the `.doc` and the new `.cho`.

- [x] **Step 2: Run them**

Run (in the background, with a 20 minute limit; LibreOffice starts are slow):
`python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/integration/test_command_import_rendered.py -q`
Expected: PASS.

- [x] **Step 3: If a hand-made sample measures over 2.5 pt, or lists a changed line other
than the CCLI line, find the cause before touching the test.** Print the comparison's
notes for the failing sample (Lorem only, so printing is allowed) and name each chord and
its move. A chord after a line's last word is the importer's rule of Task 2: check it
against spec section 6 and fix the importer if it departs from the rule. Anything else:
stop and report the measurements, the lines, and what you believe the cause is; do not
raise the bound and do not pin a chord without the controller's ruling (spec section 9
says a pinned chord needs its measured distance and its cause recorded in parent 12.4).

- [x] **Step 4: The checks of Global Constraints, then commit**

```bash
git add tests/integration/test_command_import_rendered.py
```

```bash
git commit -m "test: sheets import round trips as LibreOffice draws them" -- tests/integration/test_command_import_rendered.py
```

> **As built (`f379f24`):** matches plan.

---

### Task 8: Documentation

**Files:**

- Modify: `README.md`
- Modify: `docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md`
- Modify: `docs/superpowers/specs/2026-12-20-sheets-build-design.md` (decision B3's row)
- Modify: `docs/superpowers/specs/2026-12-21-sheets-import-design.md` (`**Status:**`)
- Modify: this plan (`**Status:**`)

Line numbers below are of `b83a868`; find each place by its text.

- [x] **Step 1: README.**
- Status table, row 2-10: add `sheets import` (step 3) to "Built as commands".
- "How it works", **Import**: add that `sheets import <file>` writes
  `<folder name>.cho`, never replaces a source (`--as` writes a second file to merge by
  hand), and prints the round trip.
- Replace "The commands still planned are `sheets import` and `catalog`" with
  "The command still planned is `sheets catalog`".
- Commands table: add a row after `sheets build`:
  `sheets import <file> [--words <lyrics.docx>] [--as <file name>]` with one paragraph
  drawn from spec sections 1 to 5: what it reads (`.docx`, `.doc` converted by
  LibreOffice, `.txt`), where the source goes, the refusals (a folder with a source
  unless `--as`; a file outside a song folder; a file in a version subfolder), the
  reference key of a numbers chart, the kind of a lyrics sheet from its name, the
  comparison with the folder's lyrics sheet, `--words`, the round trip (printed, never
  stops the import; not run for a text file, a lyrics sheet, `--words` or a large print
  chart), that it needs `SONGSHEETS_SONGS` and `SONGSHEETS_CCLI_LICENSE`, and exit
  statuses 0 and 1.

- [x] **Step 2: Parent spec**, each change of spec section 8:
- 4.1 table: the row "Cue at a point in a chord line, or `^one beat`" says the cue is on
  a chord line; the row "Cue at the end of a lyric line" says the annotation is written
  after every chord and bar of the line and keeps a leading `^` or `}`
  (`[*^one beat]`).
- 4.3: the sentence above the table also names `songsheets.commands.import_song` and
  `songsheets.commands.round_trip`. The `sheets import` row: append "`<file>` is a path
  to a `.docx`, `.doc` (converted to a `.docx` copy by LibreOffice) or `.txt` file. A
  numbers chart takes its reference key from the folder's newest plain keyed chart
  (decision D20); a lyrics sheet's kind comes from its name where the name settles it
  (2026-12-20 spec, decision B13); a chart is compared with the folder's lyrics sheet
  for lines the sheet divides in two; a large print or partial chart is imported with a
  warning. A chart read from a Word file is built again and compared with the original
  (the round trip), which is printed and never stops the import. A file in a version
  subfolder is refused. Needs `SONGSHEETS_SONGS` and the CCLI license number. Exit
  status 0 when the source was written, 1 when refused. Details:
  `2026-12-21-sheets-import-design.md`."
- 4.5, "The reference key", first bullet: add "An old `.doc` keyed chart's name counts;
  a chart with a variant note before its key (`<Song> (blues) - G`) is not plain."
- 5, rule 8: after "keeps its distance from the last letter, in whole spaces" add: "the
  distance is to the mark's own left edge, for every chord, bar and chord-line cue past
  the words; a mark at the build's minimum gap after the mark before it is written as
  close as the source allows, so the build puts it back exactly
  (2026-12-21 spec, section 6, decision I12)."
- 6, the "Round trip" row, status column: "Built: `sheets import` runs it
  (`songsheets.commands.round_trip`)".
- 11, the plans table: in the `sheets import` row the plan column becomes
  `2026-12-21-sheets-import.md` and the state column `Built`;
  the "Next" paragraph says `sheets import` was built on 2026-12-21 and the `song-chart`
  skill is next.
- 12.3: split the `^one beat` row into "`^one beat` on a chord line over a point of the
  words | an annotation `[*one beat]` at that letter" and "`^one beat` at the end of a
  lyric line, under a chord past the words | `[*^one beat]` after every chord and bar of
  the line, as many spaces on as the chart has; built again, the caret and its place are
  back"; add a row "Two chords past a line's last word, the second at the build's
  minimum gap | each written at its distance from the last letter; built again, both
  are where they were (`tests/unit/test_importers_round_trip.py`)"; the two round-trip
  rows (one chord moved; a toolkit-built chart) name
  `tests/integration/test_command_import_rendered.py`.
- 12.4: the two `import` rows and the "`import` of a chart" row name
  `tests/unit/test_command_import.py` and `tests/unit/test_command_import_run.py`; add
  rows for `--words` on files of the wrong kind, a `.doc`, a file in a version
  subfolder, a round trip that cannot run (the source is still written), and the
  hand-made samples' round trip with what Task 7 measured (the largest move of each
  sample, as reported by Task 7's implementer or read from a run of the test with `-s`
  after adding a temporary print that is removed again).
- 14: "Last updated 2026-12-21"; add `sheets import` (2026-12-21) to "Built and merged"
  (write "built" if the branch is not merged yet); "Seven commands run", adding
  `sheets import <file> [--words <lyrics.docx>] [--as <file name>]`; "What to do next"
  item 1 becomes "The `song-chart` skill (section 11)"; add under "Settled since":
  "**Settled since, 2026-12-21: imported marks past a line's last word.** They keep
  their distance from the last letter, and an end-of-line cue keeps its caret, so a
  chart the toolkit built comes back the same (2026-12-21 spec, section 6)."

- [x] **Step 3: The 2026-12-20 build spec**, decision B3's row: append "Narrowed again on
2026-12-21: `sheets import` gives the importer the kind where the name settles it
(`ImportOptions.sheet_kind`; 2026-12-21 spec, section 2)."

- [x] **Step 4:** Set `**Status:** implemented 2026-12-21 via \`2026-12-21-sheets-import.md\``
in the import spec, and `**Status:** implemented 2026-12-21` in this plan.

- [x] **Step 5: Check and commit.** Run `uv run pre-commit run markdownlint-cli2 --files README.md docs/superpowers/specs/*.md docs/superpowers/plans/2026-12-21-sheets-import.md`
and fix what it reports.

```bash
git add README.md docs/superpowers/specs docs/superpowers/plans/2026-12-21-sheets-import.md
```

```bash
git commit -m "docs: sheets import is built; the round trip and the importer corrections" -- README.md docs/superpowers/specs docs/superpowers/plans/2026-12-21-sheets-import.md
```

> **As built (`c01916c`):** diverged — the plan file's own Status line and ticks were set by the controller, not in the docs commit; reason: the controller owns the plan file during execution.

---

## After the last task

1. Run the full gate of `.claude/gate.json` (format check, lint, import rules, mypy, the
 three pytest lines), each pytest line through the lock wrapper, in the background with a
 time limit.
2. A real song, by hand (spec section 9): copy one real song folder into a scratch folder
 outside the repository and outside the Songs folder, point `SONGSHEETS_SONGS` at the
 scratch folder for that shell only, and run `sheets import` on its numbers chart, then
 `sheets build <song> --numbers --as "<name> (rebuilt).docx"` and
 `sheets check "<rebuilt>" --against "<original>"`. Report the round trip's largest move
 and anything guessed. Never write in the real Songs folder; never copy the song's words
 into a report, a commit or a tracked file.
3. `/review-will`, then `/open-pr` (a draft pull request; push only with the user's
 approval, which the task that started this plan gave for the draft pull request).

## Spec coverage

| Spec section | Task |
|---|---|
| 1 Order of checks; what is read | 5, 6 |
| 2 Reference key; kind hint; lyrics sheet comparison; passed-over warning | 1, 3, 5, 6 |
| 3 `--words` | 6 |
| 4 Round trip; what is printed | 4, 6 |
| 5 Writing | 5, 6 |
| 6 Marks past the words; end-of-line cue; `C#`; sheet kind | 1, 2, 3 |
| 8 Changes to the parent spec | 8 |
| 9 Testing | 1 to 7; the real song is "After the last task" |

## Plan-time departures from the spec

- Tests are given as cases with one written-out model per task, not as code for every
case (the build plan ran to 5,000 lines the other way). The implementer writes one test
per case.

- `commands/build.py`'s two private constants become public so the round trip prints with
the same cap and legend.

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 3 | `a7353b5` | `tests/unit/test_importers_chart.py` also changed: its `imported()` helper takes keyword-only `numbers_key` and `ccli_license` instead of `**options: str`; reason: mypy refused `**options` once `ImportOptions` had a non-string field. |
| 4 | `8d18607` | review fixes `6c88db6`, `fd5d387` and `193d950` changed `_lines` (the largest move is always the second line, outside the 12-line cap) and the not-run reasons (no temporary or full paths); reason: per-task review and the local try, recorded in spec section 4. |
| 5 | `6a4bf79` | review fixes `b25b35d`, `f6b7037` and `193d950` added `Place.entry` (the source is named after the song folder as listed), a `folder_name` parameter on `plain_keyed_charts` and `reference_key`, pairs from `plain_keyed_charts`, and refusals for a folder named like the source and for paths that cannot be read; reason: per-task and branch review, recorded in spec sections 1, 2 and 5. |
| 6 | `c460d43` | review fixes `f6b7037` and `193d950` make the source's bytes before anything is printed, re-check the joined song, and use `names.is_large_print`; reason: per-task and branch review, recorded in spec sections 4 and 5. |
| 8 | `c01916c` | the plan file's own Status line and ticks were set by the controller, not in the docs commit; reason: the controller owns the plan file during execution. |

## Resume State

- Last completed task: Task 8: Documentation
- Commit SHA: c01916c
- Checkboxes: 39/39 ticked
- Next task: none (plan complete)
- Known-failing tests / caveats: ['All eight tasks built and reviewed per task. Still to do after the plan: the full gate, the real-song try, /review-will, the draft PR. Nothing is pushed.']
