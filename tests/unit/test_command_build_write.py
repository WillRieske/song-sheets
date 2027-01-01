"""Tests of `sheets build` from judging on: what it prints, writes and refuses."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import zipfile
from collections.abc import Iterator, Sequence
from dataclasses import replace
from pathlib import Path
from typing import NoReturn

import pytest

from songsheets import cli, files
from songsheets.commands import CommandError
from songsheets.commands import build as build_module
from songsheets.commands.build import (
    Judged,
    Planned,
    Request,
    State,
    find,
    judge,
    plan_sheets,
    run_build,
)
from songsheets.commands.sheet_names import SheetKind
from songsheets.docx_io import Footer, Line, Run, read_docx, to_bytes
from songsheets.profile import SONGS_ENV
from songsheets.render import RenderError
from tests.build_tree import SONG, NoDrawings, font_width_draw, write_song
from tests.compare_helpers import CHORD_LINE, last_chord_moved
from tests.docx_helpers import FIXTURES

pytestmark = pytest.mark.usefixtures("lorem_license")

KEYED = f"{SONG} - G.docx"
LYRICS = f"{SONG} - lyrics.docx"
LEGEND = "    added: in your file only; removed: in this build only"
SIX_LINES = (
    "{key: G}",
    "{start_of_verse: Verse 1}",
    "[G]Lorem ipsum",
    "Dolor sit",
    "Amet lorem",
    "Ipsum dolor",
    "Sit amet",
    "Lorem dolor",
    "{end_of_verse}",
)
"""A source with no road map and a verse of six lines, for the notes every build gives."""
SIX_NINE = (
    "{key: C}",
    "{start_of_verse: Verse 1}",
    "[G]Lorem ipsum [C69]dolor",
    "{end_of_verse}",
)
"""A source whose last chord is a 69 chord, so the wider ``6-9`` moves no other chord."""
SIX_NINE_CHARTS = pytest.mark.parametrize(
    ("options", "name", "chord"),
    [
        pytest.param({"keys": ("C",)}, f"{SONG} - C.docx", "C", id="keyed"),
        pytest.param({"numbers": True}, f"{SONG} - #.docx", "1", id="numbers"),
        pytest.param(
            {"keys": ("C",), "large_print": True},
            f"{SONG} - C (large print).docx",
            "C",
            id="large print",
        ),
    ],
)
"""Each kind of chart: the build's options, the chart's name and its 69 chord's root."""


def build(sample_songs: Path, **options: object) -> tuple[int, list[str]]:
    """Run ``build`` on ``SONG`` (or ``song=``); return the status and every line printed."""
    said: list[str] = []
    request = Request(song=options.pop("song", SONG), **options)  # type: ignore[arg-type]
    code = run_build(request, sample_songs, echo=said.append, draw=font_width_draw)
    return code, said


def plan_one(sample_songs: Path, **options: object) -> Planned:
    """Plan the one sheet asked of ``SONG`` (or ``song=``), as ``run_build`` does."""
    request = Request(song=options.pop("song", SONG), **options)  # type: ignore[arg-type]
    (sheet,) = plan_sheets(find(request, sample_songs), request, echo=lambda _: None)
    return sheet


