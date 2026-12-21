"""Tests of ``sheets check`` (:mod:`songsheets.commands.check`), run through ``cli.main``.

The renderer is replaced in every test, so no test starts LibreOffice or Ghostscript.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from songsheets import cli, render
from songsheets.commands import check as check_command
from songsheets.render import process
from tests.docx_helpers import copy_sample


def pages(count: int) -> Callable[[Path], int]:
    """Return a page counter that always says ``count``."""

    def counter(path: Path) -> int:
        return count

    return counter


def raising(error: BaseException) -> Callable[[Path], int]:
    """Return a page counter that raises ``error``."""

    def counter(path: Path) -> int:
        raise error

    return counter


def sample(tmp_path: Path, name: str = "Lorem Ipsum - G.docx") -> Path:
    """Copy the keyed Lorem sample into ``tmp_path`` under ``name`` and return its path."""
    return copy_sample(tmp_path, name)


class TestCountPages:
    """Tests of :func:`songsheets.commands.check.count_pages`."""

    def test_renders_in_a_temporary_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a sheet is counted, count_pages should render it in a folder it then removes.

        Function under test: :func:`songsheets.commands.check.count_pages`
        """
        # Arrange
        path = sample(tmp_path)
        folders: list[Path] = []

        def fake_convert(
            source: Path,
            out_dir: Path,
            extension: str,
            *,
            profile: object = None,
            timeout_s: float = 150.0,
        ) -> Path:
            folders.append(out_dir)
            pdf = out_dir / f"{source.stem}.{extension}"
            pdf.write_bytes(b"%PDF-1.7")
            return pdf

        def fake_page_count(pdf: Path) -> int:
            return 3 if pdf.is_file() else 0

        monkeypatch.setattr(render, "convert", fake_convert)
        monkeypatch.setattr(render, "page_count", fake_page_count)

        # Act
        count = check_command.count_pages(path)

        # Assert
        assert count == 3
        assert len(folders) == 1
        assert folders[0].parent != tmp_path
        assert not folders[0].exists()
        assert sorted(tmp_path.iterdir()) == [path]


