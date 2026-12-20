# `sheets meta` Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Spec:** `2026-12-20-sheets-meta-design.md`

**Before building:** this plan was written on 2026-12-20 against branch `worktree-meta` at
`66656e4`. Reviewed 2026-12-20 with `/review-plan` (fast, with its code run in a scratch
copy of the repository: tests, ruff, mypy and import-linter) and its fixes applied.

**Goal:** A `sheets meta <song>` command that sets a song source's CCLI number, copyright and
composer by changing only those lines, after a backup, and carries the change to the song's
arrangement files.

**Architecture:** `chordpro` gains `check_value` (the value check made public),
`header_lines` (the reader's own record of which line holds each header field) and
`set_header` (a line-by-line edit that keeps every other byte). `service.songs` makes its
`.cho` walk public as `source_files`. A new `commands.meta` checks the option values, reads
and sorts the song's `.cho` files, works out every new text before writing, refuses before
the first write when any file would be refused, then writes each file with
`files.replace_with_backup`.

**Tech Stack:** Python 3.12, `uv`, standard library only at run time, pytest, ruff, mypy
(strict), import-linter.

## Summary

Today a wrong CCLI number or copyright in a song source is fixed by hand in a text editor.
This plan adds `sheets meta`, which makes that change safely: one line changes, the rest of
the file stays byte for byte the same, a dated backup is made first, and the song's
arrangement files get the same change. Six tasks: the value check and line record in
`chordpro` (1), the line editor `set_header` (2), `source_files` (3), the command's value
rules and file sorting (4), the command's writes, output and registration (5), and the specs
and README (6).

## Key terms

| Term | Meaning |
|---|---|
| **Song source** | `<folder name>.cho` directly in the song folder. |
| **Arrangement file** | Any other `.cho` of the song (song folder or version subfolder) holding `{x_arrangement}`. |
| **Copyright details** | `{meta: ccli N}`, `{copyright: ...}`, `{composer: ...}`; the field names are `ccli`, `copyright`, `composer`. |
| **Header line** | A metadata directive outside every section, such as `{title}`. |
| **House header order** | title, composer, copyright, ccli, mode, key, tempo, time, roadmap, arrangement (`Song` field names). |

## Global Constraints

- **Python 3.12** through `uv`; package `songsheets`, `src/` layout. **No runtime
  dependencies.**
- **Layers** (import-linter): `cli` > `commands` > `compose | compare` >
  `check | importers | notes | service` > `chordpro | placement | docx_io | files | render`
  > `chords` > `metrics` > `profile`. A module never imports upward.
- **Byte for byte.** A file `meta` edits is read with `Path.read_bytes()`, decoded with
  `bytes.decode("utf-8")` and written as `str.encode("utf-8")`. Never `read_file`,
  `read_text`, `utf-8-sig`, text-mode `open`, or `str.splitlines` on its text.
- **Messages, verbatim** (`<shown>` is the file's path relative to the song folder, with
  forward slashes):
  - `give at least one of --ccli, --copyright and --composer`
  - `--ccli takes the CCLI song number alone: digits only`
  - `--copyright holds 'CCLI'; give the song number with --ccli and the copyright alone with --copyright`
  - `--<option> is empty; meta never removes a line, so edit the source by hand for that`
  - `<shown>: not UTF-8 text`
  - `<shown>: the song's own source may not hold {x_arrangement}; move it to an arrangement file`
  - `two files hold the arrangement '<name>': <shown 1>; <shown 2>`
  - `<shown>: <reason>; nothing was written` (a lock file found before the first write;
    a refusal from `files.refusal` already says "nothing was written", so it is shown as
    `<shown>: <reason>`)
  - Result lines: `changed  <shown>: <fields> (backup <backup shown>)`, `same     <shown>`,
    `left     <shown>: holds none of <fields>`,
    `skipped  <shown>: not the song source or an arrangement`, `nothing changed`.
    `<fields>` is e.g. `copyright added, ccli changed` (house header order: composer,
    copyright, ccli); an arrangement missing a detail adds
    `; <field>, <field> not added, an arrangement keeps the lines it has`.
    Lines come out in `source_files` order after the song source; on Windows that order
    ignores letter case.
  - Notes (standard error): `the copyright sign was left off --copyright; the build adds it`
    and `the Word sheets are unchanged; build them again to get the new line`.
- **No song words and no Scripture text** anywhere in the repository: tests use Lorem
  Ipsum only. No personal details, no private paths.
- **Lint before staging.** Run `uv run ruff format <changed files>` and
  `uv run ruff check <changed files>` before `git add`. Lines are at most 100 characters.
- **Running tests.** Every test command is
  `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <test files> -q --no-testmon`
  (an unwrapped pytest command is blocked by a hook). Inside a task, run only that task's
  test files; the whole suite runs once, in "After the last task".
- **Unit test style:** each test has a docstring `When <condition>, <function> should
  <result>.` and a `Function under test:` line; one test class per function under test;
  `# Arrange`, `# Act`, `# Assert` sections; helpers for repeated setup.
- **Doc comments** are Google-style docstrings with `Raises:` sections, as in the
  surrounding code. US spelling.
- **No releases:** never bump the version or create a tag.
- **Commits:** conventional commits, one per task, `git add` and `git commit` as separate
  commands, no attribution lines.

## Decisions this plan makes

1. **`header_lines(text)` is public in `chordpro`**, returning `dict[str, int]` (field name
   to 1-based line number). It is the reader's own record (spec section 4 rule 3), and it is
   testable on its own.
2. **`set_header` re-reads the text after each added line** to place the next one, so the
   placement rule is applied to the text as it stands (spec rule 5) with no index
   bookkeeping.
3. **`commands.meta` raises `CommandError` for every stop**, and `cli.run` prints it as
   `sheets meta: <message>` with status 1 (spec section 1). Results go through `echo`,
   notes through `warn`, so tests capture both.
4. **The value rules run before the Songs folder is read** (`_run` calls `read_details`
   first), so "no options" is refused without reading anything (spec section 1).
5. **Output field names are the `Song` field names** (`ccli`, `copyright`, `composer`).

## File Structure

| File | Change |
|---|---|
| `src/songsheets/chordpro.py` | `check_value` (rename of `_check_value`), `_Parser.field_lines`, `_parse`, `header_lines` (Task 1); `HeaderEdit`, `set_header` (Task 2) |
| `src/songsheets/service/songs.py` | `_sources` becomes `source_files` (Task 3) |
| `src/songsheets/commands/meta.py` | new: `Details`, `read_details`, `Edit`, `plan_edits` (Task 4); `run_meta`, `COMMAND` (Task 5) |
| `src/songsheets/cli.py` | `meta.COMMAND` in `COMMANDS` after `paragraphs` (Task 5) |
| `src/songsheets/commands/__init__.py` | docstring names the `sheets meta` exception (Task 5) |
| `docs/…/2026-11-21-song-sheet-tooling-design.md`, this spec, `README.md` | Task 6 |
| Tests | `tests/unit/test_chordpro_header.py` (new, Tasks 1-2), `tests/unit/test_service_songs.py` (Task 3), `tests/unit/test_command_meta.py` (new, Tasks 4-5) |

---

### Task 1: The value check and the reader's line record

**Files:**

- Modify: `src/songsheets/chordpro.py` (`_check_value` and its callers; `_Parser.__init__`,
  `_Parser._key`, `_Parser._metadata`; `read`)
- Create: `tests/unit/test_chordpro_header.py`

**Interfaces:**

- Consumes: `_Parser`, `_match_directive`, `_directive_text`, `ChordProError` (in
  `chordpro.py` today).
- Produces: `check_value(what: str, name: str, value: str) -> None`;
  `header_lines(text: str) -> dict[str, int]`; private `_parse(text: str) -> _Parser`.

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_chordpro_header.py`:

```python
"""Unit tests for the header editing in songsheets.chordpro (`sheets meta` spec section 4)."""

from __future__ import annotations

import pytest

from songsheets.chordpro import ChordProError, check_value, header_lines


class TestCheckValue:
    """Tests of :func:`songsheets.chordpro.check_value`."""

    @pytest.mark.parametrize("value", ["Lorem\nIpsum", " Lorem", "Lorem ", "Lorem } Ipsum"])
    def test_a_value_that_would_not_read_back_is_refused(self, value: str) -> None:
        """When a value has a line break, padding or a bare brace, check_value should raise.

        Function under test: :func:`songsheets.chordpro.check_value`
        """
        # Arrange
        what = "the copyright"

        # Act / Assert
        with pytest.raises(ChordProError, match="the copyright"):
            check_value(what, "copyright", value)

    def test_a_brace_inside_square_brackets_is_accepted(self) -> None:
        """When a ``}`` sits inside square brackets, check_value should accept the value.

        Function under test: :func:`songsheets.chordpro.check_value`
        """
        # Arrange
        value = "Lorem [*}] Ipsum"

        # Act
        check_value("the copyright", "copyright", value)

        # Assert: no error was raised


class TestHeaderLines:
    """Tests of :func:`songsheets.chordpro.header_lines`."""

    def test_each_header_field_is_given_its_line(self) -> None:
        """When a source has header lines, header_lines should give each field's line number.

        Function under test: :func:`songsheets.chordpro.header_lines`
        """
        # Arrange
        text = (
            "{title: Lorem}\n"
            "# a note\n"
            "{ccli: 1234}\n"
            "{key: G}\n"
            "\n"
            "{start_of_verse}\n"
            "Lorem ipsum\n"
            "{end_of_verse}\n"
            "\n"
            "{key: A}\n"
            "{start_of_chorus}\n"
            "Dolor sit\n"
            "{end_of_chorus}\n"
        )

        # Act
        lines = header_lines(text)

        # Assert
        assert lines == {"title": 1, "ccli": 3, "key": 4}

    def test_a_meta_ccli_line_and_mixed_line_endings_count_as_read_counts(self) -> None:
        """When lines end in CR, CRLF and LF, header_lines should number them as read does.

        A commented ``#{copyright}`` line is not the copyright's line.

        Function under test: :func:`songsheets.chordpro.header_lines`
        """
        # Arrange
        text = "{title: Lorem}\r#{copyright: Ipsum}\r\n  {meta: ccli 99}\n{composer: Dolor}"

        # Act
        lines = header_lines(text)

        # Assert
        assert lines == {"title": 1, "ccli": 3, "composer": 4}

    def test_a_text_that_does_not_read_is_refused(self) -> None:
        """When the text is not a song source, header_lines should raise the reader's error.

        Function under test: :func:`songsheets.chordpro.header_lines`
        """
        # Arrange
        text = "{title: Lorem}\n{start_of_verse}\nLorem\n"

        # Act / Assert
        with pytest.raises(ChordProError, match="line 2"):
            header_lines(text)
```

- [x] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_chordpro_header.py -q --no-testmon`
Expected: FAIL with `ImportError: cannot import name 'check_value'`.

- [x] **Step 3: Make `_check_value` public**

In `src/songsheets/chordpro.py`, rename the function `_check_value` to `check_value` and
change every call of `_check_value(` in the file to `check_value(` (they are in
`_line_text`, `_section_lines` and `write`). Its docstring gains one sentence at the end:
`` `sheets meta` calls it on each value it is given; it accepts an empty value, so a caller that needs one checks that itself.``

- [x] **Step 4: Record each field's line in the parser**

In `_Parser.__init__`, add after `self.pending_key = None`:

```python
        self.field_lines: dict[str, int] = {}
```

In `_Parser._key`, change the first branch to record the line:

```python
        if "key" not in self.fields:
            self.fields["key"] = value
            self.field_lines["key"] = number
```

In `_Parser._metadata`, change the last branch to:

```python
        else:
            self.fields[field] = value
            self.field_lines[field] = number
```

Replace `read` with `_parse`, `read` and `header_lines`:

```python
def _parse(text: str) -> _Parser:
    """Feed every line of ``text`` to a new parser and return it, finished reading.

    Lines are split on CRLF, CR and LF only, and a byte order mark at the start of a line is
    dropped, as ``read`` describes.
    """
    parser = _Parser()
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    for number, raw in enumerate(lines, start=1):
        parser.feed(number, raw.lstrip(_BOM))
    return parser


def read(text: str) -> Song:
    """Read ChordPro text into a ``Song``.

    Windows line endings are tolerated, and so are byte order marks (U+FEFF) at the start of any
    line, which are dropped (an editor that saves twice, or two files pasted together, leave
    them). Raises ``ChordProError``, naming the line, for text that is not a song source.
    """
    return _parse(text).finish()


def header_lines(text: str) -> dict[str, int]:
    """Return the line number, counted from 1, of each header field ``read`` takes from ``text``.

    The keys are ``Song`` field names (``title``, ``ccli``, ``key``...). The line is the one
    ``read`` sets the field from: for ``key``, the song's own first ``{key}``. A ``#`` line is
    never a field's line.

    Raises:
        ChordProError: The text is not a song source (``read``'s own message).

    """
    parser = _parse(text)
    parser.finish()
    return dict(parser.field_lines)
```

- [x] **Step 5: Run the tests to see them pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_chordpro_header.py tests/unit/test_chordpro.py -q --no-testmon`
Expected: PASS.

- [x] **Step 6: Lint and commit**

```bash
uv run ruff format src/songsheets/chordpro.py tests/unit/test_chordpro_header.py
uv run ruff check src/songsheets/chordpro.py tests/unit/test_chordpro_header.py
uv run mypy src/songsheets/chordpro.py tests/unit/test_chordpro_header.py
git add src/songsheets/chordpro.py tests/unit/test_chordpro_header.py
```

```bash
git commit -m "feat(chordpro): make the value check public and record each header field's line"
```

> **As built (`8af924d`):** matches plan.

---

### Task 2: `set_header`, the line-by-line edit

**Files:**

- Modify: `src/songsheets/chordpro.py` (imports; new code after `header_lines`)
- Modify: `tests/unit/test_chordpro_header.py`

**Interfaces:**

- Consumes: `header_lines`, `read`, `check_value`, `_directive_text`, `_BOM`, `Song`
  (Task 1 and today).
- Produces: `HeaderEdit(text: str, changed: tuple[str, ...], added: tuple[str, ...],
  missing: tuple[str, ...])` (frozen dataclass); `HEADER_FIELDS: tuple[str, ...] =
  ("composer", "copyright", "ccli")` (house header order); `set_header(text: str,
  changes: Mapping[str, str], *, add_missing: bool) -> HeaderEdit`. `changed`, `added` and
  `missing` list field names in house header order.

- [x] **Step 1: Write the failing tests**

Add to the imports of `tests/unit/test_chordpro_header.py`:

```python
from songsheets.chordpro import ChordProError, HeaderEdit, check_value, header_lines, set_header
```

(replacing the Task 1 import line), and append:

```python
_BOM = chr(0xFEFF)

_BODY = "\n{start_of_verse}\nLorem ipsum\n{end_of_verse}\n"


class TestSetHeader:
    """Tests of :func:`songsheets.chordpro.set_header`."""

    def test_only_the_changed_line_differs(self) -> None:
        """When ccli alone changes, set_header should leave every other byte the same.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}\r\n# kept\r\n{meta: ccli 7654321}\r\n\r\n{key: G}\n" + _BODY

        # Act
        edit = set_header(text, {"ccli": "1234567"}, add_missing=True)

        # Assert
        assert edit == HeaderEdit(
            text=text.replace("7654321", "1234567"), changed=("ccli",), added=(), missing=()
        )

    def test_the_short_form_is_written_long_and_indent_and_trailing_spaces_kept(self) -> None:
        """When ccli is written short, with an indent and trailing spaces, set_header keeps both.

        The line is written ``{meta: ccli N}`` between the same indent and spaces.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}\n  {ccli: 1}  \n" + _BODY

        # Act
        edit = set_header(text, {"ccli": "2"}, add_missing=True)

        # Assert
        assert edit.text == "{title: Lorem}\n  {meta: ccli 2}  \n" + _BODY

    def test_a_line_already_holding_the_value_is_left_as_written(self) -> None:
        """When the value is already there, set_header should change nothing.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}\n{ccli: 1234567}\n" + _BODY

        # Act
        edit = set_header(text, {"ccli": "1234567"}, add_missing=True)

        # Assert
        assert edit == HeaderEdit(text=text, changed=(), added=(), missing=())

    def test_a_commented_line_is_not_changed(self) -> None:
        """When a ``#{copyright}`` comment is the only copyright, set_header should add one.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}\n#{copyright: Old}\n" + _BODY

        # Act
        edit = set_header(text, {"copyright": "Ipsum"}, add_missing=True)

        # Assert
        assert edit.text == "{title: Lorem}\n{copyright: Ipsum}\n#{copyright: Old}\n" + _BODY
        assert edit.added == ("copyright",)

    def test_two_fields_are_added_in_house_order_after_the_title(self) -> None:
        """When composer and copyright are both missing, set_header should add both after the title.

        Composer goes first, as in the house header order.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}\n{key: G}\n" + _BODY

        # Act
        edit = set_header(text, {"copyright": "Ipsum", "composer": "Dolor"}, add_missing=True)

        # Assert
        assert edit.text == (
            "{title: Lorem}\n{composer: Dolor}\n{copyright: Ipsum}\n{key: G}\n" + _BODY
        )
        assert edit.added == ("composer", "copyright")

    def test_with_no_earlier_field_the_line_goes_before_the_next_one(self) -> None:
        """When no field before ccli is there, set_header should put it before the key line.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{x_slides: 2}\n{key: G}\n" + _BODY

        # Act
        edit = set_header(text, {"ccli": "5"}, add_missing=True)

        # Assert
        assert edit.text == "{x_slides: 2}\n{meta: ccli 5}\n{key: G}\n" + _BODY

    def test_with_no_header_field_the_line_goes_first_after_the_byte_order_mark(self) -> None:
        """When the file has no header field, set_header should put the new line first.

        A byte order mark stays the file's first character.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = _BOM + "{start_of_verse}\r\nLorem\r\n{end_of_verse}\r\n"

        # Act
        edit = set_header(text, {"composer": "Dolor"}, add_missing=True)

        # Assert
        rest = "{start_of_verse}\r\nLorem\r\n{end_of_verse}\r\n"
        assert edit.text == _BOM + "{composer: Dolor}\r\n" + rest

    def test_a_last_line_with_no_ending_gets_one_before_the_new_line(self) -> None:
        """When the field before is on a last line with no ending, set_header should end it first.

        The new line is added after the ending it gives that line.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}"

        # Act
        edit = set_header(text, {"composer": "Dolor"}, add_missing=True)

        # Assert
        assert edit.text == "{title: Lorem}\n{composer: Dolor}\n"

    def test_without_add_missing_a_missing_field_is_reported(self) -> None:
        """When add_missing is false, set_header should change what is there and name the rest.

        A field with no line is listed as missing and not added.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}\n{copyright: Old}\n" + _BODY

        # Act
        edit = set_header(text, {"ccli": "5", "copyright": "Ipsum"}, add_missing=False)

        # Assert
        assert edit == HeaderEdit(
            text="{title: Lorem}\n{copyright: Ipsum}\n" + _BODY,
            changed=("copyright",),
            added=(),
            missing=("ccli",),
        )

    @pytest.mark.parametrize("separator", [chr(0x2028), chr(0x85)])
    def test_a_unicode_line_separator_does_not_split_a_line(self, separator: str) -> None:
        """When a value holds a Unicode line separator, set_header should keep it on its line.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = f"{{title: Lorem{separator}Ipsum}}\n{{copyright: Old}}\n" + _BODY

        # Act
        edit = set_header(text, {"copyright": "New"}, add_missing=True)

        # Assert
        assert edit.text == f"{{title: Lorem{separator}Ipsum}}\n{{copyright: New}}\n" + _BODY

    def test_a_text_that_does_not_read_is_refused(self) -> None:
        """When the text is not a song source, set_header should raise the reader's error.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}\n{title: Ipsum}\n"

        # Act / Assert
        with pytest.raises(ChordProError, match="line 2"):
            set_header(text, {"ccli": "1"}, add_missing=True)

    def test_a_field_it_does_not_set_is_refused(self) -> None:
        """When asked to set the title, set_header should raise ValueError.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}\n"

        # Act / Assert
        with pytest.raises(ValueError, match="title"):
            set_header(text, {"title": "Ipsum"}, add_missing=True)
