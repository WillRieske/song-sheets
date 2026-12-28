# `sheets catalog --dry-run` Implementation Plan

<!-- markdownlint-disable MD038 -->

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `sheets catalog --dry-run [--report <file>]`, which walks every song folder,
writes nothing in the Songs folder, and reports what the real catalog conversion would do.

**Architecture:** Four new modules in `songsheets.commands`. `catalog_folder` sorts a
folder's entries into kinds by name and orders the candidates to read. `catalog_chords`
compares a variant's chords with the file read and names arrangements. `catalog_report`
holds the report's data classes, renders the Markdown, cleans labels and paths out of
messages, and checks and writes the report file. `catalog` walks the song folders, reads
files with the importer already built, fills the entries, and is the command.

**Task order:** 1 to 6 in order. Tasks 1, 2 and 3 do not depend on each other's code except
that Task 3 imports `Step` from Task 1. Task 4 needs 1 to 3. Task 5 needs 4. Task 6
documents what was built.

**Tech Stack:** Python 3.12, uv, pytest (xdist, testmon), ruff, mypy, import-linter;
LibreOffice and Ghostscript for the one rendered test.

**Spec:** `docs/superpowers/specs/2026-12-26-catalog-dry-run-design.md` (section numbers
below are its sections unless "parent" is said). Parent spec:
`docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md`.

**Status:** implemented 2026-12-27

**Staleness:** written against `8e037c2`. If the code has moved since, run `/review-plan`
on this file before executing it.

## Global Constraints

- No song words or Scripture anywhere in the repository: tests and fixtures use Lorem Ipsum
  only (parent 7.1). No printed line quotes a lyric.
- No personal details in the repository (parent 7.1a): no user names, church names, license
  numbers or `C:/Users/<name>` paths, in files or commit messages.
- Never write into the user's Songs folder. Tests build a temporary Songs tree under
  `tmp_path` (`tests/import_helpers.py`, `tests/build_tree.py`, `tests/service_tree.py`).
  The one test that reads the real Songs folder carries `@pytest.mark.local`.
- Files this plan may touch: the four new modules, their test files, `tests/catalog_tree.py`,
  two lines of `src/songsheets/cli.py`, one test in `tests/unit/test_cli.py`, this plan, the
  spec, the `sheets catalog --dry-run` row of the parent's section 11 table, and the README
  lines Task 6 names. Do not change `import_song.py`, `build.py`, `service.py`,
  `large_print.py`, or anything under `compose`, `placement`, `render`, `importers`,
  `service`. If a task seems to need such a change, stop and report.
- Never run `pre-commit install`. The untracked files `.songwords-paths` and
  `.private-terms` in the worktree root are settings for the commit hooks: never stage them.
- Results go to standard output; a `CommandError` goes to standard error as
  `sheets catalog: <message>` with exit status 1 (`cli.run`).
- Unit tests follow the repository's style: a class per function or method under test, a
  docstring `When ..., ... should ...` plus `Function under test:`, and `# Arrange`,
  `# Act`, `# Assert` comments (a test of one statement carries none). Read two tests in
  `tests/unit/test_command_import_run.py` before writing one.
- This plan gives each test as a case and its expected result, with one written-out test
  per task as the model. Write one test per case; a parametrized test may cover the cases
  of one bullet.
- Every test run names its test files and goes through the machine-wide lock, in parallel:
  `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <files> -n auto -q` (no
  `--no-testmon`). Give the command a timeout of 10 minutes. If the lock is held, wait;
  never stop another program. Never run the whole suite: CI does.
- In the last run step of every task, before `git add`, run
  `uv run ruff format src tests && uv run ruff check src tests && uv run mypy && uv run lint-imports`
  and stage what it changed in this plan's files only.
- Commits: `git add <paths>` and `git commit -m "<message>" -- <paths>` are two separate
  commands. No heredoc and no `$(...)` in a commit command. No attribution lines. A commit
  takes about four minutes (the hooks scan for song words); give it a 9 minute timeout,
  then check `git log --oneline -1`. If the commit gate asks for a warm-up run, stop and
  report.
- Import layers (`pyproject.toml`, `[tool.importlinter]`): `commands` may import `compose`,
  `compare`, `check`, `importers`, `service`, `files`, `render`, `docx_io`, `chordpro`,
  `chords`, `profile`.
- Data classes are `@dataclass(frozen=True)` (a fitness test checks it).
- US spelling in prose, names and messages.

## File Structure

| File | Job |
|---|---|
| `src/songsheets/commands/catalog_folder.py` | `survey`, `candidates`, `Step`, `Chart`, `Survey`, `Candidate` |
| `src/songsheets/commands/catalog_chords.py` | `compare`, `Comparison`, `Outcome`, `arrangement_note`, `unique_name` |
| `src/songsheets/commands/catalog_report.py` | `Entry` and friends, `render`, `clean_labels`, `clean_paths`, `shown_label`, `check_report_path`, `write_report` |
| `src/songsheets/commands/catalog.py` | `run_dry_run`, `COMMAND` |
| `tests/catalog_tree.py` | Fixture helpers shared by the catalog tests |
| `tests/unit/test_command_catalog_folder.py` | Task 1 |
| `tests/unit/test_command_catalog_chords.py` | Task 2 |
| `tests/unit/test_command_catalog_report.py` | Task 3 |
| `tests/unit/test_command_catalog.py` | Task 4 |
| `tests/unit/test_command_catalog_run.py` | Task 5: the command line and the read-only proof |
| `tests/integration/test_command_catalog_rendered.py` | Task 5: one run with LibreOffice |
| `tests/integration/test_command_catalog_local.py` | Task 5: the real Songs folder (`local`) |

---

### Task 1: `catalog_folder`: what is in a folder and which file is read

**Files:**

- Create: `src/songsheets/commands/catalog_folder.py`
- Create: `tests/catalog_tree.py`
- Test: `tests/unit/test_command_catalog_folder.py`

**Interfaces:**

- Consumes: `importers.names.read_chart_name`, `variant_note`, `passed_over`, `ChartName`;
  `check.kind_from_path`, `check.Sheet`, `check.CheckError`;
  `commands.sheet_names.newest_first_key`; `files.WORD_LOCK_PREFIX`, `files.LOCK_PREFIX`.
- Produces (later tasks rely on these exact names):

```python
class Step(enum.Enum):
    """Why a file is the one read (spec section 4), in the order tried."""

    NUMBERS = "numbers chart"
    KEYED = "keyed chart"
    TEXT = "text file"
    NOTED = "chart with a variant note"
    PASSED_OVER = "large print or partial chart"
    LYRICS = "lyrics sheet"


@dataclass(frozen=True)
class Chart:
    """A chart by name: its path, what its name says, and why it is not a first choice."""

    path: Path
    name: ChartName
    variant_note: str | None
    passed_over: str | None

    @property
    def numbers(self) -> bool:
        """Whether the name says it is a numbers chart."""
        return self.name.numbers


@dataclass(frozen=True)
class Survey:
    """What is directly in one folder, by kind; each tuple newest first (spec section 3)."""

    folder: Path
    source: Path | None
    other_sources: tuple[Path, ...]
    charts: tuple[Chart, ...]
    lyrics_sheets: tuple[tuple[Path, Sheet], ...]
    text_files: tuple[Path, ...]
    unrecognized: tuple[Path, ...]
    lock_files: tuple[Path, ...]
    other_types: tuple[tuple[str, int], ...]
    subfolders: tuple[Path, ...]


@dataclass(frozen=True)
class Candidate:
    """A file the conversion could read, the step that offers it, and its chart if it is one."""

    path: Path
    step: Step
    chart: Chart | None = None


def survey(folder: Path, song_name: str) -> Survey: ...
def candidates(found: Survey) -> tuple[Candidate, ...]: ...
def step_of(chart: Chart) -> Step: ...
```

**Rules for `survey`** (raises `OSError` when the folder cannot be listed):

- List `folder.iterdir()` once. Each entry takes the first kind that fits, in this order:
  1. a folder: `subfolders` (sorted by name, `key=lambda p: p.name.casefold()`);
  2. a name starting with `files.WORD_LOCK_PREFIX` or `files.LOCK_PREFIX`: `lock_files`.
     Never open or `stat` it beyond `is_dir()`;
  3. suffix `.cho` (any case): `source` if `name.casefold() == f"{folder.name}.cho".casefold()`,
     else `other_sources`;
  4. suffix `.docx` or `.doc` (any case), `read_chart_name(name)` is not `None`, and
     `Path(name).stem.casefold() != song_name.casefold()`: a `Chart` with
     `variant_note(name, song_name)` and `passed_over(name, song_name)`;
  5. suffix `.docx` (any case) and `kind_from_path(path)[0].sheet` is
     `Sheet.SLIDE_LYRICS` or `Sheet.CONGREGATION_LYRICS` (a `CheckError` means no):
     `lyrics_sheets`, as `(path, sheet)`;
  6. suffix `.txt` (any case): `text_files`;
  7. suffix `.docx` or `.doc`: `unrecognized`;
  8. anything else: counted in `other_types` by `suffix.lower()`, or `"(no type)"` for none.
- `charts`, `lyrics_sheets`, `text_files`, `unrecognized`, `other_sources`: sorted by
  `newest_first_key` of the item's path with `reverse=True`
  (`key=lambda chart: newest_first_key(chart.path)` for charts,
  `key=lambda item: newest_first_key(item[0])` for lyrics sheets). An `OSError` from a
  file's `stat` is raised on. `lock_files`: sorted by name; a lock file is never passed to
  `newest_first_key`.
- `other_types`: sorted by count, largest first, then type.

**Rules for `step_of` and `candidates`:**

- `step_of(chart)`: `Step.PASSED_OVER` if `chart.passed_over`; else `Step.NOTED` if
  `chart.variant_note`; else `Step.NUMBERS` if `chart.numbers` else `Step.KEYED`.
- `candidates` returns, in order: charts of `Step.NUMBERS`; charts of `Step.KEYED`; every
  text file (`Step.TEXT`); charts of `Step.NOTED`, numbers charts first; charts of
  `Step.PASSED_OVER`, numbers charts first; then one lyrics sheet (`Step.LYRICS`): the first
  `Sheet.SLIDE_LYRICS` of `lyrics_sheets`, else the first `Sheet.CONGREGATION_LYRICS`.
  Within a group the survey's order (newest first) is kept.

**`tests/catalog_tree.py`** (shared by every catalog test):

