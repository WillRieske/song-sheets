"""Unit tests for songsheets.render.render, with the programs it runs stubbed out."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

import songsheets.render as render_package
from songsheets.render import Engine, RenderFailedError, render

SOURCE = Path("lorem.docx")


def _no_program(*_args: object, **_kwargs: object) -> None:
    """Fail the test: a program was started that the case says must not run."""
    raise AssertionError("a program was started")


class TestRenderChecksFirst:
    """render refuses a bad request before it starts LibreOffice."""

    @pytest.mark.parametrize(
        ("dpi", "error"), [(9, ValueError), (601, ValueError), (50.0, TypeError)]
    )
    def test_a_bad_image_resolution_is_refused_before_converting(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, dpi: object, error: type[Exception]
    ) -> None:
        """When image_dpi is out of range or not an int, render should raise before converting.

        Function under test: :func:`songsheets.render.render`
        """
        # Arrange
        monkeypatch.setattr(render_package, "convert", _no_program)

        # Act & Assert
        with pytest.raises(error, match="dpi"):
            render(SOURCE, tmp_path, image_dpi=dpi)  # type: ignore[arg-type]


class TestRenderCleanup:
    """Tests of how render removes its PDF when a later step fails."""

    def test_a_pdf_that_cannot_be_removed_does_not_hide_the_failure(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """When the PDF cannot be removed, render should log it and raise the original error.

        Function under test: :func:`songsheets.render.render`
        """
        # Arrange
        pdf = tmp_path / "lorem.pdf"
        pdf.write_bytes(b"%PDF-lorem")
        monkeypatch.setattr(render_package, "convert", lambda *_a, **_k: pdf)

        def failing_count(_pdf: Path, **_kwargs: object) -> int:
            raise RenderFailedError("Ghostscript", 1, "lorem")

        def locked_unlink(self: Path, missing_ok: bool = False) -> None:
            raise PermissionError("locked")

        monkeypatch.setattr(render_package, "page_count", failing_count)
        monkeypatch.setattr(Path, "unlink", locked_unlink)

        # Act
        with (
            caplog.at_level(logging.WARNING, logger="songsheets.render"),
            pytest.raises(RenderFailedError, match="lorem"),
        ):
            render(SOURCE, tmp_path)

        # Assert
        monkeypatch.undo()
        assert pdf.exists()
        [record] = [r for r in caplog.records if r.message == "pdf-left"]
        assert getattr(record, "pdf", None) == str(pdf)


class TestRenderEngines:
    """Tests of which converter render calls for each engine."""

    def test_the_onlyoffice_engine_converts_with_onlyoffice(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the engine is ONLYOFFICE, render should convert with onlyoffice_to_pdf.

        Function under test: :func:`songsheets.render.render`
        """
        # Arrange
        pdf = tmp_path / "lorem.pdf"
        pdf.write_bytes(b"%PDF-lorem")
        calls: list[tuple[Path, Path]] = []

        def fake_convert(docx: Path, out_dir: Path) -> Path:
            calls.append((docx, out_dir))
            return pdf

        monkeypatch.setattr(render_package, "onlyoffice_to_pdf", fake_convert)
        monkeypatch.setattr(render_package, "convert", _no_program)
        monkeypatch.setattr(render_package, "page_count", lambda _pdf, **_k: 1)
        monkeypatch.setattr(render_package, "characters", lambda _pdf, **_k: ("page",))

        # Act
        rendering = render(SOURCE, tmp_path, engine=Engine.ONLYOFFICE)

        # Assert
        assert calls == [(SOURCE, tmp_path)]
        assert rendering.pdf == pdf
        assert rendering.page_count == 1
