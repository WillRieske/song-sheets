"""`sheets build`: write one song's Word sheets from its song source.

Design: ``2026-12-20-sheets-build-design.md`` (and parent spec
section 4.3). Every sheet is built in memory, every target is judged, and only then is
anything written: a target that differs stops the run unless ``--overwrite`` is given, and a
replaced file is backed up first.
"""

from __future__ import annotations

import argparse
import enum
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from songsheets import files, profile
from songsheets.chordpro import ChordProError, Section, Song, read_file
from songsheets.commands import Command, CommandError
from songsheets.commands.drawings import Drawings
from songsheets.commands.sheet_names import (
    SheetKind,
    folder_sheets,
    is_older_folder,
    lyrics_target,
    name_start,
    sheet_name,
)
from songsheets.compare import (
    CompareError,
    Row,
    chart_rows,
    compare_rows,
    format_difference,
    refuse_footer,
    text_rows,
)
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
from songsheets.docx_io import MAX_FILE_BYTES, Document, DocxError, from_bytes, to_bytes
from songsheets.importers import SongImportError, import_file
from songsheets.render import Page, RenderError
from songsheets.render.process import work_folder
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


def _why(error: OSError) -> str:
    """Return the operating system's reason for ``error``, or the error's own text."""
    return error.strerror or str(error)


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
        raise CommandError(f"{where}: cannot be read: {_why(error)}") from error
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


def _check_built_name(name: str, arrangement: str | None, skip: tuple[str, ...]) -> None:
    """Refuse a built name that ``sheets check`` cannot read or Windows cannot hold.

    Raises:
        CommandError: a skipped section's name holds a parenthesis (the message names the
            ``--skip`` name), or the arrangement does or the name fails the Windows rules (the
            message names the arrangement and says to rename it in the song source).

    """
    for skipped in skip:
        if "(" in skipped or ")" in skipped:
            raise CommandError(
                f"--skip {skipped!r}: a sheet's name cannot carry a section name holding "
                "a parenthesis; nothing was written"
            )
    problem: str | None
    if arrangement and ("(" in arrangement or ")" in arrangement):
        problem = "it holds a parenthesis, which names cannot hold"
    else:
        problem = files.name_problem(name)
    if problem is not None:
        raise CommandError(
            f"arrangement {arrangement!r}: the sheet name {name!r} is refused: {problem}; "
            "rename the arrangement in the song source"
        )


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
        older = is_older_folder(folder) if lyrics else False
    except OSError as error:
        reason = _why(error)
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
                start,
                kind,
                keys=keys,
                arrangement=found.song.arrangement,
                skip=request.skip,
                older=older,
            )
            _check_built_name(name, found.song.arrangement, request.skip)
            target = folder / name
            if older and not kind.is_chart:
                try:
                    target = lyrics_target(
                        folder,
                        start,
                        kind,
                        arrangement=found.song.arrangement,
                        skip=request.skip,
                        older=True,
                    )
                except OSError as error:
                    reason = _why(error)
                    raise CommandError(
                        f"{folder}: the folder cannot be listed: {reason}"
                    ) from error
        data = to_bytes(built.document)
        document = from_bytes(data, str(target), tab_text=" ")
        planned.append(Planned(kind, target, data, document, built.notes))
    return planned


_MAX_DIFFERENCES = 12
"""How many lines of one sheet's difference are printed before the rest are counted."""

_LEGEND = "added: in your file only; removed: in this build only"
_FORMAT_ONLY = "the words and chords are the same; the formatting differs"
_CHART_CHANGED = "the line changed; any chords on it were not compared"
_LYRICS_CHANGED = "the line changed"


class State(enum.Enum):
    """How a target stands against what is already there (spec section 2)."""

    MISSING = "missing"
    SAME = "the same"
    DIFFERENT = "different"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class Difference:
    """How an existing sheet differs from this build: a summary and the detail lines."""

    summary: str
    lines: tuple[str, ...]
    legend: bool


@dataclass(frozen=True)
class Judged:
    """A planned sheet and its state; ``existing`` holds the bytes judged, for a replace."""

    planned: Planned
    state: State
    difference: Difference | None = None
    existing: bytes | None = None
    proposed: files.ProposedName | None = None
    reason: str | None = None


def _copy(folder: Path, name: str, data: bytes) -> Path:
    """Write ``data`` as ``folder/name``, making ``folder``; return the path."""
    folder.mkdir()
    path = folder / name
    path.write_bytes(data)
    return path


