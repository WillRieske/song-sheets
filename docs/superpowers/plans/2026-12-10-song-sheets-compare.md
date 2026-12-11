# Song Sheets Chart Comparison and `sheets check --against` Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **Written 2026-12-10 against `main` at `4c86caf`.** The plans it builds on were last
> changed at: `render` `9db3a0c`, rule checker `dafe75b`, `compose` `b50ff28`, `files`
> `0aee887`, `paragraphs` `e0eb0bf`. Before executing, run `/review-plan` on this file,
> unless `git log -- docs/superpowers/plans/2026-12-10-song-sheets-compare.md` already shows
> a review commit. Every code block below was run before the plan was written (see "What
> was measured"), so a block that no longer passes means `main` has moved: find what changed
> before changing the block.

**Spec:** `2026-11-21-song-sheet-tooling-design.md` (section 4.3, the `check` row and "When
the file already exists"; section 5 rule 7; section 6, the rows "Chord positions vs.
source" and "Round trip"; section 8, the 295 pt row; section 11 step 2; section 12.4, the
`check --against` and `check --pages` rows).

**Goal:** Build the comparison of two Word sheets (which chords moved, which were added or
removed, which lines changed) as a library module, and `sheets check <file.docx> --against
<other.docx> [--all] [--pages]` on top of it.

**Architecture:** A new module, `songsheets.compare`, turns a sheet into rows (a line of
text, a lyric line with the chords over it, or a chord-only line) and compares two lists of
rows. For a chart it joins two things it is handed: the file's own lines from `docx_io`,
which say what each line is, and the characters Ghostscript read from the rendered PDF,
which say where each character was drawn. A chord's place is its distance from a letter of
the lyric under it, so two charts whose words are spaced differently still compare chord for
chord. The module never renders: the `sheets check` command renders each file once (one
LibreOffice profile for both) and passes the characters in. A lyrics sheet is compared by
its lines alone, with no rendering.

**Tech Stack:** Python 3.12, `uv`, the standard library only (`difflib`, `argparse`,
`tempfile`), pytest, ruff, mypy (strict), import-linter; LibreOffice and Ghostscript through
the existing `songsheets.render`.

## In plain words

You have a chart you made by hand, `Lorem Ipsum - G.docx`, and the toolkit builds a new one
from the song source. Before anything is written over the old file, you want to know: is the
new one the same? If not, which chords sit somewhere else, and did any words change? This
plan builds the code that answers that, and the command that prints the answer:

```text
Lorem Ipsum - G.docx against Lorem Ipsum - G.docx:
  line 7 (Lorem ipsum): C moved 3.34 pt left
  largest move: 3.34 pt
1 chord moved
```

`sheets build` (a later plan) will call the same code before it writes a file that already
exists, and the catalog conversion will use it to check that an imported chart rebuilds with
every chord over the same letter.

| Term | Meaning |
|---|---|
| **Reference** | The file a sheet is compared with: `--against <other.docx>`. |
| **Sheet** | The file being checked: `<file.docx>`. |
| **Row** | One unit that is compared: a line of text, a lyric line together with the chord line over it, or a chord-only line. |
| **Mark** | One word of a chord line: a chord, a bar line, or a word of a cue written on the chord line. Messages call it a chord. |
| **Letter** | A character of the lyric's own words. Spaces, a spaced hyphen (`Lo - rem`) and a cue after the words are not letters. |
| **Move** | How much further right (or left) of the same letter a chord starts in the sheet than in the reference, in points. |
| **Allowance** | 0.8 pt (`profile.ALLOWANCE`, 800 millipoints). A move of 0.8 pt or less is counted but not listed, and does not make two files differ. |
| **Drawn** | Rendered: converted to a PDF by LibreOffice, with each character's position read back by Ghostscript. |

## Global Constraints

- **Python 3.12** through `uv`. **No runtime dependencies**: every module in this plan
  imports only the standard library and lower layers of `songsheets`, as the import-linter
  layers contract in `pyproject.toml` and `tests/fitness/test_pure_imports.py` enforce.
- **Running tests.** This machine lets one heavy test run happen at a time, so every command
  that runs tests is written
  `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <test files> -q --no-testmon`
  (an unwrapped pytest command is blocked by a hook; `--no-testmon` makes every named test
  run, so a pass count is trustworthy). Inside a task, run only that task's test files and
  `tests/fitness`, never the whole suite; the whole suite runs once, in "After the last
  task". A wait on the machine-wide lock can be long, so run the command in the background
  when a tool call has a time limit. ruff, mypy, `lint-imports` and `pre-commit` commands
  need no wrapper.
- **No song words and no Scripture text** in any file of the repository: code, tests,
  fixtures, commit messages. Tests use Lorem Ipsum only (spec section 7.1). Never open the
  `prototype/` scripts.
- **The command prints structure, never text** (spec rule 7.1): a line's number and at most
  its first two words, chord names, and distances. No code path prints a third word.
- **No personal details** (spec section 7.1a): no user names, church names or home folder
  paths in any tracked file or commit message. Write `<Songs folder>` for the Songs folder.
- **Nothing is written into a song or service folder.** `check` reads both files. Renders go
  into `render`'s work folders, which are removed; `--pages` writes into a new folder in the
  temporary folder, which is kept and printed (spec section 4.3).
- **The allowance is `profile.ALLOWANCE`** (800 millipoints, 0.8 pt). Positions are whole
  millipoints, never floating-point numbers, so "more than 0.8 pt" is exact (spec section 5
  rule 2). No task writes the number 800 in code.
- **LibreOffice is the reference renderer** (spec section 5 rule 7). Tests that start it are
  in `tests/integration`, carry `pytestmark = pytest.mark.xdist_group(name="render")` so
  only one runs LibreOffice at a time, and fail, never skip, when a program is missing.
- **Unit test style** is the one in `~/.claude/development-methodology.md`: a docstring
  `When ..., <function> should ....` and a `Function under test:` line, one
  `class Test<FunctionName>:` per function under test, `# Arrange` / `# Act` / `# Assert`,
  value-only variants as one parametrized test.
- **Commits**: conventional commits, `git add` and `git commit` in separate commands, no
  attribution lines. After each commit, `git log --oneline -1` must show it. American
  spelling everywhere.
- **No release steps**: no task bumps the version or creates a tag.

## Scope

In this plan:

- `songsheets.compare`: rows of a lyrics sheet (`text_rows`) and of a chart (`chart_rows`),
  the comparison of two lists of rows (`compare_rows`, `Comparison`), and the one call that
  reads two files and compares them (`compare_files`).
- `check.line_place`: a public name for how a rule finding names a line, so `compare` names
  lines the same way.
- `sheets check <file.docx> --against <other.docx>`, `--all` and `--pages` (spec section
  4.3), and their exit status.
- The 12.4 rows: "`check --against` on a chart and a copy with one chord moved 3 pt"; "a
  copy with one chord moved 0.5 pt and one moved 0.9 pt; the same with `--all`"; "a
  two-column Lorem chart whose first column ends with a chord line"; "a copy with one word
  changed; with one chord added; with one chord removed"; "`check --pages`"; and the second
  half of "Lorem Ipsum numbers and keyed samples rebuilt from source" (against the current
  sample files: within 2.5 pt).

Out of this plan:

- `sheets build` and its report when a file already exists, `sheets meta`, `sheets import`
  and the round trip, `sheets service`, `sheets catalog`. Each calls `compare_files` (see
  "For sibling plans"); none is built here.
- **A chord against its own syllable** (the first half of the samples row, and the
  "Rendered positions" acceptance row of 12.4: every chord of a built chart within 0.8 pt
  of the syllable the song source puts it on). It needs the song source beside the rendered
  chart, so it belongs to the `sheets build` plan. `chart_rows` already gives it what it
  needs: each lyric row's letters and each chord's position on the page.
- **Combined files** (`<m-d-yy> chords.docx`). They have a page footer, whose characters
  are drawn on every page and are not in the file's lines. `chart_rows` refuses a file with
  a footer and the command says a combined file cannot be compared yet. The `sheets service`
  plan, which needs "there and the same" for combined files (spec section 4.3), adds that.
- **Telling a congregation sheet from a slide sheet by its content** (spec section 4.3,
  decision D7). That is `sheets build --lyrics`'s check, in the `sheets build` plan.
- **A chord line left at the bottom of a column as a rule break** (rules document 2.8
  item 3, deferred by the rule checker plan). This plan makes such a pair compare correctly;
  it does not report it. It can be added to `check` later from the same drawn characters.

## Dependencies

Everything this plan needs is on `main`:

- `songsheets.render`: `render(docx, out_dir, *, profile=...)` returning a `Rendering`
  (`pdf`, `page_count`, `pages`, `images`), `page_images(pdf, out_dir, *, dpi=...)`,
  `convert`, `characters`, `libreoffice_profile()`, `LibreOfficeProfile`, `Page`, `Char`
  (`text`, `left`, `right`, `baseline` in millipoints, `font`, `size`), `RenderError`; and
  `songsheets.render.process.work_folder(*, quiet_removal=False)`.
- `songsheets.check`: `numbered_lines`, `NumberedLine`, `is_label`, `check_file`, `Report`,
  `Kind` (`is_chart`, `is_combined`), `CheckError`, and the private `_where`.
- `songsheets.docx_io`: `Document`, `Line`, `Run`, `PageSetup`, `Footer`, `from_bytes(data,
  name)`, `read_docx`, `to_bytes`, `DocxError`.
- `songsheets.chords`: `parse_letters`, `parse_numbers`, `ChordError`.
- `songsheets.profile`: `ALLOWANCE`, `TWIPS_TO_MILLIPOINTS`.
- `songsheets.commands.check` as built by the rule checker plan (`count_pages`, `COMMAND`),
  and `songsheets.cli`.
- Test helpers: `tests/chart_helpers.py` (`title`, `authors`, `roadmap`, `spacer`, `label`,
  `lyric`, `chord_line`, `ccli`, `chart`), `tests/docx_helpers.py` (`FIXTURES`,
  `copy_sample`), `tests/compose_helpers.py` (`LICENSE`), and the fixtures
  `tests/fixtures/lorem-sample-{keyed,numbers,lyrics,congregation}.docx` and
  `tests/fixtures/lorem_sample_source.cho`.

## For sibling plans

What later plans take from this one, so they can be written against it now:

| Later piece | Uses |
|---|---|
| `sheets build`, when the file it would write already exists | `compare.compare_files(existing, new_build, chart=..., draw=...)`, where `new_build` is the new sheet written into a temporary folder. `Comparison.same` decides "is the same"; `Comparison.summary()` is the text after "the existing file differs from this build: " (`3 chords moved, 1 line changed`); `Comparison.lines()` is the detail. Two files with equal bytes are the same without a render |
| `sheets service`, "there and the same" | the same call for each Word file; it must first teach `chart_rows` about a combined file's footer (see Scope) |
| `sheets import` round trip and the catalog report | `compare_files(original_chart, rebuilt_chart, chart=True, draw=...)`; `Comparison.largest` is the largest move in millipoints (the report's limit is 2500); `Comparison.over()` lists every chord more than 0.8 pt away; `Comparison.over(2500)` those past the hand-made allowance |
| any command that draws a file | `songsheets.commands.check.draw_file(docx, *, profile=None, images_to=None) -> Drawn` (`page_count`, `pages`). `compare_files` takes any `draw: Callable[[Path], Sequence[Page]]`, so a command can pass `lambda path: draw_file(path, profile=shared).pages`. The command's `_Drawings` class (one profile, each file drawn once) is private; a plan that needs it in a second command moves it to a module of its own under `songsheets/commands/` and makes it public |
| the `sheets build` plan's own-syllable acceptance test | `chart_rows(document, pages, name)`: each `Row` of kind `WORDS` has `letters` (where each letter of the lyric starts, in millipoints from its column's left edge, spaces and spaced hyphens left out) and `marks` (each chord's name and where it starts, on the same scale). Letter `n` of a source lyric line is the `n`-th character of its text that is not a space |

The names and types, exactly:

```python
class CompareError(ValueError): ...

class RowKind(enum.Enum):
    TEXT = "text"
    WORDS = "words"
    CHORDS = "chords"

@dataclass(frozen=True)
class Mark:
    name: str
    left: int

@dataclass(frozen=True)
class Row:
    kind: RowKind
    place: str
    key: str
    marks: tuple[Mark, ...] = ()
    letters: tuple[int, ...] = ()

@dataclass(frozen=True)
class Moved:
    place: str
    name: str
    millipoints: int

@dataclass(frozen=True)
class Noted:
    place: str
    name: str = ""

@dataclass(frozen=True)
class Comparison:
    moved: tuple[Moved, ...] = ()
    added: tuple[Noted, ...] = ()
    removed: tuple[Noted, ...] = ()
    lines_changed: tuple[Noted, ...] = ()
    lines_added: tuple[Noted, ...] = ()
    lines_removed: tuple[Noted, ...] = ()
    def over(self, allowance: int = profile.ALLOWANCE) -> tuple[Moved, ...]: ...
    @property
    def largest(self) -> int: ...
    @property
    def same(self) -> bool: ...
    def summary(self) -> str: ...
    def lines(self, *, show_all: bool = False) -> list[str]: ...

def text_rows(document: Document) -> tuple[Row, ...]: ...
def chart_rows(document: Document, pages: Sequence[Page], name: str) -> tuple[Row, ...]: ...
def compare_rows(reference: Sequence[Row], sheet: Sequence[Row]) -> Comparison: ...
def compare_files(
    reference: Path, sheet: Path, *, chart: bool, draw: Callable[[Path], Sequence[Page]]
) -> Comparison: ...
```

## Design decisions this plan makes

The spec says what `check --against` reports, not how two files are lined up. These are the
choices; the ones a user might want to change are repeated under "Open questions for the
user".

1. **The file's own lines say what a line is; the rendered page says where it is.** A
   rendered page is only characters with positions. Working out from those alone which line
   is a chord line is what went wrong in the prototype (spec section 8, the 295 pt row). The
   `.docx` already holds the lines in order with their formats, so `chart_rows` reads the
   lines from `docx_io` and walks the drawn characters alongside them.
2. **That walk relies on one measured fact:** Ghostscript reports the characters of a chart
   in the order of the file's own text, letter for letter, white space aside (measured
   2026-12-10 on five Lorem sheets, superscripts, flat signs and fine spaces included).
   `chart_rows` checks it on every file and refuses a file where it does not hold, naming
   the line. A test in Task 6 pins it on real renders.
3. **A chord line is a bold line, not a label, directly over a regular line.** Bold and
   regular are judged on the runs that are not italic and hold text, as the rule checker
   does. The two lines make one row. This needs no knowledge of chord spelling, so a chart
   whose chords `chords` cannot parse still compares. A bold line with no lyric under it is
   a chord-only row when every word of it is a chord in letters or numbers, a bar or a
   repeat count; anything else (a title, a label, a note) is a text row.
4. **A chord's place is its distance from a letter, not from the page.** For each chord of
   the reference, take the letter of its lyric that starts nearest it (a tie goes to the
   earlier letter, as in spec section 5 rule 8). The move is the chord's distance from that
   same letter in the sheet, less its distance in the reference. So a lyric that is spread
   in one file and not in the other, or holds `Lo - rem` for `Lorem`, shows no move, which
   is what a round trip needs (spec goal 7). A chord after the last word is measured from
   the last letter.
5. **Every position is measured from the left edge of the column the character is in**, and
   the column edges come from the file's `PageSetup`. A chord line at the bottom of column
   one is therefore still compared with its lyric at the top of column two with no false
   move (12.4). A character counts as in a column from half a gap before the column's edge.
6. **A chord-only line has no letters**, so its chords are measured from the column's left
   edge.
7. **Rows are paired with `difflib.SequenceMatcher`**, on each row's kind and key. A text
   row's key is its words with runs of white space as one space; a lyric row's key is its
   letters; a chord-only row has no key, so chord-only rows always pair and their chords
   are compared. A run of rows that differ is paired in order as changed lines, and any left
   over are added or removed lines.
8. **The chords of a changed line are not compared.** When a word changes, the letters
   after it shift while a chord line nobody touched stays put, so every later chord would be
   reported as moved (12.4 wants "1 line changed and no chord moved"). The output says so:
   `the words changed; its chords were not compared`.
9. **Within one row, chords are paired by name, in order** (`SequenceMatcher` again). A
   chord with another name is one removed and one added, never a move (12.4).
10. **"The same" means:** no chord moved more than the allowance, no chord added or
    removed, and no line changed, added or removed. Moves of 0.8 pt or less are counted and
    reported, and do not make the files differ. Two files with equal bytes are the same
    without being read further. Formats (size, bold, page setup) are not compared: the spec
    names chords and lines only. See open question 2.
11. **Exit status with `--against`:** 0 when the sheet passes the rules and is the same as
    the other file, 1 when it breaks a rule or differs, 2 when it cannot be checked or
    compared. The spec gives 0, 1 and 2 for the rules only (section 4.3); see open
    question 1.
12. **The rule check still runs with `--against`,** on `<file.docx>` only, and prints first.
    `<other.docx>` is never checked against the rules and may have any name.
13. **A move is printed to two places** (`3.34 pt`), since one place would print 0.83 pt as
    `0.8 pt` beside "more than 0.8 pt". Right and left say where the sheet's chord is from
    the reference's.
14. **Each file is rendered once per run.** The page count, the comparison and the page
    images all come from one render, and both files share one LibreOffice profile (about
    3 s for the second file instead of about 10 s). A render that fails is remembered, so a
    missing program is reported once. Without `--against` and `--pages` the command renders
    exactly as it does today (`count_pages`), so its existing tests stand unchanged.
15. **`--pages`** writes PNG images at 100 dots per inch into a folder
    `songsheets-pages-<random>` in the temporary folder, named `<file name without
    .docx>-<page>.png`. With `--against`, the other file's pages go into a folder `against`
    inside it (the two files often have the same name). The folder is kept: the user looks
    at it. When nothing was drawn it is removed again.
16. **`--all` without `--against`** is refused with status 2.

## What was measured before this plan was written

Run on 2026-12-10 against `main` at `4c86caf`, with LibreOffice and Ghostscript as installed
on this machine:

- Five Lorem sheets (the keyed and numbers charts built from
  `tests/fixtures/lorem_sample_source.cho`, and the keyed, numbers and slide lyrics
  fixtures) were rendered. In every one, the characters Ghostscript reported, white space
  left out, were the file's own characters in the same order (1075, 1078, 1075, 1078 and
  782 characters). Ghostscript reports spaces as characters too.
