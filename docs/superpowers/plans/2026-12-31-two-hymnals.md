# A service that sings from two hymnals Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** `sheets service` numbers songs from several hymnals with the acronym on title lines,
prints chosen sections of a numbered song in the lyrics file, and shortens a reading heading
that is too wide; `sheets large-print` understands both.

**Architecture:** `service.hymnal` turns the settings into a tuple of `Hymnal(code, acronym)`.
`commands.service` picks each song's hymnal and number and hands `compose` a finished label
(`GS 517`). A new pure module, `compose.references`, holds the abbreviation table and fits one
heading line; the combined files and the large print copy both call it. `compose.roadmap` checks
a `words` option, and `compose.combined` prints a number and words as one block.

**Tech Stack:** Python 3.12, uv, pytest with xdist, ruff, mypy strict, import-linter.

**Spec:** `docs/superpowers/specs/2026-12-31-two-hymnals-design.md` (section numbers below are
its sections).

**Status:** implemented 2026-12-31

**Staleness:** written on `main` at `ecbd367`. If `feat/fit-hand-compaction` lands first, check
the two `fit` edits of Task 3 and `compose/large_print.py` again (`/review-plan`).

## Global Constraints

- Work only in the worktree this plan is checked out in, on branch `feat/two-hymnals`. Never
  touch the main checkout, `bulletin-template`, or the user's song and service folders. Tests
  write under `tmp_path` only.
- The repository is public. Fixtures hold Lorem Ipsum only. Bible book names and references are
  allowed; Scripture text, song words, church names and license numbers are not.
- American spelling. A docstring on every function, summary on one line (ruff `D`); mypy strict;
  every dataclass `frozen=True`. Lines at most 100 characters in code.
- Notes and errors never quote more than two words of a song or a reading's text.
- Do not delete or reword an existing `# gremlin: pardon` comment.
- Unit tests: a class per function under test, a docstring `When ..., <function> should ...`
  plus a `Function under test:` line, and `# Arrange`, `# Act`, `# Assert` comments. Each task
  lists its cases: write one test per case, or one parametrized test for the cases of a bullet.
  Write them first, see them fail, then write the code.
- Run the files a task names in one parallel run, through the shared lock:
  `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <files> --no-testmon -n auto -q`.
  Another session may hold the lock: wait, never stop its program. Then `uv run ruff format .`,
  `uv run ruff check .`, `uv run mypy`, `uv run lint-imports` in one call.
- Stage, then commit, in two separate commands, with explicit paths; then
  `git log -1 --oneline`. Conventional commits, no attribution lines, never `--no-verify`. If the
  commit gate is blocked by another run, wait and retry; if it asks for a warm-up, report it.
- No version bump and no tag in any task.

## Files

| File | Change | Task |
|---|---|---|
| `src/songsheets/service/hymnal.py` | `Hymnal`, `Defaults`, lists, acronyms | 1 |
| `src/songsheets/service/description.py`, `model.py` | `hymnal <book> <n>`, `words`, lists | 1 |
| `src/songsheets/compose/header.py`, `model.py`, `packet.py` | the label with an acronym | 2 |
| `src/songsheets/compose/large_print.py` | the number pattern; reading headings | 2, 3 |
| `src/songsheets/compose/references.py` | New: abbreviations, `fitted_heading` | 3 |
| `src/songsheets/compose/combined.py` | headings fitted, notes; number and words | 3, 4 |
| `src/songsheets/fit/steps.py` | the table read from `compose.references` | 3 |
| `scripts/mutation_run.py` | the new module in `PURE_CORE` | 3 |
| `src/songsheets/compose/roadmap.py` | `words_drop` | 4 |
| `src/songsheets/commands/service.py` | numbers, words, notes, help | 1, 3, 5 |
| README, rules document, parent spec, column-fitting spec | the documents | 6 |

---

### Task 1: Several hymnals, acronyms and the new song options in the grammar

**Files:**

- Modify: `src/songsheets/service/hymnal.py`, `src/songsheets/service/description.py`,
  `src/songsheets/service/model.py`, `src/songsheets/commands/service.py` (callers only)
- Test: `tests/unit/test_service_hymnal.py`, `tests/unit/test_service_description.py`,
  `tests/unit/test_command_service_build.py` (assertions on `hymnal.code` only),
  `tests/unit/test_command_meta.py` (two calls of `song_number`)

**Interfaces:**

- Produces: `Hymnal(code: str, acronym: str)` with `is_named(word: str) -> bool`;
  `Choice(hymnals: tuple[Hymnal, ...], source: str, notes: tuple[str, ...] = ())` with the
  property `names: str` and `named(word: str) -> Hymnal | None`;
  `check_codes(value: str, where: str) -> tuple[str, ...]`;
  `read_defaults(path: Path) -> Defaults`;
  `song_numbers(song: Song) -> tuple[tuple[str, str], ...]`;
  `song_number(song: Song, hymnal: Hymnal) -> str | None`;
  `SongEntry.hymnal_book: str | None`, `SongEntry.words: str | None`. `Choice.code` is gone.

