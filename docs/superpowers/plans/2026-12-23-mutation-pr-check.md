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

**Status:** implemented 2026-12-26

**Staleness:** written against main at `26d6776`, and corrected on 2026-12-26 against main at
`f276c70` (after pull requests 15 and 16). Merge main into this branch before Task 1: the line
numbers and test files below are main's. If the code has moved since `f276c70`, run
`/review-plan` on this file before executing it.
Reviewed 2026-12-23 with /review-plan; fixes applied.

**Tried out:** the script code and the tests below were run in a scratch worktree on
2026-12-23 and 2026-12-24, task by task, with ruff and mypy strict. The results are under
*What the trial run showed*. The CI job was not run.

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
- Both test files use one shared fake of `run_mutants`, which lives in
  `tests/mutation_helpers.py` (Task 3), like the repository's other `tests/*_helpers.py` files.
  Do not write a second one.
- Run only the named test files:
  `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <files> -q -n 4 --testmon-noselect`.
  Another run may hold the lock for many minutes: start such a command in the background and
  wait for it. Wrap a mutation run in `run_lock.py` in the same way, run it in the background,
  and give it a limit of 2 to 3 times its normal time: put `timeout <seconds>` after the `--`.
  Afterward, check that no `uv` or `pytest` process of that run is left. The full gate runs
  once, at the end.
- Stage, then commit, in two separate calls. Then run `git log -1 --oneline` and check the
  subject. Use conventional commits with no attribution lines.
- In a new worktree, run `uv sync --locked` first.

## Files

| File | Change |
|---|---|
| `scripts/gremlins_full_pytest.py` | Test names in a file, an early stop, and the filter |
| `scripts/mutation_run.py` | Chunks go; the mutant list, the exit codes and `--changed-since` come |
| `tests/mutation_helpers.py` | New: the fake `run_mutants` that both test files use |
| `tests/unit/test_mutation_run.py` | Old chunk tests go; tests of the driver and the wrapper |
| `tests/unit/test_mutation_changes.py` | New: tests of the changed-lines run |
| `tests/unit/test_frozen_dataclasses.py` | Loads the driver by import, not by path |
| `.github/workflows/ci.yml` | New `mutation` job |
| `README.md` | *Mutation testing* |

---

### Task 1: Test names in a file, and an early stop

Spec section 2. The driver still splits into chunks after this task, and still works.

**Files:**

- Modify: `scripts/gremlins_full_pytest.py` (module docstring, imports, `names_in_a_file`,
  `_CorrectedPytestRuns.run`, `pytest_sessionfinish`)
- Test: `tests/unit/test_mutation_run.py`

**Interfaces:**

- Produces: `names_in_a_file(command: list[str]) -> tuple[list[str], Path | None]`; the hook
  `pytest_sessionfinish(session, exitstatus)`.

When the outer pytest fails, the hook turns the mutation plugin off and writes one line to
stderr. It does not raise: an exception would skip pytest's own failure summary, and the
author would see no test name. The driver then finds no report and says so (Task 3).

- [x] **Step 1: Write the failing tests**

In `tests/unit/test_mutation_run.py`, add `import tempfile` after `import sys`. Add the first
test below to the end of `TestCorrectedPytestRunsRun`, and the two classes after that class.
They use that file's `PRESCAN`, `MUTANT_RUN` and `full_pytest_plugin`.

Write the `\\u266f` lines from a shell, then check them with
`grep -n 'u266f' tests/unit/test_mutation_run.py`. The Edit and Write tools can turn the escape
into the real character. The grep must show two backslashes before `u266f`, in the docstring
and in the `names` list.

```python
    @pytest.mark.parametrize("command", [PRESCAN, MUTANT_RUN], ids=["pre-scan", "mutant run"])
    def test_the_test_names_reach_pytest_in_a_file_that_is_deleted_afterwards(
        self,
        monkeypatch: pytest.MonkeyPatch,
        full_pytest_plugin: ModuleType,
        tmp_path: Path,
        command: list[str],
    ) -> None:
        """When a command names tests, _CorrectedPytestRuns.run should pass them in a file.

        Function under test: :meth:`scripts.gremlins_full_pytest._CorrectedPytestRuns.run`

        The names hold a space and brackets. pytest gets `@<file>` in their place, and the file
        is in the temporary folder while the run goes on and gone after it, also when the run
        raises.
        """
        # Arrange
        monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
        names = ["t.py::test_a[G [Am] x]", "t.py::test_b[x]"]

        def fake_run(command: list[str], **kwargs: Any) -> None:
            files = [Path(part[1:]) for part in command if part.startswith("@")]
            assert files[0].parent == tmp_path
            assert files[0].read_text(encoding="utf-8").splitlines() == names
            assert not any("::" in part for part in command)
            assert command[-2:] == ["-q", "--no-testmon"]
            raise OSError("the run broke")

        monkeypatch.setattr(full_pytest_plugin.subprocess, "run", fake_run)
        # Act
        with pytest.raises(OSError, match="the run broke"):
            full_pytest_plugin._CorrectedPytestRuns().run([*command, *names, "-q"], timeout=30)
        # Assert
        assert list(tmp_path.iterdir()) == []
```

```python
class TestNamesInAFile:
    def test_the_names_go_into_one_file_that_the_command_names(
        self, monkeypatch: pytest.MonkeyPatch, full_pytest_plugin: ModuleType, tmp_path: Path
    ) -> None:
        """When a command names tests, names_in_a_file should put the names in one file.

        Function under test: :func:`scripts.gremlins_full_pytest.names_in_a_file`

        The names hold a space, brackets, the letters `\\u266f` as text, and the real character
        U+266F. The file is in the temporary folder, holds one name per line in UTF-8, and
        stands in the command where the first name stood.
        """
        # Arrange
        monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
        names = [
            "t.py::test_a[G [Am] x]",
            "t.py::test_b[\\u266f]",
            "t.py::test_c[" + chr(0x266F) + "]",
        ]
        # Act
        command, names_file = full_pytest_plugin.names_in_a_file([*PRESCAN, *names, "-q"])
        # Assert
        assert names_file is not None
        assert command == [*PRESCAN, f"@{names_file}", "-q"]
        assert names_file.read_text(encoding="utf-8").splitlines() == names
        assert list(tmp_path.iterdir()) == [names_file]

    def test_a_command_that_names_no_test_is_returned_as_it_is(
        self, monkeypatch: pytest.MonkeyPatch, full_pytest_plugin: ModuleType, tmp_path: Path
    ) -> None:
        """When a command names no test, names_in_a_file should return it and write no file.

        Function under test: :func:`scripts.gremlins_full_pytest.names_in_a_file`
        """
        # Arrange
        monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
        # Act
        command, names_file = full_pytest_plugin.names_in_a_file([*PRESCAN, "tests/unit", "-q"])
        # Assert
        assert (command, names_file) == ([*PRESCAN, "tests/unit", "-q"], None)
        assert list(tmp_path.iterdir()) == []

    @pytest.mark.parametrize(
        ("part", "moved"),
        [("addopts=-W error::UserWarning", False), ("addopts_test.py::test_x", True)],
        ids=["an addopts value", "a test file whose name starts with addopts"],
    )
    def test_only_an_addopts_value_stays_on_the_command_line(
        self, full_pytest_plugin: ModuleType, part: str, moved: bool
    ) -> None:
        """When a part holds `::`, names_in_a_file should keep it only if it is an addopts value.

        Function under test: :func:`scripts.gremlins_full_pytest.names_in_a_file`

        The plugin always writes `-o addopts=<value>`, and the value may hold `::`.
        """
        # Act
        command, names_file = full_pytest_plugin.names_in_a_file(["python", part, "-q"])
        # Assert
        try:
            assert (part not in command) is moved
            assert (names_file is not None) is moved
        finally:
            if names_file is not None:
                names_file.unlink()


class TestPytestSessionfinish:
    @pytest.mark.parametrize(
        "exitstatus",
        [1, 2, 3, 4, 5],
        ids=["failed", "interrupted", "internal-error", "usage-error", "no-tests"],
    )
    def test_a_run_whose_own_tests_did_not_pass_turns_the_plugin_off(
        self,
        monkeypatch: pytest.MonkeyPatch,
        full_pytest_plugin: ModuleType,
        capsys: pytest.CaptureFixture[str],
        exitstatus: int,
    ) -> None:
        """When the outer pytest did not pass, pytest_sessionfinish should turn mutation off.

        Function under test: :func:`scripts.gremlins_full_pytest.pytest_sessionfinish`

        It raises nothing, so pytest still prints its failure summary. It writes one line to
        stderr that names the exit status.
        """
        # Arrange
        session = SimpleNamespace(enabled=True)
        monkeypatch.setattr(full_pytest_plugin._plugin, "_get_session", lambda: session)
        # Act
        full_pytest_plugin.pytest_sessionfinish(None, exitstatus)
        # Assert
        assert session.enabled is False
        error = capsys.readouterr().err
        assert error.count("\n") == 1
        assert f"pytest exited {exitstatus} with no mutant active" in error

    @pytest.mark.parametrize(
        ("enabled", "exitstatus"),
        [(True, 0), (False, 1), (None, 1)],
        ids=["passed", "already off", "no session"],
    )
    def test_a_run_that_passed_or_is_not_mutating_is_left_alone(
        self,
        monkeypatch: pytest.MonkeyPatch,
        full_pytest_plugin: ModuleType,
        capsys: pytest.CaptureFixture[str],
        enabled: bool | None,
        exitstatus: int,
    ) -> None:
        """When nothing needs stopping, pytest_sessionfinish should change nothing.

        Function under test: :func:`scripts.gremlins_full_pytest.pytest_sessionfinish`

        The cases are exit status 0, a session that is off, and no session at all.
        """
        # Arrange
        session = None if enabled is None else SimpleNamespace(enabled=enabled)
        monkeypatch.setattr(full_pytest_plugin._plugin, "_get_session", lambda: session)
        # Act
        full_pytest_plugin.pytest_sessionfinish(None, exitstatus)
        # Assert
        assert session is None or session.enabled is enabled
        assert capsys.readouterr().err == ""

    def test_the_hook_runs_before_the_plugins_own_hook(
        self, full_pytest_plugin: ModuleType
    ) -> None:
        """When pytest calls the session-finish hooks, this one should run before the plugin's.

        Function under test: :func:`scripts.gremlins_full_pytest.pytest_sessionfinish`

        pytest-gremlins' own hook has `trylast=True` and starts the coverage run. pluggy calls
        the last hook of its list first, so this hook must come after the plugin's in the list.
        A hook that ran later would stop nothing.
        """
        # Arrange
        import pytest_gremlins.plugin as gremlins

        manager = pytest.PytestPluginManager()
        manager.register(gremlins, "gremlins")
        manager.register(full_pytest_plugin, "full")
        # Act
        hooks = manager.hook.pytest_sessionfinish.get_hookimpls()
        # Assert
        owners = [hook.plugin for hook in hooks]
        assert owners.index(full_pytest_plugin) > owners.index(gremlins)
```

