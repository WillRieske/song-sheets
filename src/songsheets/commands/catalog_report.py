"""`sheets catalog --dry-run`: the report's entries, its Markdown, its cleaning and its file.

Design: ``2026-12-26-catalog-dry-run-design.md`` (sections 1, 5, 6 and 7). The command
collects one :class:`Entry` per song folder; :func:`render` turns the entries into the
report text, and :func:`write_report` puts it in a file outside the Songs folder. Nothing
here prints a song's words: a section label that is not on the house list is shown as a
count of words, and :func:`clean_labels` and :func:`clean_paths` take such text and
folder paths out of any message before it is printed.
"""

from __future__ import annotations

import contextlib
import enum
import os
import re
import tempfile
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from songsheets import files
from songsheets.commands import CommandError, why
from songsheets.commands.catalog_folder import Step
from songsheets.importers.labels import is_house_label

FIRST_LINE = "# ChordPro catalog report"
"""The first line of every report: how a later run knows a file is one it may replace."""

UNKNOWN_SECTION = "a section not on the house list"
"""What a label not on the house list is replaced by in a printed message."""

UNKNOWN_LABEL_ROW = "(a label not on the house list)"
"""The label tally's last row: folders holding a label that is not on the house list."""


class State(enum.Enum):
    """What the real run would do with a song folder."""

    READ = "read"
    HAS_SOURCE = "already has a song source"
    NOTHING = "nothing to import"
    UNREADABLE = "could not be read"
    UNLISTABLE = "could not be listed"


class VariantOutcome(enum.Enum):
    """What the dry run found for one variant (spec section 5)."""

    SAME = "same chords"
    DIFFERENT = "different chords"
    NO_COMMON = "no section in common"
    NO_CHORDS = "no chords"
    UNREADABLE = "could not be read"
    NOT_COMPARED = "not compared"


class SubfolderKind(enum.Enum):
    """What the real run would do with a subfolder (spec section 6)."""

    OWN_SONG = "a song folder of its own"
    VERSION = "version"
    VERSION_HAS_SOURCE = "version: already has its source"
    VERSION_UNREADABLE = "version: could not be read"
    NOT_READ = "not read"


@dataclass(frozen=True)
class FileRead:
    """One file as read: what the totals and tallies need, and its detail lines."""

    name: str
    step: Step
    kind: str
    key: str | None
    house_labels: tuple[str, ...] = ()
    unknown_labels: int = 0
    tokens: tuple[tuple[str, str], ...] = ()
    header_missing: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    key_change_lost: bool = False
    lines: tuple[str, ...] = ()


@dataclass(frozen=True)
class Variant:
    """One variant: its file name, the outcome, the line that says it, the arrangement file.

    ``arrangement`` is the ``.cho`` the real run would write, or ``None`` for none.
    """

    name: str
    outcome: VariantOutcome
    line: str
    arrangement: str | None = None


@dataclass(frozen=True)
class Subfolder:
    """One subfolder: what would be done, the line that says it, and the file read if any."""

    name: str
    kind: SubfolderKind
    line: str
    read: FileRead | None = None
    arrangement: str | None = None


@dataclass(frozen=True)
class Entry:
    """One song folder's part of the report."""

    folder: str
    state: State
    reason: str | None = None
    read: FileRead | None = None
    would_write: str | None = None
    not_chosen: tuple[str, ...] = ()
    variants: tuple[Variant, ...] = ()
    subfolders: tuple[Subfolder, ...] = ()
    listed: tuple[str, ...] = ()
    other_types: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True)
class Report:
    """The whole report: the day it was made and one entry per song folder, in walk order."""

    date: str
    entries: tuple[Entry, ...]


def is_house(label: str) -> bool:
    """Return whether ``label`` is a house label, a comparison's ``#<digits>`` ending aside."""
    return is_house_label(re.sub(r"#\d+$", "", label))


def shown_label(label: str, position: int) -> str:
    """Return ``label`` if it is a house label, else a line that counts its words.

    ``position`` is the section's place in the song, counted from 1.
    """
    if is_house(label):
        return label
    count = len(label.split())
    word = "word" if count == 1 else "words"
    return f"section {position}: a label not on the house list ({count} {word}, not printed)"