```python
"""Lorem Ipsum fixture helpers for the `sheets catalog` tests."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from dataclasses import replace

from songsheets import chordpro
from songsheets.chordpro import ChordMark, LineKind, Section, Song
from songsheets.compose import chart_keys, keyed_chart, numbers_chart
from songsheets.docx_io import to_bytes
from songsheets.importers.names import read_chart_name
from tests.build_tree import SAMPLE_SOURCE


def sample_text() -> str:
    """Return the Lorem sample source's text (key G), for a test to change and read."""
    return SAMPLE_SOURCE.read_text(encoding="utf-8")


def sample() -> Song:
    """Return the Lorem sample song."""
    return chordpro.read(sample_text())


def with_chord_changed(song: Song, label: str, new_text: str) -> Song:
    """Return ``song`` with the first chord of the section labeled ``label`` set to ``new_text``."""
    body = list(song.body)
    for at, item in enumerate(body):
        if not isinstance(item, Section) or item.label != label:
            continue
        lines = list(item.lines)
        for index, line in enumerate(lines):
            if line.kind is LineKind.LYRIC and line.chords:
                first = line.chords[0]
                marks = (ChordMark(first.index, new_text, first.annotation), *line.chords[1:])
                lines[index] = replace(line, chords=marks)
                body[at] = replace(item, lines=tuple(lines))
                return replace(song, body=tuple(body))
    raise AssertionError(f"no chord in a section labeled {label}")


def song_folder(songs: Path, name: str) -> Path:
    """Make an empty song folder ``name`` (which may hold ``/`` for a container) and return it."""
    folder = songs / name
    folder.mkdir(parents=True)
    return folder


def write_chart(
    folder: Path,
    name: str,
    song: Song,
    *,
    keys: tuple[str, ...] | None = None,
    stamp: int = 1_700_000_000,
) -> Path:
    """Write the toolkit's chart of ``song`` as ``folder/name`` and set its saved time.

    A name that says numbers (``- #``) gives a numbers chart. ``keys`` moves a keyed chart
    to another key (``("A",)``), every chord with it; ``None`` keeps the song's own key.
    """
    said = read_chart_name(name)
    if said is not None and said.numbers:
        built = numbers_chart(song)
    else:
        built = keyed_chart(song, chart_keys(song, keys))
    path = folder / name
    path.write_bytes(to_bytes(built.document))
    os.utime(path, (stamp, stamp))
    return path


def touch(folder: Path, name: str, data: bytes = b"lorem", *, stamp: int = 1_700_000_000) -> Path:
    """Write a small file and set its saved time."""
    path = folder / name
    path.write_bytes(data)
    os.utime(path, (stamp, stamp))
    return path


def tree_listing(root: Path, *, hashes: bool = True) -> dict[str, tuple[object, ...]]:
    """Return every path under ``root`` with what must not change (spec section 2).

    A file gives its size, saved time in nanoseconds and, with ``hashes``, its content
    hash; a folder gives its saved time.
    """
    found: dict[str, tuple[object, ...]] = {}
    for path in sorted(root.rglob("*")):
        info = path.stat()
        name = path.relative_to(root).as_posix()
        if path.is_dir():
            found[name + "/"] = (info.st_mtime_ns,)
        elif hashes:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            found[name] = (info.st_size, info.st_mtime_ns, digest)
        else:
            found[name] = (info.st_size, info.st_mtime_ns)
    return found


def changed_paths(before: dict[str, tuple[object, ...]], after: dict[str, tuple[object, ...]]) -> int:
    """Return how many paths were added, removed or changed between two listings."""
    return sum(before.get(key) != after.get(key) for key in before.keys() | after.keys())
```

(Wrap the `changed_paths` signature as `ruff format` wants it.) A chart "in another key" is
`write_chart(folder, "Lorem Ipsum - A.docx", sample(), keys=("A",))`. A song with other
labels, another road map or a key with unmoved chords is `chordpro.read` of `sample_text()`
changed with `str.replace`; read `tests/fixtures/lorem_sample_source.cho` for its
directives (`{x_roadmap: ...}` is the road map). Task 1's tests need no real chart: `touch`
is enough, since `survey` reads names only.

- [x] **Step 1: Write the failing tests**

Model test:

```python
class TestSurvey:
    """Tests of :func:`songsheets.commands.catalog_folder.survey`."""

    def test_sorts_a_lock_file_named_like_a_chart_as_a_lock_file(self, tmp_path: Path) -> None:
        """When a Word owner file is named like a chart, survey should list it as a lock file.

        Function under test: :func:`songsheets.commands.catalog_folder.survey`
        """
        # Arrange
        folder = song_folder(tmp_path, "Lorem")
        touch(folder, "Lorem - G.docx")
        touch(folder, "~$rem - G.docx")
        touch(folder, ".~lock.Lorem - G.docx#")

        # Act
        found = survey(folder, "Lorem")

        # Assert
        assert [chart.path.name for chart in found.charts] == ["Lorem - G.docx"]
        locks = [path.name for path in found.lock_files]
        assert locks == [".~lock.Lorem - G.docx#", "~$rem - G.docx"]
```

Cases for `survey` (folder `Lorem` unless said):

- `Lorem.cho` and `LOREM.CHO` (one at a time): `source` is that file.
- `Lorem - Copy.cho`, `Lorem - blues.cho`: `other_sources`, `source` is `None`.
- `Lorem - #.docx`, `Lorem - G.DOCX`, `Lorem - D,E.doc`, `Lorem - Bb (C capo 3).docx`,
  `Lorem (blues) - G.docx`, `Lorem - G (large print).docx`: six charts (find each by its
  name, since the result is ordered newest first); `Lorem (blues) - G.docx` has
  `variant_note == "blues"`; `Lorem - G (large print).docx` has a `passed_over` reason;
  `numbers` is true only for `Lorem - #.docx`.
- Folder `Lorem - A Dolor` with `Lorem - A Dolor.docx`: no chart; the file is `unrecognized`.
- Folder `Forever (Dolor)` with `Forever (Dolor) - G.docx`: one chart, `variant_note is None`.
- `Lorem - lyrics.docx` alone: one lyrics sheet, `Sheet.SLIDE_LYRICS`.
- `Lorem - PPT lyrics.docx` and `Lorem - lyrics.docx`: the first `SLIDE_LYRICS`, the second
  `CONGREGATION_LYRICS`.
- `Lorem - lyrics.doc`, `Lorem notes.docx`: both `unrecognized`.
- `notes.txt`, `NOTES.TXT`: `text_files`.
- `a.pdf`, `b.pdf`, `c.lnk`, `README`: `other_types == ((".pdf", 2), ("(no type)", 1), (".lnk", 1))`.
- Subfolders `b`, `A`: `subfolders` names `["A", "b"]`.
- Two charts saved at stamps 100 and 200: the 200 one first. Two at the same stamp named
  `Lorem - A.docx` and `Lorem - G.docx`: `G` first.
- A folder that does not exist: `OSError`.

Cases for `candidates` (build `Survey` through `survey` on touched files):

- Numbers chart, newer keyed chart, older keyed chart: steps `NUMBERS, KEYED, KEYED`, the
  newer keyed chart before the older.
- Text file and `Lorem (blues) - G.docx`: `TEXT` then `NOTED`.
- Text file and `Lorem - G (large print).docx`: `TEXT` then `PASSED_OVER`.
- `Lorem (blues) - G.docx`, `Lorem (blues) - #.docx`, `Lorem - # (large print).docx`,
  `Lorem - G (large print).docx`: `NOTED` numbers, `NOTED` keyed, `PASSED_OVER` numbers,
  `PASSED_OVER` keyed.
- A chart with a variant note that is also large print: `PASSED_OVER`.
- `PPT lyrics` and `- lyrics`: one `LYRICS` candidate, the `PPT lyrics` file.
- Only `Lorem - lyrics (congregation sheet).docx`: one `LYRICS` candidate, that file.
- A chart and a lyrics sheet: the lyrics sheet is last.
- An empty folder: `()`.

- [x] **Step 2: Run the tests; they fail** (`ModuleNotFoundError`)

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_catalog_folder.py -n auto -q`

- [x] **Step 3: Write `catalog_folder.py`** to the rules above, with a module docstring that
  names spec sections 3 and 4.

- [x] **Step 4: Run the tests; they pass.** Then the format, lint, type and import checks of
  Global Constraints.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/commands/catalog_folder.py tests/catalog_tree.py tests/unit/test_command_catalog_folder.py
```

```bash
git commit -m "feat(catalog): sort a folder's files into kinds and order the candidates" -- src/songsheets/commands/catalog_folder.py tests/catalog_tree.py tests/unit/test_command_catalog_folder.py
```

> **As built (`789a934`):** matches plan.

---

### Task 2: `catalog_chords`: compare a variant's chords and name arrangements

**Files:**

- Create: `src/songsheets/commands/catalog_chords.py`
- Test: `tests/unit/test_command_catalog_chords.py`

**Interfaces:**

- Consumes: `chordpro.Song`, `Section`, `Line`, `LineKind`; `chords.parse_letters`,
  `to_numbers`, `format_chord`, `ChordError`; `compose.sections.section_keys` and
  `sections` (import both from `songsheets.compose.sections`);
  `importers.names.ChartName`.
- Produces:

```python
class Outcome(enum.Enum):
    """How a variant's chords compare with the file read (spec section 5)."""

    SAME = "same chords"
    DIFFERENT = "different chords"
    NO_COMMON = "no section in common"
    NO_CHORDS = "no chords"


@dataclass(frozen=True)
class Comparison:
    """The outcome; for DIFFERENT, how many chords differ and in which sections.

    ``sections`` holds, for each section that differs, its name as matched (``Chorus``,
    ``Chorus#2``) and its position among the file read's sections, counted from 1.
    """

    outcome: Outcome
    differing: int = 0
    sections: tuple[tuple[str, int], ...] = ()


def section_chords(song: Song, key: str | None = None) -> dict[str, tuple[str, ...]]: ...
def compare(main: Song, variant: Song, *, other_keys: Sequence[str] = ()) -> Comparison: ...
def arrangement_note(name: ChartName, variant_note: str | None) -> str: ...
def unique_name(note: str, taken: Collection[str]) -> str: ...
def folded(name: str) -> str: ...
```

**Rules:**

- `section_chords(song, key)`: one item per section of `sections(song)`, in order. The
  item's name is the label as written; a label seen before gets `#2`, `#3` (count by exact
  label). The chords of a section, in line order: for a `LineKind.LYRIC` line, the
  `lead_in` text if it is not `None` and not an annotation, then each mark of `line.chords`
  that is not an annotation; for a `LineKind.CHORDS_ONLY` line, each token that is not `|`,
  does not start with `*`, and is not a repeat count (`re.fullmatch(r"\(?(?:x\d+|\d+x)\)?", token, re.IGNORECASE)`).
  Lines outside sections are not looked at.
