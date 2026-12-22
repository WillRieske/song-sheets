# Corrections After the First Real Service Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix what the first real Sunday showed in `sheets import`, `build`, `service` and
`meta`: chords land on syllables, more of a chart is read, and one service can play a song in one
key or print its chorus each time the road map comes to it.

**Architecture:** Import gains one pure module, `importers/syllables.py`, that says where a chord
may stand in a word, and one, `importers/key_cues.py`, that reads a key-change cue; the rest are
corrections in the reader. Build gains one pure module, `compose/arrange.py`, whose functions
turn a `Song` into the `Song` to build (the join of a verse split by a key change is in `compose/join.py`). Commands and the service grammar only pass options through.

**Tech Stack:** Python 3.12 (standard library only at run time), uv, pytest (xdist, testmon,
hypothesis), ruff, mypy strict, import-linter; LibreOffice and Ghostscript for the rendered tests.

**Spec:** `2026-12-21-first-service-corrections-design.md` (section numbers below are its sections
unless "parent" is said). Parent spec: `2026-11-21-song-sheet-tooling-design.md`.

**Status:** implemented 2026-12-21

**Staleness:** written against `da287bc`. If the code has moved since, run `/review-plan` on this
file before executing it.

**Task order:** 1 to 11 in order, then 13, then 12. Tasks 1 to 5 change the importer and share
`importers/chart.py`. Task 8 needs 6 and 7. Task 9 needs 6 and 7. Tasks 10 and 11 stand alone.
Task 12 closes.

## Global Constraints

- There is no rule that a chord lands at the start of a word. A chord on a place where a syllable
  can start is never moved (the user, 2026-12-21).
- No song words or Scripture in the repository: tests, fixtures, docs and commit messages use
  Lorem Ipsum only. No printed line quotes more than two words of a lyric; notes name a section
  and line number.
- No personal details: no user or church names, license numbers or `C:/Users/<name>` paths.
- Never write into the user's Songs folder. Tests build a temporary tree under `tmp_path`
  (`tests/service_tree.py`, `tests/build_tree.py`).
- No runtime dependency. Pure modules keep to the layers in `pyproject.toml`
  (`importers`, `service` and `check` may not import one another; `compose` may import them).
- Nothing replaces a user's file without `--overwrite` and a backup. `import` never replaces one.
- American spelling. Google-style docstrings as ruff's `D` rules ask.
- Unit tests follow the repository's style: a class per function under test, a docstring
  `When ..., ... should ...` plus `Function under test:`, and `# Arrange`, `# Act`, `# Assert`
  comments (none for a one-statement test). Read two tests in the file you add to first.
- Each task gives its tests as cases with expected results and one written-out model. Write one
  test per case; one parametrized test may cover the cases of one bullet.
- Run only the task's own test files:
  `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <files> -q -n 4 --testmon-noselect`
  (no `--no-testmon`). The full gate runs once, at the end. When a rule change breaks an older
  test elsewhere in the named files, change the expected value only if the spec says so, and say
  which in the commit body.
- Stage, then commit, in two calls; afterwards check `git log -1`. Commit messages are
  conventional commits (`feat:`, `fix:`, `docs:`, `test:`).

---

### Task 1: Chords and bars land on syllables

**Files:**

- Create: `src/songsheets/importers/syllables.py`
- Modify: `src/songsheets/importers/marks.py` (`pair_line`, module docstring)
- Test: `tests/unit/test_importers_syllables.py` (new), `tests/unit/test_importers_marks.py`,
  `tests/unit/test_importers.py`, `tests/unit/test_importers_chart.py`,
  `tests/unit/test_importers_round_trip.py`, `tests/unit/test_command_round_trip.py`,
  `tests/unit/test_command_import_run.py`, `tests/integration/test_command_import_rendered.py`

**Interfaces:**

- Produces: `syllables.word_bounds(text: str, index: int) -> tuple[int, int]`;
  `syllables.corrected(text: str, index: int) -> Fix | None`, where
  `Fix(last: int, next_word: bool)`: `last` is the raw index of the syllable start inside the
  word, and `next_word` says the start of the next word is a candidate too. `None` means the
  chord stays.

- [x] **Step 1: Write the failing tests for `corrected`**

Model:

```python
class TestCorrected:
    """Tests of :func:`songsheets.importers.syllables.corrected`."""

    @pytest.mark.parametrize(
        ("text", "index"),
        [("amen", 1), ("lorem", 2), ("ipsum", 2), ("couldn't", 5), ("heav'n", 3), ("prism", 3)],
    )
    def test_a_possible_syllable_start_is_left_alone(self, text: str, index: int) -> None:
        """When a syllable can start at the chord, corrected should leave the chord there.

        Function under test: :func:`songsheets.importers.syllables.corrected`
        """
        assert corrected(text, index) is None
```

Cases:

- `("lorem", 1)`, `("strorem", 3)`, `("you", 1)`: `Fix(0, False)`.
- The first letter after punctuation is a syllable start: `("\u201clorem", 1)`, `("(lorem)", 1)`,
  `("'tis", 1)`, `("...lorem", 3)`: `None`. The punctuation before it, `("(lorem", 0)`: `None`.
  `("\u201clorem", 2)`: `Fix(1, False)`.
- `("lorum", 4)`: `Fix(2, True)`. `("lorem,", 5)`: `Fix(2, True)`. `("sit", 2)`: `Fix(0, True)`.
- `("day", 2)`: `Fix(0, True)`. `("come", 3)`: `Fix(0, True)`. `("it's", 3)`: `Fix(0, True)`.
- Digraph: `("mothen", 5)`: `Fix(2, True)`. A vowel before the last run cannot occur (runs are
  maximal), so there is no case for it.
- `("lo-rem", 2)` (on the hyphen): `Fix(3, False)`. `("lo - rem", 6)`: `Fix(5, False)`.
- First letter of a word: `None`. Accents: `("\u00e9lan", 1)`: `None`. Digit: `("4x", 1)`:
  `Fix(0, True)`.
- Curly and straight apostrophes give the same answers.

- [x] **Step 2: Run them; expect an import error.**

- [x] **Step 3: Write `syllables.py`**

