# `build --large-print` Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `sheets build <song> --key G --large-print` writes the chart at the large print
sizes, laid out again from the song source, with lines too wide for the column cut in two.

**Architecture:** The chart builders take a `large_print` flag and hand the existing builder
the large print sheet profile. `compose/chordline.py` learns to cut a wide line by building
two source lines and laying each out with the existing code. The rule for choosing a cut is
shared with `sheets large-print` through a new `compose/cut.py`. `commands/build.py` accepts
the option and names the file.

**Tech Stack:** Python 3.12, uv, pytest 9 with xdist, ruff, mypy strict, import-linter;
LibreOffice and Ghostscript through `songsheets.render` for the rendered tests.

**Spec:** `docs/superpowers/specs/2026-12-26-build-large-print-design.md` (section numbers
below are its sections).

**Status:** implemented 2026-12-27

**Staleness:** written on the branch `fit-column-fitting` (stacked on it), whose base is
`main` at `762326c`.

## Global Constraints

- Stay inside these files: `src/songsheets/compose/`, `src/songsheets/commands/build.py`,
  the tests each task names, `README.md` (the `sheets build` row and the status line only)
  and the two spec files. Do not change `check.py`, `profile.py`, `chordpro.py`,
  `placement.py`, `cli.py`, `commands/sheet_names.py`, `docx_io.py` or any other command.
- A regular chart must have the bytes it has today: every new behavior is behind
  `is_large_print(sheet)` or the `large_print` flag.
- Notes and errors name a line by its place (`Verse 1, line 2`), never by its words.
  Fixtures hold Lorem Ipsum only.
- American spelling. Docstrings follow ruff's `D` rules, the summary on one line. Give every
  new function a docstring, private ones too, as the existing code does; keep the type
  annotations (mypy is strict).
- Every dataclass is `frozen=True`.
- `src/songsheets/compose/` is mutation-tested. Do not delete or reword an existing
  `# gremlin: pardon` comment; when a line that carries one moves, the comment moves with it.
- Unit tests follow the repository's style: a class per function under test, a docstring
  `When ..., <function> should ...` plus a `Function under test:` line, and `# Arrange`,
  `# Act`, `# Assert` comments. Each task lists its cases: write one test per case, or one
  parametrized test for the cases of one bullet.
- Run only the test files a task names, through the machine-wide lock, in parallel:
  `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <files> --no-testmon -n auto -q`.
  Another session may hold the lock for minutes: wait, never stop another session's program.
  A run that may take long goes in the background with `timeout 900` after the `--`.
- After the tests: `uv run ruff format .`, `uv run ruff check .`, `uv run mypy`,
  `uv run lint-imports`. These need no lock.
- Never run `pre-commit install`. Stage, then commit, in two separate commands; commit with
  explicit paths (`git commit -m "<message>" -- <paths>`); then `git log -1 --oneline`.
  Conventional commits, no attribution lines, no heredoc and no `$(...)` in a commit command.
- If the commit gate asks for a warm-up run, stop and report; do not run it.
- Nothing is written into the user's song folders. Tests write under `tmp_path` only.

## Files

| File | Change |
|---|---|
| `src/songsheets/compose/cut.py` | New: the shared cut rule |
| `src/songsheets/compose/large_print.py` | Uses `cut.py`; results unchanged |
| `src/songsheets/compose/text.py` | `is_large_print` |
| `src/songsheets/compose/chart.py` | `large_print` flag; superscript ordinal in a label cue |
| `src/songsheets/compose/chordline.py` | Superscript ordinals; the 12 pt note; the trailing run; the cut |
| `src/songsheets/compose/__init__.py` | Exports, the module docstring |
| `src/songsheets/commands/build.py` | The option, the name, the `--as` note |
| `tests/unit/test_compose_cut.py` | New |
| `tests/unit/test_compose_large_print_chart.py` | New: the flag, the sizes, the ordinals, the note |
| `tests/unit/test_compose_chordline_cut.py` | New: the trailing run and the cut |
| `tests/unit/test_command_build_large_print.py` | New |
| `tests/unit/test_command_build.py`, `tests/unit/test_command_build_write.py` | One row and one test that expect the old "not built yet" refusal (Task 4) |
| `tests/integration/test_command_build_rendered.py` | Large print classes added |
| `README.md`, the parent spec, this piece's spec | Task 6 |

## Interfaces across tasks

A task's implementer reads only that task and this section.

