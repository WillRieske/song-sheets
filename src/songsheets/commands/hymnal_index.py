"""`sheets hymnal-index`: make a hymnal's index from listing pages saved from hymnary.org."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from songsheets import files, profile
from songsheets.commands import Command, CommandError
from songsheets.service.hymnal import HymnalError, check_code
from songsheets.service.hymnal_index import Hymn, index_path, parse_listing, write_text


def _save(target: Path, data: bytes, overwrite: bool) -> str:
    """Write ``data`` as ``target``; return what was done: ``new``, ``replaced``, ``same``.

    Raises:
        FileSafetyError: A lock, or an existing file that may not be replaced.
        OSError: The folder cannot be made or the file cannot be read.

    """
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        files.write_new(target, data)
        return "new"
    old = target.read_bytes()
    if old == data:
        return "same"
    if not overwrite:
        raise files.TargetExistsError(
            f"{target.name} already exists and differs; run again with --overwrite to "
            "replace it after a backup"
        )
    files.replace_with_backup(target, data, expected=old)
    return "replaced"


def run_index(
    code: str,
    pages: Sequence[Path],
    songs_root: Path,
    *,
    overwrite: bool,
    echo: Callable[[str], None],
    warn: Callable[[str], None],
) -> int:
    """Read the saved listing ``pages`` and write hymnal ``code``'s index; return the status.

    Hymns are joined across pages, a hymn already seen by number is dropped (with a warning,
    once for each number, when the later page gives it another first line), and the index is
    sorted by number. A page that is not UTF-8 text stops the run. ``code`` must be a short
    word (:func:`songsheets.service.hymnal.check_code`). An existing index is replaced only
    with ``overwrite``, after a backup; one already holding the same bytes is left alone.
    Every stop and error goes to ``warn``; nothing is raised.
    """
    try:
        code = check_code(code, "the hymnal code")
    except HymnalError as error:
        warn(str(error))
        return 1
    if not songs_root.is_dir():
        warn(f"the Songs folder {songs_root} is not a folder")
        return 1
    found: dict[int, tuple[Hymn, str]] = {}
    differing: set[int] = set()
    skipped = 0
    for page in pages:
        try:
            html = page.read_bytes().decode("utf-8-sig")
        except OSError as error:
            warn(f"cannot read {page.name}: {error}")
            return 1
        except UnicodeDecodeError:
            warn(
                f"{page.name} is not UTF-8 text, so nothing was written: save the page again "
                "from the browser as HTML only, or convert it to UTF-8"
            )
            return 1
        listing = parse_listing(html)
        skipped += listing.skipped
        for hymn in listing.hymns:
            number = int(hymn.number)
            earlier = found.setdefault(number, (hymn, page.name))
            if earlier[0].first_line != hymn.first_line and number not in differing:
                differing.add(number)
                warn(
                    f"hymn {number} has a different first line on {page.name} than on "
                    f"{earlier[1]}; the first is kept"
                )
    if not found:
        warn(
            "the pages hold no hymn rows, so nothing was written: were they saved from the listing?"
        )
        return 1
    hymns = [found[number][0] for number in sorted(found)]
    target = index_path(songs_root, code)
    try:
        done = _save(target, write_text(hymns).encode("utf-8"), overwrite)
    except (files.FileSafetyError, OSError) as error:
        warn(str(error))
        return 1
    count = f"{len(hymns)} hymns"
    left_out = f"; skipped {skipped} row(s) that are not hymn rows" if skipped else ""
    if done == "same":
        echo(f"{target.name} is the same; nothing was written ({count}{left_out})")
    else:
        echo(f"wrote {target.name}: {count}{left_out}")
    return 0


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add ``<code>``, ``--from <page>...`` and ``--overwrite`` to ``parser``."""
    parser.add_argument("code", help="the hymnal's code on hymnary.org, such as TWC")
    parser.add_argument(
        "--from",
        dest="pages",
        metavar="<page>",
        nargs="+",
        required=True,
        type=Path,
        help="listing pages saved from the browser (.html), in any order",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace an index that differs, after copying it into _backups",
    )


def _run(args: argparse.Namespace) -> int:
    """Run the command: the Songs folder comes from ``SONGSHEETS_SONGS``."""
    try:
        root = profile.songs_root()
    except ValueError as error:
        raise CommandError(str(error)) from error
    return run_index(
        args.code,
        args.pages,
        root,
        overwrite=args.overwrite,
        echo=print,
        warn=lambda text: print(text, file=sys.stderr),
    )


COMMAND = Command(
    name="hymnal-index",
    summary="make a hymnal's index of hymn numbers from pages saved from hymnary.org",
    description=(
        "Read listing pages you saved from hymnary.org in a browser "
        "(https://hymnary.org/hymnal/<code>, then each ?page=N) and write the hymnal's index, "
        "<Songs>/__About, Other/Hymnals/<code>.tsv, for `sheets service` to look a hymn's "
        "number up in. The code is a short word: a letter, then letters or digits, 12 at most, "
        "not 'none'. Pages must be UTF-8. This command never goes on line itself. An existing "
        "index is replaced only with --overwrite, after a backup."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
