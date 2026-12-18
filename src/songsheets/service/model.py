"""The plain data a service description becomes (design section 4.4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from songsheets.chords import KEYS, key_pitch


class ServiceError(ValueError):
    """A service description that cannot be used.

    ``problems`` holds one line per fault, each naming the line, song or reading at fault;
    the message is those lines joined.
    """

    def __init__(self, problems: tuple[str, ...]) -> None:
        """Keep every problem; the message lists them one per line."""
        super().__init__("\n".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class Paragraphs:
    """Where a reading's text is in the ``readings-from`` file (decision D18).

    Paragraphs ``first`` to ``last``, counted from 1, and the four lowercase hexadecimal
    digits of their hash as the description gives them. Nothing here checks the hash.
    """

    first: int
    last: int
    hash: str


@dataclass(frozen=True)
class Reading:
    """A Scripture reading: its reference, its translation, and where its text comes from.

    Exactly one of ``paragraphs`` and ``text`` is set.
    """

    reference: str
    translation: str
    paragraphs: Paragraphs | None = None
    text: str | None = None

    @property
    def name(self) -> str:
        """The reading as written, reference then translation: ``Psalm 1:1-2 ESV``."""
        return f"{self.reference} {self.translation}"


@dataclass(frozen=True)
class ServiceSection:
    """A part of the service that is not a song: an ``item`` line, or a bare ``reading`` line.

    A bare ``reading`` line is a section headed ``Reading``. ``line`` is the line number in
    the description.
    """

    line: int
    heading: str
    note: str | None = None
    reading: Reading | None = None
    lyrics_heading: bool = False


@dataclass(frozen=True)
class SongEntry:
    """One ``song`` line: the song folder's name as written, and its options.

    ``number`` is the song's place among the service's songs, from 1. ``keys`` holds the
    service key, or two keys for a song that changes key.
    """

    line: int
    number: int
    name: str
    keys: tuple[str, ...]
    arrangement: str | None = None
    capo: int | None = None
    note: str | None = None
    chart: str | None = None
    skip: tuple[str, ...] = ()
    hymnal: str | None = None

    @property
    def chart_keys(self) -> tuple[str, ...]:
        """The keys the chart is written in: the service keys, ``capo`` half steps lower.

        ``key Bb | capo 3`` gives a G chart. Of the two spellings of one pitch, the one that
        comes first in :data:`songsheets.chords.KEYS` is used (``F#``, not ``Gb``).
        """
        if self.capo is None:
            return self.keys
        return tuple(_key_below(key, self.capo) for key in self.keys)

    @property
    def capo_cue(self) -> str | None:
        """The cue for the road map line, ``capo 3 (Bb)``, or ``None`` with no capo."""
        if self.capo is None:
            return None
        return f"capo {self.capo} ({','.join(self.keys)})"


def _key_below(key: str, half_steps: int) -> str:
    """Return the key ``half_steps`` below ``key``, spelled as the first match in ``KEYS``."""
    pitch = (key_pitch(key) - half_steps) % 12
    return next(name for name in KEYS if key_pitch(name) == pitch)


@dataclass(frozen=True)
class Service:
    """A whole service description, its songs and sections in the order written.

    ``readings_from`` is the notes file as written: a bare file name is looked for in the
    service folder, a relative path is taken from the service folder, and an absolute path
    is used as it is.
    ``lyrics_file`` is ``False`` for ``lyrics-file: none``; ``skip_last`` is the ``N`` of
    ``lyrics-file: skip last N songs``. ``hymnal`` is the ``hymnal:`` line as written, or
    ``None`` without one. ``warnings`` are things to tell the person that do
    not stop the run.
    """

    date: date
    items: tuple[SongEntry | ServiceSection, ...]
    readings_from: str | None = None
    lyrics_file: bool = True
    skip_last: int = 0
    hymnal: str | None = None
    """The description's ``hymnal:`` line as written (``TWC``, ``none``), or None without one."""
    warnings: tuple[str, ...] = ()

    @property
    def songs(self) -> tuple[SongEntry, ...]:
        """The songs alone, in service order."""
        return tuple(item for item in self.items if isinstance(item, SongEntry))

    @property
    def lyrics_songs(self) -> tuple[SongEntry, ...]:
        """The songs the combined lyrics file holds: none, or all but the last ``skip_last``."""
        if not self.lyrics_file:
            return ()
        songs = self.songs
        return songs[: len(songs) - self.skip_last]
