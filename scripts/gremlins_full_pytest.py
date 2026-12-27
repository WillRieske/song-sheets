"""pytest plugin that makes pytest-gremlins score every mutant with real pytest.

pytest-gremlins normally replaces the per-mutant pytest run with a "lightweight runner"
that imports each selected test and calls it as a bare `func()`. A test that takes a
fixture (or is parametrized) raises TypeError there, and the runner reports any exception
as a failing test - so the mutant is counted zapped without any assertion having run.
The plugin offers no switch for this, so scripts/mutation_run.py loads this module (`-p
gremlins_full_pytest`, with `scripts/` on PYTHONPATH) to make `build_lightweight_command`
return None, which is the plugin's own "runner unavailable" signal and sends every mutant
down the full-pytest path.

Every correction here is made in this process, so it holds only on the plugin's serial
subprocess path. Batch, parallel and in-process runs, and cached results, would score
mutants elsewhere with none of it; `_serial_subprocess_only` refuses them.

It also corrects the two pytest runs the plugin launches through `subprocess.run`, the
coverage pre-scan and the per-mutant run, and refuses any other command:

- Both get `--no-testmon`. The plugin passes the project's addopts through, and this
  repository's carry `--testmon`, so both runs consulted and rewrote the developer's
  testmon database.
- Both get a longer timeout. The plugin hard-codes 30 s per mutant and 120 s for the
  pre-scan; full pytest on this repository's slower subsets needs more
  (GREMLINS_MUTANT_TIMEOUT_SECONDS, default 300; GREMLINS_PRESCAN_TIMEOUT_SECONDS,
  default 1800). A pre-scan that still times out raises instead of returning, because
  the plugin answers that timeout with an empty coverage map and carries on.
- pytest exits 0 when a test skips, so a mutant whose covering tests skipped was reported
  survived, as if those tests had run and
  missed it. A passing mutant run in which any test skipped, was deselected or was an
  expected failure, or whose summary line cannot be found, is instead reported as an
  error whose output starts with UNSCORED_MARKER, which the driver counts as `unscored`.
- The test names go to pytest in a file (`@<file>`), because the names of one module's tests
  can be longer than a Windows command line.
- If the outer pytest fails (a test fails, or a file cannot be collected), the run stops
  before the coverage pre-scan: `pytest_sessionfinish` turns the plugin off, so the failure
  shows in pytest's own summary and no mutant is tried.
- When `GREMLINS_CHOSEN_FILE` is set, `keep_chosen` drops the mutants not listed in that
  file, before the first control run.
- A mutant that stops the tests loading (pytest exits at collection) is a kill, which
  the plugin recorded as `error`.
- pytest's exit code 1 is a kill only when its summary line reports a failed test or an
  error. A process that something else ended with that code is an `error`.

Two more corrections guard which tests ran, and that they ran against the mutant alone:

- The plugin cut a final `[C]` off a test's node ID, and its coverage data cuts an ID at
  the first ` [`. The two then disagreed, and the plugin left such a test out without a
  word. The IDs are now kept whole and matched either way.
- Before the first mutant and after the last, the run's tests run with no mutant active.
  They must pass. If a file changed during the run and broke a test, every later mutant
  would count as killed. A break that is undone before the last run is not seen.

These patch the plugin's internals, which is why pyproject.toml pins pytest-gremlins to a
narrow range.
"""

from __future__ import annotations

import contextlib
import dataclasses
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest_gremlins.parallel.lightweight as _lightweight
import pytest_gremlins.parallel.persistent_pool as _persistent_pool
import pytest_gremlins.parallel.pool as _pool
import pytest_gremlins.plugin as _plugin

#: The plugin allows 30 s per mutant, too little for full pytest on a large subset.
DEFAULT_MUTANT_TIMEOUT_SECONDS = 300
#: The pre-scan runs every selected test under coverage; the plugin allows 120 s.
DEFAULT_PRESCAN_TIMEOUT_SECONDS = 1800

#: The start of the error output of a mutant run that skipped tests. The driver
#: (scripts/mutation_run.py) matches on it, so the two must stay identical.
UNSCORED_MARKER = "UNSCORED:"

#: Any exit code other than 0 and 1 makes the plugin record the mutant as `error` with
#: the run's stderr as its output; pytest itself uses 0 to 5.
UNSCORED_RETURNCODE = 99

