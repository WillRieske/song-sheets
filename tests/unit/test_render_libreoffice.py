"""Unit tests for songsheets.render.libreoffice, with LibreOffice's process stubbed out."""

from __future__ import annotations

import logging
import shutil
import threading
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

import pytest

from songsheets.render import libreoffice, process
from songsheets.render.libreoffice import convert, libreoffice_profile
from songsheets.render.process import Finished


class _FakeSoffice:
    """A stand-in for ``run_limited`` that writes the PDF and records overlapping runs."""

    def __init__(self, pause_s: float = 0.0) -> None:
        self.pause_s = pause_s
        self.calls = 0
        self.running = 0
        self.most_at_once = 0
        self._guard = threading.Lock()

    def __call__(
        self,
        program: str,
        args: Sequence[str],
        *,
        timeout_s: float,
        cwd: Path | None = None,
        temp_dir: Path | None = None,
    ) -> Finished:
        with self._guard:
            self.calls += 1
            self.running += 1
            self.most_at_once = max(self.most_at_once, self.running)
        time.sleep(self.pause_s)
        out = Path(args[args.index("--outdir") + 1])
        (out / "input.pdf").write_bytes(b"%PDF-lorem")
        with self._guard:
            self.running -= 1
        return Finished("", "", self.pause_s)


@pytest.fixture
def source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A stand-in .docx, with LibreOffice pointed at a stand-in program file."""
    fake = tmp_path / "soffice.com"
    fake.write_bytes(b"")
    monkeypatch.setenv("SONGSHEETS_SOFFICE", str(fake))
    docx = tmp_path / "lorem.docx"
    docx.write_bytes(b"lorem")
    return docx


def _out(tmp_path: Path, name: str) -> Path:
    """Make and return the output folder ``name``."""
    folder = tmp_path / name
    folder.mkdir()
    return folder


class TestConvertWithASharedProfile:
    """Tests of convert's use of a shared profile, with a stubbed process."""

    def test_conversions_that_share_a_profile_take_turns(
        self, tmp_path: Path, source: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When two threads share a profile, convert should run LibreOffice for one at a time.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange
        fake = _FakeSoffice(pause_s=0.2)
        monkeypatch.setattr(libreoffice, "run_limited", fake)
        errors: list[BaseException] = []

        def run(out_dir: Path, profile: libreoffice.LibreOfficeProfile) -> None:
            try:
                convert(source, out_dir, "pdf", profile=profile)
            except BaseException as error:
                errors.append(error)

        # Act
        with libreoffice_profile() as profile:
            threads = [
                threading.Thread(target=run, args=(_out(tmp_path, name), profile))
                for name in ("a", "b", "c")
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=30)

        # Assert
        assert errors == []
        assert fake.calls == 3
        assert fake.most_at_once == 1

    def test_a_profile_closed_while_waiting_for_its_lock_is_refused(
        self, tmp_path: Path, source: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the profile's block ends during the wait, convert should raise, not run.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange: the thread is in its work folder, about to wait for the lock the test holds.
        fake = _FakeSoffice()
        monkeypatch.setattr(libreoffice, "run_limited", fake)
        entered = threading.Event()
        real_work_folder = process.work_folder

        @contextmanager
        def announcing_work_folder(**kwargs: bool) -> Iterator[Path]:
            with real_work_folder(**kwargs) as folder:
                entered.set()
                yield folder

        monkeypatch.setattr(libreoffice, "work_folder", announcing_work_folder)
        outcome: list[BaseException] = []
        out_dir = _out(tmp_path, "out")

        def run(profile: libreoffice.LibreOfficeProfile) -> None:
            try:
                convert(source, out_dir, "pdf", profile=profile)
            except BaseException as error:
                outcome.append(error)

        with libreoffice_profile() as profile:
            profile.lock.acquire()
            thread = threading.Thread(target=run, args=(profile,))
            thread.start()
            assert entered.wait(timeout=30)

            # Act: the block ends (its folder goes) before the lock is let go.
            shutil.rmtree(profile.folder.parent)
            profile.lock.release()
            thread.join(timeout=30)

        # Assert
        assert [type(error) for error in outcome] == [ValueError]
        assert "already removed" in str(outcome[0])
        assert fake.calls == 0
        assert list(out_dir.iterdir()) == []


class TestConvertCleanup:
    """Tests of convert when its work folder cannot be removed."""

    def test_a_work_folder_that_will_not_go_does_not_hide_the_result(
        self,
        tmp_path: Path,
        source: Path,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """When the work folder cannot be removed, convert should still return the PDF.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange
        monkeypatch.setattr(libreoffice, "run_limited", _FakeSoffice())
        real_rmtree = shutil.rmtree
        made: list[Path] = []
        real_work_folder = process.work_folder

        @contextmanager
        def recording_work_folder(**kwargs: bool) -> Iterator[Path]:
            with real_work_folder(**kwargs) as folder:
                made.append(folder)
                yield folder

        def refuse(*_args: object, **_kwargs: object) -> None:
            raise PermissionError("locked")

        monkeypatch.setattr(libreoffice, "work_folder", recording_work_folder)
        monkeypatch.setattr("songsheets.render.process._REMOVE_RETRY_S", 0.0)
        monkeypatch.setattr(shutil, "rmtree", refuse)
        out_dir = _out(tmp_path, "out")

        # Act
        try:
            with caplog.at_level(logging.WARNING, logger="songsheets.render"):
                pdf = convert(source, out_dir, "pdf")
        finally:
            monkeypatch.undo()
            for left in made:
                real_rmtree(left, ignore_errors=True)

        # Assert
        assert pdf == out_dir / "lorem.pdf"
        assert pdf.read_bytes() == b"%PDF-lorem"
        assert "work-folder-left" in [record.message for record in caplog.records]
