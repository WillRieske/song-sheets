"""A Lorem service folder for tests: a description, a notes file and a Songs tree.

The tests edit the ``default_lines`` strings (the readings, the sections, the
``hymnal 133`` option): change them there, not in a copy.
"""

from collections.abc import Sequence
from pathlib import Path

from songsheets.notes import ParagraphRange, service_option, text_paragraphs
from tests.service_tree import make_songs_tree, write_source

NOTES = "Lorem ipsum dolor.\n\nAll: Sit amet consectetur.\n\nAdipiscing elit sed.\n"
DESCRIPTION_NAME = "2026-01-04 service.txt"
FIRST_SONG = "Dolor Sit"
"""The Songs folder of the first song the default description names."""
SECOND_SONG = "Lorem"
"""The Songs folder of the second song; the default description makes it a hymn."""
TITLES = ("Lorem Title One", "Lorem Title Two")
"""The printed titles of the two songs: they differ from the folder names on purpose."""
BODIES = (
    ("{key: G}", "{start_of_verse: Verse 1}", "[G]Lorem ipsum dolor", "{end_of_verse}"),
    ("{key: G}", "{start_of_verse: Verse 1}", "[G]Sit amet consectetur", "{end_of_verse}"),
)
"""The chords and words of the two songs; each has words the other lacks."""


def default_lines(song: str, hymn: str) -> list[str]:
    """Return a description of one reading, one built song, one section and one hymn."""
    option = service_option(text_paragraphs(NOTES), ParagraphRange(1, 2))
    return [
        "date: 2026-01-04",
        "readings-from: notes.txt",
        "",
        f"item CTW | reading Lorem 1:2, 6 ESV | {option}",
        f"song {song} | key G",
        "item Prayer Time",
        f"song {hymn} | key G | hymnal 133",
    ]


def make_service(root: Path, *, lines: Sequence[str] | None = None) -> Path:
    """Make a service folder and a Songs tree under ``root``; return the description's path.

    The Songs tree is ``tests.service_tree.make_songs_tree``'s, with ``FIRST_SONG`` and
    ``SECOND_SONG`` rewritten to hold a body and a title of their own. With no ``lines`` the
    description uses those two songs. The service folder is ``root/services/2026-01-04``.
    """
    songs = make_songs_tree(root)
    for song, title, body in zip((FIRST_SONG, SECOND_SONG), TITLES, BODIES, strict=True):
        write_source(songs / song, title=title, body=body)
    folder = root / "services" / "2026-01-04"
    folder.mkdir(parents=True)
    (folder / "notes.txt").write_text(NOTES, encoding="utf-8")
    description = folder / DESCRIPTION_NAME
    text = "\n".join(lines if lines is not None else default_lines(FIRST_SONG, SECOND_SONG))
    description.write_text(text + "\n", encoding="utf-8")
    return description


def edit_description(description: Path, old: str, new: str) -> None:
    """Replace the first ``old`` in the description with ``new``."""
    text = description.read_text(encoding="utf-8").replace(old, new, 1)
    description.write_text(text, encoding="utf-8")
