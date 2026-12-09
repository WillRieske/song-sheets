# Song Sheets Compose Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Spec:** `2026-11-21-song-sheet-tooling-design.md`

**Goal:** Build the `compose` module for single songs: from a song source, the numbers
chart, the keyed chart (in a new key, and a song that changes key), the slide lyrics sheet
and the congregation lyrics sheet, each as a `docx_io.Document` in the house format of the
rules document.

**Architecture:** `songsheets.compose` is a package and the new top layer of the import
rules. It reads a `chordpro.Song` and returns a `Built` (a `docx_io.Document` and the notes
the build reports); it never reads or writes a file. Its parts are small modules: `model`
(results and errors), `text` (runs and lines), `sections` (names, keys, `--skip`, same-section
groups), `roadmap` (road map tokens, slide order, congregation order), `header` (title,
authors, road map line, CCLI line), `chordline` (chords spelled, measured with `metrics`,
placed with `placement`), `chart` (numbers and keyed charts, the key-change layout) and
`lyrics` (the two lyrics sheets). The existing modules are used as they are.

**Tech Stack:** Python 3.12, `uv`, pytest (with xdist, hypothesis and testmon), ruff, mypy
(strict), import-linter, pre-commit. No new dependency.

## Global Constraints

- **Python 3.12** through `uv`. **No runtime dependencies**: `compose` imports only the
  standard library and the six existing modules (`profile`, `metrics`, `chords`, `chordpro`,
  `placement`, `docx_io`). It is a new top layer, above `chordpro | placement | docx_io`
  (Task 1). Nothing in the six existing modules changes.
- **Running tests.** This machine lets one heavy test run happen at a time, so every command
  that runs tests is written
  `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <test files> -q --no-testmon`
  (an unwrapped pytest command is blocked by a hook). Inside a task, run only that task's
  test files, never the whole suite; the whole suite runs once, in "After the last task".
  `--no-testmon` makes every listed test run, so a "PASS (N tests)" count is exact and a
  re-run never selects nothing. A wait on the machine-wide lock can be long, so run the
  command in the background when a tool call has a time limit. `--co`, `pre-commit`, ruff, mypy and `lint-imports`
  commands need no wrapper.
- **Widths are integers in millipoints** (thousandths of a point), as in `placement` and
  `metrics`. No floating-point number takes part in a width comparison (spec section 5,
  rule 2). Type sizes are points as `float` in half-point steps.
- **`compose` writes no file.** Every builder returns a `Built`; saving the bytes safely is
  the `files` piece's job (spec section 7.2), and the `sheets build` command joins the two.
- **No song words and no Scripture text** in any file of the repository: code, tests,
  fixtures, commit messages. Tests and fixtures use Lorem Ipsum only (spec section 7.1).
  The song-word hook (`.songwords-paths`, untracked) and the private-terms hook
  (`.private-terms`, untracked) run on every commit; a subagent that finds either file
  missing stops and reports NEEDS_CONTEXT, and does not guess or commit. The user's Songs
  folder is written `<Songs folder>` in this plan; no personal path or name appears in any
  tracked file.
- **The user's Songs folder is read-only.** This plan reads nothing in it. The four Lorem
  samples it compares with are the repository copies in `tests/fixtures`.
- **The CCLI license number** comes from the user environment variable
  `SONGSHEETS_CCLI_LICENSE` (`profile.ccli_license()`). Tests set it with
  `monkeypatch.setenv` to the Lorem value `00000`; no real number is written anywhere.
- **Notes quote no more than two words** of any line (spec section 7.1): a section or line
  is named by its label and line number (`Verse 1, line 3`), never by its words.
- **Unit test style** is the one in `~/.claude/development-methodology.md`: a docstring
  `When ..., <function> should ....` and a `Function under test:` line, one
  `class Test<FunctionName>:` per function under test, `# Arrange` / `# Act` / `# Assert`,
  value-only variants as one parametrized test.
- **Commits**: conventional commits, `git add` and `git commit` in separate commands, no
  attribution lines. American spelling everywhere.
- **Parallel plans.** Six other plans of the same wave (`files`, `render`, `importers`,
  `service`, `paragraphs`, the rule checker) may run at the same time in other worktrees.
  This plan edits two shared files, each in a step of its own (Task 1, Steps 6 and 7):
  `pyproject.toml` (one line of the import-linter layers) and
  `tests/fitness/test_pure_imports.py` (the set of layered modules, its docstring line, one
  parametrize row, and the name `test_an_unknown_module_raises` uses, which is `compose`
  on `main`). Sibling plans that add a module edit the same lines, so expect a merge
  conflict there; resolve it by keeping every sibling's module in the list, as "The wave-1
  import layers" (above "File Structure") says. `compose` has an entry of its own, directly
  above the `check | importers | notes | service` entry (the later combined-files work in
  `compose` imports `service`'s `ResolvedService`) and below the command entries
  (`songsheets.commands`, `songsheets.cli`). Its `TestAllowedInternal` row lists every
  module below it that is on the branch (`files`, `render`, `check`, `importers`, `notes`,
  `service` from sibling plans), and the `commands` and `cli` rows, when present, gain
  `"compose"`. This plan does not touch `profile.py`, `cli.py`, `README.md` or
  `.claude/gate.json`.

## Scope

In this plan (spec sections 4.1, 4.2's `compose` row, 5, D6, D9, D12, D24, D27, D28 and the
matching rows of section 12):

- The **numbers chart** and the **keyed chart** of one song, in one key or (D12) a song that
  changes key: old key in column one, the sections after `{key}` in column two after a
  column break, the `modulate to <key>` cue (on a numbers chart the distance instead,
  `modulate up a whole step`), the first label of column two level with the
  first label of column one; a straight-down layout for the same song when asked. `--key G`
  moves every `{key}` by the same distance; `--key G,A` needs a source with two keys.
- Chord placement on every chord line by `placement` (rules 1 to 3, 9 to 11): spreads,
  tightening, spaced hyphens (D24), lead-in chords, chords and bars after the last word one
  space apart (D28), fine spaces (rule 2, D9). Flats and sharps typeset by `chords` (D6 as
  amended: the numbers flat sign full size, from Segoe UI Symbol).
- Cues, annotations, chord-only lines, intro and instrumental notes with bold chords and
  section names (rules 2.5, 2.7), `Reading` sections (spec 4.1).
- The **slide lyrics sheet** (rules 3.1): road map order, blocks of four with the remainder
  rule, bold choruses, repeat markers, readings on one slide; and the **congregation lyrics
  sheet** (rules 3.2). Road map tokens resolved by the table, by the song's own labels, and
  with a message naming a folder chart that has the missing section.
- `--skip` by section name, with `Chorus#2` for a repeated label (D27); the dropped sections
  reported with their first two words.
- The header and CCLI line, with every missing part left out and named (D10).
- The four Lorem Ipsum samples rebuilt from one source (Task 8): both lyrics sheets run for
  run; the keyed and numbers charts line for line and with every chord within 2.5 pt of the
  sample by measured widths.

Out of this plan: combined chords and lyrics files (they need `service`), large print, cutting
a line wider than the column and moving chords that run past the column (`fit`, spec section
5 rule 6), writing files (`files`), rendering (`render`), file names, and the `sheets build`
command. `compose` reports a line wider than the column and leaves it whole.

## Dependencies on sibling pieces

This plan needs nothing from the other wave-1 plans and builds on `main` as it is. It offers
these interfaces to them; none is planned here beyond what `compose` itself needs:

| Sibling | What it uses from `compose` |
|---|---|
| `sheets build` (later) | `numbers_chart`, `keyed_chart`, `slide_lyrics`, `congregation_lyrics`, `section_names`, `Built.notes`, `ComposeError`; it saves `docx_io.to_bytes(built.document)` through `files` |
| `importers` | Gives `sheets build` the labels of the folder's charts as `FolderChart(name, labels)`, most recently saved first, for the lyrics sheets' road map message (spec 4.1, "A token that is not in the table", step 2). Until then the caller passes `()`. The `importers` plan defines no folder-chart reader: `sheets build` builds each `FolderChart` from the chart's file name and the section labels of `import_file(...).song`, so `importers` never imports `compose` (the two may share a layer entry, `"songsheets.compose \| songsheets.importers"`). `compose` reads what `importers` writes, including its two new forms: chords and bars after the last word as trailing spaces of the lyric (decision 2 here), and a bar over the words as the annotation `[*\|]` (open question 4) |
| Combined files (a later `compose` plan) | Builds the combined files from the `service` plan's `ResolvedService` (that plan's Task 5), so `compose` sits above `service` in the import layers and `service` imports nothing of `compose`. It uses `ccli_line(song, with_license=False)` for the combined files' CCLI lines and `keyed_chart(..., key_change_columns=False)` for a song that changes key in a combined file (D12) |
| `render` | Renders the charts this plan builds for the later rendered check (see "Later checks") |

## Decisions this plan makes where the spec is silent

Each is small and kept in one place, so a different answer from the user changes one function.

