"""`sheets service`: build a Sunday's combined files and shortcuts from its description."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from songsheets import chordpro
from songsheets.commands import CommandError
from songsheets.compose import ComposeError, slide_lyrics
from songsheets.compose.combined import SectionPart, SongPart, combined_chords, combined_lyrics
from songsheets.compose.packet import packet_chart, pasted_chart
from songsheets.docx_io import Document, DocxError, read_docx, to_bytes
from songsheets.notes import NotesError, ParagraphRange, pick, read_notes, reading_hash
from songsheets.service.description import read_description
from songsheets.service.hymnal import Choice, HymnalError, choose, song_number
from songsheets.service.model import Reading, ServiceError, ServiceSection, SongEntry
from songsheets.service.resolve import (
    ResolvedService,
    ResolvedSong,
    combined_file_names,
    planned_shortcuts,
    resolve,
)
from songsheets.service.shortcuts import shortcut_bytes
from songsheets.service.songs import SongLookupError


@dataclass(frozen=True)
class Planned:
    """One file a run would write: where, its bytes, and its document when it is a Word file."""

    target: Path
    data: bytes
    document: Document | None
    shortcut_target: Path | None = None


@dataclass(frozen=True)
class Plan:
    """Everything a run would write, built in memory, and what the builds have to say."""

    files: tuple[Planned, ...]
    notes: tuple[str, ...]
    hymnal: Choice


def _number_for(
    entry: SongEntry, source: chordpro.Song, choice: Choice, notes: list[str]
) -> str | None:
    """Return the hymnal number to print for a song, or None (design section 4.4).

    With no hymnal chosen, nothing is printed, and a number typed on the service line is
    reported, not used. With one chosen, the service line's number comes first, then the
    song source's ``{meta: hymnal <CODE> <n>}`` line. A song with neither is not in the
    hymnal.
    """
    if choice.code is None:
        if entry.hymnal is not None:
            notes.append(
                f"song {entry.number}, {entry.name}: hymnal {entry.hymnal} is not printed, "
                f"because no hymnal is chosen ({choice.source})"
            )
        return None
    if entry.hymnal is not None:
        return entry.hymnal
    try:
        number = song_number(source, choice.code)
    except HymnalError as error:
        raise CommandError(f"song {entry.number}, {entry.name}: {error}") from error
    return number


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


def _song_part(
    song: ResolvedSong, in_lyrics_file: bool, choice: Choice, notes: list[str]
) -> SongPart:
    """Build one song's chart, and its slide lyrics when the lyrics file prints its words.

    A song with a number in the chosen hymnal is sung from the hymnal, so the lyrics file
    prints its title and number and not its words. The song part always carries the
    number, so that title-and-number line is printed even for a hymn in the skipped tail
    of ``lyrics-file: skip last N songs``: only the words follow ``skip last N``. A pasted
    chart is pasted as it is and is not given the number; a note says so.
    """
    entry = song.entry
    try:
        source = chordpro.read_file(song.source)
        number = _number_for(entry, source, choice, notes)
        print_words = in_lyrics_file and number is None
        if song.chart is not None:
            built = pasted_chart(read_docx(song.chart), song.chart.name)
            if number is not None:
                notes.append(
                    f"song {entry.number}, {entry.name}: the pasted chart is not given the "
                    "hymnal number"
                )
        else:
            cues = tuple(cue for cue in (entry.capo_cue, entry.note) if cue)
            built = packet_chart(
                source, entry.chart_keys, skip=entry.skip, hymnal=number, cues=cues
            )
        lyrics = None
        if print_words:
            lyrics = slide_lyrics(source, skip=entry.skip, with_license=False).document
    except (ComposeError, DocxError, chordpro.ChordProError, OSError) as error:
        raise CommandError(f"song {entry.number}, {entry.name}: {error}") from error
    notes.extend(f"song {entry.number}, {entry.name}: {note}" for note in built.notes)
    title = (source.title or "").strip() or entry.name
    return SongPart(replace(entry, name=title, hymnal=number), built.document, lyrics)


def _parts(
    resolved: ResolvedService, choice: Choice, notes: list[str]
) -> list[SectionPart | SongPart]:
    """Return the service's sections and songs in order, each built."""
    numbered: tuple[str, ...] | None = None
    if resolved.readings_from is not None:
        try:
            numbered = read_notes(resolved.readings_from).paragraphs
        except NotesError as error:
            raise CommandError(str(error)) from error
    with_words = {id(song) for song in resolved.lyrics_songs}
    parts: list[SectionPart | SongPart] = []
    for item in resolved.items:
        if isinstance(item, ServiceSection):
            reading = item.reading
            texts = _reading_paragraphs(reading, numbered) if reading is not None else ()
            parts.append(SectionPart(item, texts))
        else:
            parts.append(_song_part(item, id(item) in with_words, choice, notes))
    return parts


def plan_service(
    description: Path,
    songs_root: Path,
    *,
    hymnal: str | None = None,
    no_hymnal: bool = False,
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

    Raises:
        CommandError: The description, a song, the notes file, a reading or a shortcut cannot
            be used; the message names it.

    """
    description = description.absolute()
    try:
        service = read_description(description)
        resolved = resolve(service, songs_root, description.parent)
    except (ServiceError, SongLookupError, OSError) as error:
        raise CommandError(str(error)) from error
    try:
        choice = choose(
            flag=hymnal, no_flag=no_hymnal, described=service.hymnal, folder=description.parent
        )
    except HymnalError as error:
        raise CommandError(str(error)) from error
    notes = list(service.warnings)
    parts = _parts(resolved, choice, notes)
    names = combined_file_names(service.date)
    try:
        chords = combined_chords(service.date, parts).document
        planned = [Planned(description.parent / names.chords, to_bytes(chords), chords)]
        if service.lyrics_file:
            lyrics = combined_lyrics(service.date, parts).document
            planned.append(Planned(description.parent / names.lyrics, to_bytes(lyrics), lyrics))
    except (ComposeError, DocxError) as error:
        raise CommandError(str(error)) from error
    for shortcut in planned_shortcuts(resolved):
        try:
            data = shortcut_bytes(shortcut.target)
        except (ValueError, OSError) as error:
            raise CommandError(f"the shortcut to {shortcut.target.name}: {error}") from error
        planned.append(Planned(shortcut.path, data, None, shortcut.target))
    return Plan(tuple(planned), tuple(notes), choice)
