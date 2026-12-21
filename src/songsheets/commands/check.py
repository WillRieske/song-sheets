"""`sheets check <file.docx>`: report a sheet's breaks of the house format and its page count.

Spec section 4.3 and rules document section 6. The kind of sheet is taken from the file name,
or for a plain ``- lyrics`` beside a ``- PPT lyrics`` sheet from its folder,
and the first line printed says which kind was assumed. To count its pages the file is
rendered in LibreOffice into a new work folder (``render``'s), which is removed afterward;
nothing is written beside the file. A failure to make or use that folder (``OSError``) is
handled as a render failure.

``--against <other.docx>`` also compares the sheet with another file (``songsheets.compare``):
each chord that moved more than 0.8 pt, the largest move, a count of the smaller moves
(``--all`` lists them), and the chords and lines only one of the two has. A chart is compared
as LibreOffice draws it; a lyrics sheet by its lines. ``--pages`` also writes one image of
each page into a new temporary folder. The other file's pages go into a folder named
``against`` inside it, but only when that file is drawn, which is not the case for a lyrics
sheet or when the two files are byte for byte the same. The folder is kept and its path
printed (``page images: <folder>``, last, whatever the exit status) whenever it holds at
least one file; a folder that holds none is removed. With either option each file is
rendered once, and both share one LibreOffice profile.

Exit status, as the repository's other checks: 0 when the sheet passes (and, with
``--against``, is the same as the other file), 1 when it breaks a rule or differs, 2 when it
cannot be checked or compared. When only the render fails, the rule findings are printed
first, then the one-line render error, and the status is 2. Unlike the other commands,
``check`` does not raise ``CommandError`` (which ``sheets`` turns into status 1); it prints the same
``sheets check: <message>`` line itself and returns 2, also for an unexpected exception
(which adds its traceback). ``KeyboardInterrupt`` is not caught.
"""

import argparse
import contextlib
import sys
import tempfile
import traceback
from collections.abc import Callable
from pathlib import Path

from songsheets import compare, render
from songsheets.check import CheckError, Kind, Report, check_file
from songsheets.commands import Command
from songsheets.commands.drawings import Drawings
from songsheets.render.process import work_folder

_CANNOT_CHECK = 2
"""The exit status for a file that cannot be checked; 1 means rule breaks were found."""

PAGES_PREFIX = "songsheets-pages-"
"""The start of the name of the temporary folder ``--pages`` makes and keeps."""

AGAINST_FOLDER = "against"
"""The folder inside the ``--pages`` folder that holds the ``--against`` file's pages."""


def count_pages(
    docx: Path, engine: render.Engine = render.Engine.LIBREOFFICE, *, quiet_removal: bool = False
) -> int:
    """Render ``docx`` to a PDF in a new work folder with ``engine`` and return its page count.

    ``engine`` is LibreOffice or OnlyOffice. The folder is ``render``'s own work folder,
    which retries its removal while Windows still holds a file in it (``quiet_removal`` logs
    a folder that cannot be removed instead of warning). If it still cannot be removed after a
    page count was made, the count is returned: the folder left behind is not a reason to lose
    a good result. An error from the render itself comes out unchanged.

    Raises:
        render.RenderError: The program is missing, timed out or failed.
        OSError: The work folder could not be made, or the render or count failed on the disk.

    """
    pages: int | None = None
    try:
        with work_folder(quiet_removal=True) if quiet_removal else work_folder() as folder:
            if engine is render.Engine.ONLYOFFICE:
                pdf = render.onlyoffice_to_pdf(docx, folder)
            else:
                pdf = render.convert(docx, folder, "pdf")
            pages = render.page_count(pdf)
    except OSError:
        if pages is None:
            raise
    return pages


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the file to check and the options that compare it and write its pages."""
    parser.add_argument(
        "file",
        type=Path,
        metavar="<file.docx>",
        help="the chart or lyrics sheet to check; it is read, never changed",
    )
    parser.add_argument(
        "--against",
        type=Path,
        metavar="<other.docx>",
        help="also compare the sheet with this file: chords that moved more than 0.8 pt, "
        "chords added or removed, and lines that changed",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        dest="show_all",
        help="with --against, also list the chords that moved 0.8 pt or less",
    )
    parser.add_argument(
        "--pages",
        action="store_true",
        help="also write an image of each page into a new temporary folder and print its "
        "path; the other file's pages (--against) go in its 'against' folder, but only when "
        "that file is drawn, which a lyrics sheet is not, nor two files that are the same",
    )


def _cannot_check(message: str) -> int:
    """Print why the file cannot be checked, as ``sheets`` prints an error, and return 2."""
    print(f"sheets check: {message}", file=sys.stderr)
    return _CANNOT_CHECK


def _print_rules(path: Path, counter: Callable[[Path], int | None]) -> Report | None:
    """Print the kind assumed, the page count and every rule break, and return the report.

    Returns ``None`` after printing why, when the file cannot be checked.
    """
    try:
        report = check_file(path, count_pages=counter)
    except CheckError as error:
        _cannot_check(str(error))
        return None
    except ValueError as error:
        _cannot_check(f"{path}: the check could not run: {error}")
        return None
    except OSError as error:
        _cannot_check(f"{path}: could not read the file: {error}")
        return None
    except Exception as error:
        # Anything else is a fault in this program, not a rule break: show where, return 2.
        _cannot_check(f"{path}: the check failed: {type(error).__name__}: {error}")
        traceback.print_exc()
        return None
    for text in report.lines(path.name):
        print(text)
    return report


def _compared(
    path: Path, other: Path, kind: Kind, drawings: Drawings, pages_folder: Path | None
) -> compare.Comparison | None:
    """Return how ``path`` differs from ``other``, or ``None`` after printing why it cannot.

    A chart is drawn (once: the page count already drew ``path``); a lyrics sheet is not.
    With a ``pages_folder``, the other file's page images go into its ``against`` folder.
    """
    if kind.is_combined:
        _cannot_check(f"{path}: a combined file cannot be compared yet")
        return None

    def draw(docx: Path) -> tuple[render.Page, ...]:
        """Draw one file for the comparison; the other file's images go in ``against``."""
        images = pages_folder
        if images is not None and docx != path:
            images = images / AGAINST_FOLDER
            images.mkdir(exist_ok=True)
        return drawings.draw(docx, images_to=images).pages

    try:
        return compare.compare_files(other, path, chart=kind.is_chart, draw=draw)
    except compare.CompareError as error:
        _cannot_check(str(error))
    except (render.RenderError, OSError) as error:
        _cannot_check(f"{other}: the comparison needs the other file drawn: {error}")
    except Exception as error:
        # Anything else is a fault in this program, not a difference: show where, return None.
        _cannot_check(f"{other}: the comparison failed: {type(error).__name__}: {error}")
        traceback.print_exc()
    return None


