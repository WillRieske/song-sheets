# Mutation Check on Pull Requests Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every pull request tries small mistakes on the pure-core lines it changed, and warns
about each one that no test notices.

**Architecture:** `scripts/mutation_run.py` (the driver) lists the mutants itself, chooses some,
and starts one pytest-gremlins run. `scripts/gremlins_full_pytest.py` (the wrapper, a pytest
plugin inside that run) drops the mutants that were not chosen and passes test names to pytest
in a file. A new CI job runs the driver with `--changed-since HEAD^1`.

**Tech Stack:** Python 3.12, uv, pytest 9.2, pytest-gremlins 1.9, GitHub Actions
(`windows-latest`).

**Spec:** `2026-12-23-mutation-pr-check-design.md` (section numbers below are its sections).

**Staleness:** written against `62871b6`. If the code has moved since, run `/review-plan` on this
file before executing it.

**Tried out:** the script code below was run in a scratch worktree on 2026-12-23, with ruff and
mypy strict. The results are under *What the trial run showed*. The CI job was not run.

## Global Constraints

- Exit codes: 0 passed, 3 at least one survivor, 2 cannot be trusted or refused. Never return 1:
  Python uses it for a crash.
- A green result must mean that the check ran. Refuse with `MutationRunError` rather than guess.
- No runtime dependency. `pytest-gremlins` stays pinned to `>=1.9.0,<1.10`.
- Only `PYTEST_PREFIX` may spell out `"pytest"` in the driver (a test counts it).
- No song words, private names, license numbers or home folder paths in any file or commit.
- American spelling. Docstrings follow ruff's `D` rules, with the summary on one line.
- Unit tests follow the repository's style: a class per function under test, a docstring
  `When ..., ... should ...` plus `Function under test:`, and `# Arrange`, `# Act`, `# Assert`.
- Each task gives one or more tests written out, and the rest as cases with expected results.
  Write one test per case, or one parametrized test for the cases of one bullet.
- Run only the named test files:
  `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <files> -q -n 4 --testmon-noselect`.
  Wrap a mutation run in `run_lock.py` in the same way. The full gate runs once, at the end.
- Stage, then commit, in two calls, and check `git log -1` afterwards. Use conventional commits
  with no attribution lines.
- In a new worktree, run `uv sync --locked` first.

## Files

| File | Change |
|---|---|
| `scripts/gremlins_full_pytest.py` | Test names in a file, an early stop, and the filter |
| `scripts/mutation_run.py` | Chunks go; the mutant list, the exit codes and `--changed-since` come |
| `tests/unit/test_mutation_run.py` | Old chunk tests go; tests of the driver and the wrapper |
| `tests/unit/test_mutation_changes.py` | New: tests of the changed-lines run |
| `.github/workflows/ci.yml` | New `mutation` job |
| `README.md` | *Mutation testing* |

---

### Task 1: Test names in a file, and an early stop

Spec section 2. The driver still splits into chunks after this task, and still works.

**Files:**

- Modify: `scripts/gremlins_full_pytest.py` (imports, `UnsupportedRunError`,
  `_CorrectedPytestRuns.run`)
- Test: `tests/unit/test_mutation_run.py`

**Interfaces:**

- Produces: `names_in_a_file(command: list[str]) -> tuple[list[str], Path | None]`;
  `OuterRunError(RuntimeError)`; the hook `pytest_sessionfinish(session, exitstatus)`.

- [ ] **Step 1: Write the failing tests**

Add both classes after `TestCorrectedPytestRunsRun`. They use that file's `PRESCAN`,
`MUTANT_RUN` and `full_pytest_plugin`.

```python
class TestNamesInAFile:
    @pytest.mark.parametrize("command", [PRESCAN, MUTANT_RUN], ids=["pre-scan", "mutant run"])
    def test_the_names_reach_pytest_unchanged_and_the_file_is_deleted(
        self, monkeypatch: pytest.MonkeyPatch, full_pytest_plugin: ModuleType, command: list[str]
    ) -> None:
        """When a command names tests, names_in_a_file should pass them in one file.

        Function under test: :func:`scripts.gremlins_full_pytest.names_in_a_file`

        The names hold a space, brackets and an escaped letter. The file exists while the run
        goes on and is gone after it, also when the run raises.
        """
        # Arrange
        names = ["t.py::test_a[G [Am] x]", "t.py::test_b[\\u266f]"]
        seen: list[Path] = []

        def fake_run(command: list[str], **kwargs: Any) -> None:
            files = [Path(part[1:]) for part in command if part.startswith("@")]
            assert files[0].read_text(encoding="utf-8").splitlines() == names
            assert not any("::" in part for part in command)
            assert command[-2:] == ["-q", "--no-testmon"]
            seen.extend(files)
            raise OSError("the run broke")

        monkeypatch.setattr(full_pytest_plugin.subprocess, "run", fake_run)
        # Act
        with pytest.raises(OSError, match="the run broke"):
            full_pytest_plugin._CorrectedPytestRuns().run([*command, *names, "-q"], timeout=30)
        # Assert
        assert len(seen) == 1
        assert not seen[0].exists()


class TestPytestSessionfinish:
    @pytest.mark.parametrize("exitstatus", [1, 2, 5], ids=["failed", "not-collected", "no-tests"])
    def test_a_run_whose_own_tests_did_not_pass_stops(
        self, monkeypatch: pytest.MonkeyPatch, full_pytest_plugin: ModuleType, exitstatus: int
    ) -> None:
        """When the outer pytest did not pass, pytest_sessionfinish should stop the run.

        Function under test: :func:`scripts.gremlins_full_pytest.pytest_sessionfinish`
        """
        # Arrange
        session = SimpleNamespace(enabled=True)
        monkeypatch.setattr(full_pytest_plugin._plugin, "_get_session", lambda: session)
        # Act & Assert
        with pytest.raises(full_pytest_plugin.OuterRunError, match=f"exited {exitstatus}"):
            full_pytest_plugin.pytest_sessionfinish(None, exitstatus)
```

More cases:

- `names_in_a_file` on a command that names no test returns the same command and `None`, and
  writes no file.
- An `addopts=...` part that holds `::` (`addopts=-W error::UserWarning`) stays on the command
  line.
- `pytest_sessionfinish` does nothing with exit status 0, with no gremlins session (`None`), and
  with a session whose `enabled` is False.

- [ ] **Step 2: Run them to see them fail**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_mutation_run.py -q -n 4 --testmon-noselect`

Expected: the new tests fail; `names_in_a_file`, `OuterRunError` and `pytest_sessionfinish` do
not exist.

- [ ] **Step 3: Write the code**

Add `import tempfile`. After `UnsupportedRunError`:

```python
class OuterRunError(RuntimeError):
    """The outer pytest did not collect and pass every test, so nothing may be mutated."""
