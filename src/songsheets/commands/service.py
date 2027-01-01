"""`sheets service`: build a Sunday's combined files and shortcuts from its description."""

from __future__ import annotations

import argparse
import enum
import sys
from collections.abc import Callable, Iterator, Sequence
from contextlib import ExitStack, contextmanager, nullcontext
from dataclasses import dataclass, replace
from pathlib import Path

from songsheets import chordpro, files, profile, render
from songsheets.commands import Command, CommandError
from songsheets.commands.check import count_pages as count_pages_with
from songsheets.compare import document_difference
from songsheets.compose import (
    Arranged,
    ComposeError,
    Outline,
    chart_notes,
    is_layout_note,
    join_notes,
    joined_sections,
    one_key_for_chart,
    repeated_for_chart,
    slide_lyrics,
)
from songsheets.compose.combined import SectionPart, SongPart, chords_outline, lyrics_outline
from songsheets.compose.packet import packet_chart, pasted_chart
from songsheets.compose.roadmap import unnamed_sections, words_drop
from songsheets.compose.sections import dropped_notes, rest_of, section_names, skipped_sections
from songsheets.docx_io import Document, DocxError, from_bytes, read_docx, to_bytes
from songsheets.fit import (
    FitError,
    Fitted,
    Measure,
    fit_chords,
    fit_lyrics,
    measuring,
    pick_engine,
)
from songsheets.notes import NotesError, ParagraphRange, pick, read_notes, reading_hash
from songsheets.service import defaults
from songsheets.service.description import read_description
from songsheets.service.hymnal import Choice, Hymnal, HymnalError, choose, song_number, song_numbers
from songsheets.service.hymnal_index import Hymn, find, index_path, opening, read_index
from songsheets.service.model import (
    Reading,
    ServiceError,
    ServiceSection,
    SongEntry,
    minor_key_problem,
)
from songsheets.service.resolve import (
    ResolvedService,
    ResolvedSong,
    combined_file_names,
    planned_shortcuts,
    resolve,
)
from songsheets.service.shortcuts import ShortcutState, judge_shortcut, shortcut_bytes
from songsheets.service.songs import SongLookupError


@dataclass(frozen=True)
class Planned:
    """One file a run would write: where, its bytes, and its document when it is a Word file.

    ``fit_notes`` and ``renders`` are what column fitting did to a Word file: the notes of its
    report, and the renders it took (None: it was not fitted).
    """

    target: Path
    data: bytes
    document: Document | None
    shortcut_target: Path | None = None
    fit_notes: tuple[str, ...] = ()
    renders: int | None = None


@dataclass(frozen=True)
class Plan:
    """Everything a run would write, built in memory, and what the builds have to say."""

    files: tuple[Planned, ...]
    notes: tuple[str, ...]
    hymnal: Choice


Numbered = tuple[Hymnal, str]
"""A song's hymnal and its number there."""

Indexes = tuple[tuple[Hymnal, tuple[Hymn, ...]], ...]
"""Each listed hymnal that has an index file, with its hymns, in the listed order."""


def _read_indexes(songs_root: Path, choice: Choice, notes: list[str]) -> Indexes:
    """Return the indexes of the listed hymnals; one with no file is left out.

    An index that cannot be read is a note, not an error: the service line and the song
    sources still give numbers.
    """
    found: list[tuple[Hymnal, tuple[Hymn, ...]]] = []
    for hymnal in choice.hymnals:
        path = index_path(songs_root, hymnal.code)
        if not path.is_file():
            continue
        try:
            found.append((hymnal, read_index(path)))
        except (OSError, UnicodeDecodeError) as error:
            notes.append(
                f"the {hymnal.code} index, {path.name}, cannot be read and is not used: {error}"
            )
    return tuple(found)


def _number_from_index(
    entry: SongEntry,
    source: chordpro.Song | None,
    code: str,
    hymns: tuple[Hymn, ...],
    notes: list[str],
    guesses: list[str],
) -> str | None:
    """Look a song's title up in the hymnal's index; only an exact match gives a number.

    The run proposes and never writes: a number taken from the index comes with the line to
    add to the song source, and a title that only starts a first line comes with a guess.
    The guesses go to ``guesses``, not ``notes``: they are kept only when no listed hymnal
    gives the song a number.
    """
    title = (source.title or "").strip() if source is not None else ""
    match = find(title or entry.name, hymns)
    where = f"song {entry.number}, {entry.name}"
    named = (
        match.number if match.number is not None else match.guess.number if match.guess else None
    )
    if named is not None and not (named.isascii() and named.isdigit()):
        notes.append(
            f"{where}: the {code} index gives {named!r}, which is not a whole number, so it is "
            "not used; fix that row of the index"
        )
        return None
    if match.number is not None:
        notes.append(
            f"{where}: hymnal number {match.number} came from the {code} index. To settle it, "
            f"add this line to the song source: {{meta: hymnal {code} {match.number}}}"
        )
    elif match.guess is not None:
        guess = match.guess
        guesses.append(
            f"{where}: might be hymn {guess.number} ({opening(guess.first_line)}...); add "
            f"{{meta: hymnal {code} {guess.number}}} to the song source to use it"
        )
    elif match.note is not None:
        guesses.append(f"{where}: {match.note}")
    return match.number


def _source_numbers(source: chordpro.Song | None, choice: Choice) -> list[Numbered]:
    """Return the song source's number in each listed hymnal that has one, in listed order.

    Raises:
        HymnalError: as :func:`songsheets.service.hymnal.song_number`.

    """
    if source is None:
        return []
    numbers = ((hymnal, song_number(source, hymnal)) for hymnal in choice.hymnals)
    return [(hymnal, number) for hymnal, number in numbers if number is not None]


