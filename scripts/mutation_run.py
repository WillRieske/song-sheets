"""On-demand mutation testing of song-sheets' pure core with pytest-gremlins.

Usage (wrap it in run_lock, like any pytest run in this repository)::

    uv run python scripts/mutation_run.py                       # every pure-core module
    uv run python scripts/mutation_run.py songsheets.chords      # one module
    uv run python scripts/mutation_run.py "songsheets.compose.*" # a package's modules
    uv run python scripts/mutation_run.py songsheets.chords --tests "tests/unit/test_chords*.py"
    uv run python scripts/mutation_run.py songsheets.chords --function transpose
    uv run python scripts/mutation_run.py --changed-since origin/main  # only changed lines
    uv run python scripts/mutation_run.py --list

Only the pure core (PURE_CORE) can be named: modules with no I/O, whose tests are fast and
whose mutants a unit test can kill. Each has a default test subset; `--tests` replaces it
for a single module. `--function` (repeatable, `name` or `Class.method`) tries
only the mutants inside those functions.

The driver lists the mutants itself, with the function pytest-gremlins' own run uses, and
refuses a report that does not hold exactly the mutants it chose: the plugin skips a file it
cannot mutate with only a log line.

The exit codes and the full-pytest correction below are ported from notes-manager's mutation
gate (scripts/mutation_gate_run.py there), with their reasons.

Exit codes: 0 when every chosen mutant is zapped or pardoned, 3 when one survived, and 2 when
the run cannot be trusted (a mutant that was never scored, a test that fails with no mutant, a
missing report) or was refused. 1 means that the script itself crashed.

pytest-gremlins' default per-mutant runner calls each selected test as a bare `func()`, so
a test that takes a fixture or is parametrized raises TypeError and is counted as a kill
without asserting anything. Every pytest this driver launches therefore loads
scripts/gremlins_full_pytest.py, which forces the full-pytest path, and each run starts
with a sanity check (`run_sanity_check`) that a mutant no test can kill is reported
survived and one a fixture-taking test can kill is reported zapped.

Known gap: pytest-gremlins' operators (comparison, arithmetic, boolean, boundary, return)
do not delete statements or mutate string literals, so neither class of bug is covered.

A whole-module run writes its counts and every mutant not zapped to
docs/mutation/<module>.json: the committed record of known survivors.
"""

from __future__ import annotations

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

REPO_ROOT = Path(__file__).resolve().parents[1]

#: Every pytest this driver launches. `--no-testmon` is not optional: pyproject's addopts
#: enables testmon, and a narrowed run reports a killable mutant as survived.
PYTEST_PREFIX = ["uv", "run", "pytest", "--no-testmon", "-p", "gremlins_full_pytest"]

#: `-p gremlins_full_pytest` resolves against this directory.
SCRIPTS_DIR = REPO_ROOT / "scripts"

# pytest-gremlins' JSON report path is hardcoded to <rootdir>/coverage/gremlins/gremlins.json
# - --gremlins-html-dir only controls the HTML report. That rootdir is this repository,
# which pytest finds by walking up to pyproject.toml, so anchor on the repository rather
# than on whatever directory the driver happened to be invoked from: read the report
# relative to the cwd instead and the run silently reports zero.
COVERAGE_DIR = REPO_ROOT / "coverage" / "gremlins"
FIXED_JSON_REPORT_PATH = COVERAGE_DIR / "gremlins.json"

# The compact per-module record of known survivors is committed. The full report lives
# under the gitignored coverage/ tree, so without this the result is checkable only by
# re-running.
EVIDENCE_DIR = REPO_ROOT / "docs" / "mutation"

