"""`sheets catalog --dry-run` on charts LibreOffice really draws (spec section 8)."""

from __future__ import annotations

from pathlib import Path

import pytest

from songsheets import cli, profile
from songsheets.profile import CCLI_LICENSE_ENV
from tests.catalog_tree import sample, song_folder, tree_listing, write_chart
from tests.compose_helpers import LICENSE

pytestmark = pytest.mark.xdist_group(name="render")


@pytest.fixture(autouse=True)
def license_number(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the CCLI license variable to the Lorem number."""
    monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)


def test_a_dry_run_with_libreoffice_reports_the_round_trip_and_leaves_no_lock_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When the dry run draws with LibreOffice, the report should hold the round trip.

    The Songs folder is unchanged afterward, which proves LibreOffice left no lock file.

    Function under test: :func:`songsheets.commands.catalog._run`
    """
    # Arrange
    songs = tmp_path / "Songs"
    folder = song_folder(songs, "Lorem Ipsum")
    write_chart(folder, "Lorem Ipsum - #.docx", sample())
    write_chart(folder, "Lorem Ipsum - G.docx", sample())
    monkeypatch.setenv(profile.SONGS_ENV, str(songs))
    before = tree_listing(songs)
    report = tmp_path / "report.md"

    # Act
    status = cli.main(["catalog", "--dry-run", "--report", str(report)])

    # Assert
    text = report.read_text(encoding="utf-8")
    details = text[text.index("\n### Lorem Ipsum\n") :]
    assert status == 0
    assert "round trip: built again as" in details
    assert "largest move" in details
    assert tree_listing(songs) == before
