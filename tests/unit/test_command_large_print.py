"""Tests for `sheets large-print`: its layout file, its refusals and what it writes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from songsheets import cli
from songsheets.commands import CommandError
from songsheets.commands import large_print as command
from songsheets.commands.large_print import LAYOUT_NAME, read_layout, run_large_print
from songsheets.compose import ColumnBreak, Layout, Spot
from songsheets.docx_io import Document, Line, PageSetup, Paragraph, Run, read_docx, to_bytes

PACKET_NAME = "1-4-26 chords.docx"
COPY_NAME = "1-4-26 chords (large print).docx"


@pytest.fixture
def packet(tmp_path: Path) -> Path:
    """Write a small combined chords file and return its path."""
    lines = (
        Line((Run("Lorem Ipsum", 16, bold=True),), 14, break_bold=True),
        Line((Run("Verse 1", 12, bold=True),), 12, break_bold=True),
        Line((Run("G", 12, bold=True),), 12, break_bold=True),
        Line((Run("Lorem ipsum dolor", 12),), 12),
    )
    path = tmp_path / PACKET_NAME
    path.write_bytes(to_bytes(Document((Paragraph(lines, spacing_after=160),), PageSetup())))
    return path


def run(
    packet: Path, layout: Path | None = None, *, overwrite: bool = False, discard: bool = False
) -> tuple[int, list[str]]:
    """Run the command; return its exit status and everything it said, in order."""
    said: list[str] = []
    code = run_large_print(
        packet,
        layout,
        overwrite=overwrite,
        discard_edits=discard,
        echo=said.append,
        warn=said.append,
        count_pages=lambda docx: "1 pages",
    )
    return code, said


class TestReadLayout:
    """read_layout: the JSON file beside a Sunday's files."""

    def test_every_kind_of_entry(self, tmp_path: Path) -> None:
        """When a layout holds every kind of entry, read_layout should return each one.

        Function under test: :func:`songsheets.commands.large_print.read_layout`
        """
        # Arrange
        path = tmp_path / LAYOUT_NAME
        spot = {"song": "Lorem", "line": "Verse 2"}
        held = {
            "column_breaks": [{"song": "Lorem"}, {**spot, "right_column": True}],
            "small_spacer_above": [spot],
            "no_spacer_above": [spot],
            "no_gap_after": [spot],
        }
        path.write_text(json.dumps(held), encoding="utf-8")

        # Act
        layout = read_layout(path)

        # Assert
        verse = Spot("Lorem", "Verse 2")
        assert layout == Layout(
            (ColumnBreak(Spot("Lorem")), ColumnBreak(verse, right_column=True)),
            (verse,),
            (verse,),
            (verse,),
        )

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            ("not json", "is not a JSON file"),
            ("[]", "must hold a JSON object"),
            ('{"breaks": []}', "unknown name: breaks"),
            ('{"column_breaks": {}}', "column_breaks must be a list"),
            ('{"column_breaks": ["Lorem"]}', "entry 1 must be an object"),
            ('{"column_breaks": [{"song": "Lorem", "verse": 1}]}', "unknown name: verse"),
            ('{"no_gap_after": [{"song": "L", "right_column": true}]}', "unknown name"),
            ('{"column_breaks": [{"line": "Verse 1"}]}', "entry 1 needs a song"),
            ('{"column_breaks": [{"song": "Lorem", "line": 2}]}', "line must be the start"),
            ('{"column_breaks": [{"song": "L", "right_column": 1}]}', "must be true or false"),
        ],
    )
    def test_a_bad_layout_is_refused(self, tmp_path: Path, text: str, message: str) -> None:
        """When a layout file is wrong, read_layout should say what is wrong and name the file.

        Function under test: :func:`songsheets.commands.large_print.read_layout`
        """
        # Arrange
        path = tmp_path / LAYOUT_NAME
        path.write_text(text, encoding="utf-8")

        # Act / Assert
        with pytest.raises(CommandError, match=message) as caught:
            read_layout(path)
        assert str(caught.value).startswith(LAYOUT_NAME)

    def test_a_missing_layout_is_refused(self, tmp_path: Path) -> None:
        """When the layout file is not there, read_layout should say it cannot be read.

        Function under test: :func:`songsheets.commands.large_print.read_layout`
        """
        # Act / Assert
        with pytest.raises(CommandError, match="cannot be read"):
            read_layout(tmp_path / LAYOUT_NAME)


