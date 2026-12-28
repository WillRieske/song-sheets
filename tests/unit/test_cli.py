"""Unit tests for :mod:`songsheets.cli`, the `sheets` command line (spec section 4.3).

The commands here are made up for the tests (`lorem`, `ipsum`); the real ones have their own
test files.
"""

import argparse
import contextlib
import errno
import io
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from importlib import metadata

import pytest

from songsheets.cli import COMMANDS, Quiet, build_parser, main, run
from songsheets.commands import Command, CommandError, catalog, import_song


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

    def test_catalog_is_listed_and_follows_import(self) -> None:
        """When the real commands are listed, build_parser should list catalog right after import.

        Function under test: :func:`songsheets.cli.build_parser`
        """
        # Arrange
        names = [found.name for found in COMMANDS]

        # Act
        text = build_parser(COMMANDS).format_help()

        # Assert
        assert names.index("catalog") == names.index("import") + 1
        assert catalog.COMMAND.summary in " ".join(text.split())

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


CHILD_LIMIT_SECONDS = 60
"""How long a child program may take before a test ends it."""

KILL_GRACE_SECONDS = 5
"""How long to wait for a killed child's output to close (a child of it may hold it open)."""


def finish_with_closed_output(
    proc: subprocess.Popen[bytes], limit: float = CHILD_LIMIT_SECONDS
) -> tuple[int, str]:
    """Close ``proc``'s output (and input), then return its status and standard error text.

    The limit covers reading standard error too. A child that outlives it is killed, and
    ``subprocess.TimeoutExpired`` is raised.
    """
    assert proc.stdout is not None
    assert proc.stderr is not None
    proc.stdout.close()
    proc.stdout = None
    if proc.stdin is not None:
        proc.stdin.close()
        proc.stdin = None
    try:
        _, error = proc.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        proc.kill()
        # a grandchild may still hold standard error open; the first timeout is the news
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.communicate(timeout=KILL_GRACE_SECONDS)
        raise
    return proc.returncode, error.decode(errors="replace")


class StubbornChild:
    """A stand-in for a child that is killed but whose standard error stays open."""

    def __init__(self) -> None:
        self.stdout: io.BytesIO | None = io.BytesIO()
        self.stderr = io.BytesIO()
        self.stdin: io.BytesIO | None = None
        self.killed = False
        self.timeouts: list[float | None] = []
        self.first = subprocess.TimeoutExpired("sheets", 1)

    def kill(self) -> None:
        """Note that the child was killed."""
        self.killed = True

    def communicate(self, timeout: float | None = None) -> tuple[bytes, bytes]:
        """Time out each time, the first time with ``self.first``."""
        self.timeouts.append(timeout)
        raise self.first if len(self.timeouts) == 1 else subprocess.TimeoutExpired("sheets", 2)


class TestFinishWithClosedOutput:
    """Tests of the ``finish_with_closed_output`` helper of these tests."""

    def test_the_wait_after_the_kill_is_bounded_and_the_first_timeout_is_raised(self) -> None:
        """When a killed child keeps standard error open, the helper should give up and raise.

        Function under test: ``finish_with_closed_output`` in this module
        """
        # Arrange
        child = StubbornChild()

        # Act & Assert
        with pytest.raises(subprocess.TimeoutExpired) as caught:
            finish_with_closed_output(child)  # type: ignore[arg-type]
        assert caught.value is child.first
        assert child.killed
        assert child.timeouts[1] is not None


class Closing(io.StringIO):
    """A stream whose reader goes away: every write after the first raises ``error``."""

    def __init__(self, error: OSError) -> None:
        super().__init__()
        self.error = error
        self.writes = 0

    def write(self, text: str) -> int:
        """Accept the first write, then raise the error on each later one."""
        self.writes += 1
        if self.writes > 1:
            raise self.error
        return super().write(text)


CLOSED_READER_ERRORS = [
    pytest.param(BrokenPipeError(errno.EPIPE, "Broken pipe"), id="BrokenPipeError"),
    pytest.param(OSError(errno.EINVAL, "Invalid argument"), id="EINVAL"),
    pytest.param(OSError(errno.EPIPE, "Broken pipe"), id="EPIPE"),
]


