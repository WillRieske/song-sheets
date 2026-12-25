"""Unit tests for :mod:`tests.skill_text`, which reads a skill for the commands it names.

The commands here are made up for the tests (`lorem`, `ipsum`), and so are the skill texts.
"""

import argparse
from collections.abc import Callable

from songsheets.cli import COMMANDS as REAL_COMMANDS
from songsheets.commands import Command
from tests.skill_text import Use, faults, options_of, uses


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


def command(name: str, add_arguments: Callable[[argparse.ArgumentParser], None]) -> Command:
    """Return a made-up command called ``name``."""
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

    def test_reads_a_fenced_block_indented_under_a_list_item(self) -> None:
        """When a fenced block is indented under a list item, uses should read its command.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = "1. Run this:\n\n   ```bash\n   sheets lorem Dolor --key E\n   ```\n"

        # Act
        found = uses(text)

        # Assert
        assert found == [Use("lorem", ("--key",))]

    def test_reads_a_block_fenced_with_tildes(self) -> None:
        """When a block is fenced with tildes, uses should read its command.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = "~~~\nuv run sheets lorem Dolor --key E\n~~~\n"

        # Act
        found = uses(text)

        # Assert
        assert found == [Use("lorem", ("--key",))]

    def test_reads_two_code_spans_in_one_table_cell(self) -> None:
        """When a table cell holds two code spans, uses should read each as its own use.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = '| a sheet | `sheets lorem "X" --dolor` (one) or `sheets lorem "X" --amet` |'

        # Act
        found = uses(text)

        # Assert
        assert found == [Use("lorem", ("--dolor",)), Use("lorem", ("--amet",))]

    def test_reads_an_option_written_with_an_equals_sign(self) -> None:
        """When an option is written as `--key=E`, uses should return the option's name alone.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = "`sheets lorem Dolor --key=E`"

        # Act
        found = uses(text)

        # Assert
        assert found == [Use("lorem", ("--key",))]

    def test_reads_a_command_after_a_variable_is_set(self) -> None:
        """When a span sets a variable and then runs a command, uses should read the command.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = "`$env:LOREM = 'x'; uv run sheets lorem Dolor --key E`"

        # Act
        found = uses(text)

        # Assert
        assert found == [Use("lorem", ("--key",))]

    def test_reads_a_block_closed_by_a_longer_fence(self) -> None:
        """When a closing fence is longer than the opening one, uses should still end the block.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = "```\nsheets lorem Dolor --key E\n`````\n\nThen sheets ipsum --pages in prose.\n"

        # Act
        found = uses(text)

        # Assert
        assert found == [Use("lorem", ("--key",))]

    def test_reads_a_block_that_is_never_closed(self) -> None:
        """When a fenced block is left open, uses should read it to the end of the text.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = "Text.\n\n```\nsheets lorem Dolor --key E\nsheets ipsum Dolor --pages\n"

        # Act
        found = uses(text)

        # Assert
        assert found == [Use("lorem", ("--key",)), Use("ipsum", ("--pages",))]

    def test_reads_a_span_of_two_backticks(self) -> None:
        """When a code span is written with two backticks, uses should read it.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = "Run ``sheets lorem Dolor --key E`` first."

        # Act
        found = uses(text)

        # Assert
        assert found == [Use("lorem", ("--key",))]

    def test_reads_a_span_that_runs_over_a_line_end(self) -> None:
        """When a code span is wrapped onto a second line, uses should read all of it.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = "Run `uv run sheets lorem Dolor\n--key E` first."

        # Act
        found = uses(text)

        # Assert
        assert found == [Use("lorem", ("--key",))]

    def test_does_not_join_backticks_of_two_paragraphs_into_a_span(self) -> None:
        """When a stray backtick is in each of two paragraphs, uses should read no span.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = "A stray ` here.\n\nsheets lorem --key E and another ` there."

        # Act
        found = uses(text)

        # Assert
        assert found == []

    def test_returns_an_option_written_before_a_command_with_no_command(self) -> None:
        """When an option comes before the command in one span, uses should return it alone.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = "`--dolor uv run sheets lorem Dolor --key E`"

        # Act
        found = uses(text)

        # Assert
        assert found == [Use(None, ("--dolor",)), Use("lorem", ("--key",))]


class TestOptionsOf:
    """Tests of :func:`tests.skill_text.options_of`."""

    def test_reads_every_long_option_of_every_real_command(self) -> None:
        """When a real command's parser is filled, options_of should return each long option.

        Function under test: :func:`tests.skill_text.options_of`
        """
        for real in REAL_COMMANDS:
            # Arrange
            parser = argparse.ArgumentParser(prog=real.name)
            real.add_arguments(parser)
            expected = {
                name
                for action in parser._actions
                for name in action.option_strings
                if name.startswith("--")
            }

            # Act
            found = options_of(real)

            # Assert
            assert found == expected, real.name

    def test_reads_both_options_of_an_either_or_group(self) -> None:
        """When a command has an either-or group, options_of should return both options.

        Function under test: :func:`tests.skill_text.options_of`
        """
        # Arrange
        lorem = COMMANDS[0]

        # Act
        found = options_of(lorem)

        # Assert
        assert found == {"--key", "--dolor", "--amet", "--help"}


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