```

- [x] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_chordpro_header.py -q --no-testmon`
Expected: FAIL with `ImportError: cannot import name 'HeaderEdit'`.

- [x] **Step 3: Write `set_header`**

In `src/songsheets/chordpro.py`, change the imports to:

```python
import dataclasses
import enum
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
```

and add after `header_lines`:

```python
HEADER_FIELDS = ("composer", "copyright", "ccli")
"""The header fields :func:`set_header` sets, in house header order."""

_HOUSE_ORDER = (
    "title",
    "composer",
    "copyright",
    "ccli",
    "mode",
    "key",
    "tempo",
    "time",
    "roadmap",
    "arrangement",
)
"""``Song`` header fields in the order ``write`` puts their lines."""

_LINE_BREAK = re.compile(r"\r\n|\r|\n")


@dataclass(frozen=True)
class HeaderEdit:
    """What :func:`set_header` did: the new text and the fields it changed, added or left out.

    Each tuple holds field names in house header order. ``missing`` is the fields asked for that
    the text does not hold and that were not added (``add_missing`` false).
    """

    text: str
    changed: tuple[str, ...]
    added: tuple[str, ...]
    missing: tuple[str, ...]


def _split_lines(text: str) -> list[list[str]]:
    """Split ``text`` into ``[content, ending]`` pairs on CRLF, CR and LF only.

    Joining every content and ending gives ``text`` back. The last pair's ending is empty.
    """
    pairs: list[list[str]] = []
    start = 0
    for found in _LINE_BREAK.finditer(text):
        pairs.append([text[start : found.start()], found.group(0)])
        start = found.end()
    pairs.append([text[start:], ""])
    return pairs


def _header_directive(field: str, value: str) -> str:
    """Return a header field's long-form directive: ``{meta: ccli N}`` or ``{name: value}``."""
    if field == "ccli":
        return _directive_text("meta", f"ccli {value}")
    return _directive_text(field, value)


def _replace_directive(content: str, directive: str) -> str:
    """Return a line's content with its directive replaced, keeping what is before and after.

    The directive starts at the line's first ``{``; it ends where ``read`` ends it, before
    trailing white space.
    """
    start = content.index("{")
    rest = content[start:]
    old = rest.rstrip()
    return content[:start] + directive + rest[len(old) :]


def _insert_line(text: str, field: str, value: str) -> str:
    """Return ``text`` with ``field``'s header line added where spec rule 5 puts it.

    After the line of the nearest earlier field in house order; failing that, before the line
    of the nearest later one; failing that, first in the file. A byte order mark at the start of
    the file stays its first character.
    """
    lines = header_lines(text)
    place = _HOUSE_ORDER.index(field)
    earlier = [name for name in _HOUSE_ORDER[:place] if name in lines]
    later = [name for name in _HOUSE_ORDER[place + 1 :] if name in lines]
    pairs = _split_lines(text)
    ending = next((pair[1] for pair in pairs if pair[1]), "\n")
    new = [_header_directive(field, value), ending]
    if earlier:
        index = lines[earlier[-1]]
        if pairs[index - 1][1] == "":
            pairs[index - 1][1] = ending
    else:
        index = lines[later[0]] - 1 if later else 0
        if index == 0 and pairs[0][0].startswith(_BOM):
            pairs[0][0] = pairs[0][0][1:]
            new[0] = _BOM + new[0]
    pairs.insert(index, new)
    return "".join(content + end for content, end in pairs)


def set_header(text: str, changes: Mapping[str, str], *, add_missing: bool) -> HeaderEdit:
    """Set copyright details in a song source's text, changing nothing else.

    ``changes`` maps a field of ``HEADER_FIELDS`` to its new value, already checked by the
    caller (non-empty, :func:`check_value`). A field's line is the one :func:`header_lines`
    gives. It is rewritten in the long form (``{meta: ccli N}``, ``{copyright: ...}``,
    ``{composer: ...}``), keeping what comes before its ``{``, any spaces after its ``}`` and
    its line ending; a line whose value ``read`` gives is already the new one is left as
    written. A field with no line is added when ``add_missing`` is true (placed by
    ``_insert_line``, one field at a time in house order, taking the file's first line ending
    or LF) and listed as missing otherwise. Every other character of ``text`` is kept.

    Raises:
        ValueError: A field in ``changes`` is not one of ``HEADER_FIELDS``.
        ChordProError: ``text`` is not a song source (``read``'s message), or the new text
            would not read as the same song with only these fields changed.

    """
    unknown = sorted(set(changes) - set(HEADER_FIELDS))
    if unknown:
        raise ValueError(f"set_header sets only {', '.join(HEADER_FIELDS)}, not {', '.join(unknown)}")
    before = read(text)
    lines = header_lines(text)
    pairs = _split_lines(text)
    changed: list[str] = []
    to_add: list[str] = []
    missing: list[str] = []
    for field in (name for name in _HOUSE_ORDER if name in changes):
        value = changes[field]
        if field in lines:
            if getattr(before, field) != value:
                pair = pairs[lines[field] - 1]
                pair[0] = _replace_directive(pair[0], _header_directive(field, value))
                changed.append(field)
        elif add_missing:
            to_add.append(field)
        else:
            missing.append(field)
    new_text = "".join(content + end for content, end in pairs)
    for field in to_add:
        new_text = _insert_line(new_text, field, changes[field])
    # The keys are ``Song`` field names, each value a str; ``Any`` keeps mypy from reading
    # them as one value type for every field of ``Song``.
    set_fields: dict[str, Any] = {field: changes[field] for field in (*changed, *to_add)}
    if read(new_text) != dataclasses.replace(before, **set_fields):
        raise ChordProError("the header edit would change more than the fields named")
    return HeaderEdit(
        text=new_text, changed=tuple(changed), added=tuple(to_add), missing=tuple(missing)
    )
```