| Name | Where (task) | Signature |
|---|---|---|
| `PUNCTUATION`, `CLOSING_QUOTES`, `SHORTEST_HALF` | `compose/cut.py` (1) | a tuple of strings, a string, `35` |
| `ends_punctuated` | `compose/cut.py` (1) | `(text: str) -> bool` |
| `cut_rank` | `compose/cut.py` (1) | `(left: int, right: int, whole: int, punctuated: bool) -> tuple[bool, int]`, lower is better |
| `capital_at` | `compose/cut.py` (1) | `(text: str) -> int \| None` |
| `is_large_print` | `compose/text.py` (2) | `(sheet: SheetProfile) -> bool` |
| `keyed_chart`, `numbers_chart` | `compose/chart.py` (2) | gain `large_print: bool = False` (keyword only) |
| `note_line` | `compose/chordline.py` (2) | gains a last parameter `notes: list[str] \| None = None` (the existing tests call it with five arguments) |
| `lyric_lines` | `compose/chordline.py` (3) | signature unchanged; may return more than two lines |

---

### Task 1: The shared cut rule (`compose/cut.py`)

**Files:** `src/songsheets/compose/cut.py` (new), `src/songsheets/compose/large_print.py`,
`tests/unit/test_compose_cut.py` (new). Must pass unchanged:
`tests/unit/test_compose_large_print.py`, `tests/unit/test_command_large_print.py`.

The module, whole:

```python
"""The rule for cutting a line too wide for its column in two (rules document 2.9 item 7).

Shared by the large print chart built from a song source (``chordline``) and the large print
copy of a finished combined file (``large_print``), so the two cannot drift apart.
"""

from __future__ import annotations

import re

SHORTEST_HALF = 35
"""The least share of a line, in percent, that a cut after punctuation may leave."""

PUNCTUATION = (",", ";", ":", ".", "!", "?", chr(0x2013), chr(0x2014))
"""What a line is best cut after; the last two are the en dash and the em dash."""

CLOSING_QUOTES = "\"'" + chr(0x2019) + chr(0x201D)
"""Quotation marks that may stand between punctuation and the space after it."""

_LETTER = re.compile(r"\w")


def ends_punctuated(text: str) -> bool:
    """Whether ``text`` ends in punctuation a line is best cut after, a closing quote aside."""
    return text.rstrip(CLOSING_QUOTES)[-1:] in PUNCTUATION


def cut_rank(left: int, right: int, whole: int, punctuated: bool) -> tuple[bool, int]:
    """Return how good a cut is; a lower rank is a better cut.

    The best cut follows punctuation and leaves both halves long enough; after that, the
    halves most nearly equal win. ``left`` and ``right`` are the halves' widths and ``whole``
    the uncut line's, in one unit.
    """
    long_enough = min(left, right) * 100 >= whole * SHORTEST_HALF
    return (not (punctuated and long_enough), abs(left - right))


def capital_at(text: str) -> int | None:
    """Return the index of the first letter or digit of ``text``, where a capital goes."""
    found = _LETTER.search(text)
    return None if found is None else found.start()
```

In `large_print.py`: delete `_SHORTEST_HALF`, `_PUNCTUATION` and `_CLOSING_QUOTES`. After the
change below, nothing in the file uses the three constants, so import only `capital_at`,
`cut_rank` and `ends_punctuated` from `cut.py` (an unused import fails ruff). In
`_cut_place`, replace the four lines that compute `before`, `punctuated`, `long_enough` and
`candidate` with
`rank = cut_rank(left, right, whole, ends_punctuated(text[: space.start()]))` and
`candidate = (*rank, space.span())`. In `_capitalized`, replace the `re.search(r"\w", ...)`
call with `capital_at("".join(run.text for run in runs))`, keeping the `None` branch. The
`import re` stays: `_cut_place` and other code still use it. Nothing else in the file
changes.

Test cases for `tests/unit/test_compose_cut.py`:

- `ends_punctuated`: true for text ending in each of the eight marks; true with one or two
  closing quotes after the mark; false for a word; false for an empty string.
- `cut_rank`: a punctuated cut with halves 40/60 of 100 ranks before an unpunctuated 50/50;
  a punctuated cut with halves 30/70 ranks after an unpunctuated 45/55 (it is not long
  enough, so only evenness counts); exactly 35% is long enough; of two unpunctuated cuts the
  more even ranks first.
- `capital_at`: `0` for `lorem`; `1` for a string starting with an opening double quote;
  `None` for `...`.

- [x] **Step 1:** Write `tests/unit/test_compose_cut.py`; run it; it fails (no module).
- [x] **Step 2:** Add `cut.py`; change `large_print.py` as above.
- [x] **Step 3:** Run `tests/unit/test_compose_cut.py tests/unit/test_compose_large_print.py
  tests/unit/test_command_large_print.py`; all pass. Lint, mypy, lint-imports.
- [x] **Step 4:** Commit `refactor(compose): share the rule for cutting a wide line`.

> **As built (`94ba7f2`):** matches plan.

---

### Task 2: The large print chart: flag, ordinals, the 12 pt note

**Files:** `compose/text.py`, `compose/chart.py`, `compose/chordline.py`,
`compose/__init__.py`, `tests/unit/test_compose_large_print_chart.py` (new). Must pass
unchanged: `tests/unit/test_compose_chart.py`, `test_compose_chordline.py`,
`test_compose_samples.py`, `test_compose_packet.py`, `test_compose_text.py`.

