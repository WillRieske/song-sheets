"""`sheets meta`: set a song source's CCLI number, copyright, composer and hymnal number.

Only the lines named change; every other byte of each file stays as it was. Each file is
copied into the ``_backups`` beside it first. Without ``--arrangement`` the song's own source
is changed (a missing line is added) and so is every arrangement file that holds a line named
(a missing line is not added). With it, only that arrangement file is changed.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from songsheets import files, profile
from songsheets.chordpro import (
    HEADER_FIELDS,
    ChordProError,
    HeaderEdit,
    Song,
    check_value,
    read,
    set_header,
    set_hymnal,
)
from songsheets.commands import Command, CommandError
from songsheets.service.hymnal import HymnalError, check_code
from songsheets.service.songs import SongLookupError, find_song_folder, song_source, source_files

_DIGITS = re.compile(r"[0-9]+")
_SIGN = re.compile(r"(?:\N{COPYRIGHT SIGN}|\([cC]\))\s*")
_SIGN_NOTE = "the copyright sign was left off --copyright; the build adds it"

HYMNAL_FIELD = "hymnal"
"""The name of the hymnal number in a result line and in ``Details.fields``."""

Role = Literal["source", "arrangement", "other"]
"""What a ``.cho`` of the song is: its source, an arrangement, or neither."""


@dataclass(frozen=True)
class Details:
    """The checked values to set, keyed by field name in house order, and notes for the user.

    ``changes`` holds the header fields (``ccli``, ``copyright``, ``composer``). ``hymnal`` is
    kept apart because it is not a header field: a pair of the hymnal code in capitals and the
    number (digits), or None when ``--hymnal`` was not given. ``fields`` names all of them.
    """

    changes: dict[str, str]
    notes: tuple[str, ...]
    hymnal: tuple[str, str] | None = None

    @property
    def fields(self) -> tuple[str, ...]:
        """The names of the fields to set, in the order the result lines use."""
        return (*self.changes, *((HYMNAL_FIELD,) if self.hymnal is not None else ()))


def _read_hymnal(value: str) -> tuple[str, str]:
    """Return the code in capitals and the number of ``--hymnal "CODE number"``.

    Raises:
        CommandError: The value is not a hymnal code and a number of digits, or the code is
            ``none`` or not a short word.

    """
    parts = value.split()
    if len(parts) != 2 or _DIGITS.fullmatch(parts[1]) is None:
        raise CommandError('--hymnal takes a hymnal code and a number of digits, like "TWC 77"')
    try:
        return check_code(parts[0], "--hymnal"), parts[1]
    except HymnalError as error:
        raise CommandError(str(error)) from error


def read_details(
    ccli: str | None,
    copyright: str | None,
    composer: str | None,
    hymnal: str | None = None,
) -> Details:
    """Check the option values by the `sheets meta` spec, section 3.

    A leading copyright sign is taken off ``copyright`` with a note. Every value must then be
    non-empty and read back unchanged as a directive value.

    Raises:
        CommandError: No option is given, or a value breaks a rule; the message names the
            option.

    """
    if ccli is None and copyright is None and composer is None and hymnal is None:
        raise CommandError("give at least one of --ccli, --copyright, --composer and --hymnal")
    notes: list[str] = []
    given: dict[str, str] = {}
    if composer is not None:
        given["composer"] = composer
    if copyright is not None:
        if "ccli" in copyright.casefold():
            raise CommandError(
                "--copyright holds 'CCLI'; give the song number with --ccli and the copyright "
                "alone with --copyright"
            )
        sign = _SIGN.match(copyright)
        if sign is not None:
            copyright = copyright[sign.end() :]
            notes.append(_SIGN_NOTE)
        given["copyright"] = copyright
    if ccli is not None:
        if _DIGITS.fullmatch(ccli) is None:
            raise CommandError("--ccli takes the CCLI song number alone: digits only")
        given["ccli"] = ccli
    for field, value in given.items():
        if value.strip() == "":
            raise CommandError(
                f"--{field} is empty; meta never removes a line, so edit the source by hand "
                "for that"
            )
        name, written = ("meta", f"ccli {value}") if field == "ccli" else (field, value)
        try:
            check_value(f"--{field}", name, written)
        except ChordProError as error:
            raise CommandError(str(error)) from error
    return Details(
        changes={field: given[field] for field in HEADER_FIELDS if field in given},
        notes=tuple(notes),
        hymnal=None if hymnal is None else _read_hymnal(hymnal),
    )


@dataclass(frozen=True)
class Edit:
    """One ``.cho`` of the song: its bytes as read, its new bytes, and what it is.

    ``role`` is ``source``, ``arrangement`` or ``other`` (neither). ``result`` is None for
    ``other``. ``new == old`` when nothing in the file changes.
    """

    path: Path
    shown: str
    old: bytes
    new: bytes
    result: HeaderEdit | None
    role: Role


@dataclass(frozen=True)
class _Loaded:
    """A ``.cho`` as read: its path, shown path, bytes, text and song."""

    path: Path
    shown: str
    data: bytes
    text: str
    song: Song


def _load(folder: Path, path: Path) -> _Loaded:
    """Read a ``.cho`` as bytes and decode it, keeping a byte order mark.

    Raises:
        CommandError: It cannot be read, is not UTF-8, or is not a song source.

    """
    shown = path.relative_to(folder).as_posix()
    try:
        data = path.read_bytes()
    except OSError as error:
        raise CommandError(f"cannot read {shown}: {error}") from error
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise CommandError(f"{shown}: not UTF-8 text") from error
    try:
        song = read(text)
    except ChordProError as error:
        raise CommandError(f"{shown}: {error}") from error
    return _Loaded(path, shown, data, text, song)


def _edit(
    loaded: _Loaded,
    changes: Mapping[str, str],
    hymnal: tuple[str, str] | None,
    *,
    role: Role,
    add: bool,
) -> Edit:
    """Work out one file's new bytes with :func:`set_header` and :func:`set_hymnal`."""
    try:
        result = set_header(loaded.text, changes, add_missing=add)
        if hymnal is not None:
            more = set_hymnal(result.text, *hymnal, add_missing=add)
            result = HeaderEdit(
                text=more.text,
                changed=result.changed + more.changed,
                added=result.added + more.added,
                missing=result.missing + more.missing,
            )
    except ChordProError as error:
        raise CommandError(f"{loaded.shown}: {error}") from error
    return Edit(loaded.path, loaded.shown, loaded.data, result.text.encode("utf-8"), result, role)