#: pytest's final line under `-q`: "3 passed, 2 skipped, 1 warning in 1.20s", with
#: "(0:01:02)" appended to a long run and `=` bars around it without `-q`.
_SUMMARY_RE = re.compile(r"^=*\s*\d+ \w+(?:, \d+ \w+)* in [\d.]+s(?: \([\d:]+\))?\s*=*$")
#: Outcomes in which a test did not run its assertions against the mutant: skipped and
#: deselected tests never ran, and an expected failure that fails is still a pass.
_NOT_RUN_RE = re.compile(r"\b(\d+) (skipped|deselected|xfailed)\b")

#: The plugin's mutant runs start its bootstrap script (or `python -m pytest` when it has
#: no instrumented directory); its pre-scan is `python -m coverage run`.
_BOOTSTRAP_SCRIPT = "gremlin_bootstrap.py"


#: The return code given to a run that ended with 1 but reported no failure.
UNCONFIRMED_RETURNCODE = 98

#: Outcomes that make a run with exit code 1 a kill.
_FAILED_RE = re.compile(r"\b\d+ (failed|errors?)\b")

#: The gremlin ID of a run in which no mutant is active: no mutant has this ID.
CONTROL_ID = "control_no_mutant"


class ControlRunError(RuntimeError):
    """The run's tests did not pass with no mutant active, so no kill can be trusted."""


class PrescanTimeoutError(RuntimeError):
    """The coverage pre-scan ran out of time. The plugin would carry on without coverage."""


class UnsupportedRunError(RuntimeError):
    """The plugin asked for a run this module does not correct."""


def names_in_a_file(command: list[str]) -> tuple[list[str], Path | None]:
    """Move the test names of a pytest command into a file, and name it as `@<file>`.

    Windows allows about 32,000 characters on a command line, and the names of one module's
    tests can take over 200,000. pytest reads one argument per line from the file. Return the
    new command and the file, or the command unchanged and None if it names no test.
    """
    # The plugin writes `::` only in test names and inside the `-o addopts=<value>` value,
    # so a part with `::` that does not start with `addopts=` is a test name.
    named = [
        i for i, part in enumerate(command) if "::" in part and not part.startswith("addopts=")
    ]
    if not named:
        return command, None
    with tempfile.NamedTemporaryFile(
        "w", prefix="gremlin_tests_", suffix=".txt", delete=False, encoding="utf-8", newline="\n"
    ) as names:
        path = Path(names.name)
        try:
            names.write("".join(f"{command[i]}\n" for i in named))
        except BaseException:
            # Windows cannot delete an open file, so close it first.
            names.close()
            path.unlink(missing_ok=True)
            raise
    skip = set(named)
    rest = [part for i, part in enumerate(command) if i not in skip]
    return [*rest[: named[0]], f"@{path}", *rest[named[0] :]], path


def _seconds_from_env(name: str, default: int) -> float:
    """A finite, positive number of seconds from `name`, or `default` when it is unset.

    Checked when the plugin loads: a bad value read per mutant would raise inside the
    plugin's own handler and turn every mutant into an `error`. `inf` passes `> 0` but
    `subprocess.run` cannot wait that long.
    """
    raw = os.environ.get(name)
    if raw is None:
        return float(default)
    try:
        seconds = float(raw)
    except ValueError:
        raise ValueError(f"{name}={raw!r} is not a number of seconds") from None
    if not (math.isfinite(seconds) and seconds > 0):
        raise ValueError(f"{name}={raw!r} must be a finite, positive number of seconds")
    return seconds


def mutant_timeout() -> float:
    """Return the seconds one mutant's test run may take."""
    return _seconds_from_env("GREMLINS_MUTANT_TIMEOUT_SECONDS", DEFAULT_MUTANT_TIMEOUT_SECONDS)


def prescan_timeout() -> float:
    """Return the seconds the coverage pre-scan may take."""
    return _seconds_from_env("GREMLINS_PRESCAN_TIMEOUT_SECONDS", DEFAULT_PRESCAN_TIMEOUT_SECONDS)


def _no_lightweight_command(test_command: list[str], env_vars: dict[str, str]) -> None:
    return None


def _is_prescan(command: list[str]) -> bool:
    return command[1:4] == ["-m", "coverage", "run"]


