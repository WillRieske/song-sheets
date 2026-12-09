# Song Sheets Rule Checker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Spec:** `2026-11-21-song-sheet-tooling-design.md` (sections 4.2 `check` row, the rules part;
4.3 `sheets check`; 6; 11 step 8; 12.2 and 12.4 rows on `check`; 13)

**Goal:** Build `songsheets.check`, which checks a `.docx` chart or lyrics sheet against the
house-format rules of the rules document (its section 6), and the `sheets check <file.docx>`
command that prints the kind of sheet assumed, the page count and every rule break.

**Architecture:** One new module, `check`, reads a file with `docx_io.read_docx` and compares
it with the sizes and page setup in `profile`. The kind of sheet comes from the file name
(`- #`, `- G`, `- lyrics`, `<m-d-yy> chords` ...) and picks the rule set. Each rule is its own
small function returning `Finding`s (rules item, where, what); `check_document` runs them all.
The one rule that needs a rendered file (a chart is one page) takes a page count handed in by
the caller, so `check` never imports the renderer. The `sheets check` command
(`songsheets.commands.check`, in the command layout of the sibling `paragraphs` plan) passes
it a counter that renders the file with the sibling `render` package in a temporary folder.

**Tech Stack:** Python 3.12 standard library only (`re`, `enum`, `dataclasses`, `pathlib`,
`argparse`), pytest, ruff, mypy (strict), import-linter, as set up by the foundation plan.

## Global Constraints

- **Assume only what is on `main`:** `profile`, `metrics`, `chords`, `chordpro`, `placement`,
  `docx_io` and their tests. Six sibling plans (`files`, `render`, `compose`, `importers`,
  `service`, `paragraphs`) are being written at the same time and may be executed in parallel
  worktrees. This plan does not build any of their pieces; where it needs one, the
  "Dependencies" section names the narrow interface it uses.
- **Shared files may conflict with sibling plans:** `pyproject.toml` (import-linter layers,
  `[project.scripts]`), `tests/fitness/test_pure_imports.py` (the expected module set and the
  `TestAllowedInternal` rows), `src/songsheets/cli.py` and
  `src/songsheets/commands/__init__.py` (created by the `paragraphs` plan or by Task 9 here,
  whichever runs first), and `README.md` (the "Commands built so far" table). Each edit to
  them is its own small step. When a merge conflicts there, keep both sides: every sibling's
  module and this plan's `check` belong in the layer list, the expected set and the rows, as
  "The wave-1 import layers" (above "File Structure") gives them, with `check` in the entry
  `"songsheets.check | songsheets.importers | songsheets.notes | songsheets.service"`;
  `cli` and `commands` stay the two highest layers; both commands stay in `cli.py` and in the
  README table.
- **No runtime dependencies.** `check` imports only the standard library and `chords`,
  `profile` and `docx_io`. It never imports `render`, `files`, `commands` or `cli`; only the
  command module `songsheets.commands.check` imports `render`.
- **Running tests.** Every test command is written
  `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <test files> -q --no-testmon`
  (an unwrapped pytest command is blocked by a hook). `--no-testmon` makes every named test
  run, so "every test passes" means what it says: with testmon on (the `addopts` default), a
  re-run selects only the tests it thinks changed, and the fitness tests read files as text,
  which testmon cannot track. Inside a task, run only that task's test files; the whole
  suite runs once, in "After the last task". A wait on the machine-wide lock
  can be long, so run the command in the background when a tool call has a time limit.
  `ruff`, `mypy`, `lint-imports` and `pre-commit` need no wrapper.
- **No song words and no Scripture text** in any file: code, tests, fixtures, commit messages.
  Tests use Lorem Ipsum and the four `tests/fixtures/lorem-sample-*.docx` files only (spec
  section 7.1). Anything `check` prints quotes at most the first two words of a line.
- **No personal details:** no names, church names, license numbers or home folder paths.
  Write `<Songs folder>` for the user's Songs folder.
- **The rules document is the user's file and read-only.** Its path is in the user
  environment variable `SONGSHEETS_RULES_DOC`. Tests that read it, or the four samples beside
  it, carry the `local` marker, fail (never skip) when the files are missing, and do not run
  in CI. The commit gate runs them (`.claude/gate.json`, third test line).
- **`check` only reads.** It never writes, renames or deletes a file, in the song folder or
  anywhere else.
- **Unit test style** (`~/.claude/development-methodology.md`): a docstring
  `When ..., <function> should ....` and a `Function under test:` line, one
  `class Test<Name>:` per function under test, `# Arrange` / `# Act` / `# Assert`,
  value-only variants as one parametrized test.
- **Commits:** conventional commits, `git add` and `git commit` in separate commands, no
  attribution lines; check each landed with `git log --oneline -1`. American spelling.

## Scope

In this plan (spec section 11, step 8, the rules part of `sheets check`):

| Rules document item | What is checked | Function | Task |
|---|---|---|---|
| 5 (file naming) | The kind of sheet, from the file name | `kind_from_name` | 1 |
| 6 item 3, section 4 | Every run is Arial and its bold, italic, size and superscript is a format the kind uses | `allowed_formats`, `check_runs` | 2, 4 |
| 6 item 2; 1.1 header and footer; 1.5 item 4; 3A items 1 and 11 | Page size, margins, columns (the combined lyrics file's page is the user's answer to open question 2); no footer on a single sheet; the license footer on a combined file | `check_page`, `check_footer` | 1 (its profile), 3 |
| 6 items 1 and 4; 1.2; 1.3 item 2 | One section; no tabs, tables, page breaks, underline, color and the rest `docx_io` counts in `left_behind` | `check_left_behind` | 3 |
| 2.3 chord line items 1 and 4a | A chord line is bold throughout; a fine space is bold (spec 12.2) | `check_runs` | 4 |
| 6 items 1 and 4; 2.4 item 1b | A single sheet is one paragraph with no column break; a chart may have one column break before a `modulate to` cue | `check_paragraphs` | 5 |
| 3A items 2 and 9 | A combined file's paragraphs are single spaced with 8 pt after (or 0 pt, a gap closed up to fit a column); single sheets are not checked (the user's answer to open question 3) | `check_paragraph_spacing` | 5 |
| 6 item 5; 1.4 item 1; 2.4 item 1c | Every empty line's break is the spacer size; never two spacers in a row; the lining-up lines of a key-change chart are exempt | `check_spacers` | 5 |
| 6 item 6 | The first line is the title; the last line with text starts `CCLI` | `check_ends` | 6 |
| 6 item 7; 2.3 label line item 1 | A chord line has a lyric line under it unless it is a chord-only line; every label is one of the rules document's labels | `check_chart_lines` | 6 |
| all of the above | One call that runs every check | `check_document` | 7 |
| 2.8 item 1 | A chart is one page (needs a rendered page count) | `check_page_count`, `check_file` | 8 |
| spec 4.3 | `sheets check <file.docx>`: prints the kind assumed, the page count, each break; exit status | `commands.check` | 9 |

Out of scope (wave 2): `check --against` (chord comparison between two files), `--all` and
`--pages`.

Deferred, each with the reason, so a later plan can pick it up:

- **A chord line left at the bottom of a column with its lyric at the top of the next**
  (rules 2.8 item 3). It needs character positions from a rendered PDF, which `render`
  provides for `check --against` in wave 2; the rules document says to check it by eye.
- **Chords over their syllables** (rules 2.3 chord line items 3 to 5, 2.9). That is
  `check --against` against the source (spec section 6), wave 2.
- **Run formats in combined files.** The rules document gives reading headings, references,
  translations and verse numbers sizes (3A items 3 to 5) that `profile` does not hold yet;
  the `service` and `compose` plans add them. Until then a combined file's fonts are checked
  and its formats are not (`allowed_formats` raises for it).
- **Paragraph spacing on single sheets** (rules 2: single spacing, 0 pt before and after;
  3.2: 1.08 and 8 pt after). Not checked, by the user's answer to open question 3: a single
  sheet's one paragraph shows no space after, and the user's numbers and keyed samples
  inherit 8 pt after from Word's default style. Combined files are checked (Task 5).
- **The break format of lines that hold text** (the "line break after it" column of the
  rules document's tables 2.1, 3.1, 3.2). Section 6 does not list it.
- **A header part.** `docx_io` does not read headers, so "no header" (rules 1.1) is not
  checked; a footer is.
- **Slide sizes and markers on lyrics sheets** (rules 3.1 items 1 to 6: four-line blocks,
  chorus once, repeat markers under the last line). Section 6 does not list them.

## Dependencies on sibling plans

- **`render` (Task 9 only; `2026-12-08-song-sheets-render.md`).** `sheets check` prints the
  page count (spec 4.3) and reports a chart over one page. Task 9 uses three names the
  `songsheets.render` package exports:
  - `convert(source: Path, out_dir: Path, extension: str, ...) -> Path`: LibreOffice, in its
    own process with a time limit, writes `out_dir/<stem>.pdf`. Task 9 gives it a new
    temporary folder, so nothing is written beside the checked file.
  - `page_count(pdf: Path, ...) -> int`: Ghostscript's page count of that PDF.
  - `RenderError(Exception)`: raised when a program is missing, times out or fails; its
    message names the program and what to do.

  If the render plan's names change, Task 9 changes its references to match and says so in
  its as-built note. Tasks 1 to 8 do not need `render`: `check_file` takes any
  `count_pages` function, and its tests hand it a stand-in.
- **`paragraphs` (Task 9 only; `2026-12-08-song-sheets-paragraphs.md`).** That plan's Task 3
  creates the `sheets` entry point, `songsheets.cli` (a `COMMANDS` tuple and `main`) and
  `songsheets.commands` (`Command`, `CommandError`). Task 9 adds `commands/check.py` and one
  `COMMANDS` entry. If that plan has not run yet, Task 9 creates the two files with the same
  text as that plan's Task 3, apart from the import and `COMMANDS` lines of `cli.py`; a merge
  of the two branches then conflicts on those two lines only (Task 9, Step 3b says how to
  resolve it). `check` does not use `CommandError`: its "could not check" status is 2, not
  the 1 that `cli.run` gives a `CommandError` (Task 9, open question 1).
- Nothing from `files`, `compose`, `importers` or `service`: `check` only reads.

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
| `src/songsheets/check.py` (create) | Kinds from names, allowed formats, every rule check, the report | 1 to 8 |
| `src/songsheets/profile.py` (modify) | One new profile, `PACKET_LYRICS`: the combined lyrics file's page and footer (the user's answer to open question 2) | 1 |
| `tests/unit/test_profile.py`, `tests/unit/test_profile_rules_document.py` (modify) | `PACKET_LYRICS` pinned to its house values; a `local` test of it against rules document 3A item 11 | 1 |
| `tests/unit/test_check.py` (create) | Unit tests of `check`, on documents built in code and the four Lorem fixtures | 1 to 8 |
| `tests/unit/test_check_rules_document.py` (create) | `local` tests: `allowed_formats` against the rules document's section 4; the user's four Lorem samples pass | 2, 7 |
| `pyproject.toml` (modify, shared) | The `songsheets.check` layer (Task 1); the `songsheets.cli` and `songsheets.commands` layers and `[project.scripts] sheets` if absent (Task 9) | 1, 9 |
| `tests/fitness/test_pure_imports.py` (modify, shared) | The expected module set and a `TestAllowedInternal` row gain `check` (Task 1); the `commands` and `cli` rows gain `check`, and are added if absent (Task 9) | 1, 9 |
| `src/songsheets/commands/check.py` (create) | `sheets check`: the `Command`, its arguments, the page counter | 9 |
| `src/songsheets/cli.py`, `src/songsheets/commands/__init__.py` (modify, or create if absent; shared with `paragraphs`) | One import and one `COMMANDS` entry; or the two files as the `paragraphs` plan writes them | 9 |
| `tests/unit/test_command_check.py` (create) | Tests of `sheets check` through `cli.main`, with the renderer replaced | 9 |
| `README.md` (modify, shared) | A `sheets check` row in "Commands built so far" (Task 9); the Status row (after the last task) | 9, end |

The existing modules are used, not changed, except one new profile in `profile` (Task 1,
Step 1): `docx_io.read_docx` and its `Document`, `Paragraph` (with `spacing_after` and
`line_spacing`), `Line`, `Run`, `PageSetup`, `Footer`; `profile`'s sheet profiles, `LABELS`
and `FINE_SPACE_SIZES_PT`; `chords.parse_letters` and `parse_numbers` (to tell a chord line
from a misspelled label). No sibling wave-1 plan edits `profile.py` (each says so), so the
new profile should merge cleanly; it is still its own step and its own commit.

How the pieces meet:

```text
file name          -> kind_from_name -> Kind (sheet, large print, keys) -> SheetProfile
read_docx(path)    -> Document -> numbered_lines -> every check_* function -> [Finding]
commands.check.count_pages (render.convert + render.page_count, temp folder) -> pages
                   -> check_page_count -> [Finding]                         (Task 9 wires it)
check_file         -> Report   -> Report.lines(name) -> printed by `sheets check`
```

Two facts about `docx_io` the checks rely on:

- A column break is read as the start of a new `Paragraph` with `column_break_before=True`
  (`docx_io._ParagraphReader.column_break`). So "one paragraph" counts the paragraphs that do
  not start with a column break, and "no column break" counts those that do.
- The last line of a paragraph is ended by the paragraph mark; in the house samples it is an
  empty line whose break is 7 pt (rules 1.2 item 5), so it passes the spacer check.

What the checks found on real files, as a sense of scale: the finished code was tried, read
only, on the 163 charts and slide lyrics sheets under `<Songs folder>` saved since 2020 (16
more had names `kind_from_name` refuses, such as `- Copy` or `- see 5-31-20`). Every one of
the user's four Lorem samples passed. Older charts report what rules document section 7
already lists (0.3 in bottom margins, 11 pt cues and authors, chord-only lines spaced with
two spaces, full-size blank lines), which is the intended result.

---

### Task 1: The kind of sheet from its file name (`check` module start)

Spec section 4.3: "The rule set depends on the kind of sheet, which is taken from the file
name; the output says which kind was assumed." Names follow rules document section 5.

**Files:**

- Modify: `src/songsheets/profile.py` (one new profile, `PACKET_LYRICS`, after
  `PACKET_LARGE_PRINT`)
- Modify: `tests/unit/test_profile.py` (the import, `ALL_PROFILES`, `HOUSE_VALUES`)
- Modify: `tests/unit/test_profile_rules_document.py` (the import; one test in
  `TestPageValues`)
- Create: `src/songsheets/check.py`
- Create: `tests/unit/test_check.py`
- Modify: `pyproject.toml:80-81` (shared: a new top layer)
- Modify: `tests/fitness/test_pure_imports.py:219-230` and `:343-356` (shared: the expected
  module set and a `TestAllowedInternal` row)

**Interfaces:**

- Consumes: `songsheets.profile.SheetProfile` and the six profiles `CHART`,
  `CHART_LARGE_PRINT`, `SLIDE_LYRICS`, `CONGREGATION_LYRICS`, `PACKET`, `PACKET_LARGE_PRINT`.
- Produces:
  - `songsheets.profile.PACKET_LYRICS: SheetProfile` (name `"packet-lyrics"`): the combined
    lyrics file's page (US Letter; top and bottom 0.3 in (432), left and right 0.2 in (288);
    two columns, 0.1 in (144) gap), the packet's footer sizes (6 pt license, 12 pt page
    number) and the slide lyrics sheet's sizes (3A item 11: each song's slide lyrics).
  - `class CheckError(ValueError)`
  - `class Sheet(enum.Enum)`: `NUMBERS_CHART`, `KEYED_CHART`, `SLIDE_LYRICS`,
    `CONGREGATION_LYRICS`, `COMBINED_CHORDS`, `COMBINED_LYRICS`; each value is the name the
    output prints (`"numbers chart"` ...).
  - `@dataclass(frozen=True) class Kind: sheet: Sheet; large_print: bool = False;
    keys: tuple[str, ...] = ()` with properties `is_chart: bool`, `is_combined: bool`,
    `profile: SheetProfile` and `def describe(self) -> str`.
  - `def kind_from_name(name: str) -> Kind` (raises `CheckError` starting with `name`).
  - `@dataclass(frozen=True) class Finding: rule: str; where: str; message: str` with
    `__str__` giving `"<where>: <message> (rules <rule>)"`.

- [x] **Step 1: Add the combined lyrics file's profile (shared file: `profile.py`)**

The user's answer to open question 2 (2026-12-08) gives the combined lyrics file a page of
its own, the one their real combined lyrics files use, and adds it to rules document 3A
item 11. `profile` is where every page setup lives, so it gets one new profile. This is the
only edit this plan makes to `profile.py`; no sibling wave-1 plan edits that file, but keep
this step to these lines so a merge stays simple.

