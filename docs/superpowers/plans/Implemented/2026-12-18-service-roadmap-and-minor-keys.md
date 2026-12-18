# Service Line Road Map and Minor Keys Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Spec:** `2026-12-18-service-roadmap-and-minor-keys-design.md`

**Before building:** this plan was written on 2026-12-18 against branch
`worktree-service-command` at `3e36dc3` (plus the spec's minor-flags wording fix committed
with this plan). Run `/review-plan` on it before the first task.

**Reviewed 2026-12-18** (/review-plan, scatter review, `reviews/2026-12-18-service-roadmap-and-minor-keys/synthesis.md`); all findings applied.

**Goal:** Let a service line set a song's road map for one Sunday (`roadmap V1-V1-C`) and
ask for a minor key (`key Em`, `key C#m`), with an opt-in `{meta: mode minor}` marker that
catches a major key given to a minor song.

**Architecture:** `chords` gains the minor key names and a `Key` value. `chordpro` reads and
writes the mode marker. `service.model` / `service.description` read `roadmap` and minor
keys into `SongEntry`. `compose` gains two pure pieces: the packet chart prints its
key-change cue in minor form when told to, and `compose.roadmap.unnamed_sections` works out
which sections a road map leaves out. `commands.service` puts them together: it builds a
copy of the song with the new road map, merges the dropped sections into `skip`, swaps the
chart's notes for road map notes, passes the minor flags, and checks the mode marker.

**Tech Stack:** Python 3.12, `uv`, standard library only at run time, pytest, ruff, mypy
(strict), import-linter.

## Summary

Today a service line can only drop sections (`skip`), so "play verse 1 twice" cannot be
asked for, and a minor song can only be asked for by its relative major, so "in E" is
ambiguous (E minor or C♯ minor). This plan adds both, for one Sunday at a time, without
touching the song sources. Seven tasks: minor keys in `chords` (1), the mode marker in
`chordpro` (2), the service line (3), the minor key-change cue (4), the road map drop list
(5), the service command (6), and the spec and README (7).

## Key terms

| Term | Meaning |
|---|---|
| **Service line** | One `song` line of a service description, read into a `SongEntry`. |
| **Written key** | The key as the service line writes it (`Em`). The capo cue prints it. |
| **Chart key** | The major key the chart is built in: the relative major of a minor written key, moved down by any capo. |
| **Relative minor / major** | The minor and major keys that share notes: E minor and G. |
| **Parallel minor** | The minor key on the same tonic as a major key: E minor for E. |
| **Group** | Sections with the same label and the same words, such as a chorus written out again after a key change. A road map names a group. |
| **Mode marker** | `{meta: mode minor}` in a song source. |

## Global Constraints

- **Python 3.12** through `uv`; package `songsheets`, `src/` layout. **No runtime
  dependencies.**
- **Layers** (import-linter): `cli` > `commands` > `compose | compare` >
  `check | importers | notes | service` > `chordpro | placement | docx_io | files | render`
  > `chords` > `metrics` > `profile`. A module never imports upward.
- **Minor spellings, verbatim:** `MINOR_KEYS = ("Cm", "C#m", "Dm", "D#m", "Ebm", "Em", "Fm",
  "F#m", "Gm", "G#m", "Am", "Bbm", "Bm")`.
- **Messages, verbatim** (`…` here stands for the full list joined by a comma and a space):
  - `'Dbm' is spelled C#m here; use one of Cm, C#m, …` (all of `MINOR_KEYS`)
  - `'Hm' is not a key; use a major key (C, Db, …) or a minor one (Cm, C#m, …)`
    (all of `KEYS`, then all of `MINOR_KEYS`)
  - `{meta: mode} takes minor or major, not 'dorian'` (prefixed with `line N:` and a space when read)
  - `this song is minor; write key Em or key C#m` (one key)
  - `this song is minor, and G is a major key; write Gm or Em in its place` (a key change)
  - `the road map leaves out Verse 2`
  - `the pasted chart keeps its own road map`
  - `the road map and skip leave no section`
  - Every service run message about a song starts with `song <number>, <name as written>:` and a space.
- **Unchanged rules:** `check_key` is not changed: a source's `{key: Bm}` and
  `build --key Bm` are still refused with the relative-major message. Major-key charts print
  exactly what they print today, including `modulate to D` for `key D,E | capo 2`.
- **CCLI license in tests.** A test module that builds a chart, a combined file or a plan
  opts in with `pytestmark = pytest.mark.usefixtures("lorem_license")` (the modules this
  plan extends already do).
- **Lint before staging.** Run `uv run ruff format <changed files>` and
  `uv run ruff check <changed files>` before `git add`. Lines are at most 100 characters.
- **Running tests.** Every test command is
  `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <test files> -q --no-testmon`
  (an unwrapped pytest command is blocked by a hook). Inside a task, run only that task's
  test files; the whole suite runs once, in "After the last task".
- **No song words and no Scripture text** anywhere in the repository: tests use Lorem
  Ipsum only. Song titles in examples are made up (`Advent Carol`). No personal details.
- **Unit test style:** each test has a docstring `When <condition>, <function> should
  <result>.` and a `Function under test:` line; one test class per function under test;
  `# Arrange`, `# Act`, `# Assert` sections; helpers for repeated setup.
- **Doc comments** are Google-style docstrings with `Raises:` sections, as in the
  surrounding code. US spelling.
- **No releases:** never bump the version or create a tag.
- **Commits:** conventional commits, one per task, `git add` and `git commit` as separate
  commands, no attribution lines.

## Decisions this plan makes

1. **Minor flags, not printed names.** The packet chart takes `minor: tuple[bool, ...]` and
   turns its own target keys into minor names. The spec says so (amended with this plan);
   it saves the service command from working out the targets a second time.
2. **`Song.is_minor`** is a property on `chordpro.Song`, so the service command does not
   compare strings itself.
3. **`minor_key_problem`** lives in `service.model` beside `SongEntry`: it is about what a
   service line may say.
4. **`unnamed_sections` also does the "nothing left" check**, so the message is the same
   whichever of `skip` and the road map removed the last section.

## File Structure

| File | Change |
|---|---|
| `src/songsheets/chords.py` | `MINOR_KEYS`, `Key`, `parse_key`, `relative_minor`, `parallel_minor` (Task 1) |
| `src/songsheets/chordpro.py` | `Song.mode`, `Song.is_minor`; read, known-directive and write of `{meta: mode}` (Task 2) |
| `src/songsheets/service/model.py` | `SongEntry.keys` holds `Key`; `roadmap`, `minor`; `minor_key_problem` (Task 3) |
| `src/songsheets/service/description.py` | `roadmap` option; keys read with `parse_key` (Task 3) |
| `src/songsheets/compose/model.py`, `compose/chart.py`, `compose/packet.py` | minor key-change cue (Task 4) |
| `src/songsheets/compose/roadmap.py` | `RoadmapDrop`, `unnamed_sections` (Task 5) |
| `src/songsheets/commands/service.py` | road map, minor flags, mode check (Task 6) |
| `docs/…/2026-11-21-song-sheet-tooling-design.md`, this spec, `README.md` | Task 7 |
| Tests | `tests/unit/test_chords_minor_keys.py` (new), `test_chordpro.py`, `test_service_model.py`, `test_service_description.py`, `tests/compose_helpers.py`, `test_compose_packet.py`, `test_compose_roadmap.py`, `test_command_service_build.py` |

---

### Task 1: Minor keys in `chords`

**Files:**

- Modify: `src/songsheets/chords.py` (module docstring; after `KEYS`; after `check_key`;
  after `_relative_major`, before `to_numbers`)
- Create: `tests/unit/test_chords_minor_keys.py`

**Interfaces:**

- Consumes: `KEYS`, `LETTERS`, `check_key`, `key_pitch`, `relative_major`, `_pitch`,
  `_LETTER_NOTE` (all in `chords.py` today).
- Produces: `MINOR_KEYS: tuple[str, ...]`; `Key(name: str, major: str, minor: bool)`
  (frozen dataclass); `parse_key(text: str) -> Key`; `relative_minor(key: str) -> str`;
  `parallel_minor(key: str) -> str`.

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_chords_minor_keys.py`:

```python
"""Unit tests for minor keys in :mod:`songsheets.chords` (service line minor keys)."""

import pytest

from songsheets.chords import (
    KEYS,
    MINOR_KEYS,
    ChordError,
    Key,
    parallel_minor,
    parse_key,
    relative_minor,
)

NOT_A_KEY = (
    f"is not a key; use a major key ({', '.join(KEYS)}) or a minor one ({', '.join(MINOR_KEYS)})"
)


class TestParseKey:
    """Tests of :func:`songsheets.chords.parse_key`."""

    @pytest.mark.parametrize(
        ("text", "major"),
        [
            ("Em", "G"),
            ("C#m", "E"),
            ("G#m", "B"),
            ("D#m", "F#"),
            ("Ebm", "Gb"),
            ("Bbm", "Db"),
            ("Am", "C"),
        ],
    )
    def test_a_minor_key_names_its_relative_major(self, text: str, major: str) -> None:
        """When given a minor key, parse_key should keep its name and give its relative major.

        Function under test: :func:`songsheets.chords.parse_key`
        """
        # Arrange & Act
        key = parse_key(text)

        # Assert
        assert key == Key(name=text, major=major, minor=True)

    @pytest.mark.parametrize("text", ["C", "Db", "F#", "Gb", "Bb"])
    def test_a_major_key_is_its_own_major(self, text: str) -> None:
        """When given a major key, parse_key should give it as both its name and its major.

        Function under test: :func:`songsheets.chords.parse_key`
        """
        # Arrange & Act
        key = parse_key(text)

        # Assert
        assert key == Key(name=text, major=text, minor=False)

    @pytest.mark.parametrize(
        ("text", "spelled"),
        [("Dbm", "C#m"), ("Gbm", "F#m"), ("Abm", "G#m"), ("A#m", "Bbm")],
    )
    def test_another_spelling_of_a_minor_key_is_refused(self, text: str, spelled: str) -> None:
        """When a minor key is spelled another way, parse_key should name the spelling to use.

        Function under test: :func:`songsheets.chords.parse_key`
        """
        # Arrange & Act
        with pytest.raises(ChordError) as caught:
            parse_key(text)

        # Assert
        assert str(caught.value) == (
            f"{text!r} is spelled {spelled} here; use one of {', '.join(MINOR_KEYS)}"
        )

    def test_another_spelling_of_a_major_key_is_refused(self) -> None:
        """When a major key is spelled another way, parse_key should name the spelling to use.

        Function under test: :func:`songsheets.chords.parse_key`
        """
        # Arrange & Act & Assert
        with pytest.raises(ChordError, match="'C#' is spelled Db here"):
            parse_key("C#")

    @pytest.mark.parametrize("text", ["H", "Hm", "m", "Bmaj", ""])
    def test_a_word_that_is_no_key_is_refused(self, text: str) -> None:
        """When given no key at all, parse_key should list the major and minor keys.

        Function under test: :func:`songsheets.chords.parse_key`
        """
        # Arrange & Act
        with pytest.raises(ChordError) as caught:
            parse_key(text)

        # Assert
        assert str(caught.value) == f"{text!r} {NOT_A_KEY}"


