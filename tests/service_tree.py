"""A small Songs folder of Lorem Ipsum song folders, for the service tests.

Every song folder gets its song source, ``<folder name>.cho``, holding only a title unless a
test gives it a body. The tree has one folder of each kind the song lookup must tell
apart (design section 4.3).
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

SONG_FOLDERS = (
    "Lorem Ipsum",
    "Lorem",
    "Lorem (Ipsum)",
    "Lorem, Ipsum",
    "Lorem's Ipsum (Dolor)",
    "L" + chr(0xF6) + "rem (Ipsum)",
    "Twice",
    "Dolor Sit",
    "Dolor Sit/mashup- Lorem + Ipsum",
    "Christmas songs/Amet Consectetur",
    "Christmas songs/mashup- Lorem + Dolor",
    "Psalms/Psalm 1 Lorem",
    "Psalms/Twice",
)
"""Song folders, relative to the Songs folder; each gets its song source."""

OTHER_FOLDERS = (
    "Dolor Sit/Lorem version",
    "Dolor Sit/_backups",
    "Dolor Sit/mashup- Lorem + Ipsum/mashup- Inner",
    "Christmas songs/mashup- Lorem + Dolor/mashup- Deeper",
    "Christmas songs/__Old",
    "__About, Other/Template",
    "__About, Other/Sed Do",
)
"""Folders that are not song folders: a version subfolder, a never-read folder, a mashup
inside a mashup (one inside a song folder's mashup, one inside a mashup that sits directly
in a container), and folders whose names start with ``__``."""


def write_source(
    folder: Path,
    name: str | None = None,
    arrangement: str | None = None,
    *,
    title: str | None = None,
    body: Sequence[str] = (),
) -> Path:
    """Write a Lorem song source in ``folder``, named ``<name or folder name>.cho``.

    The title is ``title`` or the folder's name; ``body`` lines (chords, sections) follow.
    """
    lines = [f"{{title: {title or folder.name}}}"]
    if arrangement is not None:
        lines.append(f"{{x_arrangement: {arrangement}}}")
    lines.extend(body)
    path = folder / f"{name or folder.name}.cho"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def make_songs_tree(root: Path) -> Path:
    """Make the Songs folder under ``root`` and return its path."""
    songs = root / "Songs"
    for relative in SONG_FOLDERS:
        folder = songs / relative
        folder.mkdir(parents=True)
        write_source(folder)
    for relative in OTHER_FOLDERS:
        (songs / relative).mkdir(parents=True)
    return songs