1. In `tests/unit/test_profile.py`, add `PACKET_LYRICS,` to the names imported from
   `songsheets.profile` (after `PACKET_LARGE_PRINT,`), add `PACKET_LYRICS,` as the last entry
   of `ALL_PROFILES`, and add this entry at the end of `HOUSE_VALUES`:

   ```python
       "packet-lyrics": {
           **_NO_EXTRAS,
           **_LYRICS_SIZES,
           "margin_top": 432,
           "margin_bottom": 432,
           "margin_left": 288,
           "margin_right": 288,
           "authors_break_pt": 10,
           "repeat_marker_pt": 12,
           "repeat_marker_break_pt": 7,
           "blank_slide_note_pt": 12,
           "footer_license_pt": 6,
           "footer_page_number_pt": 12,
       },
   ```

   Two tests in that file read every profile in `ALL_PROFILES` and now see the new one too
   (the combined lyrics file holds slide lyrics, with their repeat markers, and the combined
   files' footer). Update them:

   - In `test_only_the_slide_sheet_has_a_repeat_marker`, rename it
     `test_only_slide_lyrics_have_a_repeat_marker`, make its docstring's first line
     `When every profile is read, SheetProfile should give a repeat marker to slide lyrics only.`,
     and make its assertion `assert with_marker == ["slide-lyrics", "packet-lyrics"]`.
   - In `test_only_the_packets_have_a_footer`, rename it
     `test_only_the_combined_files_have_a_footer`, make its docstring's first line
     `When every profile is read, SheetProfile should give a footer to combined files only.`,
     and make its assertion
     `assert with_footer == ["packet", "packet-large-print", "packet-lyrics"]`.

2. In `tests/unit/test_profile_rules_document.py`, add `PACKET_LYRICS,` to the names
   imported from `songsheets.profile` (after `PACKET,`), and add this test to
   `TestPageValues`, after `test_packet_page_item`:

   ```python
       def test_packet_lyrics_page_item(self) -> None:
           """When rules document 3A item 11 is read, PACKET_LYRICS should hold its page.

           Function under test: :data:`songsheets.profile.PACKET_LYRICS`
           """
           # Arrange
           text = _flat("3A")
           item = text[text.index("Combined lyrics file") :]
           margins = _search(
               r"margins top ([\d.]+) in, left ([\d.]+) in, right ([\d.]+) in, bottom ([\d.]+) in",
               item,
           )
           gap = _search(r"two columns with a ([\d.]+) in gap", item)
           top, left, right, bottom = (round(float(v) * 1440) for v in margins.groups())
           sheet = PACKET_LYRICS

           # Act
           found = (
               (sheet.margin_top, sheet.margin_left, sheet.margin_right, sheet.margin_bottom),
               sheet.column_gap,
               sheet.columns,
           )

           # Assert
           assert found == ((top, left, right, bottom), round(float(gap.group(1)) * 1440), 2)
   ```

   It reads item 11 in item 1's words (`two columns with a 0.1 in gap; margins top 0.3 in,
   left 0.2 in, right 0.2 in, bottom 0.3 in`). If the item the user added words its page
   differently, change the two patterns to its words; do not skip or loosen the test.

3. Run the two test files and see the new tests fail:

   ```bash
   python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_profile.py tests/unit/test_profile_rules_document.py -q --no-testmon
   ```

   Expected: collection errors, `ImportError: cannot import name 'PACKET_LYRICS'`.

4. In `src/songsheets/profile.py`, add after the `PACKET_LARGE_PRINT` profile and its
   docstring:

   ```python
   PACKET_LYRICS = SheetProfile(
       name="packet-lyrics",
       title_pt=14,
       title_break_pt=14,
       authors_pt=10,
       authors_break_pt=10,
       body_pt=14,
       repeat_marker_pt=12,
       repeat_marker_break_pt=7,
       blank_slide_note_pt=12,
       spacer_pt=7,
       ccli_pt=6,
       footer_license_pt=6,
       footer_page_number_pt=12,
       page_width=_LETTER_WIDTH,
       page_height=_LETTER_HEIGHT,
       margin_top=432,
       margin_bottom=432,
       margin_left=288,
       margin_right=288,
       columns=2,
       column_gap=144,
   )
   """A combined lyrics file (rules document 3A item 11): each song's slide lyrics sizes, on a
   page of its own (top and bottom 0.3 in, sides 0.2 in) with the 1.5 footer."""
   ```

5. Run the tests again, then format, lint, type-check and commit:

   ```bash
   python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_profile.py tests/unit/test_profile_rules_document.py -q --no-testmon
   uv run ruff format src/songsheets/profile.py tests/unit/test_profile.py tests/unit/test_profile_rules_document.py
   uv run ruff check src/songsheets/profile.py tests/unit/test_profile.py tests/unit/test_profile_rules_document.py
   uv run mypy
   ```

   Expected: every test passes (the `local` one needs `SONGSHEETS_RULES_DOC` set and item 11
   to state the page); no errors.

   ```bash
   git add src/songsheets/profile.py tests/unit/test_profile.py tests/unit/test_profile_rules_document.py
   ```

   ```bash
   git commit -m "feat(profile): add the combined lyrics file's page"
   ```

   Then check it landed: `git log --oneline -1` shows the message above.

- [x] **Step 2: Write the failing tests**

Create `tests/unit/test_check.py`:

```python
"""Unit tests for :mod:`songsheets.check`: the house-format rule checker.

Every document here is Lorem Ipsum, built in code or read from the four fixture samples.
"""

from __future__ import annotations

import pytest

from songsheets import profile
from songsheets.check import CheckError, Finding, Kind, Sheet, kind_from_name

NUMBERS = Kind(Sheet.NUMBERS_CHART)
KEYED = Kind(Sheet.KEYED_CHART, keys=("G",))
KEY_CHANGE = Kind(Sheet.KEYED_CHART, keys=("G", "A"))
LARGE_KEYED = Kind(Sheet.KEYED_CHART, large_print=True, keys=("G",))
SLIDE = Kind(Sheet.SLIDE_LYRICS)
CONGREGATION = Kind(Sheet.CONGREGATION_LYRICS)
COMBINED = Kind(Sheet.COMBINED_CHORDS)
COMBINED_LYRICS = Kind(Sheet.COMBINED_LYRICS)


class TestKindFromName:
    """Tests of :func:`songsheets.check.kind_from_name`."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("Lorem Ipsum - #.docx", NUMBERS),
            ("Lorem Ipsum - G.docx", KEYED),
            ("Lorem Ipsum - G,A.docx", KEY_CHANGE),
            ("Lorem Ipsum - G, A.docx", KEY_CHANGE),
            ("Lorem Ipsum - Bb.docx", Kind(Sheet.KEYED_CHART, keys=("Bb",))),
            ("Lorem Ipsum - G capo 3.docx", KEYED),
            ("Lorem Ipsum - G, short.docx", KEYED),
            ("Lorem - Ipsum - G.docx", KEYED),
            ("Lorem Ipsum - G (large print).docx", LARGE_KEYED),
            ("Lorem Ipsum - G (blues, no bridge, large print).docx", LARGE_KEYED),
            ("Lorem Ipsum - # (large print).docx", Kind(Sheet.NUMBERS_CHART, large_print=True)),
            ("Lorem Ipsum - lyrics.docx", SLIDE),
            ("Lorem Ipsum - PPT Lyrics.docx", SLIDE),
            ("Lorem Ipsum - lyrics (congregation sheet).docx", CONGREGATION),
            ("Lorem Ipsum - lyrics (congregation sheet, no bridge).docx", CONGREGATION),
            ("Lorem Ipsum - lyrics (large print).docx", SLIDE),
            ("11-22-26 chords.docx", COMBINED),
            ("11-22-26 chords (large print).docx", Kind(Sheet.COMBINED_CHORDS, large_print=True)),
            ("1-5-27 lyrics.docx", COMBINED_LYRICS),
            ("Lorem Ipsum - G.DOCX", KEYED),
        ],
    )
    def test_names(self, name: str, expected: Kind) -> None:
        """When a house file name is read, kind_from_name should give its kind of sheet.

        Function under test: :func:`songsheets.check.kind_from_name`
        """
        # Act
        kind = kind_from_name(name)

        # Assert
        assert kind == expected

    @pytest.mark.parametrize(
        "name",
        ["Lorem Ipsum.docx", "Lorem Ipsum - Copy.docx", "Lorem Ipsum - G.doc", "Lorem - .docx"],
    )
    def test_unknown_names(self, name: str) -> None:
        """When a name is none of the house shapes, kind_from_name should raise naming it.

        Function under test: :func:`songsheets.check.kind_from_name`
        """
        # Act & Assert
        with pytest.raises(CheckError, match="^" + name.replace(".", r"\.")):
            kind_from_name(name)


class TestKind:
    """Tests of :class:`songsheets.check.Kind`."""

    @pytest.mark.parametrize(
        ("kind", "expected"),
        [
            (NUMBERS, profile.CHART),
            (KEYED, profile.CHART),
            (LARGE_KEYED, profile.CHART_LARGE_PRINT),
            (SLIDE, profile.SLIDE_LYRICS),
            (CONGREGATION, profile.CONGREGATION_LYRICS),
            (COMBINED, profile.PACKET),
            (Kind(Sheet.COMBINED_CHORDS, large_print=True), profile.PACKET_LARGE_PRINT),
            (COMBINED_LYRICS, profile.PACKET_LYRICS),
        ],
    )
    def test_profile(self, kind: Kind, expected: profile.SheetProfile) -> None:
        """When a kind is asked for its profile, it should give the matching sheet profile.

        Function under test: :attr:`songsheets.check.Kind.profile`
        """
        # Act
        found = kind.profile

        # Assert
        assert found == expected

    @pytest.mark.parametrize(
        ("kind", "expected"),
        [
            (NUMBERS, "numbers chart"),
            (KEY_CHANGE, "keyed chart in G,A"),
            (LARGE_KEYED, "keyed chart in G (large print)"),
            (COMBINED_LYRICS, "combined lyrics file"),
        ],
    )
    def test_describe(self, kind: Kind, expected: str) -> None:
        """When a kind is described, describe should name the sheet, keys and large print.

        Function under test: :meth:`songsheets.check.Kind.describe`
        """
        # Act
        text = kind.describe()

        # Assert
        assert text == expected

    @pytest.mark.parametrize(
        ("kind", "chart", "combined"),
        [(KEYED, True, False), (SLIDE, False, False), (COMBINED_LYRICS, False, True)],
    )
    def test_is_chart_and_is_combined(self, kind: Kind, chart: bool, combined: bool) -> None:
        """When a kind is asked, is_chart and is_combined should say which group it is in.

        Function under test: :attr:`songsheets.check.Kind.is_chart`
        """
        # Act
        found = (kind.is_chart, kind.is_combined)

        # Assert
        assert found == (chart, combined)


class TestFinding:
    """Tests of :class:`songsheets.check.Finding`."""

    def test_str(self) -> None:
        """When a finding is printed, it should give where, what, and the rule in one line.

        Function under test: :meth:`songsheets.check.Finding.__str__`
        """
        # Arrange
        finding = Finding("6.5", "line 4", "an empty line whose break is 12 pt, not 7 pt")

        # Act
        text = str(finding)

        # Assert
        assert text == "line 4: an empty line whose break is 12 pt, not 7 pt (rules 6.5)"
```

- [x] **Step 3: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_check.py -q --no-testmon
```

Expected: a collection error, `ModuleNotFoundError: No module named 'songsheets.check'`.

- [x] **Step 4: Write the implementation**

Create `src/songsheets/check.py`:

```python
"""Check a Word song sheet against the house format (rules document section 6).

The kind of sheet is taken from the file name (spec section 4.3, ``sheets check``), and the
rule set depends on it. A single chart or lyrics sheet is one paragraph with no column break.
A chart that changes key may have one column break, before a section whose cue starts
``modulate to`` (rules document 2.4, item 1b). A combined file has many paragraphs and may
have column breaks (rules document 3A, items 2 and 9). Findings name the rule and the line,
and quote no more than the first two words of a line (spec rule 7.1).
"""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from pathlib import PurePath

from songsheets import profile
from songsheets.profile import SheetProfile


class CheckError(ValueError):
    """A file that cannot be checked; the message names the file and the reason."""


class Sheet(enum.Enum):
    """The kinds of sheet the checker knows, each named as the output names it."""

    NUMBERS_CHART = "numbers chart"
    KEYED_CHART = "keyed chart"
    SLIDE_LYRICS = "slide lyrics sheet"
    CONGREGATION_LYRICS = "congregation lyrics sheet"
    COMBINED_CHORDS = "combined chords file"
    COMBINED_LYRICS = "combined lyrics file"


_CHARTS = (Sheet.NUMBERS_CHART, Sheet.KEYED_CHART)
_COMBINED = (Sheet.COMBINED_CHORDS, Sheet.COMBINED_LYRICS)


@dataclass(frozen=True)
class Kind:
    """What a file is taken to be: the sheet, large print or not, and a keyed chart's keys."""

    sheet: Sheet
    large_print: bool = False
    keys: tuple[str, ...] = ()

    @property
    def is_chart(self) -> bool:
        """Whether the file is a single numbers or keyed chart."""
        return self.sheet in _CHARTS

    @property
    def is_combined(self) -> bool:
        """Whether the file is a combined chords or combined lyrics file."""
        return self.sheet in _COMBINED

    @property
    def profile(self) -> SheetProfile:
        """The profile whose sizes and page setup the file is checked against."""
        if self.is_chart:
            return profile.CHART_LARGE_PRINT if self.large_print else profile.CHART
        if self.sheet is Sheet.SLIDE_LYRICS:
            return profile.SLIDE_LYRICS
        if self.sheet is Sheet.CONGREGATION_LYRICS:
            return profile.CONGREGATION_LYRICS
        if self.sheet is Sheet.COMBINED_LYRICS:
            return profile.PACKET_LYRICS
        return profile.PACKET_LARGE_PRINT if self.large_print else profile.PACKET

    def describe(self) -> str:
        """Name the kind as the output prints it: ``keyed chart in G,A (large print)``."""
        text = self.sheet.value
        if self.keys:
            text += " in " + ",".join(self.keys)
        return text + (" (large print)" if self.large_print else "")


_TRAILING_NOTE = re.compile(r"\s*\(([^()]*)\)\s*$")
_COMBINED_STEM = re.compile(r"\d{1,2}-\d{1,2}-\d{2} (chords|lyrics)", re.IGNORECASE)
_KEY = re.compile(r"[A-G][#b]?m?")


def kind_from_name(name: str) -> Kind:
    """Return the kind of sheet a file name says it is (rules document section 5).

    ``<Song> - #`` is a numbers chart; ``<Song> - G`` or ``- D,E`` (or ``- D, E``) a keyed
    chart, with any words after the key (``- G capo 3``) taken as a variant note;
    ``<Song> - lyrics`` and the older ``- PPT lyrics`` a slide lyrics sheet;
    ``- lyrics (congregation sheet)`` a congregation lyrics sheet; ``<m-d-yy> chords`` and
    ``<m-d-yy> lyrics`` combined files. Notes in parentheses at the end (``(large print)``,
    ``(blues, no bridge)``) are read for ``large print`` and ``congregation sheet`` only;
    large print applies to charts and the combined chords file. Letter case is ignored
    except in a key. ``name`` may be a whole path; only its last part is read.

    Raises:
        CheckError: The name does not end in ``.docx``, or is none of the shapes above. The
            message starts with ``name``.

    """
    path = PurePath(name)
    if path.suffix.lower() != ".docx":
        raise CheckError(f"{name}: not a .docx file")
    stem = path.stem
    notes: list[str] = []
    while (match := _TRAILING_NOTE.search(stem)) is not None:
        notes.extend(part.strip().lower() for part in match.group(1).split(","))
        stem = stem[: match.start()]
    large_print = "large print" in notes
    combined = _COMBINED_STEM.fullmatch(stem.strip())
    if combined is not None:
        if combined.group(1).lower() == "chords":
            return Kind(Sheet.COMBINED_CHORDS, large_print=large_print)
        return Kind(Sheet.COMBINED_LYRICS)
    _, dash, tail = stem.rpartition(" - ")
    parts = [part.strip() for part in tail.split(",")]
    words = parts[0].split()
    if dash and words:
        lowered = [word.lower() for word in words]
        if lowered[0] == "lyrics" or lowered[:2] == ["ppt", "lyrics"]:
            if "congregation sheet" in notes:
                return Kind(Sheet.CONGREGATION_LYRICS)
            return Kind(Sheet.SLIDE_LYRICS)
        if words[0] == "#":
            return Kind(Sheet.NUMBERS_CHART, large_print=large_print)
        if _KEY.fullmatch(words[0]) is not None:
            more = [part for part in parts[1:] if _KEY.fullmatch(part) is not None]
            return Kind(Sheet.KEYED_CHART, large_print=large_print, keys=(words[0], *more))
    raise CheckError(
        f"{name}: the kind of sheet is not known from the name; check reads "
        "'<Song> - #', '<Song> - <key>', '<Song> - lyrics', "
        "'<Song> - lyrics (congregation sheet)', '<m-d-yy> chords' and '<m-d-yy> lyrics'"
    )


@dataclass(frozen=True)
class Finding:
    """One rule break: the rules document item, where it is, and what is wrong."""

    rule: str
    where: str
    message: str

    def __str__(self) -> str:
        """Print the finding as one line: ``line 12: ... (rules 6.3)``."""
        return f"{self.where}: {self.message} (rules {self.rule})"
```

- [x] **Step 5: Run the tests and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_check.py -q --no-testmon
```

Expected: every test passes.

- [x] **Step 6: Add `check` to the import layers (shared file: `pyproject.toml`)**

This edit may conflict with sibling plans that add their own layers; keep every line.
In `pyproject.toml`, in the `layers` list of the first import-linter contract, put
`songsheets.check` in the entry "The wave-1 import layers" (above "File Structure") gives
it, `"songsheets.check | songsheets.importers | songsheets.notes | songsheets.service"`. If a
sibling already made that entry (it holds `songsheets.importers`, `songsheets.notes` or
`songsheets.service`), add `songsheets.check` to it as its first module, for example
`"songsheets.check | songsheets.notes",`. If not, add `"songsheets.check",` as a new entry
directly above the `chordpro` entry, below `"songsheets.compose",` and the command entries
if they are there. On `main` the list then starts:

```toml
layers = [
    "songsheets.check",
    "songsheets.chordpro | songsheets.placement | songsheets.docx_io",
```

Never put `check` in the `compose` entry or in its own entry stacked above or below one of
`importers`, `notes` or `service`: either would let one of them import the other and make a
`TestAllowedInternal` row wrong.

- [x] **Step 7: Add `check` to the expected module set (shared file: the fitness test)**

These two edits may conflict with sibling plans; keep every module name and every row both
sides add. In `tests/fitness/test_pure_imports.py`:

1. In `test_the_real_rules_are_the_six_modules_and_the_placement_pair`, change the
   docstring's first line to
   `"""When the real pyproject.toml is read, LAYERS should hold every module.` (the wording
   every wave-1 plan uses; leave the test's name as it is) and add `"check"` to the set in
   the first assertion, after `"render"` and before any other sibling's name (the canonical
   order of "The wave-1 import layers"); on `main`:

   ```python
           assert names == {
               "profile",
               "metrics",
               "chords",
               "chordpro",
               "placement",
               "docx_io",
               "check",
           }
   ```

2. In `TestAllowedInternal.test_each_module_may_import_the_lower_layers`, add a row after the
   `("docx_io", ...)` row (after the `files` and `render` rows, if they are there). `check`
   sits above every module on `main`, so it may import all six:

   ```python
               ("check", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io"}),
   ```

   With `files` or `render` on the branch (both join the `chordpro` entry), add them to this
   row after `"docx_io"`. Add `"check"`, after `"render"` and before `"importers"`, to the
   row of each of `compose`, `commands` and `cli` that is on the branch; the rows of
   `importers`, `notes` and `service`, which share the entry, do not change. Write a changed
   row on one line, then run `uv run ruff format tests/fitness/test_pure_imports.py`.

- [x] **Step 8: Run the import rules and the fitness tests**

```bash
uv run lint-imports
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness/test_pure_imports.py tests/unit/test_check.py -q --no-testmon
```

Expected: `lint-imports` reports every contract kept; every test passes.

- [x] **Step 9: Format, lint and type-check**

```bash
uv run ruff format src/songsheets/check.py tests/unit/test_check.py tests/fitness/test_pure_imports.py
uv run ruff check src/songsheets/check.py tests/unit/test_check.py tests/fitness/test_pure_imports.py
uv run mypy
```

Expected: no errors.

- [x] **Step 10: Commit**

```bash
git add src/songsheets/check.py tests/unit/test_check.py pyproject.toml tests/fitness/test_pure_imports.py
```

```bash
git commit -m "feat(check): tell the kind of sheet from its file name"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`ed95575`):** diverged — (task commit `a7b6159`; minor fixes in `ed95575`) the renamed repeat-marker test docstring in `tests/unit/test_profile.py` reads "When profiles are read, ..." (the brief's line was over ruff's 100-character limit); in `ed95575` the test covering both `is_chart` and `is_combined` was split into `test_is_chart` and `test_is_combined`; reason: Minor review findings fixed under the user's standing rule (no change to what the checker accepts). Commits `299ae87`, `a7b6159`. Deep review: `kind_from_name` reads the first word of every comma part, so `- G,A capo 2` is a keyed chart in G,A (`61d77c7`); reason: deep review part A Minor 2. Then: a key in a file name counts only at the end of the name (`_keys_of`): a key alone or comma-separated keys, each optionally followed by `capo N` or `short`, and optionally a parenthesized note, so `Lorem - A new day` and `Lorem - Em dolor` are not keyed charts; `- #` and `- lyrics` count only as the whole tail (`d36082a`); a lyrics name takes only the notes `congregation sheet` and `no bridge` (white space inside a note is normalized), and `large print` on a lyrics name is a `CheckError` ("large print is for charts only") (`d1972e0`); reason: deep review, the user's and coordinator's decisions of 2026-12-09. Re-review: the unknown-names test also covers `Lorem - capo 2, G` (the first part of a key tail must be a key); reason: re-review of the review fixes, 2026-12-09.

### Task 2: The run formats each kind of sheet allows

Rules document section 6 item 3: "every run's bold / italic / size / superscript combination
is a row of the table in section 4." The set is built from each kind's profile, so a large
print chart allows its own sizes (rules 2.6) and the regular sizes are not repeated here. A
cue's ordinal ending (the `st` of `1st`) is on the line in a regular chart and superscript
in a large print chart (the user's answer of 2026-12-08, open question 4; the user is adding
it to rules 2.5 item 3 and section 4). So only a large print chart allows the superscript cue
format, bold italic 12 pt superscript; in a regular chart a superscript ordinal ending is a
6.3 break, and Task 4 reports one on the line in large print. The `local` test checks the
regular sheets' formats against section 4, and the large print chart against section 4's
"large print only" row.

The two Lorem chart fixtures were made before that answer: their cue `1st` has a
superscript `st`. Step 5 rewrites them with the `st` on the line, so they stay house-format
samples for Task 7 to 9 (the `compose` plan's keyed comparison accepts either form).

**Files:**

- Modify: `src/songsheets/check.py` (imports; add `Format` and `allowed_formats` after
  `Finding`)
- Modify: `tests/unit/test_check.py` (imports; add two test classes at the end)
- Create: `tests/unit/test_check_rules_document.py`

**Interfaces:**

- Consumes: `Kind`, `Kind.profile` (Task 1); `docx_io.Run`; the profile fields `title_pt`,
  `authors_pt`, `body_pt`, `ccli_pt`, `small_word_pt`, `cue_pt`, `repeat_marker_pt`,
  `blank_slide_note_pt`.
- Produces:
  - `@dataclass(frozen=True) class Format: size: float; bold: bool = False;
    italic: bool = False; superscript: bool = False` with
    `@classmethod def of(cls, run: Run) -> Format` and `def describe(self) -> str`
    (`"bold italic superscript 11 pt"`, `"regular 12 pt"`).
  - `def allowed_formats(kind: Kind) -> frozenset[Format]` (raises `ValueError` for a
    combined file).

- [x] **Step 1: Write the failing tests**

In `tests/unit/test_check.py`, replace the import block (everything from
`from __future__ import annotations` to the last `from songsheets...` line) with:

```python
from __future__ import annotations

import pytest

from songsheets import profile
from songsheets.check import (
    CheckError,
    Finding,
    Format,
    Kind,
    Sheet,
    allowed_formats,
    kind_from_name,
)
from songsheets.docx_io import Run
```

Add at the end of the file:

```python
class TestFormat:
    """Tests of :class:`songsheets.check.Format`."""

    @pytest.mark.parametrize(
        ("fmt", "expected"),
        [
            (Format(12.0), "regular 12 pt"),
            (Format(10.5, bold=True), "bold 10.5 pt"),
            (
                Format(11.0, bold=True, italic=True, superscript=True),
                "bold italic superscript 11 pt",
            ),
        ],
    )
    def test_describe(self, fmt: Format, expected: str) -> None:
        """When a format is described, describe should name its toggles and size.

        Function under test: :meth:`songsheets.check.Format.describe`
        """
        # Act
        text = fmt.describe()

        # Assert
        assert text == expected

    def test_of(self) -> None:
        """When a run is given, of should keep its size, bold, italic and superscript.

        Function under test: :meth:`songsheets.check.Format.of`
        """
        # Arrange
        source = Run("st", 11.0, bold=True, italic=True, superscript=True, font="Calibri")

        # Act
        fmt = Format.of(source)

        # Assert
        assert fmt == Format(11.0, bold=True, italic=True, superscript=True)


class TestAllowedFormats:
    """Tests of :func:`songsheets.check.allowed_formats`."""

    def test_chart(self) -> None:
        """When a regular chart is asked for, allowed_formats should list its ten formats.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Act
        found = allowed_formats(KEYED)

        # Assert
        assert found == {
            Format(16, bold=True),
            Format(10, italic=True),
            Format(12),
            Format(12, bold=True),
            Format(12, bold=True, superscript=True),
            Format(10, bold=True),
            Format(12, bold=True, italic=True),
            Format(12, italic=True),
            Format(11, bold=True, italic=True),
            Format(6),
        }

    def test_large_print_chart(self) -> None:
        """When a large print chart is asked for, allowed_formats should use the 2.6 sizes.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Act
        found = allowed_formats(LARGE_KEYED)

        # Assert
        assert {Format(18, bold=True), Format(14), Format(11, bold=True), Format(7)} <= found
        assert Format(12, bold=True, italic=True, superscript=True) in found
        assert Format(12) not in found

    def test_slide_lyrics(self) -> None:
        """When a slide lyrics sheet is asked for, allowed_formats should list its six formats.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Act
        found = allowed_formats(SLIDE)

        # Assert
        assert found == {
            Format(14, bold=True),
            Format(10, italic=True),
            Format(14),
            Format(12, bold=True),
            Format(12, italic=True),
            Format(6),
        }

    def test_congregation_lyrics(self) -> None:
        """When a congregation sheet is asked for, there should be no marker or note format.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Act
        found = allowed_formats(CONGREGATION)

        # Assert
        assert found == {Format(14, bold=True), Format(10, italic=True), Format(14), Format(6)}

    @pytest.mark.parametrize("kind", [COMBINED, COMBINED_LYRICS])
    def test_combined_files_are_not_listed(self, kind: Kind) -> None:
        """When a combined file is asked for, allowed_formats should raise: not checked yet.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Act & Assert
        with pytest.raises(ValueError, match="not checked yet"):
            allowed_formats(kind)
```

Create `tests/unit/test_check_rules_document.py`:

```python
"""Tests of songsheets.check against the user's rules document and the samples beside it.

They read the user's own files (found through ``SONGSHEETS_RULES_DOC``), so they are
``local``: they fail, never skip, when the files are missing, and CI does not run them. The
rules-document helpers are shared with the profile's own local test.
"""

from __future__ import annotations

import pytest

from songsheets.check import Format, Kind, Sheet, allowed_formats
from tests.unit.test_profile_rules_document import _section

pytestmark = pytest.mark.local

LARGE_PRINT_ONLY = "large print only"
"""Marks a section 4 row for large print alone, such as a cue's superscript ordinal ending."""


def _table_formats(*, large_print_only: bool = False) -> set[Format]:
    """Return the format of every row of rules document section 4 that a run can have.

    The spacer row is a line break, not a run, and the two footer rows are the combined
    file's footer, which ``check_footer`` judges; all three are left out. Rows whose element
    says "large print only" are returned alone with ``large_print_only``, and left out
    otherwise.
    """
    rows = [line for line in _section("4") if line.startswith("|")][2:]
    found: set[Format] = set()
    for row in rows:
        cells = [cell.strip().replace("`", "") for cell in row.strip().strip("|").split("|")]
        if len(cells) < 5:
            pytest.fail(f"section 4 row {row!r} has fewer than five cells")
        element, bold, italic, size, other = cells[:5]
        if element == "Spacer line break" or "footer" in element:
            continue
        if (LARGE_PRINT_ONLY in element.lower()) != large_print_only:
            continue
        found.add(
            Format(
                float(size),
                bold=bold == "yes",
                italic=italic == "yes",
                superscript="superscript" in other,
            )
        )
    return found


class TestAllowedFormatsAgainstTheRules:
    """allowed_formats against the quick reference table of the rules document."""

    def test_section_four(self) -> None:
        """When section 4 is read, allowed_formats should give its rows for regular sheets.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Arrange
        listed = _table_formats()
        kinds = [Kind(Sheet.KEYED_CHART), Kind(Sheet.SLIDE_LYRICS), Kind(Sheet.CONGREGATION_LYRICS)]

        # Act
        ours = set().union(*(allowed_formats(kind) for kind in kinds))

        # Assert
        assert ours == listed

    def test_the_large_print_only_row(self) -> None:
        """When section 4's large print only row is read, a large print chart should allow it.

        The row the user is adding (2026-12-08) reads
        ``| Ordinal ending in a cue, large print only | yes | yes | 12 | superscript |``.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Arrange
        listed = _table_formats(large_print_only=True)

        # Act
        ours = allowed_formats(Kind(Sheet.KEYED_CHART, large_print=True, keys=("G",)))

        # Assert
        assert listed == {Format(12, bold=True, italic=True, superscript=True)}
        assert listed <= ours
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_check.py tests/unit/test_check_rules_document.py -q --no-testmon
```

Expected: collection errors, `ImportError: cannot import name 'Format' from 'songsheets.check'`.

- [x] **Step 3: Write the implementation**

In `src/songsheets/check.py`, replace the import block with:

```python
from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from pathlib import PurePath

from songsheets import profile
from songsheets.docx_io import Run
from songsheets.profile import SheetProfile
```

Add after the `Finding` class:

```python
@dataclass(frozen=True)
class Format:
    """The parts of a run's format the house format sets: size in points and three toggles."""

    size: float
    bold: bool = False
    italic: bool = False
    superscript: bool = False

    @classmethod
    def of(cls, run: Run) -> Format:
        """Return the format of ``run``."""
        return cls(run.size, run.bold, run.italic, run.superscript)

    def describe(self) -> str:
        """Name the format in words: ``bold italic superscript 11 pt`` or ``regular 12 pt``."""
        words = [
            word
            for word, on in (
                ("bold", self.bold),
                ("italic", self.italic),
                ("superscript", self.superscript),
            )
            if on
        ]
        return f"{' '.join(words) or 'regular'} {self.size:g} pt"


def allowed_formats(kind: Kind) -> frozenset[Format]:
    """Return every run format a sheet of this kind may use (rules document sections 2-4).

    Built from the kind's profile, so a large print chart allows its own sizes. A chart allows
    the title, authors, road map, tempo, labels, chords and lyrics (bold or regular body size,
    bold superscript), the small words (``sus``, ``maj``, ``add``), the instrumental note
    (bold italic and italic body size, 2.7), the cue and the CCLI line; a large print chart
    also the cue's superscript ordinal ending (2.5 item 3: on the line in a regular chart,
    superscript in large print, the user's answer of 2026-12-08). A slide lyrics sheet allows
    the title, authors, verse and chorus, repeat marker, blank-slide note and CCLI line; a
    congregation sheet the same without the marker and note. Fine spaces are judged apart
    (``check_runs``).

    Raises:
        ValueError: The kind is a combined file, whose run formats are not checked yet.

    """
    if kind.is_combined:
        raise ValueError(f"run formats of a {kind.sheet.value} are not checked yet")
    sheet = kind.profile
    formats = {
        Format(sheet.title_pt, bold=True),
        Format(sheet.authors_pt, italic=True),
        Format(sheet.body_pt),
        Format(sheet.body_pt, bold=True),
        Format(sheet.ccli_pt),
    }
    if kind.is_chart:
        assert sheet.small_word_pt is not None and sheet.cue_pt is not None
        formats |= {
            Format(sheet.body_pt, bold=True, superscript=True),
            Format(sheet.small_word_pt, bold=True),
            Format(sheet.body_pt, bold=True, italic=True),
            Format(sheet.body_pt, italic=True),
            Format(sheet.cue_pt, bold=True, italic=True),
        }
        if kind.large_print:
            formats.add(Format(sheet.cue_pt, bold=True, italic=True, superscript=True))
    if sheet.repeat_marker_pt is not None:
        formats.add(Format(sheet.repeat_marker_pt, bold=True))
    if sheet.blank_slide_note_pt is not None:
        formats.add(Format(sheet.blank_slide_note_pt, italic=True))
    return frozenset(formats)
```

- [x] **Step 4: Run the tests and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_check.py tests/unit/test_check_rules_document.py -q --no-testmon
```

Expected: every test passes. The `local` tests need `SONGSHEETS_RULES_DOC` set; unset, they
fail by design with a message saying so. They also need the user's edit of rules section 4
(the "large print only" row; the user is making it): until then `test_the_large_print_only_row`
fails, and says what is missing.

- [x] **Step 5: Put the cue's ordinal ending on the line in the two chart fixtures**

The keyed and numbers fixtures each hold one cue `1st` whose `st` is a bold italic
superscript run. Rewrite each file with that run on the line, keeping every other byte of
every other part and each part's place, name, date and compression:

```bash
uv run python - <<'EOF'
"""Put the cue's ordinal ending on the line in the two Lorem chart fixtures."""
import zipfile
from pathlib import Path

OLD = (
    b'<w:b/><w:i/><w:vertAlign w:val="superscript"/></w:rPr>'
    b'<w:t xml:space="preserve">st</w:t>'
)
NEW = b'<w:b/><w:i/></w:rPr><w:t xml:space="preserve">st</w:t>'
for name in ("keyed", "numbers"):
    path = Path("tests/fixtures") / f"lorem-sample-{name}.docx"
    with zipfile.ZipFile(path) as archive:
        parts = [(info, archive.read(info)) for info in archive.infolist()]
    found = [data.count(OLD) for info, data in parts if info.filename == "word/document.xml"]
    assert found == [1], (name, found)
    with zipfile.ZipFile(path, "w") as archive:
        for info, data in parts:
            if info.filename == "word/document.xml":
                data = data.replace(OLD, NEW)
            archive.writestr(info, data)
    print(name, "rewritten")
EOF
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_docx_io.py tests/fitness -q --no-testmon
```

Expected: `keyed rewritten`, `numbers rewritten`; every test passes (the `docx_io` tests
still find the numbers fixture's superscript `7` runs, and the Lorem-only fitness test reads
the same words). Running the script a second time stops at its `assert`: run it once.

- [x] **Step 6: Format, lint and type-check**

```bash
uv run ruff format src/songsheets/check.py tests/unit/test_check.py tests/unit/test_check_rules_document.py
uv run ruff check src/songsheets/check.py tests/unit/test_check.py tests/unit/test_check_rules_document.py
uv run mypy
```

Expected: no errors.

- [x] **Step 7: Commit**

```bash
git add src/songsheets/check.py tests/unit/test_check.py tests/unit/test_check_rules_document.py tests/fixtures/lorem-sample-keyed.docx tests/fixtures/lorem-sample-numbers.docx
```

```bash
git commit -m "feat(check): list the run formats each kind of sheet allows"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`ed95575`):** diverged — (task commit `89e80a9`; minor fixes in `ed95575`) `allowed_formats` raises `ValueError` naming the profile instead of an `assert` for mypy narrowing; the rules-document helpers moved to a new public shared module `tests/rules_document.py` (`RULES_DOC_ENV`, `rules_text`, `section`), so no test imports a private `_section`; reason: Minor review findings fixed under the user's standing rule (no change to what the checker accepts).

### Task 3: Page setup, footer, and what the file holds that the format never uses

Rules document section 6 item 2 (page size, margins and columns match 1.1; a combined
chords file's 3A item 1, a combined lyrics file's 3A item 11), 1.1 (no header or
footer on a single sheet), 1.5 item 4 (a combined file's footer: `CCLI License #` centered at
6 pt, the page number at 12 pt), and every count `docx_io` keeps in `Document.left_behind`:
section breaks (6 item 1, one section), tabs, tables and page breaks (6 item 4), underline,
color, highlights, capitals and the rest (1.3 item 2), alignment and indents (1.2 item 2),
and anything else (1.2 item 3). Lengths are printed in inches with the raw value:
`0.3 in (432)`. The license number is never printed (spec 7.1a).

**Files:**

- Modify: `src/songsheets/check.py` (imports; add a "the file as a whole" part after
  `allowed_formats`)
- Modify: `tests/unit/test_check.py` (imports; shared builders after the kind constants;
  three test classes at the end)

**Interfaces:**

- Consumes: `Kind`, `Sheet`, `Finding` (Task 1); `docx_io.Document`, `PageSetup`, `Footer`;
  the profile fields `page_width`, `page_height`, `margin_*`, `columns`, `column_gap`,
  `footer_license_pt`, `footer_page_number_pt` (through `Kind.profile`, which gives a
  combined lyrics file `profile.PACKET_LYRICS` from Task 1, Step 1).
- Produces:
  - `def check_page(page: PageSetup, kind: Kind) -> list[Finding]`
  - `def check_footer(document: Document, kind: Kind) -> list[Finding]`
  - `def check_left_behind(document: Document) -> list[Finding]`
  - Test builders in `tests/unit/test_check.py`, used by every later task: `run(...)`,
    `line(...)`, `document(...)`, `chart(...)`, `chart_lines(...)`, `rules(...)` and the
    line constants `TITLE`, `AUTHORS`, `ROAD_MAP`, `SPACER`, `VERSE`, `CHORDS`, `LYRIC`,
    `CCLI`, `MARK`, and `PACKET_FOOTER`.

- [x] **Step 1: Write the failing tests**

In `tests/unit/test_check.py`, replace the import block with:

```python
from __future__ import annotations

import pytest

from songsheets import profile
from songsheets.check import (
    CheckError,
    Finding,
    Format,
    Kind,
    Sheet,
    allowed_formats,
    check_footer,
    check_left_behind,
    check_page,
    kind_from_name,
)
from songsheets.docx_io import Document, Footer, Line, PageSetup, Paragraph, Run
```

Add after the line `COMBINED_LYRICS = Kind(Sheet.COMBINED_LYRICS)`:

```python
def run(
    text: str,
    size: float = 12.0,
    *,
    bold: bool = False,
    italic: bool = False,
    superscript: bool = False,
    font: str = "Arial",
) -> Run:
    """Return a run; the defaults are a regular 12 pt Arial lyric."""
    return Run(text, size, bold=bold, italic=italic, superscript=superscript, font=font)


def line(*runs: Run, break_size: float = 12.0, break_bold: bool = False) -> Line:
    """Return a line of ``runs`` ended by a break of ``break_size``."""
    return Line(runs=runs, break_size=break_size, break_bold=break_bold)


TITLE = line(run("Lorem Ipsum", 16, bold=True), break_size=14, break_bold=True)
AUTHORS = line(run("Dolor Sit", 10, italic=True))
ROAD_MAP = line(run("V1-C", bold=True), run("    64 bpm"), break_size=7)
SPACER = line(break_size=7)
VERSE = line(run("Verse 1", bold=True), break_bold=True)
CHORDS = line(run("G          C", bold=True), break_bold=True)
LYRIC = line(run("Lorem ipsum dolor"))
CCLI = line(run("CCLI Song # 0000000", 6), break_size=6)
MARK = line(break_size=7)
PACKET_FOOTER = Footer(center=(run("CCLI License # 00000", 6),), page_number_size=12.0)


def chart_lines(*body: Line) -> tuple[Line, ...]:
    """Return a whole chart's lines: header, spacer, ``body``, spacer, CCLI line, mark."""
    return (TITLE, AUTHORS, ROAD_MAP, SPACER, *body, SPACER, CCLI, MARK)


def document(
    *paragraphs: tuple[Line, ...],
    breaks: tuple[bool, ...] = (),
    page: PageSetup | None = None,
    footer: Footer | None = None,
    left_behind: dict[str, int] | None = None,
) -> Document:
    """Return a document of ``paragraphs``; ``breaks[i]`` puts a column break before one."""
    return Document(
        paragraphs=tuple(
            Paragraph(lines=lines, column_break_before=i < len(breaks) and breaks[i])
            for i, lines in enumerate(paragraphs)
        ),
        page=page or PageSetup(),
        footer=footer,
        left_behind=left_behind or {},
    )


def chart(*body: Line) -> Document:
    """Return a one-paragraph chart holding ``body`` between its header and CCLI line."""
    return document(chart_lines(*body))


def rules(findings: list[Finding]) -> set[str]:
    """Return the rules items the findings name."""
    return {finding.rule for finding in findings}
```

Add at the end of the file:

```python
class TestCheckPage:
    """Tests of :func:`songsheets.check.check_page`."""

    def test_house_page(self) -> None:
        """When the page is the house page, check_page should report nothing.

        Function under test: :func:`songsheets.check.check_page`
        """
        # Act
        findings = check_page(PageSetup(), KEYED)

        # Assert
        assert findings == []

    def test_old_bottom_margin(self) -> None:
        """When the bottom margin is the older 0.3 in, check_page should report it in inches.

        Function under test: :func:`songsheets.check.check_page`
        """
        # Arrange
        page = PageSetup(margin_bottom=432)

        # Act
        findings = check_page(page, KEYED)

        # Assert
        assert findings == [
            Finding(
                "6.2", "page setup", "bottom margin is 0.3 in (432); the rules say 0.2 in (288)"
            )
        ]

    def test_one_column(self) -> None:
        """When the page has one column, check_page should report the column count.

        Function under test: :func:`songsheets.check.check_page`
        """
        # Act
        findings = check_page(PageSetup(columns=1), SLIDE)

        # Assert
        assert findings == [Finding("6.2", "page setup", "1 columns; the rules say 2")]

    def test_combined_chords_file(self) -> None:
        """When a combined chords file has the packet page, check_page should report nothing.

        Function under test: :func:`songsheets.check.check_page`
        """
        # Arrange
        page = PageSetup(margin_bottom=720, margin_left=432, margin_right=720)

        # Act
        findings = check_page(page, COMBINED)

        # Assert
        assert findings == []

    def test_combined_lyrics_file(self) -> None:
        """When a combined lyrics file has its own page, check_page should report nothing.

        Function under test: :func:`songsheets.check.check_page`
        """
        # Arrange
        page = PageSetup(margin_bottom=432)

        # Act
        findings = check_page(page, COMBINED_LYRICS)

        # Assert
        assert findings == []

    def test_combined_lyrics_file_on_the_chords_page(self) -> None:
        """When a combined lyrics file has the chords packet's page, each margin is reported.

        Function under test: :func:`songsheets.check.check_page`
        """
        # Arrange
        page = PageSetup(margin_bottom=720, margin_left=432, margin_right=720)

        # Act
        findings = check_page(page, COMBINED_LYRICS)

        # Assert
        assert [finding.message for finding in findings] == [
            "bottom margin is 0.5 in (720); the rules say 0.3 in (432)",
            "left margin is 0.3 in (432); the rules say 0.2 in (288)",
            "right margin is 0.5 in (720); the rules say 0.2 in (288)",
        ]


class TestCheckFooter:
    """Tests of :func:`songsheets.check.check_footer`."""

    @pytest.mark.parametrize(
        ("kind", "footer", "expected"),
        [
            (KEYED, None, []),
            (KEYED, PACKET_FOOTER, [Finding("1.1", "footer", "a single sheet has no footer")]),
            (COMBINED, PACKET_FOOTER, []),
            (COMBINED_LYRICS, PACKET_FOOTER, []),
            (
                COMBINED,
                None,
                [Finding("1.5 item 4", "footer", "a combined file needs the license footer")],
            ),
        ],
    )
    def test_footer_present_or_not(
        self, kind: Kind, footer: Footer | None, expected: list[Finding]
    ) -> None:
        """When a file has or lacks a footer, check_footer should want one only on combined files.

        Function under test: :func:`songsheets.check.check_footer`
        """
        # Arrange
        doc = document(chart_lines(), footer=footer)

        # Act
        findings = check_footer(doc, kind)

        # Assert
        assert findings == expected

    def test_wrong_footer(self) -> None:
        """When the footer's text, size and page number are wrong, check_footer should say each.

        Function under test: :func:`songsheets.check.check_footer`
        """
        # Arrange
        footer = Footer(center=(run("Lorem 00000", 8),), page_number_size=10.0)
        doc = document(chart_lines(), footer=footer)

        # Act
        findings = check_footer(doc, COMBINED)

        # Assert
        assert [finding.message for finding in findings] == [
            "the footer does not start 'CCLI License #'",
            "the license text is 8 pt; the rules say 6 pt",
            "the page number is 10 pt; the rules say 12 pt",
        ]

    def test_no_page_number(self) -> None:
        """When a combined file's footer has no page number, check_footer should say so.

        Function under test: :func:`songsheets.check.check_footer`
        """
        # Arrange
        footer = Footer(center=(run("CCLI License # 00000", 6),), page_number_size=None)

        # Act
        findings = check_footer(document(chart_lines(), footer=footer), COMBINED)

        # Assert
        assert findings == [Finding("1.5 item 4", "footer", "the footer has no page number")]

    def test_license_number_is_not_printed(self) -> None:
        """When the license text is the wrong size, check_footer should not print the number.

        Function under test: :func:`songsheets.check.check_footer`
        """
        # Arrange
        footer = Footer(center=(run("CCLI License # 13579", 8),), page_number_size=12.0)

        # Act
        findings = check_footer(document(chart_lines(), footer=footer), COMBINED)

        # Assert
        assert findings
        assert all("13579" not in str(finding) for finding in findings)


class TestCheckLeftBehind:
    """Tests of :func:`songsheets.check.check_left_behind`."""

    def test_nothing_left_behind(self) -> None:
        """When docx_io counted nothing, check_left_behind should report nothing.

        Function under test: :func:`songsheets.check.check_left_behind`
        """
        # Act
        findings = check_left_behind(chart())

        # Assert
        assert findings == []

    def test_each_key_once_with_its_rule(self) -> None:
        """When docx_io counted several things, each should be reported once with its rule.

        Function under test: :func:`songsheets.check.check_left_behind`
        """
        # Arrange
        doc = document(
            chart_lines(),
            left_behind={"tabs": 2, "colored text": 1, "styles": 3, "comments": 0},
        )

        # Act
        findings = check_left_behind(doc)

        # Assert
        assert findings == [
            Finding("1.3 item 2", "file", "the file holds 1 colored text"),
            Finding("1.2 item 3", "file", "the file holds 3 styles"),
            Finding("6.4", "file", "the file holds 2 tabs"),
        ]

    @pytest.mark.parametrize(
        ("key", "rule"),
        [
            ("section breaks", "6.1"),
            ("tables", "6.4"),
            ("page breaks", "6.4"),
            ("indents", "1.2 item 2"),
        ],
    )
    def test_rules_of_the_section_six_keys(self, key: str, rule: str) -> None:
        """When docx_io counted a break section 6 names, it should be reported under that item.

        Function under test: :func:`songsheets.check.check_left_behind`
        """
        # Arrange
        doc = document(chart_lines(), left_behind={key: 1})

        # Act
        findings = check_left_behind(doc)

        # Assert
        assert rules(findings) == {rule}
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_check.py -q --no-testmon
```

Expected: a collection error, `ImportError: cannot import name 'check_footer'`.

- [x] **Step 3: Write the implementation**

In `src/songsheets/check.py`, replace the line `from songsheets.docx_io import Run` with:

```python
from songsheets.docx_io import Document, PageSetup, Run
```

Add after `allowed_formats`:

```python
# ---------- the file as a whole ----------

_PAGE_FIELDS = (
    ("page_width", "page width"),
    ("page_height", "page height"),
    ("margin_top", "top margin"),
    ("margin_bottom", "bottom margin"),
    ("margin_left", "left margin"),
    ("margin_right", "right margin"),
    ("columns", "column count"),
    ("column_gap", "column gap"),
)

_LEFT_BEHIND_RULES: dict[str, str] = {
    "tabs": "6.4",
    "tables": "6.4",
    "page breaks": "6.4",
    "section breaks": "6.1",
    "sizes out of range": "6.3",
    "page setup out of range": "6.2",
    "underlined text": "1.3 item 2",
    "colored text": "1.3 item 2",
    "highlights": "1.3 item 2",
    "capitals": "1.3 item 2",
    "strikethrough": "1.3 item 2",
    "subscript": "1.3 item 2",
    "hidden text": "1.3 item 2",
    "alignment": "1.2 item 2",
    "indents": "1.2 item 2",
    "space before": "1.2 item 2",
    "fixed line heights": "1.2 item 2",
}
"""The rules item each ``Document.left_behind`` key breaks; any other key breaks 1.2 item 3."""


def _inches(twips: int) -> str:
    """Write a length in twentieths of a point as inches, ``0.2 in (288)``."""
    return f"{twips / 1440:g} in ({twips})"


def check_page(page: PageSetup, kind: Kind) -> list[Finding]:
    """Compare the page size, margins and columns with the kind's profile (rules 6, item 2).

    A combined chords file has the packet's page (rules 3A item 1) and a combined lyrics file
    its own (3A item 11).
    """
    wanted = kind.profile
    findings: list[Finding] = []
    for field, words in _PAGE_FIELDS:
        found, expected = getattr(page, field), getattr(wanted, field)
        if found == expected:
            continue
        if field == "columns":
            message = f"{found} columns; the rules say {expected}"
        else:
            message = f"{words} is {_inches(found)}; the rules say {_inches(expected)}"
        findings.append(Finding("6.2", "page setup", message))
    return findings


def check_footer(document: Document, kind: Kind) -> list[Finding]:
    """Check the footer: none on a single sheet (1.1), the license line on a combined file (1.5).

    The license number itself is never printed.
    """
    footer = document.footer
    if not kind.is_combined:
        if footer is None:
            return []
        return [Finding("1.1", "footer", "a single sheet has no footer")]
    if footer is None:
        return [Finding("1.5 item 4", "footer", "a combined file needs the license footer")]
    findings: list[Finding] = []
    wanted = kind.profile
    text = "".join(run.text for run in footer.center).strip()
    if not text.startswith("CCLI License #"):
        findings.append(
            Finding("1.5 item 4", "footer", "the footer does not start 'CCLI License #'")
        )
    sizes = {run.size for run in footer.center}
    if sizes and sizes != {wanted.footer_license_pt}:
        found = ", ".join(f"{size:g}" for size in sorted(sizes))
        findings.append(
            Finding(
                "1.5 item 4",
                "footer",
                f"the license text is {found} pt; the rules say {wanted.footer_license_pt:g} pt",
            )
        )
    if footer.page_number_size is None:
        findings.append(Finding("1.5 item 4", "footer", "the footer has no page number"))
    elif footer.page_number_size != wanted.footer_page_number_pt:
        findings.append(
            Finding(
                "1.5 item 4",
                "footer",
                f"the page number is {footer.page_number_size:g} pt; "
                f"the rules say {wanted.footer_page_number_pt:g} pt",
            )
        )
    return findings


def check_left_behind(document: Document) -> list[Finding]:
    """Report everything ``docx_io`` counted that the house format never uses, one per key."""
    return [
        Finding(_LEFT_BEHIND_RULES.get(key, "1.2 item 3"), "file", f"the file holds {count} {key}")
        for key, count in sorted(document.left_behind.items())
        if count
    ]
```

- [x] **Step 4: Run the tests and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_check.py -q --no-testmon
```

Expected: every test passes.

- [x] **Step 5: Format, lint and type-check**

```bash
uv run ruff format src/songsheets/check.py tests/unit/test_check.py
uv run ruff check src/songsheets/check.py tests/unit/test_check.py
uv run mypy
```

Expected: no errors.

- [x] **Step 6: Commit**

```bash
git add src/songsheets/check.py tests/unit/test_check.py
```

```bash
git commit -m "feat(check): check page setup, footer and what the file should not hold"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`ed95575`):** diverged — (task commit `8f3f77c`; minor fixes in `ed95575`) `check_page` uses typed attribute access instead of `getattr` over a `_PAGE_FIELDS` name table (same order and findings) and says "1 column" not "1 columns"; `test_rule_of_each_key` covers every `_LEFT_BEHIND_RULES` key plus the fallback; reason: Minor review findings fixed under the user's standing rule (no change to what the checker accepts). Deep review: a left-behind finding reads `<key>: <count> in the file` (`b266fa1`); `check_footer` also reports a license text that is not Arial (6.3) or is bold (1.5 item 4) (`a0517f5`); reason: deep review part A Minor 1 and 4.

