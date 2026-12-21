"""The `sheets` subcommands, one module each, and the shape every one of them has.

A command is a ``Command``: its name, a one-line summary for ``sheets --help``, a longer
description for ``sheets <name> --help``, a function that adds its arguments to its parser,
and a function that runs it. ``songsheets.cli`` lists every command and dispatches to it.

Conventions every command keeps (spec section 4.3):

- Results go to standard output; notes and errors go to standard error.
- A command that cannot do what was asked either raises ``CommandError`` with a message
  that names the file or option at fault (``sheets`` prints it and exits with status 1), or,
  when the command documents exit statuses of its own, prints such a message itself and
  returns its own status (``sheets check`` returns 2 for "could not check").
- A command never prints song words or Scripture beyond the first two words of a line
  (spec rule 7.1), and never edits the file it reads, except `sheets meta`, whose whole job
  is to edit the song source (spec section 7.2).
"""

import argparse
from collections.abc import Callable
from dataclasses import dataclass


class CommandError(Exception):
    """A command could not do what was asked; the message says why and names the file."""


@dataclass(frozen=True)
class Command:
    """One `sheets` subcommand.

    ``run`` returns the exit status (0 for success) or raises ``CommandError``.
    """

    name: str
    summary: str
    description: str
    add_arguments: Callable[[argparse.ArgumentParser], None]
    run: Callable[[argparse.Namespace], int]


def why(error: OSError) -> str:
    """Return the operating system's reason for ``error``, or the error's own text."""
    return error.strerror or str(error)
