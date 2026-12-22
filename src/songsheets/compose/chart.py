"""Numbers charts and keyed charts (rules document section 2; spec 4.1, D12, D27)."""

from songsheets.chordpro import Line as SourceLine
from songsheets.chordpro import LineKind, Section, SectionKind, Song
from songsheets.chords import Chord, ChordError, check_key, relative_minor, to_letters, to_numbers
from songsheets.compose.chordline import (
    Spelling,
    chords_only_line,
    cue_line,
    holds_chords,
    lyric_lines,
    note_line,
)
from songsheets.compose.header import (
    closing_lines,
    missing_notes,
    page_setup,
    roadmap_line,
    title_lines,
    with_cues,
    with_hymnal,
)
from songsheets.compose.model import Built, ComposeError, PacketOptions
from songsheets.compose.roadmap import doubled_note, kept_roadmap
from songsheets.compose.sections import (
    dropped_notes,
    has_chords,
    section_names,
    sections,
    skipped_sections,
)
from songsheets.compose.text import check_text, cue_runs, is_blank, line_of, present, spacer
from songsheets.docx_io import Document, Line, Paragraph, Run
from songsheets.profile import CHART, MIN_CHORD_GAP_SPACES, SheetProfile

_LINE_SPACING = 240
"""Single line spacing, 0 pt after the paragraph (rules section 2)."""


def numbers_chart(
    song: Song, *, skip: tuple[str, ...] = (), key_change_columns: bool = True
) -> Built:
    """Build the numbers chart of ``song`` (rules section 2).

    Each section's chords are counted from the ``{key}`` above it. ``skip`` names sections to
    leave out (D27). A song that changes key prints the sections after the change in column
    two, unless ``key_change_columns`` is False (D12).

    Raises:
        ComposeError: the source has no chords, no ``{key}``, a key that is not a major key,
            a later ``{key}`` naming the key already in force, a chord that cannot be read, a
            ``skip`` name that matches nothing, or no title.

    """
    return _chart(song, None, skip, key_change_columns, CHART)


def keyed_chart(
    song: Song,
    keys: tuple[str, ...],
    *,
    skip: tuple[str, ...] = (),
    key_change_columns: bool = True,
) -> Built:
    """Build the keyed chart of ``song`` in ``keys`` (rules section 2; spec 4.1 key change).

    One key moves every ``{key}`` of the source by the same distance; two keys need a source
    with two ``{key}`` directives, the first for the sections before the change and the second
    for those after it.

    Raises:
        ComposeError: as :func:`numbers_chart`, and for a ``keys`` of no key or more than two,
            two keys on a source with one ``{key}``, or a move that gives no major key.

    """
    _check_key_count(keys)
    return _chart(song, keys, skip, key_change_columns, CHART)


def _check_key_count(keys: tuple[str, ...]) -> None:
    """Refuse a ``keys`` of no key or of more than two.

    Raises:
        ComposeError: ``keys`` is not one key, or two for a song that changes key.

    """
    if len(keys) not in (1, 2):
        raise ComposeError(
            f"--key {','.join(keys)}: give one key, or two for a song that changes key"
        )


def chart_keys(song: Song, keys: tuple[str, ...] | None) -> tuple[str, ...]:
    """Return the keys a keyed chart of ``song`` is built in, one per ``{key}``.

    ``None`` gives the source's own keys. One key moves every ``{key}`` by the same distance
    (``G`` on a source in D then E gives ``G, A``); two keys are used as given.

    Raises:
        ComposeError: as :func:`keyed_chart` for the same ``keys``.

    """
    found = source_keys(song)
    if keys is None:
        return found
    _check_key_count(keys)
    return tuple(key for key in _targets(found, keys) if key is not None)