- Each chord text becomes a number: `format_chord(to_numbers(parse_letters(text), section_key))`,
  where `section_key` is that section's entry of `section_keys(song)`. With `key` given, it
  replaces `song.key` for the sections before the song's first `{key}` change (build a
  `dataclasses.replace(song, key=key)` and call `section_keys` on it). When `section_key`
  is `None`, `to_numbers` is not called and the text is kept as written. A `ChordError`
  (a chord `parse_letters` cannot read, a key or a chord `to_numbers` refuses) also leaves
  the text as written.
- `compare(main, variant, other_keys=())`:
  1. `ours = section_chords(main)`; `theirs = section_chords(variant)`.
  2. If `theirs` has no chord in any section: `Comparison(Outcome.NO_CHORDS)`.
  3. `common` = names in both, in `ours` order. None: `Comparison(Outcome.NO_COMMON)`.
  4. For each common name, when the two tuples differ, count with
     `difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()`: for every opcode
     whose tag is not `equal`, `max(i2 - i1, j2 - j1)`.
  5. No difference: `Comparison(Outcome.SAME)`. Else `Comparison(Outcome.DIFFERENT, total,
     ((name, position), ...))`, `position` being the name's index in `ours` plus 1.
  6. When the result is `DIFFERENT`, `other_keys` is not empty, and no section of `variant`
     has a `key`: repeat steps 1 to 5 with `theirs = section_chords(variant, key)` for each
     key of `other_keys`; the first `SAME` is returned. Otherwise the first result stands.
- `arrangement_note(name, variant_note)`: `variant_note` if it is not `None`; else
  `name.note` if it is not `None`; else `"#"` replaced: for a numbers chart return
  `"numbers"`; else `",".join(name.keys)`.
- `folded(name)`: `unicodedata.normalize("NFC", name).casefold()` (the comparison
  `service.songs` uses for arrangement names).
- `unique_name(note, taken)`: `note` if `folded(note)` is not among `folded(t) for t in taken`;
  else the first of `f"{note} 2"`, `f"{note} 3"`, ... that is free.

- [x] **Step 1: Write the failing tests**

Songs are made with `chordpro.read`:

```python
def song(*body: str, key: str | None = "G") -> Song:
    """Return a Lorem song in ``key`` (no ``{key}`` line for ``None``) holding ``body`` lines."""
    head = ["{title: Lorem}"] + ([f"{{key: {key}}}"] if key is not None else [])
    return chordpro.read("\n".join([*head, *body]) + "\n")


VERSE = ("{start_of_verse: Verse 1}", "[G]Lorem ipsum [C]dolor", "[D]sit amet", "{end_of_verse}")
```

Model test:

```python
class TestCompare:
    """Tests of :func:`songsheets.commands.catalog_chords.compare`."""

    def test_same_chords_in_another_key_compare_equal(self) -> None:
        """When a variant holds the same chords a whole step up, compare should say the same.

        Function under test: :func:`songsheets.commands.catalog_chords.compare`
        """
        # Arrange
        main = song(*VERSE)
        variant = song(
            "{start_of_verse: Verse 1}", "[A]Lorem ipsum [D]dolor", "[E]sit amet", "{end_of_verse}",
            key="A",
        )

        # Act
        found = compare(main, variant)

        # Assert
        assert found == Comparison(Outcome.SAME)
```

Cases for `section_chords`:

- The verse above in G: `{"Verse 1": ("1", "4", "5")}`.
- Two sections labeled `Chorus`: names `Chorus` and `Chorus#2`.
- A chord-only line `[G] | [C] [*lorem]` (its tokens are `G`, `|`, `C`, `*lorem`; a line
  is chord-only when nothing but spaces and bars stands outside its brackets,
  `chordpro.py` `_content_line`): `G` and `C` are in; the bar and the annotation are not.
