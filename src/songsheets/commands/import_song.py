"""`sheets import`: write a song source from one of the user's files.

Design: ``2026-12-21-sheets-import-design.md`` (sections 1 to 5). The command reads the
user's file and never changes it, and it never replaces a file: every write is
``files.write_new``. The first half finds the request's place (the song folder and the source to
write) and what the folder adds: the reference key, the kind hint taken from the file's own
name and folder, and the lyrics sheet a chart is compared with. The second half reads the
file, prints what was found and the round trip, writes the source and defines the command
line.
"""

from __future__ import annotations

import argparse
import contextlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from songsheets import files, profile
from songsheets.check import CheckError, Sheet, is_ppt_lyrics_name, kind_from_path
from songsheets.chordpro import ChordProError, LineKind, Section, Song, write
from songsheets.chords import ChordError
from songsheets.commands import Command, CommandError, why
from songsheets.commands.drawings import Drawings
from songsheets.commands.round_trip import RoundTrip, not_run, round_trip
from songsheets.commands.sheet_names import folder_sheets, newest_first_key
from songsheets.compose import has_words
from songsheets.importers import (
    Imported,
    ImportOptions,
    SongImportError,
    SourceKind,
    import_file,
    lines_divided_by,
    merge_words,
)
from songsheets.importers.names import (
    ChartName,
    is_large_print,
    passed_over,
    read_chart_name,
    source_key,
    variant_note,
)
from songsheets.importers.result import checked_song
from songsheets.render import Page, RenderError, convert
from songsheets.render.process import work_folder
from songsheets.service.songs import song_folders, version_subfolder_of

_TYPES = (".docx", ".doc", ".txt")
_SOURCE_SUFFIX = ".cho"
_WORD_TYPES = (".docx", ".doc")
_LYRICS_KINDS = (SourceKind.SLIDE_SHEET, SourceKind.CONGREGATION_SHEET)
_FILLED = ("title", "composer", "copyright", "ccli", "tempo", "time", "roadmap")
_LARGE_PRINT_REASON = "a large print chart is laid out at 14 pt, which is not built yet"


@dataclass(frozen=True)
class Request:
    """What the command line asked for (spec section 1)."""

    file: Path
    words: Path | None = None
    as_name: str | None = None


@dataclass(frozen=True)
class Place:
    """Where the import goes: the song folder of the file, and the source to write.

    ``folder`` is the resolved folder the file is in, where the source is written; ``entry``
    is the song folder as the Songs folder lists it, which names the song and the source.
    """

    folder: Path
    target: Path
    entry: Path

    @property
    def name(self) -> str:
        """Return the song folder's name as the Songs folder lists it."""
        return self.entry.name


def _resolved(path: Path) -> Path:
    """Return ``path`` resolved.

    Raises:
        CommandError: the operating system cannot resolve the path.

    """
    try:
        return path.resolve()
    except OSError as error:
        raise CommandError(f"{path}: cannot be read: {why(error)}") from error


def _song_folder(file: Path, songs_root: Path) -> tuple[Path, Path]:
    """Return the folder ``file`` is directly in, resolved, and its entry in the Songs folder.

    Raises:
        CommandError: the file is in a version subfolder, or in no song folder, or a folder
            cannot be listed.

    """
    folder = _resolved(file.parent)
    try:
        for song in song_folders(songs_root):
            if song.resolve() == folder:
                return folder, song
        version_of = version_subfolder_of(folder, songs_root)
    except OSError as error:
        where = error.filename or songs_root
        raise CommandError(f"{where}: could not be listed: {why(error)}") from error
    if version_of is not None:
        raise CommandError(
            f"{file.name}: in a version subfolder of {version_of.name}; importing an arrangement "
            "is not built yet"
        )
    raise CommandError(f"{file}: not inside a song folder of the Songs folder")


def _same_name_entries(folder: Path, name: str) -> list[Path]:
    """Return the entries of ``folder`` called ``name``, ignoring letter case."""
    try:
        return [path for path in folder.iterdir() if path.name.casefold() == name.casefold()]
    except OSError as error:
        raise CommandError(f"{folder}: could not be listed: {why(error)}") from error