def source_keys(song: Song) -> tuple[str, ...]:
    """Return the song's key, then each later ``{key}``, every one checked.

    A later ``{key}`` must change the key: one naming the key already in force (the same
    pitch, however spelled) has no key-change cue to print, so it is an error (decision 6).

    Raises:
        ComposeError: no ``{key}``, a key that is not a major key, or a later ``{key}`` naming
            the key already in force.

    """
    keys: list[tuple[str | None, str | None]] = [(None, song.key)]
    keys += [(section.label, section.key) for section in sections(song) if section.key is not None]
    checked: list[str] = []
    for label, key in keys:
        if key is None:
            raise ComposeError("the song source has chords but no {key}")
        try:
            checked.append(check_key(key))
        except ChordError as error:
            raise ComposeError(f"{{key: {key}}}: {error}") from error
        if label is not None and _PITCH[checked[-1]] == _PITCH[checked[-2]]:
            raise ComposeError(
                f"{label}: {{key: {key}}} names the key already in force, so there is no key change"
            )
    return tuple(checked)


def _targets(found_keys: tuple[str, ...], keys: tuple[str, ...] | None) -> tuple[str | None, ...]:
    """Return the key each source key is written in; None throughout for numbers."""
    if keys is None:
        return (None,) * len(found_keys)
    try:
        wanted = [check_key(key) for key in keys]
    except ChordError as error:
        raise ComposeError(f"--key {','.join(keys)}: {error}") from error
    if len(wanted) == 2:
        if len(found_keys) != 2:
            raise ComposeError(
                f"--key {','.join(keys)}: two keys need a song source with two {{key}} "
                f"directives, and this one has {len(found_keys)}"
            )
        return tuple(wanted)
    first = found_keys[0]
    return tuple(_moved(key, first, wanted[0]) for key in found_keys)


def _moved(key: str, first: str, target: str) -> str:
    """Return ``key`` moved by the distance from ``first`` to ``target``, keeping spelling."""
    root = to_letters(to_numbers(Chord(key), first), target).root
    try:
        return check_key(root)
    except ChordError as error:
        raise ComposeError(
            f"--key {target}: moving the source's {{key: {key}}} as far gives {root}, "
            "which is not a key the charts are written in"
        ) from error


_PITCH = {
    "C": 0,
    "Db": 1,
    "D": 2,
    "Eb": 3,
    "E": 4,
    "F": 5,
    "F#": 6,
    "Gb": 6,
    "G": 7,
    "Ab": 8,
    "A": 9,
    "Bb": 10,
    "B": 11,
}
"""Half steps above C of each key in ``chords.KEYS`` (``chords`` keeps its pitch helper private)."""

_STEPS = {
    1: "up a half step",
    2: "up a whole step",
    10: "down a whole step",
    11: "down a half step",
}
"""The distances a numbers chart's key-change cue names in words (decision 6)."""


def _cue_keys(targets: tuple[str | None, ...], minor: tuple[bool, ...]) -> tuple[str | None, ...]:
    """Return the key each key-change cue names: the target, or its relative minor.

    ``minor`` holds one flag per key the caller asked for (the caller has checked the
    count); a single flag applies to every target (one key moving a two-key source).
    Empty, or a numbers chart, keeps the targets.
    """
    if not minor:
        return targets
    assert len(minor) in (1, len(targets))  # packet_chart checks the count
    flags = minor if len(minor) == len(targets) else (minor[0],) * len(targets)
    return tuple(
        relative_minor(target) if flag and target is not None else target
        for target, flag in zip(targets, flags, strict=True)
    )


def _modulate_cue(old: str, new: str, target: str | None) -> str:
    """Return the cue of the first section printed in a new key (rules 2.4; decision 6).

    A keyed chart (``target`` set) names the key it is written in: ``modulate to A``. A
    numbers chart (``target`` None) names the distance from the source's ``old`` key, the one
    last printed, to its ``new`` one, because it is played in any key: ``modulate up a whole
    step``.
    """
    if target is not None:
        return f"modulate to {target}"
    distance = (_PITCH[new] - _PITCH[old]) % 12
    if distance in _STEPS:
        return f"modulate {_STEPS[distance]}"
    if distance <= 6:
        return f"modulate up {distance} half steps"
    return f"modulate down {12 - distance} half steps"


