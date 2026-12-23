# Mutation check on pull requests: design spec

**Date:** 2026-12-23

**Status:** design written; plan not yet written

**Builds on:** `scripts/mutation_run.py` and `scripts/gremlins_full_pytest.py`, merged in pull
request 8 (README, *Mutation testing*)

## Summary

Today someone has to remember to run mutation testing. This design runs it by itself on every
pull request, on only the lines that the pull request changed.

For example, a pull request adds `if tempo > 200:` to `chordpro.py`, and its tests never try a
tempo of exactly 200. The check changes that line to `if tempo >= 200:` and runs the tests
that reach it. They all still pass, so the check puts a warning on that line of the pull
request: no test would notice this mistake.

Three pieces are built:

1. The driver gets `--changed-since <ref>`, which tries only the mutants on changed lines, in
   one run over all the changed modules.
2. The driver passes test names to pytest in a file. It then needs no chunks, and each mutant
   runs once.
3. CI gets a `mutation` job, which runs the driver on each pull request.

At first the job only warns about survivors. Making a survivor block the merge is a later
decision, with its own conditions (decision 4).

A trial on GitHub's machines timed this on the largest pull request so far: about 12 minutes.
A typical small one should take 3 to 4.

## Key terms

| Term | Meaning |
|---|---|
| **Mutant** | A copy of the code with one small deliberate mistake, such as `>` changed to `>=`. |
| **Killed** | At least one test fails on the mutant, so the tests would catch that mistake. |
| **Survivor** | A mutant that no test fails on. |
| **Pardon** | A comment in the source that accepts a mutant, with a reason. |
| **Pure core** | The modules the driver can test: `chords`, `chordpro`, all of `compose`, `service.model` and `service.description`. |
| **Changed line** | A line that the pull request adds or edits in a pure-core module. |
| **Chunk** | A part of the test list, small enough for one Windows command line. |
| **Control run** | A run of the tests with no mutant active. It must pass, or no kill is trusted. |
| **False alarm** | A survivor reported for code that some test does check, or for a change that makes no difference. |

## What was measured first

All of this was measured on 2026-12-23, at commit `97e2e14`.

**How many mutants a pull request makes.** Counted from the changes that reached `main`:

| Change | Modules changed | Mutants on changed lines | Mutants in the whole modules |
|---|---|---|---|
| Pull request 8 (mutation testing) | 1 | 5 | 108 |
| Pull request 7 (public domain line) | 2 | 5 | 64 |
| Responsive reading heading | 3 | 5 | 164 |
| Pull request 4 (`sheets build`) | 4 | 15 | 223 |
| Pull request 3 (`sheets meta`) | 1 | 30 | 214 |
| Pull request 2 (`sheets service`) | 12 | 187 | 733 |
| Pull request 6 (first-service corrections) | 15 | 250 | 1,034 |

The whole pure core has 1,162 mutants. Pull requests 1 and 5 changed no pure-core module.

**Whether test names in a file work.** A prototype on the development machine kept only the
mutants on chosen lines and passed the test names in a file:

| Module | Tests | Length of all test names | Mutants tried | Time |
|---|---|---|---|---|
| `chords` | 778 | 73,065 characters | 5 | 61 s |
| `chordpro` | 1,927 | 215,176 characters | 33 | 348 s |

Neither run needed chunks, though Windows allows only about 32,000 characters on a command
line. The `chords` run agreed with the committed record: 4 killed and 1 pardoned.

**How fast GitHub's machines are.** The same prototype ran there on a throwaway branch, on
`windows-latest`. The lines were those changed since just before pull request 6, which hold 260
mutants in today's code:

| How it ran | Time | Survivors |
|---|---|---|
| Each module in its own run, with its own list of test files | 6.5 min | 27 |
| Each module in its own run, with all 44 pure-core test files | 37 min | 25 |
| **All modules in one run, with all 44 test files** | **11.6 min** | **25** |
| The whole pure core in one run, with all 44 test files (1,162 mutants) | 55 min | 103 |

- One mutant takes about 1 second there, against 3 to 7 on the development machine.
- The 2 extra survivors in the first row were false alarms: `joined_by` in `join.py` and
  `holds_brackets` in `chordline.py`. Tests of other modules check both, but those tests were
  not on the two modules' own lists.