def _found_path(path: Path, songs_root: Path) -> Path | None:
    """Return ``path`` where the command runs, else under the Songs folder, else ``None``.

    A full path is looked for once.

    Raises:
        OSError: the operating system cannot say whether a path exists.

    """
    if path.exists():
        return path
    if path.is_absolute():
        return None
    inside = songs_root / path
    return inside if inside.exists() else None


def _missing(path: Path, option: str) -> CommandError:
    """Return the refusal for a file found nowhere; a relative path was tried in two places."""
    where = "" if path.is_absolute() else ", here or in the Songs folder"
    return CommandError(f"{option}{path}: no such file{where}")


def located(path: Path, songs_root: Path, *, option: str = "") -> Path:
    """Return the path of a file named on the command line.

    A relative path is looked for where the command runs, then in the Songs folder. ``option``
    is the text before the path in a refusal (``--words ``).

    Raises:
        CommandError: neither place has the file, or the operating system cannot say.

    """
    try:
        found = _found_path(path, songs_root)
    except OSError as error:
        raise CommandError(f"{path}: cannot be read: {why(error)}") from error
    if found is None:
        raise _missing(path, option)
    return found


def located_request(request: Request, songs_root: Path) -> Request:
    """Return ``request`` with its file and ``--words`` file located (see :func:`located`).

    A ``--words`` file found nowhere is left as given; :func:`find_place` refuses it after the
    file's own checks.

    Raises:
        CommandError: the file is found in neither place.

    """
    words = request.words
    if words is not None:
        with contextlib.suppress(CommandError):
            words = located(words, songs_root, option="--words ")
    return replace(request, file=located(request.file, songs_root), words=words)


def find_place(request: Request, songs_root: Path) -> Place:
    """Check the file, the ``--words`` file and the target of a located request.

    ``request`` comes from :func:`located_request`, so a relative file is already found in the
    Songs folder. No file's contents are read.

    Raises:
        CommandError: any refusal of spec section 1, steps 2 to 4; the message names the
            file or the option.

    """
    file = request.file
    try:
        if not file.is_file():
            raise CommandError(f"{file}: not a file")
    except OSError as error:
        raise CommandError(f"{file}: cannot be read: {why(error)}") from error
    if file.suffix.lower() not in _TYPES:
        raise CommandError(f"{file.name}: import reads .docx, .doc and .txt files only")
    folder, entry = _song_folder(file, songs_root)
    words = request.words
    if words is not None:
        try:
            if not words.exists():
                raise _missing(words, "--words ")
            if not words.is_file():
                raise CommandError(f"--words {words}: not a file")
        except OSError as error:
            raise CommandError(f"{words}: cannot be read: {why(error)}") from error
        if words.suffix.lower() != ".docx":
            raise CommandError(f"--words {words.name}: must be a .docx lyrics sheet")
    source_name = f"{entry.name}{_SOURCE_SUFFIX}"
    same = _same_name_entries(folder, source_name)
    try:
        if any(path.is_dir() for path in same):
            raise CommandError(f"{source_name}: is a folder, not a song source")
        has_source = any(path.is_file() for path in same)
    except OSError as error:
        raise CommandError(f"{folder / source_name}: cannot be read: {why(error)}") from error
    source = folder / source_name
    if request.as_name is None:
        if has_source:
            raise CommandError(
                f"{entry.name}: already has a song source, {same[0].name}, which was not "
                "changed; to write this import beside it for merging by hand, give "
                "--as <file name>.cho"
            )
        return Place(folder, source, entry)
    if not has_source:
        raise CommandError(
            f"--as: {entry.name} has no song source yet; leave out --as and the import "
            "becomes its source"
        )
    try:
        target = files.check_as_name(request.as_name, folder=folder, suffix=_SOURCE_SUFFIX)
    except files.AsNameExistsError as error:
        raise CommandError(f"{error}; import never replaces a source or file") from error
    except files.AsNameError as error:
        raise CommandError(str(error)) from error
    return Place(folder, target, entry)