class TestRelativeMinor:
    """Tests of :func:`songsheets.chords.relative_minor`."""

    @pytest.mark.parametrize(
        ("major", "minor"),
        [
            ("C", "Am"),
            ("Db", "Bbm"),
            ("E", "C#m"),
            ("F#", "D#m"),
            ("Gb", "Ebm"),
            ("G", "Em"),
            ("Ab", "Fm"),
            ("B", "G#m"),
        ],
    )
    def test_names_the_minor_key_a_third_below(self, major: str, minor: str) -> None:
        """When given a major key, relative_minor should name its relative minor key.

        Function under test: :func:`songsheets.chords.relative_minor`
        """
        # Arrange & Act
        found = relative_minor(major)

        # Assert
        assert found == minor

    def test_a_key_that_is_not_major_is_refused(self) -> None:
        """When given a minor key, relative_minor should raise.

        Function under test: :func:`songsheets.chords.relative_minor`
        """
        # Arrange & Act & Assert
        with pytest.raises(ChordError, match="is a minor key"):
            relative_minor("Em")

    @pytest.mark.parametrize("major", KEYS)
    def test_is_undone_by_the_relative_major_of_the_minor_key(self, major: str) -> None:
        """When given any major key, relative_minor should give a minor key that names it back.

        Function under test: :func:`songsheets.chords.relative_minor`
        """
        # Arrange & Act
        minor = relative_minor(major)

        # Assert
        assert minor in MINOR_KEYS
        assert parse_key(minor).major == major


class TestParallelMinor:
    """Tests of :func:`songsheets.chords.parallel_minor`."""

    @pytest.mark.parametrize(
        ("major", "minor"),
        [
            ("C", "Cm"),
            ("E", "Em"),
            ("Db", "C#m"),
            ("Gb", "F#m"),
            ("Ab", "G#m"),
            ("Eb", "Ebm"),
            ("Bb", "Bbm"),
            ("F#", "F#m"),
        ],
    )
    def test_names_the_minor_key_on_the_same_tonic(self, major: str, minor: str) -> None:
        """When given a major key, parallel_minor should name the minor key on its tonic.

        Function under test: :func:`songsheets.chords.parallel_minor`
        """
        # Arrange & Act
        found = parallel_minor(major)

        # Assert
        assert found == minor

    def test_a_key_that_is_not_major_is_refused(self) -> None:
        """When given a minor key, parallel_minor should raise.

        Function under test: :func:`songsheets.chords.parallel_minor`
        """
        # Arrange & Act & Assert
        with pytest.raises(ChordError, match="is a minor key"):
            parallel_minor("Em")
```

- [x] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_chords_minor_keys.py -q --no-testmon`
Expected: collection error, `cannot import name 'MINOR_KEYS'`.

- [x] **Step 3: Implement**

In `src/songsheets/chords.py`, replace the last line of the module docstring
(`Only major keys are keys here; a song in a minor mode names its relative major.`) with:

```text
A song source's key is a major key: a song in a minor mode names its relative major. Only a
service line names a minor key, read by :func:`parse_key`.
```

After the `KEYS` docstring add:

```python
MINOR_KEYS: tuple[str, ...] = (
    "Cm",
    "C#m",
    "Dm",
    "D#m",
    "Ebm",
    "Em",
    "Fm",
    "F#m",
    "Gm",
    "G#m",
    "Am",
    "Bbm",
    "Bm",
)
"""The minor key names a service line accepts, with D#m and Ebm both accepted."""
```

After `check_key` add:

```python
@dataclass(frozen=True)
class Key:
    """A key as a service line writes it.

    ``name`` is as written (``Em``); ``major`` is the major key a chart is built in (``G``,
    the relative major of a minor key, else the key itself); ``minor`` says which it is.
    """

    name: str
    major: str
    minor: bool


def parse_key(text: str) -> Key:
    """Read a service line's key: one of :data:`KEYS` or one of :data:`MINOR_KEYS`.

    Raises:
        ChordError: another spelling of a key (``C#``, ``Dbm``: the message names the spelling
            to use), or a word that is not a key.

    """
    if text in KEYS:
        return Key(text, text, minor=False)
    if text in MINOR_KEYS:
        return Key(text, relative_major(text), minor=True)
    tonic = text[:-1]
    if text.endswith("m") and _LETTER_NOTE.fullmatch(tonic) is not None:
        spelled = next(name for name in MINOR_KEYS if _pitch(name[:-1]) == _pitch(tonic))
        raise ChordError(f"{text!r} is spelled {spelled} here; use one of {', '.join(MINOR_KEYS)}")
    if _LETTER_NOTE.fullmatch(text) is not None:
        check_key(text)  # always raises here: a letter note outside KEYS; it names the spelling to use
    raise ChordError(
        f"{text!r} is not a key; use a major key ({', '.join(KEYS)}) "
        f"or a minor one ({', '.join(MINOR_KEYS)})"
    )
```

After `_relative_major` (before `to_numbers`) add:

```python
def relative_minor(key: str) -> str:
    """Return the relative minor of a major key such as ``E``, as one of MINOR_KEYS (``C#m``).

    The tonic is a minor third below, spelled on the letter two below the key's letter where
    :data:`MINOR_KEYS` has that spelling: ``F#`` gives ``D#m`` and ``Gb`` gives ``Ebm``.

    Raises:
        ChordError: ``key`` is not one of :data:`KEYS`.

    """
    pitch = (key_pitch(key) - 3) % 12
    letter = LETTERS[(LETTERS.index(key[0]) - 2) % 7]
    matches = [name for name in MINOR_KEYS if _pitch(name[:-1]) == pitch]
    return next((name for name in matches if name[0] == letter), matches[0])


def parallel_minor(key: str) -> str:
    """Return the minor key on the tonic of the major ``key``: ``E`` gives ``Em``, ``Db`` ``C#m``.

    Raises:
        ChordError: ``key`` is not one of :data:`KEYS`.

    """
    pitch = key_pitch(key)
    if key + "m" in MINOR_KEYS:
        return key + "m"
    return next(name for name in MINOR_KEYS if _pitch(name[:-1]) == pitch)
```

- [x] **Step 4: Run the tests to see them pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_chords_minor_keys.py tests/unit/test_chords_relative_major.py tests/unit/test_chords.py -q --no-testmon`
Expected: all pass.

- [x] **Step 5: Lint and commit**

```bash
uv run ruff format src/songsheets/chords.py tests/unit/test_chords_minor_keys.py
uv run ruff check src/songsheets/chords.py tests/unit/test_chords_minor_keys.py
uv run mypy src tests
git add src/songsheets/chords.py tests/unit/test_chords_minor_keys.py
```

```bash
git commit -m "feat(chords): read minor keys for service lines"
```

> **As built (`e3ffd53`):** matches plan.

### Task 2: The mode marker in song sources

**Files:**

- Modify: `src/songsheets/chordpro.py` (`Song`; `ChordProReader._metadata` near line 390;
  `_is_known_directive` near line 466; `write` near line 630)
- Test: `tests/unit/test_chordpro.py` (new classes `TestReadModeMarker` and
  `TestWriteModeMarker` at the end; new rows in `TestRead`, `TestRoundTrip`,
  `TestWriteUnreadableSongs` and the property-test strategies)

**Interfaces:**

- Produces: `Song.mode: str | None` (the value as written, after `ccli`); property
  `Song.is_minor -> bool`.

- [x] **Step 1: Write the failing tests**

Append to `tests/unit/test_chordpro.py`:

```python
class TestReadModeMarker:
    """Tests of the mode marker in :func:`songsheets.chordpro.read`."""

    @pytest.mark.parametrize(
        ("value", "is_minor"), [("minor", True), ("Minor", True), ("major", False)]
    )
    def test_read_keeps_the_mode(self, value: str, is_minor: bool) -> None:
        """When a source has a mode marker, read should keep its value and no unknown directive.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho("{title: Lorem}", f"{{meta: mode {value}}}", "{key: G}")

        # Act
        song = read(text)

        # Assert
        assert (song.mode, song.is_minor, song.extras) == (value, is_minor, ())

    def test_no_marker_is_not_minor(self) -> None:
        """When a source has no mode marker, read should give no mode.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange & Act
        song = read(_cho("{title: Lorem}", "{key: G}"))

        # Assert
        assert (song.mode, song.is_minor) == (None, False)

    @pytest.mark.parametrize(
        ("line", "shown"), [("{meta: mode dorian}", "dorian"), ("{meta: mode}", "")]
    )
    def test_another_mode_is_refused(self, line: str, shown: str) -> None:
        """When a mode marker is neither minor nor major, read should name the line.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho("{title: Lorem}", line)

        # Act & Assert
        with pytest.raises(ChordProError) as caught:
            read(text)
        assert str(caught.value) == f"line 2: {{meta: mode}} takes minor or major, not {shown!r}"


class TestWriteModeMarker:
    """Tests of the mode marker in :func:`songsheets.chordpro.write`."""

    def test_write_puts_the_marker_after_the_ccli_line(self) -> None:
        """When a song has a mode, write should put its marker right after the ccli line.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = read(
            _cho("{title: Lorem}", "{key: G}", "{meta: mode minor}", "{meta: ccli 0000000}")
        )

        # Act
        written = write(song)

        # Assert
        assert written.splitlines()[:4] == [
            "{title: Lorem}",
            "{meta: ccli 0000000}",
            "{meta: mode minor}",
            "{key: G}",
        ]
        assert read(written) == song

    @pytest.mark.parametrize("value", ["minor", "Minor", "major"])
    def test_write_gives_the_mode_back(self, value: str) -> None:
        """When a song has a mode, write then read should give the same mode.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = Song(title="Lorem", mode=value)

        # Act
        written = write(song)

        # Assert
        assert written == f"{{title: Lorem}}\n{{meta: mode {value}}}\n"
        assert read(written) == song

    @pytest.mark.parametrize("mode", ["dorian", "", " minor", "minor "])
    def test_write_refuses_another_mode(self, mode: str) -> None:
        """When a song's mode is neither minor nor major, write should raise.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = Song(title="Lorem", mode=mode)

        # Act & Assert
        with pytest.raises(ChordProError, match="the mode value .* is not minor or major"):
            write(song)