- Starting a run with all 44 test files costs about 2 minutes. One run pays that once.
- No mutant timed out, errored or was left unscored in any trial.
- A control run with all 44 test files took 26 seconds. A mutant on a line that no test
  reaches takes about that long too, because every test then runs against it.
- The trial set `PYTHONUTF8=1`. Without it, pytest-gremlins reads source files in Windows'
  own encoding. That garbles some characters and stops the run on others. It does no harm
  today: the pure core's only such character is a `©` in a docstring.

**What the survivors are.** Of the 103 in the whole pure core:

| Kind | Whole pure core | On pull request 6's lines |
|---|---|---|
| `@dataclass(frozen=True)` changed to `False`, with no test that a field cannot be assigned | 25 | 2 |
| `zip(..., strict=...)` turned the other way | 5 | 2 |
| `return False` changed to `return None`, all in one function | 5 | 5 |
| Others, to look at one by one | 68 | 16 |

The middle two kinds rarely matter. The first can be closed by one test over every dataclass.

## 1. Choosing the mutants: `--changed-since`

```text
uv run python scripts/mutation_run.py --changed-since origin/main
```

1. For each pure-core module, the driver reads the changed lines from
   `git diff --unified=0 --no-renames --merge-base <ref>`. The comparison ends at the files on
   disk, because those are the files it mutates. A new or renamed file counts as all changed,
   and so does a file that is not yet added to git (`git ls-files --others
   --exclude-standard`).
2. It leaves out changed lines that are blank or hold only a comment.
3. It chooses each mutant whose own code covers a changed line. pytest-gremlins mutates only
   expressions and `return` statements, and each one knows its first and last line. In a
   condition spread over four lines, a change on the last line therefore chooses the mutant
   recorded on the first. Nothing is widened to a whole statement or block.
4. It mutates all the changed modules in one run, with every test file that any pure-core
   module lists, and tries only the chosen mutants.

On 40 earlier commits, this rule chose at most 3 mutants fewer than widening each line to its
statement. Those 3 sat on unchanged lines. For pull request 6 both chose 260.

**One filter.** `--function` uses the same filter, with the lines of the named functions. Today
it runs every mutant of the module and drops the others afterwards. The driver gives the
wrapper a small file with the chosen mutants, because an environment variable is too short for
a long list. The wrapper drops the others before the first control run, so they cost nothing.

**The driver's own list.** The driver finds the mutants itself before it starts pytest, with
`transform_source`, the function that pytest-gremlins' own run uses. (`collect_gremlins` finds
only comparisons.) It reads each file as UTF-8. The list has three uses:

- An empty list ends the run early. pytest-gremlins writes no report for one, and the control
  run needs at least one mutant, so an empty run would otherwise look broken.
- The report must hold exactly the listed mutants, each once. pytest-gremlins skips a file it
  cannot mutate with only a log line, and in a run over several modules nobody would notice.
  Mutants are matched by file and by their number in it. An ID without its path hash is not
  enough: `compose.model` and `service.model` would share 17 of them.
- It gives the code before and after each change, which the report does not. An outer
  expression holds pytest-gremlins' own switches in place of its inner ones, so the driver
  removes those before it prints the code.

A run of whole modules, without `--changed-since`, keeps each module's own list. It is mostly
used on the development machine, where the longer list costs more.

`--changed-since` takes module names as well, to narrow it further. It cannot be combined with
`--function` or `--tests`, and is refused with code 2.

What it reports:

| Case | Result |
|---|---|
| No pure-core line changed | `Nothing to check` |
| Changed lines hold no mutants (docstrings, text, imports) | Says so for each module |
| Every mutant killed or pardoned | The counts |
| A survivor | The file, the line, and the code before and after the change |
| The run cannot be trusted | The reason |

Section 4 gives the exit code of each.

The list shows code, not pytest-gremlins' own label. For `a < b < c` that label reads
`< to <` when the second `<` is the one changed.

