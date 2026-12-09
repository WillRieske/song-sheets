"""`sheets check <file.docx>`: report a sheet's breaks of the house format and its page count.

Spec section 4.3 and rules document section 6. The kind of sheet is taken from the file name,
and the first line printed says which kind was assumed. To count its pages the file is
rendered in LibreOffice into a new work folder (``render``'s), which is removed afterward;
nothing is written beside the file. A failure to make or use that folder (``OSError``) is
handled as a render failure. ``--against``, ``--all`` and ``--pages`` come in a later plan.

Exit status, as the repository's other checks: 0 when the sheet passes, 1 when it breaks a
rule, 2 when it cannot be checked. When only the render fails, the rule findings are printed
first, then the one-line render error, and the status is 2. Unlike the other commands,
``check`` does not raise ``CommandError`` (which ``sheets`` turns into status 1); it prints the same
``sheets check: <message>`` line itself and returns 2, also for an unexpected exception
(which adds its traceback). ``KeyboardInterrupt`` is not caught.
"""

import argparse
import sys
import traceback
from pathlib import Path

from songsheets import render
from songsheets.check import CheckError, check_file
from songsheets.commands import Command
from songsheets.render.process import work_folder

_CANNOT_CHECK = 2
"""The exit status for a file that cannot be checked; 1 means rule breaks were found."""


def count_pages(docx: Path) -> int:
    """Render ``docx`` to a PDF in a new work folder and return the PDF's page count.

    The folder is ``render``'s own work folder, which retries its removal while Windows still
    holds a file in it. If it still cannot be removed after a page count was made, the count
    is returned: the folder left behind is not a reason to lose a good result. An error from
    the render itself comes out unchanged.

    Raises:
        render.RenderError: LibreOffice or Ghostscript is missing, timed out or failed.
        OSError: The work folder could not be made, or the render or count failed on the disk.

    """
    pages: int | None = None
    try:
        with work_folder() as folder:
            pdf = render.convert(docx, folder, "pdf")
            pages = render.page_count(pdf)
    except OSError:
        if pages is None:
            raise
    return pages


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the file to check."""
    parser.add_argument(
        "file",
        type=Path,
        metavar="<file.docx>",
        help="the chart or lyrics sheet to check; it is read, never changed",
    )


def _cannot_check(message: str) -> int:
    """Print why the file cannot be checked, as ``sheets`` prints an error, and return 2."""
    print(f"sheets check: {message}", file=sys.stderr)
    return _CANNOT_CHECK


def _run(args: argparse.Namespace) -> int:
    """Print the kind assumed, the page count and every rule break.

    Returns 0 when the sheet passes, 1 when it breaks a rule, and 2 when it cannot be checked.
    """
    path: Path = args.file
    render_errors: list[Exception] = []

    def counter(docx: Path) -> int | None:
        """Count the pages; a render or temporary folder failure is kept, so the findings print."""
        try:
            return count_pages(docx)
        except (render.RenderError, OSError) as error:
            render_errors.append(error)
            return None

    try:
        report = check_file(path, count_pages=counter)
    except CheckError as error:
        return _cannot_check(str(error))
    except ValueError as error:
        return _cannot_check(f"{path}: the check could not run: {error}")
    except OSError as error:
        return _cannot_check(f"{path}: could not read the file: {error}")
    except Exception as error:
        # Anything else is a fault in this program, not a rule break: show where, return 2.
        message = f"{path}: the check failed: {type(error).__name__}: {error}"
        status = _cannot_check(message)
        traceback.print_exc()
        return status
    for text in report.lines(path.name):
        print(text)
    if render_errors:
        return _cannot_check(f"{path}: the page count needs a rendered file: {render_errors[0]}")
    return 1 if report.findings else 0


COMMAND = Command(
    name="check",
    summary="report a chart's or lyrics sheet's breaks of the house format",
    description=(
        "Check a chart or lyrics sheet against the rules document and print its page count. "
        "The kind of sheet is taken from the file name, and the first line says which kind "
        "was assumed. Exit status: 0 when nothing breaks a rule; 1 when something does; 2 "
        "when the file cannot be checked (the message on standard error says which file)."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
