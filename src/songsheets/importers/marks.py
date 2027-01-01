"""Put a chart's chords and cues on the letters of its lyric (spec section 5, rules 8 and 11).

Each chord goes to the letter nearest its position; a chord exactly between two letters goes
to the earlier one; a chord on a place where no syllable can start then moves to the nearest
syllable start (:mod:`songsheets.importers.syllables`, spec section 1). A chord that starts left
of the first letter, over the line's indent, is a lead-in. A chord, bar or cue past the end
of the words keeps its distance from the last letter's right edge, in whole spaces (spec
section 6), so each later mark is measured from the words,
not from the mark before it; a mark at the build's minimum gap after the mark before it is
written as close as the source allows, which the build then pushes back out (``lorem  [A] [E]
| [D]``). An end-of-line cue on the lyric line comes after every mark, counted from the last
mark, bar or word by the spaces typed, and keeps its ``^``.
The words are cleaned by :func:`clean_lyric`.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from songsheets.chordpro import ChordMark, Line, LineKind
from songsheets.chords import (
    ChordError,
    format_chord,
    parse_letters,
    parse_numbers,
    to_letters,
)
from songsheets.importers.lines import SourceLine
from songsheets.importers.lyric import clean_lyric
from songsheets.importers.result import (
    NoteList,
    SongImportError,
    has_brackets,
    note_parenthesized,
    parenthesized,
)
from songsheets.importers.syllables import corrected, word_bounds
from songsheets.profile import MIN_CHORD_GAP_SPACES, TIGHT_CHORD_GAP_SPACES

_BAR = re.compile(r"\|+")
_REPEAT = re.compile(r"\(?(?:x\d+|\d+x)\)?", re.IGNORECASE)
_CUE_ON_LYRIC = re.compile(r"\s[}^]")
_CARET = re.compile(r"(?<=.)\^")
_DOTS = re.compile(rf"(?:\.{{3,}}|{chr(0x2026)})+")
_TRAILING_DOTS = re.compile(f"{_DOTS.pattern}$")


def _reads(word: str) -> bool:
    """Return whether ``word`` is a chord name as written, in letters or in numbers."""
    for parse in (parse_letters, parse_numbers):
        try:
            parse(word)
        except ChordError:
            continue
        return True
    return False


def chord_word(word: str) -> str:
    """Return ``word`` with a ``^`` inside it and trailing dots dropped, when a chord is left.

    The user's text files write a superscript as ``5^7`` and trail a chord with ``...`` (or the
    one-character form). A ``^`` that starts the word is a cue's, so ``^7`` stays. A word that
    is no chord once they are dropped comes back as it was.
    """
    plain = _CARET.sub("", _TRAILING_DOTS.sub("", word))
    return plain if plain != word and _reads(plain) else word


def is_dots(word: str) -> bool:
    """Return whether ``word`` is only dots: ``...`` or the one-character form."""
    return _DOTS.fullmatch(word) is not None


def is_chord(word: str) -> bool:
    """Return whether ``word`` is a chord name, in letters or in numbers."""
    return _reads(chord_word(word))


def is_chord_line_word(word: str) -> bool:
    """Return whether ``word`` can stand on a chord line: a chord, a bar, a repeat mark or dots."""
    return (
        is_chord(word)
        or _BAR.fullmatch(word) is not None
        or _REPEAT.fullmatch(word) is not None
        or is_dots(word)
    )


def _ordinal(number: int) -> str:
    """Return ``number`` as an ordinal: ``1st``, ``2nd``, ``3rd``, ``4th``, ``11th``."""
    if number % 100 in (11, 12, 13):
        return f"{number}th"
    return f"{number}{({1: 'st', 2: 'nd', 3: 'rd'}).get(number % 10, 'th')}"


@dataclass(frozen=True)
class Spelling:
    """How a chart writes its chords: in numbers counted from ``key``, or in letters."""

    numbers: bool
    key: str

    def name(self, word: str, number: int, position: int) -> str:
        """Return the song source's letter name for a chord written as ``word`` on line ``number``.

        ``position`` counts the item from 1 along the chord line.

        Raises:
            SongImportError: ``word`` is not a chord of the chart's kind; the message names the
                line and the item's place on it, never the word.

        """
        try:
            if self.numbers:
                return format_chord(to_letters(parse_numbers(chord_word(word)), self.key))
            return format_chord(parse_letters(chord_word(word)))
        except ChordError:
            raise SongImportError(
                f"line {number}: the {_ordinal(position)} item on the chord line is not a chord"
            ) from None

    def reads(self, word: str) -> bool:
        """Return whether ``word`` is a chord in this chart's own spelling (letters or numbers)."""
        try:
            (parse_numbers if self.numbers else parse_letters)(chord_word(word))
        except ChordError:
            return False
        return True