If there is nothing to check, or no mutant on the changed lines, the driver stops before its
self-check. A changed-lines run never writes `docs/mutation/<module>.json`, because it scores
only part of a module. A run of a whole module or a named function with no mutants still fails,
with code 2.

## 2. Test names in a file, instead of chunks

pytest reads arguments from a file given as `@<file>`, from version 8.2; this repository
requires 8.3. `gremlins_full_pytest.py` already stands between pytest-gremlins and the pytest
runs it starts. It writes the test names to a temporary file and puts `@<file>` on the command
line in their place. The driver starts the outer pytest with the test files' paths.

This applies to every mode, so it also shortens the runs of whole modules. The code that
collects test names, and splits, compares and merges chunks, is then unused and is removed,
with its tests. The driver sets `PYTHONUTF8=1` for every pytest it starts. These protections
stay:

- The self-check on the sample project.
- Both control runs.
- The refusal of a run that wrote no report or whose tests fail with no mutant.
- The rule that a skipped test leaves a mutant unscored.

Two are added:

- The self-check's sample project gets a non-English character that a test compares. A probe
  showed that the self-check then refuses a run in the wrong encoding.
- The wrapper stops before the coverage run if the outer pytest could not collect a test file
  or a test failed. Without this, a broken test file shows up only at the end.

The methodology file's advice to split test names on Windows should then point to `@<file>`
instead. That file is outside this repository, so it is a separate edit.

## 3. The CI job

A new `mutation` job in `.github/workflows/ci.yml`:

- **When:** on `pull_request` only. It runs beside the `test` job, so it does not delay it.
- **Where:** `windows-latest`, like the `test` job. It does not install LibreOffice or
  Ghostscript, because the pure core's tests start neither. (`test_service_shortcuts.py`
  starts PowerShell, which the machine has.)
- **What it compares:** GitHub checks out the pull request already merged into `main`. The job
  fetches two commits and passes `--changed-since HEAD^1`, which is `main` at that moment.
- **Time limit:** 30 minutes, over twice the largest case in the trial.
- **Access:** read-only, with no secrets, as for the other jobs.
- **A new push** to the same pull request cancels the job's older run.

Survivors show as warnings in the pull request, through GitHub's `::warning file=...,line=...`
output. A warning goes on the first changed line inside the mutant's own code. GitHub shows only
a limited number of these for each step, so the job's summary page lists them all. The driver
prints in UTF-8, so a character such as `♯` in a listed line cannot stop it.

## 4. When the run cannot be trusted

Today the driver returns 1 both for a survivor and for a run that went wrong. In a job that
only warns about survivors, a broken run would then look like a warning. Python also exits
with 1 when a script crashes, so 1 cannot mean "a survivor". The exit codes are therefore
split:

| Code | Meaning | The job, while it only warns |
|---|---|---|
| 0 | Every chosen mutant is killed or pardoned, or there was nothing to check | Passes |
| 3 | At least one survivor | Passes, with warnings |
| 2 | The run cannot be trusted, or was refused | Fails |
| Any other, such as 1 | The driver crashed | Fails |

Code 2 covers:

- a refused command line, a `git diff` that failed, and a changed file that is not valid Python;
- a failed self-check or control run;
- a missing report, or one that does not hold exactly the listed mutants;
- a mutant that errored or was left unscored;
- a whole module or named function with no mutants.

If several results apply, in one module or over several, 2 wins over 3, and 3 over 0. The
survivors are still listed, except after a failed control run, which leaves no report.

GitHub fails a step on any code but 0. The step therefore runs the driver, turns code 3 alone
into 0, and passes on every other code. It does not use `continue-on-error`, which would also
hide code 2 and a crash. A run stopped by the 30-minute limit fails as well. The check never
reports success for work it did not do.

A mutant that never finishes is different. A mistake that makes a loop endless is an ordinary
one, and the tests would show it. It counts as killed after two runs over the time limit
(decision 5).

## Decisions

### Decision 1. Where does it run?

| Option | What it leads to |
|---|---|
| A. The commit gate | The gate stops at 300 seconds and shares them with the normal tests. Pull requests 2, 3 and 6 would not fit. It would hold the machine-wide test lock. |
| B. A nightly run | Nothing waits for it, but a survivor shows up after the merge. |
| **C. Each pull request, in CI (proposed)** | Survivors show before the merge. It uses none of the development machine's memory, time or test lock. |

