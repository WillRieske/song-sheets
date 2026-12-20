"""Tests of the drawing helper in :mod:`songsheets.commands.drawings`.

The renderer is replaced in every test, so no test starts LibreOffice or Ghostscript.
"""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from songsheets import render
from songsheets.commands import drawings as drawings_module
from songsheets.docx_io import read_docx
from songsheets.render import LibreOfficeProfile
from tests.compare_helpers import drawn
from tests.docx_helpers import copy_sample

NAME = "Lorem Ipsum - G.docx"


@dataclass
class Draws:
    """What the stand-in renderer was asked for, and the profiles it was given."""

    calls: list[tuple[Path, Path | None, object]] = field(default_factory=list)
    profiles: list[object] = field(default_factory=list)

    @property
    def files(self) -> list[tuple[Path, Path | None]]:
        """Each file asked for and the folder its images were asked to go in, in order."""
        return [(docx, images_to) for docx, images_to, _ in self.calls]


def fake_draw(
    draws: Draws, error: Exception | None = None, fail_on: Path | None = None
) -> Callable[..., drawings_module.Drawn]:
    """Return a stand-in for ``draw_file`` that notes each call and draws with the helper.

    It writes one page image when asked for images. It raises ``error`` for every file, or,
    when ``fail_on`` is given, only for that file.
    """

    def draw_file(
        docx: Path, *, profile: object = None, images_to: Path | None = None
    ) -> drawings_module.Drawn:
        draws.calls.append((docx, images_to, profile))
        if error is not None and fail_on in (None, docx):
            raise error
        if images_to is not None:
            (images_to / f"{docx.stem}-1.png").write_bytes(b"png")
        return drawings_module.Drawn(1, drawn(read_docx(docx)))

    return draw_file


@pytest.fixture
def draws(monkeypatch: pytest.MonkeyPatch) -> Draws:
    """Replace the renderer and the LibreOffice profile; return what they were asked for."""
    recorded = Draws()
    sentinel = object()

    @contextlib.contextmanager
    def counting_profile() -> Iterator[object]:
        recorded.profiles.append(sentinel)
        yield sentinel

    monkeypatch.setattr(render, "libreoffice_profile", counting_profile)
    monkeypatch.setattr(drawings_module, "draw_file", fake_draw(recorded))
    return recorded


class TestDrawFile:
    """Tests of :func:`songsheets.commands.drawings.draw_file`."""

    def test_renders_once_and_writes_images_where_asked(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When images are asked for, draw_file should render once and write them there.

        The profile it is given reaches the render, and the render's work folder is outside
        the test's folder and gone afterward.

        Function under test: :func:`songsheets.commands.drawings.draw_file`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        images = tmp_path / "images"
        images.mkdir()
        pages = drawn(read_docx(path))
        profile = LibreOfficeProfile(tmp_path / "profile")
        seen: list[tuple[str, object]] = []
        work: list[Path] = []

        def fake_render(docx: Path, out_dir: Path, **kwargs: object) -> render.Rendering:
            work.append(out_dir)
            seen.append(("render", kwargs.get("profile")))
            return render.Rendering(out_dir / f"{docx.stem}.pdf", 1, pages, ())

        def fake_images(pdf: Path, out_dir: Path, *, dpi: int) -> tuple[Path, ...]:
            seen.append(("images", (pdf.name, out_dir, dpi)))
            return ()

        monkeypatch.setattr(render, "render", fake_render)
        monkeypatch.setattr(render, "page_images", fake_images)

        # Act
        result = drawings_module.draw_file(path, profile=profile, images_to=images)

        # Assert
        assert result == drawings_module.Drawn(1, pages)
        assert seen == [
            ("render", profile),
            ("images", ("Lorem Ipsum - G.pdf", images, drawings_module.PAGES_DPI)),
        ]
        assert tmp_path not in work[0].parents
        assert not work[0].exists()

    def test_no_images_are_written_unless_asked(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When no image folder is given, draw_file should not call page_images.

        Function under test: :func:`songsheets.commands.drawings.draw_file`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)

        def fake_render(docx: Path, out_dir: Path, **kwargs: object) -> render.Rendering:
            return render.Rendering(out_dir / f"{docx.stem}.pdf", 2, (), ())

        def no_images(pdf: Path, out_dir: Path, *, dpi: int) -> tuple[Path, ...]:
            raise AssertionError("page_images was called")

        monkeypatch.setattr(render, "render", fake_render)
        monkeypatch.setattr(render, "page_images", no_images)

        # Act
        result = drawings_module.draw_file(path)

        # Assert
        assert result == drawings_module.Drawn(2, ())


class TestDrawings:
    """Tests of :class:`songsheets.commands.drawings.Drawings`."""

    def test_a_file_that_failed_is_drawn_once_and_the_same_error_is_raised_again(
        self, draws: Draws, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a file's draw failed, asking for it again should raise the error, not retry.

        Function under test: :meth:`songsheets.commands.drawings.Drawings.draw`
        """
        # Arrange
        failure = render.RenderError("LibreOffice was not found")
        monkeypatch.setattr(drawings_module, "draw_file", fake_draw(draws, failure))
        drawings = drawings_module.Drawings()
        path = Path("Lorem Ipsum - G.docx")

        # Act
        with pytest.raises(render.RenderError) as first:
            drawings.draw(path)
        with pytest.raises(render.RenderError) as second:
            drawings.draw(path)

        # Assert
        assert first.value is second.value is failure
        assert draws.files == [(path, None)]

    def test_a_profile_folder_that_cannot_be_removed_is_logged_not_raised(
        self,
        tmp_path: Path,
        draws: Draws,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """When the profile folder cannot be removed on close, close should log it and go on.

        Function under test: :meth:`songsheets.commands.drawings.Drawings.close`
        """

        # Arrange
        @contextlib.contextmanager
        def stuck_profile() -> Iterator[object]:
            yield object()
            raise OSError("the folder is in use")

        monkeypatch.setattr(render, "libreoffice_profile", stuck_profile)
        drawings = drawings_module.Drawings()
        drawings.draw(copy_sample(tmp_path, NAME))

        # Act
        with caplog.at_level(logging.WARNING):
            drawings.close()

        # Assert
        assert [record.getMessage() for record in caplog.records] == ["profile-folder-left"]
