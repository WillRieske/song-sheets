"""Read a service description into a :class:`~songsheets.service.model.Service` (section 4.4).

Each line is a kind (``date:``, ``readings-from:``, ``hymnal:``, ``church:``, ``song``,
``item``, ``reading``, ``lyrics-file:``), then its value, then options separated by `` | ``.
Blank lines are ignored, and so is a comment: a line whose first character after any white
space is ``#`` (a ``#`` later in a line is part of its text). Every fault in the text is
collected and reported together, each naming its line.
"""

from __future__ import annotations

import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from songsheets.chords import ChordError, Key, key_pitch, parse_key
from songsheets.service.hymnal import NONE, HymnalError, check_code, check_codes
from songsheets.service.model import (
    READING_HEADING,
    Paragraphs,
    Reading,
    Service,
    ServiceError,
    ServiceSection,
    SongEntry,
)

_HEADERS = ("date:", "readings-from:", "lyrics-file:", "hymnal:", "church:")
_KINDS = ("song", "item", "reading")
_COLON_OPTIONS = ("note:", "chart:", "text:")
_FLAGS = ("lyrics-heading", "no-key-change", "repeat-chorus", "not-in-lyrics")
"""The options that take no value."""
_SONG_OPTIONS = (
    "key",
    "arrangement",
    "capo",
    "note:",
    "chart:",
    "skip",
    "roadmap",
    "words",
    "hymnal",
    "no-key-change",
    "repeat-chorus",
)
_ITEM_OPTIONS = ("note:", "reading", "paragraphs", "text:", "lyrics-heading", "not-in-lyrics")
_READING_OPTIONS = ("paragraphs", "text:", "lyrics-heading", "not-in-lyrics")
# CRLF, CR and LF each end one line; a lone CR must, or the next line is read as an option.
_LINE_END = re.compile(r"\r\n|\r|\n")
_PROBLEM_LINE = re.compile(r"line ([0-9]+):")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
# [0-9], not \d: \d also matches other scripts' digits, which the paragraphs plan's
# notes.parse_range refuses, so both read a range by one rule; every number here is read so.
_PARAGRAPHS = re.compile(r"(?P<first>[0-9]+)(?:-(?P<last>[0-9]+))?(?:\s+@(?P<hash>\S*))?")
_HASH = re.compile(r"[0-9a-fA-F]{4}")
_SKIP_LAST = re.compile(r"skip last (?P<count>[0-9]+) songs?")
_CAPO_WORD = re.compile(r"\bcapo\b\s*(?P<count>[0-9]+)?", re.IGNORECASE)
_LOWEST_CAPO, _HIGHEST_CAPO = 1, 11
# A separator is " |" before a space or the line's end, so a trailing "|" is seen as one.
_SEPARATOR_AT = re.compile(r" \|(?= |$)")
_TRANSLATIONS = (
    "ESV",
    "CSB",
    "HCSB",
    "NIV",
    "NKJV",
    "KJV",
    "NASB",
    "NASB1995",
    "LSB",
    "NLT",
    "NET",
    "NRSV",
    "NRSVUE",
    "RSV",
    "AMP",
    "CEV",
    "GNT",
    "MSG",
    "ASV",
    "WEB",
)
"""The translation codes a reading may end with, in capitals; matched in any letter case."""


def _shown(value: str) -> str:
    """Return the first two words of ``value``, then ``...`` when there are more.

    A fault names what is wrong, not the line's text (section 7.1), so a message shows no
    more of a value than this.
    """
    words = value.split()
    return " ".join(words) if len(words) <= 2 else " ".join(words[:2]) + " ..."


_LONGEST_REFERENCE = 60


def _reference_shown(written: str) -> str:
    """Return a reading's reference in full, white space collapsed to single spaces.

    A reference is how the user recognizes the line, so it is not clipped to two words; one
    over 60 characters is no plausible reference, so it is cut there and ends with ``...``.
    """
    reference = " ".join(written.split())
    if len(reference) > _LONGEST_REFERENCE:
        return reference[:_LONGEST_REFERENCE] + "..."
    return reference


