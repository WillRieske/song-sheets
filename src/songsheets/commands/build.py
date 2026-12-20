"""`sheets build`: write one song's Word sheets from its song source.

Design: ``docs/superpowers/specs/2026-12-20-sheets-build-design.md`` (and parent spec
section 4.3). Every sheet is built in memory, every target is judged, and only then is
anything written: a target that differs stops the run unless ``--overwrite`` is given, and a
replaced file is backed up first.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from songsheets import files
from songsheets.chordpro import ChordProError, Section, Song, read_file
from songsheets.commands import CommandError
from songsheets.commands.sheet_names import SheetKind, folder_sheets, name_start, sheet_name
from songsheets.compose import (
    ComposeError,
    FolderChart,
    chart_keys,
    congregation_lyrics,
    has_chords,
    has_words,
    keyed_chart,
    numbers_chart,
    slide_lyrics,
    source_keys,
)
from songsheets.docx_io import Document, from_bytes, to_bytes
from songsheets.importers import SongImportError, import_file
from songsheets.service.songs import SongLookupError, find_song_folder, song_source


@dataclass(frozen=True)
class Request:
    """What the command line asked for (spec section 1)."""

    song: str
    arrangement: str | None = None
    keys: tuple[str, ...] | None = None
    numbers: bool = False
    lyrics: bool = False
    congregation: bool = False
    large_print: bool = False
    skip: tuple[str, ...] = ()
    as_name: str | None = None
    overwrite: bool = False

    @property
    def kinds(self) -> tuple[SheetKind, ...]:
        """The sheets asked for, in the order they are built and printed."""
        wanted = (
            (SheetKind.KEYED, self.keys is not None),
            (SheetKind.NUMBERS, self.numbers),
            (SheetKind.SLIDE, self.lyrics),
            (SheetKind.CONGREGATION, self.congregation),
        )
        return tuple(kind for kind, asked in wanted if asked)


def check_options(request: Request) -> None:
    """Refuse options that cannot go together, before anything is read (spec section 1).

    The key count is checked here with the command-line wording; ``compose`` checks it again
    (``chart._check_key_count``) for a caller that is not the command line.

    Raises:
        CommandError: ``--large-print`` (not built yet), an empty ``--key``, three or more
            keys, ``--as`` with other than one sheet, or ``--as`` with ``--overwrite``.

    """
    if request.large_print:
        raise CommandError("--large-print: large print is not built yet")
    if request.keys is not None and not request.keys:
        raise CommandError("--key: give a key")
    if request.keys is not None and len(request.keys) not in (1, 2):
        raise CommandError(
            f"--key {','.join(request.keys)}: give one key, or two for a song that changes key"
        )
    if request.as_name is not None:
        if len(request.kinds) != 1:
            raise CommandError("--as: names one sheet; ask for exactly one")
        if request.overwrite:
            raise CommandError("--as never replaces a file; leave out --overwrite")


@dataclass(frozen=True)
class Found:
    """The song asked for: its folder, the source to build from, and that source read."""

    song_folder: Path
    source: Path
    song: Song


def find(request: Request, songs_root: Path) -> Found:
    """Find the song folder, its source (or the arrangement's) and read it.

    The library's messages are printed as they are: each already starts with the file's name.

    Raises:
        CommandError: no such song, a name in two places, no song source, an arrangement
            not found, a source that is not valid ChordPro, or a folder or source the
            operating system refuses.

    """
    try:
        folder = find_song_folder(songs_root, request.song)
        source = song_source(folder, request.arrangement)
        song = read_file(source)
    except (SongLookupError, ChordProError) as error:
        raise CommandError(str(error)) from error
    except OSError as error:
        where = error.filename or request.song
        raise CommandError(f"{where}: cannot be read: {error.strerror or error}") from error
    return Found(folder, source, song)


def listing(found: Found) -> list[str]:
    """Return what ``build`` with no sheet flag prints: the sheets the source can build."""
    lines = [f"{found.song_folder.name}: sheets this source can build"]
    if has_chords(found.song):
        try:
            keys = " then ".join(source_keys(found.song))
        except ComposeError as error:
            lines.append(f"  keyed chart: cannot be built: {error}")
            lines.append(f"  numbers chart: cannot be built: {error}")
        else:
            lines.append(f"  keyed chart: --key <key> (the source is in {keys})")
            lines.append("  numbers chart: --numbers")
    if has_words(found.song):
        lines.append("  slide lyrics sheet: --lyrics")
        lines.append("  congregation lyrics sheet: --congregation")
    return lines


@dataclass(frozen=True)
class Planned:
    """One sheet built in memory: where it goes, its bytes, and the notes its build gave.

    ``document`` is ``data`` read back as a file is read, so it compares like one.
    """

    kind: SheetKind
    target: Path
    data: bytes
    document: Document
    notes: tuple[str, ...]


def folder_charts(folder: Path, echo: Callable[[str], None]) -> tuple[FolderChart, ...]:
    """Return the section labels of the charts in ``folder``, newest first.

    For the lyrics sheets' message when a road map token's section is only in a chart
    (parent spec 4.1). A chart that cannot be imported is passed over with a note.
    """
    charts: list[FolderChart] = []
    for sheet in folder_sheets(folder):
        if not sheet.kind.is_chart:
            continue
        try:
            imported = import_file(sheet.path)
        except SongImportError as error:
            echo(f"  not read for the road map lookup: {error}")
            continue
        labels = tuple(item.label for item in imported.song.body if isinstance(item, Section))
        charts.append(FolderChart(sheet.path.name, labels))
    return tuple(charts)


def plan_sheets(found: Found, request: Request, *, echo: Callable[[str], None]) -> list[Planned]:
    """Build every sheet asked for, in memory, and give each its target.

    Raises:
        CommandError: a sheet cannot be built (``compose`` says why, after the sheet's
            kind), an ``--as`` name is refused, or the folder cannot be listed.

    """
    folder = found.source.parent
    try:
        start = name_start(folder, found.song_folder)
        lyrics = request.lyrics or request.congregation
        charts = folder_charts(folder, echo) if lyrics else ()
    except OSError as error:
        reason = error.strerror or error
        raise CommandError(f"{folder}: the folder cannot be listed: {reason}") from error
    planned: list[Planned] = []
    song, skip = found.song, request.skip
    for kind in request.kinds:
        keys: tuple[str, ...] = ()  # the keys a name carries: a keyed chart's only
        try:
            if kind is SheetKind.KEYED:
                keys = chart_keys(song, request.keys)
                built = keyed_chart(song, request.keys or (), skip=skip)
            elif kind is SheetKind.NUMBERS:
                built = numbers_chart(song, skip=skip)
            elif kind is SheetKind.SLIDE:
                built = slide_lyrics(song, skip=skip, folder_charts=charts)
            else:
                built = congregation_lyrics(song, skip=skip, folder_charts=charts)
        except ComposeError as error:
            raise CommandError(f"{kind.value}: {error}") from error
        if request.as_name is not None:
            try:
                target = files.check_as_name(request.as_name, folder=folder, suffix=".docx")
            except files.AsNameError as error:
                raise CommandError(str(error)) from error
        else:
            name = sheet_name(
                start, kind, keys=keys, arrangement=found.song.arrangement, skip=request.skip
            )
            target = folder / name
        data = to_bytes(built.document)
        document = from_bytes(data, str(target), tab_text=" ")
        planned.append(Planned(kind, target, data, document, built.notes))
    return planned
