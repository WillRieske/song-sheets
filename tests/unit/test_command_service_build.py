"""Tests for reading a service folder and building its files in memory.

Every test builds a chart or a combined file, so the module sets the Lorem CCLI license
(``lorem_license``). An autouse fixture hides any ``service-defaults.txt`` that lies outside
the test's own temp folder, so a real file on the machine cannot change a result.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from songsheets.chordpro import Song
from songsheets.commands import CommandError
from songsheets.commands import service as service_module
from songsheets.commands.service import Plan, plan_service
from songsheets.compose import keyed_chart
from songsheets.compose.sections import skipped_sections
from songsheets.docx_io import Document, Line, Run, from_bytes, to_bytes
from songsheets.service import defaults as defaults_module
from songsheets.service.hymnal_index import index_path
from songsheets.service.resolve import combined_file_names
from songsheets.service.shortcuts import shortcut_name
from tests.compose_helpers import license_words_in, song_of, texts
from tests.service_defaults import defaults_only_inside_the_temp_folder  # noqa: F401
from tests.service_folder import (
    BODIES,
    DESCRIPTION_NAME,
    FIRST_SONG,
    SECOND_SONG,
    TITLES,
    edit_description,
    make_service,
)
from tests.service_tree import write_source

pytestmark = pytest.mark.usefixtures("lorem_license", "defaults_only_inside_the_temp_folder")

NAMES = combined_file_names(date(2026, 1, 4))
SHORTCUTS = [shortcut_name(1, FIRST_SONG), shortcut_name(2, SECOND_SONG)]


def songs_of(description: Path) -> Path:
    """Return the Songs folder ``make_service`` made beside ``description``'s services folder."""
    return description.parents[2] / "Songs"


def plan_of(description: Path, *, hymnal: str | None = None, no_hymnal: bool = False) -> Plan:
    """Plan ``description`` against the Songs folder ``make_service`` made."""
    return plan_service(description, songs_of(description), hymnal=hymnal, no_hymnal=no_hymnal)


def planned_names(description: Path) -> list[str]:
    """Return the names of the files a run would write for ``description``."""
    return [planned.target.name for planned in plan_of(description).files]


def printed_of(plan: Plan, index: int) -> list[str]:
    """Return the printed lines of the ``index``-th planned file (0 chords, 1 lyrics)."""
    return texts(from_bytes(plan.files[index].data))


def lorem_chart(*, license_line: bool = True) -> Document:
    """Return an existing chart to paste: a keyed chart titled ``Pasted Lorem``.

    With ``license_line`` false a last line without the license is added, as a chart that
    never had one.
    """
    song = song_of("{title: Pasted Lorem}", "{meta: ccli 0000000}", *BODIES[0])
    document = keyed_chart(song, ("G",)).document
    if license_line:
        return document
    last = document.paragraphs[-1]
    extra = Line((Run("Lorem ipsum", 6),), 6)
    return replace(
        document,
        paragraphs=(*document.paragraphs[:-1], replace(last, lines=(*last.lines, extra))),
    )


def write_chart(description: Path, document: Document) -> None:
    """Save ``document`` in the first song's folder as the chart that ``chart: alt`` finds."""
    folder = songs_of(description) / FIRST_SONG
    (folder / f"{FIRST_SONG} - G alt.docx").write_bytes(to_bytes(document))


def chart_song_lines(option: str) -> list[str]:
    """Return a description of one song with ``chart: alt`` and ``option`` after it."""
    return ["date: 2026-01-04", "", f"song {FIRST_SONG} | key G | chart: alt {option}".rstrip()]


def remove_source(description: Path) -> None:
    """Delete the first song's song source, as for a song that was never imported."""
    (songs_of(description) / FIRST_SONG / f"{FIRST_SONG}.cho").unlink()