The cases in these classes are:

- `names_in_a_file` puts the names, in order, in one UTF-8 file in the temporary folder, and
  names it where the first name stood. A command with no name comes back unchanged, and no file
  is written.
- An `addopts=...` part that holds `::` stays on the command line. A test file whose name starts
  with `addopts` (`addopts_test.py::test_x`) moves to the file.
- The temporary file is gone after the run, also when the run raises.
- Exit statuses 1 to 5 each turn mutation off and write one line to stderr. Exit status 0, a
  session that is already off, and no session change nothing.
- The hook runs before the plugin's own hook, which has `trylast=True`. A hook that came later
  would stop nothing, and every other test would still pass.

- [x] **Step 2: Run them to see them fail**

Run:

```bash
python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_mutation_run.py -q -n 4 --testmon-noselect
```

Expected: the new tests fail; `names_in_a_file` and `pytest_sessionfinish` do not exist.

- [x] **Step 3: Write the code**

In `scripts/gremlins_full_pytest.py`, add `import sys` and `import tempfile` after
`import subprocess`. Before `def _seconds_from_env`:

```python
def names_in_a_file(command: list[str]) -> tuple[list[str], Path | None]:
    """Move the test names of a pytest command into a file, and name it as `@<file>`.

    Windows allows about 32,000 characters on a command line, and the names of one module's
    tests can take over 200,000. pytest reads one argument per line from the file. Return the
    new command and the file, or the command unchanged and None if it names no test.
    """
    named = [
        i for i, part in enumerate(command) if "::" in part and not part.startswith("addopts=")
    ]
    if not named:
        return command, None
    with tempfile.NamedTemporaryFile(
        "w", prefix="gremlin_tests_", suffix=".txt", delete=False, encoding="utf-8", newline="\n"
    ) as names:
        names.write("".join(f"{command[i]}\n" for i in named))
    skip = set(named)
    rest = [part for i, part in enumerate(command) if i not in skip]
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

    pytest-gremlins' own hook runs last (`trylast`) and ignores the exit status, so a broken
    test file would otherwise show up only after every mutant had been tried. This hook runs
    before it and turns the plugin off, so it returns at once. It does not raise: an
    exception here would skip pytest's own failure summary.
    """
    gremlin_session = _plugin._get_session()
    if gremlin_session is not None and gremlin_session.enabled and exitstatus != 0:
        gremlin_session.enabled = False
        print(
            f"gremlins_full_pytest: pytest exited {int(exitstatus)} with no mutant active, "
            "so nothing was mutated",
            file=sys.stderr,
        )
```

- [x] **Step 4: Update the module docstring**

In the module docstring of `scripts/gremlins_full_pytest.py`, add two bullets before the one that
starts "A mutant that stops the tests loading":

```text
- The test names go to pytest in a file (`@<file>`), because the names of one module's tests
  can be longer than a Windows command line.
- If the outer pytest fails (a test fails, or a file cannot be collected), the run stops
  before the coverage pre-scan: `pytest_sessionfinish` turns the plugin off, so the failure
  shows in pytest's own summary and no mutant is tried.
```

- [x] **Step 5: Run the tests, ruff and mypy**

Run the command of step 2. Then run `uv run ruff check .`, `uv run ruff format --check .` and
`uv run mypy`.

Expected: all pass, old tests included.

- [x] **Step 6: Commit**

```bash
git add scripts/gremlins_full_pytest.py tests/unit/test_mutation_run.py
```

```bash
git commit -m "feat: pass mutation test names to pytest in a file"
```

```bash
git log -1 --oneline
```

Check that the subject is the one above.

> **As built (`60e5cd4`):** matches plan.

---

### Task 2: Drop the mutants that were not chosen

Spec section 1 (*One filter*). The wrapper reads a file in which the driver lists the mutants to
try. The driver does not write that file until Task 3, so this task changes nothing in a run.

**Files:**

- Modify: `scripts/gremlins_full_pytest.py`
- Test: `tests/unit/test_mutation_run.py`

**Interfaces:**

- Consumes: Task 1.
- Produces, in the wrapper: `CHOSEN_FILE_VARIABLE = "GREMLINS_CHOSEN_FILE"` and
  `keep_chosen(gremlin_session, rootdir: Path) -> None`.

- [x] **Step 1: Write the failing tests**

Add `class TestKeepChosen` before `class TestUnscoredMarker`, and the order test at the end of
`TestSerialSubprocessOnly`. Replace `_fake_control_runs` with the version below: it can also
record each control run in a list of events.

```python
def _fake_control_runs(
    monkeypatch: pytest.MonkeyPatch,
    plugin: ModuleType,
    outcomes: list[tuple[str, str]],
    events: list[str] | None = None,
) -> list[tuple[str, list[str]]]:
    """Give the control runs these (status, error output) pairs; return the runs asked for.

    Each control run also adds `control` to `events`, if that list is given.
    """
    calls: list[tuple[str, list[str]]] = []
    remaining = iter(outcomes)

    def fake_test_gremlin(gremlin: _Gremlin, command: list[str], *_: Any) -> SimpleNamespace:
        calls.append((gremlin.gremlin_id, command))
        if events is not None:
            events.append("control")
        status, error_output = next(remaining)
        return SimpleNamespace(status=SimpleNamespace(value=status), error_output=error_output)

    monkeypatch.setattr(plugin._plugin, "_get_rootdir", lambda _: REPO_ROOT)
    monkeypatch.setattr(plugin._plugin, "_build_test_command", lambda *_: ["pytest"])
    monkeypatch.setattr(plugin._plugin, "_test_gremlin", fake_test_gremlin)
    monkeypatch.setattr(plugin, "_original_dispatch", lambda *_: ["result"])
    return calls
```

```python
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

    def test_the_variable_is_the_one_the_driver_sets(self, full_pytest_plugin: ModuleType) -> None:
        """When the driver starts a run, it should name the file by the variable keep_chosen reads.

        Function under test: :func:`scripts.gremlins_full_pytest.keep_chosen`

        The driver spells the name out in `run_mutants`. If one side is renamed, the wrapper
        would keep every mutant and the driver would refuse the report only after the run.
        """
        # Act & Assert
        assert full_pytest_plugin.CHOSEN_FILE_VARIABLE == "GREMLINS_CHOSEN_FILE"

    def test_without_the_variable_every_mutant_stays(
        self, monkeypatch: pytest.MonkeyPatch, full_pytest_plugin: ModuleType
    ) -> None:
        """When no file is named, keep_chosen should change nothing.

        Function under test: :func:`scripts.gremlins_full_pytest.keep_chosen`
        """
        # Arrange
        monkeypatch.delenv(full_pytest_plugin.CHOSEN_FILE_VARIABLE, raising=False)
        gremlins = [SimpleNamespace(gremlin_id="a_0000_g001", file_path=str(REPO_ROOT / "a.py"))]
        session = SimpleNamespace(gremlins=gremlins)
        # Act
        full_pytest_plugin.keep_chosen(session, REPO_ROOT)
        # Assert
        assert session.gremlins == gremlins

    def test_a_list_that_matches_no_mutant_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, full_pytest_plugin: ModuleType, tmp_path: Path
    ) -> None:
        """When no listed mutant exists, keep_chosen should raise UnsupportedRunError.

        Function under test: :func:`scripts.gremlins_full_pytest.keep_chosen`

        The list names mutant 7 of a file that has only a mutant 1.
        """
        # Arrange
        listed = tmp_path / "chosen.json"
        listed.write_text(json.dumps({"src/a.py": [7]}), encoding="utf-8")
        monkeypatch.setenv(full_pytest_plugin.CHOSEN_FILE_VARIABLE, str(listed))
        gremlin = SimpleNamespace(gremlin_id="a_0000_g001", file_path=str(REPO_ROOT / "src/a.py"))
        gremlins = [gremlin]
        session = SimpleNamespace(gremlins=gremlins)
        # Act & Assert
        with pytest.raises(full_pytest_plugin.UnsupportedRunError, match="none of the mutants"):
            full_pytest_plugin.keep_chosen(session, REPO_ROOT)
```