1. **An annotation inside the words** (`Lorem [*cresc.]ipsum`) is a cue on the chord line,
   placed like a chord at that letter, bold italic at the cue size. An annotation after the
   last word is a cue at the end of the lyric line (rules 2.5, item 4), after the spaces typed
   before it in the source, at least two. An annotation that is exactly `|` (`[*|]`, the
   `importers` plan's bar over the words) is not a cue: it prints as a bar at that letter,
   bold at the body size, like a bar after the last word (the user's answer of 2026-12-08,
   open question 4). (`chordline.lyric_lines`)
2. **A chord or bar after the last word** sits as many body spaces past the words as the
   source has characters between it and the last letter (rule 8's distance); a crowded one
   follows the chord before it by one space, which keeps a run typed one space apart together
   (D28). (`chordline.lyric_lines`)
3. **A chord on a space** in the source is moved to the start of the next word.
4. **A lyric line with no chord** prints no chord line, because an empty 12 pt line would
   break the rules document's check 5 (every empty line 7 pt).
5. **A `{comment}` outside any section** is an intro, instrumental or outro note (rules 2.7);
   one inside a section is a cue after the label when it is the section's first line, else a
   cue line of its own.
6. **The key-change cue on a numbers chart** names the distance, not a key letter, because
   a numbers chart is played in any key (the user's answer of 2026-12-08, open question 1).
   The distance d is the source's new key less its old key, in half steps, mod 12. When d
   is 1 the cue is `modulate up a half step`; when d is 2, the cue is the same with `whole`
   for `half`; 11 and 10 give the same two cues with `down` for `up`. Any other d gives `modulate up <d> half steps` when d is
   6 or less, else `modulate down <12 - d> half steps`. The keyed chart keeps
   `modulate to <key>`, naming the key it is written in. A later `{key}` naming the key
   already in force (d = 0) stops both charts with a `ComposeError` (`Chorus: {key: G} names
   the key already in force, so there is no key change`), since there is no key change to
   cue. (`chart._modulate_cue`, `chart._source_keys`)
7. **Two repeat markers in a row** on the slide sheet stack directly, one per line, with one
   spacer after the last.
8. **A `Reading` the road map does not name** stays, on the congregation sheet, after the
   section written just before it. Two `Reading` sections may hold different words without
   the "label the second one" stop, because each `R` takes the next reading.
9. **The key-change layout** always uses two columns when asked. Whether the chart then fits
   one page, and falling back to the straight-down layout when it does not (D12, "when it
   fits one page"), needs `render` and belongs to `sheets build` or `fit`.
10. **Paragraph spacing and default size** follow the rules document and the samples: charts
    and the slide sheet 0 pt after and single spacing; the congregation sheet 8 pt after and
    1.08 lines; default size 11 pt (the cue size) for charts and the congregation sheet, 12 pt
    for the slide sheet. The two default sizes and the congregation spacing are constants in
    `lyrics.py`, not new `profile` fields, to keep `profile.py` untouched by this wave.
11. **Words before the first section label** on a chart are printed where they are, with no
    label, and noted once in `Built.notes` (`words before the first section label, printed
    with no label`): the user wants every section of a new chart labeled (2026-12-08), so
    `sheets build` shows the note, and the rule checker reports the built chart. A chord-only
    line or a note there is not noted. Words outside any section after the first label are
    noted the same way, once per run, naming the place by position and never by the words
    (`words between Verse 1 and Chorus are printed with no label`; `words after Bridge are
    printed with no label`). (`chart._body`)
12. **An ordinal ending in a cue** (`1st`) stays on the line on a regular chart; large print
    superscripts it (the user's answer of 2026-12-08, rules 2.5 item 3). `text.cue_runs`
    takes `superscript_ordinals`, False everywhere in this plan; the large print plan passes
    True. (`text.cue_runs`)

## Open questions for the user

1. **The cue for a key change on a numbers chart.** *Answered 2026-12-08: the cue gives the
   distance, not a key letter (for example `modulate up a half step`); the
   keyed chart keeps `modulate to <key>`.* Folded into decision 6 and Task 6
   (`chart._modulate_cue`, `test_a_key_change_cue_names_the_distance`).
2. **The chart fixtures' road map.** *Answered 2026-12-08: the user's samples were always
   consistent (`V1-C-V2-C-V3-CC`, no bridge); the foundation build had edited the fixture
   copies to get past the song-word hook.* Commit 75b79b0 fixed the hook (it reads a quoted
   road map as structure) and commit 136aa1e put both chart fixtures' road map back to
   `V1-C-V2-C-V3-CC`. Folded into Task 8: the sample source has that road map, the slide
   sheet reports nothing, and the keyed chart matches its fixture in every line but the
   chord lines.
3. **The numbers fixture's chords.** *Answered 2026-12-08: same cause; commit 136aa1e made
   the numbers fixture agree with the keyed fixture, line for line.* Folded into Task 8
   (`TestNumbersChart`, which compares the numbers chart with its fixture as the keyed chart
   is compared).
4. **A bar line over the words.** *Answered 2026-12-08: keep the importer's `[*|]`;
   `compose` prints an annotation that is exactly `|` as a bar in the chord line, bold at the
   body size like a bar after the last word, not as a bold italic cue.* Folded into decision
   1 and Task 5 (`lyric_lines`, `test_a_bar_over_the_words_is_a_bar_not_a_cue`).
5. **Words before any section label.** *Answered 2026-12-08: the importer's fallback for a
   legacy chart is fine, but a new chart labels every section.* `compose` still builds a
   chart whose source has words outside any section, and says so in `Built.notes`
   (decision 11); the rule checker reports such a chart as a rule break.
6. **Ordinal endings in cues.** *Answered 2026-12-08: on the line in a regular chart (12 pt
   body), superscript in large print (14 pt body).* Decision 12; the chart fixtures, which
   predate the answer, are handled in Task 8.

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
| `src/songsheets/compose/__init__.py` | Package docstring; the public names (Task 8) | 1, 8 |
| `src/songsheets/compose/model.py` | `ComposeError`, `Built`, `FolderChart` | 1 |
| `src/songsheets/compose/text.py` | Runs and lines: merging, spacers, cues, widths, two-word quotes | 1 |
| `src/songsheets/compose/sections.py` | Section names, `--skip`, keys, words, same-section groups | 2 |
| `src/songsheets/compose/roadmap.py` | Road map tokens, the slide order, the congregation order | 3 |
| `src/songsheets/compose/header.py` | Page setup, title and authors, road map line, CCLI line, closing lines | 4 |
| `src/songsheets/compose/chordline.py` | Chord spelling, chord and lyric lines, chord-only lines, notes, cue lines | 5 |
| `src/songsheets/compose/chart.py` | `numbers_chart`, `keyed_chart`, the key-change layout | 6 |
| `src/songsheets/compose/lyrics.py` | `slide_lyrics`, `congregation_lyrics` | 7 |
| `tests/compose_helpers.py` | Test helpers: read a Lorem song, read a document back as text and chord positions | 2 |
| `tests/unit/test_compose_<module>.py` | One test file per module | 1 to 7 |
| `tests/unit/test_compose_samples.py` | The four Lorem samples rebuilt | 8 |
| `tests/fixtures/lorem_sample_source.cho` | The song source the samples are rebuilt from | 8 |
| `pyproject.toml` | **Shared.** `compose` added as an import layer of its own, below the command layers | 1 |
| `tests/fitness/test_pure_imports.py` | **Shared.** The layered-module set and one `allowed_internal` row | 1 |

How the parts fit:

```text
chordpro.Song
  -> sections  (names, --skip, keys, groups)      -> roadmap (slide and congregation order)
  -> chordline (chords.typeset, metrics widths, placement.layout_line -> docx_io lines)
  -> header    (title, authors, road map line, CCLI line)
  -> chart / lyrics -> Built(docx_io.Document, notes)
```

---

### Task 1: The `compose` package, its results, text helpers and import layer

Create the package with its result types and the small helpers every later module uses, and
make `compose` the top layer of the import rules.

**Files:**

- Create: `src/songsheets/compose/__init__.py`, `src/songsheets/compose/model.py`,
  `src/songsheets/compose/text.py`
- Test: `tests/unit/test_compose_text.py` (create)
- Modify (shared): `pyproject.toml` (the layers contract), `tests/fitness/test_pure_imports.py`

**Interfaces:**

- Consumes: `docx_io.Document`, `docx_io.Line(runs, break_size, break_bold=False,
  break_italic=False)`, `docx_io.Run(text, size, bold=False, italic=False,
  superscript=False, font="Arial")`; `metrics.text_width(text, size_pt, face, *,
  superscript=False) -> int`, `metrics.Face`; `profile.SheetProfile` (`spacer_pt`).
- Produces:
  - `class ComposeError(ValueError)`
  - `@dataclass(frozen=True) class Built: document: Document; notes: tuple[str, ...]`
  - `@dataclass(frozen=True) class FolderChart: name: str; labels: tuple[str, ...]`
  - `SYMBOL_FONT = "Segoe UI Symbol"`
  - `merge_runs(runs: Iterable[Run]) -> tuple[Run, ...]`
  - `line_of(runs, break_size, *, break_bold=False, break_italic=False) -> Line`
  - `spacer(sheet: SheetProfile) -> Line`; `is_blank(line: Line) -> bool`
  - `cue_runs(text: str, size: float, *, superscript_ordinals: bool = False) -> list[Run]`
  - `run_width(run: Run) -> int`
  - `first_words(text: str, count: int = 2) -> str`

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_compose_text.py`:

```python
"""Unit tests for :mod:`songsheets.compose.text`."""

import pytest

from songsheets.compose.text import (
    SYMBOL_FONT,
    cue_runs,
    first_words,
    is_blank,
    line_of,
    merge_runs,
    run_width,
    spacer,
)
from songsheets.docx_io import Line, Run
from songsheets.profile import CHART

FLAT_SIGN = chr(0x266D)


class TestMergeRuns:
    """Tests of :func:`songsheets.compose.text.merge_runs`."""

    def test_neighbors_of_one_format_are_joined(self) -> None:
        """When two neighboring runs share a format, merge_runs should join them.

        Function under test: :func:`songsheets.compose.text.merge_runs`
        """
        # Arrange
        runs = [Run("G", 12, bold=True), Run("   ", 12, bold=True), Run("C", 12, bold=True)]

        # Act
        merged = merge_runs(runs)

        # Assert
        assert merged == (Run("G   C", 12, bold=True),)

    def test_a_change_of_format_starts_a_new_run_and_empty_runs_go(self) -> None:
        """When formats differ or a run is empty, merge_runs should keep them apart or drop it.

        Function under test: :func:`songsheets.compose.text.merge_runs`
        """
        # Arrange
        runs = [
            Run("Am", 12, bold=True),
            Run("", 12, bold=True),
            Run("7", 12, bold=True, superscript=True),
            Run(" ", 6, bold=True),
        ]

        # Act
        merged = merge_runs(runs)

        # Assert
        assert merged == (
            Run("Am", 12, bold=True),
            Run("7", 12, bold=True, superscript=True),
            Run(" ", 6, bold=True),
        )


class TestLineOf:
    """Tests of :func:`songsheets.compose.text.line_of`."""

    def test_runs_are_merged_and_the_break_is_kept(self) -> None:
        """When a line is made, line_of should merge its runs and keep the break's format.

        Function under test: :func:`songsheets.compose.text.line_of`
        """
        # Arrange & Act
        line = line_of([Run("Lo", 12), Run("rem", 12)], 12, break_bold=True)

        # Assert
        assert line == Line((Run("Lorem", 12),), 12, True, False)


class TestSpacer:
    """Tests of :func:`songsheets.compose.text.spacer`."""

    def test_a_spacer_is_empty_with_a_regular_seven_point_break(self) -> None:
        """When a chart's spacer is made, spacer should give an empty line with a 7 pt break.

        Function under test: :func:`songsheets.compose.text.spacer`
        """
        # Arrange & Act
        line = spacer(CHART)

        # Assert
        assert line == Line((), 7)
        assert is_blank(line)


class TestCueRuns:
    """Tests of :func:`songsheets.compose.text.cue_runs`."""

    def test_an_ordinal_ending_is_on_the_line(self) -> None:
        """When a cue holds 1st, cue_runs should keep st on the line, as a regular chart has it.

        Function under test: :func:`songsheets.compose.text.cue_runs`
        """
        # Arrange & Act
        runs = cue_runs("intro: 1st linea x2", 11)

        # Assert
        assert runs == [Run("intro: 1st linea x2", 11, bold=True, italic=True)]

    def test_large_print_makes_an_ordinal_ending_superscript(self) -> None:
        """When asked for superscript ordinals, cue_runs should make st superscript bold italic.

        Function under test: :func:`songsheets.compose.text.cue_runs`
        """
        # Arrange & Act
        runs = cue_runs("intro: 1st linea x2", 11, superscript_ordinals=True)

        # Assert
        assert runs == [
            Run("intro: 1", 11, bold=True, italic=True),
            Run("st", 11, bold=True, italic=True, superscript=True),
            Run(" linea x2", 11, bold=True, italic=True),
        ]

    def test_a_cue_with_no_ordinal_is_one_run(self) -> None:
        """When a cue has no ordinal, cue_runs should give one bold italic run.

        Function under test: :func:`songsheets.compose.text.cue_runs`
        """
        # Arrange & Act
        runs = cue_runs("cresc.", 11)

        # Assert
        assert runs == [Run("cresc.", 11, bold=True, italic=True)]


class TestRunWidth:
    """Tests of :func:`songsheets.compose.text.run_width`."""

    @pytest.mark.parametrize(
        ("run", "expected"),
        [
            pytest.param(Run(" ", 12, bold=True), 3336, id="bold space at 12 pt"),
            pytest.param(Run("7", 12, bold=True, superscript=True), 4337, id="superscript 7"),
            pytest.param(Run(" ", 6, bold=True), 1668, id="fine space at 6 pt"),
        ],
    )
    def test_width(self, run: Run, expected: int) -> None:
        """When a run is measured, run_width should use its face, size and position.

        Function under test: :func:`songsheets.compose.text.run_width`
        """
        # Arrange & Act
        width = run_width(run)

        # Assert
        assert width == expected

    def test_the_flat_sign_is_measured_from_the_symbol_font(self) -> None:
        """When a run holds the flat sign, run_width should measure it, not fail.

        Function under test: :func:`songsheets.compose.text.run_width`
        """
        # Arrange
        run = Run(FLAT_SIGN, 12, bold=True, font=SYMBOL_FONT)

        # Act
        width = run_width(run)

        # Assert
        assert width > 0


class TestFirstWords:
    """Tests of :func:`songsheets.compose.text.first_words`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("Lorem ipsum dolor sit", "Lorem ipsum ..."),
            ("Lorem ipsum", "Lorem ipsum"),
            ("", ""),
        ],
    )
    def test_first_two_words(self, text: str, expected: str) -> None:
        """When text is quoted in a note, first_words should keep two words at most.

        Function under test: :func:`songsheets.compose.text.first_words`
        """
        # Arrange & Act
        quoted = first_words(text)

        # Assert
        assert quoted == expected
```

- [x] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_text.py -q --no-testmon`
Expected: FAIL with `ModuleNotFoundError: No module named 'songsheets.compose'`.

- [x] **Step 3: Write the package and its two modules**

Create `src/songsheets/compose/__init__.py` (Task 8 adds the public names):

```python
"""Build house-format Word sheets from a song source (spec section 4.2, ``compose``)."""
```

Create `src/songsheets/compose/model.py`:

```python
"""What every builder in :mod:`songsheets.compose` returns, takes and raises."""

from dataclasses import dataclass

from songsheets.docx_io import Document


class ComposeError(ValueError):
    """A song source that cannot be built as the sheet asked for; the message says why."""


@dataclass(frozen=True)
class Built:
    """A built sheet and what the build has to tell the user.

    ``notes`` holds one line per thing left out, guessed, dropped or not placed within the
    allowance (spec decision D10, D27 and section 5 rule 3). A note quotes no more than the
    first two words of any line (spec section 7.1).
    """

    document: Document
    notes: tuple[str, ...]


@dataclass(frozen=True)
class FolderChart:
    """The section labels of one chord chart in the song's folder, read by the caller.

    The lyrics sheets use these to say where a road map token's section can be found when the
    song source lacks it (spec section 4.1, "A token that is not in the table", step 2).
    ``name`` is the chart's file name. The caller lists the charts most recently saved first.
    """

    name: str
    labels: tuple[str, ...]
```

Create `src/songsheets/compose/text.py`:

```python
"""Small helpers that turn text into the runs and lines of a house sheet."""

import re
from collections.abc import Iterable
from dataclasses import replace

from songsheets.docx_io import Line, Run
from songsheets.metrics import Face, text_width
from songsheets.profile import SheetProfile

SYMBOL_FONT = "Segoe UI Symbol"
"""The font of the numbers chart's flat sign (rules document 1.3, item 1)."""

_ORDINAL = re.compile(r"(?<=\d)(?:st|nd|rd|th)\b")
_FACES = {
    (False, False): Face.REGULAR,
    (True, False): Face.BOLD,
    (False, True): Face.ITALIC,
    (True, True): Face.BOLD_ITALIC,
}


def merge_runs(runs: Iterable[Run]) -> tuple[Run, ...]:
    """Join neighboring runs that share one format, and drop runs with no text."""
    merged: list[Run] = []
    for run in runs:
        if not run.text:
            continue
        if merged and _format(merged[-1]) == _format(run):
            merged[-1] = replace(merged[-1], text=merged[-1].text + run.text)
        else:
            merged.append(run)
    return tuple(merged)


def _format(run: Run) -> tuple[float, bool, bool, bool, str]:
    """Return everything about a run but its text."""
    return (run.size, run.bold, run.italic, run.superscript, run.font)


def line_of(
    runs: Iterable[Run], break_size: float, *, break_bold: bool = False, break_italic: bool = False
) -> Line:
    """Return a line of the merged ``runs`` ended by a break of the given format."""
    return Line(merge_runs(runs), break_size, break_bold, break_italic)


def spacer(sheet: SheetProfile) -> Line:
    """Return a spacer line: empty, its break regular at the sheet's spacer size (rules 1.4)."""
    return Line((), sheet.spacer_pt)


def is_blank(line: Line) -> bool:
    """Whether a line has no text, as a spacer has."""
    return not "".join(run.text for run in line.runs)


def cue_runs(text: str, size: float, *, superscript_ordinals: bool = False) -> list[Run]:
    """Return a cue in bold italic at ``size`` (rules 2.5).

    An ordinal ending (the ``st`` of ``1st``) stays on the line, as a regular chart has it
    (the user's answer of 2026-12-08). Large print superscripts it: a large print chart
    passes ``superscript_ordinals=True``, and ``1st`` then gives ``1`` and a superscript
    ``st``. No wave-1 caller builds large print, so every caller here leaves it False.
    """
    if not superscript_ordinals:
        return [Run(text, size, bold=True, italic=True)] if text else []
    runs: list[Run] = []
    position = 0
    for found in _ORDINAL.finditer(text):
        runs.append(Run(text[position : found.start()], size, bold=True, italic=True))
        runs.append(Run(found.group(0), size, bold=True, italic=True, superscript=True))
        position = found.end()
    runs.append(Run(text[position:], size, bold=True, italic=True))
    return [run for run in runs if run.text]


def run_width(run: Run) -> int:
    """Return a run's width in millipoints, measured in its own face, size and position.

    A character Arial lacks (the flat sign) is measured from Segoe UI Symbol by ``metrics``.

    Raises:
        UnknownCharacterError: a character is in neither font.

    """
    face = _FACES[(run.bold, run.italic)]
    return text_width(run.text, run.size, face, superscript=run.superscript)


def first_words(text: str, count: int = 2) -> str:
    """Return the first ``count`` words of ``text``, with `` ...`` when it has more."""
    words = text.split()
    return " ".join(words[:count]) + (" ..." if len(words) > count else "")
```

- [x] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_text.py -q --no-testmon`
Expected: PASS (14 tests).

- [x] **Step 5: See the fitness test fail on the new package**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness/test_pure_imports.py -q --no-testmon`
Expected: FAIL in `test_every_source_file_is_the_init_or_belongs_to_a_module`, listing
`compose\__init__.py`, `compose\model.py` and `compose\text.py`: no import layer names them yet.

- [x] **Step 6: Add `compose` as an import layer of its own (shared file)**

In `pyproject.toml`, in the contract named "The pure modules form layers and never import
upward", add `"songsheets.compose",` as an entry of its own, directly below
`"songsheets.commands",` if a sibling added it, and above every other entry (above the
`check | importers | notes | service` entry, or the part of it on the branch, and above the
`chordpro` entry). This list is also edited by sibling plans that add a module; on a merge
conflict keep every module, as "The wave-1 import layers" (above "File Structure") says. On
`main` it reads:

```toml
layers = [
    "songsheets.compose",
    "songsheets.chordpro | songsheets.placement | songsheets.docx_io",
    "songsheets.chords",
    "songsheets.metrics",
    "songsheets.profile",
]
```

- [x] **Step 7: Name `compose` in the fitness tests (shared file)**

Three edits in `tests/fitness/test_pure_imports.py`. Sibling plans edit the first two; on a
conflict keep every module and every row.

1. In `TestLoadRules.test_the_real_rules_are_the_six_modules_and_the_placement_pair`, change
   the docstring's first line to
   `"""When the real pyproject.toml is read, LAYERS should hold every module.` (the wording the
   every wave-1 plan uses; leave the test's name as it is), and replace the
   one-line `assert names == {"profile", ..., "docx_io"}` with (keeping any name a sibling
   added, in the canonical order of "The wave-1 import layers", where `"compose"` comes after
   `"service"` and before `"commands"`):

   ```python
           assert names == {
               "profile",
               "metrics",
               "chords",
               "chordpro",
               "placement",
               "docx_io",
               "compose",
           }
   ```

2. In `TestAllowedInternal.test_each_module_may_import_the_lower_layers`, add this row after
   the `docx_io` row (after the `service` row and before the `commands` row, if those are
   there). With sibling modules below `compose` on the branch, add their names to the set
   too, in the canonical order: `files`, `render`, `check`, `importers`, `notes`, `service`.
   If the `commands` and `cli` rows are there, add `"compose"` to each, after `"service"`.
   Write a changed row on one line, then run
   `uv run ruff format tests/fitness/test_pure_imports.py`:

   ```python
               ("compose", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io"}),
   ```

3. `TestAllowedInternal.test_an_unknown_module_raises` asks for `"compose"` as a name that is
   not in `LAYERS`; once `compose` is a layer it no longer raises and the test fails. Change
   its two uses of `"compose"` to a name no plan adds:

   ```python
           with pytest.raises(KeyError, match="no_such_module"):
               allowed_internal("no_such_module")
   ```

- [x] **Step 8: Run the fitness tests and the import contracts**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness/test_pure_imports.py -q --no-testmon`
Expected: PASS.

Run: `uv run lint-imports`
Expected: `Contracts: 2 kept, 0 broken.`

- [x] **Step 9: Lint and type-check**

Run: `uv run ruff format --check . && uv run ruff check . && uv run mypy`
Expected: no findings.

- [x] **Step 10: Commit**

```bash
git add src/songsheets/compose/__init__.py src/songsheets/compose/model.py src/songsheets/compose/text.py tests/unit/test_compose_text.py pyproject.toml tests/fitness/test_pure_imports.py
```

```bash
git commit -m "feat(compose): add the compose package, its results and text helpers"
```

> **As built (`2e3a6b2`):** diverged — `text.py` gains `present` (a blank directive value counts as missing) and `check_text` (refuses a character a Word file cannot hold, naming the place and the code point, never the words); the shared `lorem_license` fixture moves from `tests/compose_helpers.py` to `tests/unit/conftest.py`; reason: deep review part A Minor 1, 11, 12 and part B Important 4, fixed in `c017f93` and `4500d1d`.

---

### Task 2: Sections: names, `--skip`, keys and same-section groups

Spec section 4.1 (a section written twice for a key change is one section), 4.3 and D27
(`Chorus#2`). Two sections are the same when they have the same label and the same words,
chords, capitals and punctuation ignored.

**Files:**

- Create: `src/songsheets/compose/sections.py`, `tests/compose_helpers.py`
- Test: `tests/unit/test_compose_sections.py` (create)

**Interfaces:**

- Consumes: `chordpro.Song`, `Section(kind, label, lines, key)`, `Line`, `LineKind`,
  `SectionKind`, `chordpro.read`; Task 1's `ComposeError`, `first_words`, `merge_runs`,
  `run_width`.
- Produces:
  - `sections(song) -> tuple[Section, ...]`
  - `section_names(song) -> tuple[str, ...]` (`Chorus`, then `Chorus#2`)
  - `skipped_sections(song, skip: tuple[str, ...]) -> frozenset[int]` (positions in
    `sections(song)`; raises `ComposeError`)
  - `dropped_notes(song, skipped) -> list[str]` (`dropped Bridge: Excepteur sint ...`)
  - `lyric_words(line) -> str`; `word_lines(section) -> tuple[str, ...]`;
    `words_key(section) -> str`
  - `groups(song) -> tuple[int, ...]` (each section's first same section);
    `removed_groups(song, skipped) -> frozenset[int]`
  - `check_repeated_labels(song, skipped) -> None` (raises `ComposeError`)
  - `section_keys(song) -> tuple[str | None, ...]`; `has_chords(song) -> bool`
  - Test helpers in `tests/compose_helpers.py`: `song_of(*lines) -> Song`,
    `all_lines(document)`, `text_of(line)`, `texts(document)`, `with_format(document)`,
    `chord_starts(line) -> list[tuple[str, int]]`; `LICENSE = "00000"` and the pytest
    fixture `lorem_license`, which sets `SONGSHEETS_CCLI_LICENSE` to it (Tasks 4, 6, 7 and
    8 use it through `pytestmark = pytest.mark.usefixtures("lorem_license")`)

- [x] **Step 1: Write the test helpers**

Create `tests/compose_helpers.py`:

```python
"""Helpers for the compose tests: read built documents back as text and positions."""

from __future__ import annotations

from dataclasses import replace

import pytest

from songsheets.chordpro import Song, read
from songsheets.compose.text import merge_runs, run_width
from songsheets.docx_io import Document, Line
from songsheets.profile import CCLI_LICENSE_ENV

__all__ = [
    "LICENSE",
    "all_lines",
    "chord_starts",
    "lorem_license",
    "song_of",
    "text_of",
    "texts",
    "with_format",
]

LICENSE = "00000"
"""The Lorem CCLI license number the compose tests set; no real number is written anywhere."""


@pytest.fixture
def lorem_license(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the CCLI license variable to :data:`LICENSE` for one test."""
    monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)


def song_of(*lines: str) -> Song:
    """Read a Lorem song source given as lines of ChordPro text."""
    return read("\n".join(lines) + "\n")


def all_lines(document: Document) -> list[Line]:
    """Return every line of every paragraph, in order."""
    return [line for paragraph in document.paragraphs for line in paragraph.lines]


def text_of(line: Line) -> str:
    """Return a line's text."""
    return "".join(run.text for run in line.runs)


def texts(document: Document) -> list[str]:
    """Return the text of every line of a document."""
    return [text_of(line) for line in all_lines(document)]


def with_format(document: Document) -> list[tuple[object, ...]]:
    """Return every line as its merged runs' text and format, then its break's format."""
    return [
        (
            tuple(
                (run.text, run.size, run.bold, run.italic, run.superscript, run.font)
                for run in merge_runs(line.runs)
            ),
            line.break_size,
            line.break_bold,
            line.break_italic,
        )
        for line in all_lines(document)
    ]


def chord_starts(line: Line) -> list[tuple[str, int]]:
    """Return each chord, bar or cue on a chord line with where it starts, in millipoints.

    A chord's pieces (superscripts, small words) stay one item; a space of any size ends one.
    """
    items: list[tuple[str, int]] = []
    x = 0
    current: list[str] | None = None
    for run in line.runs:
        for character in run.text:
            if character == " " and not run.superscript:
                current = None
            elif current is None:
                items.append((character, x))
                current = [character]
            else:
                current.append(character)
                items[-1] = ("".join(current), items[-1][1])
            x += run_width(replace(run, text=character))
    return items
```

- [x] **Step 2: Write the failing tests**

Create `tests/unit/test_compose_sections.py`:

```python
"""Unit tests for :mod:`songsheets.compose.sections` (spec 4.1, 4.3, D27)."""

import pytest

from songsheets.compose.model import ComposeError
from songsheets.compose.sections import (
    check_repeated_labels,
    dropped_notes,
    groups,
    has_chords,
    lyric_words,
    removed_groups,
    section_keys,
    section_names,
    skipped_sections,
    words_key,
)
from songsheets.compose.sections import sections as sections_of
from tests.compose_helpers import song_of

KEY_CHANGE = song_of(
    "{title: Lorem}",
    "{key: G}",
    "{start_of_verse: Verse 1}",
    "[G]Lorem ipsum [C]dolor",
    "{end_of_verse}",
    "{start_of_chorus}",
    "[C]Dolor sit [D]amet",
    "{end_of_chorus}",
    "{start_of_bridge}",
    "[Em]Excepteur sint",
    "{end_of_bridge}",
    "{key: A}",
    "{start_of_chorus}",
    "[D]Dolor, sit [E]Amet!",
    "{end_of_chorus}",
)
"""Verse 1, Chorus, Bridge, then Chorus again in A with the same words."""


class TestSectionNames:
    """Tests of :func:`songsheets.compose.sections.section_names`."""

    def test_a_repeated_label_is_counted(self) -> None:
        """When a label comes twice, section_names should name the second Chorus#2.

        Function under test: :func:`songsheets.compose.sections.section_names`
        """
        # Arrange & Act
        names = section_names(KEY_CHANGE)

        # Assert
        assert names == ("Verse 1", "Chorus", "Bridge", "Chorus#2")


class TestSkippedSections:
    """Tests of :func:`songsheets.compose.sections.skipped_sections`."""

    @pytest.mark.parametrize(
        ("skip", "expected"),
        [
            pytest.param(("Chorus",), {1}, id="a bare name is the first"),
            pytest.param(("Chorus", "Chorus#2"), {1, 3}, id="both copies"),
            pytest.param(("Bridge",), {2}, id="bridge"),
            pytest.param((), set(), id="nothing"),
        ],
    )
    def test_names_choose_positions(self, skip: tuple[str, ...], expected: set[int]) -> None:
        """When sections are named, skipped_sections should give their positions.

        Function under test: :func:`songsheets.compose.sections.skipped_sections`
        """
        # Arrange & Act
        found = skipped_sections(KEY_CHANGE, skip)

        # Assert
        assert found == expected

    @pytest.mark.parametrize("name", ["bridge", "Tag", "Chorus#3"])
    def test_a_name_that_matches_nothing_lists_the_sections(self, name: str) -> None:
        """When a name matches no section, skipped_sections should name it and list them all.

        Function under test: :func:`songsheets.compose.sections.skipped_sections`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="Verse 1, Chorus, Bridge, Chorus#2") as caught:
            skipped_sections(KEY_CHANGE, (name,))
        assert f"--skip {name}" in str(caught.value)

    def test_skipping_every_section_leaves_nothing_to_build(self) -> None:
        """When every section is named, skipped_sections should refuse.

        Function under test: :func:`songsheets.compose.sections.skipped_sections`
        """
        # Arrange
        every = ("Verse 1", "Chorus", "Bridge", "Chorus#2")

        # Act & Assert
        with pytest.raises(ComposeError, match="nothing left to build"):
            skipped_sections(KEY_CHANGE, every)


class TestDroppedNotes:
    """Tests of :func:`songsheets.compose.sections.dropped_notes`."""

    def test_each_dropped_section_is_named_with_two_words(self) -> None:
        """When sections are dropped, dropped_notes should name each with its first two words.

        Function under test: :func:`songsheets.compose.sections.dropped_notes`
        """
        # Arrange & Act
        notes = dropped_notes(KEY_CHANGE, frozenset({2, 3}))

        # Assert
        assert notes == ["dropped Bridge: Excepteur sint", "dropped Chorus#2: Dolor, sit ..."]


class TestLyricWords:
    """Tests of :func:`songsheets.compose.sections.lyric_words`."""

    def test_bars_and_extra_spaces_go(self) -> None:
        """When a lyric holds bars and runs of spaces, lyric_words should keep single words.

        Function under test: :func:`songsheets.compose.sections.lyric_words`
        """
        # Arrange
        line = sections_of(
            song_of("{start_of_verse: V}", "[G]Lorem  ipsum [A] | [D]", "{end_of_verse}")
        )[0].lines[0]

        # Act
        words = lyric_words(line)

        # Assert
        assert words == "Lorem ipsum"


class TestWordsKey:
    """Tests of :func:`songsheets.compose.sections.words_key`."""

    def test_chords_capitals_and_punctuation_are_ignored(self) -> None:
        """When two choruses differ only in chords, capitals and commas, words_key should match.

        Function under test: :func:`songsheets.compose.sections.words_key`
        """
        # Arrange
        found = sections_of(KEY_CHANGE)

        # Act & Assert
        assert words_key(found[1]) == words_key(found[3]) == "dolor sit amet"


class TestGroups:
    """Tests of :func:`songsheets.compose.sections.groups`."""

    def test_a_chorus_written_again_in_a_new_key_is_one_section(self) -> None:
        """When the chorus is written twice with the same words, groups should join them.

        Function under test: :func:`songsheets.compose.sections.groups`
        """
        # Arrange & Act
        found = groups(KEY_CHANGE)

        # Assert
        assert found == (0, 1, 2, 1)


class TestRemovedGroups:
    """Tests of :func:`songsheets.compose.sections.removed_groups`."""

    @pytest.mark.parametrize(
        ("skipped", "expected"),
        [
            pytest.param({1}, set(), id="one copy skipped: the chorus stays"),
            pytest.param({1, 3}, {1}, id="both copies skipped: the chorus goes"),
            pytest.param({2}, {2}, id="the bridge"),
        ],
    )
    def test_a_group_goes_only_when_every_copy_is_skipped(
        self, skipped: set[int], expected: set[int]
    ) -> None:
        """When copies are skipped, removed_groups should remove a group only when all are.

        Function under test: :func:`songsheets.compose.sections.removed_groups`
        """
        # Arrange & Act
        found = removed_groups(KEY_CHANGE, frozenset(skipped))

        # Assert
        assert found == expected


DIFFERENT_CHORUSES = song_of(
    "{start_of_chorus}",
    "Dolor sit amet",
    "{end_of_chorus}",
    "{start_of_chorus}",
    "Dolor sit lorem",
    "{end_of_chorus}",
)
"""Two sections labeled Chorus whose words differ."""


class TestCheckRepeatedLabels:
    """Tests of :func:`songsheets.compose.sections.check_repeated_labels`."""

    def test_one_label_with_different_words_is_refused(self) -> None:
        """When two choruses differ in words, check_repeated_labels should ask for Chorus 2.

        Function under test: :func:`songsheets.compose.sections.check_repeated_labels`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="label the second one Chorus 2"):
            check_repeated_labels(DIFFERENT_CHORUSES, frozenset())

    def test_skipping_one_of_them_ends_the_conflict(self) -> None:
        """When one of the two is skipped, check_repeated_labels should accept the song.

        Function under test: :func:`songsheets.compose.sections.check_repeated_labels`
        """
        # Arrange & Act & Assert
        check_repeated_labels(DIFFERENT_CHORUSES, frozenset({1}))

    def test_the_same_words_are_accepted(self) -> None:
        """When the copies have the same words, check_repeated_labels should accept them.

        Function under test: :func:`songsheets.compose.sections.check_repeated_labels`
        """
        # Arrange & Act & Assert
        check_repeated_labels(KEY_CHANGE, frozenset())


class TestSectionKeys:
    """Tests of :func:`songsheets.compose.sections.section_keys`."""

    def test_a_key_change_holds_until_the_end(self) -> None:
        """When the key changes before a section, section_keys should give it the new key.

        Function under test: :func:`songsheets.compose.sections.section_keys`
        """
        # Arrange & Act
        keys = section_keys(KEY_CHANGE)

        # Assert
        assert keys == ("G", "G", "G", "A")


class TestHasChords:
    """Tests of :func:`songsheets.compose.sections.has_chords`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param("[G]Lorem ipsum", True, id="a chord over words"),
            pytest.param("[G] Lorem ipsum", True, id="a lead-in chord"),
            pytest.param("[G] [C] | [D]", True, id="a chord-only line"),
            pytest.param("Lorem [*cresc.]ipsum", False, id="an annotation only"),
            pytest.param("Lorem ipsum", False, id="words only"),
        ],
    )
    def test_chords_are_found(self, text: str, expected: bool) -> None:
        """When a section holds a line, has_chords should say whether it carries a chord.

        Function under test: :func:`songsheets.compose.sections.has_chords`
        """
        # Arrange
        song = song_of("{start_of_verse: Verse 1}", text, "{end_of_verse}")

        # Act & Assert
        assert has_chords(song) is expected
```

- [x] **Step 3: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_sections.py -q --no-testmon`
Expected: FAIL with `ModuleNotFoundError: No module named 'songsheets.compose.sections'`.

- [x] **Step 4: Write `sections.py`**

Create `src/songsheets/compose/sections.py`:

```python
"""Sections of a song source: their names, keys and words, and which ones a build drops."""

import re

from songsheets.chordpro import Line, LineKind, Section, SectionKind, Song
from songsheets.compose.model import ComposeError
from songsheets.compose.text import first_words

_PUNCTUATION = re.compile(r"[^\w\s]")


def sections(song: Song) -> tuple[Section, ...]:
    """Return the song's sections in the order written."""
    return tuple(item for item in song.body if isinstance(item, Section))


def section_names(song: Song) -> tuple[str, ...]:
    """Return each section's name for ``--skip`` (spec decision D27).

    A name is the label as written; a label that comes again is named with a count by
    position, so the second ``Chorus`` is ``Chorus#2``.
    """
    seen: dict[str, int] = {}
    names: list[str] = []
    for section in sections(song):
        count = seen.get(section.label, 0) + 1
        seen[section.label] = count
        names.append(section.label if count == 1 else f"{section.label}#{count}")
    return tuple(names)


def skipped_sections(song: Song, skip: tuple[str, ...]) -> frozenset[int]:
    """Return the positions, in :func:`sections`, of the sections ``skip`` names.

    Names match in full, capital letters included (``bridge`` is not ``Bridge``).

    Raises:
        ComposeError: a name matches no section (the message lists the song's section
            names), or every section is named.

    """
    names = section_names(song)
    positions = {name: index for index, name in enumerate(names)}
    chosen: set[int] = set()
    for name in skip:
        if name not in positions:
            raise ComposeError(
                f"--skip {name}: the song has no section of that name; "
                f"its sections are {', '.join(names)}"
            )
        chosen.add(positions[name])
    if names and len(chosen) == len(names):
        raise ComposeError("--skip names every section: nothing left to build")
    return frozenset(chosen)


def dropped_notes(song: Song, skipped: frozenset[int]) -> list[str]:
    """Return one note per dropped section: its name and its first two words (D27)."""
    names = section_names(song)
    found = sections(song)
    return [
        f"dropped {names[index]}: {first_words(' '.join(word_lines(found[index])))}"
        for index in sorted(skipped)
    ]


def lyric_words(line: Line) -> str:
    """Return a lyric line's words with single spaces, without bar lines."""
    return " ".join(word for word in line.lyric.split() if word != "|")


def word_lines(section: Section) -> tuple[str, ...]:
    """Return the words of each lyric line of a section that has any."""
    found = (lyric_words(line) for line in section.lines if line.kind is LineKind.LYRIC)
    return tuple(words for words in found if words)


def words_key(section: Section) -> str:
    """Return a section's words with capitals and punctuation ignored, for comparing."""
    text = " ".join(word_lines(section))
    return " ".join(_PUNCTUATION.sub("", text).casefold().split())


def groups(song: Song) -> tuple[int, ...]:
    """Return, for each section, the position of the first section that is the same.

    Two sections are the same when they have the same label and the same words, chords,
    capitals and punctuation ignored (spec section 4.1: a chorus written out again in a new
    key is one section).
    """
    found = sections(song)
    keys = [words_key(section) for section in found]
    result: list[int] = []
    for index, section in enumerate(found):
        result.append(
            next(
                first
                for first in range(index + 1)
                if found[first].label == section.label and keys[first] == keys[index]
            )
        )
    return tuple(result)


def removed_groups(song: Song, skipped: frozenset[int]) -> frozenset[int]:
    """Return the groups every copy of which is skipped: only these leave the lyrics sheets."""
    group_of = groups(song)
    members: dict[int, set[int]] = {}
    for index, group in enumerate(group_of):
        members.setdefault(group, set()).add(index)
    return frozenset(group for group, indexes in members.items() if indexes <= skipped)


def check_repeated_labels(song: Song, skipped: frozenset[int]) -> None:
    """Refuse two kept sections with one label and different words (spec section 4.1).

    Readings are left out: each ``R`` takes the next ``Reading``, so they may differ.

    Raises:
        ComposeError: naming the label and saying to number the second one.

    """
    found = sections(song)
    first: dict[str, int] = {}
    for index, section in enumerate(found):
        if index in skipped or section.kind is SectionKind.READING:
            continue
        earlier = first.setdefault(section.label, index)
        if earlier != index and words_key(found[earlier]) != words_key(section):
            raise ComposeError(
                f"two sections are labeled {section.label} and their words differ: label "
                f"the second one {section.label} 2 and name it so in the road map"
            )


def section_keys(song: Song) -> tuple[str | None, ...]:
    """Return the key each section is in: the song's key, changed by each ``{key}``."""
    key = song.key
    result: list[str | None] = []
    for section in sections(song):
        if section.key is not None:
            key = section.key
        result.append(key)
    return tuple(result)


def has_chords(song: Song) -> bool:
    """Whether any line of the song carries a chord (annotations do not count)."""
    lines = [
        line
        for item in song.body
        for line in (item.lines if isinstance(item, Section) else (item,))
    ]
    return any(
        line.lead_in is not None
        or any(not mark.annotation for mark in line.chords)
        or any(token != "|" and not token.startswith("*") for token in line.tokens)
        for line in lines
    )
```

- [x] **Step 5: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_sections.py -q --no-testmon`
Expected: PASS (25 tests).

- [x] **Step 6: Lint and type-check**

Run: `uv run ruff format --check . && uv run ruff check . && uv run lint-imports && uv run mypy`
Expected: no findings.

- [x] **Step 7: Commit**

```bash
git add src/songsheets/compose/sections.py tests/compose_helpers.py tests/unit/test_compose_sections.py
```

```bash
git commit -m "feat(compose): name, skip, key and group a song's sections"
```

> **As built (`1fe5c46`):** diverged — `section_names` refuses a counted name two sections would share; `skipped_sections` says "the song has no sections" and refuses a name given twice; `dropped_notes` names a section with no words alone; `words_key` turns punctuation into a space; `check_repeated_labels` compares labels with `casefold`; reason: deep review part A Minor 3, 6, 7 and 8, fixed in `b174a76`.

---

### Task 3: The road map: tokens, slide order and congregation order

Spec section 4.1, "Slide order comes from the road map" and "A token that is not in the
table"; rules 3.1 and 3.2. The token table is `profile.ROADMAP_TOKENS`; `Refrain`,
`Prechorus` and `Instrumental` are tried after the table's own label for `C`, `P` and `I`.

How a token is resolved:

| Token | Section |
|---|---|
| `V1`, `C2`, `B2`, `E2`, `P2` | the label `Verse 1`, `Chorus 2`, ..., `Pre-Chorus 2` or `Prechorus 2` |
| `V`, `C`, `P`, `B`, `E`, `O` | `Verse`; `Chorus`, else `Refrain`; `Pre-Chorus`, else `Prechorus`; `Bridge`; `Ending`; `Outro` |
| `I` | `Intro`, else `Instrumental`; with neither, no slide, reported |
| `E`, `O` with no section | no slide, reported |
| `R` | the next `Reading` section in the order written, leaving out any an `R<n>` has named; `RR`, or no reading left, stops |
| `R2` (the user's answer of 2026-12-08, deep review part A, Minor 4) | the section labeled `Reading 2`; none, or `R2R2`, stops |
| `C*` (the user's answer of 2026-12-08) | the section labeled `Chorus*`; a trailing `*` on any table letter adds it to the label |
| any other (`PC`, `T`, `Int`) | the one section whose label has it as initials or starts with it, reported; none: a folder chart that has it is named; two: stops |

A table letter or a guessed token names the first section that `--skip` leaves in; only when
every section it could name is skipped does it name a skipped one, which then drops with its
group (deep review part A, Important 1). The slide sheet adds the note `<label> is not in the
road map, so it has no slide` for each kept section with words that no token names, by label
and never by words (the user's answer of 2026-12-08).

**Files:**

- Create: `src/songsheets/compose/roadmap.py`
- Test: `tests/unit/test_compose_roadmap.py` (create)

**Interfaces:**

- Consumes: Task 1's `ComposeError`, `FolderChart`; Task 2's `sections`, `groups`,
  `removed_groups`, `check_repeated_labels`, `word_lines`; `profile.ROADMAP_TOKENS`.
- Produces:
  - `@dataclass(frozen=True) class Token: text: str; base: str; count: int`
  - `@dataclass(frozen=True) class Found: section: int; group: int`
  - `@dataclass(frozen=True) class Block: lines: tuple[str, ...]; bold: bool`
  - `@dataclass(frozen=True) class Marker: text: str`
  - `parse_roadmap(text: str) -> tuple[Token, ...]`
  - `class Resolver(song, folder_charts=())` with `resolve(token) -> Found | None` and
    `notes: list[str]`
  - `kept_roadmap(song, skipped) -> str | None` (a chart's road map with fully skipped
    sections' tokens removed)
  - `split_blocks(lines) -> tuple[tuple[str, ...], ...]`
  - `slide_order(song, skipped, folder_charts, notes) -> tuple[Block | Marker, ...]`
  - `congregation_order(song, skipped, folder_charts, notes) -> tuple[Block, ...]`

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_compose_roadmap.py`:

```python
"""Unit tests for :mod:`songsheets.compose.roadmap` (spec section 4.1, rows of 12.3)."""

import pytest

from songsheets.chordpro import Song
from songsheets.compose.model import ComposeError, FolderChart
from songsheets.compose.roadmap import (
    Block,
    Marker,
    Resolver,
    Token,
    congregation_order,
    kept_roadmap,
    parse_roadmap,
    slide_order,
    split_blocks,
)
from tests.compose_helpers import song_of

NONE: frozenset[int] = frozenset()


def section(directive: str, label: str, *lines: str) -> list[str]:
    """Return the ChordPro lines of one section."""
    head = f"{{start_of_{directive}: {label}}}" if label else f"{{start_of_{directive}}}"
    return [head, *lines, f"{{end_of_{directive}}}"]


def song(roadmap: str | None, *parts: list[str]) -> Song:
    """Return a Lorem song with ``roadmap`` and the given sections."""
    head = ["{title: Lorem}"] + ([f"{{x_roadmap: {roadmap}}}"] if roadmap else [])
    return song_of(*head, *(line for part in parts for line in part))


VERSE_1 = section("verse", "Verse 1", "Lorem ipsum", "Dolor sit")
VERSE_2 = section("verse", "Verse 2", "Amet lorem", "Ipsum dolor")
CHORUS = section("chorus", "", "Dolor sit amet", "Lorem ipsum")
BRIDGE = section("bridge", "", "Excepteur sint")


class TestParseRoadmap:
    """Tests of :func:`songsheets.compose.roadmap.parse_roadmap`."""

    def test_tokens_and_their_repeats(self) -> None:
        """When a road map is read, parse_roadmap should count each repeated letter.

        Function under test: :func:`songsheets.compose.roadmap.parse_roadmap`
        """
        # Arrange & Act
        tokens = parse_roadmap("I-V1-CC-BBB-BBBB-PC-Int- V2 ")

        # Assert
        assert tokens == (
            Token("I", "I", 1),
            Token("V1", "V1", 1),
            Token("CC", "C", 2),
            Token("BBB", "B", 3),
            Token("BBBB", "B", 4),
            Token("PC", "PC", 1),
            Token("Int", "Int", 1),
            Token("V2", "V2", 1),
        )


class TestResolverResolve:
    """Tests of :meth:`songsheets.compose.roadmap.Resolver.resolve`."""

    @pytest.mark.parametrize(
        ("labels", "token", "expected"),
        [
            pytest.param(["Chorus 2", "Ending", "Verse 3"], "C2", 0, id="C2 is Chorus 2"),
            pytest.param(["Chorus 2", "Ending", "Verse 3"], "E", 1, id="E is Ending"),
            pytest.param(["Verse", "Prechorus"], "P", 1, id="P is Prechorus too"),
            pytest.param(["Pre-Chorus 2", "Chorus 1"], "P2", 0, id="P2 is Pre-Chorus 2"),
            pytest.param(["Chorus 1", "Outro"], "O", 1, id="O is Outro"),
            pytest.param(["Bridge 2", "Ending 2"], "B2", 0, id="B2 is Bridge 2"),
            pytest.param(["Verse 1", "Refrain"], "C", 1, id="C is the refrain with no chorus"),
            pytest.param(["Refrain", "Chorus"], "C", 1, id="C is the chorus when there is one"),
        ],
    )
    def test_table_tokens_find_their_label(
        self, labels: list[str], token: str, expected: int
    ) -> None:
        """When a token is in the table, resolve should find its labeled section, no guess.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        parts = [section("verse", label, "Lorem ipsum") for label in labels]
        resolver = Resolver(song(None, *parts))

        # Act
        found = resolver.resolve(parse_roadmap(token)[0])

        # Assert
        assert found is not None and found.section == expected
        assert resolver.notes == []

    @pytest.mark.parametrize("token", ["I", "E", "O"])
    def test_intro_ending_or_outro_need_no_section(self, token: str) -> None:
        """When I, E or O has no section, resolve should give None and say so.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        resolver = Resolver(song(None, VERSE_1))

        # Act
        found = resolver.resolve(Token(token, token, 1))

        # Assert
        assert found is None
        assert resolver.notes == [f"road map token {token} has no section, so it makes no slide"]

    @pytest.mark.parametrize("token", ["V2", "C", "B", "P"])
    def test_a_missing_sung_section_stops(self, token: str) -> None:
        """When a sung section is missing, resolve should stop and name the token.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        resolver = Resolver(song(None, VERSE_1))

        # Act & Assert
        with pytest.raises(ComposeError, match=f"road map token {token} names no section"):
            resolver.resolve(Token(token, token, 1))

    def test_initials_and_starts_are_matched_and_reported(self) -> None:
        """When PC, T and Int are not in the table, resolve should match labels and say so.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        parts = [
            section("verse", label, "Lorem ipsum") for label in ("Pre-Chorus", "Tag", "Interlude")
        ]
        resolver = Resolver(song(None, *parts))

        # Act
        found = [resolver.resolve(Token(text, text, 1)) for text in ("PC", "T", "Int")]

        # Assert
        assert [item.section if item else None for item in found] == [0, 1, 2]
        assert resolver.notes == [
            "road map token PC is taken to mean Pre-Chorus",
            "road map token T is taken to mean Tag",
            "road map token Int is taken to mean Interlude",
        ]

    def test_a_label_found_only_in_a_folder_chart_names_the_chart(self) -> None:
        """When only a folder chart has the section, resolve should name token, label, chart.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        charts = (FolderChart("Lorem - G.docx", ("Verse 1", "Tag")),)
        resolver = Resolver(song(None, VERSE_1), charts)

        # Act & Assert
        with pytest.raises(
            ComposeError, match=r"token T: .* no Tag section, but the chart Lorem - G.docx"
        ):
            resolver.resolve(Token("T", "T", 1))

    @pytest.mark.parametrize(
        ("labels", "message"),
        [
            pytest.param(["Verse 1"], "matches no section", id="no match anywhere"),
            pytest.param(["Turn", "Tag"], "matches more than one section", id="two matches"),
        ],
    )
    def test_no_match_or_two_matches_stop(self, labels: list[str], message: str) -> None:
        """When a token matches nothing, or two sections, resolve should stop and name it.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        parts = [section("verse", label, "Lorem ipsum") for label in labels]
        resolver = Resolver(song(None, *parts))

        # Act & Assert
        with pytest.raises(ComposeError, match=f"road map token T {message}"):
            resolver.resolve(Token("T", "T", 1))

    def test_each_r_takes_the_next_reading(self) -> None:
        """When R comes twice, resolve should give the first reading, then the second.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        first = section("verse", "Reading", "Lorem ipsum")
        second = section("verse", "Reading", "Dolor sit")
        resolver = Resolver(song(None, VERSE_1, first, second))

        # Act
        found = [resolver.resolve(Token("R", "R", 1)) for _ in range(2)]

        # Assert
        assert [item.section if item else None for item in found] == [1, 2]

    @pytest.mark.parametrize(
        ("tokens", "message"),
        [
            pytest.param(["RR"], "a reading is not repeated", id="RR"),
            pytest.param(["R", "R"], "no Reading section is left", id="two R, one reading"),
        ],
    )
    def test_a_reading_is_not_repeated(self, tokens: list[str], message: str) -> None:
        """When R repeats or runs out of readings, resolve should stop and name the token.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        resolver = Resolver(song(None, VERSE_1, section("verse", "Reading", "Lorem")))
        parsed = [parse_roadmap(text)[0] for text in tokens]

        # Act & Assert
        with pytest.raises(ComposeError, match=message):
            for token in parsed:
                resolver.resolve(token)


class TestKeptRoadmap:
    """Tests of :func:`songsheets.compose.roadmap.kept_roadmap`."""

    def test_a_skipped_section_loses_its_tokens(self) -> None:
        """When the bridge is skipped, kept_roadmap should drop its letters.

        Function under test: :func:`songsheets.compose.roadmap.kept_roadmap`
        """
        # Arrange
        source = song("V1-C-B-C-BB", VERSE_1, CHORUS, BRIDGE)

        # Act
        kept = kept_roadmap(source, frozenset({2}))

        # Assert
        assert kept == "V1-C-C"

    def test_a_token_with_no_section_is_kept_on_a_chart(self) -> None:
        """When a token names nothing, kept_roadmap should keep it: charts still build.

        Function under test: :func:`songsheets.compose.roadmap.kept_roadmap`
        """
        # Arrange
        source = song("V1-V2-X", VERSE_1)

        # Act
        kept = kept_roadmap(source, NONE)

        # Assert
        assert kept == "V1-V2-X"


class TestSplitBlocks:
    """Tests of :func:`songsheets.compose.roadmap.split_blocks`."""

    @pytest.mark.parametrize(
        ("count", "expected"),
        [
            (0, []),
            (1, [1]),
            (3, [3]),
            (4, [4]),
            (5, [5]),
            (6, [6]),
            (7, [4, 3]),
            (8, [4, 4]),
            (9, [4, 5]),
        ],
    )
    def test_block_sizes(self, count: int, expected: list[int]) -> None:
        """When a section of some length is cut, split_blocks should give spec 12.4's sizes.

        Function under test: :func:`songsheets.compose.roadmap.split_blocks`
        """
        # Arrange
        lines = tuple(f"lorem {number}" for number in range(count))

        # Act
        blocks = split_blocks(lines)

        # Assert
        assert [len(block) for block in blocks] == expected


def shape(items: tuple[Block | Marker, ...]) -> list[str]:
    """Return slide items as short text: a block's first line (bold marked *), or a marker."""
    return [
        item.text if isinstance(item, Marker) else ("*" if item.bold else "") + item.lines[0]
        for item in items
    ]


class TestSlideOrder:
    """Tests of :func:`songsheets.compose.roadmap.slide_order`."""

    @pytest.mark.parametrize(
        ("roadmap", "expected"),
        [
            pytest.param(
                "I-V1-C-V2-CC-B-C",
                [
                    "Lorem ipsum",
                    "*Dolor sit amet",
                    "Amet lorem",
                    "(Chorus x2)",
                    "Excepteur sint",
                    "(Chorus)",
                ],
                id="first time words, later markers",
            ),
            pytest.param(
                "V1-CC-V2-C",
                ["Lorem ipsum", "*Dolor sit amet", "(x2)", "Amet lorem", "(Chorus)"],
                id="doubled the first time: x2 under the words",
            ),
            pytest.param(
                "V1-C-V1",
                ["Lorem ipsum", "*Dolor sit amet", "(Verse 1)"],
                id="any section gets a marker",
            ),
            pytest.param(
                "V1-C-B-C-BB",
                ["Lorem ipsum", "*Dolor sit amet", "Excepteur sint", "(Chorus)", "(Bridge x2)"],
                id="doubled bridge after its words",
            ),
            pytest.param(
                "V1-C-BBB-C-BBB",
                [
                    "Lorem ipsum",
                    "*Dolor sit amet",
                    "Excepteur sint",
                    "(x3)",
                    "(Chorus)",
                    "(Bridge x3)",
                ],
                id="three times",
            ),
        ],
    )
    def test_road_map_order(self, roadmap: str, expected: list[str]) -> None:
        """When a road map is walked, slide_order should print words once and markers after.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        source = song(roadmap, VERSE_1, VERSE_2, CHORUS, BRIDGE)
        notes: list[str] = []

        # Act
        items = slide_order(source, NONE, (), notes)

        # Assert
        assert shape(items) == expected

    def test_a_long_doubled_section_gets_x2_under_its_last_block(self) -> None:
        """When an eight-line chorus is doubled, slide_order should put (x2) after block two.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        eight = section("chorus", "", *(f"Dolor sit {number}" for number in range(8)))
        source = song("V1-CC", VERSE_1, eight)

        # Act
        items = slide_order(source, NONE, (), [])

        # Assert
        assert [type(item).__name__ for item in items] == ["Block", "Block", "Block", "Marker"]
        assert items[-1] == Marker("(x2)")

    def test_a_section_with_no_words_makes_nothing(self) -> None:
        """When the road map names an instrumental with chords only, slide_order should skip it.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        intro = section("verse", "Interlude", "[G] [C] | [D]")
        source = song("V1-Int-V1", VERSE_1, intro)
        notes: list[str] = []

        # Act
        items = slide_order(source, NONE, (), notes)

        # Assert
        assert shape(items) == ["Lorem ipsum", "(Verse 1)"]

    def test_no_road_map_prints_each_section_once_in_order(self) -> None:
        """When the source has no road map, slide_order should print each section in order.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        source = song(None, VERSE_1, CHORUS, VERSE_2)
        notes: list[str] = []

        # Act
        items = slide_order(source, NONE, (), notes)

        # Assert
        assert shape(items) == ["Lorem ipsum", "*Dolor sit amet", "Amet lorem"]
        assert notes == [
            "the song source has no road map: each section is printed once, in the order written"
        ]

    def test_a_refrain_is_the_chorus_and_bold(self) -> None:
        """When C names a Refrain, slide_order should print it bold with no guess reported.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        refrain = section("chorus", "Refrain", "Dolor sit amet")
        source = song("V1-C-V2", VERSE_1, refrain, VERSE_2)
        notes: list[str] = []

        # Act
        items = slide_order(source, NONE, (), notes)

        # Assert
        assert shape(items) == ["Lorem ipsum", "*Dolor sit amet", "Amet lorem"]
        assert notes == []

    def test_a_reading_prints_whole_on_one_slide_each_time(self) -> None:
        """When R names a nine-line reading, slide_order should print it as one regular block.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        nine = section("verse", "Reading", *(f"Lorem ipsum {number}" for number in range(9)))
        other = section("verse", "Reading", "Dolor sit")
        source = song("V1-R-C-R", VERSE_1, nine, CHORUS, other)

        # Act
        items = slide_order(source, NONE, (), [])

        # Assert
        assert [len(item.lines) for item in items if isinstance(item, Block)] == [2, 9, 2, 1]
        assert not any(isinstance(item, Marker) for item in items)
        assert not items[1].bold  # type: ignore[union-attr]

    def test_a_skipped_bridge_makes_no_slide_and_no_error(self) -> None:
        """When the bridge is skipped, slide_order should drop its tokens without an error.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        source = song("V1-C-B-C", VERSE_1, CHORUS, BRIDGE)

        # Act
        items = slide_order(source, frozenset({2}), (), [])

        # Assert
        assert shape(items) == ["Lorem ipsum", "*Dolor sit amet", "(Chorus)"]

    def test_a_chorus_written_twice_is_printed_once(self) -> None:
        """When a key change writes the chorus twice, slide_order should print it once.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        again = ["{key: A}", *section("chorus", "", "Dolor sit amet", "Lorem ipsum")]
        source = song_of(
            "{title: Lorem}",
            "{key: G}",
            "{x_roadmap: V1-C-V2-C}",
            *VERSE_1,
            *CHORUS,
            *VERSE_2,
            *again,
        )

        # Act
        items = slide_order(source, NONE, (), [])

        # Assert
        assert shape(items) == ["Lorem ipsum", "*Dolor sit amet", "Amet lorem", "(Chorus)"]

    @pytest.mark.parametrize(
        ("skipped", "expected"),
        [
            pytest.param(
                {1},
                ["Lorem ipsum", "*Dolor sit amet", "Amet lorem", "(Chorus)"],
                id="one copy left",
            ),
            pytest.param({1, 3}, ["Lorem ipsum", "Amet lorem"], id="both copies skipped"),
        ],
    )
    def test_the_chorus_goes_only_when_every_copy_is_skipped(
        self, skipped: set[int], expected: list[str]
    ) -> None:
        """When copies of a twice-written chorus are skipped, slide_order should follow D27.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        again = ["{key: A}", *section("chorus", "", "Dolor sit amet", "Lorem ipsum")]
        source = song_of(
            "{title: Lorem}",
            "{key: G}",
            "{x_roadmap: V1-C-V2-C}",
            *VERSE_1,
            *CHORUS,
            *VERSE_2,
            *again,
        )

        # Act
        items = slide_order(source, frozenset(skipped), (), [])

        # Assert
        assert shape(items) == expected


class TestCongregationOrder:
    """Tests of :func:`songsheets.compose.roadmap.congregation_order`."""

    def test_first_sung_order_then_unnamed_sections(self) -> None:
        """When the road map never names the bridge, congregation_order should put it last.

        Function under test: :func:`songsheets.compose.roadmap.congregation_order`
        """
        # Arrange
        source = song("V1-C-V2-C", VERSE_1, VERSE_2, CHORUS, BRIDGE)

        # Act
        blocks = congregation_order(source, NONE, (), [])

        # Assert
        assert [block.lines[0] for block in blocks] == [
            "Lorem ipsum",
            "Dolor sit amet",
            "Amet lorem",
            "Excepteur sint",
        ]
        assert [block.bold for block in blocks] == [False, True, False, False]

    def test_an_eight_line_verse_stays_one_block(self) -> None:
        """When a verse has eight lines, congregation_order should keep it one block.

        Function under test: :func:`songsheets.compose.roadmap.congregation_order`
        """
        # Arrange
        eight = section("verse", "Verse 1", *(f"Lorem {number}" for number in range(8)))
        source = song("V1", eight)

        # Act
        blocks = congregation_order(source, NONE, (), [])

        # Assert
        assert [len(block.lines) for block in blocks] == [8]

    def test_a_reading_not_in_the_road_map_stays_in_its_place(self) -> None:
        """When a reading sits between the verses unnamed, congregation_order should keep it there.

        Function under test: :func:`songsheets.compose.roadmap.congregation_order`
        """
        # Arrange
        reading = section("verse", "Reading", "Dolor amet")
        source = song("V1-V2", VERSE_1, reading, VERSE_2)

        # Act
        blocks = congregation_order(source, NONE, (), [])

        # Assert
        assert [block.lines[0] for block in blocks] == ["Lorem ipsum", "Dolor amet", "Amet lorem"]

    def test_no_road_map_is_the_order_written(self) -> None:
        """When there is no road map, congregation_order should use the order written.

        Function under test: :func:`songsheets.compose.roadmap.congregation_order`
        """
        # Arrange
        source = song(None, CHORUS, VERSE_1)

        # Act
        blocks = congregation_order(source, NONE, (), [])

        # Assert
        assert [block.lines[0] for block in blocks] == ["Dolor sit amet", "Lorem ipsum"]

    def test_two_choruses_with_different_words_stop(self) -> None:
        """When two choruses differ in words, congregation_order should stop and name it.

        Function under test: :func:`songsheets.compose.roadmap.congregation_order`
        """
        # Arrange
        other = section("chorus", "", "Dolor sit lorem")
        source = song("V1-C", VERSE_1, CHORUS, other)

        # Act & Assert
        with pytest.raises(ComposeError, match="labeled Chorus"):
            congregation_order(source, NONE, (), [])
```

- [x] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_roadmap.py -q --no-testmon`
Expected: FAIL with `ModuleNotFoundError: No module named 'songsheets.compose.roadmap'`.

- [x] **Step 3: Write `roadmap.py`**

Create `src/songsheets/compose/roadmap.py`:

```python
"""The road map: which section each token names, and the order the lyrics sheets print.

Spec section 4.1, "Slide order comes from the road map". The token table is
``profile.ROADMAP_TOKENS``; a token not in it is looked up by the song's own labels.
"""

import re
from dataclasses import dataclass

from songsheets.chordpro import SectionKind, Song
from songsheets.compose.model import ComposeError, FolderChart
from songsheets.compose.sections import (
    check_repeated_labels,
    groups,
    removed_groups,
    sections,
    word_lines,
)
from songsheets.profile import ROADMAP_TOKENS

_ALSO = {"C": ("Refrain",), "P": ("Prechorus",), "I": ("Instrumental",)}
"""Other labels a table letter stands for, tried after the table's own (spec 4.1 token table)."""

_NEED_NO_SECTION = frozenset({"I", "E", "O"})
"""Letters that may name a passage written only as a note: with no section, no slide."""

_TABLE = re.compile(r"(?P<letter>[A-Z])(?P<number>\d*)")
_WORD_BREAK = re.compile(r"[\s-]+")


@dataclass(frozen=True)
class Token:
    """One road map token: ``text`` as written, the ``base`` it repeats, and ``count``.

    ``CC`` is ``Token("CC", "C", 2)``; ``V1`` is ``Token("V1", "V1", 1)``.
    """

    text: str
    base: str
    count: int


@dataclass(frozen=True)
class Found:
    """The section a token names: its position in ``sections(song)`` and its group."""

    section: int
    group: int


@dataclass(frozen=True)
class Block:
    """Lines printed together: one slide, or one section of the congregation sheet."""

    lines: tuple[str, ...]
    bold: bool


@dataclass(frozen=True)
class Marker:
    """A repeat marker of the slide lyrics sheet, such as ``(Chorus x2)`` (rules 3.1, 5)."""

    text: str


def parse_roadmap(text: str) -> tuple[Token, ...]:
    """Split a road map into tokens; a token made of one part repeated counts the repeats."""
    tokens: list[Token] = []
    for part in (piece.strip() for piece in text.split("-")):
        if not part:
            continue
        size = next(
            size
            for size in range(1, len(part) + 1)
            if len(part) % size == 0 and part[:size] * (len(part) // size) == part
        )
        tokens.append(Token(part, part[:size], len(part) // size))
    return tuple(tokens)


def _abbreviates(token: str, label: str) -> bool:
    """Whether ``token`` is the initials of ``label`` (``PC``) or starts it (``Int``)."""
    initials = "".join(word[0] for word in _WORD_BREAK.split(label) if word)
    return initials == token or label.startswith(token)


class Resolver:
    """Finds the section each road map token names, taking the tokens in road map order.

    ``notes`` collects what the build reports: tokens matched by a guess, and ``I``, ``E`` or
    ``O`` tokens with no section.
    """

    def __init__(self, song: Song, folder_charts: tuple[FolderChart, ...] = ()) -> None:
        """Prepare to resolve the tokens of ``song``'s road map."""
        self._sections = sections(song)
        self._groups = groups(song)
        self._charts = folder_charts
        self._readings = [
            index
            for index, section in enumerate(self._sections)
            if section.kind is SectionKind.READING
        ]
        self.notes: list[str] = []

    def resolve(self, token: Token) -> Found | None:
        """Return the section ``token`` names, or None for ``I``, ``E`` or ``O`` with none.

        Each ``R`` takes the next ``Reading`` section in the order written.

        Raises:
            ComposeError: naming the token, when it names no section (and is not ``I``,
                ``E`` or ``O``), matches two different sections, repeats a reading, or finds
                its section only in one of ``folder_charts``.

        """
        match = _TABLE.fullmatch(token.base)
        if match is None or match["letter"] not in ROADMAP_TOKENS:
            return self._look_up(token)
        letter, number = match["letter"], match["number"]
        if letter == "R":
            return self._reading(token)
        for name in (ROADMAP_TOKENS[letter], *_ALSO.get(letter, ())):
            label = f"{name} {number}" if number else name
            for index, section in enumerate(self._sections):
                if section.label == label:
                    return Found(index, self._groups[index])
        if letter in _NEED_NO_SECTION:
            self.notes.append(f"road map token {token.text} has no section, so it makes no slide")
            return None
        raise ComposeError(f"road map token {token.text} names no section of the song source")

    def _reading(self, token: Token) -> Found:
        """Return the next ``Reading`` section for an ``R`` token."""
        if token.count > 1:
            raise ComposeError(f"road map token {token.text}: a reading is not repeated")
        if not self._readings:
            raise ComposeError(f"road map token {token.text}: no Reading section is left for it")
        index = self._readings.pop(0)
        return Found(index, self._groups[index])

    def _look_up(self, token: Token) -> Found:
        """Match a token that is not in the table by the song's labels, then the charts'."""
        matches = sorted(
            {
                self._groups[index]
                for index, section in enumerate(self._sections)
                if _abbreviates(token.base, section.label)
            }
        )
        if len(matches) == 1:
            label = self._sections[matches[0]].label
            self.notes.append(f"road map token {token.text} is taken to mean {label}")
            return Found(matches[0], matches[0])
        if matches:
            labels = ", ".join(self._sections[group].label for group in matches)
            raise ComposeError(
                f"road map token {token.text} matches more than one section: {labels}"
            )
        for chart in self._charts:
            for label in chart.labels:
                if _abbreviates(token.base, label):
                    raise ComposeError(
                        f"road map token {token.text}: the song source has no {label} section, "
                        f"but the chart {chart.name} has one; add the section to the song source"
                    )
        raise ComposeError(f"road map token {token.text} matches no section of the song source")


def kept_roadmap(song: Song, skipped: frozenset[int]) -> str | None:
    """Return the road map a chart prints: the tokens of fully skipped sections removed.

    A token whose section cannot be found is kept as written: charts still build (spec 4.1).
    None when the song has no road map or every token is removed.
    """
    if song.roadmap is None:
        return None
    removed = removed_groups(song, skipped)
    resolver = Resolver(song)
    kept: list[str] = []
    for token in parse_roadmap(song.roadmap):
        try:
            found = resolver.resolve(token)
        except ComposeError:
            found = None
        if found is None or found.group not in removed:
            kept.append(token.text)
    return "-".join(kept) or None


def _walk(
    song: Song,
    skipped: frozenset[int],
    folder_charts: tuple[FolderChart, ...],
    notes: list[str],
) -> list[tuple[Found, int]] | None:
    """Return each kept token's section and count in road map order; None with no road map."""
    tokens = parse_roadmap(song.roadmap or "")
    if not tokens:
        notes.append(
            "the song source has no road map: each section is printed once, in the order written"
        )
        return None
    removed = removed_groups(song, skipped)
    resolver = Resolver(song, folder_charts)
    walked: list[tuple[Found, int]] = []
    for token in tokens:
        found = resolver.resolve(token)
        if found is not None and found.group not in removed:
            walked.append((found, token.count))
    notes.extend(resolver.notes)
    return walked


def _written_order(song: Song, skipped: frozenset[int]) -> list[int]:
    """Return each kept group once, at its first copy's place in the order written."""
    removed = removed_groups(song, skipped)
    return [
        index for index, group in enumerate(groups(song)) if group == index and group not in removed
    ]


def split_blocks(lines: tuple[str, ...]) -> tuple[tuple[str, ...], ...]:
    """Cut a section into slides of four lines; one or two left over join the slide before.

    Five or six lines stay one block; seven are four and three; nine are four and five.
    """
    chunks = [lines[start : start + 4] for start in range(0, len(lines), 4)]
    if len(chunks) > 1 and len(chunks[-1]) <= 2:
        last = chunks.pop()
        chunks[-1] = chunks[-1] + last
    return tuple(chunks)


def slide_order(
    song: Song,
    skipped: frozenset[int],
    folder_charts: tuple[FolderChart, ...],
    notes: list[str],
) -> tuple[Block | Marker, ...]:
    """Return the slide lyrics sheet's blocks and repeat markers (rules 3.1; spec 4.1).

    The first time a section is sung its words are printed in slides; later a marker is.
    A section with no words makes nothing. A reading prints whole, on one slide, every time.

    Raises:
        ComposeError: two kept sections share a label and differ in words, a road map token
            cannot be resolved, or nothing is left to print.

    """
    check_repeated_labels(song, skipped)
    found_sections = sections(song)
    walked = _walk(song, skipped, folder_charts, notes)
    if walked is None:
        walked = [(Found(index, index), 1) for index in _written_order(song, skipped)]
    items: list[Block | Marker] = []
    seen: set[int] = set()
    for found, count in walked:
        section = found_sections[found.section]
        lines = word_lines(section)
        if not lines:
            continue
        if section.kind is SectionKind.READING:
            items.append(Block(lines, bold=False))
            continue
        if found.group in seen:
            times = "" if count == 1 else f" x{count}"
            items.append(Marker(f"({section.label}{times})"))
            continue
        seen.add(found.group)
        bold = section.kind is SectionKind.CHORUS
        items.extend(Block(chunk, bold) for chunk in split_blocks(lines))
        if count > 1:
            items.append(Marker(f"(x{count})"))
    if not any(isinstance(item, Block) for item in items):
        raise ComposeError("no section of the song source has words to print")
    return tuple(items)


def congregation_order(
    song: Song,
    skipped: frozenset[int],
    folder_charts: tuple[FolderChart, ...],
    notes: list[str],
) -> tuple[Block, ...]:
    """Return the congregation sheet's blocks: each section with words once (rules 3.2).

    In the order each is first sung in the road map; then each section the road map never
    names, in the order written. A reading the road map does not name stays in its written
    place, after the section written just before it.

    Raises:
        ComposeError: as :func:`slide_order`.

    """
    check_repeated_labels(song, skipped)
    found_sections = sections(song)
    group_of = groups(song)
    walked = _walk(song, skipped, folder_charts, notes)
    order: list[int] = []
    if walked is not None:
        for found, _ in walked:
            if found.group not in order:
                order.append(found.group)
    placed_after: dict[int, int] = {}
    for index in _written_order(song, skipped):
        if index in order:
            continue
        before = [group_of[earlier] for earlier in range(index) if group_of[earlier] in order]
        if found_sections[index].kind is SectionKind.READING and before:
            anchor = before[-1]
            placed_after[anchor] = placed_after.get(anchor, 0) + 1
            order.insert(order.index(anchor) + placed_after[anchor], index)
        else:
            order.append(index)
    blocks = tuple(
        Block(word_lines(found_sections[group]), found_sections[group].kind is SectionKind.CHORUS)
        for group in order
        if word_lines(found_sections[group])
    )
    if not blocks:
        raise ComposeError("no section of the song source has words to print")
    return blocks
```

- [x] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_roadmap.py -q --no-testmon`
Expected: PASS (53 tests).

- [x] **Step 5: Lint and type-check**

Run: `uv run ruff format --check . && uv run ruff check . && uv run lint-imports && uv run mypy`
Expected: no findings.

- [x] **Step 6: Commit**

```bash
git add src/songsheets/compose/roadmap.py tests/unit/test_compose_roadmap.py
```

```bash
git commit -m "feat(compose): resolve road map tokens and order the lyrics sheets"
```

> **As built (`59aef3c`):** diverged — `Resolver` takes the skipped sections and names the first kept section a token could name (a skipped one only when every copy is skipped); `R<n>` names `Reading <n>` and leaves it out of what plain `R` takes, and `C*` names `Chorus*` (the user's decisions of 2026-12-08); a note is given once; `_written_order` gives each kept group's first kept section and both orders print that copy; the slide sheet notes each kept section with words that no token names (`<label> is not in the road map, so it has no slide`, the user's decision); with a road map, no words says "no section the road map names has words to print"; a reading written before every named section stays first on the congregation sheet; reason: deep review part A Important 1 and 2, Minor 4, 5, 9 and 10, fixed in `73d3b20` and `0a395e2`.

---

### Task 4: The header and the CCLI line

Rules 1.1, 1.5, 2.1 and 2.2; spec section 4.1's CCLI row and D10: a part the source lacks is
left out, with nothing printed in its place, and the build's notes name it.

**Files:**

- Create: `src/songsheets/compose/header.py`
- Test: `tests/unit/test_compose_header.py` (create)

**Interfaces:**

- Consumes: `profile.SheetProfile`, `profile.ccli_license()`, `profile.CCLI_LICENSE_ENV`;
  `docx_io.PageSetup`; Task 1's `ComposeError`, `line_of`, `spacer`, `is_blank`.
- Produces:
  - `page_setup(sheet) -> PageSetup`
  - `ccli_line(song, *, with_license: bool = True) -> str | None`
  - `missing_notes(song) -> list[str]`
  - `title_lines(song, sheet, *, authors_break_italic: bool) -> list[Line]`
  - `roadmap_line(roadmap, tempo, sheet, *, numbers: bool) -> Line | None`
  - `closing_lines(lines, song, sheet) -> list[Line]`

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_compose_header.py`:

```python
"""Unit tests for :mod:`songsheets.compose.header` (rules 1.5, 2.1, 2.2; spec D10)."""

import pytest

from songsheets.compose.header import (
    ccli_line,
    closing_lines,
    missing_notes,
    page_setup,
    roadmap_line,
    title_lines,
)
from songsheets.compose.model import ComposeError
from songsheets.docx_io import Line, PageSetup, Run
from songsheets.profile import CCLI_LICENSE_ENV, CHART, SLIDE_LYRICS
from tests.compose_helpers import LICENSE, lorem_license, song_of  # noqa: F401

pytestmark = pytest.mark.usefixtures("lorem_license")

COPYRIGHT_SIGN = chr(0xA9)


class TestCcliLine:
    """Tests of :func:`songsheets.compose.header.ccli_line`."""

    @pytest.mark.parametrize(
        ("directives", "expected"),
        [
            pytest.param(
                ["{meta: ccli 0000000}", "{copyright: 0000 Lorem Ipsum Publishing}"],
                f"CCLI Song # 0000000 {COPYRIGHT_SIGN} 0000 Lorem Ipsum Publishing "
                f"CCLI License # {LICENSE}",
                id="both parts",
            ),
            pytest.param(
                ["{meta: ccli 0000000}"],
                f"CCLI Song # 0000000 CCLI License # {LICENSE}",
                id="number only",
            ),
            pytest.param(
                ["{copyright: 0000 Lorem Ipsum Publishing}"],
                f"{COPYRIGHT_SIGN} 0000 Lorem Ipsum Publishing CCLI License # {LICENSE}",
                id="copyright only",
            ),
            pytest.param([], None, id="neither: no line"),
        ],
    )
    def test_the_parts_present_are_printed(
        self, directives: list[str], expected: str | None
    ) -> None:
        """When the source has some CCLI details, ccli_line should print only those.

        Function under test: :func:`songsheets.compose.header.ccli_line`
        """
        # Arrange
        song = song_of("{title: Lorem}", *directives)

        # Act
        line = ccli_line(song)

        # Assert
        assert line == expected

    def test_a_combined_file_stops_before_the_license(self) -> None:
        """When the license is left to the footer, ccli_line should stop before it.

        Function under test: :func:`songsheets.compose.header.ccli_line`
        """
        # Arrange
        song = song_of("{meta: ccli 0000000}")

        # Act
        line = ccli_line(song, with_license=False)

        # Assert
        assert line == "CCLI Song # 0000000"

    def test_an_unset_license_is_a_compose_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When the license number is not set, ccli_line should say how to set it.

        Function under test: :func:`songsheets.compose.header.ccli_line`
        """
        # Arrange
        monkeypatch.delenv(CCLI_LICENSE_ENV)
        song = song_of("{meta: ccli 0000000}")

        # Act & Assert
        with pytest.raises(ComposeError, match=CCLI_LICENSE_ENV):
            ccli_line(song)


class TestMissingNotes:
    """Tests of :func:`songsheets.compose.header.missing_notes`."""

    @pytest.mark.parametrize(
        ("directives", "expected"),
        [
            pytest.param(
                ["{composer: Lorem}", "{meta: ccli 0000000}", "{copyright: 0000 Lorem}"],
                [],
                id="nothing missing",
            ),
            pytest.param(
                ["{meta: ccli 0000000}"],
                [
                    "no {composer}: the authors line is left out",
                    "no {copyright}: the CCLI line has no copyright",
                ],
                id="composer and copyright",
            ),
            pytest.param(
                ["{composer: Lorem}", "{copyright: 0000 Lorem}"],
                ["no {meta: ccli}: the CCLI line has no song number"],
                id="ccli number",
            ),
            pytest.param(
                ["{composer: Lorem}"],
                ["no {meta: ccli} and no {copyright}: the CCLI line is left out"],
                id="both CCLI parts",
            ),
        ],
    )
    def test_each_missing_part_is_named(self, directives: list[str], expected: list[str]) -> None:
        """When the source lacks header details, missing_notes should name each (D10).

        Function under test: :func:`songsheets.compose.header.missing_notes`
        """
        # Arrange
        song = song_of("{title: Lorem}", *directives)

        # Act
        notes = missing_notes(song)

        # Assert
        assert notes == expected


class TestTitleLines:
    """Tests of :func:`songsheets.compose.header.title_lines`."""

    def test_title_and_authors_on_a_chart(self) -> None:
        """When a chart's header is made, title_lines should follow rules 2.1.

        Function under test: :func:`songsheets.compose.header.title_lines`
        """
        # Arrange
        song = song_of("{title: Lorem Ipsum}", "{composer: Dolor Sit, Amet Lorem}")

        # Act
        lines = title_lines(song, CHART, authors_break_italic=False)

        # Assert
        assert lines == [
            Line((Run("Lorem Ipsum", 16, bold=True),), 14, True, False),
            Line((Run("Dolor Sit, Amet Lorem", 10, italic=True),), 12, False, False),
        ]

    def test_a_slide_sheet_has_an_italic_authors_break(self) -> None:
        """When a slide sheet's header is made, title_lines should end authors in italic 10 pt.

        Function under test: :func:`songsheets.compose.header.title_lines`
        """
        # Arrange
        song = song_of("{title: Lorem Ipsum}", "{composer: Dolor Sit}")

        # Act
        lines = title_lines(song, SLIDE_LYRICS, authors_break_italic=True)

        # Assert
        assert lines[1] == Line((Run("Dolor Sit", 10, italic=True),), 10, False, True)

    def test_no_composer_no_authors_line(self) -> None:
        """When there is no composer, title_lines should leave the authors line out.

        Function under test: :func:`songsheets.compose.header.title_lines`
        """
        # Arrange & Act
        lines = title_lines(song_of("{title: Lorem}"), CHART, authors_break_italic=False)

        # Assert
        assert len(lines) == 1

    def test_no_title_is_an_error(self) -> None:
        """When the source has no title, title_lines should refuse.

        Function under test: :func:`songsheets.compose.header.title_lines`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="no \\{title\\}"):
            title_lines(song_of("{composer: Lorem}"), CHART, authors_break_italic=False)


class TestRoadmapLine:
    """Tests of :func:`songsheets.compose.header.roadmap_line`."""

    @pytest.mark.parametrize(
        ("roadmap", "tempo", "numbers", "expected"),
        [
            pytest.param(
                "V1-C",
                "64",
                False,
                (Run("V1-C", 12, bold=True), Run("    64 bpm", 12)),
                id="keyed",
            ),
            pytest.param(
                "V1-C",
                "88-95 bpm",
                True,
                (
                    Run("V1-C", 12, bold=True),
                    Run("    88-95 bpm       ", 12),
                    Run("Key: ", 12, bold=True),
                ),
                id="numbers, tempo already with bpm",
            ),
            pytest.param(None, "64", False, (Run("64 bpm", 12),), id="no road map"),
            pytest.param("V1-C", None, False, (Run("V1-C", 12, bold=True),), id="no tempo"),
            pytest.param(None, None, True, (Run("Key: ", 12, bold=True),), id="numbers, only Key"),
        ],
    )
    def test_parts(
        self, roadmap: str | None, tempo: str | None, numbers: bool, expected: tuple[Run, ...]
    ) -> None:
        """When a road map line is made, roadmap_line should follow rules 2.2.

        Function under test: :func:`songsheets.compose.header.roadmap_line`
        """
        # Arrange & Act
        line = roadmap_line(roadmap, tempo, CHART, numbers=numbers)

        # Assert
        assert line == Line(expected, 7)

    def test_nothing_to_print_gives_none(self) -> None:
        """When a keyed chart has neither road map nor tempo, roadmap_line should give None.

        Function under test: :func:`songsheets.compose.header.roadmap_line`
        """
        # Arrange & Act & Assert
        assert roadmap_line(None, None, CHART, numbers=False) is None


class TestClosingLines:
    """Tests of :func:`songsheets.compose.header.closing_lines`."""

    def test_spacer_ccli_line_and_mark(self) -> None:
        """When a sheet is closed, closing_lines should add one spacer, the CCLI line, the mark.

        Function under test: :func:`songsheets.compose.header.closing_lines`
        """
        # Arrange
        song = song_of("{meta: ccli 0000000}")
        body = [Line((Run("Lorem", 12),), 12)]

        # Act
        lines = closing_lines(body, song, CHART)

        # Assert
        assert lines[1:] == [
            Line((), 7),
            Line((Run(f"CCLI Song # 0000000 CCLI License # {LICENSE}", 6),), 6),
            Line((), 7),
        ]

    def test_an_ending_spacer_is_not_doubled_and_no_ccli_ends_there(self) -> None:
        """When the body ends in a spacer and there is no CCLI line, closing_lines adds nothing.

        Function under test: :func:`songsheets.compose.header.closing_lines`
        """
        # Arrange
        body = [Line((Run("Lorem", 12),), 12), Line((), 7)]

        # Act
        lines = closing_lines(body, song_of("{title: Lorem}"), CHART)

        # Assert
        assert lines == body


class TestPageSetup:
    """Tests of :func:`songsheets.compose.header.page_setup`."""

    def test_the_chart_page(self) -> None:
        """When a chart's page is set up, page_setup should give rules 1.1's values.

        Function under test: :func:`songsheets.compose.header.page_setup`
        """
        # Arrange & Act
        page = page_setup(CHART)

        # Assert
        assert page == PageSetup(12240, 15840, 432, 288, 288, 288, 2, 144)
```

- [x] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_header.py -q --no-testmon`
Expected: FAIL with `ModuleNotFoundError: No module named 'songsheets.compose.header'`.

- [x] **Step 3: Write `header.py`**

Create `src/songsheets/compose/header.py`:

```python
"""The lines every sheet shares: title, authors, road map line, CCLI line (rules 1.5, 2.1, 2.2)."""

from songsheets.chordpro import Song
from songsheets.compose.model import ComposeError
from songsheets.compose.text import is_blank, line_of, spacer
from songsheets.docx_io import Line, PageSetup, Run
from songsheets.profile import SheetProfile, ccli_license

_TEMPO_GAP = "    "
"""Four spaces before the tempo (rules 2.2, item 2)."""

_KEY_GAP = "       "
"""Seven spaces before ``Key:`` on a numbers chart (rules 2.2, item 3)."""

_COPYRIGHT_SIGN = chr(0xA9)


def page_setup(sheet: SheetProfile) -> PageSetup:
    """Return the page size, margins and columns of ``sheet`` (rules 1.1)."""
    return PageSetup(
        page_width=sheet.page_width,
        page_height=sheet.page_height,
        margin_top=sheet.margin_top,
        margin_bottom=sheet.margin_bottom,
        margin_left=sheet.margin_left,
        margin_right=sheet.margin_right,
        columns=sheet.columns,
        column_gap=sheet.column_gap,
    )


def ccli_line(song: Song, *, with_license: bool = True) -> str | None:
    """Return the CCLI line, or None when the source has neither CCLI number nor copyright.

    ``CCLI Song # <ccli> © <copyright> CCLI License # <license>``, with only the parts the
    source has (spec section 4.1). ``with_license=False`` stops before ``CCLI License #``, as a
    combined file prints it (rules 1.5, item 4).

    Raises:
        ComposeError: the license number is wanted and not set (see ``profile.ccli_license``).

    """
    parts: list[str] = []
    if song.ccli is not None:
        parts.append(f"CCLI Song # {song.ccli}")
    if song.copyright is not None:
        parts.append(f"{_COPYRIGHT_SIGN} {song.copyright}")
    if not parts:
        return None
    if with_license:
        try:
            parts.append(f"CCLI License # {ccli_license()}")
        except ValueError as error:
            raise ComposeError(str(error)) from error
    return " ".join(parts)


def missing_notes(song: Song) -> list[str]:
    """Return a note for each part of the header and CCLI line the source lacks (D10)."""
    notes: list[str] = []
    if song.composer is None:
        notes.append("no {composer}: the authors line is left out")
    if song.ccli is None and song.copyright is None:
        notes.append("no {meta: ccli} and no {copyright}: the CCLI line is left out")
    elif song.ccli is None:
        notes.append("no {meta: ccli}: the CCLI line has no song number")
    elif song.copyright is None:
        notes.append("no {copyright}: the CCLI line has no copyright")
    return notes


def title_lines(song: Song, sheet: SheetProfile, *, authors_break_italic: bool) -> list[Line]:
    """Return the title line and, when the source has a composer, the authors line.

    Raises:
        ComposeError: the source has no ``{title}``.

    """
    if song.title is None:
        raise ComposeError("the song source has no {title}")
    lines = [
        line_of([Run(song.title, sheet.title_pt, bold=True)], sheet.title_break_pt, break_bold=True)
    ]
    if song.composer is not None:
        lines.append(
            line_of(
                [Run(song.composer, sheet.authors_pt, italic=True)],
                sheet.authors_break_pt,
                break_italic=authors_break_italic,
            )
        )
    return lines


def roadmap_line(
    roadmap: str | None, tempo: str | None, sheet: SheetProfile, *, numbers: bool
) -> Line | None:
    """Return a chart's road map line, or None when it would be empty (rules 2.2).

    The road map bold, four spaces and the tempo, and on a numbers chart seven spaces and an
    empty bold ``Key:``. A part the source lacks is left out with the spaces before it.
    """
    size = sheet.body_pt
    runs: list[Run] = []
    if roadmap:
        runs.append(Run(roadmap, size, bold=True))
    if tempo:
        text = tempo.strip()
        if not text.lower().endswith("bpm"):
            text += " bpm"
        runs.append(Run((_TEMPO_GAP if runs else "") + text, size))
    if numbers:
        if runs:
            runs.append(Run(_KEY_GAP, size))
        runs.append(Run("Key: ", size, bold=True))
    return line_of(runs, sheet.spacer_pt) if runs else None


def closing_lines(lines: list[Line], song: Song, sheet: SheetProfile) -> list[Line]:
    """Return ``lines`` ended as every sheet ends (rules 1.5, 2.1).

    One spacer, the CCLI line in regular type with a break of its own size, then the
    paragraph mark as an empty spacer-size line. With no CCLI line the spacer is the mark.
    """
    ended = list(lines)
    if not ended or not is_blank(ended[-1]):
        ended.append(spacer(sheet))
    text = ccli_line(song)
    if text is not None:
        ended.append(line_of([Run(text, sheet.ccli_pt)], sheet.ccli_pt))
        ended.append(spacer(sheet))
    return ended
```

- [x] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_header.py -q --no-testmon`
Expected: PASS (23 tests).

- [x] **Step 5: Lint and type-check**

Run: `uv run ruff format --check . && uv run ruff check . && uv run lint-imports && uv run mypy`
Expected: no findings.

- [x] **Step 6: Commit**

```bash
git add src/songsheets/compose/header.py tests/unit/test_compose_header.py
```

```bash
git commit -m "feat(compose): build the header, road map line and CCLI line"
```

> **As built (`6ce09f9`):** diverged — a blank `{title}`, `{composer}`, `{meta: ccli}`, `{copyright}`, `{x_roadmap}` or `{tempo}` counts as missing; a tempo holding `bpm` in any capitals gets no second `bpm`; `_COPYRIGHT_SIGN` has a docstring; each header text is checked for characters a Word file cannot hold; reason: deep review part A Minor 1, 2 and 13 and part B Important 4, fixed in `c017f93` and `0fd71c7`.

---

### Task 5: Chord lines and lyric lines

Spec section 5 rules 1 to 3, 9, 10 and 11, D9, D24 and D28, and the source forms of section
4.1. `placement` does the arithmetic on widths handed to it; this module measures every
piece with `metrics` and builds the runs. The widths at 12 pt: a chord-line space is 3336, a
bold fine space at s pt is 278 x s, the spaced hyphen ` - ` is 10668. A chord's width is the
sum of its pieces: normal and superscript pieces bold at the body size (a superscript at 65%),
small words bold at the small-word size, the numbers flat sign from Segoe UI Symbol.

The source line is split like this: `words` is the lyric with trailing spaces and bars
removed. A mark before a letter of `words` is over that word (`break_at` when it is inside the
word); a mark or bar past `words` is a chord after the last word, wanted that many body spaces
past the words. An annotation past the words is a cue on the lyric line instead (decision 1).

**Files:**

- Create: `src/songsheets/compose/chordline.py`
- Test: `tests/unit/test_compose_chordline.py` (create)

**Interfaces:**

- Consumes: `chords.parse_letters`, `to_numbers`, `transpose`, `typeset`, `Piece`,
  `PieceStyle`; `placement.ChordSpot`, `LineSpec`, `Widths`, `layout_line`,
  `layout_chord_only`; `metrics.text_width`, `Face`; `profile.FINE_SPACE_SIZES_PT`,
  `MIN_CHORD_GAP_SPACES`, `SPACED_HYPHEN`, `SheetProfile`, `CHART`; Task 1's helpers.
- Produces:
  - `@dataclass(frozen=True) class Spelling: source_key: str; target_key: str | None` with
    `pieces(name: str) -> tuple[Piece, ...]` (`target_key=None` writes numbers)
  - `chord_runs(name, spelling, sheet) -> tuple[Run, ...]`
  - `sheet_widths(sheet) -> Widths`
  - `lyric_lines(line, spelling, sheet, where, notes) -> tuple[Line, ...]` (a chord line, when
    there is one, then the lyric line; appends placement's reports to `notes`)
  - `chords_only_line(line, spelling, sheet, where, notes) -> Line`
  - `note_line(text, spelling, sheet, labels, where) -> Line`
  - `cue_line(text, sheet) -> Line`

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_compose_chordline.py`:

```python
"""Unit tests for :mod:`songsheets.compose.chordline` (spec section 5, rows of 12.2)."""

import pytest

from songsheets.chordpro import Line as SourceLine
from songsheets.chordpro import LineKind
from songsheets.compose.chordline import (
    Spelling,
    chord_runs,
    chords_only_line,
    cue_line,
    lyric_lines,
    note_line,
    sheet_widths,
)
from songsheets.compose.model import ComposeError
from songsheets.compose.sections import sections
from songsheets.compose.text import SYMBOL_FONT, run_width
from songsheets.docx_io import Line, Run
from songsheets.placement import Widths
from songsheets.profile import ALLOWANCE, CHART
from tests.compose_helpers import chord_starts, song_of, text_of

FLAT_SIGN = chr(0x266D)
IN_G = Spelling("G", "G")
NUMBERS_IN_G = Spelling("G", None)
SPACE = 3336


def source_line(text: str) -> SourceLine:
    """Return the one line of a Lorem section holding ``text``."""
    song = song_of("{start_of_verse: Verse 1}", text, "{end_of_verse}")
    return sections(song)[0].lines[0]


def syllable_x(lyric: str, index: int) -> int:
    """Return where character ``index`` of a printed regular 12 pt lyric starts."""
    return run_width(Run(lyric[:index], 12)) if index else 0


class TestSpelling:
    """Tests of :meth:`songsheets.compose.chordline.Spelling.pieces`."""

    @pytest.mark.parametrize(
        ("spelling", "name", "expected"),
        [
            pytest.param(IN_G, "D/F#", "D/F#", id="same key keeps spelling"),
            pytest.param(Spelling("G", "A"), "D/F#", "E/G#", id="moved up a step"),
            pytest.param(NUMBERS_IN_G, "D/F#", "5/7", id="numbers"),
            pytest.param(Spelling("C", None), "Bb", FLAT_SIGN + "7", id="numbers flat sign"),
        ],
    )
    def test_spelled_for_the_sheet(self, spelling: Spelling, name: str, expected: str) -> None:
        """When a source chord is spelled, pieces should move it or count it from the key.

        Function under test: :meth:`songsheets.compose.chordline.Spelling.pieces`
        """
        # Arrange & Act
        pieces = spelling.pieces(name)

        # Assert
        assert "".join(piece.text for piece in pieces) == expected


class TestChordRuns:
    """Tests of :func:`songsheets.compose.chordline.chord_runs`."""

    def test_pieces_become_bold_runs(self) -> None:
        """When Fsus4 is typeset, chord_runs should give bold F, small sus, superscript 4.

        Function under test: :func:`songsheets.compose.chordline.chord_runs`
        """
        # Arrange & Act
        runs = chord_runs("Fsus4", IN_G, CHART)

        # Assert
        assert runs == (
            Run("F", 12, bold=True),
            Run("sus", 10, bold=True),
            Run("4", 12, bold=True, superscript=True),
        )

    def test_the_numbers_flat_sign_is_full_size_in_the_symbol_font(self) -> None:
        """When Bb is written in numbers in C, chord_runs should give a full-size flat sign.

        Function under test: :func:`songsheets.compose.chordline.chord_runs`
        """
        # Arrange & Act
        runs = chord_runs("Bb", Spelling("C", None), CHART)

        # Assert
        assert runs == (Run(FLAT_SIGN, 12, bold=True, font=SYMBOL_FONT), Run("7", 12, bold=True))


class TestSheetWidths:
    """Tests of :func:`songsheets.compose.chordline.sheet_widths`."""

    def test_chart_widths(self) -> None:
        """When a chart's widths are read, sheet_widths should give spec 12.2's numbers.

        Function under test: :func:`songsheets.compose.chordline.sheet_widths`
        """
        # Arrange & Act
        widths = sheet_widths(CHART)

        # Assert
        assert widths == Widths(
            space=3336,
            fine=((2, 556), (4, 1112), (6, 1668), (8, 2224), (10, 2780)),
            hyphen=10668,
        )


class TestLyricLines:
    """Tests of :func:`songsheets.compose.chordline.lyric_lines`."""

    def test_each_chord_sits_over_its_syllable(self) -> None:
        """When a line with chords inside words is built, each chord should be within 0.8 pt.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[G]Lorem ipsum dolor [G/B]sit am[C]et")
        notes: list[str] = []

        # Act
        chords, lyric = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", notes)

        # Assert
        printed = text_of(lyric)
        assert printed == "Lorem ipsum dolor sit amet"
        wanted = [0, printed.index("sit"), printed.index("et")]
        starts = [x for _, x in chord_starts(chords)]
        assert all(
            abs(x - syllable_x(printed, at)) <= ALLOWANCE
            for x, at in zip(starts, wanted, strict=True)
        )
        assert notes == []
        assert chords.break_bold and chords.break_size == 12
        assert lyric.runs == (Run("Lorem ipsum dolor sit amet", 12),)

    def test_a_line_with_no_chords_has_no_chord_line(self) -> None:
        """When a lyric line has no chord, lyric_lines should give the lyric line alone.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange & Act
        lines = lyric_lines(source_line("Lorem ipsum dolor"), IN_G, CHART, "Verse 1, line 1", [])

        # Assert
        assert lines == (Line((Run("Lorem ipsum dolor", 12),), 12),)

    def test_a_crowded_pair_on_neighboring_words_spreads_the_lyric(self) -> None:
        """When Fmaj7 is too wide for its word, lyric_lines should spread the words (rule 10).

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[Fmaj7]Lo, [G7]ipsum")
        notes: list[str] = []

        # Act
        chords, lyric = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", notes)

        # Assert
        printed = text_of(lyric)
        assert printed.startswith("Lo,  ")
        assert printed.endswith(" ipsum") and printed.count("\n") == 0
        second = chord_starts(chords)[1][1]
        assert abs(second - syllable_x(printed, printed.index("ipsum"))) <= ALLOWANCE
        assert notes == []

    def test_crowded_chords_inside_a_word_get_a_spaced_hyphen(self) -> None:
        """When two chords crowd one word on a line with room, a spaced hyphen should split it.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[Am7]Lo[Dsus4]rem ipsum")
        notes: list[str] = []

        # Act
        chords, lyric = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", notes)

        # Assert
        printed = text_of(lyric)
        assert printed.startswith("Lo - ")
        second = chord_starts(chords)[1][1]
        assert abs(second - syllable_x(printed, printed.index("rem"))) <= ALLOWANCE
        assert notes == []

    def test_a_lead_in_chord_indents_the_lyric(self) -> None:
        """When a line has a lead-in chord, lyric_lines should start it at the left edge.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[A7/C#] Lorem [D]ipsum")

        # Act
        chords, lyric = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])

        # Assert
        printed = text_of(lyric)
        starts = chord_starts(chords)
        assert starts[0] == ("A7/C#", 0)
        assert printed.startswith("  ") and printed.lstrip() == "Lorem ipsum"
        assert syllable_x(printed, printed.index("L")) > 0
        assert abs(starts[1][1] - syllable_x(printed, printed.index("ipsum"))) <= ALLOWANCE

    def test_chords_past_the_words_keep_their_distance_and_runs_one_space(self) -> None:
        """When chords follow the last word, lyric_lines should place them past the words.

        A run typed one space apart stays one space apart, bars included (D28).

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[G]Lorem   [A] [E] | [D]")

        # Act
        chords, lyric = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])

        # Assert
        assert text_of(lyric) == "Lorem"
        assert text_of(chords).endswith("A E | D")
        start_of_a = chord_starts(chords)[1][1]
        assert start_of_a >= run_width(Run("Lorem", 12)) + 2 * SPACE - ALLOWANCE

    def test_a_cue_after_the_words_is_on_the_lyric_line(self) -> None:
        """When an annotation follows the words, lyric_lines should print it after the lyric.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[C]Dolor sit amet lorem    [*cresc.]")

        # Act
        _, lyric = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])

        # Assert
        assert lyric.runs == (
            Run("Dolor sit amet lorem    ", 12),
            Run("cresc.", 11, bold=True, italic=True),
        )

    def test_a_cue_typed_close_still_gets_two_spaces(self) -> None:
        """When an annotation is typed right after the words, it should still be two spaces on.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[C]Dolor sit[*^unus ictus]")

        # Act
        _, lyric = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])

        # Assert
        assert text_of(lyric) == "Dolor sit  ^unus ictus"

    def test_a_bar_over_the_words_is_a_bar_not_a_cue(self) -> None:
        """When an annotation is exactly a bar, lyric_lines should print a bold body-size bar.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[G]Lorem [*|]ipsum")

        # Act
        chords, lyric = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])

        # Assert
        bar_runs = [run for run in chords.runs if "|" in run.text]
        assert text_of(chords).split() == ["G", "|"]
        assert bar_runs
        assert all(run.bold and not run.italic and run.size == 12 for run in bar_runs)
        assert text_of(lyric) == "Lorem ipsum"

    def test_a_cue_inside_the_words_is_placed_like_a_chord(self) -> None:
        """When an annotation sits inside the words, it should be on the chord line, italic.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[G]Lorem [*cresc.]ipsum")

        # Act
        chords, _ = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])

        # Assert
        assert Run("cresc.", 11, bold=True, italic=True) in chords.runs

    def test_a_chord_that_cannot_be_read_names_the_line(self) -> None:
        """When a chord name is not supported, lyric_lines should name the line, not its words.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[CM]Lorem ipsum")

        # Act & Assert
        with pytest.raises(ComposeError, match=r"^Verse 1, line 1: .*capital M"):
            lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])

    def test_a_character_with_no_width_names_the_line(self) -> None:
        """When a lyric holds a character in neither font, lyric_lines should name the line.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line(f"[G]Lorem {chr(0x1F600)} ipsum")

        # Act & Assert
        with pytest.raises(ComposeError, match=r"^Verse 1, line 1: no width for"):
            lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])

    def test_a_line_wider_than_the_column_is_reported(self) -> None:
        """When a line is wider than the column, lyric_lines should report it and not cut it.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        words = " ".join(["Lorem ipsum dolor sit amet"] * 4)
        notes: list[str] = []

        # Act
        lines = lyric_lines(source_line(f"[G]{words}"), IN_G, CHART, "Verse 1, line 1", notes)

        # Assert
        assert len(lines) == 2
        assert notes == ["Verse 1, line 1: the line is wider than the column and is not cut"]


class TestChordsOnlyLine:
    """Tests of :func:`songsheets.compose.chordline.chords_only_line`."""

    def test_chords_and_bars_are_one_space_apart(self) -> None:
        """When a chord-only line is built, chords_only_line should space items by one space.

        Function under test: :func:`songsheets.compose.chordline.chords_only_line`
        """
        # Arrange
        line = source_line("[A] [E] | [D]")
        assert line.kind is LineKind.CHORDS_ONLY

        # Act
        printed = chords_only_line(line, IN_G, CHART, "Intro, line 1", [])

        # Assert
        assert printed == Line((Run("A E | D", 12, bold=True),), 12, True, False)

    def test_numbers_and_a_cue(self) -> None:
        """When a chord-only line is numbered and ends in a cue, the cue should be two spaces on.

        Function under test: :func:`songsheets.compose.chordline.chords_only_line`
        """
        # Arrange
        line = source_line("[G] [C] [*cresc.]")

        # Act
        printed = chords_only_line(line, NUMBERS_IN_G, CHART, "Intro, line 1", [])

        # Assert
        assert printed.runs == (
            Run("1 4  ", 12, bold=True),
            Run("cresc.", 11, bold=True, italic=True),
        )


class TestNoteLine:
    """Tests of :func:`songsheets.compose.chordline.note_line`."""

    def test_label_bold_italic_description_italic_section_name_bold(self) -> None:
        """When an instrumental note is built, note_line should follow rules 2.7.

        Function under test: :func:`songsheets.compose.chordline.note_line`
        """
        # Arrange & Act
        line = note_line(
            "instrumental: organ, last two lines of Bridge",
            IN_G,
            CHART,
            ("Verse 1", "Bridge"),
            "a note",
        )

        # Assert
        assert line == Line(
            (
                Run("instrumental:", 12, bold=True, italic=True),
                Run(" organ, last two lines of ", 12, italic=True),
                Run("Bridge", 12, bold=True, italic=True),
            ),
            12,
        )

    def test_bracketed_chords_are_bold_not_italic_and_spelled(self) -> None:
        """When a note holds chords, note_line should print them bold, in the sheet's spelling.

        Function under test: :func:`songsheets.compose.chordline.note_line`
        """
        # Arrange & Act
        line = note_line("intro: [G] [C] [D] x2", NUMBERS_IN_G, CHART, (), "a note")

        # Assert
        assert line.runs == (
            Run("intro:", 12, bold=True, italic=True),
            Run(" ", 12, italic=True),
            Run("1", 12, bold=True),
            Run(" ", 12, italic=True),
            Run("4", 12, bold=True),
            Run(" ", 12, italic=True),
            Run("5", 12, bold=True),
            Run(" x2", 12, italic=True),
        )


class TestCueLine:
    """Tests of :func:`songsheets.compose.chordline.cue_line`."""

    def test_a_cue_on_its_own_line(self) -> None:
        """When a cue stands alone, cue_line should print it bold italic at 11 pt.

        Function under test: :func:`songsheets.compose.chordline.cue_line`
        """
        # Arrange & Act
        line = cue_line("piano only", CHART)

        # Assert
        assert line == Line((Run("piano only", 11, bold=True, italic=True),), 12)
```

- [x] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_chordline.py -q --no-testmon`
Expected: FAIL with `ModuleNotFoundError: No module named 'songsheets.compose.chordline'`.

- [x] **Step 3: Write `chordline.py`**

Create `src/songsheets/compose/chordline.py`:

```python
"""A chart's chord and lyric lines: chords spelled for the sheet, measured, then placed.

Spec section 5 rules 1 to 3, 9 to 11, and the source forms of section 4.1. ``placement`` does
the arithmetic on widths; this module measures with ``metrics`` and builds the runs.
"""

import re
from bisect import bisect_right
from dataclasses import dataclass

from songsheets import chordpro
from songsheets.chords import Piece, PieceStyle, parse_letters, to_numbers, transpose, typeset
from songsheets.compose.model import ComposeError
from songsheets.compose.text import SYMBOL_FONT, cue_runs, line_of, run_width
from songsheets.docx_io import Line, Run
from songsheets.metrics import Face, text_width
from songsheets.placement import ChordSpot, LineSpec, Widths, layout_chord_only, layout_line
from songsheets.profile import (
    FINE_SPACE_SIZES_PT,
    MIN_CHORD_GAP_SPACES,
    SPACED_HYPHEN,
    SheetProfile,
)

_BRACKET = re.compile(r"\[([^\]]*)\]")


@dataclass(frozen=True)
class Spelling:
    """How one stretch of a chart writes the source's letter chords.

    ``source_key`` is the key the chords are written in there; ``target_key`` is the key to
    write them in, or None to write them in numbers.
    """

    source_key: str
    target_key: str | None

    def pieces(self, name: str) -> tuple[Piece, ...]:
        """Return chord ``name`` spelled for the sheet and split into typeset pieces.

        Raises:
            ChordError: the name is not a supported chord, or cannot be spelled in the key.

        """
        chord = parse_letters(name)
        if self.target_key is None:
            return typeset(to_numbers(chord, self.source_key))
        return typeset(transpose(chord, self.source_key, self.target_key))


def chord_runs(name: str, spelling: Spelling, sheet: SheetProfile) -> tuple[Run, ...]:
    """Return a chord as runs: bold at the body size, small words at the small size (2.4)."""
    runs: list[Run] = []
    for piece in spelling.pieces(name):
        size = sheet.body_pt
        if piece.style is PieceStyle.SMALL:
            if sheet.small_word_pt is None:
                raise ComposeError(f"the {sheet.name} sheet has no size for small chord words")
            size = sheet.small_word_pt
        runs.append(
            Run(
                piece.text,
                size,
                bold=True,
                superscript=piece.style is PieceStyle.SUPERSCRIPT,
                font=SYMBOL_FONT if piece.symbol_font else "Arial",
            )
        )
    return tuple(runs)


def sheet_widths(sheet: SheetProfile) -> Widths:
    """Return the spacing widths of a chart: chord-line spaces, fine spaces, spaced hyphen."""
    return Widths(
        space=text_width(" ", sheet.body_pt, Face.BOLD),
        fine=tuple((size, text_width(" ", size, Face.BOLD)) for size in FINE_SPACE_SIZES_PT),
        hyphen=text_width(SPACED_HYPHEN, sheet.body_pt),
    )


def _cue_size(sheet: SheetProfile) -> float:
    """Return the sheet's cue size, which a chart always has."""
    if sheet.cue_pt is None:
        raise ComposeError(f"the {sheet.name} sheet has no cue size")
    return sheet.cue_pt


@dataclass(frozen=True)
class _Item:
    """Something on the chord line: a chord, a bar or a cue, before lyric character ``index``."""

    index: int
    runs: tuple[Run, ...]


def _settle(words: str, index: int) -> int:
    """Move a mark that sits on a space to the start of the next word (or past the words)."""
    while index < len(words) and words[index] == " ":
        index += 1
    return index


def _word_starts(words: str) -> tuple[int, ...]:
    """Return the index of each word's first letter."""
    return tuple(
        index
        for index, letter in enumerate(words)
        if letter != " " and (index == 0 or words[index - 1] == " ")
    )


def lyric_lines(
    line: chordpro.Line,
    spelling: Spelling,
    sheet: SheetProfile,
    where: str,
    notes: list[str],
) -> tuple[Line, ...]:
    """Return a lyric line's chord line (when it has chords) and its lyric line.

    Chords over words sit over their syllables (rules 1 to 3, 9, 10); a chord or bar after the
    last word is placed as many spaces past the words as the source has characters past them
    (rule 8's distance), and one space after the chord before it when crowded (D28). An
    annotation inside the words is a cue placed like a chord, except ``[*|]``, a bar over the
    words, which prints as a bold body-size bar; one after the words is a cue at
    the end of the lyric line, after the spaces typed before it, at least two. A lead-in chord
    indents the lyric (rule 11). A line with no chord line item prints its lyric line alone.

    ``where`` names the line in notes and errors (``Verse 1, line 3``), never by its words.

    Raises:
        ComposeError: a chord cannot be spelled, a character has no width, or no lead-in
            indent works; the message starts with ``where``.

    """
    try:
        return _lyric_lines(line, spelling, sheet, where, notes)
    except ComposeError:
        raise
    except ValueError as error:
        raise ComposeError(f"{where}: {error}") from error


def _lyric_lines(
    line: chordpro.Line,
    spelling: Spelling,
    sheet: SheetProfile,
    where: str,
    notes: list[str],
) -> tuple[Line, ...]:
    """Do the work of :func:`lyric_lines`; errors are named by the caller."""
    body = sheet.body_pt
    lyric = line.lyric
    words = lyric.rstrip(" |")
    items: list[_Item] = []
    cues: list[tuple[int, str]] = []
    bars = [index for index in range(len(words), len(lyric)) if lyric[index] == "|"]
    for mark in line.chords:
        if mark.annotation and mark.text == "|":
            # [*|], a bar over the words (the importers plan writes it): printed as a bar,
            # bold at the body size like a bar after the words, never as a cue (decision 1).
            items.append(_Item(_settle(words, mark.index), (Run("|", body, bold=True),)))
            continue
        if mark.annotation and mark.index >= len(words):
            marks_before = [other.index for other in line.chords if other.index < mark.index]
            bars_before = [bar + 1 for bar in bars if bar < mark.index]
            start = max([len(words), *marks_before, *bars_before])
            cues.append((mark.index - start, mark.text))
            continue
        if mark.annotation:
            mark_runs = tuple(cue_runs(mark.text, _cue_size(sheet)))
        else:
            mark_runs = chord_runs(mark.text, spelling, sheet)
        items.append(_Item(_settle(words, mark.index), mark_runs))
    items.extend(_Item(index, (Run("|", body, bold=True),)) for index in bars)
    items.sort(key=lambda item: item.index)
    lead = None if line.lead_in is None else chord_runs(line.lead_in.text, spelling, sheet)
    if not items and lead is None:
        return (line_of(_lyric_runs(words, cues, sheet), body),)
    starts = _word_starts(words)
    space = text_width(" ", body)
    words_width = text_width(words, body)
    spots: list[ChordSpot] = []
    for item in items:
        width = sum(run_width(run) for run in item.runs)
        if item.index < len(words):
            word = bisect_right(starts, item.index) - 1
            break_at = item.index if item.index > starts[word] else None
            offset = text_width(words[: item.index], body)
            spots.append(ChordSpot(width, offset, word, break_at))
        else:
            past = words_width + (item.index - len(words)) * space
            spots.append(ChordSpot(width, past, None))
    spec = LineSpec(
        lyric=words,
        chords=tuple(spots),
        word_starts=starts,
        lyric_width=words_width,
        space_lyric=space,
        column=sheet.column_width,
        lead_in=None if lead is None else sum(run_width(run) for run in lead),
    )
    layout = layout_line(spec, sheet_widths(sheet))
    notes.extend(f"{where}: {report}" for report in layout.reports)
    if layout.width > sheet.column_width:
        notes.append(f"{where}: the line is wider than the column and is not cut")
    runs: list[Run] = list(lead or ())
    for item, placed in zip(items, layout.chords, strict=True):
        runs.append(Run(" " * placed.gap.spaces, body, bold=True))
        if placed.gap.fine_pt is not None:
            runs.append(Run(" ", placed.gap.fine_pt, bold=True))
        runs.extend(item.runs)
    return (
        line_of(runs, body, break_bold=True),
        line_of(_lyric_runs(layout.lyric, cues, sheet), body),
    )


def _lyric_runs(text: str, cues: list[tuple[int, str]], sheet: SheetProfile) -> list[Run]:
    """Return the lyric in regular type, then each end-of-line cue after its spaces."""
    runs = [Run(text, sheet.body_pt)]
    for typed, cue in cues:
        runs.append(Run(" " * max(MIN_CHORD_GAP_SPACES, typed), sheet.body_pt))
        runs.extend(cue_runs(cue, _cue_size(sheet)))
    return runs


def chords_only_line(
    line: chordpro.Line,
    spelling: Spelling,
    sheet: SheetProfile,
    where: str,
    notes: list[str],
) -> Line:
    """Return a chord-only line: chords and bars one space apart, bold (rules 2.4, item 3).

    An annotation token (``*cresc.``) is a cue two spaces after what comes before it.

    Raises:
        ComposeError: a chord cannot be spelled or measured; the message starts with ``where``.

    """
    body = sheet.body_pt
    try:
        items: list[tuple[bool, tuple[Run, ...]]] = []
        for token in line.tokens:
            if token == "|":
                items.append((False, (Run("|", body, bold=True),)))
            elif token.startswith("*"):
                items.append((True, tuple(cue_runs(token[1:], _cue_size(sheet)))))
            else:
                items.append((False, chord_runs(token, spelling, sheet)))
        widths = tuple(sum(run_width(run) for run in runs) for _, runs in items)
        gaps = layout_chord_only(widths)
    except ComposeError:
        raise
    except ValueError as error:
        raise ComposeError(f"{where}: {error}") from error
    runs: list[Run] = []
    for (is_cue, item_runs), gap in zip(items, gaps, strict=True):
        spaces = MIN_CHORD_GAP_SPACES if is_cue and runs else gap.spaces
        runs.append(Run(" " * spaces, body, bold=True))
        runs.extend(item_runs)
    space = text_width(" ", body, Face.BOLD)
    if sum(widths) + space * (len(widths) - 1) > sheet.column_width:
        notes.append(f"{where}: the chord line is wider than the column and is not cut")
    return line_of(runs, body, break_bold=True)


def note_line(
    text: str, spelling: Spelling, sheet: SheetProfile, labels: tuple[str, ...], where: str
) -> Line:
    """Return an intro, instrumental or outro note at the body size (rules 2.7).

    The label up to the first colon is bold italic; the rest italic, with any section label of
    the song bold italic; each bracketed chord is bold, not italic, spelled for the sheet.

    Raises:
        ComposeError: a chord cannot be spelled; the message starts with ``where``.

    """
    size = sheet.body_pt
    runs: list[Run] = []
    head, colon, rest = text.partition(":")
    if colon and "[" not in head:
        runs.append(Run(head + colon, size, bold=True, italic=True))
        text = rest
    position = 0
    try:
        for found in _BRACKET.finditer(text):
            runs.extend(_note_words(text[position : found.start()], size, labels))
            runs.extend(chord_runs(found.group(1), spelling, sheet))
            position = found.end()
    except ComposeError:
        raise
    except ValueError as error:
        raise ComposeError(f"{where}: {error}") from error
    runs.extend(_note_words(text[position:], size, labels))
    return line_of(runs, size)


def _note_words(text: str, size: float, labels: tuple[str, ...]) -> list[Run]:
    """Return a note's words in italic, each section label in bold italic."""
    if not labels:
        return [Run(text, size, italic=True)]
    names = "|".join(re.escape(label) for label in sorted(set(labels), key=len, reverse=True))
    pattern = re.compile(rf"(?<!\w)(?:{names})(?!\w)")
    runs: list[Run] = []
    position = 0
    for found in pattern.finditer(text):
        runs.append(Run(text[position : found.start()], size, italic=True))
        runs.append(Run(found.group(0), size, bold=True, italic=True))
        position = found.end()
    runs.append(Run(text[position:], size, italic=True))
    return runs


def cue_line(text: str, sheet: SheetProfile) -> Line:
    """Return a cue on a line of its own: bold italic at the cue size (rules 2.5)."""
    return line_of(cue_runs(text, _cue_size(sheet)), sheet.body_pt)
```

- [x] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_chordline.py -q --no-testmon`
Expected: PASS (25 tests).

- [x] **Step 5: Lint and type-check**

Run: `uv run ruff format --check . && uv run ruff check . && uv run lint-imports && uv run mypy`
Expected: no findings.

- [x] **Step 6: Commit**

```bash
git add src/songsheets/compose/chordline.py tests/unit/test_compose_chordline.py
```

```bash
git commit -m "feat(compose): spell, measure and place a chart's chord lines"
```

> **As built (`837cf8e`):** diverged — the width of the finished lyric line (cues included) and of the finished chord line (two spaces before a cue) is compared with the column, in every path; the off-syllable report reaches the notes without the quoted words; the error-wrapping block is one `_named` helper; text a Word file cannot hold is refused with its place and code point; reason: deep review part B Important 2, 3 and 4 and Minor 3 and 5, fixed in `4500d1d`.

---

### Task 6: Numbers charts and keyed charts

Rules section 2; spec 4.1 (key change row), D12 (layout of a song that changes key), D27
(`--skip`), D10 (missing parts). A chart is one paragraph; a song that changes key is two,
the second starting with a column break (`docx_io` allows one only at a paragraph's start).

The key-change layout (rules 2.4, items 1b and 1c): column one holds the header and every
section before the first `{key}` change; column two starts with one empty line for each
header line at that line's text size (title, authors, road map line) and one for each intro
note, then one spacer, so its first label sits level with column one's; the first section
printed in each new key carries the key-change cue, joined to its own cue by a semicolon:
`modulate to <key>` on a keyed chart, the distance (`modulate up a whole step`) on a numbers
chart (decision 6). The CCLI line ends column two. The distance cue (`_modulate_cue`), the
same-key error in `_source_keys` and their tests came after the rest of this plan's code was
run and were not run themselves.

**Files:**

- Create: `src/songsheets/compose/chart.py`
- Test: `tests/unit/test_compose_chart.py` (create)

**Interfaces:**

- Consumes: `chords.Chord`, `ChordError`, `check_key`, `to_letters`, `to_numbers`;
  `docx_io.Document`, `Paragraph`, `from_bytes`, `to_bytes`; `profile.CHART`; Tasks 1 to 5.
- Produces:
  - `numbers_chart(song, *, skip=(), key_change_columns=True) -> Built`
  - `keyed_chart(song, keys: tuple[str, ...], *, skip=(), key_change_columns=True) -> Built`

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_compose_chart.py`:

```python
"""Unit tests for :mod:`songsheets.compose.chart` (rules section 2; spec 4.1, D12, D27)."""

import re

import pytest

from songsheets.compose.chart import keyed_chart, numbers_chart
from songsheets.compose.model import ComposeError
from songsheets.compose.text import run_width
from songsheets.docx_io import Line, Run, from_bytes, to_bytes
from songsheets.profile import ALLOWANCE
from tests.compose_helpers import (  # noqa: F401
    LICENSE,
    all_lines,
    chord_starts,
    lorem_license,
    song_of,
    text_of,
    texts,
)

pytestmark = pytest.mark.usefixtures("lorem_license")

FLAT_SIGN = chr(0x266D)

LOREM = (
    "{title: Lorem Ipsum}",
    "{composer: Dolor Sit, Amet Lorem}",
    "{copyright: 0000 Lorem Ipsum Publishing}",
    "{meta: ccli 0000000}",
    "{key: G}",
    "{tempo: 64}",
    "{x_roadmap: I-V1-C-B-C}",
    "{comment_italic: intro: [G] [C] [D] x2}",
    "{start_of_verse: Verse 1}",
    "{comment_italic: lorem solum}",
    "[G]Lorem ipsum dolor [G/B]sit am[C]et",
    "[Em]Ut enim ad [C]minim [*cresc.]",
    "{end_of_verse}",
    "{start_of_chorus}",
    "[C]Dolor [D]sit amet [Em]lorem",
    "[A] [E] | [F]",
    "{end_of_chorus}",
    "{start_of_bridge}",
    "[Am]Excepteur sint [F]occaecat",
    "{end_of_bridge}",
)
"""A Lorem source with an intro note, a cue after a label, an annotation and a chord-only line."""

KEY_CHANGE = (
    "{title: Lorem Ipsum}",
    "{composer: Dolor Sit}",
    "{meta: ccli 0000000}",
    "{key: G}",
    "{x_roadmap: V1-C-C}",
    "{start_of_verse: Verse 1}",
    "[G]Lorem ipsum [C]dolor",
    "{end_of_verse}",
    "{start_of_chorus}",
    "[C]Dolor sit [D]amet",
    "{end_of_chorus}",
    "{key: A}",
    "{start_of_chorus}",
    "[D]Dolor sit [E]amet",
    "{end_of_chorus}",
)
"""Only the last chorus follows the key change, written again in A (D12)."""

SAME_KEY = "Chorus: {key: G} names the key already in force, so there is no key change"
"""The error for a second {key} that names the key already in force (decision 6)."""


class TestNumbersChart:
    """Tests of :func:`songsheets.compose.chart.numbers_chart`."""

    def test_the_house_layout(self) -> None:
        """When a Lorem source is built in numbers, numbers_chart should follow rules 2.1 to 2.7.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = song_of(*LOREM)

        # Act
        built = numbers_chart(song)

        # Assert
        lines = texts(built.document)
        assert lines[:4] == [
            "Lorem Ipsum",
            "Dolor Sit, Amet Lorem",
            "I-V1-C-B-C    64 bpm       Key: ",
            "",
        ]
        assert lines[4] == "intro: 1 4 5 x2"
        assert lines[5] == "Verse 1  lorem solum"
        assert lines[6].startswith("1") and lines[7] == "Lorem ipsum dolor sit amet"
        assert lines[9] == "Ut enim ad minim  cresc."
        assert lines[10] == ""
        assert "2 6 | " + FLAT_SIGN + "7" in lines
        assert lines[-3:] == [
            "",
            f"CCLI Song # 0000000 © 0000 Lorem Ipsum Publishing CCLI License # {LICENSE}",
            "",
        ]
        assert built.notes == ()

    def test_one_paragraph_with_house_spacing_and_page(self) -> None:
        """When a single-key chart is built, it should be one paragraph, single spaced.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange & Act
        document = numbers_chart(song_of(*LOREM)).document

        # Assert
        assert len(document.paragraphs) == 1
        paragraph = document.paragraphs[0]
        assert (paragraph.spacing_after, paragraph.line_spacing) == (0, 240)
        assert paragraph.lines[-1] == Line((), 7)
        assert document.page.columns == 2 and document.page.margin_bottom == 288
        assert from_bytes(to_bytes(document)) == document

    def test_numbers_restart_from_one_after_a_key_change(self) -> None:
        """When the key changes, numbers_chart should count from the new key: D in A... is 4.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange & Act
        lines = texts(numbers_chart(song_of(*KEY_CHANGE)).document)

        # Assert
        second = lines.index("Chorus  modulate up a whole step")
        assert lines[second + 1].split() == ["4", "5"]

    @pytest.mark.parametrize(
        ("second", "cue"),
        [
            pytest.param("A", "modulate up a whole step", id="G to A"),
            pytest.param("Ab", "modulate up a half step", id="G to Ab"),
            pytest.param("C", "modulate up 5 half steps", id="G to C"),
            pytest.param("Db", "modulate up 6 half steps", id="G to Db"),
            pytest.param("D", "modulate down 5 half steps", id="G to D"),
            pytest.param("F", "modulate down a whole step", id="G to F"),
            pytest.param("F#", "modulate down a half step", id="G to F#"),
        ],
    )
    def test_a_key_change_cue_names_the_distance(self, second: str, cue: str) -> None:
        """When the key changes, numbers_chart should name the distance in the cue, not a key.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        lines = [line if line != "{key: A}" else f"{{key: {second}}}" for line in KEY_CHANGE]

        # Act
        printed = texts(numbers_chart(song_of(*lines)).document)

        # Assert
        assert f"Chorus  {cue}" in printed
        assert not any("modulate to" in line for line in printed)

    def test_a_second_key_the_same_as_the_first_is_refused(self) -> None:
        """When the second {key} names the key in force, numbers_chart should stop and say so.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        lines = [line if line != "{key: A}" else "{key: G}" for line in KEY_CHANGE]

        # Act & Assert
        with pytest.raises(ComposeError, match=re.escape(SAME_KEY)):
            numbers_chart(song_of(*lines))

    def test_a_words_only_source_has_no_chart(self) -> None:
        """When the source has no chords, numbers_chart should stop and say so.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}", "{start_of_verse: Verse 1}", "Lorem ipsum", "{end_of_verse}"
        )

        # Act & Assert
        with pytest.raises(ComposeError, match="no chords"):
            numbers_chart(song)

    def test_a_minor_key_names_the_relative_major(self) -> None:
        """When the source says {key: Bm}, numbers_chart should stop and name D.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}",
            "{key: Bm}",
            "{start_of_verse: Verse 1}",
            "[Bm]Lorem",
            "{end_of_verse}",
        )

        # Act & Assert
        with pytest.raises(ComposeError, match="relative major D"):
            numbers_chart(song)

    @pytest.mark.parametrize(("second", "major"), [("F#m", "A"), ("Bbm", "Db")])
    def test_a_minor_second_key_names_its_relative_major(self, second: str, major: str) -> None:
        """When the second key is minor, numbers_chart should stop and name its relative major.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        lines = [line if line != "{key: A}" else f"{{key: {second}}}" for line in KEY_CHANGE]

        # Act & Assert
        with pytest.raises(ComposeError, match=f"relative major {major}"):
            numbers_chart(song_of(*lines))

    def test_missing_details_are_left_out_and_named(self) -> None:
        """When the source has no CCLI details, road map or tempo, they should be left out.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}", "{key: G}", "{start_of_verse: Verse 1}", "[G]Lorem", "{end_of_verse}"
        )

        # Act
        built = numbers_chart(song)

        # Assert
        assert texts(built.document) == ["Lorem", "Key: ", "", "Verse 1", "1", "Lorem", ""]
        assert built.notes == (
            "no {composer}: the authors line is left out",
            "no {meta: ccli} and no {copyright}: the CCLI line is left out",
            "no {x_roadmap}: the road map is left out",
            "no {tempo}: the tempo is left out",
        )


class TestKeyedChart:
    """Tests of :func:`songsheets.compose.chart.keyed_chart`."""

    @pytest.mark.parametrize("key", ["Bb", "F#", "E"])
    def test_every_chord_over_a_word_is_within_the_allowance(self, key: str) -> None:
        """When the source is built in Bb, F# and E, no chord should be reported off its syllable.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange & Act
        built = keyed_chart(song_of(*LOREM), (key,))

        # Assert
        assert built.notes == ()

    def test_the_first_chord_line_in_a_new_key(self) -> None:
        """When the source in G is built in A, keyed_chart should respace the moved chords.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange & Act
        lines = all_lines(keyed_chart(song_of(*LOREM), ("A",)).document)

        # Assert
        chords = lines[6]
        lyric = text_of(lines[7])
        assert [name for name, _ in chord_starts(chords)] == ["A", "A/C#", "D"]
        sit = chord_starts(chords)[1][1]
        assert abs(sit - _x(lyric, lyric.index("sit"))) <= ALLOWANCE
        assert lines[3] == Line((), 7)
        assert texts(keyed_chart(song_of(*LOREM), ("A",)).document)[2] == "I-V1-C-B-C    64 bpm"

    def test_skipping_the_bridge_drops_it_and_its_road_map_letters(self) -> None:
        """When the bridge is skipped, keyed_chart should drop it and say what it dropped.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange & Act
        built = keyed_chart(song_of(*LOREM), ("G",), skip=("Bridge",))

        # Assert
        lines = texts(built.document)
        assert lines[2] == "I-V1-C-C    64 bpm"
        assert "Bridge" not in lines
        assert built.notes == ("dropped Bridge: Excepteur sint ...",)

    @pytest.mark.parametrize(
        ("keys", "message"),
        [
            pytest.param(("G", "A", "B"), "give one key, or two", id="three keys"),
            pytest.param((), "give one key, or two", id="no key"),
            pytest.param(
                ("G", "A"), "two keys need a song source with two", id="two keys, one {key}"
            ),
            pytest.param(("H",), "not a major key", id="not a key"),
        ],
    )
    def test_bad_keys_are_refused(self, keys: tuple[str, ...], message: str) -> None:
        """When the keys asked for do not fit the source, keyed_chart should refuse.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match=message):
            keyed_chart(song_of(*LOREM), keys)

    def test_a_key_change_puts_the_new_key_in_column_two(self) -> None:
        """When only the last chorus follows {key: A}, it should sit alone in column two.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange & Act
        built = keyed_chart(song_of(*KEY_CHANGE), ("G", "A"))

        # Assert
        first, second = built.document.paragraphs
        assert not first.column_break_before and second.column_break_before
        one = [text_of(line) for line in first.lines]
        two = [text_of(line) for line in second.lines]
        assert "Chorus" in one and "Chorus  modulate to A" not in one
        assert two[:5] == ["", "", "", "", "Chorus  modulate to A"]
        assert [line.break_size for line in second.lines[:4]] == [16, 10, 12, 7]
        assert two[5].split() == ["D", "E"]
        assert built.notes == (
            "no {copyright}: the CCLI line has no copyright",
            "no {tempo}: the tempo is left out",
        )

    def test_one_key_moves_both_keys_by_the_same_distance(self) -> None:
        """When a source in G then A is built in A, keyed_chart should write A then B.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange & Act
        lines = texts(keyed_chart(song_of(*KEY_CHANGE), ("A",)).document)

        # Assert
        second = lines.index("Chorus  modulate to B")
        assert lines[second + 1].split() == ["E", "F#"]

    def test_a_second_key_the_same_as_the_first_is_refused(self) -> None:
        """When the second {key} names the key in force, keyed_chart should stop and say so.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        lines = [line if line != "{key: A}" else "{key: G}" for line in KEY_CHANGE]

        # Act & Assert
        with pytest.raises(ComposeError, match=re.escape(SAME_KEY)):
            keyed_chart(song_of(*lines), ("A",))

    def test_straight_down_has_the_cue_and_no_column_break(self) -> None:
        """When asked not to use columns, keyed_chart should run the song straight down.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange & Act
        built = keyed_chart(song_of(*KEY_CHANGE), ("G", "A"), key_change_columns=False)

        # Assert
        assert len(built.document.paragraphs) == 1
        assert "Chorus  modulate to A" in texts(built.document)

    @pytest.mark.parametrize(
        ("skip", "choruses"),
        [
            pytest.param(("Chorus",), ["Chorus  modulate to A"], id="drops only the G chorus"),
            pytest.param(("Chorus", "Chorus#2"), [], id="drops both"),
        ],
    )
    def test_skip_names_one_copy_or_both(self, skip: tuple[str, ...], choruses: list[str]) -> None:
        """When --skip names Chorus or both copies, keyed_chart should follow D27.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange & Act
        lines = texts(keyed_chart(song_of(*KEY_CHANGE), ("G", "A"), skip=skip).document)

        # Assert
        assert [line for line in lines if line.startswith("Chorus")] == choruses

    def test_a_reading_prints_its_text_with_no_chord_line(self) -> None:
        """When a Reading section is built, the chart should print label and text in regular type.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}",
            "{key: G}",
            "{start_of_verse: Verse 1}",
            "[G]Lorem ipsum",
            "{end_of_verse}",
            "{start_of_verse: Reading}",
            "Dolor sit amet",
            "{end_of_verse}",
        )

        # Act
        lines = all_lines(keyed_chart(song, ("G",)).document)

        # Assert
        at = [text_of(line) for line in lines].index("Reading")
        assert lines[at + 1] == Line((Run("Dolor sit amet", 12),), 12)
        assert lines[at + 2] == Line((), 7)

    def test_words_before_the_first_label_are_printed_and_noted(self) -> None:
        """When words come before the first section, keyed_chart should print and note them.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        song = song_of(*LOREM[:8], "[G]Lorem ipsum dolor", *LOREM[8:])

        # Act
        built = keyed_chart(song, ("G",))

        # Assert
        assert any(text.startswith("Lorem ipsum dolor") for text in texts(built.document))
        assert built.notes == ("words before the first section label, printed with no label",)

    def test_a_capo_directive_changes_nothing(self) -> None:
        """When the source holds {capo: 2}, the chart should be the same as without it.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        with_capo = song_of(*LOREM[:5], "{capo: 2}", *LOREM[5:])

        # Act & Assert
        assert keyed_chart(with_capo, ("G",)) == keyed_chart(song_of(*LOREM), ("G",))


def _x(lyric: str, index: int) -> int:
    """Return where character ``index`` of a regular 12 pt lyric starts."""
    return run_width(Run(lyric[:index], 12)) if index else 0
```

- [x] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_chart.py -q --no-testmon`
Expected: FAIL with `ModuleNotFoundError: No module named 'songsheets.compose.chart'`.

- [x] **Step 3: Write `chart.py`**

Create `src/songsheets/compose/chart.py`:

```python
"""Numbers charts and keyed charts (rules document section 2; spec 4.1, D12, D27)."""

from songsheets.chordpro import Line as SourceLine
from songsheets.chordpro import LineKind, Section, SectionKind, Song
from songsheets.chords import Chord, ChordError, check_key, to_letters, to_numbers
from songsheets.compose.chordline import (
    Spelling,
    chords_only_line,
    cue_line,
    lyric_lines,
    note_line,
)
from songsheets.compose.header import (
    closing_lines,
    missing_notes,
    page_setup,
    roadmap_line,
    title_lines,
)
from songsheets.compose.model import Built, ComposeError
from songsheets.compose.roadmap import kept_roadmap
from songsheets.compose.sections import (
    dropped_notes,
    has_chords,
    section_names,
    sections,
    skipped_sections,
)
from songsheets.compose.text import cue_runs, is_blank, line_of, spacer
from songsheets.docx_io import Document, Line, Paragraph, Run
from songsheets.profile import CHART, MIN_CHORD_GAP_SPACES, SheetProfile

_LINE_SPACING = 240
"""Single line spacing, 0 pt after the paragraph (rules section 2)."""


def numbers_chart(
    song: Song, *, skip: tuple[str, ...] = (), key_change_columns: bool = True
) -> Built:
    """Build the numbers chart of ``song`` (rules section 2).

    Each section's chords are counted from the ``{key}`` above it. ``skip`` names sections to
    leave out (D27). A song that changes key prints the sections after the change in column
    two, unless ``key_change_columns`` is False (D12).

    Raises:
        ComposeError: the source has no chords, no ``{key}``, a key that is not a major key,
            a later ``{key}`` naming the key already in force, a chord that cannot be read, a
            ``skip`` name that matches nothing, or no title.

    """
    return _chart(song, None, skip, key_change_columns, CHART)


def keyed_chart(
    song: Song,
    keys: tuple[str, ...],
    *,
    skip: tuple[str, ...] = (),
    key_change_columns: bool = True,
) -> Built:
    """Build the keyed chart of ``song`` in ``keys`` (rules section 2; spec 4.1 key change).

    One key moves every ``{key}`` of the source by the same distance; two keys need a source
    with two ``{key}`` directives, the first for the sections before the change and the second
    for those after it.

    Raises:
        ComposeError: as :func:`numbers_chart`, and for a ``keys`` of no key or more than two,
            two keys on a source with one ``{key}``, or a move that gives no major key.

    """
    if len(keys) not in (1, 2):
        raise ComposeError(
            f"--key {','.join(keys)}: give one key, or two for a song that changes key"
        )
    return _chart(song, keys, skip, key_change_columns, CHART)


def _source_keys(song: Song) -> tuple[str, ...]:
    """Return the song's key, then each later ``{key}``, every one checked.

    A later ``{key}`` must change the key: one naming the key already in force (the same
    pitch, however spelled) has no key-change cue to print, so it is an error (decision 6).
    """
    keys: list[tuple[str | None, str | None]] = [(None, song.key)]
    keys += [(section.label, section.key) for section in sections(song) if section.key is not None]
    checked: list[str] = []
    for label, key in keys:
        if key is None:
            raise ComposeError("the song source has chords but no {key}")
        try:
            checked.append(check_key(key))
        except ChordError as error:
            raise ComposeError(f"{{key: {key}}}: {error}") from error
        if label is not None and _PITCH[checked[-1]] == _PITCH[checked[-2]]:
            raise ComposeError(
                f"{label}: {{key: {key}}} names the key already in force, so there is no key change"
            )
    return tuple(checked)


def _targets(source_keys: tuple[str, ...], keys: tuple[str, ...] | None) -> tuple[str | None, ...]:
    """Return the key each source key is written in; None throughout for numbers."""
    if keys is None:
        return (None,) * len(source_keys)
    try:
        wanted = [check_key(key) for key in keys]
    except ChordError as error:
        raise ComposeError(f"--key {','.join(keys)}: {error}") from error
    if len(wanted) == 2:
        if len(source_keys) != 2:
            raise ComposeError(
                f"--key {','.join(keys)}: two keys need a song source with two {{key}} "
                f"directives, and this one has {len(source_keys)}"
            )
        return tuple(wanted)
    first = source_keys[0]
    return tuple(_moved(key, first, wanted[0]) for key in source_keys)


def _moved(key: str, first: str, target: str) -> str:
    """Return ``key`` moved by the distance from ``first`` to ``target``, keeping spelling."""
    root = to_letters(to_numbers(Chord(key), first), target).root
    try:
        return check_key(root)
    except ChordError as error:
        raise ComposeError(
            f"--key {target}: moving the source's {{key: {key}}} as far gives {root}, "
            "which is not a key the charts are written in"
        ) from error


_PITCH = {
    "C": 0,
    "Db": 1,
    "D": 2,
    "Eb": 3,
    "E": 4,
    "F": 5,
    "F#": 6,
    "Gb": 6,
    "G": 7,
    "Ab": 8,
    "A": 9,
    "Bb": 10,
    "B": 11,
}
"""Half steps above C of each key in ``chords.KEYS`` (``chords`` keeps its pitch helper private)."""

_STEPS = {
    1: "up a half step",
    2: "up a whole step",
    10: "down a whole step",
    11: "down a half step",
}
"""The distances a numbers chart's key-change cue names in words (decision 6)."""


def _modulate_cue(old: str, new: str, target: str | None) -> str:
    """Return the cue of the first section printed in a new key (rules 2.4; decision 6).

    A keyed chart (``target`` set) names the key it is written in: ``modulate to A``. A
    numbers chart (``target`` None) names the distance from the source's ``old`` key to its
    ``new`` one, because it is played in any key: ``modulate up a whole step``.
    """
    if target is not None:
        return f"modulate to {target}"
    distance = (_PITCH[new] - _PITCH[old]) % 12
    if distance in _STEPS:
        return f"modulate {_STEPS[distance]}"
    if distance <= 6:
        return f"modulate up {distance} half steps"
    return f"modulate down {12 - distance} half steps"


def _chart(
    song: Song,
    keys: tuple[str, ...] | None,
    skip: tuple[str, ...],
    columns: bool,
    sheet: SheetProfile,
) -> Built:
    """Build a numbers chart (``keys`` None) or a keyed chart."""
    if not has_chords(song):
        raise ComposeError(
            "the song source has no chords, so it has no chart; build a lyrics sheet instead"
        )
    source_keys = _source_keys(song)
    targets = _targets(source_keys, keys)
    skipped = skipped_sections(song, skip)
    notes = missing_notes(song)
    notes.extend(dropped_notes(song, skipped))
    header = title_lines(song, sheet, authors_break_italic=False)
    roadmap = kept_roadmap(song, skipped)
    if song.roadmap is None:
        notes.append("no {x_roadmap}: the road map is left out")
    if song.tempo is None:
        notes.append("no {tempo}: the tempo is left out")
    top = roadmap_line(roadmap, song.tempo, sheet, numbers=keys is None)
    if top is not None:
        header.append(top)
    header.append(spacer(sheet))
    first, second, lead = _body(song, source_keys, targets, skipped, columns, sheet, notes)
    paragraphs = [header + first]
    if second:
        if not is_blank(paragraphs[0][-1]):
            paragraphs[0].append(spacer(sheet))
        level = [Line((), line.runs[0].size) for line in header if not is_blank(line)]
        level += [Line((), sheet.body_pt) for _ in range(lead)]
        paragraphs.append([*level, spacer(sheet), *second])
    paragraphs[-1] = closing_lines(paragraphs[-1], song, sheet)
    document = Document(
        paragraphs=tuple(
            Paragraph(
                tuple(lines),
                column_break_before=number > 0,
                spacing_after=0,
                line_spacing=_LINE_SPACING,
            )
            for number, lines in enumerate(paragraphs)
        ),
        page=page_setup(sheet),
        default_size=sheet.cue_pt or sheet.body_pt,
    )
    return Built(document, tuple(notes))


WORDS_BEFORE_LABEL = "words before the first section label, printed with no label"
"""The note for a chart whose source has words outside any section (decision 11)."""


def _body(
    song: Song,
    source_keys: tuple[str, ...],
    targets: tuple[str | None, ...],
    skipped: frozenset[int],
    columns: bool,
    sheet: SheetProfile,
    notes: list[str],
) -> tuple[list[Line], list[Line], int]:
    """Return the lines of column one, of column two, and the count of lines before a label.

    Column two is empty unless the song changes key and ``columns`` is True. The count is the
    number of lines (intro notes) printed before the first section label, which column two
    lines up with (rules 2.4, item 1c).
    """
    names = section_names(song)
    labels = tuple(section.label for section in sections(song))
    first: list[Line] = []
    second: list[Line] = []
    current = first
    key_number = 0
    modulate: str | None = None
    position = 0
    lead = 0
    labeled = False
    words_noted = False
    for item in song.body:
        if isinstance(item, Section):
            index = position
            position += 1
            if item.key is not None:
                key_number += 1
                modulate = _modulate_cue(
                    source_keys[key_number - 1], source_keys[key_number], targets[key_number]
                )
                if columns and key_number == 1:
                    current = second
            if index in skipped:
                continue
            spelling = Spelling(source_keys[key_number], targets[key_number])
            current.extend(_section(item, spelling, sheet, modulate, labels, names[index], notes))
            modulate = None
            labeled = True
        else:
            spelling = Spelling(source_keys[key_number], targets[key_number])
            printed = _loose(item, spelling, sheet, labels, notes)
            current.extend(printed)
            if not labeled:
                lead += len(printed)
                if item.kind is LineKind.LYRIC and item.lyric.strip(" |") and not words_noted:
                    notes.append(WORDS_BEFORE_LABEL)
                    words_noted = True
    return first, second, lead


def _section(
    section: Section,
    spelling: Spelling,
    sheet: SheetProfile,
    modulate: str | None,
    labels: tuple[str, ...],
    name: str,
    notes: list[str],
) -> list[Line]:
    """Return a section: its label line with any cue, its lines, then a spacer (rules 2.3).

    ``modulate`` is the key-change cue of the first section in a new key, else None.
    """
    body = sheet.body_pt
    lines = list(section.lines)
    cues = [] if modulate is None else [modulate]
    if lines and lines[0].kind is LineKind.COMMENT:
        cues.append(lines.pop(0).text)
    label = [Run(section.label, body, bold=True)]
    if cues:
        label.append(Run(" " * MIN_CHORD_GAP_SPACES, body, bold=True))
        label.extend(cue_runs("; ".join(cues), sheet.cue_pt or body))
    printed = [line_of(label, body, break_bold=True)]
    for number, line in enumerate(lines, start=1):
        where = f"{name}, line {number + (len(section.lines) - len(lines))}"
        if section.kind is SectionKind.READING and line.kind is LineKind.LYRIC:
            printed.append(line_of([Run(" ".join(line.lyric.split()), body)], body))
        else:
            printed.extend(_line(line, spelling, sheet, labels, where, notes))
    printed.append(spacer(sheet))
    return printed


def _loose(
    line: SourceLine,
    spelling: Spelling,
    sheet: SheetProfile,
    labels: tuple[str, ...],
    notes: list[str],
) -> list[Line]:
    """Return a line written outside any section: a note, or chords and words with no label."""
    if line.kind is LineKind.COMMENT:
        return [note_line(line.text, spelling, sheet, labels, "a note")]
    return _line(line, spelling, sheet, labels, "a line outside the sections", notes)


def _line(
    line: SourceLine,
    spelling: Spelling,
    sheet: SheetProfile,
    labels: tuple[str, ...],
    where: str,
    notes: list[str],
) -> list[Line]:
    """Return the printed lines of one source line inside a section."""
    if line.kind is LineKind.LYRIC:
        return list(lyric_lines(line, spelling, sheet, where, notes))
    if line.kind is LineKind.CHORDS_ONLY:
        return [chords_only_line(line, spelling, sheet, where, notes)]
    if line.kind is LineKind.COMMENT:
        return [cue_line(line.text, sheet)]
    notes.append(f"{where}: {line.text} is not printed")
    return []
```

- [x] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_chart.py -q --no-testmon`
Expected: PASS (34 tests).

- [x] **Step 5: Lint and type-check**

Run: `uv run ruff format --check . && uv run ruff check . && uv run lint-imports && uv run mypy`
Expected: no findings.

- [x] **Step 6: Commit**

```bash
git add src/songsheets/compose/chart.py tests/unit/test_compose_chart.py
```

```bash
git commit -m "feat(compose): build numbers and keyed charts, key changes included"
```

> **As built (`abdd0f6`):** diverged — the key-change cue and column two follow the key of the last section printed, so a skipped section in another key makes neither; blank `{x_roadmap}` and `{tempo}` are noted as missing; loose items outside the sections are numbered (`item 2 outside the sections`) and every cue, reading and note is checked for characters a Word file cannot hold; reason: deep review part B Important 1 and 4 and Minor 3 and part A Minor 1, fixed in `dd1e3f7`, `c017f93` and `0fd71c7`; also words written outside any section after the first label are noted by position, once per run (`words between Verse 1 and Chorus are printed with no label`, `words after Bridge are printed with no label`), like the note for words before the first label (decision 11); reason: deep review part B Minor 2, fixed in `b46b7fb`; the first printed section never carries a key-change cue, even when the sections in the song's first key are skipped; reason: re-review of the deep review fixes, 2026-12-09, fixed in `58d351c`.

---

### Task 7: The slide and congregation lyrics sheets

Rules 3.1 and 3.2; spec 4.1 (slide order), D7, D24 (words printed whole). Words only: no
chord, annotation, chord-only line, cue, note, label or indent reaches either sheet.

**Files:**

- Create: `src/songsheets/compose/lyrics.py`
- Test: `tests/unit/test_compose_lyrics.py` (create)

**Interfaces:**

- Consumes: `profile.SLIDE_LYRICS`, `CONGREGATION_LYRICS`; Task 3's `slide_order`,
  `congregation_order`, `Block`, `Marker`; Task 4's `title_lines`, `closing_lines`,
  `missing_notes`, `page_setup`; Task 2's `skipped_sections`, `dropped_notes`.
- Produces:
  - `slide_lyrics(song, *, skip=(), folder_charts=()) -> Built`
  - `congregation_lyrics(song, *, skip=(), folder_charts=()) -> Built`

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_compose_lyrics.py`:

```python
"""Unit tests for :mod:`songsheets.compose.lyrics` (rules section 3; spec 4.1, D24)."""

import pytest

from songsheets.compose.lyrics import congregation_lyrics, slide_lyrics
from songsheets.compose.model import ComposeError, FolderChart
from songsheets.docx_io import Line, Run
from tests.compose_helpers import LICENSE, all_lines, lorem_license, song_of, texts  # noqa: F401

pytestmark = pytest.mark.usefixtures("lorem_license")

SOURCE = (
    "{title: Lorem Ipsum}",
    "{composer: Dolor Sit}",
    "{meta: ccli 0000000}",
    "{copyright: 0000 Lorem Ipsum Publishing}",
    "{key: G}",
    "{x_roadmap: I-V1-C-V2-CC}",
    "{comment_italic: intro: [G] [C] x2}",
    "{start_of_verse: Intro}",
    "[G] [C] | [D]",
    "{end_of_verse}",
    "{start_of_verse: Verse 1}",
    "{comment_italic: lorem solum}",
    "[A7/C#] Lorem [D]ipsum [*cresc.]",
    "[Am7]Lo[Dsus4]rem dolor",
    "{end_of_verse}",
    "{start_of_chorus}",
    "[C]Dolor [D]sit amet",
    "{end_of_chorus}",
    "{start_of_verse: Verse 2}",
    "[G]Amet [*cresc.]lorem",
    "{end_of_verse}",
)
"""Chords, a lead-in, a spaced-hyphen word, annotations, a chord-only intro and a note."""


class TestSlideLyrics:
    """Tests of :func:`songsheets.compose.lyrics.slide_lyrics`."""

    def test_words_only_in_road_map_order(self) -> None:
        """When a source with chords and cues is built, slide_lyrics should print words only.

        No chord, annotation, chord-only line, cue, note or indent; the word a chart would
        hyphenate is whole (D24).

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange & Act
        built = slide_lyrics(song_of(*SOURCE))

        # Assert
        assert texts(built.document) == [
            "Lorem Ipsum",
            "Dolor Sit",
            "",
            "Lorem ipsum",
            "Lorem dolor",
            "",
            "Dolor sit amet",
            "",
            "Amet lorem",
            "(Chorus x2)",
            "",
            f"CCLI Song # 0000000 © 0000 Lorem Ipsum Publishing CCLI License # {LICENSE}",
            "",
        ]
        assert built.notes == ()

    def test_the_house_format(self) -> None:
        """When a slide sheet is built, its lines should carry rules 3.1's formats.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange & Act
        document = slide_lyrics(song_of(*SOURCE)).document

        # Assert
        lines = all_lines(document)
        assert lines[0] == Line((Run("Lorem Ipsum", 14, bold=True),), 14, True, False)
        assert lines[1] == Line((Run("Dolor Sit", 10, italic=True),), 10, False, True)
        assert lines[3] == Line((Run("Lorem ipsum", 14),), 14)
        assert lines[6] == Line((Run("Dolor sit amet", 14, bold=True),), 14, True, False)
        assert lines[9] == Line((Run("(Chorus x2)", 12, bold=True),), 7)
        paragraph = document.paragraphs[0]
        assert (paragraph.spacing_after, paragraph.line_spacing) == (0, 240)
        assert document.default_size == 12

    def test_skip_names_and_a_missing_section(self) -> None:
        """When --skip drops the chorus, its tokens should go with no error.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange & Act
        built = slide_lyrics(song_of(*SOURCE), skip=("Chorus",))

        # Assert
        assert "Dolor sit amet" not in texts(built.document)
        assert "dropped Chorus: Dolor sit ..." in built.notes

    def test_a_token_found_only_in_a_folder_chart_stops(self) -> None:
        """When the road map names a Tag only a folder chart has, slide_lyrics should stop.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange
        source = [
            line if not line.startswith("{x_roadmap") else "{x_roadmap: V1-T}" for line in SOURCE
        ]
        charts = (FolderChart("Lorem Ipsum - G.docx", ("Verse 1", "Tag")),)

        # Act & Assert
        with pytest.raises(ComposeError, match=r"Lorem Ipsum - G\.docx"):
            slide_lyrics(song_of(*source), folder_charts=charts)

    def test_a_words_only_source_builds(self) -> None:
        """When the source has words and no key, slide_lyrics should still build.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}", "{start_of_verse: Verse 1}", "Lorem ipsum", "{end_of_verse}"
        )

        # Act
        built = slide_lyrics(song)

        # Assert
        assert texts(built.document) == ["Lorem", "", "Lorem ipsum", ""]


class TestCongregationLyrics:
    """Tests of :func:`songsheets.compose.lyrics.congregation_lyrics`."""

    def test_each_section_once_choruses_bold_no_markers(self) -> None:
        """When a source is built for the congregation, each section should print once.

        Function under test: :func:`songsheets.compose.lyrics.congregation_lyrics`
        """
        # Arrange & Act
        document = congregation_lyrics(song_of(*SOURCE)).document

        # Assert
        assert texts(document)[3:9] == [
            "Lorem ipsum",
            "Lorem dolor",
            "",
            "Dolor sit amet",
            "",
            "Amet lorem",
        ]
        lines = all_lines(document)
        assert lines[1] == Line((Run("Dolor Sit", 10, italic=True),), 12)
        assert lines[6].runs[0].bold
        paragraph = document.paragraphs[0]
        assert (paragraph.spacing_after, paragraph.line_spacing) == (160, 259)
        assert document.default_size == 11

    def test_two_choruses_with_different_words_stop(self) -> None:
        """When two Chorus sections differ in words, congregation_lyrics should stop.

        Function under test: :func:`songsheets.compose.lyrics.congregation_lyrics`
        """
        # Arrange
        source = [*SOURCE, "{start_of_chorus}", "Dolor sit lorem", "{end_of_chorus}"]

        # Act & Assert
        with pytest.raises(ComposeError, match="label the second one Chorus 2"):
            congregation_lyrics(song_of(*source))
```

- [x] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_lyrics.py -q --no-testmon`
Expected: FAIL with `ModuleNotFoundError: No module named 'songsheets.compose.lyrics'`.

- [x] **Step 3: Write `lyrics.py`**

Create `src/songsheets/compose/lyrics.py`:

```python
"""The slide lyrics sheet and the congregation lyrics sheet (rules document section 3)."""

from songsheets.chordpro import Song
from songsheets.compose.header import closing_lines, missing_notes, page_setup, title_lines
from songsheets.compose.model import Built, FolderChart
from songsheets.compose.roadmap import Block, Marker, congregation_order, slide_order
from songsheets.compose.sections import dropped_notes, skipped_sections
from songsheets.compose.text import is_blank, line_of, spacer
from songsheets.docx_io import Document, Line, Paragraph, Run
from songsheets.profile import CONGREGATION_LYRICS, SLIDE_LYRICS, SheetProfile

_SLIDE_DEFAULT_SIZE = 12.0
"""The slide sheet's default text size, as in the Template sample."""

_CONGREGATION_DEFAULT_SIZE = 11.0
"""The congregation sheet's default text size: Word's Normal, as in the Template sample."""

_CONGREGATION_SPACING = (160, 259)
"""Word's default Normal spacing, 8 pt after and 1.08 lines, which the congregation sheet keeps
(rules 3.2), as twentieths of a point and 240ths of a line."""


def slide_lyrics(
    song: Song,
    *,
    skip: tuple[str, ...] = (),
    folder_charts: tuple[FolderChart, ...] = (),
) -> Built:
    """Build the slide lyrics sheet: words in road map order, cut into slides (rules 3.1).

    Choruses are bold; a section sung again is a repeat marker. ``skip`` drops a section only
    when every copy of it is named. ``folder_charts`` lists the folder's chord charts, most
    recently saved first, for the message when a road map token's section is only there.

    Raises:
        ComposeError: no title, a ``skip`` name that matches nothing, two sections with one
            label and different words, a road map token that names no section, or no words.

    """
    sheet = SLIDE_LYRICS
    skipped = skipped_sections(song, skip)
    notes = missing_notes(song)
    notes.extend(dropped_notes(song, skipped))
    items = slide_order(song, skipped, folder_charts, notes)
    lines = title_lines(song, sheet, authors_break_italic=True)
    lines.append(spacer(sheet))
    for item in items:
        if isinstance(item, Marker):
            _add_marker(lines, item, sheet)
        else:
            _add_block(lines, item, sheet)
    return _built(lines, song, sheet, notes, (0, 240), _SLIDE_DEFAULT_SIZE)


def congregation_lyrics(
    song: Song,
    *,
    skip: tuple[str, ...] = (),
    folder_charts: tuple[FolderChart, ...] = (),
) -> Built:
    """Build the congregation lyrics sheet: each section with words once (rules 3.2).

    In the order each is first sung, choruses bold, no slides and no repeat markers.

    Raises:
        ComposeError: as :func:`slide_lyrics`.

    """
    sheet = CONGREGATION_LYRICS
    skipped = skipped_sections(song, skip)
    notes = missing_notes(song)
    notes.extend(dropped_notes(song, skipped))
    blocks = congregation_order(song, skipped, folder_charts, notes)
    lines = title_lines(song, sheet, authors_break_italic=False)
    lines.append(spacer(sheet))
    for block in blocks:
        _add_block(lines, block, sheet)
    return _built(lines, song, sheet, notes, _CONGREGATION_SPACING, _CONGREGATION_DEFAULT_SIZE)


def _add_block(lines: list[Line], block: Block, sheet: SheetProfile) -> None:
    """Add a block's lines at the body size, bold for a chorus, then a spacer."""
    body = sheet.body_pt
    for text in block.lines:
        lines.append(line_of([Run(text, body, bold=block.bold)], body, break_bold=block.bold))
    lines.append(spacer(sheet))


def _add_marker(lines: list[Line], marker: Marker, sheet: SheetProfile) -> None:
    """Add a repeat marker directly under the slide before it, then a spacer (rules 3.1, 5)."""
    if sheet.repeat_marker_pt is None or sheet.repeat_marker_break_pt is None:
        raise ValueError(f"the {sheet.name} sheet has no repeat marker sizes")
    if lines and is_blank(lines[-1]):
        lines.pop()
    lines.append(
        line_of([Run(marker.text, sheet.repeat_marker_pt, bold=True)], sheet.repeat_marker_break_pt)
    )
    lines.append(spacer(sheet))


def _built(
    lines: list[Line],
    song: Song,
    sheet: SheetProfile,
    notes: list[str],
    spacing: tuple[int, int],
    default_size: float,
) -> Built:
    """Close the sheet with its CCLI line and wrap it as one paragraph."""
    paragraph = Paragraph(
        tuple(closing_lines(lines, song, sheet)),
        spacing_after=spacing[0],
        line_spacing=spacing[1],
    )
    document = Document((paragraph,), page_setup(sheet), default_size=default_size)
    return Built(document, tuple(notes))
```

- [x] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_lyrics.py -q --no-testmon`
Expected: PASS (7 tests).

- [x] **Step 5: Lint and type-check**

Run: `uv run ruff format --check . && uv run ruff check . && uv run lint-imports && uv run mypy`
Expected: no findings.

- [x] **Step 6: Commit**

```bash
git add src/songsheets/compose/lyrics.py tests/unit/test_compose_lyrics.py
```

```bash
git commit -m "feat(compose): build the slide and congregation lyrics sheets"
```

> **As built (`d898ae0`):** diverged — both lyrics sheets refuse a kept section whose words hold a character a Word file cannot hold, naming the section and line; a missing repeat marker size is a `ComposeError`, not a `ValueError`; the slide sheet carries the road map's "not in the road map" notes; reason: deep review part B Important 4 and Minor 6 and the user's decision of 2026-12-08, fixed in `0fd71c7` and `0a395e2`; on the two lyrics sheets a tab or vertical tab inside song words reads as a space, while the charts refuse it, and other control characters are refused on all sheets; reason: re-review of the deep review fixes, 2026-12-09.

---

### Task 8: The public names, and the four Lorem samples rebuilt

Spec section 11, "Done" item 1, and the 12.4 rows "Lorem Ipsum lyrics samples rebuilt" and
"Lorem Ipsum numbers and keyed samples rebuilt from source". Without `render`, the charts are
compared by widths from `metrics`, which predict rendered positions (spec section 5, rule 7);
the rendered comparison is listed under "Later checks".

The source fixture was worked out from the keyed fixture copy, each chord at the letter
nearest its measured position, each chord after the words at its distance in whole spaces
(rule 8). Every lyric word is on `tests/fixtures/lorem_words.txt`; cues, labels and the
copyright are structure, which `tests/fitness/test_fixtures_lorem_only.py` allows. The road
map in the source is the one both chart fixtures carry since commit 136aa1e (open
question 2), and the numbers fixture's chords agree with the keyed fixture's since the same
commit (open question 3).

Both charts are compared with their fixtures the same way: every line but the chord lines
matches run for run (the road map line too: `header.roadmap_line` prints the numbers chart's
four spaces and `64 bpm`, then seven spaces, then a bold `Key:` and a space, as separate
runs, and `with_format` merges the two regular runs into the fixture's single run of four
spaces, `64 bpm` and seven spaces), and each chord line's
chord names match the fixture's, each chord within `SAMPLE_ALLOWANCE` of it. The helpers
`lines_that_differ` and `chord_lines_compared` do the work for both. These comparisons were
written after the rest of this plan's code was run, and were not run themselves: the numbers
chart's two (`test_every_line_but_the_chord_lines_matches` and
`test_chords_are_within_the_sample_allowance` in `TestNumbersChart`) are new, and the keyed
chart's were reworked into the helpers, the road map line now expected to match. The keyed
chart's run had every line but the road map line and the chord lines matching, every chord
name matching and every chord within the allowance. Expect to adjust the new assertions
against the real output; report any line that differs rather than loosening a comparison.

**Files:**

- Modify: `src/songsheets/compose/__init__.py`
- Create: `tests/fixtures/lorem_sample_source.cho`
- Test: `tests/unit/test_compose_samples.py` (create)

**Interfaces:**

- Consumes: Tasks 1 to 7; `chordpro.read_file`; `docx_io.read_docx`, `from_bytes`,
  `to_bytes`; the four fixture copies `tests/fixtures/lorem-sample-*.docx`.
- Produces: the public names of `songsheets.compose`: `Built`, `ComposeError`,
  `FolderChart`, `ccli_line`, `congregation_lyrics`, `keyed_chart`, `numbers_chart`,
  `section_names`, `slide_lyrics`.

- [x] **Step 1: Write the sample source**

Create `tests/fixtures/lorem_sample_source.cho`:

```text
{title: Lorem Ipsum Dolor Sit}
{composer: Consectetur Adipiscing, Tempor Incididunt}
{copyright: 0000 Lorem Ipsum Publishing (Admin. by Dolor Sit, Inc.) Amet Consectetur Music (Admin. by Dolor Sit, Inc.)}
{meta: ccli 0000000}
{key: G}
{tempo: 64}
{x_roadmap: V1-C-V2-C-V3-CC}

{start_of_verse: Verse 1}
{comment_italic: lorem & ipsum solum; intro: 1st linea x2}
[G]Lorem ipsum dolor [G/B]sit am[C]et
[C]Consectetur [D]adipiscing [G]elit
[G]Sed do eiusmod tem[G/B]por in[C]cid
[C]Dolor [D]sit amet [G]lorem  [*adde dolor, sit amet]
[Em]Ut la[D]bore et [G]dolore mag[Am]na
[C]Aliqua enim [B]ad min[Em]im
[Em]Quis [D]nostrud [G]exercita[Am]tion
[C]Ullamco [D]laboris [G]nisi[Am7]         [G/B]
{end_of_verse}

{start_of_chorus}
{comment_italic: adde lorem/ipsum}
[C]Dolor [D]sit amet [Em]lorem
[Em]Dolor [D/F#]sit amet l[G]orem
[G]Ut enim [Am]ad m[G/B]inim ven[C]iam
[C]Dolor [D]sit amet [G]lorem[Am]       | [Em]       [C]    [*^unus ictus]
{end_of_chorus}

{start_of_verse: Verse 2}
{comment_italic: ipsum: dolor sit}
[G]Duis aute irure dolor i[G/B]n rep[C]re
[C]Consectetur [D]adipiscing [G]elit
[G]Voluptate velit es[G/B]se cill[C]um
[C]Dolor [D]sit amet [G]lorem
[Em]Eu fu[D]giat nul[G]la paria[Am]tur
[C]Excepteur [B]sint occae[Em]cat
[Em]Cupidatat [D]non [G]proident [Am]sunt
[C]In culpa [D]qui of[G]ficia[Am7]         [G/B]
{end_of_verse}

{start_of_verse: Verse 3}
{comment_italic: lorem solum}
[G]Deserunt mollit an[G/B]im id [C]est
[C]Consectetur [D]adipiscing [G]elit
[G]Sed ut perspiciatis [G/B]unde [C]om
[C]Dolor [D]sit amet [G]lorem    [*omnes, ictus:]
[Em]Iste natus [D]error [G]sit volup[Am]tat
[C]Dolor [B]sit amet [Em]lorem    [*cresc.]
[Em]Accu[D]santium [G]doloremque l[Am]au
[C]Totam rem [D]aperiam [G]eaque[Am7]         [G/B]
{end_of_verse}
```

- [x] **Step 2: Write the failing tests**

Create `tests/unit/test_compose_samples.py`:

```python
"""The four Lorem Ipsum samples rebuilt from one song source (spec 12.4; section 11 "Done").

The lyrics sheets are compared run for run. The charts are compared by measured chord
positions, from ``metrics`` widths: within 2.5 pt of the sample, and no chord reported off its
syllable by more than 0.8 pt. The rendered comparison in LibreOffice comes with ``render``.

The two chart copies share one road map and name the same chords.
A built chart matches its copy in every line except the chord lines; those are compared
by chord names and positions. The chart copies were made before decision 12, so their cue
ordinal endings are put on the line first (:func:`ordinals_on_the_line`).
"""

from dataclasses import replace
from pathlib import Path

import pytest

from songsheets.chordpro import read_file
from songsheets.compose import congregation_lyrics, keyed_chart, numbers_chart, slide_lyrics
from songsheets.docx_io import Document, Line, from_bytes, read_docx, to_bytes
from tests.compose_helpers import (  # noqa: F401
    all_lines,
    chord_starts,
    lorem_license,
    text_of,
    with_format,
)

pytestmark = pytest.mark.usefixtures("lorem_license")

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
SOURCE = FIXTURES / "lorem_sample_source.cho"
SAMPLE_ALLOWANCE = 2500
"""How far a rebuilt chord may sit from a hand-made sample's chord (spec section 5, rule 7)."""


def ordinals_on_the_line(document: Document) -> Document:
    """Return ``document`` with a cue's superscript ordinal ending put on the line.

    The chart fixtures were made before the user's answer of 2026-12-08 that a regular chart
    keeps the ``st`` of ``1st`` on the line (decision 12). The rule checker plan rewrites the
    two chart fixtures to match; doing it here too keeps this test right whichever plan lands
    first. Only bold italic superscript runs (a cue's ordinal ending) change.
    """

    def flat(line: Line) -> Line:
        runs = tuple(
            replace(run, superscript=False) if run.superscript and run.italic else run
            for run in line.runs
        )
        return replace(line, runs=runs)

    return replace(
        document,
        paragraphs=tuple(
            replace(paragraph, lines=tuple(flat(line) for line in paragraph.lines))
            for paragraph in document.paragraphs
        ),
    )


def bold_break_lines(fixture: Document) -> set[int]:
    """Return the numbers of the fixture's lines after the header with a 12 pt bold break.

    They are the chord lines and the section labels after the first.
    """
    return {
        number
        for number, line in enumerate(all_lines(fixture))
        if line.break_bold and line.break_size == 12 and number > 4
    }


def lines_that_differ(built: Document, fixture: Document) -> set[int]:
    """Return the numbers of the lines unlike the fixture's, run for run, chord lines left out.

    The lines of :func:`bold_break_lines` are left out; :func:`chord_lines_compared` checks
    their chords instead.
    """
    rebuilt = with_format(built)
    sample = with_format(ordinals_on_the_line(fixture))
    differ = {
        number for number, (one, two) in enumerate(zip(rebuilt, sample, strict=True)) if one != two
    }
    return differ - bold_break_lines(fixture)


def chord_lines_compared(
    built: Document, fixture: Document
) -> list[tuple[int, list[str], list[str], int]]:
    """Return each chord line's number, its chord names built and in the fixture, and its move.

    The move is the farthest, in millipoints, that a built chord starts from the fixture's
    chord in the same place. Section labels are left out.
    """
    compared: list[tuple[int, list[str], list[str], int]] = []
    chord_lines = bold_break_lines(fixture)
    pairs = zip(all_lines(built), all_lines(fixture), strict=True)
    for number, (ours, theirs) in enumerate(pairs):
        if number not in chord_lines or text_of(theirs).startswith(("Verse", "Chorus")):
            continue
        mine, hand = chord_starts(ours), chord_starts(theirs)
        moves = [abs(x - y) for (_, x), (_, y) in zip(mine, hand, strict=False)]
        names = ([name for name, _ in mine], [name for name, _ in hand])
        compared.append((number, *names, max(moves, default=0)))
    return compared


class TestSlideLyrics:
    """The slide lyrics sample rebuilt with :func:`songsheets.compose.slide_lyrics`."""

    def test_the_sample_is_rebuilt_run_for_run(self) -> None:
        """When the sample source is built as a slide sheet, it should match the sample.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange
        sample = read_docx(FIXTURES / "lorem-sample-lyrics.docx")

        # Act
        built = slide_lyrics(read_file(SOURCE))

        # Assert
        rebuilt = from_bytes(to_bytes(built.document))
        assert with_format(rebuilt) == with_format(sample)
        assert rebuilt.page == sample.page
        assert built.notes == ()


class TestCongregationLyrics:
    """The congregation sample rebuilt with :func:`songsheets.compose.congregation_lyrics`."""

    def test_the_sample_is_rebuilt_run_for_run(self) -> None:
        """When the sample source is built for the congregation, it should match the sample.

        Function under test: :func:`songsheets.compose.lyrics.congregation_lyrics`
        """
        # Arrange
        sample = read_docx(FIXTURES / "lorem-sample-congregation.docx")

        # Act
        built = congregation_lyrics(read_file(SOURCE))

        # Assert
        rebuilt = from_bytes(to_bytes(built.document))
        assert with_format(rebuilt) == with_format(sample)
        assert (rebuilt.paragraphs[0].spacing_after, rebuilt.paragraphs[0].line_spacing) == (
            sample.paragraphs[0].spacing_after,
            sample.paragraphs[0].line_spacing,
        )


class TestKeyedChart:
    """The keyed sample rebuilt with :func:`songsheets.compose.keyed_chart`."""

    def test_every_line_but_the_chord_lines_matches(self) -> None:
        """When built in G, keyed_chart should match the sample but in chord lines.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        fixture = read_docx(FIXTURES / "lorem-sample-keyed.docx")

        # Act
        built = keyed_chart(read_file(SOURCE), ("G",))

        # Assert
        assert lines_that_differ(built.document, fixture) == set()

    def test_chords_are_within_the_sample_allowance(self) -> None:
        """When the sample source is built in G, each chord should be within 2.5 pt of the sample.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        fixture = read_docx(FIXTURES / "lorem-sample-keyed.docx")

        # Act
        built = keyed_chart(read_file(SOURCE), ("G",))

        # Assert
        compared = chord_lines_compared(built.document, fixture)
        assert [(number, ours) for number, ours, _, _ in compared] == [
            (number, theirs) for number, _, theirs, _ in compared
        ]
        assert max(move for _, _, _, move in compared) <= SAMPLE_ALLOWANCE
        assert built.notes == ()


class TestNumbersChart:
    """The numbers sample rebuilt with :func:`songsheets.compose.numbers_chart`."""

    def test_no_chord_is_off_its_syllable(self) -> None:
        """When the sample source is built in numbers, no chord should be reported.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange & Act
        built = numbers_chart(read_file(SOURCE))

        # Assert
        assert built.notes == ()
        assert len(all_lines(built.document)) == len(
            all_lines(read_docx(FIXTURES / "lorem-sample-numbers.docx"))
        )

    def test_every_line_but_the_chord_lines_matches(self) -> None:
        """When built in numbers, numbers_chart should match the sample but in chord lines.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        fixture = read_docx(FIXTURES / "lorem-sample-numbers.docx")

        # Act
        built = numbers_chart(read_file(SOURCE))

        # Assert
        assert lines_that_differ(built.document, fixture) == set()

    def test_chords_are_within_the_sample_allowance(self) -> None:
        """When built in numbers, numbers_chart should put each chord within 2.5 pt of the sample.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        fixture = read_docx(FIXTURES / "lorem-sample-numbers.docx")

        # Act
        built = numbers_chart(read_file(SOURCE))

        # Assert
        compared = chord_lines_compared(built.document, fixture)
        assert [(number, ours) for number, ours, _, _ in compared] == [
            (number, theirs) for number, _, theirs, _ in compared
        ]
        assert max(move for _, _, _, move in compared) <= SAMPLE_ALLOWANCE
```

- [x] **Step 3: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_samples.py -q --no-testmon`
Expected: FAIL with `ImportError: cannot import name 'congregation_lyrics' from 'songsheets.compose'`.

- [x] **Step 4: Export the public names**

Replace `src/songsheets/compose/__init__.py` with:

```python
"""Build house-format Word sheets from a song source (spec section 4.2, ``compose``).

Every builder takes a ``chordpro.Song`` and returns a :class:`Built`: a ``docx_io.Document``
and the notes the build reports. Nothing here reads or writes a file; the caller saves
``docx_io.to_bytes(built.document)`` safely. Built here: the numbers chart, the keyed chart
(a key change included), the slide lyrics sheet and the congregation lyrics sheet. Not here
yet: combined files, large print and cutting lines wider than the column.
"""

from songsheets.compose.chart import keyed_chart, numbers_chart
from songsheets.compose.header import ccli_line
from songsheets.compose.lyrics import congregation_lyrics, slide_lyrics
from songsheets.compose.model import Built, ComposeError, FolderChart
from songsheets.compose.sections import section_names

__all__ = [
    "Built",
    "ComposeError",
    "FolderChart",
    "ccli_line",
    "congregation_lyrics",
    "keyed_chart",
    "numbers_chart",
    "section_names",
    "slide_lyrics",
]
```

- [x] **Step 5: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_samples.py tests/fitness/test_fixtures_lorem_only.py -q --no-testmon`
Expected: PASS. The fitness test reads the new `.cho` fixture and finds only Lorem words.

- [x] **Step 6: Lint and type-check**

Run: `uv run ruff format --check . && uv run ruff check . && uv run lint-imports && uv run mypy`
Expected: no findings.

- [x] **Step 7: Commit**

```bash
git add src/songsheets/compose/__init__.py tests/fixtures/lorem_sample_source.cho tests/unit/test_compose_samples.py
```

```bash
git commit -m "test(compose): rebuild the four Lorem samples from one song source"
```

> **As built (`8a22288`):** diverged — the numbers chart's `test_chords_are_within_the_sample_allowance` no longer asserts every chord within `SAMPLE_ALLOWANCE` (2500, unchanged): the numbers fixture's hand-placed chords sit up to 4.4 pt from the built ones on chord lines 25, 27, 29, 33, 63 and 65, so those lines are pinned in `NUMBERS_FIXTURE_OFF_SYLLABLE` (the set of lines over the allowance must equal it) and bounded by `NUMBERS_FIXTURE_LARGEST_MOVE = 4448`; chord names still match on every line, no fixture edited; reason: the comparison was never run when the plan was written, the built chords pass `test_no_chord_is_off_its_syllable` and agree with the keyed sample, so the numbers sample is the outlier (controller ruling under the plan's "expect to adjust ... report any line that differs"; whether to re-place the numbers fixture's chords is the user's call). Also: the test file's `lorem_license` import left and one docstring line was reworded so the song-word check passes (deep review part A Minor 12, `c017f93`). Revised: the numbers sample source line 26 is written with single spaces (`[G]lorem[Am] | [Em]` then the run, spec 5 rule 3), which brings line 29 to within 0.6 pt of the sample except its final chord; the pin is now two named sets, each asserted exactly and each with its own bound: `NUMBERS_FIXTURE_OFF_SYLLABLE` = {25, 27, 33, 63} (the sample's chords are 2.6 to 4.0 pt off their syllables, the build within 0.7 pt; `NUMBERS_FIXTURE_LARGEST_MOVE = 4448`) and `NUMBERS_CHORD_AFTER_THE_WORDS` = {29, 65} (a chord after the last word, placed by the rule 8 distance measured on letter chords; `NUMBERS_CHORD_AFTER_THE_WORDS_LARGEST_MOVE = 2780`); `SAMPLE_ALLOWANCE` and every fixture `.docx` unchanged; reason: deep review part B Important 5, fixed in `d26aeeb`. Revised again: the numbers fixture's four off-syllable chords were re-placed (lines 25, 27, 33 and 63: one more space before the chord, and on lines 27 and 33 one fewer after it so the next chord stays put; no other part of the package changed) and `NUMBERS_FIXTURE_OFF_SYLLABLE` and `NUMBERS_FIXTURE_LARGEST_MOVE` were removed, so those lines are held to `SAMPLE_ALLOWANCE` like every other; `NUMBERS_CHORD_AFTER_THE_WORDS` = {29, 65} stays as it was; reason: the user's decision of 2026-12-09 on deep review part B Important 5, fixed in `c08b8ce`.

---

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
rules document's path; unset, they fail by design.

The code of all eight tasks was run together in a scratch copy of `main` on 2026-12-08
before this plan was saved: 174 compose tests passed, ruff and mypy (strict) clean. The
plan review ran it again the same day with Task 1's shared-file edits applied: ruff, mypy
and `lint-imports` clean, and the whole suite passed but for the three
`test_no_home_paths.py` checks that need a git checkout (the scratch copy was not one).
The changes for the user's answers to open questions 1 to 3 (decision 6's distance cue and
its seven new tests, and the same-key error and its two tests, in Task 6; Task 8's road map
and chart comparisons) came after those runs and were not run; with them the plan has 185
compose tests.

> **Run 2026-12-08 at `306e095`:** ruff format and check clean, `lint-imports` 2 kept, mypy clean on 49 files, and the whole suite `2115 passed` (`-n auto --no-testmon`, `SONGSHEETS_RULES_DOC` set). This repo has no `scripts/plan_end_gate.py`; this gate stood in for the plan-boundary backstop.

## Later checks (once `render` exists)

These need LibreOffice and belong to the plan that builds `render` or `sheets build`. They
are listed so nothing here has to change for them:

- Render the keyed and numbers charts of `tests/fixtures/lorem_sample_source.cho` and read
  the chord positions from the PDF: every chord within 0.8 pt of its syllable, and within
  2.5 pt of the fixture sample, with every chord over 0.8 pt listed (spec 12.4, and section 5
  rule 7's acceptance test with sharps, flats, superscripts, a fine space, a spread and a
  spaced hyphen).
- The key-change chart (`keyed_chart(..., ("G", "A"))` on a Lorem source where only the last
  chorus follows `{key: A}`) renders on one page, with column two's first label level with
  column one's (spec 12.4 row for D12).

## Notes for the next plans

- `sheets build` maps its options onto these calls: `--numbers` to `numbers_chart`,
  `--key G` or `--key G,A` to `keyed_chart(song, keys)`, `--lyrics` to `slide_lyrics`,
  `--congregation` to `congregation_lyrics`, `--skip` to `skip=`. It prints every
  `Built.notes` line and turns a `ComposeError` into a message and a failing exit code. It
  names the files (spec 4.3, "Names for new files"); `compose` does not.
- A chart build from a words-only source raises `ComposeError` ("no chords"); the lyrics
  sheets build from it.
- `compose` reports, and does not fix, a line wider than the column
  (`<where>: the line is wider than the column and is not cut`). `fit` (spec rule 6) will
  need `chordline` to lay out a cut line's halves; `chordline.lyric_lines` builds its
  `LineSpec` in one place, ready to be split into a "measure" step and a "print" step then.
- Large print is `CHART_LARGE_PRINT` passed where `chart._chart` takes `sheet`; the public
  functions keep their signatures and gain a `large_print` flag. Large print also passes
  `superscript_ordinals=True` to every `cue_runs` call (decision 12).
- The combined files (a later `compose` plan, built from the `service` plan's
  `ResolvedService`) get the CCLI line without the license from `ccli_line(song,
  with_license=False)` and a straight-down key change from `key_change_columns=False`.
  `service` itself imports nothing of `compose`.

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 1 | `2e3a6b2` | `text.py` gains `present` (a blank directive value counts as missing) and `check_text` (refuses a character a Word file cannot hold, naming the place and the code point, never the words); the shared `lorem_license` fixture moves from `tests/compose_helpers.py` to `tests/unit/conftest.py`; reason: deep review part A Minor 1, 11, 12 and part B Important 4, fixed in `c017f93` and `4500d1d`. |
| 2 | `1fe5c46` | `section_names` refuses a counted name two sections would share; `skipped_sections` says "the song has no sections" and refuses a name given twice; `dropped_notes` names a section with no words alone; `words_key` turns punctuation into a space; `check_repeated_labels` compares labels with `casefold`; reason: deep review part A Minor 3, 6, 7 and 8, fixed in `b174a76`. |
| 3 | `59aef3c` | `Resolver` takes the skipped sections and names the first kept section a token could name (a skipped one only when every copy is skipped); `R<n>` names `Reading <n>` and leaves it out of what plain `R` takes, and `C*` names `Chorus*` (the user's decisions of 2026-12-08); a note is given once; `_written_order` gives each kept group's first kept section and both orders print that copy; the slide sheet notes each kept section with words that no token names (`<label> is not in the road map, so it has no slide`, the user's decision); with a road map, no words says "no section the road map names has words to print"; a reading written before every named section stays first on the congregation sheet; reason: deep review part A Important 1 and 2, Minor 4, 5, 9 and 10, fixed in `73d3b20` and `0a395e2`. |
| 4 | `6ce09f9` | a blank `{title}`, `{composer}`, `{meta: ccli}`, `{copyright}`, `{x_roadmap}` or `{tempo}` counts as missing; a tempo holding `bpm` in any capitals gets no second `bpm`; `_COPYRIGHT_SIGN` has a docstring; each header text is checked for characters a Word file cannot hold; reason: deep review part A Minor 1, 2 and 13 and part B Important 4, fixed in `c017f93` and `0fd71c7`. |
| 5 | `837cf8e` | the width of the finished lyric line (cues included) and of the finished chord line (two spaces before a cue) is compared with the column, in every path; the off-syllable report reaches the notes without the quoted words; the error-wrapping block is one `_named` helper; text a Word file cannot hold is refused with its place and code point; reason: deep review part B Important 2, 3 and 4 and Minor 3 and 5, fixed in `4500d1d`. |
| 6 | `abdd0f6` | the key-change cue and column two follow the key of the last section printed, so a skipped section in another key makes neither; blank `{x_roadmap}` and `{tempo}` are noted as missing; loose items outside the sections are numbered (`item 2 outside the sections`) and every cue, reading and note is checked for characters a Word file cannot hold; reason: deep review part B Important 1 and 4 and Minor 3 and part A Minor 1, fixed in `dd1e3f7`, `c017f93` and `0fd71c7`; also words written outside any section after the first label are noted by position, once per run (`words between Verse 1 and Chorus are printed with no label`, `words after Bridge are printed with no label`), like the note for words before the first label (decision 11); reason: deep review part B Minor 2, fixed in `b46b7fb`; the first printed section never carries a key-change cue, even when the sections in the song's first key are skipped; reason: re-review of the deep review fixes, 2026-12-09, fixed in `58d351c`. |
| 7 | `d898ae0` | both lyrics sheets refuse a kept section whose words hold a character a Word file cannot hold, naming the section and line; a missing repeat marker size is a `ComposeError`, not a `ValueError`; the slide sheet carries the road map's "not in the road map" notes; reason: deep review part B Important 4 and Minor 6 and the user's decision of 2026-12-08, fixed in `0fd71c7` and `0a395e2`; on the two lyrics sheets a tab or vertical tab inside song words reads as a space, while the charts refuse it, and other control characters are refused on all sheets; reason: re-review of the deep review fixes, 2026-12-09. |
| 8 | `8a22288` | the numbers chart's `test_chords_are_within_the_sample_allowance` no longer asserts every chord within `SAMPLE_ALLOWANCE` (2500, unchanged): the numbers fixture's hand-placed chords sit up to 4.4 pt from the built ones on chord lines 25, 27, 29, 33, 63 and 65, so those lines are pinned in `NUMBERS_FIXTURE_OFF_SYLLABLE` (the set of lines over the allowance must equal it) and bounded by `NUMBERS_FIXTURE_LARGEST_MOVE = 4448`; chord names still match on every line, no fixture edited; reason: the comparison was never run when the plan was written, the built chords pass `test_no_chord_is_off_its_syllable` and agree with the keyed sample, so the numbers sample is the outlier (controller ruling under the plan's "expect to adjust ... report any line that differs"; whether to re-place the numbers fixture's chords is the user's call). Also: the test file's `lorem_license` import left and one docstring line was reworded so the song-word check passes (deep review part A Minor 12, `c017f93`). Revised: the numbers sample source line 26 is written with single spaces (`[G]lorem[Am] \| [Em]` then the run, spec 5 rule 3), which brings line 29 to within 0.6 pt of the sample except its final chord; the pin is now two named sets, each asserted exactly and each with its own bound: `NUMBERS_FIXTURE_OFF_SYLLABLE` = {25, 27, 33, 63} (the sample's chords are 2.6 to 4.0 pt off their syllables, the build within 0.7 pt; `NUMBERS_FIXTURE_LARGEST_MOVE = 4448`) and `NUMBERS_CHORD_AFTER_THE_WORDS` = {29, 65} (a chord after the last word, placed by the rule 8 distance measured on letter chords; `NUMBERS_CHORD_AFTER_THE_WORDS_LARGEST_MOVE = 2780`); `SAMPLE_ALLOWANCE` and every fixture `.docx` unchanged; reason: deep review part B Important 5, fixed in `d26aeeb`. Revised again: the numbers fixture's four off-syllable chords were re-placed (lines 25, 27, 33 and 63: one more space before the chord, and on lines 27 and 33 one fewer after it so the next chord stays put; no other part of the package changed) and `NUMBERS_FIXTURE_OFF_SYLLABLE` and `NUMBERS_FIXTURE_LARGEST_MOVE` were removed, so those lines are held to `SAMPLE_ALLOWANCE` like every other; `NUMBERS_CHORD_AFTER_THE_WORDS` = {29, 65} stays as it was; reason: the user's decision of 2026-12-09 on deep review part B Important 5, fixed in `c08b8ce`. |

## Resume State

- Last completed task: Task 8: The public names, and the four Lorem samples rebuilt
- Commit SHA: 306e095
- Checkboxes: 55/55 ticked
- Next task: none (plan complete)
- Known-failing tests / caveats: Task 8 diverged: the numbers sample's chords sit up to 4.4 pt from the built ones on chord lines 25, 27, 29, 33, 63 and 65; the four off-syllable lines were since re-placed and their pin removed (`c08b8ce`), leaving the {29, 65} pin. Whole gate 2115 passed at 306e095. No `scripts/plan_end_gate.py` in this repo; the plan's own gate stood in. Deferred minor review findings are in the SDD ledger for the branch review.