def _reading_name(reference: str, translation: str) -> str:
    """Return ``the reading``, the whole reference as written, then the translation code."""
    return f"the reading {_reference_shown(reference)} {translation}"


def _option_name(name: str) -> str:
    """Return an option's name; one glued to its value (``txt:Lorem``) ends at the colon."""
    head, colon, _ = name.partition(":")
    return head + colon


@dataclass
class _Reader:
    """The state of one pass over a description's lines."""

    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    headers: dict[str, tuple[int, str]] = field(default_factory=dict)
    items: list[SongEntry | ServiceSection] = field(default_factory=list)
    song_count: int = 0

    def fail(self, number: int, message: str) -> None:
        """Record a fault on line ``number``."""
        self.problems.append(f"line {number}: {message}")


def parse_description(text: str) -> Service:
    """Read a service description's text.

    Raises:
        ServiceError: The text has one or more faults; each is listed with its line number.

    """
    reader = _Reader()
    for number, raw in enumerate(_LINE_END.split(text.removeprefix("\ufeff")), start=1):
        if any(unicodedata.category(char) == "Cc" and char != "\t" for char in raw):
            # Checked before strip(), which would hide one at either end; no text is named.
            reader.fail(number, "holds a control character")
            continue
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        header = next((name for name in _HEADERS if line.startswith(name)), None)
        if header is not None:
            _header(reader, number, header, line[len(header) :].strip())
            continue
        kind, _, rest = line.partition(" ")
        if kind not in _KINDS:
            reader.fail(
                number,
                f"{kind!r} is not a kind of line; a line starts with date:, readings-from:, "
                "hymnal:, church:, song, item, reading or lyrics-file:",
            )
            continue
        # A first option with no name before it ("song | key D") has the separator at the start.
        parts = [
            part.strip()
            for part in _SEPARATOR_AT.split(" " + rest if rest.startswith("|") else rest)
        ]
        if kind == "song":
            _song(reader, number, parts)
        else:
            _section(reader, number, kind, parts)
    return _finish(reader)


def read_description(path: Path) -> Service:
    """Read a service description file: UTF-8, with or without a byte order mark.

    Raises:
        ServiceError: The file is not UTF-8 or has faults; each problem starts with the
            file's name.
        OSError: The file cannot be opened or read.

    """
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as error:
        raise ServiceError((f"{path.name}: not UTF-8 text",)) from error
    try:
        return parse_description(text)
    except ServiceError as error:
        raise ServiceError(
            tuple(f"{path.name}: {problem}" for problem in error.problems)
        ) from error


def _header(reader: _Reader, number: int, name: str, value: str) -> None:
    """Record a ``date:``, ``readings-from:``, ``lyrics-file:``, ``hymnal:`` or ``church:`` line."""
    if name in reader.headers:
        reader.fail(number, f"a second {name} line; the first is line {reader.headers[name][0]}")
        return
    # Kept even when empty, so the line is not also reported as missing.
    reader.headers[name] = (number, value)
    if not value:
        reader.fail(number, f"{name} has no value")
    elif name == "hymnal:" and value.strip().lower() != NONE:
        try:
            check_codes(value, "hymnal")
        except HymnalError as error:
            reader.fail(number, str(error))


def _options(
    reader: _Reader, number: int, kind: str, parts: list[str], allowed: tuple[str, ...]
) -> dict[str, str] | None:
    """Return a line's options by name, or ``None`` after recording each fault in them."""
    options: dict[str, str] = {}
    ok = True
    for part in parts:
        if not part:
            reader.fail(number, "an empty option after |")
            ok = False
            continue
        colon = next((name for name in _COLON_OPTIONS if part.startswith(name)), None)
        if colon is not None:
            name, value = colon, part[len(colon) :].strip()
        else:
            name, _, value = part.partition(" ")
            value = value.strip()
        if name not in allowed:
            reader.fail(
                number, f"{kind} lines take {', '.join(allowed)}; not {_option_name(name)!r}"
            )
            ok = False
        elif name in options:
            reader.fail(number, f"{name} is given twice")
            ok = False
        elif name in _FLAGS and value:
            reader.fail(number, f"{name} takes no value, not {_shown(value)!r}")
            ok = False
        elif name not in _FLAGS and not value:
            reader.fail(number, f"{name} has no value")
            ok = False
        else:
            options[name] = value
    return options if ok else None