def _refuse_own_arrangement(loaded: _Loaded) -> None:
    """Refuse a song source that holds ``{x_arrangement}`` (parent spec 4.1)."""
    if loaded.song.arrangement is not None:
        raise CommandError(
            f"{loaded.shown}: the song's own source may not hold {{x_arrangement}}; move it to "
            "an arrangement file"
        )


def plan_edits(
    folder: Path,
    changes: Mapping[str, str],
    arrangement: str | None,
    hymnal: tuple[str, str] | None = None,
) -> list[Edit]:
    """Read the song's ``.cho`` files and work out each one's new bytes; write nothing.

    Without ``arrangement``: the song source (a missing line is added), then every other file
    of :func:`source_files` in its order, as an arrangement (a missing line is not added) or
    ``other`` (not changed). With it: only the file :func:`song_source` gives for it, a missing
    line added. ``hymnal`` is a hymnal code and number to set the same way as ``changes``.

    Raises:
        CommandError: No song source; an unknown or twice-held arrangement; a song source
            holding ``{x_arrangement}``; a file that cannot be read, is not UTF-8 or is not a
            song source.

    """
    try:
        own_path = song_source(folder)
    except SongLookupError as error:
        raise CommandError(str(error)) from error
    own = _load(folder, own_path)
    _refuse_own_arrangement(own)
    if arrangement is not None:
        try:
            path = song_source(folder, arrangement)
        except SongLookupError as error:
            raise CommandError(str(error)) from error
        return [_edit(_load(folder, path), changes, hymnal, role="arrangement", add=True)]
    edits = [_edit(own, changes, hymnal, role="source", add=True)]
    seen: dict[str, str] = {}
    for path in source_files(folder):
        if path.parent == folder and path.name.casefold() == own_path.name.casefold():
            continue
        loaded = _load(folder, path)
        name = loaded.song.arrangement
        if name is None:
            edits.append(Edit(path, loaded.shown, loaded.data, loaded.data, None, "other"))
            continue
        earlier = seen.setdefault(name.casefold(), loaded.shown)
        if earlier != loaded.shown:
            raise CommandError(
                f"two files hold the arrangement {name!r}: {earlier}; {loaded.shown}"
            )
        edits.append(_edit(loaded, changes, hymnal, role="arrangement", add=False))
    return edits


_LATER = "the Word sheets are unchanged; build them again to get the new line"
_KEEPS = "an arrangement keeps the lines it has"


def _fields_text(result: HeaderEdit) -> str:
    """Say which fields were changed and added, and any an arrangement does not get."""
    said = {field: "changed" for field in result.changed} | {
        field: "added" for field in result.added
    }
    text = ", ".join(
        f"{field} {said[field]}" for field in (*HEADER_FIELDS, HYMNAL_FIELD) if field in said
    )
    if result.missing:
        text += f"; {', '.join(result.missing)} not added, {_KEEPS}"
    return text


def _named(edit: Edit, message: str) -> str:
    """Return ``message``, led by the file's shown path unless it already names the file."""
    return message if edit.path.name in message else f"{edit.shown}: {message}"


def _judge(edits: list[Edit]) -> None:
    """Refuse the run before any write when a file to change is locked or would be refused.

    Every lock is looked for at once, so the message lists them all.

    Raises:
        CommandError: A lock file, a folder that cannot be listed for locks, a Read-only file
            or a ``_backups`` that is a file; the message ends "nothing was written".

    """
    changing = [edit for edit in edits if edit.new != edit.old]
    try:
        files.ensure_unlocked([edit.path for edit in changing])
    except files.FileSafetyError as error:
        raise CommandError(f"{str(error).rstrip('.')}; nothing was written") from error
    except OSError as error:
        raise CommandError(
            f"could not look for lock files ({error}); nothing was written"
        ) from error
    for edit in changing:
        reason = files.refusal(edit.path)
        if reason is not None:
            # ``refusal``'s reasons already say that nothing was written.
            raise CommandError(_named(edit, reason.rstrip(".")))