- A chord-only line `[G] [x2]`: `G` is in, the count is not.
- A lyric line with a lead-in, `[G] Lorem [C]ipsum`: the lead-in and the chord are in.
- A lyric line with an annotation mark (`[*lorem]` over a word): the annotation is not in.
- A second chorus under `{key: A}` holding `[A]`: its chord is `1`.
- A chord line before the first section: not in the result.
- A chord that `parse_letters` refuses (use the mark text `H7`): kept as `H7`.
- A chord that `to_numbers` refuses (one that needs a double sharp or flat in the key;
  find one by calling `to_numbers` in the test's Arrange and asserting it raises): kept as
  written.
- A song with no `{key}` (`song(..., key=None)`): chords kept as written.
- `key="A"` given for a song in G with no key change: numbers taken from A.

Cases for `compare`:

- Same chords, lines cut differently (one line against two): `SAME`.
- One chord replaced in the chorus: `Comparison(Outcome.DIFFERENT, 1, (("Chorus", 2),))`
  when the chorus is the file read's second section.
- One chord added at the end of a section: `differing == 1`. One removed: `1`.
- Two sections differ: both listed, in the file read's order; `differing` is the sum.
- The variant lacks the bridge; the rest equal: `SAME`.
- No label in common: `NO_COMMON`.
- The variant has sections but no chord: `NO_CHORDS`.
- `A#` against `Bb` in the same place: `DIFFERENT` (spelling counts).
- A capo variant: main in Bb; the variant's chords written in G shapes but its `{key}` is
  Bb, so the first pass differs; `other_keys=("Bb", "G")` gives `SAME`.
- The same with a `{key}` change inside the variant: stays `DIFFERENT`.

Cases for `arrangement_note` (names through `read_chart_name`):

- `Lorem (blues) - G.docx` with note `blues`: `blues`.
- `Lorem - C alt. 2.docx`: `alt. 2`. `Lorem - G.docx`: `G`. `Lorem - D,E.docx`: `D,E`.
  `Lorem - #.docx`: `numbers`.

Cases for `unique_name`:

- `("blues", [])`: `blues`. `("blues", ["Blues"])`: `blues 2`.
  `("blues", ["blues", "BLUES 2"])`: `blues 3`.
- A composed and a decomposed accent count as the same name.

- [x] **Step 2: Run the tests; they fail**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_catalog_chords.py -n auto -q`

- [x] **Step 3: Write `catalog_chords.py`** to the rules above.

- [x] **Step 4: Run the tests; they pass.** Then the checks of Global Constraints.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/commands/catalog_chords.py tests/unit/test_command_catalog_chords.py
```

```bash
git commit -m "feat(catalog): compare a variant's chords with the file read" -- src/songsheets/commands/catalog_chords.py tests/unit/test_command_catalog_chords.py
```

> **As built (`e382b04`):** matches plan.

---

### Task 3: `catalog_report`: the entries, the Markdown, cleaning, the report file

**Files:**

- Create: `src/songsheets/commands/catalog_report.py`
- Test: `tests/unit/test_command_catalog_report.py`

**Interfaces:**

- Consumes: `Step` from `songsheets.commands.catalog_folder`;
  `importers.labels.is_house_label`; `files.write_new`, `files.FileSafetyError`,
  `files.TEMP_PREFIX`, `files.TEMP_SUFFIX`; `commands.CommandError`, `commands.why`.
- Produces:

```python
FIRST_LINE = "# ChordPro catalog report"
UNKNOWN_SECTION = "a section not on the house list"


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


UNKNOWN_LABEL_ROW = "(a label not on the house list)"


def is_house(label: str) -> bool: ...
def shown_label(label: str, position: int) -> str: ...
def clean_labels(text: str, labels: Iterable[str]) -> str: ...
def clean_paths(text: str, places: Mapping[str, Path]) -> str: ...
def render(report: Report) -> str: ...
def is_catalog_report(path: Path) -> bool: ...
def check_report_path(path: Path, songs_root: Path) -> Path: ...
def write_report(target: Path, text: str) -> None: ...
```

**Rules for the cleaning functions (spec section 7):**

- `is_house(label)`: `is_house_label` of the label with a trailing `#<digits>` taken off
  first (`re.sub(r"#\d+$", "", label)`), so the comparison's `Chorus#2` counts as a house
  label.
- `shown_label(label, position)`: `label` when `is_house(label)`; else
  `f"section {position}: a label not on the house list ({n} {'word' if n == 1 else 'words'}, not printed)"`,
  `n` being `len(label.split())`.
- `clean_labels(text, labels)`: every label of `labels` that is not a house label and is not
  empty is replaced in `text` by `UNKNOWN_SECTION`, longest label first (so a label that
  holds another is replaced whole).
- `clean_paths(text, places)`: `places` maps a stand-in (`"<Songs>"`) to a folder. For each,
  longest path text first, replace `str(folder)` and `folder.as_posix()` with the stand-in,
  ignoring letter case (`re.sub(re.escape(...), stand_in, text, flags=re.IGNORECASE)`; pass
  the stand-in through a `lambda` so a backslash in it is not read as an escape).

**Rules for `render`.** The text ends with one newline. `|` in a table cell is written `\|`.
Counts below are over `report.entries`.

```markdown
# ChordPro catalog report

Dry run of 2026-12-26. Nothing was written in the Songs folder.

## Totals

- Song folders: 7
- Already have a song source: 1
- Song sources the real run would write: 4
  - from a numbers chart: 1
  - from a keyed chart: 1
  - from a text file: 0
  - from a chart with a variant note: 0
  - from a large print or partial chart: 1
  - from a lyrics sheet: 1
- Nothing to import: 1
- Could not be read, or holds no chords: 1
- Could not be listed: 0
- Key change not in the source: 0
- Arrangements the real run would write: 3 (2 from variants, 1 from version subfolders)
- Variants with the same chords: 2
- Variants that could not be read: 0
- Subfolders: 5 (own song folder: 2, version: 1, version with a source: 0, version that could not be read: 0, not read: 2)

## Tallies

### Section labels

| Label | Folders |
|---|---|
| Chorus | 4 |
| Verse 1 | 4 |
| (a label not on the house list) | 1 |

### Road map tokens

| Token | How matched | Folders |
|---|---|---|
| C | Chorus | 3 |

### Header details not found

| Detail | Folders |
|---|---|
| CCLI song number | 2 |

### Importer notes

| Note | Folders |
|---|---|
| guessed: Verse N, line N: lorem | 2 |

### Other file types

| Type | Folders | Files |
|---|---|---|
| .pdf | 2 | 3 |

## Folders

| Folder | File read | Kind | Key | The real run would write |
|---|---|---|---|---|
| Lorem Ipsum | Lorem Ipsum - #.docx | house chart | G | Lorem Ipsum.cho and 1 arrangement |

## Details

### Lorem Ipsum

- state: read
```

- "Song sources the real run would write" counts entries whose `would_write` is not `None`;
  the six lines under it count them by `entry.read.step`, one line per `Step` in the enum's
  order, worded `from a <step value>` (`from an` is never needed).
- "Could not be read, or holds no chords": `State.UNREADABLE`. "Could not be listed":
  `State.UNLISTABLE`. "Key change not in the source": entries whose `read.key_change_lost`.
- Arrangements: variants whose `arrangement` is not `None`, plus subfolders whose
  `arrangement` is not `None`, over all entries.
- A tally counts folders, not occurrences: a label twice in one folder counts once. The
  folder's labels, tokens, missing header details and notes are those of `entry.read`
  only (not of its subfolders' files). Rows are sorted by
  `(-folders, first.casefold(), second.casefold())`, `second` being the second column where
  the table has three. The unknown-label row, `UNKNOWN_LABEL_ROW`, is last and is left out
  when no folder has one. No number in the report is given a plural rule except
  `arrangement`: `1 arrangement`, `3 arrangements`.
  A note's wording has every run of digits replaced by `N`
  (`re.sub(r"\d+", "N", note)`). A table with no row is replaced by the line `None.`.
- "Other file types" sums `entry.other_types`.
- Folders table: `File read` is `read.name`, else `-`; `Kind` is `read.kind`, else `-`;
  `Key` is `read.key`, else `-`. The last cell: for `READ`, `would_write`, plus
  ` and 1 arrangement` or ` and N arrangements` when the entry's variants and subfolders
  give any; for any other state, `state.value`, then `: <reason>` when there is one, then
  ` (1 arrangement)` or ` (N arrangements)` when its subfolders give any.
- Details, per entry, in this order, each a `-` list item, sub-items indented two spaces:
  1. `state: <state.value>` and, when there is a reason, `: <reason>` on the same line;
  2. each line of `read.lines`;
  3. `would write: <would_write>` when it is not `None`;
  4. `not chosen:` with one sub-item per `not_chosen` line (left out when empty);
  5. `variants:` with one sub-item per variant, its `line` (left out when empty);
  6. `subfolders:` with one sub-item per subfolder, its `line`, and under it, indented two
     more spaces, each line of its `read.lines` when it has a file read;
  7. `also in the folder:` with one sub-item per `listed` line (left out when empty);
  8. `other files: 2 .pdf, 1 .lnk` from `other_types` (left out when empty).

**Rules for the report file (spec section 1):**

- `check_report_path(path, songs_root)` returns the resolved path. It raises `CommandError`:
  - resolved `path` equals resolved `songs_root` or is inside it. The exact test, with
    `resolved = path.resolve()` and `root = songs_root.resolve()`:
    `Path(os.path.normcase(str(resolved))).is_relative_to(Path(os.path.normcase(str(root))))`
    (so a path that does not exist yet is caught in another letter case on Windows):
    `--report <name>: a dry run writes nothing in the Songs folder; name a report file outside it`;
  - the path's folder is not a folder: `--report <name>: the folder does not exist`;
  - the path is a folder: `--report <name>: is a folder`;
  - the path exists and `is_catalog_report(path)` is false:
    `--report <name>: exists and is not a catalog report; nothing was written`.
- `is_catalog_report(path) -> bool`: read the first 200 bytes; strip a leading UTF-8 byte
  order mark; take up to the first `\n`; strip a trailing `\r`; compare with
  `FIRST_LINE.encode()`. An `OSError` gives `False`.
- `write_report(target, text)`: `data = text.encode("utf-8")`. If `target` does not exist:
  `files.write_new(target, data)`. Else: check `is_catalog_report(target)` again (raise the
  same `CommandError` if not); write `data` to a new file in `target.parent` made with
  `tempfile.mkstemp(prefix=files.TEMP_PREFIX, suffix=files.TEMP_SUFFIX, dir=target.parent)`,
  flush and `os.fsync`, close, then `Path(temp).replace(target)` (ruff refuses
  `os.replace`); on any exception remove the temporary file and raise. `files.FileSafetyError` and `OSError` are turned into
  `CommandError(f"--report {target.name}: could not be written: {reason}")`, the reason
  being `str(error)` for a `FileSafetyError` and `why(error)` for an `OSError`.

- [x] **Step 1: Write the failing tests**

Model test:

```python
class TestCheckReportPath:
    """Tests of :func:`songsheets.commands.catalog_report.check_report_path`."""

    def test_refuses_a_path_inside_the_songs_folder(self, tmp_path: Path) -> None:
        """When the report would go inside the Songs folder, check_report_path should refuse.

        Function under test: :func:`songsheets.commands.catalog_report.check_report_path`
        """
        # Arrange
        songs = tmp_path / "Songs"
        songs.mkdir()

        # Act
        with pytest.raises(CommandError) as raised:
            check_report_path(songs / "report.md", songs)

        # Assert
        assert "writes nothing in the Songs folder" in str(raised.value)
```

Cases:

- `shown_label("Verse 1", 3)`: `Verse 1`. `shown_label("Lorem ipsum dolor", 3)`:
  `section 3: a label not on the house list (3 words, not printed)`; one word: `1 word`.
- `clean_labels("token X is taken to mean Lorem ipsum", ["Verse 1", "Lorem ipsum"])`: the
  label is replaced; `Verse 1` in a text is kept. A label that holds another
  (`Lorem ipsum`, `Lorem ipsum dolor`): the longer is replaced whole.
- `clean_paths`: a text holding the Songs path with backslashes, with forward slashes, and
  in upper case: each replaced by `<Songs>`. A temporary folder inside the home folder:
  `<temp>` wins for its paths (pass both; the longer path is replaced first).
- `check_report_path`: inside Songs, given in full; given relative with the working folder
  inside Songs (`monkeypatch.chdir`); given in another letter case (upper-case the Songs
  folder's name in the path; on a file system that tells case apart this case is skipped
  with `pytest.mark.skipif(sys.platform != "win32", ...)`); the Songs folder itself: each
  refused. A folder that does not exist: refused. A path naming a folder: refused. An
  existing Lorem `.docx` (`copy_sample` of `tests/docx_helpers.py`) and a text file of
  notes: refused, and the file's bytes are unchanged. An existing catalog report (plain;
  with a byte order mark; with `\r\n` line ends): returned. A new name in an existing
  folder: returned, resolved. A link into the Songs folder (make a folder link with
  `os.symlink(songs, tmp_path / "link", target_is_directory=True)`; skip the test with
  `pytest.skip` when that raises `OSError`): `link/report.md` is refused. A relative name
  with the working folder outside the Songs folder, while a file of that name sits inside
  the Songs folder: the returned path is under the working folder.
- `is_catalog_report`: the first line alone; with a byte order mark; with `\r\n`; with
  more text after it: true. `# ChordPro catalog report 2`, an empty file, a folder: false.
- `write_report`: a new file holds the text as UTF-8. An existing report (plain; with a
  byte order mark and `\r\n`) is replaced, and the folder then holds exactly that one file
  (no backup, no temporary file, no `_backups`). An existing file that is not a report:
  `CommandError`, bytes unchanged. The move failing (monkeypatch `pathlib.Path.replace` to
  raise `PermissionError`): `CommandError`, the old report unchanged, no temporary file
  left.
- `is_house`: `Chorus`, `Verse 2`, `Chorus#2`: true. `Lorem ipsum`, `Lorem#2`: false.
- `render`, on a `Report` built by hand from a few `Entry` values (give each `FileRead`
  two or three `lines`):
  - starts with `FIRST_LINE`, a blank line, `Dry run of 2026-12-26. Nothing was written in the Songs folder.`;
  - each Totals line holds the number the entries give (one entry of each `State`; two
    variants with an arrangement and one subfolder with one give
    `3 (2 from variants, 1 from version subfolders)`);
  - the label tally counts a label once per folder and puts the unknown-label row last;
  - the note tally joins `Verse 1, line 4: lorem` and `Verse 2, line 9: lorem`;
  - an empty tally prints `None.`;
  - a folder name holding `|` is escaped in the table;
  - the details of an entry hold its lines in the order given above;
  - entries appear in the order given, in the table and in the details;
  - the text ends with exactly one newline.

- [x] **Step 2: Run the tests; they fail**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_catalog_report.py -n auto -q`

- [x] **Step 3: Write `catalog_report.py`** to the rules above.

- [x] **Step 4: Run the tests; they pass.** Then the checks of Global Constraints.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/commands/catalog_report.py tests/unit/test_command_catalog_report.py
```

```bash
git commit -m "feat(catalog): the dry-run report, its cleaning and its file checks" -- src/songsheets/commands/catalog_report.py tests/unit/test_command_catalog_report.py
```

> **As built (`edc7f78`):** diverged — `write_report` also runs `files.ensure_unlocked` before it replaces an existing report, and the totals and tallies are built by small private helpers; reason: per-task review ruling (a lock file beside the report must stop the write).

---

### Task 4: `catalog.run_dry_run`: walk, read, compare, fill the entries

**Files:**

- Create: `src/songsheets/commands/catalog.py`
- Test: `tests/unit/test_command_catalog.py`

**Interfaces:**

- Consumes: everything Tasks 1 to 3 produce;
  `importers.import_file`, `ImportOptions`, `Imported`, `SongImportError`, `SourceKind`;
  `import_song.reference_key(folder, folder_name, echo)`, `import_song.sheet_hint(path)`;
  `round_trip.round_trip(imported, original, *, draw)`, `round_trip.not_run(reason)`;
  `compose.roadmap.parse_roadmap`, `Resolver`; `compose.ComposeError`;
  `compose.sections.sections`; `chordpro.read_file`, `ChordProError`, `LineKind`, `Section`;
  `importers.names.is_large_print`; `service.songs.song_folders`, `source_files`;
  `render.process.work_folder`, `render.RenderError`, `render.Page`;
  `profile.NEVER_READ_FOLDERS`, `profile.MASHUP_PREFIX`; `commands.CommandError`, `why`.
- Produces:

```python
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
```

**How it works.** Read `src/songsheets/commands/import_song.py` first: `_read`,
`_count_chords`, `_key_line` and `_round_trip` there are the models for the private helpers
here. This piece may not import those private names or change that file, so it has its
own: copy `_count_chords` (lines 395 to 405) as it is; write `_key_line` to give the same
wording (lines 421 to 434) without the two leading spaces.

Import the names the tests stand in for by name, so a `monkeypatch.setattr` on this module
takes effect: `from songsheets.commands.catalog_folder import survey`,
`from songsheets.service.songs import song_folders, source_files`,
`from songsheets.importers import import_file`, and (Task 5)
`from songsheets.commands.drawings import Drawings`, `from songsheets.render import convert`.

Private names used below: `class _Unreadable(Exception)`, whose text is the reason;
`@dataclass(frozen=True) class _Got` with `read: FileRead`, `imported: Imported` and
`copy: Path`, which `_file_read` returns. One `contextlib.ExitStack` is opened per song
folder (`_entry`) and closed when its entry is finished; every work folder of that folder
is entered on it.

1. **The walk.** `folders = list(song_folders(songs_root))` inside `try`; an `OSError`
   becomes `CommandError(f"{where}: could not be listed: {why(error)}")` with
   `where = error.filename or songs_root`. For each, `progress(f"[{i}/{n}] {relative}")`
   and one `Entry`, `relative` being `folder.relative_to(songs_root).as_posix()`.
   The report is `render(Report(today.isoformat(), tuple(entries)))`.
2. **Cleaning.** Two functions:
   - `_paths(text)` is applied to every reason and message that comes from an exception
     or from another module before it goes into an entry:
     `clean_paths(text, {"<Songs>": songs_root, "<temp>": Path(tempfile.gettempdir()), "<home>": Path.home()})`.
     Build the places once per run; `clean_paths` takes one folder per stand-in, so call
     it a second time with the resolved form of each folder when that differs.
   - `_build_text(text, labels)` is `_paths(clean_labels(text, labels))`. It is applied
     only to text that comes from the build: a `ComposeError` from the road map resolver,
     and the round trip's heading and lines. It is never applied to a line that holds a
     file name, since a label can be part of one.
3. **One folder's entry** (`_entry(folder, relative)`); `song_name = folder.name`. The
   whole body is wrapped, so that one bad folder never ends a run of many minutes:
   `except OSError as error` gives `Entry(relative, State.UNLISTABLE, reason=_paths(why(error)))`;
   `except Exception as error` gives `Entry(relative, State.UNREADABLE, reason=f"internal error: {type(error).__name__} (message not printed)")`.
   The message of an unexpected error is never printed: it may hold a song's words.
   `CommandError` is not caught here. Inside:
   - `found = survey(folder, song_name)`.
   - `listed` lines, in this order: each other `.cho` as `other .cho: <name>`, plus
     ` (arrangement: <name>)` when `read_file(path).arrangement` is not `None` (a
     `ChordProError` or `OSError` gives ` (could not be read)`); each lyrics sheet that is
     not the file read as `lyrics sheet, not read: <name> (<sheet.value>)`; each text file
     that is not the file read and was not tried as `text file, not read: <name>`; each
     unrecognized Word file as `Word file with a name the catalog does not recognize, not read: <name>`;
     each lock file as `lock file, not opened: <name>`.
   - `subfolders = _subfolders(folder, found)` (item 6 below). They are filled in for
     every state except `UNLISTABLE`.
   - If `found.source` is not `None`: `State.HAS_SOURCE`,
     `reason=f"{found.source.name}: left alone"`, and `listed` also gets, first, one line
     per chart, `chart, not read: <name>`. Nothing is read.
   - Else walk `candidates(found)`:
     - a `Step.TEXT` candidate that cannot be read (`_Unreadable`) adds
       `<name>: <reason>` to `not_chosen` and the walk goes on;
     - any other candidate is the file read. `_file_read(...)` (item 4) returns a `_Got`
       or raises `_Unreadable(reason)`; then `State.UNREADABLE` with
       `reason=f"{name}: {reason}"`, no variants compared, the remaining candidates listed
       in `not_chosen`;
     - a chart candidate (`candidate.chart` is not `None`) whose import holds no chords
       (`_count_chords(song) == 0`): `State.UNREADABLE` with
       `reason=f"{name}: holds no chords (read as a {imported.kind.value})"`;
     - no candidate left: `State.NOTHING`, with `reason` saying what the folder holds:
       `"the folder is empty"` when it has no file at all, else
       `"no chart, text chart or lyrics sheet"`.
   - For `State.READ`: `would_write = f"{song_name}.cho"`; `not_chosen` gets every other
     candidate with why (item 5); `variants` (item 7) when the file read came from steps
     `NUMBERS`, `KEYED`, `TEXT`, `NOTED` or `PASSED_OVER`.
4. **Reading one file** (`_file_read(candidate, folder, song_name, stack)`):
   - `echoed: list[str] = []`; `key_chart = reference_key(folder, song_name, echoed.append)`.
   - `options = ImportOptions(numbers_key=key_chart[0] if key_chart else None, ccli_license=license_number, sheet_kind=sheet_hint(path), song_name=song_name)`.
   - `imported, copy = _read(path, options, stack)`:
     - make `work = stack.enter_context(work_folder(quiet_removal=True))`, and
       `copy = work / path.name`, `shutil.copyfile(path, copy)`;
     - for a `.doc`: `made = work / "converted"`, `made.mkdir()`,
       `copy = to_docx(copy, made)`; `RenderError` or `OSError` gives
       `_Unreadable(f"could not be converted from .doc: {reason}")`;
     - `import_file(copy, options)`; a `SongImportError` gives `_Unreadable(str(error))`
       with a leading `f"{copy.name}: "` removed. An `OSError` from the copy gives
       `_Unreadable(why(error))`.
     - `sheet_hint` and `reference_key` are given the original `path` and `folder`; the
       importer, `to_docx` and `draw` only ever see paths under `work`.
   - Labels: `labels = [section.label for section in sections(imported.song)]`.
   - The `FileRead`:
     - `name=path.name`, `step=candidate.step`, `kind=imported.kind.value`,
       `key=imported.song.key`;
     - `house_labels`: the labels `is_house` accepts, in order, repeats kept;
       `unknown_labels`: how many it does not;
     - `header_missing`: of `("composer", "copyright", "ccli", "tempo", "time", "roadmap")`,
       those whose attribute of `imported.song` is `None`, named `composer`, `copyright`,
       `CCLI song number`, `tempo`, `time`, `road map`;
     - `tokens`: for each token of `parse_roadmap(song.roadmap)` (none when the road map is
       `None`), `(token.base, how)`, with one `Resolver(song)` for all tokens:
       - `found = resolver.resolve(token)`;
       - `ComposeError`: `how = _build_text(str(error), labels)`;
       - `found is None`: `how = "no section, and needs none"`;
       - else `how = shown` where `shown` is the section's label if `is_house` accepts it,
         else `f"section {found.section + 1}"`; then, when
         `any(note.startswith(f"road map token {token.text} is taken to mean ") for note in resolver.notes)`,
         append ` (matched by a guess)`. `resolver.notes` itself is never printed: its
         lines hold the label;
     - `notes`: `tuple(str(note) for note in imported.notes)`;
     - `key_change_lost`: the file read is a numbers chart (`imported.numbers`), no section
       of the song has a `key`, and the survey has a chart whose `name.keys` has two or
       more keys and `name.capo is None`;
     - `lines`, in order:
       - `read: <name> (<kind>[, in numbers][, converted from .doc]); chosen as the <step value>`;
       - for a `Step.PASSED_OVER` file: `the source is from a large print chart (its line cuts)`
         when `is_large_print(name, song_name)`, else
         `the source is from a partial chart (sections missing)`;
       - `key: ...` worded as `import_song._key_line` words it (`none (words only)`;
         `<key_origin>` for a chart not in numbers; `<key> (the folder has no plain keyed chart)`;
         `<key>, from <written>, the key of <name> (the folder's newest plain keyed chart)`;
         `<key>, from <name> (the folder's newest plain keyed chart)`), then, only when
         `imported.numbers`, each `echoed` line as its own line `key: <line>`;
       - when `key_change_lost`: `key change: the key change of <that chart's name> is not in the source`;
       - `sections: N; chords: M` (`no chords` for none), counted as `import_song._count_chords` counts;
       - `labels: ` and the labels joined with `, `, each through `shown_label(label, position)`;
         `labels: none` for none;
       - `header: found <names>; not found <names>` (`none` for an empty side);
       - `road map: ` and `<token text> = <how>` joined with `; `, or `road map: none`;
       - `notes: none`, or `notes:` followed by one line per note, each starting `note: `;
       - `left behind: <name> <count>, ...` for the non-zero counts of `imported.left_behind`
         other than `tabs`, left out when none;
       - `round trip: ...`: for a lyrics sheet kind, `not run: the source has no chords`;
         for `SourceKind.TEXT_CHART`, `not run: a text file has no drawn chart to compare with`;
         for a large print name, `not run: a large print chart is laid out at 14 pt, which is not built yet`;
         else `trip = round_trip(imported, copy, draw=draw)`, and the line is
         `_build_text(trip.heading, labels)` followed, when `trip.lines` has them, by
         `; ` + `trip.lines[0]` + `; ` + `trip.lines[1]`, each through `_build_text` (the
         summary and the largest move; no later line of `trip.lines` is ever used). For a
         `.doc`, `copy` is the converted `.docx`.
5. **Why a candidate was not chosen** (`not_chosen` lines, `<name>: <why>`). The first
   rule that fits, in this order:
   1. `Step.PASSED_OVER`: the chart's `passed_over` reason;
   2. `Step.NOTED`: `has the variant note <note>`;
   3. a keyed chart when a numbers chart was read:
      `a keyed chart; the numbers chart is read first`;
   4. the same step as the file read (charts and text files): `an older <step value>`;
   5. a text file when a chart was read: `a text file; a chart is read first`;
   6. the lyrics sheet: `a lyrics sheet; a file with chords is read first`;
   7. anything else: `a <step value>; the <step value of the file read> is read first`.
6. **Subfolders** (`_subfolders(folder, found)`), one `Subfolder` per `found.subfolders`:
   - `never = {folded(n) for n in NEVER_READ_FOLDERS}`; mashup test:
     `folded(name).startswith(folded(MASHUP_PREFIX))`.
   - The song folder's own name passes the mashup test (wherever the folder is, as
     `song_folders` has it): `NOT_READ`, line
     `<name>: not read: a folder inside a mashup folder`.
   - Mashup name: `OWN_SONG`, line `<name>: a song folder of its own (see its entry)`.
   - Never-read name: `NOT_READ`, `<name>: not read: on the never-read list`.
   - Else `inner = survey(sub, song_name)` (an `OSError`: `NOT_READ`,
     `<name>: not read: could not be listed: <reason>`).
     - `inner.source` is not `None`: `VERSION_HAS_SOURCE`,
       `<name>: version: already has its source`.
     - Walk `candidates(inner)` leaving out `Step.LYRICS`, as in item 3 (a text file that
       cannot be read is passed by). A file read: `VERSION`, `read=` its `FileRead` (the
       reference key from `sub`), `arrangement=f"{name}/{name}.cho"`, line
       `<name>: version: would write <name>/<name>.cho as the arrangement <name>`; when
       it has other charts, append `; other charts, not compared: <names joined with ", ">`;
       when it has folders, append `; N folders inside, not read` (the number only; no
       plural rule).
       A chart that cannot be read or holds no chords: `VERSION_UNREADABLE`,
       `<name>: version: could not be read: <reason>`.
     - No candidate: `NOT_READ`, `<name>: not read: holds no chart` plus, when it holds
       files, ` (<N> <type>, ...)` counting every file by `suffix.lower()` (charts cannot
       be there; lyrics sheets, text and Word files are counted by type too; lock files
       are not counted), and `; N folders inside, not read` when it has folders.
