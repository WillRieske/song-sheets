"""A Lorem Songs folder for the `sheets build` tests, and stand-ins for LibreOffice.

Holds ``songs_with_sample``, the ``sample_songs`` fixture built on it, ``write_song``,
``font_width_draw`` (a drawing from the font widths) and ``NoDrawings`` (a ``Drawings``
stand-in that uses it).
"""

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


def font_width_draw(path: Path) -> Sequence[Page]:
    """Draw a Word file where the font widths put each character, without LibreOffice."""
    return drawn(read_docx(path))


class NoDrawings:
    """A stand-in for ``Drawings`` that draws with the font widths, never LibreOffice."""

    def draw(self, docx: Path, *, images_to: object = None) -> object:
        """Return an object whose ``pages`` are the font-width drawing of ``docx``."""
        return type("Drawn", (), {"pages": font_width_draw(docx)})()

    def close(self) -> None:
        """Nothing to close."""