def _rows(
    planned: Planned,
    existing: Document,
    existing_bytes: bytes,
    draw: Callable[[Path], Sequence[Page]],
) -> tuple[tuple[Row, ...], tuple[Row, ...], str]:
    """Return the build's rows, the existing file's rows, and what a changed line is called.

    Raises:
        CompareError: the existing chart has a page footer (refused before anything is drawn,
            so a missing LibreOffice is not reported for a file that cannot be compared), or
            the rows cannot be made.

    """
    target = planned.target
    if not planned.kind.is_chart:
        return text_rows(planned.document), text_rows(existing), _LYRICS_CHANGED
    refuse_footer(existing, str(target))
    with work_folder(quiet_removal=True) as folder:
        old = _copy(folder / "existing", target.name, existing_bytes)
        new = _copy(folder / "build", target.name, planned.data)
        existing_rows = chart_rows(existing, draw(old), str(target))
        built_rows = chart_rows(planned.document, draw(new), f"this build of {target.name}")
    return built_rows, existing_rows, _CHART_CHANGED


def _difference(
    planned: Planned, existing_bytes: bytes, draw: Callable[[Path], Sequence[Page]]
) -> Difference | None:
    """Return how the existing file differs from this build, or None when it is the same.

    The line ``smaller moves not listed; --all lists them`` is left out: this command has
    no ``--all`` (spec section 2.2).

    Raises:
        CompareError: the file is not a Word file, or cannot be compared.
        RenderError: LibreOffice or Ghostscript failed.
        OSError: the work folder could not be used.

    """
    target = planned.target
    try:
        existing = from_bytes(existing_bytes, str(target), tab_text=" ")
    except DocxError as error:
        raise CompareError(str(error)) from error
    built_rows, existing_rows, changed = _rows(planned, existing, existing_bytes, draw)
    comparison = compare_rows(built_rows, existing_rows)
    if not comparison.same:
        lines = tuple(
            line.strip()
            for line in comparison.notes(changed=changed)
            if not line.strip().endswith("--all lists them")
        )
        legend = bool(
            comparison.added
            or comparison.removed
            or comparison.lines_added
            or comparison.lines_removed
        )
        return Difference(comparison.summary(), lines, legend)
    formats = format_difference(existing, planned.document)
    return Difference(_FORMAT_ONLY, formats, False) if formats else None


def _lock_reason(target: Path) -> str | None:
    """Return the message for a lock file beside ``target``, or None.

    Raises:
        CommandError: the folder cannot be listed for lock files.

    """
    try:
        lock = files.find_lock(target)
    except OSError as error:
        raise CommandError(
            f"{target.parent}: could not look for lock files: {_why(error)}; "
            "clear the cause and run again"
        ) from error
    return files.lock_message(lock) if lock is not None else None


def _proposed(target: Path) -> files.ProposedName:
    """Return the ``(new)`` name to propose for ``target``.

    Raises:
        CommandError: no free name, or the folder cannot be listed.

    """
    try:
        return files.proposed_name(target)
    except files.FileSafetyError as error:
        raise CommandError(f"{error}; tidy the (new) copies and run again") from error
    except OSError as error:
        raise CommandError(
            f"{target.parent}: could not look for a free name: {_why(error)}"
        ) from error


def _read_existing(target: Path) -> bytes | None:
    """Return the bytes of ``target``, or None when it does not exist.

    A file over ``MAX_FILE_BYTES`` is refused from its size, before it is read.

    Raises:
        CompareError: the file is larger than ``MAX_FILE_BYTES``.
        CommandError: the file exists and cannot be read.

    """
    try:
        if not target.exists():
            return None
        if target.stat().st_size > MAX_FILE_BYTES:
            raise CompareError(
                f"{target}: the file is larger than {MAX_FILE_BYTES} bytes, so it was not read"
            )
        return target.read_bytes()
    except OSError as error:
        raise CommandError(
            f"{target}: cannot be read: {_why(error)}; clear the cause and run again"
        ) from error