### Task 4: Lines, labels and run formats

Rules document section 6 item 3 (every run is Arial and has an allowed format), 2.4 item 0a
(the numbers chart's flat sign is Segoe UI Symbol), 2.3 chord line item 1 (a chord line is
bold throughout, spaces included) and spec 12.2 ("`check` reports a fine space that is not
bold"). Each kind of break is reported once, naming its first line and how many more there
are, so an 11 pt chart gives three findings, not three hundred.

A line is classed by its runs that are not italic (a cue or note is italic):

- the **header** is the lines before the first empty line (title, authors, road map; rules
  2.1); it is never a chord line;
- a **bold line** has every worded, not italic run bold; on a chart it is a label, something
  shaped like a label (`Turn`, `Prechorus`: a capitalized word that is not a chord), or a
  chord line;
- a **note** starts with italic text (rules 2.7: `outro:  A E | D`); it is not a chord line.

`is_label` accepts each base of `profile.LABELS` (`Verse`, `Chorus`, `Pre-Chorus` ...) with
or without a number, since rules 2.3 numbers verses and allows `Chorus 1`, `Chorus 2`.

**Files:**

- Modify: `src/songsheets/check.py` (imports; add a "lines" part and a "run formats" part
  after `check_left_behind`)
- Modify: `tests/unit/test_check.py` (imports; constants; five test classes at the end)

**Interfaces:**

- Consumes: `Format`, `allowed_formats` (Task 2); `Finding`, `Kind`, `Sheet` (Task 1);
  `docx_io.Line`, `Run`; `profile.LABELS`, `profile.FINE_SPACE_SIZES_PT`;
  `chords.parse_letters`, `chords.parse_numbers`, `chords.ChordError`.
- Produces (later tasks use these names):
  - `@dataclass(frozen=True) class NumberedLine: number: int; paragraph: int; line: Line`
  - `def numbered_lines(document: Document) -> list[NumberedLine]`
  - `def is_label(text: str) -> bool`, `def looks_like_label(text: str) -> bool`,
    `def is_chord_only(text: str) -> bool`
  - `def check_runs(lines: Sequence[NumberedLine], kind: Kind) -> list[Finding]`
  - private helpers Tasks 5 to 8 call: `_text_of`, `_is_empty`, `_first_words`, `_where`,
    `_header_numbers`, `_plain_text`, `_cue_text`, `_worded`, `_is_bold_line`,
    `_is_regular_line`, `_is_note`, `_is_ccli`, `_Tallies` (with `add(rule, message, line)`
    and `findings()`).

- [x] **Step 1: Write the failing tests**

In `tests/unit/test_check.py`, replace the import block with:

```python
from __future__ import annotations

import pytest

from songsheets import profile
from songsheets.check import (
    CheckError,
    Finding,
    Format,
    Kind,
    Sheet,
    allowed_formats,
    check_footer,
    check_left_behind,
    check_page,
    check_runs,
    is_chord_only,
    is_label,
    kind_from_name,
    looks_like_label,
    numbered_lines,
)
from songsheets.docx_io import Document, Footer, Line, PageSetup, Paragraph, Run
```

Add after the `COMBINED_LYRICS` line:

```python
FLAT = chr(0x266D)
```

Add at the end of the file:

```python
class TestNumberedLines:
    """Tests of :func:`songsheets.check.numbered_lines`."""

    def test_numbers_run_across_paragraphs(self) -> None:
        """When a file has two paragraphs, numbered_lines should number lines across both.

        Function under test: :func:`songsheets.check.numbered_lines`
        """
        # Arrange
        doc = document((TITLE, AUTHORS), (VERSE,), breaks=(False, True))

        # Act
        found = numbered_lines(doc)

        # Assert
        assert [(n.number, n.paragraph, n.line) for n in found] == [
            (1, 0, TITLE),
            (2, 0, AUTHORS),
            (3, 1, VERSE),
        ]


class TestIsLabel:
    """Tests of :func:`songsheets.check.is_label`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("Verse 1", True),
            ("Verse 12", True),
            ("Chorus", True),
            ("Chorus 2", True),
            ("Pre-Chorus 2", True),
            ("Refrain", True),
            ("Reading", True),
            ("Tag ", True),
            ("Turn", False),
            ("Prechorus", False),
            ("chorus", False),
            ("End:", False),
        ],
    )
    def test_labels(self, text: str, expected: bool) -> None:
        """When bold text is read, is_label should accept the rules document's labels only.

        Function under test: :func:`songsheets.check.is_label`
        """
        # Act & Assert
        assert is_label(text) is expected


class TestLooksLikeLabel:
    """Tests of :func:`songsheets.check.looks_like_label`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("Turn", True),
            ("Prechorus", True),
            ("End:", True),
            ("Lorem Ipsum 2", True),
            ("G", False),
            ("Am", False),
            ("Dsus", False),
            ("G          C", False),
            ("1          4", False),
            ("V1-C-V2", False),
            ("N.C.", False),
        ],
    )
    def test_shapes(self, text: str, expected: bool) -> None:
        """When bold text is read, looks_like_label should spot words that are not chords.

        Function under test: :func:`songsheets.check.looks_like_label`
        """
        # Act & Assert
        assert looks_like_label(text) is expected


class TestIsChordOnly:
    """Tests of :func:`songsheets.check.is_chord_only`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("A E | D", True),
            ("G", True),
            ("G          C", False),
            ("   G", False),
            ("4  | 1", False),
            ("", False),
        ],
    )
    def test_spacing(self, text: str, expected: bool) -> None:
        """When a chord line is read, is_chord_only should accept single spaces only.

        Function under test: :func:`songsheets.check.is_chord_only`
        """
        # Act & Assert
        assert is_chord_only(text) is expected


class TestCheckRuns:
    """Tests of :func:`songsheets.check.check_runs`."""

    def test_clean_chart(self) -> None:
        """When every run has a house format, check_runs should report nothing.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        cue = line(run("Verse 1  ", bold=True), run("lorem", 11, bold=True, italic=True))
        doc = chart(cue, CHORDS, LYRIC)

        # Act
        findings = check_runs(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    def test_one_finding_per_kind_of_break(self) -> None:
        """When two lyric lines are 11 pt, check_runs should report once, naming the first.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        small = line(run("Lorem ipsum dolor", 11))
        doc = chart(VERSE, CHORDS, small, CHORDS, small)

        # Act
        findings = check_runs(numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding(
                "6.3",
                "line 7 (Lorem ipsum) and 1 more",
                "regular 11 pt text, which a keyed chart does not use",
            )
        ]

    def test_fine_space_not_bold(self) -> None:
        """When a fine space on a chord line is not bold, check_runs should say so.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        chords = line(run("G   ", bold=True), run(" ", 6), run("C", bold=True))
        doc = chart(VERSE, chords, LYRIC)

        # Act
        findings = check_runs(numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding("2.3 chord line item 4a", "line 6 (G C)", "a fine space that is not bold")
        ]

    def test_bold_fine_space(self) -> None:
        """When a fine space on a chord line is bold, check_runs should report nothing.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        chords = line(run("G   ", bold=True), run(" ", 6, bold=True), run("C", bold=True))
        doc = chart(VERSE, chords, LYRIC)

        # Act
        findings = check_runs(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    def test_regular_space_on_chord_line(self) -> None:
        """When a chord line holds a regular 12 pt space, check_runs should report the line.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        chords = line(run("G", bold=True), run("      "), run("C", bold=True))
        doc = chart(VERSE, chords, LYRIC)

        # Act
        findings = check_runs(numbered_lines(doc), KEYED)

        # Assert
        assert rules(findings) == {"2.3 chord line item 1"}

    @pytest.mark.parametrize(("kind", "expected"), [(NUMBERS, []), (KEYED, ["6.3"])])
    def test_flat_sign_font(self, kind: Kind, expected: list[str]) -> None:
        """When a flat sign is in Segoe UI Symbol, check_runs should accept it on numbers charts.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        chords = line(run(FLAT, bold=True, font="Segoe UI Symbol"), run("7", bold=True))
        doc = chart(VERSE, chords, LYRIC)

        # Act
        findings = check_runs(numbered_lines(doc), kind)

        # Assert
        assert [finding.rule for finding in findings] == expected

    def test_other_font(self) -> None:
        """When a lyric is in another font, check_runs should name the font.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        doc = chart(VERSE, CHORDS, line(run("Lorem ipsum", font="Calibri")))

        # Act
        findings = check_runs(numbered_lines(doc), KEYED)

        # Assert
        assert [finding.message for finding in findings] == ["text in Calibri, not Arial"]

    def test_large_print_ccli_may_be_smaller(self) -> None:
        """When a large print chart's CCLI line is under 7 pt, check_runs should accept it.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        big = (
            line(run("Lorem Ipsum", 18, bold=True)),
            line(run("Dolor Sit", 10, italic=True)),
            SPACER,
            line(run("Verse 1", 14, bold=True)),
            line(run("Lorem ipsum", 14)),
            line(run("CCLI Song # 0000000", 6), break_size=6),
        )

        # Act
        findings = check_runs(numbered_lines(document(big)), LARGE_KEYED)

        # Assert
        assert findings == []

    @pytest.mark.parametrize(
        ("kind", "superscript", "expected"),
        [
            pytest.param(KEYED, False, set(), id="regular, on the line"),
            pytest.param(KEYED, True, {"6.3"}, id="regular, superscript"),
            pytest.param(LARGE_KEYED, True, set(), id="large print, superscript"),
            pytest.param(LARGE_KEYED, False, {"2.5 item 3"}, id="large print, on the line"),
        ],
    )
    def test_ordinal_ending_in_a_cue(
        self, kind: Kind, superscript: bool, expected: set[str]
    ) -> None:
        """When a cue holds 1st, check_runs should want st on the line, superscript in large print.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        body, cue, title = (14.0, 12.0, 18.0) if kind.large_print else (12.0, 11.0, 16.0)
        label = line(
            run("Verse 1  ", body, bold=True),
            run("intro: 1", cue, bold=True, italic=True),
            run("st", cue, bold=True, italic=True, superscript=superscript),
            run(" linea", cue, bold=True, italic=True),
        )
        lines = (
            line(run("Lorem Ipsum", title, bold=True)),
            line(run("Dolor Sit", 10, italic=True)),
            SPACER,
            label,
            line(run("Lorem ipsum", body)),
            line(run("CCLI Song # 0000000", 6), break_size=6),
        )

        # Act
        findings = check_runs(numbered_lines(document(lines)), kind)

        # Assert
        assert rules(findings) == expected

    def test_combined_file_fonts_only(self) -> None:
        """When a combined file has odd sizes, check_runs should check only its fonts.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        doc = document((line(run("Lorem ipsum", 9)), line(run("Dolor", font="Calibri"))))

        # Act
        findings = check_runs(numbered_lines(doc), COMBINED)

        # Assert
        assert [finding.message for finding in findings] == ["text in Calibri, not Arial"]
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_check.py -q --no-testmon
```

Expected: a collection error, `ImportError: cannot import name 'check_runs'`.

- [x] **Step 3: Write the implementation**

In `src/songsheets/check.py`, replace the import block with:

```python
from __future__ import annotations

import enum
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import PurePath

from songsheets import chords, profile
from songsheets.docx_io import Document, Line, PageSetup, Run
from songsheets.profile import SheetProfile
```

Add after `check_left_behind`:

```python
# ---------- lines ----------


@dataclass(frozen=True)
class NumberedLine:
    """A line with its number in the whole file (from 1) and its paragraph's index (from 0)."""

    number: int
    paragraph: int
    line: Line


def numbered_lines(document: Document) -> list[NumberedLine]:
    """Return every line of the file in order, numbered from 1 across paragraphs."""
    found: list[NumberedLine] = []
    for index, paragraph in enumerate(document.paragraphs):
        for line in paragraph.lines:
            found.append(NumberedLine(len(found) + 1, index, line))
    return found


def _text_of(line: Line) -> str:
    """Return a line's text."""
    return "".join(run.text for run in line.runs)


def _is_empty(line: Line) -> bool:
    """Whether a line holds no text other than spaces."""
    return not _text_of(line).strip(" ")


def _first_words(line: Line, count: int = 2) -> str:
    """Return the first ``count`` words of a line, the most any output quotes (rule 7.1)."""
    return " ".join(_text_of(line).split()[:count])


def _where(line: NumberedLine) -> str:
    """Name a line for a finding: its number and its first two words."""
    words = _first_words(line.line)
    return f"line {line.number}" + (f" ({words})" if words else "")


def _header_numbers(lines: Sequence[NumberedLine]) -> set[int]:
    """Return the numbers of a sheet's header lines: those before its first empty line.

    On a chart they are the title, authors and road map lines, with no spacer between them
    (rules 2.1). With no empty line at all, only the first line is the header.
    """
    header: set[int] = set()
    for numbered in lines:
        if _is_empty(numbered.line):
            return header
        header.add(numbered.number)
    return {lines[0].number} if lines else set()


def _plain_text(line: Line) -> str:
    """Return the text of a line's runs that are not italic: its chords or label, cue left out."""
    return "".join(run.text for run in line.runs if not run.italic)


def _cue_text(line: Line) -> str:
    """Return the text of a line's italic runs: its cue or note, stripped."""
    return "".join(run.text for run in line.runs if run.italic).strip()


def _worded(runs: Iterable[Run]) -> list[Run]:
    """Return the runs that hold text other than spaces."""
    return [run for run in runs if run.text.strip(" ")]


def _is_bold_line(line: Line) -> bool:
    """Whether every worded, not italic run of a line is bold, and there is at least one."""
    plain = [run for run in _worded(line.runs) if not run.italic]
    return bool(plain) and all(run.bold for run in plain)


def _is_regular_line(line: Line) -> bool:
    """Whether a line has worded, not italic runs and none of them is bold: a lyric line."""
    plain = [run for run in _worded(line.runs) if not run.italic]
    return bool(plain) and not any(run.bold for run in plain)


def _is_note(line: Line) -> bool:
    """Whether a line starts with italic text: an instrumental or intro note (rules 2.7)."""
    worded = _worded(line.runs)
    return bool(worded) and worded[0].italic


_LABEL_BASES = frozenset(re.sub(r" \d+$", "", label) for label in profile.LABELS)
_LABEL_SHAPE = re.compile(r"[A-Z][A-Za-z]*(?:[ -][A-Za-z]+)*(?: \d+)?:?")


def is_label(text: str) -> bool:
    """Whether ``text`` is a label of the rules document (2.3), with or without a number."""
    base = re.sub(r" \d+$", "", text.strip())
    return base in _LABEL_BASES


def _is_chord(token: str) -> bool:
    """Whether a token reads as a letter or numbers chord, or is a bar line."""
    if token == "|":
        return True
    for parse in (chords.parse_letters, chords.parse_numbers):
        try:
            parse(token)
        except chords.ChordError:
            continue
        return True
    return False


def looks_like_label(text: str) -> bool:
    """Whether bold text is shaped like a label (``Turn``, ``Prechorus:``) and is not a chord."""
    stripped = text.strip()
    return (
        _LABEL_SHAPE.fullmatch(stripped) is not None
        and len(stripped) > 1
        and not _is_chord(stripped.split()[0].rstrip(":"))
    )


def is_chord_only(text: str) -> bool:
    """Whether a chord line's text is spaced like a chord-only line: one space between tokens.

    A chord line over a lyric is spaced to its syllables, so it has a run of spaces somewhere
    or starts with spaces; a chord-only line (rules 2.4 item 3) does not.
    """
    return bool(text.strip()) and not text.startswith(" ") and "  " not in text.strip()


# ---------- run formats (rules 6, item 3) ----------

_FLAT_SIGN = chr(0x266D)
_SYMBOL_FONT = "Segoe UI Symbol"
_HOUSE_FONT = "Arial"


@dataclass
class _Tally:
    """Counts one kind of break across lines, so it is reported once with its first line."""

    rule: str
    message: str
    first: NumberedLine
    count: int = 1

    def finding(self) -> Finding:
        """Return the finding, naming the first line and how many more there are."""
        where = _where(self.first)
        if self.count > 1:
            where += f" and {self.count - 1} more"
        return Finding(self.rule, where, self.message)


class _Tallies:
    """Collects breaks by message, keeping the order each was first seen."""

    def __init__(self) -> None:
        self._by_message: dict[str, _Tally] = {}

    def add(self, rule: str, message: str, line: NumberedLine) -> None:
        """Count one break on ``line``."""
        tally = self._by_message.get(message)
        if tally is None:
            self._by_message[message] = _Tally(rule, message, line)
        else:
            tally.count += 1

    def findings(self) -> list[Finding]:
        """Return one finding per message."""
        return [tally.finding() for tally in self._by_message.values()]


def _is_ccli(line: Line) -> bool:
    """Whether a line is the CCLI line."""
    return _text_of(line).lstrip().startswith("CCLI")


_ORDINAL_ON_THE_LINE = re.compile(r"[0-9](?:st|nd|rd|th)\b")


def _ordinal_on_the_line(line: Line, sheet: SheetProfile) -> bool:
    """Whether a cue on ``line`` (bold italic at the cue size) has ``1st`` all on the line.

    Runs in any other format count as a gap, so a superscript ``st`` after a cue's ``1`` is
    not on the line.
    """
    cue = Format(sheet.cue_pt or sheet.body_pt, bold=True, italic=True)
    text = "".join(
        run.text if Format.of(run) == cue else "\0" * len(run.text) for run in line.runs
    )
    return _ORDINAL_ON_THE_LINE.search(text) is not None


def check_runs(lines: Sequence[NumberedLine], kind: Kind) -> list[Finding]:
    """Check every run's font and format (rules 6 item 3; 2.3 chord line item 1).

    Every run is Arial, except a run of flat signs in Segoe UI Symbol on a numbers chart
    (rules 2.4 item 0a). Every run's format is one of ``allowed_formats(kind)``; a large print
    chart's CCLI line may also be smaller than its size (rules 2.6). On a chart, every run of
    a chord line that is not a cue is bold: a run of spaces at a fine-space size that is not
    bold is reported as a fine space that is not bold (spec 12.2), and any other one as a
    chord line that is not bold throughout. A cue's ordinal ending (the ``st`` of ``1st``) is
    on the line in a regular chart, where a superscript one is a format break, and
    superscript in a large print chart, where one on the line is reported under 2.5 item 3
    (the user's answer of 2026-12-08). Each kind of break is one finding, naming its first
    line and how many more there are. A combined file's fonts are checked; its formats are
    not, yet.
    """
    tallies = _Tallies()
    allowed = None if kind.is_combined else allowed_formats(kind)
    sheet = kind.profile
    fine_sizes = set(profile.FINE_SPACE_SIZES_PT)
    header = _header_numbers(lines)
    for numbered in lines:
        line = numbered.line
        chord_line = (
            kind.is_chart
            and numbered.number not in header
            and _is_bold_line(line)
            and not _is_note(line)
            and not is_label(_plain_text(line))
            and not looks_like_label(_plain_text(line))
        )
        for run in line.runs:
            fmt = Format.of(run)
            flat = run.font == _SYMBOL_FONT and run.text.strip(_FLAT_SIGN) == ""
            if run.font != _HOUSE_FONT and not (flat and kind.sheet is Sheet.NUMBERS_CHART):
                tallies.add("6.3", f"text in {run.font}, not Arial", numbered)
            if chord_line and not run.bold and not run.italic:
                if run.text.strip(" ") == "" and run.size in fine_sizes:
                    tallies.add("2.3 chord line item 4a", "a fine space that is not bold", numbered)
                else:
                    tallies.add(
                        "2.3 chord line item 1", "a chord line not bold throughout", numbered
                    )
                continue
            if allowed is None or fmt in allowed:
                continue
            if chord_line and run.text.strip(" ") == "" and run.size in fine_sizes:
                continue
            if (
                kind.large_print
                and _is_ccli(line)
                and fmt == Format(run.size)
                and run.size <= sheet.ccli_pt
            ):
                continue
            tallies.add(
                "6.3", f"{fmt.describe()} text, which a {kind.sheet.value} does not use", numbered
            )
        if kind.is_chart and kind.large_print and _ordinal_on_the_line(line, sheet):
            tallies.add(
                "2.5 item 3",
                "an ordinal ending in a cue on the line; large print puts it superscript",
                numbered,
            )
    return tallies.findings()
```

- [x] **Step 4: Run the tests and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_check.py -q --no-testmon
```

Expected: every test passes.

- [x] **Step 5: Format, lint and type-check**

```bash
uv run ruff format src/songsheets/check.py tests/unit/test_check.py
uv run ruff check src/songsheets/check.py tests/unit/test_check.py
uv run mypy
uv run lint-imports
```

Expected: no errors; `check` now imports `chords`, which is a lower layer.

- [x] **Step 6: Commit**

```bash
git add src/songsheets/check.py tests/unit/test_check.py
```

```bash
git commit -m "feat(check): check each run's font and format, and fine spaces"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`ed95575`):** diverged — (task commit `d160da6`; minor fixes in `ed95575`) a finding's "and N more" counts distinct lines, not runs (`_Tally` keeps a set of line numbers; new test `test_two_runs_on_one_line_count_once`); `check_page`'s loop variable renamed `field` to `name`; reason: the plan's code counted runs against its own prose and docstring; task review finding, controller ruling, confirmed by the coordinator. In `ed95575`: tests for `_header_numbers` edge cases (through `check_chart_lines`) and for two different breaks giving two findings; reason: Minor review findings fixed under the user's standing rule (no change to what the checker accepts). Commits `1e3b978`, `d160da6`. Deep review: `_is_empty` and `_worded` count a line of only non-breaking spaces as empty, and `_header_numbers` ends the header at the first label or all-chord bold line when no spacer follows it (`75573f7`); reason: deep review part B Minor 3 and 5. Then: `_first_words` ends a word at an em or en dash as well as white space (a hyphen does not; a line of only dashes falls back to the white-space split), so `Lorem<em dash>ipsum dolor sit` quotes `Lorem ipsum` (`759edf7`); a label is a house label word in any letter case followed only by numbers, with an optional trailing colon (`is_label`, new `label_breaks` naming a wrong letter case or a colon), `looks_like_label` is one capitalized non-chord word then only numbers (so `Turn G` and `Lorem Ipsum 2` are not labels), and `is_chord_only(text, sheet)` also needs every token to be a chord or bar in the chart's spelling (`ed52b91`, `73c0b09`); reason: deep review, the user's and coordinator's decisions of 2026-12-09.
>
> **As built (later):** diverged — `is_chord_only` also accepts one repeat count (`x` and digits, any case) as the last token after at least one chord (`G C | D x2`); `check_runs` needed no change, since a line holding a chord is already a chord line and its count run is held to bold; reason: count of the owner's charts, 2026-12-09.

