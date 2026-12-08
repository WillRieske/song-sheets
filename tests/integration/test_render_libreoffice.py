"""Tests for songsheets.render.libreoffice: LibreOffice conversions with a time limit."""

from __future__ import annotations

import re
import shutil
import tempfile
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest

from songsheets.render import libreoffice
from songsheets.render.errors import ProgramMissingError, RenderFailedError, RenderTimeoutError
from songsheets.render.libreoffice import LibreOfficeProfile, convert, libreoffice_profile
from songsheets.render.process import Finished
from songsheets.render.programs import LIBREOFFICE, find_program
from tests.integration.render_helpers import KEYED_SAMPLE

pytestmark = pytest.mark.xdist_group(name="render")


@pytest.fixture(scope="module")
def shared_profile() -> Iterator[LibreOfficeProfile]:
    """One warm LibreOffice profile for the module's conversions (a fresh one costs ~12 s)."""
    with libreoffice_profile() as profile:
        yield profile


def _folder(path: Path) -> Path:
    """Make folder ``path`` and return it."""
    path.mkdir(parents=True)
    return path


def _snapshot(folder: Path) -> dict[str, bytes]:
    """Return every file in ``folder`` with its bytes."""
    return {path.name: path.read_bytes() for path in sorted(folder.iterdir())}


