"""Find a song's folder, its song source and an existing chart (design section 4.3).

A song is named by its folder, matched in full without regard to capital letters, never by
its first words and never with anything in parentheses removed. Song folders sit directly in
the Songs folder, directly in a container folder named in ``profile``, or, for a mashup,
directly in another song folder. Lookup goes by folder, never by file name.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterator
from pathlib import Path

from songsheets.chordpro import ChordProError, read_file
from songsheets.profile import CONTAINER_FOLDERS, MASHUP_PREFIX, NEVER_READ_FOLDERS

_HIDDEN_PREFIX = "__"
_SOURCE_SUFFIX = ".cho"
_CHART_SUFFIX = ".docx"
_WORD_TEMP_PREFIX = "~$"


class SongLookupError(ValueError):
    """A song, song source, arrangement or chart that cannot be found, or is found twice."""


class NoSongSourceError(SongLookupError):
    """A song folder has no song source at all (as opposed to a source that is wrong)."""


def _fold(name: str) -> str:
    """Return ``name`` in the form names are compared in: composed accents, no letter case."""
    return unicodedata.normalize("NFC", name).casefold()


def _folders(parent: Path) -> list[Path]:
    """Return the folders directly in ``parent``, in name order."""
    return sorted(path for path in parent.iterdir() if path.is_dir())


def _is_mashup(folder: Path) -> bool:
    """Say whether a folder's name starts with the mashup prefix, in any letter case."""
    return _fold(folder.name).startswith(_fold(MASHUP_PREFIX))


def song_folders(songs_root: Path, *, mashups: bool = True) -> Iterator[Path]:
    """Yield every song folder under ``songs_root``.

    That is each folder directly in it, other than a container folder and a folder whose
    name starts with ``__``; each such folder directly in a container folder; and, when
    ``mashups`` is true, each mashup folder directly in one of those that is not itself a
    mashup (mashups do not nest).
    """
    containers = {_fold(name) for name in CONTAINER_FOLDERS}
    for top in _folders(songs_root):
        if top.name.startswith(_HIDDEN_PREFIX):
            continue
        inner = (
            [song for song in _folders(top) if not song.name.startswith(_HIDDEN_PREFIX)]
            if _fold(top.name) in containers
            else [top]
        )
        for song in inner:
            yield song
            if mashups and not _is_mashup(song):
                yield from (sub for sub in _folders(song) if _is_mashup(sub))


def find_song_folder(songs_root: Path, name: str) -> Path:
    """Return the song folder called ``name``, ignoring letter case.

    Mashup folders inside song folders are searched only for a name that starts with the
    mashup prefix, since only such a folder can match.

    Raises:
        SongLookupError: No song folder has that name, or two do (both are listed).

    """
    wanted = _fold(name)
    found = [
        folder
        for folder in song_folders(songs_root, mashups=wanted.startswith(_fold(MASHUP_PREFIX)))
        if _fold(folder.name) == wanted
    ]
    if not found:
        raise SongLookupError(f"no such song: {name!r} (no song folder has that name)")
    if len(found) > 1:
        places = "; ".join(str(folder.relative_to(songs_root)) for folder in found)
        raise SongLookupError(f"the song {name!r} is in {len(found)} places: {places}")
    return found[0]


def song_source(folder: Path, arrangement: str | None = None) -> Path:
    """Return a song folder's song source, or the one that holds ``arrangement``.

    Without ``arrangement`` that is ``<folder name>.cho`` in the folder. With it, the one
    ``.cho`` in the folder or in a version subfolder whose ``{x_arrangement}`` is that name,
    ignoring letter case, whatever the file is called.

    Raises:
        NoSongSourceError: The folder has no ``<folder name>.cho`` (a ``SongLookupError``).
        SongLookupError: No source holds the arrangement, two sources hold it, or a
            ``.cho`` read while looking cannot be read as a song source.

    """
    if arrangement is None:
        source = folder / f"{folder.name}{_SOURCE_SUFFIX}"
        if not source.is_file():
            raise NoSongSourceError(f"{folder.name}: no song source; import one first")
        return source
    found: dict[Path, str] = {}
    for path in source_files(folder):
        try:
            written = read_file(path).arrangement
        except ChordProError as error:
            raise SongLookupError(f"{folder.name}: {error}") from error
        if written is not None:
            found[path] = written
    matches = [path for path, name in found.items() if _fold(name) == _fold(arrangement)]
    if len(matches) == 1:
        return matches[0]
    if matches:
        files = "; ".join(str(path.relative_to(folder)) for path in matches)
        raise SongLookupError(
            f"{folder.name}: {len(matches)} sources hold the arrangement {arrangement!r}: {files}"
        )
    listed = ", ".join(sorted(set(found.values()))) or "none"
    raise SongLookupError(
        f"{folder.name}: no source holds the arrangement {arrangement!r}; "
        f"arrangements found: {listed}"
    )


def source_files(folder: Path) -> list[Path]:
    """Return every ``.cho`` in a song folder and in its version subfolders.

    The folder's own files come first, then each version subfolder's, each in name order. A
    version subfolder is a folder directly in the song folder that is not on the
    never-read list in ``songsheets.profile`` and is not a mashup folder (a song of its own).
    :func:`song_source` and `sheets meta` both use this list, so they agree on where
    arrangements live.
    """
    never = {_fold(name) for name in NEVER_READ_FOLDERS}
    places = [folder] + [
        sub for sub in _folders(folder) if _fold(sub.name) not in never and not _is_mashup(sub)
    ]
    return [
        path
        for place in places
        for path in sorted(place.iterdir())
        if path.is_file() and path.suffix.lower() == _SOURCE_SUFFIX
    ]


def version_subfolder_of(folder: Path, songs_root: Path) -> Path | None:
    """Return the song folder that ``folder`` is a version subfolder of, or None.

    A version subfolder is a folder directly in a song folder that is not a mashup folder
    and not on the never-read list; a folder inside a mashup folder is not one (mashups do
    not nest, spec section 4.3).

    Raises:
        OSError: a folder cannot be listed.

    """
    never = {_fold(name) for name in NEVER_READ_FOLDERS}
    if _fold(folder.name) in never or _is_mashup(folder):
        return None
    parent = folder.resolve().parent
    for song in song_folders(songs_root):
        if song.resolve() == parent:
            return None if _is_mashup(song) else song
    return None


def find_variant_chart(folder: Path, variant: str) -> Path:
    """Return the chart in ``folder`` whose name carries the variant note ``variant``.

    A chart carries it when its name, less ``.docx``, ends with a space and the note, or
    with the note in parentheses, ignoring letter case: ``alt. 2`` finds ``Lorem - C alt.
    2.docx`` and ``Lorem - C (alt. 2).docx``. Word's ``~$`` owner files are passed over.

    Raises:
        SongLookupError: No chart carries the note, or more than one does (all are listed).

    """
    note = _fold(variant)
    found = [
        path
        for path in sorted(folder.iterdir())
        if path.is_file()
        and path.suffix.lower() == _CHART_SUFFIX
        and not path.name.startswith(_WORD_TEMP_PREFIX)
        and (_fold(path.stem).endswith(f" {note}") or _fold(path.stem).endswith(f"({note})"))
    ]
    if not found:
        raise SongLookupError(f"{folder.name}: no chart's name carries the note {variant!r}")
    if len(found) > 1:
        names = "; ".join(path.name for path in found)
        raise SongLookupError(
            f"{folder.name}: {len(found)} charts carry the note {variant!r}: {names}"
        )
    return found[0]
