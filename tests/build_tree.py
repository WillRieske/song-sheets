"""A Lorem Songs folder for the `sheets build` tests, and a stand-in for LibreOffice."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

from songsheets.docx_io import read_docx
from songsheets.render import Page
from tests.compare_helpers import drawn
from tests.docx_helpers import FIXTURES
from tests.service_tree import make_songs_tree, write_source

SAMPLE_SOURCE = FIXTURES / "lorem_sample_source.cho"

SONG = "Lorem Ipsum"
"""A song folder of ``make_songs_tree``; its source is the Lorem sample source."""


def songs_with_sample(root: Path) -> Path:
    """Make the Lorem Songs folder under ``root``; ``Lorem Ipsum`` gets the sample source."""
    songs = make_songs_tree(root)
    (songs / SONG / f"{SONG}.cho").write_text(
        SAMPLE_SOURCE.read_text(encoding="utf-8"), encoding="utf-8"
    )
    return songs


def write_song(songs: Path, folder: str, *body: str, name: str | None = None) -> Path:
    """Write a song source in ``songs/folder`` holding ``body`` after its title."""
    return write_source(songs / folder, name, body=body)


@pytest.fixture
def sample_songs(tmp_path: Path) -> Path:
    """A Lorem Songs folder whose ``Lorem Ipsum`` folder holds the Lorem sample source."""
    return songs_with_sample(tmp_path)


def fake_draw(path: Path) -> Sequence[Page]:
    """Draw a Word file where the font widths put each character, without LibreOffice."""
    return drawn(read_docx(path))
