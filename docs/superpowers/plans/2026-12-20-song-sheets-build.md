# `sheets build` Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `sheets build <song>`, which writes one song's keyed chart, numbers chart, slide
lyrics sheet and congregation lyrics sheet from its song source, never writing over a file
that differs without `--overwrite` and a backup.

**Architecture:** A new command module `songsheets/commands/build.py` joins pieces that are
already built: song lookup (`service/songs.py`), the sheet builders (`compose`), safe writes
(`files`) and the comparison (`compare`). Names come from a small module of their own
(`commands/sheet_names.py`). Four library changes come first: the congregation sheet's
chorus loses its bold (with the importer note that costs), lyrics names take any variant
note (and `check` gains a public `strip_notes`, so names are read in one place), `compose`
gains four small public functions, and `compare` gains `format_difference` and a public
footer check. The drawing helper of `sheets check` moves to `commands/drawings.py` so both
commands share it.

**Task order:** 1 to 10 in order. The dependencies that matter: Task 6 needs Task 2
(`kind_from_name` reads the names it writes, and `strip_notes`); Task 7 needs Tasks 3 and 6;
Task 8 needs Tasks 4, 5 and 7; Task 9 needs Tasks 5 and 8; Task 10 needs Task 9 (it
documents what Task 9 found).

**Tech Stack:** Python 3.12, uv, pytest (with xdist groups and testmon), ruff, mypy,
import-linter; LibreOffice and Ghostscript for the render tests.

**Spec:** `2026-12-20-sheets-build-design.md` (this plan's design;
section numbers below are its sections unless "parent" is said). Parent spec:
`2026-11-21-song-sheet-tooling-design.md`.

**Status:** implemented 2026-12-20

## Global Constraints

- No song words or Scripture anywhere in the repository: tests and fixtures use Lorem Ipsum
  only (parent 7.1). No printed line quotes more than two words of a lyric.
- No personal details in the repository (parent 7.1a): no user names, church names, license
  numbers or `C:/Users/<name>` paths, in files or commit messages.
- Never write into the user's Songs folder from a test; tests build a temporary Songs tree
  (`tests/service_tree.py`) and set `SONGSHEETS_SONGS` to it with `monkeypatch`.
- A file is never replaced without `--overwrite`, and then only through
  `files.replace_with_backup(..., expected=<bytes judged>)`.
- Results go to standard output; a `CommandError` goes to standard error as
  `sheets build: <message>` with exit status 1 (`cli.run`).
- Unit tests follow the repository's style: a class per function or method under test, a
  docstring `When ..., ... should ...` plus `Function under test:`, and `# Arrange`,
  `# Act`, `# Assert` comments (a test of one statement carries no such comment).
- Every test run in this plan names its test files (plain `uv run pytest <files> -q`, no
  `--no-testmon` and no `-p no:testmon`); the full gate runs once at the end
  (`.claude/gate.json`).
- Lint and format: the code blocks in this plan are written formatted (lines of 100 columns
  at most), but the formatter has the last word. In the last run step of every task, before
  `git add`, run
  `uv run ruff format src tests && uv run ruff check src tests && uv run mypy && uv run lint-imports`,
  then stage what it changed too; otherwise the commit hook reformats after `git add` and
  the first commit attempt aborts.
- Import layers (`pyproject.toml`, `[tool.importlinter]`): `commands` may import
  `compose`, `compare`, `check`, `importers`, `service`, `files`, `render`, `docx_io`,
  `chordpro`; `compare` may import `check`; nothing imports upward.
- US spelling in prose, names and messages.
- Stage and commit in separate tool calls; after a hooked commit, confirm it landed with
  `git log --oneline -1`.

---

## File Structure

| File | Change | Responsibility |
|---|---|---|
| `src/songsheets/compose/roadmap.py` | modify | `congregation_order` gives every block `bold=False` |
| `src/songsheets/importers/lyrics_sheet.py` | modify | the "no chorus found" note (B11) |
| `tests/fixtures/lorem-sample-congregation.docx` | replace | chorus not bold (new oracle) |
| `tests/fixtures/lorem-sample-congregation-bold.docx` | create | the old fixture, bold chorus |
| `src/songsheets/check.py` | modify | lyrics names take any note but `large print` (B10); public `strip_notes` |
| `src/songsheets/compose/chart.py`, `compose/sections.py`, `compose/__init__.py` | modify | `source_keys`, `chart_keys`, `_check_key_count`, `has_words`; export `has_chords` |
| `src/songsheets/compare.py` | modify | `format_difference`; `_refuse_footer` made public as `refuse_footer` |
| `src/songsheets/commands/drawings.py` | create | `Drawn`, `draw_file`, `Drawings`, `PAGES_DPI` moved from `commands/check.py` |
| `src/songsheets/commands/check.py` | modify | imports the moved names |
| `src/songsheets/commands/sheet_names.py` | create | `SheetKind`, the folder scan, the name start, sheet names |
| `src/songsheets/commands/build.py` | create | the command: options, lookup, listing, building, judging, printing, writing |
| `src/songsheets/cli.py` | modify | registers `build` after `check` |
| `tests/conftest.py`, `tests/build_tree.py` | modify, create | the `sample_songs` fixture (Task 7) and the Lorem Songs tree helpers |
| tests | create/modify | listed per task |
| `README.md`, parent spec, this spec | modify | Task 10 |

---

### Task 1: The congregation sheet's chorus is not bold, and the importer says so

**Files:**

