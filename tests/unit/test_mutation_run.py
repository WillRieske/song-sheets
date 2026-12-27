"""Tests of scripts/mutation_run.py and scripts/gremlins_full_pytest.py.

Ported with the scripts from notes-manager's mutation gate, where the driver once returned
success on a survivor, on a subset that collected nothing, and on a chunk whose pytest
subprocess died without writing a report - three ways for a "zero survivors" verdict to
mean nothing at all. Each of those paths is held down here by a test that fails if the
path stops failing.
"""

from __future__ import annotations

import dataclasses
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DRIVER_PATH = REPO_ROOT / "scripts" / "mutation_run.py"


def _driver() -> ModuleType:
    """Load the driver script by path, under the name `mutation_run`."""
    spec = importlib.util.spec_from_file_location("mutation_run", DRIVER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


driver = _driver()

COLLECT_OUTPUT = """tests/unit/test_chords.py::test_a
tests/unit/test_chords.py::test_b

2 tests collected in 0.11s
"""


def _result(gremlin_id: str, status: str) -> dict[str, Any]:
    """Return one gremlins result for the given mutant id and status."""
    return {
        "gremlin_id": gremlin_id,
        "file_path": "chords.py",
        "line_number": 1,
        "status": status,
        "operator": "comparison",
        "description": "== to !=",
    }


class TestChunkNodeIds:
    def test_chunks_stay_under_the_character_budget(self) -> None:
        """When the node ids exceed the budget, chunk_node_ids should keep each chunk within it.

        Function under test: :func:`scripts.mutation_run.chunk_node_ids`

        Two hundred node ids chunked at a 500-character budget give at least one chunk, and every
        chunk, joined with spaces, is at most 500 characters long.
        """
        # Arrange
        node_ids = [f"tests/unit/test_x.py::test_{n}" for n in range(200)]
        # Act
        chunks = driver.chunk_node_ids(node_ids, 500)
        # Assert
        assert chunks
        for chunk in chunks:
            assert len(" ".join(chunk)) <= 500

    def test_chunking_loses_no_node_id_and_preserves_order(self) -> None:
        """When node ids are chunked, chunk_node_ids should lose none and keep their order.

        Function under test: :func:`scripts.mutation_run.chunk_node_ids`

        Flattening the chunks of 200 node ids chunked at a 500-character budget gives back the input
        list exactly.
        """
        # Arrange
        node_ids = [f"tests/unit/test_x.py::test_{n}" for n in range(200)]
        # Act
        chunks = driver.chunk_node_ids(node_ids, 500)
        # Assert
        assert [node_id for chunk in chunks for node_id in chunk] == node_ids

    def test_a_node_id_longer_than_the_budget_still_gets_a_chunk(self) -> None:
        """When one node id is longer than the budget, chunk_node_ids should still give it a chunk.

        Function under test: :func:`scripts.mutation_run.chunk_node_ids`

        It cannot be split, and dropping it would silently shrink the test subset.

        A node id with a 100-character tail against a budget of 10 comes back as a one-element chunk
        of its own.
        """
        # Arrange
        long_id = "tests/unit/test_x.py::test_" + "a" * 100
        # Act & Assert
        assert driver.chunk_node_ids([long_id], 10) == [[long_id]]

    def test_no_tests_means_no_chunks(self) -> None:
        """When there are no node ids, chunk_node_ids should return no chunks.

        Function under test: :func:`scripts.mutation_run.chunk_node_ids`
        """
        assert driver.chunk_node_ids([], 500) == []


class TestParseCollected:
    def test_node_ids_come_from_the_collect_output(self) -> None:
        """When pytest's collect output lists node ids, parse_collected should return them.

        Function under test: :func:`scripts.mutation_run.parse_collected`

        The output is two node-id lines, a blank line and `2 tests collected in 0.11s`, with exit
        code 0; the result is the two node ids in order.
        """
        assert driver.parse_collected(COLLECT_OUTPUT, 0) == [
            "tests/unit/test_chords.py::test_a",
            "tests/unit/test_chords.py::test_b",
        ]

    def test_a_subset_that_collected_nothing_is_refused(self) -> None:
        """When the subset collected no tests, parse_collected should raise MutationRunError.

        Function under test: :func:`scripts.mutation_run.parse_collected`

        Rename a pinned test file and the target silently became a no-op reporting zero
        survivors - indistinguishable, at exit code 0, from a target that swept clean.

        The output is `no tests ran in 0.01s` with exit code 0.
        """
        with pytest.raises(driver.MutationRunError, match="collected no tests"):
            driver.parse_collected("\nno tests ran in 0.01s\n", 0)

    def test_a_failed_collect_run_is_refused(self) -> None:
        """When the collect run exited non-zero, parse_collected should raise MutationRunError.

        Function under test: :func:`scripts.mutation_run.parse_collected`

        Otherwise valid collect output with exit code 4 is refused, and the error says the run
        exited 4.
        """
        with pytest.raises(driver.MutationRunError, match="exited 4"):
            driver.parse_collected(COLLECT_OUTPUT, 4)

    def test_a_parse_that_disagrees_with_pytests_own_count_is_refused(self) -> None:
        """When the parse disagrees with pytest's own count, parse_collected should raise.

        Function under test: :func:`scripts.mutation_run.parse_collected`

        The node-ID parse keys on `::`, which is not a stable pytest contract. Checking it
        against pytest's own reported total turns a format change into a loud failure rather
        than a quietly shrunk subset.

        Two node ids are listed but the reported total is changed to `3 tests`; the error is a
        MutationRunError saying the output format has changed.
        """
        with pytest.raises(driver.MutationRunError, match="output format has changed"):
            driver.parse_collected(COLLECT_OUTPUT.replace("2 tests", "3 tests"), 0)

    def test_output_without_pytests_own_count_is_refused(self) -> None:
        """When the output has no count line, parse_collected should refuse it.

        Function under test: :func:`scripts.mutation_run.parse_collected`

        The node IDs are there, but nothing shows that they are all of them.
        """
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match="N tests collected"):
            driver.parse_collected("tests/unit/test_chords.py::test_a\n", 0)


class TestReadChunkReport:
    def test_a_chunk_that_wrote_no_report_is_refused(self, tmp_path: Path) -> None:
        """When a chunk wrote no report, read_chunk_report should raise MutationRunError.

        Function under test: :func:`scripts.mutation_run.read_chunk_report`

        A dead pytest subprocess and a chunk with nothing to report were the same value:
        both returned an empty result set, so a target whose every chunk died reported
        0 gremlins, 0 zapped, 0 survived - and passed.

        The report file does not exist and pytest exited 1; the error says the chunk did not run.
        """
        with pytest.raises(driver.MutationRunError, match="did not run"):
            driver.read_chunk_report(tmp_path / "gremlins.json", 1)

    def test_a_written_report_is_read_back(self, tmp_path: Path) -> None:
        """When a chunk wrote a report, read_chunk_report should return its contents.

        Function under test: :func:`scripts.mutation_run.read_chunk_report`

        A report holding one zapped result `g001` is written and read with exit code 0; the first
        result's gremlin id is `g001`.
        """
        # Arrange
        path = tmp_path / "gremlins.json"
        path.write_text(json.dumps({"results": [_result("g001", "zapped")]}), encoding="utf-8")
        # Act & Assert
        assert driver.read_chunk_report(path, 0)["results"][0]["gremlin_id"] == "g001"

    def test_a_chunk_whose_tests_fail_before_mutation_is_refused(self, tmp_path: Path) -> None:
        """When a chunk's tests fail before mutation, read_chunk_report should refuse it.

        Function under test: :func:`scripts.mutation_run.read_chunk_report`

        A test failing with no mutant active fails every mutant run too, so each mutant
        reads as zapped and the target passes - including mutants nothing can kill.

        A valid report with one zapped result is read with exit code 1; the error says the tests
        fail without any mutation.
        """
        # Arrange
        path = tmp_path / "gremlins.json"
        path.write_text(json.dumps({"results": [_result("g001", "zapped")]}), encoding="utf-8")
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match="fails without any mutation"):
            driver.read_chunk_report(path, 1)


