"""Tests of `sheets build` up to judging: options, lookup, the listing and building."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import NoReturn

import pytest

from songsheets.commands import CommandError
from songsheets.commands.build import (
    Planned,
    Request,
    check_options,
    find,
    folder_charts,
    listing,
    plan_sheets,
)
from songsheets.commands.sheet_names import SheetKind
from songsheets.compose import numbers_chart
from songsheets.docx_io import from_bytes
from tests.build_tree import SONG, write_song
from tests.docx_helpers import FIXTURES

pytestmark = pytest.mark.usefixtures("lorem_license")

VERSE = ("{start_of_verse: Verse 1}", "[G]Lorem ipsum", "{end_of_verse}")
"""A verse with one chord, for sources where the sections do not matter."""

MINOR_KEY = ("{key: Bm}", "{start_of_verse: Verse 1}", "[Bm]Lorem", "{end_of_verse}")
"""A source in a minor key, which a chart cannot be built from."""


def plan(sample_songs: Path, **options: object) -> list[Planned]:
    """Plan a build of ``SONG`` (or ``song=``) and return its sheets."""
    request = Request(song=options.pop("song", SONG), **options)  # type: ignore[arg-type]
    return plan_sheets(find(request, sample_songs), request, echo=lambda _: None)


def planned(sample_songs: Path, **options: object) -> list[tuple[SheetKind, str]]:
    """Plan a build of ``SONG`` (or ``song=``) and return each sheet's kind and file name."""
    return [(sheet.kind, sheet.target.name) for sheet in plan(sample_songs, **options)]


def with_arrangement(sample_songs: Path) -> Path:
    """Add the arrangement ``blues`` to ``SONG`` as a version folder; return that folder."""
    source = (sample_songs / SONG / f"{SONG}.cho").read_text(encoding="utf-8")
    version = sample_songs / SONG / "Blue"
    version.mkdir()
    (version / "Blue.cho").write_text(
        source.replace("{key: G}", "{key: G}\n{x_arrangement: blues}"), encoding="utf-8"
    )
    return version


class TestCheckOptions:
    """Tests of :func:`songsheets.commands.build.check_options`."""

    @pytest.mark.parametrize(
        ("request_", "message"),
        [
            (
                Request(SONG, large_print=True, keys=("G",), lyrics=True),
                "--large-print: large print is for charts only; build the lyrics sheets in a "
                "run of their own",
            ),
            (Request(SONG, keys=("G", "A", "B")), "--key G,A,B: give one key, or two"),
            (Request(SONG, keys=()), "--key: give a key"),
            (Request(SONG, keys=("G",), numbers=True, as_name="x.docx"), "--as: names one sheet"),
            (Request(SONG, as_name="x.docx"), "--as: names one sheet"),
            (
                Request(SONG, keys=("A", "A")),
                r"--key A,A: the same key twice; for one key throughout give --key A "
                "--no-key-change",
            ),
            (
                Request(SONG, keys=("F#", "Gb")),
                r"--key F#,Gb: the same key twice; for one key throughout give --key F# "
                "--no-key-change",
            ),
            (
                Request(SONG, keys=("G", "A"), no_key_change=True),
                "--no-key-change: give one key",
            ),
            (
                Request(SONG, out=Path("trial")),
                "--out: no sheet was asked for; give --key, --numbers, --lyrics or --congregation, "
                "or leave --out out",
            ),
            (
                Request(SONG, no_key_change=True),
                "--no-key-change: no sheet was asked for; give --key, --numbers, --lyrics or "
                "--congregation, or leave --no-key-change out",
            ),
            (
                Request(SONG, repeat_chorus=True),
                "--repeat-chorus: no sheet was asked for; give --key, --numbers, --lyrics or "
                "--congregation, or leave --repeat-chorus out",
            ),
            (
                Request(SONG, lyrics=True, congregation=True, repeat_chorus=True),
                "--repeat-chorus: it changes charts only; give --key or --numbers too, or leave "
                "--repeat-chorus out",
            ),
        ],
        ids=[
            "large print",
            "three keys",
            "no key",
            "as two",
            "as none",
            "same key twice",
            "same pitch twice",
            "no key change with two keys",
            "out with no sheet",
            "no key change with no sheet",
            "repeat chorus with no sheet",
            "repeat chorus with lyrics sheets only",
        ],
    )
    def test_options_refused_before_anything_is_read(self, request_: Request, message: str) -> None:
        """When the options cannot go together, check_options should stop and name them.

        Function under test: :func:`songsheets.commands.build.check_options`
        """
        with pytest.raises(CommandError, match=message):
            check_options(request_)

    @pytest.mark.parametrize(
        "request_",
        [
            Request(SONG),
            Request(SONG, keys=("G", "A")),
            Request(SONG, numbers=True, as_name="x.docx"),
            Request(SONG, keys=("G",), as_name="x.docx", overwrite=True),
            Request(SONG, keys=("Bm", "Bm")),
            Request(SONG, keys=("A",), no_key_change=True, repeat_chorus=True),
            Request(SONG, numbers=True, lyrics=True, repeat_chorus=True),
            Request(SONG, lyrics=True, no_key_change=True),
        ],
        ids=[
            "no sheet",
            "two keys",
            "one sheet and --as",
            "as with overwrite",
            "a minor key twice keeps compose's message",
            "one key throughout",
            "repeat chorus beside a chart",
            "no key change with lyrics sheets alone is left to the arranging",
        ],
    )
    def test_options_that_go_together_are_accepted(self, request_: Request) -> None:
        """When the options go together, check_options should accept them.

        Function under test: :func:`songsheets.commands.build.check_options`
        """
        check_options(request_)  # no CommandError is the whole result