def _song(reader: _Reader, number: int, parts: list[str]) -> None:
    """Record a ``song`` line; it is counted as a song even when it is faulty."""
    reader.song_count += 1
    name, *rest = parts
    if not name:
        reader.fail(number, "song has no song name")
        return
    options = _options(reader, number, "song", rest, _SONG_OPTIONS)
    if options is None:
        return
    keys = _keys(reader, number, options.get("key"))
    capo = _capo(reader, number, options.get("capo"))
    book, hymnal = _hymnal(reader, number, options.get("hymnal"))
    skip = tuple(part.strip() for part in options.get("skip", "").split(",") if part.strip())
    if "skip" in options and len(skip) != len(options["skip"].split(",")):
        reader.fail(number, f"skip {_shown(options['skip'])!r} has an empty section name")
    _chart_flags(reader, number, options, keys)
    note = options.get("note:")
    if note is not None and (match := _CAPO_WORD.search(note)) is not None:
        count = match.group("count") or "N"
        reader.warnings.append(
            f"line {number}: {name}: the note {_shown(note)!r} is printed as written and leaves "
            f"the key alone; the option `capo {count}` is what changes the chart"
        )
    reader.items.append(
        SongEntry(
            line=number,
            number=reader.song_count,
            name=name,
            keys=keys,
            arrangement=options.get("arrangement"),
            capo=capo,
            note=note,
            chart=options.get("chart:"),
            skip=skip,
            roadmap=options.get("roadmap"),
            hymnal=hymnal,
            hymnal_book=book,
            no_key_change="no-key-change" in options,
            repeat_chorus="repeat-chorus" in options,
            words=options.get("words"),
        )
    )


def _hymnal(reader: _Reader, number: int, value: str | None) -> tuple[str | None, str | None]:
    """Return the hymnal a ``hymnal`` option names, if any, and its number."""
    if value is None:
        return None, None
    *book, digits = value.split()
    if len(book) > 1 or not (digits.isascii() and digits.isdecimal()):
        reader.fail(
            number, f"hymnal takes a number, or a hymnal and a number, not {_shown(value)!r}"
        )
        return None, None
    if not book:
        return None, digits
    try:
        return check_code(book[0], "hymnal"), digits
    except HymnalError as error:
        reader.fail(number, str(error))
        return None, None


def _chart_flags(
    reader: _Reader, number: int, options: dict[str, str], keys: tuple[Key, ...]
) -> None:
    """Record a fault for ``no-key-change`` or ``repeat-chorus`` given with what it cannot join."""
    if "no-key-change" in options and len(keys) == 2:
        written = ",".join(key.name for key in keys)
        reader.fail(
            number,
            f"no-key-change takes one key, not {written!r}; write one key, or leave "
            "no-key-change out",
        )
    for flag in ("no-key-change", "repeat-chorus"):
        if flag in options and "chart:" in options:
            reader.fail(
                number,
                f"{flag} cannot go with chart:, which is pasted as it is; leave {flag} out, "
                "or leave chart: out to build the chart from the song source",
            )
    if "chart:" in options and "words" in options and "roadmap" in options:
        reader.fail(
            number,
            "roadmap cannot go with chart: and words, because it would order nothing; "
            "leave roadmap out",
        )