def _no_report_written(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every subprocess the driver starts exit 0 and write nothing."""

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(command, 0, b"", b"")

    monkeypatch.setattr(driver.subprocess, "run", fake_run)


class TestRunChunk:
    def test_a_chunk_never_reads_the_report_an_earlier_chunk_left(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """When a chunk dies, run_chunk should not read the report an earlier chunk left.

        Function under test: :func:`scripts.mutation_run.run_chunk`

        Every chunk and target share one report path. A chunk that dies must not pick up
        the last one's report: that is a dead chunk passing as a clean one.

        A stale report with a zapped result sits at the fixed report path, and every subprocess
        exits 0 without writing anything; the error says the chunk did not run.
        """
        # Arrange
        stale = tmp_path / "gremlins.json"
        stale.write_text(json.dumps({"results": [_result("g001", "zapped")]}), encoding="utf-8")
        monkeypatch.setattr(driver, "FIXED_JSON_REPORT_PATH", stale)
        _no_report_written(monkeypatch)
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match="did not run"):
            driver.run_chunk("target.py", ["tests/test_x.py::test_a"], tmp_path / "out")


class TestRunSanityCheck:
    def test_a_sanity_run_that_wrote_no_report_fails_the_run(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the sanity run wrote no report, run_sanity_check should fail the run.

        Function under test: :func:`scripts.mutation_run.run_sanity_check`

        Every subprocess exits 0 and writes nothing; the MutationRunError message matches
        `sanity check: .*did not run`.
        """
        # Arrange
        _no_report_written(monkeypatch)
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match=r"sanity check: .*did not run"):
            driver.run_sanity_check()

    def test_a_sanity_run_whose_tests_fail_before_mutation_fails_the_run(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """When the sanity run's tests fail before mutation, run_sanity_check should fail the run.

        Function under test: :func:`scripts.mutation_run.run_sanity_check`

        The fake subprocess writes a sanity report (survived, zapped) under the working directory's
        `coverage/gremlins` folder and exits 1; the error says the tests fail without any mutation.
        """

        # Arrange
        def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
            report = Path(kwargs["cwd"]) / "coverage" / "gremlins" / "gremlins.json"
            report.parent.mkdir(parents=True)
            report.write_text(json.dumps(_sanity_report("survived", "zapped")), encoding="utf-8")
            return subprocess.CompletedProcess(command, 1, b"", b"")

        monkeypatch.setattr(driver.subprocess, "run", fake_run)
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match="fails without any mutation"):
            driver.run_sanity_check()

    def test_a_sanity_report_with_a_wrong_result_fails_the_run(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the sanity report holds a false kill, run_sanity_check should fail the run.

        Function under test: :func:`scripts.mutation_run.run_sanity_check`

        The run exits 0 and its report calls the unkillable mutant zapped.
        """

        # Arrange
        def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
            report = Path(kwargs["cwd"]) / "coverage" / "gremlins" / "gremlins.json"
            report.parent.mkdir(parents=True)
            report.write_text(json.dumps(_sanity_report("zapped", "zapped")), encoding="utf-8")
            return subprocess.CompletedProcess(command, 0, b"", b"")

        monkeypatch.setattr(driver.subprocess, "run", fake_run)
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match="scoring non-kills as kills"):
            driver.run_sanity_check()


class TestSanityPyproject:
    def test_the_sanity_project_carries_the_repositorys_gremlins_settings(self) -> None:
        """When the repository sets gremlins options, sanity_pyproject should carry them over.

        Function under test: :func:`scripts.mutation_run.sanity_pyproject`

        `workers = 2` in the repository once made the real runs bypass every correction
        while the sanity project, with its own pyproject, still passed.

        The repository settings hold pytest `addopts` of `-ra -n 2` and gremlins `paths`, `workers =
        2` and `cache = True`; the generated TOML keeps the `addopts` and the workers and cache
        settings, and leaves `paths` out.
        """
        # Act
        text = driver.sanity_pyproject(
            {
                "tool": {
                    "pytest": {"ini_options": {"addopts": "-ra -n 2"}},
                    "pytest-gremlins": {"paths": ["target.py"], "workers": 2, "cache": True},
                }
            }
        )
        # Assert
        loaded = tomllib.loads(text)
        assert loaded["tool"]["pytest"]["ini_options"]["addopts"] == "-ra -n 2"
        assert loaded["tool"]["pytest-gremlins"] == {"workers": 2, "cache": True}

    def test_a_nested_gremlins_setting_is_refused_rather_than_dropped(self) -> None:
        """When a gremlins setting is nested, sanity_pyproject should refuse it, not drop it.

        Function under test: :func:`scripts.mutation_run.sanity_pyproject`

        An `operators` table inside the gremlins settings raises a MutationRunError
        mentioning `nested`.
        """
        with pytest.raises(driver.MutationRunError, match="nested"):
            driver.sanity_pyproject({"tool": {"pytest-gremlins": {"operators": {"a": 1}}}})


class TestMergeReports:
    def test_chunks_that_disagree_on_a_mutants_site_are_refused(self) -> None:
        """When chunks disagree on a mutant's site, merge_reports should raise MutationRunError.

        Function under test: :func:`scripts.mutation_run.merge_reports`

        Merging by ID would let a kill of one mutant stand for a survivor of another.

        The second chunk gives mutant `g001` a different description (`> to >=`) from the first; the
        error says the chunks describe different mutants.
        """
        # Arrange
        moved = {**_result("g001", "survived"), "description": "> to >="}
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match="different mutants"):
            driver.merge_reports([{"results": [_result("g001", "zapped")]}, {"results": [moved]}])

    def test_chunks_that_disagree_on_which_mutants_exist_are_refused(self) -> None:
        """When chunks disagree on which mutants exist, merge_reports should raise MutationRunError.

        Function under test: :func:`scripts.mutation_run.merge_reports`

        The first chunk reports `g001` and the second reports `g001` and `g002`; the error says the
        chunks describe different mutants.
        """
        with pytest.raises(driver.MutationRunError, match="different mutants"):
            driver.merge_reports(
                [
                    {"results": [_result("g001", "zapped")]},
                    {"results": [_result("g001", "zapped"), _result("g002", "survived")]},
                ]
            )

    def test_a_mutant_zapped_in_any_chunk_is_zapped(self) -> None:
        """When any chunk zapped a mutant, merge_reports should count it zapped.

        Function under test: :func:`scripts.mutation_run.merge_reports`

        A mutant's killing test may land in a different chunk from tests that miss it.

        One chunk reports `g001` survived and the other zapped; the merged summary has one zapped
        and none unresolved.
        """
        # Act
        merged = driver.merge_reports(
            [
                {"results": [_result("g001", "survived")]},
                {"results": [_result("g001", "zapped")]},
            ]
        )
        # Assert
        assert merged["summary"]["zapped"] == 1
        assert merged["summary"]["unresolved"] == 0

    def test_an_error_in_one_chunk_cannot_hide_a_survivor_in_another(self) -> None:
        """When one chunk errors and another survives, merge_reports should keep the survivor.

        Function under test: :func:`scripts.mutation_run.merge_reports`

        The original merge kept the first non-zapped status it saw, so a chunk that errored
        on a mutant masked another chunk reporting it survived: the mutant counted in the
        total, landed in neither the zapped nor the survived bucket, and never printed.

        The merged summary has one survived and one unresolved.
        """
        # Act
        merged = driver.merge_reports(
            [
                {"results": [_result("g001", "error")]},
                {"results": [_result("g001", "survived")]},
            ]
        )
        # Assert
        assert merged["summary"]["survived"] == 1
        assert merged["summary"]["unresolved"] == 1

    def test_every_mutant_lands_in_exactly_one_status_bucket(self) -> None:
        """When results span every status, merge_reports should put each mutant in one bucket.

        Function under test: :func:`scripts.mutation_run.merge_reports`

        Five mutants with the statuses zapped, survived, error, timeout and pardoned, plus one
        unscored mutant, give a total of 6 whose bucket counts also sum to 6, and four of them are
        unresolved (survived, unscored, error, timeout).
        """
        # Arrange
        buckets = ["zapped", "survived", "error", "timeout", "pardoned"]
        results = [_result(f"g{n:03d}", status) for n, status in enumerate(buckets)]
        # Act
        summary = driver.merge_reports([{"results": [*results, _unscored("g999")]}])["summary"]
        # Assert
        assert summary["total"] == 6
        assert sum(summary[bucket] for bucket in [*buckets, "unscored"]) == 6
        assert summary["unresolved"] == 4  # survived, unscored, error, timeout

    def test_a_mutant_whose_tests_skipped_is_unscored_and_fails_the_run(self) -> None:
        """When a mutant's tests only skipped, merge_reports should score it unscored.

        Function under test: :func:`scripts.mutation_run.merge_reports`

        A skipped test exits 0. Read as a pass, every mutant only a skipped test could kill
        was reported survived on a machine without a test database.

        The merged summary has one unscored and no error, and run_verdict of that summary is 1, so
        the run fails.
        """
        # Act
        summary = driver.merge_reports([{"results": [_unscored("g001")]}])["summary"]
        # Assert
        assert summary["unscored"] == 1
        assert summary["error"] == 0
        assert driver.run_verdict(summary) == 1

    def test_a_skip_in_one_chunk_outranks_a_survival_in_another(self) -> None:
        """When a chunk skipped what another saw survive, merge_reports should score it unscored.

        Function under test: :func:`scripts.mutation_run.merge_reports`

        The skipped tests in the second chunk might have killed it.

        The survived result comes first and the unscored result second; the merged summary has one
        unscored, and the merged mutant's status is `unscored`.
        """
        # Act
        merged = driver.merge_reports(
            [{"results": [_result("g001", "survived")]}, {"results": [_unscored("g001")]}]
        )
        # Assert
        assert merged["summary"]["unscored"] == 1
        assert merged["results"][0]["status"] == "unscored"

    def test_a_kill_in_any_chunk_outranks_a_skip(self) -> None:
        """When one chunk killed a mutant another skipped, merge_reports should score it zapped.

        Function under test: :func:`scripts.mutation_run.merge_reports`

        The unscored result comes first and the zapped result second; the merged summary has one
        zapped.
        """
        # Act
        merged = driver.merge_reports(
            [{"results": [_unscored("g001")]}, {"results": [_result("g001", "zapped")]}]
        )
        # Assert
        assert merged["summary"]["zapped"] == 1

    def test_an_ordinary_error_stays_an_error(self) -> None:
        """When a mutant errored for an ordinary reason, merge_reports should keep it an error.

        Function under test: :func:`scripts.mutation_run.merge_reports`

        An error result whose output is `ImportError: no module` is not turned into unscored; the
        merged summary has one error.
        """
        # Arrange
        errored = {**_result("g001", "error"), "error_output": "ImportError: no module"}
        # Act & Assert
        assert driver.merge_reports([{"results": [errored]}])["summary"]["error"] == 1

    def test_an_unrecognized_status_is_refused(self) -> None:
        """When a result has an unrecognized status, merge_reports should raise MutationRunError.

        Function under test: :func:`scripts.mutation_run.merge_reports`

        A status outside the plugin's vocabulary would count in the total and in no bucket,
        which is exactly how a real survivor disappears.

        A `skipped` status is refused with an error saying `unknown gremlin status`.
        """
        with pytest.raises(driver.MutationRunError, match="unknown gremlin status"):
            driver.merge_reports([{"results": [_result("g001", "skipped")]}])


def _unscored(gremlin_id: str) -> dict[str, Any]:
    """How the full-pytest plugin reports a passing mutant run that skipped tests."""
    return {
        **_result(gremlin_id, "error"),
        "error_output": f"{driver.UNSCORED_MARKER} no selected test failed, but 2 skipped",
    }


class TestRunVerdict:
    def test_a_clean_run_passes(self) -> None:
        """When no mutant is unresolved, run_verdict should return 0.

        Function under test: :func:`scripts.mutation_run.run_verdict`

        The summary has 8 mutants and none unresolved.
        """
        assert driver.run_verdict({"total": 8, "unresolved": 0}) == 0

    def test_an_unresolved_mutant_fails_the_run(self) -> None:
        """When a mutant is unresolved, run_verdict should return 1.

        Function under test: :func:`scripts.mutation_run.run_verdict`

        The summary has 8 mutants, one of them unresolved.
        """
        assert driver.run_verdict({"total": 8, "unresolved": 1}) == 1

    def test_a_target_that_generated_no_mutants_fails_the_run(self) -> None:
        """When a target generated no mutants, run_verdict should return 1.

        Function under test: :func:`scripts.mutation_run.run_verdict`

        Zero mutants is not a clean sweep: it means the target was never mutated.

        The summary has no mutants and none unresolved.
        """
        assert driver.run_verdict({"total": 0, "unresolved": 0}) == 1


class TestPytestPrefix:
    def test_every_pytest_invocation_disables_testmon(self) -> None:
        """When the driver launches pytest, PYTEST_PREFIX should disable testmon.

        Function under test: :func:`scripts.mutation_run.PYTEST_PREFIX`

        A chunk run under an active testmon can deselect the very test that would
        kill a mutant, reporting it as survived. Both subprocess calls share one prefix.

        The prefix starts `uv run pytest --no-testmon`, and the driver's source spells out the
        `"pytest"` argv once (assert message: "only PYTEST_PREFIX may spell out the pytest argv").
        """
        # Arrange & Act & Assert
        assert driver.PYTEST_PREFIX[:4] == ["uv", "run", "pytest", "--no-testmon"]
        assert driver.__file__ is not None
        source = Path(driver.__file__).read_text(encoding="utf-8")
        assert source.count('"pytest"') == 1, "only PYTEST_PREFIX may spell out the pytest argv"

    def test_every_pytest_the_driver_launches_loads_the_full_pytest_plugin(self) -> None:
        """When the driver launches pytest, PYTEST_PREFIX should load the full-pytest plugin.

        Function under test: :func:`scripts.mutation_run.PYTEST_PREFIX`

        The prefix ends `-p gremlins_full_pytest`, and `gremlins_full_pytest.py` exists in the
        scripts directory.
        """
        # Act & Assert
        assert driver.PYTEST_PREFIX[-2:] == ["-p", "gremlins_full_pytest"]
        assert (driver.SCRIPTS_DIR / "gremlins_full_pytest.py").is_file()


def _sanity_report(
    survive_status: str,
    zap_status: str,
    skip_only: dict[str, Any] | None = None,
    import_status: str = "zapped",
) -> dict[str, Any]:
    """Return a sanity report whose four mutants carry the given statuses."""
    survive_line, survive_description = driver.SANITY_MUST_SURVIVE
    zap_line, zap_description = driver.SANITY_MUST_BE_ZAPPED
    skip_only = _unscored("g3") if skip_only is None else skip_only
    return {
        "results": [
            {
                **_result("g1", survive_status),
                "line_number": survive_line,
                "description": survive_description,
            },
            {**_result("g2", zap_status), "line_number": zap_line, "description": zap_description},
            {**skip_only, "line_number": driver.SANITY_MUST_BE_UNSCORED_LINE},
            {
                **_result("g5", import_status),
                "line_number": driver.SANITY_MUST_BE_ZAPPED_AT_IMPORT[0],
                "description": driver.SANITY_MUST_BE_ZAPPED_AT_IMPORT[1],
            },
        ]
    }


class TestCheckSanityReport:
    def test_sanity_check_passes_when_unkillable_survives_and_fixture_kill_is_zapped(self) -> None:
        """When the sanity report is as the run expects, check_sanity_report should pass.

        Function under test: :func:`scripts.mutation_run.check_sanity_report`

        The unkillable mutant survived and the fixture-killable one is zapped, with the skip-only
        mutant unscored and the import-breaking mutant zapped.
        """
        driver.check_sanity_report(_sanity_report("survived", "zapped"))

    def test_sanity_check_fails_when_a_mutant_only_a_skipped_test_covers_survives(self) -> None:
        """When a skip-only mutant survives, check_sanity_report should raise MutationRunError.

        Function under test: :func:`scripts.mutation_run.check_sanity_report`

        The error says the runner is reading skipped tests as a verdict.
        """
        with pytest.raises(driver.MutationRunError, match="reading skipped tests as a verdict"):
            driver.check_sanity_report(
                _sanity_report("survived", "zapped", skip_only=_result("g3", "survived"))
            )

    def test_sanity_check_fails_when_any_line_10_mutant_is_not_unscored(self) -> None:
        """When a line-10 mutant is not unscored, check_sanity_report should raise MutationRunError.

        Function under test: :func:`scripts.mutation_run.check_sanity_report`

        The real run makes two mutants on that line; one scored survived is enough.

        An extra survived mutant is appended on that line to an otherwise expected report; the error
        says the runner is reading skipped tests as a verdict.
        """
        # Arrange
        report = _sanity_report("survived", "zapped")
        report["results"].append(
            {
                **_result("g4", "survived"),
                "line_number": driver.SANITY_MUST_BE_UNSCORED_LINE,
                "description": "return value to None",
            }
        )
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match="reading skipped tests as a verdict"):
            driver.check_sanity_report(report)

    def test_sanity_check_fails_when_line_10_produced_no_mutants(self) -> None:
        """When line 10 produced no mutants, check_sanity_report should raise MutationRunError.

        Function under test: :func:`scripts.mutation_run.check_sanity_report`

        Every result on that line is removed from an otherwise expected report; the error is again
        about reading skipped tests as a verdict.
        """
        # Arrange
        report = _sanity_report("survived", "zapped")
        report["results"] = [
            r for r in report["results"] if r["line_number"] != driver.SANITY_MUST_BE_UNSCORED_LINE
        ]
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match="reading skipped tests as a verdict"):
            driver.check_sanity_report(report)

    def test_sanity_check_fails_when_a_mutant_that_breaks_the_import_is_not_zapped(self) -> None:
        """When the import-breaking mutant is not zapped, check_sanity_report should raise.

        Function under test: :func:`scripts.mutation_run.check_sanity_report`

        The mutant is reported as an error; the MutationRunError says it stops the module importing.
        """
        with pytest.raises(driver.MutationRunError, match="stops the module importing"):
            driver.check_sanity_report(_sanity_report("survived", "zapped", import_status="error"))

    def test_sanity_check_fails_when_the_unkillable_mutant_is_reported_zapped(self) -> None:
        """When the unkillable mutant is reported zapped, check_sanity_report should raise.

        Function under test: :func:`scripts.mutation_run.check_sanity_report`

        The MutationRunError says the runner is scoring non-kills as kills.
        """
        with pytest.raises(driver.MutationRunError, match="scoring non-kills as kills"):
            driver.check_sanity_report(_sanity_report("zapped", "zapped"))

    def test_sanity_check_fails_when_the_fixture_killable_mutant_is_not_zapped(self) -> None:
        """When the fixture-killable mutant is not zapped, check_sanity_report should raise.

        Function under test: :func:`scripts.mutation_run.check_sanity_report`

        The mutant is reported survived; the MutationRunError mentions the fixture-taking test.
        """
        with pytest.raises(driver.MutationRunError, match="fixture-taking test"):
            driver.check_sanity_report(_sanity_report("survived", "survived"))

    def test_sanity_check_fails_when_a_sanity_mutant_is_missing_from_the_report(self) -> None:
        """When a sanity mutant is missing from the report, check_sanity_report should raise.

        Function under test: :func:`scripts.mutation_run.check_sanity_report`

        The report holds no results at all.
        """
        with pytest.raises(driver.MutationRunError):
            driver.check_sanity_report({"results": []})


class TestSanityFiles:
    def test_the_sanity_project_has_a_mutant_that_breaks_the_import(self) -> None:
        """When the sanity project is built, SANITY_FILES should hold an import-breaking mutant.

        Function under test: :func:`scripts.mutation_run.SANITY_FILES`

        The line of `target.py` named by SANITY_MUST_BE_ZAPPED_AT_IMPORT is exactly `SUFFIX = "a" +
        "b"`.
        """
        # Arrange
        line, _ = driver.SANITY_MUST_BE_ZAPPED_AT_IMPORT
        # Act & Assert
        assert driver.SANITY_FILES["target.py"].splitlines()[line - 1] == 'SUFFIX = "a" + "b"'

    def test_the_sanity_project_has_mutants_only_a_skipped_test_covers(self) -> None:
        """When the sanity project is built, SANITY_FILES should hold mutants only a skip covers.

        Function under test: :func:`scripts.mutation_run.SANITY_FILES`

        The line of `target.py` named by SANITY_MUST_BE_UNSCORED_LINE is `    return n * 2`, and
        `test_target.py` carries a `@pytest.mark.skip(` marker.
        """
        # Arrange
        lines = driver.SANITY_FILES["target.py"].splitlines()
        # Act & Assert
        assert lines[driver.SANITY_MUST_BE_UNSCORED_LINE - 1] == "    return n * 2"
        assert "@pytest.mark.skip(" in driver.SANITY_FILES["test_target.py"]


PRESCAN = ["python", "-m", "coverage", "run", "-m", "pytest", "-o", "addopts=--testmon"]
MUTANT_RUN = ["python", "gremlin_bootstrap.py", "-x", "-q", "-o", "addopts=--testmon"]


@pytest.fixture
def full_pytest_plugin(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """Return the full-pytest plugin, loaded the way `-p` loads it.

    Loading patches pytest_gremlins; the patched names are recorded first so monkeypatch
    puts them back afterwards.
    """
    import pytest_gremlins.parallel.lightweight as lightweight
    import pytest_gremlins.parallel.persistent_pool as persistent_pool
    import pytest_gremlins.parallel.pool as pool
    import pytest_gremlins.plugin as gremlins

    for module in (lightweight, persistent_pool, pool, gremlins):
        monkeypatch.setattr(module, "build_lightweight_command", module.build_lightweight_command)
    monkeypatch.setattr(gremlins, "subprocess", vars(gremlins)["subprocess"])
    monkeypatch.setattr(gremlins, "_dispatch_mutation_run", gremlins._dispatch_mutation_run)
    for name in (
        "_get_bootstrap_script",
        "_make_node_ids_relative",
        "_build_filtered_test_command",
    ):
        monkeypatch.setattr(gremlins, name, getattr(gremlins, name))
    spec = importlib.util.spec_from_file_location(
        "gremlins_full_pytest", REPO_ROOT / "scripts" / "gremlins_full_pytest.py"
    )
    assert spec is not None and spec.loader is not None
    plugin = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(plugin)
    return plugin


def _fake_runs(
    monkeypatch: pytest.MonkeyPatch, plugin: ModuleType, returncode: int, stdout: bytes
) -> list[tuple[list[str], dict[str, Any]]]:
    """Replace subprocess.run under the plugin's proxy; return the calls it receives."""
    calls: list[tuple[list[str], dict[str, Any]]] = []

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, returncode, stdout, b"")

    monkeypatch.setattr(plugin.subprocess, "run", fake_run)
    return calls


