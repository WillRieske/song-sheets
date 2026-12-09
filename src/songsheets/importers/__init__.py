"""Import a house chart, a loose Word chart, a lyrics sheet or a chords-over-words text file.

Each gives a song source (``chordpro.Song``) and notes on what was guessed, changed or left
out (spec sections 4.1, 4.2 and 12.3). The input is only read, never changed. Writing the
source to disk, choosing which file of a folder to read, and converting an old ``.doc`` are
the callers' jobs (``sheets import`` and ``sheets catalog``).
"""

from __future__ import annotations

import codecs
from dataclasses import replace
from pathlib import Path

from songsheets.docx_io import Document, DocxError, read_docx
from songsheets.importers.chart import read_chart
from songsheets.importers.classify import has_chord_lines, is_house_chart, tabs_over_chords
from songsheets.importers.lines import (
    TAB_MARKER,
    line_numbers,
    other_fonts,
    text_lines,
    word_lines,
)
from songsheets.importers.lyrics_sheet import read_lyrics_sheet
from songsheets.importers.result import (
    Imported,
    ImportOptions,
    Note,
    NoteKind,
    SongImportError,
    SourceKind,
)
from songsheets.importers.words import lines_divided_by, merge_words

__all__ = [
    "ImportOptions",
    "Imported",
    "Note",
    "NoteKind",
    "SongImportError",
    "SourceKind",
    "import_file",
    "import_text",
    "import_word",
    "lines_divided_by",
    "merge_words",
]


def import_word(
    document: Document, file_name: str, options: ImportOptions | None = None
) -> Imported:
    """Import a Word file already read with ``docx_io``: a chart, or a lyrics sheet.

    A file with a bold chord line over a regular lyric is a house chart; one whose chord lines
    are found only by content is a loose chart; one with no chord line is a lyrics sheet.
    ``file_name`` gives a keyed chart's key when it has no ``Key:`` line. A tab survives to
    here only if the document was read with ``tab_text=TAB_MARKER`` (as ``import_file`` does):
    one on a chord line, or on the lyric line under one, refuses the import, since the chords
    cannot be placed; one on any other line is read as a space and noted by line. A document
    read without the marker gets one count-only note.

    Raises:
        SongImportError: the file cannot be imported; the message names the line.

    """
    options = options or ImportOptions()
    lines = word_lines(document)
    house = is_house_chart(lines)
    if house or has_chord_lines(lines, house=False):
        refused = tabs_over_chords(lines, house=house)
        if refused:
            many = len(refused) > 1
            raise SongImportError(
                f"{line_numbers(refused)} {'hold tabs' if many else 'holds a tab'}, so the chords "
                f"cannot be placed; replace {'each tab' if many else 'the tab'} with spaces and "
                "import again"
            )
    if house:
        result = read_chart(
            lines, house=True, kind=SourceKind.HOUSE_CHART, file_name=file_name, options=options
        )
    elif has_chord_lines(lines, house=False):
        result = read_chart(
            lines, house=False, kind=SourceKind.LOOSE_CHART, file_name=file_name, options=options
        )
    else:
        result = read_lyrics_sheet(lines, options)
    notes = list(result.notes)
    tab_lines = tuple(line.number for line in lines if line.held_tab)
    tabs = document.left_behind.get("tabs", 0)
    if tab_lines:
        notes.append(
            Note(NoteKind.GUESSED, f"{line_numbers(tab_lines)} held a tab, read as a space")
        )
    elif tabs:
        notes.append(
            Note(
                NoteKind.GUESSED,
                f"the file held {tabs} {'tab' if tabs == 1 else 'tabs'}, which "
                "were not read; the Word reader does not say which lines, so check the chords "
                "on every chord line",
            )
        )
    fonts = other_fonts(document)
    if fonts:
        notes.append(
            Note(
                NoteKind.GUESSED,
                f"chord places measured as Arial; the file also uses {', '.join(fonts)}",
            )
        )
    return replace(result, notes=tuple(notes), left_behind=dict(document.left_behind))


def import_text(text: str, file_name: str, options: ImportOptions | None = None) -> Imported:
    """Import a chords-over-words text file, typed in a fixed-width font.

    Raises:
        SongImportError: the file has no chord lines, or cannot be read; the message names
            the line.

    """
    lines = text_lines(text)
    if not has_chord_lines(lines, house=False):
        raise SongImportError("no chord lines: a text file is read only as chords over words")
    return read_chart(
        lines,
        house=False,
        kind=SourceKind.TEXT_CHART,
        file_name=file_name,
        options=options or ImportOptions(),
    )


_UTF_16_BOMS = (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)
_REPLACEMENT = chr(0xFFFD)


def _decoded(data: bytes) -> tuple[str, tuple[Note, ...]]:
    """Return a text file's text and the notes on how it was decoded.

    UTF-8 (with or without a byte order mark) and UTF-16 (by its byte order mark) are read as
    they are. Anything else is read as Windows-1252, which is a guess and is noted; a byte that
    has no character there is replaced and the line is noted, never the text.
    """
    if data.startswith(_UTF_16_BOMS):
        try:
            return data.decode("utf-16"), ()
        except UnicodeDecodeError:
            pass
    try:
        return data.decode("utf-8-sig"), ()
    except UnicodeDecodeError:
        pass
    text = data.decode("cp1252", errors="replace")
    notes = [Note(NoteKind.GUESSED, "the file is not UTF-8; it was read as Windows-1252")]
    rows = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    notes += [
        Note(NoteKind.LEFT_OUT, f"line {number}: a character could not be read and was replaced")
        for number, row in enumerate(rows, start=1)
        if _REPLACEMENT in row
    ]
    return text, tuple(notes)


def _docx_reason(path: Path, error: DocxError) -> str:
    """Return why a Word file was refused, without the folder or any OS text."""
    if isinstance(error.__cause__, OSError):
        return "the file cannot be read"
    return str(error).replace(f"{path}: ", "").replace(str(path), path.name)


def import_file(path: Path, options: ImportOptions | None = None) -> Imported:
    """Import a ``.docx`` or ``.txt`` file (the file type in any letter case).

    An old ``.doc`` is refused: the catalog conversion converts a copy to ``.docx`` first.

    Raises:
        SongImportError: the file cannot be imported or read; the message starts with its name
            (never its folder), and holds none of the file's words.

    """
    suffix = path.suffix.lower()
    try:
        if suffix == ".docx":
            return import_word(read_docx(path, tab_text=TAB_MARKER), path.name, options)
        if suffix == ".txt":
            text, notes = _decoded(path.read_bytes())
            result = import_text(text, path.name, options)
            return replace(result, notes=(*notes, *result.notes))
    except SongImportError as error:
        raise SongImportError(f"{path.name}: {error}") from error
    except DocxError as error:
        raise SongImportError(f"{path.name}: {_docx_reason(path, error)}") from None
    except OSError:
        raise SongImportError(f"{path.name}: the file cannot be read") from None
    if suffix == ".doc":
        raise SongImportError(f"{path.name}: an old .doc file; convert a copy to .docx first")
    raise SongImportError(f"{path.name}: import reads .docx and .txt files only")
