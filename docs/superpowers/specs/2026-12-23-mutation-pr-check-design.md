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

1. The driver gets `--changed-since <ref>`, which tries only the mutants on changed lines.
2. The driver passes test names to pytest in a file. It then needs no chunks, and each mutant
   runs once.
3. CI gets a `mutation` job, which runs the driver on each pull request.

At first the job only warns about survivors. Making a survivor block the merge is a later
decision, with its own conditions (decision 4).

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

## What was measured first

All of this was measured on 2026-12-23, on the development machine, at commit `97e2e14`.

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

**Whether the two driver changes work.** A prototype kept only the mutants on chosen lines and
passed the test names in a file:

| Module | Tests | Length of all test names | Mutants tried | Time |
|---|---|---|---|---|
| `chords` | 778 | 73,065 characters | 5 | 61 s |
| `chordpro` | 1,927 | 215,176 characters | 33 | 348 s |

- Neither run needed chunks. Windows allows about 32,000 characters on a command line.
- The `chords` run gave the same results for those 5 mutants as the committed record: 4 killed
  and 1 pardoned.
- The `chordpro` run found a real survivor on line 363: `and` changed to `or` in the test for
  an `end_of_` directive.
- One mutant took 3 to 7 seconds in the runs shown in the log.

**What follows from this.** Most pull requests should take a few minutes. One the size of
pull request 6 should take 25 to 45 minutes. That range is an estimate from the times above.

**Not measured: the speed on GitHub's machines.** CI already runs on Windows there, and its
`test` job takes about 7 minutes, but that job runs tests in parallel. Measure this before the
plan is written (*Open point*).

## 1. Choosing the mutants: `--changed-since`

```text
uv run python scripts/mutation_run.py --changed-since origin/main
```

1. For each pure-core module, the driver reads the changed lines from
   `git diff --unified=0 --merge-base <ref>`. The comparison ends at the files on disk, because
   those are the files it mutates. A new file counts once it is added to git.
2. It widens each changed line to the whole statement around it. For an `if`, a loop, a
   function or a class, that is the header only, not the body. This is needed because a mutant
   is recorded on the line where its expression starts. In a condition spread over four
   lines, a change on the last line belongs to a mutant recorded on an earlier one.
3. It runs only the mutants on those lines, with each module's default tests. The filter is
   applied before the first control run, so the other mutants cost nothing.

`--changed-since` takes module names as well, to narrow it further. It cannot be combined with
`--function` or `--tests`.

What it reports:

| Case | Result |
|---|---|
| No pure-core line changed | `Nothing to check`, exit code 0 |
| Changed lines hold no mutants (docstrings, text, imports) | Says so for each module, exit code 0 |
| Every mutant killed or pardoned | Exit code 0 |
| A survivor | Lists the file, line and change, exit code 1 |
| The run cannot be trusted (see section 4) | The reason, exit code 2 |

A changed-lines run never writes `docs/mutation/<module>.json`, because it scores only part of
a module. A run of a whole module with no mutants still fails, as it does now.

## 2. Test names in a file, instead of chunks

pytest reads arguments from a file given as `@<file>`, from version 8.2; this repository
requires 8.3. `gremlins_full_pytest.py` already stands between pytest-gremlins and the pytest
runs it starts. It writes the test names to a temporary file and puts `@<file>` on the command
line in their place. The driver starts the outer pytest with the test files' paths.

This applies to every mode, so it also shortens the runs of whole modules. The code that
splits, compares and merges chunks is then unused and is removed, with its tests. These
protections stay:

- The self-check on the sample project.
- Both control runs.
- The refusal of a run that wrote no report or whose tests fail with no mutant.
- The rule that a skipped test leaves a mutant unscored.

The methodology file's advice to split test names on Windows should then point to `@<file>`
instead. That file is outside this repository, so it is a separate edit.

## 3. The CI job

A new `mutation` job in `.github/workflows/ci.yml`:

- **When:** on `pull_request` only. It runs beside the `test` job, so it does not delay it.
- **Where:** `windows-latest`, like the `test` job. It does not install LibreOffice or
  Ghostscript, because the pure core's tests start no external program.
- **What it compares:** GitHub checks out the pull request already merged into `main`. The job
  fetches two commits and passes `--changed-since HEAD^1`, which is `main` at that moment.
- **Time limit:** 60 minutes.
- **Access:** read-only, with no secrets, as for the other jobs.
- **A new push** to the same pull request cancels the job's older run.

Survivors show as warnings on the changed lines in the pull request, through GitHub's
`::warning file=...,line=...` output. GitHub shows only a limited number of these for each
step, so the job's summary page lists them all.

## 4. When the run cannot be trusted

Today the driver returns 1 both for a survivor and for a run that went wrong. In a job that
only warns about survivors, a broken run would then look like a warning. The exit codes are
therefore split:

| Code | Meaning | The job, while it only warns |
|---|---|---|
| 0 | Every chosen mutant is killed or pardoned, or there was nothing to check | Passes |
| 1 | At least one survivor | Passes, with warnings |
| 2 | The run cannot be trusted | Fails |

Code 2 covers a failed self-check or control run, a missing report, a mutant that timed out,
errored or was left unscored, and a `git diff` that failed. If a run has both a survivor and
one of these, the code is 2, and the survivors are still listed. A run stopped by the
60-minute limit fails as well. The check never reports success for work it did not do.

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
| **D. The changed statements (proposed)** | The fewest mutants, and each warning is about code in the pull request. |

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

- It has run on five pull requests that changed the pure core.
- None of those runs reported a survivor that proved wrong, or failed for a reason unrelated
  to the pull request.
- The slowest finished in under 45 minutes.

Blocking takes two changes: the job fails on code 1, and `main` gets a branch protection rule
that requires the job. `main` has no protection today, so a failed job alone stops nothing.

## What it will not catch

- **Weaker or deleted tests.** If a pull request changes only tests, no line of code changed.
  Run the module by hand after a large change to its tests.
- **Deleted code.** A deleted line leaves nothing to mutate.
- **Old gaps.** Only `chords` has been measured in full. The other 16 modules may hold
  survivors, and the check finds them only when someone changes those lines.
- **Mistakes pytest-gremlins cannot make.** It does not delete statements or change text.
- **Modules outside the pure core,** such as `importers` and `check`.

## Testing

Unit tests:

- Changed lines: an added line, an edited line, a deletion alone, a new file, and a file
  outside the pure core.
- Widening: a condition over several lines, a decorated function, a header without its body,
  and an `elif`.
- The filter runs before the first control run, and the control runs name every test.
- Test names in a file: names with spaces, brackets and non-English letters arrive unchanged,
  and the file is deleted when the run fails.
- Exit codes: one test for each row of the tables in sections 1 and 4, and one for a survivor
  together with a timeout.
- `--changed-since` with `--function` or `--tests` is refused, and no record is written.

Runs on real code:

- `chords` in full without chunks gives the committed record again: 108 mutants, 107 killed
  and 1 pardoned.
- A trial pull request with one deliberate gap gets a warning on the right line. A second push
  that adds the missing test clears it.

## Order of work

1. Test names in a file, with chunks removed. This helps on its own.
2. `--changed-since` and the new exit codes.
3. The CI job, warning only, and the README.
4. Later, as its own decision: blocking.

## Open point

**How fast is one mutant on GitHub's Windows machine?** If it is about as fast as the
development machine, the design stands. If it is over twice as slow, a pull request the size
of pull request 6 could pass the 60-minute limit, and the job would have to be split by
module. A short trial run on a throwaway branch answers this before the plan is written.