```python
"""Say where a chord may stand inside a word: only where a syllable can start (spec section 1).

There is no rule that a chord lands at the start of a word. A chord inside a word stays when
both pieces it makes can be sung; it is corrected only when one of them cannot be a syllable.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

_VOWELS = frozenset("aeiou")
_DIGRAPHS = frozenset({"ch", "gh", "ph", "qu", "sh", "th", "wh"})
_SUNG = re.compile(r"n't|sm|thm|v'n")
"""Last pieces with no vowel that are sung as a syllable (``couldn't``, ``prism``, ``heav'n``)."""


@dataclass(frozen=True)
class Fix:
    """Where a chord that stands on no syllable start may go.

    ``last`` is the index of the syllable start inside the word. ``next_word`` says the start
    of the next word (or the place past the line's last word) is a candidate too; the caller
    takes the nearer by measured width.
    """

    last: int
    next_word: bool


def _plain(char: str) -> str:
    """Return a character's lowercase base letter, a straight apostrophe for a curly one."""
    if char in "\u2019\u02bc":
        return "'"
    return unicodedata.normalize("NFD", char)[0].casefold()


def word_bounds(text: str, index: int) -> tuple[int, int]:
    """Return the start and end of the word at ``index``; a word ends at a space or a hyphen."""
    start, end = index, index
    while start > 0 and not text[start - 1].isspace() and text[start - 1] != "-":
        start -= 1
    while end < len(text) and not text[end].isspace() and text[end] != "-":
        end += 1
    return start, end


def _is_vowel(word: str, index: int) -> bool:
    """Return whether the letter at ``index`` of a plain word is a vowel (a digit is one)."""
    char = word[index]
    if char != "y":
        return char in _VOWELS or char.isdigit()
    letters = [i for i, letter in enumerate(word) if letter.isalpha()]
    return not (index == letters[0] and len(letters) > 1 and word[letters[1]] in _VOWELS)


def _runs(word: str) -> list[tuple[int, int]]:
    """Return the start and end of each run of vowels."""
    runs: list[tuple[int, int]] = []
    for index in range(len(word)):
        if not _is_vowel(word, index):
            continue
        if runs and runs[-1][1] == index:
            runs[-1] = (runs[-1][0], index + 1)
        else:
            runs.append((index, index + 1))
    return runs


def _ends_word(word: str, cut: int) -> bool:
    """Return whether the piece from ``cut`` on can be sung as a syllable."""
    piece = word[cut:].strip("".join(set(c for c in word if not c.isalnum() and c != "'")))
    piece = piece.strip("'") if not _SUNG.fullmatch(piece) else piece
    if not any(char.isalnum() for char in piece):
        return False
    if _SUNG.fullmatch(piece):
        return True
    if piece == "e" or (piece == "y" and cut > 0 and word[cut - 1] in _VOWELS):
        return False
    return any(_is_vowel(word, index) for index in range(cut, len(word)))


def _first_letter(word: str) -> int:
    """Return the index of the first letter or digit, or 0 for a word with none."""
    return next((index for index, char in enumerate(word) if char.isalnum()), 0)


def _last_syllable(word: str) -> int:
    """Return the index where the word's last syllable starts."""
    runs = _runs(word)
    letters = len(word.rstrip("".join(set(c for c in word if not c.isalnum()))))
    if len(runs) > 1 and runs[-1] == (letters - 1, letters) and word[letters - 1] == "e":
        runs.pop()
    if len(runs) < 2:
        return _first_letter(word)
    start = runs[-1][0]
    if not word[start - 1].isalpha():
        return start
    return start - 2 if word[start - 2 : start] in _DIGRAPHS else start - 1


def corrected(text: str, index: int) -> Fix | None:
    """Return where a chord at ``index`` of a typed lyric may go, or None when it stays.

    ``index`` is a character that is not a space.
    """
    if text[index] == "-":
        after = index + 1
        while after < len(text) and (text[after].isspace() or text[after] == "-"):
            after += 1
        return Fix(after, False) if after < len(text) else None
    start, end = word_bounds(text, index)
    word = "".join(_plain(char) for char in text[start:end])
    cut = index - start
    first = _first_letter(word)
    if cut <= first:
        return None
    if not any(_is_vowel(word, place) for place in range(cut)):
        return Fix(start + first, False)
    if _ends_word(word, cut):
        return None
    return Fix(start + _last_syllable(word), True)
```

Tidy the two `strip` expressions into one helper if you can make it read better; the cases decide.

- [x] **Step 4: Run the new file; expect PASS.** Add a hypothesis test: for any word of Lorem
  letters and any index, a `Fix` never names a place after `index` when `next_word` is False
  and the character is not a hyphen, and `corrected(text, fix.last)` is `None` or `fix.last` is
  the word's first letter (its first letter or digit, never punctuation before it).

- [x] **Step 5: Write the failing `pair_line` tests** in `test_importers_marks.py`

Use `pair(...)` (one column a character) and check `Line.chords` and `Line.lyric`. Cases:

- Rule 1, rule 2 to the next word, rule 2 to the last syllable, a tie to the last syllable, after
  the last word to the place past the words.
- Rule 2 with the nearer place blocked uses the other; with both blocked the chord stays.
- `s[G]t[D]rem...`: the first goes to the word's start, the second stays.
- A chord on a hyphen; chords in `lo - rem` (index mapped through `clean.index`).
- A cue inside a word stays.
- Bars: with a following chord on a syllable inside the word (both on that letter, bar first);
  before the next word's chord; before a chord that itself moves; before a chord that goes past
  the words (the lyric then holds a space and `|`, and the chord mark after it, no annotation); alone; alone
  with the next mark in the way.
- The note: one per line, `Verse 1, line 1: 2 chords moved to the nearest syllable`, singular
  `1 chord moved to the nearest syllable`, `NoteKind.CHANGED`. The existing bar note only when a
  bar stays over the words.
- `chordpro.write` accepts every resulting line (hypothesis: random chord and lyric lines).

- [x] **Step 6: Change `pair_line`**

Split its loop in two. First pass, no writing: for each token that is not the lead-in find
`nearest` as today. Then settle the places with this function, and only then write `over` and
`tail` in token order from the settled places (a token whose place is `last` goes to `tail`).

```python
def _settle_places(
    raw: str, xs: Sequence[int], tokens: Sequence[Token], places: Sequence[int], last: int
) -> tuple[list[int], int]:
    """Move chords and bars off places no syllable starts at (spec section 1).

    ``places`` holds each token's letter, or ``last`` for one past the words. Returns the new
    places and how many chords moved.
    """
    settled = list(places)
    moved = 0
    for i, token in enumerate(tokens):
        if token.kind != "chord" or places[i] >= last:
            continue
        fix = corrected(raw[:last], places[i])
        if fix is None:
            continue
        # The bars just before a chord go with it, so they never block it.
        before = i - 1
        while before >= 0 and tokens[before].kind == "bar":
            before -= 1
        floor = settled[before] if before >= 0 else -1
        ceiling = places[i + 1] if i + 1 < len(tokens) else last + 1
        options = [fix.last]
        if fix.next_word:
            options.append(_next_word(raw, places[i], last))
            options.sort(key=lambda p: (abs(xs[p] - token.start), p))
        for place in options:
            if floor < place < ceiling or (place == last == ceiling):
                settled[i] = place
                moved += 1
                break
    for i in reversed(range(len(tokens))):
        if tokens[i].kind != "bar" or places[i] >= last:
            continue
        start, _ = word_bounds(raw, places[i])
        if places[i] == start:
            continue
        following = _next_word(raw, places[i], last)
        ceiling = settled[i + 1] if i + 1 < len(tokens) else last + 1
        if i + 1 < len(tokens) and tokens[i + 1].kind != "cue" and ceiling <= following:
            settled[i] = ceiling
        elif following < ceiling or following == last == ceiling:
            settled[i] = following
    return settled, moved


def _next_word(raw: str, index: int, last: int) -> int:
    """Return the index of the first letter of the next word, or ``last`` when there is none."""
    _, end = word_bounds(raw, index)
    while end < last and (raw[end].isspace() or raw[end] == "-"):
        end += 1
    while end < last and not raw[end].isalnum() and not raw[end].isspace():
        end += 1
    return min(end, last)
```

The lead-in chord is not in `tokens` or `places`: it is set aside before a letter is looked for.
Two bars in a row before a chord both go with it.

If a mark ends up in `tail`, every later token must too; assert that in the hypothesis test. Count
a chord as moved only when its place changed.

- Word and loose charts: one chart with measured Arial widths (`chart_helpers.chart`) and one loose
  chart, each with a chord a letter inside a word.
- A bar and a chord over the end of the last word: import, `compose.keyed_chart`, and the lyric line
  holds the word whole, with no spaced hyphen.

- [x] **Step 7: Run the seven older test files named above** and update what section 1 changes,
  checking each by hand against the rule. `tests/fixtures/lorem_sample_source.cho` has four chords
  that move: `l[G]orem`, `m[G/B]inim`, `i[G/B]n` and `l[Am]au`, each to its word's first letter.
  Do not edit that file: `test_compose_samples` compares it with the hand-made sheets. Put in
  `tests/import_helpers.py` a function `sample_after_import(source: Song) -> Song` that moves
  those four, and compare with it wherever a test compared with the source. The "comes back the
  same" tests now expect exactly `4 chords moved` and those four listed. The hand-made samples'
  allowance test leaves those four out by section, line and chord, asserts that they are the only
  ones left out, and keeps `SAMPLE_ALLOWANCE` for the rest.

