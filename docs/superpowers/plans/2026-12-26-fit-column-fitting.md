# `fit` Column Fitting Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `sheets service` and `sheets large-print` draw the files they build, read where every
line landed, and change the layout until every song starts a column, no chord line is parted
from its words, and a nearly empty last page is saved where it can be.

**Architecture:** The composers hand over an `Outline` (the file as blocks). A new package,
`songsheets.fit`, holds pure passes that work through a `measure` function, and one function
that makes a real `measure` from `songsheets.render`. The commands pass the real one.

**Tech Stack:** Python 3.12, uv, pytest 9 with xdist and testmon, ruff, mypy strict,
import-linter. Renderers: OnlyOffice (`x2t`), LibreOffice, Ghostscript, all through
`songsheets.render`.

**Spec:** `docs/superpowers/specs/2026-12-26-fit-column-fitting-design.md` (section numbers
below are its sections).

**Status:** implemented 2026-12-27

**Staleness:** written against `main` at `762326c`.

## Global Constraints

- Stay inside these files: `src/songsheets/compose/`, `src/songsheets/fit/` (new),
  `src/songsheets/commands/service.py`, `src/songsheets/commands/large_print.py`, the one
  layers line of `pyproject.toml`, the tests named in each task, `README.md` (the two command
  rows and the status line only) and the two spec files. Do not change `compare.py`,
  `check.py`, `cli.py`, `docx_io.py`, `render/` or any other command.
- When nothing is fitted, every file a command writes must have the bytes it has today.
- Reports and errors name a title, a heading or a reference, never words of a song or a
  reading (spec 7.1 of the parent). Fixtures hold Lorem Ipsum only.
- American spelling. Docstrings follow ruff's `D` rules, the summary on one line.
- Every dataclass is `frozen=True` (`tests/unit/test_frozen_dataclasses.py` checks).
- Unit tests follow the repository's style: a class per function under test, a docstring
  `When ..., <function> should ...` plus a `Function under test:` line, and `# Arrange`,
  `# Act`, `# Assert` comments. Each task writes out one or more tests and lists the rest as
  cases: write one test per case, or one parametrized test for the cases of one bullet.
- Run only the test files a task names, through the machine-wide lock, in parallel:
  `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <files> -n auto -q`.
  Another session may hold the lock for minutes: wait, never stop another session's program.
  A run that may take long goes in the background with `timeout 900` after the `--`.
- After the tests: `uv run ruff format .`, `uv run ruff check .`, `uv run mypy`,
  `uv run lint-imports`. These need no lock.
- Never run `pre-commit install`. Stage, then commit, in two separate commands; commit with
  explicit paths (`git commit -m "<message>" -- <paths>`); then `git log -1 --oneline` and
  check the subject. Conventional commits, no attribution lines. A command that holds a
  heredoc or `$(...)` together with the word "commit" is blocked: use plain commands.
- If the commit gate asks for a warm-up run, stop and report; do not run it.
- Nothing is written into the user's song folders. Tests write under `tmp_path` only.

## Files

| File | Change |
|---|---|
| `src/songsheets/compose/model.py` | `BlockKind`, `OutlineBlock`, `Outline` (1); `is_layout_note` accepts `check the layout` (4) |
| `src/songsheets/compose/text.py` | `label_of`, `first_run` (moved from `large_print._label_of`, `_first_run`) |
| `src/songsheets/compose/combined.py` | `chords_outline`, `lyrics_outline` |
| `src/songsheets/compose/large_print.py` | `large_print_outline` |
| `src/songsheets/compose/__init__.py` | exports |
| `src/songsheets/fit/__init__.py` | exports |
| `src/songsheets/fit/landing.py` | `FitError`, `Row`, `Landing`, `Measured`, `text_area`, `measured` |
| `src/songsheets/fit/steps.py` | the changes to a block |
| `src/songsheets/fit/passes.py` | `Fitted`, `fit_chords`, `fit_lyrics` |
| `src/songsheets/fit/rendering.py` | `pick_engine`, `render_measure` |
| `src/songsheets/commands/service.py` | `measure`, `--no-fit`, the printed reports |
| `src/songsheets/commands/large_print.py` | fit when no layout file; `--no-fit` |
| `pyproject.toml` | `songsheets.fit` in the layers contract |
| `tests/fit_helpers.py` | the simulated renderer and block builders |
| `tests/unit/test_compose_outline.py`, `test_fit_landing.py`, `test_fit_helpers.py`, `test_fit_steps.py`, `test_fit_first_pass.py`, `test_fit_second_pass.py`, `test_fit_lyrics.py`, `test_fit_rendering.py`, `test_command_service_fit.py` | new |
| `tests/unit/test_command_large_print.py`, `test_compose_model.py`, `test_compose_text.py` | cases added |
| `tests/fitness/test_pure_imports.py` | `fit` added to the layer tests (Task 2) |
| `tests/integration/test_fit_rendered.py` | new |
| `tests/fitness/test_fit_pure.py` | new |
| `README.md`, the parent spec, this piece's spec | Task 9 |

## Interfaces across tasks

A task's implementer reads only that task and this section. These are the names later tasks
rely on; do not rename them.

| Name | Where (task) | Signature |
|---|---|---|
| `BlockKind`, `OutlineBlock`, `Outline` | `compose/model.py` (1) | `OutlineBlock(kind, name, paragraphs)`; `Outline(blocks, page, footer, default_size, sheet)`, `Outline.document() -> Document` |
| `label_of` | `compose/text.py` (1) | `(line: Line) -> str \| None` |
| `chords_outline`, `lyrics_outline` | `compose/combined.py` (1) | `(day, parts, sheet=...) -> Outline` |
| `large_print_outline` | `compose/large_print.py` (1) | `(packet: Document, layout: Layout) -> tuple[Outline, tuple[str, ...]]` |
| `FitError`, `Row`, `Landing`, `Measured` | `fit/landing.py` (2) | `Landing.rows`, `.first`, `.last`; `Measured(page_count, landings, columns, column_top, column_height)`, `Measured.slot(row) -> int` |
| `text_area`, `measured` | `fit/landing.py` (2) | `text_area(page, footer) -> tuple[int, int, int \| None]`; `measured(document, pages) -> Measured` |
| `simulate`, `SimMeasure`, the block builders, `outline_of` | `tests/fit_helpers.py` (2) | as Task 2 gives them |
| `Spot`, `division_points`, `close_heading`, `without_edge_blanks`, `divided`, `with_break`, `without_break`, `run_together`, `abbreviated`, `blank_before`, `right_column` | `fit/steps.py` (3) | as Task 3 gives them; each returns a new `OutlineBlock`, or `None` when it changes nothing |
| `Measure`, `Fitted`, `fit_chords`, `parted_pairs`, `crossings` | `fit/passes.py` (4) | `Measure = Callable[[Document], Measured]`; `Fitted(document, notes, renders)`; `fit_chords(outline, measure, *, clock=time.monotonic) -> Fitted` |
| `fit_lyrics` | `fit/passes.py` (6) | same shape as `fit_chords` |
| `pick_engine`, `render_measure` | `fit/rendering.py` (7) | `pick_engine() -> tuple[render.Engine, str \| None]`; `render_measure(engine) -> Measure` |

---

### Task 1: Blocks and outlines in `compose`

**Files:** `compose/model.py`, `compose/text.py`, `compose/combined.py`,
`compose/large_print.py`, `compose/__init__.py`; tests `tests/unit/test_compose_outline.py`
(new) and `tests/unit/test_compose_text.py` (a `first_run` case added).
Existing tests that must still pass unchanged: `tests/unit/test_compose_combined_chords.py`,
`test_compose_combined_lyrics.py`, `test_compose_large_print.py`, `test_compose_model.py`.

- [x] **Step 1: Add the model** to `compose/model.py` (it may import `enum`, `docx_io` and
  `profile`):

```python
class BlockKind(enum.Enum):
    """What one item of a combined file is."""

    DATE = "date"
    SECTION = "section"
    READING = "reading"
    HYMN = "hymn"
    SONG = "song"


@dataclass(frozen=True)
class OutlineBlock:  # not ``Block``: ``compose.roadmap`` has a ``Block`` already
    """One item of a combined file: its kind, a name for reports, and its paragraphs.

    ``name`` is a title, a heading or a reference, never words of a song or reading.
    """

    kind: BlockKind
    name: str
    paragraphs: tuple[Paragraph, ...]


@dataclass(frozen=True)
class Outline:
    """A combined file as its blocks in order, with what its document needs besides."""

    blocks: tuple[OutlineBlock, ...]
    page: PageSetup
    footer: Footer | None
    default_size: float
    sheet: SheetProfile

    def document(self) -> Document:
        """Return the file: every block's paragraphs, in order."""
        paragraphs = tuple(p for block in self.blocks for p in block.paragraphs)
        return Document(paragraphs, self.page, footer=self.footer, default_size=self.default_size)
```

