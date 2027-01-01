"""End-to-end test of `sheets service`: the files it writes pass the house format check."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from songsheets.check import check_file
from songsheets.cli import main
from songsheets.commands.check import count_pages
from songsheets.profile import CCLI_LICENSE_ENV, SONGS_ENV
from songsheets.service import defaults as defaults_module
from songsheets.service.resolve import combined_file_names
from tests.compose_helpers import LICENSE
from tests.service_folder import FIRST_SONG, TITLES, make_service
from tests.service_tree import write_source

pytestmark = pytest.mark.xdist_group(name="render")


@pytest.fixture(autouse=True)
def defaults_only_inside_the_temp_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Ignore a ``service-defaults.txt`` found outside ``tmp_path``; keep the ones inside it."""
    real = defaults_module.find
    inside = tmp_path.resolve()

    def find(folder: Path) -> Path | None:
        found = real(folder)
        return found if found is not None and inside in found.resolve().parents else None

    monkeypatch.setattr(defaults_module, "find", find)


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
