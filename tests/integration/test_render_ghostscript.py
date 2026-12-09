"""Tests for songsheets.render.ghostscript: page count, page images, character positions."""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

from songsheets.docx_io import Document, Line, PageSetup, Paragraph, Run, to_bytes
from songsheets.render import ghostscript
from songsheets.render.errors import ProgramMissingError, RenderFailedError
from songsheets.render.ghostscript import characters, page_count, page_images
from songsheets.render.libreoffice import LibreOfficeProfile, convert, libreoffice_profile
from songsheets.render.process import copy_to_new_file
from songsheets.render.programs import GHOSTSCRIPT, find_program
from tests.integration.render_helpers import FLAT, KEYED_SAMPLE, lorem_chart

pytestmark = pytest.mark.xdist_group(name="render")

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
LETTER_WIDTH = 612_000  # millipoints
LETTER_HEIGHT = 792_000
DOUBLE_FLAT = chr(0x1D12B)


@pytest.fixture(scope="module")
def profile() -> Iterator[LibreOfficeProfile]:
    """One warm LibreOffice profile for the module's PDFs."""
    with libreoffice_profile() as shared:
        yield shared


@pytest.fixture(scope="module")
def sample_pdf(tmp_path_factory: pytest.TempPathFactory, profile: LibreOfficeProfile) -> Path:
    """The keyed Lorem sample as a one-page PDF."""
    return convert(KEYED_SAMPLE, tmp_path_factory.mktemp("sample"), "pdf", profile=profile)


@pytest.fixture(scope="module")
def chart_pdf(tmp_path_factory: pytest.TempPathFactory, profile: LibreOfficeProfile) -> Path:
    """A three-page Lorem chart (see `lorem_chart`) as a PDF."""
    folder = tmp_path_factory.mktemp("chart")
    docx = folder / "chart.docx"
    docx.write_bytes(to_bytes(lorem_chart(120)))
    out = folder / "out"
    out.mkdir()
    return convert(docx, out, "pdf", profile=profile)


@pytest.fixture(scope="module")
def double_flat_pdf(tmp_path_factory: pytest.TempPathFactory, profile: LibreOfficeProfile) -> Path:
    """A one-line PDF whose chord is a double flat, a character outside the Basic Plane."""
    folder = tmp_path_factory.mktemp("double-flat")
    line = Line(runs=(Run("B" + DOUBLE_FLAT, 12, font="Segoe UI Symbol"),), break_size=12)
    document = Document(paragraphs=(Paragraph(lines=(line,)),), page=PageSetup(), default_size=12)
    docx = folder / "double-flat.docx"
    docx.write_bytes(to_bytes(document))
    out = folder / "out"
    out.mkdir()
    return convert(docx, out, "pdf", profile=profile)


def _not_a_pdf(tmp_path: Path) -> Path:
    """Write a file named .pdf that holds no PDF, and return it."""
    path = tmp_path / "lorem.pdf"
    path.write_bytes(b"lorem ipsum")
    return path