- [x] **Step 2: Write the failing tests** in `tests/unit/test_compose_outline.py`. Reuse the
  inputs the existing combined tests build (read `test_compose_combined_chords.py` and
  `test_compose_combined_lyrics.py` for their helpers; do not copy a second set of fixtures:
  import them, or move a shared builder into `tests/compose_helpers.py`). The new file starts
  with `pytestmark = pytest.mark.usefixtures("lorem_license")`, as those files do.
  `service_parts()` is a function of the new file, built like `PARTS` in
  `test_compose_combined_chords.py`. One test written out:

```python
class TestChordsOutline:
    def test_the_document_is_what_combined_chords_builds(self):
        """When a service is outlined, chords_outline should hold combined_chords' document.

        Function under test: :func:`songsheets.compose.combined.chords_outline`
        """
        # Arrange
        parts = service_parts()  # a date, a section with a reading, two songs

        # Act
        outline = chords_outline(DAY, parts)

        # Assert
        assert outline.document() == combined_chords(DAY, parts).document
        assert [block.kind for block in outline.blocks] == [
            BlockKind.DATE, BlockKind.SECTION, BlockKind.SONG, BlockKind.SONG,
        ]
```

  Cases:

- chords: block names are `the date`, the section's heading (`CTW`), each song's
    `entry.name`; a song whose chart has no paragraphs gives no block; a chart of two
    paragraphs is one block of two paragraphs; `outline.sheet is PACKET`.
- lyrics: `lyrics_outline(...).document() == combined_lyrics(...).document`; a reading is
    one `READING` block of two paragraphs (reference, text), three with `lyrics-heading`
    (heading first), named by its reference; a hymnal song is a `HYMN` block named by the
    song; a song with words is a `SONG` block; a section with no reading, a reading that is
    `not-in-lyrics`, and a song with neither number nor lyrics give no block.
- large print: `large_print_outline(packet, layout)[0].document() ==
    large_print_copy(packet, layout).document` for the example packet the large print tests
    already use, with an empty `Layout` and with one that has a column break and a
    `right_column` break; a paragraph that holds a title is a `SONG` named by its title
    without the hymnal number; the first paragraph, when it holds no title, is the `DATE`,
    named `the date`;
    any other is a `SECTION` named by the first two words of its first line; `sheet is
    PACKET_LARGE_PRINT`; the outline's `page`, `footer` and `default_size` are the packet's;
    the notes are the same tuple `large_print_copy` returns.
- `label_of`: a bold label line gives its text; a label with an italic cue gives the label
    alone; a lyric line, a chord line and a blank line give `None`.

- [x] **Step 3: Run them; they fail** (`chords_outline` does not exist).

- [x] **Step 4: Implement.**
  - `combined.py`: move the loop bodies of `combined_chords` and `combined_lyrics` into
    `chords_outline(day, parts, sheet=PACKET) -> Outline` and
    `lyrics_outline(day, parts, sheet=PACKET_LYRICS) -> Outline`, building `OutlineBlock`s where the
    paragraphs are appended today. `combined_chords` becomes
    `return Built(chords_outline(day, parts, sheet).document(), ())`, and `combined_lyrics`
    the same. Keep both functions' docstrings and `Raises:`; the outline functions carry the
    same `Raises:`. The outline's `default_size` is what each function passes to `Document`
    today.
  - `text.py`: add `label_of(line: Line) -> str | None` with the body of
    `large_print._label_of` (it needs `check.is_label`; `compose` may import `check`). The
    body calls `_first_run`, which `large_print.py` also uses in many places: move
    `_first_run` to `text.py` as `first_run` and import it in `large_print.py`. In
    `large_print.py` delete `_label_of` and `_first_run`, import `label_of` and `first_run`,
    and use them. If the old functions carried a `# gremlin: pardon` comment, move the
    comment with the line. Add a test of `first_run` to `tests/unit/test_compose_text.py`.
  - `large_print.py`: add

    ```python
    def large_print_outline(packet: Document, layout: Layout) -> tuple[Outline, tuple[str, ...]]:
        """Return the large print copy of ``packet`` as blocks, and the build's notes."""
    ```

    with the loop of `large_print_copy`: for each rejoined paragraph, the paragraphs
    `placer.divided(large, titles)` returns become one block (kind and name as the cases
    above say). `large_print_copy` becomes: call it, then
    `Built(outline.document(), notes)`. Check by test that the document equals
    `replace(packet, paragraphs=..., left_behind={})` as before.
  - Export `OutlineBlock`, `BlockKind`, `Outline`, `chords_outline`, `lyrics_outline`,
    `large_print_outline`, `label_of` from `compose/__init__.py` where the package exports
    the like today.

- [x] **Step 5: Run** the new file and the four existing ones; all pass. Lint, mypy,
  lint-imports.

- [x] **Step 6: Commit** `feat(compose): hand over a combined file as an outline of blocks`.

> **As built (`4ed056e`):** diverged — the tests were written after the code, and `test_compose_outline.py` builds its own small parts instead of sharing the combined tests' fixtures; reason: implementer's choice, behavior as planned.

---

### Task 2: Reading a drawn file (`fit/landing.py`) and the simulated renderer

**Files:** `pyproject.toml`, `src/songsheets/fit/__init__.py`, `fit/landing.py`,
`tests/fit_helpers.py`, `tests/unit/test_fit_landing.py`, `tests/unit/test_fit_helpers.py`,
`tests/fitness/test_pure_imports.py` (step 1).

- [x] **Step 1: The layer.** In `pyproject.toml`'s layers contract add the line
  `"songsheets.fit",` between `"songsheets.commands",` and
  `"songsheets.compose | songsheets.compare",`. Run
  `uv run pytest tests/fitness -n auto -q --no-testmon` through the lock. It fails until
  `tests/fitness/test_pure_imports.py` is changed (the file names modules in three places):
  in `test_the_real_rules_are_the_six_modules_and_the_placement_pair` add `"fit"` to the set
  of names; in `test_each_module_may_import_the_lower_layers` add `"fit"` to the expected
  sets of `commands` and `cli`, and add a case for `"fit"` whose set is the one of
  `"commands"` less `"fit"` (every module below `fit`). Make no other change there; say so in
  the commit body.
  `fit/__init__.py` must exist in this task, or the test of a module with no file fails.

- [x] **Step 2: `fit/landing.py`.** Spec section 2.

```python
class FitError(Exception):
    """Fitting cannot go on: a render failed, or the drawn text is not the document's."""


@dataclass(frozen=True)
class Row:
    """One drawn line of text: its page (from 1), column (from 0) and baseline (millipoints)."""

    page: int
    column: int
    baseline: int


@dataclass(frozen=True)
class Landing:
    """Where one line of the document was drawn: its rows, first to last (never empty)."""

    rows: tuple[Row, ...]

    @property
    def first(self) -> Row: ...
    @property
    def last(self) -> Row: ...


@dataclass(frozen=True)
class Measured:
    """A drawn document: its page count and where every line with text landed."""

    page_count: int
    landings: Mapping[tuple[int, int], Landing]  # (paragraph index, line index), from 0
    columns: int
    column_top: int      # millipoints from the page top to the text area
    column_height: int   # millipoints

    def slot(self, row: Row) -> int:
        """Return the row's column counted through the file: page 1's first column is 0."""
        return (row.page - 1) * self.columns + row.column


def text_area(page: PageSetup, footer: Footer | None) -> tuple[int, int, int | None]:
    """Return the text area's top and height, and the footer's band, all in millipoints."""


def measured(document: Document, pages: Sequence[Page]) -> Measured: ...
```

  Rules, each one a test:

- **Footer band.** With a footer, `band = (page_height - footer_distance) * 50 -
    max_size * 1000`, where `max_size` is the largest of the footer's run sizes and its page
    number size (points). A character whose baseline is greater than `band` is the footer's
    and is skipped. With no footer, `band` is `None` and nothing is skipped.
- **Text area.** `top = margin_top * 50`. `bottom = (page_height - margin_bottom) * 50`
    with no footer; with one, the smaller of that and `band - max_size * 150` (the footer's
    line is about 1.15 of its size tall). `height = bottom - top`.
