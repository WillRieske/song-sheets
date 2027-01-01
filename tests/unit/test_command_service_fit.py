"""Tests for column fitting in `sheets service`: the plan, the printed reports and `--no-fit`.

Every test builds a combined file, so the module sets the Lorem CCLI license
(``lorem_license``). The renderer is ``SimMeasure``; no word processor is started.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from songsheets import render
from songsheets.cli import main
from songsheets.commands import service as service_module
from songsheets.commands.service import Plan, fitted_document, plan_service, run_service
from songsheets.compose import Outline
from songsheets.compose.combined import (
    chords_outline,
    combined_chords,
    combined_lyrics,
    lyrics_outline,
)
from songsheets.docx_io import to_bytes
from songsheets.fit import FitError, Fitted, Measure, rendering
from songsheets.profile import CCLI_LICENSE_ENV, SONGS_ENV
from songsheets.render import Engine
from tests.compose_helpers import LICENSE
from tests.fit_helpers import SimMeasure, date_block, outline_of
from tests.service_defaults import defaults_only_inside_the_temp_folder  # noqa: F401
from tests.service_folder import edit_description, make_service

pytestmark = pytest.mark.usefixtures("lorem_license", "defaults_only_inside_the_temp_folder")

CHORDS = "1-4-26 chords.docx"
LYRICS = "1-4-26 lyrics.docx"


def plan_of(tmp_path: Path, measure: SimMeasure | None = None, fit_note: str | None = None) -> Plan:
    """Make a Lorem service under ``tmp_path`` and plan it with ``measure``."""
    description = make_service(tmp_path)
    return plan_service(description, tmp_path / "Songs", measure=measure, fit_note=fit_note)


def run_of(tmp_path: Path, measure: SimMeasure | None) -> list[str]:
    """Run the service with ``measure``; return what the command warned, in order."""
    description = make_service(tmp_path)
    warned: list[str] = []
    code = run_service(
        description,
        tmp_path / "Songs",
        overwrite=False,
        discard_edits=False,
        echo=lambda text: None,
        warn=warned.append,
        count_pages=lambda docx: None,
        measure=measure,
    )
    assert code == 0
    return warned


class TestPlanService:
    """Tests of plan_service with and without a measure."""

    def test_with_no_measure_the_files_keep_the_bytes_of_the_combined_builders(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When plan_service gets no measure, it should write what combined_chords and lyrics build.

        The parts the command built are taken from its calls of the public outline builders (a
        spy that calls the real ones), so no private helper is used.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        seen: dict[str, tuple[Any, Any]] = {}

        def spy(key: str, real: Callable[..., Any]) -> Callable[..., Any]:
            def wrapper(day: Any, parts: Any, *rest: Any, **named: Any) -> Any:
                seen[key] = (day, parts)
                return real(day, parts, *rest, **named)

            return wrapper

        monkeypatch.setattr(service_module, "chords_outline", spy("chords", chords_outline))
        monkeypatch.setattr(service_module, "lyrics_outline", spy("lyrics", lyrics_outline))

        # Act
        plan = plan_of(tmp_path)

        # Assert
        chords, lyrics = plan.files[:2]
        assert chords.data == to_bytes(combined_chords(*seen["chords"]).document)
        assert lyrics.data == to_bytes(combined_lyrics(*seen["lyrics"]).document)
        for planned in (chords, lyrics):
            assert planned.renders is None
            assert planned.fit_notes == ()

    def test_a_chords_file_with_room_keeps_its_bytes_in_one_render(self, tmp_path: Path) -> None:
        """When the chords file fits as it is, plan_service should keep its bytes.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        plain = plan_of(tmp_path / "a")

        # Act
        fitted = plan_of(tmp_path / "b", SimMeasure(rows=200))

        # Assert
        assert fitted.files[0].data == plain.files[0].data
        assert fitted.files[0].renders == 1
        assert fitted.files[0].fit_notes == ()
        assert fitted.notes == plain.notes

    def test_the_lyrics_file_gains_blank_lines_when_it_has_candidates(self, tmp_path: Path) -> None:
        """When the lyrics file has readings and hymns to space out, plan_service should do so.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        plain = plan_of(tmp_path / "a")

        # Act
        fitted = plan_of(tmp_path / "b", SimMeasure(rows=200))

        # Assert
        lyrics = fitted.files[1]
        assert lyrics.target.name == LYRICS
        assert lyrics.data != plain.files[1].data
        # The first drawing, the planner's one drawing, and the spread's one.
        assert lyrics.renders == 3
        assert lyrics.fit_notes[-2] == "compacted the columns: 2 pages to 1"
        assert lyrics.fit_notes[-1].startswith("added ")
        assert lyrics.fit_notes[-1].endswith("to spread the page")

    def test_a_song_too_long_for_its_column_changes_the_chords_file(self, tmp_path: Path) -> None:
        """When a chart is longer than a column, plan_service should fit it and say how.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        plain = plan_of(tmp_path / "a")

        # Act
        fitted = plan_of(tmp_path / "b", SimMeasure(rows=6))

        # Assert
        chords = fitted.files[0]
        assert chords.data != plain.files[0].data
        assert chords.renders is not None
        assert chords.fit_notes

    def test_a_failed_render_leaves_the_file_unfitted_with_a_note(self, tmp_path: Path) -> None:
        """When the first render fails, plan_service should keep the unfitted file and say so.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        plain = plan_of(tmp_path / "a")

        # Act
        fitted = plan_of(tmp_path / "b", SimMeasure(rows=200, fail_at=1))

        # Assert
        chords = fitted.files[0]
        assert chords.data == plain.files[0].data
        assert chords.fit_notes == ("column fitting was not done: simulated failure",)
        assert chords.renders is None

    def test_the_program_note_comes_first_in_a_fitted_files_notes(self, tmp_path: Path) -> None:
        """When fitting used another program, plan_service should put its note first.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        note = "fitted with LibreOffice, because OnlyOffice was not found"

        # Act
        fitted = plan_of(tmp_path, SimMeasure(rows=200), note)

        # Assert
        assert fitted.files[0].fit_notes == (note,)
        assert fitted.files[1].fit_notes[0] == note

    def test_a_layout_note_joins_the_plans_notes_with_the_files_name(self, tmp_path: Path) -> None:
        """When fitting asks for a look at the layout, plan_service should add the note.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        measure = SimMeasure(rows=3)

        # Act
        fitted = plan_of(tmp_path, measure)

        # Assert
        named = [note for note in fitted.notes if note.startswith(f"{CHORDS}: ")]
        assert named
        assert all(note.endswith("check the layout") for note in named)
        assert not any(note.endswith("check the layout") for note in fitted.files[0].fit_notes)

    def test_a_lyrics_layout_note_joins_the_plans_notes_with_the_lyrics_name(
        self, tmp_path: Path
    ) -> None:
        """When the lyrics file asks for a look at the layout, plan_service should name that file.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Act
        fitted = plan_of(tmp_path, SimMeasure(rows=2))

        # Assert
        named = [note for note in fitted.notes if note.startswith(f"{LYRICS}: ")]
        assert named
        assert all(note.endswith("check the layout") for note in named)
        assert any("runs on into the next column" in note for note in named)

    @pytest.mark.parametrize(("name", "call"), [(CHORDS, 1), (LYRICS, 2)])
    def test_an_error_other_than_a_fit_error_leaves_the_file_unfitted(
        self, tmp_path: Path, name: str, call: int
    ) -> None:
        """When fitting raises any error, plan_service should keep the unfitted bytes and say so.

        The chords file takes the first render when it has room; the lyrics file's come after.

        Function under test: :func:`songsheets.commands.service.plan_service`
        """
        # Arrange
        plain = plan_of(tmp_path / "a")
        index = 0 if name == CHORDS else 1

        class Breaks(SimMeasure):
            def __call__(self, document: Any) -> Any:
                if self.calls + 1 == call:
                    self.calls += 1
                    raise ValueError("lorem")
                return super().__call__(document)

        # Act
        fitted = plan_of(tmp_path / "b", Breaks(rows=200))

        # Assert
        assert fitted.files[index].target.name == name
        assert fitted.files[index].data == plain.files[index].data
        assert fitted.files[index].fit_notes == (
            "column fitting was not done: unexpected ValueError: lorem",
        )
        assert fitted.files[index].renders is None