class TestCorrectedPytestRunsRun:
    def test_the_full_pytest_plugin_lifts_both_hard_coded_timeouts(
        self, monkeypatch: pytest.MonkeyPatch, full_pytest_plugin: ModuleType
    ) -> None:
        """When both timeouts are set, _CorrectedPytestRuns.run should replace the hard-coded ones.

        Function under test: :meth:`scripts.gremlins_full_pytest._CorrectedPytestRuns.run`

        pytest-gremlins allows 30 s per mutant and 120 s for the pre-scan; the repo's
        slower subsets need longer. Runs are told apart by command, not by those numbers.

        With the environment set to 123 and 456 seconds, a mutant run and a pre-scan run get
        timeouts of 123 and 456.
        """
        # Arrange
        calls = _fake_runs(monkeypatch, full_pytest_plugin, 0, b"3 passed in 0.10s\n")
        monkeypatch.setenv("GREMLINS_MUTANT_TIMEOUT_SECONDS", "123")
        monkeypatch.setenv("GREMLINS_PRESCAN_TIMEOUT_SECONDS", "456")
        proxy = full_pytest_plugin._CorrectedPytestRuns()
        # Act
        proxy.run(MUTANT_RUN, timeout=30)
        proxy.run(PRESCAN, timeout=120)
        # Assert
        assert [kwargs["timeout"] for _, kwargs in calls] == [123, 456]

    def test_every_pytest_the_plugin_launches_disables_testmon(
        self, monkeypatch: pytest.MonkeyPatch, full_pytest_plugin: ModuleType
    ) -> None:
        """When it launches pytest, _CorrectedPytestRuns.run should add --no-testmon.

        Function under test: :meth:`scripts.gremlins_full_pytest._CorrectedPytestRuns.run`

        The plugin forwards the project's addopts, and this repository's carry --testmon.

        Both a pre-scan and a mutant run end with `--no-testmon`.
        """
        # Arrange
        calls = _fake_runs(monkeypatch, full_pytest_plugin, 0, b"3 passed in 0.10s\n")
        proxy = full_pytest_plugin._CorrectedPytestRuns()
        # Act
        proxy.run(PRESCAN, timeout=120)
        proxy.run(MUTANT_RUN, timeout=30)
        # Assert
        assert [command[-1] for command, _ in calls] == ["--no-testmon", "--no-testmon"]

    @pytest.mark.parametrize(
        ("stdout", "summary"),
        [
            (b"2 passed, 1 skipped in 0.10s\n", "2 passed, 1 skipped in 0.10s"),
            (b"\n.s.\n3 skipped in 0.02s\n\n", "3 skipped in 0.02s"),
            (
                b"1 passed, 1 skipped in 0.10s\na line some other plugin printed\n",
                "1 passed, 1 skipped in 0.10s",
            ),
            (
                b"1 passed, 1 skipped, 2 warnings in 75.10s (0:01:15)\n",
                "1 passed, 1 skipped, 2 warnings in 75.10s (0:01:15)",
            ),
            (
                b"==== 1 passed, 1 skipped in 0.10s ====\n",
                "==== 1 passed, 1 skipped in 0.10s ====",
            ),
            (b"\xff\xfe\n  1 passed, 1 skipped in 0.10s\r\n", "1 passed, 1 skipped in 0.10s"),
            (b"1 passed, 1 deselected in 0.10s\n", "1 passed, 1 deselected in 0.10s"),
            (b"1 passed, 1 xfailed in 0.10s\n", "1 passed, 1 xfailed in 0.10s"),
            (
                b"1 passed, 1 skipped in 0.10s\n3 passed in 0.20s\n",
                "1 passed, 1 skipped in 0.10s",
            ),
        ],
        ids=[
            "skipped",
            "only-skipped",
            "summary-not-last",
            "long-run",
            "bars",
            "undecodable-crlf-indented",
            "deselected",
            "xfailed",
            "a-later-summary-shaped-line",
        ],
    )
    def test_a_passing_mutant_run_in_which_a_test_did_not_run_is_unscored(
        self,
        monkeypatch: pytest.MonkeyPatch,
        full_pytest_plugin: ModuleType,
        stdout: bytes,
        summary: str,
    ) -> None:
        """When a passing run left a test unrun, _CorrectedPytestRuns.run should score it unscored.

        Function under test: :meth:`scripts.gremlins_full_pytest._CorrectedPytestRuns.run`

        The parsed summary is quoted in the output, so a parse that found nothing (which
        is unscored too) cannot pass for one that found the skip.

        Each stdout reports a skipped, deselected or xfailed test. The cases include a summary that
        is not the last line, a long run with a duration, bars around the summary, an undecodable
        prefix with an indented CRLF line, and a later summary-shaped line; the quoted summary is
        the one that reports the test that did not run.
        """
        # Arrange
        _fake_runs(monkeypatch, full_pytest_plugin, 0, stdout)
        # Act
        outcome = full_pytest_plugin._CorrectedPytestRuns().run(MUTANT_RUN, timeout=30)
        # Assert
        assert outcome.returncode not in (0, 1)  # the plugin's survived and zapped codes
        assert outcome.stderr.decode().startswith(driver.UNSCORED_MARKER)
        assert f"({summary})" in outcome.stderr.decode()

    def test_a_passing_mutant_run_with_no_summary_line_is_unscored(
        self, monkeypatch: pytest.MonkeyPatch, full_pytest_plugin: ModuleType
    ) -> None:
        """When a passing run printed no summary line, run should score it unscored.

        Function under test: :meth:`scripts.gremlins_full_pytest._CorrectedPytestRuns.run`

        Nothing then shows that no test skipped, so the run cannot count as survived.

        Output of dots only, empty output and None are each tried; every one gives an unscored
        outcome whose stderr says `no summary line`.
        """
        for stdout in (b"...\n", b"", None):
            _fake_runs(monkeypatch, full_pytest_plugin, 0, stdout)  # type: ignore[arg-type]
            outcome = full_pytest_plugin._CorrectedPytestRuns().run(MUTANT_RUN, timeout=30)
            assert outcome.stderr.decode().startswith(driver.UNSCORED_MARKER)
            assert "no summary line" in outcome.stderr.decode()

    @pytest.mark.parametrize(
        ("returncode", "stdout"),
        [
            (0, b"3 passed in 0.10s\n"),
            (0, b"1 passed, 1 warning in 0.10s\n"),
            (0, b"3 passed in 75.10s (0:01:15)\n"),
            (0, b"======= 3 passed in 0.10s =======\n"),
            (0, b"  3 passed in 0.10s\r\n"),
            (1, b"1 failed, 1 skipped in 0.10s\n"),
        ],
        ids=[
            "passed",
            "passed-with-a-warning",
            "long-run",
            "bars",
            "indented-crlf",
            "failed-beside-a-skip",
        ],
    )
    def test_a_run_without_skips_or_with_a_failure_keeps_its_outcome(
        self,
        monkeypatch: pytest.MonkeyPatch,
        full_pytest_plugin: ModuleType,
        returncode: int,
        stdout: bytes,
    ) -> None:
        """When a run had no skips or had a failure, run should keep its outcome.

        Function under test: :meth:`scripts.gremlins_full_pytest._CorrectedPytestRuns.run`

        A failure still kills: the failing test ran, whatever else skipped.

        The cases are passes (one with a warning, one with a long duration, one in bars, one
        indented and CRLF-ended) and a failure beside a skip; the return code is unchanged in each.
        """
        # Arrange
        _fake_runs(monkeypatch, full_pytest_plugin, returncode, stdout)
        # Act & Assert
        assert (
            full_pytest_plugin._CorrectedPytestRuns().run(MUTANT_RUN, timeout=30).returncode
            == returncode
        )

    def test_the_coverage_prescan_is_never_marked_unscored(
        self, monkeypatch: pytest.MonkeyPatch, full_pytest_plugin: ModuleType
    ) -> None:
        """When it runs the coverage pre-scan, _CorrectedPytestRuns.run should not mark it unscored.

        Function under test: :meth:`scripts.gremlins_full_pytest._CorrectedPytestRuns.run`

        Output that reports a skip still returns the pre-scan's return code 0.
        """
        # Arrange
        _fake_runs(monkeypatch, full_pytest_plugin, 0, b"2 passed, 1 skipped in 0.10s\n")
        # Act & Assert
        assert full_pytest_plugin._CorrectedPytestRuns().run(PRESCAN, timeout=120).returncode == 0

    def test_a_prescan_timeout_stops_the_run(
        self, monkeypatch: pytest.MonkeyPatch, full_pytest_plugin: ModuleType
    ) -> None:
        """When the pre-scan times out, _CorrectedPytestRuns.run should raise PrescanTimeoutError.

        Function under test: :meth:`scripts.gremlins_full_pytest._CorrectedPytestRuns.run`

        The plugin answers a pre-scan timeout with an empty coverage map and carries on,
        running every test against every mutant; the run refuses instead.

        The error message names GREMLINS_PRESCAN_TIMEOUT.
        """

        # Arrange
        def timing_out(command: list[str], **kwargs: Any) -> None:
            raise subprocess.TimeoutExpired(command, kwargs["timeout"])

        monkeypatch.setattr(full_pytest_plugin.subprocess, "run", timing_out)
        # Act & Assert
        with pytest.raises(
            full_pytest_plugin.PrescanTimeoutError, match="GREMLINS_PRESCAN_TIMEOUT"
        ):
            full_pytest_plugin._CorrectedPytestRuns().run(PRESCAN, timeout=120)

    @pytest.mark.parametrize(
        "command",
        [
            ["python", "-X", "utf8", "-m", "coverage", "run", "-m", "pytest"],
            ["coverage", "run", "-m", "pytest"],
            ["python", "-c", "print()"],
        ],
        ids=["flag-before-coverage", "bare-coverage", "anything-else"],
    )
    def test_a_command_the_run_does_not_recognize_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, full_pytest_plugin: ModuleType, command: list[str]
    ) -> None:
        """When the command is not one the mutation run recognizes, run should refuse it.

        Function under test: :meth:`scripts.gremlins_full_pytest._CorrectedPytestRuns.run`

        Treated as a mutant run, a changed pre-scan would get the wrong timeout and lose
        the timeout guard; refusing it makes a plugin change loud.

        Three commands (a flag before coverage, bare coverage and an unrelated `python -c`) raise
        UnsupportedRunError saying it does not recognize the command, and no subprocess is started.
        """
        # Arrange
        calls = _fake_runs(monkeypatch, full_pytest_plugin, 0, b"3 passed in 0.10s\n")
        # Act & Assert
        with pytest.raises(full_pytest_plugin.UnsupportedRunError, match="does not recognize"):
            full_pytest_plugin._CorrectedPytestRuns().run(command, timeout=30)
        assert calls == []

    def test_a_plain_pytest_mutant_run_is_recognized(
        self, monkeypatch: pytest.MonkeyPatch, full_pytest_plugin: ModuleType
    ) -> None:
        """When given plain `python -m pytest`, run should treat it as a mutant run.

        Function under test: :meth:`scripts.gremlins_full_pytest._CorrectedPytestRuns.run`

        The plugin runs `python -m pytest` when it has no instrumented directory.

        A skip in its output makes the outcome unscored.
        """
        # Arrange
        _fake_runs(monkeypatch, full_pytest_plugin, 0, b"1 passed, 1 skipped in 0.10s\n")
        # Act
        outcome = full_pytest_plugin._CorrectedPytestRuns().run(
            ["python", "-m", "pytest", "-x"], timeout=30
        )
        # Assert
        assert outcome.stderr.decode().startswith(driver.UNSCORED_MARKER)

    @pytest.mark.parametrize(
        ("returncode", "output"),
        [
            (4, "ImportError while loading conftest 'tests/fitness/conftest.py'."),
            (2, "!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!"),
            (2, "Interrupted: 3 errors during collection"),
            (4, "ERROR: found no collectors for C:/tmp/test_target.py::test_big"),
        ],
        ids=[
            "conftest-import",
            "one-collection-error",
            "several-collection-errors",
            "named-test-whose-module-did-not-import",
        ],
    )
    def test_a_mutant_that_stops_the_tests_loading_is_killed(
        self,
        monkeypatch: pytest.MonkeyPatch,
        full_pytest_plugin: ModuleType,
        returncode: int,
        output: str,
    ) -> None:
        """When a mutant stops the tests loading, _CorrectedPytestRuns.run should report it killed.

        Function under test: :meth:`scripts.gremlins_full_pytest._CorrectedPytestRuns.run`

        A module-level path join made `*` raises while the module imports: no test can run,
        pytest exits at collection, and the plugin called each such mutant an error.

        The cases are an import error in a conftest, one collection error, several collection errors
        and a named test whose module did not import; each gives return code 1.
        """
        # Arrange
        _fake_runs(monkeypatch, full_pytest_plugin, returncode, output.encode())
        # Act & Assert
        assert full_pytest_plugin._CorrectedPytestRuns().run(MUTANT_RUN, timeout=30).returncode == 1

    @pytest.mark.parametrize(
        ("returncode", "output"),
        [
            (2, "KeyboardInterrupt"),
            (3, "INTERNALERROR> during collection"),
            (4, "ERROR: unrecognized arguments: --bogus"),
            (5, "no tests ran in 0.01s"),
        ],
        ids=["interrupted", "internal-error", "usage-error", "no-tests"],
    )
    def test_any_other_failure_to_run_stays_an_error(
        self,
        monkeypatch: pytest.MonkeyPatch,
        full_pytest_plugin: ModuleType,
        returncode: int,
        output: str,
    ) -> None:
        """When a run fails for another reason, run should keep its return code.

        Function under test: :meth:`scripts.gremlins_full_pytest._CorrectedPytestRuns.run`

        The cases are an interrupt, an internal error, a usage error and a run where no tests ran;
        each keeps its own return code.
        """
        # Arrange
        _fake_runs(monkeypatch, full_pytest_plugin, returncode, output.encode())
        # Act & Assert
        assert (
            full_pytest_plugin._CorrectedPytestRuns().run(MUTANT_RUN, timeout=30).returncode
            == returncode
        )

    @pytest.mark.parametrize("stdout", [b"", b"3 passed in 0.10s\n"], ids=["silent", "passed"])
    def test_exit_code_1_without_a_reported_failure_is_not_a_kill(
        self, monkeypatch: pytest.MonkeyPatch, full_pytest_plugin: ModuleType, stdout: bytes
    ) -> None:
        """When exit code 1 comes with no reported failure, run should not report a kill.

        Function under test: :meth:`scripts.gremlins_full_pytest._CorrectedPytestRuns.run`

        A process ended from outside can exit 1. Neither the survived nor the zapped code is
        returned, so the plugin records an error.
        """
        # Arrange
        _fake_runs(monkeypatch, full_pytest_plugin, 1, stdout)
        # Act
        outcome = full_pytest_plugin._CorrectedPytestRuns().run(MUTANT_RUN, timeout=30)
        # Assert
        assert outcome.returncode not in (0, 1)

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