- The keyed fixture against the chart built from its source: 25 chords more than 0.8 pt
  apart, the largest 1.43 pt; no line changed. The numbers fixture against its build: 41
  chords, the largest 3.14 pt (`line 31`, chord `4`) and 2.75 pt (`line 67`, chord `1/3`),
  both chords after a line's last word, which the compose plan's Task 8 already pins as the
  two known exceptions to the 2.5 pt allowance.
- All the code in this plan was assembled in a scratch copy of the repository and run:
  `ruff format --check`, `ruff check`, `lint-imports` (3 contracts kept) and `mypy` clean,
  and 642 tests passed (the new unit and integration tests, the existing `check`, `cli`
  and `commands.check` tests, and `tests/fitness`).

## File Structure

| File | What it holds | Tasks |
|---|---|---|
| `src/songsheets/compare.py` (new) | Rows of a sheet, the comparison of two lists of rows, and `compare_files`. Pure: it renders nothing and writes nothing | 1 to 4 |
| `src/songsheets/check.py` | One new public function, `line_place` | 1 |
| `src/songsheets/commands/check.py` | `--against`, `--all`, `--pages`; `Drawn`, `draw_file`, `_Drawings` | 5 |
| `pyproject.toml` | **Shared.** `compare` joins `compose`'s import layer | 1 |
| `tests/fitness/test_pure_imports.py` | **Shared.** `compare` added to the three tables that list every module | 1 |
| `tests/compare_helpers.py` (new) | `drawn(document)`: a document's characters laid out from the font files, standing in for a renderer in unit tests | 2 |
| `tests/unit/test_compare.py` (new) | Unit tests of `compare` | 1 to 4 |
| `tests/unit/test_check.py` | Tests of `line_place` | 1 |
| `tests/unit/test_command_check_against.py` (new) | Unit tests of the new options, renderer replaced. `tests/unit/test_command_check.py` is not edited and must keep passing | 5 |
| `tests/integration/test_compare_rendered.py` (new) | The comparison and the command on real renders | 6 |
| `README.md` | The `sheets check` row of "Commands built so far" | 5 |

`compare` sits in the same import layer as `compose`: above `check`, `docx_io` and `render`
(it imports all three), below `commands`. It imports `render.positions` for the `Page` type
only and never calls the renderer.

---

### Task 1: The `compare` module's layer, `line_place`, and text rows

**Files:**

- Modify: `pyproject.toml` (the `layers` list of the first import-linter contract)
- Modify: `tests/fitness/test_pure_imports.py`
- Modify: `src/songsheets/check.py` (directly after `_where`)
- Modify: `tests/unit/test_check.py`
- Create: `src/songsheets/compare.py`
- Create: `tests/unit/test_compare.py`

**Interfaces:**

- Consumes: `check.numbered_lines(document) -> list[NumberedLine]`, `check.NumberedLine`
  (`number`, `paragraph`, `line`), `check._where(line: NumberedLine) -> str`.
- Produces: `check.line_place(line: NumberedLine) -> str`; `compare.CompareError`,
  `compare.RowKind`, `compare.Mark`, `compare.Row`, `compare.text_rows(document) ->
  tuple[Row, ...]` (see "For sibling plans" for the fields).

- [ ] **Step 1: Write the failing tests**

In `tests/unit/test_check.py`, add `NumberedLine` and `line_place` to the names imported
from `songsheets.check` (keep the list in alphabetical order), and add this class at the end
of the file:

```python
class TestLinePlace:
    """Tests of :func:`songsheets.check.line_place`."""

    def test_a_line_is_named_by_its_number_and_first_two_words(self) -> None:
        """When a line holds words, line_place should give its number and its first two words.

        Function under test: :func:`songsheets.check.line_place`
        """
        # Arrange
        line = Line(runs=(Run("Lorem ipsum dolor sit", 12.0),), break_size=12.0)

        # Act
        place = line_place(NumberedLine(12, 0, line))

        # Assert
        assert place == "line 12 (Lorem ipsum)"

    def test_an_empty_line_is_named_by_its_number_alone(self) -> None:
        """When a line is empty, line_place should give its number and nothing else.

        Function under test: :func:`songsheets.check.line_place`
        """
        # Arrange
        line = Line(runs=(), break_size=7.0)

        # Act
        place = line_place(NumberedLine(4, 0, line))

        # Assert
        assert place == "line 4"
```

Create `tests/unit/test_compare.py`:

```python
"""Tests of :mod:`songsheets.compare`: rows read from a sheet, and two sheets compared.

No test renders: ``tests.compare_helpers.drawn`` stands in for LibreOffice and Ghostscript.
"""

from __future__ import annotations

from songsheets.compare import Row, RowKind, text_rows
from tests.chart_helpers import chart, lyric, spacer, title


class TestTextRows:
    """Tests of :func:`songsheets.compare.text_rows`."""

    def test_each_line_with_text_is_a_row(self) -> None:
        """When a sheet has empty lines, text_rows should give a row for each other line.

        Function under test: :func:`songsheets.compare.text_rows`
        """
        # Arrange
        document = chart(title("Lorem Ipsum"), spacer(), lyric("Lorem   ipsum dolor"))

        # Act
        rows = text_rows(document)

        # Assert
        assert rows == (
            Row(RowKind.TEXT, "line 1 (Lorem Ipsum)", "Lorem Ipsum"),
            Row(RowKind.TEXT, "line 3 (Lorem ipsum)", "Lorem ipsum dolor"),
        )
```

In `tests/fitness/test_pure_imports.py`, make three edits so the tables list `compare`:

1. In `test_the_real_rules_are_the_six_modules_and_the_placement_pair`, add `"compare",`
   to the set of names, between `"compose",` and `"commands",`.
2. In the `("module", "expected")` list of `test_each_module_may_import_the_lower_layers`,
   add this entry between the `"compose"` entry and the `"commands"` entry (`compare` may
   import everything `compose` may):

   ```python
               (
                   "compare",
                   {
                       "profile",
                       "metrics",
                       "chords",
                       "chordpro",
                       "placement",
                       "docx_io",
                       "files",
                       "render",
                       "check",
                       "importers",
                       "notes",
                       "service",
                   },
               ),
   ```

3. In the same list, add `"compare",` after `"compose",` in the `"commands"` entry's set
   and in the `"cli"` entry's set.

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compare.py tests/unit/test_check.py tests/fitness/test_pure_imports.py -q --no-testmon
```

Expected: errors while collecting `tests/unit/test_compare.py` (`ModuleNotFoundError: No
module named 'songsheets.compare'`) and `tests/unit/test_check.py` (`ImportError: cannot
import name 'line_place'`), and failures in `tests/fitness/test_pure_imports.py` for the
tables that now name `compare`.

- [ ] **Step 3: Add the layer, `line_place` and the module**

In `pyproject.toml`, in the `layers` list, replace the line

```toml
    "songsheets.compose",
```

with

```toml
    "songsheets.compose | songsheets.compare",
```

In `src/songsheets/check.py`, add this function directly after `_where`:

```python
def line_place(line: NumberedLine) -> str:
    """Name a line as a finding names it: ``line 12 (Lorem ipsum)``, or ``line 12`` when empty.

    Other modules use this, so every message names a line the same way and quotes no more
    than its first two words (spec section 7.1).
    """
    return _where(line)
```

Create `src/songsheets/compare.py`:

```python
"""Compare two Word sheets: which chords moved and which lines changed (spec section 6).

A chart is compared as it is drawn. The caller renders each file in LibreOffice and passes
the characters Ghostscript read from the PDF; this module joins them to the file's own lines
(``docx_io``), so it knows which line is a chord line and which words sit under it. A chord's
place is how far it starts from a letter of the lyric under it, so a line whose words are
spread differently in the two files still compares chord for chord. A lyrics sheet has no
chords and is compared by its lines alone, with no rendering.

Nothing here renders, reads or writes a file, and no message quotes more than the first two
words of a line (spec section 7.1).
"""

from __future__ import annotations

import enum
from dataclasses import dataclass

from songsheets.check import line_place, numbered_lines
from songsheets.docx_io import Document, Line


class CompareError(ValueError):
    """Two sheets that cannot be compared; the message names the file and says why."""


class RowKind(enum.Enum):
    """What one row of a sheet is, for comparing it with a row of another sheet."""

    TEXT = "text"
    WORDS = "words"
    CHORDS = "chords"


@dataclass(frozen=True)
class Mark:
    """One chord, bar or cue word on a chord line.

    ``left`` is where it starts, in millipoints from the left edge of the column it is in.
    """

    name: str
    left: int


@dataclass(frozen=True)
class Row:
    """One row of a sheet: a line of text, a lyric line with its chords, or a chord-only line.

    ``place`` names the row as a rule finding names a line (``line 12 (Lorem ipsum)``).
    ``key`` is what makes two rows the same row: a text line's words, a lyric line's letters
    (spaces and spaced hyphens left out), and nothing for a chord-only line. ``letters`` holds
    where each of those letters starts, in millipoints from its column's left edge.
    """

    kind: RowKind
    place: str
    key: str
    marks: tuple[Mark, ...] = ()
    letters: tuple[int, ...] = ()


def _text_of(line: Line) -> str:
    """Return a line's text."""
    return "".join(run.text for run in line.runs)


