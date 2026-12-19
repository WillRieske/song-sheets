"""End-to-end test of `sheets service`: the files it writes pass the house format check."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from songsheets.check import check_file
from songsheets.cli import main
from songsheets.commands.check import count_pages
from songsheets.profile import CCLI_LICENSE_ENV, SONGS_ENV
from songsheets.service.resolve import combined_file_names
from tests.compose_helpers import LICENSE
from tests.service_folder import make_service

pytestmark = pytest.mark.xdist_group(name="render")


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