- Modify: `src/songsheets/compose/roadmap.py` (`congregation_order`, the `Block(...)` at the end)
- Modify: `src/songsheets/compose/lyrics.py` (docstrings of `congregation_lyrics`)
- Modify: `src/songsheets/importers/lyrics_sheet.py` (after `kind = ...` in the sheet reader)
- Replace: `tests/fixtures/lorem-sample-congregation.docx`
- Create: `tests/fixtures/lorem-sample-congregation-bold.docx`
- Modify: `tests/unit/test_compose_roadmap.py` (the bold assertion near line 893)
- Modify: `tests/unit/test_compose_lyrics.py` (`TestCongregationLyrics`, near line 158)
- Modify: `tests/unit/test_importers.py` (`test_the_congregation_sample`, the parametrized list near line 229, the module docstring's "four" count)
- Modify: `tests/unit/test_check.py` (the docstring that says "the four fixture samples")
- Test: `tests/unit/test_importers_lyrics_sheet.py`

**Interfaces:**

- Produces: `congregation_order(...)` returns blocks all with `bold=False`;
  `importers.lyrics_sheet.NO_CHORUS_NOTE: str`; fixture `lorem-sample-congregation-bold.docx`.

- [x] **Step 1: Keep the old fixture under its new name**

```bash
cp tests/fixtures/lorem-sample-congregation.docx tests/fixtures/lorem-sample-congregation-bold.docx
```

- [x] **Step 2: Write the failing tests**

In `tests/unit/test_compose_roadmap.py`, in `test_first_sung_order_then_unnamed_sections`
(it asserts `[block.bold for block in blocks] == [False, True, False, False]`), change the
assertion; its docstring says nothing about bold and stays:

```python
        assert [block.bold for block in blocks] == [False, False, False, False]
```

In `tests/unit/test_compose_lyrics.py`, rename
`test_each_section_once_choruses_bold_no_markers` to
`test_each_section_once_no_bold_chorus_no_markers`, change the docstring's first line to
the one-line summary (89 columns at most, so ruff's E501 and D205 stay quiet):

```python
        """When built for the congregation, each section should print once, with no bold chorus.
```

(keep the rest of the docstring), and change `assert lines[6].runs[0].bold` to:

```python
        assert not any(run.bold for line in lines[3:] for run in line.runs)
```

In `tests/unit/test_importers.py`, change "four Lorem Ipsum samples" in the module docstring
(line 3) to "the Lorem Ipsum samples", and in `tests/unit/test_check.py` change "the four
fixture samples" to "the fixture samples" (there are five files now). Then, in
`test_the_congregation_sample` (the test that copies `lorem-sample-congregation.docx` and
asserts `SourceKind.CONGREGATION_SHEET`; not `test_the_lyrics_sample`, which is the slide
sheet and keeps its fixture and expectation), rename it
`test_an_old_congregation_sample_with_a_bold_chorus_gives_one_block_per_section`, change
only the fixture it copies to `"lorem-sample-congregation-bold.docx"`, and add to its
assertions that the note is not given when a bold block exists:

```python
        assert f"guessed: {NO_CHORUS_NOTE}" not in [str(note) for note in result.notes]
```

Add after it (the new fixture also passes `sheets check`:
`test_check.py::test_clean_samples` already pins that, so nothing is added there):

```python
    def test_a_congregation_sample_with_no_bold_chorus_gives_verses_and_a_note(
        self, tmp_path: Path
    ) -> None:
        """When a congregation sheet has no bold block, import_file should not guess a chorus.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        name = f"{SONG} - lyrics (congregation sheet).docx"
        path = sample(tmp_path, "lorem-sample-congregation.docx", name)

        # Act
        result = import_file(path)

        # Assert
        assert result.kind is SourceKind.CONGREGATION_SHEET
        assert labels(result) == ["Verse 1", "Verse 2", "Verse 3", "Verse 4"]
        assert result.song.roadmap is None
        assert f"guessed: {NO_CHORUS_NOTE}" in [str(note) for note in result.notes]
```

and import `NO_CHORUS_NOTE` from `songsheets.importers.lyrics_sheet` at the top. In the
parametrized `test_notes_never_hold_three_words_of_a_line` list, add a fifth case for the
bold fixture:

```python
            (
                "lorem-sample-congregation-bold.docx",
                f"{SONG} - lyrics (congregation sheet).docx",
                ImportOptions(),
            ),
```

In `tests/unit/test_importers_lyrics_sheet.py`, add beside
`test_a_congregation_sheet_has_no_road_map`:

```python
    def test_a_congregation_sheet_with_no_bold_block_says_no_chorus_was_found(self) -> None:
        """When a congregation sheet has no bold block, read_lyrics_sheet should say so.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        verse = [
            words(text) for text in ("Lorem", "Ipsum", "Dolor", "Sit", "Amet", "Lorem", "Ipsum")
        ]
        document = sheet(*verse, spacer(), words("Amet lorem"))

        # Act
        result = read(document)

        # Assert
        assert result.kind is SourceKind.CONGREGATION_SHEET
        assert f"guessed: {NO_CHORUS_NOTE}" in [str(note) for note in result.notes]
        assert all(section.kind is SectionKind.VERSE for section in result.song.body)

    def test_a_slide_sheet_with_no_bold_block_gets_no_chorus_note(self) -> None:
        """When a slide sheet has no bold block, read_lyrics_sheet should not say no chorus.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(words("Lorem"), marker("(x2)"))

        # Act
        result = read(document)

        # Assert
        assert result.kind is SourceKind.SLIDE_SHEET
        assert f"guessed: {NO_CHORUS_NOTE}" not in [str(note) for note in result.notes]
```

(import `NO_CHORUS_NOTE` from `songsheets.importers.lyrics_sheet` and `SectionKind` from
`songsheets.chordpro` if the file does not already). The existing
`test_a_congregation_sheet_has_no_road_map` has a bold block and keeps its two notes; it
also pins that no stray note appears when a bold block exists.

- [x] **Step 3: Run the tests to see them fail**

Run: `uv run pytest tests/unit/test_compose_roadmap.py tests/unit/test_compose_lyrics.py tests/unit/test_importers.py tests/unit/test_importers_lyrics_sheet.py -q`
Expected: FAIL: the bold assertions, `NO_CHORUS_NOTE` not importable, the new labels test.

- [x] **Step 4: Implement**

In `compose/roadmap.py`, `congregation_order`, replace the `Block(...)` construction with:

```python
    blocks = tuple(
        Block(word_lines(found_sections[printed[group]]), False)
        for group in order
        if word_lines(found_sections[printed[group]])
    )
```

and add to its docstring: `No block is bold: the congregation sheet sets a chorus like a
verse (rules document 3.2 rule 2, changed 2026-12-10).` In `compose/lyrics.py`, change the
`congregation_lyrics` docstring's "choruses bold" so the sentence reads "In the order each
is first sung, with no bold (the chorus is set like a verse, rules 3.2 rule 2), no slides
and no repeat markers."

In `importers/lyrics_sheet.py`, add to the module docstring (after "A bold block is the
chorus.") the sentence "A congregation sheet with no bold block gets no chorus and a note
(`NO_CHORUS_NOTE`)." Add this module constant after `_TOKEN_OF` and before `_Block`:

```python
NO_CHORUS_NOTE = (
    "no chorus found: a congregation sheet made since 2026-12-10 does not bold its chorus; "
    "label the chorus in the song source by hand"
)
"""Said when a congregation sheet has no bold block, so no block could be read as a chorus."""
```

and, right after `kind = SourceKind.SLIDE_SHEET if slide else SourceKind.CONGREGATION_SHEET`:

```python
    if not slide and not any(block.bold for block in blocks):
        notes.guessed(NO_CHORUS_NOTE)
```

The guard sits inside `not slide` on purpose: the importer's own slide test (no repeat
markers and every block six lines or fewer) runs first, so a congregation sheet of short
blocks is read as a slide sheet, its verses are joined, and no note is given (spec B11
accepts this as rare). Do not move the guard out to "fix" that.

- [x] **Step 5: Replace the fixture with its chorus unbolded**

Run this once (it reads the old fixture with `docx_io`, unbolds every line after the title
whose worded runs are all bold, and writes the result; nothing else changes):

```bash
uv run python - <<'EOF'
from dataclasses import replace
from pathlib import Path
from songsheets.docx_io import read_docx, to_bytes

path = Path("tests/fixtures/lorem-sample-congregation.docx")
document = read_docx(path)
first = True
paragraphs = []
for paragraph in document.paragraphs:
    lines = []
    for line in paragraph.lines:
        worded = [run for run in line.runs if run.text.strip()]
        if not first and worded and all(run.bold for run in worded):
            line = replace(
                line,
                runs=tuple(replace(run, bold=False) for run in line.runs),
                break_bold=False,
            )
        first = False
        lines.append(line)
    paragraphs.append(replace(paragraph, lines=tuple(lines)))
path.write_bytes(to_bytes(replace(document, paragraphs=tuple(paragraphs))))
EOF
```

Then check the result has no bold body line and the same text:

```bash
uv run python -c "from pathlib import Path; from songsheets.docx_io import read_docx; d=read_docx(Path('tests/fixtures/lorem-sample-congregation.docx')); ls=[l for p in d.paragraphs for l in p.lines]; print(sum(1 for l in ls[1:] if any(r.bold for r in l.runs if r.text.strip())))"
```

Expected: `0`.

- [x] **Step 6: Run the tests to see them pass**

Run: `uv run pytest tests/unit/test_compose_roadmap.py tests/unit/test_compose_lyrics.py tests/unit/test_importers.py tests/unit/test_importers_lyrics_sheet.py tests/unit/test_compose_samples.py tests/unit/test_check.py tests/unit/test_command_check_against.py tests/fitness/test_fixtures_lorem_only.py -q`
Expected: PASS. `test_compose_samples.py::TestCongregationLyrics` now compares the build with
the unbolded fixture. No other test relies on a bold chorus in this fixture
(`test_check.py::test_clean_samples` and the two `test_command_check_against.py` tests that
use it stay true); if one fails, stop and report it instead of changing it.

Then: `uv run ruff format src tests && uv run ruff check src tests && uv run mypy && uv run lint-imports`
Expected: no error.

- [x] **Step 7: Commit**

```bash
git add src/songsheets/compose/roadmap.py src/songsheets/compose/lyrics.py src/songsheets/importers/lyrics_sheet.py tests/fixtures/lorem-sample-congregation.docx tests/fixtures/lorem-sample-congregation-bold.docx tests/unit/test_compose_roadmap.py tests/unit/test_compose_lyrics.py tests/unit/test_importers.py tests/unit/test_importers_lyrics_sheet.py tests/unit/test_check.py
```

```bash
git commit -m "feat(compose): set the congregation sheet's chorus in regular type" -m "Rules document 3.2 rule 2 (2026-12-10). The importer now says when a congregation sheet has no bold block to read as a chorus; the old fixture is kept as -bold."
```

> **As built (`73d0dd6`):** matches plan.

---

### Task 2: A lyrics sheet's name may carry any note but large print

**Files:**

- Modify: `src/songsheets/check.py:84-110` (`_TRAILING_NOTE`, `_LYRICS_NOTES`, `_check_lyrics_notes`) and `kind_from_name` (its docstring and its note loop, which moves into a public `strip_notes`)
- Test: `tests/unit/test_check.py`

**Interfaces:**

- Produces:
  - `check.kind_from_name` accepts `- lyrics (<any notes>).docx` except `large print`;
    `congregation sheet` among the notes still gives `CONGREGATION_LYRICS`.
  - `check.strip_notes(stem: str) -> tuple[str, list[str]]`: the stem without its trailing
    parenthesized notes, and the notes (lower case, spaces collapsed, a note's
    comma-separated parts each one note, the last parenthesis first). Task 6 uses it.

- [x] **Step 1: Write the failing tests**

In `tests/unit/test_check.py`:

- Delete `TestKindFromName.test_unknown_lyrics_notes` (three cases: `(congregation)`,
  `(dolor sit, congregation sheet)`, `1-5-27 lyrics (dolor)`). Decision B10 removes exactly
  the refusal it asserts. Keep the `re` import (other tests use it).
- Add these rows to the parametrize list of `TestKindFromName.test_names` (the file's own
  constants `SLIDE`, `CONGREGATION` and `COMBINED_LYRICS`; three of the rows are the names the
  deleted test refused). `test_large_print_lyrics_names` already pins that large print is
  still refused, so no test is added for it:

```python
            ("Lorem - lyrics (blues, no chorus 2).docx", SLIDE),
            ("Lorem - lyrics (new 2).docx", SLIDE),
            ("Lorem - lyrics (congregation).docx", SLIDE),
            ("Lorem - lyrics (dolor sit, congregation sheet).docx", CONGREGATION),
            ("Lorem - lyrics (congregation sheet, blues, no bridge).docx", CONGREGATION),
            ("Lorem - lyrics (congregation sheet) (new).docx", CONGREGATION),
            ("1-5-27 lyrics (dolor).docx", COMBINED_LYRICS),
```

- Add a class (import `strip_notes` with the other `songsheets.check` names, in sorted
  position):

```python
class TestStripNotes:
    """Tests of :func:`songsheets.check.strip_notes`."""

    @pytest.mark.parametrize(
        ("stem", "bare", "notes"),
        [
            ("Lorem - G", "Lorem - G", []),
            ("Lorem - G (Blues, no  bridge)", "Lorem - G", ["blues", "no bridge"]),
            (
                "Lorem - lyrics (congregation sheet) (new)",
                "Lorem - lyrics",
                ["new", "congregation sheet"],
            ),
            ("Lorem (Live) - G", "Lorem (Live) - G", []),
        ],
        ids=["none", "one pair", "stacked", "title in parentheses"],
    )
    def test_notes_are_split_off_the_end(self, stem: str, bare: str, notes: list[str]) -> None:
        """When a stem ends in parenthesized notes, strip_notes should split them off.

        Function under test: :func:`songsheets.check.strip_notes`
        """
        assert strip_notes(stem) == (bare, notes)
```

- [x] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/unit/test_check.py -q`
Expected: ERROR at collection (`strip_notes` cannot be imported); once the import line is
commented out, the new `test_names` rows FAIL with "is not a note a lyrics sheet's name may
carry".

- [x] **Step 3: Implement**

In `check.py`, add `strip_notes` just before `kind_from_name`:

```python
def strip_notes(stem: str) -> tuple[str, list[str]]:
    """Split the notes in parentheses off the end of a file name's stem.

    Returns the stem without them and the notes, lower case with spaces collapsed; each
    comma-separated part of a parenthesis is one note, and the last parenthesis comes first:
    ``Lorem - G (Blues, no  bridge)`` gives ``("Lorem - G", ["blues", "no bridge"])``.
    """
    notes: list[str] = []
    while (match := _TRAILING_NOTE.search(stem)) is not None:
        notes.extend(" ".join(part.lower().split()) for part in match.group(1).split(","))
        stem = stem[: match.start()]
    return stem, notes
```

In `kind_from_name`, replace the lines `stem = path.stem`, `notes: list[str] = []` and the
`while ... stem = stem[: match.start()]` loop with `stem, notes = strip_notes(path.stem)`.

Delete `_LYRICS_NOTES` and replace `_check_lyrics_notes` with:

```python
def _check_lyrics_notes(name: str, notes: Sequence[str]) -> None:
    """Refuse a lyrics name that says large print, which is for charts only.

    Any other note is accepted, as on a chart's name: an arrangement, ``no <section>``,
    ``new`` (spec of 2026-12-20, decision B10).

    Raises:
        CheckError: A note is ``large print``. The message starts with ``name``.

    """
    if "large print" in notes:
        raise CheckError(f"{name}: large print is for charts only, not for a lyrics sheet")
```

In `kind_from_name`'s docstring the phrase wraps over two lines: replace
"(a lyrics name takes only the notes ``congregation sheet`` and ``no bridge``," (end of one
line) and "and never ``large print``)" (start of the next) with "(a lyrics name takes any
note but ``large print``)", and re-wrap that paragraph so no line passes 100 columns.

- [x] **Step 4: Run the tests to see them pass**

Run: `uv run pytest tests/unit/test_check.py tests/unit/test_command_check.py -q`
Then: `uv run ruff format src tests && uv run ruff check src tests && uv run mypy && uv run lint-imports`
Expected: PASS, no lint error.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/check.py tests/unit/test_check.py
```

```bash
git commit -m "feat(check): let a lyrics sheet's name carry any note but large print" -m "Names sheets build writes or proposes (arrangement, no <section>, new) must read back."
```

> **As built (`b274801`):** matches plan.

---

### Task 3: `compose.source_keys`, `chart_keys`, `has_chords`, `has_words`

**Files:**

- Modify: `src/songsheets/compose/chart.py` (`keyed_chart`, `_source_keys` made public, a new `chart_keys` and `_check_key_count`)
- Modify: `src/songsheets/compose/sections.py` (after `has_chords`)
- Modify: `src/songsheets/compose/__init__.py` (imports, `__all__`, docstring)
- Test: `tests/unit/test_compose_chart.py`, `tests/unit/test_compose_sections.py`

**Interfaces:**

- Produces:
  - `compose.source_keys(song: Song) -> tuple[str, ...]`, raises `ComposeError`
  - `compose.chart_keys(song: Song, keys: tuple[str, ...] | None) -> tuple[str, ...]`, raises `ComposeError`
  - `compose.has_chords(song: Song) -> bool` (existing, now exported)
  - `compose.has_words(song: Song) -> bool`
  - `compose.chart._check_key_count(keys: tuple[str, ...]) -> None` (private; the one place
    the "one key, or two" rule and its message live, used by `keyed_chart` and `chart_keys`)

- [x] **Step 1: Write the failing tests**

In `tests/unit/test_compose_chart.py`, add to the existing
`from songsheets.compose.chart import keyed_chart, numbers_chart` line so it reads
`from songsheets.compose.chart import chart_keys, keyed_chart, numbers_chart, source_keys`
(and import `song_of` and `texts` from `tests.compose_helpers` if the file does not
already). Add at module level, below the file's other constants:

```python
LOREM_VERSE = ("{start_of_verse: Verse 1}", "[G]Lorem ipsum", "{end_of_verse}")
"""A verse; where the keys are all a test is about, any verse will do."""

LOREM_CHORUS = ("{start_of_chorus}", "[G]Dolor sit", "{end_of_chorus}")
"""A chorus, the section a later ``{key}`` comes before."""

KEY_CHANGE_SOURCE = (
    "{title: Lorem}",
    "{key: D}",
    "{start_of_verse: Verse 1}",
    "[D]Lorem ipsum",
    "{end_of_verse}",
    "{key: E}",
    "{start_of_chorus}",
    "[E]Dolor sit",
    "{end_of_chorus}",
)
"""A source in D that changes to E before its chorus."""
```

and these classes:

```python
class TestSourceKeys:
    """Tests of :func:`songsheets.compose.chart.source_keys`."""

    def test_one_key_and_a_key_change(self) -> None:
        """When a source has a later {key}, source_keys should give both in order.

        Function under test: :func:`songsheets.compose.chart.source_keys`
        """
        # Arrange
        song = song_of(*KEY_CHANGE_SOURCE)

        # Act
        keys = source_keys(song)

        # Assert
        assert keys == ("D", "E")

    @pytest.mark.parametrize(
        ("lines", "match"),
        [
            (("{title: Lorem}", *LOREM_VERSE), r"no \{key\}"),
            (("{title: Lorem}", "{key: Bm}", *LOREM_VERSE), "minor key"),
            (
                ("{title: Lorem}", "{key: F#}", *LOREM_VERSE, "{key: Gb}", *LOREM_CHORUS),
                "already in force",
            ),
        ],
        ids=["no key", "minor key", "same pitch again"],
    )
    def test_a_source_with_no_usable_key_is_refused(
        self, lines: tuple[str, ...], match: str
    ) -> None:
        """When a source has no {key}, a minor one or a repeat, source_keys should say which.

        Function under test: :func:`songsheets.compose.chart.source_keys`
        """
        # Arrange
        song = song_of(*lines)

        # Act & Assert
        with pytest.raises(ComposeError, match=match):
            source_keys(song)


class TestChartKeys:
    """Tests of :func:`songsheets.compose.chart.chart_keys`."""

    @pytest.mark.parametrize(
        ("keys", "expected"),
        [(None, ("D", "E")), (("G",), ("G", "A")), (("G", "B"), ("G", "B"))],
        ids=["source", "one key moves both", "two keys"],
    )
    def test_the_keys_a_chart_is_built_in(
        self, keys: tuple[str, ...] | None, expected: tuple[str, ...]
    ) -> None:
        """When asked for the keys of a keyed chart, chart_keys should give the built keys.

        Function under test: :func:`songsheets.compose.chart.chart_keys`
        """
        # Arrange
        song = song_of(*KEY_CHANGE_SOURCE)

        # Act
        built = chart_keys(song, keys)

        # Assert
        assert built == expected

    @pytest.mark.parametrize("keys", [(), ("G", "A", "B")], ids=["none", "three"])
    def test_other_than_one_or_two_keys_is_refused(self, keys: tuple[str, ...]) -> None:
        """When no key or three are asked, chart_keys should stop as keyed_chart does.

        Function under test: :func:`songsheets.compose.chart.chart_keys`
        """
        # Arrange
        song = song_of(*KEY_CHANGE_SOURCE)

        # Act & Assert
        with pytest.raises(ComposeError, match="give one key, or two"):
            chart_keys(song, keys)

    def test_two_keys_on_a_one_key_source_are_refused(self) -> None:
        """When two keys are asked of a one-key source, chart_keys should stop as keyed_chart does.

        Function under test: :func:`songsheets.compose.chart.chart_keys`
        """
        # Arrange
        song = song_of("{title: Lorem}", "{key: G}", *LOREM_VERSE)

        # Act & Assert
        with pytest.raises(ComposeError, match="two keys need"):
            chart_keys(song, ("G", "A"))

    def test_the_keys_named_are_the_keys_built(self) -> None:
        """When a chart is built in one key, chart_keys should name the keys it modulates between.

        Function under test: :func:`songsheets.compose.chart.chart_keys`
        """
        # Arrange
        song = song_of(*KEY_CHANGE_SOURCE)

        # Act
        keys = chart_keys(song, ("G",))
        built = keyed_chart(song, ("G",))

        # Assert
        assert keys == ("G", "A")
        assert any("modulate to A" in text for text in texts(built.document))
```

(`LOREM_VERSE` and `LOREM_CHORUS` keep their one-chord lines in G whatever the source's
`{key}`: only the keys are under test here.)

In `tests/unit/test_compose_sections.py`, add `has_words` to the existing
`songsheets.compose.sections` import (sorted: `groups, has_chords, has_words,
lyric_words`) and `from songsheets import compose`, then add:

```python
class TestHasWords:
    """Tests of :func:`songsheets.compose.sections.has_words`."""

    @pytest.mark.parametrize(
        ("body", "expected"),
        [
            (("{start_of_verse: Verse 1}", "[G]Lorem ipsum", "{end_of_verse}"), True),
            (("{start_of_verse: Reading 1}", "Lorem ipsum dolor", "{end_of_verse}"), True),
            (("Lorem ipsum",), True),
            (("{start_of_verse: Intro}", "[G] [C] | [D]", "{end_of_verse}"), False),
            (("{comment_italic: intro: [G] [C]}",), False),
        ],
        ids=["lyric", "reading", "loose lyric line", "chord-only", "note only"],
    )
    def test_words_are_lyric_lines_with_text(self, body: tuple[str, ...], expected: bool) -> None:
        """When a source has a lyric line with words, in a section or loose, has_words says so.

        Function under test: :func:`songsheets.compose.sections.has_words`
        """
        # Arrange
        song = song_of("{title: Lorem}", "{key: G}", *body)

        # Act & Assert
        assert has_words(song) is expected


class TestPackageExports:
    """Tests of the names :mod:`songsheets.compose` exports."""

    def test_what_a_source_can_build_is_public(self) -> None:
        """When a command asks what a source can build, compose should offer all four names.

        Function under test: :mod:`songsheets.compose`
        """
        # Arrange
        names = ("chart_keys", "has_chords", "has_words", "source_keys")

        # Act & Assert
        assert all(callable(getattr(compose, name)) for name in names)
```

If `("Lorem ipsum",)` does not parse as a loose lyric line of the body (read what
`chordpro.read` makes of it), use the loose-line form the parser does produce; the case must
be a lyric line outside any section.

- [x] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/unit/test_compose_chart.py tests/unit/test_compose_sections.py -q -k "SourceKeys or ChartKeys or HasWords or PackageExports"`
Expected: ERROR (ImportError), the names are not importable.

- [x] **Step 3: Implement**

In `compose/chart.py`:

- Rename the private `_source_keys` to `source_keys` (same body; add to its docstring the
  `Raises:` section below). Rename the parameters and locals called `source_keys` in
  `_targets`, `_chart` and `_body` to `found_keys`, so nothing shadows the public function.
- Add `_check_key_count` and call it from `keyed_chart` in place of its inline
  `if len(keys) not in (1, 2): raise ...`:

```python
def _check_key_count(keys: tuple[str, ...]) -> None:
    """Refuse a ``keys`` of no key or of more than two.

    Raises:
        ComposeError: ``keys`` is not one key, or two for a song that changes key.

    """
    if len(keys) not in (1, 2):
        raise ComposeError(
            f"--key {','.join(keys)}: give one key, or two for a song that changes key"
        )
```

- The docstring of `source_keys` gains:

```python
    Raises:
        ComposeError: no ``{key}``, a key that is not a major key, or a later ``{key}`` naming
            the key already in force.
```

- After `keyed_chart`, add:

```python
def chart_keys(song: Song, keys: tuple[str, ...] | None) -> tuple[str, ...]:
    """Return the keys a keyed chart of ``song`` is built in, one per ``{key}``.

    ``None`` gives the source's own keys. One key moves every ``{key}`` by the same distance
    (``G`` on a source in D then E gives ``G, A``); two keys are used as given.

    Raises:
        ComposeError: as :func:`keyed_chart` for the same ``keys``.

    """
    found = source_keys(song)
    if keys is None:
        return found
    _check_key_count(keys)
    return tuple(key for key in _targets(found, keys) if key is not None)
```

In `compose/sections.py`, after `has_chords`:

```python
def has_words(song: Song) -> bool:
    """Whether any lyric line of the song holds words, in a section or loose in the body.

    A reading's text counts.
    """
    lines = [
        line
        for item in song.body
        for line in (item.lines if isinstance(item, Section) else (item,))
    ]
    return any(line.kind is LineKind.LYRIC and line.lyric.strip() for line in lines)
```

In `compose/__init__.py`:

- the imports become
  `from songsheets.compose.chart import chart_keys, keyed_chart, numbers_chart, source_keys`
  and `from songsheets.compose.sections import has_chords, has_words, section_names`;
- add the four names to `__all__` at their sorted places (ruff RUF022): `chart_keys` after
  `ccli_line`, `has_chords` and `has_words` after `congregation_lyrics`, `source_keys` after
  `slide_lyrics`;
- add this sentence to the module docstring, before "Not here yet: ...": "It also says what
  a source can build: ``has_chords``, ``has_words``, ``source_keys`` and ``chart_keys``
  (the keys a keyed chart is named after)."

- [x] **Step 4: Run the tests to see them pass**

Run: `uv run pytest tests/unit/test_compose_chart.py tests/unit/test_compose_sections.py -q`
Then: `uv run ruff format src tests && uv run ruff check src tests && uv run mypy && uv run lint-imports`
Expected: PASS, no lint error.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/compose/chart.py src/songsheets/compose/sections.py src/songsheets/compose/__init__.py tests/unit/test_compose_chart.py tests/unit/test_compose_sections.py
```

```bash
git commit -m "feat(compose): say which keys and sheets a song source gives"
```

> **As built (`8615635`):** matches plan.

---

### Task 4: `compare.format_difference`

**Files:**

- Modify: `src/songsheets/compare.py` (after `document_difference`; `_refuse_footer` is renamed `refuse_footer`; a `_HOUSE_FONT` constant; the module docstring's list of repeated helpers)
- Test: `tests/unit/test_compare_documents.py`

**Interfaces:**

- Consumes: `check.numbered_lines(document) -> list[NumberedLine]` (`number`, `paragraph`,
  `line`), `check.Format(size, bold, italic, superscript).describe()`.
- Produces:
  - `compare.format_difference(existing: Document, built: Document) -> tuple[str, ...]`.
  - `compare.refuse_footer(document: Document, name: str) -> None` (the existing
    `_refuse_footer`, now public: raises `CompareError` for a document with a page footer;
    Task 8 calls it before drawing a file).

- [x] **Step 1: Write the failing tests**

In `tests/unit/test_compare_documents.py` the imports already hold `replace`, `pytest`,
`Document`, `Footer`, `Line`, `PageSetup`, `Paragraph` and `Run`. Add `format_difference` and
`refuse_footer` to the existing `from songsheets.compare import document_difference` line
(sorted), and `CompareError` there too if the file does not import it. Add the tests below
(the helper is named `lines_document` so it is not confused with the file's existing
`document(*texts, bold, license_number)`):

```python
TITLE = Line((Run("Lorem Ipsum", 14, bold=True),), 14, break_bold=True)
"""A bold 14 pt title line."""

BLANK = Line((Run("", 7),), 7)
"""A blank line, 7 pt."""

VERSE = Line((Run("Lorem ipsum dolor", 12),), 12)
"""A regular 12 pt line of lyric."""


def lines_document(*lines: Line, page: PageSetup | None = None) -> Document:
    """Return a one-paragraph document holding ``lines``."""
    return Document((Paragraph(lines),), page or PageSetup())


class TestFormatDifference:
    """Tests of :func:`songsheets.compare.format_difference`."""

    def test_equal_documents_have_no_difference(self) -> None:
        """When two documents are equal, format_difference should find nothing.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        document = lines_document(TITLE, BLANK, VERSE)

        # Act & Assert
        assert format_difference(document, document) == ()

    @pytest.mark.parametrize(
        ("changed", "expected"),
        [
            (
                Line((Run("Lorem ipsum dolor", 12, bold=True),), 12),
                "line 3: bold 12 pt, break regular 12 pt in your file, "
                "regular 12 pt, break regular 12 pt in this build",
            ),
            (
                Line((Run("Lorem ipsum dolor", 12, italic=True),), 12),
                "line 3: italic 12 pt, break regular 12 pt in your file, "
                "regular 12 pt, break regular 12 pt in this build",
            ),
            (
                Line((Run("Lorem ipsum dolor", 14),), 12),
                "line 3: regular 14 pt, break regular 12 pt in your file, "
                "regular 12 pt, break regular 12 pt in this build",
            ),
            (
                Line((Run("Lorem ipsum dolor", 12, font="Segoe UI Symbol"),), 12),
                "line 3: regular 12 pt in Segoe UI Symbol, break regular 12 pt in your file, "
                "regular 12 pt, break regular 12 pt in this build",
            ),
            (
                Line((Run("Lorem ipsum dolor", 12),), 7),
                "line 3: regular 12 pt, break regular 7 pt in your file, "
                "regular 12 pt, break regular 12 pt in this build",
            ),
            (
                Line((Run("Lorem ipsum dolor", 12),), 12, break_bold=True),
                "line 3: regular 12 pt, break bold 12 pt in your file, "
                "regular 12 pt, break regular 12 pt in this build",
            ),
            (
                Line((Run("Lorem ipsum dolor", 12),), 12, break_italic=True),
                "line 3: regular 12 pt, break italic 12 pt in your file, "
                "regular 12 pt, break regular 12 pt in this build",
            ),
            (
                Line((Run("Lorem ", 12, bold=True), Run("ipsum dolor", 12)), 12),
                "line 3: bold 12 pt, regular 12 pt, break regular 12 pt in your file, "
                "regular 12 pt, break regular 12 pt in this build",
            ),
        ],
        ids=[
            "bold",
            "italic",
            "size",
            "font",
            "break size",
            "break bold",
            "break italic",
            "two formats",
        ],
    )
    def test_a_changed_line_is_named(self, changed: Line, expected: str) -> None:
        """When one line is set differently, format_difference should name it and both formats.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        existing = lines_document(TITLE, BLANK, changed)
        built = lines_document(TITLE, BLANK, VERSE)

        # Act & Assert
        assert format_difference(existing, built) == (expected,)

    def test_a_blank_line_is_described_by_its_break(self) -> None:
        """When a spacer's break differs, format_difference should call it a blank line.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        existing = lines_document(TITLE, Line((Run("", 6),), 6), VERSE)
        built = lines_document(TITLE, BLANK, VERSE)

        # Act & Assert
        assert format_difference(existing, built) == (
            "line 2: blank line (6 pt) in your file, blank line (7 pt) in this build",
        )

    def test_a_blank_line_that_differs_only_in_bold_says_so(self) -> None:
        """When a spacer's break is bold, format_difference should say so, not repeat itself.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        existing = lines_document(TITLE, Line((Run("", 7),), 7, break_bold=True), VERSE)
        built = lines_document(TITLE, BLANK, VERSE)

        # Act & Assert
        assert format_difference(existing, built) == (
            "line 2: blank line (bold 7 pt) in your file, blank line (7 pt) in this build",
        )

    def test_lines_split_differently_are_said_once(self) -> None:
        """When the two have different numbers of lines, format_difference should say so once.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        existing = lines_document(TITLE, BLANK, BLANK, VERSE)
        built = lines_document(TITLE, BLANK, VERSE)

        # Act & Assert
        assert format_difference(existing, built) == (
            "the lines are split differently (4 lines in your file, 3 in this build)",
        )

    def test_runs_split_differently_and_spaces_of_another_size_are_no_difference(self) -> None:
        """When only run splits or space sizes differ, format_difference should find nothing.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        existing = lines_document(
            Line((Run("G", 12, bold=True), Run("   ", 8, bold=True), Run("C", 12, bold=True)), 12),
            Line((Run("Lorem ", 12), Run("ipsum", 12)), 12),
        )
        built = lines_document(
            Line((Run("G", 12, bold=True), Run("  ", 12, bold=True), Run("C", 12, bold=True)), 12),
            Line((Run("Lorem ipsum", 12),), 12),
        )

        # Act & Assert
        assert format_difference(existing, built) == ()

    @pytest.mark.parametrize(
        "spaced",
        [Paragraph((TITLE,), spacing_after=160), Paragraph((TITLE,), line_spacing=276)],
        ids=["spacing after", "line spacing"],
    )
    def test_paragraph_spacing_and_column_breaks(self, spaced: Paragraph) -> None:
        """When a paragraph's spacing or column break differs, format_difference should name it.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        built = Document(
            (Paragraph((TITLE,)), Paragraph((VERSE,), column_break_before=True)), PageSetup()
        )
        existing = Document((spaced, Paragraph((VERSE,))), PageSetup())

        # Act & Assert
        assert format_difference(existing, built) == (
            "paragraph 1: the spacing differs",
            "paragraph 2: a column break differs",
        )

    def test_paragraphs_split_differently_are_said_once(self) -> None:
        """When the paragraphs are split differently, format_difference should say so once.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        existing = Document((Paragraph((TITLE,)), Paragraph((VERSE,))), PageSetup())
        built = Document((Paragraph((TITLE, VERSE)),), PageSetup())

        # Act & Assert
        assert format_difference(existing, built) == ("the paragraphs are split differently",)

    def test_page_setup_and_footer(self) -> None:
        """When the page setup or footer differs, format_difference should say each once.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        built = lines_document(TITLE)
        existing = replace(
            lines_document(TITLE, page=PageSetup(margin_top=720)),
            footer=Footer(center=(Run("Lorem", 8),), page_number_size=None),
        )

        # Act & Assert
        assert format_difference(existing, built) == (
            "the page setup differs",
            "the page footer differs",
        )

    def test_a_footer_page_number_size_alone_is_a_difference(self) -> None:
        """When only the footer's page number size differs, format_difference should say so.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        built = replace(
            lines_document(TITLE), footer=Footer(center=(Run("Lorem", 8),), page_number_size=8)
        )
        existing = replace(
            lines_document(TITLE), footer=Footer(center=(Run("Lorem", 8),), page_number_size=None)
        )

        # Act & Assert
        assert format_difference(existing, built) == ("the page footer differs",)


class TestRefuseFooter:
    """Tests of :func:`songsheets.compare.refuse_footer`."""

    def test_a_footer_is_refused_by_name(self) -> None:
        """When a document has a page footer, refuse_footer should refuse it, naming the file.

        Function under test: :func:`songsheets.compare.refuse_footer`
        """
        # Arrange
        document = replace(
            lines_document(TITLE), footer=Footer(center=(Run("Lorem", 8),), page_number_size=None)
        )

        # Act & Assert
        with pytest.raises(CompareError, match="^Lorem.docx: a file with a page footer"):
            refuse_footer(document, "Lorem.docx")

    def test_no_footer_is_accepted(self) -> None:
        """When a document has no page footer, refuse_footer should accept it.

        Function under test: :func:`songsheets.compare.refuse_footer`
        """
        # Arrange, Act & Assert
        refuse_footer(lines_document(TITLE), "Lorem.docx")
```

(`^Lorem.docx` in the `match` is a regular expression; the dot matching itself is fine.)

- [x] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/unit/test_compare_documents.py -q -k "FormatDifference or RefuseFooter"`
Expected: ERROR (ImportError), `format_difference` and `refuse_footer` are not importable.

- [x] **Step 3: Implement**

In `compare.py`:

- rename `_refuse_footer` to `refuse_footer` (its definition at line 130 and its three calls:
  in `chart_rows` and twice in `compare_files`); nothing else uses it;
- import `Format` from `songsheets.check` (first, ahead of the functions, in
  `from songsheets.check import Format, is_label, line_place, looks_like_label,
  numbered_lines`);
- extend the module docstring's list of private helpers it deliberately repeats with
  ``_HOUSE_FONT`` (``check``'s own ``_HOUSE_FONT``);
- add after `document_difference`:

```python
_HOUSE_FONT = "Arial"  # the font Run defaults to; repeats the private one in check
_LineFormat = tuple[tuple[tuple[float, bool, bool, bool, str], ...], float, bool, bool]


def _line_format(line: Line) -> _LineFormat:
    """Return how a line is set: its worded runs' formats (equal neighbours merged), its break.

    A run of spaces only is left out: spaces only position text (spec of 2026-12-20,
    section 4), and a chart's positions are judged by the drawn comparison.
    """
    formats: list[tuple[float, bool, bool, bool, str]] = []
    for run in line.runs:
        if not run.text.strip(" "):
            continue
        found = (run.size, run.bold, run.italic, run.superscript, run.font)
        if not formats or formats[-1] != found:
            formats.append(found)
    return tuple(formats), line.break_size, line.break_bold, line.break_italic


def _describe_line(found: _LineFormat) -> str:
    """Name a line's format: ``bold 12 pt, break regular 12 pt`` or ``blank line (7 pt)``.

    A blank line is described by its break alone, with ``bold`` or ``italic`` in front when
    the break has them (``blank line (bold 7 pt)``), so two blank lines that differ only
    there are not described alike.
    """
    formats, size, bold, italic = found
    if not formats:
        look = Format(size, bold, italic).describe().removeprefix("regular ")
        return f"blank line ({look})"
    named = [
        Format(run_size, run_bold, run_italic, superscript).describe()
        + ("" if font == _HOUSE_FONT else f" in {font}")
        for run_size, run_bold, run_italic, superscript, font in formats
    ]
    return f"{', '.join(named)}, break {Format(size, bold, italic).describe()}"


def format_difference(existing: Document, built: Document) -> tuple[str, ...]:
    """Return each way ``existing`` is set differently from ``built``; empty when none is.

    Called once the words (and a chart's chords) are found the same (spec of 2026-12-20,
    section 4). Lines are paired by number when both have as many, blank lines included;
    paragraphs likewise; then the page setup and the footer. ``N`` in ``line N`` counts the
    existing file's lines, and ``paragraph N`` its paragraphs, both from 1.
    """
    found: list[str] = []
    old_lines, new_lines = numbered_lines(existing), numbered_lines(built)
    if len(old_lines) != len(new_lines):
        found.append(
            f"the lines are split differently ({len(old_lines)} lines in your file, "
            f"{len(new_lines)} in this build)"
        )
    else:
        for old, new in zip(old_lines, new_lines, strict=True):
            mine, theirs = _line_format(old.line), _line_format(new.line)
            if mine != theirs:
                found.append(
                    f"line {old.number}: {_describe_line(mine)} in your file, "
                    f"{_describe_line(theirs)} in this build"
                )
    if len(existing.paragraphs) != len(built.paragraphs):
        found.append("the paragraphs are split differently")
    else:
        pairs = zip(existing.paragraphs, built.paragraphs, strict=True)
        for number, (old_paragraph, new_paragraph) in enumerate(pairs, start=1):
            if (old_paragraph.line_spacing, old_paragraph.spacing_after) != (
                new_paragraph.line_spacing,
                new_paragraph.spacing_after,
            ):
                found.append(f"paragraph {number}: the spacing differs")
            if old_paragraph.column_break_before != new_paragraph.column_break_before:
                found.append(f"paragraph {number}: a column break differs")
    if existing.page != built.page:
        found.append("the page setup differs")
    if existing.footer != built.footer:
        found.append(_FOOTER)
    return tuple(found)
```

(`_FOOTER` is the constant `compare.py` already defines for `document_difference`, so the
two messages cannot drift.)

- [x] **Step 4: Run the tests to see them pass**

Run: `uv run pytest tests/unit/test_compare_documents.py tests/unit/test_compare.py -q`
Then: `uv run ruff format src tests && uv run ruff check src tests && uv run mypy && uv run lint-imports`
Expected: PASS, no lint error.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/compare.py tests/unit/test_compare_documents.py
```

```bash
git commit -m "feat(compare): find a difference of format between two same-worded sheets" -m "Also makes the footer refusal public, so build can refuse before it draws."
```

> **As built (`9c2ae49`):** diverged — a test's match pattern became a raw string with an escaped dot; reason: ruff RUF043.

---

### Task 5: Move the drawing helper to `commands/drawings.py`

**Files:**

- Create: `src/songsheets/commands/drawings.py`
- Modify: `src/songsheets/commands/check.py` (remove `PAGES_DPI`, `Drawn`, `draw_file`, `_Drawings`; import `Drawings`)
- Modify: `tests/unit/test_command_check_against.py` (patch targets and names)
- Create: `tests/unit/test_command_drawings.py` (`TestDrawFile` and `TestDrawings`, moved from the file above)

**Interfaces:**

- Produces: `songsheets.commands.drawings`: `PAGES_DPI = 100`, `Drawn(page_count, pages)`,
  `draw_file(docx, *, profile=None, images_to=None) -> Drawn`, `class Drawings` with
  `draw(docx, *, images_to=None) -> Drawn` and `close() -> None`.

- [x] **Step 1: Point the tests at the new module (they then fail)**

In `tests/unit/test_command_check_against.py`:

- add `from songsheets.commands import drawings as drawings_module`;
- change every `monkeypatch.setattr(check_command, "draw_file", ...)` to
  `monkeypatch.setattr(drawings_module, "draw_file", ...)`;
- change `check_command.Drawn` to `drawings_module.Drawn`, `check_command.draw_file(` to
  `drawings_module.draw_file(`, `check_command.PAGES_DPI` to `drawings_module.PAGES_DPI`, and
  `check_command._Drawings` to `drawings_module.Drawings`;
- in the docstrings, `songsheets.commands.check.draw_file` becomes
  `songsheets.commands.drawings.draw_file` and `songsheets.commands.check._Drawings` becomes
  `songsheets.commands.drawings.Drawings`.

Patches that stay as they are: the `render.*` patches (`render.render`, `render.page_images`,
`render.libreoffice_profile`) target the `songsheets.render` module and need no change, and
the `check_command.work_folder`, `check_command.count_pages` and `check_command.PAGES_PREFIX`
uses stay on `check_command` (`count_pages` and `_finish_pages` remain in `check.py`, which
keeps its `work_folder` and `contextlib` imports).

Then move the two test classes that now test `commands/drawings.py`, `TestDrawFile` and
`TestDrawings`, into a new `tests/unit/test_command_drawings.py` (repo convention:
`test_<module>.py`), with the helpers only they use (`Draws`, `fake_draw`, `draws`, `NAME`;
copy a helper that other tests in `test_command_check_against.py` also use rather than
moving it, and say which in the task report), written against `drawings_module`.

The `check_command.` uses in `test_command_check_against.py` that change are at lines 43, 52,
58, 75, 369, 395, 424, 577, 653-659, 687, 702-703 and 735 (re-find them by searching for
`check_command.draw_file`, `check_command.Drawn`, `check_command.PAGES_DPI` and
`check_command._Drawings`); `PAGES_PREFIX` (about lines 476 and 585) and `count_pages` (about
line 444) stay.

- [x] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/unit/test_command_check_against.py tests/unit/test_command_drawings.py -q`
Expected: FAIL, `songsheets.commands.drawings` does not exist.

- [x] **Step 3: Move the code**

Create `src/songsheets/commands/drawings.py` with the module docstring:

```python
"""Draw Word files with LibreOffice for a command, each file once and one profile per run.

Shared by `sheets check --against` and `sheets build`, which compare a chart as it is drawn.
"""
```

then the imports the moved code needs (`contextlib`, `logging`, `dataclass`, `Path`,
`from songsheets import render`, `from songsheets.render.process import work_folder`), `_log
= logging.getLogger(__name__)`, and the code moved from `commands/check.py` unchanged except
the class name: `PAGES_DPI` (with its docstring), `Drawn`, `draw_file`, and `_Drawings`
renamed `Drawings` (its docstring unchanged). In `commands/check.py`: delete `PAGES_DPI`,
`Drawn`, `draw_file` and `_Drawings`; delete the imports `logging` and `dataclass` and the
line `_log = logging.getLogger(__name__)` (only `_Drawings` and `Drawn` used them); keep
`contextlib` and `work_folder` (`_finish_pages` and `count_pages` still use them, and
`test_command_check.py` patches `check_command.work_folder`); add
`from songsheets.commands.drawings import Drawings` (only that name; `check.py` uses no
other) and change the two uses of `_Drawings` (the annotation in `_compared` and
`drawings = _Drawings()` in `_run`) to `Drawings`.

- [x] **Step 4: Run the tests to see them pass**

Run: `uv run pytest tests/unit/test_command_check_against.py tests/unit/test_command_drawings.py tests/unit/test_command_check.py tests/unit/test_cli.py -q`
Then: `uv run ruff format src tests && uv run ruff check src tests && uv run mypy && uv run lint-imports`
Expected: PASS, no lint error.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/commands/drawings.py src/songsheets/commands/check.py tests/unit/test_command_check_against.py tests/unit/test_command_drawings.py
```

```bash
git commit -m "refactor(commands): move the drawing helper out of check for build to share"
```

> **As built (`a88c663`):** diverged — the drawing test stand-ins (Draws, fake_draw, the draws fixture) live once in tests/drawing_helpers.py, registered through tests/unit/conftest.py, instead of being copied into tests/unit/test_command_drawings.py; reason: task review finding (duplication), fix round 1.

---

### Task 6: Sheet names: the folder scan, the name start and the variant notes

**Files:**

- Create: `src/songsheets/commands/sheet_names.py`
- Test: `tests/unit/test_command_build_names.py`

**Interfaces:**

- Depends on Task 2: the names this module writes (`... - lyrics (blues, no chorus 2).docx`)
  are read back by `check.kind_from_name`, which refused them before Task 2.
- Consumes: `check.kind_from_name(name) -> Kind` (`Kind.is_chart`, `Kind.is_combined`),
  `check.CheckError`, `check.strip_notes(stem)` (Task 2), `files.WORD_LOCK_PREFIX`.
- Produces:
  - `class SheetKind(enum.Enum)`: `KEYED = "keyed chart"`, `NUMBERS = "numbers chart"`,
    `SLIDE = "slide lyrics sheet"`, `CONGREGATION = "congregation lyrics sheet"`; property
    `is_chart: bool`.
  - `@dataclass(frozen=True) class FolderSheet: path: Path; kind: Kind`
  - `folder_sheets(folder: Path) -> list[FolderSheet]` (newest first, ties by later name)
  - `start_of(name: str) -> str`
  - `name_start(folder: Path, song_folder: Path) -> str`
  - `skip_note(name: str) -> str`
  - `sheet_name(start: str, kind: SheetKind, *, keys: tuple[str, ...] = (), arrangement: str | None = None, skip: tuple[str, ...] = ()) -> str`
    (raises `ValueError` for a keyed chart with no keys)

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_command_build_names.py`:

```python
"""Tests of how `sheets build` names the sheets it writes (spec of 2026-12-20, section 1)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from songsheets.check import Sheet, kind_from_name
from songsheets.commands.sheet_names import (
    SheetKind,
    folder_sheets,
    name_start,
    sheet_name,
    skip_note,
    start_of,
)


def touch(folder: Path, name: str, mtime: int) -> Path:
    """Make an empty file ``name`` in ``folder`` saved at ``mtime`` (seconds)."""
    path = folder / name
    path.write_bytes(b"")
    os.utime(path, (mtime, mtime))
    return path


class TestSheetName:
    """Tests of :func:`songsheets.commands.sheet_names.sheet_name`."""

    @pytest.mark.parametrize(
        ("kind", "keys", "arrangement", "skip", "expected"),
        [
            (SheetKind.KEYED, ("G",), None, (), "Lorem - G.docx"),
            (SheetKind.KEYED, ("G", "A"), None, (), "Lorem - G,A.docx"),
            (SheetKind.NUMBERS, (), None, (), "Lorem - #.docx"),
            (SheetKind.SLIDE, (), None, (), "Lorem - lyrics.docx"),
            (SheetKind.CONGREGATION, (), None, (), "Lorem - lyrics (congregation sheet).docx"),
            (SheetKind.KEYED, ("G",), "blues", (), "Lorem - G (blues).docx"),
            (
                SheetKind.KEYED,
                ("G",),
                None,
                ("Bridge", "Chorus#2"),
                "Lorem - G (no bridge, no chorus 2).docx",
            ),
            (
                SheetKind.KEYED,
                ("G",),
                "blues",
                ("Bridge",),
                "Lorem - G (blues, no bridge).docx",
            ),
            (SheetKind.SLIDE, (), None, ("Bridge",), "Lorem - lyrics (no bridge).docx"),
            (
                SheetKind.CONGREGATION,
                (),
                "blues",
                ("Bridge",),
                "Lorem - lyrics (congregation sheet, blues, no bridge).docx",
            ),
        ],
    )
    def test_names_follow_the_rules_document(
        self,
        kind: SheetKind,
        keys: tuple[str, ...],
        arrangement: str | None,
        skip: tuple[str, ...],
        expected: str,
    ) -> None:
        """When a sheet is named, sheet_name should give the house name and notes in order.

        Function under test: :func:`songsheets.commands.sheet_names.sheet_name`
        """
        # Act
        name = sheet_name("Lorem", kind, keys=keys, arrangement=arrangement, skip=skip)

        # Assert
        assert name == expected

    @pytest.mark.parametrize("kind", list(SheetKind), ids=lambda kind: kind.name.lower())
    def test_a_written_name_is_read_back(self, kind: SheetKind) -> None:
        """When a sheet is named with notes, kind_from_name and start_of should read it back.

        Every name build writes must be readable by `sheets check`, the folder scan and
        `sheets service` (spec decision B10); `SheetKind` and `Sheet` share their values.

        Function under test: :func:`songsheets.commands.sheet_names.sheet_name`
        """
        # Arrange
        name = sheet_name(
            "Lorem - Ipsum", kind, keys=("G", "A"), arrangement="blues", skip=("Chorus#2",)
        )

        # Act
        read = kind_from_name(name)

        # Assert
        assert (read.sheet.value, start_of(name)) == (kind.value, "Lorem - Ipsum")

    def test_a_keyed_chart_needs_a_key(self) -> None:
        """When a keyed chart is named with no key, sheet_name should refuse.

        Function under test: :func:`songsheets.commands.sheet_names.sheet_name`
        """
        with pytest.raises(ValueError, match="at least one key"):
            sheet_name("Lorem", SheetKind.KEYED)


class TestSkipNote:
    """Tests of :func:`songsheets.commands.sheet_names.skip_note`."""

    @pytest.mark.parametrize(
        ("name", "note"),
        [("Bridge", "no bridge"), ("Chorus#2", "no chorus 2"), ("Pre-Chorus", "no pre-chorus")],
    )
    def test_a_skipped_section_note(self, name: str, note: str) -> None:
        """When a section is skipped, skip_note should give 'no' and its name in lower case.

        Function under test: :func:`songsheets.commands.sheet_names.skip_note`
        """
        assert skip_note(name) == note


class TestStartOf:
    """Tests of :func:`songsheets.commands.sheet_names.start_of`."""

    @pytest.mark.parametrize(
        ("name", "start"),
        [
            ("Lorem Ipsum - G.docx", "Lorem Ipsum"),
            ("Lorem - Ipsum - G.docx", "Lorem - Ipsum"),
            ("Lorem Ipsum - G (blues, no bridge).docx", "Lorem Ipsum"),
            ("Lorem Ipsum - lyrics (congregation sheet).docx", "Lorem Ipsum"),
            ("Lorem - lyrics (congregation sheet) (new).docx", "Lorem"),
            ("Lorem - G capo 2.docx", "Lorem"),
            ("Lorem (Live) - G.docx", "Lorem (Live)"),
            ("Lorem Jr. - G.docx", "Lorem Jr."),
            ("Lorem.docx", ""),
        ],
        ids=[
            "plain",
            "dash in the title",
            "notes",
            "congregation note",
            "stacked notes",
            "key note",
            "title in parentheses",
            "dot in the title",
            "no dash",
        ],
    )
    def test_the_part_before_the_last_dash(self, name: str, start: str) -> None:
        """When a sheet's name is read, start_of should give the part before its last dash.

        Function under test: :func:`songsheets.commands.sheet_names.start_of`
        """
        assert start_of(name) == start


class TestFolderSheets:
    """Tests of :func:`songsheets.commands.sheet_names.folder_sheets`."""

    def test_newest_first_ties_by_later_name_and_others_passed_over(self, tmp_path: Path) -> None:
        """When a folder is scanned, folder_sheets should list sheets newest first.

        Function under test: :func:`songsheets.commands.sheet_names.folder_sheets`
        """
        # Arrange
        touch(tmp_path, "Lorem - G.docx", 100)
        touch(tmp_path, "Lorem - #.docx", 200)
        touch(tmp_path, "Lorem - lyrics.docx", 200)
        touch(tmp_path, "~$rem - G.docx", 300)
        touch(tmp_path, "1-4-26 chords.docx", 300)
        touch(tmp_path, "Lorem notes.docx", 300)
        touch(tmp_path, "Lorem.cho", 300)
        (tmp_path / "Sub - G.docx").mkdir()

        # Act
        found = folder_sheets(tmp_path)

        # Assert
        assert [sheet.path.name for sheet in found] == [
            "Lorem - lyrics.docx",
            "Lorem - #.docx",
            "Lorem - G.docx",
        ]
        assert found[0].kind.sheet is Sheet.SLIDE_LYRICS

    def test_a_tie_goes_to_the_later_name_in_alphabetical_order(self, tmp_path: Path) -> None:
        """When two sheets were saved in the same second, the later name should come first.

        Names compare ignoring letter case, as they do on Windows: ``lorem - A`` is not later
        than ``Lorem - G`` just because a lower-case letter sorts after a capital.

        Function under test: :func:`songsheets.commands.sheet_names.folder_sheets`
        """
        # Arrange
        touch(tmp_path, "lorem - A.docx", 200)
        touch(tmp_path, "Lorem - G.docx", 200)

        # Act
        found = folder_sheets(tmp_path)

        # Assert
        assert [sheet.path.name for sheet in found] == ["Lorem - G.docx", "lorem - A.docx"]


class TestNameStart:
    """Tests of :func:`songsheets.commands.sheet_names.name_start`."""

    def test_from_the_newest_sheet(self, tmp_path: Path) -> None:
        """When the folder holds sheets, name_start should take the newest one's start.

        Function under test: :func:`songsheets.commands.sheet_names.name_start`
        """
        # Arrange
        folder = tmp_path / "Lorem Ipsum Dolor Sit Amet"
        folder.mkdir()
        touch(folder, "Old Lorem - #.docx", 100)
        touch(folder, "Lorem Ipsum - lyrics.docx", 200)

        # Act & Assert
        assert name_start(folder, folder) == "Lorem Ipsum"

    def test_a_sheet_with_no_start_is_passed_over(self, tmp_path: Path) -> None:
        """When the newest sheet's name has no start, name_start should use the next one's.

        Function under test: :func:`songsheets.commands.sheet_names.name_start`
        """
        # Arrange
        folder = tmp_path / "Lorem Ipsum Dolor Sit Amet"
        folder.mkdir()
        touch(folder, " - G.docx", 300)
        touch(folder, "Lorem - #.docx", 200)

        # Act & Assert
        assert name_start(folder, folder) == "Lorem"

    def test_the_folder_name_when_there_is_no_sheet(self, tmp_path: Path) -> None:
        """When the folder holds no sheet, name_start should give the folder's name.

        Function under test: :func:`songsheets.commands.sheet_names.name_start`
        """
        # Arrange
        folder = tmp_path / "Lorem Ipsum"
        folder.mkdir()

        # Act & Assert
        assert name_start(folder, folder) == "Lorem Ipsum"

    def test_a_version_subfolder_with_sheets_uses_its_own(self, tmp_path: Path) -> None:
        """When a version subfolder holds sheets, name_start should read them before the song's.

        The song folder's sheet is the newer one, so a merge of the two folders that takes the
        newest would give ``Lorem``, not ``Lorem K``.

        Function under test: :func:`songsheets.commands.sheet_names.name_start`
        """
        # Arrange
        song = tmp_path / "Lorem Ipsum"
        version = song / "Karen version"
        version.mkdir(parents=True)
        touch(song, "Lorem - G.docx", 200)
        touch(version, "Lorem K - G.docx", 100)

        # Act & Assert
        assert name_start(version, song) == "Lorem K"

    @pytest.mark.parametrize(
        ("parent_sheet", "expected"), [("Lorem - G.docx", "Lorem"), (None, "Lorem Ipsum")]
    )
    def test_an_empty_version_subfolder_uses_the_song_folder(
        self, tmp_path: Path, parent_sheet: str | None, expected: str
    ) -> None:
        """When a version subfolder holds no sheet, name_start should use the song's (B7).

        Function under test: :func:`songsheets.commands.sheet_names.name_start`
        """
        # Arrange
        song = tmp_path / "Lorem Ipsum"
        version = song / "Karen version"
        version.mkdir(parents=True)
        if parent_sheet is not None:
            touch(song, parent_sheet, 100)

        # Act & Assert
        assert name_start(version, song) == expected
```

- [x] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/unit/test_command_build_names.py -q`
Expected: ERROR (ImportError), the module does not exist.

- [x] **Step 3: Implement**

Create `src/songsheets/commands/sheet_names.py`:

```python
"""The names `sheets build` gives the sheets it writes (parent spec 4.3, "Names for new files").

A name is ``<start> - <tail> (<notes>).docx``. The start comes from the newest sheet already
in the folder, else the song folder's name; the tail is fixed by the rules document; the
notes are, in order, ``congregation sheet``, the arrangement and the skipped sections.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from pathlib import Path, PurePath

from songsheets.check import CheckError, Kind, kind_from_name, strip_notes
from songsheets.files import WORD_LOCK_PREFIX

_SHEET_SUFFIX = ".docx"
_CONGREGATION_NOTE = "congregation sheet"


class SheetKind(enum.Enum):
    """The sheets `sheets build` writes, in the order it builds and prints them."""

    KEYED = "keyed chart"
    NUMBERS = "numbers chart"
    SLIDE = "slide lyrics sheet"
    CONGREGATION = "congregation lyrics sheet"

    @property
    def is_chart(self) -> bool:
        """Whether the sheet is a chart, compared as it is drawn."""
        return self in (SheetKind.KEYED, SheetKind.NUMBERS)


@dataclass(frozen=True)
class FolderSheet:
    """A chart or lyrics sheet already in a folder, with the kind its name says."""

    path: Path
    kind: Kind


def folder_sheets(folder: Path) -> list[FolderSheet]:
    """Return the charts and lyrics sheets directly in ``folder``, newest first.

    Word's ``~$`` owner files, names ``check.kind_from_name`` refuses and combined files are
    passed over. Saved times are compared to the second. Two saved in the same second: the
    later name in alphabetical order first, ignoring letter case as Windows does (parent spec
    4.3), so the order is the same on every run.

    Raises:
        OSError: the folder cannot be listed.

    """
    found: list[tuple[int, str, FolderSheet]] = []
    for path in folder.iterdir():
        if (
            path.name.startswith(WORD_LOCK_PREFIX)
            or path.suffix.lower() != _SHEET_SUFFIX
            or not path.is_file()
        ):
            continue
        try:
            kind = kind_from_name(path.name)
        except CheckError:
            continue
        if kind.is_combined:
            continue
        found.append((int(path.stat().st_mtime), path.name.casefold(), FolderSheet(path, kind)))
    found.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item[2] for item in found]


def start_of(name: str) -> str:
    """Return the part of a sheet's name before its last `` - ``, notes in parentheses removed.

    The notes are removed as ``check.kind_from_name`` reads them (``check.strip_notes``).
    """
    stem, _ = strip_notes(PurePath(name).stem)
    return stem.rpartition(" - ")[0].strip()


def name_start(folder: Path, song_folder: Path) -> str:
    """Return the start of the names of new sheets written in ``folder``.

    The newest sheet in ``folder`` gives it; for a version subfolder with none, the newest
    in ``song_folder``; otherwise the song folder's name, never a version subfolder's
    (spec of 2026-12-20, decision B7).

    Raises:
        OSError: a folder cannot be listed.

    """
    places = (folder,) if folder == song_folder else (folder, song_folder)
    for place in places:
        for sheet in folder_sheets(place):
            start = start_of(sheet.path.name)
            if start:
                return start
    return song_folder.name


def skip_note(name: str) -> str:
    """Return the variant note of a skipped section: ``Chorus#2`` gives ``no chorus 2``."""
    return "no " + " ".join(name.replace("#", " ").lower().split())


def sheet_name(
    start: str,
    kind: SheetKind,
    *,
    keys: tuple[str, ...] = (),
    arrangement: str | None = None,
    skip: tuple[str, ...] = (),
) -> str:
    """Return the file name of a new sheet (parent spec 4.3, rules document 5).

    ``keys`` are the keys a keyed chart is built in; the notes go in one pair of
    parentheses, in the order congregation sheet, arrangement, skipped sections. Large print,
    the last note in parent spec 4.3, is not built yet, so there is no parameter for it.

    Raises:
        ValueError: ``kind`` is a keyed chart and ``keys`` is empty.

    """
    if kind is SheetKind.KEYED:
        if not keys:
            raise ValueError("a keyed chart's name needs at least one key")
        tail = ",".join(keys)
    elif kind is SheetKind.NUMBERS:
        tail = "#"
    else:
        tail = "lyrics"
    notes: list[str] = []
    if kind is SheetKind.CONGREGATION:
        notes.append(_CONGREGATION_NOTE)
    if arrangement:
        notes.append(arrangement)
    notes.extend(skip_note(name) for name in skip)
    suffix = f" ({', '.join(notes)})" if notes else ""
    return f"{start} - {tail}{suffix}{_SHEET_SUFFIX}"
```

- [x] **Step 4: Run the tests to see them pass**

Run: `uv run pytest tests/unit/test_command_build_names.py -q`
Then: `uv run ruff format src tests && uv run ruff check src tests && uv run mypy && uv run lint-imports`
Expected: PASS, no lint error.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/commands/sheet_names.py tests/unit/test_command_build_names.py
```

```bash
git commit -m "feat(build): name new sheets from the folder's own"
```

> **As built (`e423760`):** matches plan.

---

### Task 7: `sheets build`: options, lookup, the listing and building

**Files:**

- Create: `src/songsheets/commands/build.py` (the first half: everything before judging)
- Test: `tests/unit/test_command_build.py`
- Create: `tests/build_tree.py` (test helpers shared by Tasks 7 to 9)
- Modify: `tests/conftest.py` (the `sample_songs` fixture, used by Tasks 7 to 9)

**Interfaces:**

- Depends on Tasks 3 and 6.
- Consumes: Task 3's `compose.source_keys`, `chart_keys`, `has_chords`, `has_words`;
  Task 6's `SheetKind`, `folder_sheets`, `name_start`, `sheet_name`;
  `service.songs.find_song_folder`, `song_source`, `SongLookupError`;
  `files.check_as_name`, `files.AsNameError`; `importers.import_file`, `SongImportError`.
- Produces (in `songsheets.commands.build`):
  - `@dataclass(frozen=True) class Request` with `song: str`, `arrangement: str | None =
    None`, `keys: tuple[str, ...] | None = None`, `numbers: bool = False`, `lyrics: bool =
    False`, `congregation: bool = False`, `large_print: bool = False`, `skip: tuple[str,
    ...] = ()`, `as_name: str | None = None`, `overwrite: bool = False`; property
    `kinds -> tuple[SheetKind, ...]`.
  - `check_options(request: Request) -> None` (raises `CommandError`)
  - `@dataclass(frozen=True) class Found: song_folder: Path; source: Path; song: Song`
  - `find(request: Request, songs_root: Path) -> Found` (raises `CommandError`)
  - `listing(found: Found) -> list[str]`
  - `@dataclass(frozen=True) class Planned: kind: SheetKind; target: Path; data: bytes;
    document: Document; notes: tuple[str, ...]`
  - `folder_charts(folder: Path, echo: Callable[[str], None]) -> tuple[FolderChart, ...]`
  - `plan_sheets(found: Found, request: Request, *, echo: Callable[[str], None]) -> list[Planned]` (raises `CommandError`)

- [x] **Step 1: Write the shared test helpers**

Create `tests/build_tree.py`:

```python
"""A Lorem Songs folder for the `sheets build` tests."""

from __future__ import annotations

from pathlib import Path

from tests.docx_helpers import FIXTURES
from tests.service_tree import make_songs_tree, write_source

SAMPLE_SOURCE = FIXTURES / "lorem_sample_source.cho"

SONG = "Lorem Ipsum"
"""A song folder of ``make_songs_tree``; its source is the Lorem sample source."""


def songs_with_sample(root: Path) -> Path:
    """Make the Lorem Songs folder under ``root``; ``Lorem Ipsum`` gets the sample source."""
    songs = make_songs_tree(root)
    (songs / SONG / f"{SONG}.cho").write_text(
        SAMPLE_SOURCE.read_text(encoding="utf-8"), encoding="utf-8"
    )
    return songs


def write_song(songs: Path, folder: str, *body: str, name: str | None = None) -> Path:
    """Write a song source in ``songs/folder`` holding ``body`` after its title."""
    return write_source(songs / folder, name, body=body)
```

In `tests/conftest.py`, add `from tests.build_tree import songs_with_sample` (after the
`tests.fitness.fail_closed` import, sorted) and this fixture at the end of the file:

```python
@pytest.fixture
def sample_songs(tmp_path: Path) -> Path:
    """A Lorem Songs folder whose ``Lorem Ipsum`` folder holds the Lorem sample source."""
    return songs_with_sample(tmp_path)
```

- [x] **Step 2: Write the failing tests**

Create `tests/unit/test_command_build.py`:

```python
"""Tests of `sheets build` up to judging: options, lookup, the listing and building."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import NoReturn

import pytest

from songsheets.commands import CommandError
from songsheets.commands.build import (
    Planned,
    Request,
    check_options,
    find,
    folder_charts,
    listing,
    plan_sheets,
)
from songsheets.commands.sheet_names import SheetKind
from songsheets.compose import numbers_chart
from songsheets.docx_io import from_bytes
from tests.build_tree import SONG, write_song
from tests.docx_helpers import FIXTURES

pytestmark = pytest.mark.usefixtures("lorem_license")

VERSE = ("{start_of_verse: Verse 1}", "[G]Lorem ipsum", "{end_of_verse}")
"""A verse with one chord, for sources where the sections do not matter."""

MINOR_KEY = ("{key: Bm}", "{start_of_verse: Verse 1}", "[Bm]Lorem", "{end_of_verse}")
"""A source in a minor key, which a chart cannot be built from."""


def plan(sample_songs: Path, **options: object) -> list[Planned]:
    """Plan a build of ``SONG`` (or ``song=``) and return its sheets."""
    request = Request(song=options.pop("song", SONG), **options)  # type: ignore[arg-type]
    return plan_sheets(find(request, sample_songs), request, echo=lambda _: None)


def planned(sample_songs: Path, **options: object) -> list[tuple[SheetKind, str]]:
    """Plan a build of ``SONG`` (or ``song=``) and return each sheet's kind and file name."""
    return [(sheet.kind, sheet.target.name) for sheet in plan(sample_songs, **options)]


def with_arrangement(sample_songs: Path) -> Path:
    """Add the arrangement ``blues`` to ``SONG`` as a version folder; return that folder."""
    source = (sample_songs / SONG / f"{SONG}.cho").read_text(encoding="utf-8")
    version = sample_songs / SONG / "Blue"
    version.mkdir()
    (version / "Blue.cho").write_text(
        source.replace("{key: G}", "{key: G}\n{x_arrangement: blues}"), encoding="utf-8"
    )
    return version


class TestCheckOptions:
    """Tests of :func:`songsheets.commands.build.check_options`."""

    @pytest.mark.parametrize(
        ("request_", "message"),
        [
            (
                Request(SONG, large_print=True, keys=("G",)),
                "--large-print: large print is not built yet",
            ),
            (Request(SONG, keys=("G", "A", "B")), "--key G,A,B: give one key, or two"),
            (Request(SONG, keys=()), "--key: give a key"),
            (Request(SONG, keys=("G",), numbers=True, as_name="x.docx"), "--as: names one sheet"),
            (Request(SONG, as_name="x.docx"), "--as: names one sheet"),
            (Request(SONG, keys=("G",), as_name="x.docx", overwrite=True), "--as never replaces"),
        ],
        ids=["large print", "three keys", "no key", "as two", "as none", "as overwrite"],
    )
    def test_options_refused_before_anything_is_read(
        self, request_: Request, message: str
    ) -> None:
        """When the options cannot go together, check_options should stop and name them.

        Function under test: :func:`songsheets.commands.build.check_options`
        """
        with pytest.raises(CommandError, match=message):
            check_options(request_)

    @pytest.mark.parametrize(
        "request_",
        [
            Request(SONG),
            Request(SONG, keys=("G", "A")),
            Request(SONG, numbers=True, as_name="x.docx"),
        ],
        ids=["no sheet", "two keys", "one sheet and --as"],
    )
    def test_options_that_go_together_are_accepted(self, request_: Request) -> None:
        """When the options go together, check_options should accept them.

        Function under test: :func:`songsheets.commands.build.check_options`
        """
        assert check_options(request_) is None


class TestFind:
    """Tests of :func:`songsheets.commands.build.find`."""

    @pytest.mark.parametrize(
        ("name", "message"),
        [
            ("Psalms", "no such song"),
            ("Christmas songs", "no such song"),
            ("__About, Other", "no such song"),
            ("Twice", "is in 2 places"),
            ("Lorem version", "no such song"),
            ("mashup- Inner", "no such song"),
        ],
    )
    def test_names_that_are_no_song(self, sample_songs: Path, name: str, message: str) -> None:
        """When the name is no song folder, or two, find should stop and say so.

        Function under test: :func:`songsheets.commands.build.find`
        """
        # Arrange, Act & Assert
        with pytest.raises(CommandError, match=message):
            find(Request(name), sample_songs)

    def test_a_folder_with_no_source(self, sample_songs: Path) -> None:
        """When the song folder has no source, find should say to import one first.

        Function under test: :func:`songsheets.commands.build.find`
        """
        # Arrange
        (sample_songs / "Lorem" / "Lorem.cho").unlink()

        # Act & Assert
        with pytest.raises(CommandError, match="no song source; import one first"):
            find(Request("Lorem"), sample_songs)

    @pytest.mark.parametrize(
        ("name", "folder"),
        [
            ("lorem ipsum", "Lorem Ipsum"),
            ("Lorem", "Lorem"),
            ("Lorem (Ipsum)", "Lorem (Ipsum)"),
            ("mashup- Lorem + Ipsum", "mashup- Lorem + Ipsum"),
            ("mashup- Lorem + Dolor", "mashup- Lorem + Dolor"),
            ("Psalm 1 Lorem", "Psalm 1 Lorem"),
        ],
    )
    def test_the_song_folder_is_found(self, sample_songs: Path, name: str, folder: str) -> None:
        """When a song is named in any letter case, find should give its folder's own source.

        Function under test: :func:`songsheets.commands.build.find`
        """
        # Arrange & Act
        found = find(Request(name), sample_songs)

        # Assert
        assert found.song_folder.name == folder
        assert found.source == found.song_folder / f"{folder}.cho"

    def test_an_arrangement_is_found_by_its_directive(self, sample_songs: Path) -> None:
        """When --arrangement is given, find should use the .cho that holds it, any name.

        Function under test: :func:`songsheets.commands.build.find`
        """
        # Arrange
        version = sample_songs / "Dolor Sit" / "Lorem version"
        write_song(
            sample_songs,
            "Dolor Sit/Lorem version",
            "{x_arrangement: blues}",
            "{key: G}",
            name="anything",
        )

        # Act
        found = find(Request("Dolor Sit", arrangement="blues"), sample_songs)

        # Assert
        assert found.source == version / "anything.cho"

    def test_an_arrangement_not_found_lists_those_found(self, sample_songs: Path) -> None:
        """When no source holds the arrangement, find should list the ones found.

        Function under test: :func:`songsheets.commands.build.find`
        """
        # Arrange
        write_song(sample_songs, "Dolor Sit", "{x_arrangement: blues}", name="Dolor Sit - blues")

        # Act & Assert
        with pytest.raises(CommandError, match="arrangements found: blues"):
            find(Request("Dolor Sit", arrangement="jazz"), sample_songs)

    def test_a_source_that_is_not_valid_chordpro(self, sample_songs: Path) -> None:
        """When the source is not valid ChordPro, find should say so once, starting with its name.

        Function under test: :func:`songsheets.commands.build.find`
        """
        # Arrange
        (sample_songs / "Lorem" / "Lorem.cho").write_text("{start_of_verse}\n", encoding="utf-8")

        # Act & Assert
        with pytest.raises(CommandError, match=r"^Lorem\.cho: line 1: "):
            find(Request("Lorem"), sample_songs)

    def test_a_source_that_cannot_be_opened(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the operating system refuses the source, find should name it and the reason.

        Function under test: :func:`songsheets.commands.build.find`
        """
        # Arrange
        def refused(path: Path) -> NoReturn:
            raise PermissionError(13, "Permission denied", str(path))

        monkeypatch.setattr("songsheets.commands.build.read_file", refused)

        # Act & Assert
        with pytest.raises(CommandError, match=rf"{SONG}\.cho: cannot be read: Permission denied"):
            find(Request(SONG), sample_songs)


class TestListing:
    """Tests of :func:`songsheets.commands.build.listing`."""

    def test_a_full_source(self, sample_songs: Path) -> None:
        """When a source has chords and words, listing should name all four sheets.

        Function under test: :func:`songsheets.commands.build.listing`
        """
        # Arrange & Act
        lines = listing(find(Request(SONG), sample_songs))

        # Assert
        assert lines == [
            f"{SONG}: sheets this source can build",
            "  keyed chart: --key <key> (the source is in G)",
            "  numbers chart: --numbers",
            "  slide lyrics sheet: --lyrics",
            "  congregation lyrics sheet: --congregation",
        ]

    @pytest.mark.parametrize(
        ("body", "expected"),
        [
            (
                ("{start_of_verse: Verse 1}", "Lorem ipsum", "{end_of_verse}"),
                ["  slide lyrics sheet: --lyrics", "  congregation lyrics sheet: --congregation"],
            ),
            (
                ("{key: G}", "{start_of_verse: Intro}", "[G] [C] | [D]", "{end_of_verse}"),
                ["  keyed chart: --key <key> (the source is in G)", "  numbers chart: --numbers"],
            ),
            (
                (
                    "{key: D}",
                    "{start_of_verse: Verse 1}",
                    "[D]Lorem",
                    "{end_of_verse}",
                    "{key: E}",
                    "{start_of_chorus}",
                    "[E]Dolor",
                    "{end_of_chorus}",
                ),
                [
                    "  keyed chart: --key <key> (the source is in D then E)",
                    "  numbers chart: --numbers",
                    "  slide lyrics sheet: --lyrics",
                    "  congregation lyrics sheet: --congregation",
                ],
            ),
        ],
        ids=["words only", "chords only", "key change"],
    )
    def test_only_what_the_source_can_build(
        self, sample_songs: Path, body: tuple[str, ...], expected: list[str]
    ) -> None:
        """When a source lacks chords or words, listing should leave those sheets out.

        Function under test: :func:`songsheets.commands.build.listing`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *body)

        # Act
        lines = listing(find(Request("Lorem"), sample_songs))

        # Assert
        assert lines[1:] == expected

    def test_a_minor_key_is_listed_as_not_buildable(self, sample_songs: Path) -> None:
        """When the source's {key} is minor, listing should say the charts cannot be built.

        Function under test: :func:`songsheets.commands.build.listing`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *MINOR_KEY)
        why = "{key: Bm}: 'Bm' is a minor key; write its relative major D instead"

        # Act
        lines = listing(find(Request("Lorem"), sample_songs))

        # Assert
        assert lines[1:3] == [
            f"  keyed chart: cannot be built: {why}",
            f"  numbers chart: cannot be built: {why}",
        ]

    def test_chords_with_no_key_are_listed_as_not_buildable(self, sample_songs: Path) -> None:
        """When the source has chords but no {key}, listing should say the charts cannot be built.

        Function under test: :func:`songsheets.commands.build.listing`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *VERSE)
        why = "the song source has chords but no {key}"

        # Act
        lines = listing(find(Request("Lorem"), sample_songs))

        # Assert
        assert lines[1:3] == [
            f"  keyed chart: cannot be built: {why}",
            f"  numbers chart: cannot be built: {why}",
        ]

    def test_an_arrangement_is_listed_under_the_songs_folder(self, sample_songs: Path) -> None:
        """When an arrangement is built, listing should head the list with the song's folder.

        Function under test: :func:`songsheets.commands.build.listing`
        """
        # Arrange
        with_arrangement(sample_songs)

        # Act
        lines = listing(find(Request(SONG, arrangement="blues"), sample_songs))

        # Assert
        assert lines[0] == f"{SONG}: sheets this source can build"


class TestPlanSheets:
    """Tests of :func:`songsheets.commands.build.plan_sheets`."""

    def test_every_sheet_with_its_name(self, sample_songs: Path) -> None:
        """When every sheet is asked for, plan_sheets should build each under its name.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange, Act & Assert
        assert planned(sample_songs, keys=("A",), numbers=True, lyrics=True, congregation=True) == [
            (SheetKind.KEYED, f"{SONG} - A.docx"),
            (SheetKind.NUMBERS, f"{SONG} - #.docx"),
            (SheetKind.SLIDE, f"{SONG} - lyrics.docx"),
            (SheetKind.CONGREGATION, f"{SONG} - lyrics (congregation sheet).docx"),
        ]

    def test_the_name_start_comes_from_the_folder(self, sample_songs: Path) -> None:
        """When the folder's charts start with a shorter name, plan_sheets should use it.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        (sample_songs / SONG / "Lorem - #.docx").write_bytes(b"")

        # Act & Assert
        assert planned(sample_songs, keys=("G",)) == [(SheetKind.KEYED, "Lorem - G.docx")]

    def test_one_key_on_a_two_key_source_names_both(self, sample_songs: Path) -> None:
        """When --key G is asked of a source in D then E, the name should be G,A.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(
            sample_songs,
            "Lorem",
            "{key: D}",
            "{start_of_verse: Verse 1}",
            "[D]Lorem ipsum",
            "{end_of_verse}",
            "{key: E}",
            "{start_of_chorus}",
            "[E]Dolor sit",
            "{end_of_chorus}",
        )

        # Act & Assert
        assert planned(sample_songs, song="Lorem", keys=("G",)) == [
            (SheetKind.KEYED, "Lorem - G,A.docx")
        ]

    def test_skip_notes_and_the_arrangement_folder(self, sample_songs: Path) -> None:
        """When sections are skipped from an arrangement, the name should carry both notes.

        The sheet goes in the arrangement's version folder, beside its source.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        version = with_arrangement(sample_songs)

        # Act
        sheets = plan(sample_songs, arrangement="blues", keys=("G",), skip=("Verse 3",))

        # Assert
        assert [sheet.target for sheet in sheets] == [
            version / f"{SONG} - G (blues, no verse 3).docx"
        ]

    @pytest.mark.parametrize(
        ("version_sheet", "expected"),
        [
            ("Lorem K - #.docx", "Lorem K - G (blues).docx"),
            (None, "Lorem - G (blues).docx"),
        ],
        ids=["the version folder's own sheet", "the song folder's sheet"],
    )
    def test_the_name_start_of_an_arrangement(
        self, sample_songs: Path, version_sheet: str | None, expected: str
    ) -> None:
        """When an arrangement is built, the name start should come from its own folder first.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        version = with_arrangement(sample_songs)
        (sample_songs / SONG / "Lorem - G.docx").write_bytes(b"")
        if version_sheet is not None:
            (version / version_sheet).write_bytes(b"")

        # Act
        sheets = plan(sample_songs, arrangement="blues", keys=("G",))

        # Assert
        assert [sheet.target for sheet in sheets] == [version / expected]

    @pytest.mark.parametrize(
        "options",
        [{"keys": ("G",)}, {"numbers": True}, {"lyrics": True}, {"congregation": True}],
        ids=["keyed", "numbers", "slide", "congregation"],
    )
    def test_skip_reaches_every_builder(
        self, sample_songs: Path, options: dict[str, object]
    ) -> None:
        """When a section to skip is not in the source, every kind of sheet should refuse.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange, Act & Assert
        with pytest.raises(CommandError, match="Nope"):
            plan(sample_songs, skip=("Nope",), **options)

    @pytest.mark.parametrize(
        ("options", "message"),
        [
            ({"keys": ("G",), "skip": ("Chorus#2",)}, r"^keyed chart: --skip Chorus#2"),
            ({"keys": ("G",), "skip": ("verse 1",)}, "verse 1"),
            ({"keys": ("G",), "skip": ("Tag",)}, "Tag"),
            ({"keys": ("G",), "skip": ("Verse 1", "Chorus", "Verse 2", "Verse 3")}, "nothing"),
            ({"keys": ("G", "A")}, "two keys need"),
            ({"keys": ("Em",)}, "Em"),
        ],
        ids=["no second chorus", "wrong case", "no tag", "nothing left", "two keys", "minor"],
    )
    def test_a_sheet_compose_refuses_stops_the_run(
        self, sample_songs: Path, options: dict[str, object], message: str
    ) -> None:
        """When compose refuses a sheet, plan_sheets should stop with its message, kind first.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange, Act & Assert
        with pytest.raises(CommandError, match=message):
            plan(sample_songs, **options)

    def test_a_planned_sheet_holds_its_bytes_document_and_notes(self, sample_songs: Path) -> None:
        """When a sheet is planned, its data, document and notes should be the build's.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        found = find(Request(SONG), sample_songs)

        # Act
        (sheet,) = plan(sample_songs, numbers=True)

        # Assert
        assert from_bytes(sheet.data, str(sheet.target), tab_text=" ") == sheet.document
        assert sheet.notes == numbers_chart(found.song).notes

    def test_a_words_only_source_has_no_chart(self, sample_songs: Path) -> None:
        """When a chart is asked of a source with no chords, plan_sheets should say so.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(
            sample_songs, "Lorem", "{start_of_verse: Verse 1}", "Lorem ipsum", "{end_of_verse}"
        )

        # Act & Assert
        with pytest.raises(CommandError, match="no chords"):
            planned(sample_songs, song="Lorem", numbers=True)

    def test_a_minor_key_says_the_relative_major(self, sample_songs: Path) -> None:
        """When the source says {key: Bm}, a numbers build should name the relative major D.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *MINOR_KEY)

        # Act & Assert
        with pytest.raises(CommandError, match="relative major D"):
            planned(sample_songs, song="Lorem", numbers=True)

    def test_as_names_the_one_sheet(self, sample_songs: Path) -> None:
        """When --as names a free file, plan_sheets should target it.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange, Act & Assert
        assert planned(sample_songs, keys=("G",), as_name="Lorem new.docx") == [
            (SheetKind.KEYED, "Lorem new.docx")
        ]

    @pytest.mark.parametrize(
        ("name", "message"),
        [
            ("sub/Lorem.docx", "without a folder"),
            ("Lorem.pdf", r"must end in \.docx"),
            (f"{SONG}.cho", r"must end in \.docx"),
        ],
    )
    def test_as_refusals(self, sample_songs: Path, name: str, message: str) -> None:
        """When --as names a path or another ending, plan_sheets should refuse it.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange, Act & Assert
        with pytest.raises(CommandError, match=message):
            planned(sample_songs, keys=("G",), as_name=name)

    def test_as_naming_an_existing_file_is_refused(self, sample_songs: Path) -> None:
        """When --as names a file that exists, plan_sheets should refuse and write nothing.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        existing = sample_songs / SONG / "Lorem new.docx"
        existing.write_bytes(b"x")

        # Act & Assert
        with pytest.raises(CommandError, match="already exists"):
            planned(sample_songs, keys=("G",), as_name="Lorem new.docx")
        assert existing.read_bytes() == b"x"

    def test_a_lyrics_sheet_reads_the_folder_charts_and_a_keyed_chart_does_not(
        self, sample_songs: Path
    ) -> None:
        """When a lyrics sheet is planned, the folder's charts should be read; a chart's, no.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        (sample_songs / SONG / f"{SONG} - G.docx").write_bytes(b"not a Word file")
        lyrics_said: list[str] = []
        keyed_said: list[str] = []
        lyrics, keyed = Request(SONG, lyrics=True), Request(SONG, keys=("G",))

        # Act
        plan_sheets(find(lyrics, sample_songs), lyrics, echo=lyrics_said.append)
        plan_sheets(find(keyed, sample_songs), keyed, echo=keyed_said.append)

        # Assert
        assert len(lyrics_said) == 1
        assert lyrics_said[0].startswith(f"  not read for the road map lookup: {SONG} - G.docx")
        assert keyed_said == []


class TestFolderCharts:
    """Tests of :func:`songsheets.commands.build.folder_charts`."""

    def test_charts_only_with_their_labels(self, sample_songs: Path) -> None:
        """When the folder holds a chart and a lyrics sheet, folder_charts should give the chart.

        Function under test: :func:`songsheets.commands.build.folder_charts`
        """
        # Arrange
        folder = sample_songs / SONG
        shutil.copy(FIXTURES / "lorem-sample-keyed.docx", folder / f"{SONG} - G.docx")
        shutil.copy(FIXTURES / "lorem-sample-lyrics.docx", folder / f"{SONG} - lyrics.docx")
        said: list[str] = []

        # Act
        charts = folder_charts(folder, said.append)

        # Assert
        assert [chart.name for chart in charts] == [f"{SONG} - G.docx"]
        assert charts[0].labels[0] == "Verse 1"
        assert said == []

    def test_newest_first(self, sample_songs: Path) -> None:
        """When the folder holds two charts, folder_charts should list the newer one first.

        Function under test: :func:`songsheets.commands.build.folder_charts`
        """
        # Arrange
        folder = sample_songs / SONG
        older = folder / f"{SONG} - G.docx"
        newer = folder / f"{SONG} - #.docx"
        shutil.copy(FIXTURES / "lorem-sample-keyed.docx", older)
        shutil.copy(FIXTURES / "lorem-sample-numbers.docx", newer)
        os.utime(older, (100, 100))
        os.utime(newer, (200, 200))

        # Act
        charts = folder_charts(folder, lambda _: None)

        # Assert
        assert [chart.name for chart in charts] == [newer.name, older.name]

    def test_a_chart_that_cannot_be_imported_is_passed_over_with_a_note(
        self, sample_songs: Path
    ) -> None:
        """When a chart cannot be imported, folder_charts should say so and go on.

        Function under test: :func:`songsheets.commands.build.folder_charts`
        """
        # Arrange
        folder = sample_songs / SONG
        (folder / f"{SONG} - G.docx").write_bytes(b"not a Word file")
        said: list[str] = []

        # Act
        charts = folder_charts(folder, said.append)

        # Assert
        assert charts == ()
        assert len(said) == 1
        assert said[0].startswith(f"  not read for the road map lookup: {SONG} - G.docx")
```

- [x] **Step 3: Run them to see them fail**

Run: `uv run pytest tests/unit/test_command_build.py -q`
Expected: ERROR (ImportError), `songsheets.commands.build` does not exist.

- [x] **Step 4: Implement**

Create `src/songsheets/commands/build.py`:

```python
"""`sheets build`: write one song's Word sheets from its song source.

Design: ``docs/superpowers/specs/2026-12-20-sheets-build-design.md`` (and parent spec
section 4.3). Every sheet is built in memory, every target is judged, and only then is
anything written: a target that differs stops the run unless ``--overwrite`` is given, and a
replaced file is backed up first.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from songsheets import files
from songsheets.chordpro import ChordProError, Section, Song, read_file
from songsheets.commands import CommandError
from songsheets.commands.sheet_names import SheetKind, folder_sheets, name_start, sheet_name
from songsheets.compose import (
    ComposeError,
    FolderChart,
    chart_keys,
    congregation_lyrics,
    has_chords,
    has_words,
    keyed_chart,
    numbers_chart,
    slide_lyrics,
    source_keys,
)
from songsheets.docx_io import Document, from_bytes, to_bytes
from songsheets.importers import SongImportError, import_file
from songsheets.service.songs import SongLookupError, find_song_folder, song_source


@dataclass(frozen=True)
class Request:
    """What the command line asked for (spec section 1)."""

    song: str
    arrangement: str | None = None
    keys: tuple[str, ...] | None = None
    numbers: bool = False
    lyrics: bool = False
    congregation: bool = False
    large_print: bool = False
    skip: tuple[str, ...] = ()
    as_name: str | None = None
    overwrite: bool = False

    @property
    def kinds(self) -> tuple[SheetKind, ...]:
        """The sheets asked for, in the order they are built and printed."""
        wanted = (
            (SheetKind.KEYED, self.keys is not None),
            (SheetKind.NUMBERS, self.numbers),
            (SheetKind.SLIDE, self.lyrics),
            (SheetKind.CONGREGATION, self.congregation),
        )
        return tuple(kind for kind, asked in wanted if asked)


def check_options(request: Request) -> None:
    """Refuse options that cannot go together, before anything is read (spec section 1).

    The key count is checked here with the command-line wording; ``compose`` checks it again
    (``chart._check_key_count``) for a caller that is not the command line.

    Raises:
        CommandError: ``--large-print`` (not built yet), an empty ``--key``, three or more
            keys, ``--as`` with other than one sheet, or ``--as`` with ``--overwrite``.

    """
    if request.large_print:
        raise CommandError("--large-print: large print is not built yet")
    if request.keys is not None and not request.keys:
        raise CommandError("--key: give a key")
    if request.keys is not None and len(request.keys) not in (1, 2):
        raise CommandError(
            f"--key {','.join(request.keys)}: give one key, or two for a song that changes key"
        )
    if request.as_name is not None:
        if len(request.kinds) != 1:
            raise CommandError("--as: names one sheet; ask for exactly one")
        if request.overwrite:
            raise CommandError("--as never replaces a file; leave out --overwrite")


@dataclass(frozen=True)
class Found:
    """The song asked for: its folder, the source to build from, and that source read."""

    song_folder: Path
    source: Path
    song: Song


def find(request: Request, songs_root: Path) -> Found:
    """Find the song folder, its source (or the arrangement's) and read it.

    The library's messages are printed as they are: each already starts with the file's name.

    Raises:
        CommandError: no such song, a name in two places, no song source, an arrangement
            not found, a source that is not valid ChordPro, or a folder or source the
            operating system refuses.

    """
    try:
        folder = find_song_folder(songs_root, request.song)
        source = song_source(folder, request.arrangement)
        song = read_file(source)
    except (SongLookupError, ChordProError) as error:
        raise CommandError(str(error)) from error
    except OSError as error:
        where = error.filename or request.song
        raise CommandError(f"{where}: cannot be read: {error.strerror or error}") from error
    return Found(folder, source, song)


def listing(found: Found) -> list[str]:
    """Return what ``build`` with no sheet flag prints: the sheets the source can build."""
    lines = [f"{found.song_folder.name}: sheets this source can build"]
    if has_chords(found.song):
        try:
            keys = " then ".join(source_keys(found.song))
        except ComposeError as error:
            lines.append(f"  keyed chart: cannot be built: {error}")
            lines.append(f"  numbers chart: cannot be built: {error}")
        else:
            lines.append(f"  keyed chart: --key <key> (the source is in {keys})")
            lines.append("  numbers chart: --numbers")
    if has_words(found.song):
        lines.append("  slide lyrics sheet: --lyrics")
        lines.append("  congregation lyrics sheet: --congregation")
    return lines


@dataclass(frozen=True)
class Planned:
    """One sheet built in memory: where it goes, its bytes, and the notes its build gave.

    ``document`` is ``data`` read back as a file is read, so it compares like one.
    """

    kind: SheetKind
    target: Path
    data: bytes
    document: Document
    notes: tuple[str, ...]


def folder_charts(folder: Path, echo: Callable[[str], None]) -> tuple[FolderChart, ...]:
    """Return the section labels of the charts in ``folder``, newest first.

    For the lyrics sheets' message when a road map token's section is only in a chart
    (parent spec 4.1). A chart that cannot be imported is passed over with a note.
    """
    charts: list[FolderChart] = []
    for sheet in folder_sheets(folder):
        if not sheet.kind.is_chart:
            continue
        try:
            imported = import_file(sheet.path)
        except SongImportError as error:
            echo(f"  not read for the road map lookup: {error}")
            continue
        labels = tuple(item.label for item in imported.song.body if isinstance(item, Section))
        charts.append(FolderChart(sheet.path.name, labels))
    return tuple(charts)


def plan_sheets(found: Found, request: Request, *, echo: Callable[[str], None]) -> list[Planned]:
    """Build every sheet asked for, in memory, and give each its target.

    Raises:
        CommandError: a sheet cannot be built (``compose`` says why, after the sheet's
            kind), an ``--as`` name is refused, or the folder cannot be listed.

    """
    folder = found.source.parent
    try:
        start = name_start(folder, found.song_folder)
        lyrics = request.lyrics or request.congregation
        charts = folder_charts(folder, echo) if lyrics else ()
    except OSError as error:
        reason = error.strerror or error
        raise CommandError(f"{folder}: the folder cannot be listed: {reason}") from error
    planned: list[Planned] = []
    song, skip = found.song, request.skip
    for kind in request.kinds:
        keys: tuple[str, ...] = ()  # the keys a name carries: a keyed chart's only
        try:
            if kind is SheetKind.KEYED:
                keys = chart_keys(song, request.keys)
                built = keyed_chart(song, request.keys or (), skip=skip)
            elif kind is SheetKind.NUMBERS:
                built = numbers_chart(song, skip=skip)
            elif kind is SheetKind.SLIDE:
                built = slide_lyrics(song, skip=skip, folder_charts=charts)
            else:
                built = congregation_lyrics(song, skip=skip, folder_charts=charts)
        except ComposeError as error:
            raise CommandError(f"{kind.value}: {error}") from error
        if request.as_name is not None:
            try:
                target = files.check_as_name(request.as_name, folder=folder, suffix=".docx")
            except files.AsNameError as error:
                raise CommandError(str(error)) from error
        else:
            name = sheet_name(
                start, kind, keys=keys, arrangement=found.song.arrangement, skip=request.skip
            )
            target = folder / name
        data = to_bytes(built.document)
        document = from_bytes(data, str(target), tab_text=" ")
        planned.append(Planned(kind, target, data, document, built.notes))
    return planned
```

If a `match` in `tests/unit/test_command_build.py` does not appear in compose's real message
(read the message the test prints), change the test's `match` to a phrase the real message
holds and that names the option, section or rule; do not change `compose`.

- [x] **Step 5: Run the tests to see them pass**

Run: `uv run pytest tests/unit/test_command_build.py tests/unit/test_command_build_names.py -q`
Then: `uv run ruff format src tests && uv run ruff check src tests && uv run mypy && uv run lint-imports`
Expected: PASS, no lint error.

- [x] **Step 6: Commit**

```bash
git add src/songsheets/commands/build.py tests/build_tree.py tests/conftest.py tests/unit/test_command_build.py
```

```bash
git commit -m "feat(build): read the options, find the song, list and build its sheets"
```

> **As built (`fe09880`):** diverged — the sample_songs fixture is defined in tests/build_tree.py and imported by tests/unit/conftest.py and a new tests/integration/conftest.py, not put in tests/conftest.py; reason: tests/fitness/test_fail_closed.py copies tests/conftest.py into a bare folder, where the import would fail. The check_options acceptance test calls it bare (mypy func-returns-value).

---

### Task 8: `sheets build`: judging, printing, writing and the command line

**Files:**

- Modify: `src/songsheets/commands/build.py` (add the second half)
- Modify: `src/songsheets/cli.py` (register `build` after `check`)
- Modify: `tests/build_tree.py` (the `fake_draw` stand-in for LibreOffice, only used here)
- Test: `tests/unit/test_command_build_write.py`

**Interfaces:**

- Depends on Tasks 4, 5 and 7.
- Consumes: Task 4's `compare.format_difference` and `compare.refuse_footer`; Task 5's
  `Drawings`; Task 7's `Request`, `Found`, `Planned`, `check_options`, `find`, `listing`,
  `plan_sheets`, the `sample_songs` fixture and `tests/build_tree.py`;
  `compare.chart_rows`, `compare_rows`, `text_rows`, `CompareError`; `files.find_lock`,
  `lock_message`, `refusal`, `proposed_name`, `write_new`, `replace_with_backup`,
  `FileSafetyError`; `render.RenderError`, `render.Page`;
  `render.process.work_folder`.
- Produces (in `songsheets.commands.build`):
  - `class State(enum.Enum)`: `MISSING`, `SAME`, `DIFFERENT`, `BLOCKED`
  - `@dataclass(frozen=True) class Difference: summary: str; lines: tuple[str, ...]; legend: bool`
  - `@dataclass(frozen=True) class Judged: planned: Planned; state: State; difference:
    Difference | None = None; existing: bytes | None = None; proposed: files.ProposedName |
    None = None; reason: str | None = None`
  - `judge(planned: Planned, *, overwrite: bool, draw: Callable[[Path], Sequence[Page]]) -> Judged` (raises `CommandError`)
  - `run_build(request: Request, songs_root: Path, *, echo: Callable[[str], None], draw: Callable[[Path], Sequence[Page]]) -> int`
  - `COMMAND: Command`

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_command_build_write.py`:

```python
"""Tests of `sheets build` from judging on: what it prints, writes and refuses."""

from __future__ import annotations

import stat
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import NoReturn

import pytest

from songsheets import cli, files
from songsheets.commands import CommandError
from songsheets.commands import build as build_module
from songsheets.commands.build import Planned, Request, State, find, judge, plan_sheets, run_build
from songsheets.docx_io import Footer, Line, Run, read_docx, to_bytes
from songsheets.profile import SONGS_ENV
from songsheets.render import RenderError
from tests.build_tree import SONG, fake_draw, write_song
from tests.compare_helpers import CHORD_LINE, last_chord_moved
from tests.docx_helpers import FIXTURES

pytestmark = pytest.mark.usefixtures("lorem_license")

KEYED = f"{SONG} - G.docx"
LYRICS = f"{SONG} - lyrics.docx"
LEGEND = "    added: in your file only; removed: in this build only"
SIX_LINES = (
    "{key: G}",
    "{start_of_verse: Verse 1}",
    "[G]Lorem ipsum",
    "Dolor sit",
    "Amet lorem",
    "Ipsum dolor",
    "Sit amet",
    "Lorem dolor",
    "{end_of_verse}",
)
"""A source with no road map and a verse of six lines, for the notes every build gives."""


class _NoDrawings:
    """A stand-in for ``Drawings`` that draws with the font widths, never LibreOffice."""

    def draw(self, docx: Path, *, images_to: object = None) -> object:
        """Return an object whose ``pages`` are the font-width drawing of ``docx``."""
        return type("Drawn", (), {"pages": fake_draw(docx)})()

    def close(self) -> None:
        """Nothing to close."""


def build(sample_songs: Path, **options: object) -> tuple[int, list[str]]:
    """Run ``build`` on ``SONG`` (or ``song=``); return the status and every line printed."""
    said: list[str] = []
    request = Request(song=options.pop("song", SONG), **options)  # type: ignore[arg-type]
    code = run_build(request, sample_songs, echo=said.append, draw=fake_draw)
    return code, said


def plan_one(sample_songs: Path, **options: object) -> Planned:
    """Plan the one sheet asked of ``SONG`` (or ``song=``), as ``run_build`` does."""
    request = Request(song=options.pop("song", SONG), **options)  # type: ignore[arg-type]
    (sheet,) = plan_sheets(find(request, sample_songs), request, echo=lambda _: None)
    return sheet


def folder_state(folder: Path) -> dict[str, bytes]:
    """Return every file under ``folder`` and its bytes, to show nothing changed."""
    return {
        str(path.relative_to(folder)): path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def lines_of(path: Path) -> list[Line]:
    """Return the lines of the first paragraph of the sheet at ``path``."""
    return list(read_docx(path).paragraphs[0].lines)


def rewrite_first_paragraph(path: Path, lines: Sequence[Line]) -> None:
    """Save the sheet at ``path`` with its first paragraph's lines replaced by ``lines``."""
    document = read_docx(path)
    first = replace(document.paragraphs[0], lines=tuple(lines))
    path.write_bytes(to_bytes(replace(document, paragraphs=(first, *document.paragraphs[1:]))))


def with_footer(path: Path) -> None:
    """Save the sheet at ``path`` with a page footer, which cannot be compared yet."""
    footer = Footer(center=(Run("Lorem", 8),), page_number_size=None)
    path.write_bytes(to_bytes(replace(read_docx(path), footer=footer)))


def last_chord_nudged(path: Path, index: int) -> None:
    """Move the last chord of line ``index`` right by one 2 pt bold space (0.56 pt)."""
    lines = lines_of(path)
    run = lines[index].runs[-1]
    runs = (
        replace(run, text=run.text[:-1]),
        replace(run, text=" ", size=2.0),
        replace(run, text=run.text[-1]),
    )
    lines[index] = replace(lines[index], runs=(*lines[index].runs[:-1], *runs))
    rewrite_first_paragraph(path, lines)


def never_drawn(path: Path) -> NoReturn:
    """Stand in for a drawing that must not be asked for."""
    raise AssertionError(f"{path.name} was drawn")


def render_fails(path: Path) -> NoReturn:
    """Stand in for a LibreOffice run that fails."""
    raise RenderError(f"{path.name}: LibreOffice failed")


class TestRunBuild:
    """Tests of :func:`songsheets.commands.build.run_build`."""

    def test_writes_each_sheet_and_prints_its_notes(self, sample_songs: Path) -> None:
        """When the targets are missing, run_build should write each and say so.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *SIX_LINES)

        # Act
        code, said = build(sample_songs, song="Lorem", keys=("G",), lyrics=True)

        # Assert
        assert code == 0
        assert said[0] == "Lorem/"
        assert "  Lorem - G.docx: written" in said
        assert "  Lorem - lyrics.docx: written" in said
        assert (sample_songs / "Lorem" / "Lorem - G.docx").is_file()
        assert any("road map" in line for line in said)  # D10: the missing road map is named
        assert "nothing was written" not in said

    @pytest.mark.parametrize(
        ("options", "name"),
        [
            ({"keys": ("G",)}, "Lorem Ipsum - G.docx"),
            ({"numbers": True}, "Lorem Ipsum - #.docx"),
            ({"lyrics": True}, "Lorem Ipsum - lyrics.docx"),
            ({"congregation": True}, "Lorem Ipsum - lyrics (congregation sheet).docx"),
            ({"lyrics": True, "skip": ("Verse 3",)}, "Lorem Ipsum - lyrics (no verse 3).docx"),
        ],
    )
    def test_names_in_a_folder_with_no_chart(
        self, sample_songs: Path, options: dict[str, object], name: str
    ) -> None:
        """When the folder holds no sheet, the files should be named from the folder.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange & Act
        code, _ = build(sample_songs, **options)

        # Assert
        assert code == 0
        assert (sample_songs / SONG / name).is_file()

    def test_skip_lists_the_dropped_section_and_leaves_the_source(
        self, sample_songs: Path
    ) -> None:
        """When a section is skipped, the output should list it and the source stay the same.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        source = sample_songs / SONG / f"{SONG}.cho"
        before = source.read_bytes()

        # Act
        code, said = build(sample_songs, keys=("G",), skip=("Verse 3",))

        # Assert
        assert code == 0
        assert any("Verse 3" in line for line in said)
        assert source.read_bytes() == before

    def test_no_sheet_flag_lists_and_writes_nothing(self, sample_songs: Path) -> None:
        """When no sheet is asked for, run_build should list them and write nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        before = folder_state(sample_songs)

        # Act
        code, said = build(sample_songs, overwrite=True)

        # Assert
        assert code == 0
        assert said[0] == f"{SONG}: sheets this source can build"
        assert folder_state(sample_songs) == before

    def test_an_arrangement_is_written_in_its_version_subfolder(
        self, sample_songs: Path
    ) -> None:
        """When an arrangement is built, its sheet should go beside its source.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        version = sample_songs / "Dolor Sit" / "Lorem version"
        write_song(
            sample_songs,
            "Dolor Sit/Lorem version",
            "{x_arrangement: blues}",
            "{key: G}",
            "{start_of_verse: Verse 1}",
            "[G]Lorem ipsum",
            "{end_of_verse}",
            name="blue",
        )

        # Act
        code, _ = build(sample_songs, song="Dolor Sit", arrangement="blues", keys=("G",))

        # Assert
        assert code == 0
        assert (version / "Dolor Sit - G (blues).docx").is_file()

    def test_the_same_file_is_left_alone(self, sample_songs: Path) -> None:
        """When the existing file is this build, run_build should say so and write nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",), lyrics=True)
        before = folder_state(sample_songs)

        # Act
        code, said = build(sample_songs, keys=("G",), lyrics=True)

        # Assert
        assert code == 0
        assert f"  {KEYED}: the same as the existing file; left alone" in said
        assert f"  {LYRICS}: the same as the existing file; left alone" in said
        assert folder_state(sample_songs) == before

    def test_a_moved_chord_stops_the_run_and_proposes_a_name(self, sample_songs: Path) -> None:
        """When one chord was moved by hand, run_build should name it and write nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        before = folder_state(sample_songs)

        # Act
        code, said = build(sample_songs, keys=("G",))

        # Assert
        assert code == 1
        start = f"  {KEYED}: the existing file differs from this build: 1 chord moved"
        assert any(line.startswith(start) for line in said)
        assert f'    to write this build beside it: --as "{SONG} - G (new).docx"' in said
        assert said[-1] == "nothing was written"
        assert folder_state(sample_songs) == before

    def test_smaller_moves_are_not_listed_or_hinted_at(self, sample_songs: Path) -> None:
        """When a chord moved 3.34 pt and another 0.56 pt, only the larger move should print.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        last_chord_nudged(target, CHORD_LINE + 2)

        # Act
        code, said = build(sample_songs, keys=("G",))

        # Assert
        assert code == 1
        assert not any("not listed" in line or "--all" in line for line in said)
        assert any("3.3" in line for line in said)  # the larger move is named

    def test_a_format_change_alone_is_a_difference(self, sample_songs: Path) -> None:
        """When only the title's size differs, run_build should call the file different.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        lines = lines_of(target)
        lines[0] = replace(lines[0], runs=tuple(replace(run, size=15) for run in lines[0].runs))
        rewrite_first_paragraph(target, lines)

        # Act
        code, said = build(sample_songs, keys=("G",))

        # Assert
        assert code == 1
        head = f"  {KEYED}: the existing file differs from this build: "
        assert head + "the words and chords are the same; the formatting differs" in said
        assert any(line.startswith("    line 1: bold 15 pt") for line in said)

    def test_a_changed_line_prints_no_legend(self, sample_songs: Path) -> None:
        """When a lyrics sheet's line was edited, the difference should name it, two words at most.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, lyrics=True)
        target = sample_songs / SONG / LYRICS
        lines = lines_of(target)
        lines[4] = replace(lines[4], runs=(Run("Lorem mutatum est hic", 14),))
        rewrite_first_paragraph(target, lines)

        # Act
        code, said = build(sample_songs, lyrics=True)

        # Assert
        assert code == 1
        changed = [line for line in said if line.endswith(": the line changed")]
        assert changed and len(changed[0].split("(")[1].split(")")[0].split()) <= 2
        assert LEGEND not in said

    def test_an_added_line_prints_the_legend_before_the_detail(self, sample_songs: Path) -> None:
        """When the existing file has an extra line, the legend should come before the detail.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, lyrics=True)
        target = sample_songs / SONG / LYRICS
        lines = lines_of(target)
        extra = replace(lines[4], runs=(Run("Lorem additum", 14),))
        rewrite_first_paragraph(target, [*lines[:5], extra, *lines[5:]])

        # Act
        code, said = build(sample_songs, lyrics=True)

        # Assert
        assert code == 1
        first_detail = next(i for i, line in enumerate(said) if line.startswith("    line "))
        assert LEGEND in said
        assert said.index(LEGEND) < first_detail

    def test_the_difference_is_capped_at_twelve_lines(self, sample_songs: Path) -> None:
        """When more than twelve lines differ, run_build should print twelve and count the rest.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, lyrics=True)
        target = sample_songs / SONG / LYRICS
        lines = [
            replace(line, runs=(Run(f"Lorem {index}", 14),))
            if index >= 3 and any(run.text.strip() for run in line.runs)
            else line
            for index, line in enumerate(lines_of(target))
        ]
        rewrite_first_paragraph(target, lines)

        # Act
        code, said = build(sample_songs, lyrics=True)

        # Assert
        assert code == 1
        detail = [line for line in said if line.startswith("    line ")]
        assert len(detail) == 12
        assert any(line.startswith("    and ") and line.endswith(" more") for line in said)

    def test_one_stopped_sheet_stops_the_whole_run(self, sample_songs: Path) -> None:
        """When one of two sheets differs, run_build should write neither.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        before = folder_state(sample_songs)

        # Act
        code, said = build(sample_songs, keys=("G",), numbers=True)

        # Assert
        assert code == 1
        assert not (sample_songs / SONG / f"{SONG} - #.docx").exists()
        assert folder_state(sample_songs) == before
        assert said[-1] == "nothing was written"

    def test_a_sheet_that_cannot_be_judged_stops_before_any_is_written(
        self, sample_songs: Path
    ) -> None:
        """When a later sheet cannot be compared, run_build should write no earlier sheet.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        (sample_songs / SONG / f"{SONG} - #.docx").write_bytes(b"not a Word file")

        # Act & Assert
        with pytest.raises(CommandError, match="to write this build beside it"):
            build(sample_songs, keys=("G",), numbers=True)
        assert not (sample_songs / SONG / KEYED).exists()

    def test_a_lyrics_sheet_compose_refuses_leaves_the_charts_unwritten(
        self, sample_songs: Path
    ) -> None:
        """When a lyrics sheet cannot be built, run_build should write no chart either.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        write_song(sample_songs, "Lorem", "{key: G}", "{x_roadmap: V1-C9}", *SIX_LINES[1:])

        # Act & Assert
        with pytest.raises(CommandError, match=r"^slide lyrics sheet: road map token C9"):
            build(sample_songs, song="Lorem", keys=("G",), lyrics=True)
        assert not (sample_songs / "Lorem" / "Lorem - G.docx").exists()

    def test_a_chart_that_cannot_be_compared_points_at_as(self, sample_songs: Path) -> None:
        """When the existing chart has a footer, run_build should stop and suggest --as.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        with_footer(sample_songs / SONG / KEYED)
        before = folder_state(sample_songs)

        # Act & Assert
        with pytest.raises(
            CommandError,
            match=r'page footer cannot be compared yet; to write this build beside it: '
            r'--as "Lorem Ipsum - G \(new\)\.docx"',
        ):
            build(sample_songs, keys=("G",))
        assert folder_state(sample_songs) == before

    def test_a_file_that_is_not_a_word_file(self, sample_songs: Path) -> None:
        """When the target is not a Word file, run_build should stop and suggest --as.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        (sample_songs / SONG / KEYED).write_bytes(b"not a Word file")

        # Act & Assert
        with pytest.raises(CommandError, match=r'to write this build beside it: --as "'):
            build(sample_songs, keys=("G",))

    def test_as_beside_a_file_that_cannot_be_compared_writes(self, sample_songs: Path) -> None:
        """When --as is given, the usual target should never be read.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        (sample_songs / SONG / KEYED).write_bytes(b"not a Word file")

        # Act
        code, _ = build(sample_songs, keys=("G",), as_name=f"{SONG} - G (new).docx")

        # Assert
        assert code == 0
        assert (sample_songs / SONG / f"{SONG} - G (new).docx").is_file()
        assert (sample_songs / SONG / KEYED).read_bytes() == b"not a Word file"

    def test_a_lock_beside_the_as_target_stops_the_run(self, sample_songs: Path) -> None:
        """When a lock file sits beside the --as target, run_build should write nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        name = f"{SONG} - G (new).docx"
        (sample_songs / SONG / f".~lock.{name}#").write_text("x", encoding="utf-8")

        # Act
        code, said = build(sample_songs, keys=("G",), as_name=name)

        # Assert
        assert code == 1
        assert said[-1] == "nothing was written"
        assert not (sample_songs / SONG / name).exists()

    def test_a_pre_toolkit_sample_is_compared(self, sample_songs: Path) -> None:
        """When the existing chart is the hand-made Template sample, it should be compared.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        target = sample_songs / SONG / KEYED
        target.write_bytes((FIXTURES / "lorem-sample-keyed.docx").read_bytes())
        before = target.read_bytes()

        # Act
        code, said = build(sample_songs, keys=("G",))

        # Assert
        assert code == 1
        assert any(
            line.startswith(f"  {KEYED}: the existing file differs from this build:")
            for line in said
        )
        assert target.read_bytes() == before

    def test_proposed_names_count_up_and_warn(self, sample_songs: Path) -> None:
        """When (new) is taken, run_build should propose (new 2) and warn about the copies.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        (sample_songs / SONG / f"{SONG} - G (new).docx").write_bytes(b"")

        # Act
        code, said = build(sample_songs, keys=("G",))

        # Assert
        assert code == 1
        assert f'    to write this build beside it: --as "{SONG} - G (new 2).docx"' in said
        assert any("tidying" in line for line in said)

    def test_each_sheets_notes_are_printed_under_it(self, sample_songs: Path) -> None:
        """When one sheet is the same and one differs, each should print its build's notes.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *SIX_LINES)
        build(sample_songs, song="Lorem", lyrics=True, congregation=True)
        target = sample_songs / "Lorem" / "Lorem - lyrics (congregation sheet).docx"
        lines = lines_of(target)
        lines[4] = replace(lines[4], runs=(Run("Lorem mutatum est hic", 14),))
        rewrite_first_paragraph(target, lines)

        # Act
        code, said = build(sample_songs, song="Lorem", lyrics=True, congregation=True)

        # Assert
        assert code == 1
        assert "  Lorem - lyrics.docx: the same as the existing file; left alone" in said
        assert sum("road map" in line for line in said) == 2  # the note under each sheet

    def test_a_lock_beside_a_missing_target_stops_the_run(self, sample_songs: Path) -> None:
        """When a lock file sits beside a target to be written, run_build should stop.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        lock = sample_songs / SONG / f".~lock.{KEYED}#"
        lock.write_text("x", encoding="utf-8")

        # Act
        code, said = build(sample_songs, keys=("G",))

        # Assert
        assert code == 1
        assert any(lock.name in line for line in said)
        assert not any(f"{KEYED}: {KEYED}" in line for line in said)  # the name is said once
        assert lock.exists()
        assert not (sample_songs / SONG / KEYED).exists()

    def test_a_lock_for_another_chart_does_not_stop_it(self, sample_songs: Path) -> None:
        """When the lock belongs to another file, run_build should write.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        (sample_songs / SONG / f".~lock.{SONG} - #.docx#").write_text("x", encoding="utf-8")

        # Act
        code, _ = build(sample_songs, keys=("G",))

        # Assert
        assert code == 0

    def test_a_same_target_with_a_lock_or_read_only_is_left_alone(
        self, sample_songs: Path
    ) -> None:
        """When a target is the same, its lock or Read-only flag should not stop the run.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        (sample_songs / SONG / f".~lock.{KEYED}#").write_text("x", encoding="utf-8")
        target.chmod(stat.S_IREAD)

        try:
            # Act
            code, said = build(sample_songs, keys=("G",), overwrite=True)
        finally:
            target.chmod(stat.S_IREAD | stat.S_IWRITE)

        # Assert
        assert code == 0
        assert f"  {KEYED}: the same as the existing file; left alone" in said

    def test_overwrite_with_everything_the_same_makes_no_backup(self, sample_songs: Path) -> None:
        """When everything is the same, --overwrite should write and back up nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))

        # Act
        code, _ = build(sample_songs, keys=("G",), overwrite=True)

        # Assert
        assert code == 0
        assert not (sample_songs / SONG / "_backups").exists()

    def test_overwrite_prints_the_difference_then_backs_up_and_replaces(
        self, sample_songs: Path
    ) -> None:
        """When a chart differs, --overwrite should print how, back it up, then replace it.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        edited = target.read_bytes()

        # Act
        code, said = build(sample_songs, keys=("G",), overwrite=True)

        # Assert
        assert code == 0
        backups = list((sample_songs / SONG / "_backups").iterdir())
        assert len(backups) == 1 and backups[0].read_bytes() == edited
        assert target.read_bytes() != edited
        difference = next(i for i, line in enumerate(said) if "differs from this build" in line)
        replaced = next(
            i for i, line in enumerate(said) if "replaced; the old file is in _backups as" in line
        )
        assert difference < replaced
        assert not any("--as" in line for line in said)

    def test_overwrite_a_read_only_target_stops_before_any_write(self, sample_songs: Path) -> None:
        """When a differing target is Read-only, --overwrite should stop with nothing written.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        target.chmod(stat.S_IREAD)
        before = folder_state(sample_songs)

        try:
            # Act
            code, said = build(sample_songs, keys=("G",), numbers=True, overwrite=True)
        finally:
            target.chmod(stat.S_IREAD | stat.S_IWRITE)

        # Assert
        assert code == 1
        assert said[-1] == "nothing was written"
        assert folder_state(sample_songs) == before

    def test_overwrite_with_backups_a_file_stops(self, sample_songs: Path) -> None:
        """When _backups is a file, --overwrite should stop; the chart's bytes unchanged.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        (sample_songs / SONG / "_backups").write_bytes(b"")
        before = target.read_bytes()

        # Act
        code, _ = build(sample_songs, keys=("G",), overwrite=True)

        # Assert
        assert code == 1
        assert target.read_bytes() == before
        assert not list((sample_songs / SONG).glob("*.tmp*"))

    def test_overwrite_with_a_lock_beside_the_chart_makes_no_backup(
        self, sample_songs: Path
    ) -> None:
        """When a lock sits beside a differing chart, --overwrite should refuse as without it.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        (sample_songs / SONG / f".~lock.{KEYED}#").write_text("x", encoding="utf-8")
        before = target.read_bytes()

        # Act
        code, _ = build(sample_songs, keys=("G",), overwrite=True)

        # Assert
        assert code == 1
        assert target.read_bytes() == before
        assert not (sample_songs / SONG / "_backups").exists()

    def test_a_write_that_fails_says_what_was_written(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the second write fails, run_build should name what was and was not written.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        real = files.write_new
        calls: list[Path] = []

        def failing(target: Path, data: bytes) -> None:
            calls.append(target)
            if len(calls) == 2:
                raise files.WriteError(f"could not write {target.name}: disk full")
            real(target, data)

        monkeypatch.setattr(files, "write_new", failing)

        # Act
        code, said = build(sample_songs, keys=("G",), numbers=True)

        # Assert
        assert code == 1
        assert f"already written in this run: {KEYED}" in said
        assert f"not written: {SONG} - #.docx" in said

    def test_a_file_changed_since_it_was_judged_is_not_replaced(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the target changes after it was judged, run_build should not replace it.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        real = build_module.judge

        def judge_then_edit(planned: Planned, *, overwrite: bool, draw: object) -> object:
            judged = real(planned, overwrite=overwrite, draw=draw)  # type: ignore[arg-type]
            planned.target.write_bytes(b"saved by someone else meanwhile")
            return judged

        monkeypatch.setattr(build_module, "judge", judge_then_edit)

        # Act
        code, said = build(sample_songs, keys=("G",), overwrite=True)

        # Assert
        assert code == 1
        assert "already written in this run: none" in said
        assert target.read_bytes() == b"saved by someone else meanwhile"

    def test_a_target_that_became_the_same_is_left_alone(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the target becomes this build after it was judged, it should be left alone.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        real = build_module.judge

        def judge_then_match(planned: Planned, *, overwrite: bool, draw: object) -> object:
            judged = real(planned, overwrite=overwrite, draw=draw)  # type: ignore[arg-type]
            planned.target.write_bytes(planned.data)
            return judged

        monkeypatch.setattr(build_module, "judge", judge_then_match)

        # Act
        code, said = build(sample_songs, keys=("G",), overwrite=True)

        # Assert
        assert code == 0
        assert f"  {KEYED}: the same as the existing file; left alone" in said
        assert not (sample_songs / SONG / "_backups").exists()


class TestJudge:
    """Tests of :func:`songsheets.commands.build.judge`."""

    def test_a_missing_target_is_missing(self, sample_songs: Path) -> None:
        """When the target does not exist, judge should call it missing.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        sheet = plan_one(sample_songs, keys=("G",))

        # Act
        judged = judge(sheet, overwrite=False, draw=fake_draw)

        # Assert
        assert judged.state is State.MISSING

    def test_a_lock_beside_a_missing_target_blocks_it(self, sample_songs: Path) -> None:
        """When a lock sits beside a missing target, judge should block it with the reason.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        (sample_songs / SONG / f".~lock.{KEYED}#").write_text("x", encoding="utf-8")
        sheet = plan_one(sample_songs, keys=("G",))

        # Act
        judged = judge(sheet, overwrite=False, draw=fake_draw)

        # Assert
        assert judged.state is State.BLOCKED
        assert judged.reason is not None

    def test_the_same_bytes_are_the_same(self, sample_songs: Path) -> None:
        """When the existing file is this build, judge should call it the same.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        sheet = plan_one(sample_songs, keys=("G",))

        # Act
        judged = judge(sheet, overwrite=False, draw=never_drawn)

        # Assert
        assert judged.state is State.SAME
        assert judged.difference is None

    def test_a_differing_file_is_different_and_proposes_a_name(self, sample_songs: Path) -> None:
        """When the existing file differs, judge should keep its bytes and propose a name.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        sheet = plan_one(sample_songs, keys=("G",))

        # Act
        judged = judge(sheet, overwrite=False, draw=fake_draw)

        # Assert
        assert judged.state is State.DIFFERENT
        assert judged.difference is not None
        assert judged.existing == target.read_bytes()
        assert judged.proposed is not None
        assert judged.proposed.name == f"{SONG} - G (new).docx"

    def test_overwrite_proposes_no_name(self, sample_songs: Path) -> None:
        """When --overwrite is given, judge should not ask for a (new) name.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        last_chord_moved(sample_songs / SONG / KEYED, sample_songs / SONG / KEYED)
        sheet = plan_one(sample_songs, keys=("G",))

        # Act
        judged = judge(sheet, overwrite=True, draw=fake_draw)

        # Assert
        assert judged.state is State.DIFFERENT
        assert judged.proposed is None

    def test_overwrite_with_a_lock_or_read_only_target_is_blocked(
        self, sample_songs: Path
    ) -> None:
        """When a differing target has a lock or is Read-only, --overwrite should block it.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        build(sample_songs, keys=("G",), numbers=True)
        for name in (KEYED, f"{SONG} - #.docx"):
            last_chord_moved(sample_songs / SONG / name, sample_songs / SONG / name)
        (sample_songs / SONG / f".~lock.{KEYED}#").write_text("x", encoding="utf-8")
        numbers = sample_songs / SONG / f"{SONG} - #.docx"
        numbers.chmod(stat.S_IREAD)

        try:
            # Act
            locked = judge(plan_one(sample_songs, keys=("G",)), overwrite=True, draw=fake_draw)
            read_only = judge(plan_one(sample_songs, numbers=True), overwrite=True, draw=fake_draw)
        finally:
            numbers.chmod(stat.S_IREAD | stat.S_IWRITE)

        # Assert
        assert (locked.state, read_only.state) == (State.BLOCKED, State.BLOCKED)
        assert locked.reason is not None and read_only.reason is not None

    def test_a_target_that_cannot_be_read_stops(self, sample_songs: Path) -> None:
        """When the target is a folder, judge should stop and say it cannot be read.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        (sample_songs / SONG / KEYED).mkdir()
        sheet = plan_one(sample_songs, keys=("G",))

        # Act & Assert
        with pytest.raises(CommandError, match="cannot be read"):
            judge(sheet, overwrite=False, draw=fake_draw)

    def test_a_file_over_the_size_limit_is_not_read(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the target is larger than the limit, judge should refuse it before reading.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        monkeypatch.setattr(build_module, "MAX_FILE_BYTES", 10)
        (sample_songs / SONG / KEYED).write_bytes(b"x" * 11)
        sheet = plan_one(sample_songs, keys=("G",))

        # Act & Assert
        with pytest.raises(CommandError, match="larger than 10 bytes.*to write this build"):
            judge(sheet, overwrite=False, draw=never_drawn)

    def test_a_footer_is_refused_before_anything_is_drawn(self, sample_songs: Path) -> None:
        """When the existing chart has a footer, judge should refuse it without drawing.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        with_footer(sample_songs / SONG / KEYED)
        sheet = plan_one(sample_songs, keys=("G",))

        # Act & Assert
        with pytest.raises(CommandError, match="page footer cannot be compared yet; to write"):
            judge(sheet, overwrite=False, draw=never_drawn)

    def test_a_drawing_that_fails_says_to_repair_libreoffice(self, sample_songs: Path) -> None:
        """When LibreOffice or Ghostscript fails, judge should say so and change nothing.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        last_chord_moved(sample_songs / SONG / KEYED, sample_songs / SONG / KEYED)
        sheet = plan_one(sample_songs, keys=("G",))
        before = folder_state(sample_songs)

        # Act & Assert
        with pytest.raises(CommandError, match="LibreOffice and Ghostscript"):
            judge(sheet, overwrite=False, draw=render_fails)
        assert folder_state(sample_songs) == before

    def test_no_free_new_name_stops(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When no (new N) name is free, judge should stop and say to tidy the copies.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        last_chord_moved(sample_songs / SONG / KEYED, sample_songs / SONG / KEYED)
        sheet = plan_one(sample_songs, keys=("G",))

        def no_name(target: Path) -> NoReturn:
            raise files.FileSafetyError(f"{target.name}: no free (new N) name")

        monkeypatch.setattr(files, "proposed_name", no_name)

        # Act & Assert
        with pytest.raises(CommandError, match=r"tidy the \(new\) copies"):
            judge(sheet, overwrite=False, draw=fake_draw)


class TestCommandLine:
    """``sheets build`` through :func:`songsheets.cli.main`."""

    def test_build_is_registered_right_after_check(self) -> None:
        """When the commands are listed, build should come right after check.

        Function under test: :data:`songsheets.cli.COMMANDS`
        """
        # Arrange
        names = [command.name for command in cli.COMMANDS]

        # Act & Assert
        assert names.index("build") == names.index("check") + 1

    def test_the_command_runs_and_refuses_large_print(
        self,
        sample_songs: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When run from the command line, build should write, and refuse --large-print.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.setenv(SONGS_ENV, str(sample_songs))
        monkeypatch.setattr("songsheets.commands.build.Drawings", _NoDrawings)

        # Act
        written = cli.main(["build", SONG, "--key", "G", "--lyrics"])
        refused = cli.main(["build", SONG, "--key", "G", "--large-print"])

        # Assert
        assert written == 0
        assert refused == 1
        error = capsys.readouterr().err
        assert "sheets build: --large-print: large print is not built yet" in error
        assert (sample_songs / SONG / KEYED).is_file()

    def test_options_are_refused_before_the_songs_folder_is_read(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the options are wrong and no Songs folder is set, the options should be named.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.delenv(SONGS_ENV, raising=False)

        # Act
        code = cli.main(["build", SONG, "--large-print"])

        # Assert
        assert code == 1
        assert "--large-print" in capsys.readouterr().err

    def test_skip_and_key_are_split_at_commas(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When --skip and --key hold commas, each part should be one name or key.

        Empty parts are dropped from both, so ``--key G,`` is one key.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.setenv(SONGS_ENV, str(sample_songs))
        monkeypatch.setattr("songsheets.commands.build.Drawings", _NoDrawings)

        # Act
        code = cli.main(["build", SONG, "--key", "G,", "--skip", "Verse 2, Verse 3,"])

        # Assert
        assert code == 0
        assert (sample_songs / SONG / f"{SONG} - G (no verse 2, no verse 3).docx").is_file()

    def test_an_empty_key_is_refused(
        self,
        sample_songs: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When --key is empty, build should ask for a key.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.setenv(SONGS_ENV, str(sample_songs))

        # Act
        code = cli.main(["build", SONG, "--key", ""])

        # Assert
        assert code == 1
        assert "sheets build: --key: give a key" in capsys.readouterr().err
```

In `tests/build_tree.py` add the stand-in for LibreOffice (only these tests use it). Its
imports join the file's existing ones (`Sequence` from `collections.abc`; `read_docx` from
`songsheets.docx_io`; `Page` from `songsheets.render`; `drawn` from `tests.compare_helpers`),
and the module docstring becomes "A Lorem Songs folder for the `sheets build` tests, and a
stand-in for LibreOffice.":

```python
def fake_draw(path: Path) -> Sequence[Page]:
    """Draw a Word file where the font widths put each character, without LibreOffice."""
    return drawn(read_docx(path))
```

(The tests' `last_chord_nudged` assumes line `CHORD_LINE + 2` of the built keyed chart is
the second chord line, whose one run ends in a chord; if the printed difference names no
move of 3.3 pt, read what the run prints and adjust only that assertion.)

- [x] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/unit/test_command_build_write.py -q`
Expected: ERROR (ImportError), `State`, `judge` and `run_build` are not importable.

- [x] **Step 3: Implement**

Replace the import block of `commands/build.py` (Task 7's, with what this task adds) with:

```python
import argparse
import enum
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from songsheets import files, profile
from songsheets.chordpro import ChordProError, Section, Song, read_file
from songsheets.commands import Command, CommandError
from songsheets.commands.drawings import Drawings
from songsheets.commands.sheet_names import SheetKind, folder_sheets, name_start, sheet_name
from songsheets.compare import (
    CompareError,
    Row,
    chart_rows,
    compare_rows,
    format_difference,
    refuse_footer,
    text_rows,
)
from songsheets.compose import (
    ComposeError,
    FolderChart,
    chart_keys,
    congregation_lyrics,
    has_chords,
    has_words,
    keyed_chart,
    numbers_chart,
    slide_lyrics,
    source_keys,
)
from songsheets.docx_io import MAX_FILE_BYTES, Document, DocxError, from_bytes, to_bytes
from songsheets.importers import SongImportError, import_file
from songsheets.render import Page, RenderError
from songsheets.render.process import work_folder
from songsheets.service.songs import SongLookupError, find_song_folder, song_source
```

and append:

```python
_MAX_DIFFERENCES = 12
"""How many lines of one sheet's difference are printed before the rest are counted."""

_LEGEND = "added: in your file only; removed: in this build only"
_FORMAT_ONLY = "the words and chords are the same; the formatting differs"
_CHART_CHANGED = "the line changed; any chords on it were not compared"
_LYRICS_CHANGED = "the line changed"


class State(enum.Enum):
    """How a target stands against what is already there (spec section 2)."""

    MISSING = "missing"
    SAME = "the same"
    DIFFERENT = "different"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class Difference:
    """How an existing sheet differs from this build: a summary and the detail lines."""

    summary: str
    lines: tuple[str, ...]
    legend: bool


@dataclass(frozen=True)
class Judged:
    """A planned sheet and its state; ``existing`` holds the bytes judged, for a replace."""

    planned: Planned
    state: State
    difference: Difference | None = None
    existing: bytes | None = None
    proposed: files.ProposedName | None = None
    reason: str | None = None


def _copy(folder: Path, name: str, data: bytes) -> Path:
    """Write ``data`` as ``folder/name``, making ``folder``; return the path."""
    folder.mkdir()
    path = folder / name
    path.write_bytes(data)
    return path


def _rows(
    planned: Planned,
    existing: Document,
    existing_bytes: bytes,
    draw: Callable[[Path], Sequence[Page]],
) -> tuple[tuple[Row, ...], tuple[Row, ...], str]:
    """Return the build's rows, the existing file's rows, and what a changed line is called.

    Raises:
        CompareError: the existing chart has a page footer (refused before anything is drawn,
            so a missing LibreOffice is not reported for a file that cannot be compared), or
            the rows cannot be made.

    """
    target = planned.target
    if not planned.kind.is_chart:
        return text_rows(planned.document), text_rows(existing), _LYRICS_CHANGED
    refuse_footer(existing, str(target))
    with work_folder(quiet_removal=True) as folder:
        old = _copy(folder / "existing", target.name, existing_bytes)
        new = _copy(folder / "build", target.name, planned.data)
        existing_rows = chart_rows(existing, draw(old), str(target))
        built_rows = chart_rows(planned.document, draw(new), f"this build of {target.name}")
    return built_rows, existing_rows, _CHART_CHANGED


def _difference(
    planned: Planned, existing_bytes: bytes, draw: Callable[[Path], Sequence[Page]]
) -> Difference | None:
    """Return how the existing file differs from this build, or None when it is the same.

    The line ``smaller moves not listed; --all lists them`` is left out: this command has
    no ``--all`` (spec section 2.2).

    Raises:
        CompareError: the file is not a Word file, or cannot be compared.
        RenderError: LibreOffice or Ghostscript failed.
        OSError: the work folder could not be used.

    """
    target = planned.target
    try:
        existing = from_bytes(existing_bytes, str(target), tab_text=" ")
    except DocxError as error:
        raise CompareError(str(error)) from error
    built_rows, existing_rows, changed = _rows(planned, existing, existing_bytes, draw)
    comparison = compare_rows(built_rows, existing_rows)
    if not comparison.same:
        lines = tuple(
            line.strip() for line in comparison.notes(changed=changed) if "not listed" not in line
        )
        legend = bool(
            comparison.added
            or comparison.removed
            or comparison.lines_added
            or comparison.lines_removed
        )
        return Difference(comparison.summary(), lines, legend)
    formats = format_difference(existing, planned.document)
    return Difference(_FORMAT_ONLY, formats, False) if formats else None


def _lock_reason(target: Path) -> str | None:
    """Return the message for a lock file beside ``target``, or None.

    Raises:
        CommandError: the folder cannot be listed for lock files.

    """
    try:
        lock = files.find_lock(target)
    except OSError as error:
        raise CommandError(
            f"{target.parent}: could not look for lock files: {error.strerror or error}; "
            "clear the cause and run again"
        ) from error
    return files.lock_message(lock) if lock is not None else None


def _proposed(target: Path) -> files.ProposedName:
    """Return the ``(new)`` name to propose for ``target``.

    Raises:
        CommandError: no free name, or the folder cannot be listed.

    """
    try:
        return files.proposed_name(target)
    except files.FileSafetyError as error:
        raise CommandError(f"{error}; tidy the (new) copies and run again") from error
    except OSError as error:
        raise CommandError(
            f"{target.parent}: could not look for a free name: {error.strerror or error}"
        ) from error


def _read_existing(target: Path) -> bytes | None:
    """Return the bytes of ``target``, or None when it does not exist.

    A file over ``MAX_FILE_BYTES`` is refused from its size, before it is read.

    Raises:
        CompareError: the file is larger than ``MAX_FILE_BYTES``.
        CommandError: the file exists and cannot be read.

    """
    try:
        if not target.exists():
            return None
        if target.stat().st_size > MAX_FILE_BYTES:
            raise CompareError(
                f"{target}: the file is larger than {MAX_FILE_BYTES} bytes, so it was not read"
            )
        return target.read_bytes()
    except OSError as error:
        raise CommandError(
            f"{target}: cannot be read: {error.strerror or error}; clear the cause and run again"
        ) from error


def judge(
    planned: Planned, *, overwrite: bool, draw: Callable[[Path], Sequence[Page]]
) -> Judged:
    """Judge one target against the file already there (spec section 2).

    A missing target with a lock beside it is blocked. A target that is the same is never
    blocked. A different one is blocked under ``overwrite`` by a lock or by
    ``files.refusal`` (Read-only, ``_backups`` a file).

    Every message is the library's own, printed as it is (each already starts with the
    file's name), then what to do next.

    Raises:
        CommandError: the target cannot be read or compared, LibreOffice failed, no
            ``(new)`` name is free, or its folder cannot be listed.

    """
    target = planned.target
    try:
        existing = _read_existing(target)
        if existing is None:
            reason = _lock_reason(target)
            return Judged(planned, State.BLOCKED if reason else State.MISSING, reason=reason)
        if existing == planned.data:
            return Judged(planned, State.SAME)
        difference = _difference(planned, existing, draw)
    except CompareError as error:
        raise CommandError(
            f'{error}; to write this build beside it: --as "{_proposed(target).name}"'
        ) from error
    except RenderError as error:
        raise CommandError(
            f"{target.name}: could not be drawn to compare it: {error}. Install or repair "
            "LibreOffice and Ghostscript and run again, or write this build beside it with --as"
        ) from error
    except OSError as error:
        raise CommandError(
            f"{target.name}: could not compare it: {error.strerror or error}"
        ) from error
    if difference is None:
        return Judged(planned, State.SAME)
    if overwrite:
        reason = _lock_reason(target) or files.refusal(target)
        state = State.BLOCKED if reason else State.DIFFERENT
        return Judged(planned, state, difference, existing, None, reason)
    return Judged(planned, State.DIFFERENT, difference, existing, _proposed(target))


def _detail(judged: Judged, overwrite: bool) -> list[str]:
    """Return the lines under a sheet that differs: notes, legend, capped detail, --as."""
    difference = judged.difference
    if difference is None:
        return []
    shown = [f"    {line}" for line in difference.lines[:_MAX_DIFFERENCES]]
    more = len(difference.lines) - len(shown)
    if more > 0:
        shown.append(f"    and {more} more")
    if difference.legend:
        shown.insert(0, f"    {_LEGEND}")
    if not overwrite and judged.proposed is not None:
        shown.append(f'    to write this build beside it: --as "{judged.proposed.name}"')
        if judged.proposed.warning:
            shown.append(f"    {judged.proposed.warning}")
    return shown


def _status(judged: Judged) -> str:
    """Return a judged sheet's line before anything is written."""
    name = judged.planned.target.name
    if judged.state is State.SAME:
        return f"  {name}: the same as the existing file; left alone"
    if judged.state is State.MISSING:
        return f"  {name}: not written, since the run stopped"
    differs = (
        f"the existing file differs from this build: {judged.difference.summary}"
        if judged.difference is not None
        else ""
    )
    if judged.state is State.BLOCKED:
        # the reason (a lock or refusal message) already starts with the file's name
        return f"  {judged.reason}" + (f"; {differs}" if differs else "")
    return f"  {name}: {differs}"


def _notes(planned: Planned) -> list[str]:
    """Return the build's notes, indented under its sheet's line."""
    return [f"    {note}" for note in planned.notes]


def _write(judged: Judged) -> tuple[str, bool]:
    """Write or replace one sheet; return its line and whether the file was written.

    Raises:
        files.FileSafetyError: a lock appeared, the file changed since it was judged, or the
            write failed.
        OSError: the disk refused.

    """
    planned = judged.planned
    name = planned.target.name
    left_alone = f"  {name}: the same as the existing file; left alone"
    if judged.state is State.SAME:
        return left_alone, False
    if judged.state is State.MISSING:
        files.write_new(planned.target, planned.data)
        return f"  {name}: written", True
    backup = files.replace_with_backup(planned.target, planned.data, expected=judged.existing)
    if backup is None:  # the file became this build since it was judged
        return left_alone, False
    return f"  {name}: replaced; the old file is in _backups as {backup.name}", True


def run_build(
    request: Request,
    songs_root: Path,
    *,
    echo: Callable[[str], None],
    draw: Callable[[Path], Sequence[Page]],
) -> int:
    """Build the sheets asked for and write those that are missing or may be replaced.

    Prints to ``echo``: with no sheet flag, the listing; otherwise the folder, then one block
    per sheet. Returns 0 when every sheet was written or was the same, 1 when the run stopped
    (then ``nothing was written`` is the last line) or a write failed.

    Raises:
        CommandError: an option, the song, its source or a build is refused, or a target
            cannot be read or compared; nothing is written.

    """
    check_options(request)
    found = find(request, songs_root)
    if not request.kinds:
        for line in listing(found):
            echo(line)
        return 0
    folder = found.source.parent
    echo(f"{folder.relative_to(songs_root).as_posix()}/")
    planned = plan_sheets(found, request, echo=echo)
    judged = [judge(sheet, overwrite=request.overwrite, draw=draw) for sheet in planned]
    stopped = any(
        item.state is State.BLOCKED
        or (item.state is State.DIFFERENT and not request.overwrite)
        for item in judged
    )
    if stopped:
        for item in judged:
            echo(_status(item))
            for line in (*_notes(item.planned), *_detail(item, request.overwrite)):
                echo(line)
        echo("nothing was written")
        return 1
    written: list[str] = []
    for position, item in enumerate(judged):
        if item.state is State.DIFFERENT:
            echo(_status(item))
            for line in _detail(item, request.overwrite):
                echo(line)
        try:
            line, wrote = _write(item)
        except (files.FileSafetyError, OSError) as error:
            echo(f"  {item.planned.target.name}: stopped here: {error}")
            echo(f"already written in this run: {', '.join(written) or 'none'}")
            rest = [
                later.planned.target.name
                for later in judged[position:]
                if later.state is not State.SAME
            ]
            echo(f"not written: {', '.join(rest)}")
            return 1
        if wrote:
            written.append(item.planned.target.name)
        echo(line)
        for note in _notes(item.planned):
            echo(note)
    return 0


def _parts(text: str) -> tuple[str, ...]:
    """Split an option's comma-separated value into its parts.

    Spaces around each part and empty parts are dropped, for ``--key`` and ``--skip`` alike:
    ``G,`` is one key, and ``""`` is none (``check_options`` then asks for a key).
    """
    return tuple(part.strip() for part in text.split(",") if part.strip())


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the build command's arguments to its parser."""
    parser.add_argument("song", metavar="<song>", help="the song folder's name, any letter case")
    parser.add_argument(
        "--arrangement", metavar="<name>", help="build the arrangement of this name"
    )
    parser.add_argument(
        "--key",
        type=_parts,
        metavar="<key>[,<key>]",
        help="a keyed chart in this key, or two for a song that changes key",
    )
    parser.add_argument("--numbers", action="store_true", help="the numbers chart")
    parser.add_argument("--lyrics", action="store_true", help="the slide lyrics sheet")
    parser.add_argument(
        "--congregation", action="store_true", help="the congregation lyrics sheet"
    )
    parser.add_argument("--large-print", action="store_true", help="large print (not built yet)")
    parser.add_argument(
        "--skip",
        type=_parts,
        default=(),
        metavar="<section>[,<section>]",
        help="leave these sections out, as Chorus#2 for the second Chorus",
    )
    parser.add_argument(
        "--as",
        dest="as_name",
        metavar="<file name>",
        help="write the one sheet asked for under this new name",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace a sheet that differs from this build, after copying it into _backups",
    )


def _run(args: argparse.Namespace) -> int:
    """Check the options, find the Songs folder, and run the build with one LibreOffice profile."""
    request = Request(
        song=args.song,
        arrangement=args.arrangement,
        keys=args.key,
        numbers=args.numbers,
        lyrics=args.lyrics,
        congregation=args.congregation,
        large_print=args.large_print,
        skip=args.skip,
        as_name=args.as_name,
        overwrite=args.overwrite,
    )
    # Options are refused before the Songs folder is read (spec section 1); run_build checks
    # them again for a caller that does not come through here.
    check_options(request)
    try:
        root = profile.songs_root()
    except ValueError as error:
        raise CommandError(str(error)) from error
    drawings = Drawings()
    try:
        return run_build(request, root, echo=print, draw=lambda path: drawings.draw(path).pages)
    finally:
        drawings.close()


COMMAND = Command(
    name="build",
    summary="write a song's chord charts and lyrics sheets from its song source",
    description=(
        "Write the sheets asked for next to the song's source: a keyed chart (--key G, or "
        "--key G,A for a song that changes key), the numbers chart (--numbers), the slide "
        "lyrics sheet (--lyrics) and the congregation lyrics sheet (--congregation). With no "
        "sheet asked for, it lists those the source can build. A sheet already there that "
        "is the same is left alone; one that differs stops the run, says how it differs and "
        "proposes a (new) name for --as, unless --overwrite is given, which copies it into "
        "_backups and replaces it. Nothing is written unless every sheet can be."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
```

In `cli.py`, import `build` from `songsheets.commands` and put `build.COMMAND` right after
`check.COMMAND` in `COMMANDS`.

The tests' `last_chord_moved` helper asserts that line 5 of the built keyed chart ends
`G/B   C` and rewrites only the first paragraph; the `1 chord moved` the tests look for is
`Comparison.summary()`'s own wording.

- [x] **Step 4: Run the tests to see them pass**

Run: `uv run pytest tests/unit/test_command_build.py tests/unit/test_command_build_write.py tests/unit/test_command_check.py -q`
Then: `uv run ruff format src tests && uv run ruff check src tests && uv run mypy && uv run lint-imports`
Expected: PASS, no lint error.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/commands/build.py src/songsheets/cli.py tests/build_tree.py tests/unit/test_command_build_write.py
```

```bash
git commit -m "feat(build): judge, print and write each sheet; add sheets build"
```

> **As built (`058eb74`):** diverged — in the overwrite Read-only test the numbers chart is made different by a title size change, not last_chord_moved (that helper fits only the keyed chart); one match is a raw string (RUF043); reason: the brief's premise did not hold for the numbers chart.

---

### Task 9: Rendered acceptance: real comparisons and every chord on its own syllable

**Files:**

- Create: `tests/integration/test_command_build_rendered.py`
- Modify, only if Step 1 finds a small cause (Step 2): the one module in `src/songsheets/compose/`
  (metrics) or `src/songsheets/docx_io.py` that holds it, and its unit test file

**Interfaces:**

- Depends on Tasks 5 and 8 (and the `sample_songs` fixture of Task 7).
- Consumes: `run_build`, `Request` (Task 8), `Drawings` (Task 5), `compare.chart_rows`,
  `RowKind`, `profile.ALLOWANCE`, `compose.keyed_chart`, `numbers_chart`, `chordpro.read`,
  `render.libreoffice_profile`, `render.convert`, `render.characters`.

- [x] **Step 1: Find why 12 chords of the sample sit 0.81 to 0.97 pt left of their syllable**

The plan review measured the sample source built and drawn (HEAD 60f41a3, LibreOffice): of the
91 chords of the keyed chart, ten sit 0.81 to 0.97 pt left of the syllable they belong
over (lines 7, 9, 11, 17, 37, 47, 49, 53, 55 and 67); of the numbers chart, two do (lines 35
and 47). `built.notes` is `()` for both, so the build's own metrics did not flag them. Parent
spec 12.4 says every chord is within 0.8 pt of its own syllable, so this must be settled
before Task 10 documents it.

Use `superpowers:systematic-debugging`. Write a scratch script in the session's scratchpad
folder (never in the repository, never committed) that builds both charts of
`tests/fixtures/lorem_sample_source.cho` (set `SONGSHEETS_CCLI_LICENSE` to the Lorem number
for the run), draws each as the test below does, and, for each missed line, prints per
letter of its lyric where `compose`'s metrics place it (read `compose/chordline.py` for the
width call that positions a chord) next to where LibreOffice drew it (`Row.letters`), and the
difference. Then decide which pattern it is:

- the difference grows with the letters before the chord (pair kerning, or a width table that
  is wrong for one font or size): look at whether `docx_io` writes the lyric runs with kerning
  on or off, and at the width the metrics use for the letters of the missed lines;
- the difference jumps at one character (a character the width table lacks, a space, `&`,
  `;`): fix the table entry;
- the difference is the same on every missed line (a rounding): find where it rounds.

If the cause is clear **and** the fix is small and confined to `compose` (metrics) or
`docx_io`, go to Step 2 (outcome A). Otherwise skip Step 2 and fill `DRAWN_MISSES` in Step 3
(outcome B).

- [x] **Step 2 (outcome A only): Fix the cause, with its unit test**

In the unit test file of the module you change, add a test that fails on the cause (for
example: a lyric run is written with kerning off; a width is rounded the way LibreOffice
does), see it fail, make the fix, and see it pass. Re-run the scratch script: expect zero
misses on both charts. Run the whole of `tests/unit/test_compose_*.py` and
`tests/unit/test_docx_io*.py` (and `tests/integration/test_compare_rendered.py`): a change
of metrics can move other tests' expectations; report each one you update and why.

- [x] **Step 3: Write the tests**

Create `tests/integration/test_command_build_rendered.py`:

```python
"""`sheets build` on files LibreOffice really draws (spec of 2026-12-20, sections 2 and 6)."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import pytest

from songsheets import chordpro, compose
from songsheets.chordpro import LineKind, Section, Song
from songsheets.commands.build import Request, run_build
from songsheets.commands.drawings import Drawings
from songsheets.compare import RowKind, chart_rows
from songsheets.docx_io import Document, from_bytes, to_bytes
from songsheets.profile import ALLOWANCE, CCLI_LICENSE_ENV
from songsheets.render import LibreOfficeProfile, Page, characters, convert, libreoffice_profile
from tests.build_tree import SONG
from tests.compare_helpers import last_chord_moved
from tests.compose_helpers import LICENSE
from tests.docx_helpers import FIXTURES

pytestmark = pytest.mark.xdist_group(name="render")

SOURCE = FIXTURES / "lorem_sample_source.cho"
KEYED = f"{SONG} - G.docx"
_REPEAT = re.compile(r"[xX][0-9]+")

DRAWN_MISSES: dict[tuple[str, str, str], int] = {}
"""Chords drawn more than ``ALLOWANCE`` from their syllable, each with its bound in
millipoints: ``(chart, row place, chord) -> bound``. Empty when every chord is within it."""

KEY_CHANGE = """{title: Lorem Mutatio}
{composer: Consectetur Adipiscing}
{copyright: 0000 Lorem Ipsum Publishing}
{meta: ccli 0000000}
{key: G}
{tempo: 64}
{x_roadmap: V1-C-C}

{start_of_verse: Verse 1}
[G]Lorem ipsum dolor [C]sit amet
[D]Consectetur [G]adipiscing elit
{end_of_verse}

{start_of_chorus}
[C]Dolor [D]sit amet [Em]lorem
[C]Ut enim [D]ad minim [G]veniam
{end_of_chorus}

{key: A}
{start_of_chorus}
[D]Dolor [E]sit amet [F#m]lorem
[D]Ut enim [E]ad minim [A]veniam
{end_of_chorus}
"""
"""A song that changes key; the header lines keep the build free of notes."""


@pytest.fixture(autouse=True)
def license_number(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the CCLI license variable to the Lorem number."""
    monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)


@pytest.fixture(scope="module")
def shared() -> Iterator[LibreOfficeProfile]:
    """One warm LibreOffice profile for the module."""
    with libreoffice_profile() as found:
        yield found


def draw_document(
    document: Document, folder: Path, profile: LibreOfficeProfile
) -> tuple[Document, tuple[Page, ...]]:
    """Write ``document``, read it back as a file is read, and draw it."""
    data = to_bytes(document)
    path = folder / "built.docx"
    path.write_bytes(data)
    pages = characters(convert(path, folder, "pdf", profile=profile))
    return from_bytes(data, "built.docx", tab_text=" "), pages


def letters_of(text: str) -> str:
    """Return ``text`` without its spaces: the letters a chart row is keyed by."""
    return "".join(text.split())


def own_syllable_misses(
    song: Song, document: Document, pages: tuple[Page, ...]
) -> list[tuple[str, str, int]]:
    """Return each chord drawn more than ``ALLOWANCE`` from its own syllable.

    Each result is ``(row place, chord, offset)``, the offset in millipoints. Every source
    lyric line with words is paired, in order and one to one, with a drawn row of the same
    letters; the first source line with no such row fails the test, naming it. Chord ``k``'s
    syllable is letter ``n``, the count of non-space characters before the chord in the lyric
    (from 0).

    Source side: the line's trailing ``|`` and spaces are dropped first, as ``compose`` does,
    so a chord after the last word is not counted, and annotation marks are left out. Drawn
    side: ``|``, repeat counts and ``word n`` marks are left out. A cue over the words
    (``[*cresc.]`` inside a lyric) would be counted on the drawn side only and fail the count
    of a row, not pass silently; none of the tested sources has one.
    """
    rows = [row for row in chart_rows(document, pages, "built") if row.kind is RowKind.WORDS]
    misses: list[tuple[str, str, int]] = []
    position = 0
    lines = [line for item in song.body if isinstance(item, Section) for line in item.lines]
    for line in lines:
        if line.kind is not LineKind.LYRIC:
            continue
        lyric = line.lyric.rstrip(" |")
        letters = letters_of(lyric)
        if not letters:
            continue
        assert position < len(rows), f"no drawn row for the source line {letters[:12]}..."
        row = rows[position]
        assert row.key == letters, f"{row.place}: drawn {row.key[:12]}..., source {letters[:12]}..."
        position += 1
        wanted = [
            (mark.text, len(letters_of(lyric[: mark.index])))
            for mark in line.chords
            if not mark.annotation and len(letters_of(lyric[: mark.index])) < len(letters)
        ]
        if not wanted:
            continue
        first, last = row.letters[0] - ALLOWANCE, row.letters[-1] + ALLOWANCE
        marks = [
            mark
            for mark in row.marks
            if mark.name != "|"
            and not _REPEAT.fullmatch(mark.name)
            and not mark.name.startswith("word ")
            and first <= mark.left <= last
        ]
        found = f"{row.place}: {len(marks)} chords drawn, {len(wanted)} in the source"
        assert len(marks) == len(wanted), found
        for (name, letter), mark in zip(wanted, marks, strict=True):
            off = mark.left - row.letters[letter]
            if abs(off) > ALLOWANCE:
                misses.append((row.place, name, off))
    return misses


def worst_offsets(
    chart: str, misses: list[tuple[str, str, int]]
) -> dict[tuple[str, str, str], int]:
    """Return, for each ``(chart, place, chord)`` that missed, its largest offset."""
    worst: dict[tuple[str, str, str], int] = {}
    for place, name, off in misses:
        key = (chart, place, name)
        worst[key] = max(worst.get(key, 0), abs(off))
    return worst


class TestOwnSyllable:
    """Every chord of a built chart within 0.8 pt of its own syllable (parent 12.4)."""

    @pytest.mark.parametrize("chart", ["keyed", "numbers"])
    def test_the_sample_charts(
        self, tmp_path: Path, shared: LibreOfficeProfile, chart: str
    ) -> None:
        """When the sample source is built and drawn, every chord should sit on its syllable.

        The chords in ``DRAWN_MISSES`` are the known exceptions: exactly those miss, each
        within its bound. Rule under test: parent spec 12.4, "Rendered positions", and the
        samples row.
        """
        # Arrange
        song = chordpro.read_file(SOURCE)
        if chart == "keyed":
            built = compose.keyed_chart(song, ("G",))
        else:
            built = compose.numbers_chart(song)
        assert built.notes == ()  # no chord was reported as crowded, so none is left out

        # Act
        document, pages = draw_document(built.document, tmp_path, shared)
        found = worst_offsets(chart, own_syllable_misses(song, document, pages))

        # Assert
        pinned = {key: bound for key, bound in DRAWN_MISSES.items() if key[0] == chart}
        assert set(found) == set(pinned)
        assert all(found[key] <= pinned[key] for key in found)

    def test_the_key_change_chart(self, tmp_path: Path, shared: LibreOfficeProfile) -> None:
        """When a song changes key, both columns' chords should sit on their syllables.

        Rule under test: parent spec 12.4, the `build --key G,A` key-change row (D12).
        """
        # Arrange
        song = chordpro.read(KEY_CHANGE)
        built = compose.keyed_chart(song, ("G", "A"))
        assert built.notes == ()

        # Act
        document, pages = draw_document(built.document, tmp_path, shared)

        # Assert
        assert len(pages) == 1
        assert own_syllable_misses(song, document, pages) == []


class TestBuildAgainstDrawnFiles:
    """``run_build`` comparing charts as LibreOffice draws them."""

    def run(
        self,
        songs: Path,
        *,
        keys: tuple[str, ...] | None = None,
        as_name: str | None = None,
    ) -> tuple[int, list[str]]:
        """Run the build with real drawings; return the status and the lines printed."""
        said: list[str] = []
        drawings = Drawings()
        try:
            code = run_build(
                Request(song=SONG, keys=keys, as_name=as_name),
                songs,
                echo=said.append,
                draw=lambda path: drawings.draw(path).pages,
            )
        finally:
            drawings.close()
        return code, said

    def test_same_moved_and_as(self, sample_songs: Path) -> None:
        """When rebuilt, a chart is the same; moved 3 pt, it differs; --as writes beside it.

        Rule under test: parent spec 12.4 rows for "the same", "one chord moved 3 pt by
        hand" and "the same build again with --as".
        """
        # Arrange
        assert self.run(sample_songs, keys=("G",))[0] == 0
        target = sample_songs / SONG / KEYED

        # Act
        same = self.run(sample_songs, keys=("G",))
        last_chord_moved(target, target)
        moved_bytes = target.read_bytes()
        moved = self.run(sample_songs, keys=("G",))
        bytes_after_moved = target.read_bytes()
        beside = self.run(sample_songs, keys=("G",), as_name=f"{SONG} - G (new).docx")

        # Assert
        assert same[0] == 0
        assert f"  {KEYED}: the same as the existing file; left alone" in same[1]
        assert moved[0] == 1 and any("1 chord moved" in line for line in moved[1])
        assert bytes_after_moved == moved_bytes
        assert beside[0] == 0 and (sample_songs / SONG / f"{SONG} - G (new).docx").is_file()
        assert target.read_bytes() == moved_bytes

    def test_a_template_sample_is_compared_without_error(self, sample_songs: Path) -> None:
        """When the existing chart is the hand-made sample, the comparison should work.

        Rule under test: parent spec 12.4, "the existing chart was made before the toolkit".
        The rebuild differs from the sample (the existing integration test pins that).
        """
        # Arrange
        target = sample_songs / SONG / KEYED
        target.write_bytes((FIXTURES / "lorem-sample-keyed.docx").read_bytes())
        before = target.read_bytes()

        # Act
        code, _ = self.run(sample_songs, keys=("G",))

        # Assert
        assert code == 1
        assert target.read_bytes() == before
```

Outcome B only: replace the empty `DRAWN_MISSES` with what Step 1 measured (the values
below are the plan review's measurement; the bound is the measured offset rounded up to the
next 50 millipoints; re-measure and use your own numbers if they differ), keep its docstring,
and name it in the task report as a follow-up (the 0.8 pt guarantee is not met on these 12
chords of the sample):

```python
DRAWN_MISSES: dict[tuple[str, str, str], int] = {
    ("keyed", "line 7 (Lorem ipsum)", "C"): 1000,
    ("keyed", "line 9 (Consectetur adipiscing)", "G"): 1000,
    ("keyed", "line 11 (Sed do)", "G/B"): 950,
    ("keyed", "line 17 (Aliqua enim)", "B"): 850,
    ("keyed", "line 37 (Consectetur adipiscing)", "G"): 1000,
    ("keyed", "line 47 (Cupidatat non)", "G"): 850,
    ("keyed", "line 49 (In culpa)", "G"): 850,
    ("keyed", "line 53 (Deserunt mollit)", "G/B"): 900,
    ("keyed", "line 55 (Consectetur adipiscing)", "G"): 1000,
    ("keyed", "line 67 (Totam rem)", "G"): 900,
    ("numbers", "line 35 (Duis aute)", "G/B"): 950,
    ("numbers", "line 47 (Cupidatat non)", "Am"): 950,
}
```

Deviation from spec section 6, recorded here and in the Divergence index: the spec leaves out
crowded chords (the ones `notes` lists) and says so; these tests assert `notes == ()` for
both sources instead, because neither source builds a placement note, so no chord is left
out. If a later source does, the test's `own_syllable_misses` must skip the listed chords.

- [x] **Step 4: Run them**

Run: `uv run pytest tests/integration/test_command_build_rendered.py -q`
Then: `uv run ruff format src tests && uv run ruff check src tests && uv run mypy && uv run lint-imports`
Expected: PASS: outcome A with `DRAWN_MISSES` empty, outcome B with the dict above. A miss
beyond its bound, or a new miss, is a real finding: report it with the line and distance and
do not loosen the allowance. If the key-change source does not build (a `ComposeError`),
change only the Lorem words or chords of `KEY_CHANGE`, keeping its header lines, one verse,
one chorus in G and one chorus after `{key: A}`.

- [x] **Step 5: Commit**

```bash
git add tests/integration/test_command_build_rendered.py
```

(and, for outcome A, the module and unit test files Step 2 changed.)

```bash
git commit -m "test(build): check built charts on the drawn page"
```

> **As built (`3a017fb`):** diverged — outcome B: 12 drawn misses pinned in DRAWN_MISSES, keyed by chart, place, chord and its place on the line (10 keyed, 2 numbers; cause: LibreOffice draws each chord-line space about 11-16 mpt narrower than the font advance, adding up across a line; the metrics' per-mille rounding accounts for only 2 mpt). An internal placement target of 500 mpt reaches zero misses but changes the rules document's 2.3 item 4a behavior (whole spaces within 0.8 pt taken as they are), so it is left to the user as a follow-up; reason: controller ruling, the rules document is the user's (D15).

---

### Task 10: Documentation: README, parent spec, this spec

**Files:**

- Modify: `README.md`
- Modify: `docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md`
- Modify: `docs/superpowers/specs/2026-12-20-sheets-build-design.md` (status)

**Depends on Task 9:** it writes down what Task 9 found about the sample's chords (a fix, or
the pinned exceptions with a follow-up), so run it after Task 9.

- [x] **Step 1: README**

- Status table, row "2–10": add `sheets build` (step 2) to "Built as commands", and say the
  congregation sheet's chorus is now regular type.
- "The commands still planned are `sheets import`, `build`, `meta` and `catalog`" becomes
  "... `sheets import`, `meta` and `catalog`".
- "Commands built so far" table, a row after `sheets check`:

  `| sheets build <song> [--arrangement <name>] [--key G[,A]] [--numbers] [--lyrics] [--congregation] [--large-print] [--skip <sections>] [--as <file name>] [--overwrite] | Writes the sheets asked for next to the song's source, named from the folder's own sheets (\`<start> - G.docx\`, \`- #\`, \`- lyrics\`, \`- lyrics (congregation sheet)\`, with notes such as \`(blues, no bridge)\`). With no sheet asked for, lists those the source can build. A sheet already there is compared with the new build (a chart as LibreOffice draws it; a difference of format counts): the same is left alone; a different one stops the run, prints how it differs (12 lines at most) and proposes a \`(new)\` name for \`--as\`, unless \`--overwrite\` is given, which backs it up into \`_backups\` and replaces it. Nothing is written unless every sheet can be. \`--large-print\` is refused until large print is built. Needs \`SONGSHEETS_SONGS\`. Exit status 0 when everything was written or the same, 1 when it stopped |`

  (write it as one table row, with the backticks plain.)
- Under "Rules the toolkit keeps" nothing changes.
- Add a sentence under "How it works", **Build**: "A congregation lyrics sheet sets its
  chorus in regular type, as the rules document says since 2026-12-10; a lyrics sheet's
  file name may carry any note but `large print`."

- [x] **Step 2: Parent spec**

Make each change of this spec's section 8, in the parent spec's own words and style:

- Status line (line 3): `sheets build` built (2026-12-20).
- Section 14, in these edits: set "Last updated" to 2026-12-20. In the "Built and merged"
  paragraph, add `sheets build` and say which commands run: check `git log` and the
  `commands/` folder for whether `sheets service` and `sheets hymnal-index` are merged (the
  plan was written against a checkout that has them); if they are, drop "Built on the
  `sheets service` branch, not yet merged" and "four commands run", and list the fifth,
  `sheets build <song> [--arrangement <name>] [--key G[,A]] [--numbers] [--lyrics]
  [--congregation] [--large-print] [--skip <sections>] [--as <file name>] [--overwrite]`. Under "What to do
  next", items 2 and 3 are done, so the list starts at `sheets meta`, then `sheets import` and
  the `song-chart` skill, then `fit` and large print; if Task 9 ended in outcome B (pinned
  misses), add a first item: "Fix the 0.81 to 0.97 pt leftward drift of 12 chords of the
  sample charts that `sheets build`'s rendered test pins (`DRAWN_MISSES`), found 2026-12-20".
  Replace the intro "Found on 2026-12-10. Each needs an answer or a plan before the piece that
  depends on it, except the two marked settled:" with "Settled since:", keep the two remaining
  bullets (the Songs folder; combined files are compared), and delete the bullet about the
  bold chorus, saying where it went: "The congregation lyrics sheet's chorus is no longer
  bold: done by the `sheets build` plan (2026-12-20 spec, section 5)."
- Child-plans comment (line 7): add `2026-12-20-song-sheets-build.md`.
- Key terms, "Congregation lyrics sheet": "Words only, every section once, the chorus in
  regular type like a verse, for the congregation to read from (rules document 3.2)."
- 4.1: in the "Congregation lyrics sheet" row replace only `choruses bold` with `the chorus in
  regular type` (the row also says "in the order each is first sung in the road map"; keep
  all of that); in the Chorus row say "bold on the slide lyrics sheet only".
- 4.2 module table: add a `compare` row (or extend `check`'s Job if the table has no such row)
  saying `compare` also finds a difference of format (`format_difference`) and refuses a file
  with a page footer before anything is drawn (`refuse_footer`).
- 4.3: in the `build` row replace only `choruses bold` (in the `--congregation` clause) with
  `the chorus in regular type`, and add "`--large-print` is refused until large print is
  built (build step 7)"; add no other sentence about the chorus. In the opening of 4.3 add:
  "`sheets build` lives in `songsheets.commands.build`, with the drawing helper it shares with
  `check` in `songsheets.commands.drawings`; commands are registered in `cli.COMMANDS`."
  In "When the file already exists": after the comparison sentence add "A difference of
  format alone (a size, bold, the page setup) counts too (2026-12-20 spec, section 4)."
  Replace the paragraph that starts "A lyrics sheet is compared the same way, by its lines.
  First `build` works out which kind ..." with: "A lyrics sheet is compared the same
  way, by its lines, whatever its kind: a probe of the real sheets on 2026-12-20 found no
  content rule that tells an old congregation sheet from a slide sheet (2026-12-20 spec,
  decision B3), so `build` does not guess; the difference is printed, at most 12 lines, and a
  `(new)` name proposed. The importer still names the kind it found, by repeat markers and
  block length, and finds a chorus only by bold (decision B11 there). Where a folder has more
  than one slide sheet (`PPT lyrics` and `- lyrics`), the most recently saved is used; the
  other lyrics files are listed by `sheets catalog` in its report (section 4.5), not by
  `build`." (Section 4.5 gives that listing to the catalog conversion; no task of this plan
  builds a list.) In "Names for new files", add: "The first part comes from the most recently
  saved chart or lyrics sheet in the folder, split at its last ` - `."
- 9, D7: add a closing sentence "(2026-12-20: `build` no longer tells the kinds apart by
  content; see the 2026-12-20 spec, decision B3.)"
- 11: the rows "`sheets build`, ..." and "The congregation sheet's chorus is no longer
  bold ..." get the plan `2026-12-20-song-sheets-build.md` and state "Built". The "Next"
  paragraph moves on to `sheets meta` and `sheets import`.
- 12.3: row "Road map `V1-C-V2` on a source whose chorus is labeled `Refrain`" says bold on
  the slide lyrics sheet only; row "Source written `Verse 1`, `Verse 2`, `Chorus`,
  `Bridge` ... built with `--congregation`" expects the chorus in regular type; add a row:
  "A congregation sheet with no bold block and a block over 6 lines; the old one with a bold
  chorus (fixture `-bold`) | the first imports as verses with the note `no chorus found ...`
  (a sheet of short blocks is read as a slide sheet first and gets no note, decision B11);
  the second finds its chorus".
- 12.4: row "Lorem Ipsum lyrics samples rebuilt" names the fixtures (the congregation
  fixture now has a regular chorus) as the oracle; row "`build --congregation` on the Lorem
  Ipsum source" drops "choruses bold" and names the fixture, not the Template sample; row
  "`build --lyrics` in a folder where `<Song> - lyrics.docx` is an old congregation sheet"
  now expects: "the old file is not written over; it is compared by its lines (difference
  printed, at most 12 lines, `(new)` proposed); its bytes are unchanged (decision B3 of the
  2026-12-20 spec)"; rows with `--large-print` (the last case of the "folder with no chart"
  row, the `--large-print --key G` row, and the large print cases of the variant-notes
  rows) add "(waits for build step 7; refused until then)"; the samples row adds "Decided
  2026-12-20 (decision B2): not placed differently; the exception stays." and what Task 9
  found, written from its outcome: outcome A, "A fix in `<module>` (2026-12-20) puts every
  chord of the rebuilt samples within 0.8 pt of its syllable on the rendered page, checked by
  `tests/integration/test_command_build_rendered.py`"; outcome B, "Known exception, found
  2026-12-20: 12 chords of the rebuilt samples (10 of the keyed chart, 2 of the numbers
  chart) sit 0.81 to 0.97 pt left of their syllable on the rendered page; the test pins
  them (`DRAWN_MISSES`) and holds every other chord to 0.8 pt; follow-up: <the cause Task 9
  found, or 'cause not found'>". Say "within 0.8 pt" for all chords only in outcome A; in
  outcome B never claim it.
- 13: the `Refrain` row: "bold on the slide lyrics sheet only".

This spec's section 2.2 (the legend placed before the detail lines, and the `smaller moves
not listed` line left out) is changed separately by the spec's owner; this task does not
edit it.

- [x] **Step 3: This spec**

Set the status line to: **Status:** implemented 2026-12-20 via `2026-12-20-song-sheets-build.md`.

Then read section 2.2: it should put the legend before the detail lines and leave the
`smaller moves not listed` line out, as this plan builds it. It is changed separately; do
not edit it here, but tell the user in the task report if it still says otherwise.

- [x] **Step 4: Check**

Run: `uv run pytest tests/unit/test_hymnal_precedence_documented.py tests/unit/test_profile_rules_document.py -q` and `uv run pre-commit run markdownlint-cli2 --files README.md docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md docs/superpowers/specs/2026-12-20-sheets-build-design.md`
Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add README.md docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md docs/superpowers/specs/2026-12-20-sheets-build-design.md
```

```bash
git commit -m "docs: record sheets build and the congregation chorus change"
```

> **As built (`fa76f42`):** diverged — the parent spec section 14 also lists sheets service and hymnal-index as merged, and its songs_root sentence says build uses it; reason: both are in this checkout.

---

## After the last task

- Run the full gate, each line of `.claude/gate.json` (format, lint, import rules, mypy, the
  three test lines).
- Local installation check (spec section 9): copy one real song folder from the Songs
  folder into a scratch Songs tree in the session's scratchpad (never write into the real
  folder), point `SONGSHEETS_SONGS` at the scratch tree for that one command, run
  `uv run sheets build "<song>" --key <its key> --numbers --lyrics`, then `uv run sheets
  check` on each written sheet. Report the output's shape (statuses, notes, rule breaks),
  never song words.