class TestFindProgram:
    """LibreOffice is installed here and in CI; a missing one fails, never skips."""

    def test_libreoffice_is_found(self) -> None:
        """When LibreOffice is installed, find_program should find soffice.com.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        assert find_program(LIBREOFFICE).name.lower() == "soffice.com"


class TestConvert:
    """Tests of convert."""

    def test_a_docx_becomes_a_pdf_and_its_folder_is_untouched(
        self, tmp_path: Path, shared_profile: LibreOfficeProfile
    ) -> None:
        """When a .docx is converted to PDF, convert should write it and touch nothing else.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange
        source_dir = _folder(tmp_path / "in")
        source = source_dir / KEYED_SAMPLE.name
        shutil.copyfile(KEYED_SAMPLE, source)
        before = _snapshot(source_dir)
        out_dir = _folder(tmp_path / "out")

        # Act
        pdf = convert(source, out_dir, "pdf", profile=shared_profile)

        # Assert
        assert pdf == out_dir / "lorem-sample-keyed.pdf"
        assert pdf.read_bytes().startswith(b"%PDF-")
        assert list(out_dir.iterdir()) == [pdf]
        assert _snapshot(source_dir) == before

    def test_a_fresh_profile_leaves_no_work_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When no profile is given, convert should remove its work folder and profile.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange
        temp = _folder(tmp_path / "temp")
        monkeypatch.setattr(tempfile, "tempdir", str(temp))
        out_dir = _folder(tmp_path / "out")

        # Act
        convert(KEYED_SAMPLE, out_dir, "pdf")

        # Assert
        assert list(temp.iterdir()) == []

    def test_a_doc_round_trip_gives_a_docx(
        self, tmp_path: Path, shared_profile: LibreOfficeProfile
    ) -> None:
        """When a .doc is converted to .docx, convert should write a Word 2007 file.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange
        doc = convert(KEYED_SAMPLE, _folder(tmp_path / "doc"), "doc", profile=shared_profile)

        # Act
        docx = convert(doc, _folder(tmp_path / "docx"), "docx", profile=shared_profile)

        # Assert
        assert doc.name == "lorem-sample-keyed.doc"
        assert docx.name == "lorem-sample-keyed.docx"
        with zipfile.ZipFile(docx) as archive:
            assert b"Lorem" in archive.read("word/document.xml")

    def test_an_existing_target_is_refused_before_libreoffice_runs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the target exists, convert should raise FileExistsError and keep it.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange: LibreOffice is made unfindable, so reaching it would raise something else.
        monkeypatch.setenv("SONGSHEETS_SOFFICE", str(tmp_path / "missing.com"))
        out_dir = _folder(tmp_path / "out")
        existing = out_dir / "lorem-sample-keyed.pdf"
        existing.write_bytes(b"lorem")

        # Act
        with pytest.raises(FileExistsError):
            convert(KEYED_SAMPLE, out_dir, "pdf")

        # Assert
        assert existing.read_bytes() == b"lorem"

    @pytest.mark.parametrize(
        ("name", "extension", "fragment"),
        [
            ("lorem.docx", "html", "cannot convert lorem.docx to .html"),
            ("lorem.txt", "pdf", "converts .docx and .doc files here, not lorem.txt"),
            ("lorem.docx", "docx", "cannot convert lorem.docx to .docx"),
        ],
        ids=["unsupported target", "unsupported source", "same kind"],
    )
    def test_an_unsupported_conversion_is_refused(
        self, tmp_path: Path, name: str, extension: str, fragment: str
    ) -> None:
        """When the source or target kind is not supported, convert should raise ValueError.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange
        source = tmp_path / name
        source.write_bytes(b"lorem")

        # Act & Assert
        with pytest.raises(ValueError, match=re.escape(fragment)):
            convert(source, tmp_path, extension)

    def test_a_missing_source_is_refused(self, tmp_path: Path) -> None:
        """When the source does not exist, convert should raise FileNotFoundError.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        with pytest.raises(FileNotFoundError):
            convert(tmp_path / "missing.docx", tmp_path, "pdf")

    def test_a_missing_output_folder_is_refused(self, tmp_path: Path) -> None:
        """When the output folder does not exist, convert should raise NotADirectoryError.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        with pytest.raises(NotADirectoryError):
            convert(KEYED_SAMPLE, tmp_path / "missing", "pdf")

    def test_missing_libreoffice_is_reported(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When SONGSHEETS_SOFFICE names no file, convert should raise ProgramMissingError.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange
        monkeypatch.setenv("SONGSHEETS_SOFFICE", str(tmp_path / "missing.com"))

        # Act & Assert
        with pytest.raises(ProgramMissingError, match="SONGSHEETS_SOFFICE"):
            convert(KEYED_SAMPLE, tmp_path, "pdf")

    def test_a_silent_failure_is_reported_with_what_libreoffice_printed(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When LibreOffice exits 0 but writes nothing, convert should raise RenderFailedError.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange
        monkeypatch.setattr(
            libreoffice,
            "run_limited",
            lambda *_args, **_kwargs: Finished("lorem stdout", "ipsum stderr", 0.1),
        )
        out_dir = _folder(tmp_path / "out")

        # Act
        with pytest.raises(RenderFailedError, match=r"wrote no \.pdf file") as raised:
            convert(KEYED_SAMPLE, out_dir, "pdf")

        # Assert
        assert "lorem stdout" in str(raised.value)
        assert "ipsum stderr" in str(raised.value)
        assert list(out_dir.iterdir()) == []

    def test_a_profile_whose_block_ended_is_refused(self, tmp_path: Path) -> None:
        """When the profile's block has ended, convert should raise ValueError and make nothing.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange
        with libreoffice_profile() as profile:
            pass
        out_dir = _folder(tmp_path / "out")

        # Act
        with pytest.raises(ValueError, match="already removed"):
            convert(KEYED_SAMPLE, out_dir, "pdf", profile=profile)

        # Assert
        assert not profile.folder.parent.exists()
        assert list(out_dir.iterdir()) == []

    def test_a_shared_profile_still_works_after_a_timeout(self, tmp_path: Path) -> None:
        """When a conversion on a shared profile times out, the next one should still work.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange
        with libreoffice_profile() as profile:
            with pytest.raises(RenderTimeoutError):
                convert(
                    KEYED_SAMPLE, _folder(tmp_path / "a"), "pdf", profile=profile, timeout_s=0.5
                )

            # Act
            pdf = convert(KEYED_SAMPLE, _folder(tmp_path / "b"), "pdf", profile=profile)

        # Assert
        assert pdf.read_bytes().startswith(b"%PDF-")

    def test_a_conversion_past_its_limit_is_stopped(self, tmp_path: Path) -> None:
        """When LibreOffice outlasts its limit, convert should raise and write nothing.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange: a fresh profile alone takes over ten seconds to build.
        out_dir = _folder(tmp_path / "out")

        # Act
        with pytest.raises(RenderTimeoutError, match="LibreOffice"):
            convert(KEYED_SAMPLE, out_dir, "pdf", timeout_s=0.5)

        # Assert
        assert list(out_dir.iterdir()) == []


class TestLibreofficeProfile:
    """Tests of libreoffice_profile."""

    def test_the_profile_is_reused_then_removed(self, tmp_path: Path) -> None:
        """When the block ends, libreoffice_profile should remove the profile it made.

        Function under test: :func:`songsheets.render.libreoffice.libreoffice_profile`
        """
        # Arrange & Act
        with libreoffice_profile() as profile:
            first = convert(KEYED_SAMPLE, _folder(tmp_path / "a"), "pdf", profile=profile)
            second = convert(KEYED_SAMPLE, _folder(tmp_path / "b"), "pdf", profile=profile)
            built = profile.folder.is_dir()

        # Assert
        assert first.is_file()
        assert second.is_file()
        assert built
        assert not profile.folder.parent.exists()