```python
    def test_the_chosen_mutants_are_picked_before_the_first_control_run(
        self, monkeypatch: pytest.MonkeyPatch, full_pytest_plugin: ModuleType
    ) -> None:
        """When a run starts, _serial_subprocess_only should call keep_chosen first.

        Function under test: :func:`scripts.gremlins_full_pytest._serial_subprocess_only`

        The control runs are built from the first mutant that is left, and they must run
        against the chosen ones. Both calls add to one list, which must start with `keep`.
        """
        # Arrange
        events: list[str] = []
        _fake_control_runs(
            monkeypatch, full_pytest_plugin, [("survived", ""), ("survived", "")], events
        )
        monkeypatch.setattr(full_pytest_plugin, "keep_chosen", lambda *_: events.append("keep"))
        # Act
        full_pytest_plugin._serial_subprocess_only(*_run_mode())
        # Assert
        assert events == ["keep", "control", "control"]
```

The driver spells the variable name out in `run_mutants` (Task 3). The assertion on
`CHOSEN_FILE_VARIABLE` is what ties the two sides together.

- [x] **Step 2: Run them to see them fail**

Run:

```bash
python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_mutation_run.py -q -n 4 --testmon-noselect
```

Expected: the new tests fail on missing names.

- [x] **Step 3: Write the code**

In `scripts/gremlins_full_pytest.py`, add `import json` after `import dataclasses`. Before
`pytest_sessionfinish`:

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

In `_serial_subprocess_only`, after `rootdir = ...` and before the first control run, add
`keep_chosen(gremlin_session, rootdir)`:

```python
    rootdir = _plugin._get_rootdir(session.config)
    keep_chosen(gremlin_session, rootdir)
```

The wrapper has no chunks after Task 3, so reword every hit of
`grep -n -i chunk scripts/gremlins_full_pytest.py` (seven today) with "run": "the chunk's tests"
becomes "the run's tests", "this chunk" becomes "this run", and so on. The grep must find none.

- [x] **Step 4: Run the tests, ruff and mypy**

Run:

```bash
python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_mutation_run.py -q -n 4 --testmon-noselect
```

Then run `uv run ruff check .`, `uv run ruff format --check .` and `uv run mypy`.

Expected: all pass.

- [x] **Step 5: Commit**

```bash
git add scripts/gremlins_full_pytest.py tests/unit/test_mutation_run.py
```

```bash
git commit -m "feat: let the driver choose which mutants a run tries"
```

```bash
git log -1 --oneline
```

Check that the subject is the one above.

> **As built (`fa3908c`):** matches plan.

---

### Task 3: One run per module, from the driver's own list of mutants

