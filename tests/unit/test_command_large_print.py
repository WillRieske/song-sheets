"""Tests for `sheets large-print`: its layout file, its refusals and what it writes."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest

from songsheets import cli
from songsheets.commands import CommandError
from songsheets.commands import large_print as command
from songsheets.commands import service as service_module
from songsheets.commands.large_print import (
    LAYOUT_NAME,
    plan_large_print,
    read_layout,
    run_large_print,
)
from songsheets.compose import ColumnBreak, Layout, Spot
from songsheets.docx_io import Document, Line, PageSetup, Paragraph, Run, read_docx, to_bytes
from songsheets.fit.landing import Measured
from songsheets.metrics import UnknownCharacterError
from tests.fit_helpers import SimMeasure

PACKET_NAME = "1-4-26 chords.docx"
COPY_NAME = "1-4-26 chords (large print).docx"
EXAMPLE = Path(__file__).parents[2] / "docs" / "examples" / "large-print"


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


@pytest.fixture
def no_page_count(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave out the page count, which would start a word processor."""
    monkeypatch.setattr(command, "page_counts", lambda docx: "1 pages")


def change_packet(packet: Path) -> None:
    """Change a word of the packet, so a copy made before is an older build."""
    document = read_docx(packet)
    (paragraph,) = document.paragraphs
    changed = replace(paragraph, lines=(*paragraph.lines[:-1], Line((Run("Dolor", 12),), 12)))
    packet.write_bytes(to_bytes(replace(document, paragraphs=(changed,))))