#: The pure core and each module's default test subset (paths or globs, from the
#: repository root): its own tests, plus tests of other modules that exercise it, chosen by
#: hand. These modules run no external programs and touch no user files, so their unit
#: tests can kill their mutants.
PURE_CORE: dict[str, tuple[str, ...]] = {
    "songsheets.chords": ("tests/unit/test_chords*.py",),
    "songsheets.chordpro": (
        "tests/unit/test_chordpro*.py",
        "tests/unit/test_frozen_dataclasses.py",
    ),
    "songsheets.compose.arrange": (
        "tests/unit/test_compose_arrange.py",
        "tests/unit/test_frozen_dataclasses.py",
    ),
    "songsheets.compose.chart": (
        "tests/unit/test_compose_chart.py",
        "tests/unit/test_compose_arrange.py",
        "tests/unit/test_compose_samples.py",
    ),
    "songsheets.compose.chordline": (
        "tests/unit/test_compose_chordline.py",
        "tests/unit/test_compose_chordline_cut.py",
        "tests/unit/test_frozen_dataclasses.py",
    ),
    "songsheets.compose.combined": (
        "tests/unit/test_compose_combined_*.py",
        "tests/unit/test_compare_documents.py",
        "tests/unit/test_frozen_dataclasses.py",
    ),
    "songsheets.compose.cut": ("tests/unit/test_compose_cut.py",),
    "songsheets.compose.header": (
        "tests/unit/test_compose_header.py",
        "tests/unit/test_compose_arrange.py",
        "tests/unit/test_compose_packet.py",
    ),
    "songsheets.compose.join": ("tests/unit/test_compose_join.py",),
    "songsheets.compose.large_print": (
        "tests/unit/test_compose_large_print.py",
        "tests/unit/test_frozen_dataclasses.py",
    ),
    "songsheets.compose.lyrics": (
        "tests/unit/test_compose_lyrics.py",
        "tests/unit/test_compose_samples.py",
    ),
    "songsheets.compose.model": (
        "tests/unit/test_compose_*.py",
        "tests/unit/test_frozen_dataclasses.py",
    ),
    "songsheets.compose.packet": (
        "tests/unit/test_compose_packet.py",
        "tests/unit/test_compose_arrange.py",
        "tests/unit/test_compose_combined_chords.py",
    ),
    "songsheets.compose.readings": ("tests/unit/test_compose_readings.py",),
    "songsheets.compose.references": ("tests/unit/test_compose_references.py",),
    "songsheets.compose.roadmap": (
        "tests/unit/test_compose_roadmap.py",
        "tests/unit/test_compose_lyrics.py",
        "tests/unit/test_frozen_dataclasses.py",
    ),
    "songsheets.compose.sections": (
        "tests/unit/test_compose_sections.py",
        "tests/unit/test_compose_arrange.py",
        "tests/unit/test_compose_join.py",
        "tests/unit/test_compose_chordline.py",
    ),
    "songsheets.compose.text": (
        "tests/unit/test_compose_text.py",
        "tests/unit/test_compose_chart.py",
        "tests/unit/test_compose_chordline.py",
    ),
    "songsheets.service.model": (
        "tests/unit/test_service_*.py",
        "tests/unit/test_compose_combined_*.py",
        "tests/unit/test_compose_readings.py",
        "tests/unit/test_compare_documents.py",
        "tests/unit/test_frozen_dataclasses.py",
    ),
    "songsheets.service.description": (
        "tests/unit/test_service_description.py",
        "tests/unit/test_service_resolve.py",
    ),
}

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


class MutationRunError(Exception):
    """The run could not produce a trustworthy verdict, or produced a failing one."""


def resolve_modules(requested: Sequence[str]) -> list[str]:
    """The pure-core modules `requested` names, in PURE_CORE order; all of them if none.

    `pkg.*` names every pure-core module under `pkg`. Anything outside the pure core is
    refused: mutating a module with I/O needs its integration tests, and is not what this
    on-demand run is for.
    """
    if not requested:
        return list(PURE_CORE)
    chosen: set[str] = set()
    for name in requested:
        if name.endswith(".*"):
            matches = [module for module in PURE_CORE if module.startswith(name[:-1])]
        else:
            matches = [name] if name in PURE_CORE else []
        if not matches:
            raise MutationRunError(
                f"{name!r} is not in the pure core; choose from: {', '.join(PURE_CORE)}"
            )
        chosen.update(matches)
    return [module for module in PURE_CORE if module in chosen]


def module_path(module: str) -> str:
    """The repository-relative source file of a dotted module name, with `/` separators."""
    return "src/" + module.replace(".", "/") + ".py"