Spec section 1. Read `chart.py` and `chordline.py` whole before changing them.

What to build:

- `text.py`: `def is_large_print(sheet: SheetProfile) -> bool`, true when `sheet` is
  `profile.CHART_LARGE_PRINT` or `profile.PACKET_LARGE_PRINT` (compare with `is`).
- `chart.py`: `numbers_chart(song, *, skip=(), key_change_columns=True, large_print=False)`
  and `keyed_chart(song, keys, *, skip=(), key_change_columns=True, large_print=False)` pass
  `CHART_LARGE_PRINT if large_print else CHART` to `_chart`. Update both docstrings.
- **Ordinals.** Every call of `cue_runs` on the way to a chart passes
  `superscript_ordinals=is_large_print(sheet)`: find them with a search for `cue_runs(` in
  `chart.py` and `chordline.py` (the cue after a section label in `chart._section`, a cue
  over the words and an end-of-line cue in `_lyric_lines` / `_lyric_runs`, a cue token in
  `chords_only_line`, and `cue_line`). Do not change `header.with_cues` (a packet's cues).
- **The note.** `note_line(text, spelling, sheet, labels, where, notes=None)`: `notes` is
  optional because six existing tests call `note_line` with five arguments and must pass
  unchanged; with `None` the function appends to a list it throws away. Build the line as
  today. When `is_large_print(sheet)` and the line's width (sum of `run_width` over its
  runs) is greater than `sheet.column_width`, build it again with `profile.CHART` in place
  of `sheet` (so words and chords are 12 pt and small chord words 10 pt) and append
  `f"{where}: note set at 12 pt to stay on one line"`. If the line that is returned is
  still wider than the column (on a large print sheet only), append
  `f"{where}: the note is {TOO_WIDE}"`. On a regular sheet nothing is measured and nothing
  is appended, so regular charts are unchanged. Update its two callers in `chart.py`
  (`_loose`, `_line`) to pass `notes`. An `UnknownCharacterError` (a `ValueError`) from
  measuring becomes a `ComposeError` only inside `with _named(where):`; today that block
  wraps only the chord loop, so do the measuring and the second build inside a `_named`
  block too.
  `chordline.py` needs `is_large_print` (from `compose.text`) and `profile.CHART` imported.
- `compose/__init__.py`: export `is_large_print`; in the module docstring replace the
  sentence "Not here yet: large print laid out from a song source." with one saying
  `keyed_chart` and `numbers_chart` take `large_print=True`.

Test cases (`tests/unit/test_compose_large_print_chart.py`; build songs with
`tests.compose_helpers.song_of` and read documents back with its helpers; read that module
first):

- `is_large_print`: true for the two large print profiles, false for `CHART`, `PACKET`,
  `SLIDE_LYRICS`.
- `keyed_chart(song, ("G",), large_print=True)` on the Lorem sample source
  (`tests/fixtures/lorem_sample_source.cho`): the title run is 18 pt bold; a lyric run is
  14 pt; a chord run 14 pt bold; a small chord word (`sus`, `maj` or `add`, if the sample
  has one; else build a one-line song with `[Gsus]`) 11 pt; a cue 12 pt bold italic; a
  spacer line's break 8 pt; the CCLI line 7 pt; `document.page == page_setup(CHART_LARGE_PRINT)`.
- `numbers_chart(song, large_print=True)`: body 14 pt.
- With `large_print=False`, and with the argument left out, `to_bytes` of the keyed and of
  the numbers chart of the Lorem sample equal each other (the default is the regular chart),
  and no run is 14 pt.
- A line that fits at 14 pt: every chord's start, measured with
  `tests.compose_helpers.chord_starts`, is within 800 millipoints of its syllable's start
  in the lyric line (measure the lyric prefix with `metrics.text_width` at 14 pt).
- Ordinals: a song with a label cue `1st time`, a cue line, a cue over a word (`[*2nd]`), a
  cue token on a chord-only line and an end-of-line cue: on a large print chart each `st` /
  `nd` is its own run with `superscript=True` at 12 pt bold italic; on a regular chart no
  run is superscript italic.
- The note. A comment becomes a note only when it is written outside every section, or
  holds a bracketed chord (`holds_brackets`); any other comment is a label cue or a cue
  line. So write the test comments outside the sections (before the first
  `{start_of_verse}`) or with a `[G]` in them. A `{comment_italic: instrumental: ...}` long
  enough to be wider than 288 pt at 14 pt and narrower at 12 pt: its runs are 12 pt, and the notes hold `... note set at 12 pt
  to stay on one line`; with a `[Gsus]` chord in it, the `sus` run is 10 pt; a short note
  stays 14 pt with no note; one too wide even at 12 pt gets both notes, the second ending in
  `wider than the column and is not cut`; the same long note on a regular chart gives no note
  and 12 pt runs as today.