class TestCommandWithEverySelectedTest:
    @pytest.mark.parametrize(
        ("selected", "expected"),
        [
            (["t.py::test_key[C]"], ["t.py::test_key[C]"]),
            (["t.py::test_line[G"], ["t.py::test_line[G [Am]]", "t.py::test_line[G [C]]"]),
            (["t.py::test_line[G [C]]"], ["t.py::test_line[G [C]]"]),
            (
                ["t.py::test_gone"],
                ["t.py::test_key[C]", "t.py::test_line[G [Am]]", "t.py::test_line[G [C]]"],
            ),
        ],
        ids=["capital-letters", "cut-at-a-bracket", "whole-id-with-a-bracket", "unknown"],
    )
    def test_no_selected_test_is_dropped(
        self, full_pytest_plugin: ModuleType, selected: list[str], expected: list[str]
    ) -> None:
        """When tests are selected, _command_with_every_selected_test should name them all.

        Function under test:
        :func:`scripts.gremlins_full_pytest._command_with_every_selected_test`

        The plugin matched names it had changed and dropped the rest. A command that names no
        test would run the whole suite, so an unknown name brings in all the chunk's tests.
        The IDs first go through the plugin's own normalizer, as they do in a run.
        """
        # Arrange
        import pytest_gremlins.plugin as gremlins

        ids = ["t.py::test_key[C]", "t.py::test_line[G [Am]]", "t.py::test_line[G [C]]"]
        kept = gremlins._make_node_ids_relative(ids, REPO_ROOT)
        session: Any = SimpleNamespace(test_node_ids={node_id: node_id for node_id in kept})
        # Act
        command = gremlins._build_filtered_test_command(["pytest"], selected, session)
        # Assert
        assert command == ["pytest", *expected]