def clean_labels(text: str, labels: Iterable[str]) -> str:
    """Return ``text`` with every label that is not a house label replaced.

    The longest label is replaced first, so a label that holds another is replaced whole.
    """
    unknown = {label for label in labels if label and not is_house(label)}
    for label in sorted(unknown, key=len, reverse=True):
        text = text.replace(label, UNKNOWN_SECTION)
    return text


def _stand_in_for(stand_in: str) -> Callable[[re.Match[str]], str]:
    """Return a replacement that gives ``stand_in`` as it is, a backslash not read as an escape."""
    return lambda _match: stand_in


def clean_paths(text: str, places: Mapping[str, Path]) -> str:
    """Return ``text`` with each folder's path replaced by its stand-in.

    ``places`` maps a stand-in such as ``<Songs>`` to a folder. Both spellings of a path
    (backslashes and slashes) are replaced, letter case ignored, longest path first.
    """
    pairs = [
        (spelling, stand_in)
        for stand_in, folder in places.items()
        for spelling in (str(folder), folder.as_posix())
    ]
    for spelling, stand_in in sorted(pairs, key=lambda pair: len(pair[0]), reverse=True):
        text = re.sub(re.escape(spelling), _stand_in_for(stand_in), text, flags=re.IGNORECASE)
    return text


def _cell(text: str) -> str:
    """Return ``text`` safe inside a Markdown table cell."""
    return text.replace("|", "\\|")


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    """Return a Markdown table, or the line ``None.`` when there is no row."""
    if not rows:
        return ["None."]
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "|".join("---" for _ in header) + "|",
    ]
    lines.extend("| " + " | ".join(_cell(cell) for cell in row) + " |" for row in rows)
    return lines


def _variant_arrangements(entry: Entry) -> int:
    """Return how many arrangements the real run would write from ``entry``'s variants."""
    return sum(1 for variant in entry.variants if variant.arrangement is not None)


def _subfolder_arrangements(entry: Entry) -> int:
    """Return how many arrangements the real run would write from ``entry``'s subfolders."""
    return sum(1 for subfolder in entry.subfolders if subfolder.arrangement is not None)


def _arrangements(entry: Entry) -> int:
    """Return how many arrangements the real run would write for ``entry``."""
    return _variant_arrangements(entry) + _subfolder_arrangements(entry)


def _arrangement_count(count: int) -> str:
    """Return ``1 arrangement`` or ``N arrangements``."""
    return f"{count} arrangement" if count == 1 else f"{count} arrangements"


def _source_lines(entries: Sequence[Entry]) -> list[str]:
    """Return the Totals lines about song sources, from the first to the lyrics-sheet line."""
    states = Counter(entry.state for entry in entries)
    steps = Counter(
        entry.read.step
        for entry in entries
        if entry.would_write is not None and entry.read is not None
    )
    written = sum(1 for entry in entries if entry.would_write is not None)
    lines = [
        f"- Song folders: {len(entries)}",
        f"- Already have a song source: {states[State.HAS_SOURCE]}",
        f"- Song sources the real run would write: {written}",
    ]
    lines.extend(f"  - from a {step.value}: {steps[step]}" for step in Step)
    return lines


def _state_lines(entries: Sequence[Entry]) -> list[str]:
    """Return the Totals lines about folders that were not read, and lost key changes."""
    states = Counter(entry.state for entry in entries)
    lost = sum(1 for entry in entries if entry.read is not None and entry.read.key_change_lost)
    return [
        f"- Nothing to import: {states[State.NOTHING]}",
        f"- Could not be read, or holds no chords: {states[State.UNREADABLE]}",
        f"- Could not be listed: {states[State.UNLISTABLE]}",
        f"- Key change not in the source: {lost}",
    ]


def _arrangement_lines(entries: Sequence[Entry]) -> list[str]:
    """Return the Totals lines about arrangements, variants and subfolders."""
    from_variants = sum(_variant_arrangements(entry) for entry in entries)
    from_versions = sum(_subfolder_arrangements(entry) for entry in entries)
    outcomes = Counter(variant.outcome for entry in entries for variant in entry.variants)
    kinds = Counter(sub.kind for entry in entries for sub in entry.subfolders)
    return [
        f"- Arrangements the real run would write: {from_variants + from_versions} "
        f"({from_variants} from variants, {from_versions} from version subfolders)",
        f"- Variants with the same chords: {outcomes[VariantOutcome.SAME]}",
        f"- Variants that could not be read: {outcomes[VariantOutcome.UNREADABLE]}",
        f"- Subfolders: {sum(kinds.values())} "
        f"(own song folder: {kinds[SubfolderKind.OWN_SONG]}, "
        f"version: {kinds[SubfolderKind.VERSION]}, "
        f"version with a source: {kinds[SubfolderKind.VERSION_HAS_SOURCE]}, "
        f"version that could not be read: {kinds[SubfolderKind.VERSION_UNREADABLE]}, "
        f"not read: {kinds[SubfolderKind.NOT_READ]})",
    ]


