# `fit` hand compaction Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `sheets large-print` and `sheets service` save a page the way the user does by hand:
songs start under the item before them and run on into the next column, within fixed limits.

**Architecture:** A pure planner (`fit/columns.py`) weighs every allowed set of column starts
from line heights and the rows of the first drawing. `fit/passes.py` lays the best plan out,
draws it once to check it, and keeps the roomy layout when no page is saved.

**Tech Stack:** Python 3.12, uv, pytest 9 with xdist, ruff, mypy strict, import-linter;
OnlyOffice or LibreOffice and Ghostscript through `songsheets.render` for the rendered tests.

**Spec:** `docs/superpowers/specs/2026-12-31-fit-hand-compaction-design.md` (section numbers
below are its sections).

**Status:** implemented 2026-12-31

**Staleness:** written on `feat/fit-hand-compaction`, whose base is `main` at `ecbd367`.

## How this plan is built

The code was written first as a probe outside the repository and run on the user's own files
with OnlyOffice, because the design rests on whether line heights can be predicted. Task 1
lands that code, so the tests come after it here. Tasks 2 to 5 write the tests, each in files no other task touches, so they run
at the same time. A test that shows the code breaking the spec is a finding: the task reports
it, and the code is fixed, never the test bent to it.

## Global Constraints

- Nothing in the repository holds a song title, song words, Scripture, a church name or a
  license number. Fixtures hold Lorem Ipsum only.
- American spelling. Docstrings follow ruff's `D` rules. Every function has a docstring and
  type annotations (mypy is strict). Every dataclass is `frozen=True`.
- `fit/columns.py`, `passes.py`, `steps.py` and `landing.py` are pure: no file, no program.
- Unit tests follow the repository's style: a class per function under test, a docstring
  `When ..., <function> should ...` with a `Function under test:` line, and `# Arrange`,
  `# Act`, `# Assert` comments.
- Test runs name their files:
  `uv run pytest <files> --no-testmon -n 4 -q`. No task runs a whole folder.
- Tasks 2 to 5 do not commit and do not change `src/`. The coordinator fixes `src/` for what
  they report, and commits.
- Out of scope: hymnal numbers, reading abbreviations, `compose/chords.py`, `service/`.

### Task 1: The planner and the passes

**Files:**

- Create: `src/songsheets/fit/columns.py`
- Modify: `src/songsheets/fit/steps.py` (`is_blank`, `is_cue_only`, `is_pair` are public)
- Modify: `src/songsheets/fit/passes.py`
- Modify: `src/songsheets/compose/large_print.py` (`_rejoined`, section 8)

**Interfaces:**

- Produces: `strips`, `plan_columns`, `laid_out`, `rows_of`, `read_back` and their types, as
  section 4 gives them; in `passes.py` `_moved_whole`, `_all_trimmed`, `_second_pass` (steps 1
  to 4 only), `_planned`, `_trimmed_plan`, `_airy`, `_with_air`, `_wrap_notes`, `_compact`,
  `COMPACT_RENDERS = 8`; `_divide_loose_song` and step 5 are gone.

- [x] **Step 1:** Land the code.
- [x] **Step 2:** `uv run ruff format --check .`, `uv run ruff check .`, `uv run mypy`,
  `uv run lint-imports`: all pass.
- [x] **Step 3:** The January 10 large print and the five earlier Sundays fit as section 1 says.

> **As built (`d903404`):** diverged — a pair at a column's foot is always a forced start, and a failed check goes on to a longer run of trims; reason: the plan and branch reviews found that a natural start could part a pair.

### Task 2: The simulated renderer by height, and tests of the planner

**Files:**

- Modify: `tests/fit_helpers.py`, `tests/unit/test_fit_helpers.py`
- Create: `tests/unit/test_fit_columns.py`
- Modify: `tests/fitness/test_fit_pure.py` (`_PURE` gains `columns.py`)

**Interfaces:**

- Produces: `simulate(document, *, rows=None, points=None, ...)` and
  `SimMeasure(*, rows=None, points=None, ...)`. Exactly one of the two is given. With `points`, a
  column is that many points tall and a line takes `1.149 x` its largest text (a blank line, its
  break size) for each row, a paragraph's space after is added (and dropped at a column's end),
  and a row that does not fit starts the next column. `measured` must report that column height,
  so `SimMeasure` replaces `column_height` in what it returns. A column break after a blank line
  that itself flowed over makes an empty column, as the real renderer does.

