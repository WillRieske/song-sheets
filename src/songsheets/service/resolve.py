"""Join a service description to the Songs folder: the plain data ``compose`` builds from.

:func:`resolve` finds every song's folder, song source and any ``chart:`` chart, and the
notes file, and reports every one it cannot find at once. :func:`combined_file_names` and
:func:`planned_shortcuts` name the files a service run writes in the service folder.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from songsheets.service.model import Service, ServiceError, ServiceSection, SongEntry
from songsheets.service.shortcuts import shortcut_name
from songsheets.service.songs import (
    NoSongSourceError,
    SongLookupError,
    find_song_folder,
    find_variant_chart,
    song_source,
)


@dataclass(frozen=True)
class ResolvedSong:
    """A song line with its song folder, the song source to build from, and any chart.

    ``chart`` is the existing chart a ``chart:`` option names, to be pasted instead of
    built; ``None`` without that option. A pasted chart is not built from a song source, so
    ``source`` is ``None`` for a ``chart:`` song whose folder has none; every other song has
    one.
    """

    entry: SongEntry
    folder: Path
    source: Path | None
    chart: Path | None = None


@dataclass(frozen=True)
class ResolvedService:
    """A service whose songs and notes file have all been found.

    ``folder`` is the service folder; ``readings_from`` the notes file, or ``None`` when the
    description has no ``readings-from:`` line. ``items`` keeps the description's order.
    """

    service: Service
    folder: Path
    readings_from: Path | None
    items: tuple[ResolvedSong | ServiceSection, ...]

    @property
    def songs(self) -> tuple[ResolvedSong, ...]:
        """The songs alone, in service order."""
        return tuple(item for item in self.items if isinstance(item, ResolvedSong))

    @property
    def lyrics_songs(self) -> tuple[ResolvedSong, ...]:
        """The songs the combined lyrics file holds (see ``Service.lyrics_songs``)."""
        return self.songs[: len(self.service.lyrics_songs)]


def resolve(service: Service, songs_root: Path, service_folder: Path) -> ResolvedService:
    """Find every song of ``service`` under ``songs_root``, and its notes file.

    A bare notes file name is looked for in ``service_folder``; a relative path is taken from
    ``service_folder``; an absolute path is used as it is. Nothing is read beyond what
    finding needs: an ``{x_arrangement}`` is read only for a song with ``arrangement``.

    Raises:
        ServiceError: One problem per song, chart or notes file that cannot be found; each
            names the line and the song or file.

    """
    problems: list[str] = []
    readings_from = None
    if service.readings_from is not None:
        readings_from = service_folder / service.readings_from
        if not readings_from.is_file():
            problems.append(_missing_notes_fault(service.readings_from))
    items: list[ResolvedSong | ServiceSection] = []
    for item in service.items:
        if isinstance(item, ServiceSection):
            items.append(item)
            continue
        try:
            items.append(_resolve_song(item, songs_root))
        except SongLookupError as error:
            problems.append(f"line {item.line}: {error}")
    if problems:
        raise ServiceError(tuple(problems))
    return ResolvedService(service, service_folder, readings_from, tuple(items))


def _missing_notes_fault(readings_from: str) -> str:
    """Say the notes file was not found, and where, without printing an absolute path."""
    path = Path(readings_from)
    if path.is_absolute():
        return f"readings-from: {path.name!r} was not found; the path given was absolute"
    if len(path.parts) == 1:
        return (
            f"readings-from: {readings_from!r} was not found; "
            f"looked for {path.name} in the service folder"
        )
    return (
        f"readings-from: {readings_from!r} was not found; "
        f"looked for {path.name} from the service folder"
    )


def _resolve_song(entry: SongEntry, songs_root: Path) -> ResolvedSong:
    """Find one song's folder, source and chart; raises ``SongLookupError``.

    A ``chart:`` song needs no song source to be pasted, so a source that cannot be found for
    it is left as ``None`` (the command asks for one only when the lyrics file must print the
    song's words). Only a folder with no song source at all qualifies; an ambiguous or missing
    arrangement, or an unreadable ``.cho``, still raises.
    """
    folder = find_song_folder(songs_root, entry.name)
    if entry.chart is None:
        return ResolvedSong(entry, folder, song_source(folder, entry.arrangement))
    chart = find_variant_chart(folder, entry.chart)
    try:
        source: Path | None = song_source(folder, entry.arrangement)
    except NoSongSourceError:
        source = None
    return ResolvedSong(entry, folder, source, chart)


@dataclass(frozen=True)
class CombinedNames:
    """The names of a service's combined files (decision D16; rules document 3A)."""

    chords: str
    large_print: str
    lyrics: str


def combined_file_names(day: date) -> CombinedNames:
    """Return the combined file names for a service date, in the ``m-d-yy`` form.

    2026-01-04 gives ``1-4-26 chords.docx``, ``1-4-26 chords (large print).docx`` and
    ``1-4-26 lyrics.docx``.
    """
    stem = f"{day.month}-{day.day}-{day.year % 100:02d}"
    return CombinedNames(
        chords=f"{stem} chords.docx",
        large_print=f"{stem} chords (large print).docx",
        lyrics=f"{stem} lyrics.docx",
    )


@dataclass(frozen=True)
class PlannedShortcut:
    """A shortcut a service run makes: where it goes and the folder it opens.

    ``target`` is the song folder, or the version subfolder that holds an arrangement's
    song source.
    """

    path: Path
    target: Path


def planned_shortcuts(resolved: ResolvedService) -> tuple[PlannedShortcut, ...]:
    """Return one shortcut per song, numbered in service order, in the service folder.

    Each opens the folder that holds the song source the service uses: the song's folder (a
    mashup's or a container song's folder included), or, for an arrangement whose source
    sits in a version subfolder, that subfolder. Each is named from the song folder's own
    spelling (rules document 3A item 8).
    """
    return tuple(
        PlannedShortcut(
            resolved.folder / shortcut_name(song.entry.number, song.folder.name),
            # The source is directly in the song folder or in one of its version
            # subfolders (``song_source``), so its parent is the folder to open; a pasted
            # chart with no source opens the song folder.
            song.folder if song.source is None else song.source.parent,
        )
        for song in resolved.songs
    )
