"""Unit tests for :mod:`songsheets.cli`, the `sheets` command line (spec section 4.3).

The commands here are made up for the tests (`lorem`, `ipsum`); the real ones have their own
test files.
"""

import argparse
import io
import shutil
import subprocess
import sys
from collections.abc import Callable
from importlib import metadata

import pytest

from songsheets.cli import COMMANDS, build_parser, main, run
from songsheets.commands import Command, CommandError, import_song


def add_word(parser: argparse.ArgumentParser) -> None:
    """Give a test command one positional argument, ``word``."""
    parser.add_argument("word")


def echo_word(args: argparse.Namespace) -> int:
    """Print the word given and succeed."""
    print(args.word)
    return 0


def refuse(args: argparse.Namespace) -> int:
    """Fail with a message naming the word given, as a command naming a file would."""
    raise CommandError(f"{args.word}: cannot be read")


def command(name: str, run_it: Callable[[argparse.Namespace], int] = echo_word) -> Command:
    """Return a test command called ``name`` that takes one word and runs ``run_it``."""
    return Command(
        name=name,
        summary=f"the {name} summary",
        description=f"The {name} description.",
        add_arguments=add_word,
        run=run_it,
    )


class TestBuildParser:
    """Tests of :func:`songsheets.cli.build_parser`."""

    def test_help_lists_every_command(self) -> None:
        """When the parser's help is printed, build_parser should list each command's summary.

        Function under test: :func:`songsheets.cli.build_parser`
        """
        # Arrange
        parser = build_parser([command("lorem"), command("ipsum")])

        # Act
        text = parser.format_help()

        # Assert
        assert text.startswith("usage: sheets ")
        assert "the lorem summary" in text
        assert "the ipsum summary" in text

    def test_import_is_listed_and_follows_build(self) -> None:
        """When the real commands are listed, build_parser should list import right after build.

        Function under test: :func:`songsheets.cli.build_parser`
        """
        # Arrange
        names = [found.name for found in COMMANDS]

        # Act
        text = build_parser(COMMANDS).format_help()

        # Assert
        assert names.index("import") == names.index("build") + 1
        assert import_song.COMMAND.summary in " ".join(text.split())

    def test_two_commands_with_one_name_are_refused(self) -> None:
        """When two commands share a name, build_parser should raise ValueError naming it.

        Function under test: :func:`songsheets.cli.build_parser`
        """
        # Arrange & Act & Assert
        with pytest.raises(ValueError, match="share a name: lorem"):
            build_parser([command("lorem"), command("ipsum"), command("lorem")])


class TestRun:
    """Tests of :func:`songsheets.cli.run`."""

    def test_the_named_command_runs(self, capsys: pytest.CaptureFixture[str]) -> None:
        """When argv names a command, run should run that command and return its status.

        Function under test: :func:`songsheets.cli.run`
        """
        # Arrange
        commands = [command("lorem"), command("ipsum", refuse)]

        # Act
        status = run(["lorem", "dolor"], commands)

        # Assert
        assert status == 0
        assert capsys.readouterr().out == "dolor\n"

    def test_a_command_error_is_printed_with_status_1(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a command raises CommandError, run should print it to stderr and return 1.

        Function under test: :func:`songsheets.cli.run`
        """
        # Arrange & Act
        status = run(["ipsum", "dolor.docx"], [command("ipsum", refuse)])

        # Assert
        captured = capsys.readouterr()
        assert status == 1
        assert captured.out == ""
        assert captured.err == "sheets ipsum: dolor.docx: cannot be read\n"

    @pytest.mark.parametrize(
        "argv",
        [
            pytest.param([], id="no command"),
            pytest.param(["amet"], id="an unknown command"),
            pytest.param(["lorem"], id="a missing argument"),
        ],
    )
    def test_usage_errors_exit_with_status_2(self, argv: list[str]) -> None:
        """When argv is not a valid command line, run should exit with status 2.

        Function under test: :func:`songsheets.cli.run`
        """
        # Arrange & Act & Assert
        with pytest.raises(SystemExit) as stopped:
            run(argv, [command("lorem")])
        assert stopped.value.code == 2

    def test_a_character_the_console_lacks_prints_as_a_question_mark(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the console cannot show a character, run should print ? and not stop.

        Function under test: :func:`songsheets.cli.run`
        """
        # Arrange
        raw = io.BytesIO()
        console = io.TextIOWrapper(raw, encoding="cp1252", newline="\n")
        monkeypatch.setattr(sys, "stdout", console)

        # Act
        status = run(["lorem", "Lorem\u2603"], [command("lorem")])

        # Assert
        console.flush()
        assert status == 0
        assert raw.getvalue() == b"Lorem?\n"

    def test_any_stream_that_can_be_reconfigured_is_asked_to_replace(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a stream is not a TextIOWrapper but has reconfigure, run should call it.

        Function under test: :func:`songsheets.cli.run`
        """

        # Arrange
        class Reconfigurable(io.StringIO):
            """A stream that is not a TextIOWrapper but records how it is reconfigured."""

            def __init__(self) -> None:
                super().__init__()
                self.changes: list[dict[str, str]] = []

            def reconfigure(self, **changes: str) -> None:
                """Record the change asked for."""
                self.changes.append(changes)

        console = Reconfigurable()
        monkeypatch.setattr(sys, "stdout", console)

        # Act
        run(["lorem", "Lorem"], [command("lorem")])

        # Assert
        assert console.changes == [{"errors": "replace"}]


class TestMain:
    """Tests of :func:`songsheets.cli.main` and the installed `sheets` script."""

    def test_help_exits_with_status_0(self, capsys: pytest.CaptureFixture[str]) -> None:
        """When asked for help, main should print the usage and exit with status 0.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange & Act
        with pytest.raises(SystemExit) as stopped:
            main(["--help"])

        # Assert
        assert stopped.value.code == 0
        assert capsys.readouterr().out.startswith("usage: sheets ")

    def test_the_sheets_script_calls_main(self) -> None:
        """When the package is installed, its `sheets` console script should name main.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange & Act
        found = metadata.entry_points(group="console_scripts", name="sheets")

        # Assert
        assert [entry.value for entry in found] == ["songsheets.cli:main"]

    def test_the_installed_script_runs(self) -> None:
        """When `sheets --help` is run as a program, it should print the usage and succeed.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        program = shutil.which("sheets")
        assert program is not None, "no `sheets` program on PATH: run `uv sync`"

        # Act
        finished = subprocess.run(
            [program, "--help"], capture_output=True, text=True, timeout=60, check=False
        )

        # Assert
        assert finished.returncode == 0, finished.stderr
        assert finished.stdout.startswith("usage: sheets ")