- [x] **Step 8: Format, lint, mypy, commit** (`uv run ruff format . && uv run ruff check . && uv
  run lint-imports && uv run mypy`): `feat: import puts a chord on the nearest syllable`

> **As built (`85b5604`):** diverged — the hand-made numbers sample moves a fifth chord (`6m` over a last letter), so its tests expect five; test runs use `--testmon-noselect`; reason: section 1 applied to that sample (controller ruling), and plain testmon skipped most of the named files; later, on the user's rule of 2026-12-22, a chord on a word an earlier chord started stays where it is, unless it is a slash chord over the last letter with a free next word and no punctuation between; a first chord before a word's first vowel may go to the next word, and none leaves the line.

---

### Task 2: Key changes written as a distance

**Files:**

- Create: `src/songsheets/importers/key_cues.py`
- Modify: `src/songsheets/importers/chart.py` (`_MODULATE`, `_Body`, the two-keys note)
- Test: `tests/unit/test_importers_key_cues.py` (new), `tests/unit/test_importers_chart.py`

**Interfaces:**

- Produces: `KeyCue(start: int, end: int, key: str | None, half_steps: int | None)`;
  `find_key_cue(text: str) -> KeyCue | None`; `key_moved(key: str, half_steps: int) -> str`
  (the first of `chords.KEYS` at that pitch).

- [x] **Step 1: Write the failing tests.** `find_key_cue`: every wording of section 2's
  distance paragraph with its half steps (`modulate up a step` 2, `modulate a step` 2, `mod. up one
  step` 2, `Modulate up a half step` 1, `modulate down a whole step` -2, `modulate up 3 half
  steps` 3, `mod up 2 steps` 4); `modulate to A` and `modulate to B\u266d` give a key; `modulate &
  repeat` and `key change` give neither; `moderate`, `model` and plain words give `None`.
  `key_moved`: C+2 is D, B+1 is C, D-2 is C, F+1 is F#. Model for the reader:

```python
def test_a_numbers_chart_takes_a_distance_cue_as_a_key_change(self) -> None:
    """When a numbers chart says ``modulate up a step``, the next section should be a step up.

    Function under test: :func:`songsheets.importers.chart.read_chart`
    """
    # Arrange
    document = chart(
        title("Lorem"), spacer(), label("Verse 1"), chords("Lorem ipsum", {0: "1"}),
        lyric("Lorem ipsum"), note("modulate up a step"), spacer(),
        label("Verse 2"), chords("Dolor sit", {0: "1"}), lyric("Dolor sit"),
    )  # fmt: skip

    # Act
    result = import_word(document, "Lorem - #.docx", ImportOptions(numbers_key="C"))

    # Assert
    second = section(result.song, 1)
    assert second.key == "D"
    assert second.lines[0].chords[0].text == "D"
```

  Reader cases: the same cue on a label; what is left (`; lorem`) kept as a comment; a numbers
  chart with `modulate to E` not applied, noted; a keyed chart `- C,D` and `- C,Eb` (file name wins,
  note names both); `- Bb (C capo 3)` uses the distance; a bare cue kept and noted with the text of
  section 2; a cue in an annotation noted and kept; chords after a cue in the same section read
  in the old key, noted; two distance cues add up; a bare cue on a `- C,D` chart gives the bare cue's note and not the
  two-keys note, which stays for a chart with no cue at all; a numbers chart rebuilds with the same numbers
  (`compose.numbers_chart`) and prints `modulate up a whole step`.

- [x] **Step 2: Run; expect failures. Step 3: Implement**

```python
_KEY = r"(?P<key>(?-i:[A-G][#b\u266d\u266f]?m?))(?![\w#\u266d\u266f])"
_DISTANCE = (
    r"(?:(?P<way>up|down)\s+)?(?P<count>an?|one|\d+)\s+(?:(?P<size>half|whole)[\s-]+)?steps?\b"
)
_CUE = re.compile(
    rf"[;,]?\s*(?:\bmodulate\b|\bmod\b\.?)\s+(?:to\s+{_KEY}|{_DISTANCE})\s*[;,]?", re.IGNORECASE
)
_BARE = re.compile(r"\bmodulate\b|\bkey\s+change\b", re.IGNORECASE)
```

  In `_Body`: keep `self.key` (the key in force) and `self.name_keys` (the file name's keys, empty
  for a capo name). `take_key_change` turns a cue into `self.pending_key` through `major_key`
  (named) or `key_moved` (distance), with the first keyed distance replaced by
  `source_key(name_keys[1])` when there is one. Start every section through one method that takes
  the pending key, sets `self.key`, and for a numbers chart replaces `self.spelling` with the new
  key. `label` reads its cue before it starts its section, so a label's own cue applies to it.
  Annotations are checked in `chords` and `lyric` after `pair_line`.

- [x] **Step 4: Run both files plus `test_command_import_run.py`; expect PASS. Step 5: Commit**
  `feat: import reads a key change written as a distance`

> **As built (`cce1114`):** diverged — a cue that lands on the key already in force is not applied and is noted, and the two-keys note now says `no key change cue was found`; reason: found on a real chart, whose source would not build (controller ruling).

---

### Task 3: Header lines and starred tokens

**Files:**

- Modify: `src/songsheets/importers/header.py`, `src/songsheets/importers/chart.py`
  (`_read_header`, `_Body.label`), `src/songsheets/compose/roadmap.py`
- Test: `tests/unit/test_importers_header.py`, `tests/unit/test_importers_chart.py`,
  `tests/unit/test_compose_roadmap.py`

**Interfaces:**

- Produces: `HeaderLine.rest: str = field(default="", compare=False)`, the last field, so the
  existing positional tests stand (the text left when the parts are taken out, trimmed);
  `header.authors_in(rest: str) -> tuple[str | None, bool]` (the authors, and whether anything was
  dropped).
- `compose.roadmap.Token` gains `whole: str | None = None`: for a part of a mixed token, the token
  as written. `parse_roadmap("CC*")` gives `Token("C", "C", 1, "CC*")`, `Token("C*", "C*", 1, "CC*")`.

- [x] **Step 1: Write the failing tests.**
  - `read_header_line`: `V1-C-V2-C*  72 bpm`, `V1-C-CC*  Key:`, `C*` tokens in the middle.
  - `authors_in`: `"A. Lorem, B. Ipsum"` whole; with `Capo 3`, `3/4`, `(dolor)` taken out;
    `Tune: Lorem`, `vv. 1-3 Lorem`, `~`, `""` give no authors.
  - `read_chart`: authors and tempo then a road map line, all three kept; authors with `Key: G`; a
    bold italic line is not authors on a house chart; a second authors line noted; a note
    for each thing left out of the authors (`capo`, `3/4`, parentheses); each of road
    map, tempo and key from the first line that has it.
  - Labels: `Chorus` bold then `*` italic gives the label `Chorus*` and no comment; `Chorus*
    cresc.` with an italic cue keeps the cue.
  - `parse_roadmap`: the mixed tokens split; a starred letter repeated stays one token with count 2; tokens with no star as before.
  - `Resolver`: `C*` with a `Chorus*`, and with only `Chorus` (plain one, note `road map token C* is
    taken to mean Chorus`).
  - `kept_roadmap`: `V1-CC*` prints as written; with `Chorus*` skipped prints `V1-C`.
  - `slide_order` for `V1-C-V2-CC*` with and without a starred section.

  Model:

```python
def test_a_mixed_starred_token_is_two_tokens(self) -> None:
    """When a token mixes plain and starred letters, parse_roadmap should split it.

    Function under test: :func:`songsheets.compose.roadmap.parse_roadmap`
    """
    assert [token.base for token in parse_roadmap("V1-CC*")] == ["V1", "C", "C*"]
```