class TestInstall:
    @pytest.mark.parametrize(
        "variable", ["GREMLINS_MUTANT_TIMEOUT_SECONDS", "GREMLINS_PRESCAN_TIMEOUT_SECONDS"]
    )
    @pytest.mark.parametrize("value", ["soon", "0", "-5", "nan", "inf", "1e309"])
    def test_a_bad_timeout_setting_is_refused_when_the_plugin_loads(
        self,
        monkeypatch: pytest.MonkeyPatch,
        full_pytest_plugin: ModuleType,
        variable: str,
        value: str,
    ) -> None:
        """When a timeout setting is bad, _install should raise ValueError.

        Function under test: :func:`scripts.gremlins_full_pytest._install`

        Read per mutant, it would raise inside the plugin's handler and make every
        mutant an `error`; `inf` passes `> 0`, but subprocess.run cannot wait that long.

        Each of `soon`, `0`, `-5`, `nan`, `inf` and `1e309` is tried for both the mutant and the
        pre-scan variable; the error names the variable.
        """
        # Arrange
        monkeypatch.setenv(variable, value)
        # Act & Assert
        with pytest.raises(ValueError, match=variable):
            full_pytest_plugin._install()

    def test_the_plugin_routes_every_mutation_run_through_the_guard(
        self, full_pytest_plugin: ModuleType
    ) -> None:
        """When the plugin is installed, _install should route every mutation run through the guard.

        Function under test: :func:`scripts.gremlins_full_pytest._install`

        Installing happens when the fixture loads the plugin; afterwards the plugin's dispatch of a
        mutation run is the guard, _serial_subprocess_only.
        """
        # Arrange
        import pytest_gremlins.plugin as gremlins

        # Act & Assert
        assert gremlins._dispatch_mutation_run is full_pytest_plugin._serial_subprocess_only


