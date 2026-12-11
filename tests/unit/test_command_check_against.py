"""Tests of ``sheets check --against`` and ``--pages``, run through ``cli.main``.

The renderer is replaced in every test (``tests.compare_helpers.drawn`` draws the pages), so
no test starts LibreOffice or Ghostscript.
"""

from __future__ import annotations

import contextlib
import logging
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from songsheets import cli, render
from songsheets.commands import check as check_command
from songsheets.docx_io import read_docx
from songsheets.render import LibreOfficeProfile
from tests.compare_helpers import FINE, SPACE, drawn, last_chord_moved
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
) -> Callable[..., check_command.Drawn]:
    """Return a stand-in for ``draw_file`` that notes each call and draws with the helper.

    It writes one page image when asked for images. It raises ``error`` for every file, or,
    when ``fail_on`` is given, only for that file.
    """

    def draw_file(
        docx: Path, *, profile: object = None, images_to: Path | None = None
    ) -> check_command.Drawn:
        draws.calls.append((docx, images_to, profile))
        if error is not None and fail_on in (None, docx):
            raise error
        if images_to is not None:
            (images_to / f"{docx.stem}-1.png").write_bytes(b"png")
        return check_command.Drawn(1, drawn(read_docx(docx)))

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
    monkeypatch.setattr(check_command, "draw_file", fake_draw(recorded))
    return recorded


@pytest.fixture
def temp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the temporary folder at a folder of the test's own and return it."""
    folder = tmp_path / "temp"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folder))
    return folder


def old_folder(tmp_path: Path) -> Path:
    """Make and return a folder for the file to compare against."""
    folder = tmp_path / "old"
    folder.mkdir()
    return folder


def moved_pair(tmp_path: Path, *, fine: bool = False) -> tuple[Path, Path]:
    """Return a sample sheet and a copy of it in ``old_folder`` whose last chord is moved.

    The copy's chord is a bold space (3.34 pt) further right, or with ``fine`` a 2 pt bold
    space (0.56 pt) further right.
    """
    path = copy_sample(tmp_path, NAME)
    return path, last_chord_moved(path, old_folder(tmp_path) / NAME, fine=fine)


