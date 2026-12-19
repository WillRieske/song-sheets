"""Unit tests for songsheets.render.onlyoffice, with the converter's process stubbed out."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from xml.etree import ElementTree

import pytest

from songsheets.render import onlyoffice
from songsheets.render.errors import ProgramMissingError, RenderFailedError, RenderTimeoutError
from songsheets.render.onlyoffice import fonts_folder, onlyoffice_to_pdf, params_xml
from songsheets.render.process import Finished


class _FakeX2t:
    """A stand-in for ``run_limited``: reads the parameter file, writes the PDF it names."""

    def __init__(
        self,
        *,
        write_pdf: bool = True,
        raises: Exception | None = None,
        before_return: Callable[[], None] | None = None,
    ) -> None:
        self.write_pdf = write_pdf
        self.raises = raises
        self.before_return = before_return
        self.calls = 0
        self.timeout_s = 0.0
        self.temp_dir: Path | None = None
        self.temp_dir_existed = False
        self.work: Path | None = None

    def __call__(
        self,
        program: str,
        args: Sequence[str],
        *,
        timeout_s: float,
        cwd: Path | None = None,
        temp_dir: Path | None = None,
    ) -> Finished:
        self.calls += 1
        self.timeout_s = timeout_s
        self.temp_dir = temp_dir
        self.temp_dir_existed = temp_dir is not None and temp_dir.is_dir()
        params = Path(args[1])
        self.work = params.parent
        if self.raises is not None:
            raise self.raises
        if self.write_pdf:
            made = ElementTree.parse(params).getroot().findtext("m_sFileTo")
            Path(str(made)).write_bytes(b"%PDF-lorem")
        if self.before_return is not None:
            self.before_return()
        return Finished("", "", 0.0)


@pytest.fixture
def installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point OnlyOffice at a stand-in converter file and a font index; return a .docx to use."""
    converter = tmp_path / "x2t.exe"
    converter.write_bytes(b"")
    monkeypatch.setenv("SONGSHEETS_X2T", str(converter))
    fonts = tmp_path / "appdata" / "ONLYOFFICE" / "DesktopEditors" / "data" / "fonts"
    fonts.mkdir(parents=True)
    (fonts / "AllFonts.js").write_text("", encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    docx_folder = tmp_path / "in"
    docx_folder.mkdir()
    docx = docx_folder / "lorem.docx"
    docx.write_bytes(b"lorem")
    return docx


def _out_folder(tmp_path: Path) -> Path:
    """Make and return an empty output folder."""
    folder = tmp_path / "out"
    folder.mkdir()
    return folder


class TestParamsXml:
    def test_names_the_files_the_format_and_the_fonts(self, tmp_path: Path) -> None:
        """When given the three paths, params_xml should name each and ask for a PDF.

        Function under test: :func:`songsheets.render.onlyoffice.params_xml`
        """
        # Arrange
        source = tmp_path / "in put.docx"
        target = tmp_path / "out.pdf"
        fonts = tmp_path / "fonts"

        # Act
        root = ElementTree.fromstring(params_xml(source, target, fonts))

        # Assert
        assert root.tag == "TaskQueueDataConvert"
        assert root.findtext("m_sFileFrom") == str(source)
        assert root.findtext("m_sFileTo") == str(target)
        assert root.findtext("m_nFormatTo") == "513"
        assert root.findtext("m_sFontDir") == str(fonts)
        assert root.findtext("m_sAllFontsPath") == str(fonts / "AllFonts.js")

    def test_escapes_a_path_with_an_ampersand(self, tmp_path: Path) -> None:
        """When a path holds an ampersand, params_xml should still be well-formed XML.

        Function under test: :func:`songsheets.render.onlyoffice.params_xml`
        """
        # Arrange
        source = tmp_path / "Lorem & Ipsum" / "in.docx"

        # Act
        root = ElementTree.fromstring(params_xml(source, tmp_path / "out.pdf", tmp_path))

        # Assert
        assert root.findtext("m_sFileFrom") == str(source)


class TestFontsFolder:
    """Tests of :func:`songsheets.render.onlyoffice.fonts_folder`."""

    def test_finds_the_font_index_under_local_app_data(self, tmp_path: Path) -> None:
        """When the font index exists, fonts_folder should return the folder that holds it.

        Function under test: :func:`songsheets.render.onlyoffice.fonts_folder`
        """
        # Arrange
        folder = tmp_path / "ONLYOFFICE" / "DesktopEditors" / "data" / "fonts"
        folder.mkdir(parents=True)
        (folder / "AllFonts.js").write_text("", encoding="utf-8")

        # Act
        found = fonts_folder({"LOCALAPPDATA": str(tmp_path)})

        # Assert
        assert found == folder

    def test_a_missing_font_index_says_to_open_onlyoffice_once(self, tmp_path: Path) -> None:
        """When there is no font index, fonts_folder should raise ProgramMissingError.

        Function under test: :func:`songsheets.render.onlyoffice.fonts_folder`
        """
        # Arrange & Act & Assert
        with pytest.raises(ProgramMissingError, match="Open OnlyOffice once"):
            fonts_folder({"LOCALAPPDATA": str(tmp_path)})


class TestFontsFolderEnvironment:
    """Tests of :func:`songsheets.render.onlyoffice.fonts_folder` and ``LOCALAPPDATA``."""

    @pytest.mark.parametrize(
        "environ",
        [
            pytest.param({}, id="unset"),
            pytest.param({"LOCALAPPDATA": ""}, id="empty"),
            pytest.param({"LOCALAPPDATA": "appdata"}, id="not a full path"),
        ],
    )
    def test_a_local_app_data_that_is_not_a_full_path_is_refused(
        self, environ: dict[str, str]
    ) -> None:
        """When LOCALAPPDATA is unset, empty or relative, fonts_folder should say it is not set.

        Nothing is looked up from the current folder.

        Function under test: :func:`songsheets.render.onlyoffice.fonts_folder`
        """
        # Arrange & Act & Assert
        with pytest.raises(ProgramMissingError, match=r"LOCALAPPDATA.*is not set"):
            fonts_folder(environ)


class TestOnlyofficeToPdf:
    """Tests of :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`."""

    def test_writes_the_pdf_and_leaves_the_input_folder_alone(
        self, tmp_path: Path, installed: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the converter makes a PDF, onlyoffice_to_pdf should copy it to out_dir.

        Function under test: :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`
        """
        # Arrange
        fake = _FakeX2t()
        monkeypatch.setattr(onlyoffice, "run_limited", fake)
        out_dir = _out_folder(tmp_path)

        # Act
        pdf = onlyoffice_to_pdf(installed, out_dir)

        # Assert
        assert pdf == out_dir / "lorem.pdf"
        assert pdf.read_bytes() == b"%PDF-lorem"
        assert [path.name for path in installed.parent.iterdir()] == ["lorem.docx"]
        assert fake.work is not None
        assert not fake.work.exists()
        assert fake.temp_dir_existed
        assert fake.temp_dir is not None
        assert fake.temp_dir.parent == fake.work

    def test_passes_the_time_limit_on(
        self, tmp_path: Path, installed: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When given timeout_s, onlyoffice_to_pdf should hand it to the process runner.

        Function under test: :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`
        """
        # Arrange
        fake = _FakeX2t()
        monkeypatch.setattr(onlyoffice, "run_limited", fake)

        # Act
        onlyoffice_to_pdf(installed, _out_folder(tmp_path), timeout_s=1.0)

        # Assert
        assert fake.timeout_s == 1.0

    def test_an_existing_target_is_refused_and_kept(
        self, tmp_path: Path, installed: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the target exists, onlyoffice_to_pdf should raise FileExistsError, run nothing.

        Function under test: :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`
        """
        # Arrange
        fake = _FakeX2t()
        monkeypatch.setattr(onlyoffice, "run_limited", fake)
        out_dir = _out_folder(tmp_path)
        existing = out_dir / "lorem.pdf"
        existing.write_bytes(b"dolor")

        # Act
        with pytest.raises(FileExistsError):
            onlyoffice_to_pdf(installed, out_dir)

        # Assert
        assert existing.read_bytes() == b"dolor"
        assert fake.calls == 0

    def test_a_target_that_appears_during_the_run_is_not_overwritten(
        self, tmp_path: Path, installed: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the target appears after the first check, onlyoffice_to_pdf should keep it.

        Function under test: :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`
        """
        # Arrange
        out_dir = _out_folder(tmp_path)
        appeared = out_dir / "lorem.pdf"

        def appear() -> None:
            appeared.write_bytes(b"dolor")

        fake = _FakeX2t(before_return=appear)

        monkeypatch.setattr(onlyoffice, "run_limited", fake)

        # Act
        with pytest.raises(FileExistsError):
            onlyoffice_to_pdf(installed, out_dir)

        # Assert
        assert appeared.read_bytes() == b"dolor"

    def test_no_pdf_made_is_a_render_failure(
        self, tmp_path: Path, installed: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the converter exits 0 but writes no PDF, onlyoffice_to_pdf should raise.

        Function under test: :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`
        """
        # Arrange
        monkeypatch.setattr(onlyoffice, "run_limited", _FakeX2t(write_pdf=False))
        out_dir = _out_folder(tmp_path)

        # Act
        with pytest.raises(RenderFailedError, match=r"wrote no PDF for lorem\.docx"):
            onlyoffice_to_pdf(installed, out_dir)

        # Assert
        assert list(out_dir.iterdir()) == []

    def test_a_timeout_leaves_nothing_behind(
        self, tmp_path: Path, installed: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the converter runs too long, onlyoffice_to_pdf should raise and leave no files.

        Function under test: :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`
        """
        # Arrange
        fake = _FakeX2t(raises=RenderTimeoutError("OnlyOffice", 1.0))
        monkeypatch.setattr(onlyoffice, "run_limited", fake)
        out_dir = _out_folder(tmp_path)

        # Act
        with pytest.raises(RenderTimeoutError):
            onlyoffice_to_pdf(installed, out_dir, timeout_s=1.0)

        # Assert
        assert list(out_dir.iterdir()) == []
        assert fake.work is not None
        assert not fake.work.exists()
        assert [path.name for path in installed.parent.iterdir()] == ["lorem.docx"]

    def test_a_missing_input_is_refused(self, tmp_path: Path) -> None:
        """When the .docx does not exist, onlyoffice_to_pdf should raise FileNotFoundError.

        Function under test: :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`
        """
        # Arrange
        out_dir = _out_folder(tmp_path)

        # Act & Assert
        with pytest.raises(FileNotFoundError):
            onlyoffice_to_pdf(tmp_path / "missing.docx", out_dir)

    @pytest.mark.parametrize("missing", ["converter", "font index"])
    def test_a_program_that_is_missing_runs_nothing_and_leaves_no_file(
        self, tmp_path: Path, installed: Path, monkeypatch: pytest.MonkeyPatch, missing: str
    ) -> None:
        """When x2t.exe or the font index is missing, onlyoffice_to_pdf should run nothing.

        Function under test: :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`
        """
        # Arrange
        fake = _FakeX2t()
        monkeypatch.setattr(onlyoffice, "run_limited", fake)
        out_dir = _out_folder(tmp_path)
        if missing == "converter":
            monkeypatch.setenv("SONGSHEETS_X2T", str(tmp_path / "gone" / "x2t.exe"))
        else:
            index = tmp_path / "appdata" / "ONLYOFFICE" / "DesktopEditors" / "data" / "fonts"
            (index / "AllFonts.js").unlink()

        # Act
        with pytest.raises(ProgramMissingError):
            onlyoffice_to_pdf(installed, out_dir)

        # Assert
        assert fake.calls == 0
        assert list(out_dir.iterdir()) == []

    def test_an_output_folder_that_is_not_there_is_refused(
        self, tmp_path: Path, installed: Path
    ) -> None:
        """When out_dir is not a folder, onlyoffice_to_pdf should raise NotADirectoryError.

        Function under test: :func:`songsheets.render.onlyoffice.onlyoffice_to_pdf`
        """
        # Arrange & Act & Assert
        with pytest.raises(NotADirectoryError, match="is not a folder"):
            onlyoffice_to_pdf(installed, tmp_path / "missing")