@dataclass(frozen=True)
class Token:
    """A chord, bar or cue on a line, with where it starts and ends."""

    text: str
    start: int
    end: int
    kind: Literal["chord", "bar", "cue"]
    position: int = 0
    """Where the item stands on its chord line, counting from 1 (0 for a cue on a lyric line)."""
    superscript: bool = False
    """Whether a cue has a superscript character (the ``nd`` of ``2nd``); never a chord."""


def _cue_has_brackets(token: Token) -> bool:
    """Return whether a cue or bar holds a square bracket (its braces are kept)."""
    return token.kind != "chord" and ("[" in token.text or "]" in token.text)


def _annotation(text: str) -> str:
    """Return a cue as annotation text: no leading ``^``, brackets as parentheses."""
    return text.removeprefix("^").strip().replace("[", "(").replace("]", ")")


def chord_tokens(line: SourceLine) -> list[Token]:
    """Return the chords, bars and cues of a chord line in order.

    A stretch of italic text, spaces inside it included, is one cue; so is a repeat mark
    (``x2``). A chord is given without a ``^`` inside it or trailing dots (:func:`chord_word`);
    a word of dots alone is no token.
    """
    text, styles, xs = line.text, line.styles, line.xs
    tokens: list[Token] = []
    position = 0
    while position < len(text):
        if text[position].isspace():
            position += 1
            continue
        end = position
        if styles[position].italic:
            while end < len(text) and (styles[end].italic or text[end].isspace()):
                end += 1
            stop = end
            while text[stop - 1].isspace():
                stop -= 1
            tokens.append(
                Token(
                    text[position:stop],
                    xs[position],
                    xs[stop],
                    "cue",
                    position=len(tokens) + 1,
                    superscript=any(style.superscript for style in styles[position:stop]),
                )
            )
        else:
            while end < len(text) and not text[end].isspace() and not styles[end].italic:
                end += 1
            word = chord_word(text[position:end])
            if is_dots(word):
                position = end
                continue
            kind: Literal["chord", "bar", "cue"] = "chord"
            if _BAR.fullmatch(word):
                kind = "bar"
            elif _REPEAT.fullmatch(word):
                kind = "cue"
            tokens.append(
                Token(
                    word,
                    xs[position],
                    xs[end],
                    kind,
                    position=len(tokens) + 1,
                    superscript=kind == "cue" and any(s.superscript for s in styles[position:end]),
                )
            )
        position = end
    return tokens


def _note_dots(line: SourceLine, notes: NoteList, where: str) -> None:
    """Note once a chord line that had dots dropped from it (:func:`chord_word`)."""
    for found in re.finditer(r"\S+", line.text):
        word = found.group()
        if line.styles[found.start()].italic or _TRAILING_DOTS.search(word) is None:
            continue
        if is_dots(word) or chord_word(word) != word:
            notes.left_out(f"{where}: trailing dots were left out")
            return


def _words_and_cue(line: SourceLine) -> tuple[int, Token | None]:
    """Return where a lyric line's words end and the cue after them, if any.

    The cue is the italic text at the end of the line, or text after a space that starts with
    ``}`` (a repeat brace) or ``^`` (a cue that points at one place).
    """
    text, styles = line.text, line.styles
    end = len(text)
    while end > 0 and (text[end - 1].isspace() or styles[end - 1].italic):
        end -= 1
    marker = _CUE_ON_LYRIC.search(text, 0, end)
    if marker is not None:
        end = marker.start() + 1
    cue_start = end
    while cue_start < len(text) and text[cue_start].isspace():
        cue_start += 1
    words_end = len(text[:end].rstrip())
    if cue_start >= len(text):
        return words_end, None
    cue = text[cue_start:].rstrip()
    token = Token(
        cue,
        line.xs[cue_start],
        line.xs[cue_start + len(cue)],
        "cue",
        superscript=any(style.superscript for style in styles[cue_start : cue_start + len(cue)]),
    )
    return words_end, token