def _totals(entries: Sequence[Entry]) -> list[str]:
    """Return the Totals section's lines."""
    return [*_source_lines(entries), *_state_lines(entries), *_arrangement_lines(entries)]


def _ranked(counts: Counter[tuple[str, ...]]) -> list[tuple[tuple[str, ...], int]]:
    """Return ``counts`` sorted by folders, most first, then by the columns, ignoring case."""
    return sorted(
        counts.items(), key=lambda item: (-item[1], *(part.casefold() for part in item[0]))
    )


def _type_rows(entries: Sequence[Entry]) -> list[list[str]]:
    """Return the Other file types rows: the type, its folders and its files."""
    types: dict[str, list[int]] = {}
    for entry in entries:
        for kind, count in entry.other_types:
            total = types.setdefault(kind, [0, 0])
            total[0] += 1
            total[1] += count
    return [
        [kind, str(total[0]), str(total[1])]
        for kind, total in sorted(types.items(), key=lambda item: (-item[1][0], item[0].casefold()))
    ]


def _tallies(entries: Sequence[Entry]) -> list[str]:
    """Return the Tallies section's lines."""
    labels: Counter[tuple[str, ...]] = Counter()
    tokens: Counter[tuple[str, ...]] = Counter()
    missing: Counter[tuple[str, ...]] = Counter()
    notes: Counter[tuple[str, ...]] = Counter()
    unknown_folders = 0
    for read in (entry.read for entry in entries if entry.read is not None):
        labels.update((label,) for label in set(read.house_labels))
        if read.unknown_labels > 0:
            unknown_folders += 1
        tokens.update(set(read.tokens))
        missing.update((name,) for name in set(read.header_missing))
        notes.update((note,) for note in {re.sub(r"\d+", "N", note) for note in read.notes})
    label_rows = [[label[0], str(count)] for label, count in _ranked(labels)]
    if unknown_folders:
        label_rows.append([UNKNOWN_LABEL_ROW, str(unknown_folders)])
    lines = ["### Section labels", "", *_table(["Label", "Folders"], label_rows), ""]
    lines += ["### Road map tokens", ""]
    lines += _table(
        ["Token", "How matched", "Folders"],
        [[*key, str(count)] for key, count in _ranked(tokens)],
    )
    lines += ["", "### Header details not found", ""]
    lines += _table(
        ["Detail", "Folders"], [[key[0], str(count)] for key, count in _ranked(missing)]
    )
    lines += ["", "### Importer notes", ""]
    lines += _table(["Note", "Folders"], [[key[0], str(count)] for key, count in _ranked(notes)])
    lines += ["", "### Other file types", ""]
    lines += _table(["Type", "Folders", "Files"], _type_rows(entries))
    return lines


def _folder_row(entry: Entry) -> list[str]:
    """Return one row of the Folders table."""
    read = entry.read
    count = _arrangements(entry)
    if entry.state is State.READ:
        last = entry.would_write or ""
        if count:
            last += f" and {_arrangement_count(count)}"
    else:
        last = entry.state.value
        if entry.reason:
            last += f": {entry.reason}"
        if count:
            last += f" ({_arrangement_count(count)})"
    return [
        entry.folder,
        read.name if read else "-",
        read.kind if read else "-",
        (read.key if read else None) or "-",
        last,
    ]


