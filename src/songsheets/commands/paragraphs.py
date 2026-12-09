"""`sheets paragraphs <notes file> [<paragraphs>]`: number a notes file's paragraphs.

Spec section 4.3 and decision D18. Without a range it prints one row per paragraph: its
number, its first two words and its hash, and nothing more of its text (spec rule 7.1). With
a range it prints the one line a service description takes, ``paragraphs 4-6 @3f9a``, for the
`service-files` skill to copy. The notes file is a `.docx`, `.txt` or `.md` file, read by
``notes.read_notes``. It reads the file and writes nothing.
"""

import argparse
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from songsheets.commands import Command, CommandError
from songsheets.notes import (
    NotesError,
    ParagraphRow,
    parse_range,
    read_notes,
    rows,
    service_option,
)

_UNREAD = {"tables": "tables", "pictures": "pictures and text boxes"}
"""What ``read_docx`` leaves out that can hold a reading's text, and what to call it."""


def format_rows(found: Sequence[ParagraphRow]) -> list[str]:
    """Return one line per row: the number right-aligned, the two words, then ``@`` and the hash.

    The columns are padded so the hashes line up.
    """
    if not found:
        return []
    number_width = len(str(found[-1].number))
    words_width = max(len(row.first_words) for row in found)
    return [
        f"{row.number:>{number_width}}  {row.first_words:<{words_width}}  @{row.hash}"
        for row in found
    ]


def unread_notes(path: Path, left_behind: Mapping[str, int]) -> list[str]:
    """Return a note for each kind of content the reader skipped whose text is never numbered."""
    return [
        f"note: {path}: text in {what} ({left_behind[key]} in this file) is not numbered or listed"
        for key, what in _UNREAD.items()
        if left_behind.get(key, 0) > 0
    ]


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the notes file and the optional range."""
    parser.add_argument(
        "notes_file",
        type=Path,
        metavar="<notes file>",
        help="the service's notes file: .docx, .md or .txt (Markdown is read as plain text)",
    )
    parser.add_argument(
        "range",
        nargs="?",
        metavar="<paragraphs>",
        help="a paragraph number or range, such as 4 or 4-6: print the service description's line",
    )


def _run(args: argparse.Namespace) -> int:
    """List the paragraphs, or print the service line for a range."""
    path: Path = args.notes_file
    try:
        wanted = None if args.range is None else parse_range(args.range)
    except NotesError as error:
        raise CommandError(str(error)) from error
    try:
        notes = read_notes(path)
    except NotesError as error:
        raise CommandError(str(error)) from error
    for note in unread_notes(path, notes.left_behind):
        print(note, file=sys.stderr)
    paragraphs = notes.paragraphs
    if wanted is not None:
        try:
            print(service_option(paragraphs, wanted))
        except NotesError as error:
            raise CommandError(f"{path}: {error}") from error
    elif paragraphs:
        print("\n".join(format_rows(rows(paragraphs))))
    else:
        print(f"{path}: no paragraphs with text")
    return 0


COMMAND = Command(
    name="paragraphs",
    summary="number a service notes file's paragraphs and print their hashes",
    description=(
        "List the paragraphs of a service's notes file (.docx, .md or .txt): each one's "
        "number, first two words and hash. Blank paragraphs are not numbered; in a text file "
        "a paragraph is a run of lines that are not blank, and Markdown is read as plain "
        "text. A tab reads as a space. With a paragraph number or range, print "
        "the line a service description takes for that reading, such as 'paragraphs 4-6 @3f9a'. "
        "Reads the file and writes nothing."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