def _chart(
    song: Song,
    keys: tuple[str, ...] | None,
    skip: tuple[str, ...],
    columns: bool,
    sheet: SheetProfile,
    packet: PacketOptions | None = None,
) -> Built:
    """Build a numbers chart (``keys`` None) or a keyed chart."""
    if not has_chords(song):
        raise ComposeError(
            "the song source has no chords, so it has no chart; build a lyrics sheet instead"
        )
    found_keys = source_keys(song)
    targets = _targets(found_keys, keys)
    cue_keys = _cue_keys(targets, packet.minor if packet is not None else ())
    skipped = skipped_sections(song, skip)
    notes = missing_notes(song)
    notes.extend(dropped_notes(song, skipped))
    doubled = doubled_note(song, skipped)
    if doubled is not None:
        notes.append(doubled)
    header = title_lines(song, sheet, authors_break_italic=False)
    if packet is not None and packet.hymnal is not None:
        header = with_hymnal(header, packet.hymnal, sheet)
    roadmap = kept_roadmap(song, skipped)
    if present(song.roadmap) is None:
        notes.append("no {x_roadmap}: the road map is left out")
    if present(song.tempo) is None:
        notes.append("no {tempo}: the tempo is left out")
    top = roadmap_line(roadmap, song.tempo, sheet, numbers=keys is None)
    if packet is not None and packet.cues:
        top = with_cues(top, packet.cues, sheet)
    if top is not None:
        header.append(top)
    header.append(spacer(sheet))
    first, second, lead = _body(song, found_keys, targets, cue_keys, skipped, columns, sheet, notes)
    paragraphs = [header + first]
    if second:
        if not is_blank(paragraphs[0][-1]):
            paragraphs[0].append(spacer(sheet))
        level = [Line((), line.runs[0].size) for line in header if not is_blank(line)]
        level += [Line((), sheet.body_pt) for _ in range(lead)]
        paragraphs.append([*level, spacer(sheet), *second])
    paragraphs[-1] = closing_lines(paragraphs[-1], song, sheet, with_license=packet is None)
    document = Document(
        paragraphs=tuple(
            Paragraph(
                tuple(lines),
                column_break_before=number > 0,
                spacing_after=0,
                line_spacing=_LINE_SPACING,
            )
            for number, lines in enumerate(paragraphs)
        ),
        page=page_setup(sheet),
        default_size=sheet.cue_pt or sheet.body_pt,
    )
    return Built(document, tuple(notes))


WORDS_BEFORE_LABEL = "words before the first section label, printed with no label"
"""The note for a chart whose source has words outside any section (decision 11)."""


def _words_after(name: str) -> str:
    """Return the note for words after the last section, ``name`` (decision 11)."""
    return f"words after {name} are printed with no label"


def _words_between(before: str, after: str) -> str:
    """Return the note for words between two sections, named by position (decision 11)."""
    return f"words between {before} and {after} are printed with no label"