def expand_subset(patterns: Sequence[str], root: Path) -> list[str]:
    """Expand test paths and globs into files under `root`, sorted, with `/` separators.

    A pattern matching no file is refused rather than quietly shrinking the subset.
    """
    paths: list[str] = []
    for pattern in patterns:
        matches = sorted(path.relative_to(root).as_posix() for path in root.glob(pattern))
        if not matches:
            raise MutationRunError(f"the test pattern {pattern!r} matches no file")
        paths.extend(match for match in matches if match not in paths)
    return paths


def function_lines(source: str, names: Sequence[str]) -> set[int]:
    """Return every line inside the named functions.

    Name a module-level function as `name` and a method as `Class.method`. A name that
    matches nothing is refused: a misspelled name would otherwise leave no mutants.
    """
    tree = ast.parse(source)
    spans: dict[str, set[int]] = {}

    def visit(body: list[ast.stmt], prefix: str) -> None:
        for node in body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                end = node.end_lineno if node.end_lineno is not None else node.lineno
                # A property's getter and setter share a name: keep the lines of both.
                spans.setdefault(prefix + node.name, set()).update(range(node.lineno, end + 1))
            elif isinstance(node, ast.ClassDef):
                visit(node.body, f"{prefix}{node.name}.")

    visit(tree.body, "")
    lines: set[int] = set()
    for name in names:
        if name not in spans:
            raise MutationRunError(f"no function or method {name!r} in the module")
        lines |= spans[name]
    return lines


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


def _gremlin_number(gremlin_id: str) -> int:
    """The mutant's number in its file: the digits after the last `_g` of its gremlin ID."""
    try:
        return int(gremlin_id.rsplit("_g", 1)[1])
    except (IndexError, ValueError) as error:
        raise MutationRunError(
            f"cannot read a mutant number from the gremlin ID {gremlin_id!r}"
        ) from error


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
            number=_gremlin_number(gremlin.gremlin_id),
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


#: Sanity-check project: `is_big(11)` has an equivalent `> to >=` mutant that no test can
#: kill, and `always_true` has a `True to False` mutant that only a fixture-taking test can
#: kill. Under the bare-call runner both were reported zapped. `double` is tested only by
#: a skipped test, so no test covers it and every test runs against its mutants: the
#: others pass, the skipped one skips, and a skip-blind run reports them survived.
#: `LOCATION` reads `__file__` at import, as many modules do: a runner that
#: loads mutated modules without it turns every sanity mutant into an `error`. `SUFFIX`
#: has a mutant (`+ to -` on two strings) that stops the module importing: a kill.
SANITY_TARGET = "target.py"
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
SANITY_MUST_SURVIVE = (2, "> to >=")
SANITY_MUST_BE_ZAPPED = (6, "True to False")
SANITY_MUST_BE_UNSCORED_LINE = 10
SANITY_MUST_BE_ZAPPED_AT_IMPORT = (14, "+ to -")


def resolve_status(result: dict[str, Any]) -> str:
    """The plugin's status, except that a marked skip-only run reads `unscored`."""
    status: str = result["status"]
    if status == "error" and str(result.get("error_output", "")).startswith(UNSCORED_MARKER):
        return "unscored"
    return status


def check_sanity_report(report: dict[str, Any]) -> None:
    """Check that the sanity run scored its four known mutants correctly.

    Fail unless the known-unkillable mutant survived, the fixture-killable one was
    zapped, the import-breaking one was zapped, and every mutant only a skipped test
    covers was unscored. A zap of the first means the runner counts non-kills as kills; a
    survival of the second means fixture-taking tests are not really running; an `error`
    for the third means a mutant that breaks loading is not counted as killed; anything
    but `unscored` for the last means a skip is being read as a verdict.
    """
    by_site = {(r["line_number"], r["description"]): resolve_status(r) for r in report["results"]}
    survivor = by_site.get(SANITY_MUST_SURVIVE)
    if survivor != "survived":
        raise MutationRunError(
            f"sanity check: the unkillable mutant {SANITY_MUST_SURVIVE} was reported "
            f"{survivor!r}, not 'survived' - the runner is scoring non-kills as kills"
        )
    killed = by_site.get(SANITY_MUST_BE_ZAPPED)
    if killed != "zapped":
        raise MutationRunError(
            f"sanity check: the mutant {SANITY_MUST_BE_ZAPPED}, killable only by a "
            f"fixture-taking test, was reported {killed!r}, not 'zapped'"
        )
    at_import = by_site.get(SANITY_MUST_BE_ZAPPED_AT_IMPORT)
    if at_import != "zapped":
        raise MutationRunError(
            f"sanity check: the mutant {SANITY_MUST_BE_ZAPPED_AT_IMPORT}, which stops the "
            f"module importing, was reported {at_import!r}, not 'zapped'"
        )
    skip_only = [
        status for (line, _), status in by_site.items() if line == SANITY_MUST_BE_UNSCORED_LINE
    ]
    if not skip_only or any(status != "unscored" for status in skip_only):
        raise MutationRunError(
            f"sanity check: the mutants on line {SANITY_MUST_BE_UNSCORED_LINE}, covered only "
            f"by a skipped test, were reported {skip_only}, not all 'unscored' - the run is "
            "reading skipped tests as a verdict"
        )


