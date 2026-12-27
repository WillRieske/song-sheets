"""Tests of `sheets build --large-print` (spec of 2026-12-26, section 4)."""

from __future__ import annotations

from pathlib import Path

import pytest

from songsheets import cli
from songsheets.check import check_document, kind_from_name
from songsheets.commands import CommandError
from songsheets.commands import build as build_module
from songsheets.commands.build import (
    _UNREADABLE_NAME,
    Planned,
    Request,
    _large_print_name,
    check_options,
    find,
    plan_sheets,
)
from songsheets.compose import keyed_chart
from songsheets.docx_io import to_bytes
from songsheets.profile import SONGS_ENV
from tests.build_tree import SONG, NoDrawings
from tests.compose_helpers import all_lines

pytestmark = pytest.mark.usefixtures("lorem_license")

CHARTS_ONLY = "--large-print: large print is for charts only; build the lyrics sheets"
REGULAR_NAME = "sheets check will judge this name as a regular chart"


def plan(sample_songs: Path, **options: object) -> list[Planned]:
    """Plan a build of ``SONG`` and return its sheets."""
    request = Request(song=SONG, **options)  # type: ignore[arg-type]
    return plan_sheets(find(request, sample_songs), request, echo=lambda _: None)


class TestCheckOptionsLargePrint:
    """Tests of :func:`songsheets.commands.build.check_options` with ``--large-print``."""

    @pytest.mark.parametrize(
        "request_",
        [
            Request(SONG, keys=("G",), large_print=True),
            Request(SONG, numbers=True, large_print=True),
        ],
    )
    def test_a_chart_is_accepted(self, request_: Request) -> None:
        """When a chart is asked for, check_options should accept --large-print.

        Function under test: check_options
        """
        # Arrange / Act
        check_options(request_)

        # Assert
        assert request_.large_print

    @pytest.mark.parametrize(
        "request_",
        [
            Request(SONG, keys=("G",), lyrics=True, large_print=True),
            Request(SONG, lyrics=True, large_print=True),
            Request(SONG, congregation=True, large_print=True),
        ],
    )
    def test_lyrics_are_refused(self, request_: Request) -> None:
        """When a lyrics sheet is asked for, check_options should say large print is for charts.

        Function under test: check_options
        """
        # Arrange / Act / Assert
        with pytest.raises(CommandError, match=CHARTS_ONLY):
            check_options(request_)

    def test_nothing_asked_for_is_refused(self) -> None:
        """When no chart is asked for, check_options should say to give --key or --numbers.

        Function under test: check_options
        """
        # Arrange
        request = Request(SONG, large_print=True)

        # Act / Assert
        with pytest.raises(CommandError, match="--large-print: give --key or --numbers"):
            check_options(request)


class TestLargePrintName:
    """Tests of :func:`songsheets.commands.build._large_print_name`."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("Lorem - G.docx", "Lorem - G (large print).docx"),
            ("Lorem - #.docx", "Lorem - # (large print).docx"),
            (
                "Lorem - G (blues, no bridge).docx",
                "Lorem - G (blues, no bridge, large print).docx",
            ),
            ("Lorem - G (no key change).docx", "Lorem - G (no key change, large print).docx"),
        ],
    )
    def test_the_note_is_added(self, name: str, expected: str) -> None:
        """When given a built name, _large_print_name should add the large print note.

        Function under test: _large_print_name
        """
        # Arrange / Act
        result = _large_print_name(name)

        # Assert
        assert result == expected


class TestPlanSheetsLargePrint:
    """Tests of :func:`songsheets.commands.build.plan_sheets` with ``--large-print``."""

    def test_a_large_print_chart_is_planned(self, sample_songs: Path) -> None:
        """When asked for a large print chart, plan_sheets should plan one at 14 pt.

        Function under test: plan_sheets
        """
        # Arrange / Act
        sheets = plan(sample_songs, keys=("G",), large_print=True)

        # Assert
        assert len(sheets) == 1
        planned = sheets[0]
        assert planned.target.name.endswith(" - G (large print).docx")
        sizes = {run.size for line in all_lines(planned.document) for run in line.runs}
        assert 14 in sizes
        kind = kind_from_name(planned.target.name)
        assert check_document(planned.document, kind) == []

    def test_a_regular_chart_has_its_bytes(self, sample_songs: Path) -> None:
        """When --large-print is not given, plan_sheets should plan the regular chart's bytes.

        Function under test: plan_sheets
        """
        # Arrange
        request = Request(SONG, keys=("G",))
        found = find(request, sample_songs)

        # Act
        (planned,) = plan_sheets(found, request, echo=lambda _: None)

        # Assert
        assert planned.data == to_bytes(keyed_chart(found.song, ("G",)).document)

    def test_the_name_is_checked_with_the_note(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When planning, plan_sheets should check the name with the large print note added.

        Function under test: plan_sheets
        """
        # Arrange
        seen: list[str] = []
        monkeypatch.setattr(
            build_module, "_check_built_name", lambda name, _arrangement, _skip: seen.append(name)
        )

        # Act
        plan(sample_songs, keys=("G",), large_print=True)

        # Assert
        assert len(seen) == 1
        assert seen[0].endswith(" - G (large print).docx")

    @pytest.mark.parametrize(
        ("as_name", "has_regular_note", "has_unreadable_note"),
        [
            ("Lorem - G.docx", True, False),
            ("Lorem - G (large print).docx", False, False),
            ("Lorem big.docx", False, True),
        ],
    )
    def test_an_as_name_is_noted(
        self,
        sample_songs: Path,
        as_name: str,
        has_regular_note: bool,
        has_unreadable_note: bool,
    ) -> None:
        """When --as names a sheet, plan_sheets should note a name judged as a regular chart.

        Function under test: plan_sheets
        """
        # Arrange / Act
        (planned,) = plan(sample_songs, keys=("G",), large_print=True, as_name=as_name)

        # Assert
        assert any(note.startswith(REGULAR_NAME) for note in planned.notes) is has_regular_note
        assert (_UNREADABLE_NAME in planned.notes) is has_unreadable_note


class TestRunLargePrint:
    """Tests of :func:`songsheets.cli.main` for ``build --large-print``."""

    def test_the_command_writes_the_chart(
        self,
        sample_songs: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When run with --out, build should write the large print chart, then find it the same.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        out = tmp_path / "trial"
        out.mkdir()
        monkeypatch.setenv(SONGS_ENV, str(sample_songs))
        monkeypatch.setattr("songsheets.commands.build.Drawings", NoDrawings)
        arguments = ["build", SONG, "--key", "G", "--large-print", "--out", str(out)]

        # Act
        first = cli.main(arguments)
        written = sorted(path.name for path in out.iterdir())
        capsys.readouterr()
        second = cli.main(arguments)
        said = capsys.readouterr().out

        # Assert
        assert first == 0
        assert len(written) == 1
        assert written[0].endswith(" - G (large print).docx")
        assert second == 0
        assert "same" in said