def plain_keyed_charts(folder: Path, folder_name: str) -> list[tuple[Path, ChartName]]:
    """Return the folder's plain keyed charts (`.docx` and `.doc`) with their names, newest first.

    Plain: the name gives a key, no note after it and no variant note before it (spec
    section 2; ``folder_name`` is the song folder's name, which tells a variant note from the
    folder's own parentheses). Word's ``~$`` owner files are passed over. Saved times are
    compared to the second; of two saved in the same second the later name in alphabetical
    order comes first, ignoring letter case.

    Raises:
        OSError: the folder cannot be listed.

    """
    found: list[tuple[tuple[int, str], Path, ChartName]] = []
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
        if variant_note(path.name, folder_name) is not None:
            continue
        found.append((newest_first_key(path), path, name))
    found.sort(key=lambda item: item[0], reverse=True)
    return [(path, name) for _, path, name in found]


def reference_key(
    folder: Path, folder_name: str, echo: Callable[[str], None]
) -> tuple[str, str] | None:
    """Return the key, as written, and the name of the folder's newest plain keyed chart.

    A chart whose key cannot be read is passed over with a line to ``echo``, given
    unindented. None when the folder has no such chart (decision D20: the key is then C).

    Raises:
        OSError: the folder cannot be listed.

    """
    for path, name in plain_keyed_charts(folder, folder_name):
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


@dataclass(frozen=True)
class _Read:
    """One file as imported: what it gave, the name shown for it, and the file compared."""

    imported: Imported
    name: str
    compared: Path
    converted: bool = False


def _read(
    path: Path,
    options: ImportOptions,
    to_docx: Callable[[Path, Path], Path],
    stack: contextlib.ExitStack,
) -> _Read:
    """Import ``path``; an old ``.doc`` is converted to a ``.docx`` copy first.

    The copy lives in a work folder that ``stack`` removes, so it outlasts the round trip.

    Raises:
        CommandError: the file cannot be converted or imported; the message names the file
            as the user gave it.

    """
    compared, converted = path, False
    if path.suffix.lower() == ".doc":
        try:
            folder = stack.enter_context(work_folder(quiet_removal=True))
            compared, converted = to_docx(path, folder), True
        except RenderError as error:
            raise CommandError(f"{path.name}: could not be converted from .doc: {error}") from error
        except OSError as error:
            raise CommandError(
                f"{path.name}: could not be converted from .doc: {why(error)}"
            ) from error
    try:
        imported = import_file(compared, options)
    except SongImportError as error:
        message = str(error)
        if converted and message.startswith(f"{compared.name}:"):
            message = path.name + message[len(compared.name) :]
        raise CommandError(message) from error
    return _Read(imported, path.name, compared, converted)


def _count_chords(song: Song) -> int:
    """Count the song's chords: lead-ins and chord-only lines included, no annotations or bars."""
    count = 0
    for item in song.body:
        for line in item.lines if isinstance(item, Section) else (item,):
            if line.kind is LineKind.LYRIC:
                count += sum(not mark.annotation for mark in line.chords)
                count += int(line.lead_in is not None and not line.lead_in.annotation)
            elif line.kind is LineKind.CHORDS_ONLY:
                count += sum(token != "|" and not token.startswith("*") for token in line.tokens)
    return count


def _read_line(read: _Read, hinted: bool) -> str:
    """Return the ``read:`` line for one file."""
    imported = read.imported
    details = [imported.kind.value]
    if imported.numbers:
        details.append("in numbers")
    if hinted and imported.kind in _LYRICS_KINDS:
        details.append("by its name")
    if read.converted:
        details.append("converted from .doc by LibreOffice")
    return f"  read: {read.name} ({', '.join(details)})"


def _key_line(imported: Imported, key_chart: tuple[str, str] | None) -> str:
    """Return the ``key:`` line: the source's key and where it came from."""
    key = imported.song.key
    if key is None:
        return "  key: none (words only)"
    if not imported.numbers:
        return f"  key: {imported.key_origin}"
    if key_chart is None:
        return f"  key: {key} (the folder has no plain keyed chart)"
    written, name = key_chart
    where = f"{name} (the folder's newest plain keyed chart)"
    if written != key:
        return f"  key: {key}, from {written}, the key of {where}"
    return f"  key: {key}, from {where}"


def _notes(heading: str, imported: Imported) -> list[str]:
    """Return a file's notes under ``heading``, and its ``left behind:`` line when it has one."""
    if imported.notes:
        lines = [f"  {heading}:", *(f"    {note}" for note in imported.notes)]
    else:
        lines = [f"  {heading}: none"]
    left = [
        f"{name} {count}"
        for name, count in imported.left_behind.items()
        if count and name != "tabs"
    ]
    if left:
        lines.append(f"  left behind: {', '.join(left)}")
    return lines