def folder_state(folder: Path) -> dict[str, bytes]:
    """Return every file under ``folder`` and its bytes, to show nothing changed."""
    return {
        str(path.relative_to(folder)): path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def lines_of(path: Path) -> list[Line]:
    """Return the lines of the first paragraph of the sheet at ``path``."""
    return list(read_docx(path).paragraphs[0].lines)


def rewrite_first_paragraph(path: Path, lines: Sequence[Line]) -> None:
    """Save the sheet at ``path`` with its first paragraph's lines replaced by ``lines``."""
    document = read_docx(path)
    first = replace(document.paragraphs[0], lines=tuple(lines))
    path.write_bytes(to_bytes(replace(document, paragraphs=(first, *document.paragraphs[1:]))))


def respelled_6_9(path: Path) -> None:
    """Save the chart at ``path`` with its one ``69`` printed ``6-9``, as charts had it before."""
    lines = lines_of(path)
    found = [
        (i, j)
        for i, line in enumerate(lines)
        for j, run in enumerate(line.runs)
        if run.text == "69"
    ]
    ((index, place),) = found
    runs = list(lines[index].runs)
    runs[place] = replace(runs[place], text="6-9")
    lines[index] = replace(lines[index], runs=tuple(runs))
    rewrite_first_paragraph(path, lines)


def with_footer(path: Path) -> None:
    """Save the sheet at ``path`` with a page footer, which cannot be compared yet."""
    footer = Footer(center=(Run("Lorem", 8),), page_number_size=None)
    path.write_bytes(to_bytes(replace(read_docx(path), footer=footer)))


def last_chord_nudged(path: Path, index: int) -> None:
    """Move the last chord of line ``index`` right by one 2 pt bold space (0.56 pt)."""
    lines = lines_of(path)
    run = lines[index].runs[-1]
    runs = (
        replace(run, text=run.text[:-1]),
        replace(run, text=" ", size=2.0),
        replace(run, text=run.text[-1]),
    )
    lines[index] = replace(lines[index], runs=(*lines[index].runs[:-1], *runs))
    rewrite_first_paragraph(path, lines)


def never_drawn(path: Path) -> NoReturn:
    """Stand in for a drawing that must not be asked for."""
    raise AssertionError(f"{path.name} was drawn")


def render_fails(path: Path) -> NoReturn:
    """Stand in for a LibreOffice run that fails."""
    raise RenderError(f"{path.name}: LibreOffice failed")


class TestRunBuild:
    """Tests of :func:`songsheets.commands.build.run_build`."""

    def test_writes_each_sheet_and_prints_its_notes(self, sample_songs: Path) -> None:
        """When the targets are missing, run_build should write each and say so.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *SIX_LINES)

        # Act
        code, said = build(sample_songs, song="Lorem", keys=("G",), lyrics=True)

        # Assert
        assert code == 0
        assert said[0] == "Lorem/"
        assert "  Lorem - G.docx: written" in said
        assert "  Lorem - lyrics.docx: written" in said
        assert (sample_songs / "Lorem" / "Lorem - G.docx").is_file()
        assert any("road map" in line for line in said)  # D10: the missing road map is named
        assert "nothing was written" not in said

    @pytest.mark.parametrize(
        ("options", "name"),
        [
            ({"keys": ("G",)}, "Lorem Ipsum - G.docx"),
            ({"numbers": True}, "Lorem Ipsum - #.docx"),
            ({"lyrics": True}, "Lorem Ipsum - lyrics.docx"),
            ({"congregation": True}, "Lorem Ipsum - lyrics (congregation sheet).docx"),
            ({"lyrics": True, "skip": ("Verse 3",)}, "Lorem Ipsum - lyrics (no verse 3).docx"),
        ],
    )
    def test_names_in_a_folder_with_no_chart(
        self, sample_songs: Path, options: dict[str, object], name: str
    ) -> None:
        """When the folder holds no sheet, the files should be named from the folder.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange & Act
        code, _ = build(sample_songs, **options)

        # Assert
        assert code == 0
        assert (sample_songs / SONG / name).is_file()

    def test_skip_lists_the_dropped_section_and_leaves_the_source(self, sample_songs: Path) -> None:
        """When a section is skipped, the output should list it and the source stay the same.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        source = sample_songs / SONG / f"{SONG}.cho"
        before = source.read_bytes()

        # Act
        code, said = build(sample_songs, keys=("G",), skip=("Verse 3",))

        # Assert
        assert code == 0
        assert any("Verse 3" in line for line in said)
        assert source.read_bytes() == before

    def test_no_sheet_flag_lists_and_writes_nothing(self, sample_songs: Path) -> None:
        """When no sheet is asked for, run_build should list them and write nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        before = folder_state(sample_songs)

        # Act
        code, said = build(sample_songs, overwrite=True)

        # Assert
        assert code == 0
        assert said[0] == f"{SONG}: sheets this source can build"
        assert folder_state(sample_songs) == before

    def test_an_arrangement_is_written_in_its_version_subfolder(self, sample_songs: Path) -> None:
        """When an arrangement is built, its sheet should go beside its source.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        version = sample_songs / "Dolor Sit" / "Lorem version"
        write_song(
            sample_songs,
            "Dolor Sit/Lorem version",
            "{x_arrangement: blues}",
            "{key: G}",
            "{start_of_verse: Verse 1}",
            "[G]Lorem ipsum",
            "{end_of_verse}",
            name="blue",
        )

        # Act
        code, _ = build(sample_songs, song="Dolor Sit", arrangement="blues", keys=("G",))

        # Assert
        assert code == 0
        assert (version / "Dolor Sit - G (blues).docx").is_file()

    def test_the_same_file_is_left_alone(self, sample_songs: Path) -> None:
        """When the existing file is this build, run_build should say so and write nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",), lyrics=True)
        before = folder_state(sample_songs)

        # Act
        code, said = build(sample_songs, keys=("G",), lyrics=True)

        # Assert
        assert code == 0
        assert f"  {KEYED}: the same as the existing file; left alone" in said
        assert f"  {LYRICS}: the same as the existing file; left alone" in said
        assert folder_state(sample_songs) == before

    def test_a_moved_chord_stops_the_run_and_proposes_a_name(self, sample_songs: Path) -> None:
        """When one chord was moved by hand, run_build should name it and write nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        before = folder_state(sample_songs)

        # Act
        code, said = build(sample_songs, keys=("G",))

        # Assert
        assert code == 1
        start = f"  {KEYED}: the existing file differs from this build: 1 chord moved"
        assert any(line.startswith(start) for line in said)
        assert f'    to write this build beside it: --as "{SONG} - G (new).docx"' in said
        assert said[-1] == "nothing was written"
        assert folder_state(sample_songs) == before

    @SIX_NINE_CHARTS
    def test_a_chart_that_prints_6_9_stops_the_run(
        self, sample_songs: Path, options: dict[str, object], name: str, chord: str
    ) -> None:
        """When the existing chart prints 6-9 for 69, run_build should say so and write nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        write_song(sample_songs, SONG, *SIX_NINE)
        build(sample_songs, **options)
        respelled_6_9(sample_songs / SONG / name)
        before = folder_state(sample_songs)

        # Act
        code, said = build(sample_songs, **options)

        # Assert
        assert code == 1
        start = f"  {name}: the existing file differs from this build: "
        assert f"{start}1 chord added, 1 chord removed" in said
        assert LEGEND in said
        assert any(line.endswith(f": {chord}69 removed") for line in said)
        assert any(line.endswith(f": {chord}6-9 added") for line in said)
        assert said[-1] == "nothing was written"
        assert folder_state(sample_songs) == before

    def test_smaller_moves_are_not_listed_or_hinted_at(self, sample_songs: Path) -> None:
        """When a chord moved 3.34 pt and another 0.56 pt, only the larger move should print.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        last_chord_nudged(target, CHORD_LINE + 2)

        # Act
        code, said = build(sample_songs, keys=("G",))

        # Assert
        assert code == 1
        assert not any("not listed" in line or "--all" in line for line in said)
        assert any("3.3" in line for line in said)  # the larger move is named

    def test_a_format_change_alone_is_a_difference(self, sample_songs: Path) -> None:
        """When only the title's size differs, run_build should call the file different.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        lines = lines_of(target)
        lines[0] = replace(lines[0], runs=tuple(replace(run, size=15) for run in lines[0].runs))
        rewrite_first_paragraph(target, lines)

        # Act
        code, said = build(sample_songs, keys=("G",))

        # Assert
        assert code == 1
        head = f"  {KEYED}: the existing file differs from this build: "
        assert head + "the words and chords are the same; the formatting differs" in said
        assert any(line.startswith("    line 1: bold 15 pt") for line in said)

    def test_a_changed_line_prints_no_legend(self, sample_songs: Path) -> None:
        """When a lyrics sheet's line was edited, the difference should name it, two words at most.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, lyrics=True)
        target = sample_songs / SONG / LYRICS
        lines = lines_of(target)
        lines[4] = replace(lines[4], runs=(Run("Lorem mutatum est hic", 14),))
        rewrite_first_paragraph(target, lines)

        # Act
        code, said = build(sample_songs, lyrics=True)

        # Assert
        assert code == 1
        changed = [line for line in said if line.endswith(": the line changed")]
        assert changed and len(changed[0].split("(")[1].split(")")[0].split()) <= 2
        assert LEGEND not in said

    def test_a_changed_line_whose_words_are_not_listed_is_still_printed(
        self, sample_songs: Path
    ) -> None:
        """When a lyric starts with "not listed", its changed line should still be printed.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        write_song(
            sample_songs,
            "Lorem",
            "{start_of_verse: Verse 1}",
            "not listed dolor sit",
            "{end_of_verse}",
        )
        build(sample_songs, song="Lorem", lyrics=True)
        target = sample_songs / "Lorem" / "Lorem - lyrics.docx"
        lines = lines_of(target)
        index = next(
            i for i, line in enumerate(lines) if any("not listed" in run.text for run in line.runs)
        )
        lines[index] = replace(lines[index], runs=(Run("not listed mutatum est", 14),))
        rewrite_first_paragraph(target, lines)

        # Act
        code, said = build(sample_songs, song="Lorem", lyrics=True)

        # Assert
        assert code == 1
        assert any("(not listed)" in line and "the line changed" in line for line in said)

    def test_an_added_line_prints_the_legend_before_the_detail(self, sample_songs: Path) -> None:
        """When the existing file has an extra line, the legend should come before the detail.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, lyrics=True)
        target = sample_songs / SONG / LYRICS
        lines = lines_of(target)
        extra = replace(lines[4], runs=(Run("Lorem additum", 14),))
        rewrite_first_paragraph(target, [*lines[:5], extra, *lines[5:]])

        # Act
        code, said = build(sample_songs, lyrics=True)

        # Assert
        assert code == 1
        first_detail = next(i for i, line in enumerate(said) if line.startswith("    line "))
        assert LEGEND in said
        assert said.index(LEGEND) < first_detail

    def test_the_difference_is_capped_at_twelve_lines(self, sample_songs: Path) -> None:
        """When more than twelve lines differ, run_build should print twelve and count the rest.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, lyrics=True)
        target = sample_songs / SONG / LYRICS
        lines = [
            replace(line, runs=(Run(f"Lorem {index}", 14),))
            if index >= 3 and any(run.text.strip() for run in line.runs)
            else line
            for index, line in enumerate(lines_of(target))
        ]
        rewrite_first_paragraph(target, lines)

        # Act
        code, said = build(sample_songs, lyrics=True)

        # Assert
        assert code == 1
        detail = [line for line in said if line.startswith("    line ")]
        assert len(detail) == 12
        assert any(line.startswith("    and ") and line.endswith(" more") for line in said)

    def test_one_stopped_sheet_stops_the_whole_run(self, sample_songs: Path) -> None:
        """When one of two sheets differs, run_build should write neither.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        before = folder_state(sample_songs)

        # Act
        code, said = build(sample_songs, keys=("G",), numbers=True)

        # Assert
        assert code == 1
        assert not (sample_songs / SONG / f"{SONG} - #.docx").exists()
        assert folder_state(sample_songs) == before
        assert said[-1] == "nothing was written"

    def test_a_sheet_that_cannot_be_judged_stops_before_any_is_written(
        self, sample_songs: Path
    ) -> None:
        """When a later sheet cannot be compared, run_build should write no earlier sheet.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        (sample_songs / SONG / f"{SONG} - #.docx").write_bytes(b"not a Word file")

        # Act & Assert
        with pytest.raises(CommandError, match="to write this build beside it"):
            build(sample_songs, keys=("G",), numbers=True)
        assert not (sample_songs / SONG / KEYED).exists()

    def test_a_lyrics_sheet_compose_refuses_leaves_the_charts_unwritten(
        self, sample_songs: Path
    ) -> None:
        """When a lyrics sheet cannot be built, run_build should write no chart either.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        write_song(sample_songs, "Lorem", "{key: G}", "{x_roadmap: V1-C9}", *SIX_LINES[1:])

        # Act & Assert
        with pytest.raises(CommandError, match=r"^slide lyrics sheet: road map token C9"):
            build(sample_songs, song="Lorem", keys=("G",), lyrics=True)
        assert not (sample_songs / "Lorem" / "Lorem - G.docx").exists()

    def test_a_chart_that_cannot_be_compared_points_at_as(self, sample_songs: Path) -> None:
        """When the existing chart has a footer, run_build should stop and suggest --as.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        with_footer(sample_songs / SONG / KEYED)
        before = folder_state(sample_songs)

        # Act & Assert
        with pytest.raises(
            CommandError,
            match=r"page footer cannot be compared yet; to write this build beside it: "
            r'--as "Lorem Ipsum - G \(new\)\.docx"',
        ):
            build(sample_songs, keys=("G",))
        assert folder_state(sample_songs) == before

    def test_a_file_that_is_not_a_word_file(self, sample_songs: Path) -> None:
        """When the target is not a Word file, run_build should stop and suggest --as.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        (sample_songs / SONG / KEYED).write_bytes(b"not a Word file")

        # Act & Assert
        with pytest.raises(CommandError, match=r'to write this build beside it: --as "'):
            build(sample_songs, keys=("G",))

    def test_as_beside_a_file_that_cannot_be_compared_writes(self, sample_songs: Path) -> None:
        """When --as is given, the usual target should never be read.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        (sample_songs / SONG / KEYED).write_bytes(b"not a Word file")

        # Act
        code, _ = build(sample_songs, keys=("G",), as_name=f"{SONG} - G (new).docx")

        # Assert
        assert code == 0
        assert (sample_songs / SONG / f"{SONG} - G (new).docx").is_file()
        assert (sample_songs / SONG / KEYED).read_bytes() == b"not a Word file"

    def test_a_lock_beside_the_as_target_stops_the_run(self, sample_songs: Path) -> None:
        """When a lock file sits beside the --as target, run_build should write nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        name = f"{SONG} - G (new).docx"
        (sample_songs / SONG / f".~lock.{name}#").write_text("x", encoding="utf-8")

        # Act
        code, said = build(sample_songs, keys=("G",), as_name=name)

        # Assert
        assert code == 1
        assert said[-1] == "nothing was written"
        assert not (sample_songs / SONG / name).exists()

    def test_a_pre_toolkit_sample_is_compared(self, sample_songs: Path) -> None:
        """When the existing chart is the hand-made Template sample, it should be compared.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        target = sample_songs / SONG / KEYED
        target.write_bytes((FIXTURES / "lorem-sample-keyed.docx").read_bytes())
        before = target.read_bytes()

        # Act
        code, said = build(sample_songs, keys=("G",))

        # Assert
        assert code == 1
        assert any(
            line.startswith(f"  {KEYED}: the existing file differs from this build:")
            for line in said
        )
        assert target.read_bytes() == before

    def test_proposed_names_count_up_and_warn(self, sample_songs: Path) -> None:
        """When (new) is taken, run_build should propose (new 2) and warn about the copies.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        (sample_songs / SONG / f"{SONG} - G (new).docx").write_bytes(b"")

        # Act
        code, said = build(sample_songs, keys=("G",))

        # Assert
        assert code == 1
        assert f'    to write this build beside it: --as "{SONG} - G (new 2).docx"' in said
        assert any("tidying" in line for line in said)

    def test_each_sheets_notes_are_printed_under_it(self, sample_songs: Path) -> None:
        """When one sheet is the same and one differs, each should print its build's notes.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *SIX_LINES)
        build(sample_songs, song="Lorem", lyrics=True, congregation=True)
        target = sample_songs / "Lorem" / "Lorem - lyrics (congregation sheet).docx"
        lines = lines_of(target)
        lines[4] = replace(lines[4], runs=(Run("Lorem mutatum est hic", 14),))
        rewrite_first_paragraph(target, lines)

        # Act
        code, said = build(sample_songs, song="Lorem", lyrics=True, congregation=True)

        # Assert
        assert code == 1
        assert "  Lorem - lyrics.docx: the same as the existing file; left alone" in said
        assert sum("road map" in line for line in said) == 2  # the note under each sheet

    def test_a_lock_beside_a_missing_target_stops_the_run(self, sample_songs: Path) -> None:
        """When a lock file sits beside a target to be written, run_build should stop.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        lock = sample_songs / SONG / f".~lock.{KEYED}#"
        lock.write_text("x", encoding="utf-8")

        # Act
        code, said = build(sample_songs, keys=("G",), numbers=True)

        # Assert
        assert code == 1
        assert said[-1] == "nothing was written"
        assert any(lock.name in line for line in said)
        assert not any(f"{KEYED}: {KEYED}" in line for line in said)  # the name is said once
        assert lock.exists()
        assert not (sample_songs / SONG / KEYED).exists()
        assert not (sample_songs / SONG / f"{SONG} - #.docx").exists()  # the free sheet too

    def test_a_lock_for_another_chart_does_not_stop_it(self, sample_songs: Path) -> None:
        """When the lock belongs to another file, run_build should write.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        (sample_songs / SONG / f".~lock.{SONG} - #.docx#").write_text("x", encoding="utf-8")

        # Act
        code, _ = build(sample_songs, keys=("G",))

        # Assert
        assert code == 0

    def test_a_same_target_with_a_lock_or_read_only_is_left_alone(self, sample_songs: Path) -> None:
        """When a target is the same, its lock or Read-only flag should not stop the run.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        (sample_songs / SONG / f".~lock.{KEYED}#").write_text("x", encoding="utf-8")
        target.chmod(stat.S_IREAD)

        try:
            # Act
            code, said = build(sample_songs, keys=("G",), overwrite=True)
        finally:
            target.chmod(stat.S_IREAD | stat.S_IWRITE)

        # Assert
        assert code == 0
        assert f"  {KEYED}: the same as the existing file; left alone" in said

    def test_overwrite_with_everything_the_same_makes_no_backup(self, sample_songs: Path) -> None:
        """When everything is the same, --overwrite should write and back up nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))

        # Act
        code, _ = build(sample_songs, keys=("G",), overwrite=True)

        # Assert
        assert code == 0
        assert not (sample_songs / SONG / "_backups").exists()

    def test_overwrite_prints_the_difference_then_backs_up_and_replaces(
        self, sample_songs: Path
    ) -> None:
        """When a chart differs, --overwrite should print how, back it up, then replace it.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        edited = target.read_bytes()

        # Act
        code, said = build(sample_songs, keys=("G",), overwrite=True)

        # Assert
        assert code == 0
        backups = list((sample_songs / SONG / "_backups").iterdir())
        assert len(backups) == 1 and backups[0].read_bytes() == edited
        assert target.read_bytes() != edited
        difference = next(i for i, line in enumerate(said) if "differs from this build" in line)
        replaced = next(
            i for i, line in enumerate(said) if "replaced; the old file is in _backups as" in line
        )
        assert difference < replaced
        assert not any("--as" in line for line in said)

    @SIX_NINE_CHARTS
    def test_overwrite_replaces_a_chart_that_prints_6_9(
        self, sample_songs: Path, options: dict[str, object], name: str, chord: str
    ) -> None:
        """When the existing chart prints 6-9 for 69, --overwrite should back it up and replace it.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        write_song(sample_songs, SONG, *SIX_NINE)
        build(sample_songs, **options)
        target = sample_songs / SONG / name
        built = target.read_bytes()
        respelled_6_9(target)
        old = target.read_bytes()

        # Act
        code, first = build(sample_songs, **options, overwrite=True)
        again, said = build(sample_songs, **options, overwrite=True)

        # Assert
        assert (code, again) == (0, 0)
        assert any(line.endswith(f": {chord}6-9 added") for line in first)
        assert target.read_bytes() == built
        backups = list((sample_songs / SONG / "_backups").iterdir())
        assert [backup.read_bytes() for backup in backups] == [old]
        assert f"  {name}: the same as the existing file; left alone" in said

    def test_overwrite_a_read_only_target_stops_before_any_write(self, sample_songs: Path) -> None:
        """When a differing target is Read-only, --overwrite should stop with nothing written.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        target.chmod(stat.S_IREAD)
        before = folder_state(sample_songs)

        try:
            # Act
            code, said = build(sample_songs, keys=("G",), numbers=True, overwrite=True)
        finally:
            target.chmod(stat.S_IREAD | stat.S_IWRITE)

        # Assert
        assert code == 1
        assert said[-1] == "nothing was written"
        assert folder_state(sample_songs) == before

    def test_overwrite_with_backups_a_file_stops(self, sample_songs: Path) -> None:
        """When _backups is a file, --overwrite should stop; the chart's bytes unchanged.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        (sample_songs / SONG / "_backups").write_bytes(b"")
        before = target.read_bytes()

        # Act
        code, said = build(sample_songs, keys=("G",), numbers=True, overwrite=True)

        # Assert
        assert code == 1
        assert said[-1] == "nothing was written"
        assert target.read_bytes() == before
        assert not list((sample_songs / SONG).glob("*.tmp*"))
        assert not (sample_songs / SONG / f"{SONG} - #.docx").exists()  # the free sheet too

    def test_overwrite_with_a_lock_beside_the_chart_makes_no_backup(
        self, sample_songs: Path
    ) -> None:
        """When a lock sits beside a differing chart, --overwrite should refuse as without it.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        (sample_songs / SONG / f".~lock.{KEYED}#").write_text("x", encoding="utf-8")
        before = target.read_bytes()

        # Act
        code, said = build(sample_songs, keys=("G",), numbers=True, overwrite=True)

        # Assert
        assert code == 1
        assert said[-1] == "nothing was written"
        assert target.read_bytes() == before
        assert not (sample_songs / SONG / "_backups").exists()
        assert not (sample_songs / SONG / f"{SONG} - #.docx").exists()  # the free sheet too

    def test_a_write_that_fails_says_what_was_written(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the second write fails, run_build should name what was and was not written.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        real = files.write_new
        calls: list[Path] = []

        def failing(target: Path, data: bytes) -> None:
            calls.append(target)
            if len(calls) == 2:
                raise files.WriteError(f"could not write {target.name}: disk full")
            real(target, data)

        monkeypatch.setattr(files, "write_new", failing)

        # Act
        code, said = build(sample_songs, keys=("G",), numbers=True)

        # Assert
        assert code == 1
        assert f"already written in this run: {KEYED}" in said
        assert f"not written: {SONG} - #.docx" in said

    def test_a_replace_that_fails_says_what_was_written(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the second replace fails, run_build should name what was and was not replaced.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",), numbers=True)
        last_chord_moved(sample_songs / SONG / KEYED, sample_songs / SONG / KEYED)
        numbers_path = sample_songs / SONG / f"{SONG} - #.docx"
        title = lines_of(numbers_path)
        title[0] = replace(title[0], runs=tuple(replace(run, size=15) for run in title[0].runs))
        rewrite_first_paragraph(numbers_path, title)
        real = files.replace_with_backup
        calls: list[Path] = []

        def failing(target: Path, data: bytes, *, expected: bytes | None) -> Path | None:
            calls.append(target)
            if len(calls) == 2:
                raise files.WriteError(f"could not replace {target.name}: disk full")
            return real(target, data, expected=expected)

        monkeypatch.setattr(files, "replace_with_backup", failing)

        # Act
        code, said = build(sample_songs, keys=("G",), numbers=True, overwrite=True)

        # Assert
        assert code == 1
        assert f"already written in this run: {KEYED}" in said
        assert f"not written: {SONG} - #.docx" in said

    def test_a_lock_that_cannot_be_looked_for_stops_the_run(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the folder cannot be searched for lock files, run_build should refuse.

        Function under test: :func:`songsheets.commands.build.run_build`
        """

        # Arrange
        def failing(target: Path) -> Path | None:
            raise PermissionError(13, "Permission denied", str(target))

        monkeypatch.setattr(files, "find_lock", failing)
        before = folder_state(sample_songs)

        # Act
        with pytest.raises(CommandError, match="could not look for lock files: Permission denied"):
            build(sample_songs, keys=("G",))

        # Assert
        assert folder_state(sample_songs) == before

    def test_a_free_name_that_cannot_be_looked_for_stops_the_run(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the folder cannot be searched for a free (new) name, run_build should refuse.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)

        def failing(target: Path) -> files.ProposedName:
            raise PermissionError(13, "Permission denied", str(target))

        monkeypatch.setattr(files, "proposed_name", failing)
        before = folder_state(sample_songs)

        # Act
        with pytest.raises(CommandError, match="could not look for a free name: Permission"):
            build(sample_songs, keys=("G",))

        # Assert
        assert folder_state(sample_songs) == before

    def test_a_folder_that_cannot_be_listed_stops_the_run(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the song folder cannot be listed, run_build should refuse and write nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """

        # Arrange
        def failing(folder: Path, found: Path) -> str:
            raise PermissionError(13, "Permission denied", str(folder))

        monkeypatch.setattr(build_module, "name_start", failing)
        before = folder_state(sample_songs)

        # Act
        with pytest.raises(CommandError, match="the folder cannot be listed: Permission denied"):
            build(sample_songs, keys=("G",))

        # Assert
        assert folder_state(sample_songs) == before

    def test_an_arrangement_with_parentheses_is_refused_before_anything_is_written(
        self, sample_songs: Path
    ) -> None:
        """When the arrangement holds parentheses, run_build should refuse and name it.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        write_song(sample_songs, "Lorem", "{x_arrangement: Karen (alt)}", *SIX_LINES)
        before = folder_state(sample_songs)

        # Act
        with pytest.raises(CommandError) as refused:
            build(sample_songs, song="Lorem", keys=("G",), numbers=True)

        # Assert
        assert "Karen (alt)" in str(refused.value)
        assert "rename the arrangement in the song source" in str(refused.value)
        assert folder_state(sample_songs) == before

    def test_a_skip_name_with_parentheses_is_refused_before_anything_is_written(
        self, sample_songs: Path
    ) -> None:
        """When --skip names a section label holding parentheses, run_build should refuse it.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        write_song(
            sample_songs,
            "Lorem",
            "{key: G}",
            "{start_of_verse: Verse 1}",
            "[G]Lorem ipsum",
            "{end_of_verse}",
            "{start_of_chorus: Chorus (alt)}",
            "[C]Dolor sit",
            "{end_of_chorus}",
        )
        before = folder_state(sample_songs)

        # Act
        with pytest.raises(CommandError) as refused:
            build(sample_songs, song="Lorem", keys=("G",), numbers=True, skip=("Chorus (alt)",))

        # Assert
        assert "--skip 'Chorus (alt)'" in str(refused.value)
        assert "cannot carry" in str(refused.value)
        assert folder_state(sample_songs) == before

    def test_an_arrangement_windows_cannot_hold_is_refused_before_anything_is_written(
        self, sample_songs: Path
    ) -> None:
        """When the built name holds a character Windows refuses, run_build should refuse.

        The first sheet is a name that would have been fine; nothing is written for it.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        write_song(sample_songs, "Lorem", "{x_arrangement: a:b}", *SIX_LINES)
        before = folder_state(sample_songs)

        # Act
        with pytest.raises(CommandError) as refused:
            build(sample_songs, song="Lorem", numbers=True, keys=("G",))

        # Assert
        assert "'a:b'" in str(refused.value)
        assert "a character Windows does not allow" in str(refused.value)
        assert folder_state(sample_songs) == before

    def test_a_file_changed_since_it_was_judged_is_not_replaced(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the target changes after it was judged, run_build should not replace it.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        real = build_module.judge

        def judge_then_edit(planned: Planned, *, overwrite: bool, draw: object) -> object:
            judged = real(planned, overwrite=overwrite, draw=draw)  # type: ignore[arg-type]
            planned.target.write_bytes(b"saved by someone else meanwhile")
            return judged

        monkeypatch.setattr(build_module, "judge", judge_then_edit)

        # Act
        code, said = build(sample_songs, keys=("G",), overwrite=True)

        # Assert
        assert code == 1
        assert "already written in this run: none" in said
        assert target.read_bytes() == b"saved by someone else meanwhile"

    def test_a_target_that_became_the_same_is_left_alone(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the target becomes this build after it was judged, it should be left alone.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        real = build_module.judge

        def judge_then_match(planned: Planned, *, overwrite: bool, draw: object) -> object:
            judged = real(planned, overwrite=overwrite, draw=draw)  # type: ignore[arg-type]
            planned.target.write_bytes(planned.data)
            return judged

        monkeypatch.setattr(build_module, "judge", judge_then_match)

        # Act
        code, said = build(sample_songs, keys=("G",), overwrite=True)

        # Assert
        assert code == 0
        assert f"  {KEYED}: the same as the existing file; left alone" in said
        assert not (sample_songs / SONG / "_backups").exists()


class TestJudge:
    """Tests of :func:`songsheets.commands.build.judge`."""

    def test_a_missing_target_is_missing(self, sample_songs: Path) -> None:
        """When the target does not exist, judge should call it missing.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        sheet = plan_one(sample_songs, keys=("G",))

        # Act
        judged = judge(sheet, overwrite=False, draw=font_width_draw)

        # Assert
        assert judged.state is State.MISSING

    def test_a_lock_beside_a_missing_target_blocks_it(self, sample_songs: Path) -> None:
        """When a lock sits beside a missing target, judge should block it with the reason.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        (sample_songs / SONG / f".~lock.{KEYED}#").write_text("x", encoding="utf-8")
        sheet = plan_one(sample_songs, keys=("G",))

        # Act
        judged = judge(sheet, overwrite=False, draw=font_width_draw)

        # Assert
        assert judged.state is State.BLOCKED
        assert judged.reason is not None

    def test_the_same_bytes_are_the_same(self, sample_songs: Path) -> None:
        """When the existing file is this build, judge should call it the same.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        sheet = plan_one(sample_songs, keys=("G",))

        # Act
        judged = judge(sheet, overwrite=False, draw=never_drawn)

        # Assert
        assert judged.state is State.SAME
        assert judged.difference is None

    def test_a_differing_file_is_different_and_proposes_a_name(self, sample_songs: Path) -> None:
        """When the existing file differs, judge should keep its bytes and propose a name.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        sheet = plan_one(sample_songs, keys=("G",))

        # Act
        judged = judge(sheet, overwrite=False, draw=font_width_draw)

        # Assert
        assert judged.state is State.DIFFERENT
        assert judged.difference is not None
        assert judged.existing == target.read_bytes()
        assert judged.proposed is not None
        assert judged.proposed.name == f"{SONG} - G (new).docx"

    def test_overwrite_proposes_no_name(self, sample_songs: Path) -> None:
        """When --overwrite is given, judge should not ask for a (new) name.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        last_chord_moved(sample_songs / SONG / KEYED, sample_songs / SONG / KEYED)
        sheet = plan_one(sample_songs, keys=("G",))

        # Act
        judged = judge(sheet, overwrite=True, draw=font_width_draw)

        # Assert
        assert judged.state is State.DIFFERENT
        assert judged.proposed is None

    def test_overwrite_with_a_lock_or_read_only_target_is_blocked(self, sample_songs: Path) -> None:
        """When a differing target has a lock or is Read-only, --overwrite should block it.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        build(sample_songs, keys=("G",), numbers=True)
        last_chord_moved(sample_songs / SONG / KEYED, sample_songs / SONG / KEYED)
        numbers_path = sample_songs / SONG / f"{SONG} - #.docx"
        title = lines_of(numbers_path)
        title[0] = replace(title[0], runs=tuple(replace(run, size=15) for run in title[0].runs))
        rewrite_first_paragraph(numbers_path, title)
        (sample_songs / SONG / f".~lock.{KEYED}#").write_text("x", encoding="utf-8")
        numbers = sample_songs / SONG / f"{SONG} - #.docx"
        numbers.chmod(stat.S_IREAD)

        try:
            # Act
            locked = judge(
                plan_one(sample_songs, keys=("G",)), overwrite=True, draw=font_width_draw
            )
            read_only = judge(
                plan_one(sample_songs, numbers=True), overwrite=True, draw=font_width_draw
            )
        finally:
            numbers.chmod(stat.S_IREAD | stat.S_IWRITE)

        # Assert
        assert (locked.state, read_only.state) == (State.BLOCKED, State.BLOCKED)
        assert locked.reason is not None and read_only.reason is not None

    def test_a_target_that_cannot_be_read_stops(self, sample_songs: Path) -> None:
        """When the target is a folder, judge should stop and say it cannot be read.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        (sample_songs / SONG / KEYED).mkdir()
        sheet = plan_one(sample_songs, keys=("G",))

        # Act & Assert
        with pytest.raises(CommandError, match="cannot be read"):
            judge(sheet, overwrite=False, draw=font_width_draw)

    def test_a_file_over_the_size_limit_is_not_read(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the target is larger than the limit, judge should refuse it before reading.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        monkeypatch.setattr(build_module, "MAX_FILE_BYTES", 10)
        (sample_songs / SONG / KEYED).write_bytes(b"x" * 11)
        sheet = plan_one(sample_songs, keys=("G",))

        # Act & Assert
        with pytest.raises(CommandError, match=r"larger than 10 bytes.*to write this build"):
            judge(sheet, overwrite=False, draw=never_drawn)

    def test_a_footer_is_refused_before_anything_is_drawn(self, sample_songs: Path) -> None:
        """When the existing chart has a footer, judge should refuse it without drawing.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        with_footer(sample_songs / SONG / KEYED)
        sheet = plan_one(sample_songs, keys=("G",))

        # Act & Assert
        with pytest.raises(CommandError, match="page footer cannot be compared yet; to write"):
            judge(sheet, overwrite=False, draw=never_drawn)

    def test_a_drawing_that_fails_says_to_repair_libreoffice(self, sample_songs: Path) -> None:
        """When LibreOffice or Ghostscript fails, judge should say so and change nothing.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        last_chord_moved(sample_songs / SONG / KEYED, sample_songs / SONG / KEYED)
        sheet = plan_one(sample_songs, keys=("G",))
        before = folder_state(sample_songs)

        # Act & Assert
        with pytest.raises(CommandError, match="LibreOffice and Ghostscript"):
            judge(sheet, overwrite=False, draw=render_fails)
        assert folder_state(sample_songs) == before

    def test_no_free_new_name_stops(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When no (new N) name is free, judge should stop and say to tidy the copies.

        Function under test: :func:`songsheets.commands.build.judge`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        last_chord_moved(sample_songs / SONG / KEYED, sample_songs / SONG / KEYED)
        sheet = plan_one(sample_songs, keys=("G",))

        def no_name(target: Path) -> NoReturn:
            raise files.FileSafetyError(f"{target.name}: no free (new N) name")

        monkeypatch.setattr(files, "proposed_name", no_name)

        # Act & Assert
        with pytest.raises(CommandError, match=r"tidy the \(new\) copies"):
            judge(sheet, overwrite=False, draw=font_width_draw)


class TestWrite:
    """Tests of :func:`songsheets.commands.build._write`."""

    def test_a_blocked_sheet_is_never_replaced(self, sample_songs: Path) -> None:
        """When the sheet was judged blocked, _write should refuse and leave the file alone.

        Function under test: :func:`songsheets.commands.build._write`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        before = target.read_bytes()
        judged = replace(
            judge(plan_one(sample_songs, keys=("G",)), overwrite=True, draw=font_width_draw),
            state=State.BLOCKED,
        )

        # Act
        with pytest.raises(files.FileSafetyError, match="not replaced"):
            build_module._write(judged)

        # Assert
        assert target.read_bytes() == before
        assert not (sample_songs / SONG / "_backups").exists()

    def test_a_different_sheet_without_its_bytes_is_never_replaced(
        self, sample_songs: Path
    ) -> None:
        """When a different sheet has no existing bytes, _write should refuse to replace it.

        Function under test: :func:`songsheets.commands.build._write`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        before = target.read_bytes()
        judged = replace(
            judge(plan_one(sample_songs, keys=("G",)), overwrite=True, draw=font_width_draw),
            existing=None,
        )

        # Act
        with pytest.raises(files.FileSafetyError, match="not replaced"):
            build_module._write(judged)

        # Assert
        assert target.read_bytes() == before
        assert not (sample_songs / SONG / "_backups").exists()


class TestCommandLine:
    """``sheets build`` through :func:`songsheets.cli.main`."""

    def test_build_is_registered_right_after_check(self) -> None:
        """When the commands are listed, build should come right after check.

        Function under test: :data:`songsheets.cli.COMMANDS`
        """
        # Arrange
        names = [command.name for command in cli.COMMANDS]

        # Act & Assert
        assert names.index("build") == names.index("check") + 1

    def test_the_command_runs_and_refuses_large_print_with_lyrics(
        self,
        sample_songs: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When run from the command line, build should write, and refuse --large-print with lyrics.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.setenv(SONGS_ENV, str(sample_songs))
        monkeypatch.setattr("songsheets.commands.build.Drawings", NoDrawings)

        # Act
        written = cli.main(["build", SONG, "--key", "G", "--lyrics"])
        refused = cli.main(["build", SONG, "--key", "G", "--lyrics", "--large-print"])

        # Assert
        assert written == 0
        assert refused == 1
        error = capsys.readouterr().err
        assert "sheets build: --large-print: large print is for charts only" in error
        assert (sample_songs / SONG / KEYED).is_file()

    def test_options_are_refused_before_the_songs_folder_is_read(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the options are wrong and no Songs folder is set, the options should be named.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.delenv(SONGS_ENV, raising=False)

        # Act
        code = cli.main(["build", SONG, "--large-print"])

        # Assert
        assert code == 1
        assert "--large-print" in capsys.readouterr().err

    def test_skip_and_key_are_split_at_commas(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When --skip and --key hold commas, each part should be one name or key.

        Empty parts are dropped from both, so ``--key G,`` is one key.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.setenv(SONGS_ENV, str(sample_songs))
        monkeypatch.setattr("songsheets.commands.build.Drawings", NoDrawings)

        # Act
        code = cli.main(["build", SONG, "--key", "G,", "--skip", "Verse 2, Verse 3,"])

        # Assert
        assert code == 0
        assert (sample_songs / SONG / f"{SONG} - G (no verse 2, no verse 3).docx").is_file()

    def test_an_empty_key_is_refused(
        self,
        sample_songs: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When --key is empty, build should ask for a key.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.setenv(SONGS_ENV, str(sample_songs))

        # Act
        code = cli.main(["build", SONG, "--key", ""])

        # Assert
        assert code == 1
        assert "sheets build: --key: give a key" in capsys.readouterr().err

    def test_a_songs_folder_that_is_not_set_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the options are fine and no Songs folder is set, build should say so.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.delenv(SONGS_ENV, raising=False)

        # Act
        code = cli.main(["build", SONG, "--key", "G"])

        # Assert
        assert code == 1
        assert "the Songs folder is not set" in capsys.readouterr().err


PPT_LYRICS = f"{SONG} - PPT lyrics.docx"
CONGREGATION = f"{SONG} - lyrics (congregation sheet).docx"


def sheet_bytes(sample_songs: Path, **options: object) -> bytes:
    """Build the one lyrics sheet asked, return its bytes and delete the file it wrote.

    ``congregation=True`` reads ``CONGREGATION``; otherwise the sheet is ``LYRICS``.
    """
    build(sample_songs, **options)
    name = CONGREGATION if options.get("congregation") else LYRICS
    written = sample_songs / SONG / name
    data = written.read_bytes()
    written.unlink()
    return data


class TestOlderFolders:
    """Tests of :func:`songsheets.commands.build.run_build` in an older folder (B13)."""

    def older_folder(
        self, sample_songs: Path, *, slide: bytes, plain: bytes | None, ppt_name: str = PPT_LYRICS
    ) -> Path:
        """Put a PPT lyrics sheet (and a plain lyrics sheet) holding the bytes in the folder."""
        folder = sample_songs / SONG
        (folder / ppt_name).write_bytes(slide)
        if plain is not None:
            (folder / LYRICS).write_bytes(plain)
        return folder

    def test_a_slide_sheet_is_compared_with_the_ppt_lyrics_file(self, sample_songs: Path) -> None:
        """When the PPT lyrics file is this build, run_build should leave everything alone.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        slide = sheet_bytes(sample_songs, lyrics=True)
        congregation = sheet_bytes(sample_songs, congregation=True)
        self.older_folder(sample_songs, slide=slide, plain=congregation)
        before = folder_state(sample_songs)

        # Act
        code, said = build(sample_songs, lyrics=True)

        # Assert
        assert code == 0
        assert f"  {PPT_LYRICS}: the same as the existing file; left alone" in said
        assert folder_state(sample_songs) == before

    def test_a_different_ppt_lyrics_file_proposes_its_new_name(self, sample_songs: Path) -> None:
        """When the PPT lyrics file differs, run_build should propose its (new) name only.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        slide = sheet_bytes(sample_songs, lyrics=True)
        congregation = sheet_bytes(sample_songs, congregation=True)
        self.older_folder(sample_songs, slide=congregation, plain=slide)
        before = folder_state(sample_songs)

        # Act
        code, said = build(sample_songs, lyrics=True)

        # Assert
        assert code == 1
        assert any(line.startswith(f"  {PPT_LYRICS}: the existing file differs") for line in said)
        assert f'    to write this build beside it: --as "{SONG} - PPT lyrics (new).docx"' in said
        assert folder_state(sample_songs) == before

    def test_notes_with_no_matching_file_write_a_ppt_lyrics_name(self, sample_songs: Path) -> None:
        """When no PPT lyrics file has the notes asked, run_build should write one.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        slide = sheet_bytes(sample_songs, lyrics=True)
        folder = self.older_folder(sample_songs, slide=slide, plain=None)
        written = f"{SONG} - PPT lyrics (no verse 3).docx"

        # Act
        code, said = build(sample_songs, lyrics=True, skip=("Verse 3",))

        # Assert
        assert code == 0
        assert f"  {written}: written" in said
        assert sorted(path.name for path in folder.glob("*lyrics*")) == sorted(
            [PPT_LYRICS, written]
        )

    def test_a_congregation_sheet_is_compared_with_the_plain_lyrics_file(
        self, sample_songs: Path
    ) -> None:
        """When the plain lyrics file is the congregation build, run_build should leave it alone.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        slide = sheet_bytes(sample_songs, lyrics=True)
        congregation = sheet_bytes(sample_songs, congregation=True)
        self.older_folder(sample_songs, slide=slide, plain=congregation)
        before = folder_state(sample_songs)

        # Act
        code, said = build(sample_songs, congregation=True)

        # Assert
        assert code == 0
        assert f"  {LYRICS}: the same as the existing file; left alone" in said
        assert folder_state(sample_songs) == before

    def test_a_congregation_sheet_with_no_plain_file_gets_its_usual_name(
        self, sample_songs: Path
    ) -> None:
        """When there is no plain lyrics file, run_build should write the congregation name.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        slide = sheet_bytes(sample_songs, lyrics=True)
        folder = self.older_folder(sample_songs, slide=slide, plain=None)

        # Act
        code, said = build(sample_songs, congregation=True)

        # Assert
        assert code == 0
        assert f"  {CONGREGATION}: written" in said
        assert (folder / CONGREGATION).is_file()
        assert not (folder / LYRICS).exists()

    def test_overwrite_replaces_the_file_under_its_own_name(self, sample_songs: Path) -> None:
        """When --overwrite meets `- PPT Lyrics.docx`, run_build should replace that file.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        slide = sheet_bytes(sample_songs, lyrics=True)
        congregation = sheet_bytes(sample_songs, congregation=True)
        name = f"{SONG} - PPT Lyrics.docx"
        folder = self.older_folder(sample_songs, slide=congregation, plain=None, ppt_name=name)

        # Act
        code, _ = build(sample_songs, lyrics=True, overwrite=True)

        # Assert
        assert code == 0
        assert (folder / name).read_bytes() == slide
        assert sorted(path.name for path in folder.glob("*.docx")) == [name]
        (backup,) = (folder / "_backups").iterdir()
        assert backup.read_bytes() == congregation

    def test_a_different_plain_file_stops_a_congregation_build(self, sample_songs: Path) -> None:
        """When the plain lyrics file differs, run_build should propose its (new) name only.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        slide = sheet_bytes(sample_songs, lyrics=True)
        self.older_folder(sample_songs, slide=slide, plain=slide)
        before = folder_state(sample_songs)

        # Act
        code, said = build(sample_songs, congregation=True)

        # Assert
        assert code == 1
        assert any(line.startswith(f"  {LYRICS}: the existing file differs") for line in said)
        assert f'    to write this build beside it: --as "{SONG} - lyrics (new).docx"' in said
        assert said[-1] == "nothing was written"
        assert folder_state(sample_songs) == before

    def test_a_folder_that_cannot_be_listed_for_the_target_stops_the_run(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When lyrics_target cannot list the folder, run_build should refuse, writing nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        slide = sheet_bytes(sample_songs, lyrics=True)
        self.older_folder(sample_songs, slide=slide, plain=None)

        def failing(folder: Path, *_: object, **__: object) -> Path:
            raise PermissionError(13, "Permission denied", str(folder))

        monkeypatch.setattr(build_module, "lyrics_target", failing)
        before = folder_state(sample_songs)

        # Act
        with pytest.raises(CommandError, match="the folder cannot be listed: Permission denied"):
            build(sample_songs, lyrics=True)

        # Assert
        assert folder_state(sample_songs) == before


AS_NAME = "Lorem - G (dolor).docx"
LONG_LINE = "Lorem ipsum dolor sit amet " * 14
WIDE = (
    "{key: G}",
    "{start_of_verse: Verse 1}",
    f"[G]{LONG_LINE}",
    "{end_of_verse}",
)
"""A source with a line far wider than its column, which a chart notes and does not cut."""


def change_a_chord(songs: Path) -> None:
    """Change one chord in the sample source, so the next build differs from the last."""
    source = songs / SONG / f"{SONG}.cho"
    text = source.read_text(encoding="utf-8")
    assert "[Em]Ut la" in text
    source.write_text(text.replace("[Em]Ut la", "[Am]Ut la", 1), encoding="utf-8")


def record_of(folder: Path) -> dict[str, str]:
    """Return the written record beside the sheets in ``folder``."""
    loaded: dict[str, str] = json.loads(
        (folder / "_backups" / files.RECORD_NAME).read_text(encoding="utf-8")
    )
    return loaded


class TestAsSheetRebuild:
    """Tests of :func:`songsheets.commands.build.run_build` replacing a sheet it wrote with --as."""

    def test_an_as_sheet_the_tool_wrote_can_be_rebuilt(self, sample_songs: Path) -> None:
        """When an --as sheet is as the tool wrote it, --overwrite should replace it after a backup.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        name = AS_NAME
        build(sample_songs, keys=("G",), as_name=name)
        change_a_chord(sample_songs)
        folder = sample_songs / SONG

        # Act
        status, printed = build(sample_songs, keys=("G",), as_name=name, overwrite=True)

        # Assert
        assert status == 0
        assert any(f"{name}: replaced" in line for line in printed)
        assert len(list((folder / "_backups").glob("*.docx"))) == 1
        assert files.judge_written(folder / name) is files.Written.UNCHANGED

    def test_a_missing_as_file_is_written_and_recorded(self, sample_songs: Path) -> None:
        """When the --as name is free, run_build should write and record it, with --overwrite too.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Act
        status, printed = build(sample_songs, keys=("G",), as_name=AS_NAME, overwrite=True)

        # Assert
        assert status == 0
        assert f"  {AS_NAME}: written" in printed
        assert list(record_of(sample_songs / SONG)) == [AS_NAME]

    def test_the_same_as_sheet_is_left_alone(self, sample_songs: Path) -> None:
        """When the --as sheet is this build, run_build should leave it and make no backup.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",), as_name=AS_NAME)
        before = folder_state(sample_songs)

        # Act
        status, printed = build(sample_songs, keys=("G",), as_name=AS_NAME, overwrite=True)

        # Assert
        assert status == 0
        assert f"  {AS_NAME}: the same as the existing file; left alone" in printed
        assert folder_state(sample_songs) == before

    def test_an_edited_as_sheet_equal_to_the_build_is_left_alone(self, sample_songs: Path) -> None:
        """When the record is stale but the file is this build, run_build should not refuse.

        The sheet is left alone, and the record now holds its bytes.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",), as_name=AS_NAME)
        record = sample_songs / SONG / "_backups" / files.RECORD_NAME
        record.write_text(json.dumps({AS_NAME: "0" * 64}), encoding="utf-8")
        before = {
            name: data
            for name, data in folder_state(sample_songs).items()
            if "_backups" not in name
        }

        # Act
        status, printed = build(sample_songs, keys=("G",), as_name=AS_NAME, overwrite=True)

        # Assert
        assert status == 0
        assert f"  {AS_NAME}: the same as the existing file; left alone" in printed
        after = folder_state(sample_songs)
        assert {n: d for n, d in after.items() if "_backups" not in n} == before
        assert files.judge_written(sample_songs / SONG / AS_NAME) is files.Written.UNCHANGED

    def test_an_edited_as_sheet_is_refused(self, sample_songs: Path) -> None:
        """When the --as sheet was edited since the tool wrote it, run_build should refuse.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",), as_name=AS_NAME)
        target = sample_songs / SONG / AS_NAME
        last_chord_moved(target, target)
        before = folder_state(sample_songs)

        # Act
        status, printed = build(sample_songs, keys=("G",), as_name=AS_NAME, overwrite=True)

        # Assert
        assert status == 1
        assert any(
            f"{AS_NAME} was changed since sheets build wrote it; give another --as name, or "
            "delete it" in x
            for x in printed
        )
        assert printed[-1] == "nothing was written"
        assert folder_state(sample_songs) == before

    @pytest.mark.parametrize("record", [None, "not json", "[1]"], ids=["none", "garbled", "list"])
    def test_an_as_sheet_the_tool_never_wrote_is_refused(
        self, sample_songs: Path, record: str | None
    ) -> None:
        """When the file was not written by --as, or the record is unreadable, run_build refuses.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        folder = sample_songs / SONG
        shutil.copy(folder / KEYED, folder / AS_NAME)
        if record is not None:
            (folder / "_backups").mkdir()
            (folder / "_backups" / files.RECORD_NAME).write_text(record, encoding="utf-8")
        change_a_chord(sample_songs)
        before = folder_state(sample_songs)

        # Act
        status, printed = build(sample_songs, keys=("G",), as_name=AS_NAME, overwrite=True)

        # Assert
        assert status == 1
        assert any(
            f"{AS_NAME} was not written by sheets build --as; give another --as name, or "
            "delete it" in x
            for x in printed
        )
        assert folder_state(sample_songs) == before

    def test_as_alone_on_an_existing_file_is_still_refused(self, sample_songs: Path) -> None:
        """When --as names an existing file and --overwrite is not given, run_build should refuse.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",), as_name=AS_NAME)

        # Act & Assert
        with pytest.raises(CommandError, match="already exists"):
            build(sample_songs, keys=("G",), as_name=AS_NAME)

    def test_only_as_files_are_recorded(self, sample_songs: Path) -> None:
        """When a sheet is built under its own name, run_build should record nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Act
        build(sample_songs, keys=("G",), lyrics=True)

        # Assert
        assert not (sample_songs / SONG / "_backups").exists()

    def test_a_record_that_cannot_be_saved_does_not_fail_the_run(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the record cannot be saved, run_build should print one line and still succeed.

        Function under test: :func:`songsheets.commands.build.run_build`
        """

        # Arrange
        def refuse(target: Path, data: bytes) -> None:
            raise files.WriteError(f"{target}: the record of written files could not be saved")

        monkeypatch.setattr(files, "record_written", refuse)

        # Act
        status, printed = build(sample_songs, keys=("G",), as_name=AS_NAME)

        # Assert
        assert status == 0
        assert (sample_songs / SONG / AS_NAME).is_file()
        (said,) = [x for x in printed if "record of written files could not be saved" in x]
        assert said.endswith("; so --overwrite will not replace this file later")

    def test_a_failed_record_of_a_sheet_under_its_own_name_does_not_blame_overwrite(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a replaced own-name sheet's record fails, the line should not mention --overwrite.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        files.record_written(
            sample_songs / SONG / KEYED, (sample_songs / SONG / KEYED).read_bytes()
        )
        change_a_chord(sample_songs)

        def refuse(target: Path, data: bytes) -> None:
            raise files.WriteError(f"{target}: the record of written files could not be saved")

        monkeypatch.setattr(files, "record_written", refuse)

        # Act
        status, printed = build(sample_songs, keys=("G",), overwrite=True)

        # Assert
        assert status == 0
        (said,) = [x for x in printed if "record of written files could not be saved" in x]
        assert "--overwrite" not in said

    def test_an_as_sheet_whose_record_failed_is_recorded_on_the_next_run(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When an --as file is the build byte for byte but unrecorded, run_build should record it.

        Function under test: :func:`songsheets.commands.build.run_build`
        """

        # Arrange
        def refuse(target: Path, data: bytes) -> None:
            raise files.WriteError("could not be saved")

        with monkeypatch.context() as broken:
            broken.setattr(files, "record_written", refuse)
            build(sample_songs, keys=("G",), as_name=AS_NAME)
        folder = sample_songs / SONG
        assert not (folder / "_backups" / files.RECORD_NAME).exists()

        # Act
        status, printed = build(sample_songs, keys=("G",), as_name=AS_NAME, overwrite=True)

        # Assert
        assert status == 0
        assert any("the same as the existing file" in x for x in printed)
        assert files.judge_written(folder / AS_NAME) is files.Written.UNCHANGED

    def test_an_as_file_that_differs_from_the_build_is_never_recorded(
        self, sample_songs: Path
    ) -> None:
        """When an --as file differs from the build, run_build should refuse it and record nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        folder = sample_songs / SONG
        shutil.copy(folder / KEYED, folder / AS_NAME)
        change_a_chord(sample_songs)

        # Act
        status, _ = build(sample_songs, keys=("G",), as_name=AS_NAME, overwrite=True)

        # Assert
        assert status == 1
        assert files.judge_written(folder / AS_NAME) is files.Written.NEVER

    def test_an_as_file_that_is_the_build_only_by_content_is_not_recorded(
        self, sample_songs: Path
    ) -> None:
        """When an --as file is the same only by content, run_build should not record it.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        folder = sample_songs / SONG
        with (
            zipfile.ZipFile(folder / KEYED) as source,
            zipfile.ZipFile(folder / AS_NAME, "w", zipfile.ZIP_STORED) as stored,
        ):
            for item in source.infolist():
                stored.writestr(item.filename, source.read(item.filename))
        assert (folder / AS_NAME).read_bytes() != (folder / KEYED).read_bytes()

        # Act
        status, printed = build(sample_songs, keys=("G",), as_name=AS_NAME, overwrite=True)

        # Assert
        assert status == 0
        assert f"  {AS_NAME}: the same as the existing file; left alone" in printed
        assert files.judge_written(folder / AS_NAME) is files.Written.NEVER

    def test_a_deleted_recorded_sheet_is_recorded_again_when_it_is_built(
        self, sample_songs: Path
    ) -> None:
        """When a recorded own-name sheet was deleted and is built again, its record should follow.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        files.record_written(target, b"an older build")
        target.unlink()

        # Act
        status, _ = build(sample_songs, keys=("G",))

        # Assert
        assert status == 0
        assert files.judge_written(target) is files.Written.UNCHANGED

    def test_a_deleted_sheet_with_no_record_is_not_recorded(self, sample_songs: Path) -> None:
        """When an own-name sheet has no record entry, building it should make no record.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Act
        build(sample_songs, keys=("G",))

        # Assert
        assert not (sample_songs / SONG / "_backups").exists()


class TestNothingBeforeEveryJudgment:
    """Tests that a stopped `build` leaves the folder as it was."""

    def test_a_stopped_run_makes_no_backups_folder_and_no_file(self, sample_songs: Path) -> None:
        """When one sheet stops the run, run_build should write, record and make nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        last_chord_moved(target, target)
        before = folder_state(sample_songs)

        # Act
        status, _ = build(sample_songs, keys=("G",), lyrics=True)

        # Assert
        assert status == 1
        assert folder_state(sample_songs) == before
        assert not (sample_songs / SONG / "_backups").exists()
        assert not (sample_songs / SONG / LYRICS).exists()

    def test_an_edited_as_sheet_stops_a_run_with_nothing_made(self, sample_songs: Path) -> None:
        """When an --as sheet is refused with --overwrite, run_build should make no backup.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",), as_name=AS_NAME)
        target = sample_songs / SONG / AS_NAME
        last_chord_moved(target, target)
        before = folder_state(sample_songs)

        # Act
        status, _ = build(sample_songs, keys=("G",), as_name=AS_NAME, overwrite=True)

        # Assert
        assert status == 1
        assert folder_state(sample_songs) == before
        assert not any((sample_songs / SONG / "_backups").glob("*.docx"))

    def test_a_refused_out_folder_makes_nothing(self, sample_songs: Path) -> None:
        """When --out is refused, run_build should build, write and make nothing.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        before = folder_state(sample_songs)

        # Act
        with pytest.raises(CommandError, match="--out"):
            build(sample_songs, keys=("G",), out=sample_songs / "Lorem")

        # Assert
        assert folder_state(sample_songs) == before


def trial_folder(tmp_path: Path) -> Path:
    """Make and return a folder outside the Songs folder for ``--out``."""
    trial = tmp_path / "trial"
    trial.mkdir()
    return trial


class TestOut:
    """Tests of :func:`songsheets.commands.build.run_build` with ``--out``."""

    def test_the_sheets_are_written_there_and_the_song_folder_is_unchanged(
        self, tmp_path: Path, sample_songs: Path
    ) -> None:
        """When --out names a folder elsewhere, run_build should write the sheets only there.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        trial = trial_folder(tmp_path)
        before = folder_state(sample_songs)

        # Act
        status, printed = build(sample_songs, keys=("G",), lyrics=True, out=trial)

        # Assert
        assert status == 0
        assert sorted(path.name for path in trial.iterdir()) == [KEYED, LYRICS]
        assert folder_state(sample_songs) == before
        assert any(f"{KEYED}: written" in line for line in printed)

    @pytest.mark.parametrize("where", ["missing", "file"])
    def test_a_folder_that_is_not_there_is_refused(
        self, tmp_path: Path, sample_songs: Path, where: str
    ) -> None:
        """When --out is missing or is a file, run_build should refuse before building.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        out = tmp_path / "nothing"
        if where == "file":
            out.write_bytes(b"x")

        # Act & Assert
        with pytest.raises(CommandError, match=r"--out .*existing folder"):
            build(sample_songs, keys=("G",), out=out)

    @pytest.mark.parametrize("inside", ["root", "song folder", "deeper"])
    def test_a_folder_in_the_songs_folder_is_refused(self, sample_songs: Path, inside: str) -> None:
        """When --out is the Songs folder or inside it, run_build should refuse.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        deeper = sample_songs / SONG / "Trial"
        deeper.mkdir()
        out = {"root": sample_songs, "song folder": sample_songs / SONG, "deeper": deeper}[inside]

        # Act & Assert
        with pytest.raises(CommandError, match=r"--out .*Songs folder"):
            build(sample_songs, keys=("G",), out=out)

    def test_a_relative_path_into_the_songs_folder_is_refused(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When --out is a relative path that lands in the Songs folder, run_build should refuse.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        monkeypatch.chdir(sample_songs / SONG)

        # Act & Assert
        with pytest.raises(CommandError, match="Songs folder"):
            build(sample_songs, keys=("G",), out=Path(".."))

    @pytest.mark.skipif(sys.platform != "win32", reason="letter case is ignored on Windows only")
    def test_another_letter_case_of_the_songs_folder_is_refused(self, sample_songs: Path) -> None:
        """When --out spells the Songs folder in another letter case, run_build should refuse.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        out = Path(str(sample_songs / SONG).swapcase())

        # Act & Assert
        with pytest.raises(CommandError, match="Songs folder"):
            build(sample_songs, keys=("G",), out=out)

    @pytest.mark.skipif(sys.platform != "win32", reason="junctions are a Windows feature")
    def test_a_junction_into_the_songs_folder_is_refused(
        self, tmp_path: Path, sample_songs: Path
    ) -> None:
        """When --out is a junction that leads into the Songs folder, run_build should refuse.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        link = tmp_path / "link"
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(sample_songs / SONG)],
            check=True,
            capture_output=True,
        )
        before = folder_state(sample_songs)

        # Act & Assert
        try:
            with pytest.raises(CommandError, match="Songs folder"):
                build(sample_songs, keys=("G",), out=link)
        finally:
            link.rmdir()  # a junction is removed itself, not what it leads to
        assert folder_state(sample_songs) == before

    def test_as_names_the_file_in_the_out_folder(self, tmp_path: Path, sample_songs: Path) -> None:
        """When --as goes with --out, run_build should write that name there and record it there.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        trial = trial_folder(tmp_path)

        # Act
        status, _ = build(sample_songs, keys=("G",), as_name=AS_NAME, out=trial)

        # Assert
        assert status == 0
        assert (trial / AS_NAME).is_file()
        assert list(record_of(trial)) == [AS_NAME]
        assert not (sample_songs / SONG / AS_NAME).exists()

    def test_a_differing_file_there_is_judged_there(
        self, tmp_path: Path, sample_songs: Path
    ) -> None:
        """When the out folder holds a different sheet, run_build should stop, or replace it.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        trial = trial_folder(tmp_path)
        build(sample_songs, keys=("G",), out=trial)
        change_a_chord(sample_songs)
        before = folder_state(sample_songs)

        # Act
        stopped, said = build(sample_songs, keys=("G",), out=trial)
        replaced, _ = build(sample_songs, keys=("G",), out=trial, overwrite=True)

        # Assert
        assert (stopped, said[-1]) == (1, "nothing was written")
        assert replaced == 0
        assert len(list((trial / "_backups").glob("*.docx"))) == 1
        assert folder_state(sample_songs) == before

    def test_the_name_start_and_the_older_rule_come_from_the_source_folder(
        self, tmp_path: Path, sample_songs: Path
    ) -> None:
        """When --out is used, the names should start as the source folder's sheets do.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        trial = trial_folder(tmp_path)
        folder = sample_songs / SONG
        (folder / "Dolor - G.docx").write_bytes(b"x")
        (folder / "Dolor - PPT lyrics.docx").write_bytes(b"x")
        (folder / "Dolor - lyrics.docx").write_bytes(b"x")

        # Act
        status, _ = build(sample_songs, lyrics=True, congregation=True, keys=("A",), out=trial)

        # Assert
        assert status == 0
        assert sorted(path.name for path in trial.iterdir()) == [
            "Dolor - A.docx",
            "Dolor - PPT lyrics.docx",
            "Dolor - lyrics.docx",
        ]


class TestLayoutNotes:
    """Tests of where `build` prints the notes about a line wider than its column."""

    def test_they_come_last_under_a_heading_when_the_run_writes(self, sample_songs: Path) -> None:
        """When a sheet has a layout note, run_build should print it after its other notes.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *WIDE)

        # Act
        status, printed = build(sample_songs, song="Lorem", keys=("G",))

        # Assert
        assert status == 0
        heading = printed.index("    check the layout:")
        assert printed[heading + 1].endswith("wider than the column and is not cut")
        assert printed[heading + 1].startswith("      ")
        other_notes = [line for line in printed[2:heading] if line.startswith("    ")]
        assert other_notes
        assert len(printed) == heading + 2

    def test_they_come_last_when_the_run_stops(self, sample_songs: Path) -> None:
        """When the run stops, run_build should print the layout notes before the last line.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *WIDE)
        build(sample_songs, song="Lorem", keys=("G",))
        write_song(sample_songs, "Lorem", *WIDE[:2], f"[A]{LONG_LINE}", WIDE[3])

        # Act
        status, printed = build(sample_songs, song="Lorem", keys=("G",))

        # Assert
        assert status == 1
        heading = printed.index("    check the layout:")
        assert printed[heading + 1].endswith("wider than the column and is not cut")
        assert printed[-1] == "nothing was written"
        assert sum("wider than" in line for line in printed) == 1

    def test_no_heading_when_there_is_none(self, sample_songs: Path) -> None:
        """When no sheet has a layout note, run_build should print no heading.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Act
        _, printed = build(sample_songs, keys=("G",))

        # Assert
        assert not any("check the layout" in line for line in printed)


class TestOptionsFromTheCommandLine:
    """``sheets build``'s new options through :func:`songsheets.cli.main`."""

    def test_the_options_are_read(
        self, tmp_path: Path, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the options are on the command line, build should apply them.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.setenv(SONGS_ENV, str(sample_songs))
        monkeypatch.setattr("songsheets.commands.build.Drawings", NoDrawings)
        trial = trial_folder(tmp_path)

        # Act
        code = cli.main(["build", SONG, "--key", "G", "--repeat-chorus", "--out", str(trial)])

        # Assert
        assert code == 0
        assert [path.name for path in trial.iterdir()] == [f"{SONG} - G (chorus repeated).docx"]


class TestOutSpellings:
    """Tests of the ways ``--out`` can name a folder that is the Songs folder or the source's."""

    def test_the_source_folder_itself_is_refused(self, tmp_path: Path, sample_songs: Path) -> None:
        """When --out is the folder the source is in, check_out should refuse it.

        Function under test: :func:`songsheets.commands.build.check_out`
        """
        # Arrange
        elsewhere = trial_folder(tmp_path)

        # Act & Assert
        with pytest.raises(CommandError, match=r"--out .*song's own folder"):
            build_module.check_out(Request(SONG, out=elsewhere), sample_songs, elsewhere)

    def test_a_dot_names_the_folder_it_stands_for(
        self, tmp_path: Path, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When --out is ``.``, run_build should print and write the real folder, not an empty name.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        trial = trial_folder(tmp_path)
        monkeypatch.chdir(trial)

        # Act
        status, printed = build(sample_songs, keys=("G",), out=Path())

        # Assert
        assert status == 0
        assert (trial / KEYED).is_file()
        assert f"  writing to {trial.resolve()}" in printed

    @pytest.mark.skipif(sys.platform != "win32", reason="extended paths are a Windows feature")
    def test_an_extended_path_into_the_songs_folder_is_refused(self, sample_songs: Path) -> None:
        """When --out has the extended-length prefix, run_build should refuse the Songs folder.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Act & Assert
        with pytest.raises(CommandError, match="Songs folder"):
            build(sample_songs, keys=("G",), out=Path("\\\\?\\" + str(sample_songs / "Lorem")))

    @pytest.mark.skipif(sys.platform != "win32", reason="short names are a Windows feature")
    def test_a_short_name_into_the_songs_folder_is_refused(self, sample_songs: Path) -> None:
        """When --out spells a folder in the Songs folder by its 8.3 short name, run_build refuses.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        import ctypes

        long = sample_songs / "Dolor Sit"
        buffer = ctypes.create_unicode_buffer(500)
        size = ctypes.windll.kernel32.GetShortPathNameW(str(long), buffer, 500)  # type: ignore[attr-defined,unused-ignore]
        if size == 0 or buffer.value.lower() == str(long).lower():
            pytest.skip("this volume makes no short names")

        # Act & Assert
        with pytest.raises(CommandError, match="Songs folder"):
            build(sample_songs, keys=("G",), out=Path(buffer.value))


class TestAsSheetRecordKeptTrue:
    """Tests of the record after a replace, and of an --as name in another letter case."""

    def test_a_name_in_another_letter_case_is_judged_by_its_record(
        self, sample_songs: Path
    ) -> None:
        """When --as names a recorded sheet in other letter case, it should be replaced.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",), as_name=AS_NAME)
        change_a_chord(sample_songs)

        # Act
        status, printed = build(
            sample_songs, keys=("G",), as_name=AS_NAME.swapcase(), overwrite=True
        )

        # Assert
        assert status == 0
        assert any(f"{AS_NAME}: replaced" in line for line in printed)
        assert [path.name for path in (sample_songs / SONG).glob("Lorem - *.docx")] == [AS_NAME]

    def test_a_sheet_that_became_this_build_is_recorded(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When replace_with_backup finds the file is now this build, the record should say so.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",), as_name=AS_NAME)
        change_a_chord(sample_songs)
        monkeypatch.setattr(files, "replace_with_backup", lambda *args, **kwargs: None)
        folder = sample_songs / SONG

        # Act
        status, _ = build(sample_songs, keys=("G",), as_name=AS_NAME, overwrite=True)

        # Assert
        assert status == 0
        digest = hashlib.sha256(plan_one(sample_songs, keys=("G",), as_name="x.docx").data)
        assert record_of(folder)[AS_NAME] == digest.hexdigest()

    def test_a_replaced_file_that_has_a_record_keeps_it_true(self, sample_songs: Path) -> None:
        """When build replaces a recorded file under its own name, it should record the new bytes.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        target = sample_songs / SONG / KEYED
        files.record_written(target, target.read_bytes())
        change_a_chord(sample_songs)

        # Act
        status, _ = build(sample_songs, keys=("G",), overwrite=True)

        # Assert
        assert status == 0
        assert files.judge_written(target) is files.Written.UNCHANGED

    def test_a_replaced_file_with_no_record_gets_none(self, sample_songs: Path) -> None:
        """When build replaces a file that has no record, it should make no record.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        change_a_chord(sample_songs)

        # Act
        status, _ = build(sample_songs, keys=("G",), overwrite=True)

        # Assert
        assert status == 0
        assert not (sample_songs / SONG / "_backups" / files.RECORD_NAME).exists()

    @pytest.mark.skipif(sys.platform != "win32", reason="letter case is ignored on Windows only")
    def test_a_replace_that_changes_the_letter_case_leaves_the_record_under_the_new_name(
        self, sample_songs: Path
    ) -> None:
        """When a replace gives the file another spelling, the record should be under that one.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        build(sample_songs, keys=("G",))
        folder = sample_songs / SONG
        old_spelling = folder / KEYED.swapcase()
        (folder / KEYED).rename(old_spelling)
        files.record_written(old_spelling, old_spelling.read_bytes())
        change_a_chord(sample_songs)

        # Act
        status, _ = build(sample_songs, keys=("G",), overwrite=True)

        # Assert
        assert status == 0
        assert [path.name for path in folder.glob("*.docx")] == [KEYED]
        assert list(record_of(folder)) == [KEYED]
        assert files.judge_written(folder / KEYED) is files.Written.UNCHANGED


class TestRepeatedChorusNotes:
    """Tests of the notes a repeated chorus gives, named as the source names its sections."""

    def test_a_note_names_the_source_section_once(self, sample_songs: Path) -> None:
        """When a chorus line is too wide and printed at each turn, the note should come once.

        Function under test: :func:`songsheets.commands.build.run_build`
        """
        # Arrange
        write_song(
            sample_songs,
            "Lorem",
            "{key: G}",
            "{x_roadmap: V1-C-V2-C}",
            "{start_of_verse: Verse 1}",
            "[G]Lorem",
            "{end_of_verse}",
            "{start_of_chorus}",
            f"[C]{LONG_LINE}",
            "{end_of_chorus}",
            "{start_of_verse: Verse 2}",
            "[G]Amet",
            "{end_of_verse}",
        )

        # Act
        _, printed = build(sample_songs, song="Lorem", keys=("G",), repeat_chorus=True)

        # Assert
        wide = [line for line in printed if "wider than" in line]
        assert [line.strip().split(":")[0] for line in wide] == ["Chorus, line 1"]


class TestNameOnDisk:
    """Tests of :func:`songsheets.commands.build._name_on_disk`."""

    def test_another_name_for_the_same_file_is_passed_over(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a hard link of another name comes first, the name that matches should be found.

        The link is the same file, so only the comparison of names passes over it.

        Function under test: :func:`songsheets.commands.build._name_on_disk`
        """
        # Arrange
        target = tmp_path / "Lorem - Strasse.docx"
        target.write_bytes(b"x")
        link = tmp_path / "Lorem - Stra\u00dfe.docx"
        os.link(target, link)
        real_iterdir = Path.iterdir

        def link_first(folder: Path) -> Iterator[Path]:
            return iter(sorted(real_iterdir(folder), key=lambda entry: entry != link))

        monkeypatch.setattr(Path, "iterdir", link_first)

        # Act
        found = build_module._name_on_disk(target)

        # Assert
        assert found.name == "Lorem - Strasse.docx"

    @pytest.mark.skipif(sys.platform != "win32", reason="letter case is ignored on Windows only")
    def test_a_name_in_another_letter_case_is_mapped_to_the_one_on_disk(
        self, tmp_path: Path
    ) -> None:
        """When the target is the file in another letter case, it should take the disk's spelling.

        Function under test: :func:`songsheets.commands.build._name_on_disk`
        """
        # Arrange
        (tmp_path / "Lorem - G.docx").write_bytes(b"x")

        # Act
        found = build_module._name_on_disk(tmp_path / "LOREM - g.DOCX")

        # Assert
        assert found.name == "Lorem - G.docx"


class TestKeepsARecord:
    """Tests of :func:`songsheets.commands.build._keeps_a_record`."""

    @pytest.mark.skipif(sys.platform != "win32", reason="letter case is ignored on Windows only")
    def test_a_replaced_sheet_asked_for_in_another_letter_case_keeps_its_record(
        self, tmp_path: Path
    ) -> None:
        """When the file on disk is spelled in another case, its record should be kept.

        Function under test: :func:`songsheets.commands.build._keeps_a_record`
        """
        # Arrange
        on_disk = tmp_path / "Lorem - G.docx"
        on_disk.write_bytes(b"old")
        files.record_written(on_disk, b"old")
        planned = Planned(
            SheetKind.KEYED,
            tmp_path / "LOREM - g.DOCX",
            b"new",
            None,  # type: ignore[arg-type]
            (),
        )

        # Act
        keeps = build_module._keeps_a_record(Judged(planned, State.DIFFERENT, existing=b"old"))

        # Assert
        assert keeps