def _line_hymnal(entry: SongEntry, source: chordpro.Song | None, choice: Choice) -> Hymnal:
    """Return the hymnal a service line's number belongs to.

    Raises:
        HymnalError: The line names a hymnal the service does not list, or names none and
            neither the list nor the song source settles which one is meant.

    """
    if entry.hymnal_book is not None:
        named = choice.named(entry.hymnal_book)
        if named is None:
            listed = f"{choice.names}, {entry.hymnal_book}"
            fault = f"{entry.hymnal_book} is not a hymnal of this service; list it too"
            if choice.source == "--hymnal":
                raise HymnalError(f'{fault}: --hymnal "{listed}"')
            raise HymnalError(f"{fault}, with the line hymnal: {listed} in the service description")
        return named
    if len(choice.hymnals) == 1:
        return choice.hymnals[0]
    fits = [hymnal for hymnal, number in _source_numbers(source, choice) if number == entry.hymnal]
    if len(fits) == 1:
        return fits[0]
    ways = " or ".join(f"hymnal {hymnal.acronym} {entry.hymnal}" for hymnal in choice.hymnals)
    raise HymnalError(f"hymnal {entry.hymnal} does not say which hymnal; write {ways}")


def _number_for(
    entry: SongEntry,
    source: chordpro.Song | None,
    choice: Choice,
    indexes: Indexes,
    notes: list[str],
) -> Numbered | None:
    """Return the hymnal and number to print for a song, or None (two-hymnals spec section 1).

    With no hymnal chosen nothing is printed, and a number typed on the service line is
    reported. Otherwise the first of: the service line's number; the song source's, in the
    first listed hymnal it has one for; an exact match of the title in a listed hymnal's index.
    A song with no source (a ``chart:`` song) is looked up in the indexes by its name.

    Raises:
        HymnalError: as :func:`_line_hymnal` and ``service.hymnal.song_number``.

    """
    where = f"song {entry.number}, {entry.name}"
    if not choice.hymnals:
        if entry.hymnal is not None:
            written = " ".join(part for part in (entry.hymnal_book, entry.hymnal) if part)
            notes.append(
                f"{where}: hymnal {written} is not printed, because no hymnal is chosen "
                f"({choice.source})"
            )
        return None
    if entry.hymnal is not None:
        return _line_hymnal(entry, source, choice), entry.hymnal
    found = _source_numbers(source, choice)
    if found:
        names = [f"{hymnal.acronym} {number}" for hymnal, number in found]
        if len(names) > 1:
            notes.append(
                f"{where}: is in {' and '.join(names)}; {names[0]} is used; write "
                f"hymnal {names[1]} on its line for the other"
            )
        return found[0]
    guesses: list[str] = []
    for hymnal, hymns in indexes:
        number = _number_from_index(entry, source, hymnal.code, hymns, notes, guesses)
        if number is not None:
            return hymnal, number
    notes.extend(guesses)
    if source is not None and (others := song_numbers(source)):
        written = " and ".join(f"{code} {number}" for code, number in others)
        notes.append(
            f"{where}: its source has {written}, and that hymnal is not listed for this service"
        )
    return None


def _reading_paragraphs(reading: Reading, numbered: tuple[str, ...] | None) -> tuple[str, ...]:
    """Return a reading's text as paragraphs: typed in the description, or from the notes.

    Raises:
        CommandError: The notes file is missing or was edited so the paragraphs no longer
            match the hash the description keeps; the reading is named.

    """
    if reading.text is not None:
        return (reading.text.strip(),)
    wanted = reading.paragraphs
    if wanted is None or numbered is None:
        raise CommandError(
            f"the reading {reading.name} has no text and no notes file to take it from"
        )
    try:
        texts = pick(numbered, ParagraphRange(wanted.first, wanted.last))
    except NotesError as error:
        raise CommandError(f"the reading {reading.name}: {error}") from error
    if reading_hash(texts) != wanted.hash:
        raise CommandError(
            f"the reading {reading.name}: paragraphs {wanted.first}-{wanted.last} of the notes "
            "file no longer hold the text they did when the service description was written. "
            "Run `sheets paragraphs` on the notes file and update the line."
        )
    return texts


def _with_roadmap(
    source: chordpro.Song, entry: SongEntry, notes: list[str], *, pasted: bool
) -> tuple[chordpro.Song, tuple[str, ...], dict[str, str]]:
    """Apply a service line's road map: the song to build, its skip list, the notes it replaces.

    The sections the road map leaves out join ``skip`` once each. The third result maps the
    chart's own ``dropped ...`` note for each of them to the note that takes its place,
    ``the road map leaves out Verse 2``, so the caller prints that note where the dropped note
    would stand (service spec section 1). ``pasted`` is for a ``chart:`` song whose words are
    printed: the road map is still checked and still orders the lyrics, but no ``leaves out``
    note is made and none is replaced, because the pasted chart is not rebuilt and still shows
    every section.

    Raises:
        ComposeError: as :func:`songsheets.compose.roadmap.unnamed_sections`.

    """
    assert entry.roadmap is not None  # only called for a line with a road map
    drop = unnamed_sections(source, entry.roadmap, entry.skip, "skip")
    skip = entry.skip + tuple(name for name in drop.names if name not in entry.skip)
    label = f"song {entry.number}, {entry.name}"
    notes.extend(f"{label}: {note}" for note in drop.notes)
    changed = replace(source, roadmap=entry.roadmap)
    if pasted:
        return changed, skip, {}
    positions = frozenset(section_names(source).index(name) for name in drop.names)
    shown = source
    if entry.no_key_change:
        # The chart is of the joined song: its one section for a verse in two parts has the
        # words of both and one note.
        shown = joined_sections(source)
        firsts = [index for index, rest in enumerate(rest_of(source)) if rest is None]
        positions = frozenset(number for number, index in enumerate(firsts) if index in positions)
    names = section_names(shown)
    # ``dropped_notes`` sorts positions, so the zip pairs each position's name with its note.
    replaced = {
        note: f"the road map leaves out {names[position]}"
        for position, note in zip(sorted(positions), dropped_notes(shown, positions), strict=True)
    }
    return changed, skip, replaced


