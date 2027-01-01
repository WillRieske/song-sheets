"""Tests of `sheets build --large-print` (spec of 2026-12-26, section 4)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from songsheets import cli
from songsheets.check import check_document, kind_from_name
from songsheets.commands import CommandError
from songsheets.commands import build as build_module
from songsheets.commands.build import (
    _UNREADABLE_NAME,
    Planned,
    Request,
    _large_print_name,
    check_options,
    find,
    plan_sheets,
    run_build,
)
from songsheets.compose import keyed_chart
from songsheets.docx_io import Document, Line, to_bytes
from songsheets.profile import SONGS_ENV
from tests.build_tree import SONG, NoDrawings, font_width_draw, songs_with_sample, write_song
from tests.compose_helpers import all_lines
from tests.service_tree import write_source

pytestmark = pytest.mark.usefixtures("lorem_license")

CHARTS_ONLY = "--large-print: large print is for charts only; build the lyrics sheets"
REGULAR_NAME = "sheets check will judge this name as a regular chart"

KEY_CHANGE = (
    "{key: G}",
    "{x_roadmap: V1-C-V2-C}",
    "{start_of_verse: Verse 1}",
    "[G]Lorem ipsum",
    "{end_of_verse}",
    "{start_of_chorus}",
    "[C]Dolor sit",
    "{end_of_chorus}",
    "{key: A}",
    "{start_of_verse: Verse 2}",
    "[A]Amet lorem",
    "{end_of_verse}",
)
"""A source that changes key once, with a road map that names a chorus twice."""


def plan(sample_songs: Path, **options: object) -> list[Planned]:
    """Plan a build of ``SONG`` and return its sheets."""
    request = Request(song=SONG, **options)  # type: ignore[arg-type]
    return plan_sheets(find(request, sample_songs), request, echo=lambda _: None)


class TestCheckOptionsLargePrint:
    """Tests of :func:`songsheets.commands.build.check_options` with ``--large-print``."""

    @pytest.mark.parametrize(
        "request_",
        [
            Request(SONG, keys=("G",), large_print=True),
            Request(SONG, numbers=True, large_print=True),
        ],
    )
    def test_a_chart_is_accepted(self, request_: Request) -> None:
        """When a chart is asked for, check_options should accept --large-print.

        Function under test: check_options
        """
        # Arrange / Act
        check_options(request_)

        # Assert
        assert request_.large_print

    @pytest.mark.parametrize(
        "request_",
        [
            Request(SONG, keys=("G",), lyrics=True, large_print=True),
            Request(SONG, lyrics=True, large_print=True),
            Request(SONG, congregation=True, large_print=True),
        ],
    )
    def test_lyrics_are_refused(self, request_: Request) -> None:
        """When a lyrics sheet is asked for, check_options should say large print is for charts.

        Function under test: check_options
        """
        # Arrange / Act / Assert
        with pytest.raises(CommandError, match=CHARTS_ONLY):
            check_options(request_)

    def test_nothing_asked_for_is_refused(self) -> None:
        """When no chart is asked for, check_options should say to give --key or --numbers.

        Function under test: check_options
        """
        # Arrange
        request = Request(SONG, large_print=True)

        # Act / Assert
        with pytest.raises(CommandError, match="--large-print: give --key or --numbers"):
            check_options(request)


class TestLargePrintName:
    """Tests of :func:`songsheets.commands.build._large_print_name`."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("Lorem - G.docx", "Lorem - G (large print).docx"),
            ("Lorem - #.docx", "Lorem - # (large print).docx"),
            (
                "Lorem - G (blues, no bridge).docx",
                "Lorem - G (blues, no bridge, large print).docx",
            ),
            ("Lorem - G (no key change).docx", "Lorem - G (no key change, large print).docx"),
        ],
    )
    def test_the_note_is_added(self, name: str, expected: str) -> None:
        """When given a built name, _large_print_name should add the large print note.

        Function under test: _large_print_name
        """
        # Arrange / Act
        result = _large_print_name(name)

        # Assert
        assert result == expected


