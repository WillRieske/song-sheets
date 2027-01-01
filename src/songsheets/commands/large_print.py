"""`sheets large-print`: make the large print copy of a combined chords file."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path
from typing import Any

from songsheets.check import CheckError, Sheet, kind_from_name
from songsheets.commands import Command, CommandError, why
from songsheets.commands.service import (
    Planned,
    chosen_measure,
    fitted_document,
    page_counts,
    say_fitting,
    split_layout_notes,
    write_planned,
)
from songsheets.compose import (
    ColumnBreak,
    ComposeError,
    Layout,
    LayoutError,
    Spot,
    large_print_outline,
)
from songsheets.docx_io import DocxError, read_docx, to_bytes
from songsheets.fit import Measure, fit_chords
from songsheets.metrics import UnknownCharacterError

LAYOUT_NAME = "large-print.json"
"""The layout file looked for beside the packet when ``--layout`` is not given."""

_SPOT_LISTS = ("small_spacer_above", "no_spacer_above", "no_gap_after")


def read_layout(path: Path) -> Layout:
    """Read a layout file: a JSON object of lists, each entry naming a song and a line.

    A ``comment`` (text, or a list of texts) is allowed and ignored. ``column_breaks`` entries
    may also hold ``"right_column": true``. A name that is not known, or that is written twice,
    is refused, so no mark is passed over in silence.

    Raises:
        CommandError: the file cannot be read, or does not hold a layout; the message names it.

    """
    try:
        loaded = json.loads(
            path.read_text(encoding="utf-8-sig"), object_pairs_hook=_without_repeats
        )
    except OSError as error:
        raise CommandError(f"{path.name}: cannot be read: {why(error)}") from error
    except (ValueError, RecursionError) as error:
        raise CommandError(f"{path.name}: is not a JSON file: {error}") from error
    if not isinstance(loaded, dict):
        raise CommandError(f"{path.name}: must hold a JSON object, such as {{}}")
    unknown = sorted(set(loaded) - {"comment", "column_breaks", *_SPOT_LISTS})
    if unknown:
        raise CommandError(f"{path.name}: unknown name: {', '.join(unknown)}")
    comment = loaded.get("comment", "")
    texts = comment if isinstance(comment, list) else [comment]
    if not all(isinstance(text, str) for text in texts):
        raise CommandError(f"{path.name}: comment must be text or a list of texts")
    breaks = tuple(
        ColumnBreak(_spot(entry, where), _flag(entry, "right_column", where))
        for entry, where in _entries(loaded, "column_breaks", {"right_column"}, path.name)
    )
    spots = {
        name: tuple(
            _spot(entry, where) for entry, where in _entries(loaded, name, set(), path.name)
        )
        for name in _SPOT_LISTS
    }
    return Layout(column_breaks=breaks, **spots)


def _without_repeats(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Return a JSON object's names and values, refusing a name written twice.

    JSON itself keeps only the last one, which would drop the first one's marks.
    """
    names = [name for name, _ in pairs]
    repeated = sorted({name for name in names if names.count(name) > 1})
    if repeated:
        raise ValueError(f"written twice: {', '.join(repeated)}")
    return dict(pairs)


def _entries(
    loaded: dict[str, Any], name: str, extra: set[str], file_name: str
) -> list[tuple[dict[str, Any], str]]:
    """Return the entries of the list ``name``, each with how a message names it.

    Raises:
        CommandError: it is not a list of objects, or an entry holds a name that is not known.

    """
    entries = loaded.get(name, [])
    if not isinstance(entries, list):
        raise CommandError(f"{file_name}: {name} must be a list")
    found = []
    for number, entry in enumerate(entries, start=1):
        where = f"{file_name}: {name} entry {number}"
        if not isinstance(entry, dict):
            raise CommandError(f'{where} must be an object, such as {{"song": "Lorem Ipsum"}}')
        unknown = sorted(set(entry) - {"song", "line"} - extra)
        if unknown:
            raise CommandError(f"{where} has an unknown name: {', '.join(unknown)}")
        found.append((entry, where))
    return found


def _spot(entry: dict[str, Any], where: str) -> Spot:
    """Return the line an entry names: its ``song``, and its ``line`` when it has one."""
    song, line = entry.get("song"), entry.get("line")
    if not isinstance(song, str) or not song.strip():
        raise CommandError(f"{where} needs a song")
    if line is not None and (not isinstance(line, str) or not line.strip()):
        raise CommandError(f"{where}: line must be the start of a line, or be left out")
    return Spot(song, line)


def _flag(entry: dict[str, Any], name: str, where: str) -> bool:
    """Return a true or false value of an entry, false when it is left out."""
    value = entry.get(name, False)
    if not isinstance(value, bool):
        raise CommandError(f"{where}: {name} must be true or false")
    return value


def _check_kind(packet: Path) -> None:
    """Refuse a file whose name is not a regular combined chords file's.

    Raises:
        CommandError: it is another kind of file, or a folder.

    """
    try:
        kind = kind_from_name(packet.name)
    except CheckError as error:
        raise CommandError(str(error)) from error
    if kind.sheet is not Sheet.COMBINED_CHORDS or kind.large_print:
        raise CommandError(
            f"{packet.name}: is not a regular combined chords file, such as `1-4-26 chords.docx`"
        )


def layout_beside(packet: Path, layout_file: Path | None) -> Path | None:
    """Return the layout file to use: ``layout_file``, else ``large-print.json`` beside the packet.

    None when there is neither, which is when column fitting chooses the layout.
    """
    if layout_file is not None:
        return layout_file
    beside = packet.with_name(LAYOUT_NAME)
    return beside if beside.exists() else None


