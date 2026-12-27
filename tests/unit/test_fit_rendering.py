"""Tests of choosing the renderer and of the measure made from it."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from songsheets import render
from songsheets.docx_io import Document, DocxError, to_bytes
from songsheets.fit import FitError, rendering
from songsheets.fit.rendering import measuring, pick_engine, render_measure
from songsheets.render import Engine, ProgramMissingError, RenderFailedError, Rendering
from tests.fit_helpers import date_block, outline_of, simulate, song_block

_NOTE = (
    "fitted with LibreOffice, because OnlyOffice was not found; "
    "OnlyOffice may break pages differently"
)


def _missing(program: render.Program) -> ProgramMissingError:
    """Return the error `find_program` raises for ``program``."""
    return ProgramMissingError(program.name, ("nowhere",), "install it")


def _finder(*, found: set[str]) -> Callable[[render.Program], Path]:
    """Return a stand-in for `find_program` that finds only the programs named in ``found``."""

    def find(program: render.Program) -> Path:
        if program.name in found:
            return Path("C:/stand-in") / program.name
        raise _missing(program)

    return find


def _document() -> Document:
    """Return a small document: the date and one song."""
    return outline_of([date_block(), song_block("Lorem", [("Verse 1", 1)])]).document()


class _Folders:
    """A stand-in for `render.render` that records the folder it was given."""

    def __init__(self, *, fail: BaseException | None = None) -> None:
        """Remember the error to raise, if any."""
        self.fail = fail
        self.folder: Path | None = None
        self.engine: Engine | None = None
        self.written: bytes | None = None
        self.profile: object = None

    def __call__(
        self, docx: Path, out_dir: Path, *, engine: Engine, profile: object = None
    ) -> Rendering:
        """Record the folder, the profile and the file, then draw as the simulator or raise."""
        self.profile = profile
        self.folder = out_dir
        self.engine = engine
        self.written = docx.read_bytes()
        if self.fail is not None:
            raise self.fail
        pages = simulate(_document(), rows=20)
        return Rendering(out_dir / "fit.pdf", len(pages), pages, ())


class TestPickEngine:
    """Tests of pick_engine."""

    def test_onlyoffice_is_used_when_it_and_its_font_index_are_found(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When OnlyOffice and its font index exist, pick_engine should choose OnlyOffice.

        Function under test: :func:`songsheets.fit.rendering.pick_engine`
        """
        # Arrange
        monkeypatch.setattr(render, "find_program", _finder(found={"OnlyOffice", "LibreOffice"}))
        monkeypatch.setattr(rendering, "fonts_folder", lambda: Path("C:/fonts"))

        # Act
        engine, note = pick_engine()

        # Assert
        assert engine is Engine.ONLYOFFICE
        assert note is None

    def test_a_missing_font_index_gives_libreoffice_and_a_note(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When OnlyOffice has no font index, pick_engine should choose LibreOffice and say so.

        Function under test: :func:`songsheets.fit.rendering.pick_engine`
        """

        # Arrange
        def no_fonts() -> Path:
            raise ProgramMissingError("OnlyOffice's font index", (), "start it once")

        monkeypatch.setattr(render, "find_program", _finder(found={"OnlyOffice", "LibreOffice"}))
        monkeypatch.setattr(rendering, "fonts_folder", no_fonts)

        # Act
        engine, note = pick_engine()

        # Assert
        assert engine is Engine.LIBREOFFICE
        assert note == _NOTE

    def test_no_onlyoffice_gives_libreoffice_and_a_note(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When OnlyOffice is not installed, pick_engine should choose LibreOffice and say so.

        Function under test: :func:`songsheets.fit.rendering.pick_engine`
        """
        # Arrange
        monkeypatch.setattr(render, "find_program", _finder(found={"LibreOffice"}))
        monkeypatch.setattr(rendering, "fonts_folder", lambda: Path("C:/fonts"))

        # Act
        engine, note = pick_engine()

        # Assert
        assert engine is Engine.LIBREOFFICE
        assert note == _NOTE

    def test_neither_program_raises_fit_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When neither program is found, pick_engine should raise FitError saying so.

        Function under test: :func:`songsheets.fit.rendering.pick_engine`
        """
        # Arrange
        monkeypatch.setattr(render, "find_program", _finder(found=set()))
        monkeypatch.setattr(rendering, "fonts_folder", lambda: Path("C:/fonts"))

        # Act & Assert
        with pytest.raises(FitError, match="neither OnlyOffice nor LibreOffice was found"):
            pick_engine()


class TestRenderMeasure:
    """Tests of the measure render_measure returns."""

    def test_a_document_is_written_drawn_and_read_and_the_folder_is_removed(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a render succeeds, measure should read the pages and remove its folder.

        Function under test: :func:`songsheets.fit.rendering.render_measure`
        """
        # Arrange
        stand_in = _Folders()
        monkeypatch.setattr(render, "render", stand_in)
        document = _document()

        # Act
        found = render_measure(Engine.ONLYOFFICE)(document)

        # Assert
        assert stand_in.engine is Engine.ONLYOFFICE
        assert stand_in.written == to_bytes(document)
        assert found.page_count == 1
        assert stand_in.folder is not None
        assert not stand_in.folder.exists()

    @pytest.mark.parametrize(
        "error",
        [
            RenderFailedError("x2t", 1, "bad file"),
            OSError("the disk is full"),
        ],
    )
    def test_a_failed_render_becomes_a_fit_error_naming_the_engine(
        self, monkeypatch: pytest.MonkeyPatch, error: Exception
    ) -> None:
        """When a render fails, measure should raise FitError that names the engine.

        Function under test: :func:`songsheets.fit.rendering.render_measure`
        """
        # Arrange
        stand_in = _Folders(fail=error)
        monkeypatch.setattr(render, "render", stand_in)

        # Act & Assert
        with pytest.raises(FitError, match="OnlyOffice could not draw the file"):
            render_measure(Engine.ONLYOFFICE)(_document())
        assert stand_in.folder is not None
        assert not stand_in.folder.exists()

    def test_a_document_a_word_file_cannot_hold_becomes_a_fit_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When to_bytes refuses the document, measure should raise FitError.

        Function under test: :func:`songsheets.fit.rendering.render_measure`
        """

        # Arrange
        def refuse(document: Document) -> bytes:
            raise DocxError("a character a Word file cannot hold")

        monkeypatch.setattr(rendering, "to_bytes", refuse)

        # Act & Assert
        with pytest.raises(FitError, match="LibreOffice could not draw the file"):
            render_measure(Engine.LIBREOFFICE)(_document())

    def test_any_other_error_comes_out_unchanged_and_the_folder_is_removed(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When something other than a render error is raised, measure should not catch it.

        Function under test: :func:`songsheets.fit.rendering.render_measure`
        """
        # Arrange
        stand_in = _Folders(fail=KeyError("a bug"))
        monkeypatch.setattr(render, "render", stand_in)

        # Act & Assert
        with pytest.raises(KeyError):
            render_measure(Engine.LIBREOFFICE)(_document())
        assert stand_in.folder is not None
        assert not stand_in.folder.exists()

    def test_an_interrupt_comes_out_unchanged_and_the_folder_is_removed(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the user interrupts a render, measure should let it out and remove its folder.

        Function under test: :func:`songsheets.fit.rendering.render_measure`
        """
        # Arrange
        stand_in = _Folders(fail=KeyboardInterrupt())
        monkeypatch.setattr(render, "render", stand_in)

        # Act & Assert
        with pytest.raises(KeyboardInterrupt):
            render_measure(Engine.LIBREOFFICE)(_document())
        assert stand_in.folder is not None
        assert not stand_in.folder.exists()

    def test_pages_that_are_not_the_documents_text_raise_fit_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the drawn text is not the document's, measure should raise FitError.

        Function under test: :func:`songsheets.fit.rendering.render_measure`
        """
        # Arrange
        stand_in = _Folders()
        monkeypatch.setattr(render, "render", stand_in)
        other = outline_of([date_block()]).document()

        # Act & Assert
        with pytest.raises(FitError):
            render_measure(Engine.LIBREOFFICE)(other)
        assert stand_in.folder is not None
        assert not stand_in.folder.exists()


class _Profiles:
    """A stand-in for `render.libreoffice_profile` that records when it opens and closes."""

    def __init__(self) -> None:
        """Start with the profile unopened."""
        self.opened = 0
        self.closed = 0
        self.profile = object()

    @contextmanager
    def __call__(self) -> Iterator[object]:
        """Open the profile, hand it over, and note when the block ends, whatever the end."""
        self.opened += 1
        try:
            yield self.profile
        finally:
            self.closed += 1


class TestMeasuring:
    """Tests of measuring, the measure whose drawings share one LibreOffice profile."""

    def test_libreoffice_draws_every_document_with_one_profile_closed_after_a_success(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When LibreOffice measures twice, measuring should open one profile and close it after.

        Function under test: :func:`songsheets.fit.rendering.measuring`
        """
        # Arrange
        profiles = _Profiles()
        stand_in = _Folders()
        monkeypatch.setattr(render, "libreoffice_profile", profiles)
        monkeypatch.setattr(render, "render", stand_in)

        # Act
        with measuring(Engine.LIBREOFFICE) as measure:
            measure(_document())
            first_profile = stand_in.profile
            measure(_document())
            closed_inside = profiles.closed

        # Assert
        assert profiles.opened == 1
        assert closed_inside == 0
        assert profiles.closed == 1
        assert first_profile is profiles.profile
        assert stand_in.profile is profiles.profile

    def test_the_profile_is_closed_after_a_failure(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When a render fails inside the block, measuring should still close the profile.

        Function under test: :func:`songsheets.fit.rendering.measuring`
        """
        # Arrange
        profiles = _Profiles()
        monkeypatch.setattr(render, "libreoffice_profile", profiles)
        monkeypatch.setattr(render, "render", _Folders(fail=RenderFailedError("soffice", 1, "bad")))

        # Act & Assert
        with pytest.raises(FitError), measuring(Engine.LIBREOFFICE) as measure:
            measure(_document())
        assert (profiles.opened, profiles.closed) == (1, 1)

    def test_onlyoffice_opens_no_profile(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When OnlyOffice measures, measuring should open no profile and pass none on.

        Function under test: :func:`songsheets.fit.rendering.measuring`
        """
        # Arrange
        profiles = _Profiles()
        stand_in = _Folders()
        monkeypatch.setattr(render, "libreoffice_profile", profiles)
        monkeypatch.setattr(render, "render", stand_in)

        # Act
        with measuring(Engine.ONLYOFFICE) as measure:
            measure(_document())

        # Assert
        assert profiles.opened == 0
        assert stand_in.profile is None