@dataclasses.dataclass(frozen=True)
class _Gremlin:
    """Stands in for pytest-gremlins' Gremlin, of which only the ID matters here."""

    gremlin_id: str


def _run_mode(
    *, batch: bool = False, parallel: bool = False, cache: bool = False, executor: str = "auto"
) -> tuple[SimpleNamespace, SimpleNamespace]:
    """Return the pytest session and gremlins session stand-ins for one run mode."""
    option = SimpleNamespace(gremlin_executor=executor)
    session = SimpleNamespace(config=SimpleNamespace(option=option, rootdir=REPO_ROOT))
    gremlin_session = SimpleNamespace(
        batch_enabled=batch,
        parallel_enabled=parallel,
        cache_enabled=cache,
        gremlins=[_Gremlin("g1")],
        instrumented_dir=None,
        preserved_addopts="",
        test_node_ids={"t.py::test_a": "t.py::test_a"},
    )
    return session, gremlin_session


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


class TestSerialSubprocessOnly:
    @pytest.mark.parametrize(
        ("mode", "named"),
        [
            ({"batch": True}, "batch"),
            ({"parallel": True}, "parallel workers"),
            ({"cache": True}, "the result cache"),
            ({"executor": "inprocess"}, "'inprocess' executor"),
            ({"executor": "fork"}, "'fork' executor"),
        ],
    )
    def test_a_run_mode_the_corrections_do_not_reach_is_refused(
        self,
        monkeypatch: pytest.MonkeyPatch,
        full_pytest_plugin: ModuleType,
        mode: dict[str, Any],
        named: str,
    ) -> None:
        """When the run mode is unsupported, _serial_subprocess_only should raise.

        Function under test: :func:`scripts.gremlins_full_pytest._serial_subprocess_only`

        Parallel workers re-import the plugin unpatched: with `workers = 2` every mutant
        of the sanity project was scored zapped again.

        The cases are batch, parallel workers, the result cache and the `inprocess` and `fork`
        executors. The original dispatch is replaced by one that fails the test if it runs, and the
        error names the refused mode.
        """

        # Arrange
        def must_not_run(*_: Any) -> None:
            pytest.fail("the refused mode ran")

        monkeypatch.setattr(full_pytest_plugin, "_original_dispatch", must_not_run)
        # Act & Assert
        with pytest.raises(full_pytest_plugin.UnsupportedRunError, match=named):
            full_pytest_plugin._serial_subprocess_only(*_run_mode(**mode))

    @pytest.mark.parametrize("executor", ["auto", "subprocess"])
    def test_the_serial_subprocess_mode_runs(
        self, monkeypatch: pytest.MonkeyPatch, full_pytest_plugin: ModuleType, executor: str
    ) -> None:
        """When the mode is serial subprocess, _serial_subprocess_only should dispatch.

        Function under test: :func:`scripts.gremlins_full_pytest._serial_subprocess_only`

        The executors `auto` and `subprocess` both return the replaced dispatch's result.
        """
        # Arrange
        monkeypatch.setattr(full_pytest_plugin, "_original_dispatch", lambda *_: ["result"])
        monkeypatch.setattr(full_pytest_plugin, "_require_a_passing_control_run", lambda *_: None)
        # Act & Assert
        assert full_pytest_plugin._serial_subprocess_only(*_run_mode(executor=executor)) == [
            "result"
        ]

    @pytest.mark.parametrize(
        ("statuses", "when"),
        [(["zapped"], "before the first"), (["survived", "zapped"], "after the last")],
        ids=["before", "after"],
    )
    def test_tests_that_fail_with_no_mutant_stop_the_run(
        self,
        monkeypatch: pytest.MonkeyPatch,
        full_pytest_plugin: ModuleType,
        statuses: list[str],
        when: str,
    ) -> None:
        """When a control run fails, _serial_subprocess_only should raise.

        Function under test: :func:`scripts.gremlins_full_pytest._serial_subprocess_only`

        A test file saved half-written during a run made every later mutant a kill. The
        control runs give the listed statuses; the error says which one failed.
        """
        # Arrange
        _fake_control_runs(monkeypatch, full_pytest_plugin, [(s, "") for s in statuses])
        # Act & Assert
        with pytest.raises(full_pytest_plugin.ControlRunError, match=when):
            full_pytest_plugin._serial_subprocess_only(*_run_mode())

    def test_control_runs_that_pass_or_only_skip_are_accepted(
        self, monkeypatch: pytest.MonkeyPatch, full_pytest_plugin: ModuleType
    ) -> None:
        """When control runs pass or only skip, _serial_subprocess_only should give the results.

        Function under test: :func:`scripts.gremlins_full_pytest._serial_subprocess_only`

        A skip reads as an error whose output starts with UNSCORED_MARKER. Both control runs
        use an ID that no mutant has, and name every test of the chunk.
        """
        # Arrange
        skipped = ("error", full_pytest_plugin.UNSCORED_MARKER + " 1 skipped")
        calls = _fake_control_runs(monkeypatch, full_pytest_plugin, [("survived", ""), skipped])
        # Act
        results = full_pytest_plugin._serial_subprocess_only(*_run_mode())
        # Assert
        assert results == ["result"]
        assert calls == [(full_pytest_plugin.CONTROL_ID, ["pytest", "t.py::test_a"])] * 2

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


class TestUnscoredMarker:
    def test_the_plugin_and_driver_agree_on_the_unscored_marker(
        self, full_pytest_plugin: ModuleType
    ) -> None:
        """When the plugin and the driver both define it, UNSCORED_MARKER should be the same text.

        Function under test: :func:`scripts.gremlins_full_pytest.UNSCORED_MARKER`
        """
        assert full_pytest_plugin.UNSCORED_MARKER == driver.UNSCORED_MARKER


class TestBootstrapScriptWithFile:
    def test_a_mutated_module_keeps_its_file(
        self, full_pytest_plugin: ModuleType, tmp_path: Path
    ) -> None:
        """When patching the bootstrap, _bootstrap_script_with_file should give modules a __file__.

        Function under test: :func:`scripts.gremlins_full_pytest._bootstrap_script_with_file`

        notes-manager's tests/fitness/checks.py computes REPO_ROOT from `__file__` at import.
        The plugin's
        bootstrap gave mutated modules none, so all 287 of its mutants were errors.

        Each run is a bootstrap script run on a module whose instrumented source reads `__file__`:
        first the patched script, which the plugin hands out through its patched bootstrap hook,
        then the original script.
        """
        # Arrange & Act & Assert
        import pytest_gremlins.plugin as gremlins

        (tmp_path / "patched").mkdir()
        (tmp_path / "patched" / "fake_target.py").write_text(
            "LOCATION = __file__\nVALUE = 1\n", encoding="utf-8"
        )
        (tmp_path / "patched" / "test_fake.py").write_text(
            "import fake_target\n\n\ndef test_it():\n"
            "    assert fake_target.VALUE == 2\n"
            "    assert fake_target.LOCATION.endswith('fake_target.py')\n",
            encoding="utf-8",
        )
        sources = tmp_path / "patched" / "sources.json"
        sources.write_text(
            json.dumps({"fake_target": "LOCATION = __file__\nVALUE = 2\n"}), encoding="utf-8"
        )
        (tmp_path / "patched" / "bootstrap.py").write_text(
            gremlins._get_bootstrap_script(), encoding="utf-8"
        )
        patched = subprocess.run(
            [
                sys.executable,
                "bootstrap.py",
                "-q",
                "-p",
                "no:cacheprovider",
                "-o",
                "addopts=",
                "test_fake.py",
            ],
            cwd=tmp_path / "patched",
            env={**os.environ, "PYTEST_GREMLINS_SOURCES_FILE": str(sources), "PYTHONPATH": "."},
            capture_output=True,
            text=True,
            check=False,
        )
        assert patched.returncode == 0, patched.stdout[-2000:]
        (tmp_path / "unpatched").mkdir()
        (tmp_path / "unpatched" / "fake_target.py").write_text(
            "LOCATION = __file__\nVALUE = 1\n", encoding="utf-8"
        )
        (tmp_path / "unpatched" / "test_fake.py").write_text(
            "import fake_target\n\n\ndef test_it():\n"
            "    assert fake_target.VALUE == 2\n"
            "    assert fake_target.LOCATION.endswith('fake_target.py')\n",
            encoding="utf-8",
        )
        sources = tmp_path / "unpatched" / "sources.json"
        sources.write_text(
            json.dumps({"fake_target": "LOCATION = __file__\nVALUE = 2\n"}), encoding="utf-8"
        )
        (tmp_path / "unpatched" / "bootstrap.py").write_text(
            full_pytest_plugin._original_bootstrap_script(), encoding="utf-8"
        )
        unpatched = subprocess.run(
            [
                sys.executable,
                "bootstrap.py",
                "-q",
                "-p",
                "no:cacheprovider",
                "-o",
                "addopts=",
                "test_fake.py",
            ],
            cwd=tmp_path / "unpatched",
            env={**os.environ, "PYTEST_GREMLINS_SOURCES_FILE": str(sources), "PYTHONPATH": "."},
            capture_output=True,
            text=True,
            check=False,
        )
        assert "NameError" in unpatched.stdout, (
            "the plugin now sets __file__ itself; drop the patch"
        )

    def test_a_changed_bootstrap_script_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, full_pytest_plugin: ModuleType
    ) -> None:
        """When the plugin's bootstrap script changed, _bootstrap_script_with_file should refuse.

        Function under test: :func:`scripts.gremlins_full_pytest._bootstrap_script_with_file`

        The original script is replaced by `print()`; the error is an UnsupportedRunError saying the
        bootstrap script changed.
        """
        # Arrange
        monkeypatch.setattr(full_pytest_plugin, "_original_bootstrap_script", lambda: "print()\n")
        # Act & Assert
        with pytest.raises(
            full_pytest_plugin.UnsupportedRunError, match="bootstrap script changed"
        ):
            full_pytest_plugin._bootstrap_script_with_file()