class TestPlanService:
    def test_plans_the_two_files_and_a_shortcut_per_song(self, tmp_path: Path) -> None:
        """When a service has two songs, plan_service should plan both files and two shortcuts.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        names = planned_names(description)

        # Assert
        assert names == [NAMES.chords, NAMES.lyrics, *SHORTCUTS]

    def test_writes_nothing(self, tmp_path: Path) -> None:
        """When a service is planned, plan_service should leave the service folder as it was.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        before = sorted(path.name for path in description.parent.iterdir())

        # Act
        plan_of(description)

        # Assert
        assert sorted(path.name for path in description.parent.iterdir()) == before

    def test_the_reading_text_comes_from_the_notes_file(self, tmp_path: Path) -> None:
        """When a reading names paragraphs, plan_service should print their text.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        printed = printed_of(plan_of(description), 0)

        # Assert
        assert "Lorem ipsum dolor." in printed
        assert "All: Sit amet consectetur." in printed

    def test_a_changed_notes_file_stops_the_run_and_names_the_reading(self, tmp_path: Path) -> None:
        """When the notes no longer match a reading's hash, plan_service should name the reading.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        (description.parent / "notes.txt").write_text("Changed.\n\nAlso changed.\n", "utf-8")

        # Act & Assert
        with pytest.raises(CommandError, match="Lorem 1:2, 6"):
            plan_of(description)

    def test_a_reading_past_the_end_of_the_notes_names_the_reading(self, tmp_path: Path) -> None:
        """When a reading names paragraphs the notes lack, plan_service should name the reading.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(
            tmp_path,
            lines=[
                "date: 2026-01-04",
                "readings-from: notes.txt",
                "",
                "item CTW | reading Lorem 1:2 ESV | paragraphs 3-9 @0000",
                f"song {FIRST_SONG} | key G",
            ],
        )

        # Act & Assert
        with pytest.raises(CommandError, match="Lorem 1:2 ESV"):
            plan_of(description)

    def test_a_typed_reading_needs_no_notes_file(self, tmp_path: Path) -> None:
        """When a reading carries its own text, plan_service should print it with no notes file.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(
            tmp_path,
            lines=[
                "date: 2026-01-04",
                "",
                "item Lorem | reading Lorem 1:2 ESV | text: Lorem ipsum.",
                f"song {FIRST_SONG} | key G",
            ],
        )

        # Act
        printed = printed_of(plan_of(description), 0)

        # Assert
        assert any("Lorem ipsum." in text for text in printed)

    def test_an_abbreviated_reading_heading_is_reported_with_the_chords_file_name(
        self, tmp_path: Path
    ) -> None:
        """When a reading heading is abbreviated, plan_service should report it under the file.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(
            tmp_path,
            lines=[
                "date: 2026-01-04",
                "",
                "item Responsive Reading | reading 1 Thessalonians 5:16-18, 23 NIV"
                " | text: Lorem ipsum.",
                f"song {FIRST_SONG} | key G",
            ],
        )

        # Act
        plan = plan_of(description)

        # Assert
        said = f"{NAMES.chords}: reading heading abbreviated to fit its column: "
        assert any(note.startswith(said) for note in plan.notes)

    def test_a_song_with_no_folder_stops_the_run(self, tmp_path: Path) -> None:
        """When a song matches no folder, plan_service should raise CommandError naming it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(
            tmp_path, lines=["date: 2026-01-04", "", "song Nullus Cantus | key G"]
        )

        # Act & Assert
        with pytest.raises(CommandError, match="Nullus Cantus"):
            plan_of(description)

    def test_a_song_that_cannot_be_built_names_it(self, tmp_path: Path) -> None:
        """When a song's source has no chords, plan_service should name the song's line number.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(
            tmp_path, lines=["date: 2026-01-04", "", "song Lorem Ipsum | key G"]
        )

        # Act & Assert
        with pytest.raises(CommandError, match=r"song 1, .*no chords"):
            plan_of(description)

    def test_the_printed_title_comes_from_the_song_source(self, tmp_path: Path) -> None:
        """When a source's {title} differs from its folder name, plan_service should print it.

        Both combined files print the title, never the folder name.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        plan = plan_of(description, hymnal="TWC")

        # Assert
        chords, lyrics = printed_of(plan, 0), printed_of(plan, 1)
        assert any(text.startswith(TITLES[0]) for text in chords)
        assert any(text.startswith(TITLES[0]) for text in lyrics)
        assert f"{TITLES[1]}  #133" in lyrics
        assert SECOND_SONG not in chords + lyrics
        assert f"{SECOND_SONG}  #133" not in lyrics

    def test_no_lyrics_file_is_planned_when_the_description_says_none(self, tmp_path: Path) -> None:
        """When the description says lyrics-file: none, plan_service should plan no lyrics file.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        lines = [*description.read_text(encoding="utf-8").splitlines(), "lyrics-file: none"]
        description.write_text("\n".join(lines) + "\n", encoding="utf-8")

        # Act
        names = planned_names(description)

        # Assert
        assert names == [NAMES.chords, *SHORTCUTS]

    def test_the_skipped_tail_of_the_lyrics_file_keeps_a_hymns_title_line(
        self, tmp_path: Path
    ) -> None:
        """When a hymn is in the skipped tail, plan_service should keep its title and number.

        The bulletin command reads that line, so only the hymn's words are left out.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        edit_description(description, "hymnal 133", "hymnal 133\nlyrics-file: skip last 1 song")

        # Act
        plan = plan_of(description, hymnal="TWC")

        # Assert
        lyrics = printed_of(plan, 1)
        assert f"{TITLES[1]}  #133" in lyrics
        # Whole-line matches: the song's words are "Sit amet consectetur", where the reading
        # in the same file is "All: Sit amet consectetur." and so is not a match.
        assert "Sit amet consectetur" not in lyrics
        assert any(text.endswith("  (133)") for text in printed_of(plan, 0))
        assert "Lorem ipsum dolor" in lyrics

    def test_no_hymnal_chosen_prints_no_number_and_says_so(self, tmp_path: Path) -> None:
        """When no hymnal is chosen, plan_service should print no number and note the line's.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        plan = plan_of(description)

        # Assert
        assert plan.hymnal.hymnals == ()
        assert not any("(133)" in text for text in printed_of(plan, 0))
        assert not any("#133" in text for text in printed_of(plan, 1))
        assert "Sit amet consectetur" in printed_of(plan, 1)
        assert any("hymnal 133 is not printed" in note for note in plan.notes)

    def test_a_chosen_hymnal_prints_the_service_lines_number_in_both_files(
        self, tmp_path: Path
    ) -> None:
        """When a hymnal is chosen, plan_service should print the number in chords and lyrics.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        plan = plan_of(description, hymnal="TWC")

        # Assert
        assert plan.hymnal.names == "TWC"
        assert any(text.endswith("  (133)") for text in printed_of(plan, 0))
        assert any(text.endswith("  #133") for text in printed_of(plan, 1))

    def test_a_song_sources_own_number_is_used_for_the_chosen_hymnal(self, tmp_path: Path) -> None:
        """When the song source lists the chosen hymnal, plan_service should print its number.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        source = songs_of(description) / FIRST_SONG / f"{FIRST_SONG}.cho"
        source.write_text(
            "{meta: hymnal TWC 27}\n{meta: hymnal ABC 9}\n" + source.read_text(encoding="utf-8"),
            encoding="utf-8",
        )

        # Act
        twc = plan_of(description, hymnal="TWC")
        other = plan_of(description, hymnal="XYZ")

        # Assert
        assert any(text.endswith("  (27)") for text in printed_of(twc, 0))
        assert not any("(27)" in text for text in printed_of(other, 0))

    def test_both_hymnal_flags_are_refused(self, tmp_path: Path) -> None:
        """When --hymnal and --no-hymnal are both given, plan_service should raise CommandError.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act & Assert
        with pytest.raises(CommandError, match="--no-hymnal"):
            plan_of(description, hymnal="TWC", no_hymnal=True)

    def test_the_church_defaults_file_chooses_the_hymnal(self, tmp_path: Path) -> None:
        """When a defaults file above the service names a hymnal, plan_service should use it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        (description.parent.parent / "service-defaults.txt").write_text(
            "hymnal: TWC\n", encoding="utf-8"
        )

        # Act
        chosen = plan_of(description)
        turned_off = plan_of(description, no_hymnal=True)

        # Assert
        assert chosen.hymnal.names == "TWC"
        assert "service-defaults.txt" in chosen.hymnal.source
        assert turned_off.hymnal.hymnals == ()

    def test_a_faulty_defaults_file_stops_a_run_that_names_the_hymnal(self, tmp_path: Path) -> None:
        """When the defaults file has a fault, plan_service should stop even with --hymnal given.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        path = description.parent.parent / "service-defaults.txt"
        path.write_text("color: red\n", encoding="utf-8")

        # Act & Assert
        with pytest.raises(CommandError, match=r"service-defaults\.txt, line 1: not a setting"):
            plan_of(description, hymnal="TWC")

    def test_a_failed_search_for_the_defaults_file_names_the_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When looking for the defaults file fails, plan_service should name the folder.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)

        def refuse(folder: Path) -> Path | None:
            raise PermissionError("Lorem denied")

        monkeypatch.setattr(defaults_module, "find", refuse)

        # Act & Assert
        with pytest.raises(CommandError, match=r"cannot look for service-defaults\.txt") as caught:
            plan_of(description)
        assert str(description.parent) in str(caught.value)

    def test_a_defaults_file_that_is_not_utf8_is_refused(self, tmp_path: Path) -> None:
        """When the defaults file is not UTF-8 text, plan_service should raise CommandError.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        path = description.parent.parent / "service-defaults.txt"
        path.write_bytes(b"church: Lorem \xff\xfe\n")

        # Act & Assert
        with pytest.raises(CommandError, match="cannot be read as UTF-8 text") as caught:
            plan_of(description)
        assert str(path) in str(caught.value)

    def test_a_defaults_file_that_cannot_be_opened_is_refused(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When reading the defaults file fails, plan_service should say it cannot be read.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        (description.parent.parent / "service-defaults.txt").write_text(
            "church: Lorem Ipsum Church\n", encoding="utf-8"
        )

        def refuse(path: Path) -> defaults_module.Defaults:
            raise PermissionError("Lorem denied")

        monkeypatch.setattr(defaults_module, "read", refuse)

        # Act & Assert
        with pytest.raises(CommandError, match=r"service-defaults\.txt cannot be read: .*Lorem"):
            plan_of(description)

    def test_the_defaults_files_church_reaches_the_plan(self, tmp_path: Path) -> None:
        """When the defaults file names a church, plan_service should print it after the date.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        (description.parent.parent / "service-defaults.txt").write_text(
            "church: Lorem Ipsum Church\n", encoding="utf-8"
        )

        # Act
        plan = plan_of(description)

        # Assert
        assert printed_of(plan, 0)[0].endswith("  Lorem Ipsum Church")

    def test_the_descriptions_church_beats_the_defaults_file(self, tmp_path: Path) -> None:
        """When both name a church, plan_service should print the description's.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        (description.parent.parent / "service-defaults.txt").write_text(
            "church: Dolor Sit Church\n", encoding="utf-8"
        )
        edit_description(description, "date:", "church: Lorem Ipsum Church\ndate:")

        # Act
        plan = plan_of(description)

        # Assert
        assert printed_of(plan, 0)[0].endswith("  Lorem Ipsum Church")
        assert "Dolor" not in printed_of(plan, 0)[0]

    def test_a_church_is_printed_after_the_date_in_both_files(self, tmp_path: Path) -> None:
        """When a service has a church, plan_service should print it on both files' first line.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        edit_description(description, "date:", "church: Lorem Ipsum Church\ndate:")

        # Act
        plan = plan_of(description)

        # Assert
        assert printed_of(plan, 0)[0].endswith("  Lorem Ipsum Church")
        assert printed_of(plan, 1)[0].endswith("  Lorem Ipsum Church")

    def test_no_church_leaves_the_first_line_as_the_date(self, tmp_path: Path) -> None:
        """When a service has no church, plan_service should print the date alone.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        plan = plan_of(description)

        # Assert
        assert "Church" not in printed_of(plan, 0)[0]
        assert not any("date line" in note for note in plan.notes)

    def test_a_date_line_note_is_reported_with_the_files_name(self, tmp_path: Path) -> None:
        """When a church's name cannot fit, plan_service should report it under the file's name.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        name = "Lorem Ipsum " * 40
        edit_description(description, "date:", f"church: {name.strip()}\ndate:")

        # Act
        plan = plan_of(description)

        # Assert
        wide = "the date line is wider than the column and is not cut"
        assert f"{NAMES.chords}: {wide}" in plan.notes
        assert f"{NAMES.lyrics}: {wide}" in plan.notes

    def test_a_relative_description_path_still_finds_the_defaults_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the description is given as a bare file name, plan_service should still look above.

        This is how the command runs from inside the service folder. The targets it plans
        are absolute paths, whatever the working folder.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        (description.parent.parent / "service-defaults.txt").write_text(
            "hymnal: TWC\n", encoding="utf-8"
        )
        monkeypatch.chdir(description.parent)

        # Act
        plan = plan_service(Path(DESCRIPTION_NAME), songs_of(description))

        # Assert
        assert plan.hymnal.names == "TWC"
        assert all(item.target.is_absolute() for item in plan.files)

    def test_a_capo_builds_the_lower_chart_and_prints_the_cue(self, tmp_path: Path) -> None:
        """When a song line has a capo, plan_service should print the capo cue on its chart.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        edit_description(description, "| key G\n", "| key Bb | capo 3\n")

        # Act
        printed = printed_of(plan_of(description), 0)

        # Assert
        assert any("capo 3 (Bb)" in text for text in printed)

    def test_a_note_is_printed_as_a_cue(self, tmp_path: Path) -> None:
        """When a song line has a note, plan_service should print it as a cue on the chart.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        edit_description(description, "| key G\n", "| key G | note: lorem cue\n")

        # Act
        printed = printed_of(plan_of(description), 0)

        # Assert
        assert any("lorem cue" in text for text in printed)

    def test_a_chart_option_pastes_the_named_chart(self, tmp_path: Path) -> None:
        """When a song has a chart: option, plan_service should paste that chart, license cut.

        A pasted chart is pasted as it is, so it is not given the hymnal number; the plan
        says so in a note.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(
            tmp_path,
            lines=[
                "date: 2026-01-04",
                "",
                f"song {FIRST_SONG} | key G | chart: alt | hymnal 133",
            ],
        )
        chart = lorem_chart()
        write_chart(description, chart)

        # Act
        plan = plan_of(description, hymnal="TWC")

        # Assert
        printed = printed_of(plan, 0)
        assert license_words_in(texts(chart))
        assert any(text.startswith("Pasted Lorem") for text in printed)
        assert not any("(133)" in text for text in printed)
        assert not license_words_in(printed)
        assert any(
            note.startswith("song 1, ") and "pasted chart is not given the hymnal number" in note
            for note in plan.notes
        )

    def test_a_chart_song_with_no_source_and_a_hymnal_number_builds(self, tmp_path: Path) -> None:
        """When a chart: song has no song source and a number, plan_service should still build.

        The chart is pasted, and the lyrics file's title-and-number line takes its title from
        the song folder's name.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path, lines=chart_song_lines("| hymnal 133"))
        write_chart(description, lorem_chart())
        remove_source(description)

        # Act
        plan = plan_of(description, hymnal="TWC")

        # Assert
        assert any(text.startswith("Pasted Lorem") for text in printed_of(plan, 0))
        assert f"{FIRST_SONG}  #133" in printed_of(plan, 1)
        assert plan.files[-1].shortcut_target == songs_of(description) / FIRST_SONG

    def test_a_chart_song_with_no_source_whose_words_are_needed_names_the_song(
        self, tmp_path: Path
    ) -> None:
        """When a chart: song with no source must print its words, plan_service should say so.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path, lines=chart_song_lines(""))
        write_chart(description, lorem_chart())
        remove_source(description)

        # Act & Assert
        with pytest.raises(
            CommandError, match=r"song 1, .*needs a song source for its words in the lyrics file"
        ):
            plan_of(description)

    @pytest.mark.parametrize(
        "lyrics_line",
        [
            pytest.param("lyrics-file: none", id="no lyrics file"),
            pytest.param("lyrics-file: skip last 1 song", id="in the skipped tail"),
        ],
    )
    def test_a_chart_song_with_no_source_that_is_not_in_the_lyrics_file_builds(
        self, tmp_path: Path, lyrics_line: str
    ) -> None:
        """When a chart: song with no source is not in the lyrics file, plan_service builds.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(
            tmp_path,
            lines=[
                "date: 2026-01-04",
                lyrics_line,
                "",
                f"song {SECOND_SONG} | key G",
                f"song {FIRST_SONG} | key G | chart: alt",
            ],
        )
        write_chart(description, lorem_chart())
        remove_source(description)

        # Act
        plan = plan_of(description)

        # Assert
        assert any(text.startswith("Pasted Lorem") for text in printed_of(plan, 0))

    @pytest.mark.parametrize(
        ("make_bad", "name"),
        [
            pytest.param(lambda path: path.write_text("{title: Lorem", encoding="utf-8"), ".cho"),
            pytest.param(lambda path: path.write_bytes(b"not a word file"), ".docx"),
        ],
        ids=["an unparseable song source", "a chart that is not a Word file"],
    )
    def test_a_song_file_that_cannot_be_read_names_the_song(
        self, tmp_path: Path, make_bad: Callable[[Path], object], name: str
    ) -> None:
        """When a song's source or pasted chart cannot be read, plan_service names its line.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path, lines=chart_song_lines("| hymnal 133"))
        write_chart(description, lorem_chart())
        folder = songs_of(description) / FIRST_SONG
        make_bad(
            folder / f"{FIRST_SONG}.cho" if name == ".cho" else folder / "Dolor Sit - G alt.docx"
        )

        # Act & Assert
        with pytest.raises(CommandError, match=r"song 1, "):
            plan_of(description)

    @pytest.mark.parametrize(
        ("option", "with_chart", "expected"),
        [
            ("note: capo 3", False, "capo"),
            ("chart: alt", True, "no license number"),
        ],
        ids=["a warning of the description", "a note of a build"],
    )
    def test_warnings_and_build_notes_are_reported(
        self, tmp_path: Path, option: str, with_chart: bool, expected: str
    ) -> None:
        """When the description warns or a build has a note, plan_service should report it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(
            tmp_path,
            lines=["date: 2026-01-04", "", f"song {FIRST_SONG} | key G | {option}"],
        )
        if with_chart:
            write_chart(description, lorem_chart(license_line=False))

        # Act
        plan = plan_of(description)

        # Assert
        assert any(expected in note for note in plan.notes)

    @pytest.mark.parametrize("error", [OSError("no folder"), ValueError("no drive letter")])
    def test_a_shortcut_that_cannot_be_made_stops_the_run(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
    ) -> None:
        """When a shortcut cannot be made, plan_service should raise CommandError naming it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)

        def refuse(target: Path) -> bytes:
            raise error

        monkeypatch.setattr("songsheets.commands.service.shortcut_bytes", refuse)

        # Act & Assert
        with pytest.raises(CommandError, match=f"the shortcut to {FIRST_SONG}: "):
            plan_of(description)


def song_names(description: Path) -> list[str]:
    """Return the song folder names a service description lists, in order."""
    return [
        line[len("song ") :].split(" | ")[0]
        for line in description.read_text(encoding="utf-8").splitlines()
        if line.startswith("song ")
    ]


def retitle(root: Path, name: str, title: str, *, extra: str = "") -> None:
    """Give the song source of folder ``name`` the title ``title``, with ``extra`` lines first."""
    source = next((root / "Songs").rglob(f"{name}.cho"))
    kept = [
        line
        for line in source.read_text(encoding="utf-8").splitlines()
        if not line.startswith("{title:")
    ]
    source.write_text(f"{extra}{{title: {title}}}\n" + "\n".join(kept) + "\n", encoding="utf-8")


def write_index(root: Path, code: str, content: str | bytes) -> None:
    """Write hymnal ``code``'s index file into the Songs folder under ``root``."""
    path = index_path(root / "Songs", code)
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, str):
        path.write_text(content, encoding="utf-8")
    else:
        path.write_bytes(content)