- [x] **Step 1: Write the failing tests.** Cases:
  - `choose`: `TWC, GS`, `twc,gs` and `TWC ,GS` give two hymnals in order, from each of the three
    places; a defaults file with `hymnal: TWC, GS` and `hymnal-acronym: GSC GS` gives
    `Hymnal("GSC", "GS")` second; so do `hymnal: TWC, GSC` and a description's `TWC, GS` with
    that file above the service folder.
  - Refused (`HymnalError`): `TWC,,GS`, `TWC,`, `TWC,twc`, `TWC, none`, and `GS, GSC` with the
    acronym line (named twice).
  - A defaults file that is malformed, or not UTF-8, with the hymnals from the command line or
    the description: no error, the acronym is the code, one note naming the file. With
    `--no-hymnal` or `none`: no note.
  - `read_defaults`: two `hymnal-acronym` lines for two hymnals are read; each of
    `hymnal-acronym: GSC`, `GSC GS X`, `GSC G-S`, a second line for `GSC`, and a line whose
    acronym or code is another line's code or acronym is refused with its line number.
  - `song_number` with `Hymnal("GSC", "GS")`: finds a `GSC` line and a `GS` line; refuses one of
    each. `song_numbers` returns every `(code, number)` in file order, codes as written.
  - `Choice.names` is `TWC, GS`, and `none` with no hymnals; `named("gsc")` and `named("GS")`
    return the hymnal, `named("ABC")` returns None.
  - `parse_description`: `hymnal: TWC, GS` is kept as written; `hymnal: TWC,,GS` and
    `hymnal: TWC, 1GS` are errors naming the line; `hymnal 517` gives book None; `hymnal GS 517`
    gives `GS` and `517`; `hymnal gsc 517` gives `GSC`; `hymnal GS`, `hymnal GS 517 x` and
    `hymnal 1GS 517` are errors.
  - `words V2-C` is kept; `words` with no value is an error; `words` with `lyrics-file: none`,
    and on a song in the `skip last 1 song` tail, is an error on the song's line; on a song
    before the tail it is not; `chart:` with `words` and `roadmap` is an error, and with `words`
    alone it is not.
  - Update the existing tests: in `test_service_hymnal.py` `choice.code`, `Choice("TWC", ...)`,
    the results of `read_defaults` and `song_number`'s argument; in `test_service_description.py`
    the option list and `hymnal takes a number, not` (near lines 369, 384, 436 and 996); in
    `test_command_service_build.py` `.hymnal.code` (near lines 321, 341, 394 and 419); in
    `test_command_meta.py` (near lines 776 and 900) `song_number(..., "TWC")` takes
    `Hymnal("TWC", "TWC")`.
- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Write `service/hymnal.py`.** Replace `Choice`, `read_defaults`, `choose` and
  `song_number`; keep `check_code`, `find_defaults`, `DEFAULTS_NAME` and `NONE`. Update the
  module docstring (several hymnals, acronyms), import `Sequence` from `collections.abc`, and set
  `__all__` to `DEFAULTS_NAME`, `NONE`, `Choice`, `Defaults`, `Hymnal`, `HymnalError`,
  `check_code`, `check_codes`, `choose`, `find_defaults`, `read_defaults`, `song_number`,
  `song_numbers`, in that order.

```python
@dataclass(frozen=True)
class Hymnal:
    """A hymnal: its code in song sources and the acronym printed for it, both in capitals."""

    code: str
    acronym: str

    def is_named(self, word: str) -> bool:
        """Say whether ``word`` is the code or the acronym, in any letter case."""
        return word.upper() in (self.code, self.acronym)


@dataclass(frozen=True)
class Choice:
    """The hymnals a service uses, in the order written; none of them for no numbers.

    ``source`` says where the choice came from, in words the command prints. ``notes`` say
    why the church's acronyms were not read, when they were not.
    """

    hymnals: tuple[Hymnal, ...]
    source: str
    notes: tuple[str, ...] = ()

    @property
    def names(self) -> str:
        """The acronyms as a person writes them, ``TWC, GS``, or ``none``."""
        return ", ".join(hymnal.acronym for hymnal in self.hymnals) or NONE

    def named(self, word: str) -> Hymnal | None:
        """Return the hymnal whose code or acronym is ``word``, or None."""
        return next((hymnal for hymnal in self.hymnals if hymnal.is_named(word)), None)


@dataclass(frozen=True)
class Defaults:
    """What a church's defaults file says: its ``hymnal`` value, and its printed acronyms."""

    hymnal: str | None = None
    acronyms: tuple[Hymnal, ...] = ()


def check_codes(value: str, where: str) -> tuple[str, ...]:
    """Return the hymnals of a comma-separated list in capitals.

    Raises:
        HymnalError: A place between commas is empty, or one of them is not a hymnal code
            (:func:`check_code`), or one is written twice.

    """
    parts = [part.strip() for part in value.split(",")]
    if len(parts) > 1 and "" in parts:
        raise HymnalError(f"{where}: {value!r} has an empty place in its list of hymnals")
    codes = tuple(check_code(part, where) for part in parts)
    _refuse_twice(codes, where)
    return codes


def _refuse_twice(codes: tuple[str, ...], where: str) -> None:
    """Refuse a list that names one hymnal twice."""
    twice = next((code for code in codes if codes.count(code) > 1), None)
    if twice is not None:
        raise HymnalError(f"{where}: the hymnal {twice} is named twice")


def _listed(value: str, where: str, acronyms: tuple[Hymnal, ...]) -> tuple[Hymnal, ...]:
    """Return the hymnals a list names, by code or acronym; one not in ``acronyms`` is both."""
    hymnals = tuple(
        next((hymnal for hymnal in acronyms if hymnal.is_named(word)), Hymnal(word, word))
        for word in check_codes(value, where)
    )
    _refuse_twice(tuple(hymnal.code for hymnal in hymnals), where)
    return hymnals


def read_defaults(path: Path) -> Defaults:
    """Return what a defaults file says.

    The file is plain text, UTF-8: one ``name: value`` per line, blank lines and lines
    starting with ``#`` ignored. ``hymnal`` lists the church's hymnals; each
    ``hymnal-acronym: GSC GS`` gives the acronym printed for one hymnal code.

    Raises:
        HymnalError: A line is not ``name: value``, names a setting this command does not
            know, sets ``hymnal`` a second time, or is an acronym line that is not two codes or
            uses a word another acronym line has; the message gives the line's number.
        OSError: The file cannot be read.
        UnicodeDecodeError: The file is not UTF-8 text.

    """
    listed: str | None = None
    acronyms: list[Hymnal] = []
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        where = f"{path}, line {number}"
        setting = _SETTING.match(line)
        name = "" if setting is None else setting.group(1).lower()
        if setting is None or name not in ("hymnal", "hymnal-acronym"):
            raise HymnalError(f"{where}: not a setting this command knows: {line.strip()}")
        if name == "hymnal-acronym":
            acronyms.append(_acronym(setting.group(2), where, acronyms))
            continue
        if listed is not None:
            raise HymnalError(f"{where}: hymnal is set twice")
        listed = setting.group(2)
    return Defaults(listed, tuple(acronyms))


def _acronym(value: str, where: str, earlier: Sequence[Hymnal]) -> Hymnal:
    """Read ``GSC GS``: a hymnal's code, then the acronym printed for it."""
    words = value.split()
    if len(words) != 2:
        raise HymnalError(
            f"{where}: hymnal-acronym takes a hymnal's code and then the acronym to print, "
            "such as hymnal-acronym: GSC GS"
        )
    code, acronym = (check_code(word, where) for word in words)
    for word in (code, acronym):
        if any(hymnal.is_named(word) for hymnal in earlier):
            raise HymnalError(f"{where}: {word} is already on another hymnal-acronym line")
    return Hymnal(code, acronym)


def _read(path: Path) -> Defaults:
    """Return what the defaults file says; a file that cannot be read is a ``HymnalError``."""
    try:
        return read_defaults(path)
    except UnicodeDecodeError as error:
        raise HymnalError(f"{path} cannot be read as UTF-8 text") from error
    except OSError as error:
        raise HymnalError(f"{path} cannot be read: {error}") from error


def _acronyms_for(folder: Path) -> tuple[tuple[Hymnal, ...], tuple[str, ...]]:
    """Return the church's acronyms and no note, or none and why the file was not used.

    The hymnals were chosen elsewhere, so a faulty defaults file does not stop the run.
    """
    path = find_defaults(folder)
    if path is None:
        return (), ()
    try:
        return _read(path).acronyms, ()
    except HymnalError as error:
        return (), (f"the church's hymnal acronyms were not read: {error}",)
```