def _is_mutant_run(command: list[str]) -> bool:
    return (len(command) > 1 and Path(command[1]).name == _BOOTSTRAP_SCRIPT) or command[1:3] == [
        "-m",
        "pytest",
    ]


def _summary_lines(stdout: bytes | str | None) -> list[str]:
    """Every line of the output shaped like pytest's summary line."""
    if not stdout:
        return []
    text = stdout.decode(errors="replace") if isinstance(stdout, bytes) else stdout
    return [line.strip() for line in text.splitlines() if _SUMMARY_RE.match(line)]


def _unscored(
    outcome: subprocess.CompletedProcess[Any], why: str
) -> subprocess.CompletedProcess[Any]:
    message = f"{UNSCORED_MARKER} {why}; this mutant was not scored"
    return subprocess.CompletedProcess(
        outcome.args, UNSCORED_RETURNCODE, outcome.stdout, message.encode()
    )


def unscored_if_skipped(
    outcome: subprocess.CompletedProcess[Any],
) -> subprocess.CompletedProcess[Any]:
    """Turn a passing mutant run in which some test did not run into an unscored one.

    A skipped test never ran, so it cannot have missed the mutant: "survived" would claim
    more than the run showed. A failing run (exit 1) still counts as a kill, because the
    test that failed did run. A passing run with no summary line is unscored too: nothing
    then shows that every test ran. Every summary-shaped line is checked, so a line
    printed after pytest's own cannot hide a skip.
    """
    if outcome.returncode != 0:
        return outcome
    summaries = _summary_lines(outcome.stdout)
    if not summaries:
        return _unscored(outcome, "pytest passed but printed no summary line to check for skips")
    for summary in summaries:
        match = _NOT_RUN_RE.search(summary)
        if match is not None:
            return _unscored(
                outcome,
                f"no selected test failed, but {match.group(1)} {match.group(2)} "
                f"({summary}); a test that did not run cannot kill a mutant",
            )
    return outcome


#: pytest's exit codes for "interrupted" (a collection error) and "usage error" (a
#: conftest that would not import), and the output that says the run never got past
#: loading the code under test.
_COLLECTION_EXIT_CODES = (2, 4)
#: "found no collectors" is how pytest reports a named test whose module did not import.
_COLLECTION_FAILURES = (
    "ImportError while loading conftest",
    "during collection",
    "found no collectors for",
)


def _text(output: bytes | str | None) -> str:
    if not output:
        return ""
    return output.decode(errors="replace") if isinstance(output, bytes) else output


def killed_if_it_cannot_load(
    outcome: subprocess.CompletedProcess[Any],
) -> subprocess.CompletedProcess[Any]:
    """Count a mutant that stops the tests loading as killed, not as an error.

    A mutant of module-level code (`SRC = REPO_ROOT / "src"` made `*`) raises while the
    module imports, so pytest stops at collection with exit 2 or 4 instead of failing a
    test with exit 1, and the plugin records `error`. The driver refuses a run whose
    tests do not pass unmutated, so the same tests loaded without the mutant: it is the
    mutant that broke them, which is a kill. Any other exit code stays an error.
    """
    if outcome.returncode not in _COLLECTION_EXIT_CODES:
        return outcome
    output = _text(outcome.stdout) + _text(outcome.stderr)
    if not any(failure in output for failure in _COLLECTION_FAILURES):
        return outcome
    return subprocess.CompletedProcess(outcome.args, 1, outcome.stdout, outcome.stderr)


def error_if_no_failure_is_reported(
    outcome: subprocess.CompletedProcess[Any],
) -> subprocess.CompletedProcess[Any]:
    """Turn an exit code of 1 into an error unless the summary reports a failure.

    pytest exits 1 when a test fails, but a process ended from outside can exit 1 too.
    """
    if outcome.returncode != 1:
        return outcome
    if any(_FAILED_RE.search(summary) for summary in _summary_lines(outcome.stdout)):
        return outcome
    message = "exit code 1 without a pytest summary that reports a failure"
    return subprocess.CompletedProcess(
        outcome.args, UNCONFIRMED_RETURNCODE, outcome.stdout, message.encode()
    )


