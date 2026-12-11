# Song Sheets Chart Comparison and `sheets check --against` Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **Written 2026-12-10 against `main` at `4c86caf`.** The plans it builds on were last
> changed at: `render` `9db3a0c`, rule checker `dafe75b`, `compose` `b50ff28`, `files`
> `0aee887`, `paragraphs` `e0eb0bf`. **Reviewed 2026-12-10** (`/review-plan`, one reviewer
> per task and a consistency pass; no Critical findings, every Important and Minor finding
> applied). Every code block below was run after the review fixes went in (see "What was
> measured"), so a block that no longer passes means `main` has moved: find what changed
> before changing the block. The seven open questions at the end each have the answer this
> plan builds; a different answer is a small change, so they do not block the build.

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
  attribution lines. The commit hooks run tests under the machine-wide lock and can take
  minutes, so run `git commit` in the background when a tool call has a time limit. After
  each commit, `git log --oneline -1` must show it. American spelling everywhere.
- **Imports** are put in order by ruff, not by hand: after editing a file's imports run
  `uv run ruff check --fix <file>` and `uv run ruff format <file>`. Where a task gives a
  file's import block, it is the whole block for the file as it stands after that task: no
  name in it is unused and none is missing.
- **Test helpers and shared values sit at module level**, never as class members. One test
  class per function under test; a second class for the same function is allowed when it
  groups one option, as `tests/unit/test_command_check.py` already does.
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
  are drawn on every page and are not in the file's lines. `chart_rows` and `compare_files` refuse a
  file with a footer (before anything is drawn), and the command has its own message for a
  file whose name says it is a combined file: it cannot be compared yet. The `sheets service`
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
| `sheets build`, when the file it would write already exists | `compare.compare_files(existing, new_build, chart=..., draw=...)`, where `new_build` is the new sheet written into a temporary folder. `Comparison.same` decides "is the same"; `Comparison.summary()` is the text after "the existing file differs from this build: " (`3 chords moved, 1 line changed`); `Comparison.lines()` is the detail. Two files with equal bytes are the same without a render. Error messages name each file by its full path, since the existing file and the new build usually share a name |
| `sheets service`, "there and the same" | the same call for each Word file; it must first teach `chart_rows` about a combined file's footer (see Scope) |
| `sheets import` round trip and the catalog report | `compare_files(original_chart, rebuilt_chart, chart=True, draw=...)`; `Comparison.largest` is the largest move in millipoints (the report's limit is 2500); `Comparison.over()` lists every chord more than 0.8 pt away; `Comparison.over(2500)` those past the hand-made allowance |
| any command that draws a file | `songsheets.commands.check.draw_file(docx, *, profile=None, images_to=None) -> Drawn` (`page_count`, `pages`). `compare_files` takes any `draw: Callable[[Path], Sequence[Page]]`, so a command can pass `lambda path: draw_file(path, profile=shared).pages`. The command's `_Drawings` class (one profile, each file drawn once) is private; a plan that needs it in a second command moves it to a module of its own under `songsheets/commands/` and makes it public |
| the `sheets build` plan's own-syllable acceptance test | `chart_rows(document, pages, name)`: each `Row` of kind `WORDS` has `letters` (where each letter of the lyric starts, in millipoints from its column's left edge, spaces and spaced hyphens left out) and `marks` (each chord's name and where it starts, on the same scale). A letter is a character of the lyric that is not white space, not a spaced hyphen (a hyphen with white space or the line's edge on each side) and not part of a bold or italic run such as a cue after the words (`_letters` in Task 2). A song source holds plain words with single spaces and no spaced hyphens, so letter `n` of a source lyric line is the `n`-th character of its text that is not a space; the built chart's letters are in the same order |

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
   does. "Not a label" leaves out a house label (`check.is_label`) and a line shaped like
   one that is not on the list, such as `Turn` (`check.looks_like_label`), so a label
   spelled differently in the two files is a changed line, not chords added and removed.
   The two lines make one row. This needs no knowledge of chord spelling, so a chart whose
   chords `chords` cannot parse still compares. A bold line with no lyric under it is a
   chord-only row when every word of its runs that are not italic is a chord in letters or
   numbers or a bar, with a repeat count allowed last; a cue after the chords does not
   change that, and its words are marks like the chords. Anything else (a title, a label, a
   note) is a text row. The small helpers that judge a line (`_text_of`,
   `_plain_runs_bold`, `_is_chord`) repeat private helpers of `check` on purpose: `check`
   keeps them private, and `compare` must judge a line the same way.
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
   reported as moved (12.4 wants "1 line changed and no chord moved"). A changed line is any
   row that pairs with a row of another kind or key: a lyric with a changed word, a changed
   title or label, a lyric that gained or lost its chord line. The output says the same for
   all of them: `the line changed; any chords on it were not compared`.
9. **Within one row, chords are paired by name, in order** (`SequenceMatcher` again). A
   chord with another name is one removed and one added, never a move (12.4).
10. **"The same" means:** no chord moved more than the allowance, no chord added or
    removed, and no line changed, added or removed. Moves of 0.8 pt or less are counted and
    reported, and do not make the files differ. Both files are read as Word files first, so
    a file that is not one is refused even when the two are byte for byte equal; after
    that, two files with equal bytes are the same and nothing is drawn. Formats (size,
    bold, page setup) are not compared: the spec names chords and lines only. See open
    question 2.
11. **Exit status with `--against`:** 0 when the sheet passes the rules and is the same as
    the other file, 1 when it breaks a rule or differs, 2 when it cannot be checked or
    compared. The spec gives 0, 1 and 2 for the rules only (section 4.3); see open
    question 1.
12. **The rule check still runs with `--against`,** on `<file.docx>` only, and prints first.
    `<other.docx>` is never checked against the rules and may have any name.
13. **A move is printed to two places, rounded up** (`3.34 pt`). One place would print
    0.83 pt as `0.8 pt` beside "more than 0.8 pt", and rounding down would print a move of
    0.801 pt as `0.80 pt`; rounded up it is `0.81 pt`. Right and left say where the sheet's
    chord is from the reference's. A removed chord prints before an added one, so a renamed
    chord reads in the order it happened. Every place is a line of the sheet, except for a
    removed chord or line, which is a line of the reference.
14. **Each file is rendered once per run.** The page count, the comparison and the page
    images all come from one render, and both files share one LibreOffice profile (about
    3 s for the second file instead of about 10 s). A render that fails is remembered, so a
    missing program is reported once. Without `--against` and `--pages` the command renders
    exactly as it does today (`count_pages`), so its existing tests stand unchanged.
15. **`--pages`** writes PNG images at 100 dots per inch into a folder
    `songsheets-pages-<random>` in the temporary folder, named `<file name without
    .docx>-<page>.png`. With `--against`, the other file's pages go into a folder `against`
    inside it (the two files often have the same name). The other file's pages are written
    only when that file is drawn, which a lyrics sheet and a byte-for-byte equal file are
    not. The folder is kept: the user looks at it. Its path is printed whenever it holds a
    file, whatever the exit status, so a run that fails after the sheet was drawn does not
    leave images nobody knows about. When it holds no file it is removed again.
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
- All the code in this plan was assembled in a scratch copy of the repository and run,
  first as written and again after the review's fixes: `ruff format --check`, `ruff check`,
  `lint-imports` (3 contracts kept) and `mypy` clean, and 715 tests passed (the new unit
  and integration tests, the existing `check`, `cli` and `commands.check` tests, and
  `tests/fitness`). The pinned values held after the fixes, and a new chart with a flat
  sign, a superscript and a fine space rendered with every chord within 0.8 pt of where
  the font files put it.

## File Structure

| File | What it holds | Tasks |
|---|---|---|
| `src/songsheets/compare.py` (new) | Rows of a sheet, the comparison of two lists of rows, and `compare_files`. It renders nothing and writes nothing; `compare_files` reads the two files it is given | 1 to 4 |
| `src/songsheets/check.py` | One new public function, `line_place` | 1 |
| `src/songsheets/commands/check.py` | `--against`, `--all`, `--pages`; `Drawn`, `draw_file`, `_Drawings` | 5 |
| `pyproject.toml` | **Shared.** `compare` joins `compose`'s import layer | 1 |
| `tests/fitness/test_pure_imports.py` | **Shared.** `compare` added to the three tables that list every module | 1 |
| `tests/compare_helpers.py` (new) | `drawn(document)`: a document's characters laid out from the font files, standing in for a renderer in unit tests; the widths `SPACE` and `FINE`; and `last_chord_moved`, which writes a copy of the keyed sample with one chord further right | 2 |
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

**Depends on:** nothing but `main`.

**Files:**

- Modify: `pyproject.toml` (the `layers` list of the first import-linter contract)
- Modify: `tests/fitness/test_pure_imports.py`
- Modify: `src/songsheets/check.py` (directly after `_where`)
- Modify: `tests/unit/test_check.py`
- Create: `src/songsheets/compare.py`
- Create: `tests/unit/test_compare.py`

**Interfaces:**

- Consumes: `check.numbered_lines(document) -> list[NumberedLine]`, `check.NumberedLine`
  (`number`, `paragraph`, `line`), `check._where(line: NumberedLine) -> str`;
  `docx_io.Document`, `docx_io.Line`; from `tests/chart_helpers.py`: `chart(*lines,
  column_break_at=None)`, `title(text)`, `lyric(text, cue="")`, `spacer()`.
- Produces: `check.line_place(line: NumberedLine) -> str`; `compare.CompareError`,
  `compare.RowKind`, `compare.Mark`, `compare.Row`, `compare.text_rows(document) ->
  tuple[Row, ...]` (see "For sibling plans" for the fields). `CompareError`, `Mark` and the
  `WORDS` and `CHORDS` kinds are defined here and first used in Task 2.

- [x] **Step 1: Write the failing tests**

In `tests/unit/test_check.py`, add two names to the list imported from `songsheets.check`:
`NumberedLine` between `Kind` and `Report`, and `line_place` between `label_breaks` and
`looks_like_label`. Add this class at the end of the file:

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

Create `tests/unit/test_compare.py` (`tests.compare_helpers`, which the docstring names, is
created in Task 2):

```python
"""Tests of :mod:`songsheets.compare`: rows read from a sheet, and two sheets compared.

No test renders: ``tests.compare_helpers.drawn`` stands in for LibreOffice and Ghostscript.
"""

from __future__ import annotations

import pytest

from songsheets.compare import Row, RowKind, text_rows
from songsheets.docx_io import Line, Run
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

    @pytest.mark.parametrize(
        ("text", "row"),
        [
            ("   ", None),
            (chr(0xA0), None),
            ("Lorem\tipsum", Row(RowKind.TEXT, "line 2 (Lorem ipsum)", "Lorem ipsum")),
            (
                f"Lorem{chr(0xA0)}ipsum",
                Row(RowKind.TEXT, "line 2 (Lorem ipsum)", "Lorem ipsum"),
            ),
        ],
        ids=["spaces", "non-breaking space", "tab", "non-breaking space between words"],
    )
    def test_white_space_other_than_a_space_is_handled(self, text: str, row: Row | None) -> None:
        """When a line holds only spaces, or a tab or non-breaking space, text_rows reads it.

        A line of only white space is left out; a tab or a non-breaking space between two
        words reads as one space.

        Function under test: :func:`songsheets.compare.text_rows`
        """
        # Arrange
        line = Line(runs=(Run(text, 12.0),), break_size=12.0)
        document = chart(title("Lorem"), line)

        # Act
        rows = text_rows(document)

        # Assert
        assert rows == (Row(RowKind.TEXT, "line 1 (Lorem)", "Lorem"), *([row] if row else []))

    def test_a_line_after_a_column_break_keeps_the_line_number_of_the_whole_file(self) -> None:
        """When a column break comes before a line, its place should carry the file's number.

        Function under test: :func:`songsheets.compare.text_rows`
        """
        # Arrange
        document = chart(title("Lorem"), lyric("ipsum"), lyric("dolor sit"), column_break_at=2)

        # Act
        rows = text_rows(document)

        # Assert
        assert [row.place for row in rows] == [
            "line 1 (Lorem)",
            "line 2 (ipsum)",
            "line 3 (dolor sit)",
        ]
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

- [x] **Step 2: Run the tests to verify they fail**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compare.py tests/unit/test_check.py tests/fitness/test_pure_imports.py -q --no-testmon
```

Expected: errors while collecting `tests/unit/test_compare.py` (`ModuleNotFoundError: No
module named 'songsheets.compare'`) and `tests/unit/test_check.py` (`ImportError: cannot
import name 'line_place'`), and failures in `tests/fitness/test_pure_imports.py` for the
tables that now name `compare`.

- [x] **Step 3: Add the layer, `line_place` and the module**

In `pyproject.toml`, in the `layers` list, replace the line

```toml
    "songsheets.compose",
```

with

```toml
    "songsheets.compose | songsheets.compare",
```

In `src/songsheets/check.py`, add this function directly after `_where` (it is a public
name for `_where`, which stays as it is for `check`'s own eleven uses):

```python
def line_place(line: NumberedLine) -> str:
    """Name a line as a finding names it: ``line 12 (Lorem ipsum)``, or ``line 12`` when empty.

    Other modules use this, so every message names a line the same way and quotes no more
    than its first two words (spec section 7.1).
    """
    return _where(line)
```

Create `src/songsheets/compare.py`. The docstring describes the finished module; the later
tasks add what it names:

```python
"""Compare two Word sheets: which chords moved and which lines changed (spec section 6).

A chart is compared as it is drawn. The caller renders each file in LibreOffice and passes
the characters Ghostscript read from the PDF; this module joins them to the file's own lines
(``docx_io``), so it knows which line is a chord line and which words sit under it. A chord's
place is how far it starts from a letter of the lyric under it, so a line whose words are
spread differently in the two files still compares chord for chord. A lyrics sheet has no
chords and is compared by its lines alone, with no rendering.

Nothing here renders or writes a file; ``compare_files`` reads the two files it is given. No
message quotes more than the first two words of a line (spec section 7.1).

``_text_of``, ``_plain_runs_bold`` and ``_is_chord`` deliberately repeat small private helpers
of ``songsheets.check`` (its ``_text_of``, ``_is_bold_line`` and ``_is_regular_line``, and
``_is_chord``), because ``check`` keeps them private; they must judge a line the same way.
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
    where each of those letters starts, in millipoints from its column's left edge. A WORDS
    row has one entry in ``letters`` for each character of ``key``.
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

- [x] **Step 4: Run the tests to verify they pass**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compare.py tests/unit/test_check.py tests/fitness -q --no-testmon
```

Expected: all pass (6 tests in `test_compare.py`). Then:

```bash
uv run ruff format --check . && uv run ruff check . && uv run lint-imports && uv run mypy
```

Expected: no changes wanted, no errors, `Contracts: 3 kept, 0 broken.`, `Success`.

- [x] **Step 5: Commit**

```bash
git add pyproject.toml tests/fitness/test_pure_imports.py src/songsheets/check.py tests/unit/test_check.py src/songsheets/compare.py tests/unit/test_compare.py
```

```bash
git commit -m "feat(compare): add the compare module with text rows"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`69df7c4`):** matches plan.

---

### Task 2: A chart's rows, from its lines and its drawn characters

**Depends on:** Task 1.

**Files:**

- Create: `tests/compare_helpers.py`
- Modify: `src/songsheets/compare.py`
- Modify: `tests/unit/test_compare.py`

**Interfaces:**

- Consumes: Task 1's `Row`, `RowKind`, `Mark`, `CompareError`, `_text_of`;
  `check.is_label(text) -> bool`, `check.looks_like_label(text) -> bool`,
  `check.line_place`, `check.numbered_lines`; `chords.parse_letters`,
  `chords.parse_numbers`, `chords.ChordError`; `docx_io.Document`, `Line`, `Run`,
  `PageSetup` (`page_width`, `margin_left`, `margin_right`, `columns`, `column_gap`, in
  twentieths of a point), `Footer`, `read_docx`, `to_bytes`; `render.positions.Page`
  (`number`, `chars`) and `Char` (`text`, `left`, `right`, `baseline` in millipoints,
  `font`, `size`); `profile.TWIPS_TO_MILLIPOINTS`; `compose.text.run_width(run) -> int`
  and `metrics.text_width(text, size, face)`, `metrics.Face` (test helper only); from
  `tests/chart_helpers.py`: `title`, `authors`, `roadmap(text, tempo=None, key=None)`,
  `spacer`, `label(text, cue="")`, `lyric(text, cue="")`, `chord_line(text)`, `ccli()`,
  `chart(*lines, column_break_at=None)`.
- Produces: `compare.chart_rows(document: Document, pages: Sequence[Page], name: str) ->
  tuple[Row, ...]`; `tests.compare_helpers`: `drawn(document, *, second_column_from=None,
  pitch=COLUMN_PITCH) -> tuple[Page, ...]`, `COLUMN_PITCH`, `LINE_HEIGHT`, `SPACE`, `FINE`,
  `CHORD_LINE`, `last_chord_moved(source: Path, target: Path, *, fine=False) -> Path`
  (first used in Task 5).

- [x] **Step 1: Write the test helper**

Create `tests/compare_helpers.py`:

```python
"""Helpers for the compare tests: draw a document's characters without a renderer."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from songsheets.compose.text import run_width
from songsheets.docx_io import Document, Run, read_docx, to_bytes
from songsheets.metrics import Face, text_width
from songsheets.profile import TWIPS_TO_MILLIPOINTS
from songsheets.render.positions import Char, Page

__all__ = [
    "CHORD_LINE",
    "COLUMN_PITCH",
    "FINE",
    "LINE_HEIGHT",
    "SPACE",
    "drawn",
    "last_chord_moved",
]

LINE_HEIGHT = 14_000
"""How far apart the helper draws two lines, in millipoints."""

COLUMN_PITCH = 295_200
"""From one column's left edge to the next on the house page, in millipoints: a 288 pt
column and a 7.2 pt gap."""

SPACE = text_width(" ", 12.0, Face.BOLD)
"""The width of one bold 12 pt space in millipoints: how far one more space moves a chord."""

FINE = text_width(" ", 2.0, Face.BOLD)
"""The width of one bold 2 pt space in millipoints: the finest step a hand-made chart uses."""

CHORD_LINE = 5
"""The index of the keyed sample's first chord line, which ends ``G/B   C``."""


def drawn(
    document: Document, *, second_column_from: int | None = None, pitch: int = COLUMN_PITCH
) -> tuple[Page, ...]:
    """Return one page holding every character of ``document`` where a renderer would draw it.

    Each line starts at its column's left edge, and each character is as wide as the font
    files say (``compose``'s widths). Spaces are drawn too, as Ghostscript reports them.
    Lines from index ``second_column_from`` on (counted from 0 over every line, empty ones
    too) are drawn in the second column, ``pitch`` millipoints to the right of the first, as when
    the text runs over into it.
    """
    first = document.page.margin_left * TWIPS_TO_MILLIPOINTS
    chars: list[Char] = []
    index = 0
    for paragraph in document.paragraphs:
        for line in paragraph.lines:
            second = second_column_from is not None and index >= second_column_from
            x = first + (pitch if second else 0)
            for run in line.runs:
                for character in run.text:
                    width = run_width(replace(run, text=character))
                    chars.append(
                        Char(character, x, x + width, (index + 1) * LINE_HEIGHT, run.font, run.size)
                    )
                    x += width
            index += 1
    return (Page(1, tuple(chars)),)


def last_chord_moved(source: Path, target: Path, *, fine: bool = False) -> Path:
    """Write ``source`` as ``target`` with the first chord line's last chord moved further right.

    By one bold space (3.34 pt), or with ``fine`` by one 2 pt bold space (0.56 pt). The
    runs it builds keep the font and every other attribute of the run they replace.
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
            replace(run, text=" ", size=2.0),
            replace(run, text="C"),
        )
    else:
        runs = (replace(run, text=run.text[:-1] + " C"),)
    lines[CHORD_LINE] = replace(line, runs=(*line.runs[:-1], *runs))
    changed = replace(document, paragraphs=(replace(paragraph, lines=tuple(lines)),))
    target.write_bytes(to_bytes(changed))
    return target
```

- [x] **Step 2: Write the failing tests**

In `tests/unit/test_compare.py`, replace everything between the module docstring and
`class TestTextRows:` with:

```python
from __future__ import annotations

import re
from dataclasses import replace

import pytest

from songsheets.compare import CompareError, Mark, Row, RowKind, chart_rows, text_rows
from songsheets.docx_io import Document, Footer, Line, PageSetup, Run
from songsheets.metrics import Face, text_width
from songsheets.profile import TWIPS_TO_MILLIPOINTS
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
from tests.compare_helpers import COLUMN_PITCH, LINE_HEIGHT, SPACE, drawn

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


def rows_of(
    document: Document, *, second_column_from: int | None = None, pitch: int = COLUMN_PITCH
) -> tuple[Row, ...]:
    """Return a chart's rows, drawn by the helper instead of a renderer."""
    pages = drawn(document, second_column_from=second_column_from, pitch=pitch)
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

    def test_a_bold_word_shaped_like_a_label_is_not_a_chord_line(self) -> None:
        """When a bold ``Turn`` sits over a lyric line, it and the lyric should be text rows.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(chord_line("Turn"), lyric(WORDS))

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

    @pytest.mark.parametrize("text", ["x2 G", "x2", "| |"])
    def test_a_repeat_count_is_a_chord_only_as_the_last_word_after_a_chord(self, text: str) -> None:
        """When a bold line has a repeat count first or alone, or only bars, it is a text row.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Intro"), chord_line(text), label("Verse 1"), lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        assert RowKind.CHORDS not in {row.kind for row in rows}

    def test_a_chord_line_as_the_last_line_is_a_chords_row(self) -> None:
        """When the last line of the file is a chord line, it should be a chord-only row.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = chart(label("Intro"), chord_line("G C"))

        # Act
        rows = rows_of(document)

        # Assert
        assert [(row.kind, row.place) for row in rows] == [
            (RowKind.TEXT, "line 1 (Intro)"),
            (RowKind.CHORDS, "line 2 (G C)"),
        ]

    def test_a_spacer_between_a_chord_line_and_a_lyric_keeps_them_apart(self) -> None:
        """When a spacer sits between a chord line and a lyric, they should not be joined.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Verse 1"), chord_line("G"), spacer(), lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        assert [row.kind for row in rows] == [
            RowKind.TEXT,
            RowKind.TEXT,
            RowKind.TEXT,
            RowKind.TEXT,
            RowKind.CHORDS,
            RowKind.TEXT,
            RowKind.TEXT,
        ]

    def test_a_chord_line_over_a_chord_line_over_a_lyric(self) -> None:
        """When two chord lines come in a row over a lyric, the second should join the lyric.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Verse 1"), chord_line("G C"), chord_line("D"), lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        assert [row.kind for row in rows][4:6] == [RowKind.CHORDS, RowKind.WORDS]

    def test_a_chord_only_line_with_an_italic_cue_is_still_a_chords_row(self) -> None:
        """When an italic cue follows chords on a chord-only line, its marks should include it.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        line = Line(
            runs=(
                Run("G C", 12.0, bold=True),
                Run("  ", 12.0, bold=True),
                Run("cresc.", 11.0, bold=True, italic=True),
            ),
            break_size=12.0,
            break_bold=True,
        )
        document = lorem(label("Intro"), line, label("Verse 1"), lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        chord_rows = [row for row in rows if row.kind is RowKind.CHORDS]
        assert [mark.name for mark in chord_rows[0].marks] == ["G", "C", "cresc."]

    def test_a_chord_with_a_superscript_and_a_flat_sign_is_one_mark(self) -> None:
        """When a chord has a flat sign and a superscript, it should be one mark at its start.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        line = Line(
            runs=(
                Run("      ", 12.0, bold=True),
                Run("B", 12.0, bold=True),
                Run(chr(0x266D), 12.0, bold=True, font="Segoe UI Symbol"),
                Run("7", 12.0, bold=True, superscript=True),
            ),
            break_size=12.0,
            break_bold=True,
        )
        document = lorem(label("Verse 1"), line, lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert words[0].marks == (Mark(f"B{chr(0x266D)}7", 6 * SPACE),)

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

    def test_a_lyric_of_only_a_spaced_hyphen_has_no_letters(self) -> None:
        """When a lyric is only a spaced hyphen, its row should have an empty key and no letters.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Verse 1"), chord_line("G"), lyric("-"))

        # Act
        rows = rows_of(document)

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert [(row.key, row.letters, row.marks) for row in words] == [("", (), (Mark("G", 0),))]

    def test_a_non_breaking_space_in_a_lyric_is_not_a_letter(self) -> None:
        """When a lyric holds a non-breaking space, the space should not be in the key.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse(words=f"Lorem{chr(0xA0)}ipsum")

        # Act
        rows = rows_of(document)

        # Assert
        assert [row.key for row in rows if row.kind is RowKind.WORDS] == ["Loremipsum"]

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

    def test_a_words_row_has_a_letter_for_each_character_of_its_key(self) -> None:
        """When a lyric has spaces, hyphens and a cue, each key character should have a letter.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(
            label("Verse 1"), chord_line("G"), lyric(f"Lo - rem{chr(0xA0)}ipsum  dolor", "cresc.")
        )

        # Act
        rows = rows_of(document)

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert [len(row.letters) == len(row.key) for row in words] == [True]

    @pytest.mark.parametrize(
        "second_column_from",
        [0, 6],
        ids=["all in column two", "chord line in column one, lyric in column two"],
    )
    def test_places_are_measured_from_the_column_the_line_is_in(
        self, second_column_from: int
    ) -> None:
        """When the lines are drawn in column two, their places should be as in column one.

        Index 6 puts the chord line (index 5) in column one and its lyric in column two.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse()

        # Act
        first = rows_of(document)
        second = rows_of(document, second_column_from=second_column_from)

        # Assert
        assert first == second

    @pytest.mark.parametrize(
        ("page", "pitch"),
        [
            (PageSetup(columns=3), 196_800),
            (PageSetup(columns=1), COLUMN_PITCH),
            (PageSetup(margin_left=720, margin_right=720), 273_600),
        ],
        ids=["three columns", "one column", "wide margins"],
    )
    def test_places_are_measured_from_the_columns_of_the_page(
        self, page: PageSetup, pitch: int
    ) -> None:
        """When the page has other columns or margins, the rows should be those of the house page.

        The lyric is drawn in the second column where the page has one.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = replace(verse(), page=page)
        second = None if page.columns == 1 else 6

        # Act
        rows = rows_of(document, second_column_from=second, pitch=pitch)

        # Assert
        assert rows == rows_of(verse())

    def test_a_wrapped_line_is_measured_from_the_column_edge_again(self) -> None:
        """When a lyric's last characters are drawn at the column edge, no error should follow.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse()
        page = drawn(document)[0]
        edge = document.page.margin_left * TWIPS_TO_MILLIPOINTS
        lyric_at = [i for i, char in enumerate(page.chars) if char.baseline == 7 * LINE_HEIGHT]
        chars = list(page.chars)
        for step, index in enumerate(lyric_at[-3:]):
            chars[index] = replace(chars[index], left=edge + step * 1000)

        # Act
        rows = chart_rows(document, (Page(1, tuple(chars)),), "Lorem - G.docx")

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert (len(words[0].letters), words[0].letters[-3:]) == (22, (0, 1000, 2000))

    @pytest.mark.parametrize("case", ["altered text", "fewer characters"])
    def test_text_drawn_differently_is_refused_without_quoting_it(self, case: str) -> None:
        """When the drawn page is not the file's, chart_rows should name the line, not quote it.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse()
        if case == "altered text":
            pages = drawn(verse(words="Lorem ipsum dolor sit elit"))
        else:
            pages = (Page(1, drawn(document)[0].chars[:-5]),)

        # Act
        with pytest.raises(CompareError) as error:
            chart_rows(document, pages, "Sheet.docx")

        # Assert
        message = str(error.value)
        assert re.fullmatch(
            r"Sheet\.docx: line [79] was not drawn as the file has it, so chord positions "
            r"cannot be read",
            message,
        )
        assert not set(WORDS.split()) & set(re.findall(r"\w+", message))

    @pytest.mark.parametrize(
        ("extra", "message"),
        [
            (
                1,
                "1 character was drawn that is not in the file's lines, so chord positions "
                "cannot be read",
            ),
            (
                2,
                "2 characters were drawn that are not in the file's lines, so chord positions "
                "cannot be read",
            ),
        ],
    )
    def test_characters_left_over_are_refused(self, extra: int, message: str) -> None:
        """When more characters were drawn than the file holds, chart_rows should count them.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse()
        page = drawn(document)[0]
        longer = (Page(1, (*page.chars, *([replace(page.chars[0], text="1")] * extra))),)

        # Act & Assert
        with pytest.raises(CompareError, match=re.escape(f"Sheet.docx: {message}")):
            chart_rows(document, longer, "Sheet.docx")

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

- [x] **Step 3: Run the tests to verify they fail**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compare.py -q --no-testmon
```

Expected: an error while collecting, `ImportError: cannot import name 'chart_rows' from
'songsheets.compare'`.

- [x] **Step 4: Write `chart_rows`**

In `src/songsheets/compare.py`, replace the import block with:

```python
from __future__ import annotations

import enum
import re
from collections.abc import Sequence
from dataclasses import dataclass

from songsheets import chords, profile
from songsheets.check import is_label, line_place, looks_like_label, numbered_lines
from songsheets.docx_io import Document, Line, PageSetup
from songsheets.render.positions import Page
```

and add these after `text_rows`:

```python
@dataclass(frozen=True)
class _Columns:
    """Where the columns of a page start, so a drawn position can be made relative to one.

    Columns are equal in width. ``first`` is the left edge of the first column and ``pitch``
    the distance from one column's left edge to the next, both in millipoints. A character
    counts as in a column from ``half_gap`` before the column's edge, since a letter can start
    a little left of the edge it is set against.
    """

    first: int
    pitch: int
    count: int
    half_gap: int

    @classmethod
    def of(cls, page: PageSetup) -> _Columns:
        """Work out the columns of ``page``."""
        scale = profile.TWIPS_TO_MILLIPOINTS
        count = max(page.columns, 1)
        inside = page.page_width - page.margin_left - page.margin_right
        width = (inside - (count - 1) * page.column_gap) // count
        return cls(
            first=page.margin_left * scale,
            pitch=(width + page.column_gap) * scale,
            count=count,
            half_gap=page.column_gap * scale // 2,
        )

    def left_edge(self, left: int) -> int:
        """Return the left edge, in millipoints, of the column a character at ``left`` is in."""
        if self.count == 1:
            return self.first
        index = (left - self.first + self.half_gap) // self.pitch
        return self.first + min(max(index, 0), self.count - 1) * self.pitch


def _refuse_footer(document: Document, name: str) -> None:
    """Refuse a file with a page footer, which is a combined file and cannot be compared yet.

    Raises:
        CompareError: The document has a footer; the message names ``name``.

    """
    if document.footer is not None:
        raise CompareError(f"{name}: a file with a page footer cannot be compared yet")


def _line_lefts(document: Document, pages: Sequence[Page], name: str) -> list[list[int]]:
    """Return, for each line of ``document``, where each of its characters was drawn.

    White space is left out on both sides. The characters Ghostscript read from the PDF come
    in the order of the file's own text (measured 2026-12-10 on five Lorem sheets), so the
    two are walked together; each position is in millipoints from its column's left edge.

    Raises:
        CompareError: The drawn characters are not the file's characters, in number or in
            order; the message names the file and the line, never the text.

    """
    columns = _Columns.of(document.page)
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
            found.append(drawn[at].left - columns.left_edge(drawn[at].left))
            at += 1
        lefts.append(found)
    if at != len(drawn):
        extra = len(drawn) - at
        what = "1 character was" if extra == 1 else f"{extra} characters were"
        verb = "is" if extra == 1 else "are"
        raise CompareError(
            f"{name}: {what} drawn that {verb} not in the file's lines, so chord positions "
            "cannot be read"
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
    """Whether a word is a chord in letters or in numbers, or a bar line."""
    if token == "|":
        return True
    for parse in (chords.parse_letters, chords.parse_numbers):
        try:
            parse(token)
        except chords.ChordError:
            continue
        return True
    return False


_REPEAT_COUNT = re.compile(r"[xX][0-9]+")


def _chords_only(words: Sequence[str]) -> bool:
    """Whether every word is a chord or a bar, with a repeat count allowed only at the end.

    As ``check.is_chord_only`` has it: at least one word must be a chord, not a bar, and a
    repeat count (``x2``) counts only as the last word, after at least one chord.
    """
    if len(words) > 1 and _REPEAT_COUNT.fullmatch(words[-1]):
        words = words[:-1]
    return any(word != "|" for word in words) and all(_is_chord(word) for word in words)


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

    A chord line at the bottom of one column and its lyric at the top of the next are one
    row: lines are paired by their order in the file, and each position is measured from its
    own column. A line LibreOffice wraps is not handled: the characters after the wrap are
    measured from the column's edge again.

    Raises:
        CompareError: The file has a footer (a combined file, which cannot be compared yet),
            or ``pages`` are not this document's characters.

    """
    _refuse_footer(document, name)
    lines = numbered_lines(document)
    lefts = _line_lefts(document, pages, name)
    rows: list[Row] = []
    index = 0
    while index < len(lines):
        current = index
        numbered = lines[current]
        text = _text_of(numbered.line)
        if not text.strip():
            index += 1
            continue
        plain = "".join(run.text for run in numbered.line.runs if not run.italic)
        chord_line = _plain_runs_bold(numbered.line) is True and not (
            is_label(plain) or looks_like_label(plain)
        )
        below = lines[current + 1] if current + 1 < len(lines) else None
        joined = (
            below
            if chord_line and below is not None and _plain_runs_bold(below.line) is False
            else None
        )
        index += 2 if joined is not None else 1
        if joined is not None:
            key, letters = _letters(joined.line, lefts[current + 1])
            marks = _marks(text, lefts[current])
            rows.append(Row(RowKind.WORDS, line_place(joined), key, marks, letters))
        elif chord_line and _chords_only(plain.split()):
            rows.append(Row(RowKind.CHORDS, line_place(numbered), "", _marks(text, lefts[current])))
        else:
            rows.append(Row(RowKind.TEXT, line_place(numbered), " ".join(text.split())))
    return tuple(rows)
```

- [x] **Step 5: Run the tests to verify they pass**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compare.py tests/fitness -q --no-testmon
```

Expected: all pass (this task adds 33 tests to `test_compare.py`). Then:

```bash
uv run ruff format --check . && uv run ruff check . && uv run lint-imports && uv run mypy
```

Expected: clean.

- [x] **Step 6: Commit**

```bash
git add tests/compare_helpers.py src/songsheets/compare.py tests/unit/test_compare.py
```

```bash
git commit -m "feat(compare): read a chart's rows from its lines and drawn characters"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`8426115`):** diverged — `_marks` takes the line and names a word `word <n>` when it is not a chord, a bar or a repeat count and is not in an italic run, so a bold phrase that is not chords is never printed word by word (spec 7.1); the module docstring lists `_chords_only` and `_REPEAT_COUNT` among the helpers repeated from `check`; four tests that branched now carry their expected values in their parameter rows (one was split in two); reason: branch review Minor findings, fixed in `b2cdb61`.

---

### Task 3: Comparing two lists of rows

**Depends on:** Tasks 1 and 2.

**Files:**

- Modify: `src/songsheets/compare.py`
- Modify: `tests/unit/test_compare.py`

**Interfaces:**

- Consumes: Task 1's `Row`, `RowKind`, `Mark`; Task 2's `chart_rows`, the test file's
  `lorem`, `verse`, `rows_of`, `PLACE`, `WORDS`, and `tests.compare_helpers.SPACE` and
  `drawn`; `profile.ALLOWANCE` (800).
- Produces: `compare.Moved`, `compare.Noted`, `compare.Comparison` (`over`, `largest`,
  `same`, `summary`, `lines`), `compare.compare_rows(reference: Sequence[Row], sheet:
  Sequence[Row]) -> Comparison`.

- [x] **Step 1: Write the failing tests**

In `tests/unit/test_compare.py`, replace the import block with:

```python
from __future__ import annotations

import re
from dataclasses import replace

import pytest

from songsheets.compare import (
    CompareError,
    Comparison,
    Mark,
    Moved,
    Noted,
    Row,
    RowKind,
    chart_rows,
    compare_rows,
    text_rows,
)
from songsheets.docx_io import Document, Footer, Line, PageSetup, Run
from songsheets.metrics import Face, text_width
from songsheets.profile import ALLOWANCE, TWIPS_TO_MILLIPOINTS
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
from tests.compare_helpers import COLUMN_PITCH, LINE_HEIGHT, SPACE, drawn
```

Add these two values after `PLACE`, and this helper after `rows_of`:

```python
SMALL_MOVE = Moved(PLACE, "G", 560)
"""A move of 0.56 pt, inside the allowance."""

LARGE_MOVE = Moved(PLACE, "C", -3340)
"""A move of 3.34 pt to the left, past the allowance."""


def words_row(
    place: str, key: str, chords: tuple[tuple[str, int], ...], letters: tuple[int, ...]
) -> Row:
    """Return a hand-made lyric row: ``chords`` are (name, left) pairs, in millipoints."""
    return Row(RowKind.WORDS, place, key, tuple(Mark(name, left) for name, left in chords), letters)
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

    @pytest.mark.parametrize(
        ("reference", "sheet", "expected"),
        [
            ([], [], Comparison()),
            ([Row(RowKind.TEXT, "line 3 (Lorem)", "Lorem")], [], None),
            ([], [Row(RowKind.TEXT, "line 3 (Lorem)", "Lorem")], None),
        ],
        ids=["both empty", "sheet empty", "reference empty"],
    )
    def test_an_empty_list_on_either_side(
        self, reference: list[Row], sheet: list[Row], expected: Comparison | None
    ) -> None:
        """When one list of rows is empty, every row of the other should be added or removed.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        noted = (Noted("line 3 (Lorem)"),)
        wanted = expected or (
            Comparison(lines_removed=noted) if reference else Comparison(lines_added=noted)
        )

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == wanted

    def test_a_block_of_two_against_two_rows_is_two_changed_lines(self) -> None:
        """When two rows are replaced by two others, both should be changed lines.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [Row(RowKind.TEXT, "line 1 (Lorem)", "Lorem"), Row(RowKind.TEXT, "line 2", "A")]
        sheet = [Row(RowKind.TEXT, "line 1 (Ipsum)", "Ipsum"), Row(RowKind.TEXT, "line 2", "B")]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(lines_changed=(Noted("line 1 (Ipsum)"), Noted("line 2")))

    @pytest.mark.parametrize(
        ("old_count", "new_count", "expected"),
        [
            (2, 1, Comparison(lines_changed=(Noted("line 1"),), lines_removed=(Noted("line 2"),))),
            (1, 2, Comparison(lines_changed=(Noted("line 1"),), lines_added=(Noted("line 2"),))),
        ],
        ids=["two against one", "one against two"],
    )
    def test_an_unequal_block_is_changed_lines_and_one_added_or_removed(
        self, old_count: int, new_count: int, expected: Comparison
    ) -> None:
        """When two rows are replaced by one or one by two, the extra row should be noted.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [Row(RowKind.TEXT, f"line {n + 1}", f"old {n}") for n in range(old_count)]
        sheet = [Row(RowKind.TEXT, f"line {n + 1}", f"new {n}") for n in range(new_count)]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == expected

    def test_a_row_whose_kind_changes_is_a_changed_line(self) -> None:
        """When a text row becomes a lyric row with the same words, the line should be changed.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [Row(RowKind.TEXT, "line 4 (Lorem)", "Lorem")]
        sheet = [words_row("line 4 (Lorem)", "Lorem", (("G", 0),), (0, 1000, 2000, 3000, 4000))]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(lines_changed=(Noted("line 4 (Lorem)"),))

    def test_a_changed_text_row_is_a_changed_line(self) -> None:
        """When the words of a text row change, the line should be a changed line.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [Row(RowKind.TEXT, "line 2 (Lorem)", "Lorem")]
        sheet = [Row(RowKind.TEXT, "line 2 (Ipsum)", "Ipsum")]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(lines_changed=(Noted("line 2 (Ipsum)"),))

    def test_a_lyric_that_loses_its_chord_line_is_a_changed_line(self) -> None:
        """When a lyric loses the chord line over it, the lyric's line should be changed.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = rows_of(verse())
        sheet = rows_of(lorem(label("Verse 1"), lyric(WORDS)))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(lines_changed=(Noted("line 6 (Lorem ipsum)"),))

    def test_chord_only_rows_with_different_chord_counts(self) -> None:
        """When a chord-only line has one chord fewer, that chord should be removed.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [Row(RowKind.CHORDS, "line 6 (G C)", "", (Mark("G", 0), Mark("C", 5000)))]
        sheet = [Row(RowKind.CHORDS, "line 6 (G)", "", (Mark("G", 0),))]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(removed=(Noted("line 6 (G C)", "C"),))

    def test_two_chords_of_one_name_are_paired_in_order(self) -> None:
        """When ``G G C`` becomes ``G C``, the first G should be the one reported removed.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [words_row(PLACE, "Lor", (("G", 0), ("G", 3000), ("C", 6000)), (0, 3000, 6000))]
        sheet = [words_row(PLACE, "Lor", (("G", 3000), ("C", 6000)), (0, 3000, 6000))]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(removed=(Noted(PLACE, "G"),))

    def test_a_move_inside_the_allowance_is_listed_in_moved_and_is_the_same(self) -> None:
        """When a chord moved 0.56 pt, compare_rows should record it and call the sheets same.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [words_row(PLACE, "ab", (("G", 0),), (0, 1000))]
        sheet = [words_row(PLACE, "ab", (("G", 560),), (0, 1000))]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result.moved == (Moved(PLACE, "G", 560),)
        assert result.same

    def test_a_chord_between_two_letters_is_measured_from_the_earlier_one(self) -> None:
        """When a chord is as near the next letter as the last, the earlier letter should be used.

        The sheet's second letter moves too, so measuring from it would give -200 instead.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [words_row(PLACE, "ab", (("G", 3000),), (0, 6000))]
        sheet = [words_row(PLACE, "ab", (("G", 3300),), (100, 6500))]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result.moved == (Moved(PLACE, "G", 200),)

    def test_a_chord_that_moves_with_a_spread_has_not_moved(self) -> None:
        """When a letter and the chord on it both move 400, the chord should show no move.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [words_row(PLACE, "abc", (("G", 200),), (0, 100, 200))]
        sheet = [words_row(PLACE, "abc", (("G", 600),), (0, 100, 600))]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison()

    def test_rows_with_unequal_letter_counts_are_measured_from_the_column_edge(self) -> None:
        """When two rows with one key differ in letter count, chords use the column edge.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [words_row(PLACE, "ab", (("G", 0),), (0, 1000))]
        sheet = [words_row(PLACE, "ab", (("G", 500),), (0,))]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result.moved == (Moved(PLACE, "G", 500),)

    def test_two_lyric_rows_with_empty_keys_are_paired(self) -> None:
        """When two lyric rows both have an empty key, their chords should be compared.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [words_row("line 6 (-)", "", (("G", 0),), ())]
        sheet = [words_row("line 7 (-)", "", (("G", 700),), ())]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result.moved == (Moved("line 7 (-)", "G", 700),)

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

        This is the one end-to-end check of the column rule; the rows are read by
        ``chart_rows`` from drawn pages and then compared.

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


class TestComparisonOver:
    """Tests of :meth:`songsheets.compare.Comparison.over`."""

    def test_a_move_of_the_allowance_is_not_over(self) -> None:
        """When a chord moved exactly 0.8 pt, over should leave it out.

        Function under test: :meth:`songsheets.compare.Comparison.over`
        """
        # Arrange
        result = Comparison(moved=(SMALL_MOVE, Moved(PLACE, "D", ALLOWANCE)))

        # Act & Assert
        assert result.over() == ()

    def test_a_move_one_millipoint_past_the_allowance_is_over(self) -> None:
        """When a chord moved a millipoint past 0.8 pt, over should list it.

        Function under test: :meth:`songsheets.compare.Comparison.over`
        """
        # Arrange
        past = Moved(PLACE, "D", ALLOWANCE + 1)

        # Act & Assert
        assert Comparison(moved=(SMALL_MOVE, past)).over() == (past,)

    def test_another_allowance_can_be_given(self) -> None:
        """When over is given 2500, it should list only the chords that moved more than that.

        Function under test: :meth:`songsheets.compare.Comparison.over`
        """
        # Arrange
        result = Comparison(moved=(Moved(PLACE, "D", 2500), LARGE_MOVE))

        # Act & Assert
        assert result.over(2500) == (LARGE_MOVE,)


class TestComparisonLargest:
    """Tests of :meth:`songsheets.compare.Comparison.largest`."""

    def test_the_largest_move_ignores_direction(self) -> None:
        """When a chord moved left, largest should give the distance without its sign.

        Function under test: :meth:`songsheets.compare.Comparison.largest`
        """
        # Arrange
        result = Comparison(moved=(SMALL_MOVE, LARGE_MOVE))

        # Act & Assert
        assert result.largest == 3340

    def test_nothing_moved_is_zero(self) -> None:
        """When no chord moved, largest should be 0.

        Function under test: :meth:`songsheets.compare.Comparison.largest`
        """
        # Act & Assert
        assert Comparison().largest == 0


class TestComparisonSame:
    """Tests of :meth:`songsheets.compare.Comparison.same`."""

    def test_a_move_inside_the_allowance_is_still_the_same(self) -> None:
        """When every move is 0.8 pt or less, the sheets should count as the same.

        Function under test: :meth:`songsheets.compare.Comparison.same`
        """
        # Arrange
        result = Comparison(moved=(SMALL_MOVE, Moved(PLACE, "D", ALLOWANCE)))

        # Act & Assert
        assert result.same
        assert result.summary() == "the same"

    def test_a_move_past_the_allowance_is_not_the_same(self) -> None:
        """When a chord moved a millipoint past 0.8 pt, the sheets should differ.

        Function under test: :meth:`songsheets.compare.Comparison.same`
        """
        # Act & Assert
        assert not Comparison(moved=(Moved(PLACE, "D", ALLOWANCE + 1),)).same

    @pytest.mark.parametrize(
        "result",
        [
            Comparison(added=(Noted(PLACE, "G"),)),
            Comparison(removed=(Noted(PLACE, "G"),)),
            Comparison(lines_changed=(Noted(PLACE),)),
            Comparison(lines_added=(Noted(PLACE),)),
            Comparison(lines_removed=(Noted(PLACE),)),
        ],
        ids=["added", "removed", "lines_changed", "lines_added", "lines_removed"],
    )
    def test_anything_else_that_differs_is_not_the_same(self, result: Comparison) -> None:
        """When a chord or a line is added, removed or changed, the sheets should differ.

        Function under test: :meth:`songsheets.compare.Comparison.same`
        """
        # Act & Assert
        assert not result.same


class TestComparisonSummary:
    """Tests of :meth:`songsheets.compare.Comparison.summary`."""

    def test_the_summary_counts_each_kind_of_difference(self) -> None:
        """When several things differ, summary should count each, with plurals.

        Function under test: :meth:`songsheets.compare.Comparison.summary`
        """
        # Arrange
        result = Comparison(
            moved=(LARGE_MOVE, replace(LARGE_MOVE, name="D"), SMALL_MOVE),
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

    def test_nothing_different_is_the_same(self) -> None:
        """When nothing differs, summary should say so.

        Function under test: :meth:`songsheets.compare.Comparison.summary`
        """
        # Act & Assert
        assert Comparison().summary() == "the same"


class TestComparisonLines:
    """Tests of :meth:`songsheets.compare.Comparison.lines`."""

    def test_the_printed_lines_leave_out_the_smaller_moves(self) -> None:
        """When a move is inside the allowance, lines should count it and not list it.

        Function under test: :meth:`songsheets.compare.Comparison.lines`
        """
        # Arrange
        result = Comparison(
            moved=(SMALL_MOVE, LARGE_MOVE),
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
            "  line 9 (Sed do): the line changed; any chords on it were not compared",
            "1 chord moved, 1 chord added, 1 line changed",
        ]

    def test_show_all_lists_the_smaller_moves_too(self) -> None:
        """When show_all is set, lines should list every move and no count of smaller ones.

        Function under test: :meth:`songsheets.compare.Comparison.lines`
        """
        # Arrange
        result = Comparison(moved=(SMALL_MOVE, LARGE_MOVE))

        # Act
        printed = result.lines(show_all=True)

        # Assert
        assert printed == [
            f"  {PLACE}: G moved 0.56 pt right",
            f"  {PLACE}: C moved 3.34 pt left",
            "  largest move: 3.34 pt",
            "1 chord moved",
        ]

    def test_a_move_a_millipoint_past_the_allowance_never_prints_as_the_allowance(self) -> None:
        """When a chord moved 801 millipoints, lines should print 0.81 pt, not 0.80 pt.

        Function under test: :meth:`songsheets.compare.Comparison.lines`
        """
        # Arrange
        result = Comparison(moved=(Moved(PLACE, "G", ALLOWANCE + 1),))

        # Act
        printed = result.lines()

        # Assert
        assert printed == [
            f"  {PLACE}: G moved 0.81 pt right",
            "  largest move: 0.81 pt",
            "1 chord moved",
        ]

    def test_chords_and_lines_only_one_sheet_has_are_listed_in_order(self) -> None:
        """When everything differs, lines should list removed chords before added ones.

        The order is: moves, the largest move, the count of smaller moves, removed chords,
        added chords, changed lines, added lines, removed lines, then the summary.

        Function under test: :meth:`songsheets.compare.Comparison.lines`
        """
        # Arrange
        result = Comparison(
            moved=(SMALL_MOVE, LARGE_MOVE),
            added=(Noted("line 8 (Sed do)", "Am"),),
            removed=(Noted("line 7 (Lorem ipsum)", "Em"),),
            lines_changed=(Noted("line 9 (Ut labore)"),),
            lines_added=(Noted("line 10 (Et dolore)"),),
            lines_removed=(Noted("line 11 (Magna aliqua)"),),
        )

        # Act
        printed = result.lines()

        # Assert
        assert printed == [
            f"  {PLACE}: C moved 3.34 pt left",
            "  largest move: 3.34 pt",
            "  1 smaller move (0.80 pt or less) not listed; --all lists them",
            "  line 7 (Lorem ipsum): Em removed",
            "  line 8 (Sed do): Am added",
            "  line 9 (Ut labore): the line changed; any chords on it were not compared",
            "  line 10 (Et dolore): line added",
            "  line 11 (Magna aliqua): line removed",
            "1 chord moved, 1 chord added, 1 chord removed, 1 line changed, "
            "1 line added, 1 line removed",
        ]

    def test_nothing_different_prints_one_line(self) -> None:
        """When nothing differs, lines should be the summary alone.

        Function under test: :meth:`songsheets.compare.Comparison.lines`
        """
        # Act & Assert
        assert Comparison().lines() == ["the same"]
```

- [x] **Step 2: Run the tests to verify they fail**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compare.py -q --no-testmon
```

Expected: an error while collecting, `ImportError: cannot import name 'Comparison' from
'songsheets.compare'`.

- [x] **Step 3: Write the comparison**

In `src/songsheets/compare.py`, replace the import block with:

```python
from __future__ import annotations

import difflib
import enum
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass

from songsheets import chords, profile
from songsheets.check import is_label, line_place, looks_like_label, numbered_lines
from songsheets.docx_io import Document, Line, PageSetup
from songsheets.render.positions import Page
```

and add these after `chart_rows`:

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
    """A chord or a line that only one of the two sheets has, or a line that changed."""

    place: str
    name: str = ""


@dataclass(frozen=True)
class Comparison:
    """How a sheet differs from a reference sheet.

    ``moved`` holds every chord that is not exactly where the reference has it, however
    little. ``added`` and ``lines_added`` are in the sheet only, ``removed`` and
    ``lines_removed`` in the reference only; ``lines_changed`` are lines that differ, whose
    chords are then not compared. Every place is the sheet's line number except in
    ``removed`` and ``lines_removed``, which are the reference's.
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
        """Say what differs in one line: ``3 chords moved, 1 line changed``, or ``the same``.

        Only the moves past the allowance are counted; the smaller ones are not.
        """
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
        """Return the comparison as printed lines.

        Each chord that moved more than the allowance, then the largest move, then the count
        of smaller moves, then the chords only one sheet has (removed ones before added ones),
        then the lines that changed or only one sheet has, then the summary. ``show_all``
        lists the smaller moves too, which the summary does not count.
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
        printed.extend(f"  {note.place}: {note.name} removed" for note in self.removed)
        printed.extend(f"  {note.place}: {note.name} added" for note in self.added)
        printed.extend(
            f"  {note.place}: the line changed; any chords on it were not compared"
            for note in self.lines_changed
        )
        printed.extend(f"  {note.place}: line added" for note in self.lines_added)
        printed.extend(f"  {note.place}: line removed" for note in self.lines_removed)
        printed.append(self.summary())
        return printed


def _points(millipoints: int) -> str:
    """Write a distance in points to two places, rounded up: 801 millipoints is ``0.81 pt``.

    Rounding up means a move past the allowance never prints as the allowance itself.
    """
    return f"{math.ceil(millipoints / 10) / 100:.2f} pt"


def _anchor(left: int, letters: Sequence[int]) -> int:
    """Return the index of the letter that starts nearest ``left``; a tie goes to the earlier."""
    return min(range(len(letters)), key=lambda index: (abs(letters[index] - left), index))


def _compare_marks(
    reference: Row, sheet: Row, moved: list[Moved], added: list[Noted], removed: list[Noted]
) -> None:
    """Compare the chords of two rows that are the same row, adding what differs to the lists.

    Chords are paired by name, in order, so two chords of the same name side by side are
    paired in order: a removed first ``G`` of ``G G C`` reads as the second one removed. A
    paired chord's place is measured from the letter nearest it in the reference, and from
    that same letter in the sheet. It is measured from the column's left edge instead on a row
    with no letters (a chord-only line) and when the two rows do not have the same number of
    letters.
    """
    matcher = difflib.SequenceMatcher(
        None, [m.name for m in reference.marks], [m.name for m in sheet.marks], autojunk=False
    )
    from_letter = bool(reference.letters) and len(reference.letters) == len(sheet.letters)
    for tag, old_from, old_to, new_from, new_to in matcher.get_opcodes():
        if tag != "equal":
            removed.extend(Noted(reference.place, m.name) for m in reference.marks[old_from:old_to])
            added.extend(Noted(sheet.place, m.name) for m in sheet.marks[new_from:new_to])
            continue
        for old, new in zip(
            reference.marks[old_from:old_to], sheet.marks[new_from:new_to], strict=True
        ):
            before, after = old.left, new.left
            if from_letter:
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
        moved=tuple(moved),
        added=tuple(added),
        removed=tuple(removed),
        lines_changed=tuple(changed),
        lines_added=tuple(lines_added),
        lines_removed=tuple(lines_removed),
    )
```

- [x] **Step 4: Run the tests to verify they pass**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compare.py tests/fitness -q --no-testmon
```

Expected: all pass (this task adds 47 tests to `test_compare.py`). Then:

```bash
uv run ruff format --check . && uv run ruff check . && uv run lint-imports && uv run mypy
```

Expected: clean.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/compare.py tests/unit/test_compare.py
```

```bash
git commit -m "feat(compare): compare two sheets' rows: chords moved, added, removed; lines changed"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`03e0bd7`):** diverged — Step 2 (watch the tests fail) was skipped: the tests and the code were applied together; reason: implementer's choice, accepted by the task review as a process note. Later: `_points` rounds up with whole-number arithmetic and no longer imports `math`, and one test checks that a row of `word <n>` marks prints no word of the line; reason: branch review Minor findings, fixed in `b2cdb61`.

---

### Task 4: `compare_files`, the one call a command makes

**Depends on:** Tasks 1 to 3.

**Files:**

- Modify: `src/songsheets/compare.py`
- Modify: `tests/unit/test_compare.py`

**Interfaces:**

- Consumes: Task 1's `text_rows` and `CompareError`; Task 2's `chart_rows` and
  `_refuse_footer`; Task 3's `compare_rows` and `Comparison`; `docx_io.from_bytes(data:
  bytes, name: str = "document", *, tab_text: str = "") -> Document` (a `DocxError`'s
  message starts with the `name` given), `docx_io.DocxError`, `docx_io.MAX_FILE_BYTES`;
  in tests, `docx_io.to_bytes`, `read_docx`, `Footer` and `render.RenderError`.
- Produces: `compare.compare_files(reference: Path, sheet: Path, *, chart: bool, draw:
  Callable[[Path], Sequence[Page]]) -> Comparison`. Both files are read and parsed first.
  `draw` is called once for each file, reference first, only for a chart, and not at all
  when the two files' bytes are equal or either has a footer. Whatever `draw` raises comes
  out unchanged. Every message names a file by its full path.

- [x] **Step 1: Write the failing tests**

In `tests/unit/test_compare.py`, replace the import block with:

```python
from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest

from songsheets import docx_io, render
from songsheets.compare import (
    CompareError,
    Comparison,
    Mark,
    Moved,
    Noted,
    Row,
    RowKind,
    chart_rows,
    compare_files,
    compare_rows,
    text_rows,
)
from songsheets.docx_io import Document, Footer, Line, PageSetup, Run, read_docx, to_bytes
from songsheets.metrics import Face, text_width
from songsheets.profile import ALLOWANCE, TWIPS_TO_MILLIPOINTS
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
from tests.compare_helpers import COLUMN_PITCH, LINE_HEIGHT, SPACE, drawn
```

Add these helpers after `words_row`:

```python
def _write_docx(folder: Path, name: str, document: Document) -> Path:
    """Write ``document`` as ``folder / name`` and return the path."""
    path = folder / name
    path.write_bytes(to_bytes(document))
    return path


def _never_drawn(path: Path) -> tuple[Page, ...]:
    """Stand in for a renderer that must not be called."""
    raise AssertionError(f"{path.name} was drawn")
```

and add this class at the end of the file:

```python
class TestCompareFiles:
    """Tests of :func:`songsheets.compare.compare_files`."""

    def test_equal_bytes_are_the_same_and_nothing_is_drawn(self, tmp_path: Path) -> None:
        """When the two files hold the same bytes, nothing should be drawn or reported.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        reference = _write_docx(tmp_path, "old.docx", verse())
        sheet = _write_docx(tmp_path, "new.docx", verse())

        # Act
        result = compare_files(reference, sheet, chart=True, draw=_never_drawn)

        # Assert
        assert result == Comparison()

    def test_a_chart_is_drawn_once_for_each_file(self, tmp_path: Path) -> None:
        """When two charts differ, each should be drawn once and their chords compared.

        The pages come from the bytes read back, as the renderer would draw them.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        documents = {"old.docx": verse("G      C     D"), "new.docx": verse("G       C    D")}
        paths = [_write_docx(tmp_path, name, document) for name, document in documents.items()]
        asked: list[str] = []

        def draw(path: Path) -> tuple[Page, ...]:
            asked.append(path.name)
            return drawn(read_docx(path))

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
        reference = _write_docx(tmp_path, "old.docx", chart(title("Lorem"), lyric(WORDS)))
        sheet = _write_docx(tmp_path, "new.docx", chart(title("Lorem"), lyric("Lorem amet")))

        # Act
        result = compare_files(reference, sheet, chart=False, draw=_never_drawn)

        # Assert
        assert result == Comparison(lines_changed=(Noted("line 2 (Lorem amet)"),))

    def test_a_render_failure_comes_out_unchanged_after_one_try(self, tmp_path: Path) -> None:
        """When the renderer fails on the reference, the error should come out and stop there.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        reference = _write_docx(tmp_path, "old.docx", verse())
        sheet = _write_docx(tmp_path, "new.docx", verse("G       C    D"))
        asked: list[str] = []

        def draw(path: Path) -> tuple[Page, ...]:
            asked.append(path.name)
            raise render.RenderError("no soffice")

        # Act
        with pytest.raises(render.RenderError, match="no soffice") as error:
            compare_files(reference, sheet, chart=True, draw=draw)

        # Assert
        assert type(error.value) is render.RenderError
        assert asked == ["old.docx"]

    @pytest.mark.parametrize("bad", ["reference", "sheet"])
    def test_a_file_that_is_not_a_word_file_is_refused_by_its_path(
        self, tmp_path: Path, bad: str
    ) -> None:
        """When a file is not a .docx inside, compare_files should name it by its full path.

        The two files have one name, in folders ``a`` and ``b``.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        paths = {"reference": tmp_path / "a" / "x.docx", "sheet": tmp_path / "b" / "x.docx"}
        for path in paths.values():
            path.parent.mkdir()
        good = "sheet" if bad == "reference" else "reference"
        paths[good].write_bytes(to_bytes(verse()))
        paths[bad].write_bytes(b"not a zip")

        # Act & Assert
        with pytest.raises(CompareError, match=re.escape(str(paths[bad]))):
            compare_files(paths["reference"], paths["sheet"], chart=True, draw=_never_drawn)

    @pytest.mark.parametrize("missing", ["reference", "sheet"])
    def test_a_missing_file_is_refused_by_its_path(self, tmp_path: Path, missing: str) -> None:
        """When a file is not there, compare_files should say it could not be read.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        here = _write_docx(tmp_path, "here.docx", verse())
        gone = tmp_path / "gone.docx"
        reference, sheet = (gone, here) if missing == "reference" else (here, gone)

        # Act & Assert
        with pytest.raises(CompareError, match=re.escape(f"{gone}: could not read the file")):
            compare_files(reference, sheet, chart=True, draw=_never_drawn)

    def test_two_equal_files_that_are_not_word_files_are_refused(self, tmp_path: Path) -> None:
        """When both files are the same bytes but not a Word file, compare_files should refuse.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        paths = [tmp_path / "old.docx", tmp_path / "new.docx"]
        for path in paths:
            path.write_bytes(b"not a zip")

        # Act & Assert
        with pytest.raises(CompareError, match=r"old\.docx"):
            compare_files(paths[0], paths[1], chart=True, draw=_never_drawn)

    def test_equal_files_with_a_footer_are_the_same(self, tmp_path: Path) -> None:
        """When two files with a footer are byte for byte equal, nothing should be refused.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        footer = Footer(center=(Run("CCLI", 6.0),), page_number_size=12)
        reference = _write_docx(tmp_path, "old.docx", replace(verse(), footer=footer))
        sheet = _write_docx(tmp_path, "new.docx", replace(verse(), footer=footer))

        # Act
        result = compare_files(reference, sheet, chart=True, draw=_never_drawn)

        # Assert
        assert result == Comparison()

    @pytest.mark.parametrize("footed", ["reference", "sheet"])
    def test_a_chart_with_a_footer_is_refused_before_anything_is_drawn(
        self, tmp_path: Path, footed: str
    ) -> None:
        """When one chart has a footer and the other differs, nothing should be drawn.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        footer = Footer(center=(Run("CCLI", 6.0),), page_number_size=12)
        with_footer = replace(verse(), footer=footer)
        documents = {"reference": verse("G       C    D"), "sheet": verse()}
        documents[footed] = with_footer
        reference = _write_docx(tmp_path, "old.docx", documents["reference"])
        sheet = _write_docx(tmp_path, "new.docx", documents["sheet"])

        # Act & Assert
        with pytest.raises(CompareError, match="page footer cannot be compared yet"):
            compare_files(reference, sheet, chart=True, draw=_never_drawn)

    def test_a_file_that_is_too_large_is_refused(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a file is larger than the most docx_io reads, compare_files should refuse it.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        reference = _write_docx(tmp_path, "old.docx", verse())
        sheet = _write_docx(tmp_path, "new.docx", verse())
        monkeypatch.setattr(docx_io, "MAX_FILE_BYTES", 10)

        # Act & Assert
        with pytest.raises(
            CompareError, match=re.escape(f"{reference}: the file is larger than 10")
        ):
            compare_files(reference, sheet, chart=True, draw=_never_drawn)
```

- [x] **Step 2: Run the tests to verify they fail**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compare.py -q --no-testmon
```

Expected: an error while collecting, `ImportError: cannot import name 'compare_files' from
'songsheets.compare'`.

- [x] **Step 3: Write `compare_files`**

In `src/songsheets/compare.py`, replace the import block with:

```python
from __future__ import annotations

import difflib
import enum
import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from songsheets import chords, docx_io, profile
from songsheets.check import is_label, line_place, looks_like_label, numbered_lines
from songsheets.docx_io import Document, DocxError, Line, PageSetup, from_bytes
from songsheets.render.positions import Page
```

and add these at the end of the file:

```python
def _read(path: Path) -> tuple[bytes, Document]:
    """Read one file and return its bytes and the Word document they hold.

    A tab in the text is read as a space. A file larger than ``docx_io.MAX_FILE_BYTES`` is
    refused before it is read.

    Raises:
        CompareError: The file is too large, cannot be read, or is not a Word file; the
            message names the path.

    """
    label = str(path)
    try:
        if path.stat().st_size > docx_io.MAX_FILE_BYTES:
            raise CompareError(
                f"{label}: the file is larger than {docx_io.MAX_FILE_BYTES} bytes, "
                "so it was not read"
            )
        data = path.read_bytes()
    except OSError as error:
        raise CompareError(
            f"{label}: could not read the file: {error.strerror or error}"
        ) from error
    try:
        return data, from_bytes(data, label, tab_text=" ")
    except DocxError as error:
        raise CompareError(str(error)) from error


def compare_files(
    reference: Path,
    sheet: Path,
    *,
    chart: bool,
    draw: Callable[[Path], Sequence[Page]],
) -> Comparison:
    """Read two ``.docx`` files and return how ``sheet`` differs from ``reference``.

    Both files are read and parsed first, so a file that is not a Word file is refused even
    when the two are byte for byte equal. Two files with the same bytes are then the same,
    and nothing is drawn. Otherwise a ``chart`` is compared as it is drawn: ``draw`` is called
    once for each file, reference first, and returns its pages of characters (the caller
    renders, and picks the folder and the LibreOffice profile). A chart with a footer is
    refused before anything is drawn. A lyrics sheet (``chart`` false) is compared by its
    lines, and ``draw`` is not called. Whatever ``draw`` raises comes out unchanged.

    Raises:
        CompareError: A file cannot be read as a Word file, or cannot be compared (see
            :func:`chart_rows`). The message names the file by its path.

    """
    old_bytes, old = _read(reference)
    new_bytes, new = _read(sheet)
    if old_bytes == new_bytes:
        return Comparison()
    if not chart:
        return compare_rows(text_rows(old), text_rows(new))
    _refuse_footer(old, str(reference))
    _refuse_footer(new, str(sheet))
    return compare_rows(
        chart_rows(old, draw(reference), str(reference)),
        chart_rows(new, draw(sheet), str(sheet)),
    )
```

- [x] **Step 4: Run the tests to verify they pass**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compare.py tests/fitness -q --no-testmon
```

Expected: all pass (this task adds 13 tests; `test_compare.py` now holds 99). Then:

```bash
uv run ruff format --check . && uv run ruff check . && uv run lint-imports && uv run mypy
```

Expected: clean.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/compare.py tests/unit/test_compare.py
```

```bash
git commit -m "feat(compare): add compare_files, which reads two files and compares them"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`0e95621`):** matches plan.

---

### Task 5: `sheets check --against`, `--all` and `--pages`

**Depends on:** Tasks 1 to 4.

**Files:**

- Modify: `src/songsheets/commands/check.py` (the whole file is replaced)
- Create: `tests/unit/test_command_check_against.py`
- Modify: `README.md` (the `sheets check` row of "Commands built so far")
- Not edited, must keep passing: `tests/unit/test_command_check.py`, `tests/unit/test_cli.py`

**Interfaces:**

- Consumes: `compare.compare_files`, `compare.Comparison` (`same`, `lines(show_all=...)`),
  `compare.CompareError`; `render.render(docx, out_dir, *, profile=...) -> Rendering`
  (`pdf`, `page_count`, `pages`, `images`), `render.page_images(pdf, out_dir, *, dpi=...)`
  (`out_dir` must exist; it writes `<pdf stem>-<page>.png`), `render.libreoffice_profile()`,
  `render.LibreOfficeProfile`, `render.RenderError`, `render.Page`;
  `render.process.work_folder(quiet_removal=True)`; `check.check_file`, `check.Report`
  (`kind`, `findings`, `lines(name)`), `check.Kind` (`is_chart`, `is_combined`);
  `tests.compare_helpers` (`drawn`, `last_chord_moved`, `SPACE`, `FINE`);
  `tests.docx_helpers.copy_sample(folder, name, sample="keyed")`.
- Produces: `commands.check.Drawn(page_count: int, pages: tuple[Page, ...])`,
  `commands.check.draw_file(docx: Path, *, profile: LibreOfficeProfile | None = None,
  images_to: Path | None = None) -> Drawn`, `commands.check.PAGES_PREFIX`, `PAGES_DPI`,
  `AGAINST_FOLDER`; the options `--against <other.docx>`, `--all`, `--pages`; exit status
  0, 1 or 2 as design decision 11 says. `count_pages` and `COMMAND` keep their names.

The output, in order: the rule report exactly as today; then, with `--against`, a line
`<file name> against <other file name>:` and `Comparison.lines()`; then, with `--pages`, a
line `page images: <folder>` whenever the folder holds a file, whatever the exit status.

The keyed sample's first chord line is line 6 of the file (`CHORD_LINE = 5`) and ends
`G/B   C`; `last_chord_moved` asserts that before it changes anything, and the lyric under
it is `line 7 (Lorem ipsum)`, which the expected output below relies on.

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_command_check_against.py`:

```python
"""Tests of ``sheets check --against`` and ``--pages``, run through ``cli.main``.

The renderer is replaced in every test (``tests.compare_helpers.drawn`` draws the pages), so
no test starts LibreOffice or Ghostscript.
"""

from __future__ import annotations

import contextlib
import logging
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from songsheets import cli, render
from songsheets.commands import check as check_command
from songsheets.docx_io import read_docx
from songsheets.render import LibreOfficeProfile
from tests.compare_helpers import FINE, SPACE, drawn, last_chord_moved
from tests.docx_helpers import copy_sample

NAME = "Lorem Ipsum - G.docx"


@dataclass
class Draws:
    """What the stand-in renderer was asked for, and the profiles it was given."""

    calls: list[tuple[Path, Path | None, object]] = field(default_factory=list)
    profiles: list[object] = field(default_factory=list)

    @property
    def files(self) -> list[tuple[Path, Path | None]]:
        """Each file asked for and the folder its images were asked to go in, in order."""
        return [(docx, images_to) for docx, images_to, _ in self.calls]


def fake_draw(
    draws: Draws, error: Exception | None = None, fail_on: Path | None = None
) -> Callable[..., check_command.Drawn]:
    """Return a stand-in for ``draw_file`` that notes each call and draws with the helper.

    It writes one page image when asked for images. It raises ``error`` for every file, or,
    when ``fail_on`` is given, only for that file.
    """

    def draw_file(
        docx: Path, *, profile: object = None, images_to: Path | None = None
    ) -> check_command.Drawn:
        draws.calls.append((docx, images_to, profile))
        if error is not None and fail_on in (None, docx):
            raise error
        if images_to is not None:
            (images_to / f"{docx.stem}-1.png").write_bytes(b"png")
        return check_command.Drawn(1, drawn(read_docx(docx)))

    return draw_file


@pytest.fixture
def draws(monkeypatch: pytest.MonkeyPatch) -> Draws:
    """Replace the renderer and the LibreOffice profile; return what they were asked for."""
    recorded = Draws()
    sentinel = object()

    @contextlib.contextmanager
    def counting_profile() -> Iterator[object]:
        recorded.profiles.append(sentinel)
        yield sentinel

    monkeypatch.setattr(render, "libreoffice_profile", counting_profile)
    monkeypatch.setattr(check_command, "draw_file", fake_draw(recorded))
    return recorded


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


class TestRunAgainst:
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
        assert draws.files == [(path, None)]

    def test_a_sheet_with_rule_findings_against_its_own_copy_returns_one(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a sheet breaks a rule and is the same as the other file, the status is 1.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        name = "Lorem Ipsum - G (large print).docx"
        path = copy_sample(tmp_path, name)
        other = copy_sample(old_folder(tmp_path), name)

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        out = capsys.readouterr().out.splitlines()
        assert code == 1
        assert out[-2:] == [f"{name} against {name}:", "the same"]
        assert "no rule breaks" not in out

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
        assert draws.files == [(path, None), (other, None)]

    def test_both_files_are_drawn_with_one_profile_made_once(
        self, tmp_path: Path, draws: Draws
    ) -> None:
        """When two files are compared, they should be drawn with one LibreOffice profile.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        other = last_chord_moved(path, old_folder(tmp_path) / NAME)

        # Act
        cli.main(["check", str(path), "--against", str(other)])

        # Assert
        assert len(draws.profiles) == 1
        assert [profile for _, _, profile in draws.calls] == [draws.profiles[0]] * 2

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
        assert (captured.out, draws.calls) == ("", [])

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
        assert f"{name} against {name}:" in out
        assert out[-1] != "the same"
        assert "line" in out[-1]
        assert draws.files == [(path, None)]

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

    def test_a_file_that_is_not_a_word_file_is_named(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the other file is not a Word file, the rules should print and the status be 2.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        other = old_folder(tmp_path) / NAME
        other.write_bytes(b"not a zip")

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert captured.out.splitlines()[-1] == "no rule breaks"
        assert str(other) in captured.err

    def test_a_render_failure_is_met_once(
        self,
        tmp_path: Path,
        draws: Draws,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When the render fails, the findings should print, the status be 2, one try made.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        other = last_chord_moved(path, old_folder(tmp_path) / NAME)
        failure = render.RenderError("LibreOffice was not found")
        monkeypatch.setattr(check_command, "draw_file", fake_draw(draws, failure))

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert captured.out.splitlines()[-1] == "no rule breaks"
        assert "the page count needs a rendered file: LibreOffice was not found" in captured.err
        assert draws.files == [(path, None)]

    def test_a_render_failure_of_the_other_file_alone(
        self,
        tmp_path: Path,
        draws: Draws,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When only the other file fails to render, the rules print first and the status is 2.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        other = last_chord_moved(path, old_folder(tmp_path) / NAME)
        failure = render.RenderError("LibreOffice timed out")
        monkeypatch.setattr(check_command, "draw_file", fake_draw(draws, failure, fail_on=other))

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert captured.out.splitlines()[-1] == "no rule breaks"
        assert (
            f"{other}: the comparison needs a rendered file: LibreOffice timed out" in captured.err
        )
        assert draws.files == [(path, None), (other, None)]

    def test_an_unexpected_error_while_comparing_prints_a_traceback(
        self,
        tmp_path: Path,
        draws: Draws,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When drawing the other file fails unexpectedly, the status is 2 and a traceback prints.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        other = last_chord_moved(path, old_folder(tmp_path) / NAME)
        failure = RuntimeError("boom")
        monkeypatch.setattr(check_command, "draw_file", fake_draw(draws, failure, fail_on=other))

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert f"{other}: the comparison failed: RuntimeError: boom" in captured.err
        assert "Traceback (most recent call last)" in captured.err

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
        assert (code, draws.calls) == (0, [])


class TestRunPages:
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
        assert draws.files == [(path, folder)]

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

    def test_a_lyrics_sheet_writes_no_against_folder(
        self, tmp_path: Path, temp: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a lyrics sheet is compared with --pages, the other file is not drawn.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        name = "Lorem Ipsum - lyrics.docx"
        path = copy_sample(tmp_path, name, "lyrics")
        other = copy_sample(old_folder(tmp_path), name, "congregation")

        # Act
        cli.main(["check", str(path), "--against", str(other), "--pages"])

        # Assert
        folder = Path(capsys.readouterr().out.splitlines()[-1].removeprefix("page images: "))
        assert [image.name for image in folder.iterdir()] == ["Lorem Ipsum - lyrics-1.png"]

    def test_the_folder_is_kept_and_printed_when_the_other_file_is_missing(
        self, tmp_path: Path, temp: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the other file is missing, the sheet's image should still be kept and printed.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        other = tmp_path / "old" / NAME

        # Act
        code = cli.main(["check", str(path), "--against", str(other), "--pages"])

        # Assert
        out = capsys.readouterr().out.splitlines()
        folder = Path(out[-1].removeprefix("page images: "))
        assert code == 2
        assert [image.name for image in folder.iterdir()] == ["Lorem Ipsum - G-1.png"]

    def test_the_folder_is_kept_and_printed_for_a_combined_file(
        self, tmp_path: Path, temp: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a combined file cannot be compared, its image should still be kept and printed.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, "11-22-26 chords.docx")
        other = copy_sample(old_folder(tmp_path), NAME)

        # Act
        code = cli.main(["check", str(path), "--against", str(other), "--pages"])

        # Assert
        out = capsys.readouterr().out.splitlines()
        folder = Path(out[-1].removeprefix("page images: "))
        assert code == 2
        assert [image.name for image in folder.iterdir()] == ["11-22-26 chords-1.png"]

    def test_no_folder_is_left_when_the_render_fails(
        self,
        tmp_path: Path,
        temp: Path,
        draws: Draws,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When the render fails, the status should be 2 and no page folder left behind.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        failure = render.RenderError("LibreOffice was not found")
        monkeypatch.setattr(check_command, "draw_file", fake_draw(draws, failure))

        # Act
        code = cli.main(["check", str(path), "--pages"])

        # Assert
        assert code == 2
        assert "page images:" not in capsys.readouterr().out
        assert not [f for f in temp.iterdir() if f.name.startswith(check_command.PAGES_PREFIX)]

    def test_a_folder_that_cannot_be_made_is_a_failure_to_check(
        self,
        tmp_path: Path,
        draws: Draws,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When the page images folder cannot be made, the status should be 2 with the reason.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)

        def no_folder(prefix: str) -> str:
            raise OSError("the disk is full")

        monkeypatch.setattr(tempfile, "mkdtemp", no_folder)

        # Act
        code = cli.main(["check", str(path), "--pages"])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert captured.err.strip() == (
            "sheets check: could not make a folder for the page images: the disk is full"
        )
        assert (captured.out, draws.calls) == ("", [])


class TestDrawFile:
    """Tests of :func:`songsheets.commands.check.draw_file`."""

    def test_renders_once_and_writes_images_where_asked(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When images are asked for, draw_file should render once and write them there.

        The profile it is given reaches the render, and the render's work folder is outside
        the test's folder and gone afterward.

        Function under test: :func:`songsheets.commands.check.draw_file`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        images = tmp_path / "images"
        images.mkdir()
        pages = drawn(read_docx(path))
        profile = LibreOfficeProfile(tmp_path / "profile")
        seen: list[tuple[str, object]] = []
        work: list[Path] = []

        def fake_render(docx: Path, out_dir: Path, **kwargs: object) -> render.Rendering:
            work.append(out_dir)
            seen.append(("render", kwargs.get("profile")))
            return render.Rendering(out_dir / f"{docx.stem}.pdf", 1, pages, ())

        def fake_images(pdf: Path, out_dir: Path, *, dpi: int) -> tuple[Path, ...]:
            seen.append(("images", (pdf.name, out_dir, dpi)))
            return ()

        monkeypatch.setattr(render, "render", fake_render)
        monkeypatch.setattr(render, "page_images", fake_images)

        # Act
        result = check_command.draw_file(path, profile=profile, images_to=images)

        # Assert
        assert result == check_command.Drawn(1, pages)
        assert seen == [
            ("render", profile),
            ("images", ("Lorem Ipsum - G.pdf", images, check_command.PAGES_DPI)),
        ]
        assert tmp_path not in work[0].parents
        assert not work[0].exists()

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


class TestDrawings:
    """Tests of :class:`songsheets.commands.check._Drawings`."""

    def test_a_file_that_failed_is_drawn_once_and_the_same_error_is_raised_again(
        self, draws: Draws, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a file's draw failed, asking for it again should raise the error, not retry.

        Function under test: :meth:`songsheets.commands.check._Drawings.draw`
        """
        # Arrange
        failure = render.RenderError("LibreOffice was not found")
        monkeypatch.setattr(check_command, "draw_file", fake_draw(draws, failure))
        drawings = check_command._Drawings()
        path = Path("Lorem Ipsum - G.docx")

        # Act
        with pytest.raises(render.RenderError) as first:
            drawings.draw(path)
        with pytest.raises(render.RenderError) as second:
            drawings.draw(path)

        # Assert
        assert first.value is second.value is failure
        assert draws.files == [(path, None)]

    def test_a_profile_folder_that_cannot_be_removed_is_logged_not_raised(
        self,
        tmp_path: Path,
        draws: Draws,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """When the profile folder cannot be removed on close, close should log it and go on.

        Function under test: :meth:`songsheets.commands.check._Drawings.close`
        """

        # Arrange
        @contextlib.contextmanager
        def stuck_profile() -> Iterator[object]:
            yield object()
            raise OSError("the folder is in use")

        monkeypatch.setattr(render, "libreoffice_profile", stuck_profile)
        drawings = check_command._Drawings()
        drawings.draw(copy_sample(tmp_path, NAME))

        # Act
        with caplog.at_level(logging.WARNING):
            drawings.close()

        # Assert
        assert [record.getMessage() for record in caplog.records] == ["profile-folder-left"]
```

- [x] **Step 2: Run the tests to verify they fail**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_check_against.py -q --no-testmon
```

Expected: every test fails or errors: `AttributeError` for `draw_file`, `Drawn` or
`_Drawings`, which `songsheets.commands.check` does not have yet.

- [x] **Step 3: Write the command**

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
each page into a new temporary folder. The other file's pages go into a folder named
``against`` inside it, but only when that file is drawn, which is not the case for a lyrics
sheet or when the two files are byte for byte the same. The folder is kept and its path
printed (``page images: <folder>``, last, whatever the exit status) whenever it holds at
least one file; a folder that holds none is removed. With either option each file is
rendered once, and both share one LibreOffice profile.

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
        help="also write an image of each page into a new temporary folder and print its "
        "path; the other file's pages (--against) go in its 'against' folder, but only when "
        "that file is drawn, which a lyrics sheet is not, nor two files that are the same",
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
        """Draw one file for the comparison; the other file's images go in ``against``."""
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
    except Exception as error:
        # Anything else is a fault in this program, not a difference: show where, return None.
        _cannot_check(f"{other}: the comparison failed: {type(error).__name__}: {error}")
        traceback.print_exc()
    return None


def _finish_pages(folder: Path) -> None:
    """Print the page images folder if it holds a file; otherwise remove it, empty or not made.

    An empty ``against`` folder inside it is removed first, so it never keeps the folder.
    """
    with contextlib.suppress(OSError):
        (folder / AGAINST_FOLDER).rmdir()
    try:
        kept = any(path.is_file() for path in folder.rglob("*"))
    except OSError:
        kept = True  # what cannot be listed is not removed
    if kept:
        print(f"page images: {folder}")
    else:
        with contextlib.suppress(OSError):
            folder.rmdir()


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
        return status
    finally:
        drawings.close()
        if pages_folder is not None:
            _finish_pages(pages_folder)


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

- [x] **Step 4: Run the tests to verify they pass**

Run:

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_check_against.py tests/unit/test_command_check.py tests/unit/test_cli.py tests/fitness -q --no-testmon
```

Expected: all pass (26 tests in `test_command_check_against.py`; the two existing
files unchanged and passing). Then:

```bash
uv run ruff format --check . && uv run ruff check . && uv run lint-imports && uv run mypy
```

Expected: clean.

- [x] **Step 5: Update the README**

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

- [x] **Step 6: Commit**

```bash
git add src/songsheets/commands/check.py tests/unit/test_command_check_against.py README.md
```

```bash
git commit -m "feat(check): add --against, --all and --pages to sheets check"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`a16f223`):** diverged — the message for a failure while the other file is drawn reads "the comparison needs the other file drawn"; the tests share a `moved_pair` helper, and one more test covers `--against` naming the file itself; reason: branch review Minor findings, fixed in `b2cdb61`.

---

### Task 6: The comparison on real renders

**Depends on:** Tasks 1 to 5.

This task adds tests only. They pin, on files LibreOffice and Ghostscript really render,
the facts the earlier tasks rest on, and the 12.4 rows that name real positions. They are
expected to pass as soon as they are written. **If one fails, stop and report it.** The
cause is either the renderer on this machine drawing something differently from
2026-12-10, or a defect in Tasks 1 to 5. A defect is fixed in the task that owns it, with a
unit test there. A pinned value (the 2.5 pt allowance, the two numbers-chart chords and
their bounds) is never changed to make a test pass: a value that no longer holds is a
finding for the user.

**Files:**

- Create: `tests/integration/test_compare_rendered.py`

**Interfaces:**

- Consumes: `compare.chart_rows`, `compare.compare_rows`, `compare.Comparison` (`over`,
  `largest`, `lines_added`, `moved`), `compare.Row`; `check.numbered_lines`;
  `compose.keyed_chart(song, keys)`, `compose.numbers_chart(song)` (each returns a `Built`
  with `.document`); `chordpro.read_file(path) -> Song`; `docx_io.read_docx`, `to_bytes`,
  `Document`, `Line`, `Run`; `render.convert`, `render.characters`,
  `render.libreoffice_profile`, `render.LibreOfficeProfile`, `render.Page`; `cli.main`;
  `profile.ALLOWANCE`, `profile.CCLI_LICENSE_ENV` and `tests.compose_helpers.LICENSE` (the
  chart builders read the license number from the environment);
  `tests.compare_helpers` (`drawn`, `last_chord_moved`); `tests.chart_helpers` (`chart`,
  `chord_line`, `lyric`); `tests.docx_helpers` (`FIXTURES`, `copy_sample`).
- Produces: nothing other plans use.

- [x] **Step 1: Write the tests**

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
from songsheets.docx_io import Document, Line, Run, read_docx, to_bytes
from songsheets.profile import ALLOWANCE, CCLI_LICENSE_ENV
from songsheets.render import LibreOfficeProfile, Page, characters, convert, libreoffice_profile
from tests.chart_helpers import chart, chord_line, label, lyric
from tests.compare_helpers import drawn, last_chord_moved
from tests.compose_helpers import LICENSE
from tests.docx_helpers import FIXTURES, copy_sample

pytestmark = pytest.mark.xdist_group(name="render")

SOURCE = FIXTURES / "lorem_sample_source.cho"
SAMPLE_ALLOWANCE = 2500
"""How far a rebuilt chord may sit from the hand-made sample's, in millipoints (spec section
5 rule 7): 2.5 pt."""

NUMBERS_CHORDS_AFTER_THE_WORDS = {
    ("line 31 (Dolor sit)", "4"): 3200,
    ("line 67 (Totam rem)", "1/3"): 2900,
}
"""The numbers sample's two chords after a line's last word, which the build places by the
rule 8 distance measured on letter chords (the compose plan's Task 8 pins the same two), each
with the most it may sit from the sample's, in millipoints. This is the rendered distance
from the nearest letter, which is why it differs from the 2780 in
``tests/unit/test_compose_samples.py``, measured from the sample's chord."""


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
    last one. The characters are walked in the file's order, white space left out, so this is
    for a document with no empty line (an empty line has no character to find).
    """
    drawn_chars = [char for page in pages for char in page.chars if not char.text.isspace()]
    tops: list[int] = []
    at = 0
    for numbered in numbered_lines(document):
        count = sum(1 for run in numbered.line.runs for c in run.text if not c.isspace())
        tops.append(drawn_chars[at].baseline)
        at += count
    return sum(1 for before, after in itertools.pairwise(tops) if after < before)


def lorem_pairs(lead: int) -> Document:
    """Return ``lead`` lyric lines, then 40 chord lines each over a lyric line."""
    lines: list[Line] = [lyric("Lorem ipsum")] * lead
    for _ in range(40):
        lines += [chord_line("G      C"), lyric("Lorem ipsum dolor sit amet")]
    return chart(*lines)


class TestChartRowsRendered:
    """Tests of :func:`songsheets.compare.chart_rows` on rendered pages."""

    def test_a_flat_a_superscript_and_a_fine_space_are_read_where_the_metrics_put_them(
        self, tmp_path: Path, profile: LibreOfficeProfile
    ) -> None:
        """When a chord line has a flat, a superscript and a fine space, each mark should be right.

        Each mark starts within 0.8 pt of where the font metrics put it.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        flat = chr(0x266D)
        chords = Line(
            runs=(
                Run("A", 12.0, bold=True),
                Run("7", 12.0, bold=True, superscript=True),
                Run("  B", 12.0, bold=True),
                Run(flat, 12.0, bold=True, font="Segoe UI Symbol"),
                Run(" ", 2.0, bold=True),
                Run("   C", 12.0, bold=True),
            ),
            break_size=12.0,
            break_bold=True,
        )
        document = chart(label("Verse 1"), chords, lyric("Lorem ipsum dolor sit amet"))
        expected = chart_rows(document, drawn(document), "expected.docx")

        # Act
        rows = rendered_rows(document, tmp_path, "flat.docx", profile)

        # Assert
        assert [(row.kind, row.key) for row in rows] == [(row.kind, row.key) for row in expected]
        marks = [(mark.name, mark.left) for row in rows for mark in row.marks]
        wanted = [(mark.name, mark.left) for row in expected for mark in row.marks]
        assert [name for name, _ in marks] == [name for name, _ in wanted]
        assert all(
            abs(left - at) <= ALLOWANCE for (_, left), (_, at) in zip(marks, wanted, strict=True)
        )


class TestCompareRowsRendered:
    """The Lorem samples against the charts built from their source (spec section 12.4)."""

    def test_the_keyed_chart_is_within_the_sample_allowance(
        self, tmp_path: Path, profile: LibreOfficeProfile, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the keyed sample is rebuilt, every chord should be within 2.5 pt of the sample's.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)
        fixture = FIXTURES / "lorem-sample-keyed.docx"
        sample = chart_rows(
            read_docx(fixture),
            characters(convert(fixture, tmp_path, "pdf", profile=profile)),
            "sample.docx",
        )
        built = compose.keyed_chart(chordpro.read_file(SOURCE), ("G",)).document

        # Act
        result = compare_rows(sample, rendered_rows(built, tmp_path, "built.docx", profile))

        # Assert
        assert replace(result, moved=()) == Comparison()
        assert result.over()
        assert result.largest <= SAMPLE_ALLOWANCE

    def test_the_numbers_chart_is_within_the_sample_allowance(
        self, tmp_path: Path, profile: LibreOfficeProfile, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the numbers sample is rebuilt, only the two pinned chords should pass 2.5 pt.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)
        fixture = FIXTURES / "lorem-sample-numbers.docx"
        sample = chart_rows(
            read_docx(fixture),
            characters(convert(fixture, tmp_path, "pdf", profile=profile)),
            "sample.docx",
        )
        built = compose.numbers_chart(chordpro.read_file(SOURCE)).document

        # Act
        result = compare_rows(sample, rendered_rows(built, tmp_path, "built.docx", profile))

        # Assert
        assert replace(result, moved=()) == Comparison()
        assert result.over()
        far = {
            (move.place, move.name): abs(move.millipoints) for move in result.over(SAMPLE_ALLOWANCE)
        }
        assert far.keys() == NUMBERS_CHORDS_AFTER_THE_WORDS.keys()
        assert all(far[key] <= bound for key, bound in NUMBERS_CHORDS_AFTER_THE_WORDS.items())

    def test_a_pair_split_by_the_column_break_shows_no_move(
        self, tmp_path: Path, profile: LibreOfficeProfile
    ) -> None:
        """When the column ends between a chord line and its lyric, no chord should have moved.

        One more line at the top moves every pair down a line, so in exactly one of the two
        charts the column ends on a chord line.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        plain, shifted = lorem_pairs(0), lorem_pairs(1)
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
        assert result == Comparison(lines_added=result.lines_added, moved=result.moved)
        # Positions are in steps of 0.01 pt, so a move of a step between two columns is not
        # a real move.
        assert result.over() == ()
        assert len(result.lines_added) == 1


class TestRunRendered:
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
        other = last_chord_moved(path, old / "Lorem Ipsum - G.docx")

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

- [x] **Step 2: Run the tests**

Run (allow a minute; it starts LibreOffice several times):

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/integration/test_compare_rendered.py -q --no-testmon
```

Expected: `5 passed`. Then:

```bash
uv run ruff format --check . && uv run ruff check . && uv run mypy
```

Expected: clean.

- [x] **Step 3: Commit**

```bash
git add tests/integration/test_compare_rendered.py
```

```bash
git commit -m "test(compare): pin the chart comparison on real renders"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`7f9f3de`):** diverged — `split_pairs` became `column_starts` with a helper `column_ends_on_a_chord_line`, and the column test now asserts that exactly one of the two charts ends its column on a chord line; no pinned value changed; reason: branch review Minor findings, fixed in `b2cdb61`.

---

## After the last task

- [x] Run the whole gate once: the lines of `.claude/gate.json`, with testmon off so every
  test runs:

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

- [x] Try it once by hand on the Lorem fixture, in a new temporary folder (never on the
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

- [x] Update the spec, `docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md`,
  and the README. These are the edits, each one line or a few:

  1. Section 11's table: in the row "The chart comparison (`songsheets.compare`) and
     `sheets check --against`, `--all` and `--pages`", change the State from `Planned` to
     `Built`.
  2. The Status line at the top: replace "The plan for the chart comparison and `sheets
     check --against` is written (2026-12-10) and not yet built." with "The chart
     comparison and `sheets check --against`, `--all` and `--pages` are built (the date)."
  3. Section 6's table: in the row "Chord positions vs. source", change the last cell to
     "Works (`songsheets.compare`; `verify_pdf.py` was the prototype); 0.01 pt resolution".
     In the row "Round trip", change the last cell to "The comparison is built
     (`songsheets.compare`); the import-and-build round trip itself comes with `sheets
     import`".
  4. Section 14: change "Last updated" to the date. In "Built and merged", add the chart
     comparison to the list and change the last sentence to "Two commands run today:
     `sheets check <file.docx> [--against <other.docx>] [--all] [--pages]` and `sheets
     paragraphs <notes file>`." Delete the whole "Planned, not built" paragraph. Under
     "What to do next", delete item 1 and renumber the rest from 1; in the item for the
     `sheets build` plan, keep the sentence about the comparison plan's "For sibling
     plans" section. Leave the "Found on 2026-12-10" list as it is.
  5. `README.md`, the Status table's second row: add "comparing two sheets (`compare`)" to
     the libraries built, and change "`sheets check` (step 8, the rules part)" to "`sheets
     check` (step 8, and step 2's `--against` and `--pages`)".

  Do not change the wording of section 12.4's rows. One of them does not hold as written
  and is the user's to decide (see open question 7).

  Run `uv run pre-commit run markdownlint-cli2 --files
  docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md README.md`, then commit:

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
| 4.3 `--pages`: page images in a new temporary folder whose path is printed, never in a song or service folder | Task 5 (`TestRunPages`), Task 6 (`TestRunRendered`) |
| 4.3 exit status 0, 1, 2 | Task 5; extended to "differs" by design decision 11 (open question 1) |
| 4.3 "When the file already exists": the same code compares rendered files; "3 chords moved, 1 line changed" or "is the same" | Task 3 (`summary`, `same`), Task 4 (`compare_files`); `sheets build` calls it in its own plan |
| 4.3 a lyrics sheet is compared the same way, by its lines | Task 1 (`text_rows`), Task 4 (`chart=False`), Task 5 (the lyrics sheet test of `TestRunAgainst`) |
| 5 rule 7: LibreOffice is the reference renderer; 0.8 pt and 2.5 pt | Global Constraints; Task 6 |
| 5 rule 8: a tie between two letters goes to the earlier | Task 3 (`_anchor`, pinned by a test with a chord midway between two letters) |
| 6 "Chord positions vs. source": render both, read character positions, compare; list everything over 0.8 pt | Tasks 2 to 5 |
| 6 "Round trip" needs: any body size, real column edges, one page at a time | Task 2: sizes are never read, columns come from `PageSetup`, and positions are joined to lines in the file's order, so pages need no merging |
| 8, the 295 pt row: pair lines within one column and page only | Task 2 (`_Columns`, and the column test parametrized over a pair split across columns), Task 3 (the one end-to-end check through `compare_rows`), Task 6 (a real render). Stronger than the spec's wording: a pair split by the column break is still compared, with each line measured from its own column |
| 7.1: no more than the first two words of a line in any output | `line_place` everywhere; chord names and distances otherwise |
| 12.4 "a chart and a copy with one chord moved 3 pt: reports that chord and no other" | Task 3, Task 5, Task 6 (one bold space, 3.34 pt) |
| 12.4 "one chord moved 0.5 pt and one moved 0.9 pt; the same with `--all`" | Task 3 (a move of 0.56 pt out of `compare_rows`, a move of exactly the allowance and one a thousandth of a point past it), Task 5 (a 2 pt fine space, 0.56 pt, counted then listed with `--all`) |
| 12.4 two-column chart whose first column ends with a chord line | Task 2 and Task 3 (unit), Task 6 (`TestCompareRowsRendered`, real render) |
| 12.4 "a copy with one word changed; with one chord added; with one chord removed" | Task 3 |
| 12.4 samples rebuilt, "against the current sample files: within 2.5 pt, and every chord more than 0.8 pt from the sample is listed" | Task 6 (`TestCompareRowsRendered`). The keyed sample meets the row. The numbers sample does not as written: two chords after a line's last word sit 3.14 pt and 2.75 pt from the build, the same two the compose plan's Task 8 pins. They are pinned here with a bound each; open question 7 |
| 12.4 samples rebuilt, "every chord within 0.8 pt of its syllable"; the "Rendered positions" row | Not here: the `sheets build` plan (see Scope) |
| 12.4 `check` on a file that is not there | Already built (rule checker plan); Task 5 adds the same for `<other.docx>` |

## Open questions for the user

Each has the answer this plan builds. A different answer is a small change, named with it.

> **Answered 2026-12-11.** Questions 1, 5 and 6 stand as built. Question 2: the comparison
> must see a change of format alone, and the `sheets build` plan adds that. Question 7: the
> spec's samples row now names the two chords as a known exception, and the `sheets build`
> plan decides whether a chord after the last word is placed differently. The spec records
> each (sections 4.3, 12.4 and 14). Questions 3 and 4 stand as built too (the same day).

1. **Should `check --against` return 1 when the files differ?** The spec's exit statuses
   are about rule breaks only. This plan returns 1 when the sheet breaks a rule *or*
   differs from the other file, so a skill or script can test "is it the same" from the
   status alone. The other choice, 0 whenever no rule is broken, is one line in `_run`.
2. **Should a change of format alone make two files differ?** This plan compares chords
   and words, as the spec says. A hand edit that only changes a size, bold or the page
   setup is not seen, so `build` will call such a file "the same" and leave it alone.
   Adding a count of lines whose formats differ is a new comparison of the two documents'
   runs in `compare_rows`, about one task.
3. **A changed line's chords are not compared** (design decision 8), and one sentence
   covers every kind of changed line. The other choice, comparing them anyway, reports a
   move for every chord after a changed word.
4. **Words of a cue written on a chord line count as chords** in the comparison, over a
   lyric and on a chord-only line alike, so a cue that moves or changes is reported as a
   chord that moved, was added or was removed. They are placed like chords in the song
   source (`[*cresc.]`), so this follows the spec. Leaving cues out is a filter on italic
   runs in `_marks`.
5. **Combined files are refused for now** (see Scope). The `sheets service` plan adds them.
6. **`--pages` images are 100 dots per inch and the folder is never removed by the tool.**
   Windows clears the temporary folder in its own time. A different size is the one
   constant `PAGES_DPI`.
7. **The numbers sample is not within 2.5 pt of its rebuild** (section 12.4, the samples
   row). Two chords after a line's last word are 3.14 pt and 2.75 pt away, as the compose
   plan already found. This plan pins them as known exceptions and leaves the spec's row
   as it is. The choices: reword the row to name the exception, re-place those two chords
   in the sample and the fixture, or change how the build places a chord after the last
   word.

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 2 | `8426115` | `_marks` takes the line and names a word `word <n>` when it is not a chord, a bar or a repeat count and is not in an italic run, so a bold phrase that is not chords is never printed word by word (spec 7.1); the module docstring lists `_chords_only` and `_REPEAT_COUNT` among the helpers repeated from `check`; four tests that branched now carry their expected values in their parameter rows (one was split in two); reason: branch review Minor findings, fixed in `b2cdb61`. |
| 3 | `03e0bd7` | Step 2 (watch the tests fail) was skipped: the tests and the code were applied together; reason: implementer's choice, accepted by the task review as a process note. Later: `_points` rounds up with whole-number arithmetic and no longer imports `math`, and one test checks that a row of `word <n>` marks prints no word of the line; reason: branch review Minor findings, fixed in `b2cdb61`. |
| 5 | `a16f223` | the message for a failure while the other file is drawn reads "the comparison needs the other file drawn"; the tests share a `moved_pair` helper, and one more test covers `--against` naming the file itself; reason: branch review Minor findings, fixed in `b2cdb61`. |
| 6 | `7f9f3de` | `split_pairs` became `column_starts` with a helper `column_ends_on_a_chord_line`, and the column test now asserts that exactly one of the two charts ends its column on a chord line; no pinned value changed; reason: branch review Minor findings, fixed in `b2cdb61`. |

## Resume State

- Last completed task: Task 6: The comparison on real renders
- Commit SHA: d996578
- Checkboxes: 33/33 ticked
- Next task: none (plan complete)
- Known-failing tests / caveats: none. Branch review (two reviewers, no Critical or Important findings) and its fixes are in (b2cdb61, as-built notes d996578); a scoped re-review found every fix addressed. Whole gate green at d996578: ruff format and check, lint-imports (3 kept), mypy clean; pytest 4000 passed (local tests included). The hand try matched the expected output (a copy: the same, exit 0; one chord moved: that chord only, exit 1). Task 3's watch-it-fail step was skipped (as-built note). scripts/plan_end_gate.py does not exist in this repo, so the plan's After-the-last-task gate served as the plan-boundary backstop. Open: the plan's seven open questions, and two spec wording edits held for the user (section 4.3's exit statuses with --against; section 12.4's samples row).