class TestPlanServiceIndex:
    def test_a_title_that_equals_a_first_line_takes_that_hymns_number(self, tmp_path: Path) -> None:
        """When a title equals an index first line, plan_service should print its number.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        retitle(tmp_path, song_names(description)[0], "Lorem Ipsum Dolor Sit Amet")
        write_index(tmp_path, "TWC", "7\tLorem ipsum dolor sit amet\tAMET\n")

        # Act
        plan = plan_service(description, tmp_path / "Songs", hymnal="TWC")

        # Assert
        assert any(text.endswith("  (7)") for text in texts(from_bytes(plan.files[0].data)))
        assert any(text.endswith("  #7") for text in texts(from_bytes(plan.files[1].data)))
        assert any("{meta: hymnal TWC 7}" in note for note in plan.notes)

    @pytest.mark.parametrize("number", ["133a", "\u0663"], ids=["letter", "digit"])
    def test_an_index_number_that_is_not_plain_digits_is_not_printed(
        self, tmp_path: Path, number: str
    ) -> None:
        """When the index row's number is not ASCII digits, plan_service should say so and skip it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        retitle(tmp_path, song_names(description)[0], "Lorem Ipsum Dolor Sit Amet")
        write_index(tmp_path, "TWC", f"{number}\tLorem ipsum dolor sit amet\tAMET\n")

        # Act
        plan = plan_service(description, tmp_path / "Songs", hymnal="TWC")

        # Assert
        title = "Lorem Ipsum Dolor Sit Amet"
        printed = [t for f in plan.files[:2] for t in texts(from_bytes(f.data)) if title in t]
        assert printed
        assert not any("#" in text or "(" in text for text in printed)
        assert any("is not a whole number" in note for note in plan.notes)
        assert not any("{meta: hymnal TWC" in note for note in plan.notes)

    def test_a_title_that_only_starts_a_first_line_gets_a_note_and_no_number(
        self, tmp_path: Path
    ) -> None:
        """When a title only starts a first line, plan_service should print no number.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        retitle(tmp_path, song_names(description)[0], "Consectetur Adipiscing Elit")
        write_index(tmp_path, "TWC", "2\tConsectetur adipiscing elit! Sed do\tELIT\n")

        # Act
        plan = plan_service(description, tmp_path / "Songs", hymnal="TWC")

        # Assert
        assert not any(text.endswith("  (2)") for text in texts(from_bytes(plan.files[0].data)))
        assert not any(text.endswith("  #2") for text in texts(from_bytes(plan.files[1].data)))
        assert any("might be hymn 2" in note for note in plan.notes)
        assert any("{meta: hymnal TWC 2}" in note for note in plan.notes)
        # Only the first two words of the first line may be quoted (rule 7.1).
        note = next(note for note in plan.notes if "might be hymn 2" in note)
        assert "Consectetur adipiscing..." in note
        assert "adipiscing elit" not in note

    def test_a_title_that_starts_two_first_lines_gets_a_note_listing_them(
        self, tmp_path: Path
    ) -> None:
        """When a title starts two first lines, plan_service should list both in a note.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        retitle(tmp_path, song_names(description)[0], "Lorem Ipsum Dolor Sit")
        write_index(
            tmp_path,
            "TWC",
            "1\tLorem ipsum dolor sit amet\tAMET\n3\tLorem ipsum dolor sit elit\tELIT\n",
        )

        # Act
        plan = plan_service(description, tmp_path / "Songs", hymnal="TWC")

        # Assert
        note = next(note for note in plan.notes if "more than one hymn" in note)
        assert "1 (Lorem ipsum...)" in note
        assert "3 (Lorem ipsum...)" in note
        assert "dolor sit" not in note

    def test_a_title_in_no_index_row_adds_no_note(self, tmp_path: Path) -> None:
        """When a title matches no index row, plan_service should print no number and say nothing.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        retitle(tmp_path, song_names(description)[0], "Sed Do Eiusmod Tempor")
        write_index(tmp_path, "TWC", "7\tLorem ipsum dolor sit amet\tAMET\n")

        # Act
        plan = plan_service(description, tmp_path / "Songs", hymnal="TWC")

        # Assert
        assert not any("hymn" in note for note in plan.notes)
        assert not any(text.endswith("  (7)") for text in texts(from_bytes(plan.files[0].data)))

    def test_a_number_on_the_service_line_wins_over_the_index(self, tmp_path: Path) -> None:
        """When the service line has a number, plan_service should keep it and say nothing.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        retitle(tmp_path, song_names(description)[1], "Lorem Ipsum Dolor Sit Amet")
        write_index(tmp_path, "TWC", "99\tLorem ipsum dolor sit amet\tAMET\n")

        # Act
        plan = plan_service(description, tmp_path / "Songs", hymnal="TWC")

        # Assert
        printed = texts(from_bytes(plan.files[0].data))
        assert any(text.endswith("  (133)") for text in printed)
        assert not any("(99)" in text for text in printed)
        assert not any("index" in note for note in plan.notes)

    def test_a_number_in_the_song_source_wins_over_the_index(self, tmp_path: Path) -> None:
        """When the song source has a number for the hymnal, plan_service should keep it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        retitle(
            tmp_path,
            song_names(description)[0],
            "Lorem Ipsum Dolor Sit Amet",
            extra="{meta: hymnal TWC 27}\n",
        )
        write_index(tmp_path, "TWC", "99\tLorem ipsum dolor sit amet\tAMET\n")

        # Act
        plan = plan_service(description, tmp_path / "Songs", hymnal="TWC")

        # Assert
        printed = texts(from_bytes(plan.files[0].data))
        assert any(text.endswith("  (27)") for text in printed)
        assert not any("(99)" in text for text in printed)

    def test_another_hymnals_index_is_not_read(self, tmp_path: Path) -> None:
        """When only another hymnal has an index, plan_service should give no number from it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        retitle(tmp_path, song_names(description)[0], "Lorem Ipsum Dolor Sit Amet")
        write_index(tmp_path, "ABC", "7\tLorem ipsum dolor sit amet\tAMET\n")

        # Act
        plan = plan_service(description, tmp_path / "Songs", hymnal="TWC")

        # Assert
        assert not any("(7)" in text for text in texts(from_bytes(plan.files[0].data)))

    def test_an_index_that_cannot_be_read_is_a_note_not_an_error(self, tmp_path: Path) -> None:
        """When the index is not UTF-8 text, plan_service should note it and carry on.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        write_index(tmp_path, "TWC", "7\tLorem ipsum\tAMET\n".encode("utf-16"))

        # Act
        plan = plan_service(description, tmp_path / "Songs", hymnal="TWC")

        # Assert
        assert any("cannot be read" in note for note in plan.notes)

    def test_no_hymnal_chosen_reads_no_index(self, tmp_path: Path) -> None:
        """When no hymnal is chosen, plan_service should not read an index at all.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)
        write_index(tmp_path, "TWC", "7\tLorem ipsum\tAMET\n".encode("utf-16"))

        # Act
        plan = plan_service(description, tmp_path / "Songs")

        # Assert
        assert not any("cannot be read" in note for note in plan.notes)