- Hand the user the Template sample change (section 5): their
  `Lorem Ipsum Sample - lyrics (congregation sheet).docx` still has a bold chorus.

## Spec coverage

| Spec section | Task |
|---|---|
| 1 Order of checks, options, listing | 7, 8 |
| 1 Building, `folder_charts`, folder scan | 6, 7 |
| 1 Names, name start (B7) | 6, 7 |
| 1 New public functions | 2 (`strip_notes`), 3, 4 (`format_difference`, `refuse_footer`), 5, 6, 7, 8 |
| 1 `--key`/`--skip` parts, one key-count rule | 3 (`_check_key_count`), 7 (`check_options`), 8 (`_parts`) |
| 2 Judging, blocked states, error table | 8 |
| 2.1 Same / different, reference the build | 8 |
| 2.2 Printing (legend first; no "smaller moves" line) | 8 |
| 3 Writing, partial-write message, no record (B6) | 8 |
| 4 Format check | 4 |
| 5 Congregation chorus, fixtures, importer note (B11), `check` | 1 |
| 6 Own syllable, key change, B2 | 9 |
| 7 B10 lyrics names | 2 (and 6, which writes them) |
| 7 B9 drawings | 5 |
| 8 Parent spec, README | 10 (after 9) |
| 9 Testing | 1 to 9 |

