"""The dry run over the real Songs folder: it ends, and it changes nothing there."""

from __future__ import annotations

import datetime

import pytest

from songsheets import profile
from songsheets.commands.catalog import run_dry_run
from songsheets.render import RenderError
from songsheets.service.songs import song_folders
from tests.catalog_tree import changed_paths, tree_listing


def _no_program(*_: object) -> object:
    """Stand in for LibreOffice: this test starts no program."""
    raise RenderError("not run in this test")


@pytest.mark.local
@pytest.mark.songs_folder
def test_dry_run_changes_nothing_in_the_real_songs_folder() -> None:
    """When run over the real Songs folder, run_dry_run should change nothing there.

    Every song folder gets an entry. Only counts are asserted, so a failure prints no
    file or folder name.

    It takes about eight minutes, so the commit gate leaves it out (``songs_folder``
    marker). Run it before the real catalog run: ``uv run pytest -m songs_folder``.

    Function under test: :func:`songsheets.commands.catalog.run_dry_run`
    """
    # Arrange
    root = profile.songs_root()
    # The real folder is large: compare size and saved time; the temporary-tree tests hash content.
    before = tree_listing(root, hashes=False)
    folders = [folder.relative_to(root).as_posix() for folder in song_folders(root)]

    # Act
    report = run_dry_run(
        root,
        license_number=profile.ccli_license(),
        draw=_no_program,  # type: ignore[arg-type]
        to_docx=_no_program,  # type: ignore[arg-type]
        today=datetime.date(2026, 12, 26),
        progress=lambda line: None,
    )

    # Assert
    details = report[report.index("\n## Details\n") :]
    missing = sum(f"\n### {folder}\n" not in details for folder in folders)
    changed = changed_paths(before, tree_listing(root, hashes=False))
    assert missing == 0
    assert changed == 0
