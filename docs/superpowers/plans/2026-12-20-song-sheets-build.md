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
note, `compose` gains four small public functions, and `compare` gains `format_difference`.
The drawing helper of `sheets check` moves to `commands/drawings.py` so both commands share
it.

**Tech Stack:** Python 3.12, uv, pytest (with xdist groups and testmon), ruff, mypy,
import-linter; LibreOffice and Ghostscript for the render tests.

**Spec:** `docs/superpowers/specs/2026-12-20-sheets-build-design.md` (this plan's design;
section numbers below are its sections unless "parent" is said). Parent spec:
`docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md`.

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
  `# Act`, `# Assert` comments.
- Every test run in this plan names its test files (no `--no-testmon`); the full gate runs
  once at the end (`.claude/gate.json`).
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
| `src/songsheets/check.py` | modify | lyrics names take any note but `large print` (B10) |
| `src/songsheets/compose/chart.py`, `compose/sections.py`, `compose/__init__.py` | modify | `source_keys`, `chart_keys`, `has_words`; export `has_chords` |
| `src/songsheets/compare.py` | modify | `format_difference` |
| `src/songsheets/commands/drawings.py` | create | `Drawn`, `draw_file`, `Drawings`, `PAGES_DPI` moved from `commands/check.py` |
| `src/songsheets/commands/check.py` | modify | imports the moved names |
| `src/songsheets/commands/sheet_names.py` | create | `SheetKind`, the folder scan, the name start, sheet names |
| `src/songsheets/commands/build.py` | create | the command: options, lookup, listing, building, judging, printing, writing |
| `src/songsheets/cli.py` | modify | registers `build` after `check` |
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
- Modify: `tests/unit/test_importers.py` (the congregation sample test near line 205, the parametrized list near line 229)
- Test: `tests/unit/test_importers_lyrics_sheet.py`

**Interfaces:**

- Produces: `congregation_order(...)` returns blocks all with `bold=False`;
  `importers.lyrics_sheet.NO_CHORUS_NOTE: str`; fixture `lorem-sample-congregation-bold.docx`.

- [ ] **Step 1: Keep the old fixture under its new name**

```bash
cp tests/fixtures/lorem-sample-congregation.docx tests/fixtures/lorem-sample-congregation-bold.docx
```

- [ ] **Step 2: Write the failing tests**

In `tests/unit/test_compose_roadmap.py`, in the `congregation_order` test that asserts
`[block.bold for block in blocks] == [False, True, False, False]`, change the assertion
and the docstring's expectation:

```python
        assert [block.bold for block in blocks] == [False, False, False, False]
```

In `tests/unit/test_compose_lyrics.py`, rename
`test_each_section_once_choruses_bold_no_markers` to
`test_each_section_once_no_bold_chorus_no_markers`, change the docstring to
`When a source is built for the congregation, each section should print once, the chorus
in regular type.`, and change `assert lines[6].runs[0].bold` to:

```python
        assert not any(run.bold for line in lines[3:] for run in line.runs)
```

In `tests/unit/test_importers.py`, in the congregation sample test (the one asserting
`labels(result) == ["Verse 1", "Chorus", "Verse 2", "Verse 3"]`), rename it
`test_an_old_congregation_sample_with_a_bold_chorus_gives_one_block_per_section` and change
only the fixture it copies to `"lorem-sample-congregation-bold.docx"`. Add after it:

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
```

(import `NO_CHORUS_NOTE` from `songsheets.importers.lyrics_sheet` and `SectionKind` from
`songsheets.chordpro` if the file does not already). The existing
`test_a_congregation_sheet_has_no_road_map` has a bold block and keeps its two notes.

- [ ] **Step 3: Run the tests to see them fail**

Run: `uv run pytest tests/unit/test_compose_roadmap.py tests/unit/test_compose_lyrics.py tests/unit/test_importers.py tests/unit/test_importers_lyrics_sheet.py -q`
Expected: FAIL: the bold assertions, `NO_CHORUS_NOTE` not importable, the new labels test.

- [ ] **Step 4: Implement**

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
`congregation_lyrics` docstring's "choruses bold" to "the chorus in regular type like every
other section (rules 3.2 rule 2)".

In `importers/lyrics_sheet.py`, add a module constant near the top:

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

- [ ] **Step 5: Replace the fixture with its chorus unbolded**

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
uv run python -c "from songsheets.docx_io import read_docx; d=read_docx('tests/fixtures/lorem-sample-congregation.docx'); ls=[l for p in d.paragraphs for l in p.lines]; print(sum(1 for l in ls[1:] if any(r.bold for r in l.runs if r.text.strip())))"
```

Expected: `0`.

- [ ] **Step 6: Run the tests to see them pass**

Run: `uv run pytest tests/unit/test_compose_roadmap.py tests/unit/test_compose_lyrics.py tests/unit/test_importers.py tests/unit/test_importers_lyrics_sheet.py tests/unit/test_compose_samples.py tests/unit/test_check.py tests/unit/test_command_check_against.py tests/fitness/test_fixtures_lorem_only.py -q`
Expected: PASS. `test_compose_samples.py::TestCongregationLyrics` now compares the build with
the unbolded fixture. If a `test_check.py` or `test_command_check_against.py` test that
copies the `congregation` sample now fails because it relied on a bold chorus, point it at
`copy_sample(..., "congregation-bold")` and say so in the task report.

- [ ] **Step 7: Commit**

```bash
git add src/songsheets/compose/roadmap.py src/songsheets/compose/lyrics.py src/songsheets/importers/lyrics_sheet.py tests/fixtures/lorem-sample-congregation.docx tests/fixtures/lorem-sample-congregation-bold.docx tests/unit/test_compose_roadmap.py tests/unit/test_compose_lyrics.py tests/unit/test_importers.py tests/unit/test_importers_lyrics_sheet.py
```

```bash
git commit -m "feat(compose): set the congregation sheet's chorus in regular type" -m "Rules document 3.2 rule 2 (2026-12-10). The importer now says when a congregation sheet has no bold block to read as a chorus; the old fixture is kept as -bold."
```

---

### Task 2: A lyrics sheet's name may carry any note but large print

**Files:**

- Modify: `src/songsheets/check.py:91-110` (`_LYRICS_NOTES`, `_check_lyrics_notes`) and the `kind_from_name` docstring
- Test: `tests/unit/test_check.py`

**Interfaces:**

- Produces: `check.kind_from_name` accepts `- lyrics (<any notes>).docx` except
  `large print`; `congregation sheet` among the notes still gives `CONGREGATION_LYRICS`.

- [ ] **Step 1: Write the failing test**

Add to `tests/unit/test_check.py`, in the class that tests `kind_from_name`:

```python
    @pytest.mark.parametrize(
        ("name", "sheet"),
        [
            ("Lorem - lyrics (blues, no chorus 2).docx", Sheet.SLIDE_LYRICS),
            ("Lorem - lyrics (new).docx", Sheet.SLIDE_LYRICS),
            ("Lorem - lyrics (new 2).docx", Sheet.SLIDE_LYRICS),
            ("Lorem - lyrics (congregation sheet, blues, no bridge).docx", Sheet.CONGREGATION_LYRICS),
            ("Lorem - lyrics (congregation sheet) (new).docx", Sheet.CONGREGATION_LYRICS),
        ],
    )
    def test_a_lyrics_name_takes_any_note_but_large_print(self, name: str, sheet: Sheet) -> None:
        """When a lyrics name carries notes other than large print, kind_from_name should read it.

        Function under test: :func:`songsheets.check.kind_from_name`
        """
        # Arrange & Act
        kind = kind_from_name(name)

        # Assert
        assert kind.sheet is sheet

    def test_a_lyrics_name_with_large_print_is_still_refused(self) -> None:
        """When a lyrics name says large print, kind_from_name should refuse it.

        Function under test: :func:`songsheets.check.kind_from_name`
        """
        # Arrange, Act & Assert
        with pytest.raises(CheckError, match="large print is for charts only"):
            kind_from_name("Lorem - lyrics (large print).docx")
```

(import `Sheet`, `CheckError`, `kind_from_name` from `songsheets.check` if not already.)

- [ ] **Step 2: Run it to see it fail**

Run: `uv run pytest tests/unit/test_check.py -q -k "any_note_but_large_print or still_refused"`
Expected: the first cases FAIL with "is not a note a lyrics sheet's name may carry".

- [ ] **Step 3: Implement**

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

In `kind_from_name`'s docstring, replace "(a lyrics name takes only the notes
``congregation sheet`` and ``no bridge``, and never ``large print``)" with "(a lyrics name
takes any note but ``large print``)".

- [ ] **Step 4: Run the tests to see them pass**

Run: `uv run pytest tests/unit/test_check.py tests/unit/test_command_check.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/check.py tests/unit/test_check.py
```

```bash
git commit -m "feat(check): let a lyrics sheet's name carry any note but large print" -m "Names sheets build writes or proposes (arrangement, no <section>, new) must read back."
```

---

### Task 3: `compose.source_keys`, `chart_keys`, `has_chords`, `has_words`

**Files:**

- Modify: `src/songsheets/compose/chart.py` (after `keyed_chart`)
- Modify: `src/songsheets/compose/sections.py` (after `has_chords`)
- Modify: `src/songsheets/compose/__init__.py` (imports, `__all__`, docstring)
- Test: `tests/unit/test_compose_chart.py`, `tests/unit/test_compose_sections.py`

**Interfaces:**

- Produces:
  - `compose.source_keys(song: Song) -> tuple[str, ...]`, raises `ComposeError`
  - `compose.chart_keys(song: Song, keys: tuple[str, ...] | None) -> tuple[str, ...]`, raises `ComposeError`
  - `compose.has_chords(song: Song) -> bool` (existing, now exported)
  - `compose.has_words(song: Song) -> bool`

- [ ] **Step 1: Write the failing tests**

Add to `tests/unit/test_compose_chart.py`:

```python
class TestSourceKeys:
    """Tests of :func:`songsheets.compose.source_keys`."""

    def test_one_key_and_a_key_change(self) -> None:
        """When a source has a later {key}, source_keys should give both in order.

        Function under test: :func:`songsheets.compose.chart.source_keys`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}", "{key: D}",
            "{start_of_verse: Verse 1}", "[D]Lorem ipsum", "{end_of_verse}",
            "{key: E}",
            "{start_of_chorus}", "[E]Dolor sit", "{end_of_chorus}",
        )

        # Act
        keys = source_keys(song)

        # Assert
        assert keys == ("D", "E")

    @pytest.mark.parametrize(
        "head", [("{title: Lorem}",), ("{title: Lorem}", "{key: Bm}")], ids=["none", "minor"]
    )
    def test_no_key_or_a_minor_key_is_refused(self, head: tuple[str, ...]) -> None:
        """When a source has no {key} or a minor one, source_keys should stop.

        Function under test: :func:`songsheets.compose.chart.source_keys`
        """
        # Arrange
        song = song_of(*head, "{start_of_verse: Verse 1}", "[G]Lorem ipsum", "{end_of_verse}")

        # Act & Assert
        with pytest.raises(ComposeError):
            source_keys(song)


class TestChartKeys:
    """Tests of :func:`songsheets.compose.chart_keys`."""

    SOURCE = (
        "{title: Lorem}", "{key: D}",
        "{start_of_verse: Verse 1}", "[D]Lorem ipsum", "{end_of_verse}",
        "{key: E}",
        "{start_of_chorus}", "[E]Dolor sit", "{end_of_chorus}",
    )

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
        song = song_of(*self.SOURCE)

        # Act
        built = chart_keys(song, keys)

        # Assert
        assert built == expected

    def test_two_keys_on_a_one_key_source_are_refused(self) -> None:
        """When two keys are asked of a one-key source, chart_keys should stop as keyed_chart does.

        Function under test: :func:`songsheets.compose.chart.chart_keys`
        """
        # Arrange
        song = song_of("{title: Lorem}", "{key: G}", "{start_of_verse: Verse 1}", "[G]Lorem", "{end_of_verse}")

        # Act & Assert
        with pytest.raises(ComposeError, match="two keys need"):
            chart_keys(song, ("G", "A"))
```

(import `source_keys`, `chart_keys` from `songsheets.compose` and `song_of` from
`tests.compose_helpers` if not already.)

Add to `tests/unit/test_compose_sections.py`:

```python
class TestHasWords:
    """Tests of :func:`songsheets.compose.has_words`."""

    @pytest.mark.parametrize(
        ("body", "expected"),
        [
            (("{start_of_verse: Verse 1}", "[G]Lorem ipsum", "{end_of_verse}"), True),
            (("{start_of_verse: Intro}", "[G] [C] | [D]", "{end_of_verse}"), False),
            (("{comment_italic: intro: [G] [C]}",), False),
        ],
        ids=["lyric", "chord-only", "note only"],
    )
    def test_words_are_lyric_lines_with_text(self, body: tuple[str, ...], expected: bool) -> None:
        """When a source has a lyric line with words, has_words should say so.

        Function under test: :func:`songsheets.compose.sections.has_words`
        """
        # Arrange
        song = song_of("{title: Lorem}", "{key: G}", *body)

        # Act & Assert
        assert has_words(song) is expected
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/unit/test_compose_chart.py tests/unit/test_compose_sections.py -q -k "SourceKeys or ChartKeys or HasWords"`
Expected: FAIL, the names are not importable.

- [ ] **Step 3: Implement**

In `compose/chart.py`, after `keyed_chart`:

```python
def source_keys(song: Song) -> tuple[str, ...]:
    """Return the song's ``{key}``, then each later ``{key}``, in order.

    Raises:
        ComposeError: no ``{key}``, a key that is not a major key, or a later ``{key}`` naming
            the key already in force.

    """
    return _source_keys(song)


def chart_keys(song: Song, keys: tuple[str, ...] | None) -> tuple[str, ...]:
    """Return the keys a keyed chart of ``song`` is built in, one per ``{key}``.

    ``None`` gives the source's own keys. One key moves every ``{key}`` by the same distance
    (``G`` on a source in D then E gives ``G, A``); two keys are used as given.

    Raises:
        ComposeError: as :func:`keyed_chart` for the same ``keys``.

    """
    found = _source_keys(song)
    if keys is None:
        return found
    if len(keys) not in (1, 2):
        raise ComposeError(
            f"--key {','.join(keys)}: give one key, or two for a song that changes key"
        )
    return tuple(key for key in _targets(found, keys) if key is not None)
```

In `compose/sections.py`, after `has_chords`:

```python
def has_words(song: Song) -> bool:
    """Whether any lyric line of the song holds words (a reading's text counts)."""
    lines = [
        line
        for item in song.body
        for line in (item.lines if isinstance(item, Section) else (item,))
    ]
    return any(line.kind is LineKind.LYRIC and line.lyric.strip() for line in lines)
```

In `compose/__init__.py`, import `chart_keys`, `source_keys` from `songsheets.compose.chart`
and `has_chords`, `has_words` from `songsheets.compose.sections` (with `section_names`), add
all four to `__all__` in alphabetical order, and add to the module docstring: "It also says
what a source can build: ``has_chords``, ``has_words``, ``source_keys`` and ``chart_keys``
(the keys a keyed chart is named after)."

- [ ] **Step 4: Run the tests to see them pass**

Run: `uv run pytest tests/unit/test_compose_chart.py tests/unit/test_compose_sections.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/compose/chart.py src/songsheets/compose/sections.py src/songsheets/compose/__init__.py tests/unit/test_compose_chart.py tests/unit/test_compose_sections.py
```

```bash
git commit -m "feat(compose): say which keys and sheets a song source gives"
```

---

### Task 4: `compare.format_difference`

**Files:**

- Modify: `src/songsheets/compare.py` (after `document_difference`)
- Test: `tests/unit/test_compare_documents.py`

**Interfaces:**

- Consumes: `check.numbered_lines(document) -> list[NumberedLine]` (`number`, `paragraph`,
  `line`), `check.Format(size, bold, italic, superscript).describe()`.
- Produces: `compare.format_difference(existing: Document, built: Document) -> tuple[str, ...]`.

- [ ] **Step 1: Write the failing tests**

Add to `tests/unit/test_compare_documents.py`:

```python
def _document(*lines: Line, page: PageSetup | None = None) -> Document:
    """Return a one-paragraph document holding ``lines``."""
    return Document((Paragraph(lines),), page or PageSetup())


TITLE = Line((Run("Lorem Ipsum", 14, bold=True),), 14, break_bold=True)
BLANK = Line((Run("", 7),), 7)
VERSE = Line((Run("Lorem ipsum dolor", 12),), 12)


class TestFormatDifference:
    """Tests of :func:`songsheets.compare.format_difference`."""

    def test_equal_documents_have_no_difference(self) -> None:
        """When two documents are equal, format_difference should find nothing.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        document = _document(TITLE, BLANK, VERSE)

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
        ],
        ids=["bold", "italic", "size", "font", "break size"],
    )
    def test_a_changed_line_is_named(self, changed: Line, expected: str) -> None:
        """When one line is set differently, format_difference should name it and both formats.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        existing = _document(TITLE, BLANK, changed)
        built = _document(TITLE, BLANK, VERSE)

        # Act & Assert
        assert format_difference(existing, built) == (expected,)

    def test_a_blank_line_is_described_by_its_break(self) -> None:
        """When a spacer's break differs, format_difference should call it a blank line.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        existing = _document(TITLE, Line((Run("", 6),), 6), VERSE)
        built = _document(TITLE, BLANK, VERSE)

        # Act & Assert
        assert format_difference(existing, built) == (
            "line 2: blank line (6 pt) in your file, blank line (7 pt) in this build",
        )

    def test_lines_split_differently_are_said_once(self) -> None:
        """When the two have different numbers of lines, format_difference should say so once.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        existing = _document(TITLE, BLANK, BLANK, VERSE)
        built = _document(TITLE, BLANK, VERSE)

        # Act & Assert
        assert format_difference(existing, built) == (
            "the lines are split differently (4 lines in your file, 3 in this build)",
        )

    def test_runs_split_differently_and_spaces_of_another_size_are_no_difference(self) -> None:
        """When only run splits or space sizes differ, format_difference should find nothing.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        existing = _document(
            Line((Run("G", 12, bold=True), Run("   ", 8, bold=True), Run("C", 12, bold=True)), 12),
            Line((Run("Lorem ", 12), Run("ipsum", 12)), 12),
        )
        built = _document(
            Line((Run("G", 12, bold=True), Run("  ", 12, bold=True), Run("C", 12, bold=True)), 12),
            Line((Run("Lorem ipsum", 12),), 12),
        )

        # Act & Assert
        assert format_difference(existing, built) == ()

    def test_paragraph_spacing_and_column_breaks(self) -> None:
        """When a paragraph's spacing or column break differs, format_difference should name it.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        built = Document(
            (Paragraph((TITLE,)), Paragraph((VERSE,), column_break_before=True)), PageSetup()
        )
        existing = Document(
            (Paragraph((TITLE,), spacing_after=160), Paragraph((VERSE,))), PageSetup()
        )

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
        built = _document(TITLE)
        existing = replace(
            _document(TITLE, page=PageSetup(margin_top=720)),
            footer=Footer(center=(Run("Lorem", 8),), page_number_size=None),
        )

        # Act & Assert
        assert format_difference(existing, built) == (
            "the page setup differs",
            "the page footer differs",
        )
```

