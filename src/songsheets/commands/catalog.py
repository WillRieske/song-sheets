"""`sheets catalog --dry-run`: walk the Songs folder, read each song folder, fill the entries.

Design: ``2026-12-26-catalog-dry-run-design.md`` (sections 3 to 6). For every song folder the
dry run does what the real catalog run would do: it picks the file the import reads, reads it
as ``sheets import`` does (from a copy in a work folder, so the user's file is never opened
for writing), compares the folder's other charts with it, and looks into the version
subfolders. It writes nothing in the Songs folder. Nothing it records holds a song's words or
a path that names the user: a section label that is not on the house list and the Songs,
temporary and home folders are replaced before any text goes into an entry.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import functools
import shutil
import sys
import tempfile
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from songsheets import files, profile
from songsheets.chordpro import ChordProError, LineKind, Section, Song, read_file
from songsheets.commands import Command, CommandError, why
from songsheets.commands.catalog_chords import (
    Outcome,
    arrangement_note,
    compare,
    folded,
    unique_name,
)
from songsheets.commands.catalog_folder import (
    Candidate,
    Chart,
    Step,
    Survey,
    candidates,
    step_of,
    survey,
)
from songsheets.commands.catalog_report import (
    Entry,
    FileRead,
    Report,
    State,
    Subfolder,
    SubfolderKind,
    Variant,
    VariantOutcome,
    check_report_path,
    clean_labels,
    clean_paths,
    is_house,
    render,
    shown_label,
    write_report,
)
from songsheets.commands.drawings import Drawings
from songsheets.commands.import_song import reference_key, sheet_hint
from songsheets.commands.round_trip import not_run, round_trip
from songsheets.compose import ComposeError
from songsheets.compose.roadmap import Resolver, Token, parse_roadmap
from songsheets.compose.sections import sections
from songsheets.importers import (
    Imported,
    ImportOptions,
    SongImportError,
    SourceKind,
    import_file,
)
from songsheets.importers.names import is_large_print
from songsheets.profile import MASHUP_PREFIX, NEVER_READ_FOLDERS
from songsheets.render import LibreOfficeProfile, Page, RenderError, convert, libreoffice_profile
from songsheets.render.process import work_folder
from songsheets.service.songs import song_folders, source_files

_LYRICS_KINDS = (SourceKind.SLIDE_SHEET, SourceKind.CONGREGATION_SHEET)
_HEADER = (
    ("composer", "composer"),
    ("copyright", "copyright"),
    ("ccli", "CCLI song number"),
    ("tempo", "tempo"),
    ("time", "time"),
    ("roadmap", "road map"),
)
_VARIANT_ORDER = (Step.NUMBERS, Step.KEYED, Step.NOTED, Step.PASSED_OVER)
_LOCK_PREFIXES = (files.WORD_LOCK_PREFIX, files.LOCK_PREFIX)
_LARGE_PRINT_REASON = "a large print chart is laid out at 14 pt, which is not built yet"
_COMPARED = {
    Outcome.SAME: VariantOutcome.SAME,
    Outcome.NO_CHORDS: VariantOutcome.NO_CHORDS,
    Outcome.DIFFERENT: VariantOutcome.DIFFERENT,
    Outcome.NO_COMMON: VariantOutcome.NO_COMMON,
}


class _Unreadable(Exception):
    """A file that cannot be read; the text is the reason."""


@dataclass(frozen=True)
class _Got:
    """One file read: what it holds for the report, what the importer gave, the options used."""

    read: FileRead
    imported: Imported
    options: ImportOptions


def _count_chords(song: Song) -> int:
    """Count the song's chords: lead-ins and chord-only lines included, no annotations or bars."""
    count = 0
    for item in song.body:
        for line in item.lines if isinstance(item, Section) else (item,):
            if line.kind is LineKind.LYRIC:
                count += sum(not mark.annotation for mark in line.chords)
                count += int(line.lead_in is not None and not line.lead_in.annotation)
            elif line.kind is LineKind.CHORDS_ONLY:
                count += sum(token != "|" and not token.startswith("*") for token in line.tokens)
    return count


