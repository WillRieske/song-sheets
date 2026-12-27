"""`sheets catalog --dry-run`: what is in a song folder and which file the import reads.

Design: ``2026-12-26-catalog-dry-run-design.md`` (sections 3 and 4). ``survey`` sorts the
files directly in one folder into kinds, newest first, and reads names only. ``candidates``
orders the files the conversion could read, in the steps of spec section 4.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from pathlib import Path

from songsheets import files
from songsheets.check import CheckError, Sheet, kind_from_path
from songsheets.commands.sheet_names import newest_first_key
from songsheets.importers.names import ChartName, passed_over, read_chart_name, variant_note

_WORD_TYPES = (".docx", ".doc")
_LYRICS_SHEETS = (Sheet.SLIDE_LYRICS, Sheet.CONGREGATION_LYRICS)
_NO_TYPE = "(no type)"


class Step(enum.Enum):
    """Why a file is the one read (spec section 4), in the order tried."""

    NUMBERS = "numbers chart"
    KEYED = "keyed chart"
    TEXT = "text file"
    NOTED = "chart with a variant note"
    PASSED_OVER = "large print or partial chart"
    LYRICS = "lyrics sheet"


@dataclass(frozen=True)
class Chart:
    """A chart by name: its path, what its name says, and why it is not a first choice."""

    path: Path
    name: ChartName
    variant_note: str | None
    passed_over: str | None

    @property
    def numbers(self) -> bool:
        """Whether the name says it is a numbers chart."""
        return self.name.numbers


@dataclass(frozen=True)
class Survey:
    """What is directly in one folder, by kind; each tuple newest first (spec section 3)."""

    folder: Path
    source: Path | None
    other_sources: tuple[Path, ...]
    charts: tuple[Chart, ...]
    lyrics_sheets: tuple[tuple[Path, Sheet], ...]
    text_files: tuple[Path, ...]
    unrecognized: tuple[Path, ...]
    lock_files: tuple[Path, ...]
    other_types: tuple[tuple[str, int], ...]
    subfolders: tuple[Path, ...]


@dataclass(frozen=True)
class Candidate:
    """A file the conversion could read, the step that offers it, and its chart if it is one."""

    path: Path
    step: Step
    chart: Chart | None = None


def _lyrics_sheet_of(path: Path) -> Sheet | None:
    """Return the lyrics sheet kind of a ``.docx`` path, or ``None`` when it is not one."""
    try:
        sheet = kind_from_path(path)[0].sheet
    except CheckError:
        return None
    return sheet if sheet in _LYRICS_SHEETS else None


def survey(folder: Path, song_name: str) -> Survey:
    """Sort the files directly in ``folder`` into kinds, each kind newest first.

    Only names are read, plus the saved time of every file but a lock file.

    Raises:
        OSError: The folder cannot be listed, or a file's saved time cannot be read.

    """
    subfolders: list[Path] = []
    lock_files: list[Path] = []
    source: Path | None = None
    other_sources: list[Path] = []
    charts: list[Chart] = []
    lyrics_sheets: list[tuple[Path, Sheet]] = []
    text_files: list[Path] = []
    unrecognized: list[Path] = []
    counts: dict[str, int] = {}
    for path in folder.iterdir():
        name = path.name
        suffix = path.suffix.lower()
        if path.is_dir():
            subfolders.append(path)
        elif name.startswith((files.WORD_LOCK_PREFIX, files.LOCK_PREFIX)):
            lock_files.append(path)
        elif suffix == ".cho":
            if name.casefold() == f"{folder.name}.cho".casefold():
                source = path
            else:
                other_sources.append(path)
        elif (
            suffix in _WORD_TYPES
            and (said := read_chart_name(name)) is not None
            and path.stem.casefold() != song_name.casefold()
        ):
            charts.append(
                Chart(path, said, variant_note(name, song_name), passed_over(name, song_name))
            )
        elif suffix == ".docx" and (sheet := _lyrics_sheet_of(path)) is not None:
            lyrics_sheets.append((path, sheet))
        elif suffix == ".txt":
            text_files.append(path)
        elif suffix in _WORD_TYPES:
            unrecognized.append(path)
        else:
            kind = suffix or _NO_TYPE
            counts[kind] = counts.get(kind, 0) + 1
    return Survey(
        folder=folder,
        source=source,
        other_sources=tuple(sorted(other_sources, key=newest_first_key, reverse=True)),
        charts=tuple(sorted(charts, key=lambda chart: newest_first_key(chart.path), reverse=True)),
        lyrics_sheets=tuple(
            sorted(lyrics_sheets, key=lambda item: newest_first_key(item[0]), reverse=True)
        ),
        text_files=tuple(sorted(text_files, key=newest_first_key, reverse=True)),
        unrecognized=tuple(sorted(unrecognized, key=newest_first_key, reverse=True)),
        lock_files=tuple(sorted(lock_files, key=lambda path: path.name)),
        other_types=tuple(sorted(counts.items(), key=lambda item: (-item[1], item[0]))),
        subfolders=tuple(sorted(subfolders, key=lambda path: path.name.casefold())),
    )


def step_of(chart: Chart) -> Step:
    """Return the step that offers ``chart``: passed over, noted, numbers or keyed."""
    if chart.passed_over:
        return Step.PASSED_OVER
    if chart.variant_note:
        return Step.NOTED
    return Step.NUMBERS if chart.numbers else Step.KEYED


def candidates(found: Survey) -> tuple[Candidate, ...]:
    """Return the files the conversion could read, in the order of its steps.

    Within a step the survey's order (newest first) is kept; the noted and passed-over
    charts list numbers charts first. At most one lyrics sheet comes last: the first slide
    lyrics sheet, else the first congregation lyrics sheet.
    """
    steps = [(chart, step_of(chart)) for chart in found.charts]

    def group(step: Step) -> list[Candidate]:
        return [Candidate(chart.path, step, chart) for chart, said in steps if said is step]

    def numbers_first(step: Step) -> list[Candidate]:
        offered = [chart for chart, said in steps if said is step]
        ordered = [c for c in offered if c.numbers] + [c for c in offered if not c.numbers]
        return [Candidate(c.path, step, c) for c in ordered]

    result = [
        *group(Step.NUMBERS),
        *group(Step.KEYED),
        *(Candidate(path, Step.TEXT) for path in found.text_files),
        *numbers_first(Step.NOTED),
        *numbers_first(Step.PASSED_OVER),
    ]
    for wanted in _LYRICS_SHEETS:
        first = next((path for path, sheet in found.lyrics_sheets if sheet is wanted), None)
        if first is not None:
            result.append(Candidate(first, Step.LYRICS))
            break
    return tuple(result)