```

Also change these existing tests and tables in `tests/unit/test_chordpro.py` (every row
below was run against a scratch copy):

- `TestRead.test_other_meta_names_are_unknown_directives`: change its docstring to
  the summary line "When the meta directive names something other than ccli or mode, read
  should keep it as unknown." (one line in the file, within 100 columns)
- `TestRead.test_bad_header_names_the_line`, after the `{meta: ccli}` row:

```python
        (
            _cho("{title: Lorem}", "{meta: mode minor}", "{meta: mode major}"),
            "line 3: .*appears twice",
        ),
        (
            _cho("{start_of_verse}", "{meta: mode minor}", "{end_of_verse}"),
            "line 2: .*not allowed inside a section",
        ),
```

- `TestRoundTrip`'s `("typed", "written")` table, after the `ccli in capitals` row:

```python
        pytest.param(
            _cho("{meta: MODE Minor}"), _cho("{meta: mode Minor}"), id="mode in capitals"
        ),
```

- `TestWriteUnreadableSongs`'s parametrize list, after the `ccli directive line in a
  section` row:

```python
        pytest.param(Song(extras=(Extra("{meta: mode minor}", 0),)), id="mode extra"),
        pytest.param(
            Song(
                body=(
                    Section(
                        SectionKind.VERSE,
                        "Verse",
                        (Line(LineKind.DIRECTIVE, text="{meta: mode minor}"),),
                    ),
                ),
            ),
            id="mode directive line in a section",
        ),
```

- Add `"{meta: mode minor}"` to `_BAD_DIRECTIVE_LINES` and to `_BAD_EXTRAS`, beside
  `"{meta: ccli 1}"`; keep each entry on one line where `# fmt: skip` protects the layout.
- In the `_songs()` strategy, after the `ccli=` line:

```python
    mode=draw(st.none() | st.sampled_from(["minor", "Minor", "major"])),
```

- In the `_awkward_songs()` strategy, after the `ccli=` line:

```python
    mode=picker.pick((None, "minor", "Major"), ("", "dorian", " minor", "minor ", "mi\nnor")),
```

- [x] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_chordpro.py -q --no-testmon -k ModeMarker`
Expected: FAIL (`Song` has no `mode`).

- [x] **Step 3: Implement**

In `chordpro.py`:

- Near `_FIELDS`, add `_MODES = ("minor", "major")` with the docstring
   `"""The values ``{meta: mode ...}`` takes, in any case."""`.
- In `Song`, after `ccli: str | None = None`, add `mode: str | None = None`, and add to the
   class:

```python
    @property
    def is_minor(self) -> bool:
        """Whether ``{meta: mode minor}`` marks the song minor (service spec section 2)."""
        return self.mode is not None and self.mode.lower() == "minor"
```

- In `_metadata`, extend the `meta` branch:

```python
        if name == "meta":
            parts = value.split(None, 1)
            if parts and parts[0].lower() == "ccli":
                if len(parts) < 2:
                    raise ChordProError(f"line {number}: {{meta: ccli}} has no number")
                field, value = "ccli", parts[1]
            elif parts and parts[0].lower() == "mode":
                mode = parts[1].strip() if len(parts) > 1 else ""
                if mode.lower() not in _MODES:
                    raise ChordProError(
                        f"line {number}: {{meta: mode}} takes minor or major, not {mode!r}"
                    )
                field, value = "mode", mode
```

- In `_is_known_directive`, replace the `is_ccli` line and the return with:

```python
    is_meta = name == "meta" and bool(parts) and parts[0].lower() in ("ccli", "mode")
    return name in _FIELDS or name in ("comment", "comment_italic", "key") or is_meta
```

- In `write`, add after the ccli pair:
   `("meta", None if song.mode is None else f"mode {song.mode}".rstrip()),`
   (the `.rstrip()` matches the ccli pair, so an empty or trailing-space mode reaches the
   check below instead of the generic ``would not read back unchanged`` message), and after
   the existing ccli padding check:

```python
    if song.mode is not None and song.mode.lower() not in _MODES:
        raise ChordProError(f"the mode value {song.mode!r} is not minor or major")
```

   In the first bullet of `write`'s docstring, after `an empty ``ccli``;`, add
   `a ``mode`` other than minor or major;` (keep each line within 100 characters when
   rewrapping).

- [x] **Step 4: Run the tests to see them pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_chordpro.py -q --no-testmon`
Expected: all pass. The `_songs()` and `_awkward_songs()` strategies now draw `mode`, so
"the property tests included" means the mode round-trips; the `mode extra` and
`mode directive line in a section` rows fail if the `_is_known_directive` edit is dropped.

- [x] **Step 5: Lint and commit**

```bash
uv run ruff format src/songsheets/chordpro.py tests/unit/test_chordpro.py
uv run ruff check src/songsheets/chordpro.py tests/unit/test_chordpro.py
uv run mypy src tests
git add src/songsheets/chordpro.py tests/unit/test_chordpro.py
```

```bash
git commit -m "feat(chordpro): read and write the {meta: mode minor} marker"
```

> **As built (`a12ee2a`):** diverged — one test docstring reworded and two lists re-wrapped to fit 100 columns, a `match=` pattern made a raw string; reason: line length and ruff.

### Task 3: The service line reads `roadmap` and minor keys

**Files:**

- Modify: `src/songsheets/service/model.py` (`SongEntry`; new `minor_key_problem`)
- Modify: `src/songsheets/service/description.py` (`_SONG_OPTIONS`, `_song`, `_keys`)
- Modify: `tests/compose_helpers.py` (`entry`), `tests/unit/test_service_model.py`,
  `tests/unit/test_service_description.py`

**Interfaces:**

- Consumes: Task 1's `Key`, `parse_key`, `parallel_minor`, `relative_minor`.
- Produces: `SongEntry.keys: tuple[Key, ...]`; `SongEntry.roadmap: str | None = None`
  (after `skip`, before `hymnal`); `SongEntry.chart_keys -> tuple[str, ...]` (major keys, as before);
  `SongEntry.capo_cue -> str | None` (written names); `SongEntry.minor -> tuple[bool, ...]`;
  `minor_key_problem(keys: tuple[Key, ...]) -> str | None`.

- [x] **Step 1: Move the existing tests to `Key` values**

- `tests/compose_helpers.py` `entry`: `keys=(parse_key("G"),)`; import `parse_key` from
  `songsheets.chords`.
- `tests/unit/test_service_model.py`: import `Key`, `parse_key` from `songsheets.chords`.
  Define `keys_of` once, directly above the `song` helper, and have `song` use it (its
  `keys: tuple[str, ...]` parameter stays): `keys=keys_of(*keys)`.

  ```python
  def keys_of(*texts: str) -> tuple[Key, ...]:
      """Return the keys a service line writes as ``texts``."""
      return tuple(parse_key(text) for text in texts)
  ```

- `tests/unit/test_service_description.py`:
  - import `KEYS`, `MINOR_KEYS` and `parse_key` from `songsheets.chords` (after the
    `datetime` and `pathlib` imports, before the `songsheets.service` imports);
  - in `test_songs`: `keys=(parse_key("D"),)` and `keys=(parse_key("C"),)` in the two
    `SongEntry(...)`, and `assert [key.name for key in songs[1].keys] == ["D", "E"]`;
  - the `(entry.name, entry.keys)` assertion near line 164 compares with
    `(parse_key("D"),)`; the `SongEntry(... keys=("G",))` near line 231 uses
    `(parse_key("G"),)`;
  - the `not a key` parameter (`key H`) expects these three literals (at the parameter's
    indent they are 95, 94 and 36 columns):

    ```python
                "line 3: key: 'H' is not a key; use a major key (C, Db, D, Eb, E, F, F#, Gb, "
                "G, Ab, A, Bb, B) or a minor one (Cm, C#m, Dm, D#m, Ebm, Em, Fm, F#m, Gm, "
                "G#m, Am, Bbm, Bm)",
    ```

  - add a sibling parameter of the same shape for the line `song Ipsum | key Hm`, expecting
    the same message with `'Hm'`, built from the imported lists so no second long literal
    is needed:

    ```python
                f"line 3: key: 'Hm' is not a key; use a major key ({', '.join(KEYS)}) "
                f"or a minor one ({', '.join(MINOR_KEYS)})",
    ```

  - delete the `minor key` parameter (`key Bm`; it is accepted now, Step 2);
  - both option lists (near lines 312 and 919) read
    `"line 3: song lines take key, arrangement, capo, note:, chart:, skip, roadmap, hymnal; "`.

- [x] **Step 2: Write the failing tests**

In `tests/unit/test_service_model.py`, import `minor_key_problem` from
`songsheets.service.model`, and add the minor cases to the existing classes rather than a
new class per attribute (the `song` helper takes strings, so minor keys work unchanged):

- In `TestChartKeys.test_chart_keys`, add the parameters:

  ```python
  pytest.param(("Em",), None, ("G",), id="a minor key: its relative major"),
  pytest.param(("Em",), 2, ("F",), id="key Em, capo 2: an F chart"),
  pytest.param(("Em", "F#m"), 2, ("F", "G"), id="a minor key change with a capo"),
  ```