- [x] **Step 2: Run; expect failures. Step 3: Implement.** `_TOKEN` in `header.py` becomes
  `(?:[A-Z]+\d*\*?|[A-Z][a-z]{1,2}\d*|(?:[A-Z]\*?)+)`; check the look-ahead still ends a road map
  at white space. In `parse_roadmap`, a part that matches `(?:[A-Z]\*?){2,}`, holds a `*` and is not
  one piece repeated is split on `[A-Z]\*?`,
  but only when its letters are all the same (`CC*`, `C*C`): `PC*` is a starred Pre-Chorus and stays
  one token (add that case). In `Resolver.resolve`, a starred table token that finds no section is
  tried again without its star, and `_note` says `road map token C* is taken to mean Chorus`. `kept_roadmap` groups the parts of one `whole` and
  prints `whole` when all are kept, else the kept parts. `_read_header` merges `HeaderLine`s with
  `dataclasses.replace` instead of keeping the first.

- [x] **Step 4: Run the three files plus `test_command_service_build.py`; expect PASS.**
- [x] **Step 5: Commit** `fix: import reads authors beside a tempo, and starred road map tokens`

> **As built (`656207d`):** diverged — on a house chart the authors stop at the first bold character; `authors_in` returns `str | None`; a repeated road map, tempo or key is noted; reason: two real charts took a bold cue or key as authors (controller ruling).

---

### Task 4: Verses, dots, carets and lines kept as words

**Files:**

- Modify: `src/songsheets/importers/classify.py`, `importers/marks.py`, `importers/chart.py`,
  `importers/lines.py`
- Test: `tests/unit/test_importers_classify.py`, `test_importers_marks.py`,
  `test_importers_chart.py`, `test_importers_lines.py`, `test_importers.py`

**Interfaces:**

- Produces: `marks.chord_word(word: str) -> str` (a `^` with something before it dropped, and
  trailing dots dropped, when the result is a chord; else `word`); `lines.without_start(line:
  SourceLine, count: int) -> SourceLine` (the first `count` characters cut from text, `xs` and
  styles, every style made plain); `classify.verse_number(line: SourceLine) -> tuple[int, int] |
  None` (the number and how many characters it and its period and spaces take).

- [x] **Step 1: Write the failing tests.**
  - `chord_word`: `5^7` is `57`, `6^7/#1` is `67/#1`, `G...` and `G\u2026` are `G`, `^7` and
    `lorem` unchanged. `is_chord` and `Spelling.name` accept those words. A cue `^one beat` stays
    a cue.
  - A chord line that ends in `...`, bold on a house chart and plain on a loose one, is
    `Role.CHORDS`; the dots are gone and noted once a line (`trailing dots were left out`).
  - Numbered verse lines under a chord line, under a blank, and under an italic cue, in bold, bold
    italic and regular type: section `Verse 3`, words without the number, the chord line above
    paired with them, the cue the first comment, a chord over the number on the first letter and
    not a lead-in; one note per file. `1. CCLI Song # 0000000` is not one. A numbered line under a
    lyric line is not one. `10. Lorem`.
  - Unlabeled blocks: none labeled and two blocks gives `Verse 1`, `Verse 2`, guessed; one block
    gives `Verse`; a block beside any label gives `Verse`.
  - Looks like chords: `5(sus7) 1 4` noted with section 4's text and line number; `Key: G`, a
    one-word line, a lyric with one `A` in five words, and any line on a house chart not noted.

  Model:

```python
def test_a_numbered_line_starts_its_verse(self) -> None:
    """When a line of words starts with a verse number, it should start that verse.

    Function under test: :func:`songsheets.importers.chart.read_chart`
    """
    # Arrange
    text = "Lorem\n\n       G      C\n3. Lorem ipsum dolor\n"

    # Act
    result = import_text(text, "Lorem - G.txt")

    # Assert
    verse = section(result.song)
    assert verse.label == "Verse 3"
    assert verse.lines[0].lyric == "Lorem ipsum dolor"
    assert verse.lines[0].lead_in is None
```

  (Read how `import_text` tests name a text file's key first, and place the chords to suit.)

- [x] **Step 2: Run; expect failures. Step 3: Implement.** The loop in `read_chart` looks ahead:
  when the line, or the line under a chord line, is a numbered verse line, start the section first,
  then pair. A note above it, still outside any section, moves in as its first comment. Apply
  `chord_word` in `is_chord_line_word`, `is_chord`, `chord_tokens` (token text) and `note_text`.
  Name the unlabeled blocks after the loop, when `items` holds no labeled section.

- [x] **Step 4: Run the five files; expect PASS.**
- [x] **Step 5: Commit** `fix: import reads numbered verse lines, trailing dots and ^7 chords`

> **As built (`1273f7b`):** diverged — a numbered line under a matching empty `Verse N` label continues that section; blocks are named by a pre-scan; the looks-like-chords note needs one real chord; reason: per-task review and a real chart (controller ruling).

---

### Task 5: Title, credits and the import command

**Files:**

- Modify: `src/songsheets/importers/result.py` (`ImportOptions.song_name`),
  `importers/names.py`, `importers/ccli.py`, `importers/chart.py` (`_read_header`, `_ccli`),
  `src/songsheets/commands/import_song.py`
- Test: `tests/unit/test_importers_names.py`, `test_importers_ccli.py`,
  `test_importers_chart.py`, `test_command_import.py`, `test_command_import_run.py`

**Interfaces:**

- Produces: `ImportOptions.song_name: str | None = None`; `names.house_title(title: str,
  song_name: str) -> str` (the folder's spelling, or `title`); `names.capital_small_word(title:
  str) -> str | None`; `import_song.located(path: Path, songs_root: Path) -> Path`.

- [x] **Step 1: Write the failing tests.**
  - `house_title`: same letters with other commas, case or small words gives the folder's; a
    different letter keeps the title; a title with `?` or `:` keeps the title; the folder's
    straight apostrophe is written curly.
  - `capital_small_word("Lorem To The Ipsum")` is `To`; `"The Lorem"` and `"Lorem to the Ipsum"`
    give `None`.
  - Remarks in a text file: closed on line 1; closed on line 2; followed at once by a label (every
    verse still read); never closed (runs to the first blank, chord, label or CCLI line); a Word
    chart whose title is in parentheses keeps it.
  - Credits: number line, authors line, `(c)` line; the same on one line as today; an earlier CCLI
    line in the header still noted; `Used by permission` not taken as authors; two other lines,
    second noted; authors in the header win; a license number never in the source.
  - `located`: found from the working directory, else in the Songs folder, else the message
    `<file>: no such file, here or in the Songs folder`; a full path is not looked for twice; the
    same for `--words`.
  - `read_chart`: `changed: the title takes the song folder's spelling` when they differ, no note when
    they are the same, and nothing at all with `song_name=None`. The Title Case note, with section
    4's text, on the title finally kept, once.
  - The run passes `Place.name` as `song_name`, for the `--words` file too.

  Model:

```python
def test_credits_on_three_lines_are_read_together(self) -> None:
    """When the CCLI number, authors and copyright stand on three lines, all should be read.

    Function under test: :func:`songsheets.importers.chart.read_chart`
    """
    # Arrange
    sign = chr(0xA9)
    text = f"Lorem\n\nG\nLorem ipsum\n\nCCLI Song # 0000000\nDolor Sit\n{sign} 0000 Amet\n"

    # Act
    song = import_text(text, "Lorem - G.txt").song

    # Assert
    assert (song.ccli, song.composer, song.copyright) == ("0000000", "Dolor Sit", "0000 Amet")
```

- [x] **Step 2: Run; expect failures. Step 3: Implement** as sections 3 and 4 say. `_ccli` finds
  the first CCLI line with no `Role.CHORDS` or `Role.LABEL` after it; with none, the last CCLI
  line, as today.
- [x] **Step 4: Run the five files; expect PASS.**
- [x] **Step 5: Commit** `fix: import reads split credits and takes the folder's title spelling`

> **As built (`fe70ac5`):** diverged — the title with more punctuation wins, then the one with fewer capital small words; one candidate line only is authors; a text file may head its title with `#` and set its authors above the CCLI line; a CCLI line in the header no longer ends the body; reason: the real folders and charts (controller rulings).

---

### Task 6: Arrange a song for one build

**Files:**

- Create: `src/songsheets/compose/arrange.py`
- Modify: `src/songsheets/compose/__init__.py` (exports)
- Test: `tests/unit/test_compose_arrange.py` (new)

**Interfaces:**

- Produces: `in_one_key(song: Song) -> Song`; `Arranged(song: Song, notes: tuple[str, ...])`;
  `with_repeated_chorus(song: Song, skip: tuple[str, ...] = ()) -> Arranged`. Both raise
  `ComposeError`.

- [x] **Step 1: Write the failing tests** (build songs with `compose_helpers.song_of`).
  - `in_one_key`: a D then E source gives the E sections' chords a step down, spelling kept by
    number (`E/G#` is `D/F#`, `B#` after `{key: E}` keeps its number's accidental); chords over
    words, lead-ins, chord-only tokens, `[E]` in comments and lines outside sections after the
    change; annotations and bars untouched; no `Section.key` left; no key change raises `the song
    source has no key change` (a later `{key}` is checked by `source_keys`, so a song with no
    `{key}` or a bad one raises its message); `keyed_chart(in_one_key(song), ("A",))` has no `modulate` cue and one
    paragraph.
  - `with_repeated_chorus`: section 5's cases and section 10's rows: `V1-C-V2-C-V3-CC`;
    `V1-C-B-C-B-C`; skip a verse; skip `Chorus#2`; two written copies with different chords, then a
    third turn; an unnamed section; a note after the chorus printed once; a note whose section is
    skipped; a pre-chorus once; `I` with no section; no road map; an unknown token; a key change;
    the arranged song's `roadmap` is the kept one; building it gives no error about names.
  - A song whose chorus is written out after each verse is returned with the same body order.

  Model:

```python
def test_the_chorus_follows_every_verse(self) -> None:
    """When the road map sings the chorus after each verse, each printing should be there.

    Function under test: :func:`songsheets.compose.arrange.with_repeated_chorus`
    """
    # Arrange
    song = song_of(
        "{title: Lorem}", "{key: G}", "{x_roadmap: V1-C-V2-C}",
        "{start_of_verse: Verse 1}", "[G]Lorem", "{end_of_verse}",
        "{start_of_chorus}", "[C]Ipsum", "{end_of_chorus}",
        "{start_of_verse: Verse 2}", "[G]Dolor", "{end_of_verse}",
    )  # fmt: skip

    # Act
    arranged = with_repeated_chorus(song)

    # Assert
    labels = [section.label for section in sections(arranged.song)]
    assert labels == ["Verse 1", "Chorus", "Verse 2", "Chorus"]
```

- [x] **Step 2: Run; expect an import error. Step 3: Implement.** Order for
  `with_repeated_chorus`: check a road map and one key; `skipped_sections`; walk
  `parse_roadmap(song.roadmap)` with `Resolver(song, skipped=skipped)`, dropping tokens whose group
  is in `removed_groups`; for each token print the section unless it is not of `SectionKind.CHORUS`
  and was printed, or is the same group as the one printed just before. The nth turn of a chorus
  group takes its nth kept copy, the last one when they run out. Then place each unnamed kept
  section and each loose line after the first printing of the nearest earlier written section that
  is printed, else first. The result's `roadmap` is `kept_roadmap(song, skipped)`; its notes are
  `dropped_notes(song, skipped)` and the resolver's. In `in_one_key`, a chord name is moved with
  `format_chord(transpose(parse_letters(name), key, first))`, a
  `ChordError` raised again as `ComposeError` naming the section; the key in force follows
  `song.body` order, loose lines included.

- [x] **Step 4: Run; expect PASS. Step 5: Commit**
  `feat: arrange a song in one key or with its chorus repeated`

> **As built (`b9da29d`):** diverged — every kind of section takes its nth written copy at its nth turn, and a copy with no turn is kept unless identical to a printed one; reason: a real chart writes each verse out twice, and a written section must not be lost (controller ruling).

---

### Task 7: Cue chords, the doubled-token note, public domain, layout notes

**Files:**

- Modify: `src/songsheets/compose/chart.py`, `compose/chordline.py`, `compose/header.py`,
  `compose/roadmap.py`, `compose/lyrics.py`, `compose/model.py`, `compose/__init__.py`;
  `src/songsheets/check.py` (a public pattern without the sign)
- Test: `tests/unit/test_compose_chart.py`, `test_compose_chordline.py`,
  `test_compose_header.py`, `test_compose_roadmap.py`, `test_compose_lyrics.py`, `test_check.py`

**Interfaces:**

- Produces: `model.TOO_WIDE = "wider than the column and is not cut"`; `model.is_layout_note(note:
  str) -> bool` (exported from `compose`); `roadmap.doubled_note(song: Song, skipped:
  frozenset[int]) -> str | None`; `check.is_public_domain(copyright: str) -> bool` (the credit
  without its sign).

- [x] **Step 1: Write the failing tests.**
  - A section comment with `[Bb]`, first and later in the section, keyed and numbers: a line of its
    own, no brackets, chord runs bold and typeset, label line without it; the label line keeps a
    key-change cue; `[lorem]` raises naming the section and line; a comment with no brackets as
    before.
  - `doubled_note`: `V3-C-V4-C-V5` skipping `Verse 4` gives section 6's text; `CC` in the source, and
    a skip that doubles nothing, give `None`. A chart and a slide lyrics sheet both carry it.
  - `missing_notes` with a public domain credit as copyright, with and without a label: no
    `{meta: ccli}` note; `0000 Lorem` still has it.
  - `is_layout_note` is true for both "wider" notes and false for every other note of the Lorem
    sample.

  Model:

```python
def test_a_cue_in_a_section_prints_its_chords(self) -> None:
    """When a section's comment holds chords, they should print as chords, not in brackets.

    Function under test: :func:`songsheets.compose.chart.keyed_chart`
    """
    # Arrange
    song = song_of(
        "{title: Lorem}", "{key: C}", "{start_of_verse: Verse 1}",
        "[C]Lorem ipsum", "{comment_italic: interlude: [Bb] | [F]}", "{end_of_verse}",
    )  # fmt: skip

    # Act
    printed = texts(keyed_chart(song, ("D",)).document)

    # Assert
    assert "interlude: C | G" in printed
```

  (`Bb` in C is `C` in D.)

- [x] **Step 2: Run; expect failures. Step 3: Implement.** In `_line` and `_section`, a comment
  whose text matches `chordline._BRACKET` goes to `note_line`; the first comment then is not taken
  as a label cue. Both "wider" notes use `TOO_WIDE`. `check._PUBLIC_DOMAIN_CREDIT` is built from the
  new pattern, so the two cannot disagree.
- [x] **Step 4: Run the six files; expect PASS.**
- [x] **Step 5: Commit** `fix: chords in a section's cue print as chords`

> **As built (`7b0b3c8`):** diverged — the doubled-token note is about the chorus only, says how many times running, and in how many places; one test outside the named files (`test_command_service_build.py`) sets the new note aside and asserts it; reason: per-task review (controller ruling).

---

### Task 8: `sheets build` options

**Files:**

- Modify: `src/songsheets/commands/build.py`, `commands/sheet_names.py`,
  `src/songsheets/files.py` (`check_as_name`), `src/songsheets/importers/names.py` (`_PARTIAL`)
- Test: `tests/unit/test_command_build.py`, `test_command_build_names.py`,
  `test_command_build_write.py`, `test_files.py`, `test_importers_names.py`

**Interfaces:**

- Consumes: Task 6's functions, `compose.is_layout_note`, `files.judge_written`,
  `files.record_written`.
- Produces: `Request` gains `no_key_change: bool = False`, `repeat_chorus: bool = False`,
  `out: Path | None = None`; `sheet_name(..., changes: tuple[str, ...] = ())` for the notes after
  the arrangement; `files.check_as_name(name, *, folder, suffix, allow_existing: bool = False)`.

- [x] **Step 1: Write the failing tests.**
  - `check_options`: `--key A,A` refused with `--key A,A: the same key twice; for one key
    throughout give --key A --no-key-change` (also `F#,Gb`, by pitch; a key that is not a major key keeps today's message); `--no-key-change` with two
    keys; `--as` with `--overwrite` now accepted.
  - Names: `(no key change)`, `(chorus repeated)`, `(blues, no key change, chorus repeated, no verse
    2)`; lyrics sheets carry neither; `check.kind_from_name` and `read_chart_name` read each back;
    `passed_over` calls `no key change` partial.
  - `--no-key-change` with `--numbers` (no cue); with only `--lyrics` on a source with no key change
    (refused); both chart options on a source that changes key (built, both notes in the name).
  - `--repeat-chorus` with lyrics sheets in the same run: the lyrics are the same as without it.
  - `--as X --overwrite`: written by the tool and untouched (replaced, backed up, recorded again);
    the same (left alone); edited, but equal to the build (left alone, not refused); edited (refused: `X was changed since sheets build wrote it`); never
    written (refused: `X was not written by sheets build --as`); missing (written). `--as X` alone on
    an existing file refused as today. Only `--as` files are recorded.
  - The unreadable-name note, once, for a name `kind_from_name` refuses.
  - `--out`: not there; a file; in the Songs folder, also through a relative path, another letter
    case and a junction; elsewhere, with
    the song folder's listing unchanged; with `--as`; a differing file there; name start and older
    folder rule from the source's folder.
  - Layout notes last, under `check the layout:` (indented like a note), only when there are some, both when it stops
    and when it writes.

  Model:

```python
def test_an_as_sheet_the_tool_wrote_can_be_rebuilt(self, tmp_path: Path) -> None:
    """When an --as sheet is as the tool wrote it, --overwrite should replace it after a backup.

    Function under test: :func:`songsheets.commands.build.run_build`
    """
    # Arrange
    songs = sample_songs(tmp_path)
    name = "Lorem - G (dolor).docx"
    build(songs, keys=("G",), as_name=name)
    change_a_chord(songs)

    # Act
    status, printed = build(songs, keys=("G",), as_name=name, overwrite=True)

    # Assert
    assert status == 0
    assert any(f"{name}: replaced" in line for line in printed)
```

  (Use the file's own run helper; write `change_a_chord` beside it if there is none.)

- [x] **Step 2: Run; expect failures. Step 3: Implement.** Make the arranged songs once in
  `plan_sheets`: charts take `with_repeated_chorus(in_one_key(song), skip)` as asked, then build
  with no `skip` when it was arranged; lyrics take the source. Put the arranged notes before the
  sheet's own. File safety, in full:
  - `plan_sheets` calls `check_as_name(..., allow_existing=request.overwrite)`. `Planned` gains
    `as_sheet: bool`.
  - `judge` treats an `as_sheet` target like any other until it is there and differs: equal bytes or
    an equal comparison is SAME and left alone, recorded or not. When it differs, it is replaced
    only if `files.judge_written(target)` is `UNCHANGED`; `EDITED` and `NEVER` are BLOCKED with the
    reasons above. An unreadable record reads as `NEVER`.
  - `_write` calls `record_written` for an `as_sheet` after a write or a replace, and also when
    `replace_with_backup` gives `None` because the file became this build. A record that fails
    prints one line and does not fail the run.
  - `--out`: `out.resolve()` is an existing folder, is not `songs_root.resolve()` and is not under it
    (`is_relative_to`); checked before anything is built. Only `target`'s folder changes.
  - The old case in `test_command_build.py` that refuses `--as` with `--overwrite` becomes the
    accepted case.
- [x] **Step 4: Run the five files; expect PASS.**
- [x] **Step 5: Commit** `feat: sheets build --no-key-change, --repeat-chorus and --out`

> **As built (`b1a293e`):** diverged — `Arranged.printed_names` and `in_source_names` turn notes on a repeated chorus back to source names; `files.AsNameExistsError` lets `build` and `import` word their own refusal; a replaced file that has a record is recorded again; `_name_on_disk` and a Windows name fold find a file under the name the disk gives it, `_keeps_a_record` maps names to it, and `check_out` walks the parents of `--out` with `samefile`; reason: per-task review, and a record keyed by the on-disk name, with junctions and short names leading into the Songs folder.

---

### Task 9: Service line options

**Files:**

- Modify: `src/songsheets/service/description.py`, `service/model.py`,
  `src/songsheets/compose/combined.py`, `src/songsheets/commands/service.py`
- Test: `tests/unit/test_service_description.py`, `test_service_model.py`,
  `test_compose_combined_lyrics.py`, `test_command_service_build.py`,
  `test_command_service_write.py`

**Interfaces:**

- Consumes: Task 6, `compose.is_layout_note`.
- Produces: `SongEntry.no_key_change: bool = False`, `SongEntry.repeat_chorus: bool = False`,
  `ServiceSection.in_lyrics: bool = True`.

- [x] **Step 1: Write the failing tests.**
  - The three options take no value (`no-key-change lorem` is a fault); given twice; on the wrong
    kind of line.
  - `no-key-change` with two keys; either chart option with `chart:`; `not-in-lyrics` with
    `lyrics-heading`, and on an item with no reading: each one fault naming the line.
  - The `key D,D` message now ends `for one key throughout write key D | no-key-change`.
  - `combined_lyrics` leaves a reading out when `in_lyrics` is false; `combined_chords` prints it.
  - A run: `key A | no-key-change` with a capo and with a minor key (`capo` cue as today, no
    key-change cue); `repeat-chorus` with `skip`; with `roadmap` (the line's road map is the one
    followed, and `the road map leaves out ...` still replaces the dropped note); the lyrics file
    the same as without either.
  - Notes: `check the layout:` once, after every other note, with each song's name on its lines;
    both when the run stops and when it writes.

  Model:

```python
def test_no_key_change_takes_no_value(self) -> None:
    """When no-key-change is given a value, the line should be a fault.

    Function under test: :func:`songsheets.service.description.parse_description`
    """
    with pytest.raises(ServiceError, match="line 2: no-key-change takes no value"):
        parse_description("date: 2026-01-04\nsong Lorem | key D | no-key-change now\n")
```

- [x] **Step 2: Run; expect failures. Step 3: Implement.** Replace the two tests on
  `"lyrics-heading"` in `_options` with one set, `_FLAGS`. In `_song_part`, arrange after
  `_with_roadmap` and only for the chart; keep `replaced` working by mapping the arranged notes.
- [x] **Step 4: Run the five files; expect PASS.**
- [x] **Step 5: Commit** `feat: service lines take no-key-change, repeat-chorus and not-in-lyrics`

> **As built (`74e838e`):** diverged — the hint about `no-key-change` for one key given twice was added only when both names are spelled the same, and is now given for two spellings of one key as well (`F#,Gb`); reason: a second spelling of one key was thought not to need the hint; the branch review showed it does, and it is given now for both.

---

### Task 10: `sheets meta --hymnal`

**Files:**

- Modify: `src/songsheets/chordpro.py`, `src/songsheets/commands/meta.py`
- Test: `tests/unit/test_chordpro_header.py`, `tests/unit/test_command_meta.py`

**Interfaces:**

- Produces: `chordpro.set_hymnal(text: str, code: str, number: str, *, add_missing: bool) ->
  HeaderEdit`, whose field name in `changed`, `added` and `missing` is `hymnal`.

- [x] **Step 1: Write the failing tests.** `set_hymnal`: changes the line of that code in any
  letter case; keeps other hymnals' lines, spacing, line endings and a byte order mark; adds a line
  after the last header line; the same number changes nothing; two lines for the code raise
  `ChordProError`; a commented line is not one; everything else in the song reads the same. The
  command: `--hymnal "TWC 77"`, `"twc 77"` (written `TWC`), `"77"`, `"TWC"`, `"TWC 77a"`, `"none 7"`;
  with `--ccli` in one run and one backup; an arrangement that holds the line changes and one that
  does not is left; `service.hymnal.song_number` reads the result.

  Model:

```python
def test_another_hymnals_line_is_kept(self) -> None:
    """When a song is in two hymnals, set_hymnal should change only the one named.

    Function under test: :func:`songsheets.chordpro.set_hymnal`
    """
    # Arrange
    text = "{title: Lorem}\n{meta: hymnal ABC 5}\n{meta: hymnal TWC 7}\n"

    # Act
    edit = set_hymnal(text, "TWC", "77", add_missing=True)

    # Assert
    assert edit.text == "{title: Lorem}\n{meta: hymnal ABC 5}\n{meta: hymnal TWC 77}\n"
```

- [x] **Step 2: Run; expect failures. Step 3: Implement** beside `set_header`. `read` keeps
  a hymnal line as an `Extra` with no line number, so find it in `_split_lines`: a line before the
  first section whose stripped text is `{meta: hymnal ...}` in any letter case, never a `#` line. A
  new line goes after the last header or hymnal line. Share
  `_split_lines`, `_replace_directive` and its read-back check. `Details` gains `hymnal:
  tuple[str, str] | None`, `read_details` a `hymnal` parameter, and `_edit` applies `set_hymnal` to
  `set_header`'s text and joins the two results. `plan_edits` takes the hymnal as a fourth argument, and a run with
  `--hymnal` alone has empty `changes` and still edits.
- [x] **Step 4: Run both files plus `test_service_hymnal.py`; expect PASS.**
- [x] **Step 5: Commit** `feat: sheets meta sets a song's hymnal number`

> **As built (`041e5ba`):** diverged — a hymnal line is matched anywhere outside a section, not only before the first one, and a new line still goes in the header; reason: `song_number` reads them all, so a second line would have been refused later (controller ruling).

---

### Task 11: A reader that closes early

**Files:**

- Modify: `src/songsheets/cli.py`
- Test: `tests/unit/test_cli.py`

**Interfaces:**

- Produces: `cli.Quiet(stream: TextIO)`, a `io.TextIOBase` whose `write` and `flush` do nothing
  more once the stream raises `BrokenPipeError`, or `OSError` with `errno.EINVAL` or
  `errno.EPIPE`; any other error is raised.

- [x] **Step 1: Write the failing tests:** a stream that raises each error on its second write; the
  command after it still runs to its end and its status is returned; `errno.ENOSPC` is raised;
  `encoding`, `isatty` and `reconfigure` reach the stream; both streams are put back after `run`.
  One test starts the real program with `subprocess` (`sheets --help`, its output closed by the test with
  `proc.stdout.close()` right after it starts, `timeout=60`) and expects status 0 and no
  `Traceback` on standard error.

  Model:

```python
def test_a_closed_reader_does_not_stop_the_command(self) -> None:
    """When the reader closes, writes should be dropped and nothing raised.

    Function under test: :class:`songsheets.cli.Quiet`
    """
    # Arrange
    class Closed(io.StringIO):
        def write(self, text: str) -> int:
            raise OSError(errno.EINVAL, "Invalid argument")

    quiet = Quiet(Closed())

    # Act and assert
    assert quiet.write("lorem") == 5
    quiet.flush()
```

- [x] **Step 2: Run; expect an import error. Step 3: Implement** with
  `contextlib.redirect_stdout` and `redirect_stderr` around all of `run`, `parse_args`
  included, since `--help` prints there and leaves by `SystemExit`; do the next step in a
  `finally`. At exit Python flushes the real
  stream again: after a closed reader, point file descriptor 1 at `os.devnull`, as the Python
  documentation's note on `SIGPIPE` shows.
- [x] **Step 4: Run; expect PASS. Step 5: Commit** `fix: a command finishes when its reader closes`

> **As built (`1e0eaba`):** diverged — `Quiet.close` does nothing, and both streams are finished even when the first raises; reason: per-task review.

---

### Task 13: The rest of a verse after a key change

Done before Task 12. Added on 2026-12-21, after Task 9's try on the real service (spec decision S8).

**Files:**

- Modify: `src/songsheets/compose/sections.py`, `src/songsheets/compose/arrange.py`,
  `src/songsheets/compose/lyrics.py`, `src/songsheets/compose/roadmap.py`,
  `src/songsheets/importers/chart.py` (one note's text)
- Test: `tests/unit/test_compose_sections.py`, `tests/unit/test_compose_arrange.py`,
  `tests/unit/test_compose_lyrics.py`, `tests/unit/test_compose_roadmap.py`,
  `tests/unit/test_compose_chart.py`, `tests/unit/test_importers_chart.py`,
  `tests/unit/test_command_service_build.py`

**Interfaces:**

- Produces: `sections.rest_of(song: Song) -> tuple[int | None, ...]`: for each section, the position
  of the section it is the rest of, or None (a third part gives the first part's position);
  `join.joined_sections(song: Song) -> Song` (in `compose/join.py`): each such part's lines moved into its first
  section. `in_one_key` returns a joined song. `sections.groups` gives a part its first section's
  group, and `skipped_sections` adds the parts of every section it skips.

- [x] **Step 1: Write the failing tests.** Every rule and row of the spec's section "A key change
  in the middle of a verse": the rule itself (same label and key and other words; a line shared; a
  line of words between them; another section between them; no `{key}`; a `{key}` naming the key in
  force; three parts); both lyrics sheets; a two-key keyed chart and numbers chart unchanged by
  this task; `in_one_key` with one section, one label, the second part's chords in the first key and
  its comments kept; `kept_roadmap` and `unnamed_sections` with `V3`; `skip Verse 3` on charts and
  lyrics, one `dropped` note per part; `skip Verse 3#2`; `with_repeated_chorus(in_one_key(song))`; a
  service run with `no-key-change` and its lyrics file.

  Model:

```python
def test_the_rest_of_a_verse_is_joined_on_the_lyrics_sheet(self) -> None:
    """When a verse changes key half way, the lyrics sheet should print it as one verse.

    Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
    """
    # Arrange
    song = song_of(
        "{title: Lorem}", "{key: C}", "{x_roadmap: V3}",
        "{start_of_verse: Verse 3}", "[C]Lorem ipsum", "{end_of_verse}",
        "{key: D}",
        "{start_of_verse: Verse 3}", "[D]Dolor sit", "{end_of_verse}",
    )  # fmt: skip

    # Act
    printed = texts(slide_lyrics(song, with_license=False).document)

    # Assert
    assert printed.index("Dolor sit") == printed.index("Lorem ipsum") + 1
```

- [x] **Step 2: Run; expect failures. Step 3: Implement.** `slide_lyrics` and
  `congregation_lyrics` work out `skip` on the song as written, then build from the joined song with
  what is left. `check_repeated_labels` and `removed_groups` need no rule of their own once `groups`
  knows the parts.
- [x] **Step 4: Run the seven files; expect PASS.**
- [x] **Step 5: Commit** `feat: a verse may change key half way`

> **As built (`c966d81`):** diverged — parts are joined only when of one kind, labeled, and both with words, and each join is noted; `one_key_for_chart` gives `build` and `service` the joined song with its skip names; a chord line whose only words are a repeat count prints nothing on lyrics sheets; reason: per-task review and the real service (controller rulings).

---

### Task 12: Rendered tests, the catalog probe and the documents

**Files:**

- Modify: `tests/integration/test_command_import_rendered.py`,
  `tests/integration/test_command_build_rendered.py`, `README.md`,
  `docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md`,
  `docs/superpowers/specs/2026-12-20-sheets-build-design.md`,
  `docs/superpowers/specs/2026-12-21-sheets-import-design.md`,
  `docs/superpowers/specs/2026-12-21-first-service-corrections-design.md`

- [x] **Step 1: Rendered tests.** The toolkit-built chart comes back with exactly the four chords of
  section 1 moved and every other at 0.00 pt. One build with `--repeat-chorus` and one with
  `--no-key-change` pass `sheets check` and every chord is within 0.8 pt of its syllable (use the
  file's existing measure). Run:
  `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/integration/test_command_import_rendered.py tests/integration/test_command_build_rendered.py -q -n 4`
- [x] **Step 2: The catalog probe**, a script in the session's scratch folder, never committed. At most
  six worker processes, in a pool with a time limit that ends them; `main`'s code comes from `git
  archive main` unpacked in the scratch folder, not from a second worktree. It imports every chart of the real Songs folder, read-only, with the code of
  `main` and of this branch, and reports only counts: charts that import on `main` and not here
  (must be 0); charts whose count of chords fell (must be 0); chords left on a place `corrected`
  would move (list the reasons); road maps read, before and after; charts whose lyrics sheet builds
  on `main` and not here (must be 0, or each explained); key changes read. Fix what it finds, each
  with a Lorem test.
- [x] **Step 3: The documents.** Each row of spec section 7, in the parent's own wording. README:
  the command table, a table of the song, item and reading options added, and the import notes.
  Build order table: a row `Corrections after the first real service | 2, 3, 5 |` this plan `|
  Built |`. Parent section 14: what is settled. This spec's Status: ``implemented 2026-12-21 via
  `2026-12-21-first-service-corrections.md` `` (the date it is finished).
- [x] **Step 4: Commit** `docs: the corrections after the first real service`

> **As built (`ede4780`):** diverged — the chord after a corrected one may shift (measured 0.46 to 0.56 pt), so the rendered test allows 0.6 pt for the one mark after a corrected chord and nowhere else; the documents also cover section S8 and the small points fixed after Task 13 (`7c98aae`); reason: measured on the rendered chart, and per-task review.

---

## After the last task

1. The full gate of `.claude/gate.json`. Run the format, lint, import and mypy checks at the same
   time in one call; then the three pytest lines through the lock wrapper, with a time limit.
2. The Sunday's six songs: copy their folders into a scratch Songs folder, point `SONGSHEETS_SONGS`
   at it for that shell only, import each original chart and build it. Compare the new sources with
   the hand-corrected ones by count of chords that differ. No song words in any report.
3. `/review-will`, then `/open-pr`.

## Spec coverage

| Spec section | Task |
|---|---|
| 1 Where a chord lands; bars | 1 |
| 2 Key changes | 2 |
| 3 Header, stars, verses, dots, title, credits | 3, 4, 5 |
| 4 Carets, lines kept as words, relative paths, Title Case | 4, 5 |
| 5 The two chart options | 6, 8, 9 |
| 5 A key change in the middle of a verse | 13 |
| 6 Cue chords, doubled token, public domain, layout notes | 7, 8, 9 |
| 6 `not-in-lyrics` | 9 |
| 6 `--as` with `--overwrite`, unreadable names, `--out` | 8 |
| 6 `meta --hymnal`; a reader that closes | 10; 11 |
| 7 Changes to the parent specs | 12 |
| 10 Test cases; the local installation | 1 to 12; "After the last task" |

## Plan-time departures from the spec

- Tests are given as cases with one written-out model per task, as the `sheets import` plan did.

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 1 | `85b5604` | the hand-made numbers sample moves a fifth chord (`6m` over a last letter), so its tests expect five; test runs use `--testmon-noselect`; reason: section 1 applied to that sample (controller ruling), and plain testmon skipped most of the named files; later, on the user's rule of 2026-12-22, a chord on a word an earlier chord started stays where it is, unless it is a slash chord over the last letter with a free next word and no punctuation between; a first chord before a word's first vowel may go to the next word, and none leaves the line. |
| 2 | `cce1114` | a cue that lands on the key already in force is not applied and is noted, and the two-keys note now says `no key change cue was found`; reason: found on a real chart, whose source would not build (controller ruling). |
| 3 | `656207d` | on a house chart the authors stop at the first bold character; `authors_in` returns `str \| None`; a repeated road map, tempo or key is noted; reason: two real charts took a bold cue or key as authors (controller ruling). |
| 4 | `1273f7b` | a numbered line under a matching empty `Verse N` label continues that section; blocks are named by a pre-scan; the looks-like-chords note needs one real chord; reason: per-task review and a real chart (controller ruling). |
| 5 | `fe70ac5` | the title with more punctuation wins, then the one with fewer capital small words; one candidate line only is authors; a text file may head its title with `#` and set its authors above the CCLI line; a CCLI line in the header no longer ends the body; reason: the real folders and charts (controller rulings). |
| 6 | `b9da29d` | every kind of section takes its nth written copy at its nth turn, and a copy with no turn is kept unless identical to a printed one; reason: a real chart writes each verse out twice, and a written section must not be lost (controller ruling). |
| 7 | `7b0b3c8` | the doubled-token note is about the chorus only, says how many times running, and in how many places; one test outside the named files (`test_command_service_build.py`) sets the new note aside and asserts it; reason: per-task review (controller ruling). |
| 8 | `b1a293e` | `Arranged.printed_names` and `in_source_names` turn notes on a repeated chorus back to source names; `files.AsNameExistsError` lets `build` and `import` word their own refusal; a replaced file that has a record is recorded again; `_name_on_disk` and a Windows name fold find a file under the name the disk gives it, `_keeps_a_record` maps names to it, and `check_out` walks the parents of `--out` with `samefile`; reason: per-task review, and a record keyed by the on-disk name, with junctions and short names leading into the Songs folder. |
| 9 | `74e838e` | the hint about `no-key-change` for one key given twice was added only when both names are spelled the same, and is now given for two spellings of one key as well (`F#,Gb`); reason: a second spelling of one key was thought not to need the hint; the branch review showed it does, and it is given now for both. |
| 10 | `041e5ba` | a hymnal line is matched anywhere outside a section, not only before the first one, and a new line still goes in the header; reason: `song_number` reads them all, so a second line would have been refused later (controller ruling). |
| 11 | `1e0eaba` | `Quiet.close` does nothing, and both streams are finished even when the first raises; reason: per-task review. |
| 13 | `c966d81` | parts are joined only when of one kind, labeled, and both with words, and each join is noted; `one_key_for_chart` gives `build` and `service` the joined song with its skip names; a chord line whose only words are a repeat count prints nothing on lyrics sheets; reason: per-task review and the real service (controller rulings). |
| 12 | `ede4780` | the chord after a corrected one may shift (measured 0.46 to 0.56 pt), so the rendered test allows 0.6 pt for the one mark after a corrected chord and nowhere else; the documents also cover section S8 and the small points fixed after Task 13 (`7c98aae`); reason: measured on the rendered chart, and per-task review. |

## Resume State

- Last completed task: Task 12: Rendered tests, the catalog probe and the documents
- Commit SHA: ede4780
- Checkboxes: 53/53 ticked
- Next task: none; `/review-will`, then the pull request
- Known-failing tests / caveats: none known; the tasks were done in the order 1 to 11, 13, 12