class TestQuiet:
    """Tests of :class:`songsheets.cli.Quiet`."""

    def test_a_closed_reader_does_not_stop_the_command(self) -> None:
        """When the reader closes, writes should be dropped and nothing raised.

        Function under test: :class:`songsheets.cli.Quiet`
        """

        # Arrange
        class Closed(io.StringIO):
            def write(self, text: str) -> int:
                raise OSError(errno.EINVAL, "Invalid argument")

        quiet = Quiet(Closed())

        # Act and assert
        assert quiet.write("lorem") == 5
        quiet.flush()

    @pytest.mark.parametrize("error", CLOSED_READER_ERRORS)
    def test_each_closed_reader_error_is_dropped(self, error: OSError) -> None:
        """When the second write fails as a closed reader does, Quiet should drop it and later ones.

        Function under test: :class:`songsheets.cli.Quiet`
        """
        # Arrange
        stream = Closing(error)
        quiet = Quiet(stream)

        # Act
        results = [quiet.write("lorem"), quiet.write("ipsum"), quiet.write("dolor")]
        quiet.flush()

        # Assert
        assert results == [5, 5, 5]
        assert stream.getvalue() == "lorem"
        assert stream.writes == 2

    def test_another_error_is_raised(self) -> None:
        """When a write fails for another reason, Quiet should raise it.

        Function under test: :class:`songsheets.cli.Quiet`
        """
        # Arrange
        quiet = Quiet(Closing(OSError(errno.ENOSPC, "No space left on device")))
        quiet.write("lorem")

        # Act and assert
        with pytest.raises(OSError, match="No space") as raised:
            quiet.write("ipsum")
        assert raised.value.errno == errno.ENOSPC

    def test_a_flush_error_of_a_closed_reader_is_dropped(self) -> None:
        """When flush fails as a closed reader does, Quiet should not raise.

        Function under test: :class:`songsheets.cli.Quiet`
        """

        # Arrange
        class FlushFails(io.StringIO):
            def flush(self) -> None:
                raise BrokenPipeError(errno.EPIPE, "Broken pipe")

        quiet = Quiet(FlushFails())

        # Act and assert
        quiet.flush()

    def test_the_stream_attributes_reach_the_stream(self) -> None:
        """When asked for encoding, isatty or reconfigure, Quiet should answer from the stream.

        Function under test: :class:`songsheets.cli.Quiet`
        """
        # Arrange
        raw = io.BytesIO()
        stream = io.TextIOWrapper(raw, encoding="cp1252")
        quiet = Quiet(stream)

        # Act
        quiet.reconfigure(errors="replace")

        # Assert
        assert quiet.encoding == "cp1252"
        assert quiet.errors == "replace"
        assert quiet.isatty() is False


class TestQuietStreamState:
    """Tests of ``Quiet.close`` and ``Quiet.writable``."""

    def test_closing_leaves_the_wrapped_stream_open(self) -> None:
        """When a Quiet is closed, it should leave the stream it wraps open.

        Function under test: :meth:`songsheets.cli.Quiet.close`
        """
        # Arrange
        stream = io.StringIO()
        quiet = Quiet(stream)

        # Act
        quiet.close()

        # Assert
        assert stream.closed is False

    def test_it_is_writable_even_when_the_reader_has_closed(self) -> None:
        """When the reader has closed, a Quiet should still say it is writable.

        Function under test: :meth:`songsheets.cli.Quiet.writable`
        """
        # Arrange
        quiet = Quiet(Closing(OSError(errno.EPIPE, "closed")))
        quiet.write("lorem")
        quiet.write("ipsum")

        # Act
        writable = quiet.writable()

        # Assert
        assert quiet.reader_closed is True
        assert writable is True