`choose` keeps its signature and its both-flags refusal. Its body after that:

```python
    if no_flag:
        return Choice((), "--no-hymnal")
    if flag is not None:
        if flag.strip().lower() == NONE:
            raise HymnalError(
                f"--hymnal {flag.strip()}: use --no-hymnal to print no hymnal numbers"
            )
        acronyms, notes = _acronyms_for(folder)
        return Choice(_listed(flag, "--hymnal", acronyms), "--hymnal", notes)
    if described is not None:
        source = "the service description"
        if described.strip().lower() == NONE:
            return Choice((), source)
        acronyms, notes = _acronyms_for(folder)
        return Choice(_listed(described, source, acronyms), source, notes)
    path = find_defaults(folder)
    if path is not None:
        defaults = _read(path)
        if defaults.hymnal is not None:
            none = defaults.hymnal.strip().lower() == NONE
            hymnals = () if none else _listed(defaults.hymnal, str(path), defaults.acronyms)
            return Choice(hymnals, str(path))
    return Choice((), "no hymnal is set")
```

Delete `_checked`. The song's numbers:

```python
def song_numbers(song: Song) -> tuple[tuple[str, str], ...]:
    """Return ``(code, number)`` of each ``{meta: hymnal ...}`` line outside a section.

    A line stands wherever it is written; ChordPro keeps one inside a verse as a line of the
    verse, so that one is not found. The code and number are as written.

    Raises:
        HymnalError: A hymnal line is not ``hymnal <code> <number>``.

    """
    found: list[tuple[str, str]] = []
    for extra in song.extras:
        try:
            line = parse_hymnal_line(extra.text)
        except ChordProError as error:
            raise HymnalError(str(error)) from error
        if line is not None:
            found.append(line)
    return tuple(found)


def song_number(song: Song, hymnal: Hymnal) -> str | None:
    """Return the song's number in ``hymnal``, from its ``{meta: hymnal ...}`` lines.

    A song source holds one such line per hymnal the song is in:
    ``{meta: hymnal TWC 133}``. The line may hold the hymnal's code or its acronym, in any
    letter case.

    Raises:
        HymnalError: A hymnal line is not ``hymnal <code> <number>``, the line for ``hymnal``
            has a number that is not a whole number, or two lines are for ``hymnal``.

    """
    ours = [(code, number) for code, number in song_numbers(song) if hymnal.is_named(code)]
    if len(ours) > 1:
        raise HymnalError(f"a second {{meta: hymnal ...}} line for {hymnal.code}")
    if not ours:
        return None
    code, number = ours[0]
    if not (number.isascii() and number.isdigit()):
        raise HymnalError(f"{{meta: hymnal {code} {number}}}: the number must be a whole number")
    return number
```