def _body(
    song: Song,
    found_keys: tuple[str, ...],
    targets: tuple[str | None, ...],
    cue_keys: tuple[str | None, ...],
    skipped: frozenset[int],
    columns: bool,
    sheet: SheetProfile,
    notes: list[str],
) -> tuple[list[Line], list[Line], int]:
    """Return the lines of column one, of column two, and the count of lines before a label.

    ``cue_keys`` is the key each key-change cue names (``targets``, or their minor form).

    Column two is empty unless a section printed is in another key than the one printed before
    it (a skipped section counts for nothing) and ``columns`` is True. The first section
    printed is never a change, whatever key it is in. The count is the
    number of lines (intro notes) printed before the first section label, which column two
    lines up with (rules 2.4, item 1c).
    """
    names = section_names(song)
    labels = tuple(section.label for section in sections(song))
    first: list[Line] = []
    second: list[Line] = []
    current = first
    key_number = 0
    printed_key: str | None = None
    position = 0
    lead = 0
    labeled = False
    words_noted = False
    between = False
    loose = 0
    for item in song.body:
        if isinstance(item, Section):
            index = position
            position += 1
            if between:
                notes.append(_words_between(names[index - 1], names[index]))
                between = False
            if item.key is not None:
                key_number += 1
            if index in skipped:
                continue
            modulate: str | None = None
            if printed_key is not None and _PITCH[found_keys[key_number]] != _PITCH[printed_key]:
                modulate = _modulate_cue(printed_key, found_keys[key_number], cue_keys[key_number])
                if columns and current is first:
                    current = second
            printed_key = found_keys[key_number]
            spelling = Spelling(found_keys[key_number], targets[key_number])
            current.extend(_section(item, spelling, sheet, modulate, labels, names[index], notes))
            labeled = True
        else:
            spelling = Spelling(found_keys[key_number], targets[key_number])
            loose += 1
            printed = _loose(item, spelling, sheet, labels, loose, notes)
            current.extend(printed)
            if not labeled:
                lead += len(printed)
                if item.kind is LineKind.LYRIC and item.lyric.strip(" |") and not words_noted:
                    notes.append(WORDS_BEFORE_LABEL)
                    words_noted = True
            elif item.kind is LineKind.LYRIC and item.lyric.strip(" |"):
                between = True
    if between:
        notes.append(_words_after(names[position - 1]))
    return first, second, lead


def _section(
    section: Section,
    spelling: Spelling,
    sheet: SheetProfile,
    modulate: str | None,
    labels: tuple[str, ...],
    name: str,
    notes: list[str],
) -> list[Line]:
    """Return a section: its label line with any cue, its lines, then a spacer (rules 2.3).

    ``modulate`` is the key-change cue of the first section in a new key, else None.
    """
    body = sheet.body_pt
    lines = list(section.lines)
    cues = [] if modulate is None else [modulate]
    if lines and lines[0].kind is LineKind.COMMENT and not holds_chords(lines[0].text):
        check_text(lines[0].text, f"{name}, line 1")
        cues.append(lines.pop(0).text)
    label = [Run(section.label, body, bold=True)]
    if cues:
        label.append(Run(" " * MIN_CHORD_GAP_SPACES, body, bold=True))
        label.extend(cue_runs("; ".join(cues), sheet.cue_pt or body))
    printed = [line_of(label, body, break_bold=True)]
    for number, line in enumerate(lines, start=1):
        where = f"{name}, line {number + (len(section.lines) - len(lines))}"
        if section.kind is SectionKind.READING and line.kind is LineKind.LYRIC:
            check_text(line.lyric, where)
            printed.append(line_of([Run(" ".join(line.lyric.split()), body)], body))
        else:
            printed.extend(_line(line, spelling, sheet, labels, where, notes))
    printed.append(spacer(sheet))
    return printed


def _loose(
    line: SourceLine,
    spelling: Spelling,
    sheet: SheetProfile,
    labels: tuple[str, ...],
    number: int,
    notes: list[str],
) -> list[Line]:
    """Return a line written outside any section: a note, or chords and words with no label.

    ``number`` counts the lines outside the sections from 1; errors and notes name it.
    """
    where = f"item {number} outside the sections"
    if line.kind is LineKind.COMMENT:
        return [note_line(line.text, spelling, sheet, labels, where)]
    return _line(line, spelling, sheet, labels, where, notes)


def _line(
    line: SourceLine,
    spelling: Spelling,
    sheet: SheetProfile,
    labels: tuple[str, ...],
    where: str,
    notes: list[str],
) -> list[Line]:
    """Return the printed lines of one source line inside a section."""
    if line.kind is LineKind.LYRIC:
        return list(lyric_lines(line, spelling, sheet, where, notes))
    if line.kind is LineKind.CHORDS_ONLY:
        return [chords_only_line(line, spelling, sheet, where, notes)]
    if line.kind is LineKind.COMMENT:
        if holds_chords(line.text):
            return [note_line(line.text, spelling, sheet, labels, where)]
        check_text(line.text, where)
        return [cue_line(line.text, sheet)]
    notes.append(f"{where}: {line.text} is not printed")
    return []