class TestRunLargePrint:
    """run_large_print: what is written, and what stops it."""

    def test_writes_the_copy_beside_the_packet(self, packet: Path) -> None:
        """When there is no copy yet, run_large_print should write one and leave the packet.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Arrange
        before = packet.read_bytes()

        # Act
        code, said = run(packet)

        # Assert
        copy = read_docx(packet.with_name(COPY_NAME))
        assert code == 0
        assert copy.paragraphs[0].lines[0].runs[0].size == 18
        assert packet.read_bytes() == before
        assert f"wrote {COPY_NAME}" in said

    def test_uses_the_layout_beside_the_packet(self, packet: Path) -> None:
        """When a layout file is beside the packet, run_large_print should follow it.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Arrange
        held = {"column_breaks": [{"song": "Lorem Ipsum"}]}
        packet.with_name(LAYOUT_NAME).write_text(json.dumps(held), encoding="utf-8")

        # Act
        _, said = run(packet)

        # Assert
        assert read_docx(packet.with_name(COPY_NAME)).paragraphs[0].column_break_before
        assert said[0] == f"layout: {LAYOUT_NAME}"

    def test_a_copy_edited_by_hand_is_kept(self, packet: Path) -> None:
        """When the copy was edited, run_large_print should stop even with --overwrite.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Arrange
        copy = packet.with_name(COPY_NAME)
        copy.write_bytes(packet.read_bytes())
        before = copy.read_bytes()

        # Act
        code, said = run(packet, overwrite=True)

        # Assert
        assert code == 1
        assert copy.read_bytes() == before
        assert any(f"Carry the edits into {PACKET_NAME} or {LAYOUT_NAME}" in line for line in said)

    def test_discarding_edits_makes_a_backup(self, packet: Path) -> None:
        """When edits are to be discarded, run_large_print should back the copy up first.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Arrange
        packet.with_name(COPY_NAME).write_bytes(packet.read_bytes())

        # Act
        code, _ = run(packet, overwrite=True, discard=True)

        # Assert
        backups = list((packet.parent / "_backups").glob("*.docx"))
        assert code == 0
        assert [path.read_bytes() for path in backups] == [packet.read_bytes()]

    @pytest.mark.parametrize("name", ["1-4-26 lyrics.docx", COPY_NAME, "Lorem - G.docx"])
    def test_only_a_regular_chords_file(self, packet: Path, name: str) -> None:
        """When the file is not a regular combined chords file, run_large_print should refuse.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Arrange
        other = packet.rename(packet.with_name(name))

        # Act / Assert
        with pytest.raises(CommandError, match="is not a regular combined chords file"):
            run(other)

    def test_a_file_it_cannot_carry_is_refused(
        self, packet: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the packet holds what the copy would lose, run_large_print should refuse.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Arrange
        held = Document((Paragraph((Line((), 12),)),), PageSetup(), left_behind={"lists": 3})
        monkeypatch.setattr(command, "read_docx", lambda path: held)

        # Act / Assert
        with pytest.raises(CommandError, match=r"would lose \(3 lists\)"):
            run(packet)
        assert not packet.with_name(COPY_NAME).exists()

    def test_a_layout_that_does_not_fit_writes_nothing(self, packet: Path) -> None:
        """When a break names a missing line, run_large_print should refuse and write nothing.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Arrange
        held = {"column_breaks": [{"song": "Lorem Ipsum", "line": "Verse 9"}]}
        layout = packet.with_name("other.json")
        layout.write_text(json.dumps(held), encoding="utf-8")

        # Act / Assert
        with pytest.raises(CommandError, match="no place for the column break at Verse 9"):
            run(packet, layout)
        assert not packet.with_name(COPY_NAME).exists()

    def test_a_missing_packet(self, tmp_path: Path) -> None:
        """When the packet is not there, run_large_print should say it cannot be read.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Act / Assert
        with pytest.raises(CommandError, match=f"{PACKET_NAME}: cannot be read"):
            run(tmp_path / PACKET_NAME)

    def test_a_damaged_packet(self, packet: Path) -> None:
        """When the packet is not a Word file, run_large_print should refuse and name it.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Arrange
        packet.write_bytes(b"not a Word file")

        # Act / Assert
        with pytest.raises(CommandError, match=PACKET_NAME):
            run(packet)
        assert not packet.with_name(COPY_NAME).exists()

    def test_a_character_with_no_width(self, packet: Path) -> None:
        """When a character is in no house font, run_large_print should refuse and name the file.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Arrange
        lines = (
            Line((Run("G", 12, bold=True),), 12, break_bold=True),
            Line((Run("Lorem \U0001d11e", 12),), 12),
        )
        packet.write_bytes(to_bytes(Document((Paragraph(lines),), PageSetup())))

        # Act / Assert
        with pytest.raises(CommandError, match=PACKET_NAME):
            run(packet)


class TestCommandLine:
    """The command as `sheets` runs it."""

    def test_discard_edits_needs_overwrite(
        self, packet: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --discard-edits is given alone, sheets should refuse and write nothing.

        Function under test: :func:`songsheets.cli.main`
        """
        # Act
        code = cli.main(["large-print", str(packet), "--discard-edits"])

        # Assert
        assert code == 1
        assert "--discard-edits needs --overwrite" in capsys.readouterr().err
        assert not packet.with_name(COPY_NAME).exists()
