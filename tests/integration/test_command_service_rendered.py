"""End-to-end test of `sheets service`: the files it writes pass the house format check."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from songsheets.check import check_file
from songsheets.cli import main
from songsheets.commands.check import count_pages
from songsheets.docx_io import Line, read_docx
from songsheets.profile import CCLI_LICENSE_ENV, SONGS_ENV
from songsheets.service.resolve import combined_file_names
from tests.compose_helpers import LICENSE
from tests.service_defaults import defaults_only_inside_the_temp_folder  # noqa: F401
from tests.service_folder import FIRST_SONG, SECOND_SONG, TITLES, default_lines, make_service
from tests.service_tree import write_source

pytestmark = [
    pytest.mark.xdist_group(name="render"),
    pytest.mark.usefixtures("defaults_only_inside_the_temp_folder"),
]


class TestSheetsService:
    def test_the_written_files_break_no_rule_and_fit_one_page_each(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When `sheets service` runs on a Lorem service, main should write files that pass check.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        description = make_service(tmp_path)
        monkeypatch.setenv(SONGS_ENV, str(tmp_path / "Songs"))
        monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)
        names = combined_file_names(date(2026, 1, 4))

        # Act
        code = main(["service", str(description)])

        # Assert
        assert code == 0
        for name in (names.chords, names.lyrics):
            report = check_file(description.parent / name, count_pages=count_pages)
            assert report.findings == (), name
        assert "pages in" in capsys.readouterr().out

    def test_a_song_longer_than_a_column_is_fitted_and_passes_check(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the first song has 12 long sections, main should fit the chords file.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        description = make_service(tmp_path)
        body = ["{key: G}"]
        for number in range(1, 13):
            body.append(f"{{start_of_verse: Verse {number}}}")
            body.extend(["[G]Lorem ipsum dolor [C]sit amet"] * 4)
            body.append("{end_of_verse}")
        write_source(tmp_path / "Songs" / FIRST_SONG, title=TITLES[0], body=body)
        monkeypatch.setenv(SONGS_ENV, str(tmp_path / "Songs"))
        monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)
        names = combined_file_names(date(2026, 1, 4))

        # Act
        code = main(["service", str(description)])

        # Assert
        assert code == 0
        report = check_file(description.parent / names.chords, count_pages=count_pages)
        assert report.findings == ()
        assert "column fitting," in capsys.readouterr().err


def _runs_of(line: Line) -> list[tuple[str, float, bool]]:
    """Return the text, size and superscript setting of each run of ``line``."""
    return [(run.text, run.size, run.superscript) for run in line.runs]


def _holds(runs: list[tuple[str, float, bool]], wanted: list[tuple[str, float, bool]]) -> bool:
    """Whether ``wanted`` is a stretch of consecutive runs of ``runs``."""
    return any(runs[at : at + len(wanted)] == wanted for at in range(len(runs)))


class TestSheetsLargePrintOfAPacket:
    def test_a_packet_with_a_church_name_becomes_a_large_print_copy_in_the_new_sizes(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a packet of two songs is converted with no layout file, the copy should be sized.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        lines = ["church: Lorem Ipsum Church", *default_lines(FIRST_SONG, SECOND_SONG)]
        description = make_service(tmp_path, lines=lines)
        write_source(
            tmp_path / "Songs" / FIRST_SONG,
            title=TITLES[0],
            body=(
                "{key: G}",
                "{start_of_verse: Verse 1}",
                "[Abmaj7]Lorem ipsum [G/B]dolor",
                "{end_of_verse}",
            ),
        )
        monkeypatch.setenv(SONGS_ENV, str(tmp_path / "Songs"))
        monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)
        names = combined_file_names(date(2026, 1, 4))
        packet = description.parent / names.chords
        assert main(["service", str(description)]) == 0
        capsys.readouterr()

        # Act
        code = main(["large-print", str(packet)])
        said = capsys.readouterr()

        # Assert
        copy = packet.with_name(packet.stem + " (large print).docx")
        lines_of_copy = [line for p in read_docx(copy).paragraphs for line in p.lines]
        first = next(line for line in lines_of_copy if "".join(r.text for r in line.runs).strip())
        abmaj7: list[tuple[str, float, bool]] = [
            ("A", 14, False),
            ("b", 16, True),
            ("maj7", 15, True),
        ]
        assert code == 0
        assert "pages in" in said.out
        assert "check the layout" not in said.out + said.err
        assert [(run.text.strip(), run.size) for run in first.runs] == [
            ("January 4, 2026", 14),
            ("Lorem Ipsum Church", 12),
        ]
        assert any(_holds(_runs_of(line), abmaj7) for line in lines_of_copy)
        assert not any(run.bold and run.size == 11 for line in lines_of_copy for run in line.runs)