def _finish_pages(folder: Path) -> None:
    """Print the page images folder if it holds a file; otherwise remove it, empty or not made.

    An empty ``against`` folder inside it is removed first, so it never keeps the folder.
    """
    with contextlib.suppress(OSError):
        (folder / AGAINST_FOLDER).rmdir()
    try:
        kept = any(path.is_file() for path in folder.rglob("*"))
    except OSError:
        kept = True  # what cannot be listed is not removed
    if kept:
        print(f"page images: {folder}")
    else:
        with contextlib.suppress(OSError):
            folder.rmdir()


def _run(args: argparse.Namespace) -> int:
    """Print the rule report, then the comparison and the page images folder when asked for.

    Returns 0 when the sheet passes and is the same as any ``--against`` file, 1 when it
    breaks a rule or differs, and 2 when it cannot be checked or compared.
    """
    path: Path = args.file
    other: Path | None = args.against
    if args.show_all and other is None:
        return _cannot_check("--all needs --against <other.docx>")
    pages_folder: Path | None = None
    if args.pages:
        try:
            pages_folder = Path(tempfile.mkdtemp(prefix=PAGES_PREFIX))
        except OSError as error:
            return _cannot_check(f"could not make a folder for the page images: {error}")
    drawings = Drawings()
    render_errors: list[Exception] = []

    def counter(docx: Path) -> int | None:
        """Count the pages; a render or temporary folder failure is kept, so the findings print."""
        try:
            if other is None and pages_folder is None:
                return count_pages(docx)
            return drawings.draw(docx, images_to=pages_folder).page_count
        except (render.RenderError, OSError) as error:
            render_errors.append(error)
            return None

    try:
        report = _print_rules(path, counter)
        if report is None:
            return _CANNOT_CHECK
        if render_errors:
            return _cannot_check(
                f"{path}: the page count needs a rendered file: {render_errors[0]}"
            )
        status = 1 if report.findings else 0
        if other is not None:
            comparison = _compared(path, other, report.kind, drawings, pages_folder)
            if comparison is None:
                return _CANNOT_CHECK
            print(f"{path.name} against {other.name}:")
            for text in comparison.lines(show_all=args.show_all):
                print(text)
            if not comparison.same:
                status = 1
        return status
    finally:
        drawings.close()
        if pages_folder is not None:
            _finish_pages(pages_folder)


COMMAND = Command(
    name="check",
    summary="report a chart's or lyrics sheet's breaks of the house format",
    description=(
        "Check a chart or lyrics sheet against the rules document and print its page count. "
        "The kind of sheet is taken from the file name, or for a plain - lyrics beside a "
        "PPT lyrics sheet, from its folder, and the first line says which kind "
        "was assumed. With --against, also say how the sheet differs from another file: the "
        "chords that moved more than 0.8 pt, the largest move, and the chords and lines only "
        "one of them has. With --pages, also write an image of each page into a new "
        "temporary folder. Exit status: 0 when nothing breaks a rule and the sheet is the "
        "same as the --against file; 1 when something breaks a rule or differs; 2 when the "
        "file cannot be checked or compared (the message on standard error says which file)."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