- [x] **Step 1:** Write the tests; run; they fail.
- [x] **Step 2:** Implement.
- [x] **Step 3:** Run the new file and the five existing ones; all pass. Lint, mypy,
  lint-imports.
- [x] **Step 4:** Commit `feat(compose): build a chart at the large print sizes`.

> **As built (`dcffc12`):** diverged — the tests were written after the code and not seen failing first; reason: implementer's order of work, behavior as planned.

---

### Task 3: The trailing run and the cut (`compose/chordline.py`)

**Files:** `src/songsheets/compose/chordline.py`,
`tests/unit/test_compose_chordline_cut.py` (new). Must pass unchanged:
`tests/unit/test_compose_chordline.py`, `test_compose_chart.py`, `test_compose_samples.py`,
`test_compose_large_print_chart.py`.

Spec section 2. Read `chordline._lyric_lines`, `placement.layout_line` and
`chordpro.Line` / `chordpro.ChordMark` first. `chordpro.Line` and `ChordMark` are frozen
dataclasses: build changed ones with `dataclasses.replace`.

How `_lyric_lines` sees a source line today (do not change this reading): `words =
lyric.rstrip(" |")`; a `|` in the lyric after the words is a bar; a mark with
`index >= len(words)` that is not an annotation is a chord after the words; an annotation
there is an end-of-line cue; an annotation over the words is a cue on the chord line and
`[*|]` there is a bar; `line.lead_in` is a lead-in chord.

Restructure, keeping every existing behavior for a regular sheet:

1. Rename the present body to `_laid_out(line, spelling, sheet, where, notes, *,
   report_width: bool = True, has_room: bool | None = None,
   cues: list[tuple[int, str]] | None = None) -> tuple[tuple[Line, ...], int]`: it returns
   the printed lines and the width (the wider of the chord line's layout width and the lyric
   line's width with its end-of-line cues; for a line with no chord line, the lyric line's
   width). With `report_width=False` it does not append the "wider than the column" note.
   `has_room` goes to `layout_line(spec, widths, has_room=has_room)`. Move the computation
   of the end-of-line cues into `_end_cues(line: chordpro.Line) -> list[tuple[int, str]]`
   (a mark that is an annotation, is not `[*|]` and has `index >= len(words)`; its typed
   spaces are `mark.index - start`, with `start` computed as today); `_laid_out` calls it,
   unless `cues` is given, which is used in its place. The existing `# gremlin: pardon`
   comment stays with the `zip(..., strict=True)` line it is on.
2. `_lyric_lines` becomes (keep the existing parameter and return annotations, and add a
   docstring):

   ```python
   def _lyric_lines(line, spelling, sheet, where, notes):
       if not is_large_print(sheet):
           return _laid_out(line, spelling, sheet, where, notes)[0]
       trial: list[str] = []
       printed, width = _laid_out(line, spelling, sheet, where, trial, report_width=False)
       if width <= sheet.column_width:
           notes.extend(trial)
           return printed
       moved = _run_under(line, spelling, sheet, where, notes)
       if moved is not None:
           return moved
       cut = _cut(line, spelling, sheet, where, notes)
       if cut is not None:
           return cut
       notes.extend(trial)
       notes.append(f"{where}: the line is {TOO_WIDE}")
       return printed
   ```

   (`trial` holds the off-syllable reports of the uncut layout; they are used only when
   that layout is what prints.)

3. `_run_under(line, spelling, sheet, where, notes) -> tuple[Line, ...] | None` (spec 2.1).
   The trailing run is the chords after the words (marks with `index >= len(words)` that
   are not annotations, and `[*|]` marks with such an index, which print as bars) and the
   bars after the words (`|` characters of the lyric past `len(words)`). `None` when there
   is none. Build `without` with `dataclasses.replace`: the line with those marks removed
   and every `|` after the words replaced by a space. Removing them changes how an
   end-of-line cue's typed spaces are counted (they run from the last chord or bar before
   the cue, and that chord or bar is gone). Example: in `[A7] Lorem [D]ipsum, [*|] dolor
   [G]sit amet [E] |  [*x2]` the full line types 2 spaces before `x2`, and `without` would
   count 5. So take `cues = _end_cues(line)` from the full line and pass `cues=cues` to
   `_laid_out`; the cue then prints with the spaces the full line gave it. Lay `without`
   out with `report_width=False`, `cues=cues` and a scratch notes list. If its width is
   over the column: `None`. Else return its lines plus one chord-only line made with
   `chords_only_line(chordpro.Line(kind=chordpro.LineKind.CHORDS_ONLY, tokens=<the run's
   chord names and "|" in the order of their index; a chord before a bar at the same
   index>), spelling, sheet, where, notes)`, extend `notes` with the scratch notes, and
   append `f"{where}: chords after the last word moved under the line"`.
