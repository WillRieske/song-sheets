"""`sheets build`: write one song's Word sheets from its song source.

Design: ``2026-12-20-sheets-build-design.md`` (and parent spec
section 4.3). Every sheet is built in memory, every target is judged, and only then is
anything written: a target that differs stops the run unless ``--overwrite`` is given, and a
replaced file is backed up first.
"""

from __future__ import annotations

import argparse
import enum
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from songsheets import files, profile
from songsheets.check import CheckError, kind_from_name
from songsheets.chordpro import ChordProError, Section, Song, read_file
from songsheets.chords import ChordError, key_pitch
from songsheets.commands import Command, CommandError, why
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
    Arranged,
    ComposeError,
    FolderChart,
    chart_keys,
    chart_notes,
    congregation_lyrics,
    has_chords,
    has_words,
    is_layout_note,
    keyed_chart,
    numbers_chart,
    one_key_for_chart,
    repeated_for_chart,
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
    no_key_change: bool = False
    repeat_chorus: bool = False
    out: Path | None = None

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
        CommandError: ``--large-print`` with a lyrics sheet or with no chart asked for, an empty
            ``--key``, three or more keys, the same key twice (by pitch; a key that is not a
            major key is left for ``compose`` to refuse), ``--no-key-change`` with two keys, or
            ``--as`` with other than one sheet, ``--out``, ``--no-key-change`` or
            ``--repeat-chorus`` with no sheet asked for, or ``--repeat-chorus`` with lyrics
            sheets only (it changes charts only).

    """
    if request.large_print:
        if request.lyrics or request.congregation:
            raise CommandError(
                "--large-print: large print is for charts only; build the lyrics sheets in a "
                "run of their own"
            )
        if request.keys is None and not request.numbers:
            raise CommandError("--large-print: give --key or --numbers")
    _check_sheets_asked_for(request)
    if request.keys is not None and not request.keys:
        raise CommandError("--key: give a key")
    if request.keys is not None and len(request.keys) not in (1, 2):
        raise CommandError(
            f"--key {','.join(request.keys)}: give one key, or two for a song that changes key"
        )
    if request.keys is not None and len(request.keys) == 2:
        first, second = request.keys
        if request.no_key_change:
            raise CommandError("--no-key-change: give one key")
        if _same_pitch(first, second):
            raise CommandError(
                f"--key {first},{second}: the same key twice; for one key throughout give "
                f"--key {first} --no-key-change"
            )
    if request.as_name is not None and len(request.kinds) != 1:
        raise CommandError("--as: names one sheet; ask for exactly one")


def _check_sheets_asked_for(request: Request) -> None:
    """Refuse an option that changes what is built when there is nothing for it to change.

    Raises:
        CommandError: ``--out``, ``--no-key-change`` or ``--repeat-chorus`` with no sheet asked
            for, or ``--repeat-chorus`` with lyrics sheets only.

    """
    if not request.kinds:
        given = (
            ("--out", request.out is not None),
            ("--no-key-change", request.no_key_change),
            ("--repeat-chorus", request.repeat_chorus),
        )
        for option, asked in given:
            if asked:
                raise CommandError(
                    f"{option}: no sheet was asked for; give --key, --numbers, --lyrics or "
                    f"--congregation, or leave {option} out"
                )
    elif request.repeat_chorus and not any(kind.is_chart for kind in request.kinds):
        raise CommandError(
            "--repeat-chorus: it changes charts only; give --key or --numbers too, or leave "
            "--repeat-chorus out"
        )


def _same_pitch(first: str, second: str) -> bool:
    """Whether two written keys are one major key (``F#`` and ``Gb``); False for a bad key."""
    try:
        return key_pitch(first) == key_pitch(second)
    except ChordError:
        return False


def _is_in(candidate: Path, folder: Path, resolved: Path) -> bool:
    """Whether ``candidate`` is ``folder`` or inside it, by resolved path or by the disk."""
    if candidate == resolved or candidate.is_relative_to(resolved):
        return True
    for place in (candidate, *candidate.parents):
        try:
            if place.samefile(folder):
                return True
        except OSError:
            continue  # a parent that cannot be opened cannot be the Songs folder
    return False


def check_out(request: Request, songs_root: Path, source_folder: Path) -> Path | None:
    """Return the resolved folder ``--out`` names, or None when it was not given.

    The test is made on resolved paths and, for the folder and each of its parents, on the
    disk itself (``samefile``), so a relative path, another letter case, a junction, a short
    name or an extended path cannot lead into the Songs folder. The song's own folder is
    refused too.

    Raises:
        CommandError: the folder is not an existing folder, is the Songs folder or inside it,
            or is the song's own folder.

    """
    if request.out is None:
        return None
    try:
        out = request.out.resolve()
        root = songs_root.resolve()
        exists = out.is_dir()
        inside = exists and _is_in(out, songs_root, root)
        own = exists and out.samefile(source_folder)
    except OSError as error:
        raise CommandError(f"--out {request.out}: cannot be read: {why(error)}") from error
    if not exists:
        raise CommandError(f"--out {request.out}: give an existing folder")
    if inside:
        raise CommandError(
            f"--out {request.out}: the Songs folder, or a folder in it; give a folder elsewhere"
        )
    if own:
        raise CommandError(f"--out {request.out}: the song's own folder; give another folder")
    return out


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
        raise CommandError(f"{where}: cannot be read: {why(error)}") from error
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
    as_sheet: bool = False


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


_REGULAR_NAME = (
    "sheets check will judge this name as a regular chart; a name like "
    '"Lorem - G (large print).docx" is judged as large print'
)


def _large_print_name(name: str) -> str:
    """Return ``name`` with the note ``large print`` added to its notes (or as its only note)."""
    stem = name.removesuffix(".docx")
    stem = f"{stem[:-1]}, large print)" if stem.endswith(")") else f"{stem} (large print)"
    return f"{stem}.docx"


_UNREADABLE_NAME = (
    "sheets check will not know what kind of sheet this name is; a name like "
    '"Lorem - G (one key).docx" can be checked'
)


@dataclass(frozen=True)
class Arrangement:
    """The song the charts are built from, and the notes arranging it made."""

    song: Song
    skip: tuple[str, ...]
    notes: tuple[str, ...]
    changes: tuple[str, ...]
    repeated: Arranged | None = None


def arrange(found: Found, request: Request) -> Arrangement:
    """Arrange the song for the charts asked for, once for the whole run.

    ``--no-key-change`` is checked whatever sheets are asked for. ``--repeat-chorus`` is made
    only when a chart is asked for; its song is then built with no skip, so the note that a
    skip doubles the chorus in the road map (lost with the skip) is taken from the source.

    Raises:
        CommandError: ``compose`` refuses the arrangement.

    """
    song, skip = found.song, request.skip
    notes: list[str] = []
    changes: list[str] = []
    repeated: Arranged | None = None
    if request.no_key_change:
        try:
            one = one_key_for_chart(song, skip)
        except ComposeError as error:
            raise CommandError(str(error)) from error
        song, skip = one.song, one.skip
        notes.extend(one.notes)
        changes.append("no key change")
    if request.repeat_chorus:
        changes.append("chorus repeated")
        if any(kind.is_chart for kind in request.kinds):
            try:
                arranged = repeated_for_chart(song, skip)
            except ComposeError as error:
                raise CommandError(str(error)) from error
            song, skip, repeated = arranged.song, (), arranged
    return Arrangement(song, skip, tuple(notes), tuple(changes), repeated)


def plan_sheets(found: Found, request: Request, *, echo: Callable[[str], None]) -> list[Planned]:
    """Build every sheet asked for, in memory, and give each its target.

    The sheets are written into ``request.out`` when it is given (already checked by
    :func:`check_out`); the start of their names and the older-folder rule still come from
    the source's folder.

    Raises:
        CommandError: a sheet cannot be built (``compose`` says why, after the sheet's
            kind), an ``--as`` name is refused, or the folder cannot be listed.

    """
    folder = found.source.parent
    where = request.out or folder
    try:
        start = name_start(folder, found.song_folder)
        lyrics = request.lyrics or request.congregation
        charts = folder_charts(folder, echo) if lyrics else ()
        older = is_older_folder(folder) if lyrics else False
    except OSError as error:
        reason = why(error)
        raise CommandError(f"{folder}: the folder cannot be listed: {reason}") from error
    arranged = arrange(found, request)
    planned: list[Planned] = []
    for kind in request.kinds:
        keys: tuple[str, ...] = ()  # the keys a name carries: a keyed chart's only
        try:
            if kind is SheetKind.KEYED:
                keys = chart_keys(arranged.song, request.keys)
                built = keyed_chart(
                    arranged.song,
                    request.keys or (),
                    skip=arranged.skip,
                    large_print=request.large_print,
                )
            elif kind is SheetKind.NUMBERS:
                built = numbers_chart(
                    arranged.song, skip=arranged.skip, large_print=request.large_print
                )
            elif kind is SheetKind.SLIDE:
                built = slide_lyrics(found.song, skip=request.skip, folder_charts=charts)
            else:
                built = congregation_lyrics(found.song, skip=request.skip, folder_charts=charts)
        except ComposeError as error:
            raise CommandError(f"{kind.value}: {error}") from error
        built_notes = built.notes
        if kind.is_chart and arranged.repeated is not None:
            built_notes = chart_notes(arranged.repeated, built_notes)
        notes = (*(arranged.notes if kind.is_chart else ()), *built_notes)
        if request.as_name is not None:
            try:
                target = files.check_as_name(
                    request.as_name, folder=where, suffix=".docx", allow_existing=request.overwrite
                )
            except files.AsNameExistsError as error:
                raise CommandError(
                    f"{error}; --overwrite replaces it if sheets build --as wrote it and "
                    "nobody has edited it since"
                ) from error
            except files.AsNameError as error:
                raise CommandError(str(error)) from error
            target = _name_on_disk(target)
            if _unreadable(request.as_name):
                notes = (*notes, _UNREADABLE_NAME)
            elif request.large_print and not kind_from_name(target.name).large_print:
                notes = (*notes, _REGULAR_NAME)
        else:
            name = sheet_name(
                start,
                kind,
                keys=keys,
                arrangement=found.song.arrangement,
                changes=arranged.changes,
                skip=request.skip,
                older=older,
            )
            if request.large_print:
                name = _large_print_name(name)
            _check_built_name(name, found.song.arrangement, request.skip)
            target = where / name
            if older and not kind.is_chart:
                try:
                    target = (
                        where
                        / lyrics_target(
                            folder,
                            start,
                            kind,
                            arrangement=found.song.arrangement,
                            skip=request.skip,
                            older=True,
                        ).name
                    )
                except OSError as error:
                    reason = why(error)
                    raise CommandError(
                        f"{folder}: the folder cannot be listed: {reason}"
                    ) from error
        data = to_bytes(built.document)
        document = from_bytes(data, str(target), tab_text=" ")
        planned.append(
            Planned(kind, target, data, document, notes, as_sheet=request.as_name is not None)
        )
    return planned


def _name_on_disk(target: Path) -> Path:
    """Return ``target`` spelled as the file is on disk (Windows ignores letter case).

    The record is kept by that spelling, so a sheet asked for in another letter case is
    judged by its record. A name that only folds to the same text (an ``ss`` and a sharp s)
    is another file on Windows, so it is mapped only when ``target`` exists and is that entry.
    ``os.path.normcase`` is the platform's own comparison: on Linux it changes nothing, and a
    name in another letter case is another file there.
    """
    try:
        if target.exists():
            wanted = os.path.normcase(target.name)
            for entry in target.parent.iterdir():
                if (
                    os.path.normcase(entry.name) == wanted
                    and entry.is_file()
                    and target.samefile(entry)
                ):
                    return entry
    except OSError:
        pass  # the folder is read again, and any failure reported, when the target is judged
    return target


def _unreadable(name: str) -> bool:
    """Whether ``sheets check`` cannot tell what kind of sheet ``name`` is."""
    try:
        kind_from_name(name)
    except CheckError:
        return True
    return False


MAX_DIFFERENCES = 12
"""How many lines of one sheet's difference are printed before the rest are counted."""

LEGEND = "added: in your file only; removed: in this build only"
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

    A chart's chords are named as they are printed (``exact_spelling``), so a chart that prints
    ``6-9`` where the build prints ``69`` differs from it.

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
        existing_rows = chart_rows(existing, draw(old), str(target), exact_spelling=True)
        built_rows = chart_rows(
            planned.document, draw(new), f"this build of {target.name}", exact_spelling=True
        )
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
            f"{target.parent}: could not look for lock files: {why(error)}; "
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
            f"{target.parent}: could not look for a free name: {why(error)}"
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
            f"{target}: cannot be read: {why(error)}; clear the cause and run again"
        ) from error