class TestFind:
    """Tests of :func:`songsheets.commands.build.find`."""

    @pytest.mark.parametrize(
        ("name", "message"),
        [
            ("Psalms", "no such song"),
            ("Christmas songs", "no such song"),
            ("__About, Other", "no such song"),
            ("Twice", "is in 2 places"),
            ("Lorem version", "no such song"),
            ("mashup- Inner", "no such song"),
        ],
    )
    def test_names_that_are_no_song(self, sample_songs: Path, name: str, message: str) -> None:
        """When the name is no song folder, or two, find should stop and say so.

        Function under test: :func:`songsheets.commands.build.find`
        """
        # Arrange, Act & Assert
        with pytest.raises(CommandError, match=message):
            find(Request(name), sample_songs)

    def test_a_folder_with_no_source(self, sample_songs: Path) -> None:
        """When the song folder has no source, find should say to import one first.

        Function under test: :func:`songsheets.commands.build.find`
        """
        # Arrange
        (sample_songs / "Lorem" / "Lorem.cho").unlink()

        # Act & Assert
        with pytest.raises(CommandError, match="no song source; import one first"):
            find(Request("Lorem"), sample_songs)

    @pytest.mark.parametrize(
        ("name", "folder"),
        [
            ("lorem ipsum", "Lorem Ipsum"),
            ("Lorem", "Lorem"),
            ("Lorem (Ipsum)", "Lorem (Ipsum)"),
            ("mashup- Lorem + Ipsum", "mashup- Lorem + Ipsum"),
            ("mashup- Lorem + Dolor", "mashup- Lorem + Dolor"),
            ("Psalm 1 Lorem", "Psalm 1 Lorem"),
        ],
    )
    def test_the_song_folder_is_found(self, sample_songs: Path, name: str, folder: str) -> None:
        """When a song is named in any letter case, find should give its folder's own source.

        Function under test: :func:`songsheets.commands.build.find`
        """
        # Arrange & Act
        found = find(Request(name), sample_songs)

        # Assert
        assert found.song_folder.name == folder
        assert found.source == found.song_folder / f"{folder}.cho"

    def test_an_arrangement_is_found_by_its_directive(self, sample_songs: Path) -> None:
        """When --arrangement is given, find should use the .cho that holds it, any name.

        Function under test: :func:`songsheets.commands.build.find`
        """
        # Arrange
        version = sample_songs / "Dolor Sit" / "Lorem version"
        write_song(
            sample_songs,
            "Dolor Sit/Lorem version",
            "{x_arrangement: blues}",
            "{key: G}",
            name="anything",
        )

        # Act
        found = find(Request("Dolor Sit", arrangement="blues"), sample_songs)

        # Assert
        assert found.source == version / "anything.cho"

    def test_an_arrangement_not_found_lists_those_found(self, sample_songs: Path) -> None:
        """When no source holds the arrangement, find should list the ones found.

        Function under test: :func:`songsheets.commands.build.find`
        """
        # Arrange
        write_song(sample_songs, "Dolor Sit", "{x_arrangement: blues}", name="Dolor Sit - blues")

        # Act & Assert
        with pytest.raises(CommandError, match="arrangements found: blues"):
            find(Request("Dolor Sit", arrangement="jazz"), sample_songs)

    def test_a_source_that_is_not_valid_chordpro(self, sample_songs: Path) -> None:
        """When the source is not valid ChordPro, find should say so once, starting with its name.

        Function under test: :func:`songsheets.commands.build.find`
        """
        # Arrange
        (sample_songs / "Lorem" / "Lorem.cho").write_text("{start_of_verse}\n", encoding="utf-8")

        # Act & Assert
        with pytest.raises(CommandError, match=r"^Lorem\.cho: line 1: "):
            find(Request("Lorem"), sample_songs)

    def test_a_source_that_cannot_be_opened(
        self, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the operating system refuses the source, find should name it and the reason.

        Function under test: :func:`songsheets.commands.build.find`
        """

        # Arrange
        def refused(path: Path) -> NoReturn:
            raise PermissionError(13, "Permission denied", str(path))

        monkeypatch.setattr("songsheets.commands.build.read_file", refused)

        # Act & Assert
        with pytest.raises(CommandError, match=rf"{SONG}\.cho: cannot be read: Permission denied"):
            find(Request(SONG), sample_songs)


class TestListing:
    """Tests of :func:`songsheets.commands.build.listing`."""

    def test_a_full_source(self, sample_songs: Path) -> None:
        """When a source has chords and words, listing should name all four sheets.

        Function under test: :func:`songsheets.commands.build.listing`
        """
        # Arrange & Act
        lines = listing(find(Request(SONG), sample_songs))

        # Assert
        assert lines == [
            f"{SONG}: sheets this source can build",
            "  keyed chart: --key <key> (the source is in G)",
            "  numbers chart: --numbers",
            "  slide lyrics sheet: --lyrics",
            "  congregation lyrics sheet: --congregation",
        ]

    @pytest.mark.parametrize(
        ("body", "expected"),
        [
            (
                ("{start_of_verse: Verse 1}", "Lorem ipsum", "{end_of_verse}"),
                ["  slide lyrics sheet: --lyrics", "  congregation lyrics sheet: --congregation"],
            ),
            (
                ("{key: G}", "{start_of_verse: Intro}", "[G] [C] | [D]", "{end_of_verse}"),
                ["  keyed chart: --key <key> (the source is in G)", "  numbers chart: --numbers"],
            ),
            (
                (
                    "{key: D}",
                    "{start_of_verse: Verse 1}",
                    "[D]Lorem",
                    "{end_of_verse}",
                    "{key: E}",
                    "{start_of_chorus}",
                    "[E]Dolor",
                    "{end_of_chorus}",
                ),
                [
                    "  keyed chart: --key <key> (the source is in D then E)",
                    "  numbers chart: --numbers",
                    "  slide lyrics sheet: --lyrics",
                    "  congregation lyrics sheet: --congregation",
                ],
            ),
        ],
        ids=["words only", "chords only", "key change"],
    )
    def test_only_what_the_source_can_build(
        self, sample_songs: Path, body: tuple[str, ...], expected: list[str]
    ) -> None:
        """When a source lacks chords or words, listing should leave those sheets out.

        Function under test: :func:`songsheets.commands.build.listing`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *body)

        # Act
        lines = listing(find(Request("Lorem"), sample_songs))

        # Assert
        assert lines[1:] == expected

    def test_a_minor_key_is_listed_as_not_buildable(self, sample_songs: Path) -> None:
        """When the source's {key} is minor, listing should say the charts cannot be built.

        Function under test: :func:`songsheets.commands.build.listing`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *MINOR_KEY)
        why = "{key: Bm}: 'Bm' is a minor key; write its relative major D instead"

        # Act
        lines = listing(find(Request("Lorem"), sample_songs))

        # Assert
        assert lines[1:3] == [
            f"  keyed chart: cannot be built: {why}",
            f"  numbers chart: cannot be built: {why}",
        ]

    def test_chords_with_no_key_are_listed_as_not_buildable(self, sample_songs: Path) -> None:
        """When the source has chords but no {key}, listing should say the charts cannot be built.

        Function under test: :func:`songsheets.commands.build.listing`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *VERSE)
        why = "the song source has chords but no {key}"

        # Act
        lines = listing(find(Request("Lorem"), sample_songs))

        # Assert
        assert lines[1:3] == [
            f"  keyed chart: cannot be built: {why}",
            f"  numbers chart: cannot be built: {why}",
        ]

    def test_an_arrangement_is_listed_under_the_songs_folder(self, sample_songs: Path) -> None:
        """When an arrangement is built, listing should head the list with the song's folder.

        Function under test: :func:`songsheets.commands.build.listing`
        """
        # Arrange
        with_arrangement(sample_songs)

        # Act
        lines = listing(find(Request(SONG, arrangement="blues"), sample_songs))

        # Assert
        assert lines[0] == f"{SONG}: sheets this source can build"


