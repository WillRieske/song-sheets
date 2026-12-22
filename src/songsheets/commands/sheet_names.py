"""The names `sheets build` gives the sheets it writes (parent spec 4.3, "Names for new files").

A name is ``<start> - <tail> (<notes>).docx``. The start comes from the newest sheet already
in the folder, else the song folder's name; the tail is fixed by the rules document; the
notes are, in order, ``congregation sheet``, the arrangement, what was done to a chart's song
and the skipped sections.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from pathlib import Path, PurePath

from songsheets.check import CheckError, Kind, has_ppt_lyrics_sheet, kind_from_name, strip_notes
from songsheets.files import WORD_LOCK_PREFIX

_SHEET_SUFFIX = ".docx"
_CONGREGATION_NOTE = "congregation sheet"


class SheetKind(enum.Enum):
    """The sheets `sheets build` writes, in the order it builds and prints them."""

    KEYED = "keyed chart"
    NUMBERS = "numbers chart"
    SLIDE = "slide lyrics sheet"
    CONGREGATION = "congregation lyrics sheet"

    @property
    def is_chart(self) -> bool:
        """Whether the sheet is a chart, compared as it is drawn."""
        return self in (SheetKind.KEYED, SheetKind.NUMBERS)


@dataclass(frozen=True)
class FolderSheet:
    """A chart or lyrics sheet already in a folder, with the kind its name says."""

    path: Path
    kind: Kind


def newest_first_key(path: Path) -> tuple[int, str]:
    """Return the sort key for newest first: saved time to the second, then name ignoring case.

    Sort with ``reverse=True``.

    Raises:
        OSError: the file's saved time cannot be read.

    """
    return int(path.stat().st_mtime), path.name.casefold()


def folder_sheets(folder: Path) -> list[FolderSheet]:
    """Return the charts and lyrics sheets directly in ``folder``, newest first.

    Word's ``~$`` owner files, names ``check.kind_from_name`` refuses and combined files are
    passed over. Saved times are compared to the second. Two saved in the same second: the
    later name in alphabetical order first, ignoring letter case as Windows does (parent spec
    4.3), so the order is the same on every run.

    Raises:
        OSError: the folder cannot be listed.

    """
    found: list[tuple[tuple[int, str], FolderSheet]] = []
    for path in folder.iterdir():
        if (
            path.name.startswith(WORD_LOCK_PREFIX)
            or path.suffix.lower() != _SHEET_SUFFIX
            or not path.is_file()
        ):
            continue
        try:
            kind = kind_from_name(path.name)
        except CheckError:
            continue
        if kind.is_combined:
            continue
        found.append((newest_first_key(path), FolderSheet(path, kind)))
    found.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in found]


def start_of(name: str) -> str:
    """Return the part of a sheet's name before its last `` - ``, notes in parentheses removed.

    The notes are removed as ``check.kind_from_name`` reads them (``check.strip_notes``).
    """
    stem, _ = strip_notes(PurePath(name).stem)
    return stem.rpartition(" - ")[0].strip()


def name_start(folder: Path, song_folder: Path) -> str:
    """Return the start of the names of new sheets written in ``folder``.

    The newest sheet in ``folder`` gives it; for a version subfolder with none, the newest
    in ``song_folder``; otherwise the song folder's name, never a version subfolder's
    (spec of 2026-12-20, decision B7).

    Raises:
        OSError: a folder cannot be listed.

    """
    places = (folder,) if folder == song_folder else (folder, song_folder)
    for place in places:
        for sheet in folder_sheets(place):
            start = start_of(sheet.path.name)
            if start:
                return start
    return song_folder.name


def skip_note(name: str) -> str:
    """Return the variant note of a skipped section: ``Chorus#2`` gives ``no chorus 2``."""
    return "no " + " ".join(name.replace("#", " ").lower().split())


