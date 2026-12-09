"""Tests for songsheets.render.process: one program, a time limit, nothing left behind."""

from __future__ import annotations

import logging
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import BinaryIO

import pytest

from songsheets.render import process
from songsheets.render.errors import RenderFailedError, RenderTimeoutError
from songsheets.render.process import (
    StopResult,
    copy_to_new_file,
    output_tail,
    pid_alive,
    run_limited,
    stop_process,
    terminate_process,
    work_folder,
)
from songsheets.render.programs import POWERSHELL, find_program
from tests.integration.render_helpers import (
    SLEEPER,
    contained,
    stop_if_running,
    wait_for_gone,
    wait_for_pid,
)

pytestmark = pytest.mark.xdist_group(name="render")


def _sleeper(*options: str) -> list[str]:
    """Return the command line that runs the sleeper stand-in with ``options``."""
    return [sys.executable, str(SLEEPER), *options]


class TestRunLimited:
    """Tests of run_limited."""

    def test_a_program_that_finishes_returns_its_output(self) -> None:
        """When the program exits with 0, run_limited should return what it printed.

        Function under test: :func:`songsheets.render.process.run_limited`
        """
        # Arrange
        args = _sleeper("--stdout", "lorem", "--stderr", "ipsum")

        # Act
        finished = run_limited("Stand-in", args, timeout_s=60)

        # Assert
        assert finished.stdout == "lorem"
        assert finished.stderr == "ipsum"
        assert finished.seconds >= 0

    def test_a_nonzero_exit_is_a_failure_that_shows_the_output(self) -> None:
        """When the program exits with 7, run_limited should raise with the code and output.

        Function under test: :func:`songsheets.render.process.run_limited`
        """
        # Arrange
        args = _sleeper("--exit-code", "7", "--stderr", "dolor sit")

        # Act
        with pytest.raises(RenderFailedError) as caught:
            run_limited("Stand-in", args, timeout_s=60)

        # Assert
        assert caught.value.exit_code == 7
        assert str(caught.value) == "Stand-in failed (exit code 7): dolor sit"

    def test_a_program_that_runs_too_long_is_stopped(self, tmp_path: Path) -> None:
        """When the program outlasts its limit, run_limited should stop it and raise.

        Function under test: :func:`songsheets.render.process.run_limited`
        """
        # Arrange
        pid_file = tmp_path / "sleeper.pid"
        args = _sleeper("--seconds", "600", "--pid-file", str(pid_file))
        started = time.monotonic()
        try:
            # Act
            with pytest.raises(RenderTimeoutError) as caught:
                run_limited("Stand-in", args, timeout_s=2)
            elapsed = time.monotonic() - started

            # Assert
            assert str(caught.value).startswith("Stand-in did not finish within 2 seconds")
            assert caught.value.seconds == 2
            assert elapsed < 30
            assert wait_for_gone(wait_for_pid(pid_file))
        finally:
            stop_if_running(pid_file)

    def test_a_timeout_also_stops_what_the_program_started(self, tmp_path: Path) -> None:
        """When the program times out, run_limited should stop its child processes too.

        Function under test: :func:`songsheets.render.process.run_limited`
        """
        # Arrange
        child_pid_file = tmp_path / "child.pid"
        args = _sleeper("--seconds", "600", "--child-pid-file", str(child_pid_file))
        try:
            # Act
            with pytest.raises(RenderTimeoutError):
                run_limited("Stand-in", args, timeout_s=5)

            # Assert
            assert wait_for_gone(wait_for_pid(child_pid_file))
        finally:
            stop_if_running(child_pid_file)

    def test_a_child_left_running_after_a_normal_finish_is_stopped(self, tmp_path: Path) -> None:
        """When the program exits but its child runs on, run_limited should stop the child.

        Function under test: :func:`songsheets.render.process.run_limited`
        """
        # Arrange
        child_pid_file = tmp_path / "child.pid"
        args = _sleeper("--child-pid-file", str(child_pid_file))
        try:
            # Act
            run_limited("Stand-in", args, timeout_s=60)

            # Assert
            assert wait_for_gone(wait_for_pid(child_pid_file))
        finally:
            stop_if_running(child_pid_file)

    def test_a_program_that_cannot_start_is_a_failure(self, tmp_path: Path) -> None:
        """When the program file does not exist, run_limited should raise RenderFailedError.

        Function under test: :func:`songsheets.render.process.run_limited`
        """
        # Arrange
        args = [str(tmp_path / "missing.exe")]

        # Act
        with pytest.raises(RenderFailedError, match="could not be started") as caught:
            run_limited("Stand-in", args, timeout_s=60)

        # Assert
        assert caught.value.exit_code is None

    @pytest.mark.parametrize("timeout_s", [0, -1])
    def test_a_limit_of_zero_or_less_is_refused(self, timeout_s: float) -> None:
        """When the time limit is not positive, run_limited should raise ValueError.

        Function under test: :func:`songsheets.render.process.run_limited`
        """
        # Arrange
        args = _sleeper()

        # Act & Assert
        with pytest.raises(ValueError, match="timeout_s"):
            run_limited("Stand-in", args, timeout_s=timeout_s)

    def test_the_program_runs_in_the_given_folder(self, tmp_path: Path) -> None:
        """When cwd is given, run_limited should start the program in that folder.

        Function under test: :func:`songsheets.render.process.run_limited`
        """
        # Arrange
        script = "import os; print(os.getcwd())"
        args = [sys.executable, "-c", script]

        # Act
        finished = run_limited("Stand-in", args, timeout_s=60, cwd=tmp_path)

        # Assert
        assert Path(finished.stdout.strip()).resolve() == tmp_path.resolve()

    def test_temp_dir_becomes_the_programs_temporary_folder(self, tmp_path: Path) -> None:
        """When temp_dir is given, run_limited should set the program's TMP and TEMP to it.

        Function under test: :func:`songsheets.render.process.run_limited`
        """
        # Arrange
        script = "import os; print(os.environ['TMP'], os.environ['TEMP'], sep='|')"

        # Act
        finished = run_limited(
            "Stand-in", [sys.executable, "-c", script], timeout_s=60, temp_dir=tmp_path
        )

        # Assert
        assert finished.stdout.strip() == f"{tmp_path}|{tmp_path}"

    def test_a_timeout_is_logged_with_its_program(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """When the program times out, run_limited should log program-timed-out.

        Function under test: :func:`songsheets.render.process.run_limited`
        """
        # Arrange
        pid_file = tmp_path / "sleeper.pid"
        args = _sleeper("--seconds", "600", "--pid-file", str(pid_file))
        try:
            # Act
            with (
                caplog.at_level(logging.WARNING, logger="songsheets.render"),
                pytest.raises(RenderTimeoutError),
            ):
                run_limited("Stand-in", args, timeout_s=2)

            # Assert
            events = [r for r in caplog.records if r.getMessage() == "program-timed-out"]
            assert len(events) == 1
            assert getattr(events[0], "program", None) == "Stand-in"
            assert getattr(events[0], "timeout_s", None) == 2
        finally:
            stop_if_running(pid_file)


class TestWorkFolder:
    """Tests of work_folder."""

    def test_the_folder_is_made_in_the_temporary_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When entered, work_folder should make a new empty songsheets-render- folder.

        Function under test: :func:`songsheets.render.process.work_folder`
        """
        # Arrange
        monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))

        # Act
        with work_folder() as folder:
            # Assert
            assert folder.parent == tmp_path
            assert folder.name.startswith("songsheets-render-")
            assert list(folder.iterdir()) == []

    def test_the_folder_and_its_files_are_removed(self) -> None:
        """When the block ends, work_folder should remove the folder and its files.

        Function under test: :func:`songsheets.render.process.work_folder`
        """
        # Arrange & Act
        with work_folder() as folder:
            (folder / "sub").mkdir()
            (folder / "sub" / "lorem.txt").write_text("lorem", encoding="ascii")

        # Assert
        assert not folder.exists()

    def test_a_read_only_file_is_removed_too(self) -> None:
        """When the folder holds a read-only file, work_folder should still remove it.

        Function under test: :func:`songsheets.render.process.work_folder`
        """
        # Arrange & Act
        with work_folder() as folder:
            locked = folder / "lorem.txt"
            locked.write_text("lorem", encoding="ascii")
            locked.chmod(stat.S_IREAD)

        # Assert
        assert not folder.exists()

    def test_the_folder_is_removed_when_the_block_raises(self) -> None:
        """When the block raises, work_folder should still remove the folder.

        Function under test: :func:`songsheets.render.process.work_folder`
        """
        # Arrange & Act
        with pytest.raises(RuntimeError, match="lorem"), work_folder() as folder:
            (folder / "lorem.txt").write_text("lorem", encoding="ascii")
            raise RuntimeError("lorem")

        # Assert
        assert not folder.exists()


class TestWorkFolderRemovalFailure:
    """Tests of work_folder when the folder cannot be removed."""

    @staticmethod
    def _refuse_removal(monkeypatch: pytest.MonkeyPatch) -> None:
        """Make every folder removal fail at once, with no waiting."""

        def refuse(*_args: object, **_kwargs: object) -> None:
            raise PermissionError("locked")

        monkeypatch.setattr(process, "_REMOVE_RETRY_S", 0.0)
        monkeypatch.setattr(shutil, "rmtree", refuse)

    def test_a_removal_that_fails_raises_by_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When the folder cannot be removed, work_folder should raise by default.

        Function under test: :func:`songsheets.render.process.work_folder`
        """
        # Arrange
        real_rmtree = shutil.rmtree
        self._refuse_removal(monkeypatch)
        folder: Path | None = None

        # Act
        try:
            with pytest.raises(PermissionError, match="locked"), work_folder() as folder:
                pass
        finally:
            monkeypatch.undo()
            if folder is not None:
                real_rmtree(folder)

    def test_a_removal_that_fails_is_logged_when_the_result_is_out(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """When quiet_removal is set and removal fails, work_folder should log and go on.

        Function under test: :func:`songsheets.render.process.work_folder`
        """
        # Arrange
        real_rmtree = shutil.rmtree
        self._refuse_removal(monkeypatch)
        folder: Path | None = None

        # Act
        try:
            with (
                caplog.at_level(logging.WARNING, logger="songsheets.render"),
                work_folder(quiet_removal=True) as folder,
            ):
                pass

            # Assert
            assert [record.message for record in caplog.records] == ["work-folder-left"]
            assert getattr(caplog.records[0], "folder", None) == str(folder)
        finally:
            monkeypatch.undo()
            if folder is not None:
                real_rmtree(folder)


class TestOutputTail:
    """Tests of output_tail."""

    def test_only_the_last_twenty_non_blank_lines_are_kept(self) -> None:
        """When more than 20 lines were printed, output_tail should keep the last 20.

        Function under test: :func:`songsheets.render.process.output_tail`
        """
        # Arrange
        stdout = "\n\n".join(f"line {number}" for number in range(25))

        # Act
        tail = output_tail(stdout, "")

        # Assert
        assert tail == " | ".join(f"line {number}" for number in range(5, 25))

    @pytest.mark.parametrize(("stdout", "stderr"), [("", ""), ("  \n\n", "\t\n")])
    def test_no_output_is_said_so(self, stdout: str, stderr: str) -> None:
        """When nothing but blanks was printed, output_tail should return "no output".

        Function under test: :func:`songsheets.render.process.output_tail`
        """
        # Act
        tail = output_tail(stdout, stderr)

        # Assert
        assert tail == "no output"


class TestCopyToNewFile:
    """Tests of copy_to_new_file."""

    def test_the_bytes_are_copied(self, tmp_path: Path) -> None:
        """When the target does not exist, copy_to_new_file should copy the bytes.

        Function under test: :func:`songsheets.render.process.copy_to_new_file`
        """
        # Arrange
        source = tmp_path / "a.bin"
        source.write_bytes(b"lorem ipsum")
        dest = tmp_path / "b.bin"

        # Act
        copy_to_new_file(source, dest)

        # Assert
        assert dest.read_bytes() == b"lorem ipsum"

    def test_a_failed_copy_leaves_no_partial_target(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the copy fails partway, copy_to_new_file should remove the partial target.

        Function under test: :func:`songsheets.render.process.copy_to_new_file`
        """
        # Arrange
        source = tmp_path / "a.bin"
        source.write_bytes(b"lorem ipsum")
        dest = tmp_path / "b.bin"

        def fail_partway(reader: object, writer: BinaryIO) -> None:
            writer.write(b"lorem")
            raise OSError("disk full")

        monkeypatch.setattr(shutil, "copyfileobj", fail_partway)

        # Act
        with pytest.raises(OSError, match="disk full"):
            copy_to_new_file(source, dest)

        # Assert
        assert not dest.exists()

    def test_an_existing_target_is_refused_and_kept(self, tmp_path: Path) -> None:
        """When the target exists, copy_to_new_file should raise and leave it unchanged.

        Function under test: :func:`songsheets.render.process.copy_to_new_file`
        """
        # Arrange
        source = tmp_path / "a.bin"
        source.write_bytes(b"lorem")
        dest = tmp_path / "b.bin"
        dest.write_bytes(b"ipsum")

        # Act
        with pytest.raises(FileExistsError):
            copy_to_new_file(source, dest)

        # Assert
        assert dest.read_bytes() == b"ipsum"


class TestPidAlive:
    """Tests of pid_alive."""

    def test_this_process_is_alive(self) -> None:
        """When asked about this process, pid_alive should say it is alive.

        Function under test: :func:`songsheets.render.process.pid_alive`
        """
        # Arrange
        pid = os.getpid()

        # Act
        alive = pid_alive(pid)

        # Assert
        assert alive

    def test_a_finished_process_is_not_alive(self) -> None:
        """When a process has exited, pid_alive should say it is not alive.

        Function under test: :func:`songsheets.render.process.pid_alive`
        """
        # Arrange: the Popen object keeps its handle open, so the id cannot be reused yet.
        process = subprocess.Popen([sys.executable, "-c", "pass"])
        process.wait(timeout=60)

        # Act
        alive = pid_alive(process.pid)

        # Assert
        assert not alive


class TestTerminateProcess:
    """Tests of terminate_process."""

    def test_a_running_process_with_the_right_name_is_stopped(self, tmp_path: Path) -> None:
        """When the process runs python.exe, terminate_process should stop it.

        Function under test: :func:`songsheets.render.process.terminate_process`
        """
        # Arrange
        pid_file = tmp_path / "sleeper.pid"
        with contained(_sleeper("--seconds", "600", "--pid-file", str(pid_file))):
            pid = wait_for_pid(pid_file)

            # Act
            stopped = terminate_process(pid, "PYTHON.EXE")

            # Assert: the image name is compared without regard to case.
            assert stopped
            assert wait_for_gone(pid)

    def test_a_process_with_another_name_is_left_alone(self, tmp_path: Path) -> None:
        """When the image name differs, terminate_process should not stop the process.

        Function under test: :func:`songsheets.render.process.terminate_process`
        """
        # Arrange
        pid_file = tmp_path / "sleeper.pid"
        with contained(_sleeper("--seconds", "600", "--pid-file", str(pid_file))):
            pid = wait_for_pid(pid_file)

            # Act
            stopped = terminate_process(pid, "WINWORD.EXE")

            # Assert
            assert not stopped
            assert pid_alive(pid)

    def test_a_process_that_ends_within_the_grace_is_not_stopped(self, tmp_path: Path) -> None:
        """When the process ends within the grace, terminate_process should return False.

        Function under test: :func:`songsheets.render.process.terminate_process`
        """
        # Arrange
        pid_file = tmp_path / "sleeper.pid"
        with contained(_sleeper("--seconds", "1", "--pid-file", str(pid_file))):
            pid = wait_for_pid(pid_file)

            # Act
            stopped = terminate_process(pid, "python.exe", grace_s=30)

            # Assert
            assert not stopped
            assert not pid_alive(pid)

    def test_a_negative_grace_does_not_wait(self, tmp_path: Path) -> None:
        """When the grace is negative, terminate_process should act at once, not wait forever.

        Function under test: :func:`songsheets.render.process.terminate_process`
        """
        # Arrange
        pid_file = tmp_path / "sleeper.pid"
        with contained(_sleeper("--seconds", "600", "--pid-file", str(pid_file))):
            pid = wait_for_pid(pid_file)
            started = time.monotonic()

            # Act
            stopped = terminate_process(pid, "python.exe", grace_s=-1)

            # Assert
            assert stopped
            assert time.monotonic() - started < 30

    def test_a_finished_process_is_not_stopped(self) -> None:
        """When the process has already exited, terminate_process should return False.

        Function under test: :func:`songsheets.render.process.terminate_process`
        """
        # Arrange
        process = subprocess.Popen([sys.executable, "-c", "pass"])
        process.wait(timeout=60)

        # Act
        stopped = terminate_process(process.pid, "python.exe")

        # Assert
        assert not stopped

    def test_the_start_time_powershell_reports_matches(self, tmp_path: Path) -> None:
        """When given the start time word_export.ps1 writes, terminate_process should stop it.

        Function under test: :func:`songsheets.render.process.terminate_process`
        """
        # Arrange
        pid_file = tmp_path / "sleeper.pid"
        with contained(_sleeper("--seconds", "600", "--pid-file", str(pid_file))):
            pid = wait_for_pid(pid_file)
            created = _start_time(pid)

            # Act
            stopped = terminate_process(pid, "python.exe", created=created)

            # Assert
            assert stopped
            assert wait_for_gone(pid)

    def test_another_start_time_is_refused(self, tmp_path: Path) -> None:
        """When the start time differs (a reused id), terminate_process should not stop it.

        Function under test: :func:`songsheets.render.process.terminate_process`
        """
        # Arrange
        pid_file = tmp_path / "sleeper.pid"
        with contained(_sleeper("--seconds", "600", "--pid-file", str(pid_file))):
            pid = wait_for_pid(pid_file)
            created = _start_time(pid)

            # Act
            stopped = terminate_process(pid, "python.exe", created=created + 1)

            # Assert
            assert not stopped
            assert pid_alive(pid)


class TestStopProcess:
    """Tests of stop_process."""

    def test_a_stopped_process_is_reported_as_stopped(self, tmp_path: Path) -> None:
        """When the process is stopped, stop_process should return STOPPED.

        Function under test: :func:`songsheets.render.process.stop_process`
        """
        # Arrange
        pid_file = tmp_path / "sleeper.pid"
        with contained(_sleeper("--seconds", "600", "--pid-file", str(pid_file))):
            pid = wait_for_pid(pid_file)

            # Act
            result = stop_process(pid, "python.exe")

            # Assert
            assert result is StopResult.STOPPED
            assert wait_for_gone(pid)

    def test_another_start_time_is_reported(self, tmp_path: Path) -> None:
        """When the start time differs, stop_process should return OTHER_PROCESS.

        Function under test: :func:`songsheets.render.process.stop_process`
        """
        # Arrange
        pid_file = tmp_path / "sleeper.pid"
        with contained(_sleeper("--seconds", "600", "--pid-file", str(pid_file))):
            pid = wait_for_pid(pid_file)

            # Act
            result = stop_process(pid, "python.exe", created=_start_time(pid) - 1)

            # Assert
            assert result is StopResult.OTHER_PROCESS
            assert pid_alive(pid)

    def test_another_program_is_reported(self, tmp_path: Path) -> None:
        """When the image name differs, stop_process should return OTHER_PROGRAM.

        Function under test: :func:`songsheets.render.process.stop_process`
        """
        # Arrange
        pid_file = tmp_path / "sleeper.pid"
        with contained(_sleeper("--seconds", "600", "--pid-file", str(pid_file))):
            pid = wait_for_pid(pid_file)

            # Act
            result = stop_process(pid, "WINWORD.EXE")

            # Assert
            assert result is StopResult.OTHER_PROGRAM
            assert pid_alive(pid)

    def test_a_process_that_ended_is_reported(self) -> None:
        """When the process has already exited, stop_process should return ENDED.

        Function under test: :func:`songsheets.render.process.stop_process`
        """
        # Arrange: the Popen object keeps its handle open, so the id cannot be reused yet.
        process = subprocess.Popen([sys.executable, "-c", "pass"])
        process.wait(timeout=60)

        # Act
        result = stop_process(process.pid, "python.exe")

        # Assert
        assert result is StopResult.ENDED


def _start_time(pid: int) -> int:
    """Return the start time of ``pid`` as ``word_export.ps1`` writes it (a UTC FILETIME)."""
    finished = run_limited(
        POWERSHELL.name,
        [
            str(find_program(POWERSHELL)),
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            f"(Get-Process -Id {pid}).StartTime.ToFileTimeUtc()",
        ],
        timeout_s=60,
    )
    return int(finished.stdout.strip())