class TestPlanSheets:
    """Tests of :func:`songsheets.commands.build.plan_sheets`."""

    def test_every_sheet_with_its_name(self, sample_songs: Path) -> None:
        """When every sheet is asked for, plan_sheets should build each under its name.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange, Act & Assert
        assert planned(sample_songs, keys=("A",), numbers=True, lyrics=True, congregation=True) == [
            (SheetKind.KEYED, f"{SONG} - A.docx"),
            (SheetKind.NUMBERS, f"{SONG} - #.docx"),
            (SheetKind.SLIDE, f"{SONG} - lyrics.docx"),
            (SheetKind.CONGREGATION, f"{SONG} - lyrics (congregation sheet).docx"),
        ]

    def test_the_name_start_comes_from_the_folder(self, sample_songs: Path) -> None:
        """When the folder's charts start with a shorter name, plan_sheets should use it.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        (sample_songs / SONG / "Lorem - #.docx").write_bytes(b"")

        # Act & Assert
        assert planned(sample_songs, keys=("G",)) == [(SheetKind.KEYED, "Lorem - G.docx")]

    def test_one_key_on_a_two_key_source_names_both(self, sample_songs: Path) -> None:
        """When --key G is asked of a source in D then E, the name should be G,A.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(
            sample_songs,
            "Lorem",
            "{key: D}",
            "{start_of_verse: Verse 1}",
            "[D]Lorem ipsum",
            "{end_of_verse}",
            "{key: E}",
            "{start_of_chorus}",
            "[E]Dolor sit",
            "{end_of_chorus}",
        )

        # Act & Assert
        assert planned(sample_songs, song="Lorem", keys=("G",)) == [
            (SheetKind.KEYED, "Lorem - G,A.docx")
        ]

    def test_skip_notes_and_the_arrangement_folder(self, sample_songs: Path) -> None:
        """When sections are skipped from an arrangement, the name should carry both notes.

        The sheet goes in the arrangement's version folder, beside its source.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        version = with_arrangement(sample_songs)

        # Act
        sheets = plan(sample_songs, arrangement="blues", keys=("G",), skip=("Verse 3",))

        # Assert
        assert [sheet.target for sheet in sheets] == [
            version / f"{SONG} - G (blues, no verse 3).docx"
        ]

    @pytest.mark.parametrize(
        ("version_sheet", "expected"),
        [
            ("Lorem K - #.docx", "Lorem K - G (blues).docx"),
            (None, "Lorem - G (blues).docx"),
        ],
        ids=["the version folder's own sheet", "the song folder's sheet"],
    )
    def test_the_name_start_of_an_arrangement(
        self, sample_songs: Path, version_sheet: str | None, expected: str
    ) -> None:
        """When an arrangement is built, the name start should come from its own folder first.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        version = with_arrangement(sample_songs)
        (sample_songs / SONG / "Lorem - G.docx").write_bytes(b"")
        if version_sheet is not None:
            (version / version_sheet).write_bytes(b"")

        # Act
        sheets = plan(sample_songs, arrangement="blues", keys=("G",))

        # Assert
        assert [sheet.target for sheet in sheets] == [version / expected]

    @pytest.mark.parametrize(
        "options",
        [{"keys": ("G",)}, {"numbers": True}, {"lyrics": True}, {"congregation": True}],
        ids=["keyed", "numbers", "slide", "congregation"],
    )
    def test_skip_reaches_every_builder(
        self, sample_songs: Path, options: dict[str, object]
    ) -> None:
        """When a section to skip is not in the source, every kind of sheet should refuse.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange, Act & Assert
        with pytest.raises(CommandError, match="Nope"):
            plan(sample_songs, skip=("Nope",), **options)

    @pytest.mark.parametrize(
        ("options", "message"),
        [
            ({"keys": ("G",), "skip": ("Chorus#2",)}, r"^keyed chart: --skip Chorus#2"),
            ({"keys": ("G",), "skip": ("verse 1",)}, "verse 1"),
            ({"keys": ("G",), "skip": ("Tag",)}, "Tag"),
            ({"keys": ("G",), "skip": ("Verse 1", "Chorus", "Verse 2", "Verse 3")}, "nothing"),
            ({"keys": ("G", "A")}, "two keys need"),
            ({"keys": ("Em",)}, "Em"),
        ],
        ids=["no second chorus", "wrong case", "no tag", "nothing left", "two keys", "minor"],
    )
    def test_a_sheet_compose_refuses_stops_the_run(
        self, sample_songs: Path, options: dict[str, object], message: str
    ) -> None:
        """When compose refuses a sheet, plan_sheets should stop with its message, kind first.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange, Act & Assert
        with pytest.raises(CommandError, match=message):
            plan(sample_songs, **options)

    def test_a_planned_sheet_holds_its_bytes_document_and_notes(self, sample_songs: Path) -> None:
        """When a sheet is planned, its data, document and notes should be the build's.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        found = find(Request(SONG), sample_songs)

        # Act
        (sheet,) = plan(sample_songs, numbers=True)

        # Assert
        assert from_bytes(sheet.data, str(sheet.target), tab_text=" ") == sheet.document
        assert sheet.notes == numbers_chart(found.song).notes

    def test_a_words_only_source_has_no_chart(self, sample_songs: Path) -> None:
        """When a chart is asked of a source with no chords, plan_sheets should say so.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(
            sample_songs, "Lorem", "{start_of_verse: Verse 1}", "Lorem ipsum", "{end_of_verse}"
        )

        # Act & Assert
        with pytest.raises(CommandError, match="no chords"):
            planned(sample_songs, song="Lorem", numbers=True)

    def test_a_minor_key_says_the_relative_major(self, sample_songs: Path) -> None:
        """When the source says {key: Bm}, a numbers build should name the relative major D.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *MINOR_KEY)

        # Act & Assert
        with pytest.raises(CommandError, match="relative major D"):
            planned(sample_songs, song="Lorem", numbers=True)

    def test_as_names_the_one_sheet(self, sample_songs: Path) -> None:
        """When --as names a free file, plan_sheets should target it.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange, Act & Assert
        assert planned(sample_songs, keys=("G",), as_name="Lorem new.docx") == [
            (SheetKind.KEYED, "Lorem new.docx")
        ]

    @pytest.mark.parametrize(
        ("name", "message"),
        [
            ("sub/Lorem.docx", "without a folder"),
            ("Lorem.pdf", r"must end in \.docx"),
            (f"{SONG}.cho", r"must end in \.docx"),
        ],
    )
    def test_as_refusals(self, sample_songs: Path, name: str, message: str) -> None:
        """When --as names a path or another ending, plan_sheets should refuse it.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange, Act & Assert
        with pytest.raises(CommandError, match=message):
            planned(sample_songs, keys=("G",), as_name=name)

    def test_as_naming_an_existing_file_is_refused(self, sample_songs: Path) -> None:
        """When --as names a file that exists, plan_sheets should refuse and write nothing.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        existing = sample_songs / SONG / "Lorem new.docx"
        existing.write_bytes(b"x")

        # Act & Assert
        with pytest.raises(
            CommandError,
            match=r"already exists in Lorem Ipsum; --overwrite replaces it if sheets build "
            r"--as wrote it and nobody has edited it since",
        ):
            planned(sample_songs, keys=("G",), as_name="Lorem new.docx")
        assert existing.read_bytes() == b"x"

    def test_a_lyrics_sheet_reads_the_folder_charts_and_a_keyed_chart_does_not(
        self, sample_songs: Path
    ) -> None:
        """When a lyrics sheet is planned, the folder's charts should be read; a chart's, no.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        (sample_songs / SONG / f"{SONG} - G.docx").write_bytes(b"not a Word file")
        lyrics_said: list[str] = []
        keyed_said: list[str] = []
        lyrics, keyed = Request(SONG, lyrics=True), Request(SONG, keys=("G",))

        # Act
        plan_sheets(find(lyrics, sample_songs), lyrics, echo=lyrics_said.append)
        plan_sheets(find(keyed, sample_songs), keyed, echo=keyed_said.append)

        # Assert
        assert len(lyrics_said) == 1
        assert lyrics_said[0].startswith(f"  not read for the road map lookup: {SONG} - G.docx")
        assert keyed_said == []


