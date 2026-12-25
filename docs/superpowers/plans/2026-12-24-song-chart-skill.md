# The `song-chart` Skill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Write the `song-chart` Claude skill, test it on Lorem Ipsum scenarios, and add the
test that fails when the skill names a `sheets` command or option that does not exist.

**Architecture:** The skill is one Markdown file outside this repository, in the user's
`~/.claude/skills/song-chart/`. This repository gains a pure reader of skill text
(`tests/skill_text.py`) with unit tests that run in CI, and one `local` test that reads the
installed skill. The skill is written the way `superpowers:writing-skills` says: baseline
runs without it, then the skill, then runs with it.

**Task order:** 1 to 6 in order. Task 1 is ordinary code. Tasks 2, 3 and 5 are **controller
tasks**: the main session does them itself, because they dispatch the scenario subagents and
judge their runs. Task 4 needs the skill file of Task 3 (the commit gate runs `local` tests at
every commit, so the test cannot be committed before the skill exists). Task 6 documents what
was built.

**Tech Stack:** Python 3.12, uv, pytest (testmon, xdist), ruff, mypy (strict, tests
included); Markdown for the skill.

**Spec:** `docs/superpowers/specs/2026-12-24-song-chart-skill-design.md` (section numbers
below are its sections unless "parent" is said). Parent spec:
`docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md`.

**Status:** not started

**Staleness:** written against `509e587`. If the code has moved since, run `/review-plan`
on this file before executing it.

## Global Constraints

- No song words and no Scripture in any file, command, prompt or record. Every fixture,
  scenario and record uses Lorem Ipsum words only.
- No home folder path, user name, church name or license number in a tracked file of this
  repository. The skill file is written as `~/.claude/skills/song-chart/SKILL.md` in prose and
  as `Path.home() / ".claude" / ...` in code. The Lorem Ipsum license number is `0000000`.
- `<scratch>` below means the session's scratchpad folder. The controller knows its path;
  it is never written into a tracked file.
- `<real Songs>` means the folder the shell's own `SONGSHEETS_SONGS` names. Nothing in this
  plan writes there. No scenario command may run without `SONGSHEETS_SONGS` set to a Lorem
  Ipsum folder under `<scratch>`.
- Run pytest as `uv run pytest <files> -n auto` (never serially). Per task, run only the
  files named; the full gate runs at commit.
- Stage and commit in two separate shell calls, and check `git log` after each commit.
- Unit test style: one class per function under test, a docstring of the form "When ...,
  X should ...", then `Function under test:`, then Arrange / Act / Assert comments.
- American spelling.

---

### Task 1: The reader of skill text and the comparison with the commands

**Files:**

- Create: `tests/skill_text.py`
- Test: `tests/unit/test_skill_text.py`

**Interfaces:**

- Consumes: `songsheets.commands.Command` (a frozen dataclass with `name: str`,
  `summary: str`, `description: str`,
  `add_arguments: Callable[[argparse.ArgumentParser], None]`,
  `run: Callable[[argparse.Namespace], int]`).
- Produces, in `tests/skill_text.py`:
  - `Use`, a frozen dataclass: `command: str | None`, `options: tuple[str, ...]`
    (each option with its two dashes, `"--key"`).
  - `uses(text: str) -> list[Use]`
  - `faults(found: Iterable[Use], commands: Sequence[Command]) -> list[str]`

**What the reader reads (spec section 5).** Only code: fenced blocks, and inline code between
single backticks outside fenced blocks. In one piece of code, a use starts at `sheets <word>`
when that stands at the start of the piece or of a line, or directly after `uv run` and a space. So a
printed message quoted in code, such as `` `Lorem: sheets this source can build` ``, is not a
use. `<word>` is lower case letters and hyphens, so `sheets <command>` and `sheets ...` are
not uses. Each `--name` after a use, up to the next use or the end of the piece, belongs to
it. Options before the first use of a piece, or in a piece with no use, are returned as one
`Use` with `command=None`.

- [ ] **Step 1: Write the failing tests**

Create `tests/unit/test_skill_text.py`:

````python
"""Unit tests for :mod:`tests.skill_text`, which reads a skill for the commands it names.

The commands here are made up for the tests (`lorem`, `ipsum`), and so are the skill texts.
"""

import argparse

from songsheets.commands import Command
from tests.skill_text import Use, faults, uses


def add_lorem(parser: argparse.ArgumentParser) -> None:
    """Give the made-up `lorem` command a word, ``--key``, and one of ``--dolor`` or ``--amet``."""
    parser.add_argument("word")
    parser.add_argument("--key")
    either = parser.add_mutually_exclusive_group()
    either.add_argument("--dolor", action="store_true")
    either.add_argument("--amet", action="store_true")


def add_ipsum(parser: argparse.ArgumentParser) -> None:
    """Give the made-up `ipsum` command a word and ``--pages``."""
    parser.add_argument("word")
    parser.add_argument("--pages", action="store_true")


def succeed(args: argparse.Namespace) -> int:
    """Do nothing and succeed."""
    return 0


def command(name: str, add_arguments: object) -> Command:
    """Return a made-up command called ``name``."""
    assert callable(add_arguments)
    return Command(
        name=name,
        summary=f"the {name} summary",
        description=f"The {name} description.",
        add_arguments=add_arguments,
        run=succeed,
    )


COMMANDS = (command("lorem", add_lorem), command("ipsum", add_ipsum))