def _key_line(imported: Imported, key_chart: tuple[str, str] | None) -> str:
    """Return the ``key:`` line: the source's key and where it came from."""
    key = imported.song.key
    if key is None:
        return "key: none (words only)"
    if not imported.numbers:
        return f"key: {imported.key_origin}"
    if key_chart is None:
        return f"key: {key} (the folder has no plain keyed chart)"
    written, name = key_chart
    where = f"{name} (the folder's newest plain keyed chart)"
    if written != key:
        return f"key: {key}, from {written}, the key of {where}"
    return f"key: {key}, from {where}"


def _is_mashup(name: str) -> bool:
    """Return whether a folder name starts with the mashup prefix, as the Songs folder reads it."""
    return folded(name).startswith(folded(MASHUP_PREFIX))


def _header_missing(song: Song) -> tuple[str, ...]:
    """Return the names of the header details the song does not have."""
    return tuple(name for attribute, name in _HEADER if getattr(song, attribute) is None)


def _header_line(song: Song) -> str:
    """Return the ``header:`` line: the details found and the details not found."""
    missing = _header_missing(song)
    found = [name for _, name in _HEADER if name not in missing]
    return f"header: found {', '.join(found) or 'none'}; not found {', '.join(missing) or 'none'}"


def _sections_line(song: Song) -> str:
    """Return the ``sections:`` line with the section and chord counts."""
    chords = _count_chords(song)
    count = sum(isinstance(item, Section) for item in song.body)
    return f"sections: {count}; " + (f"chords: {chords}" if chords else "no chords")


def _labels_line(labels: Sequence[str]) -> str:
    """Return the ``labels:`` line: each label as printed, or ``none``."""
    shown = [shown_label(label, position) for position, label in enumerate(labels, start=1)]
    return f"labels: {', '.join(shown)}" if shown else "labels: none"


def _roadmap_line(tokens: Sequence[tuple[Token, str]]) -> str:
    """Return the ``road map:`` line: each token and how it was matched, or ``none``."""
    if not tokens:
        return "road map: none"
    return "road map: " + "; ".join(f"{token.text} = {how}" for token, how in tokens)


def _notes_lines(notes: Sequence[str]) -> list[str]:
    """Return the ``notes:`` lines."""
    if not notes:
        return ["notes: none"]
    return ["notes:", *(f"note: {note}" for note in notes)]


def _left_behind_lines(imported: Imported) -> list[str]:
    """Return the ``left behind:`` line, or no line when nothing was left behind."""
    left = [
        f"{name} {count}"
        for name, count in imported.left_behind.items()
        if count and name != "tabs"
    ]
    return [f"left behind: {', '.join(left)}"] if left else []


def _read_line(candidate: Candidate, imported: Imported) -> str:
    """Return the ``read:`` line for the file read."""
    details = [imported.kind.value]
    if imported.numbers:
        details.append("in numbers")
    if candidate.path.suffix.lower() == ".doc":
        details.append("converted from .doc")
    return (
        f"read: {candidate.path.name} ({', '.join(details)}); chosen as the {candidate.step.value}"
    )


def _passed_over_lines(candidate: Candidate, song_name: str) -> list[str]:
    """Return the line that says what kind of chart a passed-over source is."""
    if candidate.step is not Step.PASSED_OVER:
        return []
    if is_large_print(candidate.path.name, song_name):
        return ["the source is from a large print chart (its line cuts)"]
    return ["the source is from a partial chart (sections missing)"]


def _key_change_lost(imported: Imported, found: Survey) -> str | None:
    """Return the name of the chart whose key change the numbers chart read lacks, else None."""
    if not imported.numbers or any(section.key for section in sections(imported.song)):
        return None
    for chart in found.charts:
        if len(chart.name.keys) >= 2 and chart.name.capo is None:
            return chart.path.name
    return None