class TestPlanSheetsLargePrint:
    """Tests of :func:`songsheets.commands.build.plan_sheets` with ``--large-print``."""

    def test_a_large_print_chart_is_planned(self, sample_songs: Path) -> None:
        """When asked for a large print chart, plan_sheets should plan one at 14 pt.

        Function under test: plan_sheets
        """
        # Arrange / Act
        sheets = plan(sample_songs, keys=("G",), large_print=True)

        # Assert
        assert len(sheets) == 1
        planned = sheets[0]
        assert planned.target.name.endswith(" - G (large print).docx")
        sizes = {run.size for line in all_lines(planned.document) for run in line.runs}
        assert 14 in sizes
        kind = kind_from_name(planned.target.name)
        assert check_document(planned.document, kind) == []

    def test_a_regular_chart_has_its_bytes(self, sample_songs: Path) -> None:
        """When --large-print is not given, plan_sheets should plan the regular chart's bytes.

        Function under test: plan_sheets
        """
        # Arrange
        request = Request(SONG, keys=("G",))
        found = find(request, sample_songs)

        # Act
        (planned,) = plan_sheets(found, request, echo=lambda _: None)

        # Assert
        assert planned.data == to_bytes(keyed_chart(found.song, ("G",)).document)

    def test_the_name_is_checked_with_the_note(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When planning, plan_sheets should check the name with the large print note added.

        Function under test: plan_sheets
        """
        # Arrange
        seen: list[str] = []
        monkeypatch.setattr(
            build_module, "_check_built_name", lambda name, _arrangement, _skip: seen.append(name)
        )

        # Act
        plan(sample_songs, keys=("G",), large_print=True)

        # Assert
        assert len(seen) == 1
        assert seen[0].endswith(" - G (large print).docx")

    @pytest.mark.parametrize(
        ("as_name", "has_regular_note", "has_unreadable_note"),
        [
            ("Lorem - G.docx", True, False),
            ("Lorem - G (large print).docx", False, False),
            ("Lorem big.docx", False, True),
        ],
    )
    def test_an_as_name_is_noted(
        self,
        sample_songs: Path,
        as_name: str,
        has_regular_note: bool,
        has_unreadable_note: bool,
    ) -> None:
        """When --as names a sheet, plan_sheets should note a name judged as a regular chart.

        Function under test: plan_sheets
        """
        # Arrange / Act
        (planned,) = plan(sample_songs, keys=("G",), large_print=True, as_name=as_name)

        # Assert
        assert any(note.startswith(REGULAR_NAME) for note in planned.notes) is has_regular_note
        assert (_UNREADABLE_NAME in planned.notes) is has_unreadable_note


class TestRunLargePrint:
    """Tests of :func:`songsheets.cli.main` for ``build --large-print``."""

    def test_the_command_writes_the_chart(
        self,
        sample_songs: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When run with --out, build should write the large print chart, then find it the same.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        out = tmp_path / "trial"
        out.mkdir()
        monkeypatch.setenv(SONGS_ENV, str(sample_songs))
        monkeypatch.setattr("songsheets.commands.build.Drawings", NoDrawings)
        arguments = ["build", SONG, "--key", "G", "--large-print", "--out", str(out)]

        # Act
        first = cli.main(arguments)
        written = sorted(path.name for path in out.iterdir())
        capsys.readouterr()
        second = cli.main(arguments)
        said = capsys.readouterr().out

        # Assert
        assert first == 0
        assert len(written) == 1
        assert written[0].endswith(" - G (large print).docx")
        assert second == 0
        assert "same" in said


def with_key_change_song(sample_songs: Path) -> None:
    """Write ``Lorem`` as a song that changes key, with the arrangement ``blues`` beside it."""
    write_song(sample_songs, "Lorem", *KEY_CHANGE)
    version = sample_songs / "Lorem" / "Blue"
    version.mkdir()
    write_source(version, arrangement="blues", body=KEY_CHANGE)


def plan_names(songs: Path, **options: object) -> list[str]:
    """Plan a build of ``song=`` (or ``SONG``) and return each sheet's file name."""
    request = Request(song=options.pop("song", SONG), **options)  # type: ignore[arg-type]
    return [sheet.target.name for sheet in plan_sheets(find(request, songs), request, echo=print)]


def build(songs: Path, **options: object) -> tuple[int, list[str]]:
    """Run ``build`` on ``SONG`` and return the status and every line printed."""
    said: list[str] = []
    request = Request(song=SONG, **options)  # type: ignore[arg-type]
    code = run_build(request, songs, echo=said.append, draw=font_width_draw)
    return code, said


class TestPlanSheetsLargePrintNames:
    """Tests of the names :func:`songsheets.commands.build.plan_sheets` gives large print."""

    @pytest.mark.parametrize(
        ("options", "expected", "keys"),
        [
            (
                {"arrangement": "blues", "keys": ("G", "A")},
                "Lorem - G,A (blues, large print).docx",
                ("G", "A"),
            ),
            (
                {"keys": ("A",), "no_key_change": True},
                "Lorem - A (no key change, large print).docx",
                ("A",),
            ),
            (
                {"song": SONG, "keys": ("G",), "repeat_chorus": True},
                f"{SONG} - G (chorus repeated, large print).docx",
                ("G",),
            ),
            (
                {"keys": ("G", "A"), "skip": ("Verse 2",)},
                "Lorem - G,A (no verse 2, large print).docx",
                ("G", "A"),
            ),
            (
                {"numbers": True, "no_key_change": True},
                "Lorem - # (no key change, large print).docx",
                (),
            ),
        ],
        ids=["arrangement", "no key change", "chorus repeated", "skipped section", "numbers"],
    )
    def test_the_note_joins_the_others_in_one_pair(
        self, sample_songs: Path, options: dict[str, object], expected: str, keys: tuple[str, ...]
    ) -> None:
        """When a name carries other notes, the large print note should join them in one pair.

        Function under test: plan_sheets
        """
        # Arrange
        with_key_change_song(sample_songs)

        # Act
        (name,) = plan_names(sample_songs, large_print=True, **{"song": "Lorem", **options})

        # Assert
        assert name == expected
        assert name.count("(") == 1
        assert name.endswith(", large print).docx")
        kind = kind_from_name(name)
        assert kind.large_print
        assert kind.keys == keys

    def test_a_song_folder_named_with_a_parenthesis_gets_its_own_pair(
        self, sample_songs: Path
    ) -> None:
        """When the song's own name ends in a parenthesis, the note should still get a pair.

        Function under test: plan_sheets
        """
        # Arrange
        write_song(sample_songs, "Lorem (Ipsum)", "{key: G}", "[G]Lorem ipsum")

        # Act
        (name,) = plan_names(sample_songs, song="Lorem (Ipsum)", keys=("G",), large_print=True)

        # Assert
        assert name == "Lorem (Ipsum) - G (large print).docx"
        assert kind_from_name(name).large_print

    def test_numbers_are_planned_in_large_print(self, sample_songs: Path) -> None:
        """When --numbers is asked for, plan_sheets should plan the numbers chart at 14 pt.

        Function under test: plan_sheets
        """
        # Arrange / Act
        (planned,) = plan(sample_songs, numbers=True, large_print=True)

        # Assert
        assert planned.target.name == f"{SONG} - # (large print).docx"
        lyric_sizes = {
            run.size
            for line in all_lines(planned.document)
            for run in line.runs
            if not run.bold and run.text.strip()
        }
        assert 14 in lyric_sizes

    def test_a_key_and_numbers_are_two_files(self, sample_songs: Path) -> None:
        """When --key and --numbers are asked for, plan_sheets should plan two large print files.

        Function under test: plan_sheets
        """
        # Arrange / Act
        names = plan_names(sample_songs, keys=("G",), numbers=True, large_print=True)

        # Assert
        assert names == [f"{SONG} - G (large print).docx", f"{SONG} - # (large print).docx"]


class TestRunBuildLargePrintWithExistingFiles:
    """Tests of :func:`songsheets.commands.build.run_build` beside files already there."""

    def test_a_regular_chart_is_left_alone(self, sample_songs: Path) -> None:
        """When the regular chart is in the folder, the large print chart should not touch it.

        Function under test: run_build
        """
        # Arrange
        build(sample_songs, keys=("G",))
        regular = sample_songs / SONG / f"{SONG} - G.docx"
        before = regular.read_bytes()

        # Act
        code, _said = build(sample_songs, keys=("G",), large_print=True)

        # Assert
        assert code == 0
        assert (sample_songs / SONG / f"{SONG} - G (large print).docx").is_file()
        assert regular.read_bytes() == before

    def test_a_different_large_print_chart_is_refused_without_overwrite(
        self, sample_songs: Path
    ) -> None:
        """When another large print chart is there, run_build should refuse and write nothing.

        Function under test: run_build
        """
        # Arrange
        target = sample_songs / SONG / f"{SONG} - G (large print).docx"
        target.write_bytes(to_bytes(plan(sample_songs, keys=("A",), large_print=True)[0].document))
        before = target.read_bytes()

        # Act
        code, said = build(sample_songs, keys=("G",), large_print=True)

        # Assert
        assert code == 1
        assert said[-1] == "nothing was written"
        assert target.read_bytes() == before
        assert not (sample_songs / SONG / "_backups").exists()

    def test_a_different_large_print_chart_is_replaced_with_overwrite(
        self, sample_songs: Path
    ) -> None:
        """When another large print chart is there, --overwrite should replace it.

        Function under test: run_build
        """
        # Arrange
        target = sample_songs / SONG / f"{SONG} - G (large print).docx"
        target.write_bytes(to_bytes(plan(sample_songs, keys=("A",), large_print=True)[0].document))
        wanted = plan(sample_songs, keys=("G",), large_print=True)[0].data

        # Act
        code, said = build(sample_songs, keys=("G",), large_print=True, overwrite=True)

        # Assert
        assert code == 0
        assert target.read_bytes() == wanted
        assert any("replaced" in line for line in said)


LETTER_ROWS = (
    "Abmaj7",
    "Ab",
    "Abm7",
    "Am7",
    "Dsus4",
    "G/B",
    "D/F#",
    "Eb/Bb",
    "F#9",
    "F#7",
    "C69",
)
"""Every chord of the letter rows of spec 2.5 of the large print chord sizes design."""


def with_a_bold_11_pt_run(document: Document) -> Document:
    """Return ``document`` with a bold 11 pt run added to the line that holds ``maj7``."""
    done = False
    paragraphs = []
    for paragraph in document.paragraphs:
        lines = []
        for line in paragraph.lines:
            if not done and any(run.text == "maj7" for run in line.runs):
                last = line.runs[-1]
                line = Line(
                    (*line.runs, replace(last, text="x", size=11, superscript=False)),
                    line.break_size,
                )
                done = True
            lines.append(line)
        paragraphs.append(replace(paragraph, lines=tuple(lines)))
    assert done
    return replace(document, paragraphs=tuple(paragraphs))


class TestCheckOfALargePrintChart:
    """Tests of :func:`songsheets.check.check_document` on a built large print chart."""

    def test_every_chord_of_the_letter_rows_passes_and_a_bold_11_pt_run_fails(
        self, tmp_path: Path
    ) -> None:
        """When the chart holds every letter row chord, check should find nothing, then bold 11 pt.

        Function under test: :func:`songsheets.check.check_document`
        """
        # Arrange
        songs = songs_with_sample(tmp_path)
        chords = " ".join(f"[{chord}]Lorem" for chord in LETTER_ROWS)
        write_song(
            songs,
            SONG,
            "{copyright: 0000 Lorem Ipsum Publishing}",
            "{meta: ccli 0000000}",
            "{key: G}",
            "{start_of_verse: Verse 1}",
            chords,
            "{end_of_verse}",
        )
        document = plan_sheets(
            find(request := Request(song=SONG, keys=("G",), large_print=True), songs),
            request,
            echo=lambda _: None,
        )[0].document
        kind = kind_from_name("Lorem Ipsum - G (large print).docx")

        # Act
        clean = check_document(document, kind)
        altered = check_document(with_a_bold_11_pt_run(document), kind)

        # Assert
        assert clean == []
        assert len(altered) == 1
        assert "bold 11 pt" in str(altered[0])
