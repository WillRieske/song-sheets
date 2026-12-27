"""Reads a Claude skill's text for the `sheets` commands and options it names.

A skill lives outside this repository, so a command or option renamed here
could go on being named there. ``uses`` lists what a skill names, and ``faults`` compares that
with the real commands (2026-12-24 spec, section 5).
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest

from songsheets.commands import Command

__all__ = ["Use", "faults", "front_matter_name", "installed_skill", "options_of", "uses"]

# A block may open after list or quote markers. It ends at a fence of the opener's character
# and at least its length, or at the end of the text when it is never closed.
_FENCE = re.compile(
    r"^(?:[ \t]*(?:[-*+>]|\d+[.)]))*[ \t]*((`|~)\2{2,})[^`\n]*\n(.*?)(?:^[ \t>]*\1\2*[ \t]*$|\Z)",
    re.MULTILINE | re.DOTALL,
)
# A span opens and closes with the same number of backticks and stays in one paragraph.
_INLINE = re.compile(r"(?<!`)(`+)(?!`)((?:(?!\n[ \t]*\n).)+?)(?<!`)\1(?!`)", re.DOTALL)
_VALUE = r"""(?:"[^"\n]*"|'[^'\n]*'|[^\s"';&|]+)"""
_UV_FLAG = rf"-[\w-]+(?:={_VALUE})?[ \t]+(?:(?!-){_VALUE}[ \t]+)?"
# Any `sheets <word>` is a use, except in a printed message (`X: sheets this source ...`).
# Names are read whole, so that `build2` is not taken for `build`.
_COMMAND = re.compile(
    rf"(?<![\w-])(?:uv[ \t]+run[ \t]+(?:{_UV_FLAG})*|(?<!: ))sheets[ \t]+([a-z][\w-]*)"
)
_OPTION = re.compile(r"(?<![\w-])--[A-Za-z][\w-]*")
_HELP = "--help"
_FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
_NAME_LINE = re.compile(r"^name: (\S+)$", re.MULTILINE)


@dataclass(frozen=True)
class Use:
    """One use of `sheets` in a skill's code: the command, and the options written with it.

    ``command`` is None for options written with no command before them.
    """

    command: str | None
    options: tuple[str, ...]


def _pieces(text: str) -> list[str]:
    """Return the code in ``text``: each fenced block, then each inline span outside them.

    A line end inside a span is a space, as Markdown shows it.
    """
    blocks = [found.group(3) for found in _FENCE.finditer(text)]
    spans = [
        found.group(2).replace("\n", " ") for found in _INLINE.finditer(_FENCE.sub("\n", text))
    ]
    return blocks + spans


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

    Only fenced blocks (indented, listed or quoted ones too, and one left open to the end of
    the text) and inline code (a span of one or more backticks, which may run over a line
    end) are read. A use starts at each ``sheets <word>``, except after a colon and a space,
    where it is a printed message. The word starts with a lower case letter, so
    ``sheets <command>`` and ``sheets ...`` are not uses.
    """
    return [use for piece in _pieces(text) for use in _uses_in(piece)]


def options_of(command: Command) -> frozenset[str]:
    """Return the options ``command`` takes, read from the usage line its parser prints."""
    parser = argparse.ArgumentParser(prog=command.name)
    command.add_arguments(parser)
    return frozenset(_OPTION.findall(parser.format_usage())) | {_HELP}


def faults(found: Iterable[Use], commands: Sequence[Command]) -> list[str]:
    """Return one line for each command or option in ``found`` that ``commands`` lacks.

    An option written with no command passes when any command has it. An option must be
    written in full: a shortened one is reported, though argparse would accept it.
    """
    known = {command.name: options_of(command) for command in commands}
    anywhere = frozenset().union(*known.values())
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


def front_matter_name(text: str) -> str | None:
    """Return the ``name`` of a skill's front matter.

    None when ``text`` does not open with front matter, or when the front matter does not
    have exactly one ``name`` line.
    """
    front = _FRONT_MATTER.match(text)
    names = _NAME_LINE.findall(front.group(1)) if front else []
    return names[0] if len(names) == 1 else None


def installed_skill(name: str) -> str:
    """Return the text of the skill ``name`` in the user's Claude configuration folder.

    It fails the running test, never skips it, when the skill is not there.
    """
    path = Path.home() / ".claude" / "skills" / name / "SKILL.md"
    if not path.is_file():
        pytest.fail(f"the {name} skill is not installed: ~/.claude/skills/{name}/SKILL.md")
    return path.read_text(encoding="utf-8")