```

Before `class _CorrectedPytestRuns`:

```python
def names_in_a_file(command: list[str]) -> tuple[list[str], Path | None]:
    """Move the test names of a pytest command into a file, and name it as `@<file>`.

    Windows allows about 32,000 characters on a command line, and the names of one module's
    tests can take over 200,000. pytest reads one argument per line from the file. Return the
    new command and the file, or the command unchanged and None if it names no test.
    """
    named = [i for i, part in enumerate(command) if "::" in part and not part.startswith("addopts")]
    if not named:
        return command, None
    with tempfile.NamedTemporaryFile(
        "w", prefix="gremlin_tests_", suffix=".txt", delete=False, encoding="utf-8", newline="\n"
    ) as names:
        names.write("".join(f"{command[i]}\n" for i in named))
    rest = [part for i, part in enumerate(command) if i not in set(named)]
    return [*rest[: named[0]], f"@{names.name}", *rest[named[0] :]], Path(names.name)
```

In `_CorrectedPytestRuns`, rename `run` to `_run`, delete its first line
(`command = [*command, "--no-testmon"]`), and add above it:

```python
    def run(self, command: list[str], *args: Any, **kwargs: Any) -> Any:
        """Run the plugin's command with its test names in a file that is deleted afterwards."""
        command, names_file = names_in_a_file([*command, "--no-testmon"])
        try:
            return self._run(command, *args, **kwargs)
        finally:
            if names_file is not None:
                names_file.unlink(missing_ok=True)
```

Before `_original_dispatch = ...`:

```python
def pytest_sessionfinish(session: Any, exitstatus: int) -> None:
    """Stop before the coverage pre-scan if a test failed or could not be collected.

    pytest-gremlins' own hook runs last and ignores the exit status, so a broken test file
    would otherwise show up only after every mutant had been tried.
    """
    gremlin_session = _plugin._get_session()
    if gremlin_session is not None and gremlin_session.enabled and exitstatus != 0:
        raise OuterRunError(
            f"pytest exited {int(exitstatus)} with no mutant active, so nothing was mutated"
        )
```

- [ ] **Step 4: Run the tests again**

Run the command of step 2. Expected: all pass, old tests included.

- [ ] **Step 5: Commit**

```bash
git add scripts/gremlins_full_pytest.py tests/unit/test_mutation_run.py
git commit -m "feat: pass mutation test names to pytest in a file"
```

---

### Task 2: One run per module, from the driver's own list of mutants

Spec sections 1 (*One filter*, *The driver's own list*), 2 and 4. The parts depend on each other,
so they land together: without chunks there is no merge, and the exit codes and the report check
replace the merge.

**Files:**

- Modify: `scripts/mutation_run.py`, `scripts/gremlins_full_pytest.py`
- Test: `tests/unit/test_mutation_run.py`

**Interfaces:**

- Consumes: Task 1.
- Produces, in the driver:
  - `PASSED, UNTRUSTED, SURVIVORS = 0, 2, 3`
  - `Mutant(module: str, number: int, first_line: int, last_line: int, before: str, after: str)`
  - `list_mutants(module: str) -> list[Mutant]`
  - `on_lines(mutants: Iterable[Mutant], lines: set[int]) -> list[Mutant]`
  - `score_report(report, chosen: Sequence[Mutant]) -> dict` with `summary` and `results`
  - `run_mutants(chosen: Sequence[Mutant], tests: Sequence[str], out_dir: Path) -> dict`
  - `print_scored(scored, chosen) -> None`, `_site(result) -> tuple[str, int]`
  - `run_verdict(summary) -> int`, `worst(codes: Iterable[int]) -> int`
- Produces, in the wrapper: `CHOSEN_FILE_VARIABLE` and
  `keep_chosen(gremlin_session, rootdir: Path) -> None`.

- [ ] **Step 1: Load the driver by import in the tests**

`_driver()` loads the script by path and does not register it in `sys.modules`. A dataclass in
such a module fails to load (`'NoneType' object has no attribute '__dict__'`). In
`tests/unit/test_mutation_run.py`, delete `_driver()` and `DRIVER_PATH`, add `import importlib`,
and write:

```python
driver: ModuleType = importlib.import_module("mutation_run")
```

`pythonpath` in `pyproject.toml` already holds `scripts`. Run the test file: all still pass.

- [ ] **Step 2: Delete and change the old tests**

| Old test class | What happens to it |
|---|---|
| `TestChunkNodeIds`, `TestParseCollected`, `TestKeepLines` | Delete, and `COLLECT_OUTPUT` with them |
| `TestReadChunkReport` | Rename to `TestReadReport`, on `read_report`; the first message is now `did not finish` |
| `TestRunChunk` | Replace with `TestRunMutants` below |
| `TestRunSanityCheck` | The first test matches `sanity check: .*did not finish` |
| `TestMergeReports` | Replace with `TestScoreReport`; keep the cases listed in step 3 |
| `TestRunVerdict` | Replace with the one below |
| `TestMain` | Refusals and a failed self-check return 2; the exit code test becomes the cases in step 3 |
| `TestRunTarget` | `_fake_module_run` patches `run_mutants` in place of `collect_node_ids` and `run_chunk`; codes 1 become 3 (survivor) or 2 (not scored, no mutant, failure) |

- [ ] **Step 3: Write the new failing tests**

Next to `_result`:

```python
def _mutant(number: int, first: int = 1, last: int = 1, module: str = "songsheets.chords") -> Any:
    """A mutant of the given module, number and lines."""
    return driver.Mutant(module, number, first, last, "a < b", "a <= b")


def _report(*results: dict[str, Any]) -> dict[str, Any]:
    """A report as pytest-gremlins writes it: mutants numbered from 1, by absolute path."""
    path = str(driver.REPO_ROOT / "src" / "songsheets" / "chords.py")
    return {
        "results": [
            {**result, "gremlin_id": f"chords_b714_g{n:03d}", "file_path": path}
            for n, result in enumerate(results, start=1)
        ]
    }
