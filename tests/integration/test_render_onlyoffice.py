"""Tests that run OnlyOffice's converter on a real file (local: OnlyOffice must be installed)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from songsheets import render
from songsheets.render import Engine
from songsheets.render.onlyoffice import onlyoffice_to_pdf
from songsheets.render.programs import ONLYOFFICE, find_program
from tests.integration.render_helpers import KEYED_SAMPLE

pytestmark = [pytest.mark.local, pytest.mark.xdist_group(name="render")]


class TestFindProgram:
    def test_onlyoffice_is_found(self) -> None:
        """When OnlyOffice Desktop Editors is installed, find_program should find x2t.exe.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        assert find_program(ONLYOFFICE).name == "x2t.exe"


class TestRenderWithOnlyOffice:
    def test_draws_the_keyed_sample_on_one_page(self, tmp_path: Path) -> None:
        """When the engine is OnlyOffice, render should return the sample's one page.

        Function under test: :func:`songsheets.render.render`
        """
        # Arrange & Act
        rendering = render.render(KEYED_SAMPLE, tmp_path, engine=Engine.ONLYOFFICE)

        # Assert
        assert rendering.page_count == 1
        assert rendering.pdf.is_file()

    def test_leaves_nothing_new_next_to_the_input(self, tmp_path: Path) -> None:
        """When a .docx is converted, onlyoffice_to_pdf should write only the PDF in out_dir.

        Function under test: :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`
        """
        # Arrange
        source_dir = tmp_path / "in"
        source_dir.mkdir()
        source = source_dir / KEYED_SAMPLE.name
        shutil.copyfile(KEYED_SAMPLE, source)
        out_dir = tmp_path / "out"
        out_dir.mkdir()

        # Act
        pdf = onlyoffice_to_pdf(source, out_dir)

        # Assert
        assert pdf.read_bytes().startswith(b"%PDF-")
        assert [path.name for path in source_dir.iterdir()] == [KEYED_SAMPLE.name]
        assert list(out_dir.iterdir()) == [pdf]