- [x] **Step 4: `service/model.py`.** Add to `SongEntry`, after `hymnal`:
  `hymnal_book: str | None = None` (the hymnal a `hymnal GS 517` option names, in capitals) and,
  last, `words: str | None = None` (the road map of the words the lyrics file prints). Document
  both in the class docstring. `Service.hymnal`'s docstring gains `TWC, GS`.
- [x] **Step 5: `service/description.py`.** Import `check_codes`; `_header` calls
  `check_codes(value, "hymnal")`. Add `"words"` to `_SONG_OPTIONS` after `"roadmap"`. In `_song`
  replace the hymnal check with `book, hymnal = _hymnal(reader, number, options.get("hymnal"))`
  and pass `hymnal_book=book, words=options.get("words")`.

```python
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
```

In `_chart_flags`: with `chart:`, `words` and `roadmap` all in `options`, fail with
`roadmap cannot go with chart: and words, because it would order nothing; leave roadmap out`.
In `_finish`, after `_lyrics_file`:

```python
    kept = reader.song_count - skip_last if lyrics_file else 0
    for item in reader.items:
        if isinstance(item, SongEntry) and item.words is not None and item.number > kept:
            reader.fail(
                item.line,
                "words asks for this song's words, and the lyrics-file: line leaves them out; "
                "change one of the two",
            )
```

- [x] **Step 6: Keep `commands/service.py` working** with one hymnal, so this task stands on its
  own: `_read_hymns` and `_number_for` use `choice.hymnals[0]` when `choice.hymnals`, the echo
  is `f"hymnal: {plan.hymnal.names} ({plan.hymnal.source})"`. Task 5 replaces this.
- [x] **Step 7: Run** `tests/unit/test_service_*.py tests/unit/test_command_service_*.py
  tests/unit/test_command_meta.py tests/unit/test_frozen_dataclasses.py
  tests/unit/test_hymnal_precedence_documented.py`, then the static checks. All pass.
- [x] **Step 8: Commit** `feat(service): read several hymnals, their acronyms and the words option`.

> **As built (`d6bda09`):** matches plan.

### Task 2: The acronym on title lines, and in the large print copy

**Files:**

- Modify: `src/songsheets/compose/header.py`, `src/songsheets/compose/model.py`,
  `src/songsheets/compose/packet.py`, `src/songsheets/compose/large_print.py`
- Test: `tests/unit/test_compose_header.py`, `tests/unit/test_compose_packet.py`,
  `tests/unit/test_compose_large_print.py`, `tests/unit/test_command_large_print.py`

**Interfaces:**

- Produces: `packet_chart(..., hymnal="GS 517")` and `with_hymnal(header, "GS 517", sheet)`
  print `(GS 517)`; a bare number prints as today.

- [x] **Step 1: Write the failing tests.** Cases:
  - `with_hymnal`: `GS 517` gives the title, two spaces, `(GS 517)` in regular body type; with a
    title that fits with `(130)` but not with `(TWC 130)`, the number and acronym start the
    authors line; with no composer they are a line of their own. Refused: `gs 517`, `GS517x`,
    `GS  517`, `1GS 517`, `GS`.
  - `packet_chart` with `hymnal="GS 517"` and a capo cue: the road map line holds the cue and no
    `GS`.
  - `large_print_copy`: a `ColumnBreak(Spot("Lorem Ipsum"))` is placed at a title
    `Lorem Ipsum  (GS 311)`; also with `Spot("Lorem Ipsum (GS 311)")` and
    `Spot("Lorem Ipsum", "Verse 2")`; a title too wide with `(GS 311)` gives `(GS 311) Dolor Sit`
    on the authors line; a title `Lorem (Ipsum 23)` keeps its own parentheses and is found by
    `Spot("Lorem (Ipsum 23)")`; the outline's song block is named without `(GS 311)`.
  - `run_large_print` end to end on a chords file whose title has `(GS 311)`, with a
    `large-print.json` naming the bare title: returns 0.
- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Write the code.** In `header.py`, above `with_hymnal`:

```python
_HYMNAL_LABEL = re.compile(r"(?:[A-Z][A-Z0-9]{0,11} )?[0-9]+")
"""What goes in the parentheses after a title: a number, or an acronym and a number."""
```

and the check becomes `if _HYMNAL_LABEL.fullmatch(hymnal) is None:` with the same message.
Say in the docstrings of `with_hymnal`, `packet_chart` and `PacketOptions.hymnal` that the
number may have the hymnal's acronym in front (`GS 517`). In `large_print.py`:

```python
_HYMNAL_NUMBER = re.compile(r"\s*\(((?:[A-Z][A-Z0-9]{0,11} )?[0-9]+)\)\s*$")
"""A title's hymnal number, with the hymnal's acronym when the service uses two hymnals."""
```

Its three uses need no other change: group 1 is what stands in the parentheses.

- [x] **Step 4: Run** the four test files and the static checks. All pass.
- [x] **Step 5: Commit** `feat(compose): print and read a hymnal's acronym with the number`.

> **As built (`839083b`):** matches plan.

### Task 3: Shorten a reading heading that is too wide

**Files:**

- Create: `src/songsheets/compose/references.py`, `tests/unit/test_compose_references.py`
- Modify: `src/songsheets/compose/model.py`, `src/songsheets/compose/combined.py`,
  `src/songsheets/compose/large_print.py`, `src/songsheets/fit/steps.py`,
  `src/songsheets/commands/service.py`, `scripts/mutation_run.py`