### Task 5: Paragraphs, column breaks and spacers

Rules document section 6 items 1 and 4 (one paragraph, no column or page breaks), with the
exceptions of spec section 13's row for 6 items 1 and 4 and section 6 of the spec: a chart
that changes key has one column break (rules 2.4 item 1b), recognized by a `modulate to` cue
on the first label after it; a combined file has many paragraphs and column breaks (rules 3A
items 2 and 9). Section 6 item 5 (every empty line's break is 7 pt; 8 pt in large print,
rules 2.6), with rules 1.4 item 1 (never two spacers in a row). On a key-change chart the
line the column break ends, and the empty lines at the top of column two that line it up
with column one (rules 2.4 item 1c, "each at that line's text size"), are exempt. A combined
file's blank lines are not checked (rules 3A item 9 uses small ones for column fitting).

A combined file's paragraph spacing is checked (the user's answer to open question 3,
2026-12-08): each reading and song is its own paragraph, single spaced with 8 pt after (rules
3A item 2). A smaller space after, down to 0 pt, also passes: rules 3A item 9 lets "the space
between paragraphs" be closed up to fit a column (the user's answer of 2026-12-08, open
question 6: anything from 0 pt up to and including 8 pt passes; more than 8 pt, or line
spacing other than single, is a break). A single chart or lyrics sheet's spacing is
not checked: its one paragraph's space after has no visible effect, and the user's samples
carry Word's default 8 pt. `docx_io` reads both values, resolved through styles, into
`Paragraph.spacing_after` and `Paragraph.line_spacing` (twentieths of a point; 240 is single
spacing).