def text_rows(document: Document) -> tuple[Row, ...]:
    """Return every line of ``document`` that holds text, each as a text row.

    This is how a lyrics sheet is read: it has no chords, so nothing is rendered. Runs of
    white space count as one space, so only a change of words makes two rows differ.
    """
    return tuple(
        Row(RowKind.TEXT, line_place(numbered), " ".join(_text_of(numbered.line).split()))
        for numbered in numbered_lines(document)
        if _text_of(numbered.line).strip()
    )
```

- [ ] **Step 4: Run the tests to verify they pass**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compare.py tests/unit/test_check.py tests/fitness -q --no-testmon
```

Expected: all pass. Then:

```bash
uv run ruff format --check . && uv run ruff check . && uv run lint-imports && uv run mypy
```

Expected: no changes wanted, no errors, `Contracts: 3 kept, 0 broken.`, `Success`.

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml tests/fitness/test_pure_imports.py src/songsheets/check.py tests/unit/test_check.py src/songsheets/compare.py tests/unit/test_compare.py
```

```bash
git commit -m "feat(compare): add the compare module with text rows"
```

Then check it landed: `git log --oneline -1` shows the message above.

---

### Task 2: A chart's rows, from its lines and its drawn characters

**Files:**

- Create: `tests/compare_helpers.py`
- Modify: `src/songsheets/compare.py`
- Modify: `tests/unit/test_compare.py`

**Interfaces:**

- Consumes: Task 1's `Row`, `RowKind`, `Mark`, `CompareError`, `_text_of`;
  `check.is_label(text) -> bool`; `chords.parse_letters`, `chords.parse_numbers`,
  `chords.ChordError`; `docx_io.PageSetup`; `render.positions.Page` (`number`, `chars`) and
  `Char` (`text`, `left`, `right`, `baseline`, `font`, `size`);
  `profile.TWIPS_TO_MILLIPOINTS`; `compose.text.run_width(run) -> int` (test helper only).
- Produces: `compare.chart_rows(document: Document, pages: Sequence[Page], name: str) ->
  tuple[Row, ...]`; `tests.compare_helpers.drawn(document, *, second_column_from=None) ->
  tuple[Page, ...]`, `COLUMN_PITCH`, `LINE_HEIGHT`.

- [ ] **Step 1: Write the test helper**

Create `tests/compare_helpers.py`:

```python
"""Helpers for the compare tests: draw a document's characters without a renderer."""

from __future__ import annotations

from dataclasses import replace

from songsheets.compose.text import run_width
from songsheets.docx_io import Document
from songsheets.profile import TWIPS_TO_MILLIPOINTS
from songsheets.render.positions import Char, Page

__all__ = ["COLUMN_PITCH", "LINE_HEIGHT", "drawn"]

LINE_HEIGHT = 14_000
"""How far apart the helper draws two lines, in millipoints."""

COLUMN_PITCH = 295_200
"""From one column's left edge to the next on the house page, in millipoints: a 288 pt
column and a 7.2 pt gap."""


def drawn(document: Document, *, second_column_from: int | None = None) -> tuple[Page, ...]:
    """Return one page holding every character of ``document`` where a renderer would draw it.

    Each line starts at its column's left edge, and each character is as wide as the font
    files say (``compose``'s widths). Spaces are drawn too, as Ghostscript reports them.
    Lines from index ``second_column_from`` on (counted from 0 over every line, empty ones
    too) are drawn in the second column, as when the text runs over into it.
    """
    first = document.page.margin_left * TWIPS_TO_MILLIPOINTS
    chars: list[Char] = []
    index = 0
    for paragraph in document.paragraphs:
        for line in paragraph.lines:
            second = second_column_from is not None and index >= second_column_from
            x = first + (COLUMN_PITCH if second else 0)
            for run in line.runs:
                for character in run.text:
                    width = run_width(replace(run, text=character))
                    chars.append(
                        Char(character, x, x + width, (index + 1) * LINE_HEIGHT, run.font, run.size)
                    )
                    x += width
            index += 1
    return (Page(1, tuple(chars)),)
```

- [ ] **Step 2: Write the failing tests**

In `tests/unit/test_compare.py`, replace everything between the module docstring and
`class TestTextRows:` with:

```python
from __future__ import annotations

from dataclasses import replace

import pytest

from songsheets.compare import CompareError, Mark, Row, RowKind, chart_rows, text_rows
from songsheets.docx_io import Document, Footer, Line, Run
from songsheets.metrics import Face, text_width
from songsheets.render.positions import Page
from tests.chart_helpers import (
    authors,
    ccli,
    chart,
    chord_line,
    label,
    lyric,
    roadmap,
    spacer,
    title,
)
from tests.compare_helpers import drawn

SPACE = text_width(" ", 12.0, Face.BOLD)
"""The width of one bold 12 pt space in millipoints: how far one more space moves a chord."""

WORDS = "Lorem ipsum dolor sit amet"

PLACE = "line 7 (Lorem ipsum)"
"""Where ``lorem``'s first lyric line is: after four header lines, a label and a chord line."""


def lorem(*body: Line) -> Document:
    """Return a small Lorem chart: a header, ``body``, then the CCLI line."""
    return chart(
        title("Lorem Ipsum"),
        authors("Dolor Sit"),
        roadmap("V1-C", "60"),
        spacer(),
        *body,
        spacer(),
        ccli(),
    )


def verse(chords_text: str = "G      C     D", words: str = WORDS) -> Document:
    """Return a Lorem chart of one verse: a label, a typed chord line and a lyric line."""
    return lorem(label("Verse 1"), chord_line(chords_text), lyric(words))


def rows_of(document: Document, *, second_column_from: int | None = None) -> tuple[Row, ...]:
    """Return a chart's rows, drawn by the helper instead of a renderer."""
    pages = drawn(document, second_column_from=second_column_from)
    return chart_rows(document, pages, "Lorem - G.docx")