def plan_large_print(
    packet: Path,
    layout: Layout,
    layout_name: str = LAYOUT_NAME,
    *,
    measure: Measure | None = None,
    fit_note: str | None = None,
) -> tuple[Planned, tuple[str, ...]]:
    """Build the large print copy of ``packet`` in memory; return it and its notes.

    With a ``measure`` the copy's columns are fitted (:func:`songsheets.fit.fit_chords`). The
    notes are the build's own, then the layout notes of fitting; the rest of what fitting said
    is in the returned file's ``fit_notes``.

    Raises:
        CommandError: ``packet`` cannot be read or holds something the copy would lose, or a
            mark of ``layout`` has no place in it; the message names the file at fault.

    """
    try:
        document = read_docx(packet)
    except DocxError as error:
        raise CommandError(str(error)) from error
    except OSError as error:
        raise CommandError(f"{packet.name}: cannot be read: {why(error)}") from error
    if document.left_behind:
        held = ", ".join(f"{count} {what}" for what, count in sorted(document.left_behind.items()))
        raise CommandError(f"{packet.name}: holds things the large print copy would lose ({held})")
    try:
        outline, notes = large_print_outline(document, layout)
    except LayoutError as error:
        raise CommandError(f"{layout_name}: {error}") from error
    except (ComposeError, UnknownCharacterError) as error:
        raise CommandError(f"{packet.name}: {error}") from error
    fitted, found, renders = fitted_document(outline, fit_chords, measure, fit_note)
    target = packet.with_name(f"{packet.stem} (large print).docx")
    report, layout_notes = split_layout_notes(found)
    try:
        data = to_bytes(fitted)
    except DocxError as error:
        raise CommandError(f"{packet.name}: {error}") from error
    planned = Planned(target, data, fitted, fit_notes=report, renders=renders)
    return planned, (*notes, *layout_notes)


def run_large_print(
    packet: Path,
    layout_file: Path | None,
    *,
    overwrite: bool,
    discard_edits: bool,
    echo: Callable[[str], None],
    warn: Callable[[str], None],
    count_pages: Callable[[Path], str | None],
    measure: Measure | None = None,
    fit_note: str | None = None,
) -> int:
    """Make the large print copy beside ``packet``; return 0 when it was written or the same.

    Without ``layout_file``, a ``large-print.json`` beside the packet is used when there is one.
    With neither, and a ``measure``, the copy's columns are fitted; a layout file wins, and
    then the ``measure`` is never called.
    The file is judged, backed up and recorded as ``sheets service`` does with its own.

    Raises:
        CommandError: ``packet`` is not a regular combined chords file by its name, or the copy
            cannot be built (:func:`read_layout`, :func:`plan_large_print`).

    """
    _check_kind(packet)
    layout_file = layout_beside(packet, layout_file)
    layout = Layout() if layout_file is None else read_layout(layout_file)
    layout_name = LAYOUT_NAME if layout_file is None else layout_file.name
    planned, notes = plan_large_print(
        packet,
        layout,
        layout_name,
        measure=measure if layout_file is None else None,
        fit_note=fit_note,
    )
    echo(f"layout: {layout_file.name if layout_file else f'none (no {LAYOUT_NAME} here)'}")
    for note in notes:
        warn(f"note: {note}")
    say_fitting((planned,), warn)
    return write_planned(
        (planned,),
        overwrite=overwrite,
        discard_edits=discard_edits,
        echo=echo,
        warn=warn,
        count_pages=count_pages,
        carry_to=f"{packet.name} or {layout_name}",
    )


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the large-print command's arguments to its parser."""
    parser.add_argument(
        "packet", type=Path, metavar="<chords.docx>", help="the regular combined chords file"
    )
    parser.add_argument(
        "--layout",
        type=Path,
        metavar="<file.json>",
        help=f"where columns break and gaps close (default: {LAYOUT_NAME} beside the file)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace an older large print copy, after copying it into _backups",
    )
    parser.add_argument(
        "--discard-edits",
        action="store_true",
        help="with --overwrite: also replace a copy edited by hand (it is backed up first)",
    )
    parser.add_argument(
        "--no-fit",
        action="store_true",
        help="build without column fitting (no page is drawn before the file is written)",
    )


def _run(args: argparse.Namespace) -> int:
    """Check the flags and run the command; notes, stops and errors go to standard error."""
    if args.discard_edits and not args.overwrite:
        raise CommandError("--discard-edits needs --overwrite")

    def warn(text: str) -> None:
        print(text, file=sys.stderr)

    fitting = not args.no_fit and layout_beside(args.packet, args.layout) is None
    with chosen_measure(warn) if fitting else nullcontext((None, None)) as (measure, fit_note):
        return run_large_print(
            args.packet,
            args.layout,
            overwrite=args.overwrite,
            discard_edits=args.discard_edits,
            echo=print,
            warn=warn,
            count_pages=page_counts,
            measure=measure,
            fit_note=fit_note,
        )


COMMAND = Command(
    name="large-print",
    summary="make the large print copy of a combined chords file",
    description=(
        "Read a regular combined chords file and write its large print copy beside it, named "
        "'<file> (large print).docx'. Chords are placed again over their syllables at the "
        "larger size, and a line too wide for its column is cut in two. A large-print.json "
        "beside the file (or --layout) says where columns break and which gaps close, and "
        "wins; without one the columns are fitted by drawing the copy, unless --no-fit is "
        "given. Nothing is replaced "
        "without --overwrite, and a copy edited by hand needs --discard-edits too; every "
        "replaced file is first copied into _backups."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