class TestFolderCharts:
    """Tests of :func:`songsheets.commands.build.folder_charts`."""

    def test_charts_only_with_their_labels(self, sample_songs: Path) -> None:
        """When the folder holds a chart and a lyrics sheet, folder_charts should give the chart.

        Function under test: :func:`songsheets.commands.build.folder_charts`
        """
        # Arrange
        folder = sample_songs / SONG
        shutil.copy(FIXTURES / "lorem-sample-keyed.docx", folder / f"{SONG} - G.docx")
        shutil.copy(FIXTURES / "lorem-sample-lyrics.docx", folder / f"{SONG} - lyrics.docx")
        said: list[str] = []

        # Act
        charts = folder_charts(folder, said.append)

        # Assert
        assert [chart.name for chart in charts] == [f"{SONG} - G.docx"]
        assert charts[0].labels[0] == "Verse 1"
        assert said == []

    def test_newest_first(self, sample_songs: Path) -> None:
        """When the folder holds two charts, folder_charts should list the newer one first.

        Function under test: :func:`songsheets.commands.build.folder_charts`
        """
        # Arrange
        folder = sample_songs / SONG
        older = folder / f"{SONG} - G.docx"
        newer = folder / f"{SONG} - #.docx"
        shutil.copy(FIXTURES / "lorem-sample-keyed.docx", older)
        shutil.copy(FIXTURES / "lorem-sample-numbers.docx", newer)
        os.utime(older, (100, 100))
        os.utime(newer, (200, 200))

        # Act
        charts = folder_charts(folder, lambda _: None)

        # Assert
        assert [chart.name for chart in charts] == [newer.name, older.name]

    def test_a_chart_that_cannot_be_imported_is_passed_over_with_a_note(
        self, sample_songs: Path
    ) -> None:
        """When a chart cannot be imported, folder_charts should say so and go on.

        Function under test: :func:`songsheets.commands.build.folder_charts`
        """
        # Arrange
        folder = sample_songs / SONG
        (folder / f"{SONG} - G.docx").write_bytes(b"not a Word file")
        said: list[str] = []

        # Act
        charts = folder_charts(folder, said.append)

        # Assert
        assert charts == ()
        assert len(said) == 1
        assert said[0].startswith(f"  not read for the road map lookup: {SONG} - G.docx")


