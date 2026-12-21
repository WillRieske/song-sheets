"""Helpers the `sheets import` tests share: a toolkit-built Lorem chart and import options."""

from __future__ import annotations

from pathlib import Path

from songsheets import chordpro, compose
from songsheets.docx_io import to_bytes
from songsheets.importers import ImportOptions
from tests.build_tree import SAMPLE_SOURCE
from tests.compose_helpers import LICENSE

OPTIONS = ImportOptions(numbers_key="G", ccli_license=LICENSE)


def write_built(folder: Path, *, numbers: bool) -> Path:
    """Write the toolkit's chart of the Lorem sample source into ``folder``; return its path."""
    song = chordpro.read(SAMPLE_SOURCE.read_text(encoding="utf-8"))
    if numbers:
        built = compose.numbers_chart(song)
    else:
        built = compose.keyed_chart(song, compose.chart_keys(song, None))
    path = folder / ("Lorem Ipsum - #.docx" if numbers else "Lorem Ipsum - G.docx")
    path.write_bytes(to_bytes(built.document))
    return path
