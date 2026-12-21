"""The `sheets` command line: one program, one subcommand per job (spec section 4.3).

``main`` is the entry point ``pyproject.toml`` names in ``[project.scripts]``. Each
subcommand is a ``Command`` in its own module under ``songsheets.commands``; adding one is an
import and an entry in ``COMMANDS``.
"""

import argparse
import sys
from collections.abc import Sequence

from songsheets.commands import (
    Command,
    CommandError,
    build,
    check,
    hymnal_index,
    import_song,
    meta,
    paragraphs,
    service,
)

COMMANDS: tuple[Command, ...] = (
    check.COMMAND,
    build.COMMAND,
    import_song.COMMAND,
    paragraphs.COMMAND,
    meta.COMMAND,
    service.COMMAND,
    hymnal_index.COMMAND,
)
"""Every `sheets` subcommand, in the order ``sheets --help`` lists them."""

PROGRAM = "sheets"


def build_parser(commands: Sequence[Command]) -> argparse.ArgumentParser:
    """Return the parser for ``sheets``, with one subparser per command.

    Raises ``ValueError`` when two commands share a name.
    """
    names = [command.name for command in commands]
    repeated = sorted({name for name in names if names.count(name) > 1})
    if repeated:
        raise ValueError(f"two sheets commands share a name: {', '.join(repeated)}")
    parser = argparse.ArgumentParser(
        prog=PROGRAM, description="Build and check a worship leader's song sheets."
    )
    subparsers = parser.add_subparsers(
        title="commands", dest="command_name", metavar="<command>", required=True
    )
    for command in commands:
        subparser = subparsers.add_parser(
            command.name, help=command.summary, description=command.description
        )
        command.add_arguments(subparser)
        subparser.set_defaults(command=command)
    return parser


def _replace_unprintable(stream: object) -> None:
    """Print a character the console cannot show as ``?`` instead of stopping with an error.

    A Windows console or pipe often uses a code page that lacks some characters a file can
    hold; a hash or a file name must still print.
    """
    reconfigure = getattr(stream, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(errors="replace")


def run(argv: Sequence[str] | None, commands: Sequence[Command]) -> int:
    """Parse ``argv`` (the process arguments when ``None``) and run the command it names.

    Returns the command's exit status, or 1 after printing a ``CommandError`` to standard
    error as ``sheets <command>: <message>``. A usage error or ``--help`` exits through
    ``argparse`` (``SystemExit`` with status 2 or 0).
    """
    _replace_unprintable(sys.stdout)
    _replace_unprintable(sys.stderr)
    args = build_parser(commands).parse_args(argv)
    command: Command = args.command
    try:
        return command.run(args)
    except CommandError as error:
        print(f"{PROGRAM} {command.name}: {error}", file=sys.stderr)
        return 1


def main(argv: Sequence[str] | None = None) -> int:
    """Run ``sheets`` with every command in ``COMMANDS``; the console script calls this."""
    return run(argv, COMMANDS)


if __name__ == "__main__":
    sys.exit(main())