def run(
    packet: Path,
    layout: Path | None = None,
    *,
    overwrite: bool = False,
    discard: bool = False,
    measure: SimMeasure | None = None,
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
        measure=measure,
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

    def test_comment_alone_gives_empty_layout(self, tmp_path: Path) -> None:
        """When a layout holds only a comment, read_layout should return an empty Layout.

        Function under test: :func:`songsheets.commands.large_print.read_layout`
        """
        # Arrange
        path = tmp_path / LAYOUT_NAME
        path.write_text(json.dumps({"comment": "lorem"}), encoding="utf-8")

        # Act
        layout = read_layout(path)

        # Assert
        assert layout == Layout()

    def test_comment_list_beside_breaks(self, tmp_path: Path) -> None:
        """When a comment list sits beside column_breaks, read_layout should read the breaks.

        Function under test: :func:`songsheets.commands.large_print.read_layout`
        """
        # Arrange
        path = tmp_path / LAYOUT_NAME
        held = {"comment": ["lorem", "ipsum"], "column_breaks": [{"song": "Lorem"}]}
        path.write_text(json.dumps(held), encoding="utf-8")

        # Act
        layout = read_layout(path)

        # Assert
        assert layout.column_breaks == (ColumnBreak(Spot("Lorem")),)

    @pytest.mark.parametrize("comment", [3, ["lorem", 3], {}])
    def test_comment_of_wrong_type_is_refused(self, tmp_path: Path, comment: object) -> None:
        """When a comment is not text or a list of texts, read_layout should refuse it.

        Function under test: :func:`songsheets.commands.large_print.read_layout`
        """
        # Arrange
        path = tmp_path / LAYOUT_NAME
        path.write_text(json.dumps({"comment": comment}), encoding="utf-8")

        # Act
        with pytest.raises(CommandError) as caught:
            read_layout(path)

        # Assert
        assert str(caught.value) == f"{LAYOUT_NAME}: comment must be text or a list of texts"

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            ("not json", "is not a JSON file"),
            ("[" * 100_000, "is not a JSON file"),
            ('{"column_breaks": [], "column_breaks": []}', "written twice: column_breaks"),
            ('{"column_breaks": [{"song": 7}]}', "entry 1 needs a song"),
            ('{"column_breaks": [{"song": " "}]}', "entry 1 needs a song"),
            ('{"column_breaks": [{"song": "Lorem", "line": ""}]}', "line must be the start"),
            ('{"column_breaks": [{"song": "Lorem", "line": "  "}]}', "line must be the start"),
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

    def test_a_byte_order_mark_is_read_over(self, tmp_path: Path) -> None:
        """When a layout file starts with a byte order mark, read_layout should read it.

        Function under test: :func:`songsheets.commands.large_print.read_layout`
        """
        # Arrange
        path = tmp_path / LAYOUT_NAME
        path.write_text('{"no_gap_after": [{"song": "Lorem"}]}', encoding="utf-8-sig")

        # Act
        layout = read_layout(path)

        # Assert
        assert layout == Layout(no_gap_after=(Spot("Lorem"),))

    def test_a_missing_layout_is_refused(self, tmp_path: Path) -> None:
        """When the layout file is not there, read_layout should say it cannot be read.

        Function under test: :func:`songsheets.commands.large_print.read_layout`
        """
        # Act / Assert
        with pytest.raises(CommandError, match="cannot be read"):
            read_layout(tmp_path / LAYOUT_NAME)


class TestPlanLargePrint:
    """plan_large_print, on the example the repository publishes."""

    def test_the_published_example_is_current(self) -> None:
        """When the example is built again, plan_large_print should give the published copy.

        Function under test: :func:`songsheets.commands.large_print.plan_large_print`
        """
        # Arrange
        layout = read_layout(EXAMPLE / LAYOUT_NAME)

        # Act
        planned, _ = plan_large_print(EXAMPLE / PACKET_NAME, layout)

        # Assert
        assert planned.document == read_docx(EXAMPLE / COPY_NAME)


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

    def test_a_title_with_a_hymnal_acronym_is_found_by_its_bare_title(self, tmp_path: Path) -> None:
        """When a title ends with an acronym and number, run_large_print should find the song.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Arrange
        lines = (
            Line((Run("Lorem Ipsum", 16, bold=True), Run("  (GS 311)", 12)), 14, break_bold=True),
            Line((Run("Verse 1", 12, bold=True),), 12, break_bold=True),
            Line((Run("Lorem ipsum dolor", 12),), 12),
        )
        path = tmp_path / PACKET_NAME
        path.write_bytes(to_bytes(Document((Paragraph(lines, spacing_after=160),), PageSetup())))
        held = {"column_breaks": [{"song": "Lorem Ipsum"}]}
        path.with_name(LAYOUT_NAME).write_text(json.dumps(held), encoding="utf-8")

        # Act
        code, _ = run(path)

        # Assert
        assert code == 0
        assert read_docx(path.with_name(COPY_NAME)).paragraphs[0].column_break_before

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

    def test_a_folder_is_refused(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """When the path is the current folder, run_large_print should refuse it.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Arrange
        monkeypatch.chdir(tmp_path)

        # Act / Assert
        with pytest.raises(CommandError):
            run(Path())

    def test_the_advice_names_the_layout_used(self, packet: Path) -> None:
        """When a layout was given, run_large_print should name it in the advice about edits.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Arrange
        packet.with_name(COPY_NAME).write_bytes(packet.read_bytes())
        layout = packet.with_name("other.json")
        layout.write_text("{}", encoding="utf-8")

        # Act
        _, said = run(packet, layout)

        # Assert
        assert any(f"Carry the edits into {PACKET_NAME} or other.json" in line for line in said)

    def test_a_name_in_another_letter_case(self, packet: Path) -> None:
        """When the packet is typed in other letter case, run_large_print should know its copy.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Arrange
        run(packet)
        change_packet(packet)

        # Act
        code, _ = run(packet.with_name(PACKET_NAME.replace("chords", "Chords")), overwrite=True)

        # Assert
        assert code == 0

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
        with pytest.raises(
            CommandError, match=r"other\.json: no place for the column break at Verse 9"
        ):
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

    @pytest.mark.parametrize(
        ("flags", "replaced"),
        [([], False), (["--overwrite"], False), (["--overwrite", "--discard-edits"], True)],
        ids=["no flag", "overwrite alone", "both"],
    )
    def test_an_edited_copy_needs_both_flags(
        self, packet: Path, flags: list[str], replaced: bool, no_page_count: None
    ) -> None:
        """When the copy was edited by hand, sheets should replace it only with both flags.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        copy = packet.with_name(COPY_NAME)
        cli.main(["large-print", str(packet)])
        copy.write_bytes(packet.read_bytes())

        # Act
        code = cli.main(["large-print", str(packet), *flags])

        # Assert
        assert code == (0 if replaced else 1)
        assert (copy.read_bytes() != packet.read_bytes()) is replaced

    @pytest.mark.parametrize(("flags", "replaced"), [([], False), (["--overwrite"], True)])
    def test_an_older_copy_needs_overwrite(
        self, packet: Path, flags: list[str], replaced: bool, no_page_count: None
    ) -> None:
        """When the copy is an older build, sheets should replace it only with --overwrite.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        copy = packet.with_name(COPY_NAME)
        cli.main(["large-print", str(packet)])
        before = copy.read_bytes()
        change_packet(packet)

        # Act
        code = cli.main(["large-print", str(packet), *flags])

        # Assert
        assert code == (0 if replaced else 1)
        assert (copy.read_bytes() != before) is replaced

    def test_layout_option_and_streams(
        self, packet: Path, capsys: pytest.CaptureFixture[str], no_page_count: None
    ) -> None:
        """When --layout is given, sheets should use it, and send notes to standard error.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        layout = packet.with_name("other.json")
        layout.write_text('{"column_breaks": [{"song": "Lorem Ipsum"}]}', encoding="utf-8")
        document = read_docx(packet)
        wide = Line((Run("Lorem" * 12, 12),), 12)
        lines = (*document.paragraphs[0].lines[:-1], wide)
        packet.write_bytes(to_bytes(replace(document, paragraphs=(Paragraph(lines),))))

        # Act
        code = cli.main(["large-print", str(packet), "--layout", str(layout)])

        # Assert
        out, err = capsys.readouterr()
        assert code == 0
        assert read_docx(packet.with_name(COPY_NAME)).paragraphs[0].column_break_before
        assert "layout: other.json" in out and f"wrote {COPY_NAME}" in out
        assert "note: " in err and "note: " not in out

    def test_a_stop_goes_to_standard_error(
        self, packet: Path, capsys: pytest.CaptureFixture[str], no_page_count: None
    ) -> None:
        """When a copy edited by hand stops the run, sheets should say so on standard error.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        packet.with_name(COPY_NAME).write_bytes(packet.read_bytes())

        # Act
        cli.main(["large-print", str(packet)])

        # Assert
        out, err = capsys.readouterr()
        assert "nothing was written" in err
        assert "nothing was written" not in out


class TestColumnFitting:
    """Fitting the copy's columns: when it is done and when a person's layout wins."""

    def test_with_no_layout_file_the_copy_is_fitted_and_reported(self, packet: Path) -> None:
        """When no layout file is found and a measure is given, run_large_print should fit.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Arrange
        measure = SimMeasure(rows=200)

        # Act
        code, said = run(packet, measure=measure)

        # Assert
        assert code == 0
        assert measure.calls == 1
        assert f"column fitting, {COPY_NAME} (1 render): nothing to change" in said

    def test_a_layout_file_wins_and_the_measure_is_never_called(self, packet: Path) -> None:
        """When a layout file is beside the packet, run_large_print should not fit.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Arrange
        packet.with_name(LAYOUT_NAME).write_text("{}", encoding="utf-8")
        measure = SimMeasure(rows=200)
        run(packet)
        today = packet.with_name(COPY_NAME).read_bytes()
        packet.with_name(COPY_NAME).unlink()

        # Act
        code, said = run(packet, measure=measure)

        # Assert
        assert code == 0
        assert measure.calls == 0
        assert packet.with_name(COPY_NAME).read_bytes() == today
        assert not any("column fitting" in line for line in said)

    def test_a_layout_option_wins_too(self, packet: Path) -> None:
        """When --layout is given, run_large_print should not fit.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Arrange
        layout = packet.with_name("other.json")
        layout.write_text("{}", encoding="utf-8")
        measure = SimMeasure(rows=200)

        # Act
        run(packet, layout, measure=measure)

        # Assert
        assert measure.calls == 0

    def test_a_failed_render_leaves_the_unfitted_copy_with_a_note(self, packet: Path) -> None:
        """When the render fails, run_large_print should write the unfitted copy and say so.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Arrange
        run(packet)
        unfitted = packet.with_name(COPY_NAME).read_bytes()
        packet.with_name(COPY_NAME).unlink()

        # Act
        code, said = run(packet, measure=SimMeasure(rows=200, fail_at=1))

        # Assert
        assert code == 0
        assert packet.with_name(COPY_NAME).read_bytes() == unfitted
        at = said.index(f"column fitting, {COPY_NAME}:")
        assert said[at + 1] == "  column fitting was not done: simulated failure"

    def test_an_unknown_character_at_fit_time_leaves_the_unfitted_copy(self, packet: Path) -> None:
        """When fitting meets a character with no width, run_large_print should still write.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Arrange
        run(packet)
        unfitted = packet.with_name(COPY_NAME).read_bytes()
        packet.with_name(COPY_NAME).unlink()

        class Unmeasurable(SimMeasure):
            def __call__(self, document: Document) -> Measured:
                raise UnknownCharacterError("\U0001d11e")

        # Act
        code, said = run(packet, measure=Unmeasurable(rows=200))

        # Assert
        assert code == 0
        assert packet.with_name(COPY_NAME).read_bytes() == unfitted
        at = said.index(f"column fitting, {COPY_NAME}:")
        assert said[at + 1].startswith("  column fitting was not done: unexpected ")
        assert "UnknownCharacterError" in said[at + 1]

    def test_a_packet_the_copy_cannot_be_built_from_still_stops_with_a_measure(
        self, packet: Path
    ) -> None:
        """When the copy cannot be built, run_large_print should still refuse, fitting or not.

        Function under test: :func:`songsheets.commands.large_print.run_large_print`
        """
        # Arrange
        lines = (
            Line((Run("G", 12, bold=True),), 12, break_bold=True),
            Line((Run("Lorem \U0001d11e", 12),), 12),
        )
        packet.write_bytes(to_bytes(Document((Paragraph(lines),), PageSetup())))
        measure = SimMeasure(rows=200)

        # Act / Assert
        with pytest.raises(CommandError, match=PACKET_NAME):
            run(packet, measure=measure)
        assert measure.calls == 0
        assert not packet.with_name(COPY_NAME).exists()

    @pytest.mark.parametrize("error", [OSError("lorem"), RuntimeError("lorem")])
    def test_any_error_choosing_the_program_still_writes_the_copy(
        self,
        packet: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        no_page_count: None,
        real_chosen_measure: object,
        error: Exception,
    ) -> None:
        """When choosing the program raises any error, main should write the copy and warn once.

        Function under test: :func:`songsheets.cli.main`
        """

        # Arrange
        def broken() -> None:
            raise error

        monkeypatch.setattr(service_module, "pick_engine", broken)

        # Act
        code = cli.main(["large-print", str(packet)])

        # Assert
        assert code == 0
        err = capsys.readouterr().err
        assert err.count("column fitting") == 1
        assert f"column fitting was not done: unexpected {type(error).__name__}: lorem" in err
        assert packet.with_name(COPY_NAME).is_file()

    def test_no_fit_builds_the_unfitted_copy_without_choosing_a_program(
        self,
        packet: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        no_page_count: None,
    ) -> None:
        """When --no-fit is given, main should not choose a program and should build as before.

        Function under test: :func:`songsheets.cli.main`
        """

        # Arrange
        def refuse(warn: object) -> None:
            raise AssertionError("a program was chosen")

        monkeypatch.setattr(command, "chosen_measure", refuse)

        # Act
        code = cli.main(["large-print", str(packet), "--no-fit"])

        # Assert
        assert code == 0
        assert "column fitting" not in capsys.readouterr().err
        assert packet.with_name(COPY_NAME).is_file()

    def test_a_layout_file_beside_the_packet_chooses_no_program(
        self, packet: Path, monkeypatch: pytest.MonkeyPatch, no_page_count: None
    ) -> None:
        """When a layout file wins, main should not look for a program, so no warning shows.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        packet.with_name(LAYOUT_NAME).write_text("{}", encoding="utf-8")

        def refuse(warn: object) -> None:
            raise AssertionError("a program was chosen")

        monkeypatch.setattr(command, "chosen_measure", refuse)

        # Act
        code = cli.main(["large-print", str(packet)])

        # Assert
        assert code == 0

    def test_with_no_layout_file_main_chooses_a_program_and_fits(
        self,
        packet: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        no_page_count: None,
    ) -> None:
        """When no layout is found, main should fit with the program chosen.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange

        @contextmanager
        def chosen(warn: object) -> Iterator[tuple[SimMeasure, None]]:
            yield SimMeasure(rows=200), None

        monkeypatch.setattr(command, "chosen_measure", chosen)

        # Act
        code = cli.main(["large-print", str(packet)])

        # Assert
        assert code == 0
        assert (
            f"column fitting, {COPY_NAME} (1 render): nothing to change" in capsys.readouterr().err
        )