def _why_not_chosen(candidate: Candidate, read_step: Step) -> str:
    """Return why ``candidate`` was not the file read (spec section 4)."""
    step, chart = candidate.step, candidate.chart
    if step is Step.PASSED_OVER:
        return (chart.passed_over if chart else None) or "a large print or partial chart"
    if step is Step.NOTED:
        return f"has the variant note {chart.variant_note if chart else ''}"
    if step is Step.KEYED and read_step is Step.NUMBERS:
        return "a keyed chart; the numbers chart is read first"
    if step is read_step:
        return f"an older {step.value}"
    if step is Step.TEXT and read_step is not Step.LYRICS:
        return "a text file; a chart is read first"
    if step is Step.LYRICS:
        return "a lyrics sheet; a file with chords is read first"
    return f"a {step.value}; the {read_step.value} is read first"


def _need_chords(candidate: Candidate, imported: Imported) -> None:
    """Refuse a chart by name whose import holds no chord.

    Raises:
        _Unreadable: the chart holds no chords.

    """
    if candidate.chart is not None and _count_chords(imported.song) == 0:
        raise _Unreadable(f"holds no chords (read as a {imported.kind.value})")


def _folders_inside(count: int) -> str:
    """Return ``; N folders inside, not read``."""
    return f"; {count} folders inside, not read"


def _no_chart_line(name: str, inner: Survey) -> str:
    """Return the line for a subfolder that holds no chart, with its files counted by type."""
    counts = Counter(dict(inner.other_types))
    others = (
        *(path for path, _ in inner.lyrics_sheets),
        *inner.text_files,
        *inner.unrecognized,
        *inner.other_sources,
    )
    counts.update(path.suffix.lower() for path in others)
    line = f"{name}: not read: holds no chart"
    if counts:
        ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        line += " (" + ", ".join(f"{count} {kind}" for kind, count in ranked) + ")"
    if inner.subfolders:
        line += _folders_inside(len(inner.subfolders))
    return line


def _arrangement_of(path: Path) -> str:
    """Return `` (arrangement: <name>)`` for a ``.cho``, or why it cannot be said."""
    try:
        arrangement = read_file(path).arrangement
    except (ChordProError, OSError):
        return " (could not be read)"
    return f" (arrangement: {arrangement})" if arrangement is not None else ""


def _file_read_of(
    candidate: Candidate,
    imported: Imported,
    labels: Sequence[str],
    tokens: Sequence[tuple[Token, str]],
    notes: tuple[str, ...],
    lost: str | None,
    lines: Sequence[str],
) -> FileRead:
    """Return the ``FileRead`` of a file: its tallies and the lines already worded."""
    song = imported.song
    return FileRead(
        name=candidate.path.name,
        step=candidate.step,
        kind=imported.kind.value,
        key=song.key,
        house_labels=tuple(label for label in labels if is_house(label)),
        unknown_labels=sum(not is_house(label) for label in labels),
        tokens=tuple((token.base, how) for token, how in tokens),
        header_missing=_header_missing(song),
        notes=notes,
        key_change_lost=lost is not None,
        lines=tuple(lines),
    )


def _nothing_reason(found: Survey) -> str:
    """Return what a folder with nothing to read holds."""
    has_files = bool(
        found.other_sources
        or found.lyrics_sheets
        or found.text_files
        or found.unrecognized
        or found.lock_files
        or found.other_types
    )
    return "no chart, text chart or lyrics sheet" if has_files else "the folder is empty"


@dataclass(frozen=True)
class _Walk:
    """How a walk over the candidates ended.

    ``got`` is the file read; or ``error`` says why the candidate at ``index`` could not be
    read; or both are ``None`` when no candidate was left. ``failed`` holds the text files
    passed by on the way, each as ``<name>: <reason>``.
    """

    index: int
    got: _Got | None
    error: str | None
    failed: tuple[str, ...]