class _CorrectedPytestRuns:
    """Correct the pytest runs pytest-gremlins launches.

    Stands in for the `subprocess` module inside pytest_gremlins.plugin, whose only
    `run` calls are the coverage pre-scan and the per-mutant test run.
    """

    def __getattr__(self, name: str) -> Any:
        return getattr(subprocess, name)

    def run(self, command: list[str], *args: Any, **kwargs: Any) -> Any:
        """Run the plugin's command with its test names in a file that is deleted afterwards."""
        command, names_file = names_in_a_file([*command, "--no-testmon"])
        try:
            return self._run(command, *args, **kwargs)
        finally:
            if names_file is not None:
                with contextlib.suppress(OSError):
                    names_file.unlink(missing_ok=True)

    def _run(self, command: list[str], *args: Any, **kwargs: Any) -> Any:
        if _is_prescan(command):
            kwargs["timeout"] = prescan_timeout()
            try:
                return subprocess.run(command, *args, **kwargs)
            except subprocess.TimeoutExpired as exc:
                raise PrescanTimeoutError(
                    f"the coverage pre-scan exceeded {kwargs['timeout']:.0f} s; raise "
                    "GREMLINS_PRESCAN_TIMEOUT_SECONDS rather than mutate without coverage"
                ) from exc
        if _is_mutant_run(command):
            kwargs["timeout"] = mutant_timeout()
            outcome = subprocess.run(command, *args, **kwargs)
            return unscored_if_skipped(
                killed_if_it_cannot_load(error_if_no_failure_is_reported(outcome))
            )
        raise UnsupportedRunError(
            f"pytest-gremlins ran a command the mutation run does not recognize: {command[:4]}; "
            "check the plugin version against gremlins_full_pytest"
        )


#: The bootstrap's import finder builds a spec with no origin, so Python never sets the
#: mutated module's `__file__`; a target that reads it at import (notes-manager's
#: tests/fitness/checks.py computes REPO_ROOT from it) raised NameError in every mutant
#: run, and every mutant was an `error`. The replacement gives the spec the origin the
#: normal finder would.
_BARE_SPEC = "                return ModuleSpec(fullname, loader)\n"
_SPEC_WITH_ORIGIN = (
    "                from importlib.machinery import PathFinder\n"
    "                original = PathFinder.find_spec(fullname, path)\n"
    "                spec = ModuleSpec(\n"
    "                    fullname, loader, origin=original.origin if original else None\n"
    "                )\n"
    "                spec.has_location = original is not None\n"
    "                return spec\n"
)

_original_bootstrap_script = _plugin._get_bootstrap_script


def _bootstrap_script_with_file() -> str:
    """The plugin's bootstrap script, with mutated modules given their real `__file__`."""
    script: str = _original_bootstrap_script()
    if script.count(_BARE_SPEC) != 1:
        raise UnsupportedRunError(
            "the pytest-gremlins bootstrap script changed shape; gremlins_full_pytest "
            "can no longer give mutated modules their __file__"
        )
    return script.replace(_BARE_SPEC, _SPEC_WITH_ORIGIN)


def _whole_node_ids(node_ids: list[str], rootdir: Path) -> list[str]:
    """Return the node IDs as pytest gave them: the driver's are already relative."""
    return list(node_ids)


def _command_with_every_selected_test(
    base_command: list[str], selected_tests: Sequence[str], gremlin_session: Any
) -> list[str]:
    """Build a mutant's command from every selected test, dropping none.

    A selected name is a node ID, or one that the coverage data cut at its first ` [`; a
    cut name stands for each test it could be. If a name matches no test, the command
    names all the run's tests, which can only add tests that kill the mutant.
    """
    known: dict[str, list[str]] = {}
    for node_id in gremlin_session.test_node_ids:
        known.setdefault(node_id.split(" [", 1)[0], []).append(node_id)
        if " [" in node_id:
            known.setdefault(node_id, []).append(node_id)
    if any(name not in known for name in selected_tests):
        return [*base_command, *gremlin_session.test_node_ids]
    chosen = dict.fromkeys(node_id for name in selected_tests for node_id in known[name])
    return [*base_command, *chosen]


def _require_a_passing_control_run(gremlin_session: Any, rootdir: Path, when: str) -> None:
    """Run the tests as a mutant run does, but with no mutant active.

    Raises:
        ControlRunError: the run did not pass. A pass that skipped tests is accepted.

    """
    base = _plugin._build_test_command(
        gremlin_session.instrumented_dir, gremlin_session.preserved_addopts
    )
    result = _plugin._test_gremlin(
        dataclasses.replace(gremlin_session.gremlins[0], gremlin_id=CONTROL_ID),
        [*base, *gremlin_session.test_node_ids],
        rootdir,
        gremlin_session.instrumented_dir,
    )
    skipped = (result.error_output or "").startswith(UNSCORED_MARKER)
    if result.status.value != "survived" and not skipped:
        raise ControlRunError(
            f"{when}, the tests did not pass with no mutant active ({result.status.value}); "
            "a file may have changed during the run, so no kill in this run can be trusted"
        )