Note: `{title: Lorem}` with `{title: Ipsum}` twice is refused by `read` ("appears twice"),
which the test relies on.

- [x] **Step 4: Run the tests to see them pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_chordpro_header.py tests/unit/test_chordpro.py -q --no-testmon`
Expected: PASS.

- [x] **Step 5: Lint and commit**

```bash
uv run ruff format src/songsheets/chordpro.py tests/unit/test_chordpro_header.py
uv run ruff check src/songsheets/chordpro.py tests/unit/test_chordpro_header.py
uv run mypy src/songsheets/chordpro.py tests/unit/test_chordpro_header.py
git add src/songsheets/chordpro.py tests/unit/test_chordpro_header.py
```

```bash
git commit -m "feat(chordpro): set copyright details in a source line by line"
```

> **As built (`a6836e2`):** matches plan.

---

### Task 3: `source_files`

**Files:**

- Modify: `src/songsheets/service/songs.py` (`_sources` and its one caller in `song_source`)
- Modify: `tests/unit/test_service_songs.py`

**Interfaces:**

- Consumes: `NEVER_READ_FOLDERS`, `_folders`, `_is_mashup`, `_fold`.
- Produces: `source_files(folder: Path) -> list[Path]`, the same list `_sources` returns
  today: every `.cho` directly in the song folder, then those in each version subfolder,
  each place in name order.

- [x] **Step 1: Write the failing test**

In `tests/unit/test_service_songs.py`, add `source_files` to the `songsheets.service.songs`
import list, and append:

```python
class TestSourceFiles:
    """Tests of :func:`songsheets.service.songs.source_files`."""

    def test_sources_in_the_folder_and_version_subfolders_only(self, songs: Path) -> None:
        """When a song folder holds sources in several places, source_files should list them.

        It lists the folder's own and its version subfolders', not a mashup's or ``_backups``'.
        The folder's own come in the case-blind order ``Path`` sorting gives on Windows.

        Function under test: :func:`songsheets.service.songs.source_files`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_source(folder, "blues", "blues")
        write_source(folder / "Lorem version", "lorem", "Lorem version")
        write_source(folder / "_backups", "Dolor Sit 2026-12-20")

        # Act
        found = source_files(folder)

        # Assert
        assert [path.relative_to(folder).as_posix() for path in found] == [
            "blues.cho",
            "Dolor Sit.cho",
            "Lorem version/lorem.cho",
        ]
```

- [x] **Step 2: Run the test to see it fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_service_songs.py -q --no-testmon`
Expected: FAIL with `ImportError: cannot import name 'source_files'`.

- [x] **Step 3: Make the walk public**

In `src/songsheets/service/songs.py`, rename `_sources` to `source_files`, change its one
call in `song_source` (`for path in _sources(folder):`) to `source_files(folder)`, and
replace its docstring with:

```python
    """Return every ``.cho`` in a song folder and in its version subfolders.

    The folder's own files come first, then each version subfolder's, each in name order. A
    version subfolder is a folder directly in the song folder that is not on ``profile``'s
    never-read list and is not a mashup folder (a song of its own). :func:`song_source` and
    `sheets meta` both use this list, so they agree on where arrangements live.
    """
```

Note: `sorted(place.iterdir())` sorts `Path` objects, and on Windows `Path` comparison ignores
letter case, so `blues.cho` sorts before `Dolor Sit.cho`, and `Dolor Sit 2.cho` (a space sorts
before the dot) before `Dolor Sit.cho`. Keep the code as it is; the test expects that order,
and `plan_edits` (Task 4) takes the song source out of this list rather than relying on it.

- [x] **Step 4: Run the tests to see them pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_service_songs.py -q --no-testmon`
Expected: PASS.

- [x] **Step 5: Lint and commit**

```bash
uv run ruff format src/songsheets/service/songs.py tests/unit/test_service_songs.py
uv run ruff check src/songsheets/service/songs.py tests/unit/test_service_songs.py
uv run mypy src/songsheets/service/songs.py tests/unit/test_service_songs.py
git add src/songsheets/service/songs.py tests/unit/test_service_songs.py
```

```bash
git commit -m "refactor(service): make the song folder's source file walk public"
```

> **As built (`6181c4c`):** matches plan.

---

### Task 4: The command's value rules and file sorting

**Files:**

- Create: `src/songsheets/commands/meta.py`
- Create: `tests/unit/test_command_meta.py`

**Interfaces:**

- Consumes: `check_value`, `set_header`, `HeaderEdit`, `HEADER_FIELDS`, `read`,
  `ChordProError`, `Song` (`chordpro`, Tasks 1-2); `source_files`, `song_source`,
  `SongLookupError` (`service.songs`, Task 3); `CommandError` (`commands`).
- Produces:
  - `Details(changes: dict[str, str], notes: tuple[str, ...])` (frozen dataclass);
    `changes` holds only the options given, keyed by field name in house order.
  - `read_details(ccli: str | None, copyright: str | None, composer: str | None) -> Details`
    (raises `CommandError`).
  - `Edit(path: Path, shown: str, old: bytes, new: bytes, result: HeaderEdit | None,
    role: str)` (frozen dataclass); `role` is `"source"`, `"arrangement"` or `"other"`;
    `result` is None for `"other"`; `new == old` when nothing changes.
  - `plan_edits(folder: Path, changes: Mapping[str, str], arrangement: str | None) ->
    list[Edit]` (raises `CommandError`): the song source first, then the rest in
    `source_files` order.

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_command_meta.py`:

```python
"""Unit tests for `sheets meta` (`sheets meta` spec; parent spec 12.4)."""

from __future__ import annotations

from pathlib import Path

import pytest

from songsheets.commands import CommandError
from songsheets.commands.meta import Details, Edit, plan_edits, read_details
from tests.service_tree import make_songs_tree, write_source


@pytest.fixture
def songs(tmp_path: Path) -> Path:
    """Return a fresh Lorem Ipsum Songs folder."""
    return make_songs_tree(tmp_path)


def write_text(path: Path, text: str) -> Path:
    """Write ``text`` to ``path`` as UTF-8 bytes, exactly as given; return the path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return path


