"""Tests of `sheets catalog` folder reading: the kinds of file and the order they are read."""

from __future__ import annotations

from pathlib import Path

import pytest

from songsheets.check import Sheet
from songsheets.commands.catalog_folder import (
    Candidate,
    Chart,
    Step,
    candidates,
    step_of,
    survey,
)
from tests.catalog_tree import song_folder, touch

NUMBERS = "Lorem - #.docx"
KEYED = "Lorem - G.docx"
BLUES = "Lorem (blues) - G.docx"
BLUES_NUMBERS = "Lorem (blues) - #.docx"
LARGE = "Lorem - G (large print).docx"
LARGE_NUMBERS = "Lorem - # (large print).docx"


def steps_of_files(
    tmp_path: Path, names: list[str], stamps: dict[str, int] | None = None
) -> list[tuple[str, Step]]:
    """Touch ``names`` in a folder ``Lorem`` and return each candidate's name and step."""
    folder = song_folder(tmp_path, "Lorem")
    for name in names:
        touch(folder, name, stamp=(stamps or {}).get(name, 1_700_000_000))
    return [(c.path.name, c.step) for c in candidates(survey(folder, "Lorem"))]


def chart_named(found_charts: tuple[Chart, ...], name: str) -> Chart:
    """Return the chart whose file is called ``name``."""
    return next(chart for chart in found_charts if chart.path.name == name)


