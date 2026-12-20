"""`sheets meta`: set a song source's CCLI number, copyright and composer (`sheets meta` spec).

Only the lines named change; every other byte of each file stays as it was. Each file is
copied into the ``_backups`` beside it first. Without ``--arrangement`` the song's own source
is changed (a missing line is added) and so is every arrangement file that holds a line named
(a missing line is not added). With it, only that arrangement file is changed.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from songsheets.chordpro import (
    HEADER_FIELDS,
    ChordProError,
    HeaderEdit,
    Song,
    check_value,
    read,
    set_header,
)
from songsheets.commands import CommandError
from songsheets.service.songs import SongLookupError, song_source, source_files

_DIGITS = re.compile(r"[0-9]+")
_SIGN = re.compile(r"(?:\N{COPYRIGHT SIGN}|\([cC]\))\s*")
_SIGN_NOTE = "the copyright sign was left off --copyright; the build adds it"


@dataclass(frozen=True)
class Details:
    """The checked values to set, keyed by field name in house order, and notes for the user."""

    changes: dict[str, str]
    notes: tuple[str, ...]


def read_details(ccli: str | None, copyright: str | None, composer: str | None) -> Details:
    """Check the option values by the `sheets meta` spec, section 3.

    A leading copyright sign is taken off ``copyright`` with a note. Every value must then be
    non-empty and read back unchanged as a directive value.

    Raises:
        CommandError: No option is given, or a value breaks a rule; the message names the
            option.

    """
    if ccli is None and copyright is None and composer is None:
        raise CommandError("give at least one of --ccli, --copyright and --composer")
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
    role: str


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


def _edit(loaded: _Loaded, changes: Mapping[str, str], *, role: str, add: bool) -> Edit:
    """Work out one file's new bytes with :func:`set_header`."""
    try:
        result = set_header(loaded.text, changes, add_missing=add)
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


def plan_edits(folder: Path, changes: Mapping[str, str], arrangement: str | None) -> list[Edit]:
    """Read the song's ``.cho`` files and work out each one's new bytes; write nothing.

    Without ``arrangement``: the song source (a missing line is added), then every other file
    of :func:`source_files` in its order, as an arrangement (a missing line is not added) or
    ``other`` (not changed). With it: only the file :func:`song_source` gives for it, a missing
    line added.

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
        return [_edit(_load(folder, path), changes, role="arrangement", add=True)]
    edits = [_edit(own, changes, role="source", add=True)]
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
        edits.append(_edit(loaded, changes, role="arrangement", add=False))
    return edits