class _Run:
    """One dry run: its settings, the places to hide, and one method per step of the spec."""

    def __init__(
        self,
        songs_root: Path,
        *,
        license_number: str,
        draw: Callable[[Path], Sequence[Page]],
        to_docx: Callable[[Path, Path], Path],
    ) -> None:
        """Keep the settings and work out the folder paths that must never be printed."""
        self._songs_root = songs_root
        self._license_number = license_number
        self._draw = draw
        self._to_docx = to_docx
        places = {
            "<Songs>": songs_root,
            "<temp>": Path(tempfile.gettempdir()),
            "<home>": Path.home(),
        }
        self._places = [places]
        resolved: dict[str, Path] = {}
        for stand_in, folder in places.items():
            with contextlib.suppress(OSError):
                resolved[stand_in] = folder.resolve()
        if resolved != places:
            self._places.append(resolved)

    def paths(self, text: str) -> str:
        """Return ``text`` with the Songs, temporary and home folders replaced."""
        for places in self._places:
            text = clean_paths(text, places)
        return text

    def _build_text(self, text: str, labels: Sequence[str]) -> str:
        """Return text from the build with its labels and folder paths replaced."""
        return self.paths(clean_labels(text, labels))

    def report(self, today: datetime.date, progress: Callable[[str], None]) -> str:
        """Return the report for every song folder under the Songs folder.

        Raises:
            CommandError: the walk itself fails because a folder cannot be listed.

        """
        try:
            folders = list(song_folders(self._songs_root))
        except OSError as error:
            where = self.paths(str(error.filename or self._songs_root))
            raise CommandError(f"{where}: could not be listed: {self.paths(why(error))}") from error
        entries: list[Entry] = []
        for number, folder in enumerate(folders, start=1):
            relative = folder.relative_to(self._songs_root).as_posix()
            progress(f"[{number}/{len(folders)}] {relative}")
            entries.append(self.entry(folder, relative))
        return render(Report(today.isoformat(), tuple(entries)))

    def entry(self, folder: Path, relative: str) -> Entry:
        """Return one song folder's entry; one bad folder never ends the run."""
        try:
            with contextlib.ExitStack() as stack:
                return self._entry(folder, relative, stack)
        except CommandError:
            raise
        except OSError as error:
            return Entry(relative, State.UNLISTABLE, reason=self.paths(why(error)))
        except Exception as error:
            reason = f"internal error: {type(error).__name__} (message not printed)"
            return Entry(relative, State.UNREADABLE, reason=reason)

    def _entry(self, folder: Path, relative: str, stack: contextlib.ExitStack) -> Entry:
        """Survey ``folder`` and return its entry."""
        found = survey(folder, folder.name)
        subfolders = self._subfolders(folder, found, stack)
        if found.source is not None:
            charts = [f"chart, not read: {chart.path.name}" for chart in found.charts]
            return Entry(
                relative,
                State.HAS_SOURCE,
                reason=f"{found.source.name}: left alone",
                subfolders=subfolders,
                listed=(*charts, *self._listed(found, frozenset())),
                other_types=found.other_types,
            )
        return self._read_entry(folder, relative, found, subfolders, stack)

    def _walk(
        self,
        offered: Sequence[Candidate],
        folder: Path,
        song_name: str,
        stack: contextlib.ExitStack,
        found: Survey,
    ) -> _Walk:
        """Read the candidates in order until one is read or a chart cannot be read."""
        failed: list[str] = []
        for index, candidate in enumerate(offered):
            try:
                got = self._file_read(candidate, folder, song_name, stack, found)
                _need_chords(candidate, got.imported)
            except _Unreadable as error:
                if candidate.step is Step.TEXT:
                    failed.append(f"{candidate.path.name}: {error}")
                    continue
                return _Walk(index, None, str(error), tuple(failed))
            return _Walk(index, got, None, tuple(failed))
        return _Walk(len(offered), None, None, tuple(failed))

    def _read_entry(
        self,
        folder: Path,
        relative: str,
        found: Survey,
        subfolders: tuple[Subfolder, ...],
        stack: contextlib.ExitStack,
    ) -> Entry:
        """Walk the candidates until one is read, and return the entry for what happened."""
        offered = candidates(found)
        make = functools.partial(
            Entry,
            relative,
            subfolders=subfolders,
            listed=tuple(self._listed(found, frozenset(c.path for c in offered))),
            other_types=found.other_types,
        )
        walk = self._walk(offered, folder, folder.name, stack, found)
        after = offered[walk.index + 1 :]
        if walk.got is None and walk.error is None:
            return make(State.NOTHING, reason=_nothing_reason(found), not_chosen=walk.failed)
        if walk.got is None:
            name = offered[walk.index].path.name
            later = tuple(f"{c.path.name}: not read, since {name} could not be read" for c in after)
            reason = f"{name}: {walk.error}"
            return make(State.UNREADABLE, reason=reason, not_chosen=(*walk.failed, *later))
        read_step = offered[walk.index].step
        not_chosen = tuple(f"{c.path.name}: {_why_not_chosen(c, read_step)}" for c in after)
        return make(
            State.READ,
            read=walk.got.read,
            would_write=f"{folder.name}.cho",
            not_chosen=(*walk.failed, *not_chosen),
            variants=self._variants(
                folder, found, offered[walk.index], walk.got, subfolders, stack
            ),
        )

    def _listed(self, found: Survey, considered: frozenset[Path]) -> list[str]:
        """Return the ``also in the folder`` lines for files the walk did not offer."""
        lines = [f"other .cho: {path.name}{_arrangement_of(path)}" for path in found.other_sources]
        lines += [
            f"lyrics sheet, not read: {path.name} ({sheet.value})"
            for path, sheet in found.lyrics_sheets
            if path not in considered
        ]
        lines += [
            f"text file, not read: {path.name}"
            for path in found.text_files
            if path not in considered
        ]
        lines += [
            f"Word file with a name the catalog does not recognize, not read: {path.name}"
            for path in found.unrecognized
        ]
        lines += [f"lock file, not opened: {path.name}" for path in found.lock_files]
        return lines

    def _read(
        self, path: Path, options: ImportOptions, stack: contextlib.ExitStack
    ) -> tuple[Imported, Path]:
        """Import a copy of ``path`` made in a work folder; return the import and the copy.

        Raises:
            _Unreadable: the file cannot be copied, converted from ``.doc`` or imported.

        """
        try:
            work = stack.enter_context(work_folder(quiet_removal=True))
            copy = work / path.name
            shutil.copyfile(path, copy)
        except OSError as error:
            raise _Unreadable(self.paths(why(error))) from error
        if path.suffix.lower() == ".doc":
            copy = self._converted(copy, work)
        try:
            return import_file(copy, options), copy
        except SongImportError as error:
            raise _Unreadable(self.paths(str(error).removeprefix(f"{copy.name}: "))) from error

    def _converted(self, copy: Path, work: Path) -> Path:
        """Return the ``.docx`` made from the ``.doc`` copy, in a new folder under ``work``.

        Raises:
            _Unreadable: the conversion fails.

        """
        try:
            made = work / "converted"
            made.mkdir()
            return self._to_docx(copy, made)
        except (RenderError, OSError, ValueError) as error:
            if isinstance(error, OSError):
                reason = why(error)
            elif isinstance(error, RenderError):
                reason = str(error)
            else:
                reason = type(error).__name__
            raise _Unreadable(self.paths(f"could not be converted from .doc: {reason}")) from error

    def _tokens(self, song: Song, labels: Sequence[str]) -> tuple[tuple[Token, str], ...]:
        """Return each road map token with how it was matched, without printing a label."""
        if song.roadmap is None:
            return ()
        resolver = Resolver(song)
        return tuple(
            (token, self._how(resolver, token, sections(song), labels))
            for token in parse_roadmap(song.roadmap)
        )

    def _how(
        self,
        resolver: Resolver,
        token: Token,
        named: Sequence[Section],
        labels: Sequence[str],
    ) -> str:
        """Return how ``token`` was matched, without printing a label off the house list."""
        try:
            found = resolver.resolve(token)
        except ComposeError as error:
            return self._build_text(str(error), labels)
        if found is None:
            return "no section, and needs none"
        label = named[found.section].label
        how = label if is_house(label) else f"section {found.section + 1}"
        guess = f"road map token {token.text} is taken to mean "
        if any(note.startswith(guess) for note in resolver.notes):
            how += " (matched by a guess)"
        return how

    def _trip_line(
        self,
        candidate: Candidate,
        song_name: str,
        imported: Imported,
        copy: Path,
        labels: Sequence[str],
    ) -> str:
        """Return the ``round trip:`` line: the build compared, or why it was not run."""
        if imported.kind in _LYRICS_KINDS:
            return not_run("the source has no chords").heading
        if imported.kind is SourceKind.TEXT_CHART:
            return not_run("a text file has no drawn chart to compare with").heading
        if is_large_print(candidate.path.name, song_name):
            return not_run(_LARGE_PRINT_REASON).heading
        trip = round_trip(imported, copy, draw=self._draw)
        heading = (
            self.paths(trip.heading)
            if trip.comparison is not None
            else self._build_text(trip.heading, labels)
        )
        return "; ".join([heading, *(self._build_text(line, labels) for line in trip.lines[:2])])

    def _file_read(
        self,
        candidate: Candidate,
        folder: Path,
        song_name: str,
        stack: contextlib.ExitStack,
        found: Survey,
    ) -> _Got:
        """Read ``candidate`` as the import does and return what the report holds of it.

        Raises:
            _Unreadable: the file cannot be read.

        """
        echoed: list[str] = []
        key_chart = reference_key(folder, song_name, echoed.append)
        options = ImportOptions(
            numbers_key=key_chart[0] if key_chart else None,
            ccli_license=self._license_number,
            sheet_kind=sheet_hint(candidate.path),
            song_name=song_name,
        )
        imported, copy = self._read(candidate.path, options, stack)
        labels = [section.label for section in sections(imported.song)]
        tokens = self._tokens(imported.song, labels)
        # Importer notes name section labels; cleaning them is defense in depth.
        notes = tuple(self._build_text(str(note), labels) for note in imported.notes)
        lost = _key_change_lost(imported, found)
        lines = [
            _read_line(candidate, imported),
            *_passed_over_lines(candidate, song_name),
            _key_line(imported, key_chart),
            *(f"key: {self.paths(line)}" for line in echoed if imported.numbers),
            *([f"key change: the key change of {lost} is not in the source"] if lost else []),
            _sections_line(imported.song),
            _labels_line(labels),
            _header_line(imported.song),
            _roadmap_line(tokens),
            *_notes_lines(notes),
            *_left_behind_lines(imported),
            self._trip_line(candidate, song_name, imported, copy, labels),
        ]
        read = _file_read_of(candidate, imported, labels, tokens, notes, lost, lines)
        return _Got(read, imported, options)

    def _subfolders(
        self, folder: Path, found: Survey, stack: contextlib.ExitStack
    ) -> tuple[Subfolder, ...]:
        """Return what the real run would do with each subfolder (spec section 6)."""
        never = {folded(name) for name in NEVER_READ_FOLDERS}
        inside_mashup = _is_mashup(folder.name)
        return tuple(
            self._subfolder(sub, folder.name, inside_mashup, never, stack)
            for sub in found.subfolders
        )

    def _subfolder(
        self,
        sub: Path,
        song_name: str,
        inside_mashup: bool,
        never: set[str],
        stack: contextlib.ExitStack,
    ) -> Subfolder:
        """Return one subfolder's part of the entry."""
        name = sub.name
        if inside_mashup:
            line = f"{name}: not read: a folder inside a mashup folder"
            return Subfolder(name, SubfolderKind.NOT_READ, line)
        if _is_mashup(name):
            line = f"{name}: a song folder of its own (see its entry)"
            return Subfolder(name, SubfolderKind.OWN_SONG, line)
        if folded(name) in never:
            return Subfolder(
                name, SubfolderKind.NOT_READ, f"{name}: not read: on the never-read list"
            )
        return self._version(sub, song_name, stack)

    def _version(self, sub: Path, song_name: str, stack: contextlib.ExitStack) -> Subfolder:
        """Return what the real run would do with the version subfolder ``sub``.

        A folder or file that cannot be read here makes this subfolder "not read"; it never
        ends the song folder's own entry.
        """
        try:
            return self._version_in(sub, song_name, stack)
        except OSError as error:
            line = f"{sub.name}: not read: could not be listed: {self.paths(why(error))}"
            return Subfolder(sub.name, SubfolderKind.NOT_READ, line)

    def _version_in(self, sub: Path, song_name: str, stack: contextlib.ExitStack) -> Subfolder:
        """Survey ``sub`` and return its part of the entry."""
        name = sub.name
        inner = survey(sub, song_name)
        if inner.source is not None:
            line = f"{name}: version: already has its source"
            return Subfolder(name, SubfolderKind.VERSION_HAS_SOURCE, line)
        offered = [c for c in candidates(inner) if c.step is not Step.LYRICS]
        walk = self._walk(offered, sub, song_name, stack, inner)
        if walk.got is not None:
            return self._version_read(name, offered[walk.index], inner, walk.got)
        if walk.error is not None:
            line = f"{name}: version: could not be read: {walk.error}"
            return Subfolder(name, SubfolderKind.VERSION_UNREADABLE, line)
        return Subfolder(name, SubfolderKind.NOT_READ, _no_chart_line(name, inner))

    def _version_read(self, name: str, candidate: Candidate, inner: Survey, got: _Got) -> Subfolder:
        """Return the subfolder whose chart was read: the arrangement the real run would write."""
        arrangement = f"{name}/{name}.cho"
        line = f"{name}: version: would write {arrangement} as the arrangement {name}"
        others = [c.path.name for c in inner.charts if c.path != candidate.path]
        if others:
            line += f"; other charts, not compared: {', '.join(others)}"
        if inner.subfolders:
            line += _folders_inside(len(inner.subfolders))
        return Subfolder(name, SubfolderKind.VERSION, line, read=got.read, arrangement=arrangement)

    def _taken(self, folder: Path, subfolders: Sequence[Subfolder]) -> list[str]:
        """Return the arrangement names already used in the folder and its version subfolders."""
        taken = [
            sub.name
            for sub in subfolders
            if sub.kind in (SubfolderKind.VERSION, SubfolderKind.VERSION_HAS_SOURCE)
        ]
        for path in source_files(folder):
            if path.name.startswith(_LOCK_PREFIXES):
                continue
            try:
                arrangement = read_file(path).arrangement
            except (ChordProError, OSError):
                continue
            if arrangement is not None:
                taken.append(arrangement)
        return taken

    def _variants(
        self,
        folder: Path,
        found: Survey,
        candidate: Candidate,
        got: _Got,
        subfolders: Sequence[Subfolder],
        stack: contextlib.ExitStack,
    ) -> tuple[Variant, ...]:
        """Compare every chart other than the file read with it (spec section 5)."""
        if candidate.step is Step.LYRICS:
            return ()
        charts = sorted(
            (chart for chart in found.charts if chart.path != candidate.path),
            key=lambda chart: _VARIANT_ORDER.index(step_of(chart)),
        )
        if not charts:
            return ()
        if got.imported.song.key is None:
            return tuple(
                Variant(
                    chart.path.name,
                    VariantOutcome.NOT_COMPARED,
                    f"{chart.path.name}: not compared: the file read gives no key",
                )
                for chart in charts
            )
        taken = self._taken(folder, subfolders)
        return tuple(self._variant(chart, folder, got, taken, stack) for chart in charts)

    def _variant(
        self,
        chart: Chart,
        folder: Path,
        got: _Got,
        taken: list[str],
        stack: contextlib.ExitStack,
    ) -> Variant:
        """Return one variant; a file that cannot be read gives an unreadable variant."""
        try:
            return self._compared(chart, folder, got, taken, stack)
        except OSError as error:
            line = f"{chart.path.name}: could not be read: {self.paths(why(error))}"
            return Variant(chart.path.name, VariantOutcome.UNREADABLE, line)

    def _compared(
        self,
        chart: Chart,
        folder: Path,
        got: _Got,
        taken: list[str],
        stack: contextlib.ExitStack,
    ) -> Variant:
        """Return one variant: its chords compared with the file read, and the arrangement."""
        name = chart.path.name
        try:
            imported, _ = self._read(chart.path, replace(got.options, sheet_kind=None), stack)
        except _Unreadable as error:
            return Variant(name, VariantOutcome.UNREADABLE, f"{name}: could not be read: {error}")
        other_keys = chart.name.keys if chart.name.capo is not None else ()
        result = compare(got.imported.song, imported.song, other_keys=other_keys)
        outcome = _COMPARED[result.outcome]
        if result.outcome is Outcome.SAME:
            return Variant(name, outcome, f"{name}: same chords")
        if result.outcome is Outcome.NO_CHORDS:
            return Variant(name, outcome, f"{name}: holds no chords")
        if result.outcome is Outcome.NO_COMMON:
            head = f"{name}: no section in common with the file read, so it counts as different"
        else:
            chords = "1 chord" if result.differing == 1 else f"{result.differing} chords"
            where = ", ".join(
                label if is_house(label) else f"section {position}"
                for label, position in result.sections
            )
            head = f"{name}: different chords: {chords} in {where}"
        line, arrangement = self._arrangement(chart, folder, taken)
        return Variant(name, outcome, head + line, arrangement)

    def _arrangement(self, chart: Chart, folder: Path, taken: list[str]) -> tuple[str, str | None]:
        """Return the end of a differing variant's line and the ``.cho`` it would write."""
        first = arrangement_note(chart.name, chart.variant_note)
        note = unique_name(first, taken)
        taken.append(note)
        file = f"{folder.name} - {note}.cho"
        if (folder / file).exists():
            return f"; would be refused: {file} exists", None
        counted = f" (the name {first} was taken)" if note != first else ""
        return f"; would write {file}{counted}", file