class TestSurvey:
    """Tests of :func:`songsheets.commands.catalog_folder.survey`."""

    def test_sorts_a_lock_file_named_like_a_chart_as_a_lock_file(self, tmp_path: Path) -> None:
        """When a Word owner file is named like a chart, survey should list it as a lock file.

        Function under test: :func:`songsheets.commands.catalog_folder.survey`
        """
        # Arrange
        folder = song_folder(tmp_path, "Lorem")
        touch(folder, "Lorem - G.docx")
        touch(folder, "~$rem - G.docx")
        touch(folder, ".~lock.Lorem - G.docx#")

        # Act
        found = survey(folder, "Lorem")

        # Assert
        assert [chart.path.name for chart in found.charts] == ["Lorem - G.docx"]
        locks = [path.name for path in found.lock_files]
        assert locks == [".~lock.Lorem - G.docx#", "~$rem - G.docx"]

    def test_sorts_a_lock_file_named_like_a_source_as_a_lock_file(self, tmp_path: Path) -> None:
        """When a Word owner file ends in .cho, survey should list it as a lock file only.

        Function under test: :func:`songsheets.commands.catalog_folder.survey`
        """
        # Arrange
        folder = song_folder(tmp_path, "Lorem")
        touch(folder, "Lorem.cho")
        touch(folder, "~$a.cho")

        # Act
        found = survey(folder, "Lorem")

        # Assert
        assert found.source is not None
        assert found.source.name == "Lorem.cho"
        assert [path.name for path in found.lock_files] == ["~$a.cho"]
        assert found.other_sources == ()

    def test_sorts_a_folder_named_like_a_chart_as_a_subfolder(self, tmp_path: Path) -> None:
        """When folders are named like documents, survey should list them as subfolders only.

        Function under test: :func:`songsheets.commands.catalog_folder.survey`
        """
        # Arrange
        folder = song_folder(tmp_path, "Lorem")
        (folder / "x.docx").mkdir()
        (folder / "Lorem - G.docx").mkdir()

        # Act
        found = survey(folder, "Lorem")

        # Assert
        assert [path.name for path in found.subfolders] == ["Lorem - G.docx", "x.docx"]
        assert found.charts == ()
        assert found.unrecognized == ()

    def test_lists_the_newest_text_file_first(self, tmp_path: Path) -> None:
        """When two text files were saved at different times, survey should list the newer first.

        Function under test: :func:`songsheets.commands.catalog_folder.survey`
        """
        # Arrange
        folder = song_folder(tmp_path, "Lorem")
        touch(folder, "a.txt", stamp=100)
        touch(folder, "b.txt", stamp=200)

        # Act
        found = survey(folder, "Lorem")

        # Assert
        assert [path.name for path in found.text_files] == ["b.txt", "a.txt"]

    @pytest.mark.parametrize("name", ["Lorem.cho", "LOREM.CHO"])
    def test_takes_the_file_named_for_the_folder_as_the_source(
        self, tmp_path: Path, name: str
    ) -> None:
        """When a .cho file is named for the folder in any case, survey should make it the source.

        Function under test: :func:`songsheets.commands.catalog_folder.survey`
        """
        # Arrange
        folder = song_folder(tmp_path, "Lorem")
        touch(folder, name)

        # Act
        found = survey(folder, "Lorem")

        # Assert
        assert found.source is not None
        assert found.source.name == name

    def test_lists_other_cho_files_as_other_sources(self, tmp_path: Path) -> None:
        """When the .cho files are not named for the folder, survey should list them as others.

        Function under test: :func:`songsheets.commands.catalog_folder.survey`
        """
        # Arrange
        folder = song_folder(tmp_path, "Lorem")
        touch(folder, "Lorem - Copy.cho")
        touch(folder, "Lorem - blues.cho")

        # Act
        found = survey(folder, "Lorem")

        # Assert
        assert found.source is None
        assert sorted(path.name for path in found.other_sources) == [
            "Lorem - Copy.cho",
            "Lorem - blues.cho",
        ]

    def test_reads_every_chart_name_form(self, tmp_path: Path) -> None:
        """When six chart name forms are in a folder, survey should list six charts.

        Function under test: :func:`songsheets.commands.catalog_folder.survey`
        """
        # Arrange
        folder = song_folder(tmp_path, "Lorem")
        names = [
            "Lorem - #.docx",
            "Lorem - G.DOCX",
            "Lorem - D,E.doc",
            "Lorem - Bb (C capo 3).docx",
            "Lorem (blues) - G.docx",
            "Lorem - G (large print).docx",
        ]
        for name in names:
            touch(folder, name)

        # Act
        found = survey(folder, "Lorem")

        # Assert
        assert sorted(chart.path.name for chart in found.charts) == sorted(names)
        assert [chart.path.name for chart in found.charts if chart.numbers] == ["Lorem - #.docx"]
        blues = chart_named(found.charts, "Lorem (blues) - G.docx")
        assert blues.variant_note == "blues"
        large = chart_named(found.charts, "Lorem - G (large print).docx")
        assert large.passed_over
        plain = chart_named(found.charts, "Lorem - G.DOCX")
        assert plain.variant_note is None
        assert plain.passed_over is None

    def test_leaves_a_file_named_like_the_song_unrecognized(self, tmp_path: Path) -> None:
        """When a file is named like its folder with a dash, survey should not call it a chart.

        Function under test: :func:`songsheets.commands.catalog_folder.survey`
        """
        # Arrange
        folder = song_folder(tmp_path, "Lorem - A Dolor")
        touch(folder, "Lorem - A Dolor.docx")

        # Act
        found = survey(folder, "Lorem - A Dolor")

        # Assert
        assert found.charts == ()
        assert [path.name for path in found.unrecognized] == ["Lorem - A Dolor.docx"]

    def test_reads_a_chart_of_a_song_with_a_bracket_in_its_name(self, tmp_path: Path) -> None:
        """When the song's own name holds a bracket, survey should find no variant note.

        Function under test: :func:`songsheets.commands.catalog_folder.survey`
        """
        # Arrange
        folder = song_folder(tmp_path, "Forever (Dolor)")
        touch(folder, "Forever (Dolor) - G.docx")

        # Act
        found = survey(folder, "Forever (Dolor)")

        # Assert
        assert len(found.charts) == 1
        assert found.charts[0].variant_note is None

    def test_finds_a_lone_lyrics_sheet_as_slide_lyrics(self, tmp_path: Path) -> None:
        """When only a plain lyrics sheet is in the folder, survey should call it slide lyrics.

        Function under test: :func:`songsheets.commands.catalog_folder.survey`
        """
        # Arrange
        folder = song_folder(tmp_path, "Lorem")
        touch(folder, "Lorem - lyrics.docx")

        # Act
        found = survey(folder, "Lorem")

        # Assert
        assert [(path.name, sheet) for path, sheet in found.lyrics_sheets] == [
            ("Lorem - lyrics.docx", Sheet.SLIDE_LYRICS)
        ]

    def test_calls_a_plain_lyrics_sheet_beside_a_ppt_sheet_the_congregation_sheet(
        self, tmp_path: Path
    ) -> None:
        """When a PPT lyrics sheet is beside a plain one, survey should split their kinds.

        Function under test: :func:`songsheets.commands.catalog_folder.survey`
        """
        # Arrange
        folder = song_folder(tmp_path, "Lorem")
        touch(folder, "Lorem - PPT lyrics.docx")
        touch(folder, "Lorem - lyrics.docx")

        # Act
        found = survey(folder, "Lorem")

        # Assert
        kinds = {path.name: sheet for path, sheet in found.lyrics_sheets}
        assert kinds == {
            "Lorem - PPT lyrics.docx": Sheet.SLIDE_LYRICS,
            "Lorem - lyrics.docx": Sheet.CONGREGATION_LYRICS,
        }

    def test_leaves_an_old_format_lyrics_sheet_and_an_unnamed_document_unrecognized(
        self, tmp_path: Path
    ) -> None:
        """When a .doc lyrics sheet and an unnamed .docx are in a folder, survey should not know them.

        Function under test: :func:`songsheets.commands.catalog_folder.survey`
        """  # noqa: E501
        # Arrange
        folder = song_folder(tmp_path, "Lorem")
        touch(folder, "Lorem - lyrics.doc")
        touch(folder, "Lorem notes.docx")

        # Act
        found = survey(folder, "Lorem")

        # Assert
        assert sorted(path.name for path in found.unrecognized) == [
            "Lorem - lyrics.doc",
            "Lorem notes.docx",
        ]
        assert found.lyrics_sheets == ()

    @pytest.mark.parametrize("name", ["notes.txt", "NOTES.TXT"])
    def test_lists_a_text_file_in_any_case(self, tmp_path: Path, name: str) -> None:
        """When a text file's type is in any case, survey should list it as a text file.

        Function under test: :func:`songsheets.commands.catalog_folder.survey`
        """
        # Arrange
        folder = song_folder(tmp_path, "Lorem")
        touch(folder, name)

        # Act
        found = survey(folder, "Lorem")

        # Assert
        assert [path.name for path in found.text_files] == [name]

    def test_counts_other_types_by_count_then_type(self, tmp_path: Path) -> None:
        """When other types are in a folder, survey should count them, largest first.

        Function under test: :func:`songsheets.commands.catalog_folder.survey`
        """
        # Arrange
        folder = song_folder(tmp_path, "Lorem")
        for name in ["a.pdf", "b.pdf", "c.lnk", "README"]:
            touch(folder, name)

        # Act
        found = survey(folder, "Lorem")

        # Assert
        assert found.other_types == ((".pdf", 2), ("(no type)", 1), (".lnk", 1))

    def test_sorts_subfolders_by_name_ignoring_case(self, tmp_path: Path) -> None:
        """When subfolders are named b and A, survey should list A first.

        Function under test: :func:`songsheets.commands.catalog_folder.survey`
        """
        # Arrange
        folder = song_folder(tmp_path, "Lorem")
        (folder / "b").mkdir()
        (folder / "A").mkdir()

        # Act
        found = survey(folder, "Lorem")

        # Assert
        assert [path.name for path in found.subfolders] == ["A", "b"]

    def test_lists_the_newest_chart_first(self, tmp_path: Path) -> None:
        """When two charts were saved at different times, survey should list the newer first.

        Function under test: :func:`songsheets.commands.catalog_folder.survey`
        """
        # Arrange
        folder = song_folder(tmp_path, "Lorem")
        touch(folder, "Lorem - A.docx", stamp=200)
        touch(folder, "Lorem - G.docx", stamp=100)

        # Act
        found = survey(folder, "Lorem")

        # Assert
        assert [chart.path.name for chart in found.charts] == ["Lorem - A.docx", "Lorem - G.docx"]

    def test_breaks_a_tie_in_saved_time_by_the_later_name(self, tmp_path: Path) -> None:
        """When two charts were saved at the same time, survey should list the later name first.

        Function under test: :func:`songsheets.commands.catalog_folder.survey`
        """
        # Arrange
        folder = song_folder(tmp_path, "Lorem")
        touch(folder, "Lorem - A.docx", stamp=100)
        touch(folder, "Lorem - G.docx", stamp=100)

        # Act
        found = survey(folder, "Lorem")

        # Assert
        assert [chart.path.name for chart in found.charts] == ["Lorem - G.docx", "Lorem - A.docx"]

    def test_raises_for_a_folder_that_does_not_exist(self, tmp_path: Path) -> None:
        """When the folder does not exist, survey should raise OSError.

        Function under test: :func:`songsheets.commands.catalog_folder.survey`
        """
        # Arrange
        missing = tmp_path / "Lorem"

        # Act / Assert
        with pytest.raises(OSError):
            survey(missing, "Lorem")