### Decision 2. Which mutants?

| Option | What it leads to |
|---|---|
| A. Those that the changed tests reach | New code with no new test is never checked, which is the case that matters most. |
| B. Whole changed modules | Pull request 6 would try 1,034 mutants instead of 250. |
| C. Whole changed functions | It also covers code near the change, for up to four times the mutants. |
| **D. The mutants whose own code covers a changed line (proposed)** | The fewest mutants, and each warning is about code the pull request touched. |

### Decision 3. Chunks, or test names in a file?

| Option | What it leads to |
|---|---|
| A. Keep chunks | Nothing new to test, but a mutant runs once for each chunk: 4 times in `chords`. |
| **B. A file (proposed)** | Each mutant runs once, and the driver gets shorter. It relies on a pytest feature that the prototype showed working. |

### Decision 4. Does a survivor block the merge?

| Option | What it leads to |
|---|---|
| A. From the first day | A fault in a new check could hold up real work. |
| B. Never | Warnings are easy to stop reading. |
| **C. Warn first, block later (proposed)** | The check has to earn it. |

Go from warning to blocking when all of these are true:

- The survivors already on `main` are killed or pardoned. There are 103 today. Until then, a
  pull request that touches an old line is warned about a gap it did not make.
- It has run on five pull requests that changed the pure core.
- None of those runs failed for a reason unrelated to the pull request.
- Every survivor in them led to a new test or to a pardon with a real reason. If more pardons
  than tests came out, the check is mostly noise and should not block.

Two things keep option C from turning into option B:

- The job's summary page says how many pure-core modules have a committed record with no
  survivors. It is 1 of 17 today. At 17, the page says that the first condition is met.
- A job that warns still shows green. The README therefore says to read the job's summary
  before merging.

Blocking takes two changes: the job fails on code 3, and `main` gets a branch protection rule
that requires the job. `main` has no protection today, so a failed job alone stops nothing.

### Decision 5. What is a mutant that never finishes?

| Option | What it leads to |
|---|---|
| A. A run that cannot be trusted, as today | An honest pull request fails because one mutant looped, and only a pardon clears it. |
| **B. Killed, if the time limit is generous (proposed)** | An endless loop counts as noticed, which it would be. |

The limit for one mutant is four times the first control run, and at least 60 seconds. On
GitHub's machines that is about 104 seconds. A mutant's run uses some or all of the control
run's tests, so an ordinary one should not come close.

- `GREMLINS_MUTANT_TIMEOUT_SECONDS` is removed. A low value in it would turn ordinary mutants
  into kills. The first control run gets the pre-scan's limit instead.
- The last control run must still pass within the same limit, so a machine that slowed down
  and stayed slow is not read as a kill. A short stall in the middle, such as a laptop that
  went to sleep, could push an ordinary mutant past the limit. So when a mutant runs past the
  limit, the wrapper (`scripts/gremlins_full_pytest.py`) runs it once more with the same
  limit. It counts as killed by the limit only if both runs go over it.
- That run gets the same second try as a mutant, so one stall does not throw away the run.
- If the second run finishes, its result is the one that counts: killed, survived, errored or
  unscored. There is no third run. The second run covers one stall. It does not cover two
  stalls in a row, which would still count an ordinary mutant as killed. The driver therefore
  lists the mutants killed by the limit separately.
- A record of a whole module counts them as killed.
- A probe on the development machine showed that nothing is left running after the limit. The
  trial pull request checks this on GitHub's machine.
- Each one costs two runs, about 104 seconds each, so about 208 seconds of the job's 30
  minutes. The largest pull request so far takes about 12 minutes, which leaves about 18. That
  is room for about 5 endless mutants.

### Decision 6. Which tests run?

| Option | What it leads to |
|---|---|
| A. Each module's own list | The fastest, but the trial had 2 false alarms in 260 mutants, and the lists are kept by hand. |
| **B. Every pure-core test file, in one run (proposed)** | No false alarm from another pure-core module's tests. It costs about 5 minutes more on the largest pull request. |