4. `_cut(line, spelling, sheet, where, notes) -> tuple[Line, ...] | None` (spec 2.2):
   - `whole`: the width that `_laid_out(line, spelling, sheet, where, scratch,
     report_width=False, has_room=True)` returns (the line laid out with every spread it
     calls for). A line with no chord line item has `whole` equal to its lyric line's
     width.
   - Candidates: `re.finditer(r" +", words)` whose start is greater than 0 (they are
     between two words because `words` has no trailing space).
   - For a gap `(start, end)`: `first = replace(line, lyric=words[:start], chords=<marks
     with index < start>)` (the lead-in stays); `rest = lyric[end:]` with the character at
     `capital_at(rest)` upper-cased when that index is not `None`;
     `second = replace(line, lyric=<that>, chords=<marks with index >= start, each with
     index max(index - end, 0)>, lead_in=None)`. A mark whose index is inside the gap gets
     index 0 of the second half, which is the word after the gap. The second half keeps
     the trailing run, the bars after the words and the end-of-line cues; their indexes
     all move by the same `end`, so a cue's typed spaces are the same as in the full line.
   - Lay each half out with `_laid_out(half, spelling, sheet, f"{where} (first half)",
     scratch_first, report_width=False)` and the same with `f"{where} (second half)"` and
     `scratch_second`. A candidate counts when both widths are at most
     `sheet.column_width`. Its rank is
     `cut_rank(left_width, right_width, whole, ends_punctuated(words[:start]))`. Keep each
     candidate's two printed-line tuples and two scratch lists with its rank.
   - Take the lowest rank; of equal ranks the earliest gap (iterate in order and replace
     only on a strictly lower rank). With none: `None`.
   - Return the first half's lines then the second half's, extend `notes` with the chosen
     candidate's two scratch lists (first half first), and append
     `f"{where}: cut in two for the column"`.

Worked check, `[A7] Lorem [D]ipsum, [*|] dolor [G]sit amet [E] |  [*x2]`. The lead-in is
`A7`. The lyric has 33 characters: `Lorem ipsum,`, two spaces (12 and 13), `dolor sit amet`
(14 to 27), then spaces at 28 and 29, `|` at 30 and spaces at 31 and 32. The marks are
`D` at 6, `[*|]` at 13, `G` at 20, `E` at 29 and `x2` at 33. The words are the first 28
characters. The trailing run is `E` and the bar. In `_run_under`, `_end_cues` gives `x2`
2 typed spaces (the bar ends at 31, the cue is at 33), so `without` prints it 2 spaces
after the words, not 5. In `_cut`, the one gap is `(12, 14)`. The first half is `Lorem
ipsum,` with `A7` as its lead-in and `D` at 6. The second half has the lyric `dolor sit
amet` plus 5 more characters, and `[*|]` at 0 (13 less 14, held at 0), `G` at 6, `E` at 15,
the bar at 16 and `x2` at 19. `x2` again types 2 spaces, and the lyric starts `Dolor`.

A half with no chords and no chord-line cue prints its lyric line alone: `_laid_out` already
does that for a line with no items and no lead-in.

Test cases (`tests/unit/test_compose_chordline_cut.py`). Build lines with
`tests.compose_helpers.song_of` and `compose.sections.sections`: copy the helper
`source_line(text)` of `tests/unit/test_compose_chordline.py` (it wraps `text` in one verse
and returns the line), and call the public `lyric_lines(line, spelling, sheet, where,
notes)`. Use `CHART_LARGE_PRINT` (column 288 pt) and long Lorem lines; assert on the
returned lines' texts (`tests.compose_helpers.text_of`) and on chord starts
(`tests.compose_helpers.chord_starts`):