def shown(edits: list[Edit]) -> list[tuple[str, str]]:
    """Return each edit's shown path and role."""
    return [(edit.shown, edit.role) for edit in edits]


class TestReadDetails:
    """Tests of :func:`songsheets.commands.meta.read_details`."""

    def test_no_option_is_refused(self) -> None:
        """When no option is given, read_details should name the three options.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act / Assert
        with pytest.raises(CommandError, match="give at least one of --ccli, --copyright"):
            read_details(None, None, None)

    @pytest.mark.parametrize("value", ["#1234", "12 34", "CCLI Song # 1234", ""])
    def test_a_ccli_that_is_not_digits_is_refused(self, value: str) -> None:
        """When --ccli is not digits alone, read_details should refuse it.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act / Assert
        with pytest.raises(CommandError, match="digits only"):
            read_details(value, None, None)

    @pytest.mark.parametrize("value", ["© 2001 Lorem", "(c) 2001 Lorem", "(C)2001 Lorem"])
    def test_a_leading_copyright_sign_is_left_off_with_a_note(self, value: str) -> None:
        """When --copyright starts with a copyright sign, read_details should drop it and say so.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act
        details = read_details(None, value, None)

        # Assert
        assert details == Details(
            changes={"copyright": "2001 Lorem"},
            notes=("the copyright sign was left off --copyright; the build adds it",),
        )

    def test_a_pasted_ccli_line_is_refused(self) -> None:
        """When --copyright holds CCLI, read_details should ask for the parts.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act / Assert
        with pytest.raises(CommandError, match="holds 'CCLI'"):
            read_details(None, "Lorem ccli License # 1", None)

    @pytest.mark.parametrize("value", ["", "©", " "])
    def test_an_empty_value_is_refused(self, value: str) -> None:
        """When --composer or --copyright is empty after the sign, read_details should refuse.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act / Assert
        with pytest.raises(CommandError, match="is empty; meta never removes a line"):
            read_details(None, value, None)

    def test_a_value_that_would_not_read_back_is_refused(self) -> None:
        """When --composer has a trailing space, read_details should refuse it.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act / Assert
        with pytest.raises(CommandError, match="--composer"):
            read_details(None, None, "Lorem ")

    def test_the_values_given_are_kept_in_house_order(self) -> None:
        """When all three are given, read_details should key them composer, copyright, ccli.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act
        details = read_details("1234567", "2001 Lorem", "Ipsum Dolor")

        # Assert
        assert list(details.changes.items()) == [
            ("composer", "Ipsum Dolor"),
            ("copyright", "2001 Lorem"),
            ("ccli", "1234567"),
        ]
        assert details.notes == ()


class TestPlanEdits:
    """Tests of :func:`songsheets.commands.meta.plan_edits`."""

    def test_the_source_first_then_arrangements_and_others(self, songs: Path) -> None:
        """When a folder holds a source, two arrangements and a stray copy, plan_edits sorts them.

        It adds a missing line to the source only, and changes the arrangements that hold the
        line. The source comes first, then the rest in ``source_files`` order, which on Windows
        ignores letter case (``blues.cho`` sorts before ``Dolor Sit 2.cho``).

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        arranged = "{title: Dolor}\n{copyright: Old}\n{x_arrangement: blues}\n"
        write_text(folder / "blues.cho", arranged)
        write_text(folder / "Lorem version" / "lorem.cho", "{title: Dolor}\n{x_arrangement: l}\n")
        write_text(folder / "Dolor Sit 2.cho", "{title: Dolor}\n")

        # Act
        edits = plan_edits(folder, {"copyright": "New"}, None)

        # Assert
        assert shown(edits) == [
            ("Dolor Sit.cho", "source"),
            ("blues.cho", "arrangement"),
            ("Dolor Sit 2.cho", "other"),
            ("Lorem version/lorem.cho", "arrangement"),
        ]
        source, blues, other, lorem = edits
        assert source.result is not None and source.result.added == ("copyright",)
        assert other.result is None and other.new == other.old
        assert blues.new == b"{title: Dolor}\n{copyright: New}\n{x_arrangement: blues}\n"
        assert lorem.result is not None and lorem.result.missing == ("copyright",)
        assert lorem.new == lorem.old

    def test_with_arrangement_only_that_file_and_a_missing_line_is_added(
        self, songs: Path
    ) -> None:
        """When --arrangement is given, plan_edits should edit only that file, adding a line.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_text(folder / "blues.cho", "{title: Dolor}\n{x_arrangement: blues}\n")

        # Act
        edits = plan_edits(folder, {"ccli": "5"}, "Blues")

        # Assert
        assert shown(edits) == [("blues.cho", "arrangement")]
        assert edits[0].new == b"{title: Dolor}\n{meta: ccli 5}\n{x_arrangement: blues}\n"

    def test_a_folder_with_no_source_is_refused(self, songs: Path) -> None:
        """When the song folder has no source, plan_edits should say to import one first.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Lorem"
        (folder / "Lorem.cho").unlink()

        # Act / Assert
        with pytest.raises(CommandError, match="Lorem: no song source; import one first"):
            plan_edits(folder, {"ccli": "5"}, None)

    def test_an_unknown_arrangement_is_refused(self, songs: Path) -> None:
        """When no file holds the arrangement, plan_edits should list those found.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_source(folder, "blues", "blues")

        # Act / Assert
        with pytest.raises(CommandError, match="arrangements found: blues"):
            plan_edits(folder, {"ccli": "5"}, "jazz")

    @pytest.mark.parametrize("arrangement", [None, "blues"])
    def test_a_source_holding_an_arrangement_is_refused(
        self, songs: Path, arrangement: str | None
    ) -> None:
        """When the song's own source holds {x_arrangement}, plan_edits should refuse it.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Lorem"
        write_text(folder / "Lorem.cho", "{title: Lorem}\n{x_arrangement: blues}\n")

        # Act / Assert
        with pytest.raises(CommandError, match="own source may not hold"):
            plan_edits(folder, {"ccli": "5"}, arrangement)

    def test_two_files_with_one_arrangement_name_are_refused(self, songs: Path) -> None:
        """When two files hold the same arrangement name, plan_edits should name both.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_source(folder, "blues", "blues")
        write_source(folder / "Lorem version", "other", "Blues")

        # Act / Assert
        with pytest.raises(
            CommandError,
            match=r"two files hold the arrangement 'Blues': blues\.cho; Lorem version/other\.cho",
        ):
            plan_edits(folder, {"ccli": "5"}, None)

    def test_a_file_that_is_not_utf8_is_refused(self, songs: Path) -> None:
        """When a .cho is not UTF-8, plan_edits should name it.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        (folder / "stray.cho").write_bytes(b"{title: L\xf6rem}\n")

        # Act / Assert
        with pytest.raises(CommandError, match=r"stray\.cho: not UTF-8 text"):
            plan_edits(folder, {"ccli": "5"}, None)

    def test_a_file_that_does_not_read_is_refused(self, songs: Path) -> None:
        """When a .cho is not a song source, plan_edits should name it and the line.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_text(folder / "stray.cho", "{title: Lorem}\n{start_of_verse}\n")

        # Act / Assert
        with pytest.raises(CommandError, match=r"stray\.cho: line 2"):
            plan_edits(folder, {"ccli": "5"}, None)
```

- [x] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_meta.py -q --no-testmon`
Expected: FAIL with `ModuleNotFoundError: No module named 'songsheets.commands.meta'`.

- [x] **Step 3: Write the module's first half**

Create `src/songsheets/commands/meta.py`:

```python
"""`sheets meta`: set a song source's CCLI number, copyright and composer (`sheets meta` spec).