def judge(planned: Planned, *, overwrite: bool, draw: Callable[[Path], Sequence[Page]]) -> Judged:
    """Judge one target against the file already there (spec section 2).

    A missing target with a lock beside it is blocked. A target that is the same is never
    blocked. A different one is blocked under ``overwrite`` by a lock or by
    ``files.refusal`` (Read-only, ``_backups`` a file).

    Every message is the library's own, printed as it is (each already starts with the
    file's name), then what to do next.

    Raises:
        CommandError: the target cannot be read or compared, LibreOffice failed, no
            ``(new)`` name is free, or its folder cannot be listed.

    """
    target = planned.target
    try:
        existing = _read_existing(target)
        if existing is None:
            reason = _lock_reason(target)
            return Judged(planned, State.BLOCKED if reason else State.MISSING, reason=reason)
        if existing == planned.data:
            return Judged(planned, State.SAME)
        difference = _difference(planned, existing, draw)
    except CompareError as error:
        raise CommandError(
            f'{error}; to write this build beside it: --as "{_proposed(target).name}"'
        ) from error
    except RenderError as error:
        raise CommandError(
            f"{target.name}: could not be drawn to compare it: {error}. Install or repair "
            "LibreOffice and Ghostscript and run again, or write this build beside it with --as"
        ) from error
    except OSError as error:
        raise CommandError(f"{target.name}: could not compare it: {_why(error)}") from error
    if difference is None:
        return Judged(planned, State.SAME)
    if overwrite:
        reason = _lock_reason(target) or files.refusal(target)
        state = State.BLOCKED if reason else State.DIFFERENT
        return Judged(planned, state, difference, existing, None, reason)
    return Judged(planned, State.DIFFERENT, difference, existing, _proposed(target))


def _detail(judged: Judged, overwrite: bool) -> list[str]:
    """Return the lines under a sheet that differs: legend, capped detail, --as."""
    difference = judged.difference
    if difference is None:
        return []
    shown = [f"    {line}" for line in difference.lines[:_MAX_DIFFERENCES]]
    more = len(difference.lines) - len(shown)
    if more > 0:
        shown.append(f"    and {more} more")
    if difference.legend:
        shown.insert(0, f"    {_LEGEND}")
    if not overwrite and judged.proposed is not None:
        shown.append(f'    to write this build beside it: --as "{judged.proposed.name}"')
        if judged.proposed.warning:
            shown.append(f"    {judged.proposed.warning}")
    return shown


def _status(judged: Judged) -> str:
    """Return a judged sheet's line before anything is written."""
    name = judged.planned.target.name
    if judged.state is State.SAME:
        return f"  {name}: the same as the existing file; left alone"
    if judged.state is State.MISSING:
        return f"  {name}: not written, since the run stopped"
    differs = (
        f"the existing file differs from this build: {judged.difference.summary}"
        if judged.difference is not None
        else ""
    )
    if judged.state is State.BLOCKED:
        # the reason (a lock or refusal message) already starts with the file's name
        return f"  {judged.reason}" + (f"; {differs}" if differs else "")
    return f"  {name}: {differs}"


def _notes(planned: Planned) -> list[str]:
    """Return the build's notes, indented under its sheet's line."""
    return [f"    {note}" for note in planned.notes]


def _write(judged: Judged) -> tuple[str, bool]:
    """Write or replace one sheet; return its line and whether the file was written.

    Raises:
        files.FileSafetyError: a lock appeared, the file changed since it was judged, the
            write failed, or the sheet is not one that may be replaced (state not different,
            or no existing bytes).
        OSError: the disk refused.

    """
    planned = judged.planned
    name = planned.target.name
    left_alone = f"  {name}: the same as the existing file; left alone"
    if judged.state is State.SAME:
        return left_alone, False
    if judged.state is State.MISSING:
        files.write_new(planned.target, planned.data)
        return f"  {name}: written", True
    if judged.state is not State.DIFFERENT or judged.existing is None:
        raise files.FileSafetyError(
            f"{name}: not replaced: only a sheet judged different, with its existing bytes "
            "read, can be replaced"
        )
    backup = files.replace_with_backup(planned.target, planned.data, expected=judged.existing)
    if backup is None:  # the file became this build since it was judged
        return left_alone, False
    return f"  {name}: replaced; the old file is in _backups as {backup.name}", True


