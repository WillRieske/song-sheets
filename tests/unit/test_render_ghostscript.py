"""Unit tests for songsheets.render.ghostscript, with Ghostscript's process stubbed out."""

from __future__ import annotations

import logging
import shutil
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

from songsheets.render import ghostscript
from songsheets.render.errors import RenderFailedError
from songsheets.render.ghostscript import check_image_dpi, page_count, page_images
from songsheets.render.process import Finished


class _Calls:
    """The calls a stubbed ``run_limited`` received, and what to do on each."""

    def __init__(self, stdout: str = "1", write: Callable[[Path], None] | None = None) -> None:
        self.stdout = stdout
        self.write = write
        self.args: list[list[str]] = []
        self.temp_dirs: list[Path | None] = []

    def __call__(
        self,
        program: str,
        args: Sequence[str],
        *,
        timeout_s: float,
        cwd: Path | None = None,
        temp_dir: Path | None = None,
    ) -> Finished:
        self.args.append(list(args))
        self.temp_dirs.append(temp_dir)
        if self.write is not None and temp_dir is not None:
            self.write(temp_dir)
        return Finished(self.stdout, "", 0.1)


@pytest.fixture
def pdf(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A stand-in PDF file, with Ghostscript pointed at a stand-in program file."""
    fake_gs = tmp_path / "gs.exe"
    fake_gs.write_bytes(b"")
    monkeypatch.setenv("SONGSHEETS_GHOSTSCRIPT", str(fake_gs))
    path = tmp_path / "in-folder" / "lorem.pdf"
    path.parent.mkdir()
    path.write_bytes(b"%PDF-lorem")
    return path


def _stub(monkeypatch: pytest.MonkeyPatch, calls: _Calls) -> _Calls:
    """Install ``calls`` as the ``run_limited`` that ghostscript uses; return it."""
    monkeypatch.setattr(ghostscript, "run_limited", calls)
    return calls


def _write_images(*numbers: int) -> Callable[[Path], None]:
    """Return a stub action that writes ``page-<n>.png`` for each number in the work folder."""

    def write(work: Path) -> None:
        for number in numbers:
            (work / f"page-{number}.png").write_bytes(b"lorem")

    return write


class TestPageCount:
    """Tests of page_count with a stubbed process."""

    def test_no_pages_is_a_failure(self, pdf: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """When Ghostscript counts 0 pages, page_count should raise RenderFailedError.

        Function under test: :func:`songsheets.render.ghostscript.page_count`
        """
        # Arrange
        _stub(monkeypatch, _Calls(stdout="0"))

        # Act & Assert
        with pytest.raises(RenderFailedError, match="no pages"):
            page_count(pdf)

    def test_the_pdf_is_copied_into_the_work_folder_and_only_that_is_permitted(
        self, pdf: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When page_count runs, it should let Ghostscript read only a copy in its work folder.

        Function under test: :func:`songsheets.render.ghostscript.page_count`
        """
        # Arrange: a ";" in the PDF's folder splits --permit-file-read, so it must not be used.
        seen: dict[str, bytes] = {}

        def write(work: Path) -> None:
            seen["copy"] = (work / "in.pdf").read_bytes()

        calls = _stub(monkeypatch, _Calls(write=write))

        # Act
        count = page_count(pdf)

        # Assert
        assert count == 1
        assert seen["copy"] == b"%PDF-lorem"
        assert not any(str(pdf.parent) in argument for argument in calls.args[0])
        assert not any(pdf.parent.as_posix() in argument for argument in calls.args[0])

    def test_ghostscript_runs_with_its_temporary_folder_inside_the_work_folder(
        self, pdf: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When page_count runs, it should give Ghostscript a temp_dir that it then removes.

        Function under test: :func:`songsheets.render.ghostscript.page_count`
        """
        # Arrange
        temp = tmp_path / "temp"
        temp.mkdir()
        monkeypatch.setattr(tempfile, "tempdir", str(temp))
        calls = _stub(monkeypatch, _Calls())

        # Act
        page_count(pdf)

        # Assert
        [temp_dir] = calls.temp_dirs
        assert temp_dir is not None
        assert temp_dir.parent == temp
        assert temp_dir.name.startswith("songsheets-render-")
        assert not temp_dir.exists()

    def test_a_work_folder_that_will_not_go_does_not_hide_the_count(
        self, pdf: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """When the work folder cannot be removed, page_count should still return the count.

        Function under test: :func:`songsheets.render.ghostscript.page_count`
        """
        # Arrange
        calls = _stub(monkeypatch, _Calls())
        real_rmtree = shutil.rmtree

        def refuse(*_args: object, **_kwargs: object) -> None:
            raise PermissionError("locked")

        monkeypatch.setattr("songsheets.render.process._REMOVE_RETRY_S", 0.0)
        monkeypatch.setattr(shutil, "rmtree", refuse)

        # Act
        try:
            with caplog.at_level(logging.WARNING, logger="songsheets.render"):
                count = page_count(pdf)
        finally:
            monkeypatch.undo()
            for left in calls.temp_dirs:
                if left is not None:
                    real_rmtree(left, ignore_errors=True)

        # Assert
        assert count == 1
        assert "work-folder-left" in [record.message for record in caplog.records]


class TestPageImages:
    """Tests of page_images with a stubbed process."""

    def test_exactly_the_counted_images_are_accepted(
        self, pdf: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When Ghostscript writes one image per counted page, page_images should copy them.

        Function under test: :func:`songsheets.render.ghostscript.page_images`
        """
        # Arrange
        monkeypatch.setattr(ghostscript, "page_count", lambda _pdf, **_: 2)
        _stub(monkeypatch, _Calls(write=_write_images(1, 2)))
        out_dir = tmp_path / "out"
        out_dir.mkdir()

        # Act
        images = page_images(pdf, out_dir, dpi=20)

        # Assert
        assert [image.name for image in images] == ["lorem-1.png", "lorem-2.png"]

    @pytest.mark.parametrize(
        ("counted", "written"),
        [(2, (1,)), (1, (1, 2)), (3, (1, 3))],
        ids=["one too few", "one too many", "a gap"],
    )
    def test_a_wrong_number_of_images_is_a_failure(
        self,
        pdf: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        counted: int,
        written: tuple[int, ...],
    ) -> None:
        """When Ghostscript writes other than the counted images, page_images should raise.

        Function under test: :func:`songsheets.render.ghostscript.page_images`
        """
        # Arrange
        monkeypatch.setattr(ghostscript, "page_count", lambda _pdf, **_: counted)
        _stub(monkeypatch, _Calls(write=_write_images(*written)))
        out_dir = tmp_path / "out"
        out_dir.mkdir()

        # Act
        with pytest.raises(RenderFailedError, match="exactly"):
            page_images(pdf, out_dir, dpi=20)

        # Assert
        assert list(out_dir.iterdir()) == []


class TestCheckImageDpi:
    """Tests of check_image_dpi."""

    @pytest.mark.parametrize("dpi", [10, 50, 600])
    def test_a_resolution_in_range_is_accepted(self, dpi: int) -> None:
        """When the resolution is 10 to 600, check_image_dpi should return.

        Function under test: :func:`songsheets.render.ghostscript.check_image_dpi`
        """
        check_image_dpi(dpi)

    @pytest.mark.parametrize(
        ("dpi", "error"),
        [
            ("50", TypeError),
            (50.0, TypeError),
            (True, TypeError),
            (9, ValueError),
            (601, ValueError),
        ],
    )
    def test_a_bad_resolution_is_refused(self, dpi: object, error: type[Exception]) -> None:
        """When the resolution is not an int or is out of range, check_image_dpi should raise.

        Function under test: :func:`songsheets.render.ghostscript.check_image_dpi`
        """
        with pytest.raises(error, match="dpi"):
            check_image_dpi(dpi)  # type: ignore[arg-type]