class TestPlanSheetsOlderFolder:
    """Tests of :func:`songsheets.commands.build.plan_sheets` in an older folder (B13)."""

    def test_the_lyrics_targets_follow_the_older_names(self, sample_songs: Path) -> None:
        """When the folder holds a PPT lyrics sheet, plan_sheets should name the lyrics by it.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        folder = sample_songs / SONG
        # Empty files are enough: only the names are read.
        (folder / f"{SONG} - PPT lyrics.docx").write_bytes(b"")
        (folder / f"{SONG} - lyrics.docx").write_bytes(b"")

        # Act
        names = planned(sample_songs, lyrics=True, congregation=True, numbers=True)

        # Assert
        assert names == [
            (SheetKind.NUMBERS, f"{SONG} - #.docx"),
            (SheetKind.SLIDE, f"{SONG} - PPT lyrics.docx"),
            (SheetKind.CONGREGATION, f"{SONG} - lyrics.docx"),
        ]

    def test_a_matching_file_keeps_its_own_name(self, sample_songs: Path) -> None:
        """When the existing file differs in case and spaces, plan_sheets should target it.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange (an empty file is enough: only the name is read)
        (sample_songs / SONG / f"{SONG} -  PPT Lyrics.docx").write_bytes(b"")

        # Act
        names = planned(sample_songs, lyrics=True)

        # Assert
        assert names == [(SheetKind.SLIDE, f"{SONG} -  PPT Lyrics.docx")]

    def test_a_folder_with_no_ppt_lyrics_sheet_keeps_todays_names(self, sample_songs: Path) -> None:
        """When no PPT lyrics sheet is there, plan_sheets should use the usual names.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        (sample_songs / SONG / f"{SONG} - lyrics.docx").write_bytes(b"")

        # Act
        names = planned(sample_songs, lyrics=True, congregation=True)

        # Assert
        assert names == [
            (SheetKind.SLIDE, f"{SONG} - lyrics.docx"),
            (SheetKind.CONGREGATION, f"{SONG} - lyrics (congregation sheet).docx"),
        ]

    def test_as_and_charts_are_not_changed(self, sample_songs: Path) -> None:
        """When --as or a chart is asked in an older folder, plan_sheets should name it as usual.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        (sample_songs / SONG / f"{SONG} - PPT lyrics.docx").write_bytes(b"")

        # Act
        chart = planned(sample_songs, keys=("G",))
        renamed = planned(sample_songs, lyrics=True, as_name="Lorem Other.docx")

        # Assert
        assert chart == [(SheetKind.KEYED, f"{SONG} - G.docx")]
        assert renamed == [(SheetKind.SLIDE, "Lorem Other.docx")]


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