**Files:**

- Modify: `src/songsheets/check.py` (add two parts after `check_runs`)
- Modify: `tests/unit/test_check.py` (imports; one constant and one helper; three test
  classes at the end)

**Interfaces:**

- Consumes: `NumberedLine`, `numbered_lines`, `is_label`, `_is_bold_line`, `_plain_text`,
  `_cue_text`, `_is_empty`, `_where`, `_Tallies` (Task 4).
- Produces:
  - `def check_paragraphs(document: Document, lines: Sequence[NumberedLine], kind: Kind) -> list[Finding]`
  - `def check_paragraph_spacing(document: Document, lines: Sequence[NumberedLine], kind: Kind) -> list[Finding]`
  - `def check_spacers(document: Document, lines: Sequence[NumberedLine], kind: Kind) -> list[Finding]`

- [x] **Step 1: Write the failing tests**

In `tests/unit/test_check.py`, add `check_paragraph_spacing,`, `check_paragraphs,` and
`check_spacers,` to the names imported from `songsheets.check`, keeping them in the order
ruff sorts them (the first two after `check_page,`, `check_spacers,` after `check_runs,`),
and add the line `from dataclasses import replace` directly above `import pytest`, with a
blank line between them.

Add after the `rules` helper function:

```python
MODULATE = line(
    run("Chorus  ", bold=True), run("modulate to A", 11, bold=True, italic=True), break_bold=True
)


def spaced(doc: Document, after: int | None, line_spacing: int | None = 240) -> Document:
    """Return ``doc`` with every paragraph's space after and line spacing set (twips)."""
    return replace(
        doc,
        paragraphs=tuple(
            replace(paragraph, spacing_after=after, line_spacing=line_spacing)
            for paragraph in doc.paragraphs
        ),
    )
```

Add at the end of the file:

```python
class TestCheckParagraphs:
    """Tests of :func:`songsheets.check.check_paragraphs`."""

    def test_one_paragraph(self) -> None:
        """When a single sheet is one paragraph, check_paragraphs should report nothing.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = chart(VERSE, CHORDS, LYRIC)

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    def test_two_paragraphs(self) -> None:
        """When a single chart has two paragraphs, check_paragraphs should report rule 6.1.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = document((TITLE, AUTHORS, ROAD_MAP, SPACER), (VERSE, CHORDS, LYRIC, CCLI, MARK))

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), KEYED)

        # Assert
        assert findings == [Finding("6.1", "file", "2 paragraphs; a single sheet is one paragraph")]

    def test_key_change_column_break(self) -> None:
        """When a chart's one column break comes before a modulate cue, it should pass.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = document(
            (TITLE, AUTHORS, ROAD_MAP, SPACER, VERSE, CHORDS, LYRIC),
            (SPACER, MODULATE, CHORDS, LYRIC, SPACER, CCLI, MARK),
            breaks=(False, True),
        )

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), KEY_CHANGE)

        # Assert
        assert findings == []

    def test_column_break_without_cue(self) -> None:
        """When a chart's column break has no modulate cue after it, it should be reported.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = document(
            (TITLE, AUTHORS, ROAD_MAP, SPACER, VERSE, CHORDS, LYRIC),
            (VERSE, CHORDS, LYRIC, SPACER, CCLI, MARK),
            breaks=(False, True),
        )

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding(
                "6.4",
                "line 8 (Verse 1)",
                "a column break with no 'modulate to' cue on the section after it",
            )
        ]

    def test_two_column_breaks_on_a_chart(self) -> None:
        """When a chart has two column breaks, check_paragraphs should report both.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = document(
            (TITLE, AUTHORS, ROAD_MAP, SPACER, VERSE, CHORDS, LYRIC),
            (MODULATE, CHORDS, LYRIC),
            (MODULATE, CHORDS, LYRIC, SPACER, CCLI, MARK),
            breaks=(False, True, True),
        )

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), KEY_CHANGE)

        # Assert
        assert [finding.rule for finding in findings] == ["6.4", "6.4"]

    def test_column_break_on_a_lyrics_sheet(self) -> None:
        """When a lyrics sheet has a column break, check_paragraphs should report it.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = document((TITLE, LYRIC), (LYRIC, CCLI), breaks=(False, True))

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), SLIDE)

        # Assert
        assert findings == [Finding("6.4", "line 3 (Lorem ipsum)", "a column break")]

    def test_combined_file(self) -> None:
        """When a combined file has many paragraphs and column breaks, nothing is reported.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = document((LYRIC,), (VERSE,), (LYRIC,), breaks=(False, False, True))

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), COMBINED)

        # Assert
        assert findings == []


class TestCheckParagraphSpacing:
    """Tests of :func:`songsheets.check.check_paragraph_spacing`."""

    @pytest.mark.parametrize(
        ("kind", "after", "line_spacing", "expected"),
        [
            pytest.param(COMBINED, 160, 240, [], id="chords file, house spacing"),
            pytest.param(COMBINED_LYRICS, 160, 240, [], id="lyrics file, house spacing"),
            pytest.param(COMBINED, 0, 240, [], id="a gap closed up to fit a column"),
            pytest.param(COMBINED, 80, 240, [], id="a gap closed up part way"),
            pytest.param(
                COMBINED, 240, 240, ["12 pt after a paragraph, more than 8 pt"], id="12 pt after"
            ),
            pytest.param(
                COMBINED, 170, 240, ["8.5 pt after a paragraph, more than 8 pt"], id="8.5 pt"
            ),
            pytest.param(
                COMBINED_LYRICS, 160, 259, ["line spacing 1.08, not single"], id="1.08 lines"
            ),
        ],
    )
    def test_combined_files(
        self, kind: Kind, after: int, line_spacing: int, expected: list[str]
    ) -> None:
        """When a combined file's paragraphs are spaced, only 3A item 2 breaks are reported.

        Function under test: :func:`songsheets.check.check_paragraph_spacing`
        """
        # Arrange
        doc = spaced(document((LYRIC,), (VERSE, LYRIC)), after, line_spacing)

        # Act
        findings = check_paragraph_spacing(doc, numbered_lines(doc), kind)

        # Assert
        assert [finding.message for finding in findings] == expected
        assert rules(findings) <= {"3A item 2"}

    def test_one_finding_names_the_first_paragraph(self) -> None:
        """When two paragraphs break the rule alike, it should be reported once, naming the first.

        Function under test: :func:`songsheets.check.check_paragraph_spacing`
        """
        # Arrange
        doc = spaced(document((LYRIC,), (VERSE, LYRIC)), 240)

        # Act
        findings = check_paragraph_spacing(doc, numbered_lines(doc), COMBINED)

        # Assert
        assert findings == [
            Finding(
                "3A item 2",
                "line 1 (Lorem ipsum) and 1 more",
                "12 pt after a paragraph, more than 8 pt",
            )
        ]

    @pytest.mark.parametrize("kind", [NUMBERS, KEYED, LARGE_KEYED, SLIDE, CONGREGATION])
    def test_single_sheets_are_not_checked(self, kind: Kind) -> None:
        """When a single sheet has Word's 8 pt after and 1.08 lines, nothing should be reported.

        Function under test: :func:`songsheets.check.check_paragraph_spacing`
        """
        # Arrange
        doc = spaced(chart(VERSE, CHORDS, LYRIC), 160, 259)

        # Act
        findings = check_paragraph_spacing(doc, numbered_lines(doc), kind)

        # Assert
        assert findings == []


class TestCheckSpacers:
    """Tests of :func:`songsheets.check.check_spacers`."""

    def test_clean_chart(self) -> None:
        """When every empty line is a 7 pt spacer, check_spacers should report nothing.

        Function under test: :func:`songsheets.check.check_spacers`
        """
        # Arrange
        doc = chart(VERSE, CHORDS, LYRIC, SPACER, VERSE, CHORDS, LYRIC)

        # Act
        findings = check_spacers(doc, numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    def test_full_size_blank_line(self) -> None:
        """When an empty line's break is 12 pt, check_spacers should report rule 6.5.

        Function under test: :func:`songsheets.check.check_spacers`
        """
        # Arrange
        doc = chart(VERSE, CHORDS, LYRIC, line(), VERSE, CHORDS, LYRIC)

        # Act
        findings = check_spacers(doc, numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding("6.5", "line 8", "an empty line whose break is 12 pt, not 7 pt")
        ]

    def test_two_spacers_in_a_row(self) -> None:
        """When two spacers are in a row, check_spacers should report rule 1.4 item 1.

        Function under test: :func:`songsheets.check.check_spacers`
        """
        # Arrange
        doc = chart(VERSE, CHORDS, LYRIC, SPACER, SPACER, VERSE, CHORDS, LYRIC)

        # Act
        findings = check_spacers(doc, numbered_lines(doc), KEYED)

        # Assert
        assert findings == [Finding("1.4 item 1", "line 9", "two empty lines in a row")]

    def test_large_print_spacer(self) -> None:
        """When a large print chart's spacer is 7 pt, check_spacers should want 8 pt.

        Function under test: :func:`songsheets.check.check_spacers`
        """
        # Arrange
        doc = chart(VERSE, CHORDS, LYRIC)

        # Act
        findings = check_spacers(doc, numbered_lines(doc), LARGE_KEYED)

        # Assert
        assert {finding.message for finding in findings} == {
            "an empty line whose break is 7 pt, not 8 pt"
        }

    def test_key_change_lining_up_lines(self) -> None:
        """When column two starts with lining-up empty lines, check_spacers should allow them.

        Function under test: :func:`songsheets.check.check_spacers`
        """
        # Arrange
        column_two = (
            line(break_size=16),
            line(break_size=10),
            line(),
            SPACER,
            MODULATE,
            CHORDS,
            LYRIC,
            SPACER,
            CCLI,
            MARK,
        )
        doc = document(
            (TITLE, AUTHORS, ROAD_MAP, SPACER, VERSE, CHORDS, LYRIC, line()),
            column_two,
            breaks=(False, True),
        )

        # Act
        findings = check_spacers(doc, numbered_lines(doc), KEY_CHANGE)

        # Assert
        assert findings == []

    def test_combined_file(self) -> None:
        """When a combined file has small blank lines, check_spacers should report nothing.

        Function under test: :func:`songsheets.check.check_spacers`
        """
        # Arrange
        doc = document((LYRIC, line(break_size=3), line(break_size=3), LYRIC))

        # Act
        findings = check_spacers(doc, numbered_lines(doc), COMBINED)

        # Assert
        assert findings == []
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_check.py -q --no-testmon
```

Expected: a collection error, `ImportError: cannot import name 'check_paragraph_spacing'`.

- [x] **Step 3: Write the implementation**

In `src/songsheets/check.py`, add after `check_runs`:

```python
# ---------- paragraphs and column breaks (rules 6, items 1 and 4) ----------


def _modulates(lines: Sequence[NumberedLine]) -> bool:
    """Whether the first label line among ``lines`` carries a key change cue.

    A keyed chart's cue names the new key (``modulate to A``); a numbers chart's names the
    distance (``modulate up a whole step``, ``modulate down 5 half steps``), as the compose
    plan's decision 6 builds it (the user's answer of 2026-12-08).
    """
    for numbered in lines:
        line = numbered.line
        if _is_bold_line(line) and is_label(_plain_text(line)):
            return _cue_text(line).lower().startswith(_KEY_CHANGE_CUES)
    return False


_KEY_CHANGE_CUES = ("modulate to ", "modulate up ", "modulate down ")
"""How a key change cue starts on a keyed chart and on a numbers chart."""


def check_paragraphs(
    document: Document, lines: Sequence[NumberedLine], kind: Kind
) -> list[Finding]:
    """Check that a single sheet is one paragraph with no column break (rules 6, items 1, 4).

    ``docx_io`` reads a column break as the start of a new paragraph, so a paragraph that
    starts with one is counted as a column break, not as a paragraph. A chart may have one
    column break when the first label after it carries a ``modulate to`` cue (rules 2.4 item
    1b). A combined file is not checked here.
    """
    if kind.is_combined:
        return []
    findings: list[Finding] = []
    plain = [p for i, p in enumerate(document.paragraphs) if i == 0 or not p.column_break_before]
    if len(plain) > 1:
        findings.append(
            Finding("6.1", "file", f"{len(plain)} paragraphs; a single sheet is one paragraph")
        )
    breaks = [i for i, p in enumerate(document.paragraphs) if p.column_break_before]
    for index in breaks:
        after = [numbered for numbered in lines if numbered.paragraph == index]
        where = _where(after[0]) if after else "end of file"
        if kind.is_chart and len(breaks) == 1 and _modulates(after):
            continue
        if kind.is_chart:
            message = "a column break with no 'modulate to' cue on the section after it"
        else:
            message = "a column break"
        findings.append(Finding("6.4", where, message))
    return findings


_SPACE_AFTER = 160
"""A combined file's space after each paragraph, 8 pt (rules 3A item 2), in twips."""
_SINGLE_SPACING = 240


def check_paragraph_spacing(
    document: Document, lines: Sequence[NumberedLine], kind: Kind
) -> list[Finding]:
    """Check a combined file's paragraphs are single spaced with 8 pt after (rules 3A item 2).

    Less than 8 pt after, down to 0 pt, passes too: rules 3A item 9 lets the space between
    paragraphs be closed up to fit a column (the user's answer of 2026-12-08). A single chart
    or lyrics sheet is not checked: its one paragraph's space after has no visible effect,
    and the house samples carry Word's default 8 pt. Each kind of break is one finding,
    naming the first line of its first paragraph.
    """
    if not kind.is_combined:
        return []
    firsts: dict[int, NumberedLine] = {}
    for numbered in lines:
        firsts.setdefault(numbered.paragraph, numbered)
    tallies = _Tallies()
    for index, paragraph in enumerate(document.paragraphs):
        first = firsts.get(index)
        if first is None:
            continue
        after = paragraph.spacing_after or 0
        spacing = paragraph.line_spacing or _SINGLE_SPACING
        if after > _SPACE_AFTER:
            tallies.add("3A item 2", f"{after / 20:g} pt after a paragraph, more than 8 pt", first)
        if spacing != _SINGLE_SPACING:
            ratio = round(spacing / _SINGLE_SPACING, 2)
            tallies.add("3A item 2", f"line spacing {ratio:g}, not single", first)
    return tallies.findings()


# ---------- line structure (rules 6, items 5 to 7) ----------


def _aligning_lines(document: Document, lines: Sequence[NumberedLine]) -> set[int]:
    """Return the numbers of the lines exempt from the spacer rules on a key-change chart.

    They are the line a column break ends, and the empty lines at the top of the new column
    before its first label, which line it up with the first column (rules 2.4 item 1c).
    """
    exempt: set[int] = set()
    starts = {i for i, p in enumerate(document.paragraphs) if p.column_break_before}
    for position, numbered in enumerate(lines):
        following = lines[position + 1] if position + 1 < len(lines) else None
        if following is not None and following.paragraph in starts - {numbered.paragraph}:
            exempt.add(numbered.number)
    for index in starts:
        for numbered in (n for n in lines if n.paragraph == index):
            if not _is_empty(numbered.line):
                break
            exempt.add(numbered.number)
    return exempt


def check_spacers(document: Document, lines: Sequence[NumberedLine], kind: Kind) -> list[Finding]:
    """Check empty lines: each one's break is the spacer size (rules 6 item 5), never two in a row.

    Two empty lines in a row break rules 1.4 item 1. Lines that line up a key-change chart's
    second column are exempt. A combined file is not checked: its column fitting uses small
    blank lines (rules 3A item 9).
    """
    if kind.is_combined:
        return []
    spacer = kind.profile.spacer_pt
    exempt = _aligning_lines(document, lines)
    tallies = _Tallies()
    previous_empty = False
    for numbered in lines:
        line = numbered.line
        if numbered.number in exempt or not _is_empty(line):
            previous_empty = False
            continue
        if line.break_size != spacer:
            tallies.add(
                "6.5",
                f"an empty line whose break is {line.break_size:g} pt, not {spacer:g} pt",
                numbered,
            )
        if previous_empty:
            tallies.add("1.4 item 1", "two empty lines in a row", numbered)
        previous_empty = True
    return tallies.findings()
```

- [x] **Step 4: Run the tests and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_check.py -q --no-testmon
```

Expected: every test passes.

- [x] **Step 5: Format, lint and type-check**

```bash
uv run ruff format src/songsheets/check.py tests/unit/test_check.py
uv run ruff check src/songsheets/check.py tests/unit/test_check.py
uv run mypy
```

Expected: no errors.

- [x] **Step 6: Commit**

```bash
git add src/songsheets/check.py tests/unit/test_check.py
```

```bash
git commit -m "feat(check): check paragraphs, their spacing, column breaks and spacers"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`ed95575`):** diverged — (task commit `f7838de`; minor fixes in `ed95575`) `_KEY_CHANGE_CUES` moved above `_modulates`; the column-break finding names the kind's cue ("modulate up/down" for a numbers chart, "modulate to" otherwise); line spacing prints with three decimals (241 gives 1.004); new tests for the numbers chart's cue, a column break at the end of the file and `spaced` with `None`; reason: Minor review findings fixed under the user's standing rule (no change to what the checker accepts). Deep review: docstrings name the numbers chart's `modulate up` and `modulate down` cues (`75573f7`); reason: deep review part B Minor 7. Then: `check_paragraphs` also reports a `modulate to` / `modulate up` / `modulate down` cue on a label section that does not start a new column, under rules `2.4 item 1b` ("a key change cue on a section that does not start a new column"); the reverse check (a column break on a chart named with one key) is not added (`eb82684`); reason: deep review, the user's and coordinator's decisions of 2026-12-09.

### Task 6: First and last lines, labels and chord lines