- In `TestCapoCue.test_capo_cue`, add the parameters:

  ```python
  pytest.param(("Em",), 2, "capo 2 (Em)", id="a minor key"),
  pytest.param(("Em", "F#m"), 1, "capo 1 (Em,F#m)", id="a minor key change"),
  ```

Then add these classes (`TestMinor` and `TestMinorKeyProblem`):

```python
class TestMinor:
    """Tests of :attr:`songsheets.service.model.SongEntry.minor`."""

    @pytest.mark.parametrize(
        ("texts", "expected"),
        [
            (("Em",), (True,)),
            (("G",), (False,)),
            (("Em", "G"), (True, False)),
        ],
    )
    def test_flags_each_key_written_minor(
        self, texts: tuple[str, ...], expected: tuple[bool, ...]
    ) -> None:
        """When a song line writes keys, SongEntry.minor should flag each minor one.

        Function under test: :attr:`songsheets.service.model.SongEntry.minor`
        """
        # Arrange & Act
        flags = song(1, keys=texts).minor

        # Assert
        assert flags == expected


class TestMinorKeyProblem:
    """Tests of :func:`songsheets.service.model.minor_key_problem`."""

    @pytest.mark.parametrize(
        ("texts", "expected"),
        [
            (("Em",), None),
            (("Em", "F#m"), None),
            (("E",), "this song is minor; write key Em or key C#m"),
            (("Db",), "this song is minor; write key C#m or key Bbm"),
            (("Em", "G"), "this song is minor, and G is a major key; write Gm or Em in its place"),
            (("D", "E"), "this song is minor, and D is a major key; write Dm or Bm in its place"),
        ],
    )
    def test_names_the_minor_keys_meant(self, texts: tuple[str, ...], expected: str | None) -> None:
        """When a minor song is given keys, minor_key_problem should flag the first major one.

        Function under test: :func:`songsheets.service.model.minor_key_problem`
        """
        # Arrange & Act
        problem = minor_key_problem(keys_of(*texts))

        # Assert
        assert problem == expected
```

Add to `TestParseDescription` in `tests/unit/test_service_description.py`:

```python
    def test_minor_keys_and_a_road_map(self) -> None:
        """When song lines give minor keys and a road map, parse_description should keep them.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(
            "song Lorem | key Em | roadmap V1-V1-C",
            "song Ipsum | key C#m,G",
            "song Dolor | key Bm",
        )

        # Act
        songs = parse_description(text).songs[1:]  # [0] is with_lines's own song

        # Assert
        assert (songs[0].keys, songs[0].roadmap) == ((parse_key("Em"),), "V1-V1-C")
        assert songs[1].keys == (parse_key("C#m"), parse_key("G"))
        assert songs[2].chart_keys == ("D",)

    @pytest.mark.parametrize(
        ("line", "expected"),
        [
            ("song Lorem | key Dbm", "line 3: key: 'Dbm' is spelled C#m here; use one of "),
            ("song Lorem | key G | roadmap", "line 3: roadmap has no value"),
        ],
    )
    def test_a_wrong_minor_key_or_an_empty_road_map_is_a_fault(
        self, line: str, expected: str
    ) -> None:
        """When a key is misspelled or a road map is empty, parse_description should say so.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange & Act
        problems = problems_of(with_lines(line))

        # Assert
        assert len(problems) == 1
        assert problems[0].startswith(expected)
```

(`with_lines` puts its own `song Lorem | key G` on line 2 and numbers the first line it is
given 3, as the existing `line 3:` tests show; its own song is `songs[0]`, which is why the
test slices it off.)

- [x] **Step 3: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_service_model.py tests/unit/test_service_description.py -q --no-testmon`
Expected: FAIL. `test_service_model.py` stops at collection with
`cannot import name 'minor_key_problem'`, which is the expected failure, not a broken
environment.

- [x] **Step 4: Implement**

`src/songsheets/service/model.py`:

```python
from songsheets.chords import KEYS, Key, key_pitch, parallel_minor, relative_minor
```

In `SongEntry`: the docstring's second sentence becomes "``keys`` holds the service key, or
two keys for a song that changes key, as written (a minor key such as ``Em`` included).
``roadmap`` replaces the song source's road map for this service."; `keys: tuple[Key, ...]`;
after `skip`, before `hymnal`, `roadmap: str | None = None`. Then:

```python
    @property
    def chart_keys(self) -> tuple[str, ...]:
        """The keys the chart is written in: each key's major, ``capo`` half steps lower.

        ``key Bb | capo 3`` gives a G chart and ``key Em`` a G chart. Of the two spellings of
        one pitch, the one that comes first in :data:`songsheets.chords.KEYS` is used.
        """
        majors = tuple(key.major for key in self.keys)
        if self.capo is None:
            return majors
        return tuple(_key_below(major, self.capo) for major in majors)

    @property
    def capo_cue(self) -> str | None:
        """The cue for the road map line, ``capo 3 (Bb)`` or ``capo 2 (Em)``, else None."""
        if self.capo is None:
            return None
        return f"capo {self.capo} ({','.join(key.name for key in self.keys)})"

    @property
    def minor(self) -> tuple[bool, ...]:
        """For each key, whether the service line wrote it minor."""
        return tuple(key.minor for key in self.keys)
```

After `_key_below`:

```python
def minor_key_problem(keys: tuple[Key, ...]) -> str | None:
    """Return what is wrong with ``keys`` for a song marked minor, or None when all are minor.

    The message offers the two minor keys the first major key may have meant: the one on its
    tonic and its relative minor (``key E``: ``Em`` or ``C#m``).
    """
    major = next((key for key in keys if not key.minor), None)
    if major is None:
        return None
    same, relative = parallel_minor(major.name), relative_minor(major.name)
    if len(keys) == 1:
        return f"this song is minor; write key {same} or key {relative}"
    return (
        f"this song is minor, and {major.name} is a major key; "
        f"write {same} or {relative} in its place"
    )
```

`src/songsheets/service/description.py`:

- change the import to `from songsheets.chords import ChordError, Key, parse_key`
  (`check_key` has no other use in this file);
- `_SONG_OPTIONS = ("key", "arrangement", "capo", "note:", "chart:", "skip", "roadmap",
  "hymnal")`;
- in `_song`, pass `roadmap=options.get("roadmap")` to `SongEntry`;
- `_keys` returns `tuple[Key, ...]`:

```python
def _keys(reader: _Reader, number: int, value: str | None) -> tuple[Key, ...]:
    """Return the keys of a ``key`` option, recording a fault for a missing or wrong one."""
    if value is None:
        reader.fail(number, "song has no key option (key D, or key D,E for a key change)")
        return ()
    texts = tuple(part.strip() for part in value.split(","))
    if len(texts) > 2:
        reader.fail(number, f"key takes one key or two, not {_shown(value)!r}")
        return ()
    keys: list[Key] = []
    for text in texts:
        try:
            # The message quotes the key, so a key of several words is checked as shown.
            keys.append(parse_key(text if len(text.split()) <= 2 else _shown(text)))
        except ChordError as error:
            reader.fail(number, f"key: {error}")
    return tuple(keys)
```

- [x] **Step 5: Run the tests to see them pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_service_model.py tests/unit/test_service_description.py tests/unit/test_service_resolve.py tests/unit/test_service_songs.py tests/unit/test_command_service_build.py tests/unit/test_command_service_write.py tests/unit/test_compose_combined_chords.py tests/unit/test_compose_combined_lyrics.py -q --no-testmon`
Expected: all pass (the others use `entry` and read real descriptions through `_keys` and `_song`).

- [x] **Step 6: Lint, type-check and commit**

```bash
uv run ruff format src/songsheets/service tests/compose_helpers.py tests/unit/test_service_model.py tests/unit/test_service_description.py
uv run ruff check src/songsheets/service tests/compose_helpers.py tests/unit/test_service_model.py tests/unit/test_service_description.py
uv run mypy src tests
git add src/songsheets/service/model.py src/songsheets/service/description.py tests/compose_helpers.py tests/unit/test_service_model.py tests/unit/test_service_description.py
```

```bash
git commit -m "feat(service): read roadmap and minor keys on a song line"
```

> **As built (`d4015af`):** diverged — the option-list message literal in two tests is split into two adjacent strings (same text); reason: line length.

### Task 4: The key-change cue in minor form

**Files:**

- Modify: `src/songsheets/compose/model.py` (`PacketOptions`)
- Modify: `src/songsheets/compose/chart.py` (`_chart`, `_body`, new `_cue_keys`)
- Modify: `src/songsheets/compose/packet.py` (`packet_chart`)
- Test: `tests/unit/test_compose_packet.py` (`TestPacketChart`)

**Interfaces:**

- Consumes: Task 1's `relative_minor`.
- Produces: `PacketOptions.minor: tuple[bool, ...] = ()`;
  `packet_chart(song, keys, *, skip=(), hymnal=None, cues=(), minor=(), sheet=PACKET)`.

- [x] **Step 1: Write the failing tests**

Add to `TestPacketChart` (the module's `KEY_CHANGE` source is a chorus in G, then
`{key: A}` and the same chorus):

```python
    @pytest.mark.parametrize(
        ("keys", "minor", "cue"),
        [
            pytest.param(("G", "A"), (True, True), "Chorus  modulate to F#m", id="both minor"),
            pytest.param(("G",), (True,), "Chorus  modulate to F#m", id="one flag for one key"),
            pytest.param(("F", "G"), (True, True), "Chorus  modulate to Em", id="a lower chart"),
            pytest.param(("G", "A"), (True, False), "Chorus  modulate to A", id="first only"),
            pytest.param(("G", "A"), (False, True), "Chorus  modulate to F#m", id="second only"),
        ],
    )
    def test_the_key_change_cue_names_a_minor_key_when_told(
        self, keys: tuple[str, ...], minor: tuple[bool, ...], cue: str
    ) -> None:
        """When the keys were written minor, packet_chart should cue the relative minor.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        built = packet_chart(song_of(*KEY_CHANGE), keys, minor=minor)

        # Assert
        assert cue in texts(built.document)

    @pytest.mark.parametrize("minor", [(), (False, False)])
    def test_the_key_change_cue_names_the_chart_key_unless_told(
        self, minor: tuple[bool, ...]
    ) -> None:
        """When no key is written minor, packet_chart should cue the chart key.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        built = packet_chart(song_of(*KEY_CHANGE), ("G", "A"), minor=minor)

        # Assert
        assert "Chorus  modulate to A" in texts(built.document)

    def test_a_minor_flag_for_each_key_or_none(self) -> None:
        """When the minor flags do not match the keys, packet_chart should raise.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="one minor flag per key"):
            packet_chart(song_of(*KEY_CHANGE), ("G",), minor=(True, True))
```