- **Column of a character.** As `compare._Columns` (read it, do not import it): with
    `count = max(page.columns, 1)`, `inside = page_width - margin_left - margin_right`,
    `width = (inside - (count - 1) * column_gap) // count`, `first = margin_left * 50`,
    `pitch = (width + column_gap) * 50`, `half_gap = column_gap * 50 // 2`: the column is
    `min(max((left - first + half_gap) // pitch, 0), count - 1)`.
- **The walk.** `drawn` is every character of every page, in order, that is not white
    space (`char.text.isspace()`) and not in the footer band. For each paragraph and line in
    order, for each character of the line's text that is not white space: the next drawn
    character must have the same text, or `FitError(f"paragraph {p + 1}, line {l + 1} was not
    drawn as the file has it")`. Running out of drawn characters is the same error. Drawn
    characters left over at the end: `FitError("more text was drawn than the file holds")`.
- **Rows.** A line's first character starts its first row. A later character starts a new
    row when its page or column differs from the current row's, or its baseline is more than
    5,500 millipoints below the current row's; otherwise it joins the row, whose baseline
    becomes the larger of the two (a superscript sits higher than its line and must not make
    a row of its own). A line with no character that is not white space gets no landing.
- `page_count = len(pages)`.

- [x] **Step 3: `tests/fit_helpers.py`**, the simulated renderer (spec section 11).

```python
def simulate(
    document: Document, *, rows: int, width: int = 60, footer_first: bool = False
) -> tuple[Page, ...]:
    """Lay ``document`` out in columns of ``rows`` lines and return the pages a render would."""


class SimMeasure:
    """A ``measure`` for the passes: simulates, measures, and counts its calls."""

    def __init__(self, *, rows: int, width: int = 60, fail_at: int | None = None) -> None: ...
    calls: int
    def __call__(self, document: Document) -> Measured: ...
```

  The layout rule, exactly:

- A row is told from the next one only when two baselines differ by more than 5,500
    millipoints (the rule of `measured`). Tests that count rows of a wrapped line use
    `rows` of 100 or less, so that `pitch` is above 5,500 for both page setups used here.
- A cursor holds `(page, column, row)`, starting at `(1, 0, 0)`.
- A paragraph with `column_break_before` moves the cursor to row 0 of the next column
    (past the last column: the next page's first column) before its lines.
- Each line takes rows one at a time. A line with no text takes one row and draws nothing.
    A line with text is cut into pieces of `width` characters (spaces counted); each piece
    takes one row. Before a row is used, if `row == rows` the cursor moves to row 0 of the
    next column.
- Row `r` of a column has baseline `top + (r + 1) * pitch - pitch // 4`, where
    `(top, height, _) = text_area(document.page, document.footer)` and
    `pitch = height // rows`.
- Each character of a piece that is not a space is a `Char(text, left, left + 1000,
    baseline, "ArialMT", run size)` with `left = <column's left edge> + index_in_piece * 1000`;
    the column's left edge is `first + column * pitch_x` from the column rule of Step 2.
- Paragraph spacing is ignored.
- The pages run from 1 to the last page the cursor used. With a footer, each page also
    holds the footer's characters (its center runs' text, then the page number), at baseline
    `(page_height - footer_distance) * 50 - 1500`, before the body's characters when
    `footer_first`, else after them.
- `SimMeasure.__call__` raises `FitError("simulated failure")` on call number `fail_at`.

  Block builders, also in `tests/fit_helpers.py`, so every pass test reads the same way:

```python
def date_block() -> OutlineBlock                      # one paragraph, one line, 8 pt after
def section_block(heading: str, *, text: Sequence[str] = (), note: str | None = None) -> OutlineBlock
    # as readings.section_lines builds it: "<heading>:" bold, " <ref> " regular, "ESV" 10 pt;
    # each text item one regular line; "All: " as a bold first run when an item starts so
def song_block(title: str, sections: Sequence[tuple[str, int]], *, column_break: bool = True,
               ccli: bool = True) -> OutlineBlock
    # ONE paragraph (a song's chart), with column_break_before = column_break
    # title (bold 16), authors (italic 10), blank 7 pt; per section: label (bold 12), then
    # that many pairs of a chord line (bold "G    C") and a lyric line ("lorem ipsum dolor"),
    # then a blank 7 pt; last a blank 7 pt and "CCLI Song # 0" at 6 pt when ccli.
    # NOTE: the last section's own blank line is the CCLI blank line; do not add a second.
def lyrics_song_block(title: str, stanzas: Sequence[int], *, column_break: bool = True) -> OutlineBlock
    # ONE paragraph, as lyrics_block makes it: title (bold), authors (italic 10), blank 7 pt;
    # then stanzas of that many regular lines (a stanza's lines are text lines), one blank
    # line between stanzas; last a blank line and "CCLI Song # 0" at 6 pt
def reading_block(reference: str, lines: int, *, heading: str | None = None) -> OutlineBlock  # lyrics
def hymn_block(title: str, number: str) -> OutlineBlock                                        # lyrics
def outline_of(blocks: Sequence[OutlineBlock], sheet: SheetProfile = PACKET) -> Outline
    # page_setup(sheet), a footer of "CCLI License # 00000" at 6 pt with a 6 pt page number
```

  `tests/unit/test_fit_helpers.py` checks the simulation itself: a document of `rows + 1`
  one-row lines puts the last line in column 1; a column break moves to the next column; a
  line of `width + 1` characters takes two rows; the third column's worth of lines is on
  page 2; the footer's characters are first on each page with `footer_first`.

- [x] **Step 4: `tests/unit/test_fit_landing.py`.** One written out:

```python
class TestMeasured:
    def test_a_line_past_the_column_lands_in_the_next_one(self):
        """When a file is one line longer than a column, measured should land it in column 1.

        Function under test: :func:`songsheets.fit.landing.measured`
        """
        # Arrange
        outline = outline_of([song_block("Lorem One", [("Verse 1", 2)], column_break=False)])
        document = outline.document()
        lines = len(document.paragraphs[0].lines)

        # Act
        found = measured(document, simulate(document, rows=lines - 1))

        # Assert
        last = found.landings[(0, lines - 1)]
        assert (last.first.page, last.first.column) == (1, 1)
        assert found.page_count == 1
```

  Cases: a blank line has no landing; a wrapped line has two rows; a line that wraps across
  a column's end has rows in two columns; a file of three columns' worth has `page_count ==
  2` and a landing on page 2; the footer is set aside both with `footer_first` and without;
  a document with no footer is measured; a drawn character changed (`replace` one `Char`'s
  text) raises `FitError` naming `paragraph 1, line` and holding none of the line's words; a
  character missing at the end raises; an extra character raises; a character 4,000
  millipoints above its row (a superscript) joins the row, and one 6,000 below starts a new
  row; `slot` of page 2 column 1 with two columns is 3; `text_area` with and without a
  footer.

- [x] **Step 5: Run** `tests/unit/test_fit_landing.py tests/unit/test_fit_helpers.py` and
  `tests/fitness`; lint, mypy, lint-imports.

- [x] **Step 6: Commit** `feat(fit): read where each line of a drawn file landed`.

> **As built (`d972883`):** diverged — the tests were not seen failing before `landing.py` existed; `tests/fitness/test_pure_imports.py` gained the `fit` layer in its expected sets; `simulate` moves to the next column for a column break even at row 0; reason: implementer's reading of the task text.

---

### Task 3: The changes to a block (`fit/steps.py`)

**Files:** `src/songsheets/fit/steps.py`, `tests/unit/test_fit_steps.py`.

Every function is pure and returns a new `OutlineBlock`, or `None` when it has nothing to change.
Line predicates: `check.is_chord_line`, `check.is_ccli_line`, `compose.label_of`; a line is
blank when its runs hold no text but spaces.

- [x] **Step 1: Write the tests first** (cases under each function), then implement.

```python
Spot = tuple[int, int]  # (paragraph index in the block, line index)

def division_points(block: OutlineBlock, *, stanzas: bool) -> tuple[Spot, ...]:
    """Return the lines a song may be divided before, in order (never its first line)."""
```

  With `stanzas=False`: every line where `label_of(line)` is a label. With `stanzas=True`:
  every line with text whose line before, in the same paragraph, is blank, except a CCLI line
  (`is_ccli_line`). The block's very first line with text is never one. A block that is not a
  `SONG` has none. (A lyrics song has a blank line above its CCLI line; dividing there would
  leave the CCLI line alone in a column.)
  Cases: a chart of three sections gives its second and third labels, and its first too when
  the title is above it; a lyrics song of three stanzas (it has a blank line under its
  header) gives all three stanza starts and not its CCLI line; a section block gives `()`;
  points in a block already divided into two paragraphs name the right paragraph.