Rules document section 6 item 6 (the first line is the title; the last line with text starts
`CCLI`), item 7 for charts ("every bold 12 pt line that is not a label is followed by a
regular 12 pt line, except a chord-only line (2.4, item 3), which may stand alone or sit
under a lyric line"), and 2.3 label line item 1 (the labels and their spellings). Spec 12.4:
"`check` on single charts ... with the label `Turn` | ... reports that one break by name ...
a chart with the label `Refrain` reports none", and the `Reading` label is not reported
(spec 12.3). Item 7 is judged on bold against regular only; sizes are `check_runs`' job, so
an 11 pt chart is reported once, under 6.3. A chart whose lyric lines start before its first
section label is reported once, as "words before the first section label" (the user's answer
of 2026-12-08: the importer may guess a `Verse` label for a legacy chart, but a chart labels
every section); a note or a chord-only line there is not reported.

**Files:**

- Modify: `src/songsheets/check.py` (add after `check_spacers`)
- Modify: `tests/unit/test_check.py` (imports; two test classes at the end)

**Interfaces:**

- Consumes: `NumberedLine`, `is_label`, `looks_like_label`, `is_chord_only`, `Format`,
  `_header_numbers`, `_worded`, `_is_empty`, `_is_ccli`, `_is_bold_line`, `_is_note`,
  `_is_regular_line`, `_plain_text`, `_where` (Tasks 2 and 4).
- Produces:
  - `def check_ends(lines: Sequence[NumberedLine], kind: Kind) -> list[Finding]`
  - `def check_chart_lines(lines: Sequence[NumberedLine], kind: Kind) -> list[Finding]`

- [x] **Step 1: Write the failing tests**

In `tests/unit/test_check.py`, add `check_chart_lines,` and `check_ends,` to the names
imported from `songsheets.check`, in alphabetical order (both go after `allowed_formats,`).

Add at the end of the file:

```python
class TestCheckEnds:
    """Tests of :func:`songsheets.check.check_ends`."""

    def test_title_and_ccli(self) -> None:
        """When the first line is the title and the last with text the CCLI line, nothing.

        Function under test: :func:`songsheets.check.check_ends`
        """
        # Arrange
        doc = chart(VERSE, CHORDS, LYRIC)

        # Act
        findings = check_ends(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    def test_no_title_no_ccli(self) -> None:
        """When the first line is a lyric and the last a lyric, check_ends should say both.

        Function under test: :func:`songsheets.check.check_ends`
        """
        # Arrange
        doc = document((LYRIC, VERSE, LYRIC, SPACER, MARK))

        # Act
        findings = check_ends(numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding("6.6", "line 1 (Lorem ipsum)", "the first line is not the title (bold 16 pt)"),
            Finding(
                "6.6", "line 3 (Lorem ipsum)", "the last line with text does not start with CCLI"
            ),
        ]

    def test_lyrics_title_size(self) -> None:
        """When a lyrics sheet's title is 16 pt, check_ends should want 14 pt.

        Function under test: :func:`songsheets.check.check_ends`
        """
        # Arrange
        doc = document((TITLE, LYRIC, CCLI))

        # Act
        findings = check_ends(numbered_lines(doc), SLIDE)

        # Assert
        assert [finding.message for finding in findings] == [
            "the first line is not the title (bold 14 pt)"
        ]

    def test_empty_document(self) -> None:
        """When a file has no lines, check_ends should report both ends against the file.

        Function under test: :func:`songsheets.check.check_ends`
        """
        # Act
        findings = check_ends([], KEYED)

        # Assert
        assert [finding.where for finding in findings] == ["file", "file"]

    def test_combined_file(self) -> None:
        """When a combined file starts with its date, check_ends should report nothing.

        Function under test: :func:`songsheets.check.check_ends`
        """
        # Arrange
        doc = document((LYRIC, LYRIC))

        # Act
        findings = check_ends(numbered_lines(doc), COMBINED)

        # Assert
        assert findings == []


class TestCheckChartLines:
    """Tests of :func:`songsheets.check.check_chart_lines`."""

    def test_clean_chart(self) -> None:
        """When every chord line has a lyric under it, check_chart_lines should report nothing.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(VERSE, CHORDS, LYRIC, CHORDS, LYRIC)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    def test_chord_line_without_lyric(self) -> None:
        """When a spaced chord line is followed by a spacer, rule 6.7 should be reported.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(VERSE, CHORDS, LYRIC, CHORDS)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding("6.7", "line 8 (G C)", "a chord line with no lyric line under it")
        ]

    @pytest.mark.parametrize(
        "body",
        [
            pytest.param((VERSE, line(run("A E | D", bold=True))), id="intro: alone"),
            pytest.param(
                (VERSE, CHORDS, LYRIC, line(run("A E | D", bold=True))), id="under a lyric"
            ),
        ],
    )
    def test_chord_only_line(self, body: tuple[Line, ...]) -> None:
        """When a chord-only line stands alone or under a lyric, nothing should be reported.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(*body)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    @pytest.mark.parametrize(("label", "expected"), [("Turn", 1), ("Refrain", 0), ("Reading", 0)])
    def test_labels(self, label: str, expected: int) -> None:
        """When a label is not in the rules document's list, it should be reported.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(line(run(label, bold=True), break_bold=True), LYRIC)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert len(findings) == expected
        assert all(finding.rule == "2.3 label line item 1" for finding in findings)

    def test_words_before_the_first_label(self) -> None:
        """When lyric lines come before the first section label, it should be reported once.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(CHORDS, LYRIC, LYRIC, VERSE, CHORDS, LYRIC)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding(
                "2.3", "line 6 (Lorem ipsum)", "words before the first section label"
            )
        ]

    def test_a_note_and_chords_before_the_first_label(self) -> None:
        """When only an intro note and a chord-only line come before the label, nothing is wrong.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        intro = line(run("intro:", 11, bold=True, italic=True), run("  A E | D", bold=True))
        doc = chart(intro, line(run("A E | D", bold=True)), SPACER, VERSE, CHORDS, LYRIC)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    def test_note_with_chords(self) -> None:
        """When an outro note carries its chords, check_chart_lines should not want a lyric.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        note = line(run("outro:", bold=True, italic=True), run("  A E | D", bold=True))
        doc = chart(VERSE, CHORDS, LYRIC, SPACER, note)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    def test_lyrics_sheet_is_not_checked(self) -> None:
        """When a lyrics sheet has bold chorus lines, check_chart_lines should report nothing.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = document((TITLE, SPACER, line(run("Lorem ipsum", 14, bold=True)), SPACER, CCLI))

        # Act
        findings = check_chart_lines(numbered_lines(doc), SLIDE)

        # Assert
        assert findings == []
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_check.py -q --no-testmon
```

Expected: a collection error, `ImportError: cannot import name 'check_chart_lines'`.

- [x] **Step 3: Write the implementation**

In `src/songsheets/check.py`, add after `check_spacers`:

```python
def check_ends(lines: Sequence[NumberedLine], kind: Kind) -> list[Finding]:
    """Check the first line is the title and the last line with text the CCLI line (rules 6.6).

    The title is every worded run bold at the profile's title size. A combined file is not
    checked: it starts with the date (rules 3A item 3).
    """
    if kind.is_combined:
        return []
    findings: list[Finding] = []
    title = Format(kind.profile.title_pt, bold=True)
    first = lines[0] if lines else None
    worded = _worded(first.line.runs) if first is not None else []
    if first is None or not worded or any(Format.of(run) != title for run in worded):
        where = _where(first) if first is not None else "file"
        findings.append(
            Finding("6.6", where, f"the first line is not the title ({title.describe()})")
        )
    last = next((n for n in reversed(lines) if not _is_empty(n.line)), None)
    if last is None or not _is_ccli(last.line):
        where = _where(last) if last is not None else "file"
        findings.append(Finding("6.6", where, "the last line with text does not start with CCLI"))
    return findings


def check_chart_lines(lines: Sequence[NumberedLine], kind: Kind) -> list[Finding]:
    """Check a chart's labels (rules 2.3 label line item 1) and chord lines (rules 6 item 7).

    A bold line shaped like a label must be one of the rules document's labels, with or
    without a number. Every other bold line, apart from the header and a note (rules 2.7), is
    a chord line; it must be followed by a regular line (a lyric line), unless it is spaced as
    a chord-only line (one space between chords and bars, rules 2.4 item 3), which may stand
    alone or sit under a lyric line. A lyric line before the first label is reported once:
    every section of a chart is labeled (the user's answer of 2026-12-08). Sizes are not
    judged here; ``check_runs`` does that.
    """
    if not kind.is_chart:
        return []
    findings: list[Finding] = []
    header = _header_numbers(lines)
    labeled = False
    words_before: NumberedLine | None = None
    for position, numbered in enumerate(lines):
        line = numbered.line
        if numbered.number in header:
            continue
        unlabeled_words = not labeled and _is_regular_line(line) and not _is_ccli(line)
        if unlabeled_words and words_before is None:
            words_before = numbered
        if not _is_bold_line(line) or _is_note(line):
            continue
        text = _plain_text(line)
        if is_label(text):
            labeled = True
            continue
        if looks_like_label(text):
            labeled = True
            findings.append(
                Finding(
                    "2.3 label line item 1",
                    _where(numbered),
                    "a label that is not one of the rules document's labels",
                )
            )
            continue
        if is_chord_only(text):
            continue
        following = lines[position + 1].line if position + 1 < len(lines) else None
        if following is None or not _is_regular_line(following):
            findings.append(
                Finding("6.7", _where(numbered), "a chord line with no lyric line under it")
            )
    if words_before is not None:
        findings.append(
            Finding("2.3", _where(words_before), "words before the first section label")
        )
    return findings
```

- [x] **Step 4: Run the tests and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_check.py -q --no-testmon
```

Expected: every test passes.

- [x] **Step 5: Format, lint and type-check**

```bash
uv run ruff format src/songsheets/check.py tests/unit/test_check.py
uv run ruff check src/songsheets/check.py tests/unit/test_check.py
uv run mypy
```

Expected: no errors.

- [x] **Step 6: Commit**

```bash
git add src/songsheets/check.py tests/unit/test_check.py
```

```bash
git commit -m "feat(check): check the title, CCLI line, labels and chord lines"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`ed95575`):** diverged — (task commit `50bf1d0`; minor fixes in `ed95575`) the docstrings of `test_title_and_ccli`, `test_labels` and `test_chord_line_without_lyric` rewritten to the When/should form, and the parametrize id "intro: alone" is now "alone"; reason: Minor review findings fixed under the user's standing rule (no change to what the checker accepts). Deep review: `check_ends` first judged only that the first line is bold, leaving its size to `check_runs`; the re-review found that let a title at the size of another allowed format pass, so now `check_ends` also reports 6.6 when a worded title run is not bold at the profile's title size ("the title is not ..."), and `check_runs` skips the worded runs of line 1, so a wrong-size title is reported once, under 6.6 (a half-bold title and a bold title followed by a non-breaking-space run are tested); a chord line directly above the CCLI line has no lyric under it (`75573f7`); reason: deep review part B Minor 2 and 4. Then: `check_chart_lines` reports wrong-case labels and labels with a colon once per kind under `2.3 label line item 1`, judges a bold single-spaced line that is neither a label nor all chords (in the chart's spelling) as an ordinary chord line (6.7), and still allows a single chord alone (`ed52b91`, `73c0b09`); reason: deep review, the user's and coordinator's decisions of 2026-12-09. Re-review: a bold line with no chord in the chart's spelling (`Pre Chorus`, `Chorus x2`, `Final Chorus`) is reported under 2.3 as "a bold line that is neither a house label nor chords", counts as a section's start (no false "words before the first section label"), and is not treated as a chord line by `check_runs`; `Turn G` and `Chorus G` stay chord lines; tests added for `bridge:` (both spelling breaks); reason: re-review of the review fixes, 2026-12-09.

### Task 7: `check_document`, on the Lorem samples and the spec's cases

One call runs every check. This task proves the whole rule set on real house files: the four
Lorem fixtures pass, and so do the user's four samples beside the rules document (`local`).
It also holds the spec's 12.4 rows as tests on the keyed fixture: "`check` on single charts
with 11 pt body text, with two paragraphs, with a column break and no `modulate to` cue, and
with the label `Turn` | each reports that one break by name; the clean sample reports none; a
chart with the label `Refrain` reports none", and "`check` on a key-change chart ... and on a
combined file | neither is reported for having a column break or more than one paragraph".
Spec 12.3's rule 7.1 row ("Anything a command prints about what it read | no more than the
first two words of any line") is a test too.

The keyed fixture's lines, by index from 0, that the tests change (Lorem only; the words do
not matter): 30 is the last lyric of the chorus, 31 the spacer before Verse 2, 32 the
`Verse 2` label line (a bold run holding `Verse 2` and two spaces, then a bold italic cue
run).

**Files:**

- Modify: `src/songsheets/check.py` (add a "putting it together" part at the end)
- Modify: `tests/unit/test_check.py` (imports; one helper; one test class at the end)
- Modify: `tests/unit/test_check_rules_document.py` (imports; one test class at the end)

**Interfaces:**

- Consumes: every `check_*` function and `numbered_lines` (Tasks 3 to 6); `read_docx`.
- Produces: `def check_document(document: Document, kind: Kind) -> list[Finding]`

- [x] **Step 1: Write the failing tests**

In `tests/unit/test_check.py`, replace the import block with:

```python
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from songsheets import profile
from songsheets.check import (
    CheckError,
    Finding,
    Format,
    Kind,
    Sheet,
    allowed_formats,
    check_chart_lines,
    check_document,
    check_ends,
    check_footer,
    check_left_behind,
    check_page,
    check_paragraph_spacing,
    check_paragraphs,
    check_runs,
    check_spacers,
    is_chord_only,
    is_label,
    kind_from_name,
    looks_like_label,
    numbered_lines,
)
from songsheets.docx_io import Document, Footer, Line, PageSetup, Paragraph, Run, read_docx
```

Add after the `FLAT = chr(0x266D)` line:

```python
FIXTURES = Path(__file__).parent.parent / "fixtures"
```

Add at the end of the file:

```python
def fixture(name: str) -> Document:
    """Read one of the four Lorem Ipsum fixture samples."""
    return read_docx(FIXTURES / f"lorem-sample-{name}.docx")


def _with_lines(doc: Document, lines: tuple[Line, ...]) -> Document:
    """Return ``doc`` with its one paragraph's lines replaced."""
    return replace(doc, paragraphs=(replace(doc.paragraphs[0], lines=lines),))


def _resized(item: Line, old: float, new: float) -> Line:
    """Return ``item`` with every run and break of size ``old`` set to ``new``."""
    return replace(
        item,
        runs=tuple(replace(r, size=new) if r.size == old else r for r in item.runs),
        break_size=new if item.break_size == old else item.break_size,
    )


class TestCheckDocument:
    """Tests of :func:`songsheets.check.check_document` (spec section 12.4)."""

    @pytest.mark.parametrize(
        ("sample", "name"),
        [
            ("numbers", "Lorem Ipsum Sample - #.docx"),
            ("keyed", "Lorem Ipsum Sample - G.docx"),
            ("lyrics", "Lorem Ipsum Sample - lyrics.docx"),
            ("congregation", "Lorem Ipsum Sample - lyrics (congregation sheet).docx"),
        ],
    )
    def test_clean_samples(self, sample: str, name: str) -> None:
        """When a Lorem Ipsum sample is checked as its own kind, nothing should be reported.

        Function under test: :func:`songsheets.check.check_document`
        """
        # Arrange
        doc = fixture(sample)

        # Act
        findings = check_document(doc, kind_from_name(name))

        # Assert
        assert findings == []

    def test_eleven_point_body(self) -> None:
        """When a chart's body text is 11 pt, only rule 6.3 should be reported.

        Function under test: :func:`songsheets.check.check_document`
        """
        # Arrange
        doc = fixture("keyed")
        lines = tuple(_resized(item, 12.0, 11.0) for item in doc.paragraphs[0].lines)

        # Act
        findings = check_document(_with_lines(doc, lines), KEYED)

        # Assert
        assert rules(findings) == {"6.3"}

    def test_two_paragraphs(self) -> None:
        """When a chart is split into two paragraphs, only rule 6.1 should be reported.

        Function under test: :func:`songsheets.check.check_document`
        """
        # Arrange
        doc = fixture("keyed")
        first, second = doc.paragraphs[0].lines[:31], doc.paragraphs[0].lines[31:]
        two = replace(
            doc,
            paragraphs=(
                replace(doc.paragraphs[0], lines=first),
                replace(doc.paragraphs[0], lines=second),
            ),
        )

        # Act
        findings = check_document(two, KEYED)

        # Assert
        assert rules(findings) == {"6.1"}

    @pytest.mark.parametrize(
        ("cue", "expected"),
        [
            ("lorem", {"6.4"}),
            ("modulate to A", set()),
            ("modulate up a whole step", set()),
            ("modulate down 5 half steps", set()),
            ("modulate", {"6.4"}),
        ],
    )
    def test_column_break(self, cue: str, expected: set[str]) -> None:
        """When a chart has a column break, only a break with no modulate cue is reported.

        Function under test: :func:`songsheets.check.check_document`
        """
        # Arrange
        doc = fixture("keyed")
        lines = doc.paragraphs[0].lines
        label = lines[32]
        cued = replace(label, runs=(label.runs[0], replace(label.runs[1], text=cue)))
        split = replace(
            doc,
            paragraphs=(
                replace(doc.paragraphs[0], lines=lines[:31]),
                replace(
                    doc.paragraphs[0],
                    lines=(lines[31], cued, *lines[33:]),
                    column_break_before=True,
                ),
            ),
        )

        # Act
        findings = check_document(split, KEY_CHANGE)

        # Assert
        assert rules(findings) == expected

    @pytest.mark.parametrize(
        ("label", "expected"), [("Turn", {"2.3 label line item 1"}), ("Refrain", set())]
    )
    def test_label(self, label: str, expected: set[str]) -> None:
        """When a section is labeled Turn it should be reported; Refrain should not.

        Function under test: :func:`songsheets.check.check_document`
        """
        # Arrange
        doc = fixture("keyed")
        lines = doc.paragraphs[0].lines
        old = lines[32]
        new = replace(old, runs=(replace(old.runs[0], text=f"{label}  "), *old.runs[1:]))

        # Act
        findings = check_document(_with_lines(doc, (*lines[:32], new, *lines[33:])), KEYED)

        # Assert
        assert rules(findings) == expected

    def test_combined_file(self) -> None:
        """When a combined file has many paragraphs and a column break, neither is reported.

        Function under test: :func:`songsheets.check.check_document`
        """
        # Arrange
        chart_part = fixture("keyed").paragraphs[0].lines
        doc = document(
            (line(run("Lorem 22, 2026")),),
            chart_part,
            chart_part,
            breaks=(False, False, True),
            page=PageSetup(margin_bottom=720, margin_left=432, margin_right=720),
            footer=PACKET_FOOTER,
        )

        # Act
        findings = check_document(doc, COMBINED)

        # Assert
        assert findings == []

    def test_quotes_at_most_two_words(self) -> None:
        """When many breaks are reported, no output should hold three words of a line in a row.

        Function under test: :func:`songsheets.check.check_document` (spec rule 7.1)
        """
        # Arrange
        doc = fixture("keyed")
        lines = tuple(_resized(item, 12.0, 11.0) for item in doc.paragraphs[0].lines)
        broken = _with_lines(doc, tuple(replace(item, break_size=12.0) for item in lines))
        texts = ["".join(r.text for r in item.runs).split() for item in lines]
        triples = {" ".join(words[i : i + 3]) for words in texts for i in range(len(words) - 2)}

        # Act
        printed = "\n".join(str(finding) for finding in check_document(broken, KEYED))

        # Assert
        assert printed
        assert [triple for triple in triples if triple in printed] == []
```

In `tests/unit/test_check_rules_document.py`, replace the import block with:

```python
from __future__ import annotations

import os
from pathlib import Path

import pytest

from songsheets.check import Format, Kind, Sheet, allowed_formats, check_document, kind_from_name
from songsheets.docx_io import read_docx
from tests.unit.test_profile_rules_document import RULES_DOC_ENV, _rules_text, _section
```

Add after the `LARGE_PRINT_ONLY` docstring:

```python
SAMPLES = (
    "Lorem Ipsum Sample - #.docx",
    "Lorem Ipsum Sample - G.docx",
    "Lorem Ipsum Sample - lyrics.docx",
    "Lorem Ipsum Sample - lyrics (congregation sheet).docx",
)
```

Add at the end of the file:

```python
class TestTheUsersSamples:
    """The four Lorem Ipsum samples beside the rules document (rules document, Samples)."""

    @pytest.mark.parametrize("name", SAMPLES)
    def test_sample_passes(self, name: str) -> None:
        """When a sample in the Template folder is checked, check_document should find nothing.

        Function under test: :func:`songsheets.check.check_document`
        """
        # Arrange
        _rules_text()  # fails the test with a clear message when the variable is not set
        path = Path(os.environ[RULES_DOC_ENV]).parent / name
        if not path.is_file():
            pytest.fail(f"the sample {name!r} is not beside the rules document")

        # Act
        findings = check_document(read_docx(path), kind_from_name(name))

        # Assert
        assert findings == []
```

The user's own two chart samples may still have a superscript `st` in a cue, as the Lorem
fixtures did before Task 2, Step 5. If `test_sample_passes` then reports one 6.3 finding
for a bold italic superscript 11 pt run on those two, the rule is right and the sample is
older than the user's answer of 2026-12-08: report it to the user (open question 7), do not
loosen the rule.

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_check.py tests/unit/test_check_rules_document.py -q --no-testmon
```

Expected: collection errors, `ImportError: cannot import name 'check_document'`.

- [x] **Step 3: Write the implementation**

In `src/songsheets/check.py`, add at the end:

```python
# ---------- putting it together ----------


def check_document(document: Document, kind: Kind) -> list[Finding]:
    """Return every rule break in ``document``, checked as a sheet of ``kind``.

    In this order: the page (6.2), the footer (1.1, 1.5), what the file holds that the house
    format never uses (6.1, 6.4, 1.2, 1.3), paragraphs and column breaks (6.1, 6.4), a
    combined file's paragraph spacing (3A item 2), run fonts and formats (6.3, and a cue's
    ordinal ending, 2.5 item 3), empty lines (6.5, 1.4), the first and last lines (6.6), and a
    chart's labels, words before the first label and chord lines (2.3, 6.7). An empty list
    means the sheet passes.
    """
    lines = numbered_lines(document)
    return [
        *check_page(document.page, kind),
        *check_footer(document, kind),
        *check_left_behind(document),
        *check_paragraphs(document, lines, kind),
        *check_paragraph_spacing(document, lines, kind),
        *check_runs(lines, kind),
        *check_spacers(document, lines, kind),
        *check_ends(lines, kind),
        *check_chart_lines(lines, kind),
    ]
```

- [x] **Step 4: Run the tests and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_check.py tests/unit/test_check_rules_document.py -q --no-testmon
```

Expected: every test passes. If a clean-sample test fails, do not loosen a rule to make it
pass: print the findings (they quote at most two words) and report them, since the sample
or the rule may be what is wrong.

- [x] **Step 5: Format, lint and type-check**

```bash
uv run ruff format src/songsheets/check.py tests/unit/test_check.py tests/unit/test_check_rules_document.py
uv run ruff check src/songsheets/check.py tests/unit/test_check.py tests/unit/test_check_rules_document.py
uv run mypy
```

Expected: no errors.

- [x] **Step 6: Commit**

```bash
git add src/songsheets/check.py tests/unit/test_check.py tests/unit/test_check_rules_document.py
```

```bash
git commit -m "feat(check): run every rule on a document; prove it on the Lorem samples"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`ed95575`):** diverged — (task commit `96a81f9`; minor fixes in `ed95575`) the test helpers `fixture`, `_with_lines` and `_resized` moved up beside the other builders; `test_quotes_at_most_two_words` no longer forces every break to 12 pt; reason: Minor review findings fixed under the user's standing rule (no change to what the checker accepts). Then: `test_quotes_at_most_two_words` also holds a line joined by an em and an en dash, so a whole-line quote would be caught (`759edf7`); reason: deep review, the user's and coordinator's decisions of 2026-12-09.

### Task 8: Page count, the report and `check_file`

Rules document 2.8 item 1: "A chart is one page." Spec 4.3: `check` reports "rule breaks and
the page count", and "the output says which kind was assumed". Spec 12.4: "`check` on a file
that is not there | an error naming the file". The page count comes from a rendered file, so
`check_file` takes the counting function as a parameter: Task 9 passes one that renders
with the `render` package; these tests pass a stand-in, so this task does not need the `render`
plan. The file is only read.

**Files:**

- Modify: `src/songsheets/check.py` (imports; add after `check_document`)
- Modify: `tests/unit/test_check.py` (imports; three test classes at the end)

**Interfaces:**

- Consumes: `check_document`, `kind_from_name`, `Kind`, `Finding`, `CheckError` (Tasks 1
  and 7); `docx_io.read_docx`, `DocxError`.
- Produces:
  - `def check_page_count(pages: int, kind: Kind) -> list[Finding]`
  - `@dataclass(frozen=True) class Report: kind: Kind; pages: int | None;
    findings: tuple[Finding, ...]` with `def lines(self, name: str) -> list[str]`
  - `def check_file(path: Path, *, count_pages: Callable[[Path], int] | None = None) -> Report`
    (raises `CheckError` whose message holds `str(path)`)

- [x] **Step 1: Write the failing tests**

In `tests/unit/test_check.py`, add `Report,` (after `Kind,`), `check_file,` (after
`check_ends,`) and `check_page_count,` (after `check_page,`) to the names imported from
`songsheets.check`.

Add at the end of the file:

```python
class TestCheckPageCount:
    """Tests of :func:`songsheets.check.check_page_count`."""

    @pytest.mark.parametrize(
        ("pages", "kind", "expected"),
        [
            (1, KEYED, []),
            (2, KEYED, [Finding("2.8 item 1", "file", "2 pages; a chart is one page")]),
            (2, SLIDE, []),
            (3, COMBINED, []),
        ],
    )
    def test_pages(self, pages: int, kind: Kind, expected: list[Finding]) -> None:
        """When a rendered page count is given, only a chart over one page should be reported.

        Function under test: :func:`songsheets.check.check_page_count`
        """
        # Act
        findings = check_page_count(pages, kind)

        # Assert
        assert findings == expected

    def test_no_pages(self) -> None:
        """When the page count is 0, check_page_count should raise.

        Function under test: :func:`songsheets.check.check_page_count`
        """
        # Act & Assert
        with pytest.raises(ValueError, match="at least one page"):
            check_page_count(0, KEYED)


class TestReportLines:
    """Tests of :meth:`songsheets.check.Report.lines`."""

    def test_clean(self) -> None:
        """When nothing was found, lines should name the kind and say there are no breaks.

        Function under test: :meth:`songsheets.check.Report.lines`
        """
        # Arrange
        report = Report(KEYED, None, ())

        # Act
        printed = report.lines("Lorem - G.docx")

        # Assert
        assert printed == [
            "Lorem - G.docx: checked as a keyed chart in G, from the file name",
            "no rule breaks",
        ]

    def test_pages_and_breaks(self) -> None:
        """When pages were counted and breaks found, lines should list them and a count.

        Function under test: :meth:`songsheets.check.Report.lines`
        """
        # Arrange
        finding = Finding("6.5", "line 4", "an empty line whose break is 12 pt, not 7 pt")
        report = Report(KEYED, 1, (finding, finding))

        # Act
        printed = report.lines("Lorem - G.docx")

        # Assert
        assert printed == [
            "Lorem - G.docx: checked as a keyed chart in G, from the file name",
            "pages: 1",
            f"  {finding}",
            f"  {finding}",
            "2 rule breaks",
        ]