class TestResolveModules:
    def test_no_module_named_means_the_whole_pure_core(self) -> None:
        """When no module is named, resolve_modules should return the whole pure core.

        Function under test: :func:`scripts.mutation_run.resolve_modules`

        The result is every PURE_CORE key, in PURE_CORE order.
        """
        # Act
        modules = driver.resolve_modules([])
        # Assert
        assert modules == list(driver.PURE_CORE)

    def test_a_package_wildcard_names_its_pure_core_modules_in_order(self) -> None:
        """When a `pkg.*` wildcard is named, resolve_modules should return its modules.

        Function under test: :func:`scripts.mutation_run.resolve_modules`

        `songsheets.compose.*` together with `songsheets.chords` named after it gives chords
        first (PURE_CORE order), then every compose module, and nothing from service.
        """
        # Act
        modules = driver.resolve_modules(["songsheets.compose.*", "songsheets.chords"])
        # Assert
        assert modules[0] == "songsheets.chords"
        assert modules[1:] == [m for m in driver.PURE_CORE if m.startswith("songsheets.compose.")]

    @pytest.mark.parametrize("name", ["songsheets.render.word", "songsheets.nope.*", "chords"])
    def test_a_module_outside_the_pure_core_is_refused(self, name: str) -> None:
        """When a module outside the pure core is named, resolve_modules should refuse it.

        Function under test: :func:`scripts.mutation_run.resolve_modules`

        A module with I/O, a wildcard matching nothing and a bare name each raise a
        MutationRunError that says the name is not in the pure core.
        """
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match="not in the pure core"):
            driver.resolve_modules([name])


class TestPureCore:
    def test_every_pure_core_module_and_default_test_pattern_exists(self) -> None:
        """When the pure core is listed, PURE_CORE should name real modules and tests.

        Function under test: :data:`scripts.mutation_run.PURE_CORE`

        A renamed module or test file would otherwise surface only when someone next runs
        mutation testing. Every module's source file exists and every default pattern
        expands to at least one file.
        """
        # Act & Assert
        for module, patterns in driver.PURE_CORE.items():
            assert (REPO_ROOT / driver.module_path(module)).is_file(), module
            assert driver.expand_subset(patterns, REPO_ROOT), module

    def test_every_compose_module_is_listed(self) -> None:
        """When compose gains a module, PURE_CORE should list it.

        Function under test: :data:`scripts.mutation_run.PURE_CORE`

        `songsheets.compose.*` promises the whole package, so an unlisted module would be
        skipped without a word. The package's `__init__` only re-exports names.
        """
        # Arrange
        files = (REPO_ROOT / "src" / "songsheets" / "compose").glob("*.py")
        expected = {f"songsheets.compose.{f.stem}" for f in files if f.stem != "__init__"}
        # Act
        listed = {m for m in driver.PURE_CORE if m.startswith("songsheets.compose.")}
        # Assert
        assert listed == expected


class TestModulePath:
    def test_a_dotted_module_maps_to_its_source_file(self) -> None:
        """When given a dotted module name, module_path should return its src/ file.

        Function under test: :func:`scripts.mutation_run.module_path`

        `songsheets.compose.chart` maps to `src/songsheets/compose/chart.py`.
        """
        # Act
        path = driver.module_path("songsheets.compose.chart")
        # Assert
        assert path == "src/songsheets/compose/chart.py"


class TestExpandSubset:
    def test_globs_expand_sorted_without_duplicates(self, tmp_path: Path) -> None:
        """When patterns overlap, expand_subset should list each file once, sorted per pattern.

        Function under test: :func:`scripts.mutation_run.expand_subset`

        `test_b.py` and `test_a.py` match `test_*.py`; naming `test_a.py` again adds nothing.
        """
        # Arrange
        for name in ("test_b.py", "test_a.py"):
            (tmp_path / name).write_text("", encoding="utf-8")
        # Act
        paths = driver.expand_subset(["test_*.py", "test_a.py"], tmp_path)
        # Assert
        assert paths == ["test_a.py", "test_b.py"]

    def test_a_pattern_matching_nothing_is_refused(self, tmp_path: Path) -> None:
        """When a pattern matches no file, expand_subset should refuse it.

        Function under test: :func:`scripts.mutation_run.expand_subset`

        A renamed test file must not quietly shrink the subset; the error names the pattern.
        """
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match="test_gone"):
            driver.expand_subset(["test_gone*.py"], tmp_path)


FUNCTIONS_SOURCE = """def first():
    return 1


@staticmethod
def decorated():
    def inner():
        return 4
    return inner


class Box:
    def open(self):
        return 2


def last():
    return 3
"""


class TestFunctionLines:
    def test_named_functions_and_methods_give_their_lines(self) -> None:
        """When a function and a method are named, function_lines should return their lines.

        Function under test: :func:`scripts.mutation_run.function_lines`

        `first` spans lines 1-2 and `Box.open` lines 13-14; `last` is left out.
        """
        # Act
        lines = driver.function_lines(FUNCTIONS_SOURCE, ["first", "Box.open"])
        # Assert
        assert lines == {1, 2, 13, 14}

    def test_a_decorated_function_includes_its_nested_functions(self) -> None:
        """When a decorated function is named, function_lines should include its body.

        Function under test: :func:`scripts.mutation_run.function_lines`

        `decorated` spans its `def` line to its last line (6-9), nested `inner` included;
        the decorator line (5) is not part of it.
        """
        # Act
        lines = driver.function_lines(FUNCTIONS_SOURCE, ["decorated"])
        # Assert
        assert lines == {6, 7, 8, 9}

    def test_a_name_that_matches_nothing_is_refused(self) -> None:
        """When a name matches no function, function_lines should refuse it.

        Function under test: :func:`scripts.mutation_run.function_lines`

        A bare method name (`open`, not `Box.open`) raises a MutationRunError naming it.
        """
        # Act & Assert
        with pytest.raises(driver.MutationRunError, match="'open'"):
            driver.function_lines(FUNCTIONS_SOURCE, ["open"])

    def test_a_getter_and_its_setter_both_count(self) -> None:
        """When two definitions share a name, function_lines should return both.

        Function under test: :func:`scripts.mutation_run.function_lines`

        A property's getter (lines 3-4) and setter (lines 6-7) are both `Box.size`.
        """
        # Arrange
        source = (
            "class Box:\n    @property\n    def size(self):\n        return self._size\n"
            "    @size.setter\n    def size(self, value):\n        self._size = value\n"
        )
        # Act
        lines = driver.function_lines(source, ["Box.size"])
        # Assert
        assert lines == {3, 4, 6, 7}


class TestKeepLines:
    def test_only_mutants_on_the_kept_lines_remain(self) -> None:
        """When given a set of lines, keep_lines should drop mutants on other lines.

        Function under test: :func:`scripts.mutation_run.keep_lines`

        Of mutants on lines 1 and 5, keeping {5} leaves only the line-5 one; the report's
        other keys are kept as they were.
        """
        # Arrange
        report: dict[str, Any] = {
            "results": [
                {**_result("g1", "zapped"), "line_number": 1},
                {**_result("g2", "survived"), "line_number": 5},
            ],
            "summary": {"total": 2},
        }
        # Act
        kept = driver.keep_lines(report, {5})
        # Assert
        assert [r["gremlin_id"] for r in kept["results"]] == ["g2"]
        assert kept["summary"] == {"total": 2}


