"""Tests for songsheets.render.word, with a stand-in for Word that never starts Word."""

from __future__ import annotations

import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from songsheets.render import word
from songsheets.render.errors import (
    ProgramMissingError,
    RenderFailedError,
    RenderTimeoutError,
    WordLeftRunningWarning,
)
from songsheets.render.process import pid_alive, run_limited
from songsheets.render.programs import POWERSHELL, find_program
from songsheets.render.word import WordHost, word_to_pdf
from tests.integration.render_helpers import (
    FAKE_WORD,
    KEYED_SAMPLE,
    SLEEPER,
    contained,
    wait_for_gone,
    wait_for_pid,
)

pytestmark = pytest.mark.xdist_group(name="render")

FAKE_PDF = b"%PDF-1.4\n% lorem ipsum stand-in\n"


@pytest.fixture
def host(monkeypatch: pytest.MonkeyPatch) -> WordHost:
    """The stand-in host: fake_word.py run by this Python, with python.exe as Word's name.

    The stray-Word fallback is switched off: the stand-in's processes never have
    ``/Automation`` in their command line, so the real fallback could only find nothing
    here, and the stub keeps a slow hang test from depending on what else runs on the
    machine. The fallback's rules are unit-tested in ``tests/unit/test_render_word.py``.
    """
    monkeypatch.setattr(word, "stray_pids", lambda before, after: [])
    return WordHost(command=(sys.executable, str(FAKE_WORD)), image_name="python.exe")


@pytest.fixture
def fake_word_process(tmp_path: Path) -> Iterator[int]:
    """Start a sleeping stand-in for WINWORD.EXE and yield its id.

    It runs in the test's own kill-on-close job (`contained`), not in the job `run_limited`
    makes, so only `word_to_pdf`'s own stopping can end it during the test.
    """
    pid_file = tmp_path / "fake-word.pid"
    args = [sys.executable, str(SLEEPER), "--seconds", "600", "--pid-file", str(pid_file)]
    with contained(args):
        yield wait_for_pid(pid_file)


def _out(tmp_path: Path) -> Path:
    """Make and return the output folder."""
    folder = tmp_path / "out"
    folder.mkdir()
    return folder