def _toml_value(key: str, value: object) -> str:
    """`value` as TOML. JSON's scalars and arrays are valid TOML; a table is not."""
    if isinstance(value, dict):
        raise MutationRunError(f"sanity check: cannot copy the nested gremlins setting {key!r}")
    return json.dumps(value)


def _table(document: dict[str, Any], dotted: str) -> dict[str, Any]:
    """The TOML table at a dotted path such as `tool.pytest.ini_options`; empty if absent."""
    for key in dotted.split("."):
        document = document.get(key, {})
    return document


def sanity_pyproject(repo_pyproject: dict[str, Any]) -> str:
    """Build the sanity project's pyproject.toml from the repository's own.

    It carries the repository's gremlins settings and pytest addopts. A setting that
    changes how mutants run (`workers`, `cache`, `-n` in addopts) must reach the sanity run
    too, or the check passes on a setup the real runs do not use. `paths` is left out:
    the run names its own target.
    """
    addopts = _table(repo_pyproject, "tool.pytest.ini_options").get("addopts", "")
    lines = ["[tool.pytest.ini_options]", 'pythonpath = ["."]']
    lines.append(f"addopts = {_toml_value('addopts', addopts)}")
    lines.append("[tool.pytest-gremlins]")
    for key, value in _table(repo_pyproject, "tool.pytest-gremlins").items():
        if key != "paths":
            lines.append(f"{key} = {_toml_value(key, value)}")
    return "\n".join(lines) + "\n"


def run_sanity_check() -> None:
    """Run pytest-gremlins on the sanity project the way `run_mutants` does and check it."""
    repo_pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="mutation_sanity_") as tmp:
        project = Path(tmp)
        files = {**SANITY_FILES, "pyproject.toml": sanity_pyproject(repo_pyproject)}
        for name, content in files.items():
            (project / name).write_text(content, encoding="utf-8", newline="\n")
        command = [
            *PYTEST_PREFIX[:2],
            "--project",
            str(REPO_ROOT),
            *PYTEST_PREFIX[2:],
            "--gremlins",
            f"--gremlin-targets={SANITY_TARGET}",
            "--gremlin-report=json",
            "test_target.py",
            "-q",
        ]
        try:
            result = subprocess.run(
                command, check=False, cwd=project, env=_run_env(), capture_output=True
            )
        except OSError as error:
            raise MutationRunError(
                f"sanity check: could not start {command[0]}: {error}"
            ) from error
        report_path = project / "coverage" / "gremlins" / "gremlins.json"
        try:
            report = read_report(report_path, result.returncode)
        except MutationRunError as e:
            stderr = result.stderr.decode(errors="replace").strip().splitlines()
            raise MutationRunError(
                f"sanity check: {e} ({stderr[-1] if stderr else 'no stderr'})"
            ) from e
        check_sanity_report(report)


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
    try:
        report: Any = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:  # JSONDecodeError and UnicodeDecodeError
        raise MutationRunError(f"the report {path} cannot be read as JSON: {error}") from error
    if not isinstance(report, dict):
        raise MutationRunError(f"the report {path} is not a JSON object")
    if "results" not in report:
        raise MutationRunError(f"the report {path} has no `results`")
    results = report["results"]
    if not isinstance(results, list) or not all(
        isinstance(result, dict) and "status" in result for result in results
    ):
        raise MutationRunError(
            f"the report {path} has a `results` that is not a list, or a result without `status`"
        )
    return report