Only the lines named change; every other byte of each file stays as it was. Each file is
copied into the ``_backups`` beside it first. Without ``--arrangement`` the song's own source
is changed (a missing line is added) and so is every arrangement file that holds a line named
(a missing line is not added). With it, only that arrangement file is changed.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from songsheets.chordpro import (
    HEADER_FIELDS,
    ChordProError,
    HeaderEdit,
    Song,
    check_value,
    read,
    set_header,
)
from songsheets.commands import CommandError
from songsheets.service.songs import SongLookupError, song_source, source_files

_DIGITS = re.compile(r"[0-9]+")
_SIGN = re.compile(r"(?:\N{COPYRIGHT SIGN}|\([cC]\))\s*")
_SIGN_NOTE = "the copyright sign was left off --copyright; the build adds it"


@dataclass(frozen=True)
class Details:
    """The checked values to set, keyed by field name in house order, and notes for the user."""

    changes: dict[str, str]
    notes: tuple[str, ...]


def read_details(ccli: str | None, copyright: str | None, composer: str | None) -> Details:
    """Check the option values by the `sheets meta` spec, section 3.

    A leading copyright sign is taken off ``copyright`` with a note. Every value must then be
    non-empty and read back unchanged as a directive value.

    Raises:
        CommandError: No option is given, or a value breaks a rule; the message names the
            option.

    """
    if ccli is None and copyright is None and composer is None:
        raise CommandError("give at least one of --ccli, --copyright and --composer")
    notes: list[str] = []
    given: dict[str, str] = {}
    if composer is not None:
        given["composer"] = composer
    if copyright is not None:
        if "ccli" in copyright.casefold():
            raise CommandError(
                "--copyright holds 'CCLI'; give the song number with --ccli and the copyright "
                "alone with --copyright"
            )
        sign = _SIGN.match(copyright)
        if sign is not None:
            copyright = copyright[sign.end() :]
            notes.append(_SIGN_NOTE)
        given["copyright"] = copyright
    if ccli is not None:
        if _DIGITS.fullmatch(ccli) is None:
            raise CommandError("--ccli takes the CCLI song number alone: digits only")
        given["ccli"] = ccli
    for field, value in given.items():
        if value.strip() == "":
            raise CommandError(
                f"--{field} is empty; meta never removes a line, so edit the source by hand "
                "for that"
            )
        name, written = ("meta", f"ccli {value}") if field == "ccli" else (field, value)
        try:
            check_value(f"--{field}", name, written)
        except ChordProError as error:
            raise CommandError(str(error)) from error
    return Details(
        changes={field: given[field] for field in HEADER_FIELDS if field in given},
        notes=tuple(notes),
    )


@dataclass(frozen=True)
class Edit:
    """One ``.cho`` of the song: its bytes as read, its new bytes, and what it is.

    ``role`` is ``source``, ``arrangement`` or ``other`` (neither). ``result`` is None for
    ``other``. ``new == old`` when nothing in the file changes.
    """

    path: Path
    shown: str
    old: bytes
    new: bytes
    result: HeaderEdit | None
    role: str


@dataclass(frozen=True)
class _Loaded:
    """A ``.cho`` as read: its path, shown path, bytes, text and song."""

    path: Path
    shown: str
    data: bytes
    text: str
    song: Song


def _load(folder: Path, path: Path) -> _Loaded:
    """Read a ``.cho`` as bytes and decode it, keeping a byte order mark.

    Raises:
        CommandError: It cannot be read, is not UTF-8, or is not a song source.

    """
    shown = path.relative_to(folder).as_posix()
    try:
        data = path.read_bytes()
    except OSError as error:
        raise CommandError(f"cannot read {shown}: {error}") from error
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise CommandError(f"{shown}: not UTF-8 text") from error
    try:
        song = read(text)
    except ChordProError as error:
        raise CommandError(f"{shown}: {error}") from error
    return _Loaded(path, shown, data, text, song)


def _edit(loaded: _Loaded, changes: Mapping[str, str], *, role: str, add: bool) -> Edit:
    """Work out one file's new bytes with :func:`set_header`."""
    try:
        result = set_header(loaded.text, changes, add_missing=add)
    except ChordProError as error:
        raise CommandError(f"{loaded.shown}: {error}") from error
    return Edit(
        loaded.path, loaded.shown, loaded.data, result.text.encode("utf-8"), result, role
    )


def _refuse_own_arrangement(loaded: _Loaded) -> None:
    """Refuse a song source that holds ``{x_arrangement}`` (parent spec 4.1)."""
    if loaded.song.arrangement is not None:
        raise CommandError(
            f"{loaded.shown}: the song's own source may not hold {{x_arrangement}}; move it to "
            "an arrangement file"
        )


def plan_edits(
    folder: Path, changes: Mapping[str, str], arrangement: str | None
) -> list[Edit]:
    """Read the song's ``.cho`` files and work out each one's new bytes; write nothing.

    Without ``arrangement``: the song source (a missing line is added), then every other file
    of :func:`source_files` in its order, as an arrangement (a missing line is not added) or
    ``other`` (not changed). With it: only the file :func:`song_source` gives for it, a missing
    line added.

    Raises:
        CommandError: No song source; an unknown or twice-held arrangement; a song source
            holding ``{x_arrangement}``; a file that cannot be read, is not UTF-8 or is not a
            song source.

    """
    try:
        own_path = song_source(folder)
    except SongLookupError as error:
        raise CommandError(str(error)) from error
    own = _load(folder, own_path)
    _refuse_own_arrangement(own)
    if arrangement is not None:
        try:
            path = song_source(folder, arrangement)
        except SongLookupError as error:
            raise CommandError(str(error)) from error
        return [_edit(_load(folder, path), changes, role="arrangement", add=True)]
    edits = [_edit(own, changes, role="source", add=True)]
    seen: dict[str, str] = {}
    for path in source_files(folder):
        if path.parent == folder and path.name.casefold() == own_path.name.casefold():
            continue
        loaded = _load(folder, path)
        name = loaded.song.arrangement
        if name is None:
            edits.append(Edit(path, loaded.shown, loaded.data, loaded.data, None, "other"))
            continue
        earlier = seen.setdefault(name.casefold(), loaded.shown)
        if earlier != loaded.shown:
            raise CommandError(
                f"two files hold the arrangement {name!r}: {earlier}; {loaded.shown}"
            )
        edits.append(_edit(loaded, changes, role="arrangement", add=False))
    return edits