def _details(entry: Entry) -> list[str]:
    """Return one entry's lines of the Details section."""
    state = f"- state: {entry.state.value}"
    if entry.reason:
        state += f": {entry.reason}"
    lines = [f"### {entry.folder}", "", state]
    if entry.read is not None:
        lines.extend(f"- {line}" for line in entry.read.lines)
    if entry.would_write is not None:
        lines.append(f"- would write: {entry.would_write}")
    if entry.not_chosen:
        lines.append("- not chosen:")
        lines.extend(f"  - {line}" for line in entry.not_chosen)
    if entry.variants:
        lines.append("- variants:")
        lines.extend(f"  - {variant.line}" for variant in entry.variants)
    if entry.subfolders:
        lines.append("- subfolders:")
        for subfolder in entry.subfolders:
            lines.append(f"  - {subfolder.line}")
            if subfolder.read is not None:
                lines.extend(f"    - {line}" for line in subfolder.read.lines)
    if entry.listed:
        lines.append("- also in the folder:")
        lines.extend(f"  - {line}" for line in entry.listed)
    if entry.other_types:
        shown = ", ".join(f"{count} {kind}" for kind, count in entry.other_types)
        lines.append(f"- other files: {shown}")
    return lines


def render(report: Report) -> str:
    """Return the report as Markdown, ending with one newline (spec section 7)."""
    entries = report.entries
    lines = [
        FIRST_LINE,
        "",
        f"Dry run of {report.date}. Nothing was written in the Songs folder.",
        "",
        "## Totals",
        "",
        *_totals(entries),
        "",
        "## Tallies",
        "",
        *_tallies(entries),
        "",
        "## Folders",
        "",
        *_table(
            ["Folder", "File read", "Kind", "Key", "The real run would write"],
            [_folder_row(entry) for entry in entries],
        ),
        "",
        "## Details",
    ]
    for entry in entries:
        lines.extend(["", *_details(entry)])
    return "\n".join(lines) + "\n"


def is_catalog_report(path: Path) -> bool:
    """Return whether ``path`` is a file whose first line is the report's first line."""
    try:
        with path.open("rb") as handle:
            head = handle.read(200)
    except OSError:
        return False
    head = head.removeprefix(b"\xef\xbb\xbf")
    first = head.split(b"\n", 1)[0].removesuffix(b"\r")
    return first == FIRST_LINE.encode()


def _not_a_report(path: Path) -> CommandError:
    """Return the error for an existing file that is not a catalog report."""
    return CommandError(
        f"--report {path.name}: exists and is not a catalog report; nothing was written"
    )


def check_report_path(path: Path, songs_root: Path) -> Path:
    """Return ``path`` resolved, or raise ``CommandError`` if a report may not go there.

    A report may not go in the Songs folder, in a folder that is not there, over a folder,
    or over a file that is not a catalog report.
    """
    resolved = path.resolve()
    root = songs_root.resolve()
    inside = Path(os.path.normcase(str(resolved))).is_relative_to(Path(os.path.normcase(str(root))))
    if inside:
        raise CommandError(
            f"--report {path.name}: a dry run writes nothing in the Songs folder; "
            "name a report file outside it"
        )
    if not resolved.parent.is_dir():
        raise CommandError(f"--report {path.name}: the folder does not exist")
    if resolved.is_dir():
        raise CommandError(f"--report {path.name}: is a folder")
    if resolved.exists() and not is_catalog_report(resolved):
        raise _not_a_report(path)
    return resolved


def _replace_report(target: Path, data: bytes) -> None:
    """Replace the existing report ``target`` with ``data`` through a temporary file."""
    descriptor, name = tempfile.mkstemp(
        prefix=files.TEMP_PREFIX, suffix=files.TEMP_SUFFIX, dir=target.parent
    )
    temp = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        temp.replace(target)
    except BaseException:
        with contextlib.suppress(OSError):
            temp.unlink()
        raise


def write_report(target: Path, text: str) -> None:
    """Write ``text`` to ``target``: a new file, or a catalog report replaced whole.

    No backup is taken: a report is made again by every run. ``target`` must be the path
    :func:`check_report_path` returned.

    Raises:
        CommandError: ``target`` exists and is not a catalog report, or could not be written.

    """
    data = text.encode("utf-8")
    try:
        if not target.exists():
            files.write_new(target, data)
            return
        if not is_catalog_report(target):
            raise _not_a_report(target)
        files.ensure_unlocked([target])
        _replace_report(target, data)
    except files.FileSafetyError as error:
        raise CommandError(f"--report {target.name}: could not be written: {error}") from error
    except OSError as error:
        raise CommandError(f"--report {target.name}: could not be written: {why(error)}") from error