7. **Variants** (`_variants(...)`): every chart of the survey other than the file read, in
   the order `Step.NUMBERS`, `KEYED`, `NOTED`, `PASSED_OVER` (the survey's order within
   each).
   - `taken` starts as: the names of the entry's subfolders of kind `VERSION` and
     `VERSION_HAS_SOURCE`, plus the `arrangement` of every `.cho` of
     `source_files(folder)` that can be read. A path whose name starts with
     `files.WORD_LOCK_PREFIX` or `files.LOCK_PREFIX` is skipped, never opened; the same
     holds for the `other .cho` lines of item 3, which come from the survey and so never
     hold a lock file.
   - When the file read's song has no key (`song.key is None`): every variant is
     `NOT_COMPARED`, line `<name>: not compared: the file read gives no key`.
   - Else read the variant with `_read` (same options, `sheet_kind=None`). `_Unreadable`:
     `UNREADABLE`, `<name>: could not be read: <reason>`.
   - `compare(main.song, variant.song, other_keys=chart.name.keys if chart.name.capo is not None else ())`.
   - `SAME`: `<name>: same chords`. `NO_CHORDS`: `<name>: holds no chords`.
   - `DIFFERENT` and `NO_COMMON`: `note = unique_name(arrangement_note(chart.name, chart.variant_note), taken)`,
     add it to `taken`, `file = f"{song_name} - {note}.cho"`. If `folder / file` exists:
     `arrangement=None` and the line ends
     `; would be refused: <file> exists`. Else `arrangement=file` and the line ends
     `; would write <file>`, plus ` (the name <first note> was taken)` when a count was
     added. The line starts, for `DIFFERENT`,
     `<name>: different chords: 1 chord in <sections>` or `N chords in <sections>`, each
     section named by its matched name when `is_house` accepts it (`Chorus`, `Chorus#2`),
     else `section <position>`, joined with `, `; for
     `NO_COMMON`,
     `<name>: no section in common with the file read, so it counts as different`.
   - The outcome enum is the `VariantOutcome` of the same name.