class TestFindProgram:
    """Ghostscript is installed here and in CI; a missing one fails, never skips."""

    def test_ghostscript_is_found(self) -> None:
        """When Ghostscript is installed, find_program should find gswin64c.exe.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        assert find_program(GHOSTSCRIPT).name.lower() == "gswin64c.exe"


class TestPageCount:
    """Tests of page_count."""

    def test_the_sample_has_one_page(self, sample_pdf: Path) -> None:
        """When given the keyed sample, page_count should return 1.

        Function under test: :func:`songsheets.render.ghostscript.page_count`
        """
        assert page_count(sample_pdf) == 1

    def test_the_chart_has_three_pages(self, chart_pdf: Path) -> None:
        """When given the 120-paragraph chart, page_count should return 3.

        Function under test: :func:`songsheets.render.ghostscript.page_count`
        """
        assert page_count(chart_pdf) == 3

    @pytest.mark.parametrize(
        "name", ["lorem (ipsum", "lorem ) (ipsum", "lorem;ipsum", "lorem%dipsum"]
    )
    def test_odd_characters_in_the_pdfs_folder_name_are_read(
        self, tmp_path: Path, sample_pdf: Path, name: str
    ) -> None:
        """When the PDF's folder name holds ( ) ; or %d, page_count should still read the file.

        Function under test: :func:`songsheets.render.ghostscript.page_count`
        """
        # Arrange: Ghostscript splits --permit-file-read at ";", so the file is copied first.
        folder = tmp_path / name
        folder.mkdir()
        pdf = folder / "x.pdf"
        shutil.copyfile(sample_pdf, pdf)

        # Act
        count = page_count(pdf)

        # Assert
        assert count == 1

    @pytest.mark.parametrize("name", ["lorem (ipsum", "lorem ) (ipsum", "lorem;ipsum"])
    def test_odd_characters_in_the_temporary_folder_are_read(
        self, tmp_path: Path, sample_pdf: Path, monkeypatch: pytest.MonkeyPatch, name: str
    ) -> None:
        """When the temporary folder's name holds ( ) or ;, page_count should still work.

        Function under test: :func:`songsheets.render.ghostscript.page_count`
        """
        # Arrange
        temp = tmp_path / name
        temp.mkdir()
        monkeypatch.setattr(tempfile, "tempdir", str(temp))

        # Act
        count = page_count(sample_pdf)

        # Assert
        assert count == 1
        assert list(temp.iterdir()) == []

    def test_a_non_ascii_folder_name_is_read(self, tmp_path: Path, sample_pdf: Path) -> None:
        """When the folder name holds non-ASCII letters, page_count should still read the file.

        Function under test: :func:`songsheets.render.ghostscript.page_count`
        """
        # Arrange
        folder = tmp_path / "lörem ipsum"
        folder.mkdir()
        pdf = folder / "x.pdf"
        shutil.copyfile(sample_pdf, pdf)

        # Act
        count = page_count(pdf)

        # Assert
        assert count == 1

    def test_nothing_is_left_in_the_temporary_folder(
        self, tmp_path: Path, sample_pdf: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When page_count has run, it should leave nothing in the temporary folder.

        Function under test: :func:`songsheets.render.ghostscript.page_count`
        """
        # Arrange
        temp = tmp_path / "temp"
        temp.mkdir()
        monkeypatch.setattr(tempfile, "tempdir", str(temp))

        # Act
        page_count(sample_pdf)

        # Assert
        assert list(temp.iterdir()) == []

    def test_a_damaged_pdf_is_a_failure(self, tmp_path: Path) -> None:
        """When the file is not a PDF, page_count should raise RenderFailedError.

        Function under test: :func:`songsheets.render.ghostscript.page_count`
        """
        with pytest.raises(RenderFailedError, match="Ghostscript"):
            page_count(_not_a_pdf(tmp_path))

    def test_a_missing_file_is_refused(self, tmp_path: Path) -> None:
        """When the PDF does not exist, page_count should raise FileNotFoundError.

        Function under test: :func:`songsheets.render.ghostscript.page_count`
        """
        with pytest.raises(FileNotFoundError):
            page_count(tmp_path / "missing.pdf")

    def test_missing_ghostscript_is_reported(
        self, tmp_path: Path, sample_pdf: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When SONGSHEETS_GHOSTSCRIPT names no file, page_count should say so.

        Function under test: :func:`songsheets.render.ghostscript.page_count`
        """
        # Arrange
        monkeypatch.setenv("SONGSHEETS_GHOSTSCRIPT", str(tmp_path / "missing.exe"))

        # Act & Assert
        with pytest.raises(ProgramMissingError, match="SONGSHEETS_GHOSTSCRIPT"):
            page_count(sample_pdf)


class TestPageImages:
    """Tests of page_images."""

    def test_one_png_per_page_is_written(self, tmp_path: Path, chart_pdf: Path) -> None:
        """When given a three-page PDF, page_images should write three PNG files in order.

        Function under test: :func:`songsheets.render.ghostscript.page_images`
        """
        # Arrange & Act
        images = page_images(chart_pdf, tmp_path, dpi=20)

        # Assert
        assert images == tuple(tmp_path / f"chart-{n}.png" for n in (1, 2, 3))
        assert all(image.read_bytes().startswith(PNG_SIGNATURE) for image in images)

    def test_a_taken_name_stops_every_image(self, tmp_path: Path, chart_pdf: Path) -> None:
        """When one image name is taken, page_images should write no image at all.

        Function under test: :func:`songsheets.render.ghostscript.page_images`
        """
        # Arrange
        taken = tmp_path / "chart-2.png"
        taken.write_bytes(b"lorem")

        # Act
        with pytest.raises(FileExistsError, match=r"chart-2\.png"):
            page_images(chart_pdf, tmp_path, dpi=20)

        # Assert
        assert sorted(path.name for path in tmp_path.iterdir()) == ["chart-2.png"]
        assert taken.read_bytes() == b"lorem"

    @pytest.mark.parametrize("dpi", ["50", 50.0, True])
    def test_a_resolution_that_is_not_an_int_is_refused(
        self, tmp_path: Path, sample_pdf: Path, dpi: object
    ) -> None:
        """When the resolution is not an int (or is a bool), page_images should raise TypeError.

        Function under test: :func:`songsheets.render.ghostscript.page_images`
        """
        with pytest.raises(TypeError, match="dpi"):
            page_images(sample_pdf, tmp_path, dpi=dpi)  # type: ignore[arg-type]

    def test_a_failed_copy_removes_the_images_already_written(
        self, tmp_path: Path, chart_pdf: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the second copy fails, page_images should leave out_dir as it found it.

        Function under test: :func:`songsheets.render.ghostscript.page_images`
        """
        # Arrange
        (tmp_path / "lorem.txt").write_bytes(b"lorem")
        real_copy = copy_to_new_file
        calls: list[Path] = []

        def failing_copy(source: Path, dest: Path) -> None:
            calls.append(dest)
            if len(calls) == 2:
                raise OSError("disk full")
            real_copy(source, dest)

        monkeypatch.setattr(ghostscript, "copy_to_new_file", failing_copy)

        # Act
        with pytest.raises(OSError, match="disk full"):
            page_images(chart_pdf, tmp_path, dpi=20)

        # Assert
        assert [path.name for path in tmp_path.iterdir()] == ["lorem.txt"]

    @pytest.mark.parametrize("dpi", [9, 601])
    def test_a_resolution_out_of_range_is_refused(
        self, tmp_path: Path, sample_pdf: Path, dpi: int
    ) -> None:
        """When the resolution is below 10 or above 600, page_images should raise ValueError.

        Function under test: :func:`songsheets.render.ghostscript.page_images`
        """
        with pytest.raises(ValueError, match="dpi"):
            page_images(sample_pdf, tmp_path, dpi=dpi)

    def test_a_percent_sign_in_the_temporary_folder_is_safe(
        self, tmp_path: Path, sample_pdf: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the temporary folder's path holds %d, page_images should still work.

        Function under test: :func:`songsheets.render.ghostscript.page_images`
        """
        # Arrange
        temp = tmp_path / "lorem%dipsum"
        temp.mkdir()
        monkeypatch.setattr(tempfile, "tempdir", str(temp))
        out_dir = tmp_path / "out"
        out_dir.mkdir()

        # Act
        images = page_images(sample_pdf, out_dir, dpi=20)

        # Assert
        assert [image.name for image in images] == [f"{sample_pdf.stem}-1.png"]
        assert list(temp.iterdir()) == []


class TestCharacters:
    """Tests of characters."""

    def test_each_page_is_read_separately(self, chart_pdf: Path) -> None:
        """When given a three-page PDF, characters should return pages 1, 2 and 3.

        Function under test: :func:`songsheets.render.ghostscript.characters`
        """
        # Arrange & Act
        pages = characters(chart_pdf)

        # Assert
        assert [page.number for page in pages] == [1, 2, 3]
        assert all(page.chars for page in pages)

    def test_the_first_character_is_the_bold_a(self, chart_pdf: Path) -> None:
        """When the chart is read, characters should give the first A in bold Arial 12.

        Function under test: :func:`songsheets.render.ghostscript.characters`
        """
        # Arrange & Act
        first = characters(chart_pdf)[0].chars[0]

        # Assert: the left margin is 0.2 in (14.4 pt); LibreOffice drew the A at 14.50 pt.
        assert first.text == "A"
        assert first.font == "Arial-BoldMT"
        assert first.size == 12.0
        assert 14_400 <= first.left <= 14_600

    def test_a_superscript_is_smaller_and_higher(self, chart_pdf: Path) -> None:
        """When a superscript 7 follows the A, characters should show it smaller and higher.

        Function under test: :func:`songsheets.render.ghostscript.characters`
        """
        # Arrange & Act
        a, seven = characters(chart_pdf)[0].chars[:2]

        # Assert
        assert seven.text == "7"
        assert seven.size < a.size
        assert seven.baseline < a.baseline
        assert seven.left >= a.right - 100

    def test_the_flat_sign_and_escaped_characters_come_through(self, chart_pdf: Path) -> None:
        """When the chord line is read, characters should decode the flat and the entities.

        Function under test: :func:`songsheets.render.ghostscript.characters`
        """
        # Arrange & Act
        chars = characters(chart_pdf)[0].chars
        flats = [char for char in chars if char.text == FLAT]
        text = "".join(char.text for char in chars)

        # Assert
        assert flats
        assert flats[0].font == "SegoeUISymbol"
        assert "C&D <x> \"q\" 'a'" in text
        assert "Lorem ipsum dolor sit amet" in text

    def test_a_character_outside_the_basic_plane_comes_through_whole(
        self, double_flat_pdf: Path
    ) -> None:
        """When a chord is a double flat, characters should give U+1D12B, not two U+FFFD.

        Function under test: :func:`songsheets.render.ghostscript.characters`
        """
        # Arrange & Act
        text = "".join(char.text for char in characters(double_flat_pdf)[0].chars)

        # Assert
        assert text == "B" + DOUBLE_FLAT

    def test_every_character_is_on_the_page(self, chart_pdf: Path) -> None:
        """When the chart is read, characters should place every character on the page.

        Function under test: :func:`songsheets.render.ghostscript.characters`
        """
        # Arrange & Act
        chars = [char for page in characters(chart_pdf) for char in page.chars]

        # Assert
        assert all(0 <= c.left <= c.right <= LETTER_WIDTH for c in chars)
        assert all(0 < c.baseline < LETTER_HEIGHT for c in chars)

    def test_a_non_ascii_folder_name_is_read(self, tmp_path: Path, sample_pdf: Path) -> None:
        """When the folder name holds non-ASCII letters, characters should still read the file.

        Function under test: :func:`songsheets.render.ghostscript.characters`
        """
        # Arrange
        folder = tmp_path / "lörem ipsum"
        folder.mkdir()
        pdf = folder / "x.pdf"
        shutil.copyfile(sample_pdf, pdf)

        # Act
        pages = characters(pdf)

        # Assert
        assert [page.number for page in pages] == [1]

    def test_a_damaged_pdf_is_a_failure(self, tmp_path: Path) -> None:
        """When the file is not a PDF, characters should raise RenderFailedError.

        Function under test: :func:`songsheets.render.ghostscript.characters`
        """
        with pytest.raises(RenderFailedError, match="Ghostscript"):
            characters(_not_a_pdf(tmp_path))