def _for_the_chart(
    source: chordpro.Song, skip: tuple[str, ...], entry: SongEntry
) -> tuple[chordpro.Song, tuple[str, ...], Arranged | None, tuple[str, ...]]:
    """Return the song to chart, its skip list, its arrangement and its notes, per the options.

    ``no-key-change`` writes the song in its first key; ``repeat-chorus`` then orders it by
    its road map and builds it with no skip, as ``sheets build`` does. The lyrics sheets are
    built from the song as written, not from this one. The notes say which verses were joined.

    Raises:
        ComposeError: an option cannot be applied; the message starts with the option, and
            speaks as a service line does (``skip``, not ``--skip``).

    """
    song = source
    notes: tuple[str, ...] = ()
    if entry.no_key_change:
        one = one_key_for_chart(song, skip, "no-key-change")
        song, skip, notes = one.song, one.skip, one.notes
    if not entry.repeat_chorus:
        return song, skip, None, notes
    arranged = repeated_for_chart(song, skip, "repeat-chorus", "no-key-change")
    return arranged.song, (), arranged, notes


def _chosen_words(
    source: chordpro.Song, entry: SongEntry
) -> tuple[chordpro.Song, tuple[str, ...], tuple[str, ...]]:
    """Return the song a ``words`` option prints, its skip list and the notes of its tokens.

    ``source`` is the song as written: the line's ``roadmap`` orders the chart, not these words.

    Raises:
        ComposeError: a token names no section, or one ``skip`` leaves out; the message starts
            with the option.

    """
    assert entry.words is not None  # only called for a line with the option
    option = f"words {entry.words}"
    try:
        drop = words_drop(source, entry.words, entry.skip, "skip")
    except ComposeError as error:
        raise ComposeError(f"{option}: {error}") from error
    skip = entry.skip + tuple(name for name in drop.names if name not in entry.skip)
    notes = tuple(f"{option}: {note}" for note in drop.notes)
    return replace(source, roadmap=entry.words), skip, notes


def _song_part(
    song: ResolvedSong,
    in_lyrics_file: bool,
    choice: Choice,
    indexes: Indexes,
    notes: list[str],
) -> SongPart:
    """Build one song's chart, and its slide lyrics when the lyrics file prints its words.

    A song with a number in a listed hymnal is sung from the hymnal, so the lyrics file
    prints its title and number and not its words, unless the line has a ``words`` option:
    then the words it names follow the number (the chart is not changed by it). The song part
    always carries the number, so that title-and-number line is printed even for a hymn in
    the skipped tail of ``lyrics-file: skip last N songs``: only the words follow
    ``skip last N``. With two or more hymnals listed the chart's number carries the hymnal's
    acronym, ``(GS 517)``. A pasted chart is pasted as it is and is not given the number; a
    note says so.

    A ``chart:`` song may have no song source: its chart is pasted, and the song folder's name
    gives the title of its title-and-number line. The lyrics file needs the source only when
    it must print the song's words.

    A road map on the service line replaces the source's for this service
    (:func:`_with_roadmap`); a pasted chart keeps its own, and only its words in the lyrics
    file follow the road map. When a pasted chart's words are not printed (a hymnal number, or
    the skipped tail of the lyrics file) its road map is neither checked nor used, and a
    note says so. A song marked ``{meta: mode minor}`` stops the run when the
    line gives it a major key, whether or not the chart is pasted.

    Raises:
        CommandError: the song cannot be built (the message names the song).

    """
    entry = song.entry
    label = f"song {entry.number}, {entry.name}"
    skip = entry.skip
    replaced: dict[str, str] = {}
    skipped: frozenset[int] | None = None  # the skip list checked against the source as written
    try:
        source = None if song.source is None else chordpro.read_file(song.source)
        written = source
        if source is not None and source.is_minor:
            problem = minor_key_problem(entry.keys)
            if problem is not None:
                raise CommandError(f"{label}: {problem}")
        numbered = _number_for(entry, source, choice, indexes, notes)
        number = None if numbered is None else numbered[1]
        shown = number
        if numbered is not None and len(choice.hymnals) > 1:
            shown = f"{numbered[0].acronym} {number}"
        print_words = in_lyrics_file and (number is None or entry.words is not None)
        if source is not None and entry.roadmap is None and (song.chart is None or print_words):
            # refuses a skip name in a service line's words
            skipped = skipped_sections(source, skip, "skip")
        if entry.roadmap is not None:
            if song.chart is not None:
                notes.append(f"{label}: the pasted chart keeps its own road map")
                if source is not None and not print_words:
                    notes.append(f"{label}: its words are not printed, so the road map is not used")
            if source is not None and (song.chart is None or print_words):
                source, skip, replaced = _with_roadmap(
                    source, entry, notes, pasted=song.chart is not None
                )
        if print_words and source is None:
            raise CommandError(
                f"{label}: needs a song source for its words in the lyrics file; import one first"
            )
        if song.chart is not None:
            built = pasted_chart(read_docx(song.chart), song.chart.name)
            if number is not None:
                notes.append(f"{label}: the pasted chart is not given the hymnal number")
        else:
            cues = tuple(cue for cue in (entry.capo_cue, entry.note) if cue)
            assert source is not None  # only a ``chart:`` song may have no source
            chart_song, chart_skip, arranged, joined = _for_the_chart(source, skip, entry)
            built = packet_chart(
                chart_song,
                entry.chart_keys,
                skip=chart_skip,
                hymnal=shown,
                cues=cues,
                minor=entry.minor,
            )
            if arranged is not None:
                built = replace(built, notes=chart_notes(arranged, built.notes))
            built = replace(built, notes=(*joined, *built.notes))
        lyrics = None
        lyrics_joins: tuple[str, ...] = ()
        if print_words:
            assert source is not None  # checked above
            if entry.words is not None:
                assert written is not None  # checked above, as source
                source, skip, said = _chosen_words(written, entry)
                skipped = None
                notes.extend(f"{label}: {note}" for note in said)
            lyrics = slide_lyrics(source, skip=skip, with_license=False).document
            if song.chart is not None or not entry.no_key_change:
                # a chart that is pasted or keeps both keys has no note of the lyrics sheet's join
                if skipped is None:  # a road map changed the source and the skip list
                    skipped = skipped_sections(source, skip, "skip")
                lyrics_joins = join_notes(source, skipped, " on the lyrics sheet")
    except (ComposeError, DocxError, chordpro.ChordProError, HymnalError, OSError) as error:
        raise CommandError(f"{label}: {error}") from error
    notes.extend(f"{label}: {replaced.get(note, note)}" for note in (*built.notes, *lyrics_joins))
    title = (source.title or "").strip() if source is not None else ""
    title = title or (entry.name if source is not None else song.folder.name)
    book = None if numbered is None or len(choice.hymnals) < 2 else numbered[0].acronym
    entry = replace(entry, name=title, hymnal=number, hymnal_book=book)
    return SongPart(entry, built.document, lyrics)