def run_dry_run(
    songs_root: Path,
    *,
    license_number: str,
    draw: Callable[[Path], Sequence[Page]],
    to_docx: Callable[[Path, Path], Path],
    today: datetime.date,
    progress: Callable[[str], None],
) -> str:
    """Return the dry-run report for every song folder under ``songs_root``.

    Raises:
        CommandError: the walk itself fails because a folder cannot be listed.

    """
    run = _Run(songs_root, license_number=license_number, draw=draw, to_docx=to_docx)
    return run.report(today, progress)


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the catalog command's arguments to its parser."""
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="report what the conversion would do; write nothing in the Songs folder",
    )
    parser.add_argument(
        "--report",
        metavar="<file>",
        type=Path,
        help=(
            "write the report to this file, outside the Songs folder, instead of printing it; "
            "if the file cannot be written, the report is printed"
        ),
    )


def _run(args: argparse.Namespace) -> int:
    """Read the settings and run the dry run with one LibreOffice profile for the drawings.

    One profile serves the drawings and the ``.doc`` conversions. If the report file cannot
    be written, the report is printed to standard output before the error is raised.

    Raises:
        CommandError: ``--dry-run`` is missing, a setting is missing, the report path is
            refused, or the report could not be written.

    """
    if not args.dry_run:
        raise CommandError(
            "the catalog conversion itself is not built yet (build step 10); "
            "run `sheets catalog --dry-run` to see what it would do"
        )
    try:
        root = profile.songs_root()
        license_number = profile.ccli_license()
    except ValueError as error:
        raise CommandError(str(error)) from error
    target = check_report_path(args.report, root) if args.report is not None else None
    drawings = Drawings()
    stack = contextlib.ExitStack()
    shared: list[LibreOfficeProfile] = []

    def to_docx(source: Path, folder: Path) -> Path:
        """Convert with the run's one LibreOffice profile, made at the first conversion."""
        if not shared:
            shared.append(stack.enter_context(libreoffice_profile()))
        return convert(source, folder, "docx", profile=shared[0])

    try:
        text = run_dry_run(
            root,
            license_number=license_number,
            draw=lambda path: drawings.draw(path).pages,
            to_docx=to_docx,
            today=datetime.date.today(),
            progress=lambda line: print(line, file=sys.stderr),
        )
    finally:
        try:
            drawings.close()
        finally:
            stack.close()
    if target is None:
        sys.stdout.write(text)
        return 0
    try:
        write_report(target, text)
    except CommandError:
        sys.stdout.write(text)
        raise
    print(f"{target.name}: written")
    return 0


COMMAND = Command(
    name="catalog",
    summary="report what converting every song folder to ChordPro would do (--dry-run)",
    description=(
        "Walk every song folder under the Songs folder, read what the import would read and "
        "compare the folder's other charts with it, but write nothing in the Songs folder. "
        "Prints the report, or writes it to the file --report names, which must be outside "
        "the Songs folder. Needs SONGSHEETS_SONGS and SONGSHEETS_CCLI_LICENSE. Only --dry-run "
        "is built: without it the command refuses."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