- Test: also `tests/unit/test_fit_steps.py`, `tests/unit/test_compose_combined_chords.py`,
  `tests/unit/test_compose_combined_lyrics.py`, `tests/unit/test_compose_large_print.py`,
  `tests/unit/test_command_service_build.py`

**Interfaces:**

- Produces: `references.BOOKS`; `references.abbreviated_once(reference: str) -> str | None`;
  `references.fitted_heading(line: Line, reference: int, column_width: int)
  -> tuple[Line, tuple[str, ...]]`; `references.reference_run(line: Line) -> int | None`;
  `Outline.notes: tuple[str, ...] = ()`.

- [x] **Step 1: Write the failing tests.** Cases:
  - `abbreviated_once`: `2 Corinthians 13:11-14` with a space at each end gives `2 Cor. 13:11-14`
    with the same spaces; `Luke 2:20; 2 Corinthians 5:19` gives `Luke 2:20; 2 Cor. 5:19`;
    `Romans 8:1; Psalm 1:1` gives `Rom. 8:1; Psalm 1:1`; `John 14:19` and `Lorem 1:2` give None.
  - `fitted_heading`, with `column_width` set from `run_width` sums plus 1,000: a heading exactly
    at the limit is returned unchanged with no note, one millipoint over is abbreviated with the
    note `reading heading abbreviated to fit its column: 2 Cor. 13:11-14`; of two books only as
    many as needed; a short note after the translation that makes the line too wide, and fits
    once abbreviated: abbreviated; a long note that wraps anyway, the heading without it fitting:
    unchanged, no note; the heading without its note too wide even when abbreviated:
    abbreviated, and both notes, the second `reading heading wider than its column:
    2 Cor. 13:11-14; check the layout`; no name to abbreviate: the second note alone; a character
    with no width: unchanged, no note; the label `Romans 8:` and the translation are untouched.
  - `reference_run`: 1 for a line built by `section_lines` with a reading (with and without a
    note, and with its label split over two runs of one format); None for a heading with only a
    note, a title, a chord line, a line of fewer than three runs, and a translation-sized run
    that is not capitals.
  - `chords_outline`: `Responsive Reading: 2 Corinthians 13:11-14 LSB` (270 pt of 272.6 pt)
    stays whole with no note; `Responsive Reading: 1 Thessalonians 5:16-18, 23-24 NIV` is
    abbreviated and `Outline.notes` holds the note; `combined_chords(...).notes` holds it too.
  - `lyrics_outline`: a heading wider than the lyrics column is abbreviated, its runs still bold
    and its paragraph still one line.
  - `large_print_copy`: the finished chords file's `Responsive Reading: 2 Corinthians 13:11-14
    LSB` becomes `Responsive Reading: 2 Cor. 13:11-14 LSB`, sizes 14, 14 and 10, with the note;
    `Reading: Psalm 1:1-2 ESV` stays whole.
  - `plan_service`: the note starts with the chords file's name; a note that ends in
    `check the layout` prints under `check the layout:` (`run_service`).
  - `test_fit_steps.py`: import `BOOKS` from `songsheets.compose.references`; the rest of its
    tests pass unchanged.
- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Write `compose/references.py`.** Move `_NUMBERED`, `BOOKS` and `_BOOK` from
  `fit/steps.py` as they are (the `BOOKS` docstring: `Each book name a reading heading
  abbreviates, and its traditional abbreviation (rules 3A item 9c).`).

```python
"""A reading heading kept to one line by abbreviating its book names (rules 3A items 4 and 9c)."""

import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import replace

from songsheets.compose.model import CHECK_THE_LAYOUT
from songsheets.compose.text import merge_runs, run_width
from songsheets.docx_io import Line, Run
from songsheets.metrics import UnknownCharacterError
from songsheets.profile import PACKET

_SPARE = 1_000
"""The point kept free, in millipoints: a line measured here and drawn elsewhere differ a little."""

_TRANSLATION = re.compile(r"[A-Z][A-Z0-9]+")
"""A translation's code as a reading heading prints it: ``ESV``, ``NASB1995``."""


def abbreviated_once(reference: str) -> str | None:
    """Return ``reference`` with its first book name abbreviated, or None when it has none."""
    found = _BOOK.search(reference)
    if found is None:
        return None
    return reference[: found.start(1)] + BOOKS[found[1]] + reference[found.end(1) :]


def _width(runs: Iterable[Run]) -> int:
    """Return the width of ``runs`` together, in millipoints."""
    return sum(run_width(run) for run in runs)


def _shorter(runs: tuple[Run, ...], reference: int) -> Iterator[tuple[Run, ...]]:
    """Yield ``runs`` with one more book name of the reference abbreviated each time."""
    while (text := abbreviated_once(runs[reference].text)) is not None:
        runs = (*runs[:reference], replace(runs[reference], text=text), *runs[reference + 1 :])
        yield runs


def fitted_heading(line: Line, reference: int, column_width: int) -> tuple[Line, tuple[str, ...]]:
    """Return a reading heading that fits its column where it can, and notes of what was done.

    ``reference`` is the index of the run that holds the reference; the run after it is the
    translation, and whatever follows (a note, text closed up onto the line) may wrap. Book
    names are abbreviated one at a time, from the left, until the whole line fits, or, when
    the heading without what follows it is itself too wide, until that much fits. Otherwise the
    line is returned as it is. So is one with a character that has no known width.
    """
    room = column_width - _SPARE
    head = reference + 2
    try:
        if _width(line.runs) <= room:
            return line, ()
        tried = list(_shorter(line.runs, reference))
        kept = next((runs for runs in tried if _width(runs) <= room), None)
        if kept is None and _width(line.runs[:head]) > room:
            kept = next((runs for runs in tried if _width(runs[:head]) <= room), None)
            if kept is None:
                kept = tried[-1] if tried else line.runs
        if kept is None:
            return line, ()
        name = kept[reference].text.strip()
        notes = []
        if kept != line.runs:
            notes.append(f"reading heading abbreviated to fit its column: {name}")
        if _width(kept[:head]) > room:
            notes.append(f"reading heading wider than its column: {name}; {CHECK_THE_LAYOUT}")
    except UnknownCharacterError:
        return line, ()
    return replace(line, runs=kept), tuple(notes)