```

- [x] **Step 4: Run the tests to see them pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_meta.py -q --no-testmon`
Expected: PASS.

- [x] **Step 5: Lint and commit**

```bash
uv run ruff format src/songsheets/commands/meta.py tests/unit/test_command_meta.py
uv run ruff check src/songsheets/commands/meta.py tests/unit/test_command_meta.py
uv run mypy src/songsheets/commands/meta.py tests/unit/test_command_meta.py
git add src/songsheets/commands/meta.py tests/unit/test_command_meta.py
```

```bash
git commit -m "feat(meta): check the copyright details and work out each file's change"
```

> **As built (`39d0ca9`):** matches plan.

---

### Task 5: Writing, output and the `sheets meta` command

**Files:**

- Modify: `src/songsheets/commands/meta.py` (append)
- Modify: `src/songsheets/cli.py` (`COMMANDS` and its import)
- Modify: `src/songsheets/commands/__init__.py` (docstring)
- Modify: `tests/unit/test_command_meta.py` (append)

**Interfaces:**

- Consumes: `Details`, `read_details`, `Edit`, `plan_edits` (Task 4);
  `files.ensure_unlocked`, `files.refusal`, `files.replace_with_backup`,
  `files.FileSafetyError`, `files.lock_path` (`files`); `find_song_folder`
  (`service.songs`); `profile.songs_root`, `profile.SONGS_ENV`.
- Produces: `run_meta(songs_root: Path, song: str, arrangement: str | None, details:
  Details, *, echo: Callable[[str], None], warn: Callable[[str], None]) -> int`;
  `COMMAND: Command` named `meta`.

- [x] **Step 1: Write the failing tests**

In `tests/unit/test_command_meta.py`, change the imports to:

```python
from __future__ import annotations

import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from songsheets import files
from songsheets.cli import COMMANDS, main
from songsheets.commands import CommandError
from songsheets.commands.meta import Details, Edit, plan_edits, read_details, run_meta
from songsheets.files import lock_path
from songsheets.profile import SONGS_ENV
from tests.service_tree import make_songs_tree, write_source
```

and append:

```python
@contextmanager
def read_only(path: Path) -> Iterator[None]:
    """Make ``path`` Read-only for the block, then writable again."""
    path.chmod(stat.S_IREAD)
    try:
        yield
    finally:
        path.chmod(stat.S_IWRITE)


def run(
    songs: Path, details: Details, song: str = "Dolor Sit", arrangement: str | None = None
) -> tuple[int, list[str], list[str]]:
    """Run meta on ``song``; return the status, the result lines and the notes."""
    said: list[str] = []
    notes: list[str] = []
    code = run_meta(songs, song, arrangement, details, echo=said.append, warn=notes.append)
    return code, said, notes


def ccli(number: str) -> Details:
    """Return the details for ``--ccli number`` alone."""
    return read_details(number, None, None)


def backups(folder: Path) -> list[str]:
    """Return the names in ``folder``'s ``_backups``, or none when it is not there."""
    place = folder / "_backups"
    return sorted(path.name for path in place.iterdir()) if place.is_dir() else []


class TestRunMeta:
    """Tests of :func:`songsheets.commands.meta.run_meta`."""

    def test_ccli_alone_changes_one_line_after_a_backup(self, songs: Path) -> None:
        """When --ccli is given, run_meta should back the source up and change that one line.

        A byte order mark and CRLF endings are kept (parent 12.4, `meta --ccli` alone).

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        old = chr(0xFEFF) + "{title: Dolor}\r\n# kept\r\n{meta: ccli 7654321}\r\n{key: G}\r\n"
        source = write_text(folder / "Dolor Sit.cho", old)

        # Act
        code, said, notes = run(songs, ccli("1234567"))

        # Assert
        assert code == 0
        assert source.read_bytes() == old.replace("7654321", "1234567").encode("utf-8")
        [backup] = backups(folder)
        assert (folder / "_backups" / backup).read_bytes() == old.encode("utf-8")
        assert said == [f"changed  Dolor Sit.cho: ccli changed (backup _backups/{backup})"]
        assert notes == ["the Word sheets are unchanged; build them again to get the new line"]

    def test_built_charts_are_not_touched(self, songs: Path) -> None:
        """When the folder holds built charts, run_meta should leave their bytes alone.

        Parent 12.4, `meta` for one song with two built charts.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        charts = [folder / "Dolor Sit - G.docx", folder / "Dolor Sit - #.docx"]
        for chart in charts:
            chart.write_bytes(b"lorem chart")

        # Act
        code, _, _ = run(songs, read_details("5", "2001 Lorem", "Ipsum"))

        # Assert
        assert code == 0
        assert [chart.read_bytes() for chart in charts] == [b"lorem chart", b"lorem chart"]
        assert "{meta: ccli 5}" in (folder / "Dolor Sit.cho").read_text(encoding="utf-8")

    def test_the_same_value_writes_nothing_and_makes_no_backup(self, songs: Path) -> None:
        """When the source already holds the number, run_meta should write nothing (parent 12.4).

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_text(folder / "Dolor Sit.cho", "{title: Dolor}\n{meta: ccli 5}\n")

        # Act
        code, said, notes = run(songs, ccli("5"))

        # Assert
        assert code == 0
        assert said == ["same     Dolor Sit.cho", "nothing changed"]
        assert notes == []
        assert backups(folder) == []

    def test_arrangements_with_and_without_the_option(self, songs: Path) -> None:
        """When a source and an arrangement both hold {copyright}, run_meta should change both.

        Each gets its own backup, the arrangement's in its version subfolder's ``_backups``.
        With --arrangement, only the arrangement changes (parent 12.4).

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        version = folder / "Lorem version"
        write_text(folder / "Dolor Sit.cho", "{title: Dolor}\n{copyright: Old}\n")
        blues = write_text(
            version / "blues.cho", "{title: Dolor}\n{copyright: Old}\n{x_arrangement: blues}\n"
        )

        # Act
        code, said, _ = run(songs, read_details(None, "Mid", None))
        only, said_only, _ = run(songs, read_details(None, "New", None), arrangement="blues")

        # Assert
        assert (code, only) == (0, 0)
        assert said[1].startswith("changed  Lorem version/blues.cho: copyright changed (backup ")
        assert len(backups(folder)) == 1
        assert "{copyright: Mid}" in (folder / "Dolor Sit.cho").read_text(encoding="utf-8")
        assert "{copyright: New}" in blues.read_text(encoding="utf-8")
        assert len(backups(version)) == 2
        assert len(said_only) == 1

    def test_arrangement_lines_are_never_added_and_others_are_listed(self, songs: Path) -> None:
        """When an arrangement lacks a field and another holds none, run_meta should say so.

        A stray .cho is listed as skipped. The lines come in ``source_files`` order, which on
        Windows ignores letter case: blues, Dolor Sit 2, jazz.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        arranged = "{title: Dolor}\n{meta: ccli 1}\n{x_arrangement: blues}\n"
        write_text(folder / "Dolor Sit.cho", "{title: Dolor}\n{meta: ccli 1}\n")
        write_text(folder / "blues.cho", arranged)
        write_text(folder / "jazz.cho", "{title: Dolor}\n{x_arrangement: jazz}\n")
        write_text(folder / "Dolor Sit 2.cho", "{title: Dolor}\n")

        # Act
        code, said, _ = run(songs, read_details("2", "Lorem", None))

        # Assert
        assert code == 0
        assert said[0].startswith("changed  Dolor Sit.cho: copyright added, ccli changed (backup ")
        assert said[1].startswith(
            "changed  blues.cho: ccli changed; copyright not added, an arrangement keeps the "
            "lines it has (backup "
        )
        assert said[2] == "skipped  Dolor Sit 2.cho: not the song source or an arrangement"
        assert said[3] == "left     jazz.cho: holds none of copyright, ccli"

    def test_a_copyright_sign_note_is_given(self, songs: Path) -> None:
        """When the copyright had a sign, run_meta should pass the note on before the rest.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Act
        code, _, notes = run(songs, read_details(None, "© Lorem", None))

        # Assert
        assert code == 0
        assert notes[0] == "the copyright sign was left off --copyright; the build adds it"

    def test_a_folder_with_no_source_writes_nothing(self, songs: Path) -> None:
        """When the song has no source, run_meta should refuse (parent 12.4).

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        (songs / "Dolor Sit" / "Dolor Sit.cho").unlink()

        # Act / Assert
        with pytest.raises(CommandError, match="no song source; import one first"):
            run(songs, ccli("5"))
        assert backups(songs / "Dolor Sit") == []

    def test_an_unknown_song_is_refused(self, songs: Path) -> None:
        """When no song folder has the name, run_meta should say so.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Act / Assert
        with pytest.raises(CommandError, match="no such song"):
            run(songs, ccli("5"), song="Nemo")

    def test_a_read_only_arrangement_stops_the_run_before_any_write(self, songs: Path) -> None:
        """When one arrangement is Read-only, run_meta should change no file at all.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        source = write_text(folder / "Dolor Sit.cho", "{title: Dolor}\n{meta: ccli 1}\n")
        blues = write_text(
            folder / "blues.cho", "{title: Dolor}\n{meta: ccli 1}\n{x_arrangement: blues}\n"
        )

        # Act / Assert
        with read_only(blues), pytest.raises(CommandError, match="nothing was written"):
            run(songs, ccli("2"))
        assert "{meta: ccli 1}" in source.read_text(encoding="utf-8")
        assert backups(folder) == []

    def test_a_lock_file_stops_the_run_before_any_write(self, songs: Path) -> None:
        """When a lock file sits beside the source, run_meta should write nothing.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        source = songs / "Dolor Sit" / "Dolor Sit.cho"
        lock_path(source).write_text("", encoding="utf-8")

        # Act / Assert
        with pytest.raises(CommandError, match="nothing was written"):
            run(songs, ccli("2"))
        assert "ccli" not in source.read_text(encoding="utf-8")

    def test_a_failed_final_rename_leaves_the_source_and_no_backup(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the rename keeps failing, run_meta should stop and say the file may be open.

        The source keeps its bytes and its backup is removed (parent 12.4).

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        before = (folder / "Dolor Sit.cho").read_bytes()

        def refuse(self: Path, target: Path) -> Path:
            raise PermissionError(13, "in use")

        monkeypatch.setattr(Path, "replace", refuse)
        monkeypatch.setattr(files, "_pause", lambda seconds: None)

        # Act / Assert
        with pytest.raises(CommandError, match="may be open in an editor"):
            run(songs, ccli("2"))
        assert (folder / "Dolor Sit.cho").read_bytes() == before
        assert backups(folder) == []

    def test_a_failure_part_way_names_the_files_already_changed(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the second file fails, run_meta should name the first as changed.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_text(folder / "Dolor Sit.cho", "{title: Dolor}\n{meta: ccli 1}\n")
        arranged = "{title: Dolor}\n{meta: ccli 1}\n{x_arrangement: blues}\n"
        write_text(folder / "blues.cho", arranged)
        real = files.replace_with_backup

        def fail_on_blues(target: Path, data: bytes, *, expected: bytes | None = None) -> Path | None:
            if target.name == "blues.cho":
                raise files.WriteError("could not replace blues.cho")
            return real(target, data, expected=expected)

        monkeypatch.setattr(files, "replace_with_backup", fail_on_blues)
        message = (
            r"blues\.cho: could not replace blues\.cho\. Already changed: "
            r"Dolor Sit\.cho \(backup _backups/.*\)\. The other files were not touched\."
        )

        # Act / Assert
        with pytest.raises(CommandError, match=message):
            run(songs, ccli("2"))


class TestMain:
    """Tests of `sheets meta` through :func:`songsheets.cli.main`."""

    def test_the_meta_command_is_registered(self) -> None:
        """When the command list is read, it should hold the meta command.

        Function under test: :data:`songsheets.cli.COMMANDS`
        """
        # Act
        names = [command.name for command in COMMANDS]

        # Assert
        assert "meta" in names

    def test_no_option_is_refused_before_the_songs_folder_is_read(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When no option is given and no Songs folder is set, main should name the options.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.delenv(SONGS_ENV, raising=False)

        # Act
        code = main(["meta", "Dolor Sit"])

        # Assert
        assert code == 1
        assert "sheets meta: give at least one of" in capsys.readouterr().err

    def test_an_unset_songs_folder_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the Songs folder variable is not set, main should say so and exit with 1.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.delenv(SONGS_ENV, raising=False)

        # Act
        code = main(["meta", "Dolor Sit", "--ccli", "5"])

        # Assert
        assert code == 1
        assert "sheets meta: the Songs folder is not set" in capsys.readouterr().err

    def test_the_command_changes_the_source(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When run with --composer, main should set it and print the result line.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.setenv(SONGS_ENV, str(songs))

        # Act
        code = main(["meta", "dolor sit", "--composer", "Lorem Ipsum"])

        # Assert
        assert code == 0
        out = capsys.readouterr().out
        assert out.startswith("changed  Dolor Sit.cho: composer added (backup _backups/")
```