- [x] **Step 1: Write the failing tests**

Fixtures: build a Songs tree under `tmp_path / "Songs"` with `song_folder`, `write_chart`,
`touch`, `sample`, `sample_text` and `with_chord_changed` of `tests/catalog_tree.py`.
Another key: `write_chart(..., sample(), keys=("A",))`. One chord changed:
`with_chord_changed(sample(), "Chorus", "Em")` (pick a chord the chorus does not start
with). Other labels or a road map: `chordpro.read(sample_text().replace(...))`.
`CHORDS_TEXT` and `copy_as_docx` are in `tests/unit/test_command_import_run.py`; copy both
into the new test file (never import from another test module). Stand-ins:

```python
def run(songs: Path, **changes: object) -> str:
    """Run the dry run on ``songs`` with LibreOffice stood in for."""
    settings: dict[str, object] = {
        "license_number": LICENSE,
        "draw": font_width_draw,
        "to_docx": copy_as_docx,
        "today": datetime.date(2026, 12, 26),
        "progress": lambda line: None,
    }
    settings.update(changes)
    return run_dry_run(songs, **settings)  # type: ignore[arg-type]


def details(report: str, folder: str) -> str:
    """Return the Details block of ``folder``."""
    start = report.index(f"\n### {folder}\n", report.index("\n## Details\n"))
    end = report.find("\n### ", start + 1)
    return report[start : end if end != -1 else len(report)]
```

`LICENSE` is in `tests/compose_helpers.py`; `font_width_draw` in `tests/build_tree.py`.
`copy_as_docx(source, folder)` is modeled on the one in
`tests/unit/test_command_import_run.py`: it writes a Lorem keyed chart into `folder` as
`<source stem>.docx` and returns its path. Use `pytestmark = pytest.mark.usefixtures("lorem_license")`.

Model test:

```python
class TestRunDryRun:
    """Tests of :func:`songsheets.commands.catalog.run_dry_run`."""

    def test_reads_the_numbers_chart_and_takes_the_key_from_the_newest_keyed_chart(
        self, tmp_path: Path
    ) -> None:
        """When a folder has a numbers chart, run_dry_run should read it first.

        The key comes from the newer keyed chart, and both keyed charts are variants with
        the same chords.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs = tmp_path / "Songs"
        folder = song_folder(songs, "Lorem Ipsum")
        write_chart(folder, "Lorem Ipsum - #.docx", sample(), stamp=100)
        write_chart(folder, "Lorem Ipsum - G.docx", sample(), stamp=300)
        write_chart(folder, "Lorem Ipsum - A.docx", sample(), keys=("A",), stamp=200)

        # Act
        block = details(run(songs), "Lorem Ipsum")

        # Assert
        assert "read: Lorem Ipsum - #.docx" in block
        key_line = "key: G, from Lorem Ipsum - G.docx (the folder's newest plain keyed chart)"
        assert key_line in block
        assert "Lorem Ipsum - G.docx: same chords" in block
        assert "Lorem Ipsum - A.docx: same chords" in block
        assert "would write: Lorem Ipsum.cho" in block
```