def paragraph_count(sheet: Planned) -> int:
    """Return how many columns the built sheet has."""
    return len(sheet.document.paragraphs)


SPLIT_VERSE = (
    "{key: G}",
    "{x_roadmap: V3-C}",
    "{start_of_verse: Verse 3}",
    "[G]Lorem ipsum",
    "{end_of_verse}",
    "{key: A}",
    "{start_of_verse: Verse 3}",
    "[A]Dolor sit",
    "{end_of_verse}",
    "{start_of_chorus}",
    "[A]Amet minim",
    "{end_of_chorus}",
)
"""A verse that changes key half way, and a chorus."""

JOIN_NOTE = "Verse 3 is printed as one: it changes key half way"


class TestPlanSheetsAVerseThatChangesKeyHalfWay:
    """Tests of :func:`songsheets.commands.build.plan_sheets` for decision S8."""

    def test_no_key_change_notes_the_join_once(self, sample_songs: Path) -> None:
        """When --no-key-change joins a verse, plan_sheets should note it on the chart.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *SPLIT_VERSE)

        # Act
        (sheet,) = plan(sample_songs, song="Lorem", keys=("G",), no_key_change=True)

        # Assert
        assert sheet.notes.count(JOIN_NOTE) == 1

    def test_a_two_key_chart_makes_no_note_but_the_lyrics_do(self, sample_songs: Path) -> None:
        """When the chart keeps both keys, only the lyrics sheet should note the join.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *SPLIT_VERSE)

        # Act
        chart, lyrics = plan(sample_songs, song="Lorem", keys=("G", "A"), lyrics=True)

        # Assert
        assert JOIN_NOTE not in chart.notes
        assert lyrics.notes.count(JOIN_NOTE) == 1

    def test_skipping_the_second_part_alone_says_how_to_skip_the_verse(
        self, sample_songs: Path
    ) -> None:
        """When --no-key-change meets --skip of a part, plan_sheets should say what to write.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *SPLIT_VERSE)

        # Act & Assert
        with pytest.raises(CommandError, match=r'^--no-key-change: .*write --skip "Verse 3"$'):
            plan(sample_songs, song="Lorem", keys=("G",), no_key_change=True, skip=("Verse 3#2",))


class TestPlanSheetsOneKey:
    """Tests of :func:`songsheets.commands.build.plan_sheets` with ``--no-key-change``."""

    def test_the_name_carries_the_note_and_the_chart_has_one_column(
        self, sample_songs: Path
    ) -> None:
        """When --no-key-change is given, plan_sheets should name the note and build one column.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *KEY_CHANGE)

        # Act
        keyed = plan(sample_songs, song="Lorem", keys=("A",), no_key_change=True)
        plain = plan(sample_songs, song="Lorem", keys=("A", "B"))

        # Assert
        assert [sheet.target.name for sheet in keyed] == ["Lorem - A (no key change).docx"]
        assert (paragraph_count(keyed[0]), paragraph_count(plain[0])) == (1, 2)

    def test_the_numbers_chart_leaves_the_cue_out(self, sample_songs: Path) -> None:
        """When --no-key-change goes with --numbers, plan_sheets should print no key cue.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *KEY_CHANGE)

        # Act
        (sheet,) = plan(sample_songs, song="Lorem", numbers=True, no_key_change=True)

        # Assert
        assert sheet.target.name == "Lorem - # (no key change).docx"
        assert paragraph_count(sheet) == 1

    def test_a_source_with_no_key_change_is_refused_whatever_the_sheets(
        self, sample_songs: Path
    ) -> None:
        """When the source has no key change, plan_sheets should refuse, for lyrics alone too.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Act & Assert
        with pytest.raises(CommandError, match="the song source has no key change"):
            planned(sample_songs, lyrics=True, no_key_change=True)

    def test_lyrics_sheets_are_the_same_with_it_as_without(self, sample_songs: Path) -> None:
        """When --no-key-change is given with --lyrics, the lyrics sheet should not change.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *KEY_CHANGE)

        # Act
        asked = plan(sample_songs, song="Lorem", keys=("A",), lyrics=True, no_key_change=True)
        plain = plan(sample_songs, song="Lorem", lyrics=True)

        # Assert
        assert asked[1].target.name == "Lorem - lyrics.docx"
        assert asked[1].data == plain[0].data


def note_order(notes: tuple[str, ...]) -> list[str]:
    """Return the missing-header and dropped-section notes, cut at the colon, in their order."""
    return [n.split(":")[0] for n in notes if n.startswith(("no {composer}", "dropped"))]


class TestPlanSheetsRepeatChorus:
    """Tests of :func:`songsheets.commands.build.plan_sheets` with ``--repeat-chorus``."""

    def test_a_chart_is_arranged_and_named(self, sample_songs: Path) -> None:
        """When --repeat-chorus is given, plan_sheets should build the arranged chart.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Act
        arranged = plan(sample_songs, keys=("G",), repeat_chorus=True)
        plain = plan(sample_songs, keys=("G",))

        # Assert
        assert arranged[0].target.name == f"{SONG} - G (chorus repeated).docx"
        assert arranged[0].data != plain[0].data

    def test_lyrics_sheets_are_the_same_with_it_as_without(self, sample_songs: Path) -> None:
        """When --repeat-chorus is given with --lyrics, the lyrics sheets should not change.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Act
        asked = plan(sample_songs, lyrics=True, congregation=True, repeat_chorus=True)
        plain = plan(sample_songs, lyrics=True, congregation=True)

        # Assert
        assert [sheet.target.name for sheet in asked] == [sheet.target.name for sheet in plain]
        assert [sheet.data for sheet in asked] == [sheet.data for sheet in plain]

    def test_both_options_on_a_source_that_changes_key(self, sample_songs: Path) -> None:
        """When both options are given, plan_sheets should build and note both in the name.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *KEY_CHANGE)

        # Act
        names = planned(
            sample_songs, song="Lorem", keys=("A",), no_key_change=True, repeat_chorus=True
        )

        # Assert
        assert names == [(SheetKind.KEYED, "Lorem - A (no key change, chorus repeated).docx")]

    def test_a_source_that_changes_key_is_refused_without_the_other_option(
        self, sample_songs: Path
    ) -> None:
        """When the source changes key and --no-key-change is missing, plan_sheets should refuse.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *KEY_CHANGE)

        # Act & Assert
        with pytest.raises(CommandError, match="give --no-key-change too"):
            planned(sample_songs, song="Lorem", keys=("A",), repeat_chorus=True)

    def test_a_source_with_no_road_map_is_refused_and_told_what_to_write(
        self, sample_songs: Path
    ) -> None:
        """When the source has no road map, plan_sheets should say how to give one.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(
            sample_songs, "Lorem", "{key: G}", "{start_of_verse}", "[G]Lorem", "{end_of_verse}"
        )

        # Act & Assert
        with pytest.raises(
            CommandError, match=r"--repeat-chorus: the song source has no road map"
        ) as caught:
            planned(sample_songs, song="Lorem", keys=("G",), repeat_chorus=True)
        assert str(caught.value).endswith("write {x_roadmap: ...} in the song source")

    def test_a_label_written_like_a_counted_name_is_refused_without_blaming_skip(
        self, sample_songs: Path
    ) -> None:
        """When a chorus is labeled Chorus#2 and repeated, the message should not say --skip.

        The repeated chorus is printed twice, so its second print would be named Chorus#2 as
        the labeled section is. No --skip was given.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(
            sample_songs,
            "Lorem",
            "{key: G}",
            "{x_roadmap: V1-C-V2-C}",
            "{start_of_verse: Verse 1}",
            "[G]Lorem ipsum",
            "{end_of_verse}",
            "{start_of_chorus}",
            "[G]Dolor sit",
            "{end_of_chorus}",
            "{start_of_verse: Verse 2}",
            "[G]Amet lorem",
            "{end_of_verse}",
            "{start_of_chorus: Chorus#2}",
            "[G]Ipsum dolor",
            "{end_of_chorus}",
        )

        # Act & Assert
        with pytest.raises(CommandError, match="Chorus#2") as caught:
            planned(sample_songs, song="Lorem", keys=("G",), repeat_chorus=True)
        assert "--skip" not in str(caught.value)

    def test_the_notes_come_in_the_order_the_chart_has_without_the_option(
        self, sample_songs: Path
    ) -> None:
        """When --repeat-chorus is given, the notes should be in the order they have without it.

        Without it a chart gives its missing-header notes first, then the dropped sections.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(
            sample_songs,
            "Lorem",
            "{key: G}",
            "{x_roadmap: V1-C-V2-C}",
            "{start_of_verse: Verse 1}",
            "[G]Lorem ipsum",
            "{end_of_verse}",
            "{start_of_chorus}",
            "[G]Dolor sit",
            "{end_of_chorus}",
            "{start_of_verse: Verse 2}",
            "[G]Amet lorem",
            "{end_of_verse}",
        )

        # Act
        (repeated,) = plan(
            sample_songs, song="Lorem", keys=("G",), repeat_chorus=True, skip=("Verse 2",)
        )
        (plain,) = plan(sample_songs, song="Lorem", keys=("G",), skip=("Verse 2",))

        # Assert
        assert note_order(plain.notes)[:2] == ["no {composer}", "dropped Verse 2"]
        assert note_order(repeated.notes) == note_order(plain.notes)

    def test_a_skip_is_named_as_asked_and_its_notes_are_kept_once(self, sample_songs: Path) -> None:
        """When a skip comes with --repeat-chorus, plan_sheets should keep the notes once.

        The arranged song is built with no skip, so the note that the skip doubles the chorus
        in the road map comes from the arrangement step.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        write_song(sample_songs, "Lorem", *KEY_CHANGE)

        # Act
        (arranged,) = plan(
            sample_songs,
            song="Lorem",
            keys=("A",),
            no_key_change=True,
            repeat_chorus=True,
            skip=("Verse 2",),
        )
        (plain,) = plan(
            sample_songs, song="Lorem", keys=("A",), no_key_change=True, skip=("Verse 2",)
        )

        # Assert
        assert arranged.target.name == (
            "Lorem - A (no key change, chorus repeated, no verse 2).docx"
        )
        for notes in (arranged.notes, plain.notes):
            assert sum("leaves C twice running" in note for note in notes) == 1
            assert sum(note.startswith("dropped") for note in notes) == 1


class TestPlanSheetsAsName:
    """Tests of the notes `plan_sheets` gives for an ``--as`` name."""

    def test_a_name_check_cannot_read_gets_one_note(self, sample_songs: Path) -> None:
        """When the --as name is not one kind_from_name reads, plan_sheets should say so once.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Act
        (sheet,) = plan(sample_songs, keys=("G",), as_name="Lorem new.docx")

        # Assert
        assert [note for note in sheet.notes if "sheets check will not know" in note] == [
            "sheets check will not know what kind of sheet this name is; a name like "
            '"Lorem - G (one key).docx" can be checked'
        ]

    def test_a_name_check_can_read_gets_no_note(self, sample_songs: Path) -> None:
        """When the --as name is one kind_from_name reads, plan_sheets should add no note.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Act
        (sheet,) = plan(sample_songs, keys=("G",), as_name="Lorem - G (one key).docx")

        # Assert
        assert not any("sheets check will not know" in note for note in sheet.notes)

    def test_an_existing_name_is_planned_as_an_as_sheet_under_overwrite(
        self, sample_songs: Path
    ) -> None:
        """When --as names an existing file with --overwrite, plan_sheets should target it.

        Function under test: :func:`songsheets.commands.build.plan_sheets`
        """
        # Arrange
        existing = sample_songs / SONG / "Lorem new.docx"
        existing.write_bytes(b"x")

        # Act
        (sheet,) = plan(sample_songs, keys=("G",), as_name="Lorem new.docx", overwrite=True)

        # Assert
        assert (sheet.target, sheet.as_sheet) == (existing, True)
        assert existing.read_bytes() == b"x"
