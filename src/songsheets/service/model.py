"""The plain data a service description becomes (design section 4.4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from songsheets.chords import KEYS, Key, key_pitch, parallel_minor, relative_minor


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


READING_HEADING = "Reading"
"""The heading of a bare ``reading`` line's section."""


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
    in_lyrics: bool = True
    """False for ``not-in-lyrics``: the reading is in the chords file, not the lyrics file."""


@dataclass(frozen=True)
class SongEntry:
    """One ``song`` line: the song folder's name as written, and its options.

    ``number`` is the song's place among the service's songs, from 1. ``keys`` holds the
    service key, or two keys for a song that changes key, as written (a minor key such as
    ``Em`` included). ``roadmap`` replaces the song source's road map for this service.
    ``hymnal`` is the number a ``hymnal 517`` or ``hymnal GS 517`` option gives, and
    ``hymnal_book`` the hymnal that option names, in capitals, or None when it names none.
    ``words`` is the road map of the words the lyrics file prints for the song, or None.
    """

    line: int
    number: int
    name: str
    keys: tuple[Key, ...]
    arrangement: str | None = None
    capo: int | None = None
    note: str | None = None
    chart: str | None = None
    skip: tuple[str, ...] = ()
    roadmap: str | None = None
    hymnal: str | None = None
    hymnal_book: str | None = None
    no_key_change: bool = False
    repeat_chorus: bool = False
    words: str | None = None

    @property
    def chart_keys(self) -> tuple[str, ...]:
        """The keys the chart is written in: each key's major, ``capo`` half steps lower.

        ``key Bb | capo 3`` gives a G chart; ``key Em`` (no capo) gives a G chart. Of the two
        spellings of one pitch, the one that comes first in :data:`songsheets.chords.KEYS` is used.
        """
        majors = tuple(key.major for key in self.keys)
        if self.capo is None:
            return majors
        return tuple(_key_below(major, self.capo) for major in majors)

    @property
    def capo_cue(self) -> str | None:
        """The cue for the road map line, ``capo 3 (Bb)`` or ``capo 2 (Em)``, else None."""
        if self.capo is None:
            return None
        return f"capo {self.capo} ({','.join(key.name for key in self.keys)})"

    @property
    def minor(self) -> tuple[bool, ...]:
        """For each key, whether the service line wrote it minor."""
        return tuple(key.minor for key in self.keys)


def _key_below(key: str, half_steps: int) -> str:
    """Return the key ``half_steps`` below ``key``, spelled as the first match in ``KEYS``."""
    pitch = (key_pitch(key) - half_steps) % 12
    return next(name for name in KEYS if key_pitch(name) == pitch)


def minor_key_problem(keys: tuple[Key, ...]) -> str | None:
    """Return what is wrong with ``keys`` for a song marked minor, or None when all are minor.

    The message offers the two minor keys the first major key may have meant: the one on its
    tonic and its relative minor (``key E``: ``Em`` or ``C#m``).
    """
    major = next((key for key in keys if not key.minor), None)
    if major is None:
        return None
    same, relative = parallel_minor(major.name), relative_minor(major.name)
    if len(keys) == 1:
        return f"this song is minor; write key {same} or key {relative}"
    return (
        f"this song is minor, and {major.name} is a major key; "
        f"write {same} or {relative} in its place"
    )


@dataclass(frozen=True)
class Service:
    """A whole service description, its songs and sections in the order written.

    ``readings_from`` is the notes file as written: a bare file name is looked for in the
    service folder, a relative path is taken from the service folder, and an absolute path
    is used as it is.
    ``lyrics_file`` is ``False`` for ``lyrics-file: none``; ``skip_last`` is the ``N`` of
    ``lyrics-file: skip last N songs``. ``warnings`` are things to tell the person that do
    not stop the run.
    """

    date: date
    items: tuple[SongEntry | ServiceSection, ...]
    readings_from: str | None = None
    lyrics_file: bool = True
    skip_last: int = 0
    hymnal: str | None = None
    """The description's ``hymnal:`` line as written (``TWC``, ``TWC, GS``, ``none``), or None."""
    warnings: tuple[str, ...] = ()
    church: str | None = None
    """The description's ``church:`` line (the church's name), or None without one."""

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