- [x] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_packet.py -q --no-testmon`
Expected: FAIL (`unexpected keyword argument 'minor'`).

- [x] **Step 3: Implement**

`compose/model.py`, in `PacketOptions` after `cues`:

```python
    minor: tuple[bool, ...] = ()
    """One flag per key asked for: a minor one prints its key-change cue as the relative
    minor of the chart key (``modulate to F#m``). Empty prints the chart key."""
```

`compose/chart.py`: import `relative_minor` from `songsheets.chords`. Add `_cue_keys` just
above `_modulate_cue`:

```python
def _cue_keys(targets: tuple[str | None, ...], minor: tuple[bool, ...]) -> tuple[str | None, ...]:
    """Return the key each key-change cue names: the target, or its relative minor.

    ``minor`` holds one flag per key the caller asked for (the caller has checked the
    count); a single flag applies to every target (one key moving a two-key source).
    Empty, or a numbers chart, keeps the targets.
    """
    if not minor:
        return targets
    flags = minor if len(minor) == len(targets) else (minor[0],) * len(targets)
    return tuple(
        relative_minor(target) if flag and target is not None else target
        for target, flag in zip(targets, flags, strict=True)
    )
```

In `_chart`, after `targets = _targets(source_keys, keys)`:

```python
    cue_keys = _cue_keys(targets, packet.minor if packet is not None else ())
```

and call `_body(song, source_keys, targets, cue_keys, skipped, columns, sheet, notes)`. In
`_body`, add the parameter `cue_keys: tuple[str | None, ...]` after `targets`, say in its
docstring "``cue_keys`` is the key each key-change cue names (``targets``, or their minor
form)", and change the cue line to
`modulate = _modulate_cue(printed_key, source_keys[key_number], cue_keys[key_number])`.

`compose/packet.py`: add `minor: tuple[bool, ...] = ()` after `cues`; in the docstring add
"``minor`` (one flag per key, or none) prints a key-change cue in minor form:
``modulate to F#m``." and to `Raises:` "or ``minor`` flags that are not one per key". Before
the `return`:

```python
    if minor and len(minor) != len(keys):
        raise ComposeError(f"key {','.join(keys)}: give one minor flag per key")
    return _chart(song, keys, skip, False, sheet, PacketOptions(hymnal, cues, minor))
```

- [x] **Step 4: Run the tests to see them pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_packet.py tests/unit/test_compose_chart.py -q --no-testmon`
Expected: all pass; the keyed and numbers chart tests are unchanged.

- [x] **Step 5: Lint and commit**

```bash
uv run ruff format src/songsheets/compose/model.py src/songsheets/compose/chart.py src/songsheets/compose/packet.py tests/unit/test_compose_packet.py
uv run ruff check src/songsheets/compose/model.py src/songsheets/compose/chart.py src/songsheets/compose/packet.py tests/unit/test_compose_packet.py
uv run mypy src tests
git add src/songsheets/compose/model.py src/songsheets/compose/chart.py src/songsheets/compose/packet.py tests/unit/test_compose_packet.py
```

```bash
git commit -m "feat(compose): print a minor key-change cue for minor service keys"
```

> **As built (`e1c5009`):** matches plan.

### Task 5: The sections a road map leaves out

**Files:**

- Modify: `src/songsheets/compose/roadmap.py` (new `RoadmapDrop`, `unnamed_sections`)
- Test: `tests/unit/test_compose_roadmap.py` (new class `TestUnnamedSections`)

**Interfaces:**

- Consumes: `Resolver`, `parse_roadmap` (same module); `groups`, `section_names`,
  `skipped_sections` (`compose.sections`).
- Produces: `RoadmapDrop(names: tuple[str, ...], notes: tuple[str, ...])` (frozen);
  `unnamed_sections(song: Song, roadmap: str, skip: tuple[str, ...] = ()) -> RoadmapDrop`.

- [x] **Step 1: Write the failing tests**

In the module's import from `songsheets.compose.roadmap`, add `RoadmapDrop` after
`Resolver` and `unnamed_sections` after `split_blocks`. Put these constants directly after
`CHORUS_IN_TWO_KEYS`, with the other source constants:

```python
THREE_SECTIONS = song(None, VERSE_1, VERSE_2, CHORUS)
"""Verse 1, Verse 2 and a Chorus, with no road map of its own."""

TWO_CHORUSES = song(
    None,
    VERSE_1,
    section("chorus", "", "Dolor sit amet"),
    section("chorus", "", "Amet dolor sit"),
)
"""Verse 1, then two Choruses with different words (named Chorus and Chorus#2)."""
```

Put `TestUnnamedSections` at the end of the file:

```python
class TestUnnamedSections:
    """Tests of :func:`songsheets.compose.roadmap.unnamed_sections`."""

    @pytest.mark.parametrize(
        ("source", "roadmap", "skip", "names"),
        [
            pytest.param(THREE_SECTIONS, "V1-V1-C", (), ("Verse 2",), id="a verse twice"),
            pytest.param(THREE_SECTIONS, "V1-C-V2-C", (), (), id="every section"),
            pytest.param(CHORUS_IN_TWO_KEYS, "V1-C-V2-C", (), (), id="chorus in two keys"),
            pytest.param(CHORUS_IN_TWO_KEYS, "V1-C", (), ("Verse 2",), id="the group stays"),
            pytest.param(THREE_SECTIONS, "V1-C-V2-C", ("Chorus",), (), id="skipped and named"),
            pytest.param(THREE_SECTIONS, "V1-V2", ("Chorus",), ("Chorus",), id="in both"),
            pytest.param(TWO_CHORUSES, "V1-C", ("Chorus",), ("Chorus",), id="skip picks the copy"),
        ],
    )
    def test_names_the_sections_no_token_names(
        self, source: Song, roadmap: str, skip: tuple[str, ...], names: tuple[str, ...]
    ) -> None:
        """When a road map leaves sections out, unnamed_sections should name them by group.

        Function under test: :func:`songsheets.compose.roadmap.unnamed_sections`
        """
        # Arrange & Act
        drop = unnamed_sections(source, roadmap, skip)

        # Assert
        assert drop == RoadmapDrop(names, ())

    @pytest.mark.parametrize(
        ("roadmap", "note"),
        [
            ("V1-V2-Chor", "road map token Chor is taken to mean Chorus"),
            ("V1-V2-C-I", "road map token I has no section, so it makes no slide"),
        ],
    )
    def test_a_guess_or_a_missing_instrumental_is_a_note(self, roadmap: str, note: str) -> None:
        """When a token is guessed or names no instrumental, unnamed_sections should note it.

        Function under test: :func:`songsheets.compose.roadmap.unnamed_sections`
        """
        # Arrange & Act
        drop = unnamed_sections(THREE_SECTIONS, roadmap)

        # Assert
        assert drop.notes == (note,)

    def test_a_token_that_names_no_section_is_an_error(self) -> None:
        """When a token names no section, unnamed_sections should raise, naming the token.

        Function under test: :func:`songsheets.compose.roadmap.unnamed_sections`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="road map token V5 names no section"):
            unnamed_sections(THREE_SECTIONS, "V1-V5-C")

    @pytest.mark.parametrize(
        ("roadmap", "skip"),
        [("V1", ("Verse 1",)), ("V1-V2-C", ("Verse 1", "Verse 2", "Chorus"))],
    )
    def test_nothing_left_is_an_error(self, roadmap: str, skip: tuple[str, ...]) -> None:
        """When the road map and skip leave no section, unnamed_sections should raise.

        Function under test: :func:`songsheets.compose.roadmap.unnamed_sections`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="the road map and skip leave no section"):
            unnamed_sections(THREE_SECTIONS, roadmap, skip)

    def test_a_skip_name_that_matches_nothing_is_an_error(self) -> None:
        """When skip names no section, unnamed_sections should raise, naming the skip name.

        Function under test: :func:`songsheets.compose.roadmap.unnamed_sections`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="--skip Nope: the song has no section"):
            unnamed_sections(THREE_SECTIONS, "V1", ("Nope",))
```

In the `skip picks the copy` row, the token `C` resolves to `Chorus#2` only because the
first chorus is skipped, so the first chorus is the one no token names. Without
`skipped=` in the `Resolver` call the result would be `("Chorus#2",)`: the row is what
keeps decision D27 (a bare `Chorus` still means the first written chorus) tested.

- [x] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_roadmap.py -q --no-testmon`
Expected: collection error, `cannot import name 'RoadmapDrop'`.

- [x] **Step 3: Implement**

In `compose/roadmap.py`, the import from `songsheets.compose.sections` becomes
`check_repeated_labels, groups, removed_groups, section_names, sections, skipped_sections,
word_lines` (ruff wraps it). Then add after `kept_roadmap`:

```python
NOTHING_LEFT = "the road map and skip leave no section"
"""The error when a service line's road map and ``skip`` together drop every section."""


@dataclass(frozen=True)
class RoadmapDrop:
    """What a service line's road map leaves out of a song (service spec section 1)."""

    names: tuple[str, ...]
    """The sections no token names, as ``--skip`` names them (``Chorus#2``), in written order."""
    notes: tuple[str, ...]
    """The resolver's notes: tokens matched by a guess, ``I``/``E``/``O`` with no section."""