- a line that fits at 14 pt returns two lines (chords, words) and no note;
- a line of about 300 pt at 14 pt with a comma near the middle: four lines (chords, words,
  chords, words); the first lyric line ends with the comma; the second starts with a
  capital; each chord of the source is in the half that holds its syllable and starts within
  800 millipoints of that syllable's start; the note `Verse 1, line 1: cut in two for the
  column`;
- no punctuation: cut at the gap whose halves are most nearly equal in width;
- a comma after the first word of a long line (under 35%): the cut is not after it;
- two gaps of equal rank: five words of eight digits each, no chords (`11111111 22222222
  ...`, about 330 pt at 14 pt). Digits have no capital and all have one width, so the cut
  after the second word and the cut after the third rank the same, and the earlier one,
  after the second word, wins. Do not use letters: a capital letter is wider than its
  small letter, which breaks the tie;
- a chord written in the gap (`lorem ipsum, [C] dolor`, where the two spaces around `[C]`
  make the gap): it is over the first word of the second half;
- a cue over a word and a `[*|]` bar: each in the half it sits over;
- a lead-in chord: at the start of the first half's chord line; the second half's lyric is
  not indented;
- a first half with no chords: three lines, the first a lyric line alone;
- a wide line with no chords at all: two lyric lines, the second capitalized, no chord line;
- an end-of-line cue (`[*x2]` after the words): the last run of the second half's lyric
  line, bold italic;
- words that fit, with a chord over one of them, and a trailing run that does not fit
  (`[G]Lorem ... amet [E] | [A] | [E] | [A]`): three lines; the third is the run, chords
  and bars one space apart; the note `chords after the last word moved under the line`; the
  lyric line is not cut;
- the same with an end-of-line cue after the last bar (`... [A]  [*x2]`, two typed
  spaces): the cue is on the lyric line, two spaces after the words (the spaces the full
  line gave it, not the larger count a line without the run would give);
- one very long word and one short word (no gap leaves two halves that fit): two lines
  as today and the note ending `wider than the column and is not cut`;
- an off-syllable report inside a half is named `Verse 1, line 1 (second half): ...`;
- on `CHART`, a line too wide at 12 pt returns two lines and the "not cut" note (today's
  behavior; the cut runs on a large print sheet only).

- [x] **Step 1:** Write the tests; run; they fail.
- [x] **Step 2:** Implement.
- [x] **Step 3:** Run the new file and the four existing ones; all pass. Lint, mypy,
  lint-imports.
- [x] **Step 4:** Commit `feat(compose): cut a line too wide for a large print column`.

> **As built (`02fe9cc`):** diverged — a small frozen dataclass `_Cut` holds the best candidate, and after review (`a27da6b`) the trailing run's items are a `_RunItem` named tuple; the tests were written after the code; reason: readability, behavior as the spec's section 2.

---

### Task 4: The command

**Files:** `src/songsheets/commands/build.py`,
`tests/unit/test_command_build_large_print.py` (new), and two existing tests that pin the
old refusal (see "Existing tests to change"). Must pass unchanged:
`tests/unit/test_command_build_names.py`, `tests/unit/test_cli.py`, the rest of
`tests/unit/test_command_build.py` and `test_command_build_write.py`,
`tests/integration/test_song_chart_skill.py` (it checks the skill text against the
command's options; if it fails because the help text of `--large-print` changed, report it
and do not edit the skill, which belongs to another lane).

Spec section 4. Read `build.py`'s `Request`, `check_options`, `_check_sheets_asked_for`,
`plan_sheets`, `_check_built_name` and `_add_arguments` first.

What to build:

- **Existing tests to change.** `tests/unit/test_command_build.py`, class
  `TestCheckOptions`: the parametrized row `Request(SONG, large_print=True, keys=("G",))`
  (id `large print`) expects the old refusal; change it to `Request(SONG, large_print=True,
  keys=("G",), lyrics=True)` with the message `--large-print: large print is for charts
  only; build the lyrics sheets in a run of their own`. `tests/unit/test_command_build_write.py`,
  `test_the_command_runs_and_refuses_large_print`: `cli.main(["build", SONG, "--key", "G",
  "--large-print"])` now writes a chart, so change the refused call to `["build", SONG,
  "--key", "G", "--lyrics", "--large-print"]` and the message it looks for to the
  charts-only one (rename the test `..._refuses_large_print_with_lyrics`). Its other
  test, `test_options_are_refused_before_the_songs_folder_is_read` (`build SONG
  --large-print`), still passes: the new message names `--large-print`.
- `check_options`: remove the "not built yet" refusal. With `request.large_print`: if
  `request.lyrics or request.congregation`, raise `CommandError("--large-print: large print
  is for charts only; build the lyrics sheets in a run of their own")`; else if neither
  `request.keys is not None` nor `request.numbers`, raise `CommandError("--large-print: give
  --key or --numbers")`. Put these before `_check_sheets_asked_for` so the large print
  message wins. Update the docstring's `Raises:`.
- `plan_sheets`: pass `large_print=request.large_print` to `keyed_chart` and
  `numbers_chart`. After `sheet_name(...)` returns `name`, when `request.large_print`:
  `name = _large_print_name(name)`, before `_check_built_name` runs on it.
- `_large_print_name(name: str) -> str`: `stem = name.removesuffix(".docx")`; if the stem
  ends with `)`: `stem[:-1] + ", large print)"`, else `stem + " (large print)"`; add
  `.docx` back. (`sheet_name` only makes names that end in `.docx`.)
- With `--as` and `--large-print`: `build.py` already imports `kind_from_name` and
  `CheckError`, and adds `_UNREADABLE_NAME` when `_unreadable(request.as_name)`. Keep that.
  When the name is readable (`kind_from_name(target.name)` does not raise) and its kind has
  `large_print` false, add the module constant `_REGULAR_NAME` to that sheet's notes:
  `sheets check will judge this name as a regular chart; a name like "Lorem - G (large
  print).docx" is judged as large print` (a fixed Lorem example, as `_UNREADABLE_NAME`
  has). A name that cannot be read gets only `_UNREADABLE_NAME`.
- `_add_arguments`: help `the chart in large print (14 pt), laid out again`.
- `COMMAND.description`: one sentence: `--large-print` builds the keyed or numbers chart at
  the large print sizes, named `(large print)`.

Test cases (`tests/unit/test_command_build_large_print.py`; use the `sample_songs` fixture
of `tests/build_tree.py` as the existing build tests do, and write under `tmp_path`):

- `check_options`: `Request(song, keys=("G",), large_print=True)` passes; with
  `numbers=True` passes; with `lyrics=True` too raises the "charts only" message; with only
  `lyrics=True` raises it; with nothing asked for raises `give --key or --numbers`.
- `_large_print_name`: `Lorem - G.docx` gives `Lorem - G (large print).docx`; `Lorem -
  #.docx` gives `Lorem - # (large print).docx`; `Lorem - G (blues, no bridge).docx` gives
  `Lorem - G (blues, no bridge, large print).docx`; `Lorem - G (no key change).docx` gives
  `Lorem - G (no key change, large print).docx`.
- `plan_sheets` with `keys=("G",), large_print=True`: one planned sheet whose target name
  ends `- G (large print).docx`; its document's lyric runs are 14 pt;
  `check.check_document(planned.document, check.kind_from_name(target.name))` returns no
  finding (if it returns one, report it: do not change `check.py`).
- `plan_sheets` with `keys=("G",)` and no `large_print`: the bytes equal
  `to_bytes(keyed_chart(song, ("G",)).document)` (unchanged regular chart).
- `_check_built_name` runs on the name with the note added (`files.name_problem` has no
  length limit, so no name is "too long"): monkeypatch `songsheets.commands.build.
  _check_built_name` with a recorder and assert it received `... (large print).docx`.
- `--as "Lorem - G.docx"` with `--large-print`: the planned notes hold the `sheets check
  will judge this name as a regular chart` note; `--as "Lorem - G (large print).docx"`
  does not; `--as "Lorem big.docx"` (a name `sheets check` cannot read) holds the
  `_UNREADABLE_NAME` note and not the new one.
- `cli.main(["build", <song>, "--key", "G", "--large-print", "--out", <folder>])` returns
  0 and writes `<start> - G (large print).docx` there; a second run reports the file as the
  same. `<folder>` is a new empty folder under `tmp_path` that you make first. Set the
  Songs folder variable and replace `songsheets.commands.build.Drawings` with
  `tests.build_tree.NoDrawings` by `monkeypatch`, as `test_command_build_write.py` does.

- [x] **Step 1:** Write the tests; run; they fail.
- [x] **Step 2:** Implement.
- [x] **Step 3:** Run the new file, the four existing unit files (`test_command_build.py`,
  `test_command_build_names.py`, `test_command_build_write.py`, `test_cli.py`) and
  `tests/integration/test_song_chart_skill.py`; lint, mypy, lint-imports.
- [x] **Step 4:** Commit `feat(build): build a chart in large print with --large-print`.

> **As built (`b921a81`):** matches plan.

---

### Task 5: The rendered checks

**Files:** `tests/integration/test_command_build_rendered.py` only. The existing tests in
it must pass unchanged.

Spec section 6, "Integration tests". Read the file whole first: `own_syllable_misses`,
`sample_chart`, `draw_document`, `LIBREOFFICE_BOUND`, `LIBREOFFICE_OVER_ALLOWANCE`,
`TestOwnSyllable`, `TestOwnSyllableInOnlyOffice`.

What to add:

- `sample_chart` gains `large_print: bool = False`, passed to the chart builders.
- `class TestLargePrintOwnSyllable` (LibreOffice, same `xdist_group` and fixtures as
  `TestOwnSyllable`), parametrized over the keyed and the numbers sample built with
  `large_print=True`: every miss is within `LIBREOFFICE_BOUND`, and the number of chords
  more than 800 millipoints off is no more than a pinned count,
  `LARGE_PRINT_OVER_ALLOWANCE = {<chart>: <n>}`. Measure the counts by running the test
  once with the assertion printing them, then pin exactly what was measured, with a comment
  giving the date and the worst miss. If any miss is over `LIBREOFFICE_BOUND`, do not raise
  the bound: stop and report the chord's line number and miss.
- A cut line. A module-level Lorem source `WIDE_LINE` with one section of three lines: one
  that fits at 14 pt, one about 300 pt wide at 14 pt with a comma near its middle and three
  chords, and one whose words fit and whose trailing run (`[E] | [A] | [E] | [A] | [E]`)
  does not. `own_syllable_misses` pairs one source line with one drawn row of the same
  letters; teach it to pair a source line with two drawn rows when the first row's letters
  are a proper prefix of the source line's letters and the two rows' letters joined equal
  them, comparing the first letter of the second row without its letter case. A source
  chord whose letter count is below the first row's letter count belongs to the first row;
  any other chord (one written in the gap too) belongs to the second row and is measured
  against its syllable there, counting letters from the start of that row. The moved run's row has no
  words: its chords are not measured against syllables (assert only that the row exists and
  holds the run's chords in order). The test builds through `compose.keyed_chart(song,
  ("G",), large_print=True)`, asserts the two notes (`cut in two for the column`, `chords
  after the last word moved under the line`), draws it, and holds every measured chord to
  `LIBREOFFICE_BOUND`.
- The command: with the `sample_songs` fixture, `main(["build", <song>, "--key", "G",
  "--large-print", "--out", <a new empty folder under tmp_path>])`, then
  `check_file(<written file>).findings == ()`, as `TestArrangedCharts` does. (No
  `count_pages` is passed, so the page count is not asked for and gives no finding.)
- `class TestLargePrintOwnSyllableInOnlyOffice`, marked `@pytest.mark.local`, as
  `TestOwnSyllableInOnlyOffice` is: both large print samples, every chord within 800
  millipoints.

- [x] **Step 1:** Add the tests.
- [x] **Step 2:** Run the file through the lock in the background with `timeout 1200`
  (`-m "not local"` for the first run, then `-m local` on its own). Pin the measured counts.
- [x] **Step 3:** Lint, mypy.
- [x] **Step 4:** Commit `test(build): check large print charts as drawn`.

> **As built (`06d747b`):** diverged — large print has its own drawn bounds: 1.2 pt in LibreOffice and 0.85 pt in OnlyOffice, each with a cap on the chords past 0.8 pt pinned to what was measured on 2026-12-27; the regular bound is untouched; reason: a renderer's error per space grows with the type size (decision L10 of the spec, which the user decided on 2026-12-27).

---

### Task 6: Documentation

**Files:** `README.md`, `docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md`,
`docs/superpowers/specs/2026-12-26-build-large-print-design.md`, this plan.

- [x] **Step 1: README.** The `sheets build` row: `--large-print` builds the keyed or
  numbers chart at 14 pt, laid out again from the source, a line too wide for the column
  cut in two, named `(large print)`; not with the lyrics options. The status line (the row
  that lists what is built): add large print charts from a song source. In the `sheets
  build` row, replace the sentence "`--large-print` is refused until large print is built."
  with the new description; search the README for other "not built" sentences about
  `--large-print` and correct them. Touch no other row.
- [x] **Step 2: Parent spec**, exactly the changes of this spec's section 8: read that
  section and make each change it lists (the section 11 table row: `Plan`
  `2026-12-26-build-large-print.md`, `State` `Built`), each new sentence dated with the day
  of the commit. Touch no other row or sentence.
- [x] **Step 3: Status lines.** This piece's spec gets the line
  ``**Status:** implemented <date> via `2026-12-26-build-large-print.md` ``, the form the
  finished specs in `Done/` use; `<date>` is the commit's date. This plan gets
  `**Status:** implemented <date>`.
- [x] **Step 4:** `uv run pre-commit run markdownlint-cli2 --files <the four files>`.
- [x] **Step 5:** Commit `docs(build): record large print charts in the README and specs`.

> **As built (`02287ee`):** diverged — the spec also gained decision L10 and its section 6 bullets state the bounds as built; the parent spec's rule 5 got a dated sentence pointing at L10; reason: the drawn measurements of task 5.

---

## Spec coverage

| Spec section | Task |
|---|---|
| 1 The chart: flag, note, ordinals | 2 |
| 2 Wide lines: the run, the cut | 3 |
| 3 What is shared (`cut.py`) | 1 |
| 4 The command | 4 |
| 6 Testing | 1 to 5 |
| 8 Parent spec changes | 6 |

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 2 | `dcffc12` | the tests were written after the code and not seen failing first; reason: implementer's order of work, behavior as planned. |
| 3 | `02fe9cc` | a small frozen dataclass `_Cut` holds the best candidate, and after review (`a27da6b`) the trailing run's items are a `_RunItem` named tuple; the tests were written after the code; reason: readability, behavior as the spec's section 2. |
| 5 | `06d747b` | large print has its own drawn bounds: 1.2 pt in LibreOffice and 0.85 pt in OnlyOffice, each with a cap on the chords past 0.8 pt pinned to what was measured on 2026-12-27; the regular bound is untouched; reason: a renderer's error per space grows with the type size (decision L10 of the spec, which the user decided on 2026-12-27). |
| 6 | `02287ee` | the spec also gained decision L10 and its section 6 bullets state the bounds as built; the parent spec's rule 5 got a dated sentence pointing at L10; reason: the drawn measurements of task 5. |

## Resume State

- Last completed task: Task 6: Documentation
- Commit SHA: 02287ee
- Checkboxes: 25/25 ticked
- Next task: none (plan complete)
- Known-failing tests / caveats: The whole suite was not run here (lane rule: only the changed test files, through the shared lock; CI runs the rest). Decision L10 (the drawn bound of a large print chart) was decided by the user on 2026-12-27. The branch review is done and draft pull request 23 is open against `main`.