- [x] **Step 1:** The `points` mode landed with Task 1, since Tasks 3 to 5 use it too. Add its
  own tests; every existing test still passes.
- [x] **Step 2:** Write the tests of the spec's section 12 rows "Strips", "More strips", "Each
  rule of section 3", "Never", "A pair at a column's foot", "The limit" and "Laying out". For
  each rule of section 3, build a file where two layouts tie on every rule above it and assert
  which one wins. "Never" is a seeded run over 60 random files: plan, lay out, simulate with
  `points`, and assert that `read_back` calls the layout sound and gives the plan's own harm.
- [x] **Step 3:** Run the three test files; all pass.

> **As built (`d903404`):** diverged — the rank of a label crossing over songs under items is tested on `Harm` itself; reason: no small file was found where the two trade off.

### Task 3: Tests of the chords file's passes

**Files:**

- Create: `tests/unit/test_fit_compact.py`
- Modify: `tests/unit/test_fit_second_pass.py`, `tests/unit/test_fit_first_pass.py`

**Interfaces:**

- Consumes: Task 2's `points` mode. Until it is there, start with the existing files.

- [x] **Step 1:** Update the existing tests as the spec's "Tests that change" says. A trim that
  saves a page now costs one more drawing (the one with all trims made). Remove the tests whose
  subject is step 5 or `_divide_loose_song`. Do not weaken any other assertion: when one fails
  for another reason, report it.
- [x] **Step 2:** Write the rows "Checking", "Trims", "Blank lines", "First pass" (the chords
  file), "Reports", "Lines that wrap" and "Lone last column" in `test_fit_compact.py`, through
  `fit_chords` wherever the case can be built that way.
- [x] **Step 3:** Run the three test files; all pass.

> **As built (`d903404`):** matches plan.

### Task 4: Tests of the lyrics file, the rejoining and the commands

**Files:**

- Modify: `tests/unit/test_fit_lyrics.py`, `tests/unit/test_compose_large_print.py`,
  `tests/unit/test_fit_steps.py`, `tests/unit/test_command_large_print.py`,
  `tests/unit/test_command_service_fit.py`

**Interfaces:**

- Consumes: Task 2's `points` mode for the lyrics cases.

- [x] **Step 1:** Update the tests of these files that assert the old behavior.
- [x] **Step 2:** Write the rows "Lyrics", "First pass" (the lyrics file), "`_rejoined`" and
  "Layout file" (only when no test holds H9 yet), and tests of `is_cue_only` and `is_pair`.
- [x] **Step 3:** Run the five test files; all pass.

> **As built (`d903404`):** matches plan.

### Task 5: Rendered tests

**Files:**

- Modify: `tests/integration/test_fit_rendered.py`

- [x] **Step 1:** `MAX_RENDERS` is 45. Add a Lorem service that the roomy layout puts on more
  pages than the compact one: with LibreOffice, and with OnlyOffice in the local test, assert
  fewer pages than the roomy layout, no parted pair and a sound `read_back`.
- [x] **Step 2:** Run the file; all pass.

> **As built (`d903404`):** matches plan.

### Task 6: Documents

**Files:**

- Modify: `docs/song-sheet-formatting-rules.md`, `README.md`,
  `docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md`,
  `docs/superpowers/specs/2026-12-26-fit-column-fitting-design.md`, this plan and its spec

- [x] **Step 1:** Make the changes of the spec's section 11.
- [x] **Step 2:** The tests that read the rules document and the README pass:
  `tests/unit/test_check_rules_document.py`, `tests/unit/test_profile_rules_document.py`,
  `tests/unit/test_skill_text.py`, `tests/integration/test_chart_format_skill.py`.
- [x] **Step 3:** The spec's check "On the user's files" is done again on the final code.

> **As built (`d903404`):** matches plan.

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 1 | `d903404` | a pair at a column's foot is always a forced start, and a failed check goes on to a longer run of trims; reason: the plan and branch reviews found that a natural start could part a pair. |
| 2 | `d903404` | the rank of a label crossing over songs under items is tested on `Harm` itself; reason: no small file was found where the two trade off. |