def unnamed_sections(song: Song, roadmap: str, skip: tuple[str, ...] = ()) -> RoadmapDrop:
    """Return the sections a service line's ``roadmap`` never names, and the notes it makes.

    A section counts as named when a token names any section of its group, so a chorus
    written out again after a key change stays when the road map names ``C``. ``skip`` (the
    service line's own) is applied first, so a token picks a section it leaves in. Unlike a
    source's own road map, a token that names no section is an error here.

    Raises:
        ComposeError: a token names no section or two (from :meth:`Resolver.resolve`), a
            ``skip`` name matches no section, ``skip`` and the road map leave no section, or
            two sections would get one name (from
            :func:`~songsheets.compose.sections.section_names`).

    """
    names = section_names(song)
    # skipped_sections would refuse this with its own --skip message; say the same thing as below.
    if names and set(skip) >= set(names):
        raise ComposeError(NOTHING_LEFT)
    resolver = Resolver(song, skipped=skipped_sections(song, skip))
    named: set[int] = set()
    for token in parse_roadmap(roadmap):
        found = resolver.resolve(token)
        if found is not None:
            named.add(found.group)
    found_groups = groups(song)
    dropped = tuple(name for index, name in enumerate(names) if found_groups[index] not in named)
    if names and set(skip) | set(dropped) >= set(names):
        raise ComposeError(NOTHING_LEFT)
    return RoadmapDrop(dropped, tuple(resolver.notes))
```

(`Found.group` is the group's first section, as `groups(song)[index]` is, so the two
compare directly; `_note_unnamed` relies on the same.)

- [x] **Step 4: Run the tests to see them pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_compose_roadmap.py -q --no-testmon`
Expected: all pass.

- [x] **Step 5: Lint and commit**

```bash
uv run ruff format src/songsheets/compose/roadmap.py tests/unit/test_compose_roadmap.py
uv run ruff check src/songsheets/compose/roadmap.py tests/unit/test_compose_roadmap.py
uv run mypy src tests
uv run lint-imports
git add src/songsheets/compose/roadmap.py tests/unit/test_compose_roadmap.py
```

```bash
git commit -m "feat(compose): list the sections a service road map leaves out"
```

> **As built (`d7bb9bc`):** matches plan.

### Task 6: The service command uses the road map, minor keys and the marker

**Files:**

- Modify: `src/songsheets/commands/service.py` (`_song_part`, new `_with_roadmap`)
- Test: `tests/unit/test_command_service_build.py` (new class
  `TestPlanServiceRoadmapAndMinorKeys`)

**Interfaces:**

- Consumes: `SongEntry.roadmap`, `.minor`, `.chart_keys`, `minor_key_problem` (Task 3);
  `Song.is_minor` (Task 2); `packet_chart(..., minor=...)` (Task 4); `unnamed_sections`
  (Task 5); `dropped_notes`, `section_names` (`compose.sections`, existing).
- Produces: nothing later tasks use.

- [x] **Step 1: Write the failing tests**

In `tests/unit/test_command_service_build.py` add
`from tests.service_tree import write_source` directly after the `tests.service_folder`
import block, then add:

```python
ROADMAP_BODY = (
    "{key: G}",
    "{x_roadmap: V1-C-V2-C}",
    "{start_of_verse: Verse 1}",
    "[G]Quis nostrud exercitation",
    "{end_of_verse}",
    "{start_of_verse: Verse 2}",
    "[G]Ullamco laboris nisi",
    "{end_of_verse}",
    "{start_of_chorus}",
    "[C]Duis aute irure",
    "{end_of_chorus}",
)
"""A first song with two verses, a chorus and a road map of its own; its words appear
nowhere else in the Lorem service (the reading text holds ``Lorem ipsum dolor``)."""

KEY_CHANGE_BODY = (
    "{key: G}",
    "{start_of_chorus}",
    "[C]Velit esse [D]cillum",
    "{end_of_chorus}",
    "{key: A}",
    "{start_of_chorus}",
    "[D]Velit esse [E]cillum",
    "{end_of_chorus}",
)
"""A first song whose chorus is written again after a key change to A."""

KEY_CHANGE_ROADMAP_BODY = (
    "{key: G}",
    "{start_of_verse: Verse 1}",
    "[G]Quis nostrud exercitation",
    "{end_of_verse}",
    "{start_of_verse: Verse 2}",
    "[G]Ullamco laboris nisi",
    "{end_of_verse}",
    "{start_of_chorus}",
    "[C]Duis aute irure",
    "{end_of_chorus}",
    "{key: A}",
    "{start_of_chorus}",
    "[D]Duis aute irure",
    "{end_of_chorus}",
)
"""A first song with two verses and a chorus that is written again after a key change."""

TWO_CHORUS_BODY = (
    "{key: G}",
    "{start_of_verse: Verse 1}",
    "[G]Quis nostrud exercitation",
    "{end_of_verse}",
    "{start_of_chorus}",
    "[C]Duis aute irure",
    "{end_of_chorus}",
    "{start_of_chorus}",
    "[C]Dolor in reprehenderit",
    "{end_of_chorus}",
)
"""A first song with a verse and two choruses that differ in words."""

FIRST = f"song 1, {FIRST_SONG}: "
"""How a run's message about the first song begins."""


def with_first_song(tmp_path: Path, option: str, *body: str) -> Path:
    """Make the Lorem service with the first song's source ``body`` and ``option`` on its line."""
    description = make_service(tmp_path)
    write_source(songs_of(description) / FIRST_SONG, title=TITLES[0], body=body)
    edit_description(description, "| key G\n", f"| {option}\n")
    return description


class TestPlanServiceRoadmapAndMinorKeys:
    """Tests of :func:`songsheets.commands.service.plan_service`: road map and minor keys."""

    def test_a_road_map_repeats_a_verse_and_drops_the_rest(self, tmp_path: Path) -> None:
        """When a song line has a road map, plan_service should build the song to it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, "key G | roadmap V1-V1-C", *ROADMAP_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        chords, lyrics = printed_of(plan, 0), printed_of(plan, 1)
        assert any(text.startswith("V1-V1-C") for text in chords)
        assert not any("Ullamco laboris" in text for text in chords + lyrics)
        assert sum("Quis nostrud" in text for text in lyrics) == 1
        assert any("(Verse 1)" in text for text in lyrics)
        assert [note for note in plan.notes if "Verse 2" in note] == [
            f"{FIRST}the road map leaves out Verse 2"
        ]

    def test_skip_applies_after_the_road_map(self, tmp_path: Path) -> None:
        """When a song line has a road map and skip, plan_service should drop both, noted once.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        option = "key G | roadmap V1-C | skip Verse 2"
        description = with_first_song(tmp_path, option, *ROADMAP_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        assert [note for note in plan.notes if "Verse 2" in note] == [
            f"{FIRST}the road map leaves out Verse 2"
        ]
        assert not any("Ullamco laboris" in text for text in printed_of(plan, 0))

    def test_a_road_map_supplies_a_missing_one(self, tmp_path: Path) -> None:
        """When the source has no road map, plan_service should print the line's, no note.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        body = tuple(line for line in ROADMAP_BODY if not line.startswith("{x_roadmap"))
        description = with_first_song(tmp_path, "key G | roadmap V1-C-V2-C", *body)

        # Act
        plan = plan_of(description)

        # Assert
        assert any(text.startswith("V1-C-V2-C") for text in printed_of(plan, 0))
        assert not any(note.startswith(FIRST) and "x_roadmap" in note for note in plan.notes)

    @pytest.mark.parametrize(
        ("roadmap", "left_out"),
        [("V1-C-V2-C", []), ("V1-C", ["Verse 2"])],
    )
    def test_a_chorus_written_again_in_a_new_key_stays(
        self, tmp_path: Path, roadmap: str, left_out: list[str]
    ) -> None:
        """When a road map names a chorus written again in a new key, plan_service keeps both.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        option = f"key G,A | roadmap {roadmap}"
        description = with_first_song(tmp_path, option, *KEY_CHANGE_ROADMAP_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        assert "Chorus  modulate to A" in printed_of(plan, 0)
        assert [n for n in plan.notes if "road map leaves out" in n] == [
            f"{FIRST}the road map leaves out {name}" for name in left_out
        ]

    @pytest.mark.parametrize(
        ("roadmap", "note"),
        [
            ("V1-V2-Chor", "road map token Chor is taken to mean Chorus"),
            ("V1-V2-C-I", "road map token I has no section, so it makes no slide"),
        ],
    )
    def test_a_guessed_or_missing_token_is_noted(
        self, tmp_path: Path, roadmap: str, note: str
    ) -> None:
        """When a road map token is guessed or names no instrumental, plan_service notes it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, f"key G | roadmap {roadmap}", *ROADMAP_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        assert plan.notes.count(f"{FIRST}{note}") == 1

    def test_skip_that_names_a_section_the_road_map_leaves_out_is_noted_once(
        self, tmp_path: Path
    ) -> None:
        """When skip names the chorus a road map leaves out, plan_service keeps the other one.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        option = "key G | roadmap V1-C | skip Chorus"
        description = with_first_song(tmp_path, option, *TWO_CHORUS_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        lyrics = printed_of(plan, 1)
        assert [n for n in plan.notes if "road map leaves out" in n] == [
            f"{FIRST}the road map leaves out Chorus"
        ]
        assert sum("Dolor in reprehenderit" in text for text in lyrics) == 1
        assert not any("Duis aute irure" in text for text in lyrics)

    @pytest.mark.parametrize(
        ("option", "message"),
        [
            ("key G | roadmap V1-V5-C", "road map token V5 names no section"),
            ("key G | roadmap V1 | skip Verse 1", "the road map and skip leave no section"),
        ],
    )
    def test_a_road_map_that_cannot_be_used_stops_the_run(
        self, tmp_path: Path, option: str, message: str
    ) -> None:
        """When a road map names nothing or leaves nothing, plan_service should name the song.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, option, *ROADMAP_BODY)

        # Act & Assert
        with pytest.raises(CommandError, match=f"^{FIRST}{message}"):
            plan_of(description)

    def test_a_pasted_chart_keeps_its_road_map(self, tmp_path: Path) -> None:
        """When a chart: song has a road map, plan_service should say the chart keeps its own.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path, lines=chart_song_lines("| roadmap V1"))
        write_chart(description, lorem_chart())

        # Act
        plan = plan_of(description)

        # Assert
        assert f"{FIRST}the pasted chart keeps its own road map" in plan.notes

    def test_a_pasted_chart_with_a_source_notes_no_left_out_section(
        self, tmp_path: Path
    ) -> None:
        """When a chart: song has a road map, plan_service should not note left-out sections.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path, lines=chart_song_lines("| roadmap V1"))
        write_source(songs_of(description) / FIRST_SONG, title=TITLES[0], body=ROADMAP_BODY)
        write_chart(description, lorem_chart())

        # Act
        plan = plan_of(description)

        # Assert
        assert f"{FIRST}the pasted chart keeps its own road map" in plan.notes
        assert not any("road map leaves out" in note for note in plan.notes)

    def test_a_pasted_chart_song_prints_its_words_in_road_map_order(
        self, tmp_path: Path
    ) -> None:
        """When a chart: song has a road map, plan_service should order its words by it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path, lines=chart_song_lines("| roadmap V1-V1-C"))
        write_source(songs_of(description) / FIRST_SONG, title=TITLES[0], body=ROADMAP_BODY)
        write_chart(description, lorem_chart())

        # Act
        lyrics = printed_of(plan_of(description), 1)

        # Assert
        assert sum("Quis nostrud" in text for text in lyrics) == 1
        assert "(Verse 1)" in lyrics
        assert not any("Ullamco laboris" in text for text in lyrics)

    def test_a_pasted_chart_with_no_source_and_a_road_map_builds(self, tmp_path: Path) -> None:
        """When a chart: song with no source has a road map, plan_service should only note it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(
            tmp_path, lines=chart_song_lines("| roadmap V1-V5 | hymnal 133")
        )
        write_chart(description, lorem_chart())
        remove_source(description)

        # Act
        plan = plan_of(description, hymnal="TWC")

        # Assert
        assert f"{FIRST}the pasted chart keeps its own road map" in plan.notes

    @pytest.mark.parametrize(
        ("option", "cue"),
        [
            ("key Em | capo 2", "capo 2 (Em)"),
            ("key Em,F#m", "Chorus  modulate to F#m"),
            ("key Em", "Chorus  modulate to F#m"),
            ("key Em,F#m | capo 2", "Chorus  modulate to Em"),
            ("key D,E | capo 2", "Chorus  modulate to D"),
        ],
    )
    def test_minor_keys_print_minor_cues(self, tmp_path: Path, option: str, cue: str) -> None:
        """When a song line gives minor keys, plan_service should print minor cues.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, option, *KEY_CHANGE_BODY)

        # Act
        printed = printed_of(plan_of(description), 0)

        # Assert
        assert cue in printed

    @pytest.mark.parametrize(
        ("option", "message"),
        [
            ("key G", "this song is minor; write key Gm or key Em"),
            ("key Db", "this song is minor; write key C#m or key Bbm"),
            ("key Em,A", "this song is minor, and A is a major key; write Am or F#m in its place"),
        ],
    )
    def test_a_minor_song_given_a_major_key_stops_the_run(
        self, tmp_path: Path, option: str, message: str
    ) -> None:
        """When a song marked minor gets a major key, plan_service should ask which was meant.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        body = ("{meta: mode minor}", *KEY_CHANGE_BODY)
        description = with_first_song(tmp_path, option, *body)

        # Act & Assert
        with pytest.raises(CommandError, match=f"^{FIRST}{message}$"):
            plan_of(description)

    def test_a_minor_song_with_a_pasted_chart_given_a_major_key_stops_the_run(
        self, tmp_path: Path
    ) -> None:
        """When a song marked minor with a pasted chart gets a major key, plan_service stops.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path, lines=chart_song_lines("| roadmap V1"))
        body = ("{meta: mode minor}", *KEY_CHANGE_BODY)
        write_source(songs_of(description) / FIRST_SONG, title=TITLES[0], body=body)
        write_chart(description, lorem_chart())
        message = "this song is minor; write key Gm or key Em"

        # Act & Assert
        with pytest.raises(CommandError, match=f"^{FIRST}{message}$"):
            plan_of(description)

    @pytest.mark.parametrize("marker", [("{meta: mode minor}",), ()])
    def test_a_minor_key_builds_marked_or_not(
        self, tmp_path: Path, marker: tuple[str, ...]
    ) -> None:
        """When a song line gives a minor key, plan_service should build it, marked or not.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, "key Em,F#m", *marker, *KEY_CHANGE_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        assert any("Velit esse" in text for text in printed_of(plan, 0))
        assert "Chorus  modulate to F#m" in printed_of(plan, 0)
```