class TestStepOf:
    """Tests of :func:`songsheets.commands.catalog_folder.step_of`."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            (NUMBERS, Step.NUMBERS),
            (KEYED, Step.KEYED),
            (BLUES, Step.NOTED),
            (LARGE, Step.PASSED_OVER),
            ("Lorem (blues) - G (large print).docx", Step.PASSED_OVER),
        ],
    )
    def test_gives_the_step_of_a_chart_name(
        self, tmp_path: Path, name: str, expected: Step
    ) -> None:
        """When a chart's name is read, step_of should give the step that offers it.

        Function under test: :func:`songsheets.commands.catalog_folder.step_of`
        """
        # Arrange
        folder = song_folder(tmp_path, "Lorem")
        touch(folder, name)
        chart = survey(folder, "Lorem").charts[0]

        # Act
        step = step_of(chart)

        # Assert
        assert step is expected


class TestCandidates:
    """Tests of :func:`songsheets.commands.catalog_folder.candidates`."""

    def test_puts_numbers_first_then_newer_keyed_before_older(self, tmp_path: Path) -> None:
        """When a numbers chart and two keyed charts are in a folder, candidates should order them.

        Function under test: :func:`songsheets.commands.catalog_folder.candidates`
        """
        # Arrange
        names = [NUMBERS, "Lorem - A.docx", "Lorem - D.docx"]
        stamps = {NUMBERS: 100, "Lorem - A.docx": 100, "Lorem - D.docx": 200}

        # Act
        found = steps_of_files(tmp_path, names, stamps)

        # Assert
        assert found == [
            (NUMBERS, Step.NUMBERS),
            ("Lorem - D.docx", Step.KEYED),
            ("Lorem - A.docx", Step.KEYED),
        ]

    def test_puts_a_text_file_before_a_noted_chart(self, tmp_path: Path) -> None:
        """When a text file and a chart with a variant note are in a folder, text comes first.

        Function under test: :func:`songsheets.commands.catalog_folder.candidates`
        """
        # Arrange & Act
        found = steps_of_files(tmp_path, ["notes.txt", BLUES])

        # Assert
        assert found == [("notes.txt", Step.TEXT), (BLUES, Step.NOTED)]

    def test_puts_a_text_file_before_a_large_print_chart(self, tmp_path: Path) -> None:
        """When a text file and a large print chart are in a folder, text comes first.

        Function under test: :func:`songsheets.commands.catalog_folder.candidates`
        """
        # Arrange & Act
        found = steps_of_files(tmp_path, ["notes.txt", LARGE])

        # Assert
        assert found == [("notes.txt", Step.TEXT), (LARGE, Step.PASSED_OVER)]

    def test_orders_noted_then_passed_over_charts_with_numbers_first(self, tmp_path: Path) -> None:
        """When noted and passed over charts are in a folder, candidates should put numbers first.

        Function under test: :func:`songsheets.commands.catalog_folder.candidates`
        """
        # Arrange
        names = [LARGE, BLUES, LARGE_NUMBERS, BLUES_NUMBERS]
        stamps = {LARGE: 400, BLUES: 300, LARGE_NUMBERS: 200, BLUES_NUMBERS: 100}

        # Act
        found = steps_of_files(tmp_path, names, stamps)

        # Assert
        assert found == [
            (BLUES_NUMBERS, Step.NOTED),
            (BLUES, Step.NOTED),
            (LARGE_NUMBERS, Step.PASSED_OVER),
            (LARGE, Step.PASSED_OVER),
        ]

    def test_gives_a_chart_with_a_note_and_large_print_the_passed_over_step(
        self, tmp_path: Path
    ) -> None:
        """When a chart has a variant note and is large print, candidates should pass it over.

        Function under test: :func:`songsheets.commands.catalog_folder.candidates`
        """
        # Arrange & Act
        found = steps_of_files(tmp_path, ["Lorem (blues) - G (large print).docx"])

        # Assert
        assert found == [("Lorem (blues) - G (large print).docx", Step.PASSED_OVER)]

    def test_offers_one_lyrics_sheet_the_ppt_one(self, tmp_path: Path) -> None:
        """When a PPT lyrics sheet and a plain one are in a folder, candidates should offer the PPT.

        Function under test: :func:`songsheets.commands.catalog_folder.candidates`
        """
        # Arrange & Act
        found = steps_of_files(tmp_path, ["Lorem - lyrics.docx", "Lorem - PPT lyrics.docx"])

        # Assert
        assert found == [("Lorem - PPT lyrics.docx", Step.LYRICS)]

    def test_offers_a_congregation_sheet_when_it_is_the_only_lyrics_sheet(
        self, tmp_path: Path
    ) -> None:
        """When only a congregation lyrics sheet is in a folder, candidates should offer it.

        Function under test: :func:`songsheets.commands.catalog_folder.candidates`
        """
        # Arrange & Act
        found = steps_of_files(tmp_path, ["Lorem - lyrics (congregation sheet).docx"])

        # Assert
        assert found == [("Lorem - lyrics (congregation sheet).docx", Step.LYRICS)]

    def test_puts_the_lyrics_sheet_last(self, tmp_path: Path) -> None:
        """When a chart and a lyrics sheet are in a folder, candidates should put the lyrics last.

        Function under test: :func:`songsheets.commands.catalog_folder.candidates`
        """
        # Arrange & Act
        found = steps_of_files(tmp_path, ["Lorem - PPT lyrics.docx", KEYED])

        # Assert
        assert found == [(KEYED, Step.KEYED), ("Lorem - PPT lyrics.docx", Step.LYRICS)]

    def test_returns_nothing_for_an_empty_folder(self, tmp_path: Path) -> None:
        """When the folder is empty, candidates should return an empty tuple.

        Function under test: :func:`songsheets.commands.catalog_folder.candidates`
        """
        # Arrange
        folder = song_folder(tmp_path, "Lorem")

        # Act
        found = candidates(survey(folder, "Lorem"))

        # Assert
        assert found == ()

    def test_carries_the_chart_of_a_chart_candidate(self, tmp_path: Path) -> None:
        """When a chart is offered, candidates should carry its chart and none for a text file.

        Function under test: :func:`songsheets.commands.catalog_folder.candidates`
        """
        # Arrange
        folder = song_folder(tmp_path, "Lorem")
        touch(folder, KEYED)
        touch(folder, "notes.txt")

        # Act
        found = candidates(survey(folder, "Lorem"))

        # Assert
        assert [(c.path.name, c.chart is not None) for c in found] == [
            (KEYED, True),
            ("notes.txt", False),
        ]
        assert all(isinstance(c, Candidate) for c in found)