Imports for the file (add those it lacks): `from dataclasses import replace`, `import
pytest`, `from songsheets.compare import format_difference`, `from songsheets.docx_io import
Document, Footer, Line, PageSetup, Paragraph, Run`. Before writing the footer case, read
`docx_io.Footer`'s fields (`docx_io.py:137`) and build a `Footer` with every required field.

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/unit/test_compare_documents.py -q -k FormatDifference`
Expected: FAIL, `format_difference` not importable.

- [ ] **Step 3: Implement**

In `compare.py`, import `Format` from `songsheets.check` (beside `numbered_lines`) and add
after `document_difference`:

```python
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
    """Name a line's format: ``bold 12 pt, break regular 12 pt`` or ``blank line (7 pt)``."""
    formats, size, bold, italic = found
    if not formats:
        return f"blank line ({size:g} pt)"
    named = [
        Format(run_size, run_bold, run_italic, superscript).describe()
        + ("" if font == "Arial" else f" in {font}")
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
        found.append("the page footer differs")
    return tuple(found)
```

- [ ] **Step 4: Run the tests to see them pass**

Run: `uv run pytest tests/unit/test_compare_documents.py tests/unit/test_compare.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/compare.py tests/unit/test_compare_documents.py
```

```bash
git commit -m "feat(compare): find a difference of format between two same-worded sheets"
```

---

### Task 5: Move the drawing helper to `commands/drawings.py`

**Files:**

- Create: `src/songsheets/commands/drawings.py`
- Modify: `src/songsheets/commands/check.py` (remove `PAGES_DPI`, `Drawn`, `draw_file`, `_Drawings`; import them)
- Modify: `tests/unit/test_command_check_against.py` (patch targets and names)

**Interfaces:**

- Produces: `songsheets.commands.drawings`: `PAGES_DPI = 100`, `Drawn(page_count, pages)`,
  `draw_file(docx, *, profile=None, images_to=None) -> Drawn`, `class Drawings` with
  `draw(docx, *, images_to=None) -> Drawn` and `close() -> None`.

- [ ] **Step 1: Point the tests at the new module (they then fail)**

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

Any other patch the `draw_file` tests make inside `check_command` (`render`,
`work_folder`) moves to `drawings_module` the same way.

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/unit/test_command_check_against.py -q`
Expected: FAIL, `songsheets.commands.drawings` does not exist.

- [ ] **Step 3: Move the code**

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
renamed `Drawings` (its docstring unchanged). In `commands/check.py`, delete those four and
add `from songsheets.commands.drawings import PAGES_DPI, Drawings, Drawn, draw_file` (keep
only names `check.py` still uses, so ruff's unused-import rule passes), and change every
`_Drawings` to `Drawings`. Remove imports `check.py` no longer uses (`contextlib`, possibly
`work_folder`, `logging` if `_log` is no longer used there).

- [ ] **Step 4: Run the tests to see them pass**

Run: `uv run pytest tests/unit/test_command_check_against.py tests/unit/test_command_check.py tests/unit/test_cli.py -q`
Then: `uv run ruff check src tests` and `uv run lint-imports`
Expected: PASS, no lint error.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/commands/drawings.py src/songsheets/commands/check.py tests/unit/test_command_check_against.py
```

```bash
git commit -m "refactor(commands): move the drawing helper out of check for build to share"
```

---

### Task 6: Sheet names: the folder scan, the name start and the variant notes

**Files:**

- Create: `src/songsheets/commands/sheet_names.py`
- Test: `tests/unit/test_command_build_names.py`

**Interfaces:**

- Consumes: `check.kind_from_name(name) -> Kind` (`Kind.is_chart`, `Kind.is_combined`),
  `check.CheckError`.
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

- [ ] **Step 1: Write the failing tests**

Create `tests/unit/test_command_build_names.py`:

```python
"""Tests of how `sheets build` names the sheets it writes (spec of 2026-12-20, section 1)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from songsheets.check import Sheet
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
        ("kind", "options", "expected"),
        [
            (SheetKind.KEYED, {"keys": ("G",)}, "Lorem - G.docx"),
            (SheetKind.KEYED, {"keys": ("G", "A")}, "Lorem - G,A.docx"),
            (SheetKind.NUMBERS, {}, "Lorem - #.docx"),
            (SheetKind.SLIDE, {}, "Lorem - lyrics.docx"),
            (SheetKind.CONGREGATION, {}, "Lorem - lyrics (congregation sheet).docx"),
            (SheetKind.KEYED, {"keys": ("G",), "arrangement": "blues"}, "Lorem - G (blues).docx"),
            (
                SheetKind.KEYED,
                {"keys": ("G",), "skip": ("Bridge", "Chorus#2")},
                "Lorem - G (no bridge, no chorus 2).docx",
            ),
            (
                SheetKind.KEYED,
                {"keys": ("G",), "arrangement": "blues", "skip": ("Bridge",)},
                "Lorem - G (blues, no bridge).docx",
            ),
            (SheetKind.SLIDE, {"skip": ("Bridge",)}, "Lorem - lyrics (no bridge).docx"),
            (
                SheetKind.CONGREGATION,
                {"arrangement": "blues", "skip": ("Bridge",)},
                "Lorem - lyrics (congregation sheet, blues, no bridge).docx",
            ),
        ],
    )
    def test_names_follow_the_rules_document(
        self, kind: SheetKind, options: dict[str, object], expected: str
    ) -> None:
        """When a sheet is named, sheet_name should give the house name and notes in order.

        Function under test: :func:`songsheets.commands.sheet_names.sheet_name`
        """
        # Arrange & Act
        name = sheet_name("Lorem", kind, **options)  # type: ignore[arg-type]

        # Assert
        assert name == expected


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
        # Arrange, Act & Assert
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
        ],
    )
    def test_the_part_before_the_last_dash(self, name: str, start: str) -> None:
        """When a sheet's name is read, start_of should give the part before its last dash.

        Function under test: :func:`songsheets.commands.sheet_names.start_of`
        """
        # Arrange, Act & Assert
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
        """When a version subfolder holds sheets, name_start should read them first.

        Function under test: :func:`songsheets.commands.sheet_names.name_start`
        """
        # Arrange
        song = tmp_path / "Lorem Ipsum"
        version = song / "Karen version"
        version.mkdir(parents=True)
        touch(song, "Lorem - G.docx", 100)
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

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/unit/test_command_build_names.py -q`
Expected: FAIL, the module does not exist.

- [ ] **Step 3: Implement**

Create `src/songsheets/commands/sheet_names.py`:

```python
"""The names `sheets build` gives the sheets it writes (parent spec 4.3, "Names for new files").

A name is ``<start> - <tail> (<notes>).docx``. The start comes from the newest sheet already
in the folder, else the song folder's name; the tail is fixed by the rules document; the
notes are, in order, ``congregation sheet``, the arrangement and the skipped sections.
"""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from pathlib import Path, PurePath

from songsheets.check import CheckError, Kind, kind_from_name

_WORD_OWNER_PREFIX = "~$"
_SHEET_SUFFIX = ".docx"
_TRAILING_NOTE = re.compile(r"\s*\(([^()]*)\)\s*$")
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
    passed over. Two saved in the same second: the later name in alphabetical order first
    (parent spec 4.3), so the order is the same on every run.

    Raises:
        OSError: the folder cannot be listed.

    """
    found: list[tuple[int, str, FolderSheet]] = []
    for path in folder.iterdir():
        if (
            path.name.startswith(_WORD_OWNER_PREFIX)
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
        found.append((int(path.stat().st_mtime), path.name, FolderSheet(path, kind)))
    found.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item[2] for item in found]


def start_of(name: str) -> str:
    """Return the part of a sheet's name before its last `` - ``, notes in parentheses removed."""
    stem = PurePath(name).stem
    while (match := _TRAILING_NOTE.search(stem)) is not None:
        stem = stem[: match.start()]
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
    parentheses, in the order congregation sheet, arrangement, skipped sections.
    """
    if kind is SheetKind.KEYED:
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

- [ ] **Step 4: Run the tests to see them pass**

Run: `uv run pytest tests/unit/test_command_build_names.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/commands/sheet_names.py tests/unit/test_command_build_names.py
```

```bash
git commit -m "feat(build): name new sheets from the folder's own"
```

---

### Task 7: `sheets build`: options, lookup, the listing and building

**Files:**

- Create: `src/songsheets/commands/build.py` (the first half: everything before judging)
- Test: `tests/unit/test_command_build.py`
- Create: `tests/build_tree.py` (test helpers shared by Tasks 7 to 9)

**Interfaces:**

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

- [ ] **Step 1: Write the shared test helpers**

Create `tests/build_tree.py`:

```python
"""A Lorem Songs folder for the `sheets build` tests, and a stand-in for LibreOffice."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from songsheets.docx_io import read_docx
from songsheets.render import Page
from tests.compare_helpers import drawn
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


def fake_draw(path: Path) -> Sequence[Page]:
    """Draw a Word file where the font widths put each character, without LibreOffice."""
    return drawn(read_docx(path))
```

- [ ] **Step 2: Write the failing tests**

Create `tests/unit/test_command_build.py`:

```python
"""Tests of `sheets build` up to judging: options, lookup, the listing and building."""

from __future__ import annotations

from pathlib import Path

import pytest

from songsheets.commands import CommandError
from songsheets.commands.build import Request, check_options, find, listing, plan_sheets
from songsheets.commands.sheet_names import SheetKind
from tests.build_tree import SONG, songs_with_sample, write_song

pytestmark = pytest.mark.usefixtures("lorem_license")


@pytest.fixture
def songs(tmp_path: Path) -> Path:
    """The Lorem Songs folder, ``Lorem Ipsum`` holding the sample source."""
    return songs_with_sample(tmp_path)


def planned(songs: Path, **options: object) -> list[tuple[SheetKind, str]]:
    """Plan a build of ``SONG`` and return each sheet's kind and file name."""
    request = Request(song=options.pop("song", SONG), **options)  # type: ignore[arg-type]
    said: list[str] = []
    sheets = plan_sheets(find(request, songs), request, echo=said.append)
    return [(sheet.kind, sheet.target.name) for sheet in sheets]


class TestCheckOptions:
    """Tests of :func:`songsheets.commands.build.check_options`."""

    @pytest.mark.parametrize(
        ("request_", "message"),
        [
            (Request(SONG, large_print=True, keys=("G",)), "--large-print: large print is not built yet"),
            (Request(SONG, keys=("G", "A", "B")), "--key G,A,B: give one key, or two"),
            (Request(SONG, keys=("G",), numbers=True, as_name="x.docx"), "--as: names one sheet"),
            (Request(SONG, as_name="x.docx"), "--as: names one sheet"),
            (Request(SONG, keys=("G",), as_name="x.docx", overwrite=True), "--as never replaces"),
        ],
        ids=["large print", "three keys", "as two", "as none", "as overwrite"],
    )
    def test_options_refused_before_anything_is_read(
        self, request_: Request, message: str
    ) -> None:
        """When the options cannot go together, check_options should stop and name them.

        Function under test: :func:`songsheets.commands.build.check_options`
        """
        # Arrange, Act & Assert
        with pytest.raises(CommandError, match=message):
            check_options(request_)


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
    def test_names_that_are_no_song(self, songs: Path, name: str, message: str) -> None:
        """When the name is no song folder, or two, find should stop and say so.

        Function under test: :func:`songsheets.commands.build.find`
        """
        # Arrange, Act & Assert
        with pytest.raises(CommandError, match=message):
            find(Request(name), songs)

    def test_a_folder_with_no_source(self, songs: Path) -> None:
        """When the song folder has no source, find should say to import one first.

        Function under test: :func:`songsheets.commands.build.find`
        """
        # Arrange
        (songs / "Lorem" / "Lorem.cho").unlink()

        # Act & Assert
        with pytest.raises(CommandError, match="no song source; import one first"):
            find(Request("Lorem"), songs)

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
    def test_the_song_folder_is_found(self, songs: Path, name: str, folder: str) -> None:
        """When a song is named in any letter case, find should give its folder's own source.

        Function under test: :func:`songsheets.commands.build.find`
        """
        # Arrange & Act
        found = find(Request(name), songs)

        # Assert
        assert found.song_folder.name == folder
        assert found.source == found.song_folder / f"{folder}.cho"

    def test_an_arrangement_is_found_by_its_directive(self, songs: Path) -> None:
        """When --arrangement is given, find should use the .cho that holds it, any name.

        Function under test: :func:`songsheets.commands.build.find`
        """
        # Arrange
        version = songs / "Dolor Sit" / "Lorem version"
        write_song(songs, "Dolor Sit/Lorem version", "{x_arrangement: blues}", "{key: G}", name="anything")

        # Act
        found = find(Request("Dolor Sit", arrangement="blues"), songs)

        # Assert
        assert found.source == version / "anything.cho"

    def test_an_arrangement_not_found_lists_those_found(self, songs: Path) -> None:
        """When no source holds the arrangement, find should list the ones found.

        Function under test: :func:`songsheets.commands.build.find`
        """
        # Arrange
        write_song(songs, "Dolor Sit", "{x_arrangement: blues}", name="Dolor Sit - blues")

        # Act & Assert
        with pytest.raises(CommandError, match="arrangements found: blues"):
            find(Request("Dolor Sit", arrangement="jazz"), songs)

    def test_a_source_that_cannot_be_read(self, songs: Path) -> None:
        """When the source is not valid ChordPro, find should stop naming it.

        Function under test: :func:`songsheets.commands.build.find`
        """
        # Arrange
        (songs / "Lorem" / "Lorem.cho").write_text("{start_of_verse}\n", encoding="utf-8")

        # Act & Assert
        with pytest.raises(CommandError, match=r"Lorem\.cho"):
            find(Request("Lorem"), songs)


class TestListing:
    """Tests of :func:`songsheets.commands.build.listing`."""

    def test_a_full_source(self, songs: Path) -> None:
        """When a source has chords and words, listing should name all four sheets.

        Function under test: :func:`songsheets.commands.build.listing`
        """
        # Arrange & Act
        lines = listing(find(Request(SONG), songs))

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
                    "{key: D}", "{start_of_verse: Verse 1}", "[D]Lorem", "{end_of_verse}",
                    "{key: E}", "{start_of_chorus}", "[E]Dolor", "{end_of_chorus}",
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
        self, songs: Path, body: tuple[str, ...], expected: list[str]
    ) -> None:
        """When a source lacks chords or words, listing should leave those sheets out.

        Function under test: :func:`songsheets.commands.build.listing`
        """
        # Arrange
        write_song(songs, "Lorem", *body)

        # Act
        lines = listing(find(Request("Lorem"), songs))

        # Assert
        assert lines[1:] == expected

    def test_a_minor_key_is_listed_as_not_buildable(self, songs: Path) -> None:
        """When the source's {key} is minor, listing should say the charts cannot be built.

        Function under test: :func:`songsheets.commands.build.listing`
        """
        # Arrange
        write_song(songs, "Lorem", "{key: Bm}", "{start_of_verse: Verse 1}", "[Bm]Lorem", "{end_of_verse}")

        # Act
        lines = listing(find(Request("Lorem"), songs))

        # Assert
        assert lines[1].startswith("  keyed chart: cannot be built: ")
        assert "D" in lines[1]
        assert lines[2].startswith("  numbers chart: cannot be built: ")


class TestPlanSheets:
    """Tests of :func:`songsheets.commands.build.plan_sheets`."""

    def test_every_sheet_with_its_name(self, songs: Path) -> None:
        """When every sheet is asked for, plan_sheets should build each under its name.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange, Act & Assert
        assert planned(songs, keys=("A",), numbers=True, lyrics=True, congregation=True) == [
            (SheetKind.KEYED, f"{SONG} - A.docx"),
            (SheetKind.NUMBERS, f"{SONG} - #.docx"),
            (SheetKind.SLIDE, f"{SONG} - lyrics.docx"),
            (SheetKind.CONGREGATION, f"{SONG} - lyrics (congregation sheet).docx"),
        ]

    def test_the_name_start_comes_from_the_folder(self, songs: Path) -> None:
        """When the folder's charts start with a shorter name, plan_sheets should use it.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        (songs / SONG / "Lorem - #.docx").write_bytes(b"")

        # Act & Assert
        assert planned(songs, keys=("G",)) == [(SheetKind.KEYED, "Lorem - G.docx")]

    def test_one_key_on_a_two_key_source_names_both(self, songs: Path) -> None:
        """When --key G is asked of a source in D then E, the name should be G,A.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(
            songs, "Lorem",
            "{key: D}", "{start_of_verse: Verse 1}", "[D]Lorem ipsum", "{end_of_verse}",
            "{key: E}", "{start_of_chorus}", "[E]Dolor sit", "{end_of_chorus}",
        )

        # Act & Assert
        assert planned(songs, song="Lorem", keys=("G",)) == [(SheetKind.KEYED, "Lorem - G,A.docx")]

    def test_skip_and_arrangement_notes(self, songs: Path) -> None:
        """When sections are skipped from an arrangement, the name should carry both notes.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        source = (songs / SONG / f"{SONG}.cho").read_text(encoding="utf-8")
        version = songs / SONG / "Blue"
        version.mkdir()
        (version / "Blue.cho").write_text(
            source.replace("{key: G}", "{key: G}\n{x_arrangement: blues}"), encoding="utf-8"
        )

        # Act & Assert
        assert planned(songs, arrangement="blues", keys=("G",), skip=("Verse 3",)) == [
            (SheetKind.KEYED, f"{SONG} - G (blues, no verse 3).docx")
        ]

    @pytest.mark.parametrize(
        ("options", "message"),
        [
            ({"keys": ("G",), "skip": ("Chorus#2",)}, "Chorus#2"),
            ({"keys": ("G",), "skip": ("verse 1",)}, "verse 1"),
            ({"keys": ("G",), "skip": ("Tag",)}, "Tag"),
            ({"keys": ("G",), "skip": ("Verse 1", "Chorus", "Verse 2", "Verse 3")}, "nothing"),
            ({"keys": ("G", "A")}, "two keys need"),
            ({"keys": ("Em",)}, "Em"),
        ],
        ids=["no second chorus", "wrong case", "no tag", "nothing left", "two keys", "minor"],
    )
    def test_a_build_compose_refuses_stops(
        self, songs: Path, options: dict[str, object], message: str
    ) -> None:
        """When compose refuses a sheet, plan_sheets should stop with its message.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange, Act & Assert
        with pytest.raises(CommandError, match=message):
            planned(songs, **options)

    def test_a_words_only_source_has_no_chart(self, songs: Path) -> None:
        """When a chart is asked of a source with no chords, plan_sheets should say so.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(songs, "Lorem", "{start_of_verse: Verse 1}", "Lorem ipsum", "{end_of_verse}")

        # Act & Assert
        with pytest.raises(CommandError, match="no chords"):
            planned(songs, song="Lorem", numbers=True)

    def test_a_bm_key_says_write_d(self, songs: Path) -> None:
        """When the source says {key: Bm}, a numbers build should say to write {key: D}.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(songs, "Lorem", "{key: Bm}", "{start_of_verse: Verse 1}", "[Bm]Lorem", "{end_of_verse}")

        # Act & Assert
        with pytest.raises(CommandError, match=r"\{key: D\}"):
            planned(songs, song="Lorem", numbers=True)

    def test_as_names_the_one_sheet(self, songs: Path) -> None:
        """When --as names a free file, plan_sheets should target it.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange, Act & Assert
        assert planned(songs, keys=("G",), as_name="Lorem new.docx") == [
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
    def test_as_refusals(self, songs: Path, name: str, message: str) -> None:
        """When --as names a path, another ending or a file that exists, it should be refused.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange, Act & Assert
        with pytest.raises(CommandError, match=message):
            planned(songs, keys=("G",), as_name=name)

    def test_as_naming_an_existing_file_is_refused(self, songs: Path) -> None:
        """When --as names a file that exists, plan_sheets should refuse and write nothing.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        existing = songs / SONG / "Lorem new.docx"
        existing.write_bytes(b"x")

        # Act & Assert
        with pytest.raises(CommandError, match="already exists"):
            planned(songs, keys=("G",), as_name="Lorem new.docx")
        assert existing.read_bytes() == b"x"

    def test_the_lyrics_sheets_get_the_folder_charts(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a lyrics sheet is built, the folder's charts should be read for its message.

        Function under test: :func:`songsheets.commands.build.folder_charts`
        """
        # Arrange
        folder = songs / SONG
        (folder / f"{SONG} - G.docx").write_bytes(b"not a Word file")
        said: list[str] = []
        request = Request(SONG, lyrics=True)

        # Act
        plan_sheets(find(request, songs), request, echo=said.append)

        # Assert
        assert len(said) == 1
        assert said[0].startswith(f"  not read for the road map lookup: {SONG} - G.docx")
```

- [ ] **Step 3: Run them to see them fail**

Run: `uv run pytest tests/unit/test_command_build.py -q`
Expected: FAIL, `songsheets.commands.build` does not exist.

- [ ] **Step 4: Implement**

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
    Built,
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

    Raises:
        CommandError: ``--large-print`` (not built yet), three or more keys, ``--as`` with
            other than one sheet, or ``--as`` with ``--overwrite``.

    """
    if request.large_print:
        raise CommandError("--large-print: large print is not built yet")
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

    Raises:
        CommandError: no such song, a name in two places, no song source, an arrangement
            not found, or a source that cannot be read; the message names the file.

    """
    try:
        folder = find_song_folder(songs_root, request.song)
        source = song_source(folder, request.arrangement)
    except SongLookupError as error:
        raise CommandError(str(error)) from error
    try:
        song = read_file(source)
    except ChordProError as error:
        raise CommandError(f"{source.name}: {error}") from error
    except OSError as error:
        raise CommandError(f"{source.name}: the song source cannot be read: {error}") from error
    return Found(folder, source, song)


def listing(found: Found) -> list[str]:
    """Return what ``build`` with no sheet flag prints: the sheets the source can build."""
    lines = [f"{found.source.parent.name}: sheets this source can build"]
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


def _built(
    kind: SheetKind, song: Song, request: Request, charts: tuple[FolderChart, ...]
) -> tuple[Built, tuple[str, ...]]:
    """Build one sheet; return it and the keys its name carries (a keyed chart's only)."""
    skip = request.skip
    if kind is SheetKind.KEYED:
        keys = request.keys or ()
        return keyed_chart(song, keys, skip=skip), chart_keys(song, keys)
    if kind is SheetKind.NUMBERS:
        return numbers_chart(song, skip=skip), ()
    if kind is SheetKind.SLIDE:
        return slide_lyrics(song, skip=skip, folder_charts=charts), ()
    return congregation_lyrics(song, skip=skip, folder_charts=charts), ()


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
        raise CommandError(f"{folder}: the folder cannot be listed: {error}") from error
    planned: list[Planned] = []
    for kind in request.kinds:
        try:
            built, keys = _built(kind, found.song, request, charts)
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

If a `test_a_build_compose_refuses_stops` case's `match` does not appear in compose's real
message (read the message the test prints), change the test's `match` to a word the real
message holds and that names the option or section; do not change `compose`.

- [ ] **Step 5: Run the tests to see them pass**

Run: `uv run pytest tests/unit/test_command_build.py -q`
Then: `uv run mypy` and `uv run lint-imports`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/songsheets/commands/build.py tests/build_tree.py tests/unit/test_command_build.py
```

```bash
git commit -m "feat(build): read the options, find the song, list and build its sheets"
```

---

### Task 8: `sheets build`: judging, printing, writing and the command line

**Files:**

- Modify: `src/songsheets/commands/build.py` (add the second half)
- Modify: `src/songsheets/cli.py` (register `build` after `check`)
- Test: `tests/unit/test_command_build_write.py`, `tests/unit/test_cli.py`

**Interfaces:**

- Consumes: Task 4's `compare.format_difference`; Task 5's `Drawings`; Task 7's `Request`,
  `Found`, `Planned`, `check_options`, `find`, `listing`, `plan_sheets`;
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

- [ ] **Step 1: Write the failing tests**

Create `tests/unit/test_command_build_write.py`:

```python
"""Tests of `sheets build` from judging on: what it prints, writes and refuses."""

from __future__ import annotations

import os
import stat
from dataclasses import replace
from pathlib import Path

import pytest

from songsheets import cli, files
from songsheets.commands import CommandError
from songsheets.commands.build import Request, run_build
from songsheets.docx_io import Footer, Run, from_bytes, read_docx, to_bytes
from songsheets.profile import SONGS_ENV
from tests.build_tree import SONG, fake_draw, songs_with_sample, write_song
from tests.compare_helpers import last_chord_moved
from tests.docx_helpers import FIXTURES

pytestmark = pytest.mark.usefixtures("lorem_license")

KEYED = f"{SONG} - G.docx"
LYRICS = f"{SONG} - lyrics.docx"


@pytest.fixture
def songs(tmp_path: Path) -> Path:
    """The Lorem Songs folder, ``Lorem Ipsum`` holding the sample source."""
    return songs_with_sample(tmp_path)


def build(songs: Path, **options: object) -> tuple[int, list[str]]:
    """Run ``build`` on ``SONG`` (or ``song=``); return the status and every line printed."""
    said: list[str] = []
    request = Request(song=options.pop("song", SONG), **options)  # type: ignore[arg-type]
    code = run_build(request, songs, echo=said.append, draw=fake_draw)
    return code, said


def folder_state(folder: Path) -> dict[str, bytes]:
    """Return every file under ``folder`` and its bytes, to show nothing changed."""
    return {
        str(path.relative_to(folder)): path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


class TestFirstBuild:
    """``build`` where nothing is there yet."""

    def test_writes_each_sheet_and_prints_its_notes(self, songs: Path) -> None:
        """When the targets are missing, run_build should write each and say so.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        write_song(songs, "Lorem", "{key: G}", "{start_of_verse: Verse 1}", "[G]Lorem ipsum", "{end_of_verse}")

        # Act
        code, said = build(songs, song="Lorem", keys=("G",), lyrics=True)

        # Assert
        assert code == 0
        assert said[0] == "Lorem/"
        assert "  Lorem - G.docx: written" in said
        assert "  Lorem - lyrics.docx: written" in said
        assert (songs / "Lorem" / "Lorem - G.docx").is_file()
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
        self, songs: Path, options: dict[str, object], name: str
    ) -> None:
        """When the folder holds no sheet, the files should be named from the folder.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange & Act
        code, _ = build(songs, **options)

        # Assert
        assert code == 0
        assert (songs / SONG / name).is_file()

    def test_skip_lists_the_dropped_section_and_leaves_the_source(self, songs: Path) -> None:
        """When a section is skipped, the output should list it and the source stay the same.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        source = songs / SONG / f"{SONG}.cho"
        before = source.read_bytes()

        # Act
        code, said = build(songs, keys=("G",), skip=("Verse 3",))

        # Assert
        assert code == 0
        assert any("Verse 3" in line for line in said)
        assert source.read_bytes() == before

    def test_no_sheet_flag_lists_and_writes_nothing(self, songs: Path) -> None:
        """When no sheet is asked for, run_build should list them and write nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        before = folder_state(songs)

        # Act
        code, said = build(songs, overwrite=True)

        # Assert
        assert code == 0
        assert said[0] == f"{SONG}: sheets this source can build"
        assert folder_state(songs) == before

    def test_an_arrangement_is_written_in_its_version_subfolder(self, songs: Path) -> None:
        """When an arrangement is built, its sheet should go beside its source.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        version = songs / "Dolor Sit" / "Lorem version"
        write_song(songs, "Dolor Sit/Lorem version", "{x_arrangement: blues}", "{key: G}",
                   "{start_of_verse: Verse 1}", "[G]Lorem ipsum", "{end_of_verse}", name="blue")

        # Act
        code, _ = build(songs, song="Dolor Sit", arrangement="blues", keys=("G",))

        # Assert
        assert code == 0
        assert (version / "Dolor Sit - G (blues).docx").is_file()


class TestExistingFile:
    """``build`` where a sheet of that name is already there."""

    def test_the_same_file_is_left_alone(self, songs: Path) -> None:
        """When the existing file is this build, run_build should say so and write nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(songs, keys=("G",), lyrics=True)
        before = folder_state(songs)

        # Act
        code, said = build(songs, keys=("G",), lyrics=True)

        # Assert
        assert code == 0
        assert f"  {KEYED}: the same as the existing file; left alone" in said
        assert f"  {LYRICS}: the same as the existing file; left alone" in said
        assert folder_state(songs) == before

    def test_a_moved_chord_stops_the_run_and_proposes_a_name(self, songs: Path) -> None:
        """When one chord was moved by hand, run_build should name it and write nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(songs, keys=("G",))
        target = songs / SONG / KEYED
        last_chord_moved(target, target)
        before = folder_state(songs)

        # Act
        code, said = build(songs, keys=("G",))

        # Assert
        assert code == 1
        assert any(line.startswith(f"  {KEYED}: the existing file differs from this build: 1 chord moved") for line in said)
        assert f'    to write this build beside it: --as "{SONG} - G (new).docx"' in said
        assert said[-1] == "nothing was written"
        assert folder_state(songs) == before

    def test_a_format_change_alone_is_a_difference(self, songs: Path) -> None:
        """When only the title's size differs, run_build should call the file different.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(songs, keys=("G",))
        target = songs / SONG / KEYED
        document = read_docx(target)
        first = document.paragraphs[0]
        title = first.lines[0]
        bigger = replace(title, runs=tuple(replace(run, size=15) for run in title.runs))
        changed = replace(first, lines=(bigger, *first.lines[1:]))
        target.write_bytes(to_bytes(replace(document, paragraphs=(changed, *document.paragraphs[1:]))))

        # Act
        code, said = build(songs, keys=("G",))

        # Assert
        assert code == 1
        assert f"  {KEYED}: the existing file differs from this build: the words and chords are the same; the formatting differs" in said
        assert any(line.startswith("    line 1: bold 15 pt") for line in said)

    def test_a_changed_lyrics_line_prints_its_place_and_the_legend(self, songs: Path) -> None:
        """When a lyrics sheet's line was edited, the difference should name it, two words at most.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(songs, lyrics=True)
        target = songs / SONG / LYRICS
        document = read_docx(target)
        first = document.paragraphs[0]
        lines = list(first.lines)
        lines[4] = replace(lines[4], runs=(Run("Lorem mutatum est hic", 14),))
        target.write_bytes(to_bytes(replace(document, paragraphs=(replace(first, lines=tuple(lines)), *document.paragraphs[1:]))))

        # Act
        code, said = build(songs, lyrics=True)

        # Assert
        assert code == 1
        changed = [line for line in said if line.endswith(": the line changed")]
        assert changed and len(changed[0].split("(")[1].split(")")[0].split()) <= 2
        assert "    added: in your file only; removed: in this build only" not in said

    def test_the_difference_is_capped_at_twelve_lines(self, songs: Path) -> None:
        """When more than twelve lines differ, run_build should print twelve and count the rest.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(songs, lyrics=True)
        target = songs / SONG / LYRICS
        document = read_docx(target)
        first = document.paragraphs[0]
        lines = [
            replace(line, runs=(Run(f"Lorem {index}", 14),)) if index >= 3 and any(run.text.strip() for run in line.runs) else line
            for index, line in enumerate(first.lines)
        ]
        target.write_bytes(to_bytes(replace(document, paragraphs=(replace(first, lines=tuple(lines)), *document.paragraphs[1:]))))

        # Act
        code, said = build(songs, lyrics=True)

        # Assert
        assert code == 1
        detail = [line for line in said if line.startswith("    line ")]
        assert len(detail) == 12
        assert any(line.startswith("    and ") and line.endswith(" more") for line in said)

    def test_one_stopped_sheet_stops_the_whole_run(self, songs: Path) -> None:
        """When one of two sheets differs, run_build should write neither.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(songs, keys=("G",))
        target = songs / SONG / KEYED
        last_chord_moved(target, target)
        before = folder_state(songs)

        # Act
        code, said = build(songs, keys=("G",), numbers=True)

        # Assert
        assert code == 1
        assert not (songs / SONG / f"{SONG} - #.docx").exists()
        assert folder_state(songs) == before
        assert said[-1] == "nothing was written"

    def test_a_chart_that_cannot_be_compared_points_at_as(self, songs: Path) -> None:
        """When the existing chart has a footer, run_build should stop and suggest --as.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(songs, keys=("G",))
        target = songs / SONG / KEYED
        document = read_docx(target)
        footer = Footer(center=(Run("Lorem", 8),), page_number_size=None)
        target.write_bytes(to_bytes(replace(document, footer=footer)))
        before = folder_state(songs)

        # Act & Assert
        with pytest.raises(CommandError, match=r'cannot be compared.*--as "Lorem Ipsum - G \(new\)\.docx"'):
            build(songs, keys=("G",))
        assert folder_state(songs) == before

    def test_a_file_that_is_not_a_word_file(self, songs: Path) -> None:
        """When the target is not a Word file, run_build should stop and suggest --as.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        (songs / SONG / KEYED).write_bytes(b"not a Word file")

        # Act & Assert
        with pytest.raises(CommandError, match="cannot be compared"):
            build(songs, keys=("G",))

    def test_as_beside_a_file_that_cannot_be_compared_writes(self, songs: Path) -> None:
        """When --as is given, the usual target should never be read.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        (songs / SONG / KEYED).write_bytes(b"not a Word file")

        # Act
        code, said = build(songs, keys=("G",), as_name=f"{SONG} - G (new).docx")

        # Assert
        assert code == 0
        assert (songs / SONG / f"{SONG} - G (new).docx").is_file()
        assert (songs / SONG / KEYED).read_bytes() == b"not a Word file"

    def test_a_pre_toolkit_sample_is_compared(self, songs: Path) -> None:
        """When the existing chart is the hand-made Template sample, it should be compared.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        target = songs / SONG / KEYED
        target.write_bytes((FIXTURES / "lorem-sample-keyed.docx").read_bytes())
        before = target.read_bytes()

        # Act
        code, said = build(songs, keys=("G",))

        # Assert
        assert code in (0, 1)
        assert target.read_bytes() == before
        assert not any("cannot be compared" in line for line in said)

    def test_proposed_names_count_up_and_warn(self, songs: Path) -> None:
        """When (new) is taken, run_build should propose (new 2) and warn about the copies.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(songs, keys=("G",))
        target = songs / SONG / KEYED
        last_chord_moved(target, target)
        (songs / SONG / f"{SONG} - G (new).docx").write_bytes(b"")

        # Act
        code, said = build(songs, keys=("G",))

        # Assert
        assert code == 1
        assert f'    to write this build beside it: --as "{SONG} - G (new 2).docx"' in said
        assert any("tidying" in line for line in said)


class TestLocksAndRefusals:
    """``build`` with lock files, Read-only files and an unwritable ``_backups``."""

    def test_a_lock_beside_a_missing_target_stops_the_run(self, songs: Path) -> None:
        """When a lock file sits beside a target to be written, run_build should stop.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        lock = songs / SONG / f".~lock.{KEYED}#"
        lock.write_text("x", encoding="utf-8")

        # Act
        code, said = build(songs, keys=("G",))

        # Assert
        assert code == 1
        assert any(lock.name in line for line in said)
        assert lock.exists()
        assert not (songs / SONG / KEYED).exists()

    def test_a_lock_for_another_chart_does_not_stop_it(self, songs: Path) -> None:
        """When the lock belongs to another file, run_build should write.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        (songs / SONG / f".~lock.{SONG} - #.docx#").write_text("x", encoding="utf-8")

        # Act
        code, _ = build(songs, keys=("G",))

        # Assert
        assert code == 0

    def test_a_same_target_with_a_lock_or_read_only_is_left_alone(self, songs: Path) -> None:
        """When a target is the same, its lock or Read-only flag should not stop the run.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(songs, keys=("G",))
        target = songs / SONG / KEYED
        (songs / SONG / f".~lock.{KEYED}#").write_text("x", encoding="utf-8")
        os.chmod(target, stat.S_IREAD)

        try:
            # Act
            code, said = build(songs, keys=("G",), overwrite=True)
        finally:
            os.chmod(target, stat.S_IREAD | stat.S_IWRITE)

        # Assert
        assert code == 0
        assert f"  {KEYED}: the same as the existing file; left alone" in said

    def test_overwrite_with_everything_the_same_makes_no_backup(self, songs: Path) -> None:
        """When everything is the same, --overwrite should write and back up nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(songs, keys=("G",))

        # Act
        code, _ = build(songs, keys=("G",), overwrite=True)

        # Assert
        assert code == 0
        assert not (songs / SONG / "_backups").exists()

    def test_overwrite_prints_the_difference_then_backs_up_and_replaces(self, songs: Path) -> None:
        """When a chart differs, --overwrite should print how, back it up, then replace it.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(songs, keys=("G",))
        target = songs / SONG / KEYED
        last_chord_moved(target, target)
        edited = target.read_bytes()

        # Act
        code, said = build(songs, keys=("G",), overwrite=True)

        # Assert
        assert code == 0
        backups = list((songs / SONG / "_backups").iterdir())
        assert len(backups) == 1 and backups[0].read_bytes() == edited
        assert target.read_bytes() != edited
        difference = next(i for i, line in enumerate(said) if "differs from this build" in line)
        replaced = next(i for i, line in enumerate(said) if "replaced; the old file is in _backups as" in line)
        assert difference < replaced
        assert not any("--as" in line for line in said)

    def test_overwrite_a_read_only_target_stops_before_any_write(self, songs: Path) -> None:
        """When a differing target is Read-only, --overwrite should stop with nothing written.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(songs, keys=("G",))
        target = songs / SONG / KEYED
        last_chord_moved(target, target)
        os.chmod(target, stat.S_IREAD)
        before = folder_state(songs)

        try:
            # Act
            code, said = build(songs, keys=("G",), numbers=True, overwrite=True)
        finally:
            os.chmod(target, stat.S_IREAD | stat.S_IWRITE)

        # Assert
        assert code == 1
        assert said[-1] == "nothing was written"
        assert folder_state(songs) == before

    def test_overwrite_with_backups_a_file_stops(self, songs: Path) -> None:
        """When _backups is a file, --overwrite should stop; the chart's bytes unchanged.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(songs, keys=("G",))
        target = songs / SONG / KEYED
        last_chord_moved(target, target)
        (songs / SONG / "_backups").write_bytes(b"")
        before = target.read_bytes()

        # Act
        code, said = build(songs, keys=("G",), overwrite=True)

        # Assert
        assert code == 1
        assert target.read_bytes() == before
        assert not list((songs / SONG).glob("*.tmp*"))

    def test_overwrite_with_a_lock_beside_the_chart_makes_no_backup(self, songs: Path) -> None:
        """When a lock sits beside a differing chart, --overwrite should refuse as without it.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(songs, keys=("G",))
        target = songs / SONG / KEYED
        last_chord_moved(target, target)
        (songs / SONG / f".~lock.{KEYED}#").write_text("x", encoding="utf-8")
        before = target.read_bytes()

        # Act
        code, _ = build(songs, keys=("G",), overwrite=True)

        # Assert
        assert code == 1
        assert target.read_bytes() == before
        assert not (songs / SONG / "_backups").exists()

    def test_a_write_that_fails_says_what_was_written(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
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
        code, said = build(songs, keys=("G",), numbers=True)

        # Assert
        assert code == 1
        assert f"already written in this run: {KEYED}" in said
        assert f"not written: {SONG} - #.docx" in said


class TestCommandLine:
    """``sheets build`` through :func:`songsheets.cli.main`."""

    def test_the_command_runs_and_refuses_large_print(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When run from the command line, build should write, and refuse --large-print.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.setenv(SONGS_ENV, str(songs))
        monkeypatch.setattr("songsheets.commands.build.Drawings", _NoDrawings)

        # Act
        written = cli.main(["build", SONG, "--key", "G", "--lyrics"])
        refused = cli.main(["build", SONG, "--key", "G", "--large-print"])

        # Assert
        assert written == 0
        assert refused == 1
        assert "sheets build: --large-print: large print is not built yet" in capsys.readouterr().err
        assert (songs / SONG / KEYED).is_file()

    def test_skip_and_key_are_split_at_commas(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When --skip and --key hold commas, each part should be one name or key.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.setenv(SONGS_ENV, str(songs))
        monkeypatch.setattr("songsheets.commands.build.Drawings", _NoDrawings)

        # Act
        code = cli.main(["build", SONG, "--key", "G", "--skip", "Verse 2, Verse 3"])

        # Assert
        assert code == 0
        assert (songs / SONG / f"{SONG} - G (no verse 2, no verse 3).docx").is_file()


class _NoDrawings:
    """A stand-in for ``Drawings`` that draws with the font widths, never LibreOffice."""

    def draw(self, docx: Path) -> object:
        """Return an object whose ``pages`` are the font-width drawing of ``docx``."""
        return type("Drawn", (), {"pages": fake_draw(docx)})()

    def close(self) -> None:
        """Nothing to close."""
```

Add to `tests/unit/test_cli.py`, in the test that lists the commands (find the assertion on
the names `sheets --help` lists), `build` right after `check` in the expected order.

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/unit/test_command_build_write.py tests/unit/test_cli.py -q`
Expected: FAIL, `run_build` not importable.

- [ ] **Step 3: Implement**

Add to the imports of `commands/build.py`:

```python
import argparse
import enum
from collections.abc import Callable, Sequence

from songsheets import files, profile
from songsheets.commands import Command, CommandError
from songsheets.commands.drawings import Drawings
from songsheets.compare import (
    CompareError,
    Row,
    chart_rows,
    compare_rows,
    format_difference,
    text_rows,
)
from songsheets.docx_io import MAX_FILE_BYTES, DocxError
from songsheets.render import Page, RenderError
from songsheets.render.process import work_folder
```

(merge them with the existing import lines; keep the module sorted for ruff), and append:

```python
_MAX_DIFFERENCES = 12
"""How many lines of one sheet's difference are printed before the rest are counted."""

_LEGEND = "added: in your file only; removed: in this build only"
_FORMAT_ONLY = "the words and chords are the same; the formatting differs"
_CHART_CHANGED = "the line changed; any chords on it were not compared"
_LYRICS_CHANGED = "the line changed"
_ALL_HINT = "; --all lists them"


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


def _rows(planned: Planned, existing: Document, existing_bytes: bytes, draw: Callable[[Path], Sequence[Page]]) -> tuple[tuple[Row, ...], tuple[Row, ...], str]:
    """Return the build's rows, the existing file's rows, and what a changed line is called."""
    target = planned.target
    if not planned.kind.is_chart:
        return text_rows(planned.document), text_rows(existing), _LYRICS_CHANGED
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

    Raises:
        CompareError: the file is too large, is not a Word file, or cannot be compared.
        RenderError: LibreOffice or Ghostscript failed.
        OSError: the work folder could not be used.

    """
    target = planned.target
    if len(existing_bytes) > MAX_FILE_BYTES:
        raise CompareError(f"{target}: the file is larger than {MAX_FILE_BYTES} bytes")
    try:
        existing = from_bytes(existing_bytes, str(target), tab_text=" ")
    except DocxError as error:
        raise CompareError(str(error)) from error
    built_rows, existing_rows, changed = _rows(planned, existing, existing_bytes, draw)
    comparison = compare_rows(built_rows, existing_rows)
    if not comparison.same:
        lines = tuple(
            line.strip().replace(_ALL_HINT, "") for line in comparison.notes(changed=changed)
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
            f"{target.parent}: could not look for lock files: {error}; clear the cause and "
            "run again"
        ) from error
    return files.lock_message(lock) if lock is not None else None


def _proposed(target: Path) -> files.ProposedName:
    """Return the ``(new)`` name to propose for ``target``.

    Raises:
        CommandError: no free name, or the folder cannot be listed.

    """
    try:
        return files.proposed_name(target)
    except (files.FileSafetyError, OSError) as error:
        raise CommandError(f"{target.name}: {error}; tidy the (new) copies and run again") from error


def judge(
    planned: Planned, *, overwrite: bool, draw: Callable[[Path], Sequence[Page]]
) -> Judged:
    """Judge one target against the file already there (spec section 2).

    A missing target with a lock beside it is blocked. A target that is the same is never
    blocked. A different one is blocked under ``overwrite`` by a lock or by
    ``files.refusal`` (Read-only, ``_backups`` a file).

    Raises:
        CommandError: the target cannot be read or compared, LibreOffice failed, no
            ``(new)`` name is free, or its folder cannot be listed; the message says what to
            do next.

    """
    target = planned.target
    try:
        exists = target.exists()
        existing = target.read_bytes() if exists else b""
    except OSError as error:
        raise CommandError(f"{target}: it cannot be read: {error}; clear the cause and run again") from error
    if not exists:
        reason = _lock_reason(target)
        return Judged(planned, State.BLOCKED if reason else State.MISSING, reason=reason)
    if existing == planned.data:
        return Judged(planned, State.SAME)
    try:
        difference = _difference(planned, existing, draw)
    except CompareError as error:
        raise CommandError(
            f"{error}; it cannot be compared. To write this build beside it: "
            f'--as "{_proposed(target).name}"'
        ) from error
    except RenderError as error:
        raise CommandError(
            f"{target.name}: could not be drawn to compare it: {error}. Install or repair "
            "LibreOffice and Ghostscript and run again, or write this build beside it with --as"
        ) from error
    except OSError as error:
        raise CommandError(f"{target.name}: could not compare it: {error}") from error
    if difference is None:
        return Judged(planned, State.SAME)
    proposed = _proposed(target)
    if not overwrite:
        return Judged(planned, State.DIFFERENT, difference, existing, proposed)
    reason = _lock_reason(target) or files.refusal(target)
    state = State.BLOCKED if reason else State.DIFFERENT
    return Judged(planned, state, difference, existing, proposed, reason)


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
        return f"  {name}: {judged.reason}" + (f"; {differs}" if differs else "")
    return f"  {name}: {differs}"


def _notes(planned: Planned) -> list[str]:
    """Return the build's notes, indented under its sheet's line."""
    return [f"    {note}" for note in planned.notes]


def _write(judged: Judged) -> str:
    """Write or replace one sheet; return its line.

    Raises:
        files.FileSafetyError: a lock appeared, the file changed since it was judged, or the
            write failed.
        OSError: the disk refused.

    """
    planned = judged.planned
    name = planned.target.name
    if judged.state is State.SAME:
        return f"  {name}: the same as the existing file; left alone"
    if judged.state is State.MISSING:
        files.write_new(planned.target, planned.data)
        return f"  {name}: written"
    backup = files.replace_with_backup(planned.target, planned.data, expected=judged.existing)
    if backup is None:
        return f"  {name}: the same as the existing file; left alone"
    return f"  {name}: replaced; the old file is in _backups as {backup.name}"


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
            line = _write(item)
        except (files.FileSafetyError, OSError) as error:
            echo(f"  {item.planned.target.name}: stopped here: {error}")
            echo(f"already written in this run: {', '.join(written) or 'none'}")
            rest = [later.planned.target.name for later in judged[position:] if later.state is not State.SAME]
            echo(f"not written: {', '.join(rest)}")
            return 1
        if item.state is not State.SAME:
            written.append(item.planned.target.name)
        echo(line)
        for note in _notes(item.planned):
            echo(note)
    return 0


def _parts(text: str) -> tuple[str, ...]:
    """Split an option's comma-separated value into its parts, spaces around each removed."""
    return tuple(part.strip() for part in text.split(","))


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the build command's arguments to its parser."""
    parser.add_argument("song", metavar="<song>", help="the song folder's name, any letter case")
    parser.add_argument("--arrangement", metavar="<name>", help="build the arrangement of this name")
    parser.add_argument("--key", type=_parts, metavar="<key>[,<key>]", help="a keyed chart in this key, or two for a song that changes key")
    parser.add_argument("--numbers", action="store_true", help="the numbers chart")
    parser.add_argument("--lyrics", action="store_true", help="the slide lyrics sheet")
    parser.add_argument("--congregation", action="store_true", help="the congregation lyrics sheet")
    parser.add_argument("--large-print", action="store_true", help="large print (not built yet)")
    parser.add_argument("--skip", type=_parts, default=(), metavar="<section>[,<section>]", help="leave these sections out, as Chorus#2 for the second Chorus")
    parser.add_argument("--as", dest="as_name", metavar="<file name>", help="write the one sheet asked for under this new name")
    parser.add_argument("--overwrite", action="store_true", help="replace a sheet that differs from this build, after copying it into _backups")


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
        skip=tuple(part for part in args.skip if part),
        as_name=args.as_name,
        overwrite=args.overwrite,
    )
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

Format the long `add_argument` lines with `uv run ruff format src/songsheets/commands/build.py`.
In `cli.py`, import `build` from `songsheets.commands` and put `build.COMMAND` right after
`check.COMMAND` in `COMMANDS`.

If `tests/compare_helpers.last_chord_moved` puts a moved chord where `compare_rows` reports
`1 chord moved` under another wording, read the summary it prints and make the test's
`startswith` match the real `Comparison.summary()` text; do not change `compare`.

- [ ] **Step 4: Run the tests to see them pass**

Run: `uv run pytest tests/unit/test_command_build.py tests/unit/test_command_build_write.py tests/unit/test_cli.py -q`
Then: `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run mypy`, `uv run lint-imports`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/commands/build.py src/songsheets/cli.py tests/unit/test_command_build_write.py tests/unit/test_cli.py
```

```bash
git commit -m "feat(build): judge, print and write each sheet; add sheets build"
```

---

### Task 9: Rendered acceptance: real comparisons and every chord on its own syllable

**Files:**

- Create: `tests/integration/test_command_build_rendered.py`

**Interfaces:**

- Consumes: `run_build`, `Request` (Task 8), `Drawings` (Task 5), `compare.chart_rows`,
  `RowKind`, `profile.ALLOWANCE`, `compose.keyed_chart`, `numbers_chart`, `chordpro.read`,
  `render.libreoffice_profile`, `render.convert`, `render.characters`.

- [ ] **Step 1: Write the tests**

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
from tests.build_tree import SONG, songs_with_sample
from tests.compare_helpers import last_chord_moved
from tests.compose_helpers import LICENSE
from tests.docx_helpers import FIXTURES

pytestmark = pytest.mark.xdist_group(name="render")

SOURCE = FIXTURES / "lorem_sample_source.cho"
KEYED = f"{SONG} - G.docx"
_REPEAT = re.compile(r"[xX][0-9]+")

KEY_CHANGE = """{title: Lorem Mutatio}
{key: G}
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


@pytest.fixture(autouse=True)
def license_number(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the CCLI license variable to the Lorem number."""
    monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)


@pytest.fixture(scope="module")
def shared() -> Iterator[LibreOfficeProfile]:
    """One warm LibreOffice profile for the module."""
    with libreoffice_profile() as found:
        yield found


def draw_document(document: Document, folder: Path, profile: LibreOfficeProfile) -> tuple[Document, tuple[Page, ...]]:
    """Write ``document``, read it back as a file is read, and draw it."""
    data = to_bytes(document)
    path = folder / "built.docx"
    path.write_bytes(data)
    return from_bytes(data, "built.docx", tab_text=" "), characters(convert(path, folder, "pdf", profile=profile))


def letters_of(text: str) -> str:
    """Return ``text`` without its spaces: the letters a chart row is keyed by."""
    return "".join(text.split())


def own_syllable_misses(song: Song, document: Document, pages: tuple[Page, ...]) -> list[str]:
    """Return each chord over words drawn more than 0.8 pt from its own syllable.

    Source lyric lines with a chord over their words are paired, in order, with the drawn
    rows whose letters match; chord ``k``'s syllable is letter ``n``, the count of non-space
    characters before the chord in the source line (from 0). Bars, repeat counts, cue words,
    lead-in chords and chords after the last word are left out on both sides.
    """
    rows = [row for row in chart_rows(document, pages, "built") if row.kind is RowKind.WORDS]
    misses: list[str] = []
    position = 0
    lines = [line for item in song.body if isinstance(item, Section) for line in item.lines]
    for line in lines:
        if line.kind is not LineKind.LYRIC:
            continue
        letters = letters_of(line.lyric)
        wanted = [
            (mark.text, len(letters_of(line.lyric[: mark.index])))
            for mark in line.chords
            if not mark.annotation and len(letters_of(line.lyric[: mark.index])) < len(letters)
        ]
        if not wanted:
            continue
        while position < len(rows) and rows[position].key != letters:
            position += 1
        assert position < len(rows), f"no drawn row for a source line of {len(letters)} letters"
        row = rows[position]
        position += 1
        first, last = row.letters[0] - ALLOWANCE, row.letters[-1] + ALLOWANCE
        marks = [
            mark
            for mark in row.marks
            if mark.name != "|"
            and not _REPEAT.fullmatch(mark.name)
            and not mark.name.startswith("word ")
            and first <= mark.left <= last
        ]
        assert len(marks) == len(wanted), f"{row.place}: {len(marks)} chords drawn, {len(wanted)} in the source"
        for (name, letter), mark in zip(wanted, marks, strict=True):
            off = mark.left - row.letters[letter]
            if abs(off) > ALLOWANCE:
                misses.append(f"{row.place}: {name} is {off} millipoints from its syllable")
    return misses


class TestOwnSyllable:
    """Every chord of a built chart within 0.8 pt of its own syllable (parent 12.4)."""

    @pytest.mark.parametrize("builder", ["keyed", "numbers"])
    def test_the_sample_charts(self, tmp_path: Path, shared: LibreOfficeProfile, builder: str) -> None:
        """When the sample source is built and drawn, every chord should sit on its syllable.

        Rule under test: parent spec 12.4, "Rendered positions", and the samples row.
        """
        # Arrange
        song = chordpro.read_file(SOURCE)
        built = compose.keyed_chart(song, ("G",)) if builder == "keyed" else compose.numbers_chart(song)
        assert built.notes == ()  # no chord was reported as crowded, so none is left out

        # Act
        document, pages = draw_document(built.document, tmp_path, shared)

        # Assert
        assert own_syllable_misses(song, document, pages) == []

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

    def run(self, songs: Path, **options: object) -> tuple[int, list[str]]:
        """Run the build with real drawings; return the status and the lines printed."""
        said: list[str] = []
        drawings = Drawings()
        try:
            code = run_build(
                Request(song=SONG, **options),  # type: ignore[arg-type]
                songs,
                echo=said.append,
                draw=lambda path: drawings.draw(path).pages,
            )
        finally:
            drawings.close()
        return code, said

    def test_same_moved_and_as(self, tmp_path: Path) -> None:
        """When rebuilt, a chart is the same; moved 3 pt, it differs; --as writes beside it.

        Rule under test: parent spec 12.4 rows for "the same", "one chord moved 3 pt by
        hand" and "the same build again with --as".
        """
        # Arrange
        songs = songs_with_sample(tmp_path)
        assert self.run(songs, keys=("G",))[0] == 0

        # Act
        same = self.run(songs, keys=("G",))
        target = songs / SONG / KEYED
        last_chord_moved(target, target)
        moved_bytes = target.read_bytes()
        moved = self.run(songs, keys=("G",))
        beside = self.run(songs, keys=("G",), as_name=f"{SONG} - G (new).docx")

        # Assert
        assert same[0] == 0 and f"  {KEYED}: the same as the existing file; left alone" in same[1]
        assert moved[0] == 1 and any("1 chord moved" in line for line in moved[1])
        assert target.read_bytes() == moved_bytes
        assert beside[0] == 0 and (songs / SONG / f"{SONG} - G (new).docx").is_file()
        assert target.read_bytes() == moved_bytes

    def test_a_template_sample_is_compared_without_error(self, tmp_path: Path) -> None:
        """When the existing chart is the hand-made sample, the comparison should work.

        Rule under test: parent spec 12.4, "the existing chart was made before the toolkit".
        """
        # Arrange
        songs = songs_with_sample(tmp_path)
        target = songs / SONG / KEYED
        target.write_bytes((FIXTURES / "lorem-sample-keyed.docx").read_bytes())
        before = target.read_bytes()

        # Act
        code, said = self.run(songs, keys=("G",))

        # Assert
        assert code in (0, 1)
        assert target.read_bytes() == before
```

If `chordpro` exports the string reader under another name than `read`, use the name
`tests/compose_helpers.py` imports (`from songsheets.chordpro import Song, read`).

- [ ] **Step 2: Run them**

Run: `uv run pytest tests/integration/test_command_build_rendered.py -q -p no:testmon`
Expected: PASS. A miss in `own_syllable_misses` is a real finding: report it with the line
and distance, do not loosen the allowance. If the key-change source does not build (a
`ComposeError` from a rule the Lorem text breaks), change only the Lorem words or chords of
`KEY_CHANGE`, keeping one verse, one chorus in G and one chorus after `{key: A}`.

- [ ] **Step 3: Commit**

```bash
git add tests/integration/test_command_build_rendered.py
```

```bash
git commit -m "test(build): check built charts on the drawn page"
```

---

### Task 10: Documentation: README, parent spec, this spec

**Files:**

- Modify: `README.md`
- Modify: `docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md`
- Modify: `docs/superpowers/specs/2026-12-20-sheets-build-design.md` (status)

- [ ] **Step 1: README**

- Status table, row "2–10": add `sheets build` (step 2) to "Built as commands", and say the
  congregation sheet's chorus is now regular type.
- "The commands still planned are `sheets import`, `build`, `meta` and `catalog`" becomes
  "... `sheets import`, `meta` and `catalog`".
- "Commands built so far" table, a row after `sheets check`:

  `| sheets build <song> [--arrangement <name>] [--key G[,A]] [--numbers] [--lyrics] [--congregation] [--skip <sections>] [--as <file name>] [--overwrite] | Writes the sheets asked for next to the song's source, named from the folder's own sheets (\`<start> - G.docx\`, \`- #\`, \`- lyrics\`, \`- lyrics (congregation sheet)\`, with notes such as \`(blues, no bridge)\`). With no sheet asked for, lists those the source can build. A sheet already there is compared with the new build (a chart as LibreOffice draws it; a difference of format counts): the same is left alone; a different one stops the run, prints how it differs (12 lines at most) and proposes a \`(new)\` name for \`--as\`, unless \`--overwrite\` is given, which backs it up into \`_backups\` and replaces it. Nothing is written unless every sheet can be. \`--large-print\` is refused until large print is built. Needs \`SONGSHEETS_SONGS\`. Exit status 0 when everything was written or the same, 1 when it stopped |`

  (write it as one table row, with the backticks plain.)
- Under "Rules the toolkit keeps" nothing changes.
- Add a sentence under "How it works", **Build**: "A congregation lyrics sheet sets its
  chorus in regular type, as the rules document says since 2026-12-10; a lyrics sheet's
  file name may carry any note but `large print`."

- [ ] **Step 2: Parent spec**

Make each change of this spec's section 8, in the parent spec's own words and style:

- Status line (line 3) and section 14: `sheets build` built (2026-12-20); the congregation
  sheet change done; under "What to do next", items 2 and 3 are done, so the list starts at
  `sheets meta`, then `sheets import` and the `song-chart` skill, then `fit` and large print.
  Remove the "Found on 2026-12-10" bullet about the bold chorus (now done) and say where it
  went (this spec, section 5).
- Child-plans comment (line 7): add `2026-12-20-song-sheets-build.md`.
- Key terms, "Congregation lyrics sheet": "Words only, every section once, the chorus in
  regular type like a verse, for the congregation to read from (rules document 3.2)."
- 4.1, the Chorus row: "bold on the slide lyrics sheet only"; the "Congregation lyrics
  sheet" row: "every section that has words once, the chorus in regular type".
- 4.3, the `build` row: add "`--large-print` is refused until large print is built (build
  step 7)" and "the congregation sheet sets its chorus in regular type". In "When the file
  already exists": after the comparison sentence add "A difference of format alone (a size,
  bold, the page setup) counts too (2026-12-20 spec, section 4)." Replace the paragraph that
  starts "A lyrics sheet is compared the same way, by its lines. First `build` works out
  which kind ..." with: "A lyrics sheet is compared the same way, by its lines, whatever its
  kind: a probe of the real sheets on 2026-12-20 found no content rule that tells an old
  congregation sheet from a slide sheet (2026-12-20 spec, decision B3), so `build` does not
  guess; the difference is printed, at most 12 lines, and a `(new)` name proposed. The
  importer still names the kind it found, by repeat markers and block length, and finds a
  chorus only by bold (decision B11 there). Where a folder has more than one slide sheet
  (`PPT lyrics` and `- lyrics`), the most recently saved is used and the others are listed
  (section 4.5)." In "Names for new files", add: "The first part comes from the most
  recently saved chart or lyrics sheet in the folder, split at its last ` - `."
- 9, D7: add a closing sentence "(2026-12-20: `build` no longer tells the kinds apart by
  content; see the 2026-12-20 spec, decision B3.)"
- 11: the rows "`sheets build`, ..." and "The congregation sheet's chorus is no longer
  bold ..." get the plan `2026-12-20-song-sheets-build.md` and state "Built". The "Next"
  paragraph moves on to `sheets meta` and `sheets import`.
- 12.3: row "Road map `V1-C-V2` on a source whose chorus is labeled `Refrain`" says bold on
  the slide lyrics sheet only; row "Source written `Verse 1`, `Verse 2`, `Chorus`,
  `Bridge` ... built with `--congregation`" expects the chorus in regular type; add a row:
  "A congregation sheet with no bold block; the old one with a bold chorus (fixture
  `-bold`) | the first imports as verses with the note `no chorus found ...`; the second
  finds its chorus".
- 12.4: row "Lorem Ipsum lyrics samples rebuilt" names the fixtures (the congregation
  fixture now has a regular chorus) as the oracle; row "`build --congregation` on the Lorem
  Ipsum source" drops "choruses bold" and names the fixture, not the Template sample; row
  "`build --lyrics` in a folder where `<Song> - lyrics.docx` is an old congregation sheet"
  now expects: "the old file is not written over; it is compared by its lines (difference
  printed, at most 12 lines, `(new)` proposed); its bytes are unchanged (decision B3 of the
  2026-12-20 spec)"; rows with `--large-print` (the last case of the "folder with no chart"
  row, the `--large-print --key G` row, and the large print cases of the variant-notes
  rows) add "(waits for build step 7; refused until then)"; the samples row adds "Decided
  2026-12-20 (decision B2): not placed differently; the exception stays."
- 13: the `Refrain` row: "bold on the slide lyrics sheet only".
- 4.2 module table, row `check` or a new row: `compare` gains `format_difference`; and in
  4.3's opening, note `sheets build` is the command module `songsheets.commands.build`.

- [ ] **Step 3: This spec**

Set the status line to: **Status:** implemented 2026-12-20 via `2026-12-20-song-sheets-build.md`.

- [ ] **Step 4: Check**

Run: `uv run pytest tests/unit/test_hymnal_precedence_documented.py tests/unit/test_profile_rules_document.py -q` and `uv run pre-commit run markdownlint-cli2 --files README.md docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md docs/superpowers/specs/2026-12-20-sheets-build-design.md`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add README.md docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md docs/superpowers/specs/2026-12-20-sheets-build-design.md
```

```bash
git commit -m "docs: record sheets build and the congregation chorus change"
```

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
| 1 New public functions | 3, 4, 5, 6, 7, 8 |
| 2 Judging, blocked states, error table | 8 |
| 2.1 Same / different, reference the build | 8 |
| 2.2 Printing | 8 |
| 3 Writing, partial-write message, no record (B6) | 8 |
| 4 Format check | 4 |
| 5 Congregation chorus, fixtures, importer note (B11), `check` | 1 |
| 6 Own syllable, key change, B2 | 9 |
| 7 B10 lyrics names | 2 |
| 7 B9 drawings | 5 |
| 8 Parent spec, README | 10 |
| 9 Testing | 1 to 9 |

## Divergence index

- The own-syllable test leaves out no crowded chord: the tested sources build with no
  placement note (asserted), so the plan does not change the notes to name their line
  (spec section 6 allowed that change only "if they do not today" and if needed).

## Resume State

Not started. Next task: Task 1.