Thirteen test files of the commands (`tests/unit/test_command_*.py`) also import pure-core
modules, directly or through the command modules they test, and are on no module's list. The
fourteenth, `test_command_drawings.py`, reaches none. None of the thirteen starts a real
external program or carries the `local` marker, so all could run in CI.

They are left out on purpose, because they cost too much. Measured serially, with no mutants, on
the development machine on 2026-12-23, the 44 files (3,067 tests) took 15.7 to 31.5 seconds in
four runs. The 44 plus the thirteen (3,821 tests) took 36.5 to 56.2 seconds in three runs. The
middle times were 21.8 and 44.9 seconds: about twice as long, for 25% more tests. The times
varied a lot from run to run, and were not measured on GitHub's machines.

If one of the thirteen would kill a survivor, that is still a false alarm. Write a direct test.
Adding the file to a module's list also works, but then every later pull request runs it.

## What it will not catch

- **Weaker or deleted tests.** If a pull request changes only tests, no line of code changed.
  Run the module by hand after a large change to its tests.
- **Deleted code.** A deleted line leaves nothing to mutate.
- **Old gaps.** The 103 survivors on `main` show up only when someone changes those lines.
  Closing them is separate work, and blocking waits for it (decision 4).
- **Mistakes pytest-gremlins cannot make.** It does not delete statements or change text.
- **Modules outside the pure core,** such as `importers` and `check`.

A pull request with much untested code can run out of time instead: each mutant that no test
reaches costs about 26 seconds, so about 60 of them fill the 30 minutes. The job then fails.

## Testing

Unit tests:

- Changed lines: an added line, an edited line, a deletion alone, a new file, a renamed file, a
  file not yet added to git, and a file outside the pure core.
- Choosing: a condition over several lines, a decorator, and a comment inside a condition,
  which chooses nothing.
- `--changed-since` with a module name checks that module only.
- `--function` tries only the mutants in that function.
- A warning goes on the first changed line of the mutant's code, and shows the code before and
  after, for a chained comparison and for an outer expression with a mutant inside it.
- Several modules in one run: each survivor is reported in its own file, and a line number
  chosen in one module selects nothing in another.
- The filter runs before the first control run, and the control runs name every test.
- Test names in a file: names with spaces, brackets and non-English letters arrive unchanged,
  and the file is deleted when the run fails.
- Exit codes: one test for each result in section 4, one for a survivor together with an errored
  mutant, and one for two modules that end with 3 and 2.
- The report is refused when a listed mutant is missing, extra or there twice.
- Every pytest that the driver starts has `PYTHONUTF8=1`.
- A test file that cannot be collected stops the run before the coverage run.
- The summary page counts the clean records, and says so when every module has one.
- A mutant that never finishes counts as killed and is listed, and the run is refused if the
  last control run then fails. Cases:
  - Both runs go over the limit: killed by the limit, listed separately, and run only twice.
  - The first run goes over the limit and the second finishes with a failing test: killed, and
    not listed as killed by the limit.
  - The first run goes over the limit and the second finishes with every test passing: survived.
    It is reported as a survivor, and not listed as killed by the limit.
  - The second run finishes with an error or an unscored result: that result counts.
- `--changed-since` with `--function` or `--tests` is refused.
- A `--changed-since` run that succeeds leaves `docs/mutation/` as it was.

Runs on real code:

- `chords` in full without chunks gives the committed record again: 108 mutants, 107 killed
  and 1 pardoned.
- A trial pull request with one deliberate gap gets a warning on the right line. A second push
  that adds the missing test clears it. It also holds one endless loop, to show that the job
  goes on afterwards and nothing is left running.

## Order of work

1. Test names in a file, with chunks removed. This helps on its own.
2. The new exit codes. Today a survivor and a crash both give 1.
3. The driver's own list, the one filter and `--changed-since`, usable by hand at once.
4. The rule for a mutant that never finishes (decision 5).
5. The CI job, warning only, and the README.
6. Separately, at any time: a test or a pardon for each of the 103 old survivors, and a
   committed record for every pure-core module.
7. Later, as its own decision: blocking.