```

The classes:

```python
class TestListMutants:
    def test_an_outer_mutant_shows_plain_code_and_spans_its_lines(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """When a mutant holds an inner one, list_mutants should show its code without switches.

        Function under test: :func:`scripts.mutation_run.list_mutants`

        pytest-gremlins puts a switch in place of each inner mutant, inside the outer one.
        """
        # Arrange
        source = tmp_path / "src" / "songsheets" / "chords.py"
        source.parent.mkdir(parents=True)
        source.write_text("ok = (a < 1\n      and not b)\n", encoding="utf-8")
        monkeypatch.setattr(driver, "REPO_ROOT", tmp_path)
        # Act
        mutants = driver.list_mutants("songsheets.chords")
        # Assert
        outer = mutants[-1]
        assert (outer.before, outer.after) == ("a < 1 and (not b)", "a < 1 or not b")
        assert (outer.first_line, outer.last_line) == (1, 2)
        assert [m.number for m in mutants] == list(range(1, len(mutants) + 1))


class TestScoreReport:
    @pytest.mark.parametrize(
        "numbers", [[1], [1, 2, 3], [1, 3]], ids=["extra", "missing", "different"]
    )
    def test_a_report_without_exactly_the_chosen_mutants_is_refused(
        self, numbers: list[int]
    ) -> None:
        """When the report and the chosen mutants differ, score_report should refuse it.

        Function under test: :func:`scripts.mutation_run.score_report`

        The report holds mutants 1 and 2 of `chords`.
        """
        # Arrange
        report = _report(_result("", "zapped"), _result("", "zapped"))
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match="chosen mutants"):
            driver.score_report(report, [_mutant(n) for n in numbers])


class TestRunVerdict:
    @pytest.mark.parametrize(
        ("results", "expected"),
        [
            ([_result("", "zapped"), _result("", "pardoned")], driver.PASSED),
            ([_result("", "zapped"), _result("", "survived")], driver.SURVIVORS),
            ([_result("", "survived"), _result("", "error")], driver.UNTRUSTED),
            ([_result("", "survived"), _result("", "timeout")], driver.UNTRUSTED),
            ([_result("", "survived"), _unscored("")], driver.UNTRUSTED),
        ],
        ids=["clean", "survivor", "error", "timeout", "unscored"],
    )
    def test_the_worst_result_decides(self, results: list[dict[str, Any]], expected: int) -> None:
        """When results are mixed, run_verdict should return the code of the worst one.

        Function under test: :func:`scripts.mutation_run.run_verdict`
        """
        # Arrange
        chosen = [_mutant(1), _mutant(2)]
        # Act
        summary = driver.score_report(_report(*results), chosen)["summary"]
        # Assert
        assert driver.run_verdict(summary) == expected


class TestKeepChosen:
    def test_only_the_listed_mutants_of_each_file_stay(
        self, monkeypatch: pytest.MonkeyPatch, full_pytest_plugin: ModuleType, tmp_path: Path
    ) -> None:
        """When the driver lists mutants, keep_chosen should drop all others.

        Function under test: :func:`scripts.gremlins_full_pytest.keep_chosen`

        Both files have a mutant 1 and a mutant 2, and each file has a different one listed.
        """
        # Arrange
        listed = tmp_path / "chosen.json"
        listed.write_text(json.dumps({"src/a.py": [1], "src/b.py": [2]}), encoding="utf-8")
        monkeypatch.setenv(full_pytest_plugin.CHOSEN_FILE_VARIABLE, str(listed))
        gremlins = [
            SimpleNamespace(gremlin_id=f"{name}_0000_g{n:03d}", file_path=str(REPO_ROOT / file))
            for name, file in (("a", "src/a.py"), ("b", "src/b.py"))
            for n in (1, 2)
        ]
        session = SimpleNamespace(gremlins=gremlins)
        # Act
        full_pytest_plugin.keep_chosen(session, REPO_ROOT)
        # Assert
        assert [g.gremlin_id for g in session.gremlins] == ["a_0000_g001", "b_0000_g002"]