def run_build(
    request: Request,
    songs_root: Path,
    *,
    echo: Callable[[str], None],
    draw: Callable[[Path], Sequence[Page]],
) -> int:
    """Build the sheets asked for and write those that are missing or may be replaced.

    Prints to ``echo``: with no sheet flag, the listing; otherwise the folder, then one block
    per sheet. Returns 0 when every sheet was written or was the same, 1 when the run stopped
    (then ``nothing was written`` is the last line) or a write failed. A sheet's notes are
    printed before its detail when the run stops, and after its status line when it writes.

    Raises:
        CommandError: an option, the song, its source or a build is refused, or a target
            cannot be read or compared; nothing is written.

    """
    check_options(request)
    found = find(request, songs_root)
    if not request.kinds:
        for line in listing(found):
            echo(line)
        return 0
    folder = found.source.parent
    echo(f"{folder.relative_to(songs_root).as_posix()}/")
    planned = plan_sheets(found, request, echo=echo)
    judged = [judge(sheet, overwrite=request.overwrite, draw=draw) for sheet in planned]
    stopped = any(
        item.state is State.BLOCKED or (item.state is State.DIFFERENT and not request.overwrite)
        for item in judged
    )
    if stopped:
        for item in judged:
            echo(_status(item))
            for line in (*_notes(item.planned), *_detail(item, request.overwrite)):
                echo(line)
        echo("nothing was written")
        return 1
    written: list[str] = []
    for position, item in enumerate(judged):
        if item.state is State.DIFFERENT:
            echo(_status(item))
            for line in _detail(item, request.overwrite):
                echo(line)
        try:
            line, wrote = _write(item)
        except (files.FileSafetyError, OSError) as error:
            echo(f"  {item.planned.target.name}: stopped here: {error}")
            echo(f"already written in this run: {', '.join(written) or 'none'}")
            rest = [
                later.planned.target.name
                for later in judged[position:]
                if later.state is not State.SAME
            ]
            echo(f"not written: {', '.join(rest)}")
            return 1
        if wrote:
            written.append(item.planned.target.name)
        echo(line)
        for note in _notes(item.planned):
            echo(note)
    return 0


def _parts(text: str) -> tuple[str, ...]:
    """Split an option's comma-separated value into its parts.

    Spaces around each part and empty parts are dropped, for ``--key`` and ``--skip`` alike:
    ``G,`` is one key, and ``""`` is none (``check_options`` then asks for a key).
    """
    return tuple(part.strip() for part in text.split(",") if part.strip())


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the build command's arguments to its parser."""
    parser.add_argument("song", metavar="<song>", help="the song folder's name, any letter case")
    parser.add_argument(
        "--arrangement", metavar="<name>", help="build the arrangement of this name"
    )
    parser.add_argument(
        "--key",
        type=_parts,
        metavar="<key>[,<key>]",
        help="a keyed chart in this key, or two for a song that changes key",
    )
    parser.add_argument("--numbers", action="store_true", help="the numbers chart")
    parser.add_argument("--lyrics", action="store_true", help="the slide lyrics sheet")
    parser.add_argument("--congregation", action="store_true", help="the congregation lyrics sheet")
    parser.add_argument("--large-print", action="store_true", help="large print (not built yet)")
    parser.add_argument(
        "--skip",
        type=_parts,
        default=(),
        metavar="<section>[,<section>]",
        help="leave these sections out, as Chorus#2 for the second Chorus",
    )
    parser.add_argument(
        "--as",
        dest="as_name",
        metavar="<file name>",
        help="write the one sheet asked for under this new name",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace a sheet that differs from this build, after copying it into _backups",
    )


def _run(args: argparse.Namespace) -> int:
    """Check the options, find the Songs folder, and run the build with one LibreOffice profile."""
    request = Request(
        song=args.song,
        arrangement=args.arrangement,
        keys=args.key,
        numbers=args.numbers,
        lyrics=args.lyrics,
        congregation=args.congregation,
        large_print=args.large_print,
        skip=args.skip,
        as_name=args.as_name,
        overwrite=args.overwrite,
    )
    # Options are refused before the Songs folder is read (spec section 1); run_build checks
    # them again for a caller that does not come through here.
    check_options(request)
    try:
        root = profile.songs_root()
    except ValueError as error:
        raise CommandError(str(error)) from error
    drawings = Drawings()
    try:
        return run_build(request, root, echo=print, draw=lambda path: drawings.draw(path).pages)
    finally:
        drawings.close()


COMMAND = Command(
    name="build",
    summary="write a song's chord charts and lyrics sheets from its song source",
    description=(
        "Write the sheets asked for next to the song's source: a keyed chart (--key G, or "
        "--key G,A for a song that changes key), the numbers chart (--numbers), the slide "
        "lyrics sheet (--lyrics) and the congregation lyrics sheet (--congregation). With no "
        "sheet asked for, it lists those the source can build. A sheet already there that "
        "is the same is left alone; one that differs stops the run, says how it differs and "
        "proposes a (new) name for --as, unless --overwrite is given, which copies it into "
        "_backups and replaces it. Nothing is written unless every sheet can be."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