ROADMAP_BODY = (
    "{key: G}",
    "{x_roadmap: V1-C-V2-C}",
    "{start_of_verse: Verse 1}",
    "[G]Quis nostrud exercitation",
    "{end_of_verse}",
    "{start_of_verse: Verse 2}",
    "[G]Ullamco laboris nisi",
    "{end_of_verse}",
    "{start_of_chorus}",
    "[C]Duis aute irure",
    "{end_of_chorus}",
)
"""A first song with two verses, a chorus and a road map of its own; its words appear
nowhere else in the Lorem service (the reading text holds ``Lorem ipsum dolor``)."""

KEY_CHANGE_BODY = (
    "{key: G}",
    "{start_of_chorus}",
    "[C]Velit esse [D]cillum",
    "{end_of_chorus}",
    "{key: A}",
    "{start_of_chorus}",
    "[D]Velit esse [E]cillum",
    "{end_of_chorus}",
)
"""A first song whose chorus is written again after a key change to A."""

KEY_CHANGE_ROADMAP_BODY = (
    "{key: G}",
    "{start_of_verse: Verse 1}",
    "[G]Quis nostrud exercitation",
    "{end_of_verse}",
    "{start_of_verse: Verse 2}",
    "[G]Ullamco laboris nisi",
    "{end_of_verse}",
    "{start_of_chorus}",
    "[C]Duis aute irure",
    "{end_of_chorus}",
    "{key: A}",
    "{start_of_chorus}",
    "[D]Duis aute irure",
    "{end_of_chorus}",
)
"""A first song with two verses and a chorus that is written again after a key change."""

TWO_CHORUS_BODY = (
    "{key: G}",
    "{start_of_verse: Verse 1}",
    "[G]Quis nostrud exercitation",
    "{end_of_verse}",
    "{start_of_chorus}",
    "[C]Duis aute irure",
    "{end_of_chorus}",
    "{start_of_chorus}",
    "[C]Dolor in reprehenderit",
    "{end_of_chorus}",
)
"""A first song with a verse and two choruses that differ in words."""

FIRST = f"song 1, {FIRST_SONG}: "
"""How a run's message about the first song begins."""


def with_first_song(tmp_path: Path, option: str, *body: str) -> Path:
    """Make the Lorem service with the first song's source ``body`` and ``option`` on its line."""
    description = make_service(tmp_path)
    write_source(songs_of(description) / FIRST_SONG, title=TITLES[0], body=body)
    edit_description(description, "| key G\n", f"| {option}\n")
    return description


def with_pasted_chart(tmp_path: Path, option: str, *body: str) -> Path:
    """Make the Lorem service with a ``chart: alt`` first song, its source ``body`` and chart."""
    description = make_service(tmp_path, lines=chart_song_lines(option))
    write_source(songs_of(description) / FIRST_SONG, title=TITLES[0], body=body)
    write_chart(description, lorem_chart())
    return description