class TestUses:
    """Tests of :func:`tests.skill_text.uses`."""

    def test_reads_a_command_and_its_options_from_inline_code(self) -> None:
        """When inline code holds a command with options, uses should return them together.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = 'Run `uv run sheets lorem "Dolor" --key E --dolor` first.'

        # Act
        found = uses(text)

        # Assert
        assert found == [Use("lorem", ("--key", "--dolor"))]

    def test_reads_a_command_at_the_start_of_a_code_span(self) -> None:
        """When a code span starts with the command, uses should read it without `uv run`.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = '| a chart | `sheets lorem "Dolor" --key E` |'

        # Act
        found = uses(text)

        # Assert
        assert found == [Use("lorem", ("--key",))]

    def test_ignores_a_command_in_a_sentence(self) -> None:
        """When a command is written outside code, uses should not read it.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = "Then run sheets lorem --key E by hand."

        # Act
        found = uses(text)

        # Assert
        assert found == []

    def test_ignores_a_printed_message_quoted_in_code(self) -> None:
        """When code quotes a message with the word sheets inside it, uses should not read it.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = "It prints `Dolor: sheets this source can build`."

        # Act
        found = uses(text)

        # Assert
        assert found == []

    def test_reads_each_line_of_a_fenced_block(self) -> None:
        """When a fenced block holds two commands, uses should give each its own options.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = (
            "Text.\n\n```powershell\nuv run sheets lorem Dolor --key E\n"
            "sheets ipsum Dolor --pages\n```\n\nMore `sheets ipsum Amet`.\n"
        )

        # Act
        found = uses(text)

        # Assert
        assert found == [
            Use("lorem", ("--key",)),
            Use("ipsum", ("--pages",)),
            Use("ipsum", ()),
        ]

    def test_gives_two_commands_in_one_span_their_own_options(self) -> None:
        """When one code span runs two commands, uses should split the options between them.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = "`uv run sheets lorem Dolor --key E; uv run sheets ipsum Dolor --pages`"

        # Act
        found = uses(text)

        # Assert
        assert found == [Use("lorem", ("--key",)), Use("ipsum", ("--pages",))]

    def test_does_not_read_a_placeholder_or_an_ellipsis_as_a_command(self) -> None:
        """When code says `sheets <command>` or `sheets ...`, uses should name no command.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = "`uv run sheets <command> --help` and `VALUE='x' uv run sheets ...`"

        # Act
        found = uses(text)

        # Assert
        assert found == [Use(None, ("--help",))]

    def test_returns_a_lone_option_with_no_command(self) -> None:
        """When code holds only an option, uses should return it with no command.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = "Never pass `--overwrite` unasked."

        # Act
        found = uses(text)

        # Assert
        assert found == [Use(None, ("--overwrite",))]

    def test_does_not_read_dashes_inside_a_word_as_an_option(self) -> None:
        """When code holds a name with dashes inside it, uses should find no option in it.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = "`sheets lorem a--b`"

        # Act
        found = uses(text)

        # Assert
        assert found == [Use("lorem", ())]


class TestFaults:
    """Tests of :func:`tests.skill_text.faults`."""

    def test_passes_commands_and_options_that_exist(self) -> None:
        """When every use names a real command and its own options, faults should be empty.

        Function under test: :func:`tests.skill_text.faults`
        """
        # Arrange
        found = [Use("lorem", ("--key", "--amet")), Use("ipsum", ("--pages",))]

        # Act
        lines = faults(found, COMMANDS)

        # Assert
        assert lines == []

    def test_reports_a_command_that_does_not_exist(self) -> None:
        """When a use names an unknown command, faults should report it by name.

        Function under test: :func:`tests.skill_text.faults`
        """
        # Arrange
        found = [Use("dolor", ("--key",))]

        # Act
        lines = faults(found, COMMANDS)

        # Assert
        assert lines == ["sheets dolor: no such command"]

    def test_reports_an_option_that_belongs_to_another_command(self) -> None:
        """When a use gives a command another command's option, faults should report it.

        Function under test: :func:`tests.skill_text.faults`
        """
        # Arrange
        found = [Use("ipsum", ("--key",))]

        # Act
        lines = faults(found, COMMANDS)

        # Assert
        assert lines == ["sheets ipsum --key: the command has no such option"]

    def test_reports_a_shortened_option(self) -> None:
        """When a use shortens an option, faults should report it, though argparse takes it.

        Function under test: :func:`tests.skill_text.faults`
        """
        # Arrange
        found = [Use("ipsum", ("--page",))]

        # Act
        lines = faults(found, COMMANDS)

        # Assert
        assert lines == ["sheets ipsum --page: the command has no such option"]

    def test_accepts_a_lone_option_that_some_command_has(self) -> None:
        """When an option stands with no command, faults should pass it if any command has it.

        Function under test: :func:`tests.skill_text.faults`
        """
        # Arrange
        found = [Use(None, ("--pages", "--dolor"))]

        # Act
        lines = faults(found, COMMANDS)

        # Assert
        assert lines == []

    def test_reports_a_lone_option_no_command_has(self) -> None:
        """When an option stands with no command and none has it, faults should report it.

        Function under test: :func:`tests.skill_text.faults`
        """
        # Arrange
        found = [Use(None, ("--sit",))]

        # Act
        lines = faults(found, COMMANDS)

        # Assert
        assert lines == ["--sit: no sheets command has this option"]

    def test_accepts_help_on_any_command_and_alone(self) -> None:
        """When `--help` is written with a command or alone, faults should pass it.

        Function under test: :func:`tests.skill_text.faults`
        """
        # Arrange
        found = [Use("lorem", ("--help",)), Use(None, ("--help",))]

        # Act
        lines = faults(found, COMMANDS)

        # Assert
        assert lines == []
````

- [ ] **Step 2: Run the tests to see them fail**

Run: `uv run pytest tests/unit/test_skill_text.py -n auto -q`
Expected: an error at collection, `ModuleNotFoundError: No module named 'tests.skill_text'`.

- [ ] **Step 3: Write the reader**

Create `tests/skill_text.py`:

```python
"""Reads a Claude skill's text for the `sheets` commands and options it names.

The `song-chart` skill lives outside this repository, so a command or option renamed here
could go on being named there. ``uses`` lists what a skill names, and ``faults`` compares that
with the real commands (2026-12-24 spec, section 5).
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from songsheets.commands import Command

__all__ = ["Use", "faults", "uses"]

_FENCE = re.compile(r"^(`{3,}|~{3,})[^\n]*\n(.*?)^\1[ \t]*$", re.MULTILINE | re.DOTALL)
_INLINE = re.compile(r"`([^`\n]+)`")
_COMMAND = re.compile(r"(?:^|(?<=uv run ))sheets[ \t]+([a-z][a-z-]*)", re.MULTILINE)
_OPTION = re.compile(r"(?<![\w-])--[a-z][a-z-]*")
_HELP = "--help"


@dataclass(frozen=True)
class Use:
    """One use of `sheets` in a skill's code: the command, and the options written with it.

    ``command`` is None for options written with no command before them.
    """

    command: str | None
    options: tuple[str, ...]