def _same_number_notes(parts: Sequence[SectionPart | SongPart]) -> list[str]:
    """Return a note for each number two songs have in two hymnals.

    The bulletin command finds a hymnal song's printed title by its number alone.
    """
    songs = [p.entry for p in parts if isinstance(p, SongPart) and p.entry.hymnal is not None]
    return [
        f"songs {first.number} and {second.number} are both number {first.hymnal}, in "
        f"{first.hymnal_book} and {second.hymnal_book}; check their titles in the bulletin"
        for index, first in enumerate(songs)
        for second in songs[index + 1 :]
        if first.hymnal == second.hymnal and first.hymnal_book != second.hymnal_book
    ]


def _parts(
    resolved: ResolvedService, choice: Choice, indexes: Indexes, notes: list[str]
) -> list[SectionPart | SongPart]:
    """Return the service's sections and songs in order, each built."""
    numbered: tuple[str, ...] | None = None
    if resolved.readings_from is not None:
        try:
            numbered = read_notes(resolved.readings_from).paragraphs
        except NotesError as error:
            raise CommandError(str(error)) from error
    words_for = len(resolved.lyrics_songs)
    seen = 0
    parts: list[SectionPart | SongPart] = []
    for item in resolved.items:
        if isinstance(item, ServiceSection):
            reading = item.reading
            texts = _reading_paragraphs(reading, numbered) if reading is not None else ()
            parts.append(SectionPart(item, texts))
        else:
            parts.append(_song_part(item, seen < words_for, choice, indexes, notes))
            seen += 1
    notes.extend(_same_number_notes(parts))
    return parts


def not_done(error: Exception) -> str:
    """Return the note that column fitting was not done, and why.

    A ``FitError`` speaks for itself; any other error is named by its type.
    """
    if isinstance(error, FitError):
        return f"column fitting was not done: {error}"
    return f"column fitting was not done: unexpected {type(error).__name__}: {error}"


Fit = Callable[[Outline, Measure], Fitted]
"""``fit_chords`` or ``fit_lyrics``."""


def fitted_document(
    outline: Outline, fit: Fit, measure: Measure | None, fit_note: str | None
) -> tuple[Document, tuple[str, ...], int | None]:
    """Return a file's document, the notes of fitting it, and the renders it took.

    With no ``measure`` the document is the outline's, as today, and there are no notes. An
    error in fitting never stops a build (a ``FitError``, or any other ``Exception``: a bug in
    a pass, a font that cannot be read, a character with no width): the outline's own document
    comes back, with one note that fitting was not done and no render count. A
    ``KeyboardInterrupt`` is not caught. ``fit_note`` (the program it was fitted
    with, when it is not OnlyOffice) goes first among the notes of a fitted file.

    """
    if measure is None:
        return outline.document(), (), None
    try:
        fitted = fit(outline, measure)
    except Exception as error:
        return outline.document(), (not_done(error),), None
    notes = fitted.notes if fit_note is None else (fit_note, *fitted.notes)
    return fitted.document, notes, fitted.renders