class TestCountPagesCleanup:
    """Tests of :func:`songsheets.commands.check.count_pages` when the folder will not go."""

    @staticmethod
    def _held_folder(tmp_path: Path) -> Callable[[], contextlib.AbstractContextManager[Path]]:
        """Return a stand-in for ``work_folder`` whose cleanup fails when nothing else did.

        As the real one, it lets an exception from the body out unchanged.
        """

        @contextlib.contextmanager
        def folder() -> Iterator[Path]:
            work = tmp_path / "held"
            work.mkdir()
            yield work
            raise OSError("a file in the folder is still open")

        return folder

    @staticmethod
    def _stub_render(monkeypatch: pytest.MonkeyPatch, *, fail: bool) -> None:
        """Replace the renderer: ``convert`` writes a PDF, or raises ``RenderError``."""

        def fake_convert(source: Path, out_dir: Path, extension: str, **kwargs: object) -> Path:
            if fail:
                raise render.RenderError("LibreOffice was not found")
            pdf = out_dir / f"{source.stem}.{extension}"
            pdf.write_bytes(b"%PDF-1.7")
            return pdf

        monkeypatch.setattr(render, "convert", fake_convert)
        monkeypatch.setattr(render, "page_count", lambda pdf: 3)

    def test_uses_the_render_work_folder(self) -> None:
        """When the command is loaded, it should use the folder helper render uses.

        Function under test: :func:`songsheets.commands.check.count_pages`
        """
        # Assert
        assert check_command.count_pages.__globals__["work_folder"] is process.work_folder

    def test_good_count_survives_a_cleanup_failure(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the pages were counted and the folder will not go, the count should be returned.

        Function under test: :func:`songsheets.commands.check.count_pages`
        """
        # Arrange
        monkeypatch.setattr(check_command, "work_folder", self._held_folder(tmp_path))
        self._stub_render(monkeypatch, fail=False)

        # Act
        count = check_command.count_pages(sample(tmp_path))

        # Assert
        assert count == 3

    def test_render_error_is_not_hidden_by_a_cleanup_failure(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the render fails and the folder will not go, the render error should come out.

        Function under test: :func:`songsheets.commands.check.count_pages`
        """
        # Arrange
        monkeypatch.setattr(check_command, "work_folder", self._held_folder(tmp_path))
        self._stub_render(monkeypatch, fail=True)

        # Act & Assert
        with pytest.raises(render.RenderError, match="LibreOffice was not found"):
            check_command.count_pages(sample(tmp_path))


class TestCountPagesErrors:
    """Tests of :func:`songsheets.commands.check.count_pages` when the work itself fails."""

    def test_error_from_convert_is_not_swallowed(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the render fails with an OSError, count_pages should let it out.

        Function under test: :func:`songsheets.commands.check.count_pages`
        """

        # Arrange
        def fake_convert(source: Path, out_dir: Path, extension: str, **kwargs: object) -> Path:
            raise OSError("disk full")

        monkeypatch.setattr(render, "convert", fake_convert)

        # Act & Assert
        with pytest.raises(OSError, match="disk full"):
            check_command.count_pages(sample(tmp_path))

    def test_error_from_the_work_folder_is_not_swallowed(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the work folder cannot be made, count_pages should let the OSError out.

        Function under test: :func:`songsheets.commands.check.count_pages`
        """

        # Arrange
        @contextlib.contextmanager
        def folder() -> Iterator[Path]:
            raise OSError("no temporary folder")
            yield tmp_path

        monkeypatch.setattr(check_command, "work_folder", folder)

        # Act & Assert
        with pytest.raises(OSError, match="no temporary folder"):
            check_command.count_pages(sample(tmp_path))


class TestRun:
    """Tests of ``sheets check``'s result and output, run through :func:`songsheets.cli.main`."""

    def test_clean_sheet(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a clean chart is checked, it should print its kind and pages and return 0.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = sample(tmp_path)
        monkeypatch.setattr(check_command, "count_pages", pages(1))

        # Act
        code = cli.main(["check", str(path)])

        # Assert
        out = capsys.readouterr().out.splitlines()
        assert (code, out) == (
            0,
            [
                "Lorem Ipsum - G.docx: checked as a keyed chart in G, from the file name",
                "pages: 1",
                "no rule breaks",
            ],
        )

    def test_plain_lyrics_beside_ppt_lyrics(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a plain - lyrics sheet sits beside a PPT lyrics one, it is checked as congregation.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        (tmp_path / "Lorem - PPT lyrics.docx").write_bytes(b"")
        path = copy_sample(tmp_path, "Lorem - lyrics.docx", "congregation")
        monkeypatch.setattr(check_command, "count_pages", pages(1))

        # Act
        code = cli.main(["check", str(path)])

        # Assert
        out = capsys.readouterr().out.splitlines()
        assert (code, out) == (
            0,
            [
                "Lorem - lyrics.docx: checked as a congregation lyrics sheet, "
                "from the file name and the PPT lyrics sheet beside it",
                "pages: 1",
                "no rule breaks",
            ],
        )

    def test_rule_breaks(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the chart runs to two pages, it should list the break and return 1.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = sample(tmp_path)
        monkeypatch.setattr(check_command, "count_pages", pages(2))

        # Act
        code = cli.main(["check", str(path)])

        # Assert
        out = capsys.readouterr().out.splitlines()
        assert code == 1
        assert out[-2:] == [
            "  file: 2 pages; a chart is one page (rules 2.8 item 1)",
            "1 rule break",
        ]

    @pytest.mark.parametrize(
        ("name", "make", "message"),
        [
            ("Lorem Ipsum - G.docx", False, "no such file"),
            ("Lorem Ipsum.docx", True, "not known from the name"),
        ],
    )
    def test_cannot_check(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        name: str,
        make: bool,
        message: str,
    ) -> None:
        """When the file is missing or its name gives no kind, it should say so and return 2.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = sample(tmp_path, name) if make else tmp_path / name
        monkeypatch.setattr(check_command, "count_pages", pages(1))

        # Act
        code = cli.main(["check", str(path)])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert captured.out == ""
        assert captured.err.startswith("sheets check: ")
        assert str(path) in captured.err
        assert message in captured.err

    @pytest.mark.parametrize(
        ("name", "last_line"),
        [
            ("Lorem Ipsum - G.docx", "no rule breaks"),
            ("Lorem Ipsum - G (large print).docx", "rule breaks"),
        ],
        ids=["clean", "breaks"],
    )
    @pytest.mark.parametrize(
        "error",
        [render.RenderError("LibreOffice was not found"), OSError("LibreOffice was not found")],
        ids=["render error", "disk failure"],
    )
    def test_no_renderer(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        name: str,
        last_line: str,
        error: Exception,
    ) -> None:
        """When the page count fails, it should print the findings, then the error, return 2.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = sample(tmp_path, name)
        monkeypatch.setattr(check_command, "count_pages", raising(error))

        # Act
        code = cli.main(["check", str(path)])

        # Assert
        captured = capsys.readouterr()
        out = captured.out.splitlines()
        assert code == 2
        assert out[0].startswith(f"{name}: checked as a ")
        assert not any(text.startswith("pages:") for text in out)
        assert out[-1].endswith(last_line)
        assert captured.err.startswith("sheets check: ")
        assert str(path) in captured.err
        assert "LibreOffice was not found" in captured.err
        assert len(captured.err.splitlines()) == 1

    def test_unusable_page_count(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the page count is under 1, it should name the file and return 2.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = sample(tmp_path)
        monkeypatch.setattr(check_command, "count_pages", pages(0))

        # Act
        code = cli.main(["check", str(path)])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert captured.out == ""
        assert captured.err.startswith("sheets check: ")
        assert str(path) in captured.err
        assert "the check could not run" in captured.err

    @pytest.mark.parametrize(
        "error", [RuntimeError("boom"), TypeError("boom")], ids=["RuntimeError", "TypeError"]
    )
    def test_unexpected_error(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        error: Exception,
    ) -> None:
        """When the check fails in a way nobody expected, it should say so, show why, return 2.

        Status 1 would read as rule breaks found.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = sample(tmp_path)
        monkeypatch.setattr(check_command, "count_pages", raising(error))

        # Act
        code = cli.main(["check", str(path)])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert captured.out == ""
        assert captured.err.splitlines()[0] == (
            f"sheets check: {path}: the check failed: {type(error).__name__}: boom"
        )
        assert "Traceback (most recent call last)" in captured.err

    def test_interrupt_passes_through(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the user interrupts the check, it should not be caught as a failure.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = sample(tmp_path)
        monkeypatch.setattr(check_command, "count_pages", raising(KeyboardInterrupt()))

        # Act & Assert
        with pytest.raises(KeyboardInterrupt):
            cli.main(["check", str(path)])


class TestCli:
    """Tests of how ``check`` is registered and its arguments read (:mod:`songsheets.cli`)."""

    def test_registered(self) -> None:
        """When the command list is read, it should hold check.

        Function under test: :data:`songsheets.cli.COMMANDS`
        """
        # Act
        names = [command.name for command in cli.COMMANDS]

        # Assert
        assert "check" in names

    def test_no_file_argument(self, capsys: pytest.CaptureFixture[str]) -> None:
        """When no file is named, it should stop with argparse's usage error, status 2.

        Function under test: :func:`songsheets.cli.main`
        """
        # Act
        with pytest.raises(SystemExit) as caught:
            cli.main(["check"])

        # Assert
        assert caught.value.code == 2
        assert "<file.docx>" in capsys.readouterr().err