class TestMain:
    @pytest.mark.parametrize(
        "option", [["--tests", "tests/unit/test_chords.py"], ["--function", "f"]]
    )
    def test_tests_and_function_need_exactly_one_module(
        self, capsys: pytest.CaptureFixture[str], option: list[str]
    ) -> None:
        """When --tests or --function comes with several modules, main should refuse.

        Function under test: :func:`scripts.mutation_run.main`

        It exits 1 before any pytest run, and stderr says exactly one module is needed.
        """
        # Act
        code = driver.main(["songsheets.chords", "songsheets.chordpro", *option])
        # Assert
        assert code == 1
        assert "exactly one module" in capsys.readouterr().err

    def test_list_prints_every_module_and_its_default_tests(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --list is given, main should print the pure core and run nothing.

        Function under test: :func:`scripts.mutation_run.main`

        It exits 0 and prints one line per PURE_CORE module, each starting with its name.
        """
        # Act
        code = driver.main(["--list"])
        # Assert
        assert code == 0
        lines = capsys.readouterr().out.splitlines()
        assert [line.split(":")[0] for line in lines] == list(driver.PURE_CORE)

    def test_a_failed_sanity_check_stops_the_run(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the sanity check fails, main should exit 1 without mutating any module.

        Function under test: :func:`scripts.mutation_run.main`

        The sanity check raises; no module run starts and stderr carries the reason.
        """

        # Arrange
        def failing_sanity() -> None:
            raise driver.MutationRunError("sanity check: broken")

        started: list[str] = []

        def recording_run_target(module: str, *args: Any, **kwargs: Any) -> int:
            started.append(module)
            return 0

        monkeypatch.setattr(driver, "run_sanity_check", failing_sanity)
        monkeypatch.setattr(driver, "run_target", recording_run_target)
        # Act
        code = driver.main(["songsheets.chords"])
        # Assert
        assert code == 1
        assert started == []
        assert "sanity check: broken" in capsys.readouterr().err

    @pytest.mark.parametrize(
        ("codes", "expected"), [({"songsheets.chords": 0}, 0), ({"songsheets.chords": 1}, 1)]
    )
    def test_the_exit_code_is_1_when_any_module_fails(
        self, monkeypatch: pytest.MonkeyPatch, codes: dict[str, int], expected: int
    ) -> None:
        """When a module run fails, main should exit 1; when all pass, 0.

        Function under test: :func:`scripts.mutation_run.main`

        With the sanity check and module runs stubbed, main returns 0 only if every module run
        did.
        """
        # Arrange
        monkeypatch.setattr(driver, "run_sanity_check", lambda: None)
        monkeypatch.setattr(driver, "run_target", lambda m, *a, **k: codes[m])
        # Act
        code = driver.main(["songsheets.chords"])
        # Assert
        assert code == expected

    @pytest.mark.parametrize(
        ("option", "record"), [([], True), (["--tests", "tests/unit/test_chords.py"], False)]
    )
    def test_only_a_default_subset_run_records_survivors(
        self, monkeypatch: pytest.MonkeyPatch, option: list[str], record: bool
    ) -> None:
        """When --tests replaces the default subset, main should not record survivors.

        Function under test: :func:`scripts.mutation_run.main`

        A custom subset scores the module against other tests than the record's, so the
        run is told `record=False`; a default run is told `record=True`.
        """
        # Arrange
        calls: list[bool] = []
        monkeypatch.setattr(driver, "run_sanity_check", lambda: None)

        def fake_run_target(
            module: str, subset: list[str], functions: list[str], *, record: bool
        ) -> int:
            calls.append(record)
            return 0

        monkeypatch.setattr(driver, "run_target", fake_run_target)
        # Act
        driver.main(["songsheets.chords", *option])
        # Assert
        assert calls == [record]


def _repository_with_chords(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Make `tmp_path` the repository, its chords module holding FUNCTIONS_SOURCE."""
    source = tmp_path / "src" / "songsheets" / "chords.py"
    source.parent.mkdir(parents=True)
    source.write_text(FUNCTIONS_SOURCE, encoding="utf-8")
    monkeypatch.setattr(driver, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(driver, "EVIDENCE_DIR", tmp_path / "evidence")


def _fake_module_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, results: list[dict[str, Any]]
) -> None:
    """Make run_target's chunk run return `results`, with `tmp_path` as the repository.

    Collection returns one node ID, so the run has exactly one chunk.
    """
    _repository_with_chords(monkeypatch, tmp_path)
    monkeypatch.setattr(driver, "collect_node_ids", lambda subset: ["tests/test_x.py::test_a"])
    monkeypatch.setattr(driver, "run_chunk", lambda target, ids, out: {"results": results})
    monkeypatch.setattr(driver, "COVERAGE_DIR", tmp_path / "coverage")


class TestRunTarget:
    def test_a_whole_module_run_records_its_survivors(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """When a whole module is run with record set, run_target should write its record.

        Function under test: :func:`scripts.mutation_run.run_target`

        One zapped and one survived mutant: the exit code is 1 and
        `songsheets.chords.json` lists only the survivor.
        """
        # Arrange
        _fake_module_run(
            monkeypatch, tmp_path, [_result("g1", "zapped"), _result("g2", "survived")]
        )
        # Act
        code = driver.run_target("songsheets.chords", [], [], record=True)
        # Assert
        assert code == 1
        record = json.loads((tmp_path / "evidence" / "songsheets.chords.json").read_text("utf-8"))
        assert [m["gremlin_id"] for m in record["not_zapped"]] == ["g2"]

    @pytest.mark.parametrize(("functions", "record"), [([], False), (["first"], True)])
    def test_a_partial_run_writes_no_record(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        functions: list[str],
        record: bool,
    ) -> None:
        """When the run is not a default whole-module run, run_target should write no record.

        Function under test: :func:`scripts.mutation_run.run_target`

        Neither a run told `record=False` nor one narrowed by --function creates the
        evidence folder.
        """
        # Arrange
        _fake_module_run(monkeypatch, tmp_path, [{**_result("g1", "zapped"), "line_number": 1}])
        # Act
        code = driver.run_target("songsheets.chords", [], functions, record=record)
        # Assert
        assert code == 0
        assert not (tmp_path / "evidence").exists()

    def test_a_function_with_no_mutants_fails(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When the named function has no mutants, run_target should fail, not pass.

        Function under test: :func:`scripts.mutation_run.run_target`

        The only mutant sits on line 1 (`first`); narrowing to `last` leaves none, so the exit
        code is 1 and the output says nothing was mutated.
        """
        # Arrange
        _fake_module_run(monkeypatch, tmp_path, [{**_result("g1", "zapped"), "line_number": 1}])
        # Act
        code = driver.run_target("songsheets.chords", [], ["last"], record=True)
        # Assert
        assert code == 1
        assert "no mutants" in capsys.readouterr().out

    @pytest.mark.parametrize("status", [None, "error", "timeout", "unscored"])
    def test_a_run_that_did_not_score_every_mutant_writes_no_record(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, status: str | None
    ) -> None:
        """When some mutant was never scored, run_target should keep the old record.

        Function under test: :func:`scripts.mutation_run.run_target`

        The run has one mutant with the given status, or none at all. It fails, and it does
        not replace a good record with one that says nothing.
        """
        # Arrange
        results = [_unscored("g1") if status == "unscored" else _result("g1", status or "")]
        _fake_module_run(monkeypatch, tmp_path, results if status else [])
        # Act
        code = driver.run_target("songsheets.chords", [], [], record=True)
        # Assert
        assert code == 1
        assert not (tmp_path / "evidence").exists()

    def test_a_run_failure_is_reported_and_exits_1(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When collection fails, run_target should report it and return 1.

        Function under test: :func:`scripts.mutation_run.run_target`

        collect_node_ids raises; stderr names the module and the reason.
        """

        # Arrange
        def failing_collect(subset: list[str]) -> list[str]:
            raise driver.MutationRunError("collected nothing")

        _fake_module_run(monkeypatch, tmp_path, [])
        monkeypatch.setattr(driver, "collect_node_ids", failing_collect)
        # Act
        code = driver.run_target("songsheets.chords", [], [], record=True)
        # Assert
        assert code == 1
        assert "songsheets.chords: collected nothing" in capsys.readouterr().err


def _stripped_lines(module: str) -> set[str]:
    """Return the lines of a module of this repository, without their indentation."""
    source = (REPO_ROOT / driver.module_path(module)).read_text(encoding="utf-8")
    return {line.strip() for line in source.splitlines()}


class TestWriteEvidence:
    def test_the_record_keeps_counts_and_sorted_non_zapped_mutants_only(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """When a merged report is recorded, write_evidence should keep only stable fields.

        Function under test: :func:`scripts.mutation_run.write_evidence`

        The file is named for the dotted module; it holds the summary and the non-zapped
        mutants sorted by id, without `file_path`, timings or the path hash in each id, so a
        run from another checkout writes the same file. Each entry carries its source line.
        """
        # Arrange
        _repository_with_chords(monkeypatch, tmp_path)
        merged = {
            "summary": {"total": 3},
            "results": [
                {**_result("chords_b714_g003", "survived"), "line_number": 2, "duration": 1.5},
                _result("chords_b714_g001", "zapped"),
                _result("chords_b714_g002", "pardoned"),
            ],
        }
        # Act
        path = driver.write_evidence("songsheets.chords", merged)
        # Assert
        assert path.name == "songsheets.chords.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        assert record["summary"] == {"total": 3}
        assert [m["gremlin_id"] for m in record["not_zapped"]] == ["chords_g002", "chords_g003"]
        assert [m["source"] for m in record["not_zapped"]] == ["def first():", "return 1"]
        assert all("file_path" not in m and "duration" not in m for m in record["not_zapped"])

    def test_every_committed_record_still_matches_its_module(self) -> None:
        """When recorded code changes, the write_evidence record should be made again.

        Function under test: :func:`scripts.mutation_run.write_evidence`

        Each entry's source line is still in its module. Lines may shift, so the line number
        is not compared. On a failure, run scripts/mutation_run.py on that module.
        """
        # Arrange
        records = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in driver.EVIDENCE_DIR.glob("*.json")
        ]
        # Act
        missing = [
            f"{record['target']}: {entry['source']}"
            for record in records
            for entry in record["not_zapped"]
            if entry["source"] not in _stripped_lines(record["target"])
        ]
        # Assert
        assert records
        assert missing == []

    def test_every_recorded_pardon_is_still_in_its_module(self) -> None:
        """When a recorded pardon is removed, the write_evidence record should be made again.

        Function under test: :func:`scripts.mutation_run.write_evidence`

        The plugin's own parser finds the pardons, so one it would ignore does not count.
        """
        # Arrange
        from pytest_gremlins.instrumentation.pragma import parse_pardoned_lines

        records = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in driver.EVIDENCE_DIR.glob("*.json")
        ]
        # Act
        lost = []
        for record in records:
            source = (REPO_ROOT / driver.module_path(record["target"])).read_text(encoding="utf-8")
            lines = source.splitlines()
            pardoned = {lines[number - 1].strip() for number in parse_pardoned_lines(source)}
            lost += [
                f"{record['target']}: {entry['source']}"
                for entry in record["not_zapped"]
                if entry["status"] == "pardoned" and entry["source"] not in pardoned
            ]
        # Assert
        assert records
        assert lost == []