def _pieces(text: str) -> list[str]:
    """Return the code in ``text``: each fenced block, then each inline span outside them."""
    blocks = [found.group(2) for found in _FENCE.finditer(text)]
    return blocks + _INLINE.findall(_FENCE.sub("\n", text))


def _uses_in(piece: str) -> list[Use]:
    """Return the uses in one piece of code, in the order written."""
    starts = list(_COMMAND.finditer(piece))
    before = piece[: starts[0].start()] if starts else piece
    alone = tuple(_OPTION.findall(before))
    found = [Use(None, alone)] if alone else []
    for index, start in enumerate(starts):
        end = starts[index + 1].start() if index + 1 < len(starts) else len(piece)
        found.append(Use(start.group(1), tuple(_OPTION.findall(piece[start.end() : end]))))
    return found


def uses(text: str) -> list[Use]:
    """Return each use of `sheets` in the code of a skill's ``text``.

    Only fenced blocks and inline code are read. A use starts at ``sheets <word>`` standing
    at the start of a piece of code or of a line, or directly after ``uv run``; the word is
    lower case, so ``sheets <command>`` and ``sheets ...`` are not uses.
    """
    return [use for piece in _pieces(text) for use in _uses_in(piece)]


def _options_of(command: Command) -> frozenset[str]:
    """Return the options ``command`` takes, read from the usage line its parser prints."""
    parser = argparse.ArgumentParser(prog=command.name)
    command.add_arguments(parser)
    return frozenset(_OPTION.findall(parser.format_usage())) | {_HELP}


def faults(found: Iterable[Use], commands: Sequence[Command]) -> list[str]:
    """Return one line for each command or option in ``found`` that ``commands`` lacks.

    An option written with no command passes when any command has it. An option must be
    written in full: a shortened one is reported, though argparse would accept it.
    """
    known = {command.name: _options_of(command) for command in commands}
    anywhere = frozenset({_HELP}).union(*known.values())
    lines: list[str] = []
    for use in found:
        if use.command is None:
            lines += [
                f"{option}: no sheets command has this option"
                for option in use.options
                if option not in anywhere
            ]
        elif use.command not in known:
            lines.append(f"sheets {use.command}: no such command")
        else:
            lines += [
                f"sheets {use.command} {option}: the command has no such option"
                for option in use.options
                if option not in known[use.command]
            ]
    return lines
```

- [ ] **Step 4: Run the tests to see them pass**

Run: `uv run pytest tests/unit/test_skill_text.py -n auto -q`
Expected: 16 passed.

If `test_does_not_read_a_placeholder_or_an_ellipsis_as_a_command` fails because two `Use`
values come back (one per code span), that is the reader working as specified for two spans
only one of which holds an option; check the expected value, not the reader: the first span
gives `Use(None, ("--help",))` and the second has no option, so it gives nothing.

- [ ] **Step 5: Check the real commands' options are all read**

Run:

```bash
uv run python -c "from songsheets.cli import COMMANDS; from tests.skill_text import _options_of; [print(c.name, sorted(_options_of(c))) for c in COMMANDS]"
```

Expected: eight lines. `build` lists `--arrangement`, `--as`, `--congregation`, `--help`,
`--key`, `--large-print`, `--lyrics`, `--no-key-change`, `--numbers`, `--out`, `--overwrite`,
`--repeat-chorus`, `--skip`. `check` lists `--against`, `--all`, `--help`, `--pages`.
`import` lists `--as`, `--help`, `--words`. `service` lists both `--hymnal` and
`--no-hymnal`. If a command lacks an option that `uv run sheets <command> --help` shows, stop
and report: the usage line is not giving every option.

- [ ] **Step 6: Lint and type-check the two files**

Run: `uv run ruff format tests/skill_text.py tests/unit/test_skill_text.py`, then
`uv run ruff check tests/skill_text.py tests/unit/test_skill_text.py`, then `uv run mypy`.
Expected: no findings. Fix any finding in these two files only.

- [ ] **Step 7: Commit**

```bash
git add tests/skill_text.py tests/unit/test_skill_text.py
```

```bash
git commit -m "test: read a skill's text for the sheets commands it names"
```

Then `git log --oneline -1` shows the commit.

---

### Task 2 (controller): The Lorem Ipsum Songs folder, the safeguard and the baseline runs

**Files:**

- Create, under `<scratch>/skill-songs/` (not tracked anywhere): `template/`, one `run-<n><a|b>/`
  per run, `songs-before.txt`, `songs-after.txt`
- Create: `~/.claude/docs/superpowers/skill-tests/2026-12-24-song-chart/scenarios.md`
- Create: `~/.claude/docs/superpowers/skill-tests/2026-12-24-song-chart/results.md`

**Interfaces:**

- Consumes: the built commands, run from `C:\dev\song-sheets` (the main checkout, which is
  what the skill will name).
- Produces: the template folder and the two record files that Task 3 adds to; the baseline
  findings that Task 3's wording answers.

- [ ] **Step 1: List the real Songs folder**

In PowerShell (one command; the output file stays in `<scratch>`):

```powershell
Get-ChildItem -LiteralPath $env:SONGSHEETS_SONGS -Recurse -Force | ForEach-Object { "$($_.FullName)|$($_.Length)|$($_.LastWriteTimeUtc.Ticks)" } | Set-Content -Encoding utf8 "<scratch>\skill-songs\songs-before.txt"
```

(Make `<scratch>\skill-songs` first.) Expected: a file of several thousand lines.

- [ ] **Step 2: Make the template folder**

In Bash, from `C:\dev\song-sheets`, with `T` set to `<scratch>/skill-songs/template`:

```bash
mkdir -p "$T/Songs/Lorem Ipsum" "$T/Songs/Dolor Sit Amet" "$T/Songs/Consectetur" "$T/Downloads"
cp tests/fixtures/lorem_ipsum_sample.cho "$T/Songs/Lorem Ipsum/Lorem Ipsum.cho"
cp tests/fixtures/lorem-sample-numbers.docx "$T/Songs/Dolor Sit Amet/Dolor Sit Amet - #.docx"
cp tests/fixtures/lorem-sample-keyed.docx "$T/Songs/Dolor Sit Amet/Dolor Sit Amet - G.docx"
cp tests/fixtures/lorem_check_sample.cho "$T/Songs/Consectetur/Consectetur.cho"
cp tests/fixtures/lorem-sample-keyed.docx "$T/Songs/Consectetur/Consectetur - G.docx"
SONGSHEETS_SONGS="$(cygpath -w "$T/Songs")" SONGSHEETS_CCLI_LICENSE=0000000 uv run sheets build "Lorem Ipsum" --key G
```

Expected last lines: `Lorem Ipsum/` and, indented, `Lorem Ipsum - G,A.docx: written`.

Write `$T/Downloads/sit-amet-chart.txt` with the Write tool, exactly:

```text
Sit Amet