- [x] **Step 2: Run the tests to see them fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_meta.py -q --no-testmon`
Expected: FAIL with `ImportError: cannot import name 'run_meta'`.

- [x] **Step 3: Write the run, the output and the command**

In `src/songsheets/commands/meta.py`, replace the import block (from `from __future__`
down to the last `from songsheets...` line) with this one, which is the Task 4 imports
plus what this task needs, in the order `ruff check` (rule `I`) wants:

```python
from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from songsheets import files, profile
from songsheets.chordpro import (
    HEADER_FIELDS,
    ChordProError,
    HeaderEdit,
    Song,
    check_value,
    read,
    set_header,
)
from songsheets.commands import Command, CommandError
from songsheets.service.songs import SongLookupError, find_song_folder, song_source, source_files
```

and append:

```python
_LATER = "the Word sheets are unchanged; build them again to get the new line"
_KEEPS = "an arrangement keeps the lines it has"


def _fields_text(result: HeaderEdit) -> str:
    """Say which fields were changed and added, and any an arrangement does not get."""
    said = {field: "changed" for field in result.changed} | {
        field: "added" for field in result.added
    }
    text = ", ".join(f"{field} {said[field]}" for field in HEADER_FIELDS if field in said)
    if result.missing:
        text += f"; {', '.join(result.missing)} not added, {_KEEPS}"
    return text


def _judge(edits: list[Edit]) -> None:
    """Refuse the run before any write when a file to change is locked or would be refused.

    Raises:
        CommandError: A lock file, a folder that cannot be listed for locks, a Read-only file
            or a ``_backups`` that is a file; the message ends "nothing was written".

    """
    for edit in edits:
        if edit.new == edit.old:
            continue
        try:
            files.ensure_unlocked([edit.path])
        except files.FileSafetyError as error:
            raise CommandError(f"{edit.shown}: {error}; nothing was written") from error
        except OSError as error:
            raise CommandError(
                f"{edit.shown}: could not look for lock files ({error}); nothing was written"
            ) from error
        reason = files.refusal(edit.path)
        if reason is not None:
            # ``refusal``'s reasons already say that nothing was written.
            raise CommandError(f"{edit.shown}: {reason}")


def _part_way(edit: Edit, error: Exception, done: list[str]) -> str:
    """Return the message for a write that failed after ``done`` were changed."""
    changed = f" Already changed: {'; '.join(done)}." if done else ""
    return f"{edit.shown}: {str(error).rstrip('.')}.{changed} The other files were not touched."