class TestPlanServiceRoadmapAndMinorKeys:
    """Tests of :func:`songsheets.commands.service.plan_service`: road map and minor keys."""

    def test_a_road_map_repeats_a_verse_and_drops_the_rest(self, tmp_path: Path) -> None:
        """When a song line has a road map, plan_service should build the song to it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, "key G | roadmap V1-V1-C", *ROADMAP_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        chords, lyrics = printed_of(plan, 0), printed_of(plan, 1)
        assert any(text.startswith("V1-V1-C") for text in chords)
        assert not any("Ullamco laboris" in text for text in chords + lyrics)
        assert sum("Quis nostrud" in text for text in lyrics) == 1
        assert any("(Verse 1)" in text for text in lyrics)
        assert [note for note in plan.notes if "Verse 2" in note] == [
            f"{FIRST}the road map leaves out Verse 2"
        ]

    def test_skip_applies_after_the_road_map(self, tmp_path: Path) -> None:
        """When a song line has a road map and skip, plan_service should drop both, noted once.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        option = "key G | roadmap V1-C | skip Verse 2"
        description = with_first_song(tmp_path, option, *ROADMAP_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        assert [note for note in plan.notes if "Verse 2" in note] == [
            f"{FIRST}the road map leaves out Verse 2"
        ]
        assert not any("Ullamco laboris" in text for text in printed_of(plan, 0))

    def test_a_road_map_supplies_a_missing_one(self, tmp_path: Path) -> None:
        """When the source has no road map, plan_service should print the line's, no note.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        body = tuple(line for line in ROADMAP_BODY if not line.startswith("{x_roadmap"))
        description = with_first_song(tmp_path, "key G | roadmap V1-C-V2-C", *body)

        # Act
        plan = plan_of(description)

        # Assert
        assert any(text.startswith("V1-C-V2-C") for text in printed_of(plan, 0))
        assert not any(note.startswith(FIRST) and "x_roadmap" in note for note in plan.notes)

    @pytest.mark.parametrize(
        ("roadmap", "left_out"),
        [("V1-C-V2-C", []), ("V1-C", ["Verse 2"])],
    )
    def test_a_chorus_written_again_in_a_new_key_stays(
        self, tmp_path: Path, roadmap: str, left_out: list[str]
    ) -> None:
        """When a road map names a chorus written again in a new key, plan_service should keep both.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        option = f"key G,A | roadmap {roadmap}"
        description = with_first_song(tmp_path, option, *KEY_CHANGE_ROADMAP_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        assert "Chorus  modulate to A" in printed_of(plan, 0)
        assert [n for n in plan.notes if "road map leaves out" in n] == [
            f"{FIRST}the road map leaves out {name}" for name in left_out
        ]

    @pytest.mark.parametrize(
        ("roadmap", "note"),
        [
            ("V1-V2-Chor", "road map token Chor is taken to mean Chorus"),
            ("V1-V2-C-I", "road map token I has no section, so it makes no slide"),
        ],
    )
    def test_a_guessed_or_missing_token_is_noted(
        self, tmp_path: Path, roadmap: str, note: str
    ) -> None:
        """When a road map token is guessed or names no instrumental, plan_service should note it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, f"key G | roadmap {roadmap}", *ROADMAP_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        assert plan.notes.count(f"{FIRST}{note}") == 1

    def test_skip_that_names_a_section_the_road_map_leaves_out_is_noted_once(
        self, tmp_path: Path
    ) -> None:
        """When skip names the chorus a road map leaves out, plan_service should keep the other one.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        option = "key G | roadmap V1-C | skip Chorus"
        description = with_first_song(tmp_path, option, *TWO_CHORUS_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        lyrics = printed_of(plan, 1)
        assert [n for n in plan.notes if "road map leaves out" in n] == [
            f"{FIRST}the road map leaves out Chorus"
        ]
        assert sum("Dolor in reprehenderit" in text for text in lyrics) == 1
        assert not any("Duis aute irure" in text for text in lyrics)

    @pytest.mark.parametrize(
        ("option", "message"),
        [
            ("key G | roadmap V1-V5-C", "road map token V5 names no section"),
            ("key G | roadmap V1 | skip Verse 1", "the road map and skip leave no section"),
        ],
    )
    def test_a_road_map_that_cannot_be_used_stops_the_run(
        self, tmp_path: Path, option: str, message: str
    ) -> None:
        """When a road map names nothing or leaves nothing, plan_service should name the song.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, option, *ROADMAP_BODY)

        # Act & Assert
        with pytest.raises(CommandError, match=f"^{FIRST}{message}"):
            plan_of(description)

    def test_skip_naming_a_section_the_road_map_names_keeps_the_dropped_note(
        self, tmp_path: Path
    ) -> None:
        """When skip names a section the road map repeats, plan_service should note it as dropped.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        option = "key G | roadmap V1-C-V2-C | skip Chorus"
        description = with_first_song(tmp_path, option, *ROADMAP_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        assert f"{FIRST}dropped Chorus: Duis aute ..." in plan.notes
        assert not any("road map leaves out" in note for note in plan.notes)
        assert any(text.startswith("V1-V2") for text in printed_of(plan, 0))
        assert not any("Duis aute irure" in text for text in printed_of(plan, 1))

    def test_a_road_map_that_drops_a_second_chorus_with_other_words_builds(
        self, tmp_path: Path
    ) -> None:
        """When a road map leaves out a second, different chorus, plan_service should build.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, "key G | roadmap V1-C", *TWO_CHORUS_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        assert f"{FIRST}the road map leaves out Chorus#2" in plan.notes
        assert sum("Duis aute irure" in text for text in printed_of(plan, 1)) == 1
        assert not any("Dolor in reprehenderit" in text for text in printed_of(plan, 1))

    def test_the_road_map_note_stands_where_the_dropped_note_would(self, tmp_path: Path) -> None:
        """When a road map drops a section, plan_service should note it where skip's note is.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        body = ("{tempo: 90}", "{meta: ccli 1234567}", *ROADMAP_BODY)
        (tmp_path / "skip").mkdir()
        (tmp_path / "map").mkdir()
        by_skip = with_first_song(tmp_path / "skip", "key G | skip Verse 2", *body)
        by_road_map = with_first_song(tmp_path / "map", "key G | roadmap V1-C", *body)

        # Act
        noted = [n for n in plan_of(by_skip).notes if n.startswith(FIRST)]
        mapped = [n for n in plan_of(by_road_map).notes if n.startswith(FIRST)]

        # Assert
        # Skipping Verse 2 leaves the chorus twice running, which spec section 6 notes; a road
        # map given whole has no such repeat to note.
        skipped = [note for note in noted if "twice running" not in note]
        assert len(skipped) == len(noted) - 1
        at = next(i for i, note in enumerate(skipped) if "dropped Verse 2" in note)
        assert mapped[at] == f"{FIRST}the road map leaves out Verse 2"
        assert len(mapped) == len(skipped)

    def test_a_pasted_chart_whose_words_are_not_printed_ignores_its_road_map(
        self, tmp_path: Path
    ) -> None:
        """When a chart: song's words are not printed, plan_service should not use its road map.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_pasted_chart(tmp_path, "| roadmap V1-V5 | hymnal 133", *ROADMAP_BODY)

        # Act
        plan = plan_of(description, hymnal="TWC")

        # Assert
        assert f"{FIRST}the pasted chart keeps its own road map" in plan.notes
        assert f"{FIRST}its words are not printed, so the road map is not used" in plan.notes

    def test_a_pasted_chart_keeps_its_road_map(self, tmp_path: Path) -> None:
        """When a chart: song has a road map, plan_service should say the chart keeps its own.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path, lines=chart_song_lines("| roadmap V1"))
        write_chart(description, lorem_chart())

        # Act
        plan = plan_of(description)

        # Assert
        assert f"{FIRST}the pasted chart keeps its own road map" in plan.notes

    def test_a_pasted_chart_with_a_source_notes_no_left_out_section(self, tmp_path: Path) -> None:
        """When a chart: song has a road map, plan_service should not note left-out sections.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_pasted_chart(tmp_path, "| roadmap V1", *ROADMAP_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        assert f"{FIRST}the pasted chart keeps its own road map" in plan.notes
        assert not any("road map leaves out" in note for note in plan.notes)

    def test_a_pasted_chart_song_prints_its_words_in_road_map_order(self, tmp_path: Path) -> None:
        """When a chart: song has a road map, plan_service should order its words by it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_pasted_chart(tmp_path, "| roadmap V1-V1-C", *ROADMAP_BODY)

        # Act
        lyrics = printed_of(plan_of(description), 1)

        # Assert
        assert sum("Quis nostrud" in text for text in lyrics) == 1
        assert "(Verse 1)" in lyrics
        assert not any("Ullamco laboris" in text for text in lyrics)

    def test_a_pasted_chart_with_an_unusable_road_map_stops_the_run(self, tmp_path: Path) -> None:
        """When a chart: song has a road map naming no section, plan_service should stop the run.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_pasted_chart(tmp_path, "| roadmap V1-V5", *ROADMAP_BODY)

        # Act & Assert
        with pytest.raises(CommandError, match=f"^{FIRST}road map token V5 names no section"):
            plan_of(description)

    def test_a_pasted_chart_with_no_source_and_a_road_map_builds(self, tmp_path: Path) -> None:
        """When a chart: song with no source has a road map, plan_service should only note it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path, lines=chart_song_lines("| roadmap V1-V5 | hymnal 133"))
        write_chart(description, lorem_chart())
        remove_source(description)

        # Act
        plan = plan_of(description, hymnal="TWC")

        # Assert
        assert f"{FIRST}the pasted chart keeps its own road map" in plan.notes

    @pytest.mark.parametrize(
        ("option", "cue"),
        [
            ("key Em | capo 2", "capo 2 (Em)"),
            ("key Em,F#m", "Chorus  modulate to F#m"),
            ("key Em", "Chorus  modulate to F#m"),
            ("key Em,F#m | capo 2", "Chorus  modulate to Em"),
            ("key D,E | capo 2", "Chorus  modulate to D"),
        ],
    )
    def test_minor_keys_print_minor_cues(self, tmp_path: Path, option: str, cue: str) -> None:
        """When a song line gives minor keys, plan_service should print minor cues.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, option, *KEY_CHANGE_BODY)

        # Act
        printed = printed_of(plan_of(description), 0)

        # Assert
        assert cue in printed

    @pytest.mark.parametrize(
        ("option", "message"),
        [
            ("key G", "this song is minor; write key Gm or key Em"),
            ("key Db", "this song is minor; write key C#m or key Bbm"),
            ("key Em,A", "this song is minor, and A is a major key; write Am or F#m in its place"),
        ],
    )
    def test_a_minor_song_given_a_major_key_stops_the_run(
        self, tmp_path: Path, option: str, message: str
    ) -> None:
        """When a song marked minor gets a major key, plan_service should ask which was meant.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        body = ("{meta: mode minor}", *KEY_CHANGE_BODY)
        description = with_first_song(tmp_path, option, *body)

        # Act & Assert
        with pytest.raises(CommandError, match=f"^{FIRST}{message}$"):
            plan_of(description)

    def test_a_minor_song_with_a_pasted_chart_given_a_major_key_stops_the_run(
        self, tmp_path: Path
    ) -> None:
        """When a song marked minor with a pasted chart gets a major key, plan_service should stop.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        body = ("{meta: mode minor}", *KEY_CHANGE_BODY)
        description = with_pasted_chart(tmp_path, "", *body)
        message = "this song is minor; write key Gm or key Em"

        # Act & Assert
        with pytest.raises(CommandError, match=f"^{FIRST}{message}$"):
            plan_of(description)

    @pytest.mark.parametrize("marker", [("{meta: mode minor}",), ()])
    def test_a_minor_key_builds_marked_or_not(
        self, tmp_path: Path, marker: tuple[str, ...]
    ) -> None:
        """When a song line gives a minor key, plan_service should build it, marked or not.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, "key Em,F#m", *marker, *KEY_CHANGE_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        assert any("Velit esse" in text for text in printed_of(plan, 0))
        assert "Chorus  modulate to F#m" in printed_of(plan, 0)


def lyrics_without(tmp_path: Path, option: str, *body: str) -> list[str]:
    """Return the printed lyrics file of the service built with ``option`` on the first song."""
    return printed_of(plan_of(with_first_song(tmp_path, option, *body)), 1)


SPLIT_VERSE_BODY = (
    "{key: G}",
    "{x_roadmap: V1-C}",
    "{start_of_verse: Verse 1}",
    "[G]Velit esse",
    "{end_of_verse}",
    "{key: A}",
    "{start_of_verse: Verse 1}",
    "[A]Cillum dolore",
    "{end_of_verse}",
    "{start_of_chorus}",
    "[A]Fugiat nulla",
    "{end_of_chorus}",
)
"""A first song whose verse changes key half way: the same label, a {key}, other words."""


class TestPlanServiceAVerseThatChangesKeyHalfWay:
    """Tests of :func:`songsheets.commands.service.plan_service` for decision S8."""

    def test_no_key_change_prints_one_verse_on_the_chart_and_the_lyrics(
        self, tmp_path: Path
    ) -> None:
        """When a song line says no-key-change, the verse should print once, in both files.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, "key G | no-key-change", *SPLIT_VERSE_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        everything, lyrics = printed_of(plan, 0), printed_of(plan, 1)
        chords = everything[everything.index("Lorem Title One") : everything.index("Prayer Time")]
        assert chords.count("Verse 1") == 1
        assert not any("modulate" in text for text in chords)
        assert lyrics.index("Cillum dolore") == lyrics.index("Velit esse") + 1

    def test_skip_takes_both_parts_off_the_chart_and_the_lyrics(self, tmp_path: Path) -> None:
        """When a song line skips the verse, no-key-change should leave neither part anywhere.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        option = "key G | no-key-change | skip Verse 1"
        description = with_first_song(tmp_path, option, *SPLIT_VERSE_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        everything = printed_of(plan, 0) + printed_of(plan, 1)
        assert "Velit esse" not in everything and "Cillum dolore" not in everything
        assert "Fugiat nulla" in printed_of(plan, 0)

    def test_a_road_map_that_leaves_the_verse_out_drops_both_parts(self, tmp_path: Path) -> None:
        """When a song line's road map leaves the verse out, no-key-change should drop both.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        option = "key G | no-key-change | roadmap C"
        description = with_first_song(tmp_path, option, *SPLIT_VERSE_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        everything = printed_of(plan, 0) + printed_of(plan, 1)
        assert "Velit esse" not in everything and "Cillum dolore" not in everything
        assert "Fugiat nulla" in printed_of(plan, 0)

    def test_the_join_is_noted_once_on_the_chart(self, tmp_path: Path) -> None:
        """When no-key-change joins a verse, plan_service should note it once, with the song.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, "key G | no-key-change", *SPLIT_VERSE_BODY)

        # Act
        notes = plan_of(description).notes

        # Assert
        note = f"{FIRST}Verse 1 is printed as one: it changes key half way"
        assert notes.count(note) == 1

    def test_a_road_map_that_leaves_the_verse_out_says_so_once(self, tmp_path: Path) -> None:
        """When the road map leaves a joined verse out, the note should be the road map's.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        option = "key G | no-key-change | roadmap C"
        description = with_first_song(tmp_path, option, *SPLIT_VERSE_BODY)

        # Act
        notes = plan_of(description).notes

        # Assert
        assert any(note.endswith("the road map leaves out Verse 1") for note in notes)
        assert not any("dropped Verse 1" in note for note in notes)
        assert not any("printed as one" in note for note in notes)

    def test_the_second_part_alone_is_refused_in_the_words_of_a_service_line(
        self, tmp_path: Path
    ) -> None:
        """When a service line skips a part alone with no-key-change, the message should say skip.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(
            tmp_path, "key G | no-key-change | skip Verse 1#2", *SPLIT_VERSE_BODY
        )

        # Act & Assert
        with pytest.raises(CommandError, match=f"^{FIRST}no-key-change: .*write skip Verse 1$"):
            plan_of(description)

    def test_the_lyrics_join_the_verse_when_the_chart_keeps_both_keys(self, tmp_path: Path) -> None:
        """When a song line has no option, the chart should keep two parts, the lyrics one.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, "key G,A", *SPLIT_VERSE_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        chords = printed_of(plan, 0)
        assert chords[: chords.index("Prayer Time")].count("Verse 1") == 1
        assert "Verse 1  modulate to A" in chords
        lyrics = printed_of(plan, 1)
        assert lyrics.index("Cillum dolore") == lyrics.index("Velit esse") + 1


class TestPlanServiceChartOptions:
    """Tests of :func:`songsheets.commands.service.plan_service`: the chart options."""

    def test_no_key_change_prints_no_cue_and_one_column(self, tmp_path: Path) -> None:
        """When a song line says no-key-change, plan_service should print no key-change cue.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, "key G | no-key-change", *KEY_CHANGE_BODY)

        # Act
        printed = printed_of(plan_of(description), 0)

        # Assert
        assert not any("modulate" in text for text in printed)

    def test_no_key_change_moves_the_later_chords_into_the_first_key(self, tmp_path: Path) -> None:
        """When a song line says no-key-change, plan_service should chart the song in one key.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        keyed = with_first_song(tmp_path / "one", "key A | no-key-change", *KEY_CHANGE_BODY)
        plain = with_first_song(tmp_path / "two", "key A", *KEY_CHANGE_BODY[:4])

        # Act
        one = printed_of(plan_of(keyed), 0)
        both = printed_of(plan_of(plain), 0)

        # Assert
        lines = [text for text in one if text.startswith("D") and "E" in text]
        assert len(lines) == 2
        assert lines[0] == lines[1]
        assert lines[0] in both

    def test_no_key_change_keeps_the_capo_cue(self, tmp_path: Path) -> None:
        """When a song line has a capo and no-key-change, plan_service should print the capo cue.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        option = "key Em | capo 2 | no-key-change"
        description = with_first_song(tmp_path, option, *KEY_CHANGE_BODY)

        # Act
        printed = printed_of(plan_of(description), 0)

        # Assert
        assert "capo 2 (Em)" in printed
        assert not any("modulate" in text for text in printed)

    def test_no_key_change_with_a_minor_key_prints_no_cue(self, tmp_path: Path) -> None:
        """When a song line has a minor key and no-key-change, plan_service should print no cue.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, "key Em | no-key-change", *KEY_CHANGE_BODY)

        # Act
        printed = printed_of(plan_of(description), 0)

        # Assert
        assert not any("modulate" in text for text in printed)

    def test_no_key_change_on_a_song_with_one_key_stops_the_run(self, tmp_path: Path) -> None:
        """When the song source has no key change, plan_service should stop and name the song.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, "key G | no-key-change", *ROADMAP_BODY)

        # Act & Assert
        with pytest.raises(
            CommandError, match=f"^{FIRST}no-key-change: the song source has no key"
        ):
            plan_of(description)

    def test_the_lyrics_file_is_the_same_with_no_key_change(self, tmp_path: Path) -> None:
        """When a song line says no-key-change, plan_service should not change the lyrics.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Act
        with_option = lyrics_without(tmp_path / "a", "key G | no-key-change", *KEY_CHANGE_BODY)
        without = lyrics_without(tmp_path / "b", "key G", *KEY_CHANGE_BODY)

        # Assert
        assert with_option == without

    def test_repeat_chorus_prints_the_chorus_at_each_turn(self, tmp_path: Path) -> None:
        """When a song line says repeat-chorus, plan_service should print the chorus each turn.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, "key G | repeat-chorus", *ROADMAP_BODY)

        # Act
        printed = printed_of(plan_of(description), 0)

        # Assert
        assert printed.count("Chorus") == 2
        assert sum("Quis nostrud" in text for text in printed) == 1

    def test_repeat_chorus_leaves_the_lyrics_file_alone(self, tmp_path: Path) -> None:
        """When a song line says repeat-chorus, plan_service should build the same lyrics.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Act
        with_option = lyrics_without(tmp_path / "a", "key G | repeat-chorus", *ROADMAP_BODY)
        without = lyrics_without(tmp_path / "b", "key G", *ROADMAP_BODY)

        # Assert
        assert with_option == without

    def test_repeat_chorus_follows_skip_and_the_lyrics_follow_the_source(
        self, tmp_path: Path
    ) -> None:
        """When repeat-chorus has a skip, plan_service should drop the section from the chart.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        option = "key G | repeat-chorus | skip Verse 2"
        description = with_first_song(tmp_path / "a", option, *ROADMAP_BODY)
        plain = with_first_song(tmp_path / "b", "key G | skip Verse 2", *ROADMAP_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        assert not any("Ullamco laboris" in text for text in printed_of(plan, 0))
        assert printed_of(plan, 1) == printed_of(plan_of(plain), 1)
        assert any(note.startswith(f"{FIRST}dropped Verse 2") for note in plan.notes)

    def test_repeat_chorus_follows_the_roadmap_of_the_line(self, tmp_path: Path) -> None:
        """When a line has a road map and repeat-chorus, the line's road map should be followed.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        option = "key G | roadmap V1-C | repeat-chorus"
        description = with_first_song(tmp_path, option, *ROADMAP_BODY)

        # Act
        plan = plan_of(description)

        # Assert
        chords = printed_of(plan, 0)
        assert not any("Ullamco laboris" in text for text in chords)
        assert any(text.startswith("V1-C") and "V2" not in text for text in chords)
        assert [note for note in plan.notes if "Verse 2" in note] == [
            f"{FIRST}the road map leaves out Verse 2"
        ]

    def test_both_options_together_build_one_key_and_the_repeated_chorus(
        self, tmp_path: Path
    ) -> None:
        """When a line gives both options, plan_service should apply both to the chart.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        body = ("{key: G}", "{x_roadmap: V1-C-V2-C}", *KEY_CHANGE_ROADMAP_BODY[1:])
        description = with_first_song(tmp_path, "key G | no-key-change | repeat-chorus", *body)

        # Act
        printed = printed_of(plan_of(description), 0)

        # Assert
        assert not any("modulate" in text for text in printed)
        assert printed.count("Chorus") == 2

    def test_repeat_chorus_on_a_song_that_changes_key_stops_the_run(self, tmp_path: Path) -> None:
        """When the source changes key and no-key-change is not given, plan_service should stop.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        body = ("{key: G}", "{x_roadmap: V1-C-V2-C}", *KEY_CHANGE_ROADMAP_BODY[1:])
        description = with_first_song(tmp_path, "key G,A | repeat-chorus", *body)

        # Act & Assert
        with pytest.raises(
            CommandError,
            match=f"^{FIRST}repeat-chorus: the song source changes key; give no-key-change too",
        ):
            plan_of(description)


def note_order(description: Path) -> list[str]:
    """Return the first song's missing-header and dropped-section notes, in the order printed."""
    notes = [n for n in plan_of(description).notes if n.startswith(FIRST)]
    return [n.split(": ")[1].split(":")[0] for n in notes if "{composer}" in n or "dropped" in n]


class TestPlanServiceSkipErrors:
    """Tests of :func:`songsheets.commands.service.plan_service`: a skip that cannot be used."""

    @pytest.mark.parametrize(
        ("option", "body"),
        [
            pytest.param("key G | skip Nope", ROADMAP_BODY[:1] + ROADMAP_BODY[2:], id="alone"),
            pytest.param("key G | roadmap V1-C | skip Nope", ROADMAP_BODY, id="with a road map"),
            pytest.param(
                "key G | no-key-change | skip Nope", KEY_CHANGE_BODY, id="with no-key-change"
            ),
            pytest.param(
                "key G | repeat-chorus | skip Nope", ROADMAP_BODY, id="with repeat-chorus"
            ),
        ],
    )
    def test_a_skip_that_names_no_section_is_worded_as_a_service_line(
        self, tmp_path: Path, option: str, body: tuple[str, ...]
    ) -> None:
        """When a skip names no section, the message should say skip, never --skip.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, option, *body)

        # Act & Assert
        with pytest.raises(CommandError, match=f"^{FIRST}skip Nope: ") as caught:
            plan_of(description)
        assert "--" not in str(caught.value)

    def test_repeat_chorus_keeps_the_order_the_notes_have_without_it(self, tmp_path: Path) -> None:
        """When a song line has repeat-chorus and a skip, the chart's notes should keep their order.

        Without the option a chart gives its missing-header notes before the dropped sections.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        plain = with_first_song(tmp_path / "a", "key G | skip Verse 2", *ROADMAP_BODY)
        repeated = with_first_song(
            tmp_path / "b", "key G | repeat-chorus | skip Verse 2", *ROADMAP_BODY
        )

        # Act
        plain_order, repeated_order = note_order(plain), note_order(repeated)

        # Assert
        assert plain_order[:2] == ["no {composer}", "dropped Verse 2"]
        assert repeated_order == plain_order


class TestPlanServiceAFolder:
    """Tests of :func:`songsheets.commands.service.plan_service` given a folder."""

    def test_a_folder_is_said_to_be_a_folder(self, tmp_path: Path) -> None:
        """When the description is a folder, plan_service should say the command takes the file.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act & Assert
        with pytest.raises(CommandError, match="is a folder") as caught:
            plan_of(description.parent)
        assert "service description file" in str(caught.value)
        assert "Errno" not in str(caught.value)

    def test_a_path_that_does_not_exist_is_said_to_be_no_such_file(self, tmp_path: Path) -> None:
        """When the description does not exist, plan_service should say so in plain words.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Act & Assert
        with pytest.raises(CommandError, match="there is no such file") as caught:
            plan_of(tmp_path / "Lorem.txt")
        assert "service description file" in str(caught.value)
        assert "Errno" not in str(caught.value)
        assert "WinError" not in str(caught.value)


class TestPlanServiceChecksTheSkipOnce:
    """Tests of :func:`songsheets.commands.service.plan_service` checking a skip list."""

    @pytest.mark.parametrize(
        "option",
        [
            pytest.param("key G | skip Verse 2", id="no road map"),
            pytest.param("key G | roadmap V1-C | skip Verse 2", id="a road map"),
        ],
    )
    def test_a_songs_skip_is_checked_once(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, option: str
    ) -> None:
        """When the lyrics file prints a song's words, its skip should be checked once.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, option, *ROADMAP_BODY)
        seen: list[str | None] = []
        original = skipped_sections

        def counting(song: Song, skip: tuple[str, ...], option: str) -> frozenset[int]:
            seen.append(song.title)
            return original(song, skip, option)

        monkeypatch.setattr(service_module, "skipped_sections", counting)

        # Act
        plan_of(description)

        # Assert
        assert seen.count(TITLES[0]) == 1


class TestPlanServiceTheLyricsSheetJoinsAVerse:
    """Tests of :func:`songsheets.commands.service.plan_service` for the lyrics sheet's join."""

    LYRICS_NOTE = f"{FIRST}Verse 1 is printed as one on the lyrics sheet: it changes key half way"

    def test_a_chart_in_two_keys_notes_the_join_on_the_lyrics_sheet_once(
        self, tmp_path: Path
    ) -> None:
        """When the chart keeps both keys, plan_service should note the lyrics sheet's join.

        Only that note: the lyrics sheet's other notes repeat the chart's.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, "key G,A", *SPLIT_VERSE_BODY)

        # Act
        notes = plan_of(description).notes

        # Assert
        assert notes.count(self.LYRICS_NOTE) == 1
        assert not any("printed as one:" in note for note in notes)
        assert sum("lyrics sheet" in note for note in notes) == 1
        missing = [note for note in notes if note.startswith(FIRST) and "no {composer}" in note]
        assert len(missing) == 1

    def test_a_chart_that_joins_the_verse_too_gets_only_the_charts_note(
        self, tmp_path: Path
    ) -> None:
        """When no-key-change joins the verse on the chart, only the chart's note should print.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, "key G | no-key-change", *SPLIT_VERSE_BODY)

        # Act
        notes = plan_of(description).notes

        # Assert
        assert f"{FIRST}Verse 1 is printed as one: it changes key half way" in notes
        assert not any("lyrics sheet" in note for note in notes)

    @pytest.mark.parametrize("option", ["key G,A | skip Verse 1", "key G,A | roadmap C"])
    def test_a_verse_left_out_is_not_noted(self, tmp_path: Path, option: str) -> None:
        """When the verse is skipped or the road map leaves it out, no join should be noted.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_first_song(tmp_path, option, *SPLIT_VERSE_BODY)

        # Act
        notes = plan_of(description).notes

        # Assert
        assert not any("printed as one" in note for note in notes)

    def test_a_pasted_chart_does_not_join_so_the_lyrics_sheet_notes_it(
        self, tmp_path: Path
    ) -> None:
        """When the chart is pasted, plan_service should note the lyrics sheet's join.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = with_pasted_chart(tmp_path, "", *SPLIT_VERSE_BODY)

        # Act
        notes = plan_of(description).notes

        # Assert
        assert notes.count(self.LYRICS_NOTE) == 1


def two_hymnal_service(
    tmp_path: Path,
    *,
    first: str = "",
    second: str = "",
    options: tuple[str, str] = ("", ""),
    acronym: bool = True,
) -> Path:
    """Make a two-song service; ``first`` and ``second`` are lines for each song source.

    ``options`` follow each song's ``key G``. With ``acronym`` the church's defaults file, above
    the service folder, prints ``GSC`` as ``GS``.
    """
    lines = [
        "date: 2026-01-04",
        "",
        f"song {FIRST_SONG} | key G{options[0]}",
        f"song {SECOND_SONG} | key G{options[1]}",
    ]
    description = make_service(tmp_path, lines=lines)
    retitle(tmp_path, FIRST_SONG, TITLES[0], extra=first)
    retitle(tmp_path, SECOND_SONG, TITLES[1], extra=second)
    if acronym:
        (tmp_path / "service-defaults.txt").write_text("hymnal-acronym: GSC GS\n", encoding="utf-8")
    return description


TWC_AND_GSC = "TWC,GSC"
"""The ``--hymnal`` value that lists both hymnals of the Lorem services below."""


class TestTwoHymnals:
    """Tests of :func:`songsheets.commands.service.plan_service`: a service of two hymnals."""

    def test_each_song_prints_its_own_hymnals_acronym(self, tmp_path: Path) -> None:
        """When two hymnals are listed, plan_service should label each number with its acronym.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = two_hymnal_service(
            tmp_path,
            first="{meta: hymnal TWC 496}\n",
            second="{meta: hymnal GSC 517}\n",
            options=(" | capo 4", ""),
        )

        # Act
        plan = plan_of(description, hymnal=TWC_AND_GSC)

        # Assert
        chords, lyrics = printed_of(plan, 0), printed_of(plan, 1)
        assert plan.hymnal.names == "TWC, GS"
        assert f"{TITLES[0]}  (TWC 496)" in chords
        assert f"{TITLES[1]}  (GS 517)" in chords
        assert f"{TITLES[0]}  #496" in lyrics
        assert f"{TITLES[1]}  #517" in lyrics
        capo = [text for text in chords if "capo 4" in text]
        assert capo
        assert not any("TWC" in text or "GS" in text for text in capo)

    @pytest.mark.parametrize(
        ("listed", "expected"),
        [("TWC", f"{TITLES[0]}  (496)"), ("GSC", f"{TITLES[1]}  (517)")],
        ids=["no acronym line needed", "with an acronym line"],
    )
    def test_one_hymnal_prints_the_number_alone(
        self, tmp_path: Path, listed: str, expected: str
    ) -> None:
        """When one hymnal is listed, plan_service should print the number with no acronym.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = two_hymnal_service(
            tmp_path, first="{meta: hymnal TWC 496}\n", second="{meta: hymnal GSC 517}\n"
        )

        # Act
        plan = plan_of(description, hymnal=listed)

        # Assert
        assert expected in printed_of(plan, 0)
        assert not any("TWC 4" in text or "GS 5" in text for text in printed_of(plan, 0))

    def test_a_source_with_both_uses_the_first_listed_and_names_both(self, tmp_path: Path) -> None:
        """When a source has a number in both hymnals, plan_service should use the first listed.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = two_hymnal_service(
            tmp_path, first="{meta: hymnal TWC 496}\n{meta: hymnal GSC 517}\n"
        )

        # Act
        plan = plan_of(description, hymnal=TWC_AND_GSC)

        # Assert
        assert f"{TITLES[0]}  (TWC 496)" in printed_of(plan, 0)
        note = next(note for note in plan.notes if "TWC 496 is used" in note)
        assert "GS 517" in note

    @pytest.mark.parametrize("written", ["GS 517", "gsc 517"])
    def test_a_service_line_can_name_the_hymnal_by_acronym_or_code(
        self, tmp_path: Path, written: str
    ) -> None:
        """When a line says `hymnal GS 517` or `hymnal gsc 517`, plan_service should take it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = two_hymnal_service(tmp_path, options=(f" | hymnal {written}", ""))

        # Act
        plan = plan_of(description, hymnal=TWC_AND_GSC)

        # Assert
        assert f"{TITLES[0]}  (GS 517)" in printed_of(plan, 0)

    def test_a_bare_number_is_taken_for_the_hymnal_whose_source_line_has_it(
        self, tmp_path: Path
    ) -> None:
        """When a bare number is in the source for one hymnal, plan_service should take that one.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = two_hymnal_service(
            tmp_path, first="{meta: hymnal GSC 517}\n", options=(" | hymnal 517", "")
        )

        # Act
        plan = plan_of(description, hymnal=TWC_AND_GSC)

        # Assert
        assert f"{TITLES[0]}  (GS 517)" in printed_of(plan, 0)

    def test_a_bare_number_found_for_neither_hymnal_is_refused(self, tmp_path: Path) -> None:
        """When a bare number fits neither hymnal, plan_service should say how to write it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = two_hymnal_service(tmp_path, options=(" | hymnal 517", ""))

        # Act & Assert
        with pytest.raises(CommandError, match=r"song 1, .*write hymnal TWC 517"):
            plan_of(description, hymnal=TWC_AND_GSC)

    def test_a_hymnal_that_is_not_listed_is_refused(self, tmp_path: Path) -> None:
        """When a line names a hymnal the service does not list, plan_service should refuse.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = two_hymnal_service(tmp_path, options=(" | hymnal XYZ 5", ""))

        # Act & Assert
        with pytest.raises(CommandError, match=r'list it too: --hymnal "TWC, GS, XYZ"'):
            plan_of(description, hymnal=TWC_AND_GSC)

    def test_a_hymnal_not_listed_by_the_description_names_its_line(self, tmp_path: Path) -> None:
        """When the description's hymnal line omits a named hymnal, plan_service should say so.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = two_hymnal_service(tmp_path, options=(" | hymnal XYZ 5", ""))
        edit_description(description, "date: 2026-01-04", "date: 2026-01-04\nhymnal: TWC, GSC")

        # Act & Assert
        with pytest.raises(CommandError, match=r"list it too, with the line hymnal: TWC, GS, XYZ"):
            plan_of(description)

    def test_a_bare_number_in_both_hymnals_is_refused_naming_both_ways(
        self, tmp_path: Path
    ) -> None:
        """When a bare number is in the source for both hymnals, plan_service should refuse.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = two_hymnal_service(
            tmp_path,
            first="{meta: hymnal TWC 5}\n{meta: hymnal GSC 5}\n",
            options=(" | hymnal 5", ""),
        )

        # Act & Assert
        with pytest.raises(CommandError, match=r"write hymnal TWC 5 or hymnal GS 5"):
            plan_of(description, hymnal=TWC_AND_GSC)

    def test_with_no_hymnal_chosen_the_note_names_the_book(self, tmp_path: Path) -> None:
        """When no hymnal is chosen, plan_service should say `hymnal GS 517` is not printed.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = two_hymnal_service(tmp_path, options=(" | hymnal GS 517", ""))

        # Act
        plan = plan_of(description)

        # Assert
        assert any("hymnal GS 517 is not printed" in note for note in plan.notes)

    def test_a_title_in_only_the_second_index_gives_its_number_and_no_guess(
        self, tmp_path: Path
    ) -> None:
        """When only the second index has the title, plan_service should use it and not guess.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = two_hymnal_service(tmp_path)
        retitle(tmp_path, FIRST_SONG, "Lorem Ipsum Dolor Sit Amet")
        write_index(tmp_path, "TWC", "2\tLorem ipsum dolor sit amet consectetur\tAMET\n")
        write_index(tmp_path, "GSC", "517\tLorem ipsum dolor sit amet\tAMET\n")

        # Act
        plan = plan_of(description, hymnal=TWC_AND_GSC)

        # Assert
        assert "Lorem Ipsum Dolor Sit Amet  (GS 517)" in printed_of(plan, 0)
        assert not any("might be hymn" in note for note in plan.notes)

    def test_a_title_in_neither_index_still_gets_the_guess(self, tmp_path: Path) -> None:
        """When no index has the title, plan_service should still print the guess as a note.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = two_hymnal_service(tmp_path)
        retitle(tmp_path, FIRST_SONG, "Lorem Ipsum Dolor Sit Amet")
        write_index(tmp_path, "TWC", "2\tLorem ipsum dolor sit amet consectetur\tAMET\n")
        write_index(tmp_path, "GSC", "517\tConsectetur adipiscing\tELIT\n")

        # Act
        plan = plan_of(description, hymnal=TWC_AND_GSC)

        # Assert
        assert any("might be hymn 2" in note for note in plan.notes)
        assert not any(
            text.startswith("Lorem Ipsum Dolor Sit Amet  (") for text in printed_of(plan, 0)
        )

    def test_a_number_in_an_unlisted_hymnal_only_gets_a_note_and_the_words(
        self, tmp_path: Path
    ) -> None:
        """When a number is only in an unlisted hymnal, plan_service should print its words.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = two_hymnal_service(tmp_path, first="{meta: hymnal ABC 9}\n")

        # Act
        plan = plan_of(description, hymnal=TWC_AND_GSC)

        # Assert
        assert any("ABC 9" in note and "not listed" in note for note in plan.notes)
        assert "Lorem ipsum dolor" in printed_of(plan, 1)

    def test_one_number_from_two_books_is_noted_and_from_one_book_is_not(
        self, tmp_path: Path
    ) -> None:
        """When two songs have one number, plan_service should note it only for two books.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        two = two_hymnal_service(
            tmp_path / "two", first="{meta: hymnal TWC 5}\n", second="{meta: hymnal GSC 5}\n"
        )
        one = two_hymnal_service(
            tmp_path / "one", first="{meta: hymnal TWC 5}\n", second="{meta: hymnal TWC 5}\n"
        )

        # Act
        noted = plan_of(two, hymnal=TWC_AND_GSC).notes
        quiet = plan_of(one, hymnal=TWC_AND_GSC).notes

        # Assert
        assert any("songs 1 and 2 are both number 5" in note and "TWC" in note for note in noted)
        assert not any("both number" in note for note in quiet)

    def test_a_pasted_chart_is_not_given_the_acronym_and_number(self, tmp_path: Path) -> None:
        """When a chart: song is in a two-hymnal service, plan_service should not label its chart.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path, lines=chart_song_lines("| hymnal GS 517"))
        write_chart(description, lorem_chart())
        (tmp_path / "service-defaults.txt").write_text("hymnal-acronym: GSC GS\n", encoding="utf-8")

        # Act
        plan = plan_of(description, hymnal=TWC_AND_GSC)

        # Assert
        assert not any("(GS 517)" in text for text in printed_of(plan, 0))
        assert any("pasted chart is not given the hymnal number" in n for n in plan.notes)

    def test_a_faulty_defaults_file_stops_a_run_whose_description_lists_hymnals(
        self, tmp_path: Path
    ) -> None:
        """When the defaults file is faulty, plan_service should stop: there is one read of it.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = two_hymnal_service(tmp_path, acronym=False)
        edit_description(description, "\n\n", "\nhymnal: TWC\n\n")
        (tmp_path / "service-defaults.txt").write_text("not a setting\n", encoding="utf-8")

        # Act & Assert
        with pytest.raises(CommandError, match=r"service-defaults\.txt, line 1: not a setting"):
            plan_of(description)

    def test_a_song_with_no_number_has_a_plain_title(self, tmp_path: Path) -> None:
        """When two hymnals are listed, a song with no number should have a plain title.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = two_hymnal_service(tmp_path, first="{meta: hymnal TWC 496}\n")

        # Act
        plan = plan_of(description, hymnal=TWC_AND_GSC)

        # Assert
        chords = printed_of(plan, 0)
        assert any(text.startswith(TITLES[1]) for text in chords)
        assert not any(text.startswith(f"{TITLES[1]}  (") for text in chords)

    def test_every_number_from_the_first_hymnal_still_carries_its_acronym(
        self, tmp_path: Path
    ) -> None:
        """When all numbers are from TWC but two are listed, plan_service should keep `(TWC n)`.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = two_hymnal_service(
            tmp_path, first="{meta: hymnal TWC 496}\n", second="{meta: hymnal TWC 12}\n"
        )

        # Act
        plan = plan_of(description, hymnal=TWC_AND_GSC)

        # Assert
        chords = printed_of(plan, 0)
        assert f"{TITLES[0]}  (TWC 496)" in chords
        assert f"{TITLES[1]}  (TWC 12)" in chords

    def test_a_source_number_in_the_second_hymnal_beats_an_index_match_in_the_first(
        self, tmp_path: Path
    ) -> None:
        """When the source has a GSC number and the TWC index matches, the source should win.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = two_hymnal_service(tmp_path)
        retitle(
            tmp_path, FIRST_SONG, "Lorem Ipsum Dolor Sit Amet", extra="{meta: hymnal GSC 517}\n"
        )
        write_index(tmp_path, "TWC", "7\tLorem ipsum dolor sit amet\tAMET\n")

        # Act
        plan = plan_of(description, hymnal=TWC_AND_GSC)

        # Assert
        assert "Lorem Ipsum Dolor Sit Amet  (GS 517)" in printed_of(plan, 0)


V_AND_C = ROADMAP_BODY
"""A first song with Verse 1, Verse 2 and a chorus, whose words appear nowhere else."""


def words_service(tmp_path: Path, option: str, body: Sequence[str] = V_AND_C) -> Path:
    """Make the Lorem service with ``option`` after ``key G`` on the first song, and its body."""
    return with_first_song(tmp_path, f"key G | {option}", *body)


class TestWordsOption:
    """Tests of :func:`songsheets.commands.service.plan_service`: the ``words`` option."""

    def test_the_words_print_under_the_number_and_the_chart_keeps_every_section(
        self, tmp_path: Path
    ) -> None:
        """When a hymn has `words V2-C`, plan_service should print those words under its number.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = words_service(tmp_path, "capo 2 | hymnal TWC 238 | words V2-C")

        # Act
        plan = plan_of(description, hymnal="TWC")

        # Assert
        lyrics, chords = printed_of(plan, 1), printed_of(plan, 0)
        assert f"{TITLES[0]}  #238" in lyrics
        assert any("Ullamco laboris" in text for text in lyrics)
        assert any("Duis aute irure" in text for text in lyrics)
        assert not any("Quis nostrud" in text for text in lyrics)
        assert all(
            any(words in text for text in chords)
            for words in ("Quis nostrud", "Ullamco laboris", "Duis aute irure")
        )
        assert any("capo 2" in text for text in chords)
        assert f"{TITLES[0]}  (238)" in chords

    def test_the_words_print_for_a_song_with_no_number(self, tmp_path: Path) -> None:
        """When a song with no number has `words V2-C`, plan_service should print only those.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = words_service(tmp_path, "words V2-C")

        # Act
        plan = plan_of(description)

        # Assert
        lyrics, chords = printed_of(plan, 1), printed_of(plan, 0)
        assert any("Ullamco laboris" in text for text in lyrics)
        assert not any("Quis nostrud" in text for text in lyrics)
        assert any("Quis nostrud" in text for text in chords)

    def test_a_pasted_chart_is_unchanged_by_words(self, tmp_path: Path) -> None:
        """When a `chart:` song has words, plan_service should leave its chart as it was.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        plain = with_pasted_chart(tmp_path / "plain", "", *V_AND_C)
        chosen = with_pasted_chart(tmp_path / "chosen", "| words V2-C", *V_AND_C)

        # Act
        before, after = plan_of(plain), plan_of(chosen)

        # Assert
        assert printed_of(after, 0) == printed_of(before, 0)
        assert not any("Quis nostrud" in text for text in printed_of(after, 1))
        assert any("Ullamco laboris" in text for text in printed_of(after, 1))

    def test_the_road_map_orders_the_chart_and_not_the_words(self, tmp_path: Path) -> None:
        """When a line has `roadmap V1-C` and `words V2-C`, each should keep to its own sections.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = words_service(tmp_path, "roadmap V1-C | words V2-C")

        # Act
        plan = plan_of(description)

        # Assert
        chords, lyrics = printed_of(plan, 0), printed_of(plan, 1)
        assert any("Quis nostrud" in text for text in chords)
        assert not any("Ullamco laboris" in text for text in chords)
        assert any("Ullamco laboris" in text for text in lyrics)
        assert not any("Quis nostrud" in text for text in lyrics)

    def test_skip_applies_to_the_chart_and_the_words(self, tmp_path: Path) -> None:
        """When a line has `skip Verse 1` and `words V2-C`, neither file should print Verse 1.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = words_service(tmp_path, "skip Verse 1 | words V2-C")

        # Act
        plan = plan_of(description)

        # Assert
        everything = printed_of(plan, 0) + printed_of(plan, 1)
        assert not any("Quis nostrud" in text for text in everything)
        assert any("Ullamco laboris" in text for text in printed_of(plan, 1))

    @pytest.mark.parametrize("option", ["words V5", "skip Verse 2 | words V2"])
    def test_a_token_that_names_no_section_or_a_skipped_one_is_refused(
        self, tmp_path: Path, option: str
    ) -> None:
        """When `words` names no section or a skipped one, plan_service should refuse.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = words_service(tmp_path, option)

        # Act & Assert
        with pytest.raises(CommandError, match=r"song 1, .*words V"):
            plan_of(description)

    def test_words_on_a_chart_song_with_no_source_needs_a_source(self, tmp_path: Path) -> None:
        """When a `chart:` song with `words` has no source, plan_service should ask for one.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = make_service(tmp_path, lines=chart_song_lines("| words V1"))
        write_chart(description, lorem_chart())
        remove_source(description)

        # Act & Assert
        with pytest.raises(CommandError, match="needs a song source"):
            plan_of(description)

    def test_a_chorus_named_twice_prints_its_label_once(self, tmp_path: Path) -> None:
        """When `words C-V2-C` names the chorus twice, plan_service should print `(Chorus)` once.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        description = words_service(tmp_path, "words C-V2-C")

        # Act
        lyrics = printed_of(plan_of(description), 1)

        # Assert
        assert sum("(Chorus)" in text for text in lyrics) == 1

    @pytest.mark.parametrize(
        ("option", "body"),
        [
            ("repeat-chorus", V_AND_C),
            ("no-key-change", KEY_CHANGE_ROADMAP_BODY),
        ],
    )
    def test_a_chart_option_changes_the_chart_as_it_does_without_words(
        self, tmp_path: Path, option: str, body: Sequence[str]
    ) -> None:
        """When `words` joins `repeat-chorus` or `no-key-change`, the chart should be as before.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        plain = words_service(tmp_path / "plain", option, body)
        chosen = words_service(tmp_path / "chosen", f"{option} | words V2-C", body)

        # Act
        before, after = plan_of(plain), plan_of(chosen)

        # Assert
        assert printed_of(after, 0) == printed_of(before, 0)
        lyrics = printed_of(after, 1)
        assert any("Ullamco laboris" in text for text in lyrics)
        assert any("Duis aute irure" in text for text in lyrics)
        assert not any("Quis nostrud" in text for text in lyrics)