```python
def close_heading(block: OutlineBlock) -> OutlineBlock | None:
    """Start a section's text on its heading's line (spec 3, fix a)."""
```

  For a `SECTION` whose first paragraph has two lines or more: lines 0 and 1 become one line,
  `line_of([*line0.runs, Run(" ", <body size of line1's first run>), *line1.runs],
  line1.break_size, ...)` keeping line 1's break format. Otherwise `None`.
  Also `None` when line 1 is an All line (its first run is bold and its text starts with
  `All:`): the congregation's part always starts a line (spec decision F7).
  Cases: heading and two text lines become two lines, the first holding both texts with one
  space between; a heading alone gives `None`; a `SONG` gives `None`; a section whose first
  text line starts with `All:` gives `None`.

```python
def without_edge_blanks(block: OutlineBlock) -> OutlineBlock | None:
    """Remove a song's header blank line and its CCLI blank line (spec 3, fix b)."""
```

  Header blank line: the first blank line of the block's first paragraph, when a line with
  text follows it. CCLI blank line: in the block's last paragraph, the blank line directly
  above the last line with text, when that last line `is_ccli_line`. A song with neither
  gives `None`. No other line changes.
  Cases: both removed; a song with no CCLI line loses only the header one; a second call
  gives `None`; every label, chord and lyric line is still there in order.

```python
def divided(block: OutlineBlock, spot: Spot) -> OutlineBlock:
    """Divide a song before ``spot``: the part from there on starts a new column."""
```

  With a line index of 1 or more: `docx_io.split_paragraph(paragraph, line)` replaces the
  paragraph by its two parts (the blank line above the spot stays at the end of the first).
  With line index 0: that paragraph gets `column_break_before=True`.
  Cases: the first part ends with the blank line and the second starts with the label and a
  column break; spacing and line spacing are kept; dividing at line 0 of a second paragraph.

```python
def with_break(block: OutlineBlock) -> OutlineBlock         # column_break_before on its first paragraph
def without_break(block: OutlineBlock) -> OutlineBlock | None   # None when it has none
def run_together(block: OutlineBlock) -> OutlineBlock | None:
    """Join a reading's neighboring text lines into prose (spec 4, step 1)."""
```

  For a `SECTION`: the text lines are lines 1 onward of its first paragraph. A text line is
  an *All line* when its first run is bold and its text starts with `All:`. Going down the
  text lines, a line is joined to the one before it (a `Run(" ", size)` between, `size` the
  size of the later line's first run; the earlier line's runs first, the later line's break
  format kept) unless it is an All line or the one
  before it is. `None` when no two lines were joined.
  Cases: three plain lines become one, superscript verse numbers still superscript runs;
  `plain, All, plain, plain` becomes `plain`, `All`, `plain plain`; one text line gives
  `None`; a heading is never joined onto.

```python
BOOKS: Mapping[str, str]   # "Genesis": "Gen.", ... exactly the table of spec section 4
def abbreviated(block: OutlineBlock, column_width: int) -> OutlineBlock | None:
    """Abbreviate book names in a heading wider than the column (spec 4, step 2)."""
```

  For a `SECTION` whose line 0 is wider than `column_width` (sum of
  `compose.text.run_width` over its runs): the reference is the one run that follows the
  bold label run, and only when a run at a smaller size (the translation) follows it; a
  heading with a note and no reading has no reference and is left. In the reference, going
  from left to right, replace the first book name of `BOOKS` found as a whole word
  (`(?<![\w.])Name(?!\w)`), measure again, and repeat until the line fits or no name is
  left. `None` when nothing was replaced. A character `run_width` cannot measure
  (`metrics.UnknownCharacterError`) ends the step with `None`: fitting never stops a build.
  The table also holds `Esther: Esth.`, `Song of Solomon: Song of Sol.` and `James: Jas.`.
  `Psalms` and `Psalm` both become `Ps.`; longer names are tried before shorter ones, so
  `1 Corinthians` is not read as `Corinthians`.
  Cases: `Reading: Luke 2:20; 2 Corinthians 5:19 ESV` at a narrow width becomes
  `... 2 Cor. 5:19 ...`; a heading that fits gives `None`; a wide heading with no book in
  the table gives `None`; the bold label is never changed.

```python
def blank_before(block: OutlineBlock, size: float) -> OutlineBlock
    # a paragraph of one empty Line(break_size=size), spacing_after=0, line_spacing=240, first
def right_column(block: OutlineBlock, spot: Spot, spacer_pt: float) -> OutlineBlock:
    """Put the text from ``spot`` on into the column after the next (spec 5)."""
```

  `right_column`: divide at `spot` as `divided` does (when the line index is 0 only set the
  break), then put, directly before the paragraph that now starts at the spot, a paragraph
  `Paragraph((Line((), spacer_pt),), column_break_before=True)` with the default spacing.
  Cases: three paragraphs come out of one (first part, spacer with a break, second part with
  a break); at line 0 of a block's only paragraph two come out.

- [x] **Step 2: Run** `tests/unit/test_fit_steps.py`; lint, mypy, lint-imports.

- [x] **Step 3: Commit** `feat(fit): add the layout changes a pass can make to a block`.

> **As built (`73110d7`):** diverged — `abbreviated` acts only on a heading whose line 0 has three runs or more (bold label, reference, smaller translation); `close_heading` and `run_together` leave a line with no words alone; `BOOKS` holds the spec's table only (no entry for Joel, Amos, Jonah, Titus, Jude); reason: implementer's reading of the spec, same behavior on the files the composers build.

---

### Task 4: The first pass (`fit/passes.py`)

**Files:** `src/songsheets/fit/passes.py`, `src/songsheets/fit/__init__.py`,
`src/songsheets/compose/model.py` (`is_layout_note` only), `tests/unit/test_fit_first_pass.py`,
`tests/unit/test_compose_model.py` (one case). Spec sections 3 and 7.

- [x] **Step 1: The shared machinery**, all in `passes.py`:

```python
Measure = Callable[[Document], Measured]

FIRST_PASS_RENDERS = 20
SECOND_PASS_RENDERS = 16
SPREAD_RENDERS = 6
FIT_TIME_LIMIT_S = 300.0


@dataclass(frozen=True)
class Fitted:
    """A fitted file: its document, what fitting did, and how many renders it took."""

    document: Document
    notes: tuple[str, ...]
    renders: int


class _Spent(Exception):
    """The render bound or the time limit is reached."""


class _Meter:
    """Counts renders, and refuses one past a bound or past the time limit."""

    def __init__(self, measure: Measure, clock: Callable[[], float]) -> None: ...
    renders: int
    def allow(self, more: int) -> None        # sets the bound to renders + more
    def __call__(self, outline: Outline) -> Measured   # raises _Spent; else measures
```

  `_Meter.__call__` raises `_Spent` before measuring when `renders` has reached the bound
  set by the last `allow`, or when `clock() - started >= FIT_TIME_LIMIT_S`. A `FitError`
  from `measure` passes through.

  Positions. `_spans(outline) -> list[range]`: for each block, the indexes its paragraphs
  have in `outline.document().paragraphs`. A **group** is a maximal run of paragraphs that
  starts at paragraph 0 or at a paragraph with `column_break_before`, and ends before the
  next such paragraph; the helpers below take it as a `range` of document paragraph indexes.
  A group's **key** is `(block index, paragraph offset in the block)`
  of its first paragraph; keys stay true when a later paragraph is divided. A group with no
  landing at all (the blank paragraph of section 5) is skipped everywhere. `measured`
  and `_spill` use document paragraph indexes; `division_points` and `divided` use indexes
  inside a block. Turn one into the other with `_spans`: `offset = p - spans[block].start`.
  `_State` (the sets named below) is a plain class, not a dataclass: the dataclass rule of
  the Global Constraints does not fit it.

```python
def _too_long(group, measured) -> bool
    # the slot of its last landing's last row is greater than the slot of its first landing's
    # first row
def _overflow(group, measured) -> int
    # how many distinct rows (page, column, baseline) of its landings have a slot greater
    # than the group's first slot
def _spill(group, measured) -> tuple[int, int]
    # the first (paragraph, line) of the group with any row in a slot after the first slot
def parted_pairs(document, measured) -> list[tuple[int, int]]
    # every (paragraph, line) of a chord line (check.is_chord_line) whose next line in the
    # same paragraph has text, is not a chord line, and has its first row in another slot
    # than the chord line's first row
def crossings(outline, measured, *, stanzas) -> int
    # the limits of rules 9d as a count: the parted pairs, plus, for each SONG block, each
    # place where a line with text starts in another slot than the line with text before it
    # in the block (or a line's own rows are in two slots) and the later line is neither a
    # division point nor the first line of a paragraph with a column break
```