def _keys(reader: _Reader, number: int, value: str | None) -> tuple[Key, ...]:
    """Return the keys of a ``key`` option, recording a fault for a missing or wrong one."""
    if value is None:
        reader.fail(number, "song has no key option (key D, or key D,E for a key change)")
        return ()
    texts = tuple(part.strip() for part in value.split(","))
    if len(texts) > 2:
        reader.fail(number, f"key takes one key or two, not {_shown(value)!r}")
        return ()
    if "" in texts:
        reader.fail(number, f"key {_shown(value)!r} has an empty key")
        return ()
    keys: list[Key] = []
    for text in texts:
        try:
            # The message quotes the key, so a key of several words is checked as shown.
            keys.append(parse_key(text if len(text.split()) <= 2 else _shown(text)))
        except ChordError as error:
            reader.fail(number, f"key: {error}")
    if len(keys) == 2 and key_pitch(keys[0].major) == key_pitch(keys[1].major):
        reader.fail(
            number,
            f"key {_shown(value)!r} names one key twice ({keys[0].name} and {keys[1].name} "
            "share a chart key); a key change needs two different keys; for one key "
            f"throughout write key {keys[0].name} | no-key-change",
        )
        return ()
    return tuple(keys)


def _capo(reader: _Reader, number: int, value: str | None) -> int | None:
    """Return a ``capo`` option's fret, recording a fault for one that is not 1 to 11."""
    if value is None:
        return None
    digits = value.isascii() and value.isdecimal()
    if not digits or not _LOWEST_CAPO <= int(value) <= _HIGHEST_CAPO:
        reader.fail(
            number,
            f"capo takes a fret from {_LOWEST_CAPO} to {_HIGHEST_CAPO}, not {_shown(value)!r}",
        )
        return None
    return int(value)


def _section(reader: _Reader, number: int, kind: str, parts: list[str]) -> None:
    """Record an ``item`` line or a bare ``reading`` line."""
    value, *rest = parts
    if not value:
        reader.fail(number, f"{kind} has no {'heading' if kind == 'item' else 'reference'}")
        return
    allowed = _ITEM_OPTIONS if kind == "item" else _READING_OPTIONS
    options = _options(reader, number, kind, rest, allowed)
    if options is None:
        return
    heading = value if kind == "item" else READING_HEADING
    written = options.get("reading") if kind == "item" else value
    if "not-in-lyrics" in options:
        if "lyrics-heading" in options:
            reader.fail(number, "not-in-lyrics cannot go with lyrics-heading")
        if written is None:
            reader.fail(number, "not-in-lyrics needs a reading on the same line")
    if written is None:
        for name in ("paragraphs", "text:"):
            if name in options:
                reader.fail(number, f"{name} needs a reading on the same line")
        reading = None
    else:
        reading = _reading(reader, number, written, options)
        if reading is None:
            return
    reader.items.append(
        ServiceSection(
            line=number,
            heading=heading,
            note=options.get("note:"),
            reading=reading,
            lyrics_heading="lyrics-heading" in options,
            in_lyrics="not-in-lyrics" not in options,
        )
    )


def _reading(reader: _Reader, number: int, written: str, options: dict[str, str]) -> Reading | None:
    """Return the reading a line describes, or ``None`` after recording its faults."""
    reference, _, translation = written.rpartition(" ")
    reference = reference.rstrip()
    if not reference:
        reader.fail(
            number,
            f"the reading {_reference_shown(written)!r} needs a reference and then a translation "
            "(Psalm 1:1-2 ESV)",
        )
        return None
    translation = translation.upper()
    if translation not in _TRANSLATIONS:
        reader.fail(
            number,
            f"the reading {_reference_shown(written)!r} must end with a translation code, "
            "such as ESV or CSB (Psalm 1:1-2 ESV)",
        )
        return None
    name = _reading_name(reference, translation)
    given = options.get("paragraphs"), options.get("text:")
    if given == (None, None):
        reader.fail(number, f"{name} has neither paragraphs nor text:")
        return None
    if None not in given:
        reader.fail(number, f"{name} has both paragraphs and text:; give one")
        return None
    paragraphs = None
    if given[0] is not None:
        paragraphs = _paragraphs(reader, number, name, given[0])
        if paragraphs is None:
            return None
    return Reading(reference, translation, paragraphs=paragraphs, text=given[1])