`match` takes a regular expression. These messages hold no regex special character (`,`,
`;` and `#` are plain), so they are used as they are; wrap a message in `re.escape` if one
ever holds `(`, `.` or `?`.

- [x] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_service_build.py -q --no-testmon -k TestPlanServiceRoadmapAndMinorKeys`
Expected: the road map tests, the pasted-chart notes tests, the minor cue cases other than
`key D,E | capo 2`, and the major-key-given tests FAIL (the road map is ignored and
no minor cue is printed); the rest may pass already.

- [x] **Step 3: Implement**

In `commands/service.py` add the imports (ruff `I` rejects a wrong order, and Step 5 runs
`ruff check` without `--fix`):

- `from songsheets.compose.roadmap import unnamed_sections` and
  `from songsheets.compose.sections import dropped_notes, section_names`, in that order,
  right after the `songsheets.compose.packet` import line;
- the model import becomes the wrapped
  `from songsheets.service.model import (Reading, ServiceError, ServiceSection, SongEntry, minor_key_problem)`
  (classes before functions; `ruff format` wraps it).

Add before `_song_part`:

```python
def _with_roadmap(
    source: chordpro.Song, entry: SongEntry, notes: list[str], *, pasted: bool
) -> tuple[chordpro.Song, tuple[str, ...], frozenset[str]]:
    """Apply a service line's road map: the song to build, its skip list, the notes it hides.

    The sections the road map leaves out join ``skip`` once each and get one note each,
    ``the road map leaves out Verse 2``, in place of the chart's own ``dropped ...`` note
    for them, which the caller leaves out (service spec section 1). ``pasted`` is for a
    ``chart:`` song: the road map is still checked and still orders the lyrics, but the
    ``leaves out`` notes and the hidden notes are left out, because the pasted chart is
    not rebuilt and still shows every section.

    Raises:
        ComposeError: as :func:`songsheets.compose.roadmap.unnamed_sections`.

    """
    assert entry.roadmap is not None  # only called for a line with a road map
    drop = unnamed_sections(source, entry.roadmap, entry.skip)
    skip = entry.skip + tuple(name for name in drop.names if name not in entry.skip)
    label = f"song {entry.number}, {entry.name}"
    notes.extend(f"{label}: {note}" for note in drop.notes)
    changed = replace(source, roadmap=entry.roadmap)
    if pasted:
        return changed, skip, frozenset()
    positions = frozenset(section_names(source).index(name) for name in drop.names)
    notes.extend(f"{label}: the road map leaves out {name}" for name in drop.names)
    return changed, skip, frozenset(dropped_notes(source, positions))
```

In `_song_part`, extend the docstring with: "A road map on the service line replaces the
source's for this service (:func:`_with_roadmap`); a pasted chart keeps its own, and only
its words in the lyrics file follow the road map. A song marked ``{meta: mode minor}``
stops the run when the line gives it a major key, whether or not the chart is pasted."
Then the whole body after the docstring becomes (only the lines marked in the prose below
the block are new):

```python
    entry = song.entry
    label = f"song {entry.number}, {entry.name}"
    skip = entry.skip
    hidden: frozenset[str] = frozenset()
    try:
        source = None if song.source is None else chordpro.read_file(song.source)
        if source is not None and source.is_minor:
            problem = minor_key_problem(entry.keys)
            if problem is not None:
                raise CommandError(f"{label}: {problem}")
        if entry.roadmap is not None:
            if song.chart is not None:
                notes.append(f"{label}: the pasted chart keeps its own road map")
            if source is not None:
                source, skip, hidden = _with_roadmap(
                    source, entry, notes, pasted=song.chart is not None
                )
        number = _number_for(entry, source, choice, hymns, notes)
        print_words = in_lyrics_file and number is None
        if print_words and source is None:
            raise CommandError(
                f"{label}: needs a song source for its words in the lyrics file; "
                "import one first"
            )
        if song.chart is not None:
            built = pasted_chart(read_docx(song.chart), song.chart.name)
            if number is not None:
                notes.append(f"{label}: the pasted chart is not given the hymnal number")
        else:
            cues = tuple(cue for cue in (entry.capo_cue, entry.note) if cue)
            assert source is not None  # only a ``chart:`` song may have no source
            built = packet_chart(
                source,
                entry.chart_keys,
                skip=skip,
                hymnal=number,
                cues=cues,
                minor=entry.minor,
            )
        lyrics = None
        if print_words:
            assert source is not None  # checked above
            lyrics = slide_lyrics(source, skip=skip, with_license=False).document
    except (ComposeError, DocxError, chordpro.ChordProError, OSError) as error:
        raise CommandError(f"{label}: {error}") from error
    notes.extend(f"{label}: {note}" for note in built.notes if note not in hidden)
    # the title lines and the return are unchanged
```

Compare this body with the function as it stands before editing: the new lines are the
`label`, `skip` and `hidden` assignments, the mode check, the whole `entry.roadmap` block,
`skip=skip` and `minor=entry.minor` in `packet_chart`, `skip=skip` in `slide_lyrics`, and
the `hidden` filter on the last `notes.extend`. Every other line, including any f-string
that spells the prefix out, stays as it was (use `label` where the function already builds
that prefix); if a line you find differs from the one shown in an unmarked place, keep the
existing line.

- [x] **Step 4: Run the tests to see them pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_service_build.py tests/unit/test_command_service_write.py -q --no-testmon`
Expected: all pass.

- [x] **Step 5: Lint, type-check and commit**

```bash
uv run ruff format src/songsheets/commands/service.py tests/unit/test_command_service_build.py
uv run ruff check src/songsheets/commands/service.py tests/unit/test_command_service_build.py
uv run mypy src tests
uv run lint-imports
git add src/songsheets/commands/service.py tests/unit/test_command_service_build.py
```

```bash
git commit -m "feat(service): build a song to its service road map and minor key"
```

> **As built (`974ca88`):** matches plan.

### Task 7: The specs and the README

**Files:**

- Modify: `docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md` (4.1, 4.4, 12.4)
- Modify: `docs/superpowers/specs/2026-12-18-service-roadmap-and-minor-keys-design.md`
  (section 2: add `parallel_minor`; section 4: first sentence)