#: Names the JSON file in which the driver lists the mutants to try, as
#: `{"src/songsheets/chords.py": [1, 5]}`. Without it, every mutant is tried.
CHOSEN_FILE_VARIABLE = "GREMLINS_CHOSEN_FILE"


def keep_chosen(gremlin_session: Any, rootdir: Path) -> None:
    """Drop the mutants that the driver did not list, before anything runs against them.

    Raises:
        UnsupportedRunError: the list file cannot be read or is not JSON, a mutant's ID has
            no number, none of the listed mutants exists, or a mutant's file is not under
            `rootdir`.

    """
    listed = os.environ.get(CHOSEN_FILE_VARIABLE)
    if listed is None:
        return
    try:
        chosen: dict[str, list[int]] = json.loads(Path(listed).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:  # ValueError: not JSON, or not UTF-8
        raise UnsupportedRunError(
            f"cannot read the list of chosen mutants {listed}: {error}"
        ) from error

    def number(gremlin: Any) -> int:
        try:
            return int(gremlin.gremlin_id.rsplit("_g", 1)[1])
        except (IndexError, ValueError) as error:
            raise UnsupportedRunError(
                f"cannot read a mutant number from the gremlin ID {gremlin.gremlin_id!r}"
            ) from error

    def site(gremlin: Any) -> str:
        try:
            return Path(gremlin.file_path).relative_to(rootdir).as_posix()
        except ValueError as error:
            raise UnsupportedRunError(
                f"pytest-gremlins made a mutant in {gremlin.file_path}, outside {rootdir}"
            ) from error

    gremlin_session.gremlins = [
        gremlin
        for gremlin in gremlin_session.gremlins
        if number(gremlin) in chosen.get(site(gremlin), [])
    ]
    if not gremlin_session.gremlins:
        raise UnsupportedRunError("pytest-gremlins made none of the mutants the driver listed")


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


_original_dispatch = _plugin._dispatch_mutation_run


def _serial_subprocess_only(session: Any, gremlin_session: Any) -> Any:
    """Run the plugin's own dispatch between two control runs.

    Every mode this module cannot reach is refused first.
    """
    executor = getattr(session.config.option, "gremlin_executor", None) or "subprocess"
    refused = [
        name
        for name, active in (
            ("batch", gremlin_session.batch_enabled),
            ("parallel workers", gremlin_session.parallel_enabled),
            ("the result cache", gremlin_session.cache_enabled),
            (f"the {executor!r} executor", executor not in ("subprocess", "auto")),
        )
        if active
    ]
    if refused:
        raise UnsupportedRunError(
            f"the mutation run supports only serial subprocess runs, but {', '.join(refused)} "
            "would score mutants without its corrections; remove that setting"
        )
    rootdir = _plugin._get_rootdir(session.config)
    keep_chosen(gremlin_session, rootdir)
    _require_a_passing_control_run(gremlin_session, rootdir, "before the first mutant")
    results = _original_dispatch(session, gremlin_session)
    _require_a_passing_control_run(gremlin_session, rootdir, "after the last mutant")
    return results


def _install() -> None:
    # Fail at load, not once per mutant inside the plugin's handler.
    mutant_timeout()
    prescan_timeout()
    # Each module bound the name with `from ... import`, so each binding needs replacing.
    for module in (_lightweight, _persistent_pool, _pool, _plugin):
        module.build_lightweight_command = _no_lightweight_command  # type: ignore[attr-defined]
    _plugin.subprocess = _CorrectedPytestRuns()  # type: ignore[assignment,attr-defined]
    _plugin._dispatch_mutation_run = _serial_subprocess_only
    _plugin._get_bootstrap_script = _bootstrap_script_with_file
    _plugin._make_node_ids_relative = _whole_node_ids
    _plugin._build_filtered_test_command = _command_with_every_selected_test
    _bootstrap_script_with_file()  # a changed bootstrap fails at load, not per mutant


_install()
