"""Build an imported chart again and compare it with the chart it came from (the round trip).

Design: ``2026-12-21-sheets-import-design.md``, section 4. `sheets import` runs this for a
chart read from a Word file; `sheets catalog` will run it for every folder. The build is
written in a temporary folder, never beside the original.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from songsheets.commands.build import LEGEND, MAX_DIFFERENCES
from songsheets.compare import CompareError, Comparison, compare_files
from songsheets.compose import ComposeError, chart_keys, keyed_chart, numbers_chart
from songsheets.docx_io import DocxError, to_bytes
from songsheets.importers import Imported
from songsheets.render import Page, RenderError
from songsheets.render.process import work_folder

_LARGEST = "largest move: "
_NOTHING_MOVED = f"{_LARGEST}0.00 pt"


@dataclass(frozen=True)
class RoundTrip:
    """What the round trip found: the line that heads it and the lines under it."""

    heading: str
    lines: tuple[str, ...] = ()
    comparison: Comparison | None = None


def not_run(reason: str) -> RoundTrip:
    """Return the result of a round trip that was not run, with the reason."""
    return RoundTrip(f"round trip: not run: {reason}")


def _lines(comparison: Comparison) -> tuple[str, ...]:
    """Return the summary, the largest move, the legend when one is needed, and the detail.

    The largest move always comes second, so the cap never hides it; a comparison with no
    chord moved at all says ``0.00 pt``. The legend follows when a chord or line is in one
    file only. The detail is the rest of ``Comparison.notes()`` without its ``--all`` line,
    ``MAX_DIFFERENCES`` lines at most, then how many more there are.
    """
    notes = [line.strip() for line in comparison.notes()]
    largest = next((line for line in notes if line.startswith(_LARGEST)), _NOTHING_MOVED)
    detail = [
        line
        for line in notes
        if not line.startswith(_LARGEST) and not line.endswith("--all lists them")
    ]
    shown = detail[:MAX_DIFFERENCES]
    if len(detail) > len(shown):
        shown.append(f"and {len(detail) - len(shown)} more")
    one_sided = (
        comparison.added or comparison.removed or comparison.lines_added or comparison.lines_removed
    )
    return (comparison.summary(), largest, *((LEGEND,) if one_sided else ()), *shown)


def round_trip(
    imported: Imported, original: Path, *, draw: Callable[[Path], Sequence[Page]]
) -> RoundTrip:
    """Build ``imported`` again as the kind of chart it came from and compare with ``original``.

    The build is the reference and ``original`` the sheet, so every line number is the
    original's. A round trip that cannot run (the build is refused, the chart cannot be
    compared or drawn, the disk fails) is returned as not run, with the reason; nothing is
    raised for those.
    """
    song = imported.song
    try:
        if imported.numbers:
            built, what = numbers_chart(song), "a numbers chart"
        else:
            built, what = keyed_chart(song, chart_keys(song, None)), "a keyed chart"
    except ComposeError as error:
        return not_run(str(error))
    again = Path()
    try:
        with work_folder(quiet_removal=True) as folder:
            (folder / "build").mkdir()
            again = folder / "build" / f"{original.stem}.docx"
            again.write_bytes(to_bytes(built.document))
            comparison = compare_files(again, original, chart=True, draw=draw)
    except (CompareError, DocxError, RenderError) as error:
        reason = str(error).replace(str(again), "the rebuilt chart")
        return not_run(reason.replace(str(original), original.name))
    except OSError as error:
        return not_run(error.strerror or str(error))
    heading = f"round trip: built again as {what} and compared with {original.name}"
    return RoundTrip(heading, _lines(comparison), comparison)
