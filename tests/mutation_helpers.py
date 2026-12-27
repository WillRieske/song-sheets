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
    tests_seen: list[list[str]] | None = None,
) -> list[list[driver.Mutant]]:
    """Replace `run_mutants` with a stand-in that scores each chosen mutant by rule.

    A mutant's status is `statuses[its code after the change]`, else `by_module[its module]`,
    else `zapped`. `unscored` is given as the plugin gives it: an `error` whose output starts
    with `UNSCORED_MARKER`. The stand-in's report goes through `score_report`, as a real
    run's does. Return the list that collects the `chosen` argument of every call. If
    `tests_seen` is given, the `tests` argument of every call is added to it too.
    """
    runs: list[list[driver.Mutant]] = []

    def run(chosen: Sequence[driver.Mutant], tests: Sequence[str], out_dir: Path) -> dict[str, Any]:
        runs.append(list(chosen))
        if tests_seen is not None:
            tests_seen.append(list(tests))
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