def _part_way(edit: Edit, error: Exception, done: list[str]) -> str:
    """Return the message for a write that failed after ``done`` were changed."""
    changed = f" Already changed: {'; '.join(done)}." if done else ""
    return f"{_named(edit, str(error).rstrip('.'))}.{changed} The other files were not touched."


def _write_all(
    folder: Path, edits: list[Edit], details: Details, done: list[str], lines: list[str]
) -> None:
    """Replace each changed file after a backup, adding to ``done`` and ``lines`` as it goes.

    Raises:
        CommandError: A write fails; the message names the files already in ``done``.

    """
    for edit in edits:
        if edit.result is None:
            lines.append(f"skipped  {edit.shown}: not the song source or an arrangement")
            continue
        if edit.new == edit.old:
            holds_any = any(field not in edit.result.missing for field in details.fields)
            if edit.role == "arrangement" and not holds_any:
                lines.append(f"left     {edit.shown}: holds none of {', '.join(details.fields)}")
            elif edit.result.missing:
                missing = ", ".join(edit.result.missing)
                lines.append(f"same     {edit.shown}; {missing} not added, {_KEEPS}")
            else:
                lines.append(f"same     {edit.shown}")
            continue
        try:
            backup = files.replace_with_backup(edit.path, edit.new, expected=edit.old)
        except (files.FileSafetyError, OSError) as error:
            raise CommandError(_part_way(edit, error, done)) from error
        if backup is None:
            lines.append(f"same     {edit.shown}")
            continue
        shown_backup = backup.relative_to(folder).as_posix()
        done.append(f"{edit.shown} (backup {shown_backup})")
        fields = _fields_text(edit.result)
        lines.append(f"changed  {edit.shown}: {fields} (backup {shown_backup})")


def run_meta(
    songs_root: Path,
    song: str,
    arrangement: str | None,
    details: Details,
    *,
    echo: Callable[[str], None],
    warn: Callable[[str], None],
) -> int:
    """Set ``details`` in the song's source and arrangement files; return 0.

    Every file is read and its new text worked out first (:func:`plan_edits`), every file to
    change is judged (:func:`_judge`), then each is replaced after a backup, the song source
    first. Result lines go to ``echo``; ``details``' notes, and a reminder to build again when
    anything changed, go to ``warn``.

    Raises:
        CommandError: The song cannot be found, a file is refused before the first write, or
            a write fails (the message names the files already changed).

    """
    for note in details.notes:
        warn(note)
    try:
        folder = find_song_folder(songs_root, song)
    except SongLookupError as error:
        raise CommandError(str(error)) from error
    edits = plan_edits(folder, details.changes, arrangement, details.hymnal)
    _judge(edits)
    done: list[str] = []
    lines: list[str] = []
    try:
        _write_all(folder, edits, details, done, lines)
    finally:
        # The report goes out however the writes end, an interrupt included.
        for line in lines:
            echo(line)
        if done:
            warn(_LATER)
    if not done:
        echo("nothing changed")
    return 0


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add ``<song>`` and the options, ``--hymnal`` among them."""
    parser.add_argument("song", help="the song folder's full name, in any letter case")
    parser.add_argument(
        "--arrangement",
        metavar="<name>",
        help="change only the arrangement file holding {x_arrangement: <name>}",
    )
    parser.add_argument("--ccli", metavar="N", help="the CCLI song number, digits only")
    parser.add_argument("--copyright", metavar="TEXT", help="the copyright, without the sign")
    parser.add_argument("--composer", metavar="TEXT", help="the composer line")
    parser.add_argument(
        "--hymnal", metavar='"CODE N"', help='the song\'s number in a hymnal, like "TWC 77"'
    )


def _run(args: argparse.Namespace) -> int:
    """Run the command: the values are checked before the Songs folder is read."""
    details = read_details(args.ccli, args.copyright, args.composer, args.hymnal)
    try:
        root = profile.songs_root()
    except ValueError as error:
        raise CommandError(str(error)) from error
    return run_meta(
        root,
        args.song,
        args.arrangement,
        details,
        echo=print,
        warn=lambda text: print(text, file=sys.stderr),
    )


COMMAND = Command(
    name="meta",
    summary="set a song source's CCLI number, copyright, composer or hymnal number",
    description=(
        "Change the {meta: ccli}, {copyright}, {composer} or {meta: hymnal} line of a song's "
        "source, after copying it into _backups; every other line stays as it was. The "
        "song's arrangement files that hold a line named get the same change; with "
        "--arrangement, only that arrangement changes. A missing line is added to the song "
        "source or the named arrangement. Built Word files are not changed: build again to "
        "get the new line."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
