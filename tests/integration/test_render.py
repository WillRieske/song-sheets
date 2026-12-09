"""Tests for songsheets.render.render: PDF, page count, positions and images in one call."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

import songsheets.render as render_package
from songsheets.render import (
    Engine,
    LibreOfficeProfile,
    RenderFailedError,
    WordHost,
    convert,
    libreoffice_profile,
    render,
)
from tests.integration.render_helpers import FAKE_WORD, KEYED_SAMPLE

pytestmark = pytest.mark.xdist_group(name="render")


@pytest.fixture(scope="module")
def profile() -> Iterator[LibreOfficeProfile]:
    """One warm LibreOffice profile for the module."""
    with libreoffice_profile() as shared:
        yield shared


def _out(tmp_path: Path, name: str = "out") -> Path:
    """Make and return an output folder."""
    folder = tmp_path / name
    folder.mkdir()
    return folder


class TestRender:
    """Tests of render."""

    def test_the_sample_renders_to_one_page_of_text(
        self, tmp_path: Path, profile: LibreOfficeProfile
    ) -> None:
        """When the keyed sample is rendered, render should give one page with its text.

        Function under test: :func:`songsheets.render.render`
        """
        # Arrange
        out_dir = _out(tmp_path)

        # Act
        rendering = render(KEYED_SAMPLE, out_dir, profile=profile)

        # Assert
        assert rendering.pdf == out_dir / "lorem-sample-keyed.pdf"
        assert rendering.page_count == 1
        assert [page.number for page in rendering.pages] == [1]
        assert "Lorem" in "".join(char.text for char in rendering.pages[0].chars)
        assert rendering.images == ()
        assert sorted(path.name for path in out_dir.iterdir()) == ["lorem-sample-keyed.pdf"]

    def test_images_are_written_when_asked(
        self, tmp_path: Path, profile: LibreOfficeProfile
    ) -> None:
        """When image_dpi is given, render should write one image per page.

        Function under test: :func:`songsheets.render.render`
        """
        # Arrange
        out_dir = _out(tmp_path)

        # Act
        rendering = render(KEYED_SAMPLE, out_dir, image_dpi=20, profile=profile)

        # Assert
        assert rendering.images == (out_dir / "lorem-sample-keyed-1.png",)
        assert rendering.images[0].is_file()

    def test_word_can_be_asked_for(
        self, tmp_path: Path, profile: LibreOfficeProfile, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When engine is WORD, render should use the Word host's PDF.

        Function under test: :func:`songsheets.render.render`
        """
        # Arrange: the stand-in "exports" a PDF LibreOffice made, so Ghostscript can read it.
        made = convert(KEYED_SAMPLE, _out(tmp_path, "made"), "pdf", profile=profile)
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "export")
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD_PDF", str(made))
        host = WordHost(command=(sys.executable, str(FAKE_WORD)), image_name="python.exe")

        # Act
        rendering = render(KEYED_SAMPLE, _out(tmp_path), engine=Engine.WORD, word_host=host)

        # Assert
        assert rendering.page_count == 1
        assert rendering.pdf.read_bytes() == made.read_bytes()

    def test_page_counts_that_disagree_are_a_failure(
        self, tmp_path: Path, profile: LibreOfficeProfile, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the page tree and the text pages disagree, render should raise.

        Function under test: :func:`songsheets.render.render`
        """
        # Arrange
        monkeypatch.setattr(render_package, "page_count", lambda pdf, **_: 2)
        out_dir = _out(tmp_path)

        # Act
        with pytest.raises(RenderFailedError, match="2 pages"):
            render(KEYED_SAMPLE, out_dir, profile=profile)

        # Assert
        assert list(out_dir.iterdir()) == []

    def test_rendering_twice_into_one_folder_replaces_nothing(
        self, tmp_path: Path, profile: LibreOfficeProfile
    ) -> None:
        """When the PDF already exists, render should raise and leave it untouched.

        Function under test: :func:`songsheets.render.render`
        """
        # Arrange
        out_dir = _out(tmp_path)
        first = render(KEYED_SAMPLE, out_dir, profile=profile)
        before = first.pdf.read_bytes()

        # Act
        with pytest.raises(FileExistsError):
            render(KEYED_SAMPLE, out_dir, profile=profile)

        # Assert
        assert first.pdf.read_bytes() == before