class TestFittedDocument:
    """Tests of fitted_document, the guard around fitting one file."""

    def test_a_keyboard_interrupt_is_not_caught(self) -> None:
        """When fitting is interrupted, fitted_document should let the interrupt through.

        Function under test: :func:`songsheets.commands.service.fitted_document`
        """
        # Arrange
        outline = outline_of([date_block()])

        def interrupted(outline: Outline, measure: Measure) -> Fitted:
            raise KeyboardInterrupt

        # Act / Assert
        with pytest.raises(KeyboardInterrupt):
            fitted_document(outline, interrupted, SimMeasure(rows=10), None)

    def test_a_fit_error_keeps_its_plain_note(self) -> None:
        """When fitting raises a FitError, fitted_document should note it without a type name.

        Function under test: :func:`songsheets.commands.service.fitted_document`
        """
        # Arrange
        outline = outline_of([date_block()])

        def failing(outline: Outline, measure: Measure) -> Fitted:
            raise FitError("lorem")

        # Act
        document, notes, renders = fitted_document(outline, failing, SimMeasure(rows=10), None)

        # Assert
        assert document == outline.document()
        assert notes == ("column fitting was not done: lorem",)
        assert renders is None


class TestRunService:
    """Tests of what run_service prints about column fitting."""

    def test_a_file_with_nothing_to_change_gets_one_line(self, tmp_path: Path) -> None:
        """When fitting changes nothing, run_service should say so on one line.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Act
        warned = run_of(tmp_path, SimMeasure(rows=200))

        # Assert
        assert f"column fitting, {CHORDS} (1 render): nothing to change" in warned

    def test_the_notes_are_printed_indented_under_the_heading(self, tmp_path: Path) -> None:
        """When fitting changes a file, run_service should list its notes under a heading.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Act
        warned = run_of(tmp_path, SimMeasure(rows=200))

        # Assert
        at = next(
            i for i, line in enumerate(warned) if line.startswith(f"column fitting, {LYRICS}")
        )
        assert warned[at] == f"column fitting, {LYRICS} (3 renders):"
        assert warned[at + 1].startswith("  ")
        assert warned[at + 3].startswith("  added ")

    def test_a_layout_note_is_printed_under_check_the_layout(self, tmp_path: Path) -> None:
        """When fitting asks for a look, run_service should list it with the file's name.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Act
        warned = run_of(tmp_path, SimMeasure(rows=3))

        # Assert
        at = warned.index("check the layout:")
        assert any(line.startswith(f"  {CHORDS}: ") for line in warned[at:])
        assert not any("check the layout" in line for line in warned[:at])

    def test_a_lyrics_layout_note_is_printed_under_check_the_layout(self, tmp_path: Path) -> None:
        """When fitting the lyrics file asks for a look, run_service should list it by name.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Act
        warned = run_of(tmp_path, SimMeasure(rows=2))

        # Assert
        at = warned.index("check the layout:")
        assert any(line.startswith(f"  {LYRICS}: ") for line in warned[at:])
        assert not any(LYRICS in line and "check the layout" in line for line in warned[:at])

    def test_a_date_line_too_wide_is_printed_under_check_the_layout(self, tmp_path: Path) -> None:
        """When the church's name cannot fit the date line, run_service should list it there.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        name = ("Lorem Ipsum " * 40).strip()
        edit_description(description, "date:", f"church: {name}\ndate:")
        warned: list[str] = []

        # Act
        run_service(
            description,
            tmp_path / "Songs",
            overwrite=False,
            discard_edits=False,
            echo=lambda text: None,
            warn=warned.append,
            count_pages=lambda docx: None,
            measure=None,
        )

        # Assert
        at = warned.index("check the layout:")
        wide = "the date line is wider than the column and is not cut"
        assert f"  {CHORDS}: {wide}" in warned[at:]
        assert not any("the date line" in line for line in warned[:at])

    def test_an_unfitted_file_is_reported_by_name(self, tmp_path: Path) -> None:
        """When a render fails, run_service should print the file's heading and the note.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Act
        warned = run_of(tmp_path, SimMeasure(rows=200, fail_at=1))

        # Assert
        at = warned.index(f"column fitting, {CHORDS}:")
        assert warned[at + 1] == "  column fitting was not done: simulated failure"

    def test_with_no_measure_nothing_about_fitting_is_printed(self, tmp_path: Path) -> None:
        """When no measure is given, run_service should print no column fitting line.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Act
        warned = run_of(tmp_path, None)

        # Assert
        assert not any("column fitting" in line for line in warned)


class TestCommandLine:
    """Tests of the service command's --no-fit flag and its choice of program."""

    def test_no_fit_draws_nothing(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When --no-fit is given, main should never look for a program or draw a page.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        description = make_service(tmp_path)
        monkeypatch.setenv(SONGS_ENV, str(tmp_path / "Songs"))
        monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)
        monkeypatch.setattr(service_module, "page_counts", lambda docx: None)

        def refuse(*args: object) -> None:
            raise AssertionError("fitting was started")

        monkeypatch.setattr(service_module, "pick_engine", refuse)
        monkeypatch.setattr(service_module, "measuring", refuse)

        # Act
        code = main(["service", str(description), "--no-fit"])

        # Assert
        assert code == 0
        assert "column fitting" not in capsys.readouterr().err
        assert (description.parent / CHORDS).is_file()

    def test_no_program_found_still_writes_the_files_with_one_warning(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        real_chosen_measure: object,
    ) -> None:
        """When no program is found, main should write the files and warn once.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        description = make_service(tmp_path)
        monkeypatch.setenv(SONGS_ENV, str(tmp_path / "Songs"))
        monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)
        monkeypatch.setattr(service_module, "page_counts", lambda docx: None)

        def missing() -> None:
            raise FitError("neither OnlyOffice nor LibreOffice was found")

        monkeypatch.setattr(service_module, "pick_engine", missing)

        # Act
        code = main(["service", str(description)])

        # Assert
        assert code == 0
        err = capsys.readouterr().err
        assert err.count("column fitting") == 1
        assert "column fitting was not done: neither OnlyOffice nor LibreOffice was found" in err
        assert (description.parent / CHORDS).is_file()
        assert (description.parent / LYRICS).is_file()

    def test_any_error_choosing_the_program_still_writes_the_files(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        real_chosen_measure: object,
    ) -> None:
        """When choosing the program raises any error, main should write the files and warn once.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        description = make_service(tmp_path)
        monkeypatch.setenv(SONGS_ENV, str(tmp_path / "Songs"))
        monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)
        monkeypatch.setattr(service_module, "page_counts", lambda docx: None)

        def broken() -> None:
            raise OSError("lorem")

        monkeypatch.setattr(service_module, "pick_engine", broken)

        # Act
        code = main(["service", str(description)])

        # Assert
        assert code == 0
        err = capsys.readouterr().err
        assert err.count("column fitting") == 1
        assert "column fitting was not done: unexpected OSError: lorem" in err
        assert (description.parent / CHORDS).is_file()
        assert (description.parent / LYRICS).is_file()