def _divided(chart: Imported, folder: Path, license_number: str) -> list[str]:
    """Return the lines on what the folder's lyrics sheet divides (spec section 2).

    Raises:
        OSError: the folder cannot be listed.

    """
    sheet = folder_lyrics_sheet(folder)
    if sheet is None:
        return []
    options = ImportOptions(ccli_license=license_number, sheet_kind=sheet_hint(sheet))
    try:
        words = import_file(sheet, options)
    except SongImportError as error:
        reason = str(error).removeprefix(f"{sheet.name}: ")
        return [f"  not compared with {sheet.name}: {reason}"]
    if words.kind not in _LYRICS_KINDS:
        return [f"  not compared with {sheet.name}: it holds chord lines"]
    divided = lines_divided_by(chart.song, words.song)
    if not divided:
        return [f"  compared with {sheet.name}: no line divided"]
    return [f"  compared with {sheet.name}:", *(f"    {line}" for line in divided)]


def _joined(chords: _Read, words: _Read) -> tuple[Imported, list[str]]:
    """Join the chords file and the words sheet; return the result and what was filled.

    Raises:
        CommandError: either file is the wrong kind, or the words do not match.

    """
    if chords.imported.kind in _LYRICS_KINDS:
        raise CommandError(
            f"{chords.name}: holds no chords; --words takes the chords from <file> and the "
            "words from the lyrics sheet"
        )
    if words.imported.kind not in _LYRICS_KINDS:
        raise CommandError(f"--words {words.name}: holds chord lines; it must be a lyrics sheet")
    try:
        merged = merge_words(chords.imported.song, words.imported.song)
    except SongImportError as error:
        raise CommandError(str(error)) from error
    filled = {
        name: getattr(chords.imported.song, name)
        for name in _FILLED
        if getattr(merged.song, name) is None and getattr(chords.imported.song, name) is not None
    }
    lines = [f"  filled from {chords.name}: {', '.join(filled)}"] if filled else []
    try:
        song = checked_song(replace(merged.song, **filled))
    except SongImportError as error:
        raise CommandError(str(error)) from error
    return replace(merged, song=song), lines


def _round_trip(
    read: _Read, request: Request, song_name: str, draw: Callable[[Path], Sequence[Page]]
) -> RoundTrip:
    """Run the round trip where there is one, else say why not (spec section 4)."""
    if request.words is not None:
        return not_run("the chords and the words came from two files")
    if read.imported.kind in _LYRICS_KINDS:
        return not_run("the source has no chords")
    if read.imported.kind is SourceKind.TEXT_CHART:
        return not_run("a text file has no drawn chart to compare with")
    if is_large_print(read.name, song_name):
        return not_run(_LARGE_PRINT_REASON)
    return round_trip(read.imported, read.compared, draw=draw)