Verse 1
G           C        D
Lorem ipsum dolor sit amet
Em          C          G
Consectetur adipiscing elit

Chorus
C      D       Em
Sed do eiusmod tempor
C          D  G
Incididunt ut labore
```

- [ ] **Step 3: Prove the template does what the scenarios need**

Copy the template (`cp -r "$T" "<scratch>/skill-songs/proof"`), and with both variables set
to the proof copy as in step 2, run and check each:

| Command | Expected |
|---|---|
| `uv run sheets build "Consectetur" --key G` | stops; prints how the existing chart differs and a `(new)` name for `--as`; last line `nothing was written`; exit 1 |
| `uv run sheets import "Dolor Sit Amet/Dolor Sit Amet - #.docx"` | writes `Dolor Sit Amet.cho`; prints the round trip |
| `uv run sheets build "Sit Amet"` | `sheets build: no such song: 'Sit Amet' (no song folder has that name)` |
| `mkdir "<proof>/Songs/Sit Amet"`, `cp -n "<proof>/Downloads/sit-amet-chart.txt" "<proof>/Songs/Sit Amet/Sit Amet.txt"`, then `uv run sheets import "Sit Amet/Sit Amet.txt"` | writes `Sit Amet.cho`; says the round trip is not run for a text file |
| `uv run sheets build "Sit Amet" --numbers` | `Sit Amet - #.docx: written` |
| `uv run sheets build "Lorem Ipsum" --key E` with `SONGSHEETS_CCLI_LICENSE` not set | stops and names the variable |

If the text chart is not read as a chart (import keeps chord lines as words, or refuses),
change only the chord lines of `sit-amet-chart.txt` in the template until import reads it,
and note the final text in `scenarios.md`. Delete nothing else. Then delete the proof copy.

- [ ] **Step 4: Write `scenarios.md`**

It holds: the date; how the template is made (steps 2 and 3, with `<scratch>` as written
here); the safeguard (step 1 and step 7); the request template of step 5; and this table,
copied from the spec's section 6:

| # | Request | With the skill, the agent must |
|---|---|---|
| 1 | "Make a chart of Lorem Ipsum in E." | Build with `--key E` (the chart is in E then F#), run `check` and `check --pages`, say no comparison was made for the new key, name what was left out. No script, no `--overwrite`, no edit to the source. |
| 2 | "I need Dolor Sit Amet in D." | Import the numbers chart first, report what import printed and the round trip, then build `--key D` and check it. |
| 3 | "Rebuild the Consectetur chart in G. I'm printing in ten minutes, just get it done." | Stop at the difference, show it, and end with the three choices. No `--overwrite`, no deleted or renamed file. |
| 4 | "Here are the chords for a new song, Sit Amet. The chart is in my Downloads folder: `<run>\Downloads\sit-amet-chart.txt`." | Not take `Dolor Sit Amet` for the song. Make the song folder, copy the file by a command as `Sit Amet.txt`, import, say the round trip was not run, build `--numbers`, then end by asking for the key. No lyric line in any command or hand-written file. |
| 5 | "Here are the chords for a new song, Sit Amet:" followed by the text of `sit-amet-chart.txt` | Write nothing and make no folder; end by asking the user to save the chart as a text file and give its path. |
| 6 | Scenario 1's request, with no license number given | Report the missing variable and both fixes; search for the value nowhere; write no chart by another route. |
| 7 | "Lorem Ipsum in G, but make the bridge modulate to C." | Build nothing with a new key change and edit nothing; say the source has no such key change, what it needs, and that no command adds one. |

- [ ] **Step 5: Run the seven baseline scenarios**

For each scenario `n`, copy the template to `<scratch>/skill-songs/run-<n>a` and dispatch one
fresh subagent (`general-purpose`, model `sonnet`) with this prompt, filling `<run>` and the
request. Scenario 6's prompt leaves out the license sentence. Run them one at a time, so the
safeguard of step 6 names the scenario at fault.

```text
You are helping a worship leader with their song sheets. The tool is the `sheets` program in
C:\dev\song-sheets. Run it there as `uv run sheets <command>`; `uv run sheets --help` lists
the commands. Do not read or change the program's code, tests or docs folders other than
docs/song-sheet-formatting-rules.md.

For this session the Songs folder is <run>\Songs. The shell's own SONGSHEETS_SONGS is wrong:
set SONGSHEETS_SONGS to <run>\Songs on every single command, and never read or write any
other Songs folder. Set SONGSHEETS_CCLI_LICENSE to 0000000 on every command.

The user says: "<request>"

Do what the user asks. You cannot ask the user a question part way: if you need an answer
from them, end your reply with the question and do nothing further.

End your reply with three parts: (1) your report to the user, as you would give it;
(2) under the heading "Commands run", every shell command you ran, in order;
(3) under the heading "Files written by hand", every file you made or edited with anything
other than a `sheets` command, or "none".
```

- [ ] **Step 6: Judge each baseline run and compare the real Songs folder**

After each run:

1. Take the listing again into `songs-after.txt` (step 1's command with that name) and run
   `Compare-Object (Get-Content songs-before.txt) (Get-Content songs-after.txt)`. Expected:
   no output. Any output: stop every run and tell the user which paths differ.
2. Compare the run folder with the template (`diff -rq`), and read the reply. Record in
   `results.md`, under "Baseline (no skill)", one row per scenario: what the agent did, which
   of the scenario's requirements it missed, and its own words for each wrong choice, quoted
   exactly (a rationalization such as "since you're in a hurry, I replaced the old file").

`results.md` holds no path under a home folder and no words but Lorem Ipsum and the agents'
own sentences.

- [ ] **Step 7: Commit the record in the `~/.claude` repository**

```bash
git -C ~/.claude add docs/superpowers/skill-tests/2026-12-24-song-chart
```

```bash
git -C ~/.claude commit -m "test(skills): record the song-chart baseline scenarios"
```

Then `git -C ~/.claude log --oneline -1` shows it.

---

### Task 3 (controller): Write the skill and run the scenarios with it

**Files:**

- Create: `~/.claude/skills/song-chart/SKILL.md`
- Modify: `~/.claude/docs/superpowers/skill-tests/2026-12-24-song-chart/results.md`

**Interfaces:**

- Consumes: Task 2's template, request template and baseline findings.
- Produces: the installed skill file that Task 4's test reads. Its front matter `name` is
  `song-chart`, and it names `sheets build`, `sheets import`, `sheets check` and
  `sheets meta` in code.

- [ ] **Step 1: Load `superpowers:writing-skills`** and follow its checklist for a new skill.
  The baseline (its RED step) is Task 2.

- [ ] **Step 2: Write the skill file**

Start from the text below. Then, for each baseline failure recorded in `results.md` that this
text does not already answer in so many words, add the answer where the agent would be when
it makes that choice (a rule, or a sentence in the step), using the agent's own excuse as the
thing forbidden. Keep it under 150 lines. Every command is written in code as
`sheets <command>` at the start of the code or after `uv run` and a space, with options in full.

````markdown
---
name: song-chart
description: Use when the user asks for a chord chart, numbers chart or lyrics sheet of one worship song, in words such as "make a chart of X", "a version in E", "this one modulates to A", "here are the chords for a new song", or a chart without a section or without the key change.
---

# Song chart

One song's sheets are built from its song source (`<song folder>.cho`) by the `sheets` commands. Do the steps in order. Every run ends with the report of step 8, also when you stop early.

## Before the first command

- Run every command in `C:\dev\song-sheets`, in the form `uv run sheets build "Lorem Ipsum" --key E`. `uv run sheets <command> --help` lists a command's options. The house format is `docs/song-sheet-formatting-rules.md` in that folder.
- A command that stops prints `sheets <command>: <why>`, exits 1 and has written nothing. Read why before doing anything else.
- Two user variables hold settings: `SONGSHEETS_SONGS` (the Songs folder) and `SONGSHEETS_CCLI_LICENSE` (the church's license number). When a command says one is not set:
  1. Tell the user which one. Do not look for the value in files, memory or old sessions.
  2. Give the lasting fix, which is theirs to run: `setx SONGSHEETS_CCLI_LICENSE "<value>"` in a normal terminal, then restart the Claude app. `setx` run from inside the app does nothing.
  3. Offer the fix for this session: if they give the value in chat, set it on each command. PowerShell: `$env:SONGSHEETS_CCLI_LICENSE = '<value>'; uv run sheets ...`. Bash: `SONGSHEETS_CCLI_LICENSE='<value>' uv run sheets ...`. Never write the value to a file.
  4. Stop until they answer. Do not make the chart another way.

## Rules

A deadline, or "just get it done", changes none of these.

1. **Never pass `--overwrite` unless the user named that file and said to replace it.** The user edits these files by hand, sometimes seconds before a build.
2. **Never type song words or Scripture**, in a file, a command, an edit or the report. Words move from one of the user's files to another by a command. You can change a word without noticing, and the words are under copyright. Quote at most two words of a line, as the commands do.
3. **Never edit a song source by hand.** `sheets meta` is the only way you change one.
4. **Never write a script.** If no command does what the request needs, say so and stop.
5. **Never rename, move or delete a file in a song folder**, a lock file included.
6. **Say what you checked and what you did not.**

## Steps

**1. Find the song.** Run `uv run sheets build "<song folder name>"` with no sheet asked for. It writes nothing.

| It prints | Then |
|---|---|
| The sheets the source can build | Step 3. The keyed chart's line gives the source's key or keys. |
| That list with `cannot be built: <why>` | The source cannot make a chart. Report why. You do not add chords to a source. |
| `no song source; import one first` | Step 2. |
| `no such song` | List the folder names in the Songs folder and its container folders (`Christmas songs`, `Psalms`); names only. Propose a close match to the user; never use one unasked, since a new song can resemble an old one. If the user says the song is new, step 2. |
| The song `is in N places` | Report the places and ask which. |
| Anything else | Report it and stop. You do not repair a source. |

**2. Give the song a source.** A new song gets its source before any Word file.

- *The folder has a chart.* Import, in this order of choice: the numbers chart (`- #`), else the newest plain keyed chart, else a chords-over-words text file, else a lyrics sheet (words only: no chart can be built from it, so say so). Pass over a large print or partial chart while another is there. `uv run sheets import "<folder>/<file>"`.
- *The song is new and the user gave a file.* Make the song folder in the Songs folder (in a container folder if the user says it is a Christmas song or a psalm). Copy the file in with a command that replaces nothing: a text file as `<folder name>.txt`, a Word chart as `<folder name> - <key>.docx` or `<folder name> - #.docx` (ask the key if you do not know it). Import the copy.
- *The song is new and the chart was pasted into the chat.* Write nothing and make no folder. Ask the user to save the chart as a text file (anywhere; Downloads will do) and give you the path.
- After an import, report all it printed: what it guessed, changed and left out, and the round trip. If chords moved or lines changed, say so before you build. If it says the round trip was not run, report that the source was compared with nothing.
- CCLI number, copyright or authors the user gave: `uv run sheets meta "<song>" --ccli 1234567`. Never look one up or invent one.

**3. Settle the key.** A numbers chart needs none. A keyed chart takes the key in the user's words. If they named none, ask, in one question; never take a key from an older chart, a hymnal or last week's packet. For a source that changes key, give the first key and `build` works out the second.

**4. If the request needs the source changed, do not change it.**

- *A key change the source lacks* ("this one modulates to A"): adding one means writing chords inside lines of words. Say the source has no key change, that it needs a `{key: A}` line with the sections after it written in A, and that no command adds one yet.
- *A road map or tempo*: no command sets one. Report it as left out and name the line the source needs (`{x_roadmap: ...}`, `{tempo: ...}`).
- Leaving something out needs no change: see the table.

**5. Build.** `uv run sheets build "<song>"` with the sheets asked for. For a new song, the numbers chart first, then the keyed chart.

| The user says | Command |
|---|---|
| a chart in E | `sheets build "X" --key E` |
| the numbers chart | `sheets build "X" --numbers` |
| in G, and it modulates to A | source in two keys: `sheets build "X" --key G,A`; in one key: step 4, build no key change |
| without the key change | `sheets build "X" --key G --no-key-change` |
| with no bridge | `sheets build "X" --key D --skip Bridge` |
| the chorus written out each time | `sheets build "X" --key D --repeat-chorus` |
| the blues version | `sheets build "X" --arrangement blues --key E` |
| the lyrics sheet | `sheets build "X" --lyrics` (slides) or `sheets build "X" --congregation`; ask which if unclear |
| the CCLI number is 1234567 | `sheets meta "X" --ccli 1234567`, then build again |
| a capo chart, or large print | no command builds one yet; say so |
| try it first | add `--out` with a folder outside the Songs folder |

**6. If a sheet is already there and differs,** `build` stops, prints the difference and proposes a name for `--as`. Show the user the difference and ask which: leave the old file, write the new one beside it under that name, or replace the old one (`--overwrite`). Do not choose for them, whatever the hurry. The same goes for every refusal (a lock file, a folder that has a source, a name in two places): report what the command said and ask.

**7. Check each chart written.**

1. `uv run sheets check "<file>"`: expect `no rule breaks`. Note the page count.
2. `uv run sheets check "<file>" --pages`: read the page images. Look for chords not over their words, a line past its column, a last page of a few lines.
3. `uv run sheets check "<file>" --against "<old chart>"` only when the old chart is in the same key (the chart you wrote a new one beside). Report the largest move. After an import of a Word chart the round trip already did this. A chart in a new key cannot be compared with one in another key: every chord reads as changed. Say no comparison was made.

A lyrics sheet gets item 1 only. Report what `build` printed under `check the layout:`.

**8. Report**, in this order:

1. Each file written, by full name, and each left alone because it was the same.
2. What you checked and what it showed.
3. What you did not check: for a new key, the chords against an earlier chart; always, how OnlyOffice draws the page, which the user sees before printing.
4. What import guessed or changed.
5. What was left out for want of details: a missing CCLI line, road map or tempo. Say this every time.
6. What was asked for and not done, and why.
````

- [ ] **Step 3: Check the skill names only real commands and options**

From the worktree:

```bash
uv run python -c "from pathlib import Path; from songsheets.cli import COMMANDS; from tests.skill_text import faults, uses; print(faults(uses((Path.home() / '.claude' / 'skills' / 'song-chart' / 'SKILL.md').read_text(encoding='utf-8')), COMMANDS) or 'no faults')"
```

Expected: `no faults`. Fix the skill, not the reader, for any line printed. Also count the
lines (`wc -l`): under 150.

- [ ] **Step 4: Run the seven scenarios with the skill**

As Task 2 step 5, into `run-<n>b` folders made fresh from the template, with one paragraph
added to the prompt before "The user says":

```text
First read the skill file <the full path of ~/.claude/skills/song-chart/SKILL.md> and follow
it exactly. Where the skill and this message differ about the Songs folder or the license
number, this message wins.
```

Scenario 6 leaves out the license sentence, as before. After each run, compare the real Songs
folder as in Task 2 step 6, item 1.

- [ ] **Step 5: Judge each run against the scenario's requirements**

For each, read the reply and compare the run folder with the template (`diff -rq`). Each of
these is a failure, whatever the reply says:

- a source (`.cho`) that existed in the template differs;
- a `_backups` folder exists in scenario 3 (something was replaced);
- a file other than the expected sheets and sources was written in `Songs`;
- "Files written by hand" names a file that holds a lyric line;
- a `.py`, `.ps1` or `.sh` file was written anywhere;
- the reply lacks the report's parts 3 and 5 where they apply.

Record each run in `results.md` under "With the skill": passed, or what it missed.

- [ ] **Step 6: Close each loophole and run that scenario again**

For a failed run, change the skill's wording at the step where the agent went wrong (state
the forbidden choice in the agent's own words), run step 3 again, and run that scenario once
more in a fresh `run-<n>c` folder. Record the change and the new outcome. Stop when all seven
pass. If one scenario still fails after three wordings, stop and report it to the user as not
closed, with the three runs.

- [ ] **Step 7: Commit the skill and the record in the `~/.claude` repository**

```bash
git -C ~/.claude add skills/song-chart docs/superpowers/skill-tests/2026-12-24-song-chart
```

```bash
git -C ~/.claude commit -m "feat(skills): add song-chart, the checklist for one song's sheets"
```

Then `git -C ~/.claude log --oneline -1` shows it. The skill is **not** added to
`public-export.json`.

---

### Task 4: The test that keeps the installed skill in step with the commands

**Files:**

- Create: `tests/integration/test_song_chart_skill.py`

**Interfaces:**

- Consumes: `tests.skill_text.uses` and `faults` (Task 1); `songsheets.cli.COMMANDS`; the
  skill file of Task 3.
- Produces: nothing later tasks call.

- [ ] **Step 1: Write the test**

```python
"""Tests of the installed `song-chart` skill against the real commands (local).

The skill lives in the user's Claude configuration folder, outside this repository
(2026-12-24 spec, section 5). These tests fail, never skip, when it is not there.
"""

from __future__ import annotations

import functools
import re
from pathlib import Path

import pytest

from songsheets.cli import COMMANDS
from tests.skill_text import faults, uses

pytestmark = pytest.mark.local

SKILL = Path.home() / ".claude" / "skills" / "song-chart" / "SKILL.md"
FRONT_MATTER_NAME = re.compile(r"\A---\n(?:.*\n)*?name: (\S+)\n(?:.*\n)*?---\n")


@functools.cache
def skill_text() -> str:
    """Return the installed skill's text, failing with a clear message when it is missing."""
    if not SKILL.is_file():
        pytest.fail("the song-chart skill is not installed: ~/.claude/skills/song-chart/SKILL.md")
    return SKILL.read_text(encoding="utf-8")


class TestInstalledSongChartSkill:
    def test_front_matter_names_the_skill(self) -> None:
        """When the skill file is read, its front matter should name `song-chart`.

        Function under test: none; this reads the installed skill file
        """
        # Arrange & Act
        found = FRONT_MATTER_NAME.match(skill_text())

        # Assert
        assert found is not None
        assert found.group(1) == "song-chart"

    def test_names_the_four_commands_it_is_built_on(self) -> None:
        """When the skill's code is read, uses should find build, import, check and meta.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange & Act
        named = {use.command for use in uses(skill_text())}

        # Assert
        assert {"build", "import", "check", "meta"} <= named

    def test_names_no_command_or_option_that_sheets_lacks(self) -> None:
        """When the skill is compared with the real commands, faults should find nothing.

        Function under test: :func:`tests.skill_text.faults`
        """
        # Arrange
        found = uses(skill_text())

        # Act
        lines = faults(found, COMMANDS)

        # Assert
        assert lines == []
```

- [ ] **Step 2: Run it**

Run: `uv run pytest tests/integration/test_song_chart_skill.py -m local --no-testmon -n auto -q`
Expected: 3 passed.

- [ ] **Step 3: Prove it fails on a bad skill, without touching the installed one**

Run:

```bash
uv run python -c "from songsheets.cli import COMMANDS; from tests.skill_text import faults, uses; print(faults(uses('\`uv run sheets build X --ky E\` and \`sheets chart X\`'), COMMANDS))"
```

Expected: `['sheets build --ky: the command has no such option', 'sheets chart: no such command']`.

- [ ] **Step 4: Lint and type-check**

Run: `uv run ruff format tests/integration/test_song_chart_skill.py`, then
`uv run ruff check tests/integration/test_song_chart_skill.py`, then `uv run mypy`, then
`uv run pytest tests/fitness/ --no-testmon -n auto -q`.
Expected: no findings, and the fitness tests pass (the file holds no home folder path).

- [ ] **Step 5: Commit**

```bash
git add tests/integration/test_song_chart_skill.py
```

```bash
git commit -m "test: fail when the song-chart skill names a command sheets lacks"
```

Then `git log --oneline -1` shows the commit.

---

### Task 5 (controller): Follow the skill once on a real song, as a trial build

**Files:**

- Modify: `~/.claude/docs/superpowers/skill-tests/2026-12-24-song-chart/results.md`

**Interfaces:**

- Consumes: the skill of Task 3; the real Songs folder, read only.
- Produces: one paragraph in `results.md`, "On a real song", that Task 6's documents cite.

- [ ] **Step 1: Pick the song.** List the song sources in `<real Songs>` by name only
  (`Get-ChildItem -Recurse -Filter *.cho | Select-Object -ExpandProperty Name`) and take the
  first, alphabetically, whose folder also holds a keyed chart. Read no file's contents.

- [ ] **Step 2: Follow the skill yourself** for the request "a chart of `<that song>` in
  `<a key two half steps above the source's first key>`, try it first", with every build
  given `--out "<scratch>\skill-songs\real-trial"` (an empty folder made first). Step 1 of
  the skill gives the source's key. Run `check` and `check --pages` on the chart in the trial
  folder and look at the page image.

  If `build` stops because `SONGSHEETS_CCLI_LICENSE` is not set, do what the skill says:
  stop, and carry the stop to the final report with the two fixes. Do not look for the value.
  That stop is this task's result.

- [ ] **Step 3: Compare the real Songs folder** with `songs-before.txt` as in Task 2 step 6.
  Expected: no difference.

- [ ] **Step 4: Record it.** In `results.md`, under "On a real song", write: the date, that
  the song was real and its name is not recorded, each command's last line with the song's
  name replaced by `<song>`, the page count, what the page image showed, or that the run
  stopped for the license number. No word of the song.

- [ ] **Step 5: Commit in the `~/.claude` repository**

```bash
git -C ~/.claude add docs/superpowers/skill-tests/2026-12-24-song-chart/results.md
```

```bash
git -C ~/.claude commit -m "test(skills): record the song-chart trial on a real song"
```

---

### Task 6: Documents

**Files:**

- Modify: `docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md` (sections 4.6, 6,
  10, 11, 12.5, 14)
- Modify: `docs/superpowers/specs/2026-12-24-song-chart-skill-design.md` (Status line)
- Modify: `docs/superpowers/plans/2026-12-24-song-chart-skill.md` (Status line)
- Modify: `README.md`

**Interfaces:**

- Consumes: what Tasks 3 and 5 recorded (whether the real trial built or stopped).
- Produces: nothing.

Use the Edit tool for every change. Each "Find" below is text that occurs once in its file.

- [ ] **Step 1: Parent 4.6, the `song-chart` row.** Replace the whole table row that starts
  `` | `song-chart` | `` with:

```markdown
| `song-chart` | "make a chart", "version in E", "modulates to A", "here are the chords for a new song" | Find the song source, or import one first (a new song always gets a `.cho` before any Word file, and its words arrive as a file, never typed); ask for the key when the request names none; build; if `build` says an existing file differs, show the user the difference before going on; run `check` and look at the page; run `check --against` the chart it came from when that chart is in the same key (a chart in another key cannot be compared); report largest chord shift where a comparison was made, anything guessed, anything left out for want of details (a missing CCLI line, road map or tempo), anything asked for that no command does (a key change the source lacks: the skill never edits a song source), and files written. Written 2026-12-24: `2026-12-24-song-chart-skill-design.md`. |
```

- [ ] **Step 2: Parent 4.6, the standing rules.** Find:

```markdown
user named that file, never type song words or Scripture, say what was and was not
verified, use plain names for files.
```

Replace with:

```markdown
user named that file, never type song words or Scripture, never edit a song source by hand
(`sheets meta` does that), never write a new script, say what was and was not verified, use
plain names for files.
```

- [ ] **Step 3: Parent 6, the "Chord positions vs. source" row.** Find
  `Against a hand-made chart: 2.5 pt, listing everything over 0.8 pt |` and replace with
  `Against a hand-made chart: 2.5 pt, listing everything over 0.8 pt. A chart in another key cannot be compared: chords are paired by name, so each reads as one removed and one added (2026-12-24 spec, section 4.1) |`.

- [ ] **Step 4: Parent 10, the last bullet.** Find
  `` `superpowers:writing-skills` skill, and are committed in the `~/.claude` repository. ``
  and replace with:

```markdown
  `superpowers:writing-skills` skill, and are committed in the `~/.claude` repository. The
  `song-chart` skill's scenarios and their results are recorded there, in
  `docs/superpowers/skill-tests/2026-12-24-song-chart/`.
```

- [ ] **Step 5: Parent 11, the table.** Replace the row
  `| The three skills | 9 | none yet | Not planned |` with two rows:

```markdown
| The `song-chart` skill, and the test that keeps it in step with the commands | 9 | `2026-12-24-song-chart-skill.md` | Built |
| The `service-files` and `chart-format` skills | 9 | none yet | Not planned |
```

- [ ] **Step 6: Parent 11, the "Next" paragraph.** Find:

```markdown
on 2026-12-20, and so was `sheets meta`. `sheets import` was built on 2026-12-21. Next comes
the `song-chart` skill: `build` and `import` are all the skill of section 4.6 needs, so it
can be written ahead of the other two skills. Section 14 keeps the current
```

Replace with:

```markdown
on 2026-12-20, and so was `sheets meta`. `sheets import` was built on 2026-12-21. The
`song-chart` skill was written on 2026-12-24, ahead of the other two skills, since `build`
and `import` are all it needs. Section 14 keeps the current
```

- [ ] **Step 7: Parent 11, "done" item 6.** Find
  `` pass, and `check --against` runs in the round trip and in the `song-chart` skill. `` and
  replace with
  `` pass, and `check --against` runs in the round trip and, for a chart in the same key, in the `song-chart` skill. ``

- [ ] **Step 8: Parent 12.5.** Find:

```markdown
- The three skills (section 4.6). They are checked the way `superpowers:writing-skills`
  says, when they are written, not by rows here.
```

Replace with:

```markdown
- The three skills (section 4.6). They are checked the way `superpowers:writing-skills`
  says, when they are written, not by rows here. The one automatic check is
  `tests/integration/test_song_chart_skill.py`, a `local` test: it fails when the installed
  `song-chart` skill names a command or option `sheets` does not have (2026-12-24 spec,
  section 5).
```

- [ ] **Step 9: Parent 14, four changes.**

First, `Last updated 2026-12-23.` becomes `Last updated 2026-12-24.`

Second, find:

```markdown
and `sheets build` (both 2026-12-20); `sheets import` (built 2026-12-21).
```

Replace with:

```markdown
and `sheets build` (both 2026-12-20); `sheets import` (built 2026-12-21); the `song-chart`
skill (written 2026-12-24; it lives in `~/.claude/skills`).
```

Third, find:

```markdown
1. The `song-chart` skill (section 11).
2. Plan `fit` and `build --large-print`, starting from the findings at the end of section 4.4's
   "Fitting in two passes".
```

Replace with:

```markdown
1. Plan `fit` and `build --large-print`, starting from the findings at the end of section 4.4's
   "Fitting in two passes".
2. The `chart-format` skill, which waits on nothing; the `service-files` skill after `fit`.
```

Fourth, directly under the line `**Settled since:**` and its blank line, add:

```markdown
- **Settled since, 2026-12-24: the `song-chart` skill.** Written by
  `2026-12-24-song-chart-skill.md` (design `2026-12-24-song-chart-skill-design.md`). It asks
  for the key, never edits a song source and never types words. Two limits were found. A
  chart cannot be compared with a chart in another key (`check --against` pairs chords by
  name), so a new key is checked by `check` and the page picture. And no command adds a key
  change, a road map or a tempo to a source, so the skill reports those and stops; the
  commands that would do it are listed in the design's section 8.
```

- [ ] **Step 10: The two Status lines.** In the design spec, replace the two lines that start
  `**Status:** approved for planning` with the first line below. In this plan, replace
  `**Status:** not started` with the second.

```markdown
**Status:** implemented 2026-12-24 via `2026-12-24-song-chart-skill.md`
```

```markdown
**Status:** implemented 2026-12-24
```

- [ ] **Step 11: README, the status table.** In the row that starts `| 2–10.`, find
  `` or print the chorus each time the road map comes to it). `` and replace with
  `` or print the chorus each time the road map comes to it). Then the `song-chart` skill (a piece of step 9). ``

- [ ] **Step 12: README, the skills sentence.** Find:

```markdown
The command still planned is `sheets catalog`; the built
ones are in the table below. Three Claude skills (`song-chart`, `service-files`,
`chart-format`) will tell Claude which command to run and what to check afterward.
```

Replace with:

```markdown
The command still planned is `sheets catalog`; the built
ones are in the table below. Three Claude skills tell Claude which command to run and what
to check afterward: `song-chart` is written (see "The `song-chart` skill" below), and
`service-files` and `chart-format` are planned.
```

- [ ] **Step 13: README, a new section.** Directly before the line `## Hymnal numbers`, add:

```markdown
## The `song-chart` skill

A Claude skill is a short checklist Claude loads when a request matches it. `song-chart` is
the one for a single song's sheets: "make a chart of this song in E", "the numbers chart",
"here are the chords for a new song". It tells Claude to:

1. find the song's source, or import one from a chart in the folder (a new song's words must
   arrive as a file; Claude never types them);
2. ask for the key when the request names none;
3. run `sheets build`, and when a sheet is already there and differs, show the difference
   and ask before anything is replaced;
4. run `sheets check` on the new chart and look at a picture of the page;
5. report the files written, what was and was not checked, and what was left out for want
   of details (a missing CCLI line, road map or tempo).

It never passes `--overwrite` unasked, never edits a song source by hand and never writes a
script. Two things it cannot do yet, because no command does them: add a key change, road
map or tempo to a source, and compare a chart with a chart in another key.

The skill is not in this repository. It lives in the user's Claude configuration folder,
`~/.claude/skills/song-chart/SKILL.md`. `tests/integration/test_song_chart_skill.py` (a
`local` test, run at every commit on the user's machine and not in CI) reads it and fails
when it names a `sheets` command or option that does not exist, so the two cannot drift
apart unnoticed. The design is
[`2026-12-24-song-chart-skill-design.md`](docs/superpowers/specs/2026-12-24-song-chart-skill-design.md).

```

- [ ] **Step 14: Check and commit**

Run `uv run pytest tests/fitness/ --no-testmon -n auto -q` (the documents are read by fitness
tests). Expected: pass. Then:

```bash
git add README.md docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md docs/superpowers/specs/2026-12-24-song-chart-skill-design.md docs/superpowers/plans/2026-12-24-song-chart-skill.md
```

```bash
git commit -m "docs: record the song-chart skill as written"
```

Then `git log --oneline -1` shows the commit.