class TestChosenMeasure:
    """Tests of chosen_measure, the choice of program the commands make."""

    def test_a_program_found_gives_its_measure_and_note_inside_the_block(
        self, monkeypatch: pytest.MonkeyPatch, real_chosen_measure: Callable[..., Any]
    ) -> None:
        """When a program is found, chosen_measure should yield its measure while measuring is open.

        Function under test: :func:`songsheets.commands.service.chosen_measure`
        """
        # Arrange
        events: list[str] = []
        stand_in = SimMeasure(rows=20)

        @contextmanager
        def measuring(engine: Engine) -> Iterator[SimMeasure]:
            events.append(f"open {engine.value}")
            yield stand_in
            events.append("close")

        monkeypatch.setattr(service_module, "pick_engine", lambda: (Engine.LIBREOFFICE, "note"))
        monkeypatch.setattr(service_module, "measuring", measuring)

        # Act
        with real_chosen_measure(lambda text: None) as (measure, note):
            events.append("inside")

        # Assert
        assert measure is stand_in
        assert note == "note"
        assert events == ["open LibreOffice", "inside", "close"]

    def test_no_program_found_yields_no_measure_and_warns_once(
        self, monkeypatch: pytest.MonkeyPatch, real_chosen_measure: Callable[..., Any]
    ) -> None:
        """When no program is found, chosen_measure should yield no measure and warn.

        Function under test: :func:`songsheets.commands.service.chosen_measure`
        """
        # Arrange
        warned: list[str] = []

        def missing() -> None:
            raise FitError("neither OnlyOffice nor LibreOffice was found")

        monkeypatch.setattr(service_module, "pick_engine", missing)

        # Act
        with real_chosen_measure(warned.append) as (measure, note):
            pass

        # Assert
        assert (measure, note) == (None, None)
        assert warned == [
            "column fitting was not done: neither OnlyOffice nor LibreOffice was found"
        ]

    def test_any_error_choosing_the_program_yields_no_measure_and_warns_once(
        self, monkeypatch: pytest.MonkeyPatch, real_chosen_measure: Callable[..., Any]
    ) -> None:
        """When choosing the program raises any error, chosen_measure should warn and yield none.

        Function under test: :func:`songsheets.commands.service.chosen_measure`
        """
        # Arrange
        warned: list[str] = []

        def broken() -> None:
            raise OSError("lorem")

        monkeypatch.setattr(service_module, "pick_engine", broken)

        # Act
        with real_chosen_measure(warned.append) as (measure, note):
            pass

        # Assert
        assert (measure, note) == (None, None)
        assert warned == ["column fitting was not done: unexpected OSError: lorem"]

    def test_an_error_opening_the_profile_yields_no_measure_and_warns_once(
        self, monkeypatch: pytest.MonkeyPatch, real_chosen_measure: Callable[..., Any]
    ) -> None:
        """When opening the program's profile raises, chosen_measure should warn and yield none.

        Function under test: :func:`songsheets.commands.service.chosen_measure`
        """
        # Arrange
        warned: list[str] = []

        @contextmanager
        def measuring(engine: Engine) -> Iterator[SimMeasure]:
            raise RuntimeError("lorem")
            yield SimMeasure(rows=1)

        monkeypatch.setattr(service_module, "pick_engine", lambda: (Engine.LIBREOFFICE, "note"))
        monkeypatch.setattr(service_module, "measuring", measuring)

        # Act
        with real_chosen_measure(warned.append) as (measure, note):
            pass

        # Assert
        assert (measure, note) == (None, None)
        assert warned == ["column fitting was not done: unexpected RuntimeError: lorem"]

    def test_an_error_in_the_block_still_closes_the_profile_and_is_not_swallowed(
        self, monkeypatch: pytest.MonkeyPatch, real_chosen_measure: Callable[..., Any]
    ) -> None:
        """When the block raises, chosen_measure should close the profile and let the error out.

        Function under test: :func:`songsheets.commands.service.chosen_measure`
        """
        # Arrange
        events: list[str] = []
        warned: list[str] = []

        @contextmanager
        def measuring(engine: Engine) -> Iterator[SimMeasure]:
            events.append("open")
            try:
                yield SimMeasure(rows=1)
            finally:
                events.append("close")

        monkeypatch.setattr(service_module, "pick_engine", lambda: (Engine.LIBREOFFICE, None))
        monkeypatch.setattr(service_module, "measuring", measuring)

        # Act
        with pytest.raises(ValueError, match="lorem"), real_chosen_measure(warned.append):
            raise ValueError("lorem")

        # Assert
        assert events == ["open", "close"]
        assert warned == []


class TestUnitTestsStayOffTheRenderer:
    """The unit tests' guard against starting a real renderer."""

    def test_a_service_run_never_draws_a_page(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When main builds a service with fitting on, no render function should be called.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        description = make_service(tmp_path)
        monkeypatch.setenv(SONGS_ENV, str(tmp_path / "Songs"))
        monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)
        monkeypatch.setattr(service_module, "page_counts", lambda docx: None)

        def refuse(*args: object, **kwargs: object) -> None:
            raise AssertionError("a renderer was started")

        monkeypatch.setattr(rendering, "render_measure", refuse)
        monkeypatch.setattr(render, "render", refuse)

        # Act
        code = main(["service", str(description)])

        # Assert
        assert code == 0
        assert (description.parent / CHORDS).is_file()