def run_meta(
    songs_root: Path,
    song: str,
    arrangement: str | None,
    details: Details,
    *,
    echo: Callable[[str], None],
    warn: Callable[[str], None],
) -> int:
    """Set ``details`` in the song's source and arrangement files; return 0.

    Every file is read and its new text worked out first (:func:`plan_edits`), every file to
    change is judged (:func:`_judge`), then each is replaced after a backup, the song source
    first. Result lines go to ``echo``; ``details``' notes, and a reminder to build again when
    anything changed, go to ``warn``.

    Raises:
        CommandError: The song cannot be found, a file is refused before the first write, or
            a write fails (the message names the files already changed).

    """
    for note in details.notes:
        warn(note)
    try:
        folder = find_song_folder(songs_root, song)
    except SongLookupError as error:
        raise CommandError(str(error)) from error
    edits = plan_edits(folder, details.changes, arrangement)
    _judge(edits)
    done: list[str] = []
    lines: list[str] = []
    for edit in edits:
        if edit.result is None:
            lines.append(f"skipped  {edit.shown}: not the song source or an arrangement")
            continue
        if edit.new == edit.old:
            holds_any = any(field not in edit.result.missing for field in details.changes)
            if edit.role == "arrangement" and not holds_any:
                lines.append(f"left     {edit.shown}: holds none of {', '.join(details.changes)}")
            elif edit.result.missing:
                missing = ", ".join(edit.result.missing)
                lines.append(f"same     {edit.shown}; {missing} not added, {_KEEPS}")
            else:
                lines.append(f"same     {edit.shown}")
            continue
        try:
            backup = files.replace_with_backup(edit.path, edit.new, expected=edit.old)
        except (files.FileSafetyError, OSError) as error:
            for line in lines:
                echo(line)
            if done:
                warn(_LATER)
            raise CommandError(_part_way(edit, error, done)) from error
        if backup is None:
            lines.append(f"same     {edit.shown}")
            continue
        shown_backup = backup.relative_to(folder).as_posix()
        done.append(f"{edit.shown} (backup {shown_backup})")
        fields = _fields_text(edit.result)
        lines.append(f"changed  {edit.shown}: {fields} (backup {shown_backup})")
    for line in lines:
        echo(line)
    if done:
        warn(_LATER)
    else:
        echo("nothing changed")
    return 0


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add ``<song>``, ``--arrangement``, ``--ccli``, ``--copyright`` and ``--composer``."""
    parser.add_argument("song", help="the song folder's full name, in any letter case")
    parser.add_argument(
        "--arrangement",
        metavar="<name>",
        help="change only the arrangement file holding {x_arrangement: <name>}",
    )
    parser.add_argument("--ccli", metavar="N", help="the CCLI song number, digits only")
    parser.add_argument("--copyright", metavar="TEXT", help="the copyright, without the sign")
    parser.add_argument("--composer", metavar="TEXT", help="the composer line")


def _run(args: argparse.Namespace) -> int:
    """Run the command: the values are checked before the Songs folder is read."""
    details = read_details(args.ccli, args.copyright, args.composer)
    try:
        root = profile.songs_root()
    except ValueError as error:
        raise CommandError(str(error)) from error
    return run_meta(
        root,
        args.song,
        args.arrangement,
        details,
        echo=print,
        warn=lambda text: print(text, file=sys.stderr),
    )


COMMAND = Command(
    name="meta",
    summary="set a song source's CCLI number, copyright or composer",
    description=(
        "Change the {meta: ccli}, {copyright} or {composer} line of a song's source, after "
        "copying it into _backups; every other line stays as it was. The song's arrangement "
        "files that hold a line named get the same change; with --arrangement, only that "
        "arrangement changes. A missing line is added to the song source or the named "
        "arrangement. Built Word files are not changed: build again to get the new line."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
```

Notes for the implementer:

- In `run_meta`, `holds_any` decides whether an arrangement that did not change holds any
  field named (an unchanged file's `changed` is always empty, so a field it holds is one not
  in `missing`).
- The result lines for files before a failed write are echoed before the error, so the user
  sees what was changed; the error message names them too.

- [x] **Step 4: Register the command and amend the `commands` docstring**

In `src/songsheets/cli.py`, change the import to
`from songsheets.commands import Command, CommandError, check, hymnal_index, meta, paragraphs, service`
and `COMMANDS` to:

```python
COMMANDS: tuple[Command, ...] = (
    check.COMMAND,
    paragraphs.COMMAND,
    meta.COMMAND,
    service.COMMAND,
    hymnal_index.COMMAND,
)
```

In `src/songsheets/commands/__init__.py`, change the convention line

```text
  (spec rule 7.1), and never edits the file it reads.
```

to

```text
  (spec rule 7.1), and never edits the file it reads, except `sheets meta`, whose whole job
  is to edit the song source (spec section 7.2).
```

- [x] **Step 5: Run the tests to see them pass**

`tests/unit/test_cli.py` builds its own made-up commands and does not list the real ones, so
it needs no change; each real command's registration is tested in its own test file (here,
`TestMain.test_the_meta_command_is_registered`).

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_meta.py tests/unit/test_cli.py -q --no-testmon`
Expected: PASS.

- [x] **Step 6: Lint and commit**

```bash
uv run ruff format src/songsheets/commands/meta.py src/songsheets/cli.py src/songsheets/commands/__init__.py tests/unit/test_command_meta.py
uv run ruff check src/songsheets/commands/meta.py src/songsheets/cli.py src/songsheets/commands/__init__.py tests/unit/test_command_meta.py
uv run mypy src tests
uv run lint-imports
git add src/songsheets/commands/meta.py src/songsheets/cli.py src/songsheets/commands/__init__.py tests/unit/test_command_meta.py
```

```bash
git commit -m "feat(meta): add sheets meta, which sets copyright details after a backup"
```

> **As built (`f11ac68`):** matches plan.

---

### Task 6: The specs and the README

**Files:**

- Modify: `docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md` (section 4.3
  `meta` row; section 11 table row and **Next.**; section 12.4 `meta` rows; section 14)
- Modify: `docs/superpowers/specs/2026-12-20-sheets-meta-design.md` (`**Status:**`)
- Modify: `README.md` (command list; the "still planned" sentence)

- [x] **Step 1: Section 4.3's `meta` row**

Replace the row's command cell with
`` `sheets meta <song> [--arrangement blues] [--ccli N] [--copyright TEXT] [--composer TEXT]` ``
and its description with:

```text
Set copyright details in the song source, after copying it into `_backups` (section 7.2). At least one of the three options is needed. Without `--arrangement` it changes the song's own source (adding a line it lacks) and every arrangement file of the song, in the song folder or a version subfolder, that holds a line named (never adding one), so an arrangement does not keep an old copyright line; with it, only that arrangement (adding a line it lacks). It changes only the lines named, keeping every other byte, and does not touch built Word files: build again to get sheets with the new line. `--ccli` takes digits only; a leading `©` in `--copyright` is left off; a value holding `CCLI` is refused. A source the change would leave the same is not written and not backed up. In a folder with no source it says "no song source; import one first". Details: `2026-12-20-sheets-meta-design.md`.
```

- [x] **Step 2: Section 11**

Change the table row for `sheets meta` (build step 2): its plan cell from "none yet" to
`2026-12-20-sheets-meta.md` (in backticks) and its state cell from "Not planned" to
"Built". In **Next.**, leave the text; it names what is left by the table.

The parent spec is pinned, and its `<!-- child-plans: ... -->` marker (in its preamble, under
the Status line) is what links its plans to it: append `, 2026-12-20-sheets-meta.md` to that
marker's list, before the marker's closing `-->`.

- [x] **Step 3: Section 12.4**

In each row whose first cell starts with `meta` (in backticks), append to the
expected-result cell the test class that covers it, in backticks and parentheses, as the
2026-12-18 rows do: `TestRunMeta`; the "`meta` in a folder with no source" row also names
`TestPlanEdits`.

- [x] **Step 4: Section 14**

Change "Last updated 2026-12-18" to "Last updated 2026-12-20". In **Built and merged**, add
`sheets meta` to the list of built pieces and
`sheets meta <song> [--arrangement <name>] [--ccli N] [--copyright TEXT] [--composer TEXT]`
to the commands that run (and change "four commands" to "five commands"). Replace item 1 of
**What to do next** with
`` 1. (Done 2026-12-20: `sheets meta`, plan `2026-12-20-sheets-meta.md`.) `` and leave the
other items as they are.

- [x] **Step 5: The feature spec and the README**

In `2026-12-20-sheets-meta-design.md`, change `**Status:** approved` to
`` **Status:** implemented 2026-12-20 via `2026-12-20-sheets-meta.md` ``.

In `README.md`, change "The commands still planned are `sheets import`, `build`, `meta`
and `catalog`" to "The commands still planned are `sheets import`, `build` and
`catalog`", and add this row to the "Commands built so far" table, after the
`sheets paragraphs` row (the table's rows are one line each):

```text
| `sheets meta <song> [--arrangement <name>] [--ccli N] [--copyright TEXT] [--composer TEXT]` | Sets a song source's CCLI number, copyright or composer after copying the source into `_backups`, changing only those lines; the song's arrangement files that hold a line get the same change. Built Word files are not changed: build again. |
```

- [x] **Step 6: Commit**

```bash
git add docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md docs/superpowers/specs/2026-12-20-sheets-meta-design.md README.md
```

```bash
git commit -m "docs: record sheets meta in the specs and README"
```

> **As built (`ec74d73`):** diverged — the feature spec Status it replaced read "plan written", not "approved"; section 14 also gained "and `sheets meta`" in the built-and-merged sentence; reason: the files said otherwise than the brief assumed (implementer).

## After the last task

- [x] Run the whole suite once:
  `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest -q --no-testmon`
  Expected: all pass.
- [x] Run `uv run ruff check src tests`, `uv run ruff format --check src tests`,
  `uv run mypy src tests` and `uv run lint-imports`. Expected: clean.
- [x] Try it on a real song, in a scratch copy only. Copy one real song folder that has a
  song source into a scratch `Songs` folder outside the repository. Set the variable on the
  command itself so a forgotten `export` cannot point at the real Songs folder:
  `SONGSHEETS_SONGS="<scratch Songs>" uv run sheets meta "<song>" --ccli 1234567`.
  Then `git diff --no-index "<scratch song>/_backups/<backup>" "<scratch song>/<song>.cho"`
  must show one changed line. Run it again: `nothing changed`. Delete the scratch copy
  afterwards: it holds real song words. Report results quoting no song words.
- [x] Move this plan to `docs/superpowers/plans/Implemented/` and the spec to
  `docs/superpowers/specs/Done/` (the `/organize-docs` skill).

## Self-review notes

- Spec coverage: section 1 (command, lookup failures, no options) → Tasks 4, 5; section 2
  (which files, sorting, refusals) → Tasks 3, 4; section 3 (values) → Task 4; section 4
  (`set_header` rules 1-6) → Tasks 1, 2; section 5 (judge, write, part-way) → Task 5;
  section 6 (output) → Task 5; section 7 (modules, docstring) → Tasks 1-5; section 8 tests →
  Tasks 1-5 and "After the last task"; section 9 → Task 6.
- Types: `header_lines` (Task 1) is used by `set_header` (Task 2); `HeaderEdit` and
  `HEADER_FIELDS` (Task 2) by `commands.meta` (Tasks 4-5); `source_files` (Task 3) by
  `plan_edits` (Task 4); `Details`, `Edit`, `plan_edits` (Task 4) by `run_meta` (Task 5).

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 6 | `ec74d73` | the feature spec Status it replaced read "plan written", not "approved"; section 14 also gained "and `sheets meta`" in the built-and-merged sentence; reason: the files said otherwise than the brief assumed (implementer). |

## Resume State

- Last completed task: Task 6: The specs and the README
- Commit SHA: 2677330
- Checkboxes: 37/37 ticked
- Next task: none (plan complete)
- Known-failing tests / caveats: full suite 4750 passed at 2677330 (baseline 4689); ruff, format, mypy, lint-imports clean. Real-song trial on a scratch copy: --ccli added one line after a backup; rerun said nothing changed; a pasted CCLI line was refused; a stray '- Copy.cho' was skipped. Deferred task-review minors are in the SDD ledger for the /review-will fix pass. No release yet.
