"""On-demand mutation testing of song-sheets' pure core with pytest-gremlins.

Usage (wrap it in run_lock, like any pytest run in this repository)::

    uv run python scripts/mutation_run.py                       # every pure-core module
    uv run python scripts/mutation_run.py songsheets.chords      # one module
    uv run python scripts/mutation_run.py "songsheets.compose.*" # a package's modules
    uv run python scripts/mutation_run.py songsheets.chords --tests "tests/unit/test_chords*.py"
    uv run python scripts/mutation_run.py songsheets.chords --function transpose
    uv run python scripts/mutation_run.py --list

Only the pure core (PURE_CORE) can be named: modules with no I/O, whose tests are fast and
whose mutants a unit test can kill. Each has a default test subset; `--tests` replaces it
for a single module. `--function` (repeatable, `name` or `Class.method`) narrows the
verdict to mutants inside those functions; the whole module is still mutated, because
pytest-gremlins mutates whole files.

Ported from notes-manager's mutation gate (scripts/mutation_gate_run.py there), with its
reasons:

pytest-gremlins builds one subprocess command line containing every selected test's node
ID for its coverage pre-scan. Windows caps a CreateProcess command line around 32767
characters, so a large parametrized subset cannot fit in one pytest invocation. This
driver collects each target's test subset into concrete node IDs, splits them into chunks
under a safe character budget, and runs pytest-gremlins once per chunk. A mutant counts
as zapped if ANY chunk's run killed it, unscored if no chunk killed it and some chunk's
tests skipped, and survived only when every chunk that ran reported it surviving.

The driver fails loudly rather than quietly: a survivor, a subset that collected no tests,
a chunk whose pytest died without writing a report, and a chunk whose tests fail before
any mutation (every mutant would then count as killed) each exit non-zero.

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
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Sequence
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]

CHAR_BUDGET = 20000  # headroom under Windows' ~32K argv limit for the fixed prefix args

#: Every pytest this driver launches. `--no-testmon` is not optional: pyproject's addopts
#: enables testmon, and a narrowed chunk reports a killable mutant as survived.
PYTEST_PREFIX = ["uv", "run", "pytest", "--no-testmon", "-p", "gremlins_full_pytest"]

#: `-p gremlins_full_pytest` resolves against this directory.
SCRIPTS_DIR = REPO_ROOT / "scripts"

# pytest-gremlins' JSON report path is hardcoded to <rootdir>/coverage/gremlins/gremlins.json
# - --gremlins-html-dir only controls the HTML report. That rootdir is this repository,
# which pytest finds by walking up to pyproject.toml, so anchor on the repository rather
# than on whatever directory the driver happened to be invoked from: read the report
# relative to the cwd instead and every chunk silently reports zero.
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
        "tests/unit/test_frozen_dataclasses.py",
    ),
    "songsheets.compose.combined": (
        "tests/unit/test_compose_combined_*.py",
        "tests/unit/test_compare_documents.py",
        "tests/unit/test_frozen_dataclasses.py",
    ),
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

# pytest-gremlins' full status vocabulary (GremlinResultStatus in its reporting/results.py),
# plus `unscored` (see `UNSCORED_MARKER`). Ranked so that merging chunk reports can never
# let a weaker signal hide a stronger one: a mutant zapped by any chunk is dead, and a
# mutant that survived any chunk is reported as survived even if another chunk errored or
# timed out on it. The original merge kept the first non-zapped status it saw, so an
# `error` masked a `survived`. `unscored` outranks `survived`: if one chunk's tests missed
# the mutant but another chunk's tests skipped, nobody knows whether those would have
# killed it.
STATUS_RANK = {"zapped": 5, "unscored": 4, "survived": 3, "error": 2, "timeout": 1, "pardoned": 0}

#: scripts/gremlins_full_pytest.py reports a passing mutant run that skipped tests as an
#: `error` whose output starts with this, because a skipped test cannot kill a mutant. It
#: must match that module's UNSCORED_MARKER.
UNSCORED_MARKER = "UNSCORED:"

# The only two outcomes that do not fail the run. `pardoned` is an inline
# `# gremlin: pardon[equivalent] why` in the source - a deliberate, reviewable triage decision.
# `error` and `timeout` are not passes: they mean the mutant was never scored.
RESOLVED = frozenset({"zapped", "pardoned"})

COLLECTED_RE = re.compile(r"^(\d+) tests? collected")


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


def keep_lines(report: dict[str, Any], lines: set[int]) -> dict[str, Any]:
    """`report` with only the results whose mutant sits on one of `lines`."""
    results = [r for r in report.get("results", []) if r["line_number"] in lines]
    return {**report, "results": results}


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
    ),
    "test_target.py": (
        "import pytest\n"
        "from target import always_true, double, is_big\n\n\n"
        "@pytest.fixture\ndef value():\n    return 11\n\n\n"
        "def test_big(value):\n    assert is_big(value)\n\n\n"
        "def test_true(value):\n    assert always_true(value)\n\n\n"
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
    too, or the check passes on a setup the real chunks do not use. `paths` is left out:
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
    """Run pytest-gremlins on the sanity project the way `run_chunk` does and check it."""
    repo_pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="mutation_sanity_") as tmp:
        project = Path(tmp)
        files = {**SANITY_FILES, "pyproject.toml": sanity_pyproject(repo_pyproject)}
        for name, content in files.items():
            (project / name).write_text(content, encoding="utf-8", newline="\n")
        result = subprocess.run(
            [
                *PYTEST_PREFIX[:2],
                "--project",
                str(REPO_ROOT),
                *PYTEST_PREFIX[2:],
                "--gremlins",
                f"--gremlin-targets={SANITY_TARGET}",
                "--gremlin-report=json",
                "test_target.py",
                "-q",
            ],
            check=False,
            cwd=project,
            env=_run_env(),
            capture_output=True,
        )
        report_path = project / "coverage" / "gremlins" / "gremlins.json"
        try:
            report = read_chunk_report(report_path, result.returncode)
        except MutationRunError as e:
            stderr = result.stderr.decode(errors="replace").strip().splitlines()
            raise MutationRunError(
                f"sanity check: {e} ({stderr[-1] if stderr else 'no stderr'})"
            ) from e
        check_sanity_report(report)


def _run_env() -> dict[str, str]:
    existing = os.environ.get("PYTHONPATH")
    path = str(SCRIPTS_DIR) if not existing else f"{SCRIPTS_DIR}{os.pathsep}{existing}"
    return {**os.environ, "PYTHONPATH": path}


def _is_node_id(line: str) -> bool:
    """Say whether a --collect-only output line is a node ID.

    A collected node ID is unindented and contains `::`; tracebacks and warning text
    are indented, which is what keeps them out. This parse is not a stable pytest
    contract - `parse_collected` checks it against pytest's own count rather than
    trusting it.
    """
    return "::" in line and not line.startswith((" ", "\t"))


def parse_collected(stdout: str, returncode: int) -> list[str]:
    """Return the node IDs in `--collect-only` output, refusing one that failed or is empty."""
    if returncode != 0:
        raise MutationRunError(f"pytest --collect-only exited {returncode}")
    node_ids = [line for line in stdout.splitlines() if _is_node_id(line)]
    if not node_ids:
        raise MutationRunError(
            "the test subset collected no tests - a pinned test file has been renamed, "
            "moved, or deleted"
        )
    declared: int | None = None
    for line in stdout.splitlines():
        match = COLLECTED_RE.match(line)
        if match:
            declared = int(match.group(1))
    if declared is None:
        raise MutationRunError(
            "pytest printed no 'N tests collected' line to check the parse against"
        )
    if declared != len(node_ids):
        raise MutationRunError(
            f"parsed {len(node_ids)} node IDs but pytest collected {declared} - the "
            "--collect-only output format has changed, or the run deselected tests"
        )
    return node_ids


def collect_node_ids(subset: list[str]) -> list[str]:
    """Return the node ID of every test pytest collects from the `subset` files."""
    result = subprocess.run(
        [*PYTEST_PREFIX, *subset, "--collect-only", "-q"],
        capture_output=True,
        text=True,
        check=False,
        cwd=REPO_ROOT,
        env=_run_env(),
    )
    return parse_collected(result.stdout, result.returncode)


def chunk_node_ids(node_ids: list[str], budget: int) -> list[list[str]]:
    """Split node IDs, in order, into chunks of at most `budget` command-line characters."""
    chunks: list[list[str]] = []
    current: list[str] = []
    length = 0
    for node_id in node_ids:
        if current and length + len(node_id) + 1 > budget:
            chunks.append(current)
            current, length = [], 0
        current.append(node_id)
        length += len(node_id) + 1
    if current:
        chunks.append(current)
    return chunks


def read_chunk_report(path: Path, returncode: int) -> dict[str, Any]:
    """A chunk's report, refused unless the chunk ran and its tests passed unmutated.

    A chunk that wrote no report did not run. Returning an empty result set here - as
    this used to - makes a dead subprocess indistinguishable from a clean chunk, and a
    target whose every chunk died reports `0 gremlins, 0 zapped, 0 survived` and passes.

    A chunk whose pytest exited non-zero had a test failing before any mutation (the
    outer run exits 0 with survivors). Every mutant run then fails on that test and is
    scored zapped, so the report reads as a clean sweep and means nothing.
    """
    if not path.exists():
        raise MutationRunError(
            f"pytest --gremlins exited {returncode} without writing {path} - the chunk did not run"
        )
    if returncode != 0:
        raise MutationRunError(
            f"pytest --gremlins exited {returncode}: a test in the subset fails without any "
            "mutation, so every mutant it reaches would count as killed"
        )
    report: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return report


def run_chunk(target: str, node_ids: list[str], report_dir: Path) -> dict[str, Any]:
    """Mutate `target` against one chunk of tests; return its report and copy it to `report_dir`."""
    report_dir.mkdir(parents=True, exist_ok=True)
    FIXED_JSON_REPORT_PATH.unlink(missing_ok=True)
    result = subprocess.run(
        [
            *PYTEST_PREFIX,
            "--gremlins",
            f"--gremlin-targets={target}",
            "--gremlin-report=json",
            *node_ids,
            "-q",
        ],
        check=False,
        cwd=REPO_ROOT,
        env=_run_env(),
    )
    # Copy the report aside before the next chunk's run overwrites the fixed path.
    chunk_report = read_chunk_report(FIXED_JSON_REPORT_PATH, result.returncode)
    (report_dir / "gremlins.json").write_text(json.dumps(chunk_report, indent=2), encoding="utf-8")
    return chunk_report


def _mutant_sites(report: dict[str, Any]) -> dict[str, tuple[Any, ...]]:
    return {
        r["gremlin_id"]: (r["line_number"], r["operator"], r["description"])
        for r in report.get("results", [])
    }


def check_chunks_agree(reports: list[dict[str, Any]]) -> None:
    """Refuse chunk reports that disagree on which mutants exist.

    Every chunk mutates the same target, so every chunk must report the same mutants,
    each at the same site. Merging by ID otherwise lets one chunk's kill of one mutant
    stand for another chunk's survivor that happens to share its ID.
    """
    if not reports:
        return
    first = _mutant_sites(reports[0])
    for index, report in enumerate(reports[1:], start=2):
        sites = _mutant_sites(report)
        if sites != first:
            differing = sorted(set(first.items()) ^ set(sites.items()))[:3]
            raise MutationRunError(
                f"chunk {index} reported different mutants from chunk 1 (for example "
                f"{differing}) - the chunks did not mutate the same target the same way"
            )


def merge_reports(reports: list[dict[str, Any]]) -> dict[str, Any]:
    check_chunks_agree(reports)
    by_id: dict[str, dict[str, Any]] = {}
    for report in reports:
        for raw in report.get("results", []):
            status = resolve_status(raw)
            result = {**raw, "status": status}
            if status not in STATUS_RANK:
                raise MutationRunError(
                    f"unknown gremlin status {status!r} for {result['gremlin_id']} - "
                    "pytest-gremlins' status vocabulary has changed and this merge would "
                    "count the mutant in the total and in no bucket"
                )
            previous = by_id.get(result["gremlin_id"])
            if previous is None or STATUS_RANK[status] > STATUS_RANK[previous["status"]]:
                by_id[result["gremlin_id"]] = result
    merged = list(by_id.values())
    counts = dict.fromkeys(STATUS_RANK, 0)
    for result in merged:
        counts[result["status"]] += 1
    summary: dict[str, int] = {
        "total": len(merged),
        **counts,
        "unresolved": sum(n for status, n in counts.items() if status not in RESOLVED),
    }
    return {"summary": summary, "results": merged}


def run_verdict(summary: dict[str, int]) -> int:
    """Return the exit code for one target.

    It is 0 only when the target produced mutants and every one of them is zapped or
    explicitly pardoned.

    Zero mutants is a failure, not a clean sweep - it means the target was never mutated,
    which is what a subset pointing at a renamed test file used to look like.
    """
    if summary["total"] == 0:
        return 1
    return 1 if summary["unresolved"] else 0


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
    source_lines = (REPO_ROOT / module_path(target)).read_text(encoding="utf-8").splitlines()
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


def run_target(module: str, subset: list[str], functions: Sequence[str], *, record: bool) -> int:
    """Mutation-test one module against `subset`, print the result, and return its exit code.

    The code is 0 only when the module produced mutants and every one is zapped or
    pardoned. With `record`, the known survivors go to docs/mutation/<module>.json; a run
    narrowed by `functions` never writes them, because it scores only part of the module.
    """
    target = module_path(module)
    try:
        node_ids = collect_node_ids(subset)
        chunks = chunk_node_ids(node_ids, CHAR_BUDGET)
        print(
            f"{module}: {len(node_ids)} tests in subset, "
            f"split into {len(chunks)} chunk(s) to stay under Windows' argv limit"
        )

        out_dir = COVERAGE_DIR / module
        reports: list[dict[str, Any]] = []
        for index, node_id_chunk in enumerate(chunks):
            print(f"  chunk {index + 1}/{len(chunks)}: {len(node_id_chunk)} tests")
            reports.append(run_chunk(target, node_id_chunk, out_dir / f"chunk_{index}"))

        if functions:
            source = (REPO_ROOT / target).read_text(encoding="utf-8")
            lines = function_lines(source, functions)
            reports = [keep_lines(report, lines) for report in reports]
            print(f"  narrowed to mutants in: {', '.join(functions)}")

        merged = merge_reports(reports)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "merged.json").write_text(json.dumps(merged, indent=2), encoding="utf-8")

        summary = merged["summary"]
        print(
            f"  merged: {summary['total']} gremlins, {summary['zapped']} zapped, "
            f"{summary['survived']} survived, {summary['unscored']} unscored, "
            f"{summary['error']} error, {summary['timeout']} timeout, "
            f"{summary['pardoned']} pardoned"
        )
        if summary["unscored"]:
            print(
                f"  {summary['unscored']} mutant(s) unscored: no test failed, but a test "
                "that ran against them skipped, so nobody can say whether they survive"
            )
        never_scored = summary["error"] + summary["timeout"] + summary["unscored"]
        if summary["total"] == 0 or never_scored:
            print("  known survivors not recorded: this run did not score every mutant")
        elif record and not functions:
            evidence = write_evidence(module, merged)
            print(f"  known survivors recorded in: {evidence.relative_to(REPO_ROOT).as_posix()}")
        else:
            print(
                "  known survivors not recorded: this run used a custom test subset or --function"
            )
        if summary["total"] == 0:
            print("  no mutants: nothing in the module (or the named functions) was mutated")
        for result in merged["results"]:
            if result["status"] not in RESOLVED:
                print(
                    f"    {result['status'].upper()} {result['gremlin_id']}  "
                    f"{target}:{result['line_number']}  "
                    f"{result['operator']}: {result['description']}"
                )

        verdict = run_verdict(summary)
        print(f"  {'PASS' if verdict == 0 else 'FAIL'}: {module}")
        return verdict
    except MutationRunError as e:
        print(f"MUTATION RUN ERROR: {module}: {e}", file=sys.stderr)
        print(f"  FAIL: {module}")
        return 1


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
        help="narrow the verdict to this function (`name` or `Class.method`); repeatable",
    )
    parser.add_argument("--list", action="store_true", help="list the pure core and exit")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the named modules and return the exit code: 0 only when every one passes."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.list:
        for module, patterns in PURE_CORE.items():
            print(f"{module}: {' '.join(patterns)}")
        return 0
    try:
        modules = resolve_modules(args.modules)
        if (args.tests or args.function) and len(modules) != 1:
            raise MutationRunError("--tests and --function need exactly one module")
        subsets = {
            module: expand_subset(args.tests or PURE_CORE[module], REPO_ROOT) for module in modules
        }
        run_sanity_check()
    except MutationRunError as e:
        print(f"MUTATION RUN ERROR: {e}", file=sys.stderr)
        return 1

    record = args.tests is None
    failed = [m for m in modules if run_target(m, subsets[m], args.function, record=record) != 0]
    if failed:
        print(f"FAILED - {len(failed)} module(s): {' '.join(failed)}", file=sys.stderr)
        return 1
    print(f"PASSED - {len(modules)} module(s), every mutant zapped or pardoned")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
