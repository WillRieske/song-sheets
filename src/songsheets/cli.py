"""The `sheets` command line: one program, one subcommand per job (spec section 4.3).

``main`` is the entry point ``pyproject.toml`` names in ``[project.scripts]``. Each
subcommand is a ``Command`` in its own module under ``songsheets.commands``; adding one is an
import and an entry in ``COMMANDS``.
"""

import argparse
import contextlib
import errno
import io
import os
import sys
from collections.abc import Sequence
from typing import Any, TextIO

from songsheets.commands import (
    Command,
    CommandError,
    build,
    catalog,
    check,
    hymnal_index,
    import_song,
    large_print,
    meta,
    paragraphs,
    service,
)

COMMANDS: tuple[Command, ...] = (
    check.COMMAND,
    build.COMMAND,
    import_song.COMMAND,
    catalog.COMMAND,
    paragraphs.COMMAND,
    meta.COMMAND,
    service.COMMAND,
    large_print.COMMAND,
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


_CLOSED_READER_ERRNOS = frozenset({errno.EINVAL, errno.EPIPE})
"""The ``OSError`` codes of a closed reader: Linux gives ``EPIPE``, Windows ``EINVAL``."""


def _is_closed_reader(error: OSError) -> bool:
    """Tell whether ``error`` means the program reading the output has gone."""
    return isinstance(error, BrokenPipeError) or error.errno in _CLOSED_READER_ERRNOS


class Quiet(io.TextIOBase):
    """A text stream that drops its output once the program reading it has closed.

    A command such as ``sheets import ... | head`` should finish its work even when ``head``
    stops reading. After the wrapped stream raises ``BrokenPipeError``, or ``OSError`` with
    ``EINVAL`` or ``EPIPE`` (Windows), ``write`` and ``flush`` do nothing more. Any other error
    is raised, so a full disk is still seen.
    """

    def __init__(self, stream: TextIO) -> None:
        """Wrap ``stream``."""
        super().__init__()
        self.stream = stream
        self.reader_closed = False
        """Whether the reader has closed, so the stream's own exit flush would fail too."""

    def write(self, text: str) -> int:
        """Write ``text``; return its length even when the reader has closed."""
        if not self.reader_closed:
            try:
                self.stream.write(text)
            except OSError as error:
                if not _is_closed_reader(error):
                    raise
                self.reader_closed = True
        return len(text)

    def flush(self) -> None:
        """Flush the stream unless the reader has closed."""
        if not self.reader_closed:
            try:
                self.stream.flush()
            except OSError as error:
                if not _is_closed_reader(error):
                    raise
                self.reader_closed = True

    def close(self) -> None:
        """Do nothing: the wrapped stream is not ours to close or flush when this is dropped.

        ``run`` flushes both streams itself, which is what guarantees the output.
        """

    @property
    def encoding(self) -> str:  # type: ignore[override]
        """The stream's encoding."""
        return self.stream.encoding

    @property
    def errors(self) -> str | None:  # type: ignore[override]
        """The stream's error handler."""
        return self.stream.errors

    def isatty(self) -> bool:
        """Whether the stream is a terminal."""
        return self.stream.isatty()

    def writable(self) -> bool:
        """Always true: output is accepted, even when it is dropped."""
        return True

    def __getattr__(self, name: str) -> Any:
        """Pass any other attribute, such as ``reconfigure``, to the stream."""
        return getattr(self.stream, name)


def _finish_stream(quiet: Quiet) -> None:
    """Flush a stream and, if its reader has closed, point its descriptor at the null device.

    Flushing shows a closed reader that a buffered stream has not yet met. Python flushes
    ``sys.stdout`` again at exit; the closed pipe would fail that flush and
    change the exit status. This is the remedy the Python documentation gives for ``SIGPIPE``.
    A stream with no descriptor (a test's capture) is left alone.
    """
    quiet.flush()
    if not quiet.reader_closed:
        return
    try:
        descriptor = quiet.stream.fileno()
    except (OSError, ValueError):
        return
    null = os.open(os.devnull, os.O_WRONLY)
    try:
        os.dup2(null, descriptor)
    finally:
        os.close(null)


def run(argv: Sequence[str] | None, commands: Sequence[Command]) -> int:
    """Parse ``argv`` (the process arguments when ``None``) and run the command it names.

    Returns the command's exit status, or 1 after printing a ``CommandError`` to standard
    error as ``sheets <command>: <message>``. A usage error or ``--help`` exits through
    ``argparse`` (``SystemExit`` with status 2 or 0).

    Output goes through :class:`Quiet`, so a reader that closes early does not stop the command.
    """
    _replace_unprintable(sys.stdout)
    _replace_unprintable(sys.stderr)
    out, err = Quiet(sys.stdout), Quiet(sys.stderr)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            args = build_parser(commands).parse_args(argv)
            command: Command = args.command
            try:
                return command.run(args)
            except CommandError as error:
                print(f"{PROGRAM} {command.name}: {error}", file=sys.stderr)
                return 1
    finally:
        try:
            _finish_stream(out)
        finally:
            _finish_stream(err)


def main(argv: Sequence[str] | None = None) -> int:
    """Run ``sheets`` with every command in ``COMMANDS``; the console script calls this."""
    return run(argv, COMMANDS)


if __name__ == "__main__":
    sys.exit(main())