Cases (each asserts on the folder's Details block, the Folders row or the Totals):

- Keyed charts only, stamps 100 and 200: the 200 one is read; the other is a variant.
- A numbers chart and a keyed chart `Lorem Ipsum - A.docx` whose key `reference_key`
  cannot read (monkeypatch `songsheets.commands.import_song.source_key` with
  `refuse_key()` of `tests/import_helpers.py`, which refuses `A`): the block holds
  `key: not used for the key:`. The same folder with a keyed chart read instead (no
  numbers chart): no such line.
- A plain chart and a large print chart: the plain one is read. A large print chart only:
  it is read; the block holds `the source is from a large print chart (its line cuts)`.
- Only `Lorem (blues) - G.docx`: read; `chosen as the chart with a variant note`.
- A text chart (`CHORDS_TEXT`) and `Lorem (blues) - G.docx`: the text file is read, and
  the block's `variants:` holds a line for `Lorem (blues) - G.docx`. The same with a large
  print chart.
- A text file of notes (`"lorem ipsum\ndolor sit\n"`) and a `- lyrics.docx` (copy the
  fixture `lorem-sample-lyrics.docx`): the text file is in `not chosen` with the
  importer's reason; the lyrics sheet is read; `key: none (words only)`;
  `round trip: not run: the source has no chords`.
- `- PPT lyrics.docx` and `- lyrics.docx`, no chart: the PPT one is read; the other is
  listed `(congregation lyrics sheet)`.
- `a.pdf` and `b.lnk` only: `nothing to import`; `other files: 1 .lnk, 1 .pdf` (order by
  the survey's rule). An empty folder: `the folder is empty`.
- `Lorem Ipsum.cho` and charts: `already has a song source`; `draw` and `to_docx` stand-ins
  that raise on any call are not called; each chart is listed `chart, not read`.
- `Lorem - Copy.cho` and an arrangement `.cho` holding `{x_arrangement: blues}`: both
  listed; the second `(arrangement: blues)`.
- Lock files beside a chart (the Task 1 names, and `~$rem.cho`): listed
  `lock file, not opened`; the chart is read. `Lorem notes.docx` beside a chart: listed as
  not recognized. Both tests prove the files are never opened with a guard fixture:
  monkeypatch `pathlib.Path.open`, `pathlib.Path.read_bytes`, `pathlib.Path.read_text`,
  `shutil.copyfile` and `zipfile.ZipFile.__init__` with wrappers that raise
  `AssertionError` when the path's name starts with `~$` or `.~lock.` or is
  `Lorem notes.docx`, and call the real function otherwise.
- A folder with only `Lorem - lyrics.doc`: `nothing to import`.
- An unexpected error in one folder (monkeypatch `songsheets.commands.catalog.import_file`
  to raise `IndexError("lorem ipsum dolor")` for one file name): that entry says
  `internal error: IndexError (message not printed)`; the report does not hold
  `lorem ipsum dolor`; the other folders have complete entries.
- A `.doc` chart (`touch` any bytes as `Lorem Ipsum - G.doc`): a `to_docx` stand-in that
  records its arguments is given a source path that is not inside `songs` and whose name
  is `Lorem Ipsum - G.doc`; the block says `converted from .doc`.
- `to_docx` raising `RenderError("lorem")`: `could not be read`,
  `could not be converted from .doc: lorem`.
- The round trip: a `draw` stand-in that records its paths and then calls
  `font_width_draw`: no recorded path is inside `songs`; the block holds
  `round trip: built again as`.
- A chart the importer refuses (a `.docx` that is not a Word file): `State.UNREADABLE`
  wording in the row; a second, good chart in the folder is not read (listed in
  `not chosen`); Totals `Could not be read, or holds no chords: 1`.
- A chart by name with no chord lines (copy `lorem-sample-lyrics.docx` as
  `Lorem Ipsum - G.docx`): `holds no chords (read as a`.
- A numbers chart with no key cue beside `Lorem Ipsum - D,E.docx`:
  `the key change of Lorem Ipsum - D,E.docx is not in the source`; Totals count 1.
- Parent row: one folder with a numbers chart and two variants whose chords differ, and a
  second folder with a version subfolder holding one chart: Totals
  `Arrangements the real run would write: 3 (2 from variants, 1 from version subfolders)`;
  no `.cho` exists anywhere under `songs` afterward.
- A capo variant. The main chart is `Lorem Ipsum - G.docx` from `sample()`. The variant is
  written from `chordpro.read(sample_text().replace("{key: G}", "{key: A}"))`, which keeps
  the G-shape chords under a key of A (check the sample's key line first and replace what
  it holds). Named `Lorem Ipsum - A (G capo 2).docx` it has the same chords and no
  arrangement is counted; the same file named `Lorem Ipsum - A.docx` is
  `different chords`. The pair proves the capo rule is what makes them equal.
- One chord changed in the chorus: `different chords: 1 chord in Chorus`;
  `would write Lorem Ipsum - A.cho` when the variant is `Lorem Ipsum - A.docx`, and
  `Lorem Ipsum - blues.cho` for `Lorem Ipsum (blues) - G.docx`.
- Two differing variants `Lorem Ipsum (blues) - G.docx` and `Lorem Ipsum (blues) - A.docx`:
  the second would write `Lorem Ipsum - blues 2.cho`. A differing `(blues)` variant beside a
  version subfolder `Blues`: `blues 2`. Beside a `.cho` holding `{x_arrangement: Blues}`:
  `blues 2`.
- A differing variant whose `Lorem Ipsum - blues.cho` exists as a file with no
  `{x_arrangement}`: `would be refused: Lorem Ipsum - blues.cho exists`; Totals count 0
  arrangements.
- A variant whose sections are all labeled differently: `no section in common`; an
  arrangement is counted.
- A variant that is not a Word file inside: `could not be read`; Totals
  `Variants that could not be read: 1`.
- Parent row: subfolders `mashup- Lorem + Ipsum`, `Mashup of Dolor` (each with a chart),
  `__MACOSX`, `thumbnail` (a `.png` only), `Dolor version` (one chart): the report has a
  Details heading for each mashup folder (`Lorem Ipsum/mashup- Lorem + Ipsum`); the parent's
  block lists all five with their wording; `Dolor version` would write
  `Dolor version/Dolor version.cho`.
- A folder inside a mashup folder: `not read: a folder inside a mashup folder`. A version
  subfolder whose only chart is not a Word file: `version: could not be read`; no
  arrangement counted. A subfolder with only `a.pdf`: `not read: holds no chart (1 .pdf)`.
- A version subfolder in a folder that has a source: still a version with its arrangement.
- A container `Psalms/Lorem` and top-level `__About` and `__MACOSX`: Details headings are
  exactly the song folders (`Psalms/Lorem` among them); none for `Psalms`, `__About`,
  `__MACOSX`.
- A song folder that cannot be listed when surveyed (monkeypatch
  `songsheets.commands.catalog.survey` to raise `PermissionError` for one folder name):
  that entry says `could not be listed`; the others are complete.
- The walk failing (monkeypatch `songsheets.commands.catalog.song_folders` to raise
  `PermissionError`): `CommandError`.
- Road map tokens: a chart built from a source with `{x_roadmap: V1-PC-C-X}` and sections
  `Verse 1`, `Pre-Chorus`, `Chorus`: the block holds `PC = Pre-Chorus` and `X = ` followed
  by the resolver's message; the tally table has a row for `PC` and a row for `X`.
- Order: the Details headings are in `song_folders` order, a mashup folder straight after
  the song folder it is in.
- Labels: the block's `labels:` line lists the labels in order; the tally counts one
  folder per label.
- Privacy, labels: a chart whose source has a section labeled `Lorem ipsum dolor` and
  `{x_roadmap: Lo-C}`: the report does not hold `Lorem ipsum dolor` anywhere, and no lyric
  line of the source (check each line of every section of the song); the block holds
  `a label not on the house list (3 words, not printed)` and, for the token `Lo`,
  `(matched by a guess)` with the section shown as `section N`.
- Privacy, paths: with `monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")`,
  `to_docx` raising
  `RenderError(f"{tempfile.gettempdir()}\\lorem\\x.doc failed; {tmp_path / 'home'}\\y; {songs}\\z")`:
  the report holds none of `str(songs)`, `tempfile.gettempdir()` and
  `str(tmp_path / "home")`, and does hold `<temp>`, `<home>` and `<Songs>`.
- Parent row on what an entry holds: a folder with a numbers chart read, a large print
  chart, one variant of each outcome, a subfolder and `Lorem - Copy.cho`: the block holds
  `read:`, `not chosen:`, `key:`, `sections:`, `round trip:` with `largest move`, `notes:`,
  each variant's line, `would write`, `subfolders:`, and `other .cho`.
- `progress` is called once per song folder with `[i/n] <relative folder>`.
- The report starts with `# ChordPro catalog report` and holds `Dry run of 2026-12-26.`.
- Read-only: `tree_listing(songs)` before and after a run over a tree with a folder of
  each kind is equal.

- [x] **Step 2: Run the tests; they fail**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_catalog.py -n auto -q`

- [x] **Step 3: Write `catalog.py`** to "How it works". Keep `run_dry_run` short: a small
  private class (`_Run`) holding the settings and the cleaning places, with one method per
  numbered item, reads well. No `COMMAND` yet.

- [x] **Step 4: Run the tests; they pass.** Then the checks of Global Constraints.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/commands/catalog.py tests/unit/test_command_catalog.py
```

```bash
git commit -m "feat(catalog): the dry run over every song folder" -- src/songsheets/commands/catalog.py tests/unit/test_command_catalog.py
```

> **As built (`453a416`):** diverged — importer notes are also cleaned of labels; the round trip heading is cleaned of labels only when the round trip was not run (it holds the file name otherwise); a candidate not tried after a failed chart is listed as `not read, since <name> could not be read`; `listed` leaves out files already under `not chosen`; an `OSError` in one variant or one version subfolder becomes that variant's or subfolder's line; `_Got` holds `read`, `imported` and `options`; reason: per-task review rulings (privacy defense in depth, no corrupted file names, one bad file must not lose the folder's entry).

---

### Task 5: The command line, and the proofs that nothing is written

**Files:**

- Modify: `src/songsheets/commands/catalog.py` (add `_add_arguments`, `_run`, `COMMAND`)
- Modify: `src/songsheets/cli.py` (one import name, one `COMMANDS` entry)
- Modify: `tests/unit/test_cli.py` (one test)
- Test: `tests/unit/test_command_catalog_run.py`
- Test: `tests/integration/test_command_catalog_rendered.py`
- Test: `tests/integration/test_command_catalog_local.py`

**Interfaces:**

- Consumes: `run_dry_run` (Task 4); `check_report_path`, `write_report` (Task 3);
  `profile.songs_root`, `profile.ccli_license`; `commands.drawings.Drawings`;
  `render.convert`.
- Produces: `catalog.COMMAND` (`name="catalog"`).

**Rules:**

- Arguments: `--dry-run` (`action="store_true"`,
  help `report what the conversion would do; write nothing in the Songs folder`) and
  `--report` (`metavar="<file>"`, `type=Path`,
  help `write the report to this file, outside the Songs folder, instead of printing it`).
- `_run(args)`:
  1. `if not args.dry_run: raise CommandError("the catalog conversion itself is not built yet (build step 10); run `sheets catalog --dry-run` to see what it would do")`.
     This comes before any setting is read.
  2. `root = profile.songs_root()`, `license_number = profile.ccli_license()`; a
     `ValueError` becomes `CommandError(str(error))`.
  3. `target = check_report_path(args.report, root)` when `--report` was given.
  4. `drawings = Drawings()`; in `try`/`finally: drawings.close()`:
     `text = run_dry_run(root, license_number=license_number, draw=lambda path: drawings.draw(path).pages, to_docx=lambda source, folder: convert(source, folder, "docx"), today=datetime.date.today(), progress=lambda line: print(line, file=sys.stderr))`.
  5. No `--report`: `sys.stdout.write(text)`; return 0. Else `write_report(target, text)`,
     `print(f"{target.name}: written")`, return 0.
- `COMMAND`: `summary="report what converting every song folder to ChordPro would do (--dry-run)"`;
  the description says: it walks every song folder, reads and compares but writes nothing
  in the Songs folder, prints the report or writes it to `--report`, needs
  `SONGSHEETS_SONGS` and `SONGSHEETS_CCLI_LICENSE`, and that only `--dry-run` is built.
- `cli.py`: add `catalog` to the `from songsheets.commands import (...)` list (alphabetical:
  after `build`) and `catalog.COMMAND,` to `COMMANDS` after `import_song.COMMAND,`. Change
  nothing else in the file.
- `tests/unit/test_cli.py`: add one test beside `test_import_is_listed_and_follows_build`:
  `test_catalog_is_listed_and_follows_import` (names index of `catalog` is that of `import`
  plus 1; the summary is in the help text). Change no other test.

- [x] **Step 1: Write the failing tests**

`tests/unit/test_command_catalog_run.py` drives `cli.run(argv, cli.COMMANDS)` (or
`cli.main(argv)`) with `monkeypatch.setenv` for `SONGSHEETS_SONGS` and the
`lorem_license` fixture, `capsys` for output, and the `Drawings` and `convert` names in
`songsheets.commands.catalog` monkeypatched to `NoDrawings` (`tests/build_tree.py`) and a
copy stand-in. Model:

```python
class TestCatalogCommand:
    """Tests of `sheets catalog` from the command line."""

    def test_refuses_without_dry_run_before_reading_any_setting(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --dry-run is not given, sheets catalog should refuse, even with no settings.

        Function under test: :func:`songsheets.commands.catalog._run`
        """
        # Arrange
        monkeypatch.delenv("SONGSHEETS_SONGS", raising=False)

        # Act
        status = cli.main(["catalog"])

        # Assert
        assert status == 1
        assert "--dry-run" in capsys.readouterr().err
```

Cases:

- `--dry-run`, no `--report`: status 0; standard output starts with
  `# ChordPro catalog report`; standard error holds one `[i/n]` line per song folder;
  `tree_listing(songs)` and a listing of the working folder (`monkeypatch.chdir(tmp_path / "work")`)
  are unchanged.
- `--dry-run --report <tmp>/report.md` on a tree with one folder of each kind of spec
  section 4 (numbers chart; keyed charts; text chart; variant-note chart only; large print
  only; lyrics sheet only; PDF only; has a source): status 0; output is
  `report.md: written`; the file starts with the first line and has a Details heading per
  folder; `tree_listing(songs)` is unchanged.
- `--report` inside the Songs folder (in full; relative with the working folder inside
  it): status 1; the error names the Songs folder rule; a `run_dry_run` monkeypatched to
  fail the test is not called; `tree_listing(songs)` unchanged.
- `--report` naming an existing notes file: status 1; the file is unchanged.
- `--report` naming a report from an earlier run: replaced; the folder holds only it.
- `--report` in a folder that does not exist: status 1.
- A file of the report's name appears during the run (`run_dry_run` monkeypatched to write
  a notes file at the target, then return a text): status 1; the notes file is unchanged.
- `SONGSHEETS_SONGS` not set, with `--dry-run`: status 1, the error names the variable.
- `sheets catalog --help` (it raises `SystemExit(0)`; use `pytest.raises(SystemExit)`)
  lists `--dry-run` and `--report`.

`tests/integration/test_command_catalog_rendered.py` (read
`tests/integration/test_command_import_rendered.py` first): one test. Copy that file's
setup: `pytestmark = pytest.mark.xdist_group(name="render")` (its line 26) and its
autouse `license_number` fixture (its line 78), since `lorem_license` exists only under
`tests/unit`; set the Songs folder with `monkeypatch.setenv(profile.SONGS_ENV, str(songs))`. A tree with one folder holding the Lorem numbers chart and keyed chart built by
the toolkit (`write_chart`), run through `cli.main(["catalog", "--dry-run", "--report", ...])`
with real LibreOffice: status 0; the Details block holds `round trip: built again as` and
`largest move`; `tree_listing(songs)` is unchanged, which here proves that LibreOffice left
no lock file.

`tests/integration/test_command_catalog_local.py`:

```python
"""The dry run over the real Songs folder: it ends, and it changes nothing there."""

from __future__ import annotations

import datetime
from pathlib import Path

import pytest

from songsheets import profile
from songsheets.commands.catalog import run_dry_run
from songsheets.render import RenderError
from songsheets.service.songs import song_folders
from tests.catalog_tree import changed_paths, tree_listing


def _no_program(*_: object) -> object:
    """Stand in for LibreOffice: this test starts no program."""
    raise RenderError("not run in this test")


@pytest.mark.local
def test_dry_run_changes_nothing_in_the_real_songs_folder() -> None:
    """When run over the real Songs folder, run_dry_run should change nothing there.

    Every song folder gets an entry. Only counts are asserted, so a failure prints no
    file or folder name.

    Function under test: :func:`songsheets.commands.catalog.run_dry_run`
    """
    # Arrange
    root = profile.songs_root()
    before = tree_listing(root, hashes=False)
    folders = [folder.relative_to(root).as_posix() for folder in song_folders(root)]

    # Act
    report = run_dry_run(
        root,
        license_number=profile.ccli_license(),
        draw=_no_program,  # type: ignore[arg-type]
        to_docx=_no_program,  # type: ignore[arg-type]
        today=datetime.date(2026, 12, 26),
        progress=lambda line: None,
    )

    # Assert
    details = report[report.index("\n## Details\n") :]
    missing = sum(f"\n### {folder}\n" not in details for folder in folders)
    changed = changed_paths(before, tree_listing(root, hashes=False))
    assert missing == 0
    assert changed == 0
```

The assertions compare counts only, so a failure prints no song title; never put the
report text, a listing or a folder name into an assertion.
`draw` raising `RenderError` makes each round trip "not run", which `round_trip` handles.
Run this test once in Step 4; it needs `SONGSHEETS_SONGS` and `SONGSHEETS_CCLI_LICENSE`
set in the environment. If they are not set in the shell, report that instead of setting
them.

- [x] **Step 2: Run the unit tests; they fail**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_catalog_run.py tests/unit/test_cli.py -n auto -q`

- [x] **Step 3: Add the command** to `catalog.py`, `cli.py` and `test_cli.py` as above.

- [x] **Step 4: Run the tests; they pass**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_catalog_run.py tests/unit/test_cli.py tests/unit/test_skill_text.py tests/integration/test_command_catalog_rendered.py -n auto -q`

Then: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/integration/test_command_catalog_local.py -m local -n auto -q`

Then the checks of Global Constraints, and `uv run sheets catalog` (expect the refusal and
exit status 1).

- [x] **Step 5: Commit**

```bash
git add src/songsheets/commands/catalog.py src/songsheets/cli.py tests/unit/test_cli.py tests/unit/test_command_catalog_run.py tests/integration/test_command_catalog_rendered.py tests/integration/test_command_catalog_local.py
```

```bash
git commit -m "feat(catalog): the sheets catalog --dry-run command" -- src/songsheets/commands/catalog.py src/songsheets/cli.py tests/unit/test_cli.py tests/unit/test_command_catalog_run.py tests/integration/test_command_catalog_rendered.py tests/integration/test_command_catalog_local.py
```

> **As built (`74c3a31`):** matches plan.

---

### Task 6: Documentation

**Files:**

- Modify: `README.md` (only the lines named here)
- Modify: `docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md` (one table row)
- Modify: `docs/superpowers/specs/2026-12-26-catalog-dry-run-design.md` (status line)
- Modify: this plan (status line, checkboxes)

- [x] **Step 1: README.** Three edits and no other:
  1. The sentence `The command still planned is \`sheets catalog\`; the built ones are in
     the table below.` (in the file it is broken across two lines, after `the built`)
     becomes: `Of \`sheets catalog\` only the dry run is built
     (\`sheets catalog --dry-run\`, below); the real conversion run is still planned. The
     built commands are in the table below.`
  2. In the table under "Commands built so far", add a row for
     `sheets catalog --dry-run [--report <file>]` in the form the other rows have (read
     them first): it walks every song folder, writes nothing in the Songs folder, and
     prints (or writes to `--report`, which must be outside the Songs folder) a report of
     the file each folder would be read from, the labels, road map tokens and importer
     notes found, each variant and whether its chords differ, every subfolder, and how many
     song sources and arrangements the real run would write.
  3. In "Converting the existing Songs folder to ChordPro", after the sentence
     `First a dry run is reviewed with you (build step 4).`, add: `The dry run is built:
     \`sheets catalog --dry-run --report <file outside the Songs folder>\`.`

  Do not edit the long status row near the top of the README (other sessions edit it).

- [x] **Step 2: Parent spec.** In the section 11 table, the row
  `| \`sheets catalog --dry-run\` | 4 | none yet | Not planned |` becomes
  `| \`sheets catalog --dry-run\` | 4 | \`2026-12-26-catalog-dry-run.md\` | Built |`.
  Change no other line of that file.

- [x] **Step 3: Status lines.** In the spec: `**Status:** implemented 2026-12-27 via
  \`2026-12-26-catalog-dry-run.md\``. In this plan: `**Status:** implemented 2026-12-27`.

- [x] **Step 4: Check.** `npx --no-install markdownlint-cli2 README.md docs/superpowers/specs/2026-12-26-catalog-dry-run-design.md docs/superpowers/plans/2026-12-26-catalog-dry-run.md`
  gives no error. `git diff --stat` shows only the four files.

- [x] **Step 5: Commit**

```bash
git add README.md docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md docs/superpowers/specs/2026-12-26-catalog-dry-run-design.md docs/superpowers/plans/2026-12-26-catalog-dry-run.md
```

```bash
git commit -m "docs: sheets catalog --dry-run is built" -- README.md docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md docs/superpowers/specs/2026-12-26-catalog-dry-run-design.md docs/superpowers/plans/2026-12-26-catalog-dry-run.md
```

> **As built (`53d25f2`):** matches plan.

---

## After the last task

- The session that runs this plan (not an implementer) runs the built command once over
  the real Songs folder, with real LibreOffice, and saves the report outside the repository
  and outside the Songs folder. It checks the Songs folder's listing before and after.
- The spec and plan stay where they are until the pull request is merged; moving them to
  `Done/` and `Implemented/` is the `organize-docs` step after the merge.

## Spec coverage

| Spec section | Task |
|---|---|
| 1 The command, `--report` checks | 3 (checks, write), 5 (command) |
| 2 Writing nothing in the Songs folder | 4 (copies), 5 (listing tests, rendered test, local test) |
| 3 What is in a folder | 1 |
| 4 Which file is read; what the entry says | 1 (order), 4 |
| 5 Variants | 2, 4 |
| 6 Subfolders | 4 |
| 7 The report; the walk; cleaning | 3, 4 |
| 8 Code | 1 to 5 |
| 9 Tests | 1 to 5 |
| 10 Documentation | 6 |
| 12 Changes to the parent spec | 6 (the table row; the rest is proposed only) |

## Plan-time departures from the spec

- Spec section 4 step 6 names `import_song.folder_lyrics_sheet`. `candidates` takes the
  same choice from the survey's own list (newest slide sheet, else newest congregation
  sheet), so the folder is listed once.
- A variant that is a numbers chart with no note gets the arrangement note `numbers`; the
  spec's "the keys as written" has no keys for it.
- Spec section 9's case "another letter case" for `--report` is run on Windows only.
- `catalog_report` imports `Step` from `catalog_folder` (spec section 8 lists only `files`
  and `importers.labels` for it).
- The key-change line leaves out a chart whose second key comes from a capo name.
- New names the spec does not have: `State.UNLISTABLE`, `VariantOutcome.NOT_COMPARED`, and
  the wording `(matched by a guess)`.
- The totals count sources from a chart with a variant note and from a large print or
  partial chart on two lines; the spec names them together.
- An unexpected error in one folder becomes an entry, `internal error: <type> (message not
  printed)`, and the run goes on; the spec speaks only of a folder that cannot be listed.
- `sheets import` also compares a chart with the folder's lyrics sheet for divided lines
  (`import_song._divided`). The dry run does not; the real run can.
- The report file is moved into place with `Path.replace`, not `os.replace` (a lint rule).

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 3 | `edc7f78` | `write_report` also runs `files.ensure_unlocked` before it replaces an existing report, and the totals and tallies are built by small private helpers; reason: per-task review ruling (a lock file beside the report must stop the write). |
| 4 | `453a416` | importer notes are also cleaned of labels; the round trip heading is cleaned of labels only when the round trip was not run (it holds the file name otherwise); a candidate not tried after a failed chart is listed as `not read, since <name> could not be read`; `listed` leaves out files already under `not chosen`; an `OSError` in one variant or one version subfolder becomes that variant's or subfolder's line; `_Got` holds `read`, `imported` and `options`; reason: per-task review rulings (privacy defense in depth, no corrupted file names, one bad file must not lose the folder's entry). |

## Resume State

- Last completed task: Task 6: Documentation
- Commit SHA: 8e54750
- Checkboxes: 30/30 ticked
- Next task: none (plan complete)
- Known-failing tests / caveats: the whole suite was left to CI (lane rule: only this piece's test files were run locally); the folder-link case of test_command_catalog_report.py is skipped on this machine (no right to make links); the real-folder run of 2026-12-27 left the Songs folder's listing unchanged