def run_import(
    request: Request,
    songs_root: Path,
    *,
    license_number: str,
    echo: Callable[[str], None],
    draw: Callable[[Path], Sequence[Page]],
    to_docx: Callable[[Path, Path], Path],
) -> int:
    """Import the file and write the song source; print what was read and the round trip.

    Returns 0 when the source was written, 1 when the write failed (then ``nothing was
    written`` is the last line).

    Raises:
        CommandError: a refusal of spec section 1; nothing is written.

    """
    request = located_request(request, songs_root)
    place = find_place(request, songs_root)
    folder = place.folder
    skipped: list[str] = []
    with contextlib.ExitStack() as stack:
        try:
            key_chart = reference_key(folder, place.name, skipped.append)
        except OSError as error:
            raise CommandError(f"{folder}: could not be listed: {why(error)}") from error
        hint = sheet_hint(_resolved(request.file))
        options = ImportOptions(
            numbers_key=key_chart[0] if key_chart else None,
            ccli_license=license_number,
            sheet_kind=hint,
            song_name=place.name,
        )
        read = _read(request.file, options, to_docx, stack)
        lines = [f"{place.entry.relative_to(songs_root).as_posix()}/"]
        lines.append(_read_line(read, hint is not None))
        warning = passed_over(read.name, place.name)
        if warning is not None and read.imported.kind not in _LYRICS_KINDS:
            lines.append(f"  warning: {warning}")
        if read.imported.numbers:
            lines += [f"  {line}" for line in skipped]
        result = read.imported
        if request.words is None:
            lines.append(_key_line(result, key_chart))
            body = _notes("notes", result)
            if result.kind not in _LYRICS_KINDS and has_words(result.song):
                try:
                    body += _divided(result, folder, license_number)
                except OSError as error:
                    raise CommandError(f"{folder}: could not be listed: {why(error)}") from error
        else:
            words_hint = sheet_hint(_resolved(request.words))
            words_options = ImportOptions(ccli_license=license_number, sheet_kind=words_hint)
            words = _read(request.words, words_options, to_docx, stack)
            lines.append(_read_line(words, words_hint is not None))
            lines.append(_key_line(read.imported, key_chart))
            result, filled = _joined(read, words)
            body = [
                *_notes(f"notes on {read.name}", read.imported),
                *_notes(f"notes on {words.name}", words.imported),
                *_notes("notes on joining them", result),
                *filled,
            ]
        song = result.song
        sections = sum(isinstance(item, Section) for item in song.body)
        chords = _count_chords(song)
        lines.append(f"  sections: {sections}; " + (f"chords: {chords}" if chords else "no chords"))
        lines += body
        trip = _round_trip(read, request, place.name, draw)
        lines.append(f"  {trip.heading}")
        lines += [f"    {line}" for line in trip.lines]
        try:
            data = write(song).encode("utf-8")
        except (ChordProError, UnicodeEncodeError) as error:
            raise CommandError(
                f"{place.target.name}: the song source could not be written: {error}"
            ) from error
    for line in lines:
        echo(line)
    try:
        files.write_new(place.target, data)
    except files.FileSafetyError as error:
        echo(f"  {error}")
        echo("nothing was written")
        return 1
    except OSError as error:
        echo(f"  {place.target.name}: could not be written: {why(error)}")
        echo("nothing was written")
        return 1
    echo(f"  {place.target.name}: written")
    return 0


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the import command's arguments to its parser."""
    parser.add_argument(
        "file",
        metavar="<file>",
        type=Path,
        help=(
            "the chart, lyrics sheet or text file to read, in its song folder; a relative "
            "path is looked for here, then in the Songs folder"
        ),
    )
    parser.add_argument(
        "--words",
        metavar="<lyrics.docx>",
        type=Path,
        help=(
            "take the words from this lyrics sheet and the chords from <file>; a relative "
            "path is looked for here, then in the Songs folder"
        ),
    )
    parser.add_argument(
        "--as",
        dest="as_name",
        metavar="<file name>",
        help="in a folder that has a source: write the import under this new .cho name",
    )


def _convert(source: Path, folder: Path) -> Path:
    """Convert an old ``.doc`` to a ``.docx`` copy in ``folder`` with LibreOffice."""
    return convert(source, folder, "docx")


def _run(args: argparse.Namespace) -> int:
    """Read the settings and run the import with one LibreOffice profile for the drawings."""
    request = Request(file=args.file, words=args.words, as_name=args.as_name)
    try:
        root = profile.songs_root()
        license_number = profile.ccli_license()
    except ValueError as error:
        raise CommandError(str(error)) from error
    drawings = Drawings()
    try:
        return run_import(
            request,
            root,
            license_number=license_number,
            echo=print,
            draw=lambda path: drawings.draw(path).pages,
            to_docx=_convert,
        )
    finally:
        drawings.close()


COMMAND = Command(
    name="import",
    summary="make a song source (.cho) from a chart, a lyrics sheet or a text file",
    description=(
        "Read a house chart, a loosely formatted Word chart, a lyrics sheet, an old .doc "
        "chart or a chords-over-words text file in a song folder and write the song's "
        "source, <folder name>.cho, beside it. The file read is never changed and no file "
        "is ever replaced: a folder that already has a source is refused unless --as names "
        "a second .cho to write, for merging by hand. With --words, the chords come from "
        "<file> and the words from that lyrics sheet. Prints what it guessed, changed and "
        "left out, and for a Word chart the round trip: the chart built again from the new "
        "source and compared with the original. Needs SONGSHEETS_SONGS and "
        "SONGSHEETS_CCLI_LICENSE."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