## Plan-time departures from the spec

Written with the plan; the generated Divergence index below records only as-built departures.

- The own-syllable test asserts `notes == ()` for its sources instead of listing crowded
  chords and leaving them out (spec section 6): the tested sources build with no placement
  note, so no chord is left out, and the plan does not change the notes to name their line
  (spec section 6 allowed that change only "if they do not today" and if needed). A later
  source with crowded chords needs the test to skip the chords `notes` lists. The assertion
  carries a message naming spec section 6, and spec section 6 now says the same.
- Task 9 pins any chord of the sample it cannot make sit within 0.8 pt (`DRAWN_MISSES`,
  outcome B), as the spec's samples row pinned the numbers sample's two chords; the follow-up
  is named in the task report and in parent 12.4.
- Spec section 2.2 is changed to legend first, and to drop the `smaller moves not listed`
  line, by the spec's owner at the same time as this plan; the plan builds that.
- `_check_key_count` makes the one-or-two-keys message `compose`'s alone; `check_options`
  repeats only its command-line wording, so the command refuses before reading the Songs
  folder.

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 4 | `9c2ae49` | a test's match pattern became a raw string with an escaped dot; reason: ruff RUF043. |
| 5 | `a88c663` | the drawing test stand-ins (Draws, fake_draw, the draws fixture) live once in tests/drawing_helpers.py, registered through tests/unit/conftest.py, instead of being copied into tests/unit/test_command_drawings.py; reason: task review finding (duplication), fix round 1. |
| 7 | `fe09880` | the sample_songs fixture is defined in tests/build_tree.py and imported by tests/unit/conftest.py and a new tests/integration/conftest.py, not put in tests/conftest.py; reason: tests/fitness/test_fail_closed.py copies tests/conftest.py into a bare folder, where the import would fail. The check_options acceptance test calls it bare (mypy func-returns-value). |
| 8 | `058eb74` | in the overwrite Read-only test the numbers chart is made different by a title size change, not last_chord_moved (that helper fits only the keyed chart); one match is a raw string (RUF043); reason: the brief's premise did not hold for the numbers chart. |
| 9 | `3a017fb` | outcome B: 12 drawn misses pinned in DRAWN_MISSES, keyed by chart, place, chord and its place on the line (10 keyed, 2 numbers; cause: LibreOffice draws each chord-line space about 11-16 mpt narrower than the font advance, adding up across a line; the metrics' per-mille rounding accounts for only 2 mpt). An internal placement target of 500 mpt reaches zero misses but changes the rules document's 2.3 item 4a behavior (whole spaces within 0.8 pt taken as they are), so it is left to the user as a follow-up; reason: controller ruling, the rules document is the user's (D15). |
| 10 | `fa76f42` | the parent spec section 14 also lists sheets service and hymnal-index as merged, and its songs_root sentence says build uses it; reason: both are in this checkout. |

## Resume State

- Last completed task: Task 10: Documentation: README, parent spec, this spec
- Commit SHA: 8d71882
- Checkboxes: 53/53 ticked
- Next task: none (plan complete)
- Known-failing tests / caveats: Plan-end gate run by hand (no scripts/plan_end_gate.py): ruff, mypy, lint-imports clean; 4827 passed (not local), 190 fitness, 65 local. Task 9 outcome B: 12 drawn sample chords pinned in DRAWN_MISSES; follow-up for the user: an internal placement target of 0.5 pt would reach zero misses but changes rules 2.3 item 4a. Deferred minors are in the SDD ledger for /review-will. The Template congregation sample still has a bold chorus (user's file).