- [x] **Step 2: The pass.**

```python
def _first_pass(
    outline: Outline, meter: _Meter, notes: list[str], *, stanzas: bool
) -> tuple[Outline, Measured]:
```

  State: `tried: dict[key, set[str]]`, `saved: dict[key, Outline]` (the outline before fix a
  touched that group), `given_up: set[key]`, `closed: set[int]` and `trimmed: set[int]`
  (block indexes fix a and fix b changed; the second pass reads them, so return them or keep
  them on a small state object).

  Loop:

  1. `measured = meter(outline)`, unless the outline is the one measured last (a round that
     gave a group up changes nothing; do not draw it again). On `_Spent`: add the note
     `column fitting stopped after <renders> renders; check the layout` (when the time limit
     ended it: `column fitting stopped after <whole seconds> seconds; check the layout`,
     where `<whole seconds>` is `int(clock() - started)`; `_Spent` carries which). Return the
     last outline that was measured, with its measurement, and with the notes it had when it
     was measured: drop the notes of the fix that made the outline that was not drawn. If not
     even one render was allowed, raise `FitError("no render was possible in the time
     allowed")`.
  2. Take the first group, in file order, whose key is not in `given_up` and that
     `_too_long`. With none: return `(outline, measured)`.
  3. Choose the fix:
     - **a**: `"a" not in tried[key]`, `_overflow` is 1 or 2, and some `SECTION` block of the
       group has `close_heading(block)` not `None`. Save the outline under `saved[key]` if
       not saved yet, replace each such block, add its index to `closed`, note
       `started the text on the heading's line: <block name>` for each.
     - **b**: else `"b" not in tried[key]`, `_overflow` is 1 or 2, and some `SONG` block of
       the group has `without_edge_blanks(block)` not `None`. Save as above, replace each,
       add to `trimmed`, note `removed the blank lines at the edges of <name>`.
     - **c**: else. If `saved` holds this key: put back the saved blocks of this group
       (every block index the group covers), take them out of `closed` and `trimmed`, and
       drop the notes a and b added for this group (keep each fix's notes in a list on the
       state so they can be dropped). Then, with `(p, l) = _spill(...)` read from the
       measurement in hand (when blocks were put back, measure again first: one more
       `meter(outline)`, since the lines moved) and `block` the block that holds `p`:
       - `block` is a `SONG` and the group's first paragraph is not one of its paragraphs:
         `with_break(block)`; note `moved <name> to the next column`.
       - `block` is a `SONG` that starts the group: take the last of
         `division_points(block, stanzas=stanzas)` that is at or before `(p, l)` and after
         the group's first line. With one: `divided(block, spot)`; note `divided <name>
         before <label>` where `<label>` is `label_of` of that line, or `a stanza` when
         `stanzas`. The song's first division point is never used (the title and header
         would be left alone at the bottom of a column); a song with no other point at
         or before the spill has none to use. With none: if a parted pair lies in the group, `divided(block, <the
         chord line's spot>)` and note `divided <name> inside a section, before a chord
         line`; else add the key to `given_up` and note `<name> is too long for one column
         and has no section label to divide at; check the layout`.
       - `block` is not a `SONG`: if a `SONG` block starts later in the same group, that
         song gets `with_break` and the note `moved <name> to the next column`; else add the
         key to `given_up` and note `<block name> runs on into the next column; check the
         layout`.
     Add the fix's letter to `tried[key]`. Fix c may run on one key more than once (a song
     divided once can still be too long in its first part, or a moved song leaves a section
     that still runs on), but each run adds a column break, divides at an earlier point or
     gives the key up, so the loop ends.
  4. Go to 1.

  Both notes that end in `check the layout` must be layout notes: in `compose/model.py`
  change `is_layout_note` to `note.endswith(TOO_WIDE) or note.endswith(CHECK_THE_LAYOUT)`
  with `CHECK_THE_LAYOUT = "check the layout"`, and add the case to
  `tests/unit/test_compose_model.py`.

```python
def fit_chords(
    outline: Outline, measure: Measure, *, clock: Callable[[], float] = time.monotonic
) -> Fitted:
    """Fit a combined chords file or a large print copy (spec sections 3 to 5)."""
```

  It first gives the first paragraph of every `SONG` block after the first a column break
  (`with_break`): the chords outline has them already, the large print outline has none.
  In this task it then runs the first pass only (`meter.allow(FIRST_PASS_RENDERS)`), and returns
  `Fitted(outline.document(), tuple(notes), meter.renders)`. Tasks 5 and 6 add the rest.
  Export `fit_chords`, `Fitted`, `FitError`, `Measure`, `Measured` from `fit/__init__.py`.

- [x] **Step 3: Tests**, all with `SimMeasure` and the block builders. One written out:

```python
class TestFirstPass:
    def test_a_group_one_line_too_long_is_closed_up_at_its_heading(self):
        """When a column is one line too long, fit_chords should start the text on the heading.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        blocks = [
            date_block(),
            section_block("CTW", text=["Lorem ipsum dolor."]),
            song_block("Lorem One", [("Verse 1", 3)], column_break=False),
        ]
        outline = outline_of(blocks)
        total = sum(len(p.lines) for p in outline.document().paragraphs)
        measure = SimMeasure(rows=total - 1)

        # Act
        fitted = fit_chords(outline, measure)

        # Assert
        assert fitted.notes == ("started the text on the heading's line: CTW",)
        assert measure.calls == 2
        assert not parted_pairs(fitted.document, measure(fitted.document))
        assert all(not p.column_break_before for p in fitted.document.paragraphs)
```

  Cases (each also asserts no parted pair in the result):

- a file that already fits: one render, no notes, the document unchanged;
- two lines too long with a section and a song: fix a, then fix b; both notes; no label,
    chord or lyric line removed;
- one line too long with no section in the group: fix b alone;
- too long by three lines, first song under the date and a section: the song is moved,
    `moved Lorem One to the next column`, and fixes a and b are not tried;
- a and b tried and not enough: both are put back (the heading is on its own line again,
    the blank lines are back, their notes are gone) and the song is moved or divided;
- a song alone in its column and longer than it: divided before the label of the section
    that crosses the column's end; the blank line stays at the bottom of the first part;
- a song three columns long: divided twice;
- a song of one long section, with a chord line at the column's end: divided before that
    chord line, with its note;
- the same with the column's end between a lyric line and the next chord line: left, with
    the `has no section label` note, and the pass ends (the group is not looked at again);
- a section that runs on, last in its group: the `runs on` note, and the pass ends;
- a section that runs on with a song after it in the group: the song is moved;
- `SimMeasure(fail_at=2)`: `FitError` comes out of `fit_chords`;
- a `clock` that returns 0.0 for the first two calls and 300.0 after that, on a file that
    needs a fix: the first layout is returned, without the notes of the fix, with the
    `stopped after 300 seconds` note;
- a large print outline (no song has a break): every song after the first gets one
    before the first render;
- a song whose spill is inside its first section: not divided before its first label;
    treated as having no label to divide at;
- a file that needs more than 20 renders (many songs, each one section too long):
    `measure.calls == 20` and the `stopped after 20 renders` note.

- [x] **Step 4: Run** `tests/unit/test_fit_first_pass.py tests/unit/test_compose_model.py`;
  lint, mypy, lint-imports.

- [x] **Step 5: Commit** `feat(fit): first pass, every song at the top of a column`.

> **As built (`98a68cc`):** diverged — `_first_pass(outline, meter, state, *, stanzas)` keeps its notes and the closed and trimmed sets on a `_State` object; the tests were written with the code, not before it; when a section spills, a song counts as later in the group only if its first paragraph is in the group after the spill block; reason: implementer's reading, same behavior as the spec's section 3.

---

### Task 5: The second pass and the lone last column

**Files:** `src/songsheets/fit/passes.py`, `tests/unit/test_fit_second_pass.py`.
Spec sections 4 and 5.

- [x] **Step 1: Eligibility.**

```python
def _used(measured: Measured) -> dict[int, int]
    # slot -> (largest baseline of any row in the slot) - measured.column_top
def _second_pass_is_due(measured: Measured) -> bool
```

  True when `page_count >= 2`, and with `last` the slots of the last page and `earlier` every
  slot before them (an earlier slot with no text counts as wholly free):
  `sum(used[s] for s in last) < measured.column_height` and
  `sum(column_height - used.get(s, 0) for s in earlier) >= sum(used[s] for s in last)`.

- [x] **Step 2: The steps.** `_second_pass(outline, measured, meter, state, notes)`
  returns `(outline, measured)`. `base = crossings(outline, measured, stanzas=False)` and
  `pages = measured.page_count`. Build the candidates lazily, in this order, each a
  `(block index, change, note)`:
  1. each `SECTION` with `run_together(block)` not `None`: `ran the reading together:
     <name>`;
  2. each `SECTION` with `abbreviated(block, outline.sheet.column_width)` not `None`:
     `abbreviated the reference of <name>`;
  3. each `SECTION` not in `closed` with `close_heading(block)` not `None`;
  4. each `SONG` not in `trimmed` with `without_edge_blanks(block)` not `None`;
  5. each `SONG`, from the last block to the first, with `without_break(block)` not `None`:
     `<name> starts under the item before it`.

  A candidate is worked out against the outline as it stands when its turn comes (an
  earlier step may have changed the block). For each: apply it, `m = meter(new)`. For a
  step of kind 5, if `crossings(new, m, stanzas=False) > base`: find the song's first line
  that is in a later slot than the song's first line, take the last division point at or
  before it and after the song's first line, `divided` there, and measure once more; with
  no such point the step fails. Then:
  - `crossings(new, m, stanzas=False) > base`: the step is dropped (outline and notes as
    before it);
  - else keep it (outline, note); if `m.page_count < pages`: add `the second pass saved a
    page: <pages> pages to <m.page_count>` and return `(new, m)`.

  When the candidates run out, or `_Spent` is raised: return the outline and measurement
  the pass was given, drop every note the pass added, and add `the second pass was tried
  and undone: the page count stayed at <pages>`. A pass with no candidate at all adds no
  note.

- [x] **Step 3: The lone last column.** `_lone_column(outline, measured, meter, notes)`:
  when `page_count >= 2` and every row on the last page is in column 0: find the first
  `(p, l)` with a landing whose first row is on the last page. If `l == 0`, or `(p, l)` is
  a division point of its `SONG` block: apply `right_column(block, spot,
  outline.sheet.spacer_pt)`, measure; keep it when the page count is the same and that line
  (found again in the new document: it is the first line of the paragraph after the blank
  one) is now in column 1 of the last page, with `the last page's one column was moved to
  the right`; otherwise undo. Any other line: `the last page holds one column; check the
  layout`. `_Spent` here leaves the layout as it was, with no note.

- [x] **Step 4: Wire `fit_chords`:**

```python
meter.allow(FIRST_PASS_RENDERS);  outline, m = _first_pass(...)
if _second_pass_is_due(m):
    meter.allow(SECOND_PASS_RENDERS);  outline, m = _second_pass(...)
meter.allow(1);  outline, m = _lone_column(...)
```

- [x] **Step 5: Tests** (`SimMeasure`). One written out:

```python
class TestSecondPass:
    def test_a_reading_is_run_together_first_and_the_pass_stops_when_a_page_is_saved(self):
        """When joining one reading saves the page, fit_chords should stop there.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange: columns of 20 rows, two columns to a page
        blocks = [
            date_block(),
            section_block("CTW", text=[f"Lorem ipsum {n}." for n in range(21)]),
            song_block("Lorem One", [("Verse 1", 1)]),
            song_block("Lorem Two", [("Verse 1", 1)]),
            song_block("Lorem Three", [("Verse 1", 1)]),
        ]
        measure = SimMeasure(rows=20)

        # Act
        fitted = fit_chords(outline_of(blocks), measure)

        # Assert
        assert fitted.notes == (
            "CTW runs on into the next column; check the layout",
            "ran the reading together: CTW",
            "the second pass saved a page: 3 pages to 2",
        )
        assert measure(fitted.document).page_count == 2
```

  Why this file: the date and `CTW` (22 lines) are 23 lines, so `CTW` runs three lines into
  column 1 and the first pass gives the group up. Each song is 8 lines and starts a column,
  so the songs are in columns 2, 3 and 4 and the file has 3 pages. The last page holds one
  short song, and column 1 has 17 free rows, so the second pass is due. Running the 21 text
  lines together makes `CTW` 6 or 7 rows, so the three songs take columns 1, 2 and 3.

  Build each case from the builders so the row arithmetic is plain in the test. Cases:

- `_second_pass_is_due`: one page, false; last page with a full column and a half, false;
    last page nearly empty but earlier pages full, false; last page with three lines and
    earlier free rows, true;
- the first reading is not enough and the second is: two `ran the reading together`
    notes, then the saved note; no later step is tried (count the renders);
- readings are not enough, a heading close-up saves it;
- only removing a song's break saves it: `<song> starts under the item before it`, and
    the song is divided before a label when it crosses the column's end;
- a step that would part a pair is dropped and the next one tried;
- nothing saves the page: the result is the first-pass document exactly, with the one
    `tried and undone` note;
- the bound: more than 16 candidates, none saves a page: 16 renders in the pass, undone;
- sections closed in the first pass are not candidates again;
- lone column: two pages, the second holding one short song in its left column: moved
    right, the page count the same, the song's title in column 1; one page: nothing; last
    page with both columns: nothing; last page starting in the middle of a section: the
    `holds one column` note; a move that would add a page is undone;
- after every case: `crossings` of the result is no more than of the first-pass layout.

- [x] **Step 6: Run** `tests/unit/test_fit_second_pass.py tests/unit/test_fit_first_pass.py`;
  lint, mypy, lint-imports.

- [x] **Step 7: Commit** `feat(fit): second pass and the lone last column`.

> **As built (`947fea9`):** diverged — step 5 never divides a song before its first division point (the rule of spec 3c), and drops the step without a second render when no other point is left; the passes take the `_State` object, not a notes list; six first-pass tests now call the first pass alone through a local helper; reason: the spec's 3c rule, and `fit_chords` now running all three parts.

---

### Task 6: The combined lyrics file

**Files:** `src/songsheets/fit/passes.py`, `fit/__init__.py`,
`tests/unit/test_fit_lyrics.py`. Spec section 6.

- [x] **Step 1: Implement.**

```python
def fit_lyrics(
    outline: Outline, measure: Measure, *, clock: Callable[[], float] = time.monotonic
) -> Fitted:
    """Fit a combined lyrics file: the first pass, then spread the page (spec section 6)."""
```

  `meter.allow(FIRST_PASS_RENDERS)`; `_first_pass(..., stanzas=True)`. No column break is
  added first: `lyrics_outline` starts every song printed in full with one. Fix a finds
  nothing (a heading is its own paragraph); fix b applies as in the chords file, since a
  slide lyrics sheet has a header blank line and a CCLI blank line; the blank lines between
  stanzas are never removed. Then
  `meter.allow(SPREAD_RENDERS)` and `_spread`:

- `starts(o, m)`: for each block, the slot of its first landing's first row.
- Candidates: the indexes of every `READING` and `HYMN` block whose first row is not the
    highest row of its slot (some landing of an earlier paragraph has a row in the same
    slot).
- `with_blanks(k)`: the outline with `blank_before(block, outline.sheet.body_pt)` on the
    first `k` candidates.
- `passes(k)`: `m2 = meter(with_blanks(k))`; true when `m2.page_count == m.page_count`,
    `starts` is the same list as before, and `crossings(..., stanzas=True)` is no greater.
- No candidates: done. Try `k = n`. If it passes, keep it. Else `low, high = 0, n` and
    while `high - low > 1`: try the middle; a pass raises `low`, a fail lowers `high`. Keep
    `low`. On `_Spent` keep the best `k` that passed so far.
- Note, when `k >= 1`: `added <k> blank lines to spread the page` (`added 1 blank line to
    spread the page` for one).

- [x] **Step 2: Tests.** Cases: a file with room: every candidate gets a blank paragraph
  (one empty line at the body size, no space after), one render for the spread, the count
  in the note; a file where all would push a song to the next column: only the largest `k`
  that passes, found in no more than `ceil(log2(n)) + 1` renders in all (the first try counted);
  a lyrics song one line too long loses its edge blank lines and keeps every blank line
  between stanzas; a file where even one
  blank line moves a block: none, no note; a reading at the top of a column is not a
  candidate; a lyrics song longer than a column is divided before a stanza's first line
  with `divided <name> before a stanza`; a reading with `lyrics-heading` gets its blank
  line before the heading paragraph; the heading paragraphs are still one line each (the
  bulletin command depends on it).

- [x] **Step 3: Run** `tests/unit/test_fit_lyrics.py`; lint, mypy, lint-imports.

- [x] **Step 4: Commit** `feat(fit): fit the combined lyrics file and spread its page`.

> **As built (`21400c9`):** diverged — `fit_lyrics` (and `fit_chords`) raise `FitError("the file holds no text")` on an outline with no paragraphs, before any render; the spread is skipped when the first pass was stopped; reason: review of task 4, and a stopped first pass has no settled layout to spread.

---

### Task 7: The real renderer (`fit/rendering.py`)

**Files:** `src/songsheets/fit/rendering.py`, `fit/__init__.py`,
`tests/unit/test_fit_rendering.py`, `tests/integration/test_fit_rendered.py`,
`tests/fitness/test_fit_pure.py`. Spec section 7.

- [x] **Step 1: Implement.**

```python
def pick_engine() -> tuple[render.Engine, str | None]:
    """Return the program to fit with, and a note when it is not OnlyOffice."""


def render_measure(engine: render.Engine) -> Measure:
    """Return a ``measure`` that draws a document with ``engine`` and reads the pages."""
```

  `pick_engine`: OnlyOffice when `render.find_program(render.ONLYOFFICE)` and
  `fonts_folder()` both succeed; else LibreOffice when
  `render.find_program(render.LIBREOFFICE)` succeeds, with the note `fitted with
  LibreOffice, because OnlyOffice was not found; OnlyOffice may break pages differently`;
  else `FitError("neither OnlyOffice nor LibreOffice was found")`. Both lookups raise
  `render.ProgramMissingError` when missing (read `render/programs.py` and
  `render/onlyoffice.py` for the exact calls; do not change them). Import the two helpers
  by name: `from songsheets.render.onlyoffice import fonts_folder` and
  `from songsheets.render.process import work_folder`. `songsheets.render` does not
  re-export them, and mypy strict refuses `render.process.work_folder` there.

  `measure(document)`: inside `work_folder(quiet_removal=True)`: write
  `to_bytes(document)` to `<folder>/fit.docx`, `rendering = render.render(docx, folder,
  engine=engine)`, return `measured(document, rendering.pages)`. A `render.RenderError` or
  an `OSError` becomes `FitError(f"{engine.value} could not draw the file: {error}")`; a
  `DocxError` from `to_bytes` becomes a `FitError` too. Nothing else is caught. The folder is
  removed when the block ends, whatever happened; `render` runs every program inside its job
  object with its own time limit, so nothing is left running.

- [x] **Step 2: Unit tests** (`tests/unit/test_fit_rendering.py`), with `monkeypatch` on
  `render.find_program`, `fit.rendering.fonts_folder` and `render.render`: OnlyOffice
  found; the font index missing gives LibreOffice and the note; both missing raises
  `FitError`; a `RenderFailedError` from `render.render` becomes a `FitError` that names the
  engine; the work folder is gone after a success and after a failure (capture the folder
  path through the patched `render.render`).

- [x] **Step 3: The fitness test** `tests/fitness/test_fit_pure.py`: parse
  `fit/landing.py`, `fit/steps.py` and `fit/passes.py` with `ast` and assert none imports
  `subprocess`, `tempfile`, `pathlib`, `os`, `shutil` or `songsheets.render` other than
  `songsheets.render.positions` (for `Page` and `Char`). Follow the style of
  `tests/fitness/test_pure_imports.py`.

- [x] **Step 4: Integration tests** `tests/integration/test_fit_rendered.py`, with
  `pytestmark = pytest.mark.xdist_group(name="render")`, LibreOffice, building the Lorem
  service with `tests.service_folder.make_service` and its `lines=` argument, and the
  outlines with `commands.service` once Task 8 exists; in this task use
  `chords_outline`/`lyrics_outline` on parts built as `test_compose_outline.py` builds them:
  - `render_measure(Engine.LIBREOFFICE)` on a combined chords outline of two songs and a
    reading: every line with text has a landing; the second song's title is in column 1 of
    page 1; the date is in column 0.
  - the same on a combined lyrics outline.
  - `fit_chords` with the real measure on an outline whose one song has 12 sections of 4
    pairs (longer than a column): the result has no parted pair (`parted_pairs` on a fresh
    measurement) and a `divided ... before ...` note; `fitted.renders <= 37`.
  - one test marked `@pytest.mark.local`: the same `fit_chords` case with
    `Engine.ONLYOFFICE`.

- [x] **Step 5: Run** the three new test files and `tests/fitness`. The integration file
  renders about ten times: run it in the background with `timeout 900`. Lint, mypy,
  lint-imports.

- [x] **Step 6: Commit** `feat(fit): measure a document with OnlyOffice or LibreOffice`.

> **As built (`7c8a689`):** matches plan.

---

### Task 8: The commands

**Files:** `src/songsheets/commands/service.py`, `src/songsheets/commands/large_print.py`,
`tests/unit/test_command_service_fit.py`, `tests/unit/test_command_large_print.py`,
`tests/integration/test_command_service_rendered.py` (one test added; the existing test must
pass unchanged). Spec section 8.

- [x] **Step 1: `service.py`.**
  - `Planned` gains `fit_notes: tuple[str, ...] = ()` and `renders: int | None = None`
    (`None`: not fitted); `Plan.files` therefore carries one fitting entry per Word file.
  - `plan_service(..., measure: Measure | None = None, fit_note: str | None = None)`. Build
    `chords_outline(...)` and `lyrics_outline(...)` in place of `combined_chords` and
    `combined_lyrics`. With `measure is None`: `document = outline.document()` as today.
    With one:

    ```python
    try:
        fitted = fit_chords(outline, measure)          # fit_lyrics for the lyrics file
        document, notes, renders = fitted.document, fitted.notes, fitted.renders
    except FitError as error:
        document = outline.document()
        notes, renders = (f"column fitting was not done: {error}",), None
    ```

    `fit_note` (the LibreOffice note of `pick_engine`) goes first in each fitted file's
    notes. Layout notes among them (`is_layout_note`) are moved to `Plan.notes`, prefixed
    with the file's name and a colon, so they print under `check the layout:`.
  - `run_service(..., measure: Measure | None = None, fit_note: str | None = None)` passes
    them on, and after the hymnal line and the notes prints, for each Word file with
    `renders is not None` or with fit notes:

    ```text
    column fitting, <file name> (<n> renders):
      <note>
    ```

    All of it goes through `warn`, with the notes. `(1 render)` for one. The layout notes
    are not in this block (they are in `check the layout:`). With no other note:
    `column fitting, <file name> (<n> renders): nothing to change` on one line (`(1 render)`
    for one). A file that was not fitted because of an error prints
    `column fitting, <file name>:` and the `was not done` note under it.
  - `--no-fit` (`action="store_true"`, help `build without column fitting (no page is
    drawn before the files are written)`). `_run`: with `--no-fit`, `measure=None`; else
    `engine, note = pick_engine()` and `measure=render_measure(engine)`; a `FitError` from
    `pick_engine` gives `measure=None` and one warning `column fitting was not done:
    <error>`.
  - Update `COMMAND.description` with one sentence on fitting and `--no-fit`.

- [x] **Step 2: `large_print.py`.**
  - `plan_large_print(packet, layout, layout_name=LAYOUT_NAME, *, measure: Measure | None =
    None, fit_note: str | None = None)`: build with `large_print_outline`; when `measure`
    is given, `fit_chords` as above (same `FitError` handling); the returned `Planned`
    carries `fit_notes` and `renders`; the notes returned stay the build's own notes plus
    the layout notes of the fit.
  - `run_large_print(..., measure: Measure | None = None, fit_note: str | None = None)`:
    the measure is used only when `layout_file is None` after the look beside the packet.
    It prints the `column fitting, ...` block as `run_service` does (share one function,
    in `service.py`, and import it).
  - `--no-fit`, and `_run` picking the engine as in `service.py`, but only when the copy is
    to be fitted: not with `--no-fit`, not with `--layout`, and not when the
    `large-print.json` beside the packet exists. Move the packet-side lookup of
    `run_large_print` into a small helper that `_run` and `run_large_print` both call, so a
    layout that wins never prints a `column fitting was not done` warning.
  - Update `COMMAND.description`: a `large-print.json` wins; without one the columns are
    fitted.

- [x] **Step 3: Tests.** `tests/unit/test_command_service_fit.py` uses
  `tests.service_folder.make_service`, `monkeypatch` for `SONGS_ENV` and `CCLI_LICENSE_ENV`
  (see `tests/unit/test_command_service_build.py`), and `SimMeasure`:
  - `plan_service` with no `measure`: the two Word files' bytes equal those of
    `plan_service` before this task (compare with `to_bytes(combined_chords(...).document)`
    built from the same parts, or pin by building twice, once through each path);
  - with `SimMeasure(rows=200)`: bytes unchanged for the chords file, `renders == 1`, no
    notes; the lyrics file gains its blank lines when it has candidates;
  - with a `SimMeasure` small enough that the song is too long: the chords file's bytes
    differ and its notes hold a `divided` or `moved` note;
  - with `SimMeasure(rows=200, fail_at=1)`: bytes as unfitted, the `column fitting was not
    done: simulated failure` note, `renders is None`;
  - `run_service` prints `column fitting, 1-4-26 chords.docx (1 render): nothing to change`;
    prints the notes indented under the heading; prints a layout note under `check the
    layout:` with the file's name;
  - `main(["service", str(description), "--no-fit"])` with `render_measure` patched to
    raise if called: exit 0 and no `column fitting` line;
  - `pick_engine` raising `FitError`: the files are still written, one warning.

  `tests/unit/test_command_large_print.py`, added cases: with a layout file and a measure,
  the measure is never called and the bytes equal today's; with no layout file and
  `SimMeasure`, the copy is fitted and the block is printed; `--no-fit` builds the unfitted
  copy.

  `tests/integration/test_command_service_rendered.py`, one test added: a Lorem service
  whose first song has 12 sections of 4 pairs; after `main(["service", ...])` the chords
  file passes `check_file` with no finding and the output holds `column fitting,`.

- [x] **Step 4: Run** the two unit files, `tests/unit/test_command_service_build.py`,
  `tests/unit/test_command_service_write.py`, `tests/unit/test_cli.py`, and, in the
  background with `timeout 900`, `tests/integration/test_command_service_rendered.py`
  and `tests/integration/test_command_build_rendered.py -m "not local"`. Lint, mypy,
  lint-imports.

- [x] **Step 5: Try the built command** on a Lorem service in a temporary folder outside the
  repository and the song folders (make it with a few lines of Python calling
  `tests.service_folder.make_service(Path(<temp>))`, set `SONGSHEETS_SONGS` and
  `SONGSHEETS_CCLI_LICENSE=00000` for that one command): `uv run sheets service <description>`.
  Paste the output into the commit body's last paragraph, shortened to the `column fitting`
  lines. Remove the temporary folder.

- [x] **Step 6: Commit** `feat(service): fit the columns of the combined files`.

> **As built (`ce1e6ce`):** diverged — the shared pieces are `fitted_document`, `split_layout_notes`, `chosen_measure` and `say_fitting` in `service.py`; the large print command does not prefix its layout notes with the file name (it writes one file); when fitting fails the LibreOffice note is not printed; the tests were written after the code; reason: implementer's choices within the spec's section 8.

---

### Task 9: Documentation

**Files:** `README.md`, the parent spec, `docs/superpowers/specs/2026-12-26-fit-column-fitting-design.md`,
this plan.

- [x] **Step 1: README.** In the `sheets service` row add: it fits the columns of both files
  (what the first pass, the second pass and the lone last column do, one sentence each; the
  bound of 37 and 26 renders; OnlyOffice first, LibreOffice with a note, unfitted with a
  note when neither works) and `--no-fit` in the usage. In the `sheets large-print` row:
  without a `large-print.json` the columns are fitted; `--no-fit`. In the status line (row
  "2-10", near line 15): add column fitting to what is built. Touch no other row.
- [x] **Step 2: Parent spec** (`2026-11-21-song-sheet-tooling-design.md`), exactly the
  changes of this spec's section 10: the `fit` row of the section 11 table (`Plan`:
  `2026-12-26-fit-column-fitting.md`, `State`: `Built`); a dated sentence at the end of
  "Fitting in two passes" pointing at the spec for the numbers, bounds and what is not
  built; "Large print from the finished file": the layout file wins when it is there,
  without it `fit` chooses; `--no-fit` in the two command rows of section 4.3; a dated
  remark on the two column-start rows of section 12 (not measured again; decision F13).
  Touch no other row or sentence.
- [x] **Step 3: This piece's spec:** `**Status:** implemented <YYYY-MM-DD> via
  `2026-12-26-fit-column-fitting.md``. This plan: `**Status:** implemented <YYYY-MM-DD>`.
  The date is the day of the commit.
- [x] **Step 4:** `uv run pre-commit run markdownlint-cli2 --files <the four files>` (it
  only reads; it is not `pre-commit install`).
- [x] **Step 5: Commit** `docs(fit): record column fitting in the README and the specs`.

> **As built (`5486ce0`):** diverged — the parent spec also got a dated paragraph in "Fitting in two passes" for decision F16, and its section 4.2 and section 6 rows for `fit` were brought up to date; the 2026-11-22 large print row of section 12 was left alone; reason: the spec's section 10 header names sections 4.2 and 6, and F16 was decided during the build.

---

## After the last task

- Run the whole of `tests/unit/test_fit_*.py`, `tests/unit/test_compose_*.py`,
  `tests/unit/test_command_service_*.py`, `tests/unit/test_command_large_print.py` and
  `tests/fitness` once more through the lock. The whole suite is left to CI.
- Move nothing into `Done/` or `Implemented/`: that happens after the pull request merges.

## Spec coverage

| Spec section | Task |
|---|---|
| 1 Blocks, outline, layer | 1, 2 |
| 2 Reading a drawn file | 2 |
| 3 First pass | 3, 4 |
| 4 Second pass, book abbreviations | 3, 5 |
| 5 Lone last column | 3, 5 |
| 6 Lyrics file | 6 |
| 7 Renderer, bounds, cleaning up | 4 (bounds), 7 |
| 8 Commands | 8 |
| 10 Parent spec changes | 9 |
| 11 Testing | every task; fitness test in 7 |

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 1 | `4ed056e` | the tests were written after the code, and `test_compose_outline.py` builds its own small parts instead of sharing the combined tests' fixtures; reason: implementer's choice, behavior as planned. |
| 2 | `d972883` | the tests were not seen failing before `landing.py` existed; `tests/fitness/test_pure_imports.py` gained the `fit` layer in its expected sets; `simulate` moves to the next column for a column break even at row 0; reason: implementer's reading of the task text. |
| 3 | `73110d7` | `abbreviated` acts only on a heading whose line 0 has three runs or more (bold label, reference, smaller translation); `close_heading` and `run_together` leave a line with no words alone; `BOOKS` holds the spec's table only (no entry for Joel, Amos, Jonah, Titus, Jude); reason: implementer's reading of the spec, same behavior on the files the composers build. |
| 4 | `98a68cc` | `_first_pass(outline, meter, state, *, stanzas)` keeps its notes and the closed and trimmed sets on a `_State` object; the tests were written with the code, not before it; when a section spills, a song counts as later in the group only if its first paragraph is in the group after the spill block; reason: implementer's reading, same behavior as the spec's section 3. |
| 5 | `947fea9` | step 5 never divides a song before its first division point (the rule of spec 3c), and drops the step without a second render when no other point is left; the passes take the `_State` object, not a notes list; six first-pass tests now call the first pass alone through a local helper; reason: the spec's 3c rule, and `fit_chords` now running all three parts. |
| 6 | `21400c9` | `fit_lyrics` (and `fit_chords`) raise `FitError("the file holds no text")` on an outline with no paragraphs, before any render; the spread is skipped when the first pass was stopped; reason: review of task 4, and a stopped first pass has no settled layout to spread. |
| 8 | `ce1e6ce` | the shared pieces are `fitted_document`, `split_layout_notes`, `chosen_measure` and `say_fitting` in `service.py`; the large print command does not prefix its layout notes with the file name (it writes one file); when fitting fails the LibreOffice note is not printed; the tests were written after the code; reason: implementer's choices within the spec's section 8. |
| 9 | `5486ce0` | the parent spec also got a dated paragraph in "Fitting in two passes" for decision F16, and its section 4.2 and section 6 rows for `fit` were brought up to date; the 2026-11-22 large print row of section 12 was left alone; reason: the spec's section 10 header names sections 4.2 and 6, and F16 was decided during the build. |

## Resume State

- Last completed task: Task 9: Documentation
- Commit SHA: 5486ce0
- Checkboxes: 48/48 ticked
- Next task: none (plan complete)
- Known-failing tests / caveats: The whole suite was not run here (lane rule: only the changed test files, through the shared lock; CI runs the rest). Review fixes after task 8 (a broad guard so no error in fitting stops a build) follow this commit. Branch review and the draft pull request are next.