Spec sections 1 (*The driver's own list*), 2 and 4. The parts depend on each other, so they
land together: without chunks there is no merge, and the exit codes and the report check
replace the merge.

**Files:**

- Modify: `scripts/mutation_run.py`
- Modify: `tests/unit/test_frozen_dataclasses.py` (`_pure_core_modules`, imports, constants)
- Create: `tests/mutation_helpers.py`
- Test: `tests/unit/test_mutation_run.py`

**Interfaces:**

- Consumes: Tasks 1 and 2.
- Produces, in the driver:
  - `PASSED, UNTRUSTED, SURVIVORS = 0, 2, 3`
  - `Mutant(module: str, number: int, first_line: int, last_line: int, before: str, after: str)`
  - `list_mutants(module: str) -> list[Mutant]`
  - `on_lines(mutants: Iterable[Mutant], lines: set[int]) -> list[Mutant]`
  - `read_report(path: Path, returncode: int) -> dict`
  - `score_report(report, chosen: Sequence[Mutant]) -> dict` with `summary` and `results`
  - `run_mutants(chosen: Sequence[Mutant], tests: Sequence[str], out_dir: Path) -> dict`; it
    gives the wrapper the file named by the environment variable `GREMLINS_CHOSEN_FILE`, the
    value of `CHOSEN_FILE_VARIABLE` (Task 2)
  - `print_scored(scored, chosen) -> None`, `_site(result) -> tuple[str, int]`
  - `run_verdict(summary) -> int`, `worst(codes: Iterable[int]) -> int`
- Produces, in `tests/mutation_helpers.py`: `fake_run_mutants(monkeypatch, statuses=None, *,
  by_module=None) -> list[list[Mutant]]`.

- [x] **Step 1: Load the driver by import in the tests**

`_driver()` loads the script by path and does not register it in `sys.modules`. A dataclass in
such a module fails to load (`'NoneType' object has no attribute '__dict__'`). In
`tests/unit/test_mutation_run.py`, delete `_driver()` and `DRIVER_PATH`. Keep
`import importlib.util` (the fixture uses it, and it also binds `importlib`). Add no import. Write:

```python
driver: ModuleType = importlib.import_module("mutation_run")
```

`pythonpath` in `pyproject.toml` already holds `scripts`.

`tests/unit/test_frozen_dataclasses.py` loads the driver by path too, while its tests are
collected. If it is left as it is, step 5 breaks every test in it. The file is also on the test
list of eight modules, so every changed-lines run with a mutant to try would end with code 2.
Replace `_pure_core_modules` with the version below. Then delete `REPO_ROOT`, `DRIVER_PATH`,
`import importlib.util` and `from pathlib import Path`, which nothing else there uses. Keep
`import importlib`.

```python
def _pure_core_modules() -> tuple[str, ...]:
    """Return the module names the mutation driver calls the pure core."""
    driver = importlib.import_module("mutation_run")
    return tuple(driver.PURE_CORE)
```

Run both test files with the command of step 4: all still pass.

- [x] **Step 2: Delete and change the old tests**

| Old test class | What happens to it |
|---|---|
| `TestChunkNodeIds`, `TestParseCollected` | Delete, and `COLLECT_OUTPUT` with them |
| `TestKeepLines` | Delete; `TestListMutants` and `TestOnLines` take its place |
| `TestReadChunkReport` | Replace with `TestReadReport` below |
| `TestRunChunk` | Replace with `TestRunMutants` below; keep `_no_report_written`, which `TestRunSanityCheck` uses |
| `TestRunSanityCheck` | The first test matches `sanity check: .*did not finish` |
| `TestMergeReports` | Replace with `TestScoreReport`; see step 3 |
| `TestRunVerdict` | Replace with the one below, in the same place, after `_unscored`: its decorator calls it |
| `TestMain` | Refusals and a failed self-check return 2; replace the exit-code test with the one below |
| `_fake_module_run`, `TestRunTarget` | Replace with the ones below; see the notes after them |

- [x] **Step 3: Write the new failing tests**

First the shared fake, in a new file. Both test files use it. It scores each chosen mutant by
the code it ends up with (`after`), or by its module, and it sends the result through
`score_report`, as a real run does.

```python
"""Helpers for the mutation tests: a stand-in for `run_mutants` that scores by rule."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

import mutation_run as driver

__all__ = ["fake_run_mutants"]


def fake_run_mutants(
    monkeypatch: pytest.MonkeyPatch,
    statuses: Mapping[str, str] | None = None,
    *,
    by_module: Mapping[str, str] | None = None,
) -> list[list[driver.Mutant]]:
    """Replace `run_mutants` with a stand-in that scores each chosen mutant by rule.

    A mutant's status is `statuses[its code after the change]`, else `by_module[its module]`,
    else `zapped`. `unscored` is given as the plugin gives it: an `error` whose output starts
    with `UNSCORED_MARKER`. The stand-in's report goes through `score_report`, as a real
    run's does. Return the list that collects the `chosen` argument of every call.
    """
    runs: list[list[driver.Mutant]] = []

    def run(chosen: Sequence[driver.Mutant], tests: Sequence[str], out_dir: Path) -> dict[str, Any]:
        runs.append(list(chosen))
        results: list[dict[str, Any]] = []
        for mutant in chosen:
            status = (statuses or {}).get(mutant.after) or (by_module or {}).get(
                mutant.module, "zapped"
            )
            result = {
                "gremlin_id": f"{mutant.module.rsplit('.', 1)[-1]}_b714_g{mutant.number:03d}",
                "file_path": str(driver.REPO_ROOT / driver.module_path(mutant.module)),
                "line_number": mutant.first_line,
                "operator": "comparison",
                "description": "== to !=",
                "status": "error" if status == "unscored" else status,
            }
            if status == "unscored":
                result["error_output"] = f"{driver.UNSCORED_MARKER} a test skipped"
            results.append(result)
        return driver.score_report({"results": results}, chosen)

    monkeypatch.setattr(driver, "run_mutants", run)
    return runs
```

In `tests/unit/test_mutation_run.py`, add the import
`from tests.mutation_helpers import fake_run_mutants` in its own block after `import pytest`.
Next to `_result`, add:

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

The classes. `TestScoreReport` replaces `TestMergeReports`; the case that all mutants of a
module landed in one bucket keeps its old name.

```python
    def test_an_outer_mutant_shows_plain_code_and_spans_its_lines(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """When a mutant holds an inner one, list_mutants should show its code without switches.

        Function under test: :func:`scripts.mutation_run.list_mutants`

        pytest-gremlins puts a switch in place of each inner mutant, inside the outer one.
        """
        # Arrange
        _repository_with_chords(monkeypatch, tmp_path, "ok = (a < 1\n      and not b)\n")
        # Act
        mutants = driver.list_mutants("songsheets.chords")
        # Assert
        outer = mutants[-1]
        assert (outer.before, outer.after) == ("a < 1 and (not b)", "a < 1 or not b")
        assert (outer.first_line, outer.last_line) == (1, 2)
        assert [m.number for m in mutants] == list(range(1, len(mutants) + 1))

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
```

```python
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
```

```python
class TestPrintScored:
    def test_each_survivor_and_error_is_shown_with_its_code(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a run is scored, print_scored should show the counts and each mutant not resolved.

        Function under test: :func:`scripts.mutation_run.print_scored`

        The run has one zapped, one survived and one error mutant. Each line holds the status,
        the file and line, the code before and the code after, with two spaces round the arrow.
        The zapped mutant has no line.
        """
        # Arrange
        chosen = [_mutant(1, 4, 4), _mutant(2, 5, 5), _mutant(3, 6, 6)]
        results = [
            {**_result("", "zapped"), "line_number": 4},
            {**_result("", "survived"), "line_number": 5},
            {**_result("", "error"), "line_number": 6},
        ]
        scored = driver.score_report(_report(*results), chosen)
        # Act
        driver.print_scored(scored, chosen)
        # Assert
        assert capsys.readouterr().out.splitlines() == [
            "  3 mutants: 1 zapped, 0 unscored, 1 survived, 1 error, 0 timeout, 0 pardoned",
            "    SURVIVED src/songsheets/chords.py:5  a < b  ->  a <= b",
            "    ERROR src/songsheets/chords.py:6  a < b  ->  a <= b",
        ]

    def test_an_unscored_mutant_comes_with_a_note(self, capsys: pytest.CaptureFixture[str]) -> None:
        """When a mutant is unscored, print_scored should say why it is not a survivor.

        Function under test: :func:`scripts.mutation_run.print_scored`
        """
        # Arrange
        chosen = [_mutant(1)]
        scored = driver.score_report(_report(_unscored("")), chosen)
        # Act
        driver.print_scored(scored, chosen)
        # Assert
        output = capsys.readouterr().out
        assert "unscored: no test failed, but one that ran against the mutant skipped" in output
        assert "    UNSCORED src/songsheets/chords.py:1  a < b  ->  a <= b" in output
```

```python
    def test_a_run_never_reads_an_earlier_report(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """When a run dies, run_mutants should not read the report an earlier run left.

        Function under test: :func:`scripts.mutation_run.run_mutants`

        It also checks what the run is given: the listed mutants, and UTF-8 mode.

        A stale report with a zapped result sits at the fixed report path, and every subprocess
        exits 0 without writing anything; the error says the run did not finish.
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

```python
    def test_the_sanity_project_holds_a_non_english_character_that_a_test_compares(self) -> None:
        """When the sanity project is built, SANITY_FILES should hold a character that needs UTF-8.

        Function under test: :func:`scripts.mutation_run.SANITY_FILES`

        The last line of `target.py` is `ACCENT = "` and the character U+00E9 and a quote. The
        test file imports `ACCENT` and compares it with `chr(0xE9)`. A run in the platform's own
        encoding then fails the self-check instead of passing it.
        """
        # Arrange
        lines = driver.SANITY_FILES["target.py"].splitlines()
        # Act & Assert
        assert lines[-1] == f'ACCENT = "{chr(0xE9)}"'
        assert "import ACCENT," in driver.SANITY_FILES["test_target.py"]
        assert "assert ACCENT == chr(0xE9)" in driver.SANITY_FILES["test_target.py"]
```

```python
class TestRunEnv:
    def test_every_run_gets_utf8_mode_and_the_scripts_folder(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the driver starts pytest, _run_env should set UTF-8 mode and keep PYTHONPATH.

        Function under test: :func:`scripts.mutation_run._run_env`

        pytest-gremlins reads source files with the platform's own encoding unless Python runs
        in UTF-8 mode. An existing `PYTHONPATH` stays after the scripts folder.
        """
        # Arrange
        monkeypatch.setenv("PYTHONPATH", "elsewhere")
        # Act
        environment = driver._run_env()
        # Assert
        assert environment["PYTHONUTF8"] == "1"
        assert environment["PYTHONPATH"] == f"{driver.SCRIPTS_DIR}{os.pathsep}elsewhere"
```

For `TestRunTarget`, add a source that has mutants of two kinds, next to `FUNCTIONS_SOURCE`
(which `TestFunctionLines` uses, so do not change it). `_repository_with_chords` takes the
source as a third argument, with `FUNCTIONS_SOURCE` as its default. Replace `_fake_module_run`:

```python
RUN_SOURCE = """def first(a):
    return a < 1


def last(a):
    return a > 5
"""


def _repository_with_chords(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, source: str = FUNCTIONS_SOURCE
) -> None:
    """Make `tmp_path` the repository, its chords module holding `source`."""
    path = tmp_path / "src" / "songsheets" / "chords.py"
    path.parent.mkdir(parents=True)
    path.write_text(source, encoding="utf-8")
    monkeypatch.setattr(driver, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(driver, "EVIDENCE_DIR", tmp_path / "evidence")


def _fake_module_run(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    statuses: dict[str, str] | None = None,
    *,
    by_module: dict[str, str] | None = None,
    source: str = RUN_SOURCE,
) -> list[list[Any]]:
    """Make `tmp_path` the repository, its chords module holding `source`, and fake the run.

    The run scores each mutant by `statuses` and `by_module` (see `fake_run_mutants`), and
    returns the list of the mutants it was asked for.
    """
    _repository_with_chords(monkeypatch, tmp_path, source)
    monkeypatch.setattr(driver, "COVERAGE_DIR", tmp_path / "coverage")
    return fake_run_mutants(monkeypatch, statuses, by_module=by_module)
```

```python
    def test_a_whole_module_run_records_its_survivors(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """When a whole module is run with record set, run_target should write its record.

        Function under test: :func:`scripts.mutation_run.run_target`

        Ten mutants, one of them `a > 5` made `a >= 5` (number 6) that survives: the exit code is
        3 and `songsheets.chords.json` lists only the survivor.
        """
        # Arrange
        _fake_module_run(monkeypatch, tmp_path, {"a >= 5": "survived"})
        # Act
        code = driver.run_target("songsheets.chords", [], [], record=True)
        # Assert
        assert code == driver.SURVIVORS
        record = json.loads((tmp_path / "evidence" / "songsheets.chords.json").read_text("utf-8"))
        assert record["summary"]["total"] == 10
        assert [m["gremlin_id"] for m in record["not_zapped"]] == ["chords_g006"]

    @pytest.mark.parametrize("functions", [[], ["quiet"]], ids=["module", "function"])
    def test_a_module_or_function_with_no_mutants_is_untrusted(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        functions: list[str],
    ) -> None:
        """When nothing can be mutated, run_target should fail, not pass.

        Function under test: :func:`scripts.mutation_run.run_target`

        The source has no `return` and no comparison, so it has no mutant. The exit code is 2,
        stderr says that there is no mutant, and no record is written.
        """
        # Arrange
        runs = _fake_module_run(monkeypatch, tmp_path, source="def quiet():\n    pass\n")
        # Act
        code = driver.run_target("songsheets.chords", [], functions, record=True)
        # Assert
        assert code == driver.UNTRUSTED
        assert "songsheets.chords: no mutants in the module" in capsys.readouterr().err
        assert runs == []
        assert not (tmp_path / "evidence").exists()

    def test_a_run_failure_is_reported_and_exits_2(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When the run raises MutationRunError, run_target should report it and return 2.

        Function under test: :func:`scripts.mutation_run.run_target`

        run_mutants raises; stderr names the module and the reason.
        """

        # Arrange
        def failing_run(*_: Any) -> dict[str, Any]:
            raise driver.MutationRunError("the report is missing")

        _fake_module_run(monkeypatch, tmp_path)
        monkeypatch.setattr(driver, "run_mutants", failing_run)
        # Act
        code = driver.run_target("songsheets.chords", [], [], record=True)
        # Assert
        assert code == driver.UNTRUSTED
        assert "songsheets.chords: the report is missing" in capsys.readouterr().err
```

`RUN_SOURCE` has 10 mutants: 1 to 5 on `first` and 6 to 10 on `last`. The survivor is the one that
makes `a > 5` into `a >= 5`, number 6, so the record lists `chords_g006`. `FUNCTIONS_SOURCE` has 5
mutants, all of the form `return` and no comparison, so it cannot tell mutants apart by their code.
For the source with no mutant, use `def quiet():\n    pass\n`.

```python
    @pytest.mark.parametrize(
        ("codes", "expected", "words"),
        [
            ({"songsheets.chords": 0}, 0, []),
            ({"songsheets.chords": 3}, 3, ["SURVIVORS: songsheets.chords"]),
            ({"songsheets.chords": 2}, 2, ["UNTRUSTED: songsheets.chords"]),
            (
                {"songsheets.chords": 3, "songsheets.chordpro": 2},
                2,
                ["SURVIVORS: songsheets.chords", "UNTRUSTED: songsheets.chordpro"],
            ),
        ],
        ids=["passed", "survivor", "untrusted", "survivor and untrusted"],
    )
    def test_the_exit_code_is_the_worst_of_the_modules(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        codes: dict[str, int],
        expected: int,
        words: list[str],
    ) -> None:
        """When modules end with different codes, main should return the worst one.

        Function under test: :func:`scripts.mutation_run.main`

        With the sanity check and module runs stubbed, main returns the worst code, and
        stderr names each module that did not pass with `SURVIVORS:` or `UNTRUSTED:`.
        """
        # Arrange
        monkeypatch.setattr(driver, "run_sanity_check", lambda: None)
        monkeypatch.setattr(driver, "run_target", lambda m, *a, **k: codes[m])
        # Act
        code = driver.main(list(codes))
        # Assert
        assert code == expected
        assert capsys.readouterr().err.splitlines() == words
```

More cases, one test each (all of them were written and run in the scratch copy):

- `TestListMutants`: `a < b < 3` gives `a <= b < 3` and `a < b <= 3` among the `after` texts; a
  file that is not valid Python raises `MutationRunError` that names the file.
- `TestScoreReport`: a mutant that is in the report twice is refused; an unknown status is
  refused; an `error` whose output starts with `UNSCORED_MARKER` counts as `unscored`, and
  `run_verdict` of it is `UNTRUSTED`; an ordinary error stays an `error`; one mutant of each
  status gives a total of 6 with 4 unresolved. Use `_unscored` for the skipped one.
- `TestReadReport`: no report gives `did not finish` and `no mutant active`; a written report with
  exit code 0 is read back; a report beside exit code 1 is refused with `fails without any
  mutation`. The second branch stays, because a report next to a failing exit must stay refused.
- `TestOnLines`: a mutant on lines 2 to 4 is kept for `{4}` and dropped for `{5}` and for `set()`.
- `TestWorst`: `[0, 3]` gives 3, `[3, 2]` and `[2, 3, 0]` give 2, and `[]` gives 0.
- `TestRunMutants`: a finished run returns the scored report, names the module's file as the
  only target, ends with the test file and `-q`, and keeps a copy as `scored.json`.
- `TestRunTarget`: a run that is partial (`record=False`, or `functions=["first"]`) writes no
  record and returns 0; with `functions=["first"]` only mutants 1 to 5 reach `run_mutants`; a
  module whose mutants are all `error`, `timeout` or `unscored` returns 2 and writes no record.
- `TestMain`: `--tests` or `--function` with two modules returns 2 and says `exactly one module`;
  `--list` returns 0; a failed self-check returns 2 and starts no module. The old test about
  `record` stays as it is.
- `TestRunSanityCheck`, `TestPytestPrefix` and `TestCheckSanityReport` stay as they are, except for
  the words `chunk` and `did not run`.

Then run `grep -n -i chunk scripts/*.py tests/unit/test_mutation_run.py` and reword each hit. The
wrapper was done in Task 2. Four hits are left in the test file today: the module docstring,
`TestPytestPrefix`, and the docstrings of `TestCommandWithEverySelectedTest` and
`TestSerialSubprocessOnly`.

- [x] **Step 4: Run them to see them fail**

Run:

```bash
python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_mutation_run.py tests/unit/test_frozen_dataclasses.py -q -n 4 --testmon-noselect
```

Expected: the new tests fail on missing names, and `test_frozen_dataclasses.py` passes.

- [x] **Step 5: The driver**

Delete `CHAR_BUDGET`, `COLLECTED_RE`, `keep_lines`, `_is_node_id`, `parse_collected`,
`collect_node_ids`, `chunk_node_ids`, `read_chunk_report`, `run_chunk`, `_mutant_sites`,
`check_chunks_agree`, `merge_reports` and the old `run_verdict`.

Imports: the block at the top becomes the one below. The `transform_source` import goes in its
own block after the standard-library imports.

```python
import argparse
import ast
import copy
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pytest_gremlins.instrumentation.transformer import transform_source
```

Replace lines 167 to 175 (the comment above `STATUS_RANK`, and the dict) with:

```python
#: pytest-gremlins' full status vocabulary (GremlinResultStatus in its reporting/results.py),
#: plus `unscored` (see `UNSCORED_MARKER`).
STATUSES = ("zapped", "unscored", "survived", "error", "timeout", "pardoned")

#: Exit codes. Python itself exits with 1 when a script crashes, so 1 never means a survivor.
PASSED, UNTRUSTED, SURVIVORS = 0, 2, 3

#: scripts/gremlins_full_pytest.py reports a passing mutant run that skipped tests as an
#: `error` whose output starts with this, because a skipped test cannot kill a mutant. It
#: must match that module's UNSCORED_MARKER.
UNSCORED_MARKER = "UNSCORED:"

# The only two outcomes that do not fail the run. `pardoned` is an inline
# `# gremlin: pardon[equivalent] why` in the source - a deliberate, reviewable triage decision.
# `error` and `timeout` are not passes: they mean the mutant was never scored.
RESOLVED = frozenset({"zapped", "pardoned"})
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
    """Every mutant of `module`, made by the function pytest-gremlins' own run uses.

    It uses the default operators. If the repository ever sets `operators` in the gremlins
    settings, the plugin's run makes other mutants, and `score_report` refuses its report.
    """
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

The self-check gains a non-English character, so a run in the wrong encoding is refused. It is a
line at the end of `target.py` and a test in `test_target.py`. Write the `\u00e9` escape from
a shell, and check the result with `grep -n 'ACCENT' scripts/mutation_run.py`. The Edit and Write
tools can turn it into the real character, which would still work but is harder to see. The
dict becomes:

```python
SANITY_FILES = {
    "target.py": (
        "def is_big(n):\n    return n > 10\n\n\n"
        "def always_true(n):\n    return True\n\n\n"
        "def double(n):\n    return n * 2\n\n\n"
        "LOCATION = __file__\n"
        'SUFFIX = "a" + "b"\n'
        'ACCENT = "\u00e9"\n'
    ),
    "test_target.py": (
        "import pytest\n"
        "from target import ACCENT, always_true, double, is_big\n\n\n"
        "@pytest.fixture\ndef value():\n    return 11\n\n\n"
        "def test_big(value):\n    assert is_big(value)\n\n\n"
        "def test_true(value):\n    assert always_true(value)\n\n\n"
        "def test_accent():\n    assert ACCENT == chr(0xE9)\n\n\n"
        '@pytest.mark.skip(reason="sanity: a skipped test must not score a mutant")\n'
        "def test_double():\n    assert double(2) == 4\n"
    ),
}
```

Replace `_run_env` with the following, and put the rest of this block after it, before
`_PATH_HASH_RE`. In `run_sanity_check`, call `read_report` in place of `read_chunk_report`, and
say `run_mutants` in place of `run_chunk` in its docstring.

```python
def _run_env() -> dict[str, str]:
    """The environment of every pytest the driver starts: the scripts folder and UTF-8 mode."""
    existing = os.environ.get("PYTHONPATH")
    path = str(SCRIPTS_DIR) if not existing else f"{SCRIPTS_DIR}{os.pathsep}{existing}"
    return {**os.environ, "PYTHONPATH": path, "PYTHONUTF8": "1"}


def read_report(path: Path, returncode: int) -> dict[str, Any]:
    """A run's report, refused unless the run finished and its tests passed unmutated.

    A run that wrote no report did not run: an empty result set in its place would make a
    dead subprocess read as a clean sweep. A non-zero exit beside a report means that a test
    failed before any mutation (the outer run exits 0 with survivors), so every mutant would
    fail on that test and count as killed.
    """
    if not path.exists():
        raise MutationRunError(
            f"pytest --gremlins exited {returncode} without writing {path}: the run did not "
            "finish, or a test failed with no mutant active (see the pytest output above)"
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

Replace `run_target` with:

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

In `main`, change the docstring, return `PASSED` for `--list` and `UNTRUSTED` for a
`MutationRunError`. Replace everything from `record = args.tests is None` to the end of `main`
with the following. The `PASS`, `FAIL`, `PASSED` and `FAILED` lines go on purpose:

```python
    record = args.tests is None
    codes = {m: run_target(m, subsets[m], args.function, record=record) for m in modules}
    for module, code in codes.items():
        if code != PASSED:
            print(f"{'UNTRUSTED' if code == UNTRUSTED else 'SURVIVORS'}: {module}", file=sys.stderr)
    return worst(codes.values())
```

The new docstring of `main` is the first line of the function:

```python
def main(argv: Sequence[str] | None = None) -> int:
    """Run the named modules and return the exit code: 0 passed, 3 a survivor, 2 untrusted."""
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

- [x] **Step 6: Run the tests, ruff and mypy**

Run the test command of step 4 again. Then run `uv run ruff check .`,
`uv run ruff format --check .` and `uv run mypy`.

Expected: all pass.

- [x] **Step 7: Make the `chords` record again**

Run it in the background, because it takes about 5 minutes, with a limit of 15:

```bash
python3 "$HOME/.claude/hooks/run_lock.py" -- timeout 900 uv run python scripts/mutation_run.py songsheets.chords
```

Expected: exit code 0, `108 mutants: 107 zapped, ... 1 pardoned`, and
`git diff --exit-code docs/mutation` finds no change. A changed record is a fault in this task,
not a new record to commit.

- [x] **Step 8: Commit**

```bash
git add scripts tests/mutation_helpers.py tests/unit/test_mutation_run.py tests/unit/test_frozen_dataclasses.py
```

```bash
git commit -m "feat: run each module's mutants once and check the report" -m "A survivor now exits with 3, and a run that cannot be trusted with 2."
```

```bash
git log -1 --oneline
```

Check that the subject is the one above.

> **As built (`5a17ecc`):** diverged — two `match=` patterns in the tests are raw strings; reason: ruff RUF043 rejects the plan's plain strings (implementer, no behavior change).

---

### Task 4: `--changed-since`

Spec sections 1, 3 and 4, and decision 4 (the clean-records line).

**Files:**

- Modify: `scripts/mutation_run.py`
- Create: `tests/unit/test_mutation_changes.py`
- Test: `tests/unit/test_mutation_run.py` (`TestMain`)

**Interfaces:**

- Consumes: everything Task 3 produces, including `fake_run_mutants`.
- Produces: `changed_lines(diff: str) -> set[int]`;
  `module_changes(module: str, ref: str) -> set[int]`; `clean_records() -> int`;
  `Survivor(mutant: Mutant, line: int)`;
  `report_to_github(headline: str, survivors: Sequence[Survivor]) -> None`;
  `report_failure(message: str) -> None`;
  `run_changed(modules: Sequence[str], ref: str) -> int`; the option `--changed-since REF`.

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_mutation_changes.py`. First its head, the fixture and the helpers:

```python
"""Tests of the changed-lines run in scripts/mutation_run.py (`--changed-since`)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

import mutation_run as driver
from tests.mutation_helpers import fake_run_mutants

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
    """Run git in `repo` as a made-up author, with no signing, hooks or line-ending changes."""
    settings = [
        "user.name=T",
        "user.email=t@example.com",
        "core.autocrlf=false",
        "commit.gpgsign=false",
        f"core.hooksPath={repo.parent / 'no-hooks'}",
    ]
    options = [part for setting in settings for part in ("-c", setting)]
    done = subprocess.run(
        ["git", *options, *args], cwd=repo, capture_output=True, text=True, encoding="utf-8"
    )
    if done.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {done.stderr.strip()}")


def _commit(repo: Path, message: str) -> None:
    """Record every change in `repo` under `message`."""
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A git repository whose pure core is two modules with SOURCE in them, committed once."""
    for module in (MODULE, OTHER):
        path = tmp_path / driver.module_path(module)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(SOURCE, encoding="utf-8", newline="\n")
    _git(tmp_path, "init", "-q", "-b", "main")
    _commit(tmp_path, "first")
    monkeypatch.setattr(driver, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(driver, "EVIDENCE_DIR", tmp_path / "docs" / "mutation")
    monkeypatch.setattr(driver, "COVERAGE_DIR", tmp_path / "coverage")
    monkeypatch.setattr(driver, "PURE_CORE", {MODULE: ("*.md",), OTHER: ("*.md",)})
    monkeypatch.setattr(driver, "expand_subset", lambda patterns, root: ["tests/test_x.py"])
    monkeypatch.setattr(driver, "run_sanity_check", lambda: None)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    return tmp_path


def _write(repo: Path, module: str, source: str) -> None:
    """Write a module's file, in its folder, which git may have removed."""
    path = repo / driver.module_path(module)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8", newline="\n")


def _edit(repo: Path, module: str, old: str, new: str) -> None:
    """Replace the one `old` in a module's file."""
    path = repo / driver.module_path(module)
    source = path.read_text(encoding="utf-8")
    assert source.count(old) == 1
    _write(repo, module, source.replace(old, new))


def _make_a_run_fail(repo: Path, failure: str) -> tuple[str, str]:
    """Set up a run that cannot start; return the ref to ask for and the reason it will give."""
    if failure == "unknown ref":
        return "no-such-ref", "git diff failed"
    _write(repo, MODULE, "def (:\n")
    return "HEAD", "cannot be mutated"
```

The tests of `module_changes`. Each of the last three below builds the history it needs, because
the fixture commits both modules once, at their final names.

```python
    def test_an_edited_line_counts_and_a_comment_does_not(self, repo: Path) -> None:
        """When a code line and a comment are edited, module_changes should give the code line.

        Function under test: :func:`scripts.mutation_run.module_changes`
        """
        # Arrange
        _edit(repo, MODULE, "b == 2", "b == 3")
        _edit(repo, MODULE, "# A comment.", "# Another.")
        # Act & Assert
        assert driver.module_changes(MODULE, "HEAD") == {3}

    def test_a_moved_file_counts_on_every_line_of_code(self, repo: Path) -> None:
        """When a file was moved away and back, module_changes should give every code line.

        Function under test: :func:`scripts.mutation_run.module_changes`

        Commit 2 moves `chords.py` to `old.py`, and commit 3 moves it back and edits one line.
        Against commit 2 the file is new: every line that is not blank or a comment.
        """
        # Arrange
        chords = driver.module_path(MODULE)
        old = "src/songsheets/old.py"
        _git(repo, "mv", chords, old)
        _commit(repo, "move away")
        _git(repo, "mv", old, chords)
        _edit(repo, MODULE, "b == 2", "b == 3")
        _commit(repo, "move back")
        # Act & Assert
        assert driver.module_changes(MODULE, "HEAD~1") == {1, 2, 3, 6, 8}

    def test_a_file_that_is_not_yet_added_counts_on_every_line_of_code(self, repo: Path) -> None:
        """When a deleted file is written again but not added, module_changes should give all.

        Function under test: :func:`scripts.mutation_run.module_changes`

        The file is deleted and the deletion committed, then the file is written again and left
        untracked. The ref is `HEAD`.
        """
        # Arrange
        _git(repo, "rm", "-q", driver.module_path(MODULE))
        _commit(repo, "delete")
        _write(repo, MODULE, SOURCE)
        # Act & Assert
        assert driver.module_changes(MODULE, "HEAD") == {1, 2, 3, 6, 8}

    def test_a_change_on_the_refs_branch_after_this_branch_left_it_is_not_ours(
        self, repo: Path
    ) -> None:
        """When the ref's branch moved on, module_changes should not count its edits.

        Function under test: :func:`scripts.mutation_run.module_changes`

        `feature` branches off `main`, then `main` edits line 8. The ref is `main`, and the
        diff starts at the merge base, so this branch changed nothing.
        """
        # Arrange
        _git(repo, "branch", "feature")
        _edit(repo, MODULE, "return a > 5", "return a > 6")
        _commit(repo, "main moves on")
        _git(repo, "checkout", "-q", "feature")
        # Act & Assert
        assert driver.module_changes(MODULE, "main") == set()
```

Rows 1 to 4 of the same class need no history. Each edits `chords.py` and calls
`module_changes(MODULE, "HEAD")`:

| Change to `chords.py` | Result |
|---|---|
| `return a > 5` becomes `return a > 6` | `{8}` |
| Lines 2 and 3 become one line, `return (a < 1)`, indented as before | `{2}` |
| Lines 6 to 8 are deleted | `set()` |
| A blank line and `x = 1` are added at the end | `{10}` |

A ref that does not exist raises `MutationRunError` with `git diff failed`.

The tests of `run_changed`:

```python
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
        runs = fake_run_mutants(monkeypatch, {"a < 1 or b == 3": "survived"})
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

    def test_a_change_in_both_modules_is_one_run_and_each_survivor_is_in_its_own_file(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When both modules changed, run_changed should ask for one run and keep them apart.

        Function under test: :func:`scripts.mutation_run.run_changed`

        `chords` gets `b == 3` on line 3 and `chordpro` gets `a > 6` on line 8, so each has
        mutants the other lacks. The mutant `a > 7` survives, and only `chordpro` has it: the
        one warning names `chordpro.py` and line 8.
        """
        # Arrange
        _edit(repo, MODULE, "b == 2", "b == 3")
        _edit(repo, OTHER, "a > 5", "a > 6")
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(repo / "summary.md"))
        runs = fake_run_mutants(monkeypatch, {"a > 7": "survived"})
        # Act
        code = driver.run_changed([MODULE, OTHER], "HEAD")
        # Assert
        assert code == driver.SURVIVORS
        assert len(runs) == 1
        assert {m.module for m in runs[0]} == {MODULE, OTHER}
        warnings = [line for line in capsys.readouterr().out.splitlines() if "::warning" in line]
        assert len(warnings) == 1
        assert "file=src/songsheets/chordpro.py,line=8::" in warnings[0]
        assert "chords.py" not in warnings[0]

    @pytest.mark.parametrize("failure", ["unknown ref", "file that does not parse"])
    def test_a_run_that_cannot_start_leaves_its_reason_on_the_page_and_raises_again(
        self,
        repo: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        failure: str,
    ) -> None:
        """When run_changed fails, it should show the reason and raise the same error again.

        Function under test: :func:`scripts.mutation_run.run_changed`

        The summary page holds the reason, the output holds an `::error::` line, and `main`
        still gets the error to end the run with code 2. The first case names a ref that does
        not exist; the second changes a file that is not valid Python.
        """
        # Arrange
        page = repo / "summary.md"
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(page))
        ref, reason = _make_a_run_fail(repo, failure)
        # Act
        with pytest.raises(driver.MutationRunError, match=reason):
            driver.run_changed([MODULE], ref)
        # Assert
        assert reason in page.read_text(encoding="utf-8")
        assert "::error::" in capsys.readouterr().out
```

```python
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

- `TestRunChanged`, one test each:
  - A module that changed but is not in `modules` is ignored: `Nothing to check`.
  - Only a docstring line changed (`# A comment.` becomes a one-line docstring): `PASSED`, and
    the output says `0 mutants on 1 changed lines`.
  - A comment line added inside the condition of `SOURCE` chooses nothing.
  - A decorator line that is edited chooses the mutants on that line only.
  - A chained comparison is shown whole in the warning (`a < b < 4  ->  a <= b < 4`).
  - One survivor and one mutant in `error` give `UNTRUSTED`, still print the warning, and the
    page says `cannot be trusted`.
  - A pardoned mutant on a changed line gives `PASSED`.
  - All mutants are zapped, so the run is scored and passes: `EVIDENCE_DIR` does not exist.
  - A changed file that is not valid Python raises `MutationRunError`, writes `cannot be
    mutated` on the page and prints an `::error::` line.
- `TestChangedLines`: `@@ -3 +3 @@` gives `{3}`, `@@ -5,0 +6,2 @@` gives `{6, 7}`, `@@ -3,2 +2,0 @@`
  gives nothing, and two hunks give both sets.
- `TestMainChangedSince`: a ref that does not exist, and a changed file that is not valid
  Python, each give code 2 from `main`, with `git diff failed` or `cannot be mutated` on stderr.
- `TestAnnotation`: `%` becomes `%25`, a carriage return `%0D` and a line feed `%0A`.
- `TestReportToGithub`: without `GITHUB_STEP_SUMMARY` it prints and writes nothing; with a clean
  record for every module the page adds the line `The first condition for blocking a merge on a
  survivor is met.`; with none, the page says `0 of 2` and has no such line.
- In `TestMain` of `tests/unit/test_mutation_run.py`:

```python
    @pytest.mark.parametrize(
        "option", [["--tests", "tests/unit/test_chords.py"], ["--function", "f"]]
    )
    def test_changed_since_takes_neither_tests_nor_function(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        option: list[str],
    ) -> None:
        """When --changed-since comes with --tests or --function, main should refuse.

        Function under test: :func:`scripts.mutation_run.main`

        It exits 2 before the run starts, and stderr says that neither option is allowed.
        """
        # Arrange
        monkeypatch.setattr(driver, "run_changed", lambda *_: pytest.fail("it started"))
        # Act
        code = driver.main(["--changed-since", "main", "songsheets.chords", *option])
        # Assert
        assert code == driver.UNTRUSTED
        assert "takes neither --tests nor --function" in capsys.readouterr().err

    @pytest.mark.parametrize(
        ("named", "expected"),
        [(["songsheets.chords"], ["songsheets.chords"]), ([], list(driver.PURE_CORE))],
        ids=["a module name", "no name"],
    )
    def test_changed_since_checks_the_named_modules_or_all_of_them(
        self, monkeypatch: pytest.MonkeyPatch, named: list[str], expected: list[str]
    ) -> None:
        """When --changed-since is given, main should hand the modules and the ref to run_changed.

        Function under test: :func:`scripts.mutation_run.main`

        A module name limits the check to that module; with none, every pure-core module is
        checked. The exit code is the one that run_changed returns.
        """
        # Arrange
        calls: list[tuple[list[str], str]] = []

        def fake_run_changed(modules: list[str], ref: str) -> int:
            calls.append((list(modules), ref))
            return 3

        monkeypatch.setattr(driver, "run_changed", fake_run_changed)
        # Act
        code = driver.main(["--changed-since", "main", *named])
        # Assert
        assert code == 3
        assert calls == [(expected, "main")]
```

- [x] **Step 2: Run them to see them fail**

Run:

```bash
python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_mutation_changes.py tests/unit/test_mutation_run.py -q -n 4 --testmon-noselect
```

Expected: the new tests fail on missing names.

- [x] **Step 3: Write the code**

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


def _escaped(text: str) -> str:
    """`text` as the data of a GitHub workflow command, where `%` and line breaks are escaped."""
    for character, escaped in (("%", "%25"), ("\r", "%0D"), ("\n", "%0A")):
        text = text.replace(character, escaped)
    return text


def _annotation(survivor: Survivor) -> str:
    """The GitHub workflow command that shows a survivor on its line of the pull request."""
    mutant = survivor.mutant
    message = _escaped(f"No test notices this change: {mutant.before}  ->  {mutant.after}")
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


def report_failure(message: str) -> None:
    """Show why the check could not run: an error line, and the summary page in a GitHub job.

    The error line is printed in every case, because `report_to_github` returns at once when
    there is no summary page.
    """
    print(f"::error::{_escaped(message)}")
    page = os.environ.get("GITHUB_STEP_SUMMARY")
    if page is not None:
        with Path(page).open("a", encoding="utf-8", newline="\n") as summary:
            summary.write(f"## Mutation check\n\nThe check could not run: {message}\n")


def _changed_run(modules: Sequence[str], ref: str) -> int:
    """Try the mutants on the lines changed since `ref` and return the exit code."""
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


def run_changed(modules: Sequence[str], ref: str) -> int:
    """Try the mutants on the lines changed since `ref`, in one run, and return the exit code.

    A `MutationRunError` is shown with `report_failure` and then raised again, so that `main`
    ends the run with its own message and exit code.
    """
    try:
        return _changed_run(modules, ref)
    except MutationRunError as e:
        report_failure(str(e))
        raise
```

A `MutationRunError` inside `run_changed` leaves a trace in the pull request before `main` ends
the run: `report_failure` prints an `::error::` line, which `report_to_github` could not, because
it returns at once without a summary page, and writes the reason on the page.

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

Add a usage line to the module docstring, after the `--function` line in the usage list:

```text
    uv run python scripts/mutation_run.py --changed-since origin/main  # only changed lines
```

- [x] **Step 4: Run the tests, ruff and mypy**

Run the command of step 2 again. Then run `uv run ruff check .`, `uv run ruff format --check .`
and `uv run mypy`. Expected: all pass.

- [x] **Step 5: Try it on real code**

Three runs, which took 2.5 to 6.5 minutes each on the development machine. Run each in the
background, with a limit of 15 minutes (`timeout 900`), and wait for it. Edit the files in
place, do not commit those edits, and undo each one with `git restore` afterward.

**a. A change on a known survivor.** No survivor is left on main, so bring one back: in
`src/songsheets/chordpro.py`, delete the comment on line 747, which starts
`# gremlin: pardon[equivalent] no header or hymnal line`. The line under it, now line 747, holds
`line < end`. Add the comment `# touched` at its end. Without the pardon, its mutant `<=`
survives and its mutant `>` is killed. Then run:

```bash
python3 "$HOME/.claude/hooks/run_lock.py" -- timeout 900 uv run python scripts/mutation_run.py --changed-since HEAD
```

Expected: `2 mutants: 1 zapped, 0 unscored, 1 survived, ...`, the line
`SURVIVED src/songsheets/chordpro.py:747  line < end  ->  line <= end`, and exit code 3. If the
run gives code 0, that mutant is now killed: do the same with another line that has an
`equivalent` pardon (`git grep -n "gremlin: pardon" src`). Then undo both edits with
`git restore src/songsheets/chordpro.py`, and run the command once more.
Expected: `Nothing to check`, exit code 0.

**b. A mutant that never finishes, and the report output.** The first run of the time-out path
and of the summary page must not be the pull request. In `src/songsheets/chordpro.py`, add the
two functions below at the end. Create the test file next to the others, with a name that
matches `tests/unit/test_chordpro*.py`.

At the end of `src/songsheets/chordpro.py`:

```text
def is_fast(tempo: int) -> bool:
    return tempo > 200


def countdown(n: int) -> int:
    while n > 0:
        n = n - 1
    return n
```

In `tests/unit/test_chordpro_probe.py`:

```text
from songsheets.chordpro import countdown, is_fast


def test_is_fast() -> None:
    assert is_fast(300) is True
    assert is_fast(100) is False


def test_countdown() -> None:
    assert countdown(3) == 0
```

Then run once with the job's own limit of 120 seconds per mutant, and a summary page in a
temporary file. Do not use a smaller limit: the control runs name every test and take longer
than a few seconds, and with a limit of 10 seconds the run stops at the first control run.

```bash
rm -f "$TEMP/mutation-page.md"
GREMLINS_MUTANT_TIMEOUT_SECONDS=120 GITHUB_STEP_SUMMARY="$TEMP/mutation-page.md" python3 "$HOME/.claude/hooks/run_lock.py" -- timeout 900 uv run python scripts/mutation_run.py --changed-since HEAD
echo "exit code $?"
```

Expected: exit code 2; `11 mutants: 7 zapped, 0 unscored, 3 survived, 0 error, 1 timeout, 0
pardoned`; a line `TIMEOUT src/songsheets/chordpro.py:<line>  n - 1  ->  n + 1`; three
`::warning file=src/songsheets/chordpro.py,line=<line>::` lines for `tempo > 200  ->
tempo >= 200`, `tempo > 199` and `tempo > 201`; and in `$TEMP/mutation-page.md` a page with the
heading `## Mutation check`, the three survivors, and the words `cannot be trusted`.

Delete the test file and run `git restore src/songsheets/chordpro.py`.

**c. A test file that does not import.** Add a trivial change to a code line of
`src/songsheets/chords.py` (any line), and create `tests/unit/test_chords_broken.py` with the
one line `import module_that_does_not_exist`. Then run the command of **a**.

Expected, after about 3 minutes: pytest's own failure summary names
`tests/unit/test_chords_broken.py`; the wrapper writes the line `gremlins_full_pytest: pytest
exited 2 with no mutant active, so nothing was mutated`; the driver prints an `::error::` line
and `MUTATION RUN ERROR: ... the run did not finish, or a test failed with no mutant active (see
the pytest output above)`; no mutant is tried (no `Gremlin n/m` line); exit code 2.

Delete the test file and run `git restore src/songsheets/chords.py`. Put each result and its
time in *What the trial run showed*.

- [x] **Step 6: Commit**

```bash
git add scripts/mutation_run.py tests/unit/test_mutation_changes.py tests/unit/test_mutation_run.py
```

```bash
git commit -m "feat: try only the mutants on changed lines"
```

```bash
git log -1 --oneline
```

Check that the subject is the one above.

> **As built (`b7b1828`):** diverged — trial run c (step 5) changed a line that has a mutant (`shifted = gap + 6`), not "any line": a line without a mutant gives `Nothing to check` before the broken test file is reached; the not-valid-Python case is a parameter of the failure test, not a test of its own; reason: implementer, confirmed by the task review.

---

### Task 5: The CI job and the README

Spec section 3 and decisions 1, 4 and 5. Task 4 changes only the scripts and tests. This task
changes only YAML and the README.

**Files:**

- Modify: `.github/workflows/ci.yml` (between the `test` and `secrets` jobs)
- Modify: `README.md` (*Mutation testing*, and the *Files* table)

**Interfaces:**

- Consumes: `--changed-since`, the exit codes, and `GITHUB_STEP_SUMMARY` handling from Task 4.

- [x] **Step 1: Add the job**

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
      # The coverage run takes about 2 minutes. A hung one ends after 10, with a message,
      # not at the job's own limit.
      GREMLINS_PRESCAN_TIMEOUT_SECONDS: "600"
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

The times in these comments were measured on GitHub with 44 pure-core test files. There are 30
now, which take less time, so the limits still fit.

- [x] **Step 2: Check the exit code step**

Step 2 checks the logic only: that 0, 1, 2 and 3 map to 0, 1, 2 and 0. The wrapper, and the
`pwsh` 7 of the job, are not tried until the trial pull request. Run in PowerShell, once for each
of 0, 1, 2 and 3 in place of `N`:

```powershell
powershell -NoProfile -Command "cmd /c exit N; if (`$LASTEXITCODE -eq 3) { exit 0 }; exit `$LASTEXITCODE"; $LASTEXITCODE
```

Expected: 0, 1, 2 and 0. If `pwsh` is on the machine, run the same command with `pwsh` in place
of `powershell`. The expected values stay the same.

- [x] **Step 3: Update the README**

In *Mutation testing*:

- The first sentence becomes: "Mutation testing runs on every pull request, on the changed
  lines, and by hand on whole modules. It is not in the gate."
- The `--function` bullet becomes: "`--function transpose` (repeatable, or `Class.method`) tries
  only the mutants in those functions."
- Add a bullet: "`--changed-since origin/main` tries only the mutants on lines changed since
  then, in one run, with every pure-core test file. It cannot be combined with `--function` or
  `--tests`."
- Replace only the sentence `It exits 1 unless the module produced mutants and every one was
  killed or pardoned.` with the table below, then a blank line. Leave the text that follows it
  (`A run with the default tests and no --function, ...`) as it is.

```markdown
| Exit code | Meaning |
|---|---|
| 0 | Every mutant was killed or pardoned, or there was nothing to check |
| 3 | At least one survived |
| 2 | The run cannot be trusted, or was refused |
| 1 | The script crashed |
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
conditions in decision 4 of `docs/superpowers/specs/2026-12-23-mutation-pr-check-design.md` are
met. The summary page counts the modules whose record has no survivors, which is the first
condition.
```

- In the *Files* table, change the line of `scripts/mutation_run.py` from "On-demand mutation
  testing of the pure core (see *Mutation testing*)" to "Mutation testing of the pure core, on
  pull requests and on demand (see *Mutation testing*)".

- [x] **Step 4: Check the files**

Run: `uv run pre-commit run check-yaml --files .github/workflows/ci.yml` and
`uv run pre-commit run markdownlint-cli2 --files README.md`.

`check-yaml` finds only syntax faults: a key typo such as `timeout-minute` passes. If `actionlint`
is on the machine, run it on `.github/workflows/ci.yml` too; otherwise skip it, and add no
dependency.

Expected: all pass.

- [x] **Step 5: Commit**

```bash
git add .github/workflows/ci.yml README.md
```

```bash
git commit -m "ci: try the mutants on the lines a pull request changes"
```

```bash
git log -1 --oneline
```

Check that the subject is the one above.

> **As built (`f48ad10`):** diverged — the job's step ends with `[Environment]::Exit($LASTEXITCODE)`, not `exit $LASTEXITCODE`; reason: the trial pull request showed that GitHub reports exit code 1 for the plan's `exit 2` (spec, *Trial pull request result*).

---

## After the last task

1. Run the full gate, then `/review-will`.
2. Ask the owner before you push and open the pull request. This pull request changes no
   pure-core module, so its own `mutation` job must say `Nothing to check` and pass.
3. **Trial pull request**, never merged, also with the owner's yes. Branch from this one. Wait
   for the `mutation` job to end before each next push: a push in the meantime cancels the
   running job (`cancel-in-progress: true`).
   - Push 1: add `def is_fast(tempo: int) -> bool:` with the body `return tempo > 200` to
     `src/songsheets/chordpro.py`. Put the tests in `tests/unit/test_chordpro.py`, because a test
     file that matches none of the `PURE_CORE` patterns is not run: `assert is_fast(300) is True`
     and `assert is_fast(100) is False` (so that `return None` dies too). Expected: a green job
     with three warnings on that line: `tempo > 200  ->  tempo >= 200`, `tempo > 199` and
     `tempo > 201`.
   - Push 2: add tests for 200 and 201 (`assert is_fast(200) is False` and `assert is_fast(201)
     is True`). Expected: no warning.
   - Push 3: add `def countdown(n: int) -> int:` with the loop `while n > 0: n = n - 1` and
     `return n`, and the test `assert countdown(3) == 0`. Expected: the `-` to `+` mutant runs
     for 120 seconds, the job goes on to the others, and it fails with code 2.
   - Close the pull request and delete its branch. Record the three results in a new section
     at the end of the spec, *Trial pull request result*.
4. In `~/.claude/development-methodology.md`, *Mutation testing* under *Python projects*: point
   the Windows advice to `@<file>` instead of chunks. That is a separate repository and commit.

The old survivors are closed (pull requests 15 and 16). Blocking is separate work (spec,
*Order of work*, 6).

## What the trial run showed

Run on the development machine on 2026-12-23, with the code of an earlier draft of this plan.
Rows marked (rerun) were run again on 2026-12-24 with the code of this plan. The other rows
come from the earlier run. All of them ran before pull requests 15 and 16, with 44 pure-core test
files. Line 745 of `chordpro.py` is now line 748 (main at `f276c70`), and its mutant is pardoned.

| Run | Result | Time |
|---|---|---|
| `--changed-since HEAD`, nothing changed | `Nothing to check`, code 0 | 3 s |
| `--changed-since HEAD --function f` | Refused, code 2 | under 3 s |
| `songsheets.chords --function transpose` | 1 mutant, zapped, code 0 | 52 s |
| One line changed in each of `chords` and `chordpro` | 1 zapped, 1 pardoned, 1 survived with its warning, code 3 | 167 s |
| `--changed-since HEAD`, a comment on `chordpro.py` line 745 (rerun) | 2 mutants on 1 line: 1 zapped, 1 survived (`line < end  ->  line <= end`), code 3 | 318 s |
| `--changed-since HEAD`, a new function whose loop a mutant makes endless, 120 s per mutant, `GITHUB_STEP_SUMMARY` set (rerun) | 11 mutants: 7 zapped, 3 survived with their `::warning` lines, 1 timeout; the *Mutation check* page was written; code 2 | 379 s |
| The same with 10 s per mutant (rerun) | The first control run timed out; the page and an `::error::` line gave the reason; code 2 | 301 s |
| A test file that does not import | Stopped before the coverage run, code 2 | 26 s |
| A test file that does not import (rerun) | pytest's summary named the file, the wrapper wrote its one line, no mutant was tried, an `::error::` line gave the reason, code 2 | 154 s |
| All of `songsheets.chords`, without chunks | 108 mutants: 107 zapped, 1 pardoned; the record came out identical | about 5 minutes |

Checked on 2026-12-26 on main at `f276c70`, in a scratch copy, without the rest of this plan:

- With a dataclass in the driver, `test_frozen_dataclasses.py` fails while it is collected. With
  the change in Task 3, step 1, its 34 tests pass, and so do ruff and mypy.
- With all 30 test files, the mutant `line <= end` of Task 4, step 5a passes every test, and
  `line > end` fails 9.

The job itself first runs in the pull request (this plan's own, then the trial one).

## Spec coverage

| Spec section | Task |
|---|---|
| 1 Choosing the mutants; one filter; the driver's own list | 2, 3, 4 |
| 2 Test names in a file; the two added protections | 1, 3 |
| 3 The CI job; warnings; summary page | 4, 5 |
| 4 Exit codes | 3, 4, 5 |
| Decision 1: where it runs (the CI job) | 5 |
| Decision 2: which mutants (changed lines) | 4 |
| Decision 3: a file, not chunks | 1, 3 |
| Decision 4: the count of clean records; the README | 4, 5 |
| Decision 5: 120 seconds in the job; the pardon | 5 |
| Decision 6: every pure-core test file in one run (`every_test`) | 4 |
| Section 2, last paragraph: the methodology file | "After the last task", item 4 |
| Testing: unit tests | 1, 2, 3, 4 |
| Testing: real code | 3 (step 7), 4 (step 5), "After the last task" |

## Plan-time departures from the spec

- The exit codes land together with the driver's own list, not before it. The old merge code
  would otherwise be changed first and deleted next.
- Tests are given as written-out models plus cases, as in the earlier plans here.
- The job sets `GREMLINS_PRESCAN_TIMEOUT_SECONDS` to 600. The spec names only the limit per
  mutant. Without it, a hung coverage run would end at the job's 30-minute limit, with no
  message.

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 3 | `5a17ecc` | two `match=` patterns in the tests are raw strings; reason: ruff RUF043 rejects the plan's plain strings (implementer, no behavior change). |
| 4 | `b7b1828` | trial run c (step 5) changed a line that has a mutant (`shifted = gap + 6`), not "any line": a line without a mutant gives `Nothing to check` before the broken test file is reached; the not-valid-Python case is a parameter of the failure test, not a test of its own; reason: implementer, confirmed by the task review. |
| 5 | `f48ad10` | the job's step ends with `[Environment]::Exit($LASTEXITCODE)`, not `exit $LASTEXITCODE`; reason: the trial pull request showed that GitHub reports exit code 1 for the plan's `exit 2` (spec, *Trial pull request result*). |

## Resume State

- Last completed task: Task 5: The CI job and the README
- Commit SHA: f48ad10
- Checkboxes: 30/30 ticked
- Next task: none (plan complete)
- Known-failing tests / caveats: All five tasks are done and reviewed. The per-task reviews' Minor notes were fixed in 2dbf7a6 and 9d46e55; the whole-branch review's findings were fixed in f65011c, 192df5b and 82edb93 and re-reviewed. Full gate at 192df5b: 6724 passed, ruff and mypy clean. The trial pull request (After the last task, item 3) is done and closed; it found that the job reported exit code 1 for the driver's 2, fixed in f48ad10 (spec, Trial pull request result). Still owed, needing the owner's yes: the methodology file edit in ~/.claude (item 4).