def sheet_name(
    start: str,
    kind: SheetKind,
    *,
    keys: tuple[str, ...] = (),
    arrangement: str | None = None,
    changes: tuple[str, ...] = (),
    skip: tuple[str, ...] = (),
    older: bool = False,
) -> str:
    """Return the file name of a new sheet (parent spec 4.3, rules document 5).

    ``keys`` are the keys a keyed chart is built in; the notes go in one pair of
    parentheses, in the order congregation sheet, arrangement, ``changes``, skipped sections.
    ``changes`` are the notes for what was done to a chart's song (``no key change``,
    ``chorus repeated``); a lyrics sheet is never changed that way, so it takes none. Large print,
    the last note in parent spec 4.3, is not built yet, so there is no parameter for it.
    ``older`` names a slide lyrics sheet for an older folder, ``- PPT lyrics`` (spec of
    2026-12-20, decision B13); it changes no other sheet's name.

    Raises:
        ValueError: ``kind`` is a keyed chart and ``keys`` is empty.

    """
    if kind is SheetKind.KEYED:
        if not keys:
            raise ValueError("a keyed chart's name needs at least one key")
        tail = ",".join(keys)
    elif kind is SheetKind.NUMBERS:
        tail = "#"
    elif kind is SheetKind.SLIDE and older:
        tail = "PPT lyrics"
    else:
        tail = "lyrics"
    notes: list[str] = []
    if kind is SheetKind.CONGREGATION:
        notes.append(_CONGREGATION_NOTE)
    if arrangement:
        notes.append(arrangement)
    if kind.is_chart:
        notes.extend(changes)
    notes.extend(skip_note(name) for name in skip)
    suffix = f" ({', '.join(notes)})" if notes else ""
    return f"{start} - {tail}{suffix}{_SHEET_SUFFIX}"


def is_older_folder(folder: Path) -> bool:
    """Return whether ``folder`` holds a slide lyrics sheet named ``- PPT lyrics``.

    Such a folder is from before the current names: it calls the slide sheet ``- PPT lyrics``
    and the congregation sheet ``- lyrics`` (spec of 2026-12-20, decision B13). Word's ``~$``
    owner files do not count. ``sheets check`` asks the same question
    (``check.has_ppt_lyrics_sheet``), so the two commands agree.

    Raises:
        OSError: the folder cannot be listed.

    """
    return has_ppt_lyrics_sheet(folder)


def _squeezed(name: str) -> str:
    """Return ``name`` without letter case or repeated spaces, for comparing file names."""
    return " ".join(name.split()).casefold()


def _existing_named(folder: Path, name: str) -> Path | None:
    """Return the file in ``folder`` whose name equals ``name`` ignoring case and repeated spaces.

    Only regular files match, and Word's ``~$`` owner files never do. Of several, the
    earliest name in alphabetical order, so the choice is the same on every run.

    Raises:
        OSError: the folder cannot be listed.

    """
    wanted = _squeezed(name)
    matches = sorted(
        path.name
        for path in folder.iterdir()
        if not path.name.startswith(WORD_LOCK_PREFIX)
        and _squeezed(path.name) == wanted
        and path.is_file()
    )
    return folder / matches[0] if matches else None


def lyrics_target(
    folder: Path,
    start: str,
    kind: SheetKind,
    *,
    arrangement: str | None = None,
    skip: tuple[str, ...] = (),
    older: bool = False,
) -> Path:
    """Return the path a new lyrics sheet is written to or compared with in ``folder``.

    Outside an older folder it is ``folder / sheet_name(...)``. In one (spec of 2026-12-20,
    decision B13) the slide sheet's name ends in ``- PPT lyrics``, and the congregation sheet's
    is the plain ``- lyrics`` name when that file is there, else the usual congregation name.
    A file already there is matched ignoring letter case and repeated spaces and keeps its
    own name.

    Raises:
        ValueError: ``kind`` is not a lyrics sheet.
        OSError: the folder cannot be listed.

    """
    if kind not in (SheetKind.SLIDE, SheetKind.CONGREGATION):
        raise ValueError(f"{kind.value}: not a lyrics sheet")
    if not older:
        return folder / sheet_name(start, kind, arrangement=arrangement, skip=skip)
    if kind is SheetKind.SLIDE:
        name = sheet_name(start, kind, arrangement=arrangement, skip=skip, older=True)
        return _existing_named(folder, name) or folder / name
    plain = sheet_name(start, SheetKind.SLIDE, arrangement=arrangement, skip=skip)
    existing = _existing_named(folder, plain)
    if existing is not None:
        return existing
    return folder / sheet_name(start, kind, arrangement=arrangement, skip=skip)