class TestRunMutants:
    def test_a_run_never_reads_an_earlier_report(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """When a run dies, run_mutants should not read the report an earlier run left.

        Function under test: :func:`scripts.mutation_run.run_mutants`

        It also checks what the run is given: the listed mutants, and UTF-8 mode.
        """
        # Arrange
        stale = tmp_path / "gremlins.json"
        stale.write_text(json.dumps(_report(_result("", "zapped"))), encoding="utf-8")
        monkeypatch.setattr(driver, "FIXED_JSON_REPORT_PATH", stale)
        environments: list[dict[str, str]] = []

        def dying_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
            environments.append(kwargs["env"])
            return subprocess.CompletedProcess(command, 0, b"", b"")

        monkeypatch.setattr(driver.subprocess, "run", dying_run)
        # Act
        with pytest.raises(driver.MutationRunError, match="did not finish"):
            driver.run_mutants([_mutant(1)], ["tests/unit/test_chords.py"], tmp_path / "out")
        # Assert
        listed = Path(environments[0]["GREMLINS_CHOSEN_FILE"])
        assert json.loads(listed.read_text(encoding="utf-8")) == {"src/songsheets/chords.py": [1]}
        assert environments[0]["PYTHONUTF8"] == "1"
```

More cases:

- `list_mutants`: `a < b < 3` gives `a <= b < 3` and `a < b <= 3` among the `after` texts. A
  file that is not valid Python raises `MutationRunError` that names the file.
- `list_mutants("songsheets.chords")` on the real module gives as many mutants as the committed
  record's `summary.total`.
- `on_lines`: a mutant on lines 2 to 4 is kept for `{4}` and dropped for `{5}` and for `set()`.
- `score_report`: a mutant that is in the report twice is refused; an unknown status is refused;
  an `error` whose output starts with `UNSCORED_MARKER` counts as `unscored`; an ordinary error
  stays an `error`; one mutant of each status gives a total of 6 with 4 unresolved.
- `worst`: `[0, 3]` gives 3, `[3, 2]` and `[2, 3, 0]` give 2, and `[]` gives 0.
- `keep_chosen`: without the variable it changes nothing; with a list that matches no mutant it
  raises `UnsupportedRunError`.
- `_serial_subprocess_only` calls `keep_chosen` before the first control run.
- `run_target` with `functions=["first"]` passes only that function's mutants to `run_mutants`.
- `main` with two modules that end in 3 and 2 returns 2.

- [ ] **Step 4: Run them to see them fail**

Run the test file as in Task 1. Expected: the new tests fail on missing names.

- [ ] **Step 5: The filter in the wrapper**

Add `import json`. Before `pytest_sessionfinish`:

```python
#: Names the JSON file in which the driver lists the mutants to try, as
#: `{"src/songsheets/chords.py": [1, 5]}`. Without it, every mutant is tried.
CHOSEN_FILE_VARIABLE = "GREMLINS_CHOSEN_FILE"


def keep_chosen(gremlin_session: Any, rootdir: Path) -> None:
    """Drop the mutants that the driver did not list, before anything runs against them.

    Raises:
        UnsupportedRunError: none of the listed mutants exists.

    """
    listed = os.environ.get(CHOSEN_FILE_VARIABLE)
    if listed is None:
        return
    chosen: dict[str, list[int]] = json.loads(Path(listed).read_text(encoding="utf-8"))
    gremlin_session.gremlins = [
        gremlin
        for gremlin in gremlin_session.gremlins
        if int(gremlin.gremlin_id.rsplit("_g", 1)[1])
        in chosen.get(Path(gremlin.file_path).relative_to(rootdir).as_posix(), [])
    ]
    if not gremlin_session.gremlins:
        raise UnsupportedRunError("pytest-gremlins made none of the mutants the driver listed")
```

In `_serial_subprocess_only`, after `rootdir = ...` and before the first control run:

```python
    keep_chosen(gremlin_session, rootdir)
```

In that file's docstrings and messages, "the chunk's tests" becomes "the run's tests", and "in
this chunk" becomes "in this run".

- [ ] **Step 6: The driver**

Delete `CHAR_BUDGET`, `STATUS_RANK`, `COLLECTED_RE`, `keep_lines`, `_is_node_id`,
`parse_collected`, `collect_node_ids`, `chunk_node_ids`, `read_chunk_report`, `run_chunk`,
`_mutant_sites`, `check_chunks_agree`, `merge_reports` and the old `run_verdict`.

Imports: add `copy`, `io`, `Counter` from `collections`, `Iterable` from `collections.abc`,
`dataclass` from `dataclasses`, and

```python
from pytest_gremlins.instrumentation.transformer import transform_source
```

In place of `STATUS_RANK`, and before `class MutationRunError`:

```python
#: pytest-gremlins' full status vocabulary (GremlinResultStatus in its reporting/results.py),
#: plus `unscored` (see `UNSCORED_MARKER`).
STATUSES = ("zapped", "unscored", "survived", "error", "timeout", "pardoned")

#: Exit codes. Python itself exits with 1 when a script crashes, so 1 never means a survivor.
PASSED, UNTRUSTED, SURVIVORS = 0, 2, 3
```

After `function_lines`:

```python
@dataclass(frozen=True)
class Mutant:
    """One mutant pytest-gremlins will make: where it is, and the code before and after."""

    module: str
    number: int
    first_line: int
    last_line: int
    before: str
    after: str


class _WithoutSwitches(ast.NodeTransformer):
    """Put back the original code where the plugin put a switch between inner mutants."""

    def visit_IfExp(self, node: ast.IfExp) -> ast.AST:
        test = node.test
        if (
            isinstance(test, ast.Compare)
            and isinstance(test.left, ast.Name)
            and test.left.id == "__gremlin_active__"
        ):
            replaced: ast.AST = self.visit(node.orelse)
            return replaced
        return self.generic_visit(node)


def _code(node: ast.AST) -> str:
    """The source text of a mutant's node, without the plugin's switches."""
    return ast.unparse(_WithoutSwitches().visit(copy.deepcopy(node)))


def list_mutants(module: str) -> list[Mutant]:
    """Every mutant of `module`, made by the function pytest-gremlins' own run uses."""
    path = REPO_ROOT / module_path(module)
    try:
        gremlins, _ = transform_source(path.read_text(encoding="utf-8"), str(path))
    except (SyntaxError, UnicodeDecodeError) as e:
        raise MutationRunError(f"{module_path(module)} cannot be mutated: {e}") from e
    return [
        Mutant(
            module=module,
            number=int(gremlin.gremlin_id.rsplit("_g", 1)[1]),
            first_line=gremlin.original_node.lineno,
            last_line=gremlin.original_node.end_lineno or gremlin.original_node.lineno,
            before=_code(gremlin.original_node),
            after=_code(gremlin.mutated_node),
        )
        for gremlin in gremlins
    ]


def on_lines(mutants: Iterable[Mutant], lines: set[int]) -> list[Mutant]:
    """The mutants whose own code covers at least one of `lines`."""
    return [m for m in mutants if not lines.isdisjoint(range(m.first_line, m.last_line + 1))]
```

The self-check gains a non-English character, so a run in the wrong encoding is refused. Add to
the end of `SANITY_FILES["target.py"]`, after the `SUFFIX` line:

```python
        'ACCENT = "\u00e9"\n'
```

In `SANITY_FILES["test_target.py"]`, import `ACCENT` too, and add before the skipped test:

```python
        "def test_accent():\n    assert ACCENT == chr(0xE9)\n\n\n"
```

`_run_env` returns `{**os.environ, "PYTHONPATH": path, "PYTHONUTF8": "1"}`. In
`run_sanity_check`, call `read_report`.

After `_run_env`:

```python
def read_report(path: Path, returncode: int) -> dict[str, Any]:
    """A run's report, refused unless the run finished and its tests passed unmutated.

    A run that wrote no report did not run: an empty result set in its place would make a
    dead subprocess read as a clean sweep. A non-zero exit means that a test failed before
    any mutation (the outer run exits 0 with survivors), so every mutant would fail on that
    test and count as killed.
    """
    if not path.exists():
        raise MutationRunError(
            f"pytest --gremlins exited {returncode} without writing {path} - the run did not finish"
        )
    if returncode != 0:
        raise MutationRunError(
            f"pytest --gremlins exited {returncode}: a test in the subset fails without any "
            "mutation, so every mutant it reaches would count as killed"
        )
    report: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return report


def _site(result: dict[str, Any]) -> tuple[str, int]:
    """The source file and the mutant's number in it, which together name one mutant."""
    file = Path(result["file_path"]).relative_to(REPO_ROOT).as_posix()
    return file, int(result["gremlin_id"].rsplit("_g", 1)[1])


def score_report(report: dict[str, Any], chosen: Sequence[Mutant]) -> dict[str, Any]:
    """Count a report's results by status, refused unless it holds exactly `chosen`.

    pytest-gremlins skips a file it cannot mutate with only a log line, so a mutant that is
    missing from the report was never tried.
    """
    reported = Counter(_site(result) for result in report["results"])
    expected = Counter((module_path(m.module), m.number) for m in chosen)
    if reported != expected:
        differing = sorted((reported - expected) + (expected - reported))
        raise MutationRunError(
            f"the report does not hold exactly the {len(chosen)} chosen mutants; the first "
            f"that differ: {differing[:3]}"
        )
    results = [{**result, "status": resolve_status(result)} for result in report["results"]]
    counts = Counter(result["status"] for result in results)
    unknown = sorted(set(counts) - set(STATUSES))
    if unknown:
        raise MutationRunError(
            f"unknown gremlin status {unknown[0]!r} - pytest-gremlins' status vocabulary has "
            "changed, and the mutant would count in the total and in no bucket"
        )
    summary = {
        "total": len(results),
        **{status: counts[status] for status in STATUSES},
        "unresolved": sum(n for status, n in counts.items() if status not in RESOLVED),
    }
    return {"summary": summary, "results": results}


def run_mutants(chosen: Sequence[Mutant], tests: Sequence[str], out_dir: Path) -> dict[str, Any]:
    """Try the `chosen` mutants against `tests` in one run and return the scored report."""
    out_dir.mkdir(parents=True, exist_ok=True)
    numbers: dict[str, list[int]] = {}
    for mutant in chosen:
        numbers.setdefault(module_path(mutant.module), []).append(mutant.number)
    chosen_file = out_dir / "chosen.json"
    chosen_file.write_text(json.dumps(numbers), encoding="utf-8")
    FIXED_JSON_REPORT_PATH.unlink(missing_ok=True)
    result = subprocess.run(
        [
            *PYTEST_PREFIX,
            "--gremlins",
            f"--gremlin-targets={','.join(numbers)}",
            "--gremlin-report=json",
            *tests,
            "-q",
        ],
        check=False,
        cwd=REPO_ROOT,
        env={**_run_env(), "GREMLINS_CHOSEN_FILE": str(chosen_file)},
    )
    scored = score_report(read_report(FIXED_JSON_REPORT_PATH, result.returncode), chosen)
    # Keep a copy: the next module's run overwrites the fixed path.
    (out_dir / "scored.json").write_text(json.dumps(scored, indent=2), encoding="utf-8")
    return scored


def run_verdict(summary: dict[str, int]) -> int:
    """The exit code for one scored run; a mutant that was never scored outranks a survivor."""
    if summary["error"] + summary["timeout"] + summary["unscored"]:
        return UNTRUSTED
    return SURVIVORS if summary["survived"] else PASSED


def worst(codes: Iterable[int]) -> int:
    """The exit code for several runs: untrusted outranks survivors, and they outrank a pass."""
    return max(codes, key=(PASSED, SURVIVORS, UNTRUSTED).index, default=PASSED)
```

In place of `run_target`:

```python
def print_scored(scored: dict[str, Any], chosen: Sequence[Mutant]) -> None:
    """Print the counts of a scored run and the code of every mutant not zapped or pardoned."""
    summary = scored["summary"]
    counts = ", ".join(f"{summary[status]} {status}" for status in STATUSES)
    print(f"  {summary['total']} mutants: {counts}")
    if summary["unscored"]:
        print("  unscored: no test failed, but one that ran against the mutant skipped")
    by_site = {(module_path(m.module), m.number): m for m in chosen}
    for result in scored["results"]:
        if result["status"] not in RESOLVED:
            mutant = by_site[_site(result)]
            print(
                f"    {result['status'].upper()} {module_path(mutant.module)}:"
                f"{result['line_number']}  {mutant.before}  ->  {mutant.after}"
            )


def run_target(module: str, subset: list[str], functions: Sequence[str], *, record: bool) -> int:
    """Mutation-test one module against `subset`, print the result, and return its exit code.

    With `record`, the known survivors go to docs/mutation/<module>.json. A run narrowed by
    `functions` never writes them, because it scores only part of the module.
    """
    try:
        chosen = list_mutants(module)
        if functions:
            source = (REPO_ROOT / module_path(module)).read_text(encoding="utf-8")
            chosen = on_lines(chosen, function_lines(source, functions))
        if not chosen:
            raise MutationRunError("no mutants in the module or the named functions")
        print(f"{module}: {len(chosen)} mutants, {len(subset)} test files")
        scored = run_mutants(chosen, subset, COVERAGE_DIR / module)
        print_scored(scored, chosen)
        code = run_verdict(scored["summary"])
        if code != UNTRUSTED and record and not functions:
            evidence = write_evidence(module, scored)
            print(f"  known survivors recorded in: {evidence.relative_to(REPO_ROOT).as_posix()}")
        else:
            print("  known survivors not recorded: a partial run, or a mutant was never scored")
        return code
    except MutationRunError as e:
        print(f"MUTATION RUN ERROR: {module}: {e}", file=sys.stderr)
        return UNTRUSTED
```

In `main`, return `PASSED` for `--list` and `UNTRUSTED` for a `MutationRunError`, and end with:

```python
    record = args.tests is None
    codes = {m: run_target(m, subsets[m], args.function, record=record) for m in modules}
    for module, code in codes.items():
        if code != PASSED:
            print(f"{'UNTRUSTED' if code == UNTRUSTED else 'SURVIVORS'}: {module}", file=sys.stderr)
    return worst(codes.values())
```

The end of the file:

```python
if __name__ == "__main__":
    # A survivor's code can hold a character that Windows' own encoding lacks.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    raise SystemExit(main())
```

In the module docstring:

- Replace the sentence about `--function` with: "`--function` (repeatable, `name` or
  `Class.method`) tries only the mutants inside those functions."
- Replace the paragraphs "pytest-gremlins builds one subprocess command line ..." and "The
  driver fails loudly ..." with:

```text
The driver lists the mutants itself, with the function pytest-gremlins' own run uses, and
refuses a report that does not hold exactly the mutants it chose: the plugin skips a file it
cannot mutate with only a log line.

Exit codes: 0 when every chosen mutant is zapped or pardoned, 3 when one survived, and 2 when
the run cannot be trusted (a mutant that was never scored, a test that fails with no mutant, a
missing report) or was refused. 1 means that the script itself crashed.
```

Correct the other comments that still say "chunk" (`grep -n chunk scripts/*.py` must find none).

- [ ] **Step 7: Run the tests, ruff and mypy**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_mutation_run.py -q -n 4 --testmon-noselect`, then `uv run ruff check .` and `uv run mypy`.

Expected: all pass.

- [ ] **Step 8: Make the `chords` record again**

Run it in the background, because it takes about 5 minutes:

```bash
python3 "$HOME/.claude/hooks/run_lock.py" -- uv run python scripts/mutation_run.py songsheets.chords
```

Expected: exit code 0, `108 mutants: 107 zapped, ... 1 pardoned`, and
`git diff --exit-code docs/mutation` finds no change. A changed record is a fault in this task,
not a new record to commit.

- [ ] **Step 9: Commit**

```bash
git add scripts tests/unit/test_mutation_run.py
git commit -m "feat: run each module's mutants once and check the report" -m "A survivor now exits with 3, and a run that cannot be trusted with 2."
```

---

### Task 3: `--changed-since`

Spec sections 1 and 3 (the warnings and the summary page).

**Files:**

- Modify: `scripts/mutation_run.py`
- Create: `tests/unit/test_mutation_changes.py`
- Test: `tests/unit/test_mutation_run.py` (`TestMain`)

**Interfaces:**

- Consumes: everything Task 2 produces in the driver.
- Produces: `changed_lines(diff: str) -> set[int]`;
  `module_changes(module: str, ref: str) -> set[int]`; `clean_records() -> int`;
  `Survivor(mutant: Mutant, line: int)`;
  `report_to_github(headline: str, survivors: Sequence[Survivor]) -> None`;
  `run_changed(modules: Sequence[str], ref: str) -> int`; the option `--changed-since REF`.

- [ ] **Step 1: Write the failing tests**

Create `tests/unit/test_mutation_changes.py`:

```python
"""Tests of the changed-lines run in scripts/mutation_run.py (`--changed-since`)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

import mutation_run as driver

MODULE = "songsheets.chords"
OTHER = "songsheets.chordpro"

#: Line 3 ends a condition that starts on line 2.
SOURCE = """def f(a, b):
    return (a < 1
            and b == 2)


def g(a):
    # A comment.
    return a > 5
"""


def _git(repo: Path, *args: str) -> None:
    """Run git in `repo` as a made-up author, with no line-ending changes."""
    settings = ["user.name=T", "user.email=t@example.com", "core.autocrlf=false"]
    options = [part for setting in settings for part in ("-c", setting)]
    subprocess.run(["git", *options, *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A git repository whose pure core is two modules with SOURCE in them, committed once."""
    for module in (MODULE, OTHER):
        path = tmp_path / driver.module_path(module)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(SOURCE, encoding="utf-8", newline="\n")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "first")
    monkeypatch.setattr(driver, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(driver, "EVIDENCE_DIR", tmp_path / "docs" / "mutation")
    monkeypatch.setattr(driver, "COVERAGE_DIR", tmp_path / "coverage")
    monkeypatch.setattr(driver, "PURE_CORE", {MODULE: ("*.md",), OTHER: ("*.md",)})
    monkeypatch.setattr(driver, "expand_subset", lambda patterns, root: ["tests/test_x.py"])
    monkeypatch.setattr(driver, "run_sanity_check", lambda: None)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    return tmp_path


def _edit(repo: Path, module: str, old: str, new: str) -> None:
    """Replace the one `old` in a module's file."""
    path = repo / driver.module_path(module)
    source = path.read_text(encoding="utf-8")
    assert source.count(old) == 1
    path.write_text(source.replace(old, new), encoding="utf-8", newline="\n")


def _fake_run(
    monkeypatch: pytest.MonkeyPatch, statuses: dict[str, str]
) -> list[list[driver.Mutant]]:
    """Score each mutant by its `after` code, zapped by default; return the runs asked for."""
    runs: list[list[driver.Mutant]] = []

    def run(chosen: list[driver.Mutant], tests: list[str], out_dir: Path) -> dict[str, Any]:
        runs.append(chosen)
        results = [
            {
                "gremlin_id": f"x_0000_g{m.number:03d}",
                "file_path": str(driver.REPO_ROOT / driver.module_path(m.module)),
                "line_number": m.first_line,
                "status": statuses.get(m.after, "zapped"),
            }
            for m in chosen
        ]
        return driver.score_report({"results": results}, chosen)

    monkeypatch.setattr(driver, "run_mutants", run)
    return runs


class TestModuleChanges:
    def test_an_edited_line_counts_and_a_comment_does_not(self, repo: Path) -> None:
        """When a code line and a comment are edited, module_changes should give the code line.

        Function under test: :func:`scripts.mutation_run.module_changes`
        """
        # Arrange
        _edit(repo, MODULE, "b == 2", "b == 3")
        _edit(repo, MODULE, "# A comment.", "# Another.")
        # Act & Assert
        assert driver.module_changes(MODULE, "HEAD") == {3}


class TestRunChanged:
    def test_a_survivor_is_shown_on_the_changed_line_of_its_module(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a mutant on an edited line survives, run_changed should warn on that line.

        Function under test: :func:`scripts.mutation_run.run_changed`

        The mutant `and to or` is recorded on line 2, and only line 3 was edited. The other
        module did not change, so none of its mutants is tried.
        """
        # Arrange
        _edit(repo, MODULE, "b == 2", "b == 3")
        page = repo / "summary.md"
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(page))
        runs = _fake_run(monkeypatch, {"a < 1 or b == 3": "survived"})
        # Act
        code = driver.run_changed([MODULE, OTHER], "HEAD")
        # Assert
        assert code == driver.SURVIVORS
        assert {m.module for m in runs[0]} == {MODULE}
        change = "a < 1 and b == 3  ->  a < 1 or b == 3"
        warning = "::warning file=src/songsheets/chords.py,line=3::No test notices this change: "
        assert warning + change in capsys.readouterr().out.splitlines()
        assert "`src/songsheets/chords.py:3`" in page.read_text(encoding="utf-8")

    def test_no_changed_line_means_nothing_runs(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When no pure-core line changed, run_changed should pass without starting pytest.

        Function under test: :func:`scripts.mutation_run.run_changed`
        """
        # Arrange
        monkeypatch.setattr(driver, "run_sanity_check", lambda: pytest.fail("it started"))
        # Act
        code = driver.run_changed([MODULE], "HEAD")
        # Assert
        assert code == driver.PASSED
        assert "Nothing to check" in capsys.readouterr().out


class TestCleanRecords:
    def test_only_records_without_an_unresolved_mutant_count(self, repo: Path) -> None:
        """When one record is clean and one is not, clean_records should count one.

        Function under test: :func:`scripts.mutation_run.clean_records`
        """
        # Arrange
        driver.EVIDENCE_DIR.mkdir(parents=True)
        for module, unresolved in ((MODULE, 0), (OTHER, 2)):
            record = {"summary": {"unresolved": unresolved}}
            path = driver.EVIDENCE_DIR / f"{module}.json"
            path.write_text(json.dumps(record), encoding="utf-8")
        # Act & Assert
        assert driver.clean_records() == 1
```

More cases, in the same file unless another is named:

- `module_changes`, each with the lines it gives:

  | Change to `chords.py` | Result |
  |---|---|
  | `return a > 5` becomes `return a > 6` | `{8}` |
  | Line 3 is deleted and line 2 ends in `)` | `{2}` |
  | Lines 6 to 8 are deleted | `set()` |
  | A blank line and `x = 1` are added at the end | The line of `x = 1` only |
  | The file is moved with `git mv` from `src/songsheets/old.py`, with one line edited, and committed; the ref is `HEAD~1` | Every line that is not blank or a comment: `{1, 2, 3, 6, 8}` |
  | The file is deleted, committed, then written again but not added | `{1, 2, 3, 6, 8}` |
  | Another commit on the ref's branch edits line 8 after this branch left it | `set()` |

- `module_changes` with a ref that does not exist raises `MutationRunError` with `git diff
  failed`.
- `run_changed` with a change in both modules asks for one run, and a survivor on line 8 of
  `chordpro` is not reported for `chords`.
- `run_changed` when only a docstring line changed returns `PASSED` and starts nothing.
- `run_changed` with one survivor and one mutant in `error` returns `UNTRUSTED`, still prints
  the warning, and the page says `cannot be trusted`.
- A pardoned mutant on a changed line gives `PASSED`.
- `run_changed` that passes leaves `EVIDENCE_DIR` not created.
- `_annotation` turns `%` into `%25` and a line break into `%0A`.
- `report_to_github` without `GITHUB_STEP_SUMMARY` prints and writes nothing.
- `report_to_github` with a clean record for every module adds the line `The first condition for
  blocking a merge on a survivor is met.`
- In `TestMain`: `--changed-since main` with `--tests x` or `--function f` returns 2, and
  `--changed-since main songsheets.chords` calls `run_changed(["songsheets.chords"], "main")`.

- [ ] **Step 2: Run them to see them fail**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_mutation_changes.py tests/unit/test_mutation_run.py -q -n 4 --testmon-noselect`

Expected: the new tests fail on missing names.

- [ ] **Step 3: Write the code**

After `run_target`:

```python
_HUNK_RE = re.compile(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", re.MULTILINE)


def changed_lines(diff: str) -> set[int]:
    """The new file's line numbers that a `git diff --unified=0` of one file adds or edits."""
    lines: set[int] = set()
    for start, count in _HUNK_RE.findall(diff):
        lines.update(range(int(start), int(start) + int(count or 1)))
    return lines


def _git(*args: str) -> str:
    """The output of a git command in the repository, refused if git fails."""
    result = subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        cwd=REPO_ROOT,
    )
    if result.returncode != 0:
        raise MutationRunError(f"git {args[0]} failed: {result.stderr.strip()}")
    return result.stdout


def module_changes(module: str, ref: str) -> set[int]:
    """The lines of `module` changed since it left `ref`, without blank and comment lines.

    A file that is new, renamed or not yet added to git counts as changed on every line.
    """
    path = module_path(module)
    source = (REPO_ROOT / path).read_text(encoding="utf-8").splitlines()
    if _git("ls-files", "--others", "--exclude-standard", "--", path):
        lines = set(range(1, len(source) + 1))
    else:
        options = ["--unified=0", "--no-renames", "--no-ext-diff", "--no-color"]
        lines = changed_lines(_git("diff", *options, "--merge-base", ref, "--", path))
    return {
        n for n in lines if source[n - 1].strip() and not source[n - 1].lstrip().startswith("#")
    }


@dataclass(frozen=True)
class Survivor:
    """A survivor of a changed-lines run, and the changed line to show it on."""

    mutant: Mutant
    line: int


def clean_records() -> int:
    """How many pure-core modules have a committed record in which no mutant is unresolved."""
    records = [EVIDENCE_DIR / f"{module}.json" for module in PURE_CORE]
    return sum(
        json.loads(path.read_text(encoding="utf-8"))["summary"]["unresolved"] == 0
        for path in records
        if path.exists()
    )


def _annotation(survivor: Survivor) -> str:
    """The GitHub workflow command that shows a survivor on its line of the pull request."""
    mutant = survivor.mutant
    message = f"No test notices this change: {mutant.before}  ->  {mutant.after}"
    for character, escaped in (("%", "%25"), ("\r", "%0D"), ("\n", "%0A")):
        message = message.replace(character, escaped)
    return f"::warning file={module_path(mutant.module)},line={survivor.line}::{message}"


def report_to_github(headline: str, survivors: Sequence[Survivor]) -> None:
    """In a GitHub job, print each survivor as a warning and write the job's summary page."""
    page = os.environ.get("GITHUB_STEP_SUMMARY")
    if page is None:
        return
    for survivor in survivors:
        print(_annotation(survivor))
    clean = clean_records()
    lines = ["## Mutation check", "", headline, ""]
    lines += [
        f"- `{module_path(s.mutant.module)}:{s.line}`: `{s.mutant.before}` -> `{s.mutant.after}`"
        for s in survivors
    ]
    lines += ["", f"{clean} of {len(PURE_CORE)} pure-core modules have a record with no survivors."]
    if clean == len(PURE_CORE):
        lines.append("The first condition for blocking a merge on a survivor is met.")
    with Path(page).open("a", encoding="utf-8", newline="\n") as summary:
        summary.write("\n".join(lines) + "\n")


def run_changed(modules: Sequence[str], ref: str) -> int:
    """Try the mutants on the lines changed since `ref`, in one run, and return the exit code."""
    changes = {m: lines for m in modules if (lines := module_changes(m, ref))}
    chosen: list[Mutant] = []
    for module, lines in changes.items():
        on_changed = on_lines(list_mutants(module), lines)
        print(f"{module}: {len(on_changed)} mutants on {len(lines)} changed lines")
        chosen += on_changed
    if not chosen:
        headline = "Nothing to check: no mutant on a changed line of the pure core."
        print(headline)
        report_to_github(headline, [])
        return PASSED
    run_sanity_check()
    every_test = expand_subset([p for patterns in PURE_CORE.values() for p in patterns], REPO_ROOT)
    scored = run_mutants(chosen, every_test, COVERAGE_DIR / "changed")
    print_scored(scored, chosen)
    survived = {_site(r) for r in scored["results"] if r["status"] == "survived"}
    survivors = [
        Survivor(m, min(n for n in changes[m.module] if m.first_line <= n <= m.last_line))
        for m in chosen
        if (module_path(m.module), m.number) in survived
    ]
    code = run_verdict(scored["summary"])
    headline = f"{len(chosen)} mutants on changed lines, {len(survivors)} survived."
    if code == UNTRUSTED:
        headline += " Some mutants were never scored, so this run cannot be trusted."
    report_to_github(headline, survivors)
    return code
```

In `parse_args`, before `--list`:

```python
    parser.add_argument(
        "--changed-since",
        metavar="REF",
        help="try only the mutants on lines changed since REF, for example origin/main",
    )
```

In `main`, after `modules = resolve_modules(args.modules)`:

```python
        if args.changed_since is not None:
            if args.tests or args.function:
                raise MutationRunError("--changed-since takes neither --tests nor --function")
            return run_changed(modules, args.changed_since)
```

Add a usage line to the module docstring:

```text
    uv run python scripts/mutation_run.py --changed-since origin/main  # only changed lines
```

- [ ] **Step 4: Run the tests, ruff and mypy**

As in Task 2, step 7, with both test files. Expected: all pass.

- [ ] **Step 5: Try it on real code**

Add the comment `# touched` at the end of line 745 of `src/songsheets/chordpro.py`. That line
holds `line < end`, whose mutant `<=` is a known survivor. Then run:

```bash
python3 "$HOME/.claude/hooks/run_lock.py" -- uv run python scripts/mutation_run.py --changed-since HEAD
```

Expected, after about 3 minutes: exit code 3 and
`SURVIVED src/songsheets/chordpro.py:745  line < end  ->  line <= end`. Take the comment out
again, and run the command once more. Expected: `Nothing to check`, exit code 0.

- [ ] **Step 6: Commit**

```bash
git add scripts/mutation_run.py tests/unit/test_mutation_changes.py tests/unit/test_mutation_run.py
git commit -m "feat: try only the mutants on changed lines"
```

---

### Task 4: The CI job and the README

Spec section 3 and decisions 4 and 5.

**Files:**

- Modify: `.github/workflows/ci.yml` (between the `test` and `secrets` jobs)
- Modify: `README.md` (*Mutation testing*)

**Interfaces:**

- Consumes: `--changed-since`, the exit codes, and `GITHUB_STEP_SUMMARY` handling from Task 3.

- [ ] **Step 1: Add the job**

```yaml
  mutation:
    # Tries small mistakes on the pure-core lines a pull request changed, and warns about each
    # one that no test notices (README, "Mutation testing"). It needs neither LibreOffice nor
    # Ghostscript: the pure core's tests start neither.
    if: github.event_name == 'pull_request'
    runs-on: windows-latest
    # Over twice the largest pull request so far (12 minutes).
    timeout-minutes: 30
    concurrency:
      group: mutation-${{ github.event.pull_request.number }}
      cancel-in-progress: true
    env:
      UV_LOCKED: "1"
      # Each mutant runs the selected tests; all of them take about 26 seconds here.
      GREMLINS_MUTANT_TIMEOUT_SECONDS: "120"
    steps:
      - uses: actions/checkout@v4
        with:
          # The pull request merged into main, and main itself (HEAD^1).
          fetch-depth: 2
      - uses: astral-sh/setup-uv@v4
        with:
          enable-cache: true
          version: "0.12.2"
          python-version: "3.12"
      - run: uv sync --locked
      - name: Try the mutants on the changed lines
        shell: pwsh
        # Exit code 3 is a survivor, which only warns for now. Every other code but 0 fails
        # the job: 2 is a run that cannot be trusted, and 1 a crash. `continue-on-error` would
        # hide those too.
        run: |
          uv run python scripts/mutation_run.py --changed-since 'HEAD^1'
          if ($LASTEXITCODE -eq 3) { exit 0 }
          exit $LASTEXITCODE
```

- [ ] **Step 2: Check the exit code step**

Run in PowerShell, once for each of 0, 1, 2 and 3 in place of `N`:

```powershell
powershell -NoProfile -Command "cmd /c exit N; if (`$LASTEXITCODE -eq 3) { exit 0 }; exit `$LASTEXITCODE"; $LASTEXITCODE
```

Expected: 0, 1, 2 and 0.

- [ ] **Step 3: Update the README**

In *Mutation testing*:

- The first sentence becomes: "Mutation testing runs on every pull request, on the changed
  lines, and by hand on whole modules. It is not in the gate."
- The `--function` bullet becomes: "`--function transpose` (repeatable, or `Class.method`) tries
  only the mutants in those functions."
- Add a bullet: "`--changed-since origin/main` tries only the mutants on lines changed since
  then, in one run, with every pure-core test file."
- Replace the sentence that starts "It exits 1 unless" with this table and sentence:

```markdown
| Exit code | Meaning |
|---|---|
| 0 | Every mutant was killed or pardoned, or there was nothing to check |
| 3 | At least one survived |
| 2 | The run cannot be trusted, or was refused |
| 1 | The script crashed |

A run with the default tests and no `--function`, in which every mutant was scored, writes its
```

- Replace the paragraph that starts "On Windows the script splits" with:

```markdown
The script passes the test names to pytest in a file, because they are too long for a Windows
command line. It runs every mutant with full pytest (`scripts/gremlins_full_pytest.py`), so
fixtures and parametrized tests really run, and it checks itself on a small known project
first.

**On a pull request**, the `mutation` job shows each survivor as a warning on its line. The job
stays green, so read its summary page before merging. For each survivor, write a test that
fails on the mistake, or pardon it with a reason. A mutant that makes a loop endless runs out
of time and fails the job: pardon it with `untestable`. A survivor blocks a merge only once the
conditions in decision 4 of the design are met; the summary page counts the first one.
```

- [ ] **Step 4: Check the files**

Run: `uv run pre-commit run check-yaml --files .github/workflows/ci.yml` and
`uv run pre-commit run markdownlint-cli2 --files README.md`.

Expected: both pass.

- [ ] **Step 5: Commit**

```bash
git add .github/workflows/ci.yml README.md
git commit -m "ci: try the mutants on the lines a pull request changes"
```

---

## After the last task

1. Run the full gate, then `/review-will`.
2. Ask the owner before you push and open the pull request. This pull request changes no
   pure-core module, so its own `mutation` job must say `Nothing to check` and pass.
3. **Trial pull request**, never merged, also with the owner's yes. Branch from this one:
   - Push 1: add a function with `return tempo > 200` to `chordpro.py`, with tests for 100 and
     300 only. Expected: a green job with a warning on that line, `tempo > 200  ->  tempo >= 200`,
     and one for each `boundary shift` (199 and 201).
   - Push 2: add tests for 200 and 201. Expected: no warning.
   - Push 3: add a tested loop, `while n > 0: n = n - 1`. Expected: the `-` to `+` mutant runs
     for 120 seconds, the job goes on to the others, and it fails with code 2.
   - Close the pull request and delete its branch. Record the three results in the spec.
4. In `~/.claude/development-methodology.md`, *Mutation testing* under *Python projects*: point
   the Windows advice to `@<file>` instead of chunks. That is a separate repository and commit.

The 103 old survivors and blocking are separate work (spec, *Order of work*, 5 and 6).

## What the trial run showed

Run on the development machine on 2026-12-23 with the code above:

| Run | Result | Time |
|---|---|---|
| `--changed-since HEAD`, nothing changed | `Nothing to check`, code 0 | 3 s |
| `--changed-since HEAD --function f` | Refused, code 2 | under 3 s |
| `songsheets.chords --function transpose` | 1 mutant, zapped, code 0 | 52 s |
| One line changed in each of `chords` and `chordpro` | 1 zapped, 1 pardoned, 1 survived with its warning, code 3 | 167 s |
| A test file that does not import | Stopped before the coverage run, code 2 | 26 s |
| All of `songsheets.chords`, without chunks | 108 mutants: 107 zapped, 1 pardoned; the record came out identical | about 5 minutes |

## Spec coverage

| Spec section | Task |
|---|---|
| 1 Choosing the mutants; one filter; the driver's own list | 2, 3 |
| 2 Test names in a file; the two added protections | 1, 2 |
| 3 The CI job; warnings; summary page | 3, 4 |
| 4 Exit codes | 2, 3, 4 |
| Decision 4: the count of clean records; the README | 3, 4 |
| Decision 5: 120 seconds in the job; the pardon | 4 |
| Testing: real code | 2 (step 8), 3 (step 5), "After the last task" |

## Plan-time departures from the spec

- The exit codes land together with the driver's own list, not before it. The old merge code
  would otherwise be changed first and deleted next.
- Tests are given as written-out models plus cases, as in the earlier plans here.