- Modify: `README.md` (the Service paragraph and the `sheets service` row)

- [x] **Step 1: Amend the parent spec** (the table in this feature's spec, section 4):
  - **4.1 metadata table** (the table that lists `{meta: ccli}`, near line 217): add the row
    `| Mode | {meta: mode minor} | Marks a song in a minor mode. {key} stays the relative major. A service line that gives the song a major key stops the run and names the two minor keys it may mean (2026-12-18 service spec, section 2). |`
    (match the table's own column layout and code formatting).
  - **4.1 `{key}` rules** (the bullet that says `{key}` is always the major key, near line
    251): add the sentence "A service line is the one place a minor key is written
    (`key Em`): the chart is built in the relative major and its cues name the minor key
    (2026-12-18 service spec)."
  - **4.1 key-change row** (near line 236): add "On a service line with a minor key, the
    keyed cue is the chart key's relative minor: `key Em,F#m` prints `modulate to F#m`, and
    with `capo 2` `modulate to Em`."
  - **4.4 song options table:** extend the `key` row with "`key Em` and `key C#m` are minor:
    the chart is built in the relative major (G, E) and its cues name the minor key. The
    minor spellings are Cm, C#m, Dm, D#m, Ebm, Em, Fm, F#m, Gm, G#m, Am, Bbm, Bm."; extend
    `capo` with "With a minor key the cue names it: `key Em | capo 2` gives an F chart and
    `capo 2 (Em)`."; extend `chart:` with "`roadmap` and `skip` change only the song's words
    in the lyrics file; the run notes that the pasted chart keeps its own road map."; add
    after `skip`:
    `| roadmap V1-V1-C | The song's road map for this service, in place of its {x_roadmap}. Sections it never names (by group) are dropped from the chart and the lyrics file, each with a note; skip applies after it. A token that names no section stops the run. |`
  - **12.4:** append these exact rows after the row that reads
    `` | Lorem service: `key Bb \| capo 3` ... | `` (parent spec line about 2204). They use
    the final class names from Tasks 1-5; run
    `grep -n '^class Test' <file>` on `tests/unit/test_chords_minor_keys.py`,
    `test_chordpro.py`, `test_service_model.py`, `test_service_description.py`,
    `test_compose_packet.py` and `test_compose_roadmap.py` to confirm each, and replace
    `TestPacketChart` with the real class Task 4's tests sit in.

    ```text
    | Lorem service: a song with `roadmap V1-V1-C` on a two-verse source | the chart's road map line reads `V1-V1-C`; Verse 2 is dropped from the chart and the lyrics file with one note, `the road map leaves out Verse 2`; the lyrics file prints Verse 1, then `(Verse 1)`, then the chorus (`TestPlanServiceRoadmapAndMinorKeys`, `TestUnnamedSections`) |
    | The same with `skip Verse 2` also given; and with a source that has no `{x_roadmap}` | one note for Verse 2, not two; the service road map is used and no missing-road-map note is printed (`TestPlanServiceRoadmapAndMinorKeys`) |
    | `roadmap V1-C-V2-C` on a source whose chorus is written again in A | both choruses stay and the second keeps its `modulate to A` cue (`TestPlanServiceRoadmapAndMinorKeys`, `TestUnnamedSections`) |
    | A road map token `V5` with no such section; `Chor` for `Chorus`; `I` with no instrumental; a road map and `skip` that leave nothing | the first and last stop the run naming the song; the middle two build with a note (`TestPlanServiceRoadmapAndMinorKeys`, `TestUnnamedSections`) |
    | `roadmap` on a `chart:` song, with and without a song source | the pasted chart is kept and the run says so; the lyrics file follows the road map (`TestPlanServiceRoadmapAndMinorKeys`) |
    | Lorem service: `key Em`, `key C#m`, `key Em,F#m`, `key Bm` | read as minor keys; `key Hm` and `key Dbm` are refused naming a major key list and `C#m` (`TestParseDescription`, `TestParseKey`) |
    | Lorem service: `key Em,F#m`; `key Em` on a G-then-A source; `key Em,F#m \| capo 2`; `key D,E \| capo 2` | the key-change cue reads `modulate to F#m`, `modulate to F#m`, `modulate to Em`, `modulate to D`; the capo cue reads `capo 2 (Em)` (`TestPlanServiceRoadmapAndMinorKeys`, `TestChartKeys`, `TestCapoCue`, `TestPacketChart`) |
    | `{meta: mode minor}` and `{meta: mode major}` in a source; `{meta: mode dorian}`; `{meta: mode}` | the first two read and are written back unchanged; the last two stop with a message naming the line (`TestReadModeMarker`, `TestWriteModeMarker`) |
    | A song marked `{meta: mode minor}` given `key E`, `key Db`, `key Em,G`, `key Em` | the first three stop and name the minor keys meant; `key Em` builds. An unmarked song given `key Em` builds (`TestPlanServiceRoadmapAndMinorKeys`, `TestMinorKeyProblem`, `TestMinor`) |
    ```

- [x] **Step 2: Edit this feature's spec** (`2026-12-18-service-roadmap-and-minor-keys-design.md`);
  leave its Status line as it is (``**Status:** plan written (`2026-12-18-service-roadmap-and-minor-keys.md`)``):
  - In section 4, change `Applied to the parent spec in the same commit as this feature's plan.`
    to `Applied to the parent spec by Task 7 of this feature's plan.`
  - In section 2, after the `relative_minor` bullet, add: "**`parallel_minor(major) -> str`**
    (new, in `chords.py`): the `MINOR_KEYS` member on the same tonic: E→Em, Db→C#m,
    Gb→F#m, Eb→Ebm. The mode check uses it for its first suggestion."
  - The completion step in "After the last task" changes the Status line.
- [x] **Step 3: README.** At the end of the **Service** bullet add a sentence: "A song line
  can give the song a road map for that Sunday (`roadmap V1-V1-C`) and a minor key
  (`key Em`); a song source marked `{meta: mode minor}` must be given a minor key." At the
  end of the `sheets service` table row, after "Exit status 0 when it wrote or found
  everything the same, 1 when it stopped", add "A song line may set the song's road map for
  the service (`roadmap V1-V1-C`) and a minor key (`key Em`, `key C#m`)."
- [x] **Step 4: Lint and commit**

```bash
uv run pre-commit run markdownlint-cli2 --files README.md docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md docs/superpowers/specs/2026-12-18-service-roadmap-and-minor-keys-design.md
git add README.md docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md docs/superpowers/specs/2026-12-18-service-roadmap-and-minor-keys-design.md
```

```bash
git commit -m "docs: record the service road map and minor keys in the specs and README"
```

> **As built (`e465472`):** diverged — the 4.1 Mode row is two columns, not three; reason: the 4.1 metadata table has two columns.

## After the last task

- [x] Run the whole suite once:
  `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest -q --no-testmon`
  Expected: all pass.
- [x] Run `uv run ruff check src tests`, `uv run ruff format --check src tests`,
  `uv run mypy src tests` and `uv run lint-imports`. Expected: clean.
- [x] Try it on a real service, in a scratch copy only. Copy a past service folder to a
  scratch folder outside the repository, and copy the song folders its description names
  into a scratch Songs folder. Three guards for this run:
  - Set the variable on the command itself so a forgotten `export` cannot point the run at
    the real Songs folder:
    `SONGSHEETS_SONGS="<scratch Songs>" uv run sheets service <copied description> --overwrite --discard-edits`.
    Print `echo "$SONGSHEETS_SONGS"` first, to see what the shell has set; the value on the
    command overrides it.
  - The run also needs `SONGSHEETS_CCLI_LICENSE`. For hymn numbers it needs the hymnal
    index (`<Songs>/__About, Other/Hymnals/<CODE>.tsv`) and any `service-defaults.txt` from
    the service folder's parents. Copy those too, or expect no hymnal numbers.
  - Delete the scratch copies afterwards: they hold the real song words.

  In the copies only: give one song line a `roadmap` that repeats a verse, give a minor song
  a minor key, and add `{meta: mode minor}` to that song's copied source. Run the command
  above and check, by
  the run's notes and the printed text, that the road map line, the dropped-section notes,
  the lyrics order, and the minor capo and key-change cues are as this plan's tests expect;
  then give the same song a major key and check the run stops with the minor-song message.
  Report differences quoting no more than two words of any song line. Never write in the
  user's real service or Songs folders.
- [x] Change the feature spec's `**Status:**` line to `implemented` (`/organize-docs` files
  it).
- [x] Move this plan to `docs/superpowers/plans/Implemented/` (the `/organize-docs` skill).

## Self-review notes

- Spec coverage: section 1 (road map) → Tasks 3, 5, 6; section 2 (minor keys, marker) →
  Tasks 1, 2, 3, 4, 6; section 3 (code that lists members) → Tasks 2, 3; section 4 (parent
  amendments) → Task 7; section 6 tests → Tasks 1-6.
- Types: `Key` (Task 1) is held by `SongEntry.keys` (Task 3) and read by Task 6 through
  `minor_key_problem`; `SongEntry.minor` (Task 3) feeds
  `packet_chart(minor=...)` (Task 4) in Task 6; `RoadmapDrop`/`unnamed_sections` (Task 5)
  are used in Task 6.

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 2 | `a12ee2a` | one test docstring reworded and two lists re-wrapped to fit 100 columns, a `match=` pattern made a raw string; reason: line length and ruff. |
| 3 | `d4015af` | the option-list message literal in two tests is split into two adjacent strings (same text); reason: line length. |
| 7 | `e465472` | the 4.1 Mode row is two columns, not three; reason: the 4.1 metadata table has two columns. |

## Resume State

- Last completed task: Task 7: The specs and the README
- Commit SHA: 767a335
- Checkboxes: 40/40 ticked
- Next task: none (plan complete)
- Known-failing tests / caveats: full suite 4638 passed at 767a335 (baseline 4503); ruff, format, mypy, lint-imports clean. Real-service trial on a scratch copy of the 2026-12-20 service with copied song folders: road map V1-V1 note and line, capo 3 (Cm) cue, and the minor-song stop (also for a pasted chart) as planned. 14 Minor task-review findings deferred in the SDD ledger for the /review-will fix pass. No release yet.