class TestCheckFile:
    """Tests of :func:`songsheets.check.check_file`."""

    def test_clean_sample(self, tmp_path: Path) -> None:
        """When the keyed sample is checked under a house name, nothing should be found.

        Function under test: :func:`songsheets.check.check_file`
        """
        # Arrange
        path = tmp_path / "Lorem Ipsum - G.docx"
        path.write_bytes((FIXTURES / "lorem-sample-keyed.docx").read_bytes())

        # Act
        report = check_file(path)

        # Assert
        assert report == Report(KEYED, None, ())

    def test_counts_pages_and_reads_only(self, tmp_path: Path) -> None:
        """When a page counter is given, check_file should use it and leave the file unchanged.

        Function under test: :func:`songsheets.check.check_file`
        """
        # Arrange
        path = tmp_path / "Lorem Ipsum - G.docx"
        original = (FIXTURES / "lorem-sample-keyed.docx").read_bytes()
        path.write_bytes(original)
        counted: list[Path] = []

        def two_pages(file: Path) -> int:
            counted.append(file)
            return 2

        # Act
        report = check_file(path, count_pages=two_pages)

        # Assert
        assert counted == [path]
        assert report.pages == 2
        assert [finding.rule for finding in report.findings] == ["2.8 item 1"]
        assert path.read_bytes() == original
        assert sorted(tmp_path.iterdir()) == [path]

    def test_missing_file(self, tmp_path: Path) -> None:
        """When the file is not there, check_file should raise naming it.

        Function under test: :func:`songsheets.check.check_file`
        """
        # Arrange
        path = tmp_path / "Lorem Ipsum - G.docx"

        # Act & Assert
        with pytest.raises(CheckError, match="no such file") as caught:
            check_file(path)
        assert str(path) in str(caught.value)

    def test_unreadable_file(self, tmp_path: Path) -> None:
        """When the file is not a Word file, check_file should raise a CheckError naming it.

        Function under test: :func:`songsheets.check.check_file`
        """
        # Arrange
        path = tmp_path / "Lorem Ipsum - G.docx"
        path.write_bytes(b"lorem ipsum")

        # Act & Assert
        with pytest.raises(CheckError) as caught:
            check_file(path)
        assert str(path) in str(caught.value)

    def test_unknown_name(self, tmp_path: Path) -> None:
        """When the name gives no kind, check_file should raise naming the whole path.

        Function under test: :func:`songsheets.check.check_file`
        """
        # Arrange
        path = tmp_path / "Lorem Ipsum.docx"
        path.write_bytes(b"lorem ipsum")

        # Act & Assert
        with pytest.raises(CheckError, match="not known from the name") as caught:
            check_file(path)
        assert str(caught.value).startswith(str(path))
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_check.py -q --no-testmon
```

Expected: a collection error, `ImportError: cannot import name 'Report'`.

- [x] **Step 3: Write the implementation**

In `src/songsheets/check.py`, replace the import block with:

```python
from __future__ import annotations

import enum
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePath

from songsheets import chords, profile
from songsheets.docx_io import Document, DocxError, Line, PageSetup, Run, read_docx
from songsheets.profile import SheetProfile
```

Add after `check_document`:

```python
def check_page_count(pages: int, kind: Kind) -> list[Finding]:
    """Check the rendered page count: a single chart is one page (rules 2.8 item 1).

    Raises:
        ValueError: ``pages`` is less than 1.

    """
    if pages < 1:
        raise ValueError(f"a rendered file has at least one page, not {pages}")
    if kind.is_chart and pages > 1:
        return [Finding("2.8 item 1", "file", f"{pages} pages; a chart is one page")]
    return []


@dataclass(frozen=True)
class Report:
    """What ``check_file`` found: the kind assumed, the page count (if counted), the breaks."""

    kind: Kind
    pages: int | None
    findings: tuple[Finding, ...]

    def lines(self, name: str) -> list[str]:
        """Return the report as printed lines, starting with the kind assumed for ``name``."""
        printed = [f"{name}: checked as a {self.kind.describe()}, from the file name"]
        if self.pages is not None:
            printed.append(f"pages: {self.pages}")
        printed.extend(f"  {finding}" for finding in self.findings)
        count = len(self.findings)
        printed.append(
            "no rule breaks" if not count else f"{count} rule break{'s' if count > 1 else ''}"
        )
        return printed


def check_file(path: Path, *, count_pages: Callable[[Path], int] | None = None) -> Report:
    """Read ``path`` and check it against the rules for the kind its name gives.

    ``count_pages`` renders the file and returns its page count; ``None`` leaves the page
    count out. The file is read only, never written.

    Raises:
        CheckError: The file is not there, its kind is not known from its name, or it is not
            a readable Word file. The message names the file.

    """
    if not path.is_file():
        raise CheckError(f"{path}: no such file")
    kind = kind_from_name(str(path))
    try:
        document = read_docx(path)
    except DocxError as error:
        raise CheckError(str(error)) from error
    findings = check_document(document, kind)
    pages = count_pages(path) if count_pages is not None else None
    if pages is not None:
        findings += check_page_count(pages, kind)
    return Report(kind, pages, tuple(findings))
```

- [x] **Step 4: Run the tests and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_check.py -q --no-testmon
```

Expected: every test passes.

- [x] **Step 5: Format, lint and type-check**

```bash
uv run ruff format src/songsheets/check.py tests/unit/test_check.py
uv run ruff check src/songsheets/check.py tests/unit/test_check.py
uv run mypy
```

Expected: no errors.

- [x] **Step 6: Commit**

```bash
git add src/songsheets/check.py tests/unit/test_check.py
```