def _not_ours(planned: Planned) -> str | None:
    """Return why an ``--as`` sheet may not be replaced, or None when it may.

    Only a file that still holds what the tool wrote there is replaced; one that was edited
    since, or that the tool never wrote (or whose record cannot be read), is the user's.

    Raises:
        CommandError: the file cannot be read.

    """
    if not planned.as_sheet:
        return None
    name = planned.target.name
    try:
        written = files.judge_written(planned.target)
    except OSError as error:
        raise CommandError(
            f"{planned.target}: cannot be read: {why(error)}; clear the cause and run again"
        ) from error
    if written is files.Written.UNCHANGED:
        return None
    if written is files.Written.EDITED:
        return (
            f"{name} was changed since sheets build wrote it; give another --as name, or delete it"
        )
    return f"{name} was not written by sheets build --as; give another --as name, or delete it"


def judge(planned: Planned, *, overwrite: bool, draw: Callable[[Path], Sequence[Page]]) -> Judged:
    """Judge one target against the file already there (spec section 2).

    A missing target with a lock beside it is blocked. A target that is the same is never
    blocked. A different one is blocked under ``overwrite`` by a lock or by
    ``files.refusal`` (Read-only, ``_backups`` a file), and an ``--as`` sheet also when it
    is not as the tool wrote it (edited since, or never written by the tool).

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
        raise CommandError(f"{target.name}: could not compare it: {why(error)}") from error
    if difference is None:
        return Judged(planned, State.SAME)
    if overwrite:
        reason = _not_ours(planned) or _lock_reason(target) or files.refusal(target)
        state = State.BLOCKED if reason else State.DIFFERENT
        return Judged(planned, state, difference, existing, None, reason)
    return Judged(planned, State.DIFFERENT, difference, existing, _proposed(target))


def _detail(judged: Judged, overwrite: bool) -> list[str]:
    """Return the lines under a sheet that differs: legend, capped detail, --as."""
    difference = judged.difference
    if difference is None:
        return []
    shown = [f"    {line}" for line in difference.lines[:MAX_DIFFERENCES]]
    more = len(difference.lines) - len(shown)
    if more > 0:
        shown.append(f"    and {more} more")
    if difference.legend:
        shown.insert(0, f"    {LEGEND}")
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
    """Return the build's notes but the layout ones, indented under its sheet's line."""
    return [f"    {note}" for note in planned.notes if not is_layout_note(note)]


def _layout(planned: Planned) -> list[str]:
    """Return the layout notes under their heading, or nothing when there are none."""
    found = [f"      {note}" for note in planned.notes if is_layout_note(note)]
    return ["    check the layout:", *found] if found else []


def _keeps_a_record(judged: Judged) -> bool:
    """Whether the sheet about to be dealt with is to be recorded as the tool's.

    An ``--as`` sheet is, whenever it is written or replaced. One that is left alone is when the
    file is the build byte for byte and the record does not say so yet (a record that failed to
    save heals here); a file that differs in any byte is never recorded by this. A sheet under
    its own name is only when it is written or replaced and the record already names it, so
    that record stays true; a deleted sheet built again counts. Ask before the write: a replace
    gives the file the build's spelling, and the record then holds the old one, so the name is
    compared as the platform does (``files.is_recorded``).
    """
    planned = judged.planned
    if judged.state is State.SAME:
        return planned.as_sheet and _unrecorded_copy(planned)
    if planned.as_sheet:
        return True
    if judged.state not in (State.MISSING, State.DIFFERENT):
        return False
    return files.is_recorded(planned.target)


def _unrecorded_copy(planned: Planned) -> bool:
    """Whether the file at the target is the build byte for byte and the record lacks its digest."""
    try:
        exact = planned.target.read_bytes() == planned.data
        return exact and files.judge_written(planned.target) is not files.Written.UNCHANGED
    except OSError:
        return False


def _record(judged: Judged, echo: Callable[[str], None]) -> None:
    """Record a sheet as written by the tool; a record that fails is only reported.

    The record is made under the name the file has after the write, and drops an entry for the
    same name in another letter case (``files.record_written``). Only an ``--as`` sheet is told
    that ``--overwrite`` will not replace it later: a sheet under its own name is judged by
    its bytes.
    """
    planned = judged.planned
    later = "; so --overwrite will not replace this file later" if planned.as_sheet else ""
    try:
        files.record_written(planned.target, planned.data)
    except files.FileSafetyError as error:
        echo(f"  {planned.target.name}: {error}{later}")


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
    printed before its detail when the run stops, and after its status line when it writes; the
    layout notes (a line wider than its column) come last under ``check the layout:``.

    Raises:
        CommandError: an option, the song, its source or a build is refused, or a target
            cannot be read or compared; nothing is written.

    """
    check_options(request)
    found = find(request, songs_root)
    out = check_out(request, songs_root, found.source.parent)
    if out is not None:
        request = replace(request, out=out)
    if not request.kinds:
        for line in listing(found):
            echo(line)
        return 0
    folder = found.source.parent
    echo(f"{folder.relative_to(songs_root).as_posix()}/")
    if out is not None:
        echo(f"  writing to {out}")
    planned = plan_sheets(found, request, echo=echo)
    judged = [judge(sheet, overwrite=request.overwrite, draw=draw) for sheet in planned]
    stopped = any(
        item.state is State.BLOCKED or (item.state is State.DIFFERENT and not request.overwrite)
        for item in judged
    )
    if stopped:
        for item in judged:
            echo(_status(item))
            for line in (
                *_notes(item.planned),
                *_detail(item, request.overwrite),
                *_layout(item.planned),
            ):
                echo(line)
        echo("nothing was written")
        return 1
    written: list[str] = []
    for position, item in enumerate(judged):
        if item.state is State.DIFFERENT:
            echo(_status(item))
            for line in _detail(item, request.overwrite):
                echo(line)
        records = _keeps_a_record(item)  # judged before the write, which may change the spelling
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
        if records:
            _record(item, echo)  # written, replaced, or found to have become this build
        for note in (*_notes(item.planned), *_layout(item.planned)):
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
    parser.add_argument(
        "--large-print",
        action="store_true",
        help="the chart in large print (14 pt), laid out again",
    )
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
        help="write the one sheet asked for under this name (with --overwrite, a name "
        "`build --as` wrote and nobody has edited)",
    )
    parser.add_argument(
        "--no-key-change",
        action="store_true",
        help="build the charts in the song's first key throughout, for a song that changes key",
    )
    parser.add_argument(
        "--repeat-chorus",
        action="store_true",
        help="print the chorus each time the road map comes to it, in the charts",
    )
    parser.add_argument(
        "--out",
        type=Path,
        metavar="<folder>",
        help="write the sheets in this existing folder, outside the Songs folder, for a trial",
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
        no_key_change=args.no_key_change,
        repeat_chorus=args.repeat_chorus,
        out=args.out,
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
        "_backups and replaces it, as it does a sheet --as wrote and nobody has edited since. "
        "--no-key-change and --repeat-chorus change the song the charts are built from; --out "
        "writes the sheets in another folder for a trial. Nothing is written unless every "
        "sheet can be. --large-print builds the keyed or numbers chart at the large print "
        "sizes, named (large print)."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
