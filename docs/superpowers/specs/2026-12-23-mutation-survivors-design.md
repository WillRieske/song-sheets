# Closing the old mutation survivors: design spec

**Date:** 2026-12-23

**Status:** implemented 2026-12-25 via `2026-12-23-mutation-survivors.md`

**Builds on:** `scripts/mutation_run.py`, merged in pull request 8 (README, *Mutation testing*)

**Related:** `2026-12-23-mutation-pr-check-design.md` (on the branch
`worktree-mutation-pr-check`, not yet merged). Its decision 4 lets the pull request check
block a merge only when the survivors already on `main` are closed. This spec closes them.

## Summary

Mutation testing makes one small mistake in the code at a time and runs the tests. If no test
fails, the mistake is a *survivor*: the tests would not notice that bug.

A trial on 2026-12-23 tried all 1,162 mutants of the pure core. 103 survived. For example,
`service/description.py` says a service with no `lyrics-file:` line gets a lyrics file. The
trial changed that `True` to `False`, and every test still passed. So no test checks that an
ordinary service gets its lyrics file.

This work goes through all 103. Each one gets a new test that fails on the mistake. A mistake
that cannot change what the program does gets a *pardon* instead: a comment in the source that
gives the reason. Where a survivor shows a real bug or code that nothing uses, the code is
fixed, test first.

At the end, every pure-core module has a committed record that shows no survivors.

## Key terms

| Term | Meaning |
|---|---|
| **Mutant** | A copy of the code with one small deliberate mistake, such as `>` changed to `>=`. |
| **Killed** | At least one test fails on the mutant, so the tests would catch that mistake. |
| **Survivor** | A mutant that no test fails on. |
| **Pardon** | A comment in the source, `# gremlin: pardon[<code>] <why>`, that accepts a mutant. It covers every mutant on its line. |
| **Equivalent mutant** | A mutant that cannot change what the program does, so no test can kill it. |
| **Pure core** | The modules the driver can test: `chords`, `chordpro`, the 13 modules of `compose`, `service.model` and `service.description`: 17 on `main`. |
| **Record** | `docs/mutation/<module>.json`: the counts of one whole-module run, and every mutant not killed. |
| **Test list** | The test files the driver runs for one module, in `PURE_CORE` in `scripts/mutation_run.py`. |
| **Hand check** | Making the mutant's change in the source by hand, running the new test to see it fail, and undoing the change. |

## What is there today

- Code: `main` at `26d6776`. Since the trial's commit `97e2e14`, only `profile.py` changed, so
  the trial's line numbers still hold for every pure-core module.
- The trial's list of survivors, with the change made at each line, is in the log of GitHub
  Actions run 51291100601 (job `trial (core)`). The table in *The 103 survivors* copies it.
- Only `songsheets.chords` has a record. It shows no survivors.
- The trial ran every pure-core test file against every module. The driver on this machine
  runs each module with its own shorter test list. Two more mutants survive only under the
  short lists: `compose/chordline.py:134` and `compose/join.py:59`. So 105 mutants are handled.

## The 103 survivors

Lines are at `26d6776`, under `src/songsheets/`. "T→F" means `True` changed to `False`.

| Group | Count | Where |
|---|---|---|
| A. `@dataclass(frozen=True)`, T→F | 25 | `chordpro` 46, 60, 83, 97, 109, 513; `compose/arrange` 47, 134; `compose/chordline` 28, 89; `compose/combined` 24, 32; `compose/model` 45, 58, 71; `compose/roadmap` 36, 50, 58, 66, 359; `service/model` 24, 41, 59, 76, 148 |
| B. `zip(..., strict=...)` flipped | 5 | `chordpro` 686; `compose/arrange` 376; `compose/chart` 187; `compose/chordline` 251, 299 |
| C. `return False` to `return None` in `_rest_of_before` | 5 | `compose/sections` 119, 121, 123, 126, 128 |
| D. All others | 68 | See below |

Group D, with the change the trial made:

| Module | Line: change |
|---|---|
| `chordpro` | 165: `False`→`True`. 363: `and`→`or`. 436: `and`→`or`. 590: `+`→`-`. 704: return→`None`. 745: `<`→`<=`. 752: `or`→`and`. 808: `and`→`or`. 809: `True`→`False`; return→`None`. 812: `and`→`or` |
| `compose/arrange` | 90: return→`None`. 375: return→`None` |
| `compose/chart` | 351: `and`→`or`. 428: return→`None` |
| `compose/chordline` | 145: `>`→`>=`. 206: `<`→`<=`. 215, 252, 254: `bold=True`→`False`. 303: `>`→`>=`. 342: `reverse=True`→`False` |
| `compose/combined` | 53: `or`→`and`. 122: `or`→`and`. 142: `False`→`True`. 146: `False`→`True` |
| `compose/header` | 68: return→`None`. 231: `<=`→`<`. 234: `>`→`>=` |
| `compose/lyrics` | 145: `and`→`or` |
| `compose/model` | 40: a boundary moved by one |
| `compose/packet` | 68: a boundary moved by one |
| `compose/roadmap` | 79: `or`→`and`. 114: `and`→`or`; return→`None`. 178: `and`→`or`. 345: first `<`→`<=`; second `<`→`<=` |
| `compose/sections` | 94: `not x`→`x`; `or`→`and`. 128: `False`→`True`. 152: `False`→`True` |
| `compose/text` | 46: five boundary changes |
| `service/model` | 163: `True`→`False` |
| `service/description` | 106: `>`→`>=`. 238, 241, 244: `False`→`True`. 270: `>`→`<`. 322, 326, 329, 344: return→`None`. 334: `<=`→`<`; two boundaries moved by one. 353: two boundary changes. 444: `<`→`<=`; a boundary moved by one. 515, 518, 524, 532: `True`→`False` |

## Design

### 1. How each survivor is judged

For each survivor, in this order:

1. **Can a user see the difference?** Find input where the mutant gives a different result
   through a public function. Write a test of that behavior. This is the default, and most of
   group D ends here. The test goes in the module's own test file.
2. **Does the survivor show a bug or unused code?** For example, a flag that is set and never
   read, or a branch no input can reach. Say so in the commit message and the pull request, and
   fix the code with a failing test first. Removing unused code needs no new test: the
   existing tests must still pass.
3. **Can no input tell the two apart?** Then pardon it, with the true reason:
   - `equivalent`: the mutant behaves the same for every input. Example: `chordpro` 745
     compares the line numbers of header and hymnal lines with the first body line. None of
     them can be the first body line, so `<` and `<=` agree.
   - `untestable`: the line guards against a fault in this code itself, and no input reaches
     it.
   - `out_of_scope` is not used in this work.

A new test is checked by hand before it is trusted: make the mutant's change in the source,
run the test, see it fail, and undo the change (`git diff` on `src/` must show only intended
edits). This takes seconds. A mutation run of the module takes minutes, so those are kept for
the end of each module.

Rules for pardons:

- A pardon covers every mutant on its line, killed ones too, and a pardoned mutant is never
  run. Before pardoning a line, list its other mutants. If one of them is killed or can be,
  move the pardoned expression to a line of its own (the README's rule), or to a variable of
  its own if that is the only way. Some mutants cannot be separated, because they belong to
  one comparison (`chordpro` 745: `<`→`<=` and `<`→`>`) or one `return`. For those, pardon the
  line, keep the test that kills the other mutant, and list each hidden killed mutant in
  `docs/mutation/hidden-by-pardons.md` and in the pull request, as section 4 does.
- The reason says why no test can tell the difference, in one line a reader can check against
  the code.
- A direct test of a private function is allowed when it tests real behavior of that
  function. A test that only asserts `is False` where the caller asks yes or no is not: that
  pleases the tool and tests nothing a user would see.

Tests follow the repository's style: a class per function, a When/should docstring, Arrange,
Act, Assert. They use Lorem Ipsum and invented names only.

### 2. Group A: one test for every frozen dataclass

New file: `tests/unit/test_frozen_dataclasses.py`.

- It takes the module names from the keys of `PURE_CORE` in `scripts/mutation_run.py`, loaded
  by path the way `tests/unit/test_mutation_run.py` loads the driver. A module added to the
  pure core later is covered with no edit here.
- It imports each module and collects every dataclass defined in it (`cls.__module__` is the
  module). It must not select by the class's own `frozen` flag: the mutant clears that flag,
  and the class would then drop out of the test unseen.
- Two dataclasses are not frozen, and are listed by name as exceptions:
  `songsheets.chordpro._Open` (line 295) and `songsheets.service.description._Reader`
  (line 122). `_Reader.song_count` is reassigned while a description is read (line 252).
  Nothing reassigns a field of `_Open`, but it is not frozen today, and freezing it is not
  part of this work. A test checks that every listed exception still exists and is still not
  frozen, so the list cannot go stale. The pure core has 30 dataclasses: 28 frozen (the 25 of
  group A and 3 in `chords`) and these 2. None uses slots and each has a field.
- The test is parametrized over the collected classes, with the class's full name as the id.
  For each: make an instance with `object.__new__(cls)`, which needs no constructor
  arguments, then assign to its first field. It must raise
  `dataclasses.FrozenInstanceError`.
- A separate test fails when the collection is empty, and checks that the collection holds at
  least one class from each of the seven modules in group A. pytest would report an empty
  parametrized test as skipped, which no one reads as a failure.

The file is added to the test list of each module in group A: `chordpro`,
`compose.arrange`, `compose.chordline`, `compose.combined`, `compose.model`,
`compose.roadmap`, `service.model`. No list's glob matches it, so it is named in each.
`chords` is left alone: its frozen mutants are already killed, and its record must
not change for no reason.

**How the driver reaches this test, checked first.** A `@dataclass` line runs at import,
while pytest collects the tests, so coverage gives it no covering test. In that case
pytest-gremlins runs every test of the chunk (`plugin.py` lines 2670-2691), and the frozen
test is one of them. It imports every module at collection, so it does not change which lines
count as covered. `--function` cannot select a decorator line or a class-body line, so the
first task checks this with a whole-module run of `songsheets.compose.combined`, which has 35
mutants and a short test list. If the two frozen mutants survive, stop and report. The
fallback, a pardon on each `@dataclass` line, is weaker and is the user's decision. That
first run writes a record with survivors in it: it is not committed.

### 3. Group B: the five `zip` calls

For each call, decide whether its two sequences can differ in length on real input.

- **They can**: write a test with unequal lengths that passes today and fails under the
  mutant.
- **They cannot**: pardon as `equivalent`, naming the lines that make the lengths equal. The
  `zip(...)` call gets a line of its own first if the line holds other mutants.

What reading the code suggests: `chordpro` 686 pairs two lists that the parser appends to
together (lines 442-443). `compose/chart` 187 follows an `assert` on the lengths (line 183).
`compose/arrange` 376 sees equal lengths from `_with_repeated_chorus` (lines 297-310); they
differ only for an `Arranged` built without `printed_names`, which no caller does.
`compose/chordline` 251 depends on `layout_line` returning one placement per chord, and 299
on `layout_chord_only` returning one gap per width.

If a call written `strict=False` turns out never to see unequal lengths, that is a finding:
change it to `strict=True` and pardon it like the others, and say so in the pull request.
Change it only when the lengths are equal by construction, and cite the lines: a wrong proof
turns a silent truncation into a `ValueError` that `chart_notes` does not catch.

### 4. Group C and line 128 of `compose/sections.py`

`_rest_of_before` answers yes or no, and its one caller uses the answer in an `if`. So
`return None` behaves as `return False`: an equivalent mutant on five lines.

Line 128 (`return False` after `except ChordError`) also has a real survivor, `False`→`True`:
no test covers a section whose key cannot be read. A pardon on that line would hide it. So:

1. Write a test first: two `{start_of_verse: Verse 1}` sections with different words and a
   `{key: Bm}` between them (a minor key, which `key_pitch` refuses). `rest_of` must give
   `None` for the second. With `{key: D}` the same song gives `0`, which shows the test
   reaches the `except` branch. It fails under `False`→`True` (hand check).
2. Merge the two `return False` lines of the `try` block into one, so the answer for an
   unreadable key sits on a line of its own that is not pardoned:

   ```python
   try:
       same_key = key_pitch(found.key) == key_pitch(key)
   except ChordError:
       same_key = True  # a key that cannot be read changes no key
   if same_key:
       return False
   ```

   The new test kills `True`→`False` on the `same_key = True` line.
3. Pardon the four `return False` lines that are left (119, 121, 123 and the merged one) as
   `equivalent`: the caller only asks yes or no.

**Known cost.** Each of those four lines also has a `False`→`True` mutant, which tests kill
today. The pardon stops the driver trying it. The tests that kill it stay, but a later change
that weakens them would go unnoticed on these four lines. This follows the request, which
asked for these pardons. The other choice, a test that asserts `_rest_of_before(...) is False`
for each line, keeps those four mutants in play but tests only the type of a private
function's answer. It is not chosen; the file and the pull request name the trade so it can be reversed.

### 5. Group D: one by one

Each survivor is judged by the rules of section 1. What reading the code suggests, to be
confirmed at each site:

- **Missing behavior tests, most of the group.** Examples: `service/description` 515 and
  `service/model` 163 (see below);
  `compose/text` 46 (which characters a Word file refuses, at each edge of each range);
  `compose/model` 40 (first and last line numbers); `compose/packet` 68 (a license number
  that starts exactly where a run ends);
  `compose/chordline` 215, 252, 254 (bar lines and gaps are bold, which sets their width);
  `compose/chordline` 342 (a label that begins another label);
  `chordpro` 363, 808, 809, 812 (which directives are known).
- **Exact-fit boundaries.** `compose/chordline` 145 and 303, `compose/header` 231 and 234,
  `service/description` 106: the test builds a line exactly as wide (or as long) as the limit
  and checks which side it falls on. For widths, the test measures the text with the
  module's own width function and sets the limit to that number.
- **The lyrics file default.** `service/description` 515: a description with no
  `lyrics-file:` line makes a lyrics file; test it through `parse_description`.
  `service/model` 163 is the dataclass default. Only a `Service` built without `lyrics_file`
  uses it, and only tests build one. Test, in `test_service_model.py`, that
  `Service(date, items)` puts every song in `lyrics_songs`. It is checked by a whole-module
  run, because `--function` cannot reach class-body lines.
- **Follow-on faults and unused code in `service/description`.**
  - 238, 241, 244: `ok = False` stops a line's checks after a fault in its options, so only
    that fault is listed and not the faults that follow from it. For example
    `song Lorem | capo 2 | capo 3` must give one problem, not also "song has no key option".
    Test the exact list of problems.
  - 270: the early return after a fault in `_song` changes nothing a caller can see, because
    `_finish` raises on any fault (lines 476-477) and drops the items and warnings. Lines 260
    and 270-271 are unused code: remove them, and say so in the pull request. A pardon would
    also hide the `>`→`>=` mutant, which tests kill.
  - 322, 326, 329, 344: `_chart_flags` reads the returned keys with `len(keys)` when
    `no-key-change` is given (line 302), so `None` would crash. Test each case with
    `no-key-change` (no key; three keys; an empty key; one key twice), and check that only
    the expected problem is listed.
  - 518, 524, 532: the value is never read after a fault, so `True`→`False` is equivalent.
    Each line also has a return→`None` mutant that tests kill. Pardon the line, and list those
    hidden mutants in the file and the pull request.
- **Guards.** `chordpro` 704 and 752 belong to a check that the hymnal edit changed nothing
  else. They get one test that makes the edit wrong: a `monkeypatch` of `_replace_directive`
  that returns the directive plus an extra directive. If the guard cannot be reached that
  way, 752 is pardoned as `untestable` and 704 gets a direct test of `_without_hymnal`.
- **Equivalent on a closer look.** `compose/chart` 351: a lyric line always holds a word, so
  `and` and `or` agree. `chordpro` 590: `set_header` never adds the first field of the house
  order, so the slice's start does not matter.
- **Start values.** `chordpro` 165, `compose/combined` 142 and `compose/sections` 152 set a
  flag before a loop. Each gets a test whose first item depends on the flag, or a pardon if
  the first pass through the loop always sets it. `compose/combined` 146 clears the flag after
  one blank line is skipped; a slide note followed by two blank lines tells the mutant apart.

The two survivors of the short lists, `compose/chordline` 134 (`holds_brackets`) and
`compose/join` 59, get a direct test in their own module's test file. The test lists are not
widened for them: the pull request check will run every pure-core test file, and a module
whose own tests cover its own functions passes under both.

### 6. Changes outside the tests

- `scripts/mutation_run.py`: only `PURE_CORE`, to add `tests/unit/test_frozen_dataclasses.py`
  to seven lists. Nothing else in the file changes, because the pull request check's branch
  rewrites the rest.
- `.github/workflows/`: not touched.
- `src/songsheets/`: pardon comments, an expression moved to its own line for a pardon, the
  merge in `_rest_of_before`, and fixes for bugs or unused code the survivors show. No other
  change. Line numbers will move; a record finds a mutant by its source text.
- `README.md`, *Mutation testing*: one short paragraph. It says that every pure-core module
  has a record with no survivors, describes the hand check, and names
  `tests/unit/test_frozen_dataclasses.py` as the test of every frozen dataclass.
- `docs/mutation/`: a record for each of the 16 modules that has none, and
  `hidden-by-pardons.md`, the list of killed mutants that a pardon on the same line hides
  (module, source text, hidden mutant, the test that kills it).

### 7. Records and runs

All 17 pure-core modules get a record, not only the ones this work edits. The pull request
check counts modules with a clean record ("1 of 17 today") as its first condition for
blocking, and the modules with no survivor in the trial may still have one under their own
short list.

- While working on a module: hand checks, plus `--function <name>` runs where a pardon needs
  proof that the driver accepts it.
- When a module is finished: one whole-module run with the default tests, which writes the
  record. It must end `PASS` with 0 survived, 0 unscored, 0 error and 0 timeout. A new
  survivor at this point is handled by the same rules, then the module is run again.
- A module with no survivor and no code change still gets its run and its record.
- Runs go one at a time, behind the test lock (`python "$HOME/.claude/hooks/run_lock.py" --`),
  in the background, each with a time limit. No run starts when less than about 3 GB of
  memory is free. No file is edited and no branch is switched in this worktree during a run.
- If a module changes after its record is committed, run that module again and commit the
  new record in the same task. No test notices a record that has gone stale this way.
- `chords` is not run again: nothing it uses changes.

### 8. Order of work

1. The frozen-dataclass test, the `PURE_CORE` lines, and the probe run of
   `compose.combined` (which also needs combined's four group D survivors closed to pass; the
   probe reads only the two frozen mutants).
2. One task per module with survivors, smallest first, each ending in its record:
   `service.model`, `compose.model`, `compose.packet`, `compose.lyrics`, `compose.text`,
   `compose.join`, `compose.header`, `compose.arrange`, `compose.chart`, `compose.combined`,
   `compose.sections`, `compose.roadmap`, `compose.chordline`, `service.description`,
   `chordpro`.
3. Records for the modules with no survivors: `compose.readings`, and any other left over.
4. README paragraph, the full commit gate, and the draft pull request.

## Decisions

| # | Question | Decision | Why |
|---|---|---|---|
| 1 | Where does the work go? | Branch `worktree-mutation-survivors`, from `main`, in its own worktree. | The main folder is on another branch with an open pull request, and the pull request check has its own worktree. |
| 2 | How does the frozen test find its classes? | From `PURE_CORE`, every dataclass, with two named exceptions. | Selecting by the `frozen` flag would let a mutant drop out unseen. |
| 3 | Widen the short test lists, or write direct tests? | Direct tests. Only the frozen test file is added to lists. | A module's own tests should cover its own functions, and the driver file stays almost untouched for the other branch. The request offered `--tests` or a wider list; a `--tests` run writes no record, so it cannot finish the work. The pull request says so. |
| 4 | Which modules get a record? | All 17. | The pull request check counts clean records toward blocking. |
| 5 | How is a new test proved? | By hand check, then by the module's whole run. | A whole run per test would take hours on this machine. |
| 8 | An early return that nothing can observe (`service/description` 270)? | Remove it. | The request says to fix unused code, and a pardon would hide a killed mutant. |
| 6 | Line 128 of `compose/sections.py`? | Test first, merge the two returns, pardon four lines. | It keeps the real survivor visible. The cost is in section 4. |
| 7 | A `strict=False` that never sees unequal lengths? | Change it to `strict=True` and pardon it. | The code should say what is true. Only when the lengths are equal by construction (section 3). |

## What this does not do

- It does not build or change the pull request check, its CI job or the driver's behavior.
- It does not add tests for the bugs mutation testing cannot see (deleted statements, changed
  text), which the README lists as a known gap.
- It does not cover `compose.large_print`, which is on an open pull request and not on `main`.
  Whichever of the two pull requests merges second runs that module and adds its record.

## Testing

- Every new test: fails on its mutant by hand check, passes on the real code.
- `tests/unit/test_frozen_dataclasses.py`: by hand, clear `frozen` on one class and see one
  case fail; empty the collection and see the count test fail.
- Each module: its whole-module run ends `PASS` and its record shows `survived: 0`.
- The commit gate passes on every commit (`.claude/gate.json`: format, lint, import rules,
  mypy, tests).
- The song-word and private-terms checks pass: new tests hold Lorem Ipsum only.

Nothing here changes what a built sheet looks like, unless a survivor shows a bug. Any such
fix is named in the pull request with a before and after, for the user to check on a real
sheet.
