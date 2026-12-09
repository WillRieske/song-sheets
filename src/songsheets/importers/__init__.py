"""Import a house chart, a loose Word chart, a lyrics sheet or a chords-over-words text file.

Each gives a song source (``chordpro.Song``) and notes on what was guessed, changed or left
out (spec sections 4.1, 4.2 and 12.3). The input is only read, never changed. Writing the
source to disk, choosing which file of a folder to read, and converting an old ``.doc`` are
the callers' jobs (``sheets import`` and ``sheets catalog``).
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from songsheets.docx_io import Document, DocxError, read_docx
from songsheets.importers.chart import read_chart
from songsheets.importers.classify import has_chord_lines, is_house_chart
from songsheets.importers.lines import other_fonts, text_lines, word_lines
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
    ``file_name`` gives a keyed chart's key when it has no ``Key:`` line.

    Raises:
        SongImportError: the file cannot be imported; the message names the line.

    """
    options = options or ImportOptions()
    lines = word_lines(document)
    if is_house_chart(lines):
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
    tabs = document.left_behind.get("tabs", 0)
    if tabs:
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
            return import_word(read_docx(path), path.name, options)
        if suffix == ".txt":
            data = path.read_bytes()
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = data.decode("cp1252", errors="replace")
            return import_text(text, path.name, options)
    except SongImportError as error:
        raise SongImportError(f"{path.name}: {error}") from error
    except DocxError as error:
        raise SongImportError(f"{path.name}: {_docx_reason(path, error)}") from None
    except OSError:
        raise SongImportError(f"{path.name}: the file cannot be read") from None
    if suffix == ".doc":
        raise SongImportError(f"{path.name}: an old .doc file; convert a copy to .docx first")
    raise SongImportError(f"{path.name}: import reads .docx and .txt files only")
