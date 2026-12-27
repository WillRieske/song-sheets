"""Lorem Ipsum fixture helpers for the `sheets catalog` tests."""

from __future__ import annotations

import hashlib
import os
from dataclasses import replace
from pathlib import Path

from songsheets import chordpro
from songsheets.chordpro import ChordMark, LineKind, Section, Song
from songsheets.compose import chart_keys, keyed_chart, numbers_chart
from songsheets.docx_io import to_bytes
from songsheets.importers.names import read_chart_name
from tests.build_tree import SAMPLE_SOURCE


def sample_text() -> str:
    """Return the Lorem sample source's text (key G), for a test to change and read."""
    return SAMPLE_SOURCE.read_text(encoding="utf-8")


def sample() -> Song:
    """Return the Lorem sample song."""
    return chordpro.read(sample_text())


def with_chord_changed(song: Song, label: str, new_text: str) -> Song:
    """Return ``song`` with the first chord of the section labeled ``label`` set to ``new_text``."""
    body = list(song.body)
    for at, item in enumerate(body):
        if not isinstance(item, Section) or item.label != label:
            continue
        lines = list(item.lines)
        for index, line in enumerate(lines):
            if line.kind is LineKind.LYRIC and line.chords:
                first = line.chords[0]
                marks = (ChordMark(first.index, new_text, first.annotation), *line.chords[1:])
                lines[index] = replace(line, chords=marks)
                body[at] = replace(item, lines=tuple(lines))
                return replace(song, body=tuple(body))
    raise AssertionError(f"no chord in a section labeled {label}")


def song_folder(songs: Path, name: str) -> Path:
    """Make an empty song folder ``name`` (which may hold ``/`` for a container) and return it."""
    folder = songs / name
    folder.mkdir(parents=True)
    return folder


def write_chart(
    folder: Path,
    name: str,
    song: Song,
    *,
    keys: tuple[str, ...] | None = None,
    stamp: int = 1_700_000_000,
) -> Path:
    """Write the toolkit's chart of ``song`` as ``folder/name`` and set its saved time.

    A name that says numbers (``- #``) gives a numbers chart. ``keys`` moves a keyed chart
    to another key (``("A",)``), every chord with it; ``None`` keeps the song's own key.
    """
    said = read_chart_name(name)
    if said is not None and said.numbers:
        built = numbers_chart(song)
    else:
        built = keyed_chart(song, chart_keys(song, keys))
    path = folder / name
    path.write_bytes(to_bytes(built.document))
    os.utime(path, (stamp, stamp))
    return path


def touch(folder: Path, name: str, data: bytes = b"lorem", *, stamp: int = 1_700_000_000) -> Path:
    """Write a small file and set its saved time."""
    path = folder / name
    path.write_bytes(data)
    os.utime(path, (stamp, stamp))
    return path


def tree_listing(root: Path, *, hashes: bool = True) -> dict[str, tuple[object, ...]]:
    """Return every path under ``root`` with what must not change (spec section 2).

    A file gives its size, saved time in nanoseconds and, with ``hashes``, its content
    hash; a folder gives its saved time.
    """
    found: dict[str, tuple[object, ...]] = {}
    for path in sorted(root.rglob("*")):
        info = path.stat()
        name = path.relative_to(root).as_posix()
        if path.is_dir():
            found[name + "/"] = (info.st_mtime_ns,)
        elif hashes:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            found[name] = (info.st_size, info.st_mtime_ns, digest)
        else:
            found[name] = (info.st_size, info.st_mtime_ns)
    return found


def changed_paths(
    before: dict[str, tuple[object, ...]], after: dict[str, tuple[object, ...]]
) -> int:
    """Return how many paths were added, removed or changed between two listings."""
    return sum(before.get(key) != after.get(key) for key in before.keys() | after.keys())
