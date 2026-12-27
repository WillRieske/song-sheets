"""Unit tests for :mod:`tests.skill_text`, which reads a skill for the commands it names.

The commands here are made up for the tests (`lorem`, `ipsum`), and so are the skill texts.
"""

import argparse
from collections.abc import Callable
from pathlib import Path

import pytest

from songsheets.cli import COMMANDS as REAL_COMMANDS
from songsheets.commands import Command
from tests.skill_text import (
    Use,
    faults,
    front_matter_name,
    installed_skill,
    options_of,
    uses,
)


def add_lorem(parser: argparse.ArgumentParser) -> None:
    """Give the made-up `lorem` command a word, ``--key``, and one of ``--dolor`` or ``--amet``."""
    parser.add_argument("word")
    parser.add_argument("--key", help="was --sit once")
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

    @pytest.mark.parametrize(
        "text",
        [
            pytest.param('| a chart | `sheets lorem "Dolor" --key E` |', id="start-of-a-span"),
            pytest.param("`sheets lorem Dolor --key=E`", id="equals-sign"),
            pytest.param("Run ``sheets lorem Dolor --key E`` first.", id="two-backticks"),
            pytest.param("Run `uv run sheets lorem Dolor\n--key E` first.", id="wrapped-option"),
            pytest.param("Run `uv run sheets\nlorem Dolor --key E` first.", id="wrapped-command"),
            pytest.param(
                "1. Run this:\n\n   ```bash\n   sheets lorem Dolor --key E\n   ```\n"
                "\nThen sheets ipsum --pages in prose.\n",
                id="indented-fence",
            ),
            pytest.param("~~~\nuv run sheets lorem Dolor --key E\n~~~\n", id="tilde-fence"),
            pytest.param(
                "```\nsheets lorem Dolor --key E\n`````\n\nThen sheets ipsum --pages in prose.\n",
                id="longer-closing-fence",
            ),
            pytest.param(
                "```\nsheets lorem Dolor --key E\n``` \n\nThen sheets ipsum --pages in prose.\n",
                id="blank-after-closing-fence",
            ),
            pytest.param(
                "````\n```\nsheets lorem Dolor --key E\n```\n````\n", id="fence-in-longer-fence"
            ),
            pytest.param(
                "~~~~\n~~~\nsheets lorem Dolor --key E\n~~~\n~~~~\n", id="tildes-in-longer-tildes"
            ),
            pytest.param(
                "~~~\n```\nsheets lorem Dolor --key E\n```\n~~~\n", id="backticks-in-tildes"
            ),
            pytest.param(
                "```\necho ```\nsheets lorem Dolor --key E\n```\n", id="fence-after-other-text"
            ),
            pytest.param(
                "```\n```bash\nsheets lorem Dolor --key E\n```\n", id="fence-before-other-text"
            ),
            pytest.param(
                "- ```bash\n  sheets lorem Dolor --key E\n  ```\n"
                "\nThen sheets ipsum --pages in prose.\n",
                id="fence-on-a-list-marker-line",
            ),
            pytest.param(
                "> ```\n> sheets lorem Dolor --key E\n> ````\n"
                "\nThen sheets ipsum --pages in prose.\n",
                id="quoted-fence",
            ),
            pytest.param(
                "```ls``` lists.\n\nRun `sheets lorem Dolor --key E`.\n"
                "\nThen sheets ipsum --pages in prose.\n",
                id="one-line-span-of-three-backticks",
            ),
            pytest.param(
                "~~Old.~~\n\nThen sheets ipsum --pages.\n\nRun `sheets lorem Dolor --key E`.\n",
                id="struck-through-line",
            ),
        ],
    )
    def test_reads_a_command_in_each_form_of_code(self, text: str) -> None:
        """When a command is in any form of Markdown code, uses should read it and its option.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange & Act
        found = uses(text)

        # Assert
        assert found == [Use("lorem", ("--key",))]

    @pytest.mark.parametrize(
        "line",
        [
            pytest.param(
                "$env:LOREM = 'x'; uv run sheets lorem Dolor --key E", id="variable-uv-run"
            ),
            pytest.param("$env:LOREM = 'x'; sheets lorem Dolor --key E", id="semicolon"),
            pytest.param("cd Dolor && sheets lorem Dolor --key E", id="double-ampersand"),
            pytest.param("echo y | sheets lorem Dolor --key E", id="pipe"),
            pytest.param("LOREM='x y' AMET=z sheets lorem Dolor --key E", id="bash-variables"),
            pytest.param("$(sheets lorem Dolor --key E)", id="dollar-parentheses"),
            pytest.param("(sheets lorem Dolor --key E)", id="parentheses"),
            pytest.param("if ($x) { sheets lorem Dolor --key E }", id="braces"),
            pytest.param("$r = sheets lorem Dolor --key E", id="assignment"),
            pytest.param("$ sheets lorem Dolor --key E", id="bash-prompt"),
            pytest.param("PS C:\\> sheets lorem Dolor --key E", id="powershell-prompt"),
            pytest.param("for f in *; do sheets lorem Dolor --key E; done", id="loop"),
            pytest.param("<NAME>='x' sheets lorem Dolor --key E", id="placeholder-variable"),
            pytest.param(".venv/Scripts/sheets lorem Dolor --key E", id="path"),
            pytest.param("uv run -q sheets lorem Dolor --key E", id="uv-flag"),
            pytest.param(
                'uv run --project "a b" -q sheets lorem Dolor --key E', id="uv-flag-value"
            ),
            pytest.param('uv run --project="a b" sheets lorem Dolor --key E', id="uv-flag-equals"),
            pytest.param("uv  run  sheets lorem Dolor --key E", id="two-spaces"),
        ],
    )
    def test_reads_a_command_after_other_shell_words(self, line: str) -> None:
        """When other shell words come before a command, uses should still read the command.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = f"Run `{line}` first."

        # Act
        found = uses(text)

        # Assert
        assert found == [Use("lorem", ("--key",))]

    @pytest.mark.parametrize(
        ("code", "expected"),
        [
            pytest.param("sheets lorem2 Dolor", Use("lorem2", ()), id="command-digit"),
            pytest.param("sheets lorem-x Dolor", Use("lorem-x", ()), id="command-hyphen"),
            pytest.param("sheets lorem_x Dolor", Use("lorem_x", ()), id="command-underscore"),
            pytest.param("sheets lorem --key2 E", Use("lorem", ("--key2",)), id="option-digit"),
            pytest.param(
                "sheets lorem --key_x E", Use("lorem", ("--key_x",)), id="option-underscore"
            ),
            pytest.param("sheets lorem --Key E", Use("lorem", ("--Key",)), id="option-capital"),
        ],
    )
    def test_reads_a_name_whole(self, code: str, expected: Use) -> None:
        """When a wrong name begins like a real one, uses should return all of the name.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = f"`{code}`"

        # Act
        found = uses(text)

        # Assert
        assert found == [expected]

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

    @pytest.mark.parametrize(
        "gap", [pytest.param("\n\n", id="empty-line"), pytest.param("\n  \n", id="line-of-spaces")]
    )
    def test_does_not_join_backticks_of_two_paragraphs_into_a_span(self, gap: str) -> None:
        """When a stray backtick is in each of two paragraphs, uses should read no span.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        text = f"A stray ` here.{gap}sheets lorem --key E and another ` there."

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

    @pytest.mark.parametrize("real", REAL_COMMANDS, ids=lambda real: real.name)
    def test_reads_every_long_option_of_a_real_command(self, real: Command) -> None:
        """When a real command's parser is filled, options_of should return each long option.

        Function under test: :func:`tests.skill_text.options_of`
        """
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
        assert found == expected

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

    def test_reports_every_fault_in_order(self) -> None:
        """When several uses are wrong, faults should report all of them, in the order found.

        Function under test: :func:`tests.skill_text.faults`
        """
        # Arrange
        found = [
            Use("lorem", ("--sit", "--elit")),
            Use(None, ("--sit", "--elit")),
            Use("dolor", ()),
            Use(None, ("--elit",)),
            Use("ipsum", ("--sit",)),
        ]

        # Act
        lines = faults(found, COMMANDS)

        # Assert
        assert lines == [
            "sheets lorem --sit: the command has no such option",
            "sheets lorem --elit: the command has no such option",
            "--sit: no sheets command has this option",
            "--elit: no sheets command has this option",
            "sheets dolor: no such command",
            "--elit: no sheets command has this option",
            "sheets ipsum --sit: the command has no such option",
        ]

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