def reference_run(line: Line) -> int | None:
    """Return the index of the reference in a finished file's reading heading, else None.

    The heading is told by its look (rules 3A item 4): a bold label that ends in a colon, the
    reference in regular type, then a translation's code at its own size. The index is into
    the line's runs with neighbors of one format joined.
    """
    runs = merge_runs(line.runs)
    if len(runs) < 3:
        return None
    label, reference, translation = runs[:3]
    is_heading = (
        label.bold
        and label.text.rstrip().endswith(":")
        and not (reference.bold or reference.italic)
        and not translation.bold
        and translation.size == PACKET.translation_pt
        and _TRANSLATION.fullmatch(translation.text.strip()) is not None
    )
    return 1 if is_heading else None
```

- [x] **Step 4: Use it.**
  - `model.py`: `Outline` gains a last field `notes: tuple[str, ...] = ()` (what the build has to
    tell the user).
  - `combined.py`, `chords_outline`: `lines = section_lines(...)`; when `part.section.reading` is
    not None, `lines[0], found = fitted_heading(lines[0], 1, sheet.column_width)` and collect
    `found`. `lyrics_outline`: `reference, found = fitted_heading(lyrics_heading(reading, sheet),
    0, sheet.column_width)`. Both pass `notes=tuple(notes)` to `Outline`; `combined_chords` and
    `combined_lyrics` return `Built(outline.document(), outline.notes)`.
  - `large_print.py`, in `_enlarged`, directly before the `_is_passage_note` branch:

```python
        elif (reference := reference_run(line)) is not None:
            heading = _with_runs(line, _large_runs(line.runs))
            fitted, said = fitted_heading(heading, reference, PACKET_LARGE_PRINT.column_width)
            large.append(fitted)
            notes.extend(said)
```

- `fit/steps.py`: delete the table and `_BOOK`, import `abbreviated_once`, and
  in `abbreviated` replace the search and slicing with it. Its behavior does not change. Delete
  `import re` and the `Mapping` import, which nothing else there uses.
- `commands/service.py`, `plan_service`: at the top of the loop over `outlines`,
  `notes.extend(f"{name}: {note}" for note in outline.notes)`.
- `scripts/mutation_run.py`: `"songsheets.compose.references":
  ("tests/unit/test_compose_references.py",)` after `readings`.

- [x] **Step 5: Run** `tests/unit/test_compose_*.py`, `tests/unit/test_fit_*.py`,
  `tests/unit/test_command_large_print.py`, `tests/unit/test_command_service_*.py`,
  `tests/unit/test_mutation_run.py`, `tests/fitness/`,
  `tests/integration/test_command_service_rendered.py` and
  `tests/integration/test_fit_rendered.py`, then the static checks. All pass.
- [x] **Step 6: Commit** `feat(compose): abbreviate the book name in a reading heading too wide`.

> **As built (`42a315e`):** diverged — the abbreviated-heading tests use `1 Thessalonians 5:16-18, 23`, not `23-24`; reason: the plan's example is 0.2 pt too wide even when abbreviated (controller's ruling).

### Task 4: A number and chosen words in the lyrics file

**Files:**

- Modify: `src/songsheets/compose/roadmap.py`, `src/songsheets/compose/combined.py`
- Test: `tests/unit/test_compose_roadmap.py`, `tests/unit/test_compose_combined_lyrics.py`,
  `tests/unit/test_fit_lyrics.py`, and a new helper in `tests/fit_helpers.py`

**Interfaces:**

- Produces: `words_drop(song: Song, words: str, skip: tuple[str, ...] = (), option: str =
  "--skip") -> RoadmapDrop`; `lyrics_outline` prints a `SongPart` with a number **and** `lyrics`
  as one `BlockKind.SONG` block of two paragraphs.

- [x] **Step 1: Write the failing tests.** Cases:
  - `words_drop`: `V2-C` on a song with two verses and a chorus drops `Verse 1`; a token matched
    by a guess gives its note; `V5` raises; `V2` with `skip=("Verse 2",)` raises
    `V2 names Verse 2, which skip leaves out`; `C` with one of two choruses skipped picks the
    other and does not raise.
  - `combined_lyrics`: a part with number and words prints `Amet Consectetur  #133` as a
    one-line paragraph with a column break before it, then the words' paragraph with none, its
    first line all bold; no space after the first paragraph, 160 after the second and after a
    number-only line; the outline has one `SONG` block for it. A part with a number and no
    words is as today. Replace the "with words" case of
    `test_a_hymnal_song_is_only_its_title_and_number_even_if_it_has_words`.
  - `fit_lyrics` on such a block with the simulated renderer: the two paragraphs stay in one
    column, and no blank line is put between them; a block one line too long for its column, that
    its CCLI blank cannot save, gets the present "too long for one column" note. The helper:

```python
def number_and_words_block(title: str, number: str, stanzas: Sequence[int]) -> OutlineBlock:
    """Return a numbered song with printed words: its number paragraph, then its words."""
    hymn = hymn_block(title, number).paragraphs[0]
    words = lyrics_song_block(title, stanzas, column_break=False).paragraphs[0]
    first = replace(hymn, column_break_before=True, spacing_after=0)
    return OutlineBlock(BlockKind.SONG, title, (first, words))
```

- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Write the code.** In `roadmap.py`, after `unnamed_sections`:

```python
def words_drop(
    song: Song, words: str, skip: tuple[str, ...] = (), option: str = "--skip"
) -> RoadmapDrop:
    """Return the sections a service line's ``words`` never names, and the notes it makes.

    As :func:`unnamed_sections`, but a token whose section ``skip`` leaves out is an error: a
    section asked for by name must not go missing.

    Raises:
        ComposeError: such a token, or as :func:`unnamed_sections`.

    """
    skipped = skipped_sections(song, skip, option)
    names = section_names(song)
    for token, found in resolved_tokens(Resolver(song, skipped=skipped), words):
        if found is not None and found.section in skipped:
            raise ComposeError(f"{token.text} names {names[found.section]}, which skip leaves out")
    return unnamed_sections(song, words, skip, option)
```

In `lyrics_outline`, replace the last two branches with one:

```python
        elif part.entry.hymnal is not None or part.lyrics is not None:
            song: list[Paragraph] = []
            if part.entry.hymnal is not None:
                song.append(_title_and_number(part, size, column_break=part.lyrics is not None))
            if part.lyrics is not None:
                block = lyrics_block(part.lyrics).paragraphs[0]
                song.append(_paragraph(block.lines, column_break=not song))
            kind = BlockKind.HYMN if part.lyrics is None else BlockKind.SONG
            blocks.append(OutlineBlock(kind, part.entry.name, tuple(song)))
```

`_title_and_number(part: SongPart, size: float, *, column_break: bool) -> Paragraph` holds the
present checks (title text, whole number) and the line; with `column_break` the paragraph has
`spacing_after=0`, so the number stands directly above the words. Rewrite the docstrings of
`combined_lyrics`, `lyrics_outline` and `SongPart` to say: a song with both is its
title-and-number line and then its words, two paragraphs, the first starting a column.

- [x] **Step 4: Run** the three files and the static checks. All pass. If a fitting step treats
  the two-paragraph song wrongly, report it with the failing case; do not change `fit/passes.py`.
- [x] **Step 5: Commit** `feat(compose): print a hymnal number and chosen words together`.

> **As built (`d7e91d6`):** matches plan.

### Task 5: Wire it into `sheets service`

**Files:**

- Modify: `src/songsheets/commands/service.py`
- Test: `tests/unit/test_command_service_build.py`, `tests/unit/test_command_service_write.py`

**Interfaces:**

- Consumes: `Choice`, `Hymnal`, `song_number`, `song_numbers`, `SongEntry.hymnal_book` and
  `.words` (Task 1); a label such as `GS 517` for `packet_chart` (Task 2); `words_drop` and a
  `SongPart` with both number and lyrics (Task 4).

- [x] **Step 1: Write the failing tests** in a new class `TestTwoHymnals` and a new class
  `TestWordsOption`. Cases, each through `plan_service`:
  - Two hymnals with the acronym line, one song with a TWC and one with a GSC source line: chords
    titles `... (TWC 496)` and `... (GS 517)`, with the first song's `capo 4` line holding no
    acronym; lyrics lines `...  #496` and `...  #517`; `plan.hymnal.names == "TWC, GS"`.
  - `hymnal: TWC` alone, and one hymnal with an acronym line: `(496)`.
  - A source with both: the first listed is used, and a note names both.
  - `hymnal GS 517` and `hymnal gsc 517`: `(GS 517)`. A bare `hymnal 517` found in the source for
    one of the two: taken. Found for neither: `CommandError` matching `write hymnal TWC 517`. A
    book not listed: `CommandError` matching `add it to the hymnal: line`. With no hymnal chosen:
    the note `hymnal GS 517 is not printed`.
  - A title in the second hymnal's index only: its number, and no `might be hymn` note from the
    first; in neither, guesses print.
  - A number in an unlisted hymnal only: the note, and the song's words print.
  - Two songs with one number from two books: the note naming both songs. With the same number
    from one book: no note.
  - A `chart:` song with two hymnals: `(GS 517)` not added, the present note.
  - A faulty defaults file with `hymnal:` in the description: the plan has the note.
  - `words V2-C` with a number: the lyrics hold `Title  #238`, the title, verse 2, the chorus and
    not verse 1; the chart holds all three sections, the cue and the number.
  - `words V2-C` with no number, with `chart: alt` (chart unchanged), with `roadmap V1-C` (the
    chart follows the road map, the words do not), with `skip Verse 1`; `words V5` and `words V2`
    with `skip Verse 2` raise `CommandError` matching `words V`; `words` with `chart:` and no
    source raises the present "needs a song source" error; `C-V2-C` prints `(Chorus)` once.
  - Two hymnals listed: a song with no number has a plain title; when every song's number is from
    TWC, the titles still read `(TWC n)`; a source number in the second hymnal wins over an
    exact index match in the first.
  - `words V2-C` with `repeat-chorus`, and with `no-key-change`: the chart changes as it does
    without `words`, and the printed words are verse 2 and the chorus.
  - `run_service`: the first echoed line is `hymnal: TWC, GS (the service description)`, and with
    `--hymnal TWC,GS` through the parser it is `hymnal: TWC, GS (--hymnal)`.
- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Write the numbers.** Replace `_read_hymns`, `_number_from_index` and
  `_number_for`:

```python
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
```

`_number_from_index(entry, source, code, hymns, notes, guesses)` keeps its body, but its
`might be hymn` note and `match.note` note go to the list `guesses`.

```python
def _source_numbers(source: chordpro.Song | None, choice: Choice) -> list[Numbered]:
    """Return the song source's number in each listed hymnal that has one, in listed order."""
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
            raise HymnalError(
                f"{entry.hymnal_book} is not a hymnal of this service; add it to the hymnal: "
                f"line (hymnal: {choice.names}, {entry.hymnal_book})"
            )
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
```

`_song_part` turns a `HymnalError` into `CommandError(f"{label}: {error}")`: add it to the
`except` tuple there. The class docstrings and `_parts` pass `indexes` in place of `hymns`.

- [x] **Step 4: Write the words, and use both in `_song_part`.**

```python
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
```

In `_song_part`, directly after the source is read, `written = source`. The number lines become:

```python
        numbered = _number_for(entry, source, choice, indexes, notes)
        number = None if numbered is None else numbered[1]
        shown = number
        if numbered is not None and len(choice.hymnals) > 1:
            shown = f"{numbered[0].acronym} {number}"
        print_words = in_lyrics_file and (number is None or entry.words is not None)
```

`packet_chart` gets `hymnal=shown`; the "pasted chart is not given" test keeps `number`. In
`if print_words:`, directly before `lyrics = slide_lyrics(...)`:

```python
            if entry.words is not None:
                assert written is not None  # checked above, as source
                source, skip, said = _chosen_words(written, entry)
                skipped = None
                notes.extend(f"{label}: {note}" for note in said)
```

The chart is built before that block, so a `roadmap` reaches the chart and not the words. The
end becomes:

```python
    book = None if numbered is None or len(choice.hymnals) < 2 else numbered[0].acronym
    entry = replace(entry, name=title, hymnal=number, hymnal_book=book)
    return SongPart(entry, built.document, lyrics)
```

Update the docstring (a number no longer rules out words; the acronym). The new imports are
`Hymnal` and `song_numbers` from `service.hymnal` and `words_drop` from `compose.roadmap`;
`unnamed_sections` stays, for `_with_roadmap`.

In `_parts`, after the loop, call `notes.extend(_same_number_notes(parts))`:

```python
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
```

`plan_service` starts its notes with `[*service.warnings, *choice.notes]`.

- [x] **Step 5: Help texts.** `--hymnal`: metavar `<code>[,<code>]`, help `print hymnal numbers
  for this hymnal, such as TWC, or for several, such as TWC,GS (overrides the service
  description and the church's service-defaults.txt)`. In `COMMAND.description` say after the
  list of places that each may list several hymnals, separated by commas, and that titles then
  carry the hymnal's acronym. `tests/unit/test_hymnal_precedence_documented.py` must still pass.
- [x] **Step 6: Run** `tests/unit/test_command_service_*.py tests/unit/test_hymnal_*.py
  tests/unit/test_cli.py tests/integration/test_command_service_rendered.py`, then the static
  checks. All pass.
- [x] **Step 7: Commit** `feat(service): number songs from two hymnals and print chosen words`.

> **As built (`ed31446`):** matches plan.

### Task 6: The documents

**Files:**

- Modify: `README.md`, `docs/song-sheet-formatting-rules.md`,
  `docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md`,
  `docs/superpowers/specs/2026-12-26-fit-column-fitting-design.md`
- Test: `tests/unit/test_hymnal_precedence_documented.py`,
  `tests/unit/test_profile_rules_document.py`, `tests/unit/test_check_rules_document.py`

- [x] **Step 1: Rules document.** Item 4: the book name is spelled out unless the heading is wider
  than its column. 6a: with two hymnals in a service the number carries the hymnal's acronym,
  `Lorem Ipsum  (TWC 496)`, `Dolor Sit  (GS 517)`, in the chords file and the large print copy; it
  never goes on the road map line; one hymnal keeps `(140)` (added 2026-12-31). 6b: `(TWC 130)`
  moves whole. 9c: the tools now abbreviate such a heading in every file it overflows, whether
  or not that saves a page, one book name at a time, and say so (added 2026-12-31). 11: a new
  item 11d for a song with a number and printed words.
- [x] **Step 2: README.** The `sheets service` and `sheets large-print` rows; "Hymnal numbers"
  (lists, the `hymnal-acronym` line, how a number is found, `hymnal GS 517`, titles, and that the
  lyrics file keeps `#311`); the option table (`words`, `hymnal`); the layout file section (a
  title's acronym is left out too).
- [x] **Step 3: Parent spec.** Section 4.4's option rows (`hymnal`, new `words`, `chart:`), "Which
  hymnal", "What prints" and the defaults file; the `sheets service` row of 4.3; the row in
  section 11; each dated 2026-12-31 and pointing at this piece's spec. Column-fitting spec:
  section 4 step 2 and F8 (where the table is; the build now abbreviates first).
- [x] **Step 4: Run** the three test files and `npx markdownlint-cli2` on the four documents.
- [x] **Step 5: Commit** `docs: record two hymnals, the words option and shortened headings`.

> **As built (`749324b`):** matches plan.

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 3 | `42a315e` | the abbreviated-heading tests use `1 Thessalonians 5:16-18, 23`, not `23-24`; reason: the plan's example is 0.2 pt too wide even when abbreviated (controller's ruling). |