class TestRunAgainst:
    """Tests of ``sheets check <file> --against <other>``."""

    def test_a_copy_is_the_same(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the other file is a copy, it should say the same and return 0, drawing nothing.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        other = copy_sample(old_folder(tmp_path), NAME)

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        out = capsys.readouterr().out.splitlines()
        assert code == 0
        assert out[-2:] == [f"{NAME} against {NAME}:", "the same"]
        assert draws.files == [(path, None)]

    def test_the_same_path_is_the_same_and_drawn_once(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --against names the file itself, it should say the same and draw the file once.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)

        # Act
        code = cli.main(["check", str(path), "--against", str(path)])

        # Assert
        out = capsys.readouterr().out.splitlines()
        assert code == 0
        assert out[-2:] == [f"{NAME} against {NAME}:", "the same"]
        assert draws.files == [(path, None)]

    def test_a_sheet_with_rule_findings_against_its_own_copy_returns_one(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a sheet breaks a rule and is the same as the other file, the status is 1.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        name = "Lorem Ipsum - G (large print).docx"
        path = copy_sample(tmp_path, name)
        other = copy_sample(old_folder(tmp_path), name)

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        out = capsys.readouterr().out.splitlines()
        assert code == 1
        assert out[-2:] == [f"{name} against {name}:", "the same"]
        assert "no rule breaks" not in out

    def test_one_moved_chord_is_reported_and_no_other(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When one chord of the other file sits a space further right, only it is reported.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path, other = moved_pair(tmp_path)

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        out = capsys.readouterr().out.splitlines()
        moved = f"{SPACE / 1000:.2f} pt"
        assert code == 1
        assert out[-4:] == [
            f"{NAME} against {NAME}:",
            f"  line 7 (Lorem ipsum): C moved {moved} left",
            f"  largest move: {moved}",
            "1 chord moved",
        ]
        assert draws.files == [(path, None), (other, None)]

    def test_both_files_are_drawn_with_one_profile_made_once(
        self, tmp_path: Path, draws: Draws
    ) -> None:
        """When two files are compared, they should be drawn with one LibreOffice profile.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path, other = moved_pair(tmp_path)

        # Act
        cli.main(["check", str(path), "--against", str(other)])

        # Assert
        assert len(draws.profiles) == 1
        assert [profile for _, _, profile in draws.calls] == [draws.profiles[0]] * 2

    def test_a_smaller_move_is_counted_and_the_sheet_is_the_same(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a chord moved 0.8 pt or less, it should be counted, not listed, and return 0.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path, other = moved_pair(tmp_path, fine=True)

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        out = capsys.readouterr().out.splitlines()
        assert code == 0
        assert out[-3:] == [
            f"  largest move: {FINE / 1000:.2f} pt",
            "  1 smaller move (0.80 pt or less) not listed; --all lists them",
            "the same",
        ]

    def test_all_lists_the_smaller_move(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --all is given, a move of 0.8 pt or less should be listed too.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path, other = moved_pair(tmp_path, fine=True)

        # Act
        code = cli.main(["check", str(path), "--against", str(other), "--all"])

        # Assert
        out = capsys.readouterr().out.splitlines()
        assert code == 0
        assert out[-3:] == [
            f"  line 7 (Lorem ipsum): C moved {FINE / 1000:.2f} pt left",
            f"  largest move: {FINE / 1000:.2f} pt",
            "the same",
        ]

    def test_all_without_against_is_refused(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --all is given alone, it should say --all needs --against and return 2.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)

        # Act
        code = cli.main(["check", str(path), "--all"])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert captured.err.strip() == "sheets check: --all needs --against <other.docx>"
        assert (captured.out, draws.calls) == ("", [])

    def test_a_lyrics_sheet_is_compared_without_drawing_the_other_file(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a lyrics sheet is compared, only its own page count should need a render.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        name = "Lorem Ipsum - lyrics.docx"
        path = copy_sample(tmp_path, name, "lyrics")
        other = copy_sample(old_folder(tmp_path), name, "congregation")

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        out = capsys.readouterr().out.splitlines()
        assert code == 1
        assert f"{name} against {name}:" in out
        assert out[-1] != "the same"
        assert "line" in out[-1]
        assert draws.files == [(path, None)]

    def test_a_combined_file_is_not_compared(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the file is a combined file, it should say that cannot be compared yet.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, "11-22-26 chords.docx")
        other = copy_sample(old_folder(tmp_path), NAME)

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        assert code == 2
        assert "a combined file cannot be compared yet" in capsys.readouterr().err

    def test_a_missing_other_file_is_named(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the other file is not there, the rules should print and the status be 2.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        other = tmp_path / "old" / NAME

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert captured.out.splitlines()[-1] == "no rule breaks"
        assert f"{other}: could not read the file" in captured.err

    def test_a_file_that_is_not_a_word_file_is_named(
        self, tmp_path: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the other file is not a Word file, the rules should print and the status be 2.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        other = old_folder(tmp_path) / NAME
        other.write_bytes(b"not a zip")

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert captured.out.splitlines()[-1] == "no rule breaks"
        assert str(other) in captured.err

    def test_a_render_failure_is_met_once(
        self,
        tmp_path: Path,
        draws: Draws,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When the render fails, the findings should print, the status be 2, one try made.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path, other = moved_pair(tmp_path)
        failure = render.RenderError("LibreOffice was not found")
        monkeypatch.setattr(check_command, "draw_file", fake_draw(draws, failure))

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert captured.out.splitlines()[-1] == "no rule breaks"
        assert "the page count needs a rendered file: LibreOffice was not found" in captured.err
        assert draws.files == [(path, None)]

    def test_a_render_failure_of_the_other_file_alone(
        self,
        tmp_path: Path,
        draws: Draws,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When only the other file fails to render, the rules print first and the status is 2.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path, other = moved_pair(tmp_path)
        failure = render.RenderError("LibreOffice timed out")
        monkeypatch.setattr(check_command, "draw_file", fake_draw(draws, failure, fail_on=other))

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert captured.out.splitlines()[-1] == "no rule breaks"
        assert (
            f"{other}: the comparison needs the other file drawn: LibreOffice timed out"
            in captured.err
        )
        assert draws.files == [(path, None), (other, None)]

    def test_an_unexpected_error_while_comparing_prints_a_traceback(
        self,
        tmp_path: Path,
        draws: Draws,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When drawing the other file fails unexpectedly, the status is 2 and a traceback prints.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path, other = moved_pair(tmp_path)
        failure = RuntimeError("boom")
        monkeypatch.setattr(check_command, "draw_file", fake_draw(draws, failure, fail_on=other))

        # Act
        code = cli.main(["check", str(path), "--against", str(other)])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert f"{other}: the comparison failed: RuntimeError: boom" in captured.err
        assert "Traceback (most recent call last)" in captured.err

    def test_the_plain_check_does_not_use_the_shared_renderer(
        self, tmp_path: Path, draws: Draws, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When neither option is given, the page count should come from count_pages.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        monkeypatch.setattr(check_command, "count_pages", lambda docx: 1)

        # Act
        code = cli.main(["check", str(path)])

        # Assert
        assert (code, draws.calls) == (0, [])


class TestRunPages:
    """Tests of ``sheets check <file> --pages``."""

    def test_images_go_into_a_new_temporary_folder_that_is_printed(
        self, tmp_path: Path, temp: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --pages is given, the images should be in a new printed temporary folder.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        songs = tmp_path / "song"
        songs.mkdir()
        path = copy_sample(songs, NAME)

        # Act
        code = cli.main(["check", str(path), "--pages"])

        # Assert
        out = capsys.readouterr().out.splitlines()
        folder = Path(out[-1].removeprefix("page images: "))
        assert code == 0
        assert folder.parent == temp
        assert folder.name.startswith(check_command.PAGES_PREFIX)
        assert [image.name for image in folder.iterdir()] == ["Lorem Ipsum - G-1.png"]
        assert list(songs.iterdir()) == [path]
        assert draws.files == [(path, folder)]

    def test_the_other_files_pages_go_into_the_against_folder(
        self, tmp_path: Path, temp: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --pages and --against are given, the other file's pages go in ``against``.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path, other = moved_pair(tmp_path)

        # Act
        code = cli.main(["check", str(path), "--against", str(other), "--pages"])

        # Assert
        out = capsys.readouterr().out.splitlines()
        folder = Path(out[-1].removeprefix("page images: "))
        assert code == 1
        assert sorted(str(image.relative_to(folder)) for image in folder.rglob("*.png")) == [
            "Lorem Ipsum - G-1.png",
            str(Path("against") / "Lorem Ipsum - G-1.png"),
        ]

    def test_a_lyrics_sheet_writes_no_against_folder(
        self, tmp_path: Path, temp: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a lyrics sheet is compared with --pages, the other file is not drawn.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        name = "Lorem Ipsum - lyrics.docx"
        path = copy_sample(tmp_path, name, "lyrics")
        other = copy_sample(old_folder(tmp_path), name, "congregation")

        # Act
        cli.main(["check", str(path), "--against", str(other), "--pages"])

        # Assert
        folder = Path(capsys.readouterr().out.splitlines()[-1].removeprefix("page images: "))
        assert [image.name for image in folder.iterdir()] == ["Lorem Ipsum - lyrics-1.png"]

    def test_the_folder_is_kept_and_printed_when_the_other_file_is_missing(
        self, tmp_path: Path, temp: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the other file is missing, the sheet's image should still be kept and printed.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        other = tmp_path / "old" / NAME

        # Act
        code = cli.main(["check", str(path), "--against", str(other), "--pages"])

        # Assert
        out = capsys.readouterr().out.splitlines()
        folder = Path(out[-1].removeprefix("page images: "))
        assert code == 2
        assert [image.name for image in folder.iterdir()] == ["Lorem Ipsum - G-1.png"]

    def test_the_folder_is_kept_and_printed_for_a_combined_file(
        self, tmp_path: Path, temp: Path, draws: Draws, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a combined file cannot be compared, its image should still be kept and printed.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, "11-22-26 chords.docx")
        other = copy_sample(old_folder(tmp_path), NAME)

        # Act
        code = cli.main(["check", str(path), "--against", str(other), "--pages"])

        # Assert
        out = capsys.readouterr().out.splitlines()
        folder = Path(out[-1].removeprefix("page images: "))
        assert code == 2
        assert [image.name for image in folder.iterdir()] == ["11-22-26 chords-1.png"]

    def test_no_folder_is_left_when_the_render_fails(
        self,
        tmp_path: Path,
        temp: Path,
        draws: Draws,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When the render fails, the status should be 2 and no page folder left behind.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)
        failure = render.RenderError("LibreOffice was not found")
        monkeypatch.setattr(check_command, "draw_file", fake_draw(draws, failure))

        # Act
        code = cli.main(["check", str(path), "--pages"])

        # Assert
        assert code == 2
        assert "page images:" not in capsys.readouterr().out
        assert not [f for f in temp.iterdir() if f.name.startswith(check_command.PAGES_PREFIX)]

    def test_a_folder_that_cannot_be_made_is_a_failure_to_check(
        self,
        tmp_path: Path,
        draws: Draws,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When the page images folder cannot be made, the status should be 2 with the reason.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        path = copy_sample(tmp_path, NAME)

        def no_folder(prefix: str) -> str:
            raise OSError("the disk is full")

        monkeypatch.setattr(tempfile, "mkdtemp", no_folder)

        # Act
        code = cli.main(["check", str(path), "--pages"])

        # Assert
        captured = capsys.readouterr()
        assert code == 2
        assert captured.err.strip() == (
            "sheets check: could not make a folder for the page images: the disk is full"
        )
        assert (captured.out, draws.calls) == ("", [])


class TestDrawFile:
    """Tests of :func:`songsheets.commands.check.draw_file`."""

    def test_renders_once_and_writes_images_where_asked(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When images are asked for, draw_file should render once and write them there.

        The profile it is given reaches the render, and the render's work folder is outside
        the test's folder and gone afterward.

        Function under test: :func:`songsheets.commands.check.draw_file`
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
        result = check_command.draw_file(path, profile=profile, images_to=images)

        # Assert
        assert result == check_command.Drawn(1, pages)
        assert seen == [
            ("render", profile),
            ("images", ("Lorem Ipsum - G.pdf", images, check_command.PAGES_DPI)),
        ]
        assert tmp_path not in work[0].parents
        assert not work[0].exists()

    def test_no_images_are_written_unless_asked(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When no image folder is given, draw_file should not call page_images.

        Function under test: :func:`songsheets.commands.check.draw_file`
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
        result = check_command.draw_file(path)

        # Assert
        assert result == check_command.Drawn(2, ())


class TestDrawings:
    """Tests of :class:`songsheets.commands.check._Drawings`."""

    def test_a_file_that_failed_is_drawn_once_and_the_same_error_is_raised_again(
        self, draws: Draws, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a file's draw failed, asking for it again should raise the error, not retry.

        Function under test: :meth:`songsheets.commands.check._Drawings.draw`
        """
        # Arrange
        failure = render.RenderError("LibreOffice was not found")
        monkeypatch.setattr(check_command, "draw_file", fake_draw(draws, failure))
        drawings = check_command._Drawings()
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

        Function under test: :meth:`songsheets.commands.check._Drawings.close`
        """

        # Arrange
        @contextlib.contextmanager
        def stuck_profile() -> Iterator[object]:
            yield object()
            raise OSError("the folder is in use")

        monkeypatch.setattr(render, "libreoffice_profile", stuck_profile)
        drawings = check_command._Drawings()
        drawings.draw(copy_sample(tmp_path, NAME))

        # Act
        with caplog.at_level(logging.WARNING):
            drawings.close()

        # Assert
        assert [record.getMessage() for record in caplog.records] == ["profile-folder-left"]