def _paragraphs(reader: _Reader, number: int, name: str, value: str) -> Paragraphs | None:
    """Return a ``paragraphs`` option, or ``None`` after recording its fault."""
    match = _PARAGRAPHS.fullmatch(value)
    if match is None:
        reader.fail(number, f"{name}: paragraphs takes 4 or 4-6 and a hash, not {_shown(value)!r}")
        return None
    first = int(match.group("first"))
    last = int(match.group("last") or first)
    digest = match.group("hash")
    if first < 1:
        reader.fail(number, f"{name}: paragraphs are numbered from 1, not {_shown(value)!r}")
    elif last < first:
        reader.fail(number, f"{name}: paragraphs {first}-{last} run backwards")
    elif digest is None:
        reader.fail(
            number,
            f"{name}: paragraphs {_shown(value)} has no hash; copy it from `sheets paragraphs`",
        )
    elif _HASH.fullmatch(digest) is None:
        reader.fail(number, f"{name}: the hash @{digest} is not four hexadecimal digits")
    else:
        return Paragraphs(first, last, digest.lower())
    return None


def _finish(reader: _Reader) -> Service:
    """Check the description as a whole and return it, or raise every fault found."""
    day = _date(reader)
    lyrics_file, skip_last = _lyrics_file(reader)
    kept = reader.song_count - skip_last if lyrics_file else 0
    for item in reader.items:
        if isinstance(item, SongEntry) and item.words is not None and item.number > kept:
            reader.fail(
                item.line,
                "words asks for this song's words, and the lyrics-file: line leaves them out; "
                "change one of the two",
            )
    if reader.song_count == 0:
        reader.problems.append("the description lists no songs")
    readings_from = reader.headers.get("readings-from:")
    hymnal = reader.headers.get("hymnal:")
    church = reader.headers.get("church:")
    if readings_from is None:
        for item in reader.items:
            if isinstance(item, ServiceSection) and item.reading and item.reading.paragraphs:
                name = _reading_name(item.reading.reference, item.reading.translation)
                reader.fail(
                    item.line,
                    f"{name} uses paragraphs, but there is no readings-from: line",
                )
    if reader.problems or day is None:
        raise ServiceError(tuple(sorted(reader.problems, key=_line_of)))
    return Service(
        date=day,
        items=tuple(reader.items),
        readings_from=None if readings_from is None else readings_from[1],
        hymnal=None if hymnal is None else hymnal[1],
        lyrics_file=lyrics_file,
        skip_last=skip_last,
        warnings=tuple(reader.warnings),
        church=None if church is None else church[1],
    )


def _line_of(problem: str) -> int:
    """Return the line number a problem starts with, or a number past every line if none."""
    match = _PROBLEM_LINE.match(problem)
    return int(match.group(1)) if match else sys.maxsize


def _date(reader: _Reader) -> date | None:
    """Return the ``date:`` line's date, or ``None`` after recording its fault."""
    if "date:" not in reader.headers:
        reader.problems.append("the description has no date: line (date: 2026-01-04)")
        return None
    number, value = reader.headers["date:"]
    if not value:
        return None  # already reported as having no value
    if _DATE.fullmatch(value) is not None:
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    reader.fail(number, f"date: takes a date written 2026-01-04, not {_shown(value)!r}")
    return None


def _lyrics_file(reader: _Reader) -> tuple[bool, int]:
    """Return the ``lyrics-file:`` line as (a lyrics file is made, songs left off the end)."""
    if "lyrics-file:" not in reader.headers:
        return True, 0
    number, value = reader.headers["lyrics-file:"]
    if not value:
        # gremlin: pardon[equivalent] a fault is recorded, so parse_description raises; value unused
        return True, 0  # already reported as having no value
    if value == "none":
        return False, 0
    match = _SKIP_LAST.fullmatch(value)
    if match is None:
        reader.fail(number, f"lyrics-file: takes none or skip last N songs, not {_shown(value)!r}")
        # gremlin: pardon[equivalent] a fault is recorded, so parse_description raises; value unused
        return True, 0
    count = int(match.group("count"))
    if not 1 <= count <= reader.song_count:
        reader.fail(
            number,
            f"lyrics-file: skip last N songs takes N from 1 to {reader.song_count}, the number "
            f"of songs; not {count}",
        )
        # gremlin: pardon[equivalent] a fault is recorded, so parse_description raises; value unused
        return True, 0
    return True, count