def _site(result: dict[str, Any]) -> tuple[str, int]:
    """The source file and the mutant's number in it, which together name one mutant."""
    try:
        file_path, gremlin_id = result["file_path"], result["gremlin_id"]
    except KeyError as error:
        raise MutationRunError(f"a report result has no {error}: {result!r}") from error
    try:
        file = Path(file_path).relative_to(REPO_ROOT).as_posix()
    except ValueError as error:
        raise MutationRunError(
            f"the report names {file_path}, which is not under {REPO_ROOT}"
        ) from error
    return file, _gremlin_number(gremlin_id)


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
    command = [
        *PYTEST_PREFIX,
        "--gremlins",
        f"--gremlin-targets={','.join(numbers)}",
        "--gremlin-report=json",
        *tests,
        "-q",
    ]
    try:
        result = subprocess.run(
            command,
            check=False,
            cwd=REPO_ROOT,
            env={**_run_env(), "GREMLINS_CHOSEN_FILE": str(chosen_file)},
        )
    except OSError as error:
        raise MutationRunError(f"could not start {command[0]}: {error}") from error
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


#: The hash of the source file's absolute path inside a gremlin ID (`chords_b714_g046`).
_PATH_HASH_RE = re.compile(r"_[0-9a-f]{4}(?=_g\d+$)")


def write_evidence(target: str, merged: dict[str, Any]) -> Path:
    """Write the committed record for module `target`: counts, plus every mutant not zapped.

    Timings and per-mutant selected-test lists are dropped - the first is not
    reproducible, the second is the bulk. `file_path` is dropped too: the plugin records
    it as an absolute path, which differs per checkout, and the hash of that path is cut
    out of each gremlin ID. Everything kept is deterministic, so the file is diffable and
    a re-run either reproduces it or shows what moved. `source` is the mutated line's text:
    it finds the mutant again after an edit above it has shifted `line_number`.
    """
    try:
        text = (REPO_ROOT / module_path(target)).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise MutationRunError(f"cannot read {module_path(target)}: {error}") from error
    # Git, `ast` and the plugin end a line only at "\n"; `splitlines` also splits at form feed.
    source_lines = text.split("\n")
    not_zapped = [
        {
            "gremlin_id": _PATH_HASH_RE.sub("", result["gremlin_id"]),
            "status": result["status"],
            "line_number": result["line_number"],
            "source": source_lines[result["line_number"] - 1].strip(),
            "operator": result["operator"],
            "description": result["description"],
        }
        for result in merged["results"]
        if result["status"] != "zapped"
    ]
    not_zapped.sort(key=lambda entry: str(entry["gremlin_id"]))
    record = {"target": target, "summary": merged["summary"], "not_zapped": not_zapped}
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    path = EVIDENCE_DIR / f"{target}.json"
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    return path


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