```bash
git commit -m "feat(check): count pages, build the report and check a file by path"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`ed95575`):** diverged — (task commit `ba7fec7`; minor fixes in `ed95575`) `check_file` says "not a file" for a path that exists but is not a file (still starting with the path), with `test_directory`; reason: Minor review findings fixed under the user's standing rule (no change to what the checker accepts). Then: `check_file`'s `count_pages` may return `None` (it could not count), which leaves the page count out (`e563a9c`); reason: deep review, the user's and coordinator's decisions of 2026-12-09.

### Task 9: The `sheets check` command (depends on the `render` plan)

Spec 4.3: `sheets check <file.docx>` reports rule breaks and the page count, and says which
kind of sheet was assumed. Spec 12.4: "`check` on a file that is not there | an error naming
the file, and a failing exit code." The command follows the `paragraphs` plan's design for
every `sheets` command (its Task 3): one module under `songsheets.commands` exposing
`COMMAND = Command(...)`, one import and one entry in `cli.COMMANDS`.

**Exit status (the user's answer to open question 1, 2026-12-08):** a sheet with rule breaks
gets its own status, apart from "could not check", following the house convention of the
repository's other checks (`scripts/check_no_song_words.py`, `scripts/check_no_private_terms.py`):

| Status | Meaning | Output |
|---|---|---|
| 0 | the sheet passes | the report on standard output |
| 1 | rule breaks found | the report on standard output |
| 2 | could not check: no such file, a name with no kind, not a readable Word file, LibreOffice or Ghostscript missing or failing; or a usage error (argparse) | one `sheets check: <message>` line on standard error, naming the file |

The shared `paragraphs` convention turns a `CommandError` into status 1, which would mix
"could not check" with "rule breaks found". So `check` does not raise `CommandError`: its
`_run` catches `CheckError` and `RenderError`, prints the same `sheets check: <message>` line
`cli.run` would print, and returns 2. The shared `Command`, `CommandError` and `cli.run` are
unchanged (a command's `run` may return any status).

The page count comes from the `render` plan's package: `render.convert(docx, out_dir, "pdf")`
then `render.page_count(pdf)`, in a new temporary folder that is removed afterward, so
nothing is written beside the checked file. `--against`, `--all` and `--pages` are not added
(wave 2); argparse refuses them as unknown options until then.

**Files:**

- Create: `src/songsheets/commands/check.py`
- Create: `tests/unit/test_command_check.py`
- Modify (shared, `paragraphs` plan): `src/songsheets/cli.py` (one import, one `COMMANDS`
  entry), or create it and `src/songsheets/commands/__init__.py` if they are absent
- Modify (shared): `tests/fitness/test_pure_imports.py` (the `commands` and `cli` rows of
  `TestAllowedInternal`; the expected set if `cli` and `commands` are absent from it)
- Modify (shared, only if absent or out of order): `pyproject.toml` (`[project.scripts]`;
  the `songsheets.cli` and `songsheets.commands` layers above `songsheets.check`)
- Modify (shared, `paragraphs` plan): `README.md` (one row in "Commands built so far")

**Interfaces:**

- Consumes: `check.check_file`, `check.CheckError`, `check.Report.lines` (Task 8);
  `render.convert(source: Path, out_dir: Path, extension: str, *, profile=None,
  timeout_s=...) -> Path`, `render.page_count(pdf: Path, *, timeout_s=...) -> int` and
  `render.RenderError` (the `render` plan, its Tasks 1, 4, 5 and 7);
  `commands.Command`, `cli.COMMANDS`, `cli.main` (the `paragraphs` plan's Task 3, or Step 3b
  here). `commands.CommandError` is not used: `check` returns status 2 itself (see the exit
  status table above).
- Produces:
  - `songsheets.commands.check.COMMAND: Command` (name `"check"`)
  - `def count_pages(docx: Path) -> int` in `songsheets.commands.check`

- [x] **Step 1: Check what is already on the branch**

```bash
grep -n "def convert\|def page_count\|class RenderError\|\"convert\"\|\"page_count\"\|\"RenderError\"" src/songsheets/render/*.py || echo "render: absent"
test -f src/songsheets/commands/__init__.py && grep -n "class Command\b\|class CommandError" src/songsheets/commands/__init__.py || echo "commands: absent"
test -f src/songsheets/cli.py && grep -n "^COMMANDS\|^from songsheets.commands import" src/songsheets/cli.py || echo "cli: absent"
grep -n "project.scripts" -A 1 pyproject.toml || echo "scripts: absent"
```

- If `render: absent` is printed, or `songsheets.render` does not export `convert`,
  `page_count` and `RenderError` (its `__init__.py` `__all__`): stop and report BLOCKED:
  "Task 9 needs the render plan's `render.convert`, `render.page_count` and
  `render.RenderError` on the branch." Do not write a stand-in renderer.
- If they exist under other names, use those names wherever this task says
  `render.convert`, `render.page_count` or `render.RenderError`, and record the change in
  the as-built note.
- Note whether `commands` and `cli` are absent or present: Step 3 has a part for each.

- [x] **Step 2: Write the failing tests**

Create `tests/unit/test_command_check.py`:

```python
"""Tests of ``sheets check`` (:mod:`songsheets.commands.check`), run through ``cli.main``.

The renderer is replaced in every test, so no test starts LibreOffice or Ghostscript.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from songsheets import cli, render
from songsheets.commands import check as check_command

FIXTURES = Path(__file__).parent.parent / "fixtures"


def pages(count: int) -> Callable[[Path], int]:
    """Return a page counter that always says ``count``."""

    def counter(path: Path) -> int:
        return count

    return counter


def no_renderer(path: Path) -> int:
    """Fail as the renderer does when LibreOffice cannot be found."""
    raise render.RenderError("LibreOffice was not found")


def sample(tmp_path: Path, name: str = "Lorem Ipsum - G.docx") -> Path:
    """Copy the keyed Lorem sample into ``tmp_path`` under ``name`` and return its path."""
    path = tmp_path / name
    path.write_bytes((FIXTURES / "lorem-sample-keyed.docx").read_bytes())
    return path


class TestCountPages:
    """Tests of :func:`songsheets.commands.check.count_pages`."""

    def test_renders_in_a_temporary_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a sheet is counted, count_pages should render it in a folder it then removes.

        Function under test: :func:`songsheets.commands.check.count_pages`
        """
        # Arrange
        path = sample(tmp_path)
        folders: list[Path] = []

        def fake_convert(source: Path, out_dir: Path, extension: str) -> Path:
            folders.append(out_dir)
            pdf = out_dir / f"{source.stem}.{extension}"
            pdf.write_bytes(b"%PDF-1.7")
            return pdf

        def fake_page_count(pdf: Path) -> int:
            return 3 if pdf.is_file() else 0

        monkeypatch.setattr(render, "convert", fake_convert)
        monkeypatch.setattr(render, "page_count", fake_page_count)

        # Act
        count = check_command.count_pages(path)

        # Assert
        assert count == 3
        assert len(folders) == 1
        assert folders[0].parent != tmp_path
        assert not folders[0].exists()
        assert sorted(tmp_path.iterdir()) == [path]


class TestRun:
    """Tests of ``sheets check`` through :func:`songsheets.cli.main`."""

    def test_registered(self) -> None:
        """When the command list is read, it should hold check.

        Function under test: :data:`songsheets.cli.COMMANDS`
        """
        # Act
        names = [command.name for command in cli.COMMANDS]

        # Assert
        assert "check" in names

    def test_clean_sheet(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a clean chart is checked, it should print its kind and pages and return 0.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = sample(tmp_path)
        monkeypatch.setattr(check_command, "count_pages", pages(1))

        # Act
        code = cli.main(["check", str(path)])

        # Assert
        out = capsys.readouterr().out.splitlines()
        assert (code, out) == (
            0,
            [
                "Lorem Ipsum - G.docx: checked as a keyed chart in G, from the file name",
                "pages: 1",
                "no rule breaks",
            ],
        )

    def test_rule_breaks(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the chart runs to two pages, it should list the break and return 1.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = sample(tmp_path)
        monkeypatch.setattr(check_command, "count_pages", pages(2))

        # Act
        code = cli.main(["check", str(path)])

        # Assert
        out = capsys.readouterr().out.splitlines()
        assert code == 1
        assert out[-2:] == [
            "  file: 2 pages; a chart is one page (rules 2.8 item 1)",
            "1 rule break",
        ]

    @pytest.mark.parametrize(
        ("name", "make", "message"),
        [
            ("Lorem Ipsum - G.docx", False, "no such file"),
            ("Lorem Ipsum.docx", True, "not known from the name"),
        ],
    )
    def test_cannot_check(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        name: str,
        make: bool,
        message: str,
    ) -> None:
        """When the file is missing or its name gives no kind, it should say so and return 2.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = sample(tmp_path, name) if make else tmp_path / name
        monkeypatch.setattr(check_command, "count_pages", pages(1))

        # Act
        code = cli.main(["check", str(path)])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert captured.out == ""
        assert captured.err.startswith("sheets check: ")
        assert str(path) in captured.err
        assert message in captured.err

    def test_no_renderer(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When LibreOffice cannot be run, it should name the file and the cause and return 2.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = sample(tmp_path)
        monkeypatch.setattr(check_command, "count_pages", no_renderer)

        # Act
        code = cli.main(["check", str(path)])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert captured.out == ""
        assert captured.err.startswith("sheets check: ")
        assert str(path) in captured.err
        assert "LibreOffice was not found" in captured.err

    def test_no_file_argument(self, capsys: pytest.CaptureFixture[str]) -> None:
        """When no file is named, it should stop with argparse's usage error, status 2.

        Function under test: :func:`songsheets.cli.main`
        """
        # Act
        with pytest.raises(SystemExit) as caught:
            cli.main(["check"])

        # Assert
        assert caught.value.code == 2
        assert "<file.docx>" in capsys.readouterr().err
```

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_check.py -q --no-testmon
```

Expected: a collection error: `ImportError: cannot import name 'check' from
'songsheets.commands'` when `commands` exists, or `No module named 'songsheets.cli'` (or
`songsheets.commands`) when it does not.

- [x] **Step 3a: Write the command**

Create `src/songsheets/commands/check.py`:

```python
"""`sheets check <file.docx>`: report a sheet's breaks of the house format and its page count.

Spec section 4.3 and rules document section 6. The kind of sheet is taken from the file name,
and the first line printed says which kind was assumed. To count its pages the file is
rendered in LibreOffice into a new temporary folder, which is removed afterward; nothing is
written beside the file. ``--against``, ``--all`` and ``--pages`` come in a later plan.

Exit status, as the repository's other checks: 0 when the sheet passes, 1 when it breaks a
rule, 2 when it cannot be checked. Unlike the other commands, ``check`` does not raise
``CommandError`` (which ``sheets`` turns into status 1); it prints the same
``sheets check: <message>`` line itself and returns 2.
"""

import argparse
import sys
import tempfile
from pathlib import Path

from songsheets import render
from songsheets.check import CheckError, check_file
from songsheets.commands import Command

_CANNOT_CHECK = 2
"""The exit status for a file that cannot be checked; 1 means rule breaks were found."""


def count_pages(docx: Path) -> int:
    """Render ``docx`` to a PDF in a new temporary folder and return the PDF's page count.

    Raises:
        render.RenderError: LibreOffice or Ghostscript is missing, timed out or failed.

    """
    with tempfile.TemporaryDirectory(prefix="sheets-check-") as folder:
        pdf = render.convert(docx, Path(folder), "pdf")
        return render.page_count(pdf)


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the file to check."""
    parser.add_argument(
        "file",
        type=Path,
        metavar="<file.docx>",
        help="the chart or lyrics sheet to check; it is read, never changed",
    )


def _cannot_check(message: str) -> int:
    """Print why the file cannot be checked, as ``sheets`` prints an error, and return 2."""
    print(f"sheets check: {message}", file=sys.stderr)
    return _CANNOT_CHECK


def _run(args: argparse.Namespace) -> int:
    """Print the kind assumed, the page count and every rule break.

    Returns 0 when the sheet passes, 1 when it breaks a rule, and 2 when it cannot be checked.
    """
    path: Path = args.file
    try:
        report = check_file(path, count_pages=count_pages)
    except CheckError as error:
        return _cannot_check(str(error))
    except render.RenderError as error:
        return _cannot_check(f"{path}: the page count needs a rendered file: {error}")
    for text in report.lines(path.name):
        print(text)
    return 1 if report.findings else 0


COMMAND = Command(
    name="check",
    summary="report a chart's or lyrics sheet's breaks of the house format",
    description=(
        "Check a chart or lyrics sheet against the rules document and print its page count. "
        "The kind of sheet is taken from the file name, and the first line says which kind "
        "was assumed. Exit status: 0 when nothing breaks a rule; 1 when something does; 2 "
        "when the file cannot be checked (the message on standard error says which file)."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
```

- [x] **Step 3b: Register it in `cli.py` (shared with the `paragraphs` plan)**

**If `cli.py` and `commands/__init__.py` are present** (the `paragraphs` plan ran first): in
`src/songsheets/cli.py`, add `check` to the names imported from `songsheets.commands` and
add `check.COMMAND` to `COMMANDS`, keeping the commands in alphabetical order:

```python
from songsheets.commands import Command, CommandError, check, paragraphs

COMMANDS: tuple[Command, ...] = (check.COMMAND, paragraphs.COMMAND)
```

(Keep any other command already listed; this is the one line the `paragraphs` plan says each
new command adds.)

**If they are absent** (this plan runs first): create them exactly as the `paragraphs` plan's
Task 3 writes them (`commands/__init__.py` in its Step 3, `cli.py` in its Step 4), except that
`cli.py` imports and lists this command. What happens when the two branches are merged:

- `commands/__init__.py` is the same text in both plans, so git merges it without a conflict.
- `cli.py` differs in two lines (the `from songsheets.commands import ...` line and the
  `COMMANDS` line), so git reports an add/add conflict on those two lines only. Resolve it by
  keeping every command both sides list, in alphabetical order:
  `from songsheets.commands import Command, CommandError, check, paragraphs` and
  `COMMANDS: tuple[Command, ...] = (check.COMMAND, paragraphs.COMMAND)`. The rest of the file
  is the same on both sides.

The two files:

Create `src/songsheets/commands/__init__.py`:

```python
"""The `sheets` subcommands, one module each, and the shape every one of them has.

A command is a ``Command``: its name, a one-line summary for ``sheets --help``, a longer
description for ``sheets <name> --help``, a function that adds its arguments to its parser,
and a function that runs it. ``songsheets.cli`` lists every command and dispatches to it.

Conventions every command keeps (spec section 4.3):

- Results go to standard output; notes and errors go to standard error.
- A command that cannot do what was asked either raises ``CommandError`` with a message
  that names the file or option at fault (``sheets`` prints it and exits with status 1), or,
  when the command documents exit statuses of its own, prints such a message itself and
  returns its own status (``sheets check`` returns 2 for "could not check").
- A command never prints song words or Scripture beyond the first two words of a line
  (spec rule 7.1), and never edits the file it reads.
"""

import argparse
from collections.abc import Callable
from dataclasses import dataclass


class CommandError(Exception):
    """A command could not do what was asked; the message says why and names the file."""


@dataclass(frozen=True)
class Command:
    """One `sheets` subcommand.

    ``run`` returns the exit status (0 for success) or raises ``CommandError``.
    """

    name: str
    summary: str
    description: str
    add_arguments: Callable[[argparse.ArgumentParser], None]
    run: Callable[[argparse.Namespace], int]
```

Create `src/songsheets/cli.py`:

```python
"""The `sheets` command line: one program, one subcommand per job (spec section 4.3).

``main`` is the entry point ``pyproject.toml`` names in ``[project.scripts]``. Each
subcommand is a ``Command`` in its own module under ``songsheets.commands``; adding one is an
import and an entry in ``COMMANDS``.
"""

import argparse
import io
import sys
from collections.abc import Sequence

from songsheets.commands import Command, CommandError, check

COMMANDS: tuple[Command, ...] = (check.COMMAND,)
"""Every `sheets` subcommand, in the order ``sheets --help`` lists them."""

PROGRAM = "sheets"


def build_parser(commands: Sequence[Command]) -> argparse.ArgumentParser:
    """Return the parser for ``sheets``, with one subparser per command.

    Raises ``ValueError`` when two commands share a name.
    """
    names = [command.name for command in commands]
    repeated = sorted({name for name in names if names.count(name) > 1})
    if repeated:
        raise ValueError(f"two sheets commands share a name: {', '.join(repeated)}")
    parser = argparse.ArgumentParser(
        prog=PROGRAM, description="Build and check a worship leader's song sheets."
    )
    subparsers = parser.add_subparsers(
        title="commands", dest="command_name", metavar="<command>", required=True
    )
    for command in commands:
        subparser = subparsers.add_parser(
            command.name, help=command.summary, description=command.description
        )
        command.add_arguments(subparser)
        subparser.set_defaults(command=command)
    return parser


def _replace_unprintable(stream: object) -> None:
    """Print a character the console cannot show as ``?`` instead of stopping with an error.

    A Windows console or pipe often uses a code page that lacks some characters a file can
    hold; a hash or a file name must still print.
    """
    if isinstance(stream, io.TextIOWrapper):
        stream.reconfigure(errors="replace")


def run(argv: Sequence[str] | None, commands: Sequence[Command]) -> int:
    """Parse ``argv`` (the process arguments when ``None``) and run the command it names.

    Returns the command's exit status, or 1 after printing a ``CommandError`` to standard
    error as ``sheets <command>: <message>``. A usage error or ``--help`` exits through
    ``argparse`` (``SystemExit`` with status 2 or 0).
    """
    _replace_unprintable(sys.stdout)
    _replace_unprintable(sys.stderr)
    args = build_parser(commands).parse_args(argv)
    command: Command = args.command
    try:
        return command.run(args)
    except CommandError as error:
        print(f"{PROGRAM} {command.name}: {error}", file=sys.stderr)
        return 1


def main(argv: Sequence[str] | None = None) -> int:
    """Run ``sheets`` with every command in ``COMMANDS``; the console script calls this."""
    return run(argv, COMMANDS)


if __name__ == "__main__":
    sys.exit(main())
```

When the `paragraphs` plan later runs its Task 3 here, it finds these files and adds only
`paragraphs` to the import and to `COMMANDS` (that plan's "For sibling plans" says so).

- [x] **Step 3c: The shared configuration (`pyproject.toml`, the fitness test)**

Each edit is small and may conflict with the `paragraphs` and `render` plans' own; on a
conflict keep one copy of each line and every module both sides name.

1. `pyproject.toml`: if `[project.scripts]` is absent, add it directly above
   `[dependency-groups]`:

   ```toml
   [project.scripts]
   sheets = "songsheets.cli:main"
   ```

2. `pyproject.toml`, the `layers` list: `songsheets.cli` and then `songsheets.commands`
   must be the two highest entries, above the entry holding `songsheets.check` (which
   `commands` imports) and above the line holding `songsheets.render`. If they are absent,
   add them as the first two entries (Task 1 already put `check` below any entry they could
   sit under). The list then starts like this (with sibling modules on the branch, the
   `compose` entry and the rest of `check`'s entry are as "The wave-1 import layers" gives
   them):

   ```toml
   layers = [
       "songsheets.cli",
       "songsheets.commands",
       "songsheets.check",
   ```

3. `tests/fitness/test_pure_imports.py`: the expected set in
   `test_the_real_rules_are_the_six_modules_and_the_placement_pair` must hold `"commands"`
   and `"cli"`, as its last two names (add them if absent). In `TestAllowedInternal`, the
   rows for `check`, `commands` and `cli` must each list exactly the modules on the branch in
   a lower entry, as "The wave-1 import layers" gives them. If the `commands` and `cli` rows
   are present (the `paragraphs` plan ran first), Task 1 already gave them `"check"`; leave
   them. If absent, add them as the last two rows, each written on one line, then run
   `uv run ruff format tests/fitness/test_pure_imports.py`. On a branch holding only `main`,
   this plan and the `render` plan, the formatted rows are:

   ```python
            ("render", {"profile", "metrics", "chords"}),
            (
                "check",
                {"profile", "metrics", "chords", "chordpro", "placement", "docx_io", "render"},
            ),
            (
                "commands",
                {
                    "profile",
                    "metrics",
                    "chords",
                    "chordpro",
                    "placement",
                    "docx_io",
                    "render",
                    "check",
                },
            ),
            (
                "cli",
                {
                    "profile",
                    "metrics",
                    "chords",
                    "chordpro",
                    "placement",
                    "docx_io",
                    "render",
                    "check",
                    "commands",
                },
            ),
   ```

   With other sibling modules on the branch (`notes`, `compose` ...), each row also lists
   those below it, in the canonical order; the failing test's message gives the exact set
   `allowed_internal` returns. (`check` gets `render` in its row only because `render` shares
   the `docx_io` line; `check` never imports it.)

- [x] **Step 4: Install the entry point and run the tests**

```bash
uv sync
git diff --stat uv.lock
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_check.py tests/unit/test_check.py tests/fitness/test_pure_imports.py -q --no-testmon
uv run lint-imports
```

Expected: `git diff --stat uv.lock` prints nothing; every test passes; every import contract
is kept. If the `paragraphs` plan's `tests/unit/test_cli.py` is on the branch, run it too: it
must still pass.

- [x] **Step 5: Try the command on a copy of a Lorem sample**

This runs LibreOffice and Ghostscript through `render`, on a copy in a new temporary folder,
never in a song folder:

```bash
tmp="$(mktemp -d)"
cp tests/fixtures/lorem-sample-keyed.docx "$tmp/Lorem Ipsum - G.docx"
uv run sheets check "$tmp/Lorem Ipsum - G.docx"; echo "exit $?"
uv run sheets check "$tmp/missing - G.docx"; echo "exit $?"
ls "$tmp"
rm -r "$tmp"
```

Expected: the first run prints `Lorem Ipsum - G.docx: checked as a keyed chart in G, from the
file name`, `pages: 1`, `no rule breaks` and `exit 0`; the second prints
`sheets check: ...missing - G.docx: no such file` on standard error and `exit 2`; `ls`
lists only `Lorem Ipsum - G.docx`, so nothing was written beside the checked file.

- [x] **Step 6: Say in the README that the command exists (shared file)**

The `paragraphs` plan (its Task 4, Step 6) adds a `## Commands built so far` section to
`README.md`, directly above `## Rules the toolkit keeps`, with a table of commands. If the
section is there, add only this row to its table, keeping the rows in alphabetical order of
command (this `sheets check` row directly below the header rows, above the `sheets
paragraphs` row; keep any other command's row). If it is absent, add the section directly
above `## Rules the toolkit keeps`, with the same heading, sentence and table header that
plan writes, and this row as its only command row:

```markdown
## Commands built so far

Run them with `uv run sheets <command>`; `uv run sheets --help` lists them.

| Command | What it does |
|---|---|
| `sheets check <file.docx>` | Checks a chart or lyrics sheet against the rules document's section 6 and prints the kind of sheet assumed from the file name, the page count and each rule break, quoting at most two words of a line. Exit status 0 when it passes, 1 when it breaks a rule, 2 when it cannot be checked. Reads the file and changes nothing |
```

On a merge with the `paragraphs` branch, keep one section and both rows, `sheets check`
first, then `sheets paragraphs`.

```bash
uv run pre-commit run markdownlint-cli2 --files README.md
```

Expected: `Passed`.

- [x] **Step 7: Format, lint and type-check**

```bash
uv run ruff format src/songsheets/commands src/songsheets/cli.py tests/unit/test_command_check.py tests/fitness/test_pure_imports.py
uv run ruff check src/songsheets/commands src/songsheets/cli.py tests/unit/test_command_check.py tests/fitness/test_pure_imports.py
uv run mypy
```

Expected: no errors.

- [x] **Step 8: Commit**

Add the files this task created or changed (Step 3b names which of `cli.py` and
`commands/__init__.py` are new):

```bash
git add src/songsheets/commands/check.py src/songsheets/commands/__init__.py src/songsheets/cli.py tests/unit/test_command_check.py pyproject.toml tests/fitness/test_pure_imports.py README.md
```

```bash
git commit -m "feat(cli): add sheets check, with the page count from render"
```

Then check it landed: `git log --oneline -1` shows the message above. (`git add` of an
unchanged file is harmless.)

> **As built (`ae1fa3e`):** diverged — besides `CheckError` and `RenderError`, `sheets check` also turns a `ValueError` (for example a page count under 1, worded "the check could not run") and an `OSError` (reading the file or the temporary folder) into status 2, with a test each, and the test's `fake_convert` has the real `convert` signature; reason: Minor review findings fixed under the user's standing rule (a traceback exited 1, which reads as "rule breaks"). Step 3b took the "files already exist" path (one import and one `COMMANDS` entry) and Step 3c needed no change, because the `render` and `paragraphs` branches were merged first (`a6acf50`, `133451a`). Commits `d494284`, `9363b7e`, `ae1fa3e`. Deep review: `sheets check` also catches any other exception, prints `sheets check: <path>: the check failed: <Type>: <message>` and the traceback, and returns 2 (`9b28cf3`); `count_pages` uses `render.process.work_folder` (retries removal) and returns a good count if the folder still will not go (`a06de86`); an import-linter contract bars `check` from `render`, `commands` and `cli` (`37d823a`); reason: deep review part B Important 2 and 3, Minor 6. Then: when only the render fails, `sheets check` prints the report of the rule findings, then the one-line render error on standard error, and returns 2 (a file that cannot be read is unchanged) (`e563a9c`); reason: deep review, the user's and coordinator's decisions of 2026-12-09. Re-review: an `OSError` while making or using the temporary render folder is handled the same way (findings, one-line error, status 2), `count_pages` still lets that error out (tested for `convert` and `work_folder`), and the unreadable-file message now says only that the file could not be read; reason: re-review of the review fixes, 2026-12-09.

## After the last task

- [x] **Run the whole gate once, by hand, without testmon**

```bash
uv run ruff format --check .
uv run ruff check .
uv run lint-imports
uv run mypy
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest --no-testmon -n auto -q
```

Expected: every command passes. The `local` tests need `SONGSHEETS_RULES_DOC` set to the
rules document's path; unset, they fail by design.

- [x] **Update the spec and the README Status**

These are shared files; keep each change to its own lines. In the spec, mark build-order
step 8's rules part done in the plans table (section 11, the rule checker row's State). In
`README.md`, the Status table's row for steps 2 to 10 says no plan is written; add that the
rule checker is built. (The "Commands built so far" row was added in Task 9, Step 6.) Then:

```bash
uv run pre-commit run markdownlint-cli2 --files README.md docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md
git add README.md docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md
```

```bash
git commit -m "docs: mark the rule checker built"
```

Then check it landed: `git log --oneline -1` shows the message above.

## Open questions for the user

1. **Exit status.** *Answered 2026-12-08: a sheet with rule breaks gets its own status,
   apart from "could not check", using the house convention of the repository's other
   checks: 0 passes, 1 rule breaks found, 2 could not check (and argparse's usage error).*
   Task 9 does this inside `songsheets.commands.check` (it returns 2 itself instead of
   raising `CommandError`), so the shared `Command` convention is unchanged.
2. **The combined lyrics file's page.** *Answered 2026-12-08: neither; its own page, the one
   the user's real combined lyrics files use: US Letter, top and bottom 0.3 in (432), left
   and right 0.2 in (288), two equal columns with a 0.1 in (144) gap, and the 1.5 footer
   (license number and page number). The user is adding it to rules document 3A item 11.*
   Task 1, Step 1 adds it to `profile` as `PACKET_LYRICS`, and `check_page` (Task 3) checks
   a combined lyrics file against it.
3. **Paragraph spacing.** *Answered 2026-12-08: check it only on combined files (chords and
   lyrics), where each reading and song is its own paragraph, single spaced with 8 pt after
   (3A item 2); not on single charts or lyrics sheets, where the one paragraph's space after
   has no visible effect and the samples carry Word's default 8 pt.* Task 5's
   `check_paragraph_spacing` does this. It also passes a paragraph with 0 pt after, because
   3A item 9 lets the space between paragraphs be closed up to fit a column; see question 6.
4. **The cue's superscript ending.** *Answered 2026-12-08: an ordinal ending in a cue is
   superscript in large print (14 pt body) and on the line in a regular sheet (12 pt). The
   user is changing rules 2.5 item 3 to "Ordinal endings inside a cue are on the line in a
   regular chart, and superscript bold italic in a large print chart: 1 + superscript `st`."
   and adding the section 4 row "| Ordinal ending in a cue, large print only | yes | yes |
   12 | superscript |".* Folded into Task 2 (`allowed_formats`, the fixtures, the local
   test) and Task 4 (`check_runs`). The question as first asked: rules 2.5 item 3 makes
   `st` in `1st` superscript bold italic 11 pt, but the section 4 table has no row for it.
   `check` allows it. Add a row to section 4 (a section 13 change to the rules document)?
5. **Older congregation sheets named `- lyrics`.** Eight are named like slide sheets
   (decision D7). `check` goes by the name, so it checks them as slide sheets and says so in
   its first line. Is that enough, or should `check` look at the content when the name says
   `lyrics`, as `build` does? *Answered 2026-12-08: going by the file name is good enough; no
   change.*
6. **A combined file's paragraph with no space after.** *Answered 2026-12-08: from 0 pt up to
   and including 8 pt passes; more than 8 pt, or line spacing other than single, is a break.*
   Folded into Task 5. The question as first asked: rules 3A item 2 says 8 pt after each
   paragraph, and item 9 lets "the space between paragraphs" be closed up when a song is a
   line or two too long for its column. `check_paragraph_spacing` therefore passes 0 pt as
   well as 8 pt, and reports any other value. Is 0 pt the only closed-up value, or should
   other small values (say 2 or 4 pt) pass too?
7. **The user's own chart samples and the ordinal ending.** The Lorem chart fixtures had a
   superscript `st` in a cue, copied from the user's samples beside the rules document; Task
   2, Step 5 puts it on the line in the fixtures. If the user's own two chart samples still
   have it superscript, the `local` test `test_sample_passes` reports one 6.3 break on each
   until the samples are updated. **Answered 2026-12-08:** the user's four chart samples in
   the Template folder (the two Lorem Ipsum samples and the two charts they model) were
   updated that day, with each cue ordinal on the line; the `local` test passes.
8. **Which rules item "words before the first section label" cites.** The user asked for the
   check on 2026-12-08. **Answered 2026-12-08:** the rules document's 2.3 opening paragraph now
   says every lyric line belongs to a section, so a chart's first lyric line comes after a
   label; Task 6 reports the break under `2.3`.
9. **Behaviors parked at the end of the plan** (the Resume State caveats: a song-name tail
   that starts with a bare A-G word is read as a key; `(large print)` is ignored on lyrics
   sheets; `looks_like_label` tests only the first token; a single chord over a lyric counts
   as a chord-only line). **Answered 2026-12-09:** a key in a name counts only at the end of
   the name; a lyrics name takes only the notes the checker knows and refuses large print; a
   label is a label word then only numbers; a chord-only line is all chords in the chart's
   spelling (one chord alone stays allowed); the quoted words end at an em or en dash;
   findings print when the page count fails; a key change cue needs its column break. See the
   as-built notes of Tasks 1, 4, 5, 6, 7, 8 and 9.

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 1 | `ed95575` | (task commit `a7b6159`; minor fixes in `ed95575`) the renamed repeat-marker test docstring in `tests/unit/test_profile.py` reads "When profiles are read, ..." (the brief's line was over ruff's 100-character limit); in `ed95575` the test covering both `is_chart` and `is_combined` was split into `test_is_chart` and `test_is_combined`; reason: Minor review findings fixed under the user's standing rule (no change to what the checker accepts). Commits `299ae87`, `a7b6159`. Deep review: `kind_from_name` reads the first word of every comma part, so `- G,A capo 2` is a keyed chart in G,A (`61d77c7`); reason: deep review part A Minor 2. Then: a key in a file name counts only at the end of the name (`_keys_of`): a key alone or comma-separated keys, each optionally followed by `capo N` or `short`, and optionally a parenthesized note, so `Lorem - A new day` and `Lorem - Em dolor` are not keyed charts; `- #` and `- lyrics` count only as the whole tail (`d36082a`); a lyrics name takes only the notes `congregation sheet` and `no bridge` (white space inside a note is normalized), and `large print` on a lyrics name is a `CheckError` ("large print is for charts only") (`d1972e0`); reason: deep review, the user's and coordinator's decisions of 2026-12-09. Re-review: the unknown-names test also covers `Lorem - capo 2, G` (the first part of a key tail must be a key); reason: re-review of the review fixes, 2026-12-09. |
| 2 | `ed95575` | (task commit `89e80a9`; minor fixes in `ed95575`) `allowed_formats` raises `ValueError` naming the profile instead of an `assert` for mypy narrowing; the rules-document helpers moved to a new public shared module `tests/rules_document.py` (`RULES_DOC_ENV`, `rules_text`, `section`), so no test imports a private `_section`; reason: Minor review findings fixed under the user's standing rule (no change to what the checker accepts). |
| 3 | `ed95575` | (task commit `8f3f77c`; minor fixes in `ed95575`) `check_page` uses typed attribute access instead of `getattr` over a `_PAGE_FIELDS` name table (same order and findings) and says "1 column" not "1 columns"; `test_rule_of_each_key` covers every `_LEFT_BEHIND_RULES` key plus the fallback; reason: Minor review findings fixed under the user's standing rule (no change to what the checker accepts). Deep review: a left-behind finding reads `<key>: <count> in the file` (`b266fa1`); `check_footer` also reports a license text that is not Arial (6.3) or is bold (1.5 item 4) (`a0517f5`); reason: deep review part A Minor 1 and 4. |
| 4 | `ed95575` | (task commit `d160da6`; minor fixes in `ed95575`) a finding's "and N more" counts distinct lines, not runs (`_Tally` keeps a set of line numbers; new test `test_two_runs_on_one_line_count_once`); `check_page`'s loop variable renamed `field` to `name`; reason: the plan's code counted runs against its own prose and docstring; task review finding, controller ruling, confirmed by the coordinator. In `ed95575`: tests for `_header_numbers` edge cases (through `check_chart_lines`) and for two different breaks giving two findings; reason: Minor review findings fixed under the user's standing rule (no change to what the checker accepts). Commits `1e3b978`, `d160da6`. Deep review: `_is_empty` and `_worded` count a line of only non-breaking spaces as empty, and `_header_numbers` ends the header at the first label or all-chord bold line when no spacer follows it (`75573f7`); reason: deep review part B Minor 3 and 5. Then: `_first_words` ends a word at an em or en dash as well as white space (a hyphen does not; a line of only dashes falls back to the white-space split), so `Lorem<em dash>ipsum dolor sit` quotes `Lorem ipsum` (`759edf7`); a label is a house label word in any letter case followed only by numbers, with an optional trailing colon (`is_label`, new `label_breaks` naming a wrong letter case or a colon), `looks_like_label` is one capitalized non-chord word then only numbers (so `Turn G` and `Lorem Ipsum 2` are not labels), and `is_chord_only(text, sheet)` also needs every token to be a chord or bar in the chart's spelling (`ed52b91`, `73c0b09`); reason: deep review, the user's and coordinator's decisions of 2026-12-09. |
| 5 | `ed95575` | (task commit `f7838de`; minor fixes in `ed95575`) `_KEY_CHANGE_CUES` moved above `_modulates`; the column-break finding names the kind's cue ("modulate up/down" for a numbers chart, "modulate to" otherwise); line spacing prints with three decimals (241 gives 1.004); new tests for the numbers chart's cue, a column break at the end of the file and `spaced` with `None`; reason: Minor review findings fixed under the user's standing rule (no change to what the checker accepts). Deep review: docstrings name the numbers chart's `modulate up` and `modulate down` cues (`75573f7`); reason: deep review part B Minor 7. Then: `check_paragraphs` also reports a `modulate to` / `modulate up` / `modulate down` cue on a label section that does not start a new column, under rules `2.4 item 1b` ("a key change cue on a section that does not start a new column"); the reverse check (a column break on a chart named with one key) is not added (`eb82684`); reason: deep review, the user's and coordinator's decisions of 2026-12-09. |
| 6 | `ed95575` | (task commit `50bf1d0`; minor fixes in `ed95575`) the docstrings of `test_title_and_ccli`, `test_labels` and `test_chord_line_without_lyric` rewritten to the When/should form, and the parametrize id "intro: alone" is now "alone"; reason: Minor review findings fixed under the user's standing rule (no change to what the checker accepts). Deep review: `check_ends` first judged only that the first line is bold, leaving its size to `check_runs`; the re-review found that let a title at the size of another allowed format pass, so now `check_ends` also reports 6.6 when a worded title run is not bold at the profile's title size ("the title is not ..."), and `check_runs` skips the worded runs of line 1, so a wrong-size title is reported once, under 6.6 (a half-bold title and a bold title followed by a non-breaking-space run are tested); a chord line directly above the CCLI line has no lyric under it (`75573f7`); reason: deep review part B Minor 2 and 4. Then: `check_chart_lines` reports wrong-case labels and labels with a colon once per kind under `2.3 label line item 1`, judges a bold single-spaced line that is neither a label nor all chords (in the chart's spelling) as an ordinary chord line (6.7), and still allows a single chord alone (`ed52b91`, `73c0b09`); reason: deep review, the user's and coordinator's decisions of 2026-12-09. Re-review: a bold line with no chord in the chart's spelling (`Pre Chorus`, `Chorus x2`, `Final Chorus`) is reported under 2.3 as "a bold line that is neither a house label nor chords", counts as a section's start (no false "words before the first section label"), and is not treated as a chord line by `check_runs`; `Turn G` and `Chorus G` stay chord lines; tests added for `bridge:` (both spelling breaks); reason: re-review of the review fixes, 2026-12-09. |
| 7 | `ed95575` | (task commit `96a81f9`; minor fixes in `ed95575`) the test helpers `fixture`, `_with_lines` and `_resized` moved up beside the other builders; `test_quotes_at_most_two_words` no longer forces every break to 12 pt; reason: Minor review findings fixed under the user's standing rule (no change to what the checker accepts). Then: `test_quotes_at_most_two_words` also holds a line joined by an em and an en dash, so a whole-line quote would be caught (`759edf7`); reason: deep review, the user's and coordinator's decisions of 2026-12-09. |
| 8 | `ed95575` | (task commit `ba7fec7`; minor fixes in `ed95575`) `check_file` says "not a file" for a path that exists but is not a file (still starting with the path), with `test_directory`; reason: Minor review findings fixed under the user's standing rule (no change to what the checker accepts). Then: `check_file`'s `count_pages` may return `None` (it could not count), which leaves the page count out (`e563a9c`); reason: deep review, the user's and coordinator's decisions of 2026-12-09. |
| 9 | `ae1fa3e` | besides `CheckError` and `RenderError`, `sheets check` also turns a `ValueError` (for example a page count under 1, worded "the check could not run") and an `OSError` (reading the file or the temporary folder) into status 2, with a test each, and the test's `fake_convert` has the real `convert` signature; reason: Minor review findings fixed under the user's standing rule (a traceback exited 1, which reads as "rule breaks"). Step 3b took the "files already exist" path (one import and one `COMMANDS` entry) and Step 3c needed no change, because the `render` and `paragraphs` branches were merged first (`a6acf50`, `133451a`). Commits `d494284`, `9363b7e`, `ae1fa3e`. Deep review: `sheets check` also catches any other exception, prints `sheets check: <path>: the check failed: <Type>: <message>` and the traceback, and returns 2 (`9b28cf3`); `count_pages` uses `render.process.work_folder` (retries removal) and returns a good count if the folder still will not go (`a06de86`); an import-linter contract bars `check` from `render`, `commands` and `cli` (`37d823a`); reason: deep review part B Important 2 and 3, Minor 6. Then: when only the render fails, `sheets check` prints the report of the rule findings, then the one-line render error on standard error, and returns 2 (a file that cannot be read is unchanged) (`e563a9c`); reason: deep review, the user's and coordinator's decisions of 2026-12-09. Re-review: an `OSError` while making or using the temporary render folder is handled the same way (findings, one-line error, status 2), `count_pages` still lets that error out (tested for `convert` and `work_folder`), and the unreadable-file message now says only that the file could not be read; reason: re-review of the review fixes, 2026-12-09. |

## Resume State

- Last completed task: Task 9: The `sheets check` command (depends on the `render` plan)
- Commit SHA: be1a8df
- Checkboxes: 65/65 ticked
- Next task: none (plan complete)
- Known-failing tests / caveats: none blocking. Final gate: 2421 passed (no testmon, -n auto, local included). Parked for the user (behavior, not changed): a song-name tail starting with a bare A-G word is read as a key; `(large print)` is ignored on lyrics sheets; `looks_like_label` tests only the first token; a single chord over a lyric counts as a chord-only line. `gate-progress.log` is appended by every wave-1 branch: keep both sides on merge.
