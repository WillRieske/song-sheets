"""Tests for reading a service folder and building its files in memory.

Every test builds a chart or a combined file, so the module sets the Lorem CCLI license
(``lorem_license``). An autouse fixture hides any ``service-defaults.txt`` that lies outside
the test's own temp folder, so a real file on the machine cannot change a result.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from songsheets.commands import CommandError
from songsheets.commands.service import Plan, plan_service
from songsheets.compose import keyed_chart
from songsheets.docx_io import Document, Line, Run, from_bytes, to_bytes
from songsheets.service import hymnal as hymnal_module
from songsheets.service.hymnal_index import index_path
from songsheets.service.resolve import combined_file_names
from songsheets.service.shortcuts import shortcut_name
from tests.compose_helpers import license_words_in, song_of, texts
from tests.service_folder import (
    BODIES,
    DESCRIPTION_NAME,
    FIRST_SONG,
    SECOND_SONG,
    TITLES,
    make_service,
)

pytestmark = pytest.mark.usefixtures("lorem_license")

NAMES = combined_file_names(date(2026, 1, 4))
SHORTCUTS = [shortcut_name(1, FIRST_SONG), shortcut_name(2, SECOND_SONG)]


@pytest.fixture(autouse=True)
def defaults_only_inside_the_temp_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Ignore a ``service-defaults.txt`` found outside ``tmp_path``; keep the ones inside it."""
    real = hymnal_module.find_defaults
    inside = tmp_path.resolve()

    def find(folder: Path) -> Path | None:
        found = real(folder)
        return found if found is not None and inside in found.resolve().parents else None

    monkeypatch.setattr(hymnal_module, "find_defaults", find)


def songs_of(description: Path) -> Path:
    """Return the Songs folder ``make_service`` made beside ``description``'s services folder."""
    return description.parents[2] / "Songs"


def plan_of(description: Path, *, hymnal: str | None = None, no_hymnal: bool = False) -> Plan:
    """Plan ``description`` against the Songs folder ``make_service`` made."""
    return plan_service(description, songs_of(description), hymnal=hymnal, no_hymnal=no_hymnal)


def planned_names(description: Path) -> list[str]:
    """Return the names of the files a run would write for ``description``."""
    return [planned.target.name for planned in plan_of(description).files]


def edit_description(description: Path, old: str, new: str) -> None:
    """Replace the first ``old`` in the description with ``new``."""
    text = description.read_text(encoding="utf-8").replace(old, new, 1)
    description.write_text(text, encoding="utf-8")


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
        assert plan.hymnal.code is None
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
        assert plan.hymnal.code == "TWC"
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
        assert chosen.hymnal.code == "TWC"
        assert "service-defaults.txt" in chosen.hymnal.source
        assert turned_off.hymnal.code is None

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
        assert plan.hymnal.code == "TWC"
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