class TestRunClosedReader:
    """Tests of :func:`songsheets.cli.run` when the output reader closes early."""

    @pytest.mark.parametrize("error", CLOSED_READER_ERRORS)
    def test_the_command_finishes_and_returns_its_status(
        self, error: OSError, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When stdout closes after the first line, run should let the command finish.

        Function under test: :func:`songsheets.cli.run`
        """
        # Arrange
        finished: list[str] = []

        def print_then_finish(args: argparse.Namespace) -> int:
            print("lorem")
            print("ipsum")
            finished.append("done")
            return 3

        monkeypatch.setattr(sys, "stdout", Closing(error))

        # Act
        status = run(["lorem", "dolor"], [command("lorem", print_then_finish)])

        # Assert
        assert status == 3
        assert finished == ["done"]

    def test_a_failing_command_keeps_its_status_and_message(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When stdout is closed and the command fails, run should still print and return 1.

        Function under test: :func:`songsheets.cli.run`
        """
        # Arrange
        stderr = io.StringIO()
        monkeypatch.setattr(sys, "stdout", Closing(BrokenPipeError(errno.EPIPE, "Broken pipe")))
        monkeypatch.setattr(sys, "stderr", stderr)

        # Act
        status = run(["ipsum", "dolor.docx"], [command("ipsum", refuse)])

        # Assert
        assert status == 1
        assert stderr.getvalue() == "sheets ipsum: dolor.docx: cannot be read\n"

    def test_another_error_is_still_seen(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When stdout fails for a reason other than a closed reader, run should raise it.

        Function under test: :func:`songsheets.cli.run`
        """
        # Arrange
        monkeypatch.setattr(sys, "stdout", Closing(OSError(errno.ENOSPC, "No space left")))

        def print_twice(args: argparse.Namespace) -> int:
            print("lorem")
            print("ipsum")
            return 0

        # Act and assert
        with pytest.raises(OSError, match="No space"):
            run(["lorem", "dolor"], [command("lorem", print_twice)])

    def test_both_streams_are_put_back(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When run ends, sys.stdout and sys.stderr should be the streams they were before.

        Function under test: :func:`songsheets.cli.run`
        """
        # Arrange
        out, err = io.StringIO(), io.StringIO()
        monkeypatch.setattr(sys, "stdout", out)
        monkeypatch.setattr(sys, "stderr", err)

        # Act
        run(["lorem", "dolor"], [command("lorem")])
        with pytest.raises(SystemExit):
            run(["--help"], [command("lorem")])

        # Assert
        assert sys.stdout is out
        assert sys.stderr is err

    def test_the_installed_program_survives_a_closed_stdout(self) -> None:
        """When the reader of `sheets --help` is closed before it starts, it should exit 0 quietly.

        The program's standard output is the write end of a pipe whose read end is already
        closed, so every run meets a closed pipe. ``test_a_child_always_meets_a_closed_pipe``
        proves the same for a command that prints a great deal.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        program = shutil.which("sheets")
        assert program is not None, "no `sheets` program on PATH: run `uv sync`"
        read_end, write_end = os.pipe()
        os.close(read_end)

        # Act
        try:
            finished = subprocess.run(
                [program, "--help"],
                stdin=subprocess.DEVNULL,
                stdout=write_end,
                stderr=subprocess.PIPE,
                timeout=CHILD_LIMIT_SECONDS,
                check=False,
            )
        finally:
            os.close(write_end)
        error = finished.stderr.decode(errors="replace")

        # Assert
        assert "Traceback" not in error, error
        assert finished.returncode == 0, error

    def test_the_second_stream_is_finished_when_the_first_fails(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When finishing stdout raises, run should still finish stderr and raise the error.

        Function under test: :func:`songsheets.cli.run`
        """

        # Arrange
        class FullDisk(io.StringIO):
            def flush(self) -> None:
                raise OSError(errno.ENOSPC, "No space left")

        class GoneReader(io.StringIO):
            flushes = 0

            def flush(self) -> None:
                self.flushes += 1
                raise BrokenPipeError(errno.EPIPE, "Broken pipe")

        stderr = GoneReader()
        monkeypatch.setattr(sys, "stdout", FullDisk())
        monkeypatch.setattr(sys, "stderr", stderr)

        # Act and assert
        with pytest.raises(OSError, match="No space"):
            run(["lorem", "dolor"], [command("lorem")])
        assert stderr.flushes == 1

    def test_a_closed_pipe_is_pointed_at_the_null_device(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a real stdout pipe has no reader, run should finish and leave the stream usable.

        Function under test: :func:`songsheets.cli.run`
        """
        # Arrange
        read_end, write_end = os.pipe()
        os.close(read_end)
        stream = os.fdopen(write_end, "w", encoding="utf-8")
        monkeypatch.setattr(sys, "stdout", stream)

        def print_lines(args: argparse.Namespace) -> int:
            for _ in range(5000):
                print("lorem ipsum dolor sit amet")
            return 7

        try:
            # Act
            status = run(["lorem", "dolor"], [command("lorem", print_lines)])
            stream.write("later")
            stream.flush()
        finally:
            stream.close()

        # Assert
        assert status == 7

    def test_a_child_always_meets_a_closed_pipe(self) -> None:
        """When the reader is closed before any output, the program should exit with its status.

        Function under test: :func:`songsheets.cli.run`
        """
        # Arrange
        code = (
            "import sys\n"
            "sys.stdin.read()\n"
            "from songsheets.cli import run\n"
            "from songsheets.commands import Command\n"
            "def go(args):\n"
            "    for _ in range(5000):\n"
            "        print('lorem ipsum dolor sit amet')\n"
            "    return 7\n"
            "command = Command(name='lorem', summary='x', description='x',\n"
            "                  add_arguments=lambda parser: None, run=go)\n"
            "sys.exit(run(['lorem'], [command]))\n"
        )
        proc = subprocess.Popen(
            [sys.executable, "-c", code],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        # Act
        status, error = finish_with_closed_output(proc)

        # Assert
        assert "Traceback" not in error, error
        assert status == 7, error