def split_layout_notes(notes: Sequence[str]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return ``notes`` as the ones to report under a heading, then the layout notes."""
    report = tuple(note for note in notes if not is_layout_note(note))
    return report, tuple(note for note in notes if is_layout_note(note))


@contextmanager
def chosen_measure(
    warn: Callable[[str], None],
) -> Iterator[tuple[Measure | None, str | None]]:
    """Yield the ``measure`` and the note of the program fitting draws with.

    The program's resources (a LibreOffice profile) last as long as the block. When no
    program is found, or choosing one or opening its profile fails in any way, there is no
    measure: ``warn`` gets one line, and the files are built unfitted. An error raised in the
    block itself is not caught here.
    """
    try:
        engine, note = pick_engine()
    except Exception as error:
        warn(not_done(error))
        yield None, None
        return
    with ExitStack() as stack:
        try:
            measure = stack.enter_context(measuring(engine))
        except Exception as error:
            warn(not_done(error))
            measure, note = None, None
        yield measure, note


def say_fitting(planned: Sequence[Planned], warn: Callable[[str], None]) -> None:
    """Print, for each Word file that was fitted or tried, what column fitting did."""
    for item in planned:
        if item.document is None or (item.renders is None and not item.fit_notes):
            continue
        name = item.target.name
        if item.renders is None:
            warn(f"column fitting, {name}:")
        else:
            count = f"{item.renders} render{'' if item.renders == 1 else 's'}"
            if not item.fit_notes:
                warn(f"column fitting, {name} ({count}): nothing to change")
                continue
            warn(f"column fitting, {name} ({count}):")
        for note in item.fit_notes:
            warn(f"  {note}")


def plan_service(
    description: Path,
    songs_root: Path,
    *,
    hymnal: str | None = None,
    no_hymnal: bool = False,
    measure: Measure | None = None,
    fit_note: str | None = None,
) -> Plan:
    """Read a service description and build every file its run would write, in memory.

    Nothing is written. The Word files come first (chords, then lyrics), then one shortcut
    per song in service order. ``hymnal`` and ``no_hymnal`` are the command line's
    ``--hymnal <code>`` and ``--no-hymnal``; with neither, the hymnal is the service
    description's or the church defaults file's, or none (:func:`service.hymnal.choose`).

    ``description`` is made absolute first (never resolved, which could turn a mapped drive
    into a network path that a shortcut cannot hold), so a bare file name, as when the command
    runs from inside the service folder, still finds the defaults file above that folder and
    plans absolute targets.

    With a ``measure`` the two combined files are fitted to their columns
    (:func:`songsheets.fit.fit_chords`, :func:`songsheets.fit.fit_lyrics`); with none they are
    built as they always were. The layout notes of fitting join the plan's notes, each with its
    file's name; the other notes of fitting stay with the file (``Planned.fit_notes``).

    The church defaults file is read once, whatever decides the hymnal, so a fault in it
    stops the run.

    Raises:
        CommandError: The description (a path that does not exist, or a folder, is not one), the
            defaults file, a song, the notes file, a reading or a shortcut cannot be used; the
            message names it.

    """
    description = description.absolute()
    if not description.exists():
        raise CommandError(
            f"{description}: there is no such file; sheets service takes the service description "
            "file (a .txt file)"
        )
    if description.is_dir():
        raise CommandError(
            f"{description}: is a folder; sheets service takes the service description file "
            "(a .txt file) in it, not the folder"
        )
    try:
        service = read_description(description)
        resolved = resolve(service, songs_root, description.parent)
    except (ServiceError, SongLookupError, OSError) as error:
        raise CommandError(str(error)) from error
    try:
        path = defaults.find(description.parent)
    except OSError as error:
        raise CommandError(
            f"{description.parent}: cannot look for {defaults.DEFAULTS_NAME}: {error}"
        ) from error
    try:
        settings = defaults.Defaults() if path is None else defaults.read(path)
    except defaults.DefaultsError as error:
        raise CommandError(str(error)) from error
    except UnicodeDecodeError as error:
        raise CommandError(f"{path} cannot be read as UTF-8 text") from error
    except OSError as error:
        raise CommandError(f"{path} cannot be read: {error}") from error
    try:
        choice = choose(
            flag=hymnal,
            no_flag=no_hymnal,
            described=service.hymnal,
            default=settings.hymnal,
            default_source="" if path is None else str(path),
            acronyms=settings.acronyms,
        )
    except HymnalError as error:
        raise CommandError(str(error)) from error
    church = service.church or settings.church
    notes = list(service.warnings)
    indexes = _read_indexes(songs_root, choice, notes)
    parts = _parts(resolved, choice, indexes, notes)
    names = combined_file_names(service.date)
    try:
        outlines = [(names.chords, chords_outline(service.date, parts, church=church), fit_chords)]
        if service.lyrics_file:
            outlines.append(
                (names.lyrics, lyrics_outline(service.date, parts, church=church), fit_lyrics)
            )
        planned = []
        for name, outline, fit in outlines:
            document, found, renders = fitted_document(outline, fit, measure, fit_note)
            report, layout = split_layout_notes(found)
            notes.extend(f"{name}: {note}" for note in (*outline.notes, *layout))
            planned.append(
                Planned(
                    description.parent / name,
                    to_bytes(document),
                    document,
                    fit_notes=report,
                    renders=renders,
                )
            )
    except (ComposeError, DocxError) as error:
        raise CommandError(str(error)) from error
    for shortcut in planned_shortcuts(resolved):
        try:
            data = shortcut_bytes(shortcut.target)
        except (ValueError, OSError) as error:
            raise CommandError(f"the shortcut to {shortcut.target.name}: {error}") from error
        planned.append(Planned(shortcut.path, data, None, shortcut.target))
    return Plan(tuple(planned), tuple(notes), choice)


_MAX_DIFFERENCES = 12
"""How many lines of difference are printed for one file before the rest are counted."""

_LEGEND = "added: in your file only; removed: in the new build only"
"""Says which way the difference lines read; printed once per stopped, compared file."""


class State(enum.Enum):
    """How a file a run would write stands against what is already there."""

    MISSING = "missing"
    SAME = "the same as this build"
    STALE = "an older build"
    EDITED = "edited by hand"
    ELSEWHERE = "a shortcut that points somewhere else"
    UNREADABLE = "there, but it cannot be read"


_REPLACEABLE = frozenset({State.STALE, State.EDITED, State.ELSEWHERE})
"""The states a run replaces, when the flags allow it; each keeps the bytes it judged."""


@dataclass(frozen=True)
class Judged:
    """A planned file, its state, and why it is in that state.

    ``differences`` hold, for a Word file that was compared, only the lines that differ
    (never a summary), after a sentence on what the file holds that the comparison cannot see;
    ``compared`` is then True. Otherwise they hold at most one
    sentence: where a shortcut points, why a file cannot be read, or what a file that is
    "the same" by content holds that the comparison cannot see. ``existing`` holds the bytes
    that were judged, for a file that may be replaced (STALE, EDITED, ELSEWHERE), so the
    replacement can refuse if the file changed since; a judgment in one of those states
    without it is a programming error and is refused. ``refused`` is why a replace would be
    refused before any write (:func:`songsheets.files.refusal`, such as a Read-only file), so
    the run can stop before it writes anything.

    Raises:
        ValueError: The state is STALE, EDITED or ELSEWHERE and ``existing`` is None.

    """

    planned: Planned
    state: State
    differences: tuple[str, ...] = ()
    compared: bool = False
    existing: bytes | None = None
    refused: str | None = None

    def __post_init__(self) -> None:
        """Refuse a replaceable judgment that does not hold the bytes that were judged."""
        if self.state in _REPLACEABLE and self.existing is None:
            raise ValueError(f"{self.planned.target.name}: a file to replace needs its bytes")


def judge(planned: Planned) -> Judged:
    """Judge a planned file against the file already at its target.

    A Word file that differs from the build is an older build when it still holds what a
    command last wrote there, and edited by hand otherwise: when it was changed since, or
    was never written by a command, or cannot be read as a Word file. A shortcut that
    points elsewhere says where.

    A file that is the same by content but has other bytes (an editor re-saved it) is the
    same; if it holds what the comparison cannot see (``Document.left_behind``, which
    equality leaves out), the sentence says so, so it is not reported as untouched.

    Returns:
        The judgment. A file or folder that cannot be read is UNREADABLE, with the reason
        as its one sentence: it never raises ``OSError``, and :func:`run_service` stops on
        it whatever the flags, so nothing is written around it and no traceback is shown. A
        file that would be replaced but would be refused (``refused``) stops the run too.

    """
    try:
        judged = _judge(planned)
    except OSError as error:
        return Judged(planned, State.UNREADABLE, (f"it cannot be read: {error}",))
    if judged.state in _REPLACEABLE:
        return replace(judged, refused=files.refusal(planned.target))
    return judged


def _judge(planned: Planned) -> Judged:
    """Judge ``planned``; :func:`judge` turns an ``OSError`` into a state."""
    target = planned.target
    if not target.exists():
        return Judged(planned, State.MISSING)
    existing_bytes = target.read_bytes()
    if planned.shortcut_target is not None:
        judgment = judge_shortcut(target, planned.shortcut_target)
        if judgment.state is ShortcutState.SAME:
            return Judged(planned, State.SAME)
        where = judgment.points_at or "a place that cannot be read"
        return Judged(planned, State.ELSEWHERE, (f"it points at {where}",), existing=existing_bytes)
    built = planned.document
    assert built is not None  # a planned file with no shortcut target is a Word file
    if existing_bytes == planned.data:
        return Judged(planned, State.SAME)
    try:
        existing = from_bytes(existing_bytes, target.name)
    except DocxError as error:
        return Judged(
            planned,
            State.EDITED,
            (f"it cannot be read as a Word file: {error}",),
            existing=existing_bytes,
        )
    difference = document_difference(existing, built)
    held = ", ".join(f"{count} {kind}" for kind, count in sorted(existing.left_behind.items()))
    hidden = f"it holds things this tool cannot compare ({held})"
    if difference.same:
        kept = (f"{hidden}, left as they are",) if held else ()
        return Judged(planned, State.SAME, kept)
    recorded = files.judge_written(target) is files.Written.UNCHANGED
    state = State.STALE if recorded else State.EDITED
    lost = (f"{hidden}, which a replace would lose",) if held else ()
    lines = (*lost, *difference.lines)
    return Judged(planned, state, lines, compared=True, existing=existing_bytes)


def _blocked(judged: Judged, overwrite: bool, discard_edits: bool, carry_to: str) -> str | None:
    """Return why this file stops the run, or None when it does not.

    One message covers a file edited since it was written and a file no command wrote;
    ``carry_to`` says where the edits belong.
    A file that cannot be read stops the run whatever the flags: it cannot be compared or
    backed up, so writing around it would break "a stop writes nothing". So does a file that
    the flags allow replacing but that would be refused (Read-only): found here, it stops the
    run before the first file is replaced.
    """
    name = judged.planned.target.name
    if judged.state is State.UNREADABLE:
        return (
            f"{name}: {judged.differences[0]}. It is not replaced, and nothing is "
            "written until it can be read."
        )
    if judged.state is State.ELSEWHERE and not overwrite:
        return (
            f"{name}: a shortcut of this name is already here and {judged.differences[0]}. "
            "Run again with --overwrite to back it up and replace it."
        )
    if judged.state is State.STALE and not overwrite:
        return (
            f"{name}: an older build is here and differs from this one. "
            "Rerun with --overwrite to back it up and replace it."
        )
    if judged.state is State.EDITED and not (overwrite and discard_edits):
        return (
            f"{name}: this file was edited by hand since it was built, or was not built by "
            f"this command. Carry the edits into {carry_to}, then "
            "rerun with --overwrite --discard-edits to back it up and replace it."
        )
    if judged.refused is not None:
        return judged.refused
    return None


def _difference_lines(judged: Judged) -> list[str]:
    """Return how a stopped Word file differs, each line indented.

    A compared file gets the legend once, then at most ``_MAX_DIFFERENCES`` difference lines
    and, when there are more, "and N more". The cap counts difference lines only, so the
    legend and the "and N more" line do not use it up. A file that could not be compared
    gets its one sentence. A shortcut gets nothing: its stop message already says where
    it points.
    """
    if judged.state in (State.ELSEWHERE, State.UNREADABLE) or not judged.differences:
        return []
    if not judged.compared:
        return [f"    {judged.differences[0]}"]
    shown = [f"    {line.strip()}" for line in judged.differences[:_MAX_DIFFERENCES]]
    more = len(judged.differences) - len(shown)
    if more > 0:
        shown.append(f"    and {more} more")
    return [f"    {_LEGEND}", *shown]


def _same_line(judged: Judged) -> str:
    """Return what is said of a file that is the same as the build."""
    line = f"{judged.planned.target.name}: the same as this build"
    return f"{line}, but {judged.differences[0]}" if judged.differences else line


def _should_record(judged: Judged) -> bool:
    """Return whether the file now holds bytes the tool produced that are not yet recorded.

    A written file does. A file that is the same only when its bytes are exactly the
    build's, and only when the record does not already say so; a file that is the same by
    content with other bytes is not recorded (spec section 7.2).
    """
    if judged.planned.document is None:
        return False
    if judged.state is not State.SAME:
        return True
    target = judged.planned.target
    try:
        exact = target.read_bytes() == judged.planned.data
        return exact and files.judge_written(target) is not files.Written.UNCHANGED
    except OSError:
        return False


def _say_written(warn: Callable[[str], None], written: list[str]) -> None:
    """Say what a stopped run did write, so a person knows what a rerun will find."""
    if written:
        warn(f"already written in this run: {', '.join(written)}")


def run_service(
    description: Path,
    songs_root: Path,
    *,
    overwrite: bool,
    discard_edits: bool,
    echo: Callable[[str], None],
    warn: Callable[[str], None],
    count_pages: Callable[[Path], str | None],
    hymnal: str | None = None,
    no_hymnal: bool = False,
    measure: Measure | None = None,
    fit_note: str | None = None,
) -> int:
    """Build a service's files and write the ones that are missing or may be replaced.

    ``echo`` gets the results: the hymnal line, ``wrote ...``, "the same as this build" and
    the page counts. ``warn`` gets the notes, the stops and the errors; after the notes come
    what column fitting did to each Word file (when there is a ``measure``), and the notes
    about a line wider than its column last, under ``check the layout:``. The first line
    echoed is the hymnal used and where that choice came from, so a number that appears or
    is missing is never a surprise.

    Every file is built and judged before anything is written. A file that may not be
    replaced, a file that would be refused (Read-only), a lock file, and an unreadable file
    (a folder, a locked file; whatever the flags) each stop the run with nothing written. A
    shortcut that points elsewhere stops it without ``overwrite`` and is replaced, after a
    backup, with it. A file is replaced only if it still holds the bytes that were judged.
    After each write a Word file is recorded (spec section 7.2 says which files). A folder
    that cannot be listed stops the run like a lock file. Returns 0 when every file was
    written or was already the same, 1 on a stop.

    Raises:
        CommandError: The service cannot be read or built (from :func:`plan_service`).

    """
    plan = plan_service(
        description,
        songs_root,
        hymnal=hymnal,
        no_hymnal=no_hymnal,
        measure=measure,
        fit_note=fit_note,
    )
    echo(f"hymnal: {plan.hymnal.names} ({plan.hymnal.source})")
    for note in plan.notes:
        if not is_layout_note(note):
            warn(f"note: {note}")
    say_fitting(plan.files, warn)
    layout = [note for note in plan.notes if is_layout_note(note)]
    if layout:
        warn("check the layout:")
        for note in layout:
            warn(f"  {note}")
    return write_planned(
        plan.files,
        overwrite=overwrite,
        discard_edits=discard_edits,
        echo=echo,
        warn=warn,
        count_pages=count_pages,
        carry_to="the service description or the songs",
    )


def write_planned(
    planned: Sequence[Planned],
    *,
    overwrite: bool,
    discard_edits: bool,
    echo: Callable[[str], None],
    warn: Callable[[str], None],
    count_pages: Callable[[Path], str | None],
    carry_to: str,
) -> int:
    """Judge every planned file, then write the ones that are missing or may be replaced.

    This is the second half of :func:`run_service`, which says when it stops and what it
    prints; ``sheets large-print`` writes its file with it too. ``carry_to`` ends the advice
    about a file edited by hand: where the edits belong. Returns 0 when every file was written
    or was already the same, 1 on a stop.
    """
    judged = [judge(item) for item in planned]
    stops = [
        (item, reason)
        for item in judged
        if (reason := _blocked(item, overwrite, discard_edits, carry_to))
    ]
    if stops:
        for item, reason in stops:
            warn(reason)
            for line in _difference_lines(item):
                warn(line)
        warn("nothing was written")
        return 1
    to_write = [item for item in judged if item.state is not State.SAME]
    try:
        files.ensure_unlocked([item.planned.target for item in to_write])
    except files.FileSafetyError as error:
        warn(str(error))
        warn("nothing was written")
        return 1
    except OSError as error:
        warn(f"could not look for lock files in the folder: {error}")
        warn("nothing was written")
        return 1
    written: list[str] = []
    for item in judged:
        target, data = item.planned.target, item.planned.data
        try:
            if item.state is State.SAME:
                echo(_same_line(item))
            elif item.state is State.MISSING:
                files.write_new(target, data)
                echo(f"wrote {target.name}")
                written.append(target.name)
            else:
                backup = files.replace_with_backup(target, data, expected=item.existing)
                kept = f" (the old one is _backups/{backup.name})" if backup else ""
                echo(f"wrote {target.name}{kept}")
                written.append(target.name)
        except (files.FileSafetyError, OSError) as error:
            warn(f"stopped at {target.name}: {error}")
            _say_written(warn, written)
            return 1
        if _should_record(item):
            try:
                files.record_written(target, data)
            except files.FileSafetyError as error:
                warn(f"wrote {target.name}, but could not record it: {error}")
                _say_written(warn, written)
                return 1
    for item in judged:
        if item.planned.document is not None:
            name = item.planned.target.name
            counted = count_pages(item.planned.target)
            if counted is None:
                warn(f"{name}: no page count (OnlyOffice and LibreOffice gave none)")
            elif counted:
                echo(f"{name}: {counted}")
    return 0


def page_counts(docx: Path) -> str | None:
    """Return a file's page count as the user will see it, or None when nothing can draw it.

    OnlyOffice's count is given when OnlyOffice is installed, because that is where the
    file is opened and printed. LibreOffice's is given beside it when the two disagree, and
    alone, with a note, when OnlyOffice is missing. An engine that is missing, fails or
    cannot use the disk is skipped; this never raises, because it runs after the files were
    written.
    """
    counts: dict[render.Engine, int] = {}
    for engine in (render.Engine.ONLYOFFICE, render.Engine.LIBREOFFICE):
        try:
            counts[engine] = count_pages_with(docx, engine, quiet_removal=True)
        except (render.RenderError, OSError):
            continue
    only, libre = counts.get(render.Engine.ONLYOFFICE), counts.get(render.Engine.LIBREOFFICE)
    if only is None and libre is None:
        return None
    if only is None:
        return (
            f"{libre} pages in LibreOffice (OnlyOffice gave no count, so this may differ "
            "from what you print)"
        )
    if libre is not None and libre != only:
        return f"{only} pages in OnlyOffice ({libre} in LibreOffice)"
    return f"{only} pages in OnlyOffice"


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the service command's arguments to its parser."""
    parser.add_argument(
        "description", type=Path, metavar="<service.txt>", help="the service description"
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace an older build of a file, after copying it into _backups",
    )
    parser.add_argument(
        "--discard-edits",
        action="store_true",
        help="with --overwrite: also replace a file edited by hand (it is backed up first)",
    )
    parser.add_argument(
        "--hymnal",
        metavar="<code>[,<code>]",
        help="print hymnal numbers for this hymnal, such as TWC, or for several, such as "
        "TWC,GS (overrides the service description and the church's service-defaults.txt)",
    )
    parser.add_argument(
        "--no-hymnal",
        action="store_true",
        help="print no hymnal numbers, whatever the service description or defaults file says",
    )
    parser.add_argument(
        "--no-fit",
        action="store_true",
        help="build without column fitting (no page is drawn before the files are written)",
    )


def _run(args: argparse.Namespace) -> int:
    """Check the flags, find the Songs folder, and run the service command.

    Results go to standard output; stops, notes and errors go to standard error.
    """
    if args.discard_edits and not args.overwrite:
        raise CommandError("--discard-edits needs --overwrite")
    try:
        root = profile.songs_root()
    except ValueError as error:
        raise CommandError(str(error)) from error

    def warn(text: str) -> None:
        print(text, file=sys.stderr)

    with nullcontext((None, None)) if args.no_fit else chosen_measure(warn) as (measure, fit_note):
        return run_service(
            args.description,
            root,
            overwrite=args.overwrite,
            discard_edits=args.discard_edits,
            echo=print,
            warn=warn,
            count_pages=page_counts,
            hymnal=args.hymnal,
            no_hymnal=args.no_hymnal,
            measure=measure,
            fit_note=fit_note,
        )


COMMAND = Command(
    name="service",
    summary="build a Sunday's combined chords file, lyrics file and song shortcuts",
    description=(
        "Read a service description and write, in its folder, the combined chords file, the "
        "combined lyrics file and one shortcut per song. It never imports a song: a song "
        "with no song source stops it (a chart: song needs none unless the lyrics file must print "
        "its words). Nothing is replaced without --overwrite, and a file "
        "edited by hand is not replaced even with --overwrite alone: that needs "
        "--discard-edits too. A file that cannot be replaced (Read-only) stops the run before "
        "anything is written. Every replaced file, a shortcut that points elsewhere "
        "included, is first copied into _backups. Hymnal numbers are printed only "
        "when a hymnal is chosen, by the first of: --hymnal <code> or --no-hymnal; a "
        "'hymnal: <code>' line in the service description; a 'hymnal: <code>' line in a "
        "service-defaults.txt file in the service folder or the nearest folder above it; "
        "otherwise none. 'hymnal: none' turns numbers off at that level. Each of these places "
        "may list several hymnals, separated by commas; titles then carry the hymnal's "
        "acronym, as in (GS 517). A 'hymnal-acronym: GSC GS' line in service-defaults.txt "
        "sets the acronym printed for a hymnal code. A 'church: <name>' line in the description "
        "or the defaults file prints the name after the date; a line that starts with # in "
        "either file is a comment. A song line may carry the options "
        "'hymnal GS 517' (a number, with the hymnal if the service lists several) and "
        "'words V2-C' (the road map of the lyrics). The columns of the "
        "two combined files are fitted by drawing them (OnlyOffice, else LibreOffice) before "
        "they are written; --no-fit skips that, and a fitting that fails never stops the build."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