class TestFrontMatterName:
    """Tests of :func:`tests.skill_text.front_matter_name`."""

    def test_returns_the_name_of_the_front_matter(self) -> None:
        """When the text opens with front matter, front_matter_name should return its name.

        Function under test: :func:`tests.skill_text.front_matter_name`
        """
        # Arrange
        text = "---\nname: lorem-ipsum\ndescription: Use when dolor sit amet.\n---\n\n# Lorem\n"

        # Act
        name = front_matter_name(text)

        # Assert
        assert name == "lorem-ipsum"

    @pytest.mark.parametrize(
        "text",
        [
            "# Lorem\n\nname: lorem-ipsum\n",
            "---\ndescription: Use when dolor sit amet.\n---\n",
            "---\nname: lorem\nname: ipsum\n---\n",
            "\n---\nname: lorem-ipsum\n---\n",
        ],
        ids=["no front matter", "no name line", "two name lines", "front matter not first"],
    )
    def test_returns_none_without_exactly_one_name(self, text: str) -> None:
        """When the front matter is missing or names no one skill, it should return None.

        Function under test: :func:`tests.skill_text.front_matter_name`
        """
        # Arrange & Act
        name = front_matter_name(text)

        # Assert
        assert name is None

    def test_a_name_line_in_the_body_is_not_read(self) -> None:
        """When a name line follows the front matter, front_matter_name should not count it.

        Function under test: :func:`tests.skill_text.front_matter_name`
        """
        # Arrange
        text = "---\nname: lorem\n---\n\nname: ipsum\n"

        # Act
        name = front_matter_name(text)

        # Assert
        assert name == "lorem"


class TestInstalledSkill:
    """Tests of :func:`tests.skill_text.installed_skill`."""

    def test_returns_the_text_of_the_skill_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the skill file is in the home folder, installed_skill should return its text.

        Function under test: :func:`tests.skill_text.installed_skill`
        """
        # Arrange
        folder = tmp_path / ".claude" / "skills" / "lorem-ipsum"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text("---\nname: lorem-ipsum\n---\n", encoding="utf-8")
        monkeypatch.setattr(Path, "home", lambda: tmp_path)

        # Act
        text = installed_skill("lorem-ipsum")

        # Assert
        assert text == "---\nname: lorem-ipsum\n---\n"

    def test_fails_when_the_skill_is_not_installed(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the home folder has no such skill, installed_skill should fail and name it.

        Function under test: :func:`tests.skill_text.installed_skill`
        """
        # Arrange
        monkeypatch.setattr(Path, "home", lambda: tmp_path)

        # Act & Assert
        with pytest.raises(pytest.fail.Exception, match="lorem-ipsum skill is not installed"):
            installed_skill("lorem-ipsum")