```

and add this class after `TestTextRows`:

```python
class TestChartRows:
    """Tests of :func:`songsheets.compare.chart_rows`."""

    def test_a_chord_line_and_its_lyric_are_one_row(self) -> None:
        """When a chord line sits over a lyric line, chart_rows should join them in one row.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse("G      C")

        # Act
        rows = rows_of(document)

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert len(words) == 1
        assert (words[0].place, words[0].key) == (PLACE, "Loremipsumdolorsitamet")
        assert words[0].marks == (
            Mark("G", 0),
            Mark("C", text_width("G", 12.0, Face.BOLD) + 6 * SPACE),
        )
        assert words[0].letters[:2] == (0, text_width("L", 12.0))

    def test_the_other_lines_are_text_rows(self) -> None:
        """When a chart has a header, a label and a CCLI line, each should be a text row.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse()

        # Act
        rows = rows_of(document)

        # Assert
        assert [(row.kind, row.place) for row in rows if row.kind is RowKind.TEXT] == [
            (RowKind.TEXT, "line 1 (Lorem Ipsum)"),
            (RowKind.TEXT, "line 2 (Dolor Sit)"),
            (RowKind.TEXT, "line 3 (V1-C 60)"),
            (RowKind.TEXT, "line 5 (Verse 1)"),
            (RowKind.TEXT, "line 9 (CCLI Song)"),
        ]

    def test_a_label_over_words_is_not_a_chord_line(self) -> None:
        """When a label sits directly over a lyric line, both should be text rows.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Verse 1"), lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        assert all(row.kind is RowKind.TEXT for row in rows)

    @pytest.mark.parametrize("text", ["G C | D", "1 4 | 5 x2", "Am7"])
    def test_a_line_of_chords_with_no_lyric_is_a_chords_row(self, text: str) -> None:
        """When a bold line of chords has no lyric under it, it should be a chord-only row.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Intro"), chord_line(text), label("Verse 1"), lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        chord_rows = [row for row in rows if row.kind is RowKind.CHORDS]
        assert [(row.place.split(" ")[1], row.key) for row in chord_rows] == [("6", "")]
        assert [mark.name for mark in chord_rows[0].marks] == text.split()

    @pytest.mark.parametrize(
        "words",
        ["Lorem   ipsum     dolor sit amet", "Lo - rem ipsum dolor sit amet"],
    )
    def test_spreads_and_spaced_hyphens_are_not_letters(self, words: str) -> None:
        """When a lyric is spread or holds a spaced hyphen, its key should be the plain words.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse(words=words)

        # Act
        rows = rows_of(document)

        # Assert
        assert [row.key for row in rows if row.kind is RowKind.WORDS] == ["Loremipsumdolorsitamet"]

    def test_a_hyphen_inside_a_word_is_a_letter(self) -> None:
        """When a word holds a hyphen with no spaces, the hyphen should stay in the key.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse(words="Lorem-ipsum dolor")

        # Act
        rows = rows_of(document)

        # Assert
        assert [row.key for row in rows if row.kind is RowKind.WORDS] == ["Lorem-ipsumdolor"]

    def test_a_cue_after_the_words_is_not_letters(self) -> None:
        """When a lyric line ends with a cue, the cue should be left out of its letters.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Verse 1"), chord_line("G"), lyric("Lorem ipsum", "cresc."))

        # Act
        rows = rows_of(document)

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert (words[0].key, len(words[0].letters)) == ("Loremipsum", 10)

    def test_places_are_measured_from_the_column_the_line_is_in(self) -> None:
        """When the lines are drawn in column two, their places should be as in column one.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse()

        # Act
        first = rows_of(document)
        second = rows_of(document, second_column_from=0)

        # Assert
        assert first == second

    def test_text_drawn_differently_is_refused(self) -> None:
        """When the drawn characters are another file's, chart_rows should name the line.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse()
        other = drawn(verse(words="Lorem ipsum dolor sit elit"))

        # Act & Assert
        with pytest.raises(CompareError, match=r"Lorem - G\.docx: line 7 was not drawn"):
            chart_rows(document, other, "Lorem - G.docx")

    def test_characters_left_over_are_refused(self) -> None:
        """When more characters were drawn than the file holds, chart_rows should refuse.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse()
        page = drawn(document)[0]
        longer = (Page(1, (*page.chars, replace(page.chars[0], text="1"))),)

        # Act & Assert
        with pytest.raises(CompareError, match="1 characters were drawn that are not in"):
            chart_rows(document, longer, "Lorem - G.docx")

    def test_a_file_with_a_footer_is_refused(self) -> None:
        """When the file has a page footer, chart_rows should say it cannot be compared yet.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = replace(verse(), footer=Footer(center=(Run("CCLI", 6.0),), page_number_size=12))

        # Act & Assert
        with pytest.raises(CompareError, match="page footer cannot be compared yet"):
            chart_rows(document, drawn(document), "Lorem - G.docx")
```

- [ ] **Step 3: Run the tests to verify they fail**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compare.py -q --no-testmon
```

Expected: an error while collecting, `ImportError: cannot import name 'chart_rows' from
'songsheets.compare'`.

- [ ] **Step 4: Write `chart_rows`**

In `src/songsheets/compare.py`, replace the import block with:

```python
from __future__ import annotations

import enum
from collections.abc import Sequence
from dataclasses import dataclass

from songsheets import chords, profile
from songsheets.check import is_label, line_place, numbered_lines
from songsheets.docx_io import Document, Line, PageSetup
from songsheets.render.positions import Page
```

and add these after `text_rows`:

```python
def _column_left(page: PageSetup, left: int) -> int:
    """Return the left edge, in millipoints, of the column a character at ``left`` is in.

    Columns are equal in width. A character counts as in a column from half a gap before the
    column's edge, since a letter can start a little left of the edge it is set against.
    """
    scale = profile.TWIPS_TO_MILLIPOINTS
    columns = max(page.columns, 1)
    inside = page.page_width - page.margin_left - page.margin_right
    width = (inside - (columns - 1) * page.column_gap) // columns
    pitch = (width + page.column_gap) * scale
    first = page.margin_left * scale
    index = (left - first + page.column_gap * scale // 2) // pitch
    return first + min(max(index, 0), columns - 1) * pitch


def _line_lefts(document: Document, pages: Sequence[Page], name: str) -> list[list[int]]:
    """Return, for each line of ``document``, where each of its characters was drawn.

    White space is left out on both sides. The characters Ghostscript read from the PDF come
    in the order of the file's own text (measured 2026-12-10 on five Lorem sheets), so the
    two are walked together; each position is in millipoints from its column's left edge.

    Raises:
        CompareError: The drawn characters are not the file's characters, in number or in
            order; the message names the file and the line, never the text.

    """
    drawn = [char for page in pages for char in page.chars if not char.text.isspace()]
    lefts: list[list[int]] = []
    at = 0
    for numbered in numbered_lines(document):
        found: list[int] = []
        for character in _text_of(numbered.line):
            if character.isspace():
                continue
            if at >= len(drawn) or drawn[at].text != character:
                raise CompareError(
                    f"{name}: line {numbered.number} was not drawn as the file has it, so "
                    "chord positions cannot be read"
                )
            found.append(drawn[at].left - _column_left(document.page, drawn[at].left))
            at += 1
        lefts.append(found)
    if at != len(drawn):
        raise CompareError(
            f"{name}: {len(drawn) - at} characters were drawn that are not in the file's "
            "lines, so chord positions cannot be read"
        )
    return lefts


def _plain_runs_bold(line: Line) -> bool | None:
    """Say whether a line's worded runs that are not italic are all bold, or none of them is.

    ``True`` is a bold line (a chord line, a label, a title), ``False`` a regular one (a lyric
    line), and ``None`` a line that is mixed or has no such run (a road map line, a note).
    """
    plain = [run.bold for run in line.runs if run.text.strip() and not run.italic]
    if plain and all(plain):
        return True
    if plain and not any(plain):
        return False
    return None


def _is_chord(token: str) -> bool:
    """Whether a word is a chord in letters or in numbers, a bar line or a repeat count."""
    if token == "|" or (token[:1] in "xX" and token[1:].isdigit()):
        return True
    for parse in (chords.parse_letters, chords.parse_numbers):
        try:
            parse(token)
        except chords.ChordError:
            continue
        return True
    return False


def _marks(text: str, lefts: Sequence[int]) -> tuple[Mark, ...]:
    """Return each word of a chord line with where its first character was drawn."""
    marks: list[Mark] = []
    drawn = 0
    for word in text.split():
        marks.append(Mark(word, lefts[drawn]))
        drawn += len(word)
    return tuple(marks)


def _letters(line: Line, lefts: Sequence[int]) -> tuple[str, tuple[int, ...]]:
    """Return a lyric line's letters and where each was drawn.

    A letter is any character of a regular run (not bold, not italic) other than white space
    and a spaced hyphen (a hyphen with white space or the line's edge on each side), so a cue
    after the words, a spread and ``Lo - rem`` for ``Lorem`` change nothing.
    """
    text = _text_of(line)
    regular = [not (run.bold or run.italic) for run in line.runs for _ in run.text]
    kept: list[str] = []
    places: list[int] = []
    drawn = 0
    for index, character in enumerate(text):
        if character.isspace():
            continue
        alone = (index == 0 or text[index - 1].isspace()) and (
            index + 1 == len(text) or text[index + 1].isspace()
        )
        if regular[index] and not (character == "-" and alone):
            kept.append(character)
            places.append(lefts[drawn])
        drawn += 1
    return "".join(kept), tuple(places)


def chart_rows(document: Document, pages: Sequence[Page], name: str) -> tuple[Row, ...]:
    """Return a chart's rows: text lines, lyric lines with their chords, chord-only lines.

    ``pages`` are the characters of ``document`` as LibreOffice drew it, and ``name`` is the
    file's name for an error message. A bold line that is not a label, directly over a
    regular line, is a chord line: the two make one row. A bold line of nothing but chords
    and bars with no lyric under it is a chord-only row. Every other line that holds text is
    a text row; empty lines are left out.

    Raises:
        CompareError: The file has a footer (a combined file, which cannot be compared yet),
            or ``pages`` are not this document's characters.

    """
    if document.footer is not None:
        raise CompareError(f"{name}: a file with a page footer cannot be compared yet")
    lines = numbered_lines(document)
    lefts = _line_lefts(document, pages, name)
    rows: list[Row] = []
    index = 0
    while index < len(lines):
        numbered = lines[index]
        text = _text_of(numbered.line)
        following = lines[index + 1] if index + 1 < len(lines) else None
        index += 1
        if not text.strip():
            continue
        chord_like = _plain_runs_bold(numbered.line) is True and not is_label(
            "".join(run.text for run in numbered.line.runs if not run.italic)
        )
        marks = _marks(text, lefts[index - 1]) if chord_like else ()
        if chord_like and following is not None and _plain_runs_bold(following.line) is False:
            key, letters = _letters(following.line, lefts[index])
            rows.append(Row(RowKind.WORDS, line_place(following), key, marks, letters))
            index += 1
        elif chord_like and all(_is_chord(word) for word in text.split()):
            rows.append(Row(RowKind.CHORDS, line_place(numbered), "", marks))
        else:
            rows.append(Row(RowKind.TEXT, line_place(numbered), " ".join(text.split())))
    return tuple(rows)
```

- [ ] **Step 5: Run the tests to verify they pass**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compare.py tests/fitness -q --no-testmon
```

Expected: all pass (15 tests in `test_compare.py`). Then:

```bash
uv run ruff format --check . && uv run ruff check . && uv run lint-imports && uv run mypy
```

Expected: clean.

- [ ] **Step 6: Commit**

```bash
git add tests/compare_helpers.py src/songsheets/compare.py tests/unit/test_compare.py
```

```bash
git commit -m "feat(compare): read a chart's rows from its lines and drawn characters"
```

Then check it landed: `git log --oneline -1` shows the message above.

---

### Task 3: Comparing two lists of rows

**Files:**

- Modify: `src/songsheets/compare.py`
- Modify: `tests/unit/test_compare.py`

**Interfaces:**

- Consumes: Task 1's `Row`, `RowKind`, `Mark`; Task 2's `chart_rows` and the test helpers
  `lorem`, `verse`, `rows_of`, `SPACE`, `PLACE`, `WORDS`; `profile.ALLOWANCE`.
- Produces: `compare.Moved`, `compare.Noted`, `compare.Comparison` (`over`, `largest`,
  `same`, `summary`, `lines`), `compare.compare_rows(reference: Sequence[Row], sheet:
  Sequence[Row]) -> Comparison`.

- [ ] **Step 1: Write the failing tests**

In `tests/unit/test_compare.py`, add `Comparison`, `Moved`, `Noted` and `compare_rows` to
the names imported from `songsheets.compare`, add the import

```python
from songsheets.profile import ALLOWANCE
```

and add these classes after `TestChartRows`:

```python
class TestCompareRows:
    """Tests of :func:`songsheets.compare.compare_rows`."""

    def test_the_same_rows_are_the_same(self) -> None:
        """When a chart is compared with itself, compare_rows should find nothing.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        rows = rows_of(verse())

        # Act
        result = compare_rows(rows, rows)

        # Assert
        assert result == Comparison()
        assert result.same

    def test_one_moved_chord_is_the_only_one_reported(self) -> None:
        """When one chord sits a space further right, only that chord should be reported.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = rows_of(verse("G      C     D"))
        sheet = rows_of(verse("G       C    D"))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(moved=(Moved(PLACE, "C", SPACE),))
        assert not result.same

    def test_a_chord_moved_left_is_negative(self) -> None:
        """When a chord sits a space further left, its move should be negative.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = rows_of(verse("G       C    D"))
        sheet = rows_of(verse("G      C     D"))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result.moved == (Moved(PLACE, "C", -SPACE),)

    def test_a_spread_lyric_moves_no_chord(self) -> None:
        """When the words and a chord are both pushed right by a spread, nothing should move.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        bold = Line(
            runs=(Run("G", 12.0, bold=True), Run("   ", 12.0), Run("      C", 12.0, bold=True)),
            break_size=12.0,
            break_bold=True,
        )
        reference = rows_of(lorem(label("Verse 1"), chord_line("G      C"), lyric("Lo rem ipsum")))
        sheet = rows_of(lorem(label("Verse 1"), bold, lyric("Lo    rem ipsum")))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison()

    def test_a_chord_and_its_lyric_in_different_columns_show_no_move(self) -> None:
        """When a chord line ends column one and its lyric starts column two, nothing moved.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        document = verse()
        reference = rows_of(document)
        sheet = rows_of(document, second_column_from=6)

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison()

    def test_an_added_chord_is_added_not_moved(self) -> None:
        """When the sheet has one more chord, it should be reported as added and nothing moved.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = rows_of(verse("G      C"))
        sheet = rows_of(verse("G      C     D"))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(added=(Noted(PLACE, "D"),))

    def test_a_removed_chord_is_removed_not_moved(self) -> None:
        """When the sheet has one chord fewer, it should be reported as removed.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = rows_of(verse("G      C     D"))
        sheet = rows_of(verse("G      C"))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(removed=(Noted(PLACE, "D"),))

    def test_a_renamed_chord_is_removed_and_added(self) -> None:
        """When a chord has another name in the sheet, one should be removed and one added.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = rows_of(verse("G      C"))
        sheet = rows_of(verse("G      Am"))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(added=(Noted(PLACE, "Am"),), removed=(Noted(PLACE, "C"),))

    def test_a_changed_word_is_a_changed_line_with_no_chord_moved(self) -> None:
        """When one word of a lyric differs, the line should be changed and no chord moved.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = rows_of(verse())
        sheet = rows_of(verse(words="Lorem amet dolor sit amet"))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(lines_changed=(Noted("line 7 (Lorem amet)"),))

    def test_a_line_only_the_sheet_has_is_added(self) -> None:
        """When the sheet has one more line, it should be reported as an added line.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        body = (label("Verse 1"), chord_line("G"), lyric(WORDS))
        reference = rows_of(lorem(*body))
        sheet = rows_of(lorem(*body, lyric("Sed do eiusmod")))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(lines_added=(Noted("line 8 (Sed do)"),))

    def test_a_line_only_the_reference_has_is_removed(self) -> None:
        """When the sheet lacks a line, it should be reported as removed, by its old place.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        body = (label("Verse 1"), chord_line("G"), lyric(WORDS))
        reference = rows_of(lorem(*body, lyric("Sed do eiusmod")))
        sheet = rows_of(lorem(*body))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(lines_removed=(Noted("line 8 (Sed do)"),))

    def test_a_chord_only_line_is_measured_from_the_column_edge(self) -> None:
        """When a chord on a chord-only line sits a space further right, it should be reported.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        after = (label("Verse 1"), lyric(WORDS))
        reference = rows_of(lorem(label("Intro"), chord_line("G C"), *after))
        sheet = rows_of(lorem(label("Intro"), chord_line("G  C"), *after))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(moved=(Moved("line 6 (G C)", "C", SPACE),))


class TestComparison:
    """Tests of :class:`songsheets.compare.Comparison`."""

    SMALL = Moved(PLACE, "G", 560)
    LARGE = Moved(PLACE, "C", -3340)

    def test_a_move_inside_the_allowance_is_still_the_same(self) -> None:
        """When every move is 0.8 pt or less, the sheets should count as the same.

        Function under test: :attr:`songsheets.compare.Comparison.same`
        """
        # Arrange
        result = Comparison(moved=(self.SMALL, Moved(PLACE, "D", ALLOWANCE)))

        # Act & Assert
        assert result.same
        assert result.over() == ()
        assert result.summary() == "the same"

    def test_the_largest_move_ignores_direction(self) -> None:
        """When a chord moved left, largest should give the distance without its sign.

        Function under test: :attr:`songsheets.compare.Comparison.largest`
        """
        # Arrange
        result = Comparison(moved=(self.SMALL, self.LARGE))

        # Act & Assert
        assert result.largest == 3340
        assert Comparison().largest == 0

    def test_the_summary_counts_each_kind_of_difference(self) -> None:
        """When several things differ, summary should count each, with plurals.

        Function under test: :meth:`songsheets.compare.Comparison.summary`
        """
        # Arrange
        result = Comparison(
            moved=(self.LARGE, replace(self.LARGE, name="D"), self.SMALL),
            added=(Noted(PLACE, "Am"),),
            removed=(Noted(PLACE, "Em"),),
            lines_changed=(Noted("line 9 (Sed do)"),),
            lines_added=(Noted("line 11 (Ut labore)"), Noted("line 12 (Et dolore)")),
            lines_removed=(Noted("line 14 (Magna aliqua)"),),
        )

        # Act
        summary = result.summary()

        # Assert
        assert summary == (
            "2 chords moved, 1 chord added, 1 chord removed, 1 line changed, "
            "2 lines added, 1 line removed"
        )

    def test_the_printed_lines_leave_out_the_smaller_moves(self) -> None:
        """When a move is inside the allowance, lines should count it and not list it.

        Function under test: :meth:`songsheets.compare.Comparison.lines`
        """
        # Arrange
        result = Comparison(
            moved=(self.SMALL, self.LARGE),
            added=(Noted(PLACE, "Am"),),
            lines_changed=(Noted("line 9 (Sed do)"),),
        )

        # Act
        printed = result.lines()

        # Assert
        assert printed == [
            f"  {PLACE}: C moved 3.34 pt left",
            "  largest move: 3.34 pt",
            "  1 smaller move (0.80 pt or less) not listed; --all lists them",
            f"  {PLACE}: Am added",
            "  line 9 (Sed do): the words changed; its chords were not compared",
            "1 chord moved, 1 chord added, 1 line changed",
        ]

    def test_show_all_lists_the_smaller_moves_too(self) -> None:
        """When show_all is set, lines should list every move and no count of smaller ones.

        Function under test: :meth:`songsheets.compare.Comparison.lines`
        """
        # Arrange
        result = Comparison(moved=(self.SMALL, self.LARGE))

        # Act
        printed = result.lines(show_all=True)

        # Assert
        assert printed == [
            f"  {PLACE}: G moved 0.56 pt right",
            f"  {PLACE}: C moved 3.34 pt left",
            "  largest move: 3.34 pt",
            "1 chord moved",
        ]

    def test_nothing_different_prints_one_line(self) -> None:
        """When nothing differs, lines should be the summary alone.

        Function under test: :meth:`songsheets.compare.Comparison.lines`
        """
        # Act & Assert
        assert Comparison().lines() == ["the same"]
```

Then run `uv run ruff check --fix tests/unit/test_compare.py` to put the imports in order.

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compare.py -q --no-testmon
```

Expected: an error while collecting, `ImportError: cannot import name 'Comparison' from
'songsheets.compare'`.

- [ ] **Step 3: Write the comparison**

In `src/songsheets/compare.py`, add `import difflib` as the first import after
`from __future__ import annotations`, and add these after `chart_rows`:

```python
@dataclass(frozen=True)
class Moved:
    """A chord that is in both sheets but not in the same place.

    ``millipoints`` is how far right of its place in the reference sheet it starts (negative:
    left), measured from the same letter of the lyric in both.
    """

    place: str
    name: str
    millipoints: int


@dataclass(frozen=True)
class Noted:
    """A chord or a line that only one of the two sheets has, or a line whose words changed."""

    place: str
    name: str = ""


@dataclass(frozen=True)
class Comparison:
    """How a sheet differs from a reference sheet.

    ``moved`` holds every chord that is not exactly where the reference has it, however
    little. ``added`` and ``lines_added`` are in the sheet only, ``removed`` and
    ``lines_removed`` in the reference only (their places are the reference's line numbers);
    ``lines_changed`` are lines whose words differ, whose chords are then not compared.
    """

    moved: tuple[Moved, ...] = ()
    added: tuple[Noted, ...] = ()
    removed: tuple[Noted, ...] = ()
    lines_changed: tuple[Noted, ...] = ()
    lines_added: tuple[Noted, ...] = ()
    lines_removed: tuple[Noted, ...] = ()

    def over(self, allowance: int = profile.ALLOWANCE) -> tuple[Moved, ...]:
        """Return the chords that moved more than ``allowance`` millipoints (0.8 pt)."""
        return tuple(move for move in self.moved if abs(move.millipoints) > allowance)

    @property
    def largest(self) -> int:
        """The largest move in millipoints, without its direction; 0 when nothing moved."""
        return max((abs(move.millipoints) for move in self.moved), default=0)

    @property
    def same(self) -> bool:
        """Whether nothing differs: no chord moved past the allowance, and nothing else at all."""
        return not (
            self.over()
            or self.added
            or self.removed
            or self.lines_changed
            or self.lines_added
            or self.lines_removed
        )

    def summary(self) -> str:
        """Say what differs in one line: ``3 chords moved, 1 line changed``, or ``the same``."""
        counts = (
            (len(self.over()), "chord", "moved"),
            (len(self.added), "chord", "added"),
            (len(self.removed), "chord", "removed"),
            (len(self.lines_changed), "line", "changed"),
            (len(self.lines_added), "line", "added"),
            (len(self.lines_removed), "line", "removed"),
        )
        parts = [f"{n} {what}{'s' if n > 1 else ''} {verb}" for n, what, verb in counts if n]
        return ", ".join(parts) or "the same"

    def lines(self, *, show_all: bool = False) -> list[str]:
        """Return the comparison as printed lines; ``show_all`` lists the smaller moves too.

        Each chord that moved more than the allowance, then the largest move, then the count
        of smaller moves, then the chords and lines only one sheet has, then the summary.
        """
        over = self.over()
        listed = self.moved if show_all else over
        printed = [
            f"  {move.place}: {move.name} moved {_points(abs(move.millipoints))} "
            f"{'right' if move.millipoints > 0 else 'left'}"
            for move in listed
        ]
        if self.moved:
            printed.append(f"  largest move: {_points(self.largest)}")
        smaller = len(self.moved) - len(over)
        if smaller and not show_all:
            printed.append(
                f"  {smaller} smaller move{'s' if smaller > 1 else ''} "
                f"({_points(profile.ALLOWANCE)} or less) not listed; --all lists them"
            )
        printed.extend(f"  {note.place}: {note.name} added" for note in self.added)
        printed.extend(f"  {note.place}: {note.name} removed" for note in self.removed)
        printed.extend(
            f"  {note.place}: the words changed; its chords were not compared"
            for note in self.lines_changed
        )
        printed.extend(f"  {note.place}: line added" for note in self.lines_added)
        printed.extend(f"  {note.place}: line removed" for note in self.lines_removed)
        printed.append(self.summary())
        return printed


def _points(millipoints: int) -> str:
    """Write a distance in points to two places: ``0.83 pt``."""
    return f"{millipoints / 1000:.2f} pt"


def _anchor(left: int, letters: Sequence[int]) -> int:
    """Return the index of the letter that starts nearest ``left``; a tie goes to the earlier."""
    return min(range(len(letters)), key=lambda index: (abs(letters[index] - left), index))


def _compare_marks(
    reference: Row, sheet: Row, moved: list[Moved], added: list[Noted], removed: list[Noted]
) -> None:
    """Compare the chords of two rows that are the same row, adding what differs to the lists.

    Chords are paired by name, in order. A paired chord's place is measured from the letter
    nearest it in the reference, and from that same letter in the sheet; on a row with no
    letters (a chord-only line) it is measured from the column's left edge.
    """
    matcher = difflib.SequenceMatcher(
        None, [m.name for m in reference.marks], [m.name for m in sheet.marks], autojunk=False
    )
    for tag, old_from, old_to, new_from, new_to in matcher.get_opcodes():
        if tag != "equal":
            removed.extend(Noted(reference.place, m.name) for m in reference.marks[old_from:old_to])
            added.extend(Noted(sheet.place, m.name) for m in sheet.marks[new_from:new_to])
            continue
        for old, new in zip(
            reference.marks[old_from:old_to], sheet.marks[new_from:new_to], strict=True
        ):
            before, after = old.left, new.left
            if reference.letters:
                letter = _anchor(old.left, reference.letters)
                before -= reference.letters[letter]
                after -= sheet.letters[letter]
            if after != before:
                moved.append(Moved(sheet.place, new.name, after - before))


def compare_rows(reference: Sequence[Row], sheet: Sequence[Row]) -> Comparison:
    """Return how the rows of ``sheet`` differ from the rows of ``reference``.

    Rows are paired by kind and key, in order. Two rows with the same key have their chords
    compared. Where a run of rows differs, the rows are paired in order as changed lines and
    any left over are added or removed lines.
    """
    moved: list[Moved] = []
    added: list[Noted] = []
    removed: list[Noted] = []
    changed: list[Noted] = []
    lines_added: list[Noted] = []
    lines_removed: list[Noted] = []
    matcher = difflib.SequenceMatcher(
        None,
        [(row.kind, row.key) for row in reference],
        [(row.kind, row.key) for row in sheet],
        autojunk=False,
    )
    for tag, old_from, old_to, new_from, new_to in matcher.get_opcodes():
        if tag == "equal":
            for old, new in zip(reference[old_from:old_to], sheet[new_from:new_to], strict=True):
                _compare_marks(old, new, moved, added, removed)
            continue
        paired = min(old_to - old_from, new_to - new_from)
        changed.extend(Noted(row.place) for row in sheet[new_from : new_from + paired])
        lines_added.extend(Noted(row.place) for row in sheet[new_from + paired : new_to])
        lines_removed.extend(Noted(row.place) for row in reference[old_from + paired : old_to])
    return Comparison(
        tuple(moved),
        tuple(added),
        tuple(removed),
        tuple(changed),
        tuple(lines_added),
        tuple(lines_removed),
    )
```

- [ ] **Step 4: Run the tests to verify they pass**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compare.py tests/fitness -q --no-testmon
```

Expected: all pass (33 tests in `test_compare.py`). Then:

```bash
uv run ruff format --check . && uv run ruff check . && uv run lint-imports && uv run mypy
```

Expected: clean.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/compare.py tests/unit/test_compare.py
```

```bash
git commit -m "feat(compare): compare two sheets' rows: chords moved, added, removed; lines changed"
```

Then check it landed: `git log --oneline -1` shows the message above.

---

### Task 4: `compare_files`, the one call a command makes

**Files:**

- Modify: `src/songsheets/compare.py`
- Modify: `tests/unit/test_compare.py`

**Interfaces:**

- Consumes: Tasks 1 to 3; `docx_io.from_bytes(data: bytes, name: str) -> Document`,
  `docx_io.DocxError`, `docx_io.to_bytes` (tests).
- Produces: `compare.compare_files(reference: Path, sheet: Path, *, chart: bool, draw:
  Callable[[Path], Sequence[Page]]) -> Comparison`. `draw` is called once for each file,
  reference first, only for a chart, and not at all when the two files' bytes are equal.

- [ ] **Step 1: Write the failing tests**

In `tests/unit/test_compare.py`, add `compare_files` to the names imported from
`songsheets.compare`, add `to_bytes` to the names imported from `songsheets.docx_io`, add
the import

```python
from pathlib import Path
```

and add this class at the end of the file:

```python
class TestCompareFiles:
    """Tests of :func:`songsheets.compare.compare_files`."""

    @staticmethod
    def _write(folder: Path, name: str, document: Document) -> Path:
        """Write ``document`` as ``folder / name`` and return the path."""
        path = folder / name
        path.write_bytes(to_bytes(document))
        return path

    @staticmethod
    def _never(path: Path) -> tuple[Page, ...]:
        """Stand in for a renderer that must not be called."""
        raise AssertionError(f"{path.name} was drawn")

    def test_equal_bytes_are_the_same_and_nothing_is_drawn(self, tmp_path: Path) -> None:
        """When the two files hold the same bytes, nothing should be drawn or reported.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        reference = self._write(tmp_path, "old.docx", verse())
        sheet = self._write(tmp_path, "new.docx", verse())

        # Act
        result = compare_files(reference, sheet, chart=True, draw=self._never)

        # Assert
        assert result == Comparison()

    def test_a_chart_is_drawn_once_for_each_file(self, tmp_path: Path) -> None:
        """When two charts differ, each should be drawn once and their chords compared.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        documents = {"old.docx": verse("G      C     D"), "new.docx": verse("G       C    D")}
        paths = [self._write(tmp_path, name, document) for name, document in documents.items()]
        asked: list[str] = []

        def draw(path: Path) -> tuple[Page, ...]:
            asked.append(path.name)
            return drawn(documents[path.name])

        # Act
        result = compare_files(paths[0], paths[1], chart=True, draw=draw)

        # Assert
        assert asked == ["old.docx", "new.docx"]
        assert result == Comparison(moved=(Moved(PLACE, "C", SPACE),))

    def test_a_lyrics_sheet_is_compared_by_its_lines_and_never_drawn(self, tmp_path: Path) -> None:
        """When the files are lyrics sheets, a changed word should be found without drawing.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        reference = self._write(tmp_path, "old.docx", chart(title("Lorem"), lyric(WORDS)))
        sheet = self._write(tmp_path, "new.docx", chart(title("Lorem"), lyric("Lorem amet")))

        # Act
        result = compare_files(reference, sheet, chart=False, draw=self._never)

        # Assert
        assert result == Comparison(lines_changed=(Noted("line 2 (Lorem amet)"),))

    def test_a_file_that_is_not_a_word_file_is_refused(self, tmp_path: Path) -> None:
        """When a file is not a .docx inside, compare_files should name it.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        reference = tmp_path / "old.docx"
        reference.write_bytes(b"not a zip")
        sheet = self._write(tmp_path, "new.docx", verse())

        # Act & Assert
        with pytest.raises(CompareError, match=r"old\.docx"):
            compare_files(reference, sheet, chart=True, draw=self._never)

    def test_a_missing_file_is_refused(self, tmp_path: Path) -> None:
        """When a file is not there, compare_files should say it could not be read.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        sheet = self._write(tmp_path, "new.docx", verse())

        # Act & Assert
        with pytest.raises(CompareError, match=r"old\.docx: could not read the file"):
            compare_files(tmp_path / "old.docx", sheet, chart=True, draw=self._never)
```

Then run `uv run ruff check --fix tests/unit/test_compare.py` to put the imports in order.

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compare.py -q --no-testmon
```

Expected: an error while collecting, `ImportError: cannot import name 'compare_files' from
'songsheets.compare'`.

- [ ] **Step 3: Write `compare_files`**

In `src/songsheets/compare.py`, the import block becomes:

```python
from __future__ import annotations

import difflib
import enum
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from songsheets import chords, profile
from songsheets.check import is_label, line_place, numbered_lines
from songsheets.docx_io import Document, DocxError, Line, PageSetup, from_bytes
from songsheets.render.positions import Page
```

and add this at the end of the file:

```python
def compare_files(
    reference: Path,
    sheet: Path,
    *,
    chart: bool,
    draw: Callable[[Path], Sequence[Page]],
) -> Comparison:
    """Read two ``.docx`` files and return how ``sheet`` differs from ``reference``.

    Two files with the same bytes are the same, and nothing is drawn. Otherwise a ``chart``
    is compared as it is drawn: ``draw`` is called once for each file and returns its pages
    of characters (the caller renders, and picks the folder and the LibreOffice profile). A
    lyrics sheet (``chart`` false) is compared by its lines, and ``draw`` is not called.
    Whatever ``draw`` raises comes out unchanged.

    Raises:
        CompareError: A file cannot be read as a Word file, or cannot be compared (see
            :func:`chart_rows`). The message names the file.

    """
    documents: list[Document] = []
    contents: list[bytes] = []
    for path in (reference, sheet):
        try:
            data = path.read_bytes()
            documents.append(from_bytes(data, path.name))
        except OSError as error:
            raise CompareError(f"{path}: could not read the file: {error}") from error
        except DocxError as error:
            raise CompareError(str(error)) from error
        contents.append(data)
    if contents[0] == contents[1]:
        return Comparison()
    if not chart:
        return compare_rows(text_rows(documents[0]), text_rows(documents[1]))
    return compare_rows(
        chart_rows(documents[0], draw(reference), reference.name),
        chart_rows(documents[1], draw(sheet), sheet.name),
    )
```

- [ ] **Step 4: Run the tests to verify they pass**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compare.py tests/fitness -q --no-testmon
```

Expected: all pass (38 tests in `test_compare.py`). Then:

```bash
uv run ruff format --check . && uv run ruff check . && uv run lint-imports && uv run mypy
```

Expected: clean.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/compare.py tests/unit/test_compare.py
```

```bash
git commit -m "feat(compare): add compare_files, which reads two files and compares them"
```

Then check it landed: `git log --oneline -1` shows the message above.

---

### Task 5: `sheets check --against`, `--all` and `--pages`

**Files:**

- Modify: `src/songsheets/commands/check.py` (the whole file is replaced)
- Create: `tests/unit/test_command_check_against.py`
- Modify: `README.md` (the `sheets check` row of "Commands built so far")
- Not edited, must keep passing: `tests/unit/test_command_check.py`, `tests/unit/test_cli.py`

**Interfaces:**

- Consumes: `compare.compare_files`, `compare.Comparison` (`same`, `lines(show_all=...)`),
  `compare.CompareError`; `render.render(docx, out_dir, *, profile=...) -> Rendering`,
  `render.page_images(pdf, out_dir, *, dpi=...)`, `render.libreoffice_profile()`,
  `render.RenderError`, `render.Page`; `render.process.work_folder(quiet_removal=True)`;
  `check.check_file`, `check.Report` (`kind`, `findings`, `lines(name)`), `check.Kind`
  (`is_chart`, `is_combined`); `tests.compare_helpers.drawn`; `tests.docx_helpers.copy_sample`.
- Produces: `commands.check.Drawn(page_count: int, pages: tuple[Page, ...])`,
  `commands.check.draw_file(docx: Path, *, profile: LibreOfficeProfile | None = None,
  images_to: Path | None = None) -> Drawn`, `commands.check.PAGES_PREFIX`, `PAGES_DPI`,
  `AGAINST_FOLDER`; the options `--against <other.docx>`, `--all`, `--pages`; exit status
  0, 1 or 2 as design decision 11 says. `count_pages` and `COMMAND` keep their names.

The output, in order: the rule report exactly as today; then, with `--against`, a line
`<file name> against <other file name>:` and `Comparison.lines()`; then, with `--pages`, a
line `page images: <folder>`.

- [ ] **Step 1: Write the failing tests**

Create `tests/unit/test_command_check_against.py`:

```python
"""Tests of ``sheets check --against`` and ``--pages``, run through ``cli.main``.

The renderer is replaced in every test (``tests.compare_helpers.drawn`` draws the pages), so
no test starts LibreOffice or Ghostscript.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from songsheets import cli, render
from songsheets.commands import check as check_command
from songsheets.docx_io import Run, read_docx, to_bytes
from songsheets.metrics import Face, text_width
from tests.compare_helpers import drawn
from tests.docx_helpers import copy_sample

NAME = "Lorem Ipsum - G.docx"
CHORD_LINE = 5
"""The index of the keyed sample's first chord line, which ends ``G/B   C``."""

SPACE = text_width(" ", 12.0, Face.BOLD)
FINE = text_width(" ", 2.0, Face.BOLD)

Draws = list[tuple[Path, Path | None]]


def fake_draw(draws: Draws, error: Exception | None = None) -> Callable[..., check_command.Drawn]:
    """Return a stand-in for ``draw_file`` that notes each call and draws with the helper.

    It writes one page image when asked for images, and raises ``error`` when given one.
    """

    def draw_file(
        docx: Path, *, profile: object = None, images_to: Path | None = None
    ) -> check_command.Drawn:
        draws.append((docx, images_to))
        if error is not None:
            raise error
        if images_to is not None:
            (images_to / f"{docx.stem}-1.png").write_bytes(b"png")
        return check_command.Drawn(1, drawn(read_docx(docx)))

    return draw_file


def last_chord_moved(source: Path, target: Path, *, fine: bool = False) -> Path:
    """Write ``source`` as ``target`` with the first chord line's last chord further right.

    One bold space further (3.34 pt), or with ``fine`` one 2 pt bold space (0.56 pt).
    """
    document = read_docx(source)
    paragraph = document.paragraphs[0]
    lines = list(paragraph.lines)
    line = lines[CHORD_LINE]
    run = line.runs[-1]
    assert run.text.endswith("G/B   C")
    runs: tuple[Run, ...]
    if fine:
        runs = (
            replace(run, text=run.text[:-1]),
            Run(" ", 2.0, bold=True),
            Run("C", 12.0, bold=True),
        )
    else:
        runs = (replace(run, text=run.text[:-1] + " C"),)
    lines[CHORD_LINE] = replace(line, runs=(*line.runs[:-1], *runs))
    changed = replace(document, paragraphs=(replace(paragraph, lines=tuple(lines)),))
    target.write_bytes(to_bytes(changed))
    return target


@pytest.fixture
def draws(monkeypatch: pytest.MonkeyPatch) -> Draws:
    """Replace the renderer with the helper and return the list of its calls."""
    calls: Draws = []
    monkeypatch.setattr(check_command, "draw_file", fake_draw(calls))
    return calls


@pytest.fixture
def temp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the temporary folder at a folder of the test's own and return it."""
    folder = tmp_path / "temp"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folder))
    return folder


def old_folder(tmp_path: Path) -> Path:
    """Make and return a folder for the file to compare against."""
    folder = tmp_path / "old"
    folder.mkdir()
    return folder


class TestAgainst:
    """Tests of ``sheets check <file> --against <other>``."""

    def test_a_copy_is_the_same(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the other file is a copy, it should say the same and return 0, drawing nothing.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        other = copy_sample(old_folder(tmp_path), NAME)

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        out = capsys.readouterr().out.splitlines()
        assert code == 0
        assert out[-2:] == [f"{NAME} against {NAME}:", "the same"]
        assert draws == [(path, None)]

    def test_one_moved_chord_is_reported_and_no_other(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When one chord of the other file sits a space further right, only it is reported.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        other = last_chord_moved(path, old_folder(tmp_path) / NAME)

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        out = capsys.readouterr().out.splitlines()
        moved = f"{SPACE / 1000:.2f} pt"
        assert code == 1
        assert out[-4:] == [
            f"{NAME} against {NAME}:",
            f"  line 7 (Lorem ipsum): C moved {moved} left",
            f"  largest move: {moved}",
            "1 chord moved",
        ]
        assert draws == [(path, None), (other, None)]

    def test_a_smaller_move_is_counted_and_the_sheet_is_the_same(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a chord moved 0.8 pt or less, it should be counted, not listed, and return 0.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        other = last_chord_moved(path, old_folder(tmp_path) / NAME, fine=True)

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        out = capsys.readouterr().out.splitlines()
        assert code == 0
        assert out[-3:] == [
            f"  largest move: {FINE / 1000:.2f} pt",
            "  1 smaller move (0.80 pt or less) not listed; --all lists them",
            "the same",
        ]

    def test_all_lists_the_smaller_move(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --all is given, a move of 0.8 pt or less should be listed too.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        other = last_chord_moved(path, old_folder(tmp_path) / NAME, fine=True)

        # Act
        code = cli.main(["check", str(path), "--against", str(other), "--all"])

        # Assert
        out = capsys.readouterr().out.splitlines()
        assert code == 0
        assert out[-3:] == [
            f"  line 7 (Lorem ipsum): C moved {FINE / 1000:.2f} pt left",
            f"  largest move: {FINE / 1000:.2f} pt",
            "the same",
        ]

    def test_all_without_against_is_refused(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --all is given alone, it should say --all needs --against and return 2.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)

        # Act
        code = cli.main(["check", str(path), "--all"])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert captured.err.strip() == "sheets check: --all needs --against <other.docx>"
        assert (captured.out, draws) == ("", [])

    def test_a_lyrics_sheet_is_compared_without_drawing_the_other_file(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a lyrics sheet is compared, only its own page count should need a render.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        name = "Lorem Ipsum - lyrics.docx"
        path = copy_sample(tmp_path, name, "lyrics")
        other = copy_sample(old_folder(tmp_path), name, "congregation")

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        out = capsys.readouterr().out.splitlines()
        assert code == 1
        assert out[-1] != "the same"
        assert draws == [(path, None)]

    def test_a_combined_file_is_not_compared(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the file is a combined file, it should say that cannot be compared yet.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, "11-22-26 chords.docx")
        other = copy_sample(old_folder(tmp_path), NAME)

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        assert code == 2
        assert "a combined file cannot be compared yet" in capsys.readouterr().err

    def test_a_missing_other_file_is_named(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the other file is not there, the rules should print and the status be 2.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        other = tmp_path / "old" / NAME

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert captured.out.splitlines()[-1] == "no rule breaks"
        assert f"{other}: could not read the file" in captured.err

    def test_a_render_failure_is_met_once(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the render fails, the findings should print, the status be 2, one try made.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        other = last_chord_moved(path, old_folder(tmp_path) / NAME)
        calls: Draws = []
        failure = render.RenderError("LibreOffice was not found")
        monkeypatch.setattr(check_command, "draw_file", fake_draw(calls, failure))

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert captured.out.splitlines()[-1] == "no rule breaks"
        assert "the page count needs a rendered file: LibreOffice was not found" in captured.err
        assert calls == [(path, None)]

    def test_the_plain_check_does_not_use_the_shared_renderer(
        self, tmp_path: Path, draws: Draws, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When neither option is given, the page count should come from count_pages.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        monkeypatch.setattr(check_command, "count_pages", lambda docx: 1)

        # Act
        code = cli.main(["check", str(path)])

        # Assert
        assert (code, draws) == (0, [])


class TestPages:
    """Tests of ``sheets check <file> --pages``."""

    def test_images_go_into_a_new_temporary_folder_that_is_printed(
        self, tmp_path: Path, temp: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --pages is given, the images should be in a new printed temporary folder.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        songs = tmp_path / "song"
        songs.mkdir()
        path = copy_sample(songs, NAME)

        # Act
        code = cli.main(["check", str(path), "--pages"])

        # Assert
        out = capsys.readouterr().out.splitlines()
        folder = Path(out[-1].removeprefix("page images: "))
        assert code == 0
        assert folder.parent == temp
        assert folder.name.startswith(check_command.PAGES_PREFIX)
        assert [image.name for image in folder.iterdir()] == ["Lorem Ipsum - G-1.png"]
        assert list(songs.iterdir()) == [path]
        assert draws == [(path, folder)]

    def test_the_other_files_pages_go_into_the_against_folder(
        self, tmp_path: Path, temp: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --pages and --against are given, the other file's pages go in ``against``.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        other = last_chord_moved(path, old_folder(tmp_path) / NAME)

        # Act
        code = cli.main(["check", str(path), "--against", str(other), "--pages"])

        # Assert
        out = capsys.readouterr().out.splitlines()
        folder = Path(out[-1].removeprefix("page images: "))
        assert code == 1
        assert sorted(str(image.relative_to(folder)) for image in folder.rglob("*.png")) == [
            "Lorem Ipsum - G-1.png",
            str(Path("against") / "Lorem Ipsum - G-1.png"),
        ]

    def test_no_folder_is_left_when_the_render_fails(
        self,
        tmp_path: Path,
        temp: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When the render fails, the status should be 2 and no page folder left behind.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        failure = render.RenderError("LibreOffice was not found")
        monkeypatch.setattr(check_command, "draw_file", fake_draw([], failure))

        # Act
        code = cli.main(["check", str(path), "--pages"])

        # Assert
        assert code == 2
        assert "page images:" not in capsys.readouterr().out
        assert not [f for f in temp.iterdir() if f.name.startswith(check_command.PAGES_PREFIX)]


class TestDrawFile:
    """Tests of :func:`songsheets.commands.check.draw_file`."""

    def test_renders_once_and_writes_images_where_asked(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When images are asked for, draw_file should render once and write them there.

        Function under test: :func:`songsheets.commands.check.draw_file`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        images = tmp_path / "images"
        images.mkdir()
        pages = drawn(read_docx(path))
        seen: list[tuple[str, object]] = []

        def fake_render(docx: Path, out_dir: Path, **kwargs: object) -> render.Rendering:
            seen.append(("render", kwargs.get("profile")))
            return render.Rendering(out_dir / f"{docx.stem}.pdf", 1, pages, ())

        def fake_images(pdf: Path, out_dir: Path, *, dpi: int) -> tuple[Path, ...]:
            seen.append(("images", (pdf.name, out_dir, dpi)))
            return ()

        monkeypatch.setattr(render, "render", fake_render)
        monkeypatch.setattr(render, "page_images", fake_images)

        # Act
        result = check_command.draw_file(path, profile=None, images_to=images)

        # Assert
        assert result == check_command.Drawn(1, pages)
        assert seen == [
            ("render", None),
            ("images", ("Lorem Ipsum - G.pdf", images, check_command.PAGES_DPI)),
        ]

    def test_no_images_are_written_unless_asked(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When no image folder is given, draw_file should not call page_images.

        Function under test: :func:`songsheets.commands.check.draw_file`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)

        def fake_render(docx: Path, out_dir: Path, **kwargs: object) -> render.Rendering:
            return render.Rendering(out_dir / f"{docx.stem}.pdf", 2, (), ())

        def no_images(pdf: Path, out_dir: Path, *, dpi: int) -> tuple[Path, ...]:
            raise AssertionError("page_images was called")

        monkeypatch.setattr(render, "render", fake_render)
        monkeypatch.setattr(render, "page_images", no_images)

        # Act
        result = check_command.draw_file(path)

        # Assert
        assert result == check_command.Drawn(2, ())
```

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_check_against.py -q --no-testmon
```

Expected: every test fails or errors: `AttributeError` for `draw_file` and `Drawn`, which
`songsheets.commands.check` does not have yet.

- [ ] **Step 3: Write the command**

Replace `src/songsheets/commands/check.py` with:

```python
"""`sheets check <file.docx>`: report a sheet's breaks of the house format and its page count.

Spec section 4.3 and rules document section 6. The kind of sheet is taken from the file name,
and the first line printed says which kind was assumed. To count its pages the file is
rendered in LibreOffice into a new work folder (``render``'s), which is removed afterward;
nothing is written beside the file. A failure to make or use that folder (``OSError``) is
handled as a render failure.

``--against <other.docx>`` also compares the sheet with another file (``songsheets.compare``):
each chord that moved more than 0.8 pt, the largest move, a count of the smaller moves
(``--all`` lists them), and the chords and lines only one of the two has. A chart is compared
as LibreOffice draws it; a lyrics sheet by its lines. ``--pages`` also writes one image of
each page into a new temporary folder, which is kept and whose path is printed; with
``--against`` the other file's pages go into a folder named ``against`` inside it. With
either option each file is rendered once, and both share one LibreOffice profile.

Exit status, as the repository's other checks: 0 when the sheet passes (and, with
``--against``, is the same as the other file), 1 when it breaks a rule or differs, 2 when it
cannot be checked or compared. When only the render fails, the rule findings are printed
first, then the one-line render error, and the status is 2. Unlike the other commands,
``check`` does not raise ``CommandError`` (which ``sheets`` turns into status 1); it prints the same
``sheets check: <message>`` line itself and returns 2, also for an unexpected exception
(which adds its traceback). ``KeyboardInterrupt`` is not caught.
"""

import argparse
import contextlib
import logging
import sys
import tempfile
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from songsheets import compare, render
from songsheets.check import CheckError, Kind, Report, check_file
from songsheets.commands import Command
from songsheets.render.process import work_folder

_log = logging.getLogger(__name__)

_CANNOT_CHECK = 2
"""The exit status for a file that cannot be checked; 1 means rule breaks were found."""

PAGES_PREFIX = "songsheets-pages-"
"""The start of the name of the temporary folder ``--pages`` makes and keeps."""

PAGES_DPI = 100
"""The resolution of a ``--pages`` image: a letter page is 850 by 1100 pixels."""

AGAINST_FOLDER = "against"
"""The folder inside the ``--pages`` folder that holds the ``--against`` file's pages."""


def count_pages(docx: Path) -> int:
    """Render ``docx`` to a PDF in a new work folder and return the PDF's page count.

    The folder is ``render``'s own work folder, which retries its removal while Windows still
    holds a file in it. If it still cannot be removed after a page count was made, the count
    is returned: the folder left behind is not a reason to lose a good result. An error from
    the render itself comes out unchanged.

    Raises:
        render.RenderError: LibreOffice or Ghostscript is missing, timed out or failed.
        OSError: The work folder could not be made, or the render or count failed on the disk.

    """
    pages: int | None = None
    try:
        with work_folder() as folder:
            pdf = render.convert(docx, folder, "pdf")
            pages = render.page_count(pdf)
    except OSError:
        if pages is None:
            raise
    return pages


@dataclass(frozen=True)
class Drawn:
    """One file as LibreOffice drew it: its page count and where every character is."""

    page_count: int
    pages: tuple[render.Page, ...]


def draw_file(
    docx: Path,
    *,
    profile: render.LibreOfficeProfile | None = None,
    images_to: Path | None = None,
) -> Drawn:
    """Render ``docx`` once and return its page count and characters.

    The PDF is made in a new work folder, which is removed afterward (a folder Windows will
    not let go of is logged, not raised). With ``images_to``, an existing folder, one image
    of each page is written there as ``<file name without .docx>-<page>.png``.

    Raises:
        render.RenderError: LibreOffice or Ghostscript is missing, timed out or failed.
        OSError: The work folder could not be made, or an image name is already taken.

    """
    with work_folder(quiet_removal=True) as folder:
        rendering = render.render(docx, folder, profile=profile)
        if images_to is not None:
            render.page_images(rendering.pdf, images_to, dpi=PAGES_DPI)
    return Drawn(rendering.page_count, rendering.pages)


class _Drawings:
    """Draws each file at most once in one run, all with one LibreOffice profile.

    The profile is made at the first draw and removed by :meth:`close`. A draw that failed
    is kept too, and raised again when the same file is asked for, so a missing program or a
    time limit is met once, not once per use.
    """

    def __init__(self) -> None:
        """Start with nothing drawn and no profile."""
        self._stack = contextlib.ExitStack()
        self._profile: render.LibreOfficeProfile | None = None
        self._done: dict[Path, Drawn | Exception] = {}

    def draw(self, docx: Path, *, images_to: Path | None = None) -> Drawn:
        """Return ``docx`` as drawn; ``images_to`` counts only the first time it is asked for.

        Raises:
            render.RenderError: The render failed, now or when the file was first asked for.
            OSError: The same, for a failure on the disk.

        """
        if docx not in self._done:
            try:
                if self._profile is None:
                    self._profile = self._stack.enter_context(render.libreoffice_profile())
                self._done[docx] = draw_file(docx, profile=self._profile, images_to=images_to)
            except (render.RenderError, OSError) as error:
                self._done[docx] = error
        result = self._done[docx]
        if isinstance(result, Exception):
            raise result
        return result

    def close(self) -> None:
        """Remove the profile; a folder Windows will not let go of is logged, not raised."""
        try:
            self._stack.close()
        except OSError as error:
            _log.warning("profile-folder-left", extra={"error": str(error)})


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the file to check and the options that compare it and write its pages."""
    parser.add_argument(
        "file",
        type=Path,
        metavar="<file.docx>",
        help="the chart or lyrics sheet to check; it is read, never changed",
    )
    parser.add_argument(
        "--against",
        type=Path,
        metavar="<other.docx>",
        help="also compare the sheet with this file: chords that moved more than 0.8 pt, "
        "chords added or removed, and lines that changed",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        dest="show_all",
        help="with --against, also list the chords that moved 0.8 pt or less",
    )
    parser.add_argument(
        "--pages",
        action="store_true",
        help="also write an image of each page into a new temporary folder and print its path",
    )


def _cannot_check(message: str) -> int:
    """Print why the file cannot be checked, as ``sheets`` prints an error, and return 2."""
    print(f"sheets check: {message}", file=sys.stderr)
    return _CANNOT_CHECK


def _print_rules(path: Path, counter: Callable[[Path], int | None]) -> Report | None:
    """Print the kind assumed, the page count and every rule break, and return the report.

    Returns ``None`` after printing why, when the file cannot be checked.
    """
    try:
        report = check_file(path, count_pages=counter)
    except CheckError as error:
        _cannot_check(str(error))
        return None
    except ValueError as error:
        _cannot_check(f"{path}: the check could not run: {error}")
        return None
    except OSError as error:
        _cannot_check(f"{path}: could not read the file: {error}")
        return None
    except Exception as error:
        # Anything else is a fault in this program, not a rule break: show where, return 2.
        _cannot_check(f"{path}: the check failed: {type(error).__name__}: {error}")
        traceback.print_exc()
        return None
    for text in report.lines(path.name):
        print(text)
    return report


def _compared(
    path: Path, other: Path, kind: Kind, drawings: _Drawings, pages_folder: Path | None
) -> compare.Comparison | None:
    """Return how ``path`` differs from ``other``, or ``None`` after printing why it cannot.

    A chart is drawn (once: the page count already drew ``path``); a lyrics sheet is not.
    With a ``pages_folder``, the other file's page images go into its ``against`` folder.
    """
    if kind.is_combined:
        _cannot_check(f"{path}: a combined file cannot be compared yet")
        return None

    def draw(docx: Path) -> tuple[render.Page, ...]:
        images = pages_folder
        if images is not None and docx != path:
            images = images / AGAINST_FOLDER
            images.mkdir(exist_ok=True)
        return drawings.draw(docx, images_to=images).pages

    try:
        return compare.compare_files(other, path, chart=kind.is_chart, draw=draw)
    except compare.CompareError as error:
        _cannot_check(str(error))
    except (render.RenderError, OSError) as error:
        _cannot_check(f"{other}: the comparison needs a rendered file: {error}")
    return None


def _run(args: argparse.Namespace) -> int:
    """Print the rule report, then the comparison and the page images folder when asked for.

    Returns 0 when the sheet passes and is the same as any ``--against`` file, 1 when it
    breaks a rule or differs, and 2 when it cannot be checked or compared.
    """
    path: Path = args.file
    other: Path | None = args.against
    if args.show_all and other is None:
        return _cannot_check("--all needs --against <other.docx>")
    pages_folder: Path | None = None
    if args.pages:
        try:
            pages_folder = Path(tempfile.mkdtemp(prefix=PAGES_PREFIX))
        except OSError as error:
            return _cannot_check(f"could not make a folder for the page images: {error}")
    drawings = _Drawings()
    render_errors: list[Exception] = []

    def counter(docx: Path) -> int | None:
        """Count the pages; a render or temporary folder failure is kept, so the findings print."""
        try:
            if other is None and pages_folder is None:
                return count_pages(docx)
            return drawings.draw(docx, images_to=pages_folder).page_count
        except (render.RenderError, OSError) as error:
            render_errors.append(error)
            return None

    try:
        report = _print_rules(path, counter)
        if report is None:
            return _CANNOT_CHECK
        if render_errors:
            return _cannot_check(
                f"{path}: the page count needs a rendered file: {render_errors[0]}"
            )
        status = 1 if report.findings else 0
        if other is not None:
            comparison = _compared(path, other, report.kind, drawings, pages_folder)
            if comparison is None:
                return _CANNOT_CHECK
            print(f"{path.name} against {other.name}:")
            for text in comparison.lines(show_all=args.show_all):
                print(text)
            if not comparison.same:
                status = 1
        if pages_folder is not None:
            print(f"page images: {pages_folder}")
        return status
    finally:
        drawings.close()
        if pages_folder is not None:
            # Nothing was drawn into it: do not leave an empty folder behind.
            with contextlib.suppress(OSError):
                pages_folder.rmdir()


COMMAND = Command(
    name="check",
    summary="report a chart's or lyrics sheet's breaks of the house format",
    description=(
        "Check a chart or lyrics sheet against the rules document and print its page count. "
        "The kind of sheet is taken from the file name, and the first line says which kind "
        "was assumed. With --against, also say how the sheet differs from another file: the "
        "chords that moved more than 0.8 pt, the largest move, and the chords and lines only "
        "one of them has. With --pages, also write an image of each page into a new "
        "temporary folder. Exit status: 0 when nothing breaks a rule and the sheet is the "
        "same as the --against file; 1 when something breaks a rule or differs; 2 when the "
        "file cannot be checked or compared (the message on standard error says which file)."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
```

- [ ] **Step 4: Run the tests to verify they pass**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_check_against.py tests/unit/test_command_check.py tests/unit/test_cli.py tests/fitness -q --no-testmon
```

Expected: all pass (15 tests in `test_command_check_against.py`; the two existing files
unchanged and passing). Then:

```bash
uv run ruff format --check . && uv run ruff check . && uv run lint-imports && uv run mypy
```

Expected: clean.

- [ ] **Step 5: Update the README**

In `README.md`, under "Commands built so far", replace the `sheets check <file.docx>` row
with:

```markdown
| `sheets check <file.docx> [--against <other.docx>] [--all] [--pages]` | Checks a chart or lyrics sheet against the rules document's section 6 and prints the kind of sheet assumed from the file name, the page count and each rule break, quoting at most two words of a line. With `--against`, also says how the sheet differs from another file: each chord that moved more than 0.8 pt, the largest move, a count of the smaller moves (`--all` lists them), chords added or removed, and lines that changed. With `--pages`, also writes an image of each page into a new temporary folder and prints its path. Exit status 0 when it passes and is the same as the other file, 1 when it breaks a rule or differs, 2 when it cannot be checked or compared. Reads the files and changes nothing in their folders |
```

Run:

```bash
uv run pre-commit run markdownlint-cli2 --files README.md
```

Expected: `Passed`.

- [ ] **Step 6: Commit**

```bash
git add src/songsheets/commands/check.py tests/unit/test_command_check_against.py README.md
```

```bash
git commit -m "feat(check): add --against, --all and --pages to sheets check"
```

Then check it landed: `git log --oneline -1` shows the message above.

---

### Task 6: The comparison on real renders

This task adds tests only. They pin, on files LibreOffice and Ghostscript really render,
the facts the earlier tasks rest on, and the 12.4 rows that name real positions. They are
expected to pass as soon as they are written. **If one fails, stop and report it; do not
change a pinned value or the code to make it pass.** A failure here means the renderer on
this machine draws something differently from 2026-12-10, and that is a finding for the
user.

**Files:**

- Create: `tests/integration/test_compare_rendered.py`

**Interfaces:**

- Consumes: `compare.chart_rows`, `compare.compare_rows`, `compare.Comparison`,
  `compare.Row`; `compose.keyed_chart(song, keys)`, `compose.numbers_chart(song)` (each
  returns a `Built` with `.document`); `chordpro.read_file(path) -> Song`;
  `render.convert`, `render.characters`, `render.libreoffice_profile`; `cli.main`;
  `profile.CCLI_LICENSE_ENV` and `tests.compose_helpers.LICENSE` (the chart builders read
  the license number from the environment).
- Produces: nothing other plans use.

- [ ] **Step 1: Write the tests**

Create `tests/integration/test_compare_rendered.py`:

```python
"""Tests of the chart comparison on files LibreOffice and Ghostscript really render.

These pin the two facts :mod:`songsheets.compare` rests on: Ghostscript reports a chart's
characters in the order of the file's own text, and a chord's distance from its letter can be
read from the page, whichever column the line is in.
"""

from __future__ import annotations

import itertools
import re
import tempfile
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from songsheets import chordpro, cli, compose
from songsheets.check import numbered_lines
from songsheets.compare import Comparison, Row, chart_rows, compare_rows
from songsheets.docx_io import Document, Line, read_docx, to_bytes
from songsheets.profile import CCLI_LICENSE_ENV
from songsheets.render import LibreOfficeProfile, Page, characters, convert, libreoffice_profile
from tests.chart_helpers import chart, chord_line, lyric
from tests.compose_helpers import LICENSE
from tests.docx_helpers import FIXTURES, copy_sample

pytestmark = pytest.mark.xdist_group(name="render")

SOURCE = FIXTURES / "lorem_sample_source.cho"
SAMPLE_ALLOWANCE = 2500
"""How far a rebuilt chord may sit from the hand-made sample's, in millipoints (spec section
5 rule 7): 2.5 pt."""

NUMBERS_CHORDS_AFTER_THE_WORDS = {("line 31 (Dolor sit)", "4"), ("line 67 (Totam rem)", "1/3")}
"""The numbers sample's two chords after a line's last word, which the build places by the
rule 8 distance measured on letter chords (the compose plan's Task 8 pins the same two)."""

NUMBERS_CHORDS_AFTER_THE_WORDS_LARGEST_MOVE = 3200
"""The bound on those two: 3.14 pt and 2.75 pt were measured on 2026-12-10."""


@pytest.fixture(scope="module")
def profile() -> Iterator[LibreOfficeProfile]:
    """One warm LibreOffice profile for the module."""
    with libreoffice_profile() as shared:
        yield shared


def drawn_pages(
    document: Document, folder: Path, name: str, profile: LibreOfficeProfile
) -> tuple[Page, ...]:
    """Write ``document`` into ``folder`` as ``name``, render it and return its characters."""
    docx = folder / name
    docx.write_bytes(to_bytes(document))
    return characters(convert(docx, folder, "pdf", profile=profile))


def rendered_rows(
    document: Document, folder: Path, name: str, profile: LibreOfficeProfile
) -> tuple[Row, ...]:
    """Return ``document``'s chart rows as LibreOffice draws it."""
    return chart_rows(document, drawn_pages(document, folder, name, profile), name)


def split_pairs(document: Document, pages: tuple[Page, ...]) -> int:
    """Count the lines drawn higher on the page than the line before them.

    That happens once for each line that starts a new column: the line before it ended the
    last one. The characters are walked in the file's order, white space left out.
    """
    drawn = [char for page in pages for char in page.chars if not char.text.isspace()]
    tops: list[int] = []
    at = 0
    for numbered in numbered_lines(document):
        count = sum(1 for run in numbered.line.runs for c in run.text if not c.isspace())
        tops.append(drawn[at].baseline)
        at += count
    return sum(1 for before, after in itertools.pairwise(tops) if after < before)


class TestSamplesRebuilt:
    """The Lorem samples against the charts built from their source (spec section 12.4)."""

    def test_the_keyed_chart_is_within_the_sample_allowance(
        self, tmp_path: Path, profile: LibreOfficeProfile, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the keyed sample is rebuilt, every chord should be within 2.5 pt of the sample's.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)
        sample = read_docx(FIXTURES / "lorem-sample-keyed.docx")
        built = compose.keyed_chart(chordpro.read_file(SOURCE), ("G",)).document

        # Act
        result = compare_rows(
            rendered_rows(sample, tmp_path, "sample.docx", profile),
            rendered_rows(built, tmp_path, "built.docx", profile),
        )

        # Assert
        assert replace(result, moved=()) == Comparison()
        assert result.largest <= SAMPLE_ALLOWANCE

    def test_the_numbers_chart_is_within_the_sample_allowance(
        self, tmp_path: Path, profile: LibreOfficeProfile, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the numbers sample is rebuilt, only the two pinned chords should pass 2.5 pt.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)
        sample = read_docx(FIXTURES / "lorem-sample-numbers.docx")
        built = compose.numbers_chart(chordpro.read_file(SOURCE)).document

        # Act
        result = compare_rows(
            rendered_rows(sample, tmp_path, "sample.docx", profile),
            rendered_rows(built, tmp_path, "built.docx", profile),
        )

        # Assert
        assert replace(result, moved=()) == Comparison()
        far = {(move.place, move.name) for move in result.over(SAMPLE_ALLOWANCE)}
        assert far == NUMBERS_CHORDS_AFTER_THE_WORDS
        assert result.largest <= NUMBERS_CHORDS_AFTER_THE_WORDS_LARGEST_MOVE


class TestColumns:
    """A chord line at the bottom of one column with its lyric at the top of the next."""

    @staticmethod
    def _pairs(lead: int) -> Document:
        """Return ``lead`` lyric lines, then 40 chord lines each over a lyric line."""
        lines: list[Line] = [lyric("Lorem ipsum")] * lead
        for _ in range(40):
            lines += [chord_line("G      C"), lyric("Lorem ipsum dolor sit amet")]
        return chart(*lines)

    def test_a_pair_split_by_the_column_break_shows_no_move(
        self, tmp_path: Path, profile: LibreOfficeProfile
    ) -> None:
        """When the column ends between a chord line and its lyric, no chord should have moved.

        One more line at the top moves every pair down a line, so in exactly one of the two
        charts the column ends on a chord line.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        plain, shifted = self._pairs(0), self._pairs(1)
        plain_pages = drawn_pages(plain, tmp_path, "plain.docx", profile)
        shifted_pages = drawn_pages(shifted, tmp_path, "shifted.docx", profile)

        # Act
        result = compare_rows(
            chart_rows(plain, plain_pages, "plain.docx"),
            chart_rows(shifted, shifted_pages, "shifted.docx"),
        )

        # Assert
        assert split_pairs(plain, plain_pages) == 1
        assert split_pairs(shifted, shifted_pages) == 1
        assert result.moved == ()
        assert len(result.lines_added) == 1


class TestCommand:
    """``sheets check --against --pages`` with the real renderer."""

    def test_one_moved_chord_and_the_page_images(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When one chord of the other file sits a space further right, only it is reported.

        Both files' pages are written as images into a new temporary folder.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        temp = tmp_path / "temp"
        temp.mkdir()
        monkeypatch.setattr(tempfile, "tempdir", str(temp))
        songs = tmp_path / "song"
        old = tmp_path / "old"
        songs.mkdir()
        old.mkdir()
        path = copy_sample(songs, "Lorem Ipsum - G.docx")
        document = read_docx(path)
        lines = list(document.paragraphs[0].lines)
        run = lines[5].runs[-1]
        assert run.text.endswith("G/B   C")
        lines[5] = replace(
            lines[5], runs=(*lines[5].runs[:-1], replace(run, text=run.text[:-1] + " C"))
        )
        other = old / "Lorem Ipsum - G.docx"
        other.write_bytes(
            to_bytes(
                replace(document, paragraphs=(replace(document.paragraphs[0], lines=tuple(lines)),))
            )
        )

        # Act
        code = cli.main(["check", str(path), "--against", str(other), "--pages"])

        # Assert
        out = capsys.readouterr().out.splitlines()
        folder = Path(out[-1].removeprefix("page images: "))
        images = list(folder.rglob("*.png"))
        assert code == 1
        assert re.fullmatch(r"  line 7 \(Lorem ipsum\): C moved 3\.3\d pt left", out[-4])
        assert out[-2] == "1 chord moved"
        assert folder.parent == temp
        assert {str(image.relative_to(folder)) for image in images} == {
            "Lorem Ipsum - G-1.png",
            str(Path("against") / "Lorem Ipsum - G-1.png"),
        }
        assert all(image.read_bytes().startswith(b"\x89PNG") for image in images)
        assert list(songs.iterdir()) == [path]
        assert list(old.iterdir()) == [other]
```

- [ ] **Step 2: Run the tests**

Run (about 20 seconds):

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/integration/test_compare_rendered.py -q --no-testmon
```

Expected: `4 passed`. Then:

```bash
uv run ruff format --check . && uv run ruff check . && uv run mypy
```

Expected: clean.

- [ ] **Step 3: Commit**

```bash
git add tests/integration/test_compare_rendered.py
```

```bash
git commit -m "test(compare): pin the chart comparison on real renders"
```

Then check it landed: `git log --oneline -1` shows the message above.

---

## After the last task

- [ ] Run the whole gate once, each line as `.claude/gate.json` lists it:

```bash
uv run ruff format --check .
uv run ruff check .
uv run lint-imports
uv run mypy
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest --no-testmon -q -m "not local"
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness/ --no-testmon -n auto -q
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest -m local --no-testmon -q
```

Expected: every line passes. The `local` line needs the user's own settings
(`SONGSHEETS_RULES_DOC`) and fails, never skips, without them; this plan adds no `local`
test.

- [ ] Try it once by hand on the Lorem fixture, in a new temporary folder (never on the
  user's own files, and never in the repository, so nothing is left to commit):

```bash
tmp="$(mktemp -d)"
mkdir "$tmp/old"
cp tests/fixtures/lorem-sample-keyed.docx "$tmp/Lorem Ipsum - G.docx"
cp tests/fixtures/lorem-sample-keyed.docx "$tmp/old/Lorem Ipsum - G.docx"
uv run sheets check "$tmp/Lorem Ipsum - G.docx" --against "$tmp/old/Lorem Ipsum - G.docx" --pages
echo "exit status: $?"
ls "$tmp" "$tmp/old"
```

Expected: the rule report (`no rule breaks`), then `Lorem Ipsum - G.docx against Lorem
Ipsum - G.docx:` and `the same`, then `page images: <a folder in the temporary folder>`,
then `exit status: 0`. `ls` lists only the two files copied in. Open the printed folder: it
holds `Lorem Ipsum - G-1.png` and nothing else (the two files are the same, so the other
one was never drawn). Then remove both folders, the one made here and the one the command
printed:

```bash
rm -r "$tmp"
rm -r "<the folder printed after 'page images:'>"
```

- [ ] Update the spec's section 11 table: in the row for "The chart comparison
  (`songsheets.compare`) and `sheets check --against`, `--all` and `--pages`", change the
  State from `Planned` to `Built`. In section 14 ("Resume state and next steps"), move that
  piece from "planned, not built" to the built list, and change the first line under "What
  to do next" to name the `sheets meta` and `sheets build` plans. In the spec's Status line,
  add the comparison to what is built. In `README.md`'s Status table, add
  "comparing two sheets (`compare`)" to the libraries built and note that `sheets check`
  now takes `--against` and `--pages`. Commit:

```bash
git add docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md README.md
```

```bash
git commit -m "docs: mark the chart comparison and check --against built"
```

## Spec coverage

| Spec requirement | Where |
|---|---|
| 4.3 `check --against`: list each chord that moved more than 0.8 pt, give the largest move, count the smaller ones | Task 3 (`Comparison.over`, `largest`, `lines`), Task 5 |
| 4.3 `--all` lists the smaller moves too | Task 3 (`lines(show_all=True)`), Task 5 |
| 4.3 `--pages`: page images in a new temporary folder whose path is printed, never in a song or service folder | Task 5 (`TestPages`), Task 6 (`TestCommand`) |
| 4.3 exit status 0, 1, 2 | Task 5; extended to "differs" by design decision 11 (open question 1) |
| 4.3 "When the file already exists": the same code compares rendered files; "3 chords moved, 1 line changed" or "is the same" | Task 3 (`summary`, `same`), Task 4 (`compare_files`); `sheets build` calls it in its own plan |
| 4.3 a lyrics sheet is compared the same way, by its lines | Task 1 (`text_rows`), Task 4 (`chart=False`), Task 5 (`test_a_lyrics_sheet_is_compared_without_drawing_the_other_file`) |
| 5 rule 7: LibreOffice is the reference renderer; 0.8 pt and 2.5 pt | Global Constraints; Task 6 |
| 5 rule 8: a tie between two letters goes to the earlier | Task 3 (`_anchor`) |
| 6 "Chord positions vs. source": render both, read character positions, compare; list everything over 0.8 pt | Tasks 2 to 5 |
| 6 "Round trip" needs: any body size, real column edges, one page at a time | Task 2: sizes are never read, columns come from `PageSetup`, and positions are joined to lines in the file's order, so pages need no merging |
| 8, the 295 pt row: pair lines within one column and page only | Task 2 (`_column_left`), Task 3 (`test_a_chord_and_its_lyric_in_different_columns_show_no_move`), Task 6 (`TestColumns`). Stronger than the spec's wording: a pair split by the column break is still compared, with each line measured from its own column |
| 7.1: no more than the first two words of a line in any output | `line_place` everywhere; chord names and distances otherwise |
| 12.4 "a chart and a copy with one chord moved 3 pt: reports that chord and no other" | Task 3, Task 5, Task 6 (one bold space, 3.34 pt) |
| 12.4 "one chord moved 0.5 pt and one moved 0.9 pt; the same with `--all`" | Task 3 (`TestComparison`: 0.56 pt and 3.34 pt, and a move of exactly the allowance), Task 5 (a 2 pt fine space, 0.56 pt, counted then listed with `--all`) |
| 12.4 two-column chart whose first column ends with a chord line | Task 3 (unit), Task 6 (`TestColumns`, real render) |
| 12.4 "a copy with one word changed; with one chord added; with one chord removed" | Task 3 |
| 12.4 samples rebuilt, "against the current sample files: within 2.5 pt, and every chord more than 0.8 pt from the sample is listed" | Task 6 (`TestSamplesRebuilt`); the numbers chart's two chords after the words are pinned, as in the compose plan's Task 8 |
| 12.4 samples rebuilt, "every chord within 0.8 pt of its syllable"; the "Rendered positions" row | Not here: the `sheets build` plan (see Scope) |
| 12.4 `check` on a file that is not there | Already built (rule checker plan); Task 5 adds the same for `<other.docx>` |

## Open questions for the user

Each has the answer this plan builds. A different answer is a small change, named with it.

1. **Should `check --against` return 1 when the files differ?** The spec's exit statuses
   are about rule breaks only. This plan returns 1 when the sheet breaks a rule *or*
   differs from the other file, so a skill or script can test "is it the same" from the
   status alone. The other choice, 0 whenever no rule is broken, is one line in `_run`.
2. **Should a change of format alone make two files differ?** This plan compares chords
   and words, as the spec says. A hand edit that only changes a size, bold or the page
   setup is not seen, so `build` will call such a file "the same" and leave it alone.
   Adding a count of lines whose formats differ is a new comparison of the two documents'
   runs in `compare_rows`, about one task.
3. **A changed line's chords are not compared** (design decision 8). The other choice,
   comparing them anyway, reports a move for every chord after the changed word.
4. **Words of a cue written on a chord line count as chords** in the comparison, so a cue
   that moves or changes is reported as a chord that moved, was added or was removed. They
   are placed like chords in the song source (`[*cresc.]`), so this follows the spec.
   Leaving cues out is a filter on italic runs in `_marks`.
5. **Combined files are refused for now** (see Scope). The `sheets service` plan adds them.
6. **`--pages` images are 100 dots per inch and the folder is never removed by the tool.**
   Windows clears the temporary folder in its own time. A different size is the one
   constant `PAGES_DPI`.

## Resume State

- Last completed task: none (plan written 2026-12-10, not started)
- Commit SHA: the commit that added this plan
- Checkboxes: 0 ticked
- Next task: Task 1: The `compare` module's layer, `line_place`, and text rows
- Known-failing tests / caveats: none on `main` at `4c86caf` (the `local` tests, 62, passed
  on 2026-12-10 against the rules document as changed that day). The working tree had one
  change that is not this plan's: `docs/superpowers/plans/2026-12-06-song-sheets-foundation.md`
  moved, uncommitted, into `docs/superpowers/plans/Implemented/`. Leave it as it is.
