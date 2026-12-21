"""`sheets import`: write a song source from one of the user's files.

Design: ``2026-12-21-sheets-import-design.md`` (sections 1, 2 and 5). The command reads the
user's file and never changes it, and it never replaces a file: every write is
``files.write_new``. This half finds the request's place (the song folder and the source to
write) and what the folder adds: the reference key and the lyrics sheet that tells which
kind of lyrics sheet a file is.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from songsheets import files
from songsheets.check import CheckError, Sheet, is_ppt_lyrics_name, kind_from_path
from songsheets.chords import ChordError
from songsheets.commands import CommandError
from songsheets.commands.sheet_names import folder_sheets
from songsheets.importers import SourceKind
from songsheets.importers.names import read_chart_name, source_key, variant_note
from songsheets.service.songs import song_folders, version_subfolder_of

_TYPES = (".docx", ".doc", ".txt")
_SOURCE_SUFFIX = ".cho"
_WORD_TYPES = (".docx", ".doc")


@dataclass(frozen=True)
class Request:
    """What the command line asked for (spec section 1)."""

    file: Path
    words: Path | None = None
    as_name: str | None = None


@dataclass(frozen=True)
class Place:
    """Where the import goes: the song folder of the file, and the source to write."""

    folder: Path
    target: Path


def _why(error: OSError) -> str:
    """Return the operating system's reason for ``error``, or the error's own text."""
    return error.strerror or str(error)


def _song_folder(file: Path, songs_root: Path) -> Path:
    """Return the song folder ``file`` is directly in, resolved.

    Raises:
        CommandError: the file is in a version subfolder, or in no song folder, or a folder
            cannot be listed.

    """
    folder = file.resolve().parent
    try:
        if any(song.resolve() == folder for song in song_folders(songs_root)):
            return folder
        song = version_subfolder_of(folder, songs_root)
    except OSError as error:
        where = error.filename or songs_root
        raise CommandError(f"{where}: could not be listed: {_why(error)}") from error
    if song is not None:
        raise CommandError(
            f"{file.name}: in a version subfolder of {song.name}; importing an arrangement "
            "is not built yet"
        )
    raise CommandError(f"{file}: not inside a song folder of the Songs folder")


def find_place(request: Request, songs_root: Path) -> Place:
    """Check the file, the ``--words`` file and the target, reading no file's contents.

    Raises:
        CommandError: any refusal of spec section 1, steps 2 to 4; the message names the
            file or the option.

    """
    file = request.file
    if not file.exists():
        raise CommandError(f"{file}: no such file")
    if not file.is_file():
        raise CommandError(f"{file}: not a file")
    if file.suffix.lower() not in _TYPES:
        raise CommandError(f"{file.name}: import reads .docx, .doc and .txt files only")
    folder = _song_folder(file, songs_root)
    words = request.words
    if words is not None:
        if not words.is_file():
            raise CommandError(f"--words {words}: no such file")
        if words.suffix.lower() != ".docx":
            raise CommandError(f"--words {words.name}: must be a .docx lyrics sheet")
    source = folder / f"{folder.name}{_SOURCE_SUFFIX}"
    if request.as_name is None:
        if source.is_file():
            raise CommandError(
                f"{folder.name}: already has a song source, {source.name}, which was not "
                "changed; to write this import beside it for merging by hand, give "
                "--as <file name>.cho"
            )
        return Place(folder, source)
    if not source.is_file():
        raise CommandError(
            f"--as: {folder.name} has no song source yet; leave out --as and the import "
            "becomes its source"
        )
    try:
        target = files.check_as_name(request.as_name, folder=folder, suffix=_SOURCE_SUFFIX)
    except files.AsNameError as error:
        raise CommandError(str(error)) from error
    return Place(folder, target)


def plain_keyed_charts(folder: Path) -> list[Path]:
    """Return the folder's plain keyed charts (`.docx` and `.doc`), newest first.

    Plain: the name gives a key, no note after it and no variant note before it (spec
    section 2). Word's ``~$`` owner files are passed over. Saved times are compared to the
    second; of two saved in the same second the later name in alphabetical order comes
    first, ignoring letter case.

    Raises:
        OSError: the folder cannot be listed.

    """
    found: list[tuple[int, str, Path]] = []
    for path in folder.iterdir():
        if (
            path.name.startswith(files.WORD_LOCK_PREFIX)
            or path.suffix.lower() not in _WORD_TYPES
            or not path.is_file()
        ):
            continue
        name = read_chart_name(path.name)
        if name is None or name.numbers or not name.keys or not name.plain:
            continue
        if variant_note(path.name, folder.name) is not None:
            continue
        found.append((int(path.stat().st_mtime), path.name.casefold(), path))
    found.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item[2] for item in found]


def reference_key(folder: Path, echo: Callable[[str], None]) -> tuple[str, str] | None:
    """Return the key, as written, and the name of the folder's newest plain keyed chart.

    A chart whose key cannot be read is passed over with a line to ``echo``, given
    unindented. None when the folder has no such chart (decision D20: the key is then C).

    Raises:
        OSError: the folder cannot be listed.

    """
    for path in plain_keyed_charts(folder):
        name = read_chart_name(path.name)
        if name is None:  # plain_keyed_charts lists only names that read
            continue
        written = name.keys[0]
        try:
            source_key(written)
        except ChordError as error:
            echo(f"not used for the key: {path.name}: {error}")
            continue
        return written, path.name
    return None


def sheet_hint(path: Path) -> SourceKind | None:
    """Return the kind of lyrics sheet a file's name and folder say it is, or None.

    A congregation sheet by its name, or a plain ``- lyrics`` beside a ``- PPT lyrics`` sheet
    (decision B13), is a congregation sheet; ``- PPT lyrics`` is a slide sheet; a plain
    ``- lyrics`` with nothing to settle it, a chart, and a name `sheets check` refuses give
    None, and the importer guesses.
    """
    try:
        kind, _ = kind_from_path(path)
    except CheckError:
        return None
    if kind.sheet is Sheet.CONGREGATION_LYRICS:
        return SourceKind.CONGREGATION_SHEET
    if kind.sheet is Sheet.SLIDE_LYRICS and is_ppt_lyrics_name(path.name):
        return SourceKind.SLIDE_SHEET
    return None


def folder_lyrics_sheet(folder: Path) -> Path | None:
    """Return the folder's newest slide lyrics sheet, else its newest congregation sheet.

    Kinds are those of ``check.kind_from_path``, so in an older folder the slide sheet is
    the ``PPT lyrics`` one.

    Raises:
        OSError: the folder cannot be listed.

    """
    congregation: Path | None = None
    for sheet in folder_sheets(folder):
        try:
            kind, _ = kind_from_path(sheet.path)
        except CheckError:
            continue
        if kind.sheet is Sheet.SLIDE_LYRICS:
            return sheet.path
        if kind.sheet is Sheet.CONGREGATION_LYRICS and congregation is None:
            congregation = sheet.path
    return congregation