class TestWordToPdf:
    """Tests of word_to_pdf."""

    def test_the_exported_pdf_is_copied_out(
        self, tmp_path: Path, host: WordHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When Word exports, word_to_pdf should copy the PDF to the output folder.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        made = tmp_path / "made.pdf"
        made.write_bytes(FAKE_PDF)
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "export")
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD_PDF", str(made))
        out_dir = _out(tmp_path)

        # Act
        pdf = word_to_pdf(KEYED_SAMPLE, out_dir, host=host)

        # Assert
        assert pdf == out_dir / "lorem-sample-keyed.pdf"
        assert pdf.read_bytes() == FAKE_PDF

    def test_word_that_does_not_answer_is_stopped(
        self,
        tmp_path: Path,
        host: WordHost,
        fake_word_process: int,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """When Word hangs, word_to_pdf should stop at the limit and leave no Word running.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "hang")
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD_PID", str(fake_word_process))
        # A grace longer than the whole test may take: it must not be waited after a limit.
        monkeypatch.setattr(word, "_WORD_QUIT_GRACE_S", 120.0)
        out_dir = _out(tmp_path)
        started = time.monotonic()

        # Act
        with pytest.raises(RenderTimeoutError, match="Microsoft Word did not finish within 3"):
            word_to_pdf(KEYED_SAMPLE, out_dir, host=host, timeout_s=3)

        # Assert
        assert time.monotonic() - started < 60
        assert wait_for_gone(fake_word_process)
        assert list(out_dir.iterdir()) == []

    def test_word_left_running_after_an_export_is_stopped(
        self,
        tmp_path: Path,
        host: WordHost,
        fake_word_process: int,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """When Word is still running after the export, word_to_pdf should stop it.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        made = tmp_path / "made.pdf"
        made.write_bytes(FAKE_PDF)
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "export")
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD_PDF", str(made))
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD_PID", str(fake_word_process))
        monkeypatch.setattr(word, "_WORD_QUIT_GRACE_S", 0.5)

        # Act
        word_to_pdf(KEYED_SAMPLE, _out(tmp_path), host=host)

        # Assert
        assert wait_for_gone(fake_word_process)

    def test_a_kept_word_is_left_running_and_reported(
        self,
        tmp_path: Path,
        host: WordHost,
        fake_word_process: int,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """When the script kept Word (it holds another document), word_to_pdf should not stop it.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        made = tmp_path / "made.pdf"
        made.write_bytes(FAKE_PDF)
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "export")
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD_PDF", str(made))
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD_PID", f"keep {fake_word_process}")

        # Act
        with pytest.warns(WordLeftRunningWarning, match=str(fake_word_process)):
            pdf = word_to_pdf(KEYED_SAMPLE, _out(tmp_path), host=host)

        # Assert
        assert pdf.read_bytes() == FAKE_PDF
        assert pid_alive(fake_word_process)

    def test_missing_word_is_reported(
        self, tmp_path: Path, host: WordHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When Word is not installed, word_to_pdf should raise ProgramMissingError.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "missing")

        # Act & Assert
        with pytest.raises(ProgramMissingError, match="Word is optional"):
            word_to_pdf(KEYED_SAMPLE, _out(tmp_path), host=host)

    def test_no_pdf_written_is_a_failure(
        self, tmp_path: Path, host: WordHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When Word exits 0 but writes no PDF, word_to_pdf should raise RenderFailedError.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "nothing")

        # Act & Assert
        with pytest.raises(RenderFailedError, match="wrote no PDF"):
            word_to_pdf(KEYED_SAMPLE, _out(tmp_path), host=host)

    def test_an_existing_target_is_refused_before_word_runs(
        self, tmp_path: Path, host: WordHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the target exists, word_to_pdf should raise FileExistsError and keep it.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange: "hang" would take ten minutes if the host were started.
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "hang")
        out_dir = _out(tmp_path)
        existing = out_dir / "lorem-sample-keyed.pdf"
        existing.write_bytes(b"lorem")

        # Act
        with pytest.raises(FileExistsError):
            word_to_pdf(KEYED_SAMPLE, out_dir, host=host)

        # Assert
        assert existing.read_bytes() == b"lorem"

    def test_word_is_stopped_when_the_script_fails_after_starting_it(
        self,
        tmp_path: Path,
        host: WordHost,
        fake_word_process: int,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """When the script fails after naming Word, word_to_pdf should stop it and fail.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "fail")
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD_PID", str(fake_word_process))
        monkeypatch.setattr(word, "_WORD_QUIT_GRACE_S", 0.5)

        # Act
        with pytest.raises(RenderFailedError, match="stand-in failure"):
            word_to_pdf(KEYED_SAMPLE, _out(tmp_path), host=host)

        # Assert
        assert wait_for_gone(fake_word_process)

    def test_a_single_stray_is_stopped_when_no_pid_file_was_written(
        self,
        tmp_path: Path,
        host: WordHost,
        fake_word_process: int,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """When Word hangs before the pid file, word_to_pdf should stop the one stray found.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "hang-early")
        monkeypatch.setattr(word, "stray_pids", lambda before, after: [fake_word_process])

        # Act & Assert
        with pytest.raises(RenderTimeoutError) as caught:
            word_to_pdf(KEYED_SAMPLE, _out(tmp_path), host=host, timeout_s=3)
        assert caught.value.left_running == ()
        assert wait_for_gone(fake_word_process)

    def test_a_single_stray_is_left_running_when_the_script_finished_with_an_empty_pid_file(
        self,
        tmp_path: Path,
        host: WordHost,
        fake_word_process: int,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """When the script finished naming no Word, word_to_pdf should not stop the one stray.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange: no SONGSHEETS_TEST_FAKE_WORD_PID, so the stand-in writes an empty file.
        # The script ended by itself, so it has quit its own Word: the stray may be another
        # program's.
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "fail")
        monkeypatch.setattr(word, "stray_pids", lambda before, after: [fake_word_process])
        monkeypatch.setattr(word, "_WORD_QUIT_GRACE_S", 0.5)

        # Act
        with pytest.raises(RenderFailedError):
            word_to_pdf(KEYED_SAMPLE, _out(tmp_path), host=host)

        # Assert
        assert pid_alive(fake_word_process)

    def test_several_strays_are_all_left_and_named(
        self,
        tmp_path: Path,
        host: WordHost,
        fake_word_process: int,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """When Word hangs before the pid file and two strays exist, none is stopped.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange: the second process stands in for another program's Word.
        other_pid_file = tmp_path / "other.pid"
        args = [sys.executable, str(SLEEPER), "--seconds", "600", "--pid-file", str(other_pid_file)]
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "hang-early")
        with contained(args):
            other = wait_for_pid(other_pid_file)
            monkeypatch.setattr(
                word, "stray_pids", lambda before, after: [fake_word_process, other]
            )

            # Act
            with pytest.raises(RenderTimeoutError) as caught:
                word_to_pdf(KEYED_SAMPLE, _out(tmp_path), host=host, timeout_s=3)

            # Assert
            assert caught.value.left_running == (fake_word_process, other)
            assert pid_alive(fake_word_process)
            assert pid_alive(other)

    def test_a_failed_search_does_not_replace_the_original_error(
        self, tmp_path: Path, host: WordHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the search for a stray fails, word_to_pdf should still raise the timeout.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "hang-early")
        calls: list[int] = []

        def listing(image_name: str) -> dict[int, word.ProcessInfo]:
            calls.append(1)
            if len(calls) > 1:
                raise RuntimeError("listing failed")
            return {}

        monkeypatch.setattr(word, "_running", listing)
        monkeypatch.setattr(word, "stray_pids", lambda before, after: [1])

        # Act & Assert
        with pytest.raises(RenderTimeoutError):
            word_to_pdf(KEYED_SAMPLE, _out(tmp_path), host=host, timeout_s=3)

    def test_a_failed_first_listing_does_not_fail_the_export(
        self, tmp_path: Path, host: WordHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the listing of running Words fails, word_to_pdf should still export.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        made = tmp_path / "made.pdf"
        made.write_bytes(FAKE_PDF)
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "export")
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD_PDF", str(made))

        def listing(image_name: str) -> dict[int, word.ProcessInfo]:
            raise RuntimeError("listing failed")

        monkeypatch.setattr(word, "_running", listing)

        # Act
        pdf = word_to_pdf(KEYED_SAMPLE, _out(tmp_path), host=host)

        # Assert
        assert pdf.read_bytes() == FAKE_PDF


class TestWordScript:
    """Tests of word_export.ps1 that need no Word."""

    def test_a_class_that_is_not_registered_exits_with_the_missing_code(
        self, tmp_path: Path
    ) -> None:
        """When the COM class is not registered, the script should exit with WORD_MISSING_EXIT.

        Function under test: ``word_export.ps1``
        """
        # Arrange
        args = [
            str(find_program(POWERSHELL)),
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(word.WORD_SCRIPT),
            "-Docx",
            str(KEYED_SAMPLE),
            "-Pdf",
            str(tmp_path / "out.pdf"),
            "-PidFile",
            str(tmp_path / "word.pid"),
            "-ProgId",
            "Songsheets.NoSuchClass",
        ]

        # Act & Assert
        with pytest.raises(RenderFailedError) as caught:
            run_limited(POWERSHELL.name, args, timeout_s=60)
        assert caught.value.exit_code == word.WORD_MISSING_EXIT
        assert (tmp_path / "word.pid").read_text(encoding="ascii").strip() == "none"