def _spaces(distance: int, space: int, least: int) -> int:
    """Return ``distance`` in whole spaces, a half rounded down, and at least ``least``."""
    return max(least, (2 * distance + space - 1) // (2 * space)) if distance > 0 else least


def _end_cue(text: str) -> str:
    """Return an end-of-line cue as annotation text: its ``^`` or ``}`` kept, no brackets."""
    return text.strip().replace("[", "(").replace("]", ")")


@dataclass
class _Tail:
    """The marks past a line's words, written at their distance from the last letter.

    ``text`` is the lyric so far, padded with spaces up to each mark; ``free`` is the first
    index right of every mark and bar written (the end of the words at the start).
    """

    text: str
    space: int
    marks: list[ChordMark] = field(default_factory=list)
    base: int = field(init=False)
    free: int = field(init=False)
    started: bool = False
    after_bar: bool = False

    def __post_init__(self) -> None:
        """Remember where the words end."""
        self.base = self.free = len(self.text)

    def add(self, token: Token, name: str, distance: int, gap: int | None) -> None:
        """Write one chord, bar or chord-line cue past the words (spec section 6).

        ``distance`` is from the last letter's right edge to the token's left edge; ``gap``
        is from the right edge of the mark before it (a lead-in chord included), or None
        when nothing stands before it.
        """
        count = _spaces(distance, self.space, 0)
        minimum = TIGHT_CHORD_GAP_SPACES if self.started else MIN_CHORD_GAP_SPACES
        if gap is not None and gap <= minimum * self.space:
            # At the build's minimum gap the build puts the mark back where it was, so it
            # is written as close as the source allows, never right of where it is.
            if self.started:
                count = self.free + (1 if self.after_bar else 0) - self.base
            else:
                count = max(0, distance // self.space)
        if token.kind == "bar":
            count = max(count, 1)
        index = self.base + count
        if self.started:
            index = max(index, self.free)
        self.text += " " * (index - len(self.text))
        if token.kind == "bar":
            self.text += token.text
            self.free = index + len(token.text)
        else:
            self.marks.append(ChordMark(index, name, annotation=token.kind != "chord"))
            self.free = index + 1
        self.started = True
        self.after_bar = token.kind == "bar"

    def add_end_cue(self, text: str, typed: int) -> None:
        """Write an end-of-line cue ``typed`` spaces after the last mark, bar or word."""
        after_mark = self.started and not self.after_bar
        start = self.free - 1 if after_mark else self.free
        index = start + (max(typed, 1) if after_mark else typed)
        self.text += " " * (index - len(self.text))
        self.marks.append(ChordMark(index, _end_cue(text), annotation=True))


def _nearest(places: Sequence[int], xs: Sequence[int], start: int) -> int:
    """Return the place whose x is nearest ``start``; a tie goes to the earlier place."""
    return min(places, key=lambda place: (abs(xs[place] - start), place))


def _place_of(start: int, raw: str, xs: Sequence[int], places: Sequence[int]) -> int:
    """Return the letter a chord starting at ``start`` stands over (:func:`_nearest`).

    A chord that starts within the drawn width of a word's last letter or digit stands over that
    letter, even when it is nearer the punctuation after it; one that starts at or past the
    punctuation's own left edge stands over the punctuation.
    """
    place = _nearest(places, xs, start)
    before = place - 1
    if (
        place < len(raw)
        and not raw[place].isalnum()
        and before >= 0
        and raw[before].isalnum()
        and xs[before] <= start < xs[place]
    ):
        return before
    return place


def _next_word(raw: str, index: int, last: int) -> int:
    """Return the index of the first letter of the next word, or ``last`` when there is none."""
    _, end = word_bounds(raw, index)
    while end < last and not raw[end].isalnum():
        end += 1
    return min(end, last)


NOTE_REACH = 0.4
"""How far along its last letter a later plain chord starts, as a share of the letter's drawn
width, before the import notes that it may belong to the next word. Chords are wide, so tight
spacing draws a chord over the end of the word before the one it belongs to. The user judged
real cases (2026-12-22): plain chords from 0.41 to 0.62 were right where they stood or could
go either way, so they stay and are noted; a slash chord there always belonged to the next word."""

_OPENING = frozenset("([{\"'\u201c\u2018\u00ab")


def _has_bass(word: str) -> bool:
    """Return whether ``word`` is a chord with a bass note after a slash (``D/F#``, ``4/2``)."""
    for parse in (parse_letters, parse_numbers):
        try:
            return parse(chord_word(word)).bass is not None
        except ChordError:
            continue
    return False


def _next_free(
    raw: str,
    tokens: Sequence[Token],
    settled: Sequence[int],
    places: Sequence[int],
    i: int,
    last: int,
) -> int | None:
    """Return the first letter of the word after chord ``i``'s word, when a chord may go there.

    That is when the line has such a word, no other chord stands on its first letter, and no
    punctuation stands between the two words (after the word's last letter, or alone between them:
    a comma, a dash or a closing quote falls in the breath between the words). An opening quote or
    parenthesis of the next word is not between them. Otherwise ``None``.
    """
    start, end = word_bounds(raw, places[i])
    following = _next_word(raw, places[i], last)
    if following >= last:
        return None
    taken = any(
        tokens[j].kind == "chord" and following in (places[j], settled[j])
        for j in range(len(tokens))
        if j != i
    )
    lastletter = max((j for j in range(start, end) if raw[j].isalnum()), default=start)
    breath = bool(raw[lastletter + 1 : end]) or any(
        not (char.isspace() or char in _OPENING) for char in raw[end:following]
    )
    return None if taken or breath else following


def _held(
    raw: str,
    xs: Sequence[int],
    tokens: Sequence[Token],
    settled: Sequence[int],
    places: Sequence[int],
    i: int,
    last: int,
) -> Literal["no", "yes", "unsure", "next"]:
    """Say whether chord ``i`` holds the word an earlier chord started (the user's rule).

    A word can start on one chord and change chord before it is done, as a held vowel takes a
    second chord. The later chord then stays where it is, where no syllable can start (``"yes"``).
    It holds when the chord before it (bars and cues are not chords) stands, once settled, on the
    same word, and it is over a letter of that word or before its last letter or digit. A chord
    over the punctuation after the last letter is past the word (``"no"``).

    One exception: a passing bass chord falls on the next short syllable, and tight spacing draws
    it over the end of the word before. So a slash chord over the word's last letter or digit,
    wherever on the letter it starts, belongs to the next word's first letter (``"next"``) when
    :func:`_next_free` finds a place there. A plain chord there stays, and from :data:`NOTE_REACH`
    of the letter's drawn width on it may belong to the next word too (``"unsure"``, for a note).

    Only a chord that rule 1 would move is asked: a chord on a place where a syllable can start
    (the last letter of ``holy`` or ``magna``) never moves, so neither exception reaches it.
    """
    before = i - 1
    while before >= 0 and tokens[before].kind != "chord":
        before -= 1
    if before < 0:
        return "no"
    start, end = word_bounds(raw, places[i])
    if not start <= settled[before] < end:
        return "no"
    if places[i] >= end or not any(char.isalnum() for char in raw[places[i] : end]):
        return "no"
    letter = places[i]
    if any(char.isalnum() for char in raw[letter + 1 : end]):
        return "yes"
    following = _next_free(raw, tokens, settled, places, i, last)
    if following is None:
        return "yes"
    if _has_bass(tokens[i].text):
        return "next"
    reach = tokens[i].start - xs[letter] >= NOTE_REACH * (xs[letter + 1] - xs[letter])
    return "unsure" if reach else "yes"


def _free(
    settled: Sequence[int],
    tokens: Sequence[Token],
    places: Sequence[int],
    i: int,
    place: int,
    last: int,
) -> bool:
    """Return whether chord ``i`` may stand on ``place``: after the mark before it, before the next.

    The bars just before a chord go with it, so they never block it.
    """
    before = i - 1
    while before >= 0 and tokens[before].kind == "bar":
        before -= 1
    floor = settled[before] if before >= 0 else -1
    ceiling = places[i + 1] if i + 1 < len(tokens) else last + 1
    return floor < place < ceiling or place == last == ceiling


def _has_room(settled: Sequence[int], places: Sequence[int], i: int, held_chords: set[int]) -> bool:
    """Return whether bar ``i``, just before a held chord, can stay where it was typed.

    It can when it stands after the mark before it and before the held chord. A bar with no room
    goes with the chord.
    """
    if i + 1 not in held_chords:
        return False
    return (i == 0 or settled[i - 1] < places[i]) and places[i] < settled[i + 1]


def _settle_places(
    raw: str, xs: Sequence[int], tokens: Sequence[Token], places: Sequence[int], last: int
) -> tuple[list[int], int, int]:
    """Move chords and bars off places no syllable starts at (spec section 1).

    ``places`` holds each token's letter, or ``last`` for one past the words. Returns the new
    places, how many chords moved, and how many chords were left at the end of a word that may
    belong to the next one (:func:`_held`).
    """
    settled = list(places)
    moved = unsure = 0
    held_chords: set[int] = set()
    for i, token in enumerate(tokens):
        if token.kind != "chord" or places[i] >= last:
            continue
        fix = corrected(raw[:last], places[i])
        if fix is None:
            continue
        held = _held(raw, xs, tokens, settled, places, i, last)
        if held == "next":
            # A passing bass chord belongs to the next word's first letter, never to the
            # last syllable of its own word.
            place = _next_word(raw, places[i], last)
            if _free(settled, tokens, places, i, place, last):
                settled[i] = place
                moved += 1
            continue
        if held != "no":
            unsure += held == "unsure"
            held_chords.add(i)
            continue
        options = [fix.last]
        if fix.next_word:
            following = _next_word(raw, places[i], last)
            # In the last word of the line the chord never leaves the line.
            if following < last:
                options.append(following)
        elif raw[places[i]] != "-":
            # Before the word's first vowel: its own start, or the next word when that is
            # nearer by drawn distance and a chord may go there (a tie goes to its own word).
            onward = _next_free(raw, tokens, settled, places, i, last)
            if onward is not None:
                options.append(onward)
        options.sort(key=lambda p: (abs(xs[p] - token.start), p))
        for place in options:
            if _free(settled, tokens, places, i, place, last):
                settled[i] = place
                moved += 1
                break
    for i in reversed(range(len(tokens))):
        if tokens[i].kind != "bar" or places[i] >= last:
            continue
        start, end = word_bounds(raw, places[i])
        first = next((j for j in range(start, end) if raw[j].isalnum()), start)
        if places[i] in (start, first):
            continue
        if _has_room(settled, places, i, held_chords):
            continue
        following = _next_word(raw, places[i], last)
        ceiling = settled[i + 1] if i + 1 < len(tokens) else last + 1
        if i + 1 < len(tokens) and tokens[i + 1].kind != "cue" and ceiling <= following:
            settled[i] = ceiling
        elif following < ceiling or following == last == ceiling:
            settled[i] = following
    return settled, moved, unsure


def pair_line(
    chords: SourceLine | None, lyric: SourceLine, spelling: Spelling, notes: NoteList, where: str
) -> Line:
    """Return the song source line for a lyric line and the chord line above it (or none).

    Raises:
        SongImportError: the lyric line holds no words, or a chord cannot be read.

    """
    words_end, cue = _words_and_cue(lyric)
    raw = parenthesized(lyric.text[:words_end])
    shown = [index for index, char in enumerate(raw) if not char.isspace()]
    if not shown:
        raise SongImportError(f"line {lyric.number}: a lyric line with no words")
    first, last = shown[0], shown[-1] + 1
    xs = lyric.xs
    clean = clean_lyric(raw)
    if clean.joined:
        notes.changed(f"{where}: joined {clean.joined} word(s) split by spaced hyphens")
    if clean.end_hyphen:
        notes.guessed(f"{where}: the line ends in a hyphen; nothing was joined across it")
    items = chord_tokens(chords) if chords is not None else []
    if chords is not None:
        _note_dots(chords, notes, where)
    items.sort(key=lambda token: token.start)
    cues = [*items, *([cue] if cue is not None else [])]
    if has_brackets(lyric.text[:words_end]) or any(_cue_has_brackets(token) for token in cues):
        note_parenthesized(notes, where)
    _note_cue_superscript(cues, notes, where)
    _note_six_nine(items, notes, where)
    over: list[ChordMark] = []
    lead_in: ChordMark | None = None
    tail = _Tail(clean.text, lyric.space)
    chord_seen = False
    number = chords.number if chords is not None else lyric.number
    letters = [index for index in range(first, last) if not raw[index].isspace()]
    placed: list[tuple[Token, str]] = []
    places: list[int] = []
    gaps: list[int | None] = []
    previous_end: int | None = None
    for token in items:
        name = _name(token, spelling, number)
        is_lead_in = (
            not chord_seen
            and token.kind == "chord"
            and first > 0
            and token.start < xs[first] - lyric.allowance
        )
        chord_seen = chord_seen or token.kind == "chord"
        if not is_lead_in:
            placed.append((token, name))
            places.append(_place_of(token.start, raw, xs, [*letters, last]))
            gaps.append(None if previous_end is None else token.start - previous_end)
        else:
            lead_in = ChordMark(0, name)
        previous_end = token.end
    settled, moved, unsure = _settle_places(raw, xs, [token for token, _ in placed], places, last)
    if moved:
        noun = "chord" if moved == 1 else "chords"
        notes.changed(f"{where}: {moved} {noun} moved to the nearest syllable")
    if unsure:
        left = "chords drawn at the end of a word were left there; they may belong to"
        if unsure == 1:
            left = "a chord drawn at the end of a word was left there; it may belong to"
        what = f"{left} the next word"
        notes.guessed(f"{where}: {what}")
    bar_noted = False
    for (token, name), place, gap in zip(placed, settled, gaps, strict=True):
        if place < last:
            if token.kind == "bar" and not bar_noted:
                notes.guessed(f"{where}: a bar line over the words is kept as an annotation")
                bar_noted = True
            over.append(ChordMark(clean.index[place], name, annotation=token.kind != "chord"))
            continue
        tail.add(token, name, token.start - xs[last], gap)
        if token.kind == "bar" and len(token.text) > 1:
            notes.changed(f"{where}: a double bar is rebuilt as two bars a space apart")
        if token.kind == "cue":
            notes.guessed(f"{where}: a cue after the last chord moves to the end of the lyric line")
    if cue is not None:
        cue_start = words_end
        while lyric.text[cue_start].isspace():
            cue_start += 1
        tail.add_end_cue(cue.text, cue_start - words_end)
    return Line(kind=LineKind.LYRIC, lyric=tail.text, chords=(*over, *tail.marks), lead_in=lead_in)


def _note_cue_superscript(tokens: list[Token], notes: NoteList, where: str) -> None:
    """Note once a line whose cue holds a superscript, which is put on the line like the rest."""
    if any(token.superscript for token in tokens):
        notes.changed(f"{where}: a superscript in a cue was put on the line")


def _note_six_nine(tokens: list[Token], notes: NoteList, where: str) -> None:
    """Note once a line holding a chord written ``6-9``, which is written ``69``."""
    if any(token.kind == "chord" and "6-9" in token.text for token in tokens):
        notes.changed(f"{where}: 6-9 was written 69")


def _name(token: Token, spelling: Spelling, number: int) -> str:
    """Return a token's name in the song source: a chord's letter name, or a cue's text."""
    if token.kind == "chord":
        return spelling.name(token.text, number, token.position)
    return _annotation(token.text)


def chord_only_line(chords: SourceLine, spelling: Spelling, notes: NoteList, where: str) -> Line:
    """Return the song source line for a chord line with no lyric under it.

    A cue with square brackets is written with parentheses and the line is noted.
    """
    tokens: list[str] = []
    found = chord_tokens(chords)
    _note_dots(chords, notes, where)
    if any(_cue_has_brackets(token) for token in found):
        note_parenthesized(notes, where)
    _note_cue_superscript(found, notes, where)
    _note_six_nine(found, notes, where)
    for token in found:
        name = _name(token, spelling, chords.number)
        tokens.append(name if token.kind == "chord" else "|" if token.kind == "bar" else "*" + name)
    return Line(kind=LineKind.CHORDS_ONLY, tokens=tuple(tokens))


def note_text(line: SourceLine, spelling: Spelling, notes: NoteList, where: str) -> str:
    """Return a one-line note as comment text, with its bold chords in square brackets.

    Italic text is kept as written; each chord in the bold, not italic, text is written
    ``[G]`` (spec section 4.1, intro notes). Runs of spaces become one. A chord written ``6-9``
    is written ``69`` and noted once.
    """
    words: list[str] = []
    six_nine = False
    text, styles = line.text, line.styles
    position = 0
    while position < len(text):
        italic = styles[position].italic or text[position].isspace()
        end = position
        while end < len(text) and (styles[end].italic or text[end].isspace()) == italic:
            end += 1
        for word in text[position:end].split():
            if not italic and spelling.reads(word):
                six_nine = six_nine or "6-9" in word
                words.append(f"[{spelling.name(word, line.number, 0)}]")
            else:
                words.append(word.replace("[", "(").replace("]", ")"))
        position = end
    if six_nine:
        notes.changed(f"{where}: 6-9 was written 69")
    return " ".join(words)