_HUNK_RE = re.compile(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", re.MULTILINE)


def changed_lines(diff: str) -> set[int]:
    """The new file's line numbers that a `git diff --unified=0` of one file adds or edits."""
    lines: set[int] = set()
    for start, count in _HUNK_RE.findall(diff):
        lines.update(range(int(start), int(start) + int(count or 1)))
    return lines


def _git(*args: str) -> str:
    """The output of a git command in the repository, refused if git fails."""
    try:
        result = subprocess.run(
            ["git", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            cwd=REPO_ROOT,
        )
    except OSError as error:
        raise MutationRunError(f"could not start git: {error}") from error
    if result.returncode != 0:
        raise MutationRunError(f"git {args[0]} failed: {result.stderr.strip()}")
    return result.stdout


def module_changes(module: str, ref: str) -> set[int]:
    """The lines of `module` changed since it left `ref`, without blank and comment lines.

    A file that is new, renamed or not yet added to git counts as changed on every line.
    """
    path = module_path(module)
    try:
        text = (REPO_ROOT / path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise MutationRunError(f"cannot read {path}: {error}") from error
    # Git and `ast` end a line only at "\n"; `splitlines` also splits at form feed and others.
    source = text.split("\n")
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
    clean = 0
    for path in records:
        if not path.exists():
            continue
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            clean += record["summary"]["unresolved"] == 0
        except (OSError, ValueError, KeyError, TypeError) as error:  # ValueError: JSON, UTF-8
            raise MutationRunError(f"cannot read the record {path}: {error!r}") from error
    return clean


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


def _append_to_summary(text: str) -> None:
    """Add `text` to the job's summary page; do nothing outside a GitHub job."""
    page = os.environ.get("GITHUB_STEP_SUMMARY")
    if page is not None:
        with Path(page).open("a", encoding="utf-8", newline="\n") as summary:
            summary.write(text)


def report_to_github(headline: str, survivors: Sequence[Survivor]) -> None:
    """In a GitHub job, print each survivor as a warning and write the job's summary page.

    A committed record that cannot be read does not stop this: the page lists the survivors
    and says which record it could not read, in place of the count of clean records.
    """
    if os.environ.get("GITHUB_STEP_SUMMARY") is None:
        return
    for survivor in survivors:
        print(_annotation(survivor))
    lines = ["## Mutation check", "", headline, ""]
    lines += [
        f"- `{module_path(s.mutant.module)}:{s.line}`: `{s.mutant.before}` -> `{s.mutant.after}`"
        for s in survivors
    ]
    try:
        clean = clean_records()
    except MutationRunError as error:
        lines += ["", f"The records of the pure-core modules could not be read: {error}"]
    else:
        lines += [
            "",
            f"{clean} of {len(PURE_CORE)} pure-core modules have a record with no survivors.",
        ]
        if clean == len(PURE_CORE):
            lines.append("The first condition for blocking a merge on a survivor is met.")
    _append_to_summary("\n".join(lines) + "\n")


def report_failure(message: str) -> None:
    """Show why the check could not run: an error line, and the summary page in a GitHub job.

    The error line is printed in every case, because `report_to_github` returns at once when
    there is no summary page.
    """
    print(f"::error::{_escaped(message)}")
    _append_to_summary(f"## Mutation check\n\nThe check could not run: {message}\n")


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


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    """Read the command line."""
    parser = argparse.ArgumentParser(
        description="Mutation-test song-sheets' pure core with pytest-gremlins."
    )
    parser.add_argument("modules", nargs="*", help="pure-core modules; `pkg.*` for a package")
    parser.add_argument(
        "--tests",
        action="append",
        help="replace the default tests with this path or glob; repeatable, one module only",
    )
    parser.add_argument(
        "--function",
        action="append",
        default=[],
        help="try only the mutants inside this function (`name` or `Class.method`); repeatable",
    )
    parser.add_argument(
        "--changed-since",
        metavar="REF",
        help="try only the mutants on lines changed since REF, for example origin/main",
    )
    parser.add_argument("--list", action="store_true", help="list the pure core and exit")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the named modules and return the exit code: 0 passed, 3 a survivor, 2 untrusted."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.list:
        for module, patterns in PURE_CORE.items():
            print(f"{module}: {' '.join(patterns)}")
        return PASSED
    try:
        modules = resolve_modules(args.modules)
        if args.changed_since is not None:
            if args.tests or args.function:
                raise MutationRunError("--changed-since takes neither --tests nor --function")
            return run_changed(modules, args.changed_since)
        if (args.tests or args.function) and len(modules) != 1:
            raise MutationRunError("--tests and --function need exactly one module")
        subsets = {
            module: expand_subset(args.tests or PURE_CORE[module], REPO_ROOT) for module in modules
        }
        run_sanity_check()
    except MutationRunError as e:
        print(f"MUTATION RUN ERROR: {e}", file=sys.stderr)
        return UNTRUSTED

    record = args.tests is None
    codes = {m: run_target(m, subsets[m], args.function, record=record) for m in modules}
    for module, code in codes.items():
        if code != PASSED:
            print(f"{'UNTRUSTED' if code == UNTRUSTED else 'SURVIVORS'}: {module}", file=sys.stderr)
    return worst(codes.values())


if __name__ == "__main__":
    # A survivor's code can hold a character that Windows' own encoding lacks.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    raise SystemExit(main())
