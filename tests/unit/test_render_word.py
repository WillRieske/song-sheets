"""Unit tests for songsheets.render.word: its pure parts, and `word_to_pdf` with no process.

`word_to_pdf` runs here with ``run_limited``, the process listing and ``stop_process``
stubbed, so these tests start no program and stop nothing.
"""

from __future__ import annotations

import logging
import shutil
import warnings
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from songsheets.render import process, word
from songsheets.render.errors import (
    ProgramMissingError,
    RenderFailedError,
    RenderTimeoutError,
    WordLeftRunningWarning,
)
from songsheets.render.process import Finished, StopResult
from songsheets.render.word import (
    PidFile,
    PidFileKind,
    ProcessInfo,
    WordHost,
    parse_process_list,
    pick_stray,
    read_pid_file,
    stray_pids,
    word_to_pdf,
)

COM_WORD = r'"C:\Program Files\Microsoft Office\Root\Office16\WINWORD.EXE" /Automation -Embedding'
USER_WORD = r'"C:\Program Files\Microsoft Office\Root\Office16\WINWORD.EXE" /n "Lorem.docx"'
LINK_WORD = (
    r'"C:\Program Files\Microsoft Office\Root\Office16\WINWORD.EXE" '
    '"https://lorem.example/sites/Automation/Ipsum.docx"'
)


class TestParseProcessList:
    """Tests of parse_process_list."""

    def test_ids_titles_and_command_lines_are_read(self) -> None:
        """When PowerShell lists two processes, parse_process_list should read all three fields.

        Function under test: :func:`songsheets.render.word.parse_process_list`
        """
        # Arrange
        text = f"36396\t\t{COM_WORD}\r\n1204\tLorem.docx - Word\t{USER_WORD}\r\n"

        # Act
        processes = parse_process_list(text)

        # Assert
        assert processes == {
            36396: ProcessInfo("", COM_WORD),
            1204: ProcessInfo("Lorem.docx - Word", USER_WORD),
        }

    @pytest.mark.parametrize("text", ["36396\t\t\r\n", "36396\t\r\n", "36396\r\n"])
    def test_a_missing_command_line_is_empty(self, text: str) -> None:
        """When Windows gives no command line, parse_process_list should read it as empty.

        Function under test: :func:`songsheets.render.word.parse_process_list`
        """
        assert parse_process_list(text) == {36396: ProcessInfo("", "")}

    @pytest.mark.parametrize("text", ["", "\r\n", "lorem\tipsum\r\n"])
    def test_no_process_lines_give_nothing(self, text: str) -> None:
        """When no line starts with a process id, parse_process_list should return nothing.

        Function under test: :func:`songsheets.render.word.parse_process_list`
        """
        assert parse_process_list(text) == {}


class TestStrayPids:
    """Tests of stray_pids."""

    def test_only_new_windowless_automation_processes_are_strays(self) -> None:
        """When processes came and went, stray_pids should pick new hidden COM-started ones.

        Function under test: :func:`songsheets.render.word.stray_pids`
        """
        # Arrange: 10 ran before (left alone though hidden and started by COM); 20 is the
        # user's new Word with a window; 25 is new and hidden but not started by COM;
        # 30 and 40 are new, hidden and started by COM (40 with the switch in lower case).
        before = {10: ProcessInfo("", COM_WORD)}
        after = {
            10: ProcessInfo("", COM_WORD),
            20: ProcessInfo("Lorem.docx - Word", USER_WORD),
            25: ProcessInfo("", USER_WORD),
            40: ProcessInfo("", COM_WORD.lower()),
            30: ProcessInfo("", COM_WORD),
        }

        # Act
        strays = stray_pids(before, after)

        # Assert
        assert strays == [30, 40]

    @pytest.mark.parametrize(
        "info",
        [
            ProcessInfo("", ""),
            ProcessInfo("Document1 - Word", COM_WORD),
            ProcessInfo("", LINK_WORD),
            ProcessInfo("", COM_WORD.replace("/Automation", "/AutomationX")),
        ],
        ids=[
            "no command line",
            "a window title",
            "Automation inside a link path",
            "a longer switch",
        ],
    )
    def test_these_new_processes_are_not_strays(self, info: ProcessInfo) -> None:
        """When a new process has a title or no whole /Automation switch, it is not a stray.

        Function under test: :func:`songsheets.render.word.stray_pids`
        """
        assert stray_pids({}, {30: info}) == []

    @pytest.mark.parametrize(
        "command_line",
        [
            COM_WORD,
            "WINWORD.EXE /automation",
            "WINWORD.EXE\t/AUTOMATION\t-Embedding",
            "/Automation -Embedding",
        ],
        ids=["usual", "at the end", "between tabs", "at the start"],
    )
    def test_the_switch_is_found_as_a_whole_argument(self, command_line: str) -> None:
        """When /Automation stands alone, in any case and place, stray_pids should find it.

        Function under test: :func:`songsheets.render.word.stray_pids`
        """
        assert stray_pids({}, {30: ProcessInfo("", command_line)}) == [30]


class TestPickStray:
    """Tests of pick_stray."""

    @pytest.mark.parametrize(
        ("candidates", "expected"),
        [([], None), ([30], 30), ([30, 40], None)],
        ids=["none", "exactly one", "more than one stops none"],
    )
    def test_only_a_single_candidate_is_picked(
        self, candidates: list[int], expected: int | None
    ) -> None:
        """When given candidates, pick_stray should return one only when it is the only one.

        Function under test: :func:`songsheets.render.word.pick_stray`
        """
        assert pick_stray(candidates) == expected


class TestReadPidFile:
    """Tests of read_pid_file."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            ("1234\r\n", PidFile(PidFileKind.NAMED, 1234)),
            ("1234 133781234567890123\r\n", PidFile(PidFileKind.NAMED, 1234, 133781234567890123)),
            ("\r\n", PidFile(PidFileKind.UNNAMED)),
            ("", PidFile(PidFileKind.UNNAMED)),
            ("none\r\n", PidFile(PidFileKind.NO_WORD)),
            ("keep\r\n", PidFile(PidFileKind.KEPT)),
            ("keep 1234 5678\r\n", PidFile(PidFileKind.KEPT, 1234, 5678)),
        ],
        ids=["id", "id and start", "blank line", "empty", "none", "keep", "keep with id"],
    )
    def test_what_the_script_wrote_is_read(
        self, tmp_path: Path, content: str, expected: PidFile
    ) -> None:
        """When the file holds an id, a marker or nothing, read_pid_file should return it.

        Function under test: :func:`songsheets.render.word.read_pid_file`
        """
        # Arrange
        path = tmp_path / "word.pid"
        path.write_text(content, encoding="ascii")

        # Act & Assert
        assert read_pid_file(path) == expected

    def test_no_file_is_none(self, tmp_path: Path) -> None:
        """When there is no file, read_pid_file should return None.

        Function under test: :func:`songsheets.render.word.read_pid_file`
        """
        assert read_pid_file(tmp_path / "word.pid") is None

    @pytest.mark.parametrize(
        "content",
        ["lorem", "1234,5678", "1234 lorem", "1 2 3", "none 1234", "keep lorem", "keep 1 2 3"],
    )
    def test_a_damaged_file_is_none(self, tmp_path: Path, content: str) -> None:
        """When the file holds anything else, read_pid_file should return None.

        Function under test: :func:`songsheets.render.word.read_pid_file`
        """
        # Arrange
        path = tmp_path / "word.pid"
        path.write_text(content, encoding="ascii")

        # Act & Assert
        assert read_pid_file(path) is None


_FAKE_PDF = b"%PDF-1.4\n% lorem ipsum stand-in\n"
_HOST = WordHost(command=("stand-in",))


@dataclass
class _Script:
    """Stands in for ``run_limited`` running ``word_export.ps1``.

    It writes ``pid_text`` to the pid file (nothing when None), writes a PDF when ``pdf``,
    then raises ``error`` when given.
    """

    pid_text: str | None
    pdf: bool = True
    error: BaseException | None = None

    def __call__(self, program: str, args: Sequence[str], *, timeout_s: float) -> Finished:
        named = {args[i]: args[i + 1] for i in range(len(args) - 1) if args[i].startswith("-")}
        if self.pid_text is not None:
            Path(named["-PidFile"]).write_text(self.pid_text, encoding="ascii")
        if self.pdf:
            Path(named["-Pdf"]).write_bytes(_FAKE_PDF)
        if self.error is not None:
            raise self.error
        return Finished("", "", 0.1)


@dataclass
class _Machine:
    """The stubbed process listing, `stop_process` and `pid_alive`, and what they were asked.

    The first listing (before the script) is empty; later ones return ``after``. A listing
    whose number (from 1) is in ``failing_listings`` raises instead. ``stop_process``
    returns ``results[pid]`` (STOPPED when absent); ``pid_alive`` is true for the ids in
    ``alive``.
    """

    after: dict[int, ProcessInfo] = field(default_factory=dict)
    results: dict[int, StopResult] = field(default_factory=dict)
    alive: set[int] = field(default_factory=set)
    failing_listings: set[int] = field(default_factory=set)
    stops: list[tuple[int, float, int | None]] = field(default_factory=list)
    listings: int = 0

    def running(self, image_name: str) -> dict[int, ProcessInfo]:
        self.listings += 1
        if self.listings in self.failing_listings:
            raise RuntimeError("listing failed")
        return {} if self.listings == 1 else self.after

    def stop(
        self, pid: int, image_name: str, *, grace_s: float = 0.0, created: int | None = None
    ) -> StopResult:
        self.stops.append((pid, grace_s, created))
        return self.results.get(pid, StopResult.STOPPED)

    def pid_alive(self, pid: int) -> bool:
        return pid in self.alive


@pytest.fixture
def machine(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Machine]:
    """Stub every process call `word_to_pdf` makes, and yield the record of them.

    A `WordLeftRunningWarning` is an error in these tests unless one is expected with
    ``pytest.warns`` (which records every warning inside its block).
    """
    stubs = _Machine()
    monkeypatch.setattr(word, "_running", stubs.running)
    monkeypatch.setattr(word, "stop_process", stubs.stop)
    monkeypatch.setattr(word, "pid_alive", stubs.pid_alive)
    monkeypatch.setattr(word, "_WORD_QUIT_GRACE_S", 7.0)
    with warnings.catch_warnings():
        warnings.simplefilter("error", WordLeftRunningWarning)
        yield stubs


def _run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, script: _Script) -> Path:
    """Run word_to_pdf on a Lorem input with ``script`` standing in for the export script."""
    monkeypatch.setattr(word, "run_limited", script)
    docx = tmp_path / "lorem.docx"
    docx.write_bytes(b"lorem")
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    return word_to_pdf(docx, out_dir, host=_HOST)


def _events(caplog: pytest.LogCaptureFixture, name: str) -> list[dict[str, object]]:
    """Return the pid, source and reason of each log record named ``name``."""
    return [
        {key: getattr(record, key, None) for key in ("pid", "source", "reason")}
        for record in caplog.records
        if record.getMessage() == name
    ]


class TestWordToPdfStopping:
    """Tests of which Word word_to_pdf stops, keeps and reports."""

    def test_the_named_word_gets_the_grace_and_its_start_time(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, machine: _Machine
    ) -> None:
        """When the script names a Word, word_to_pdf should stop only it, by start time.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        machine.results[1234] = StopResult.ENDED

        # Act
        pdf = _run(tmp_path, monkeypatch, _Script("1234 5678"))

        # Assert: the Word quit by itself, so it was not stopped and there is no stray search.
        assert pdf.read_bytes() == _FAKE_PDF
        assert machine.stops == [(1234, 7.0, 5678)]
        assert machine.listings == 1

    def test_a_stopped_word_is_logged_with_its_source(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        machine: _Machine,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """When the named Word is stopped, word_to_pdf should log word-stopped from the file.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Act
        with caplog.at_level(logging.INFO, logger="songsheets.render"):
            _run(tmp_path, monkeypatch, _Script("1234"))

        # Assert
        assert _events(caplog, "word-stopped") == [
            {"pid": 1234, "source": "pid file", "reason": None}
        ]

    def test_after_a_time_limit_the_grace_is_zero(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, machine: _Machine
    ) -> None:
        """When the script timed out, word_to_pdf should stop the named Word with no grace.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        script = _Script("1234", pdf=False, error=RenderTimeoutError(word.WORD, 3))

        # Act
        with pytest.raises(RenderTimeoutError):
            _run(tmp_path, monkeypatch, script)

        # Assert
        assert machine.stops == [(1234, 0.0, None)]

    @pytest.mark.parametrize(
        ("error", "raised"),
        [
            (RenderFailedError(word.WORD, word.WORD_MISSING_EXIT, "lorem"), ProgramMissingError),
            (RenderFailedError(word.WORD, 1, "lorem"), RenderFailedError),
        ],
        ids=["class not registered", "another New-Object failure"],
    )
    def test_no_word_started_means_no_stray_search(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        machine: _Machine,
        error: Exception,
        raised: type[Exception],
    ) -> None:
        """When the script wrote none (New-Object failed), word_to_pdf should look for nothing.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange: a stray that a search would find and stop.
        machine.after = {30: ProcessInfo("", COM_WORD)}

        # Act
        with pytest.raises(raised):
            _run(tmp_path, monkeypatch, _Script("none", pdf=False, error=error))

        # Assert
        assert machine.listings == 1
        assert machine.stops == []

    def test_a_kept_word_is_left_running_and_reported(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        machine: _Machine,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """When the script kept Word (it holds another document), word_to_pdf should warn.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        machine.after = {1234: ProcessInfo("", COM_WORD)}

        # Act
        with (
            caplog.at_level(logging.INFO, logger="songsheets.render"),
            pytest.warns(WordLeftRunningWarning, match="did not open") as warned,
        ):
            pdf = _run(tmp_path, monkeypatch, _Script("keep 1234 5678"))

        # Assert: the PDF is still handed back; nothing is stopped or searched for; the
        # user is told to save their document and close Word, not to end it.
        assert pdf.read_bytes() == _FAKE_PDF
        assert machine.stops == []
        assert machine.listings == 1
        assert [w.message.left_running for w in warned] == [(1234,)]  # type: ignore[union-attr]
        assert [w.message.kept for w in warned] == [True]  # type: ignore[union-attr]
        assert [e["pid"] for e in _events(caplog, "word-not-stopped")] == [1234]

    def test_a_kept_word_with_no_id_is_still_reported(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, machine: _Machine
    ) -> None:
        """When the script kept a Word it could not name, word_to_pdf should still warn.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Act
        with pytest.warns(WordLeftRunningWarning) as warned:
            _run(tmp_path, monkeypatch, _Script("keep"))

        # Assert
        assert [w.message.left_running for w in warned] == [()]  # type: ignore[union-attr]
        assert machine.stops == []

    def test_a_word_that_cannot_be_stopped_is_reported(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, machine: _Machine
    ) -> None:
        """When Windows refuses to stop the named Word, word_to_pdf should warn with its id.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        machine.results[1234] = StopResult.FAILED

        # Act
        with pytest.warns(WordLeftRunningWarning, match="1234") as warned:
            _run(tmp_path, monkeypatch, _Script("1234"))

        # Assert
        assert [w.message.left_running for w in warned] == [(1234,)]  # type: ignore[union-attr]

    @pytest.mark.parametrize(
        "result",
        [StopResult.OTHER_PROCESS, StopResult.OTHER_PROGRAM, StopResult.ENDED],
        ids=["reused id", "another program", "ended"],
    )
    def test_a_word_that_is_gone_is_logged_not_reported(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        machine: _Machine,
        caplog: pytest.LogCaptureFixture,
        result: StopResult,
    ) -> None:
        """When the named id is no longer our Word, word_to_pdf should log why, and not warn.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        machine.results[1234] = result

        # Act
        with caplog.at_level(logging.INFO, logger="songsheets.render"):
            _run(tmp_path, monkeypatch, _Script("1234 5678"))

        # Assert: a warning would have failed the run (the machine fixture).
        assert _events(caplog, "word-not-stopped") == [
            {"pid": 1234, "source": "pid file", "reason": result.value}
        ]

    @pytest.mark.parametrize(
        "error",
        [None, RenderFailedError(word.WORD, 1, "lorem")],
        ids=["success", "failure"],
    )
    def test_a_single_stray_is_not_stopped_when_the_script_finished(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        machine: _Machine,
        caplog: pytest.LogCaptureFixture,
        error: Exception | None,
    ) -> None:
        """When the script finished naming no Word, word_to_pdf should stop no stray found.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange: the script has quit its own Word, so the one candidate may be another
        # program's (it ends within the grace here, so there is nothing to report).
        machine.after = {30: ProcessInfo("", COM_WORD)}
        script = _Script("", pdf=error is None, error=error)

        # Act
        with caplog.at_level(logging.INFO, logger="songsheets.render"):
            if error is None:
                _run(tmp_path, monkeypatch, script)
            else:
                with pytest.raises(RenderFailedError):
                    _run(tmp_path, monkeypatch, script)

        # Assert: a warning would have failed the run (the machine fixture).
        assert machine.stops == []
        assert _events(caplog, "word-stopped") == []

    def test_a_single_stray_still_running_after_the_script_finished_is_reported(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        machine: _Machine,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """When one stray outlives the grace after the script finished, it is reported only.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        monkeypatch.setattr(word, "_WORD_QUIT_GRACE_S", 0.0)
        machine.after = {30: ProcessInfo("", COM_WORD)}
        machine.alive = {30}

        # Act
        with (
            caplog.at_level(logging.INFO, logger="songsheets.render"),
            pytest.warns(WordLeftRunningWarning, match="Task Manager") as warned,
        ):
            _run(tmp_path, monkeypatch, _Script(""))

        # Assert
        assert machine.stops == []
        assert [w.message.left_running for w in warned] == [(30,)]  # type: ignore[union-attr]
        assert [(e["pid"], e["source"]) for e in _events(caplog, "word-not-stopped")] == [
            (30, "stray search")
        ]

    @pytest.mark.parametrize("pid_text", [None, "lorem"], ids=["missing", "damaged"])
    def test_a_single_stray_is_not_stopped_without_a_pid_file_when_the_script_finished(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        machine: _Machine,
        pid_text: str | None,
    ) -> None:
        """When the pid file is missing or damaged but the script finished, nothing is stopped.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        machine.after = {30: ProcessInfo("", COM_WORD)}

        # Act
        pdf = _run(tmp_path, monkeypatch, _Script(pid_text))

        # Assert
        assert pdf.read_bytes() == _FAKE_PDF
        assert machine.stops == []

    def test_an_unreadable_pid_file_stops_nothing_when_the_script_finished(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, machine: _Machine
    ) -> None:
        """When the pid file cannot be read but the script finished, nothing is stopped.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        machine.after = {30: ProcessInfo("", COM_WORD)}

        def unreadable(path: Path) -> PidFile | None:
            raise PermissionError("locked")

        monkeypatch.setattr(word, "read_pid_file", unreadable)

        # Act
        _run(tmp_path, monkeypatch, _Script("1234"))

        # Assert
        assert machine.stops == []

    def test_a_single_stray_is_stopped_after_a_time_limit(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        machine: _Machine,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """When the script timed out naming no Word, word_to_pdf should stop the one stray.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange: the script never reached its finally, so the stray may be ours, hung.
        machine.after = {30: ProcessInfo("", COM_WORD)}
        script = _Script(None, pdf=False, error=RenderTimeoutError(word.WORD, 3))

        # Act
        with (
            caplog.at_level(logging.INFO, logger="songsheets.render"),
            pytest.raises(RenderTimeoutError) as caught,
        ):
            _run(tmp_path, monkeypatch, script)

        # Assert
        assert machine.stops == [(30, 0.0, None)]
        assert caught.value.left_running == ()
        assert _events(caplog, "word-stopped") == [
            {"pid": 30, "source": "stray search", "reason": None}
        ]

    def test_a_single_stray_is_stopped_after_an_interrupt(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, machine: _Machine
    ) -> None:
        """When the run is interrupted before a pid file, word_to_pdf should stop the one stray.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        machine.after = {30: ProcessInfo("", COM_WORD)}
        script = _Script(None, pdf=False, error=KeyboardInterrupt())

        # Act
        with pytest.raises(KeyboardInterrupt):
            _run(tmp_path, monkeypatch, script)

        # Assert
        assert machine.stops == [(30, 0.0, None)]

    def test_a_kept_word_after_a_time_limit_is_named_in_the_error_as_kept(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, machine: _Machine
    ) -> None:
        """When the script timed out with Word kept, the error should say so, not "told apart".

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        script = _Script("keep 1234 5678", pdf=False, error=RenderTimeoutError(word.WORD, 3))

        # Act
        with pytest.raises(RenderTimeoutError) as caught:
            _run(tmp_path, monkeypatch, script)

        # Assert
        assert caught.value.left_running == (1234,)
        assert caught.value.kept
        assert "did not open" in str(caught.value)
        assert "Save it there" in str(caught.value)
        assert "told apart" not in str(caught.value)
        assert "Task Manager" not in str(caught.value)
        assert machine.stops == []

    def test_a_word_that_cannot_be_stopped_after_a_time_limit_gives_its_reason(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, machine: _Machine
    ) -> None:
        """When Windows refuses to stop Word after a time limit, the error should say why.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        machine.results[1234] = StopResult.FAILED
        script = _Script("1234", pdf=False, error=RenderTimeoutError(word.WORD, 3))

        # Act
        with pytest.raises(RenderTimeoutError) as caught:
            _run(tmp_path, monkeypatch, script)

        # Assert
        assert caught.value.left_running == (1234,)
        assert not caught.value.kept
        assert StopResult.FAILED.value in str(caught.value)
        assert "told apart" not in str(caught.value)

    @pytest.mark.parametrize("failing", [1, 2], ids=["first listing", "stray search"])
    def test_a_failed_listing_after_a_time_limit_is_reported_in_the_error(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        machine: _Machine,
        failing: int,
    ) -> None:
        """When a listing failed and the script timed out, the error should say Word may run.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        machine.failing_listings = {failing}
        script = _Script(None, pdf=False, error=RenderTimeoutError(word.WORD, 3))

        # Act
        with pytest.raises(RenderTimeoutError) as caught:
            _run(tmp_path, monkeypatch, script)

        # Assert
        assert caught.value.left_running == ()
        assert caught.value.left_reason
        assert "Task Manager" in str(caught.value)
        assert machine.stops == []

    def test_a_word_kept_when_its_marker_could_not_be_written_is_not_stopped(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, machine: _Machine
    ) -> None:
        """When the script exits with WORD_KEPT_EXIT, word_to_pdf should keep Word and warn.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange: the file still names the Word, since writing "keep" failed.
        error = RenderFailedError(word.WORD, word.WORD_KEPT_EXIT, "lorem")

        # Act
        with pytest.warns(WordLeftRunningWarning, match="Save it there") as warned:
            pdf = _run(tmp_path, monkeypatch, _Script("1234 5678", error=error))

        # Assert
        assert pdf.read_bytes() == _FAKE_PDF
        assert machine.stops == []
        assert machine.listings == 1
        assert [w.message.left_running for w in warned] == [(1234,)]  # type: ignore[union-attr]

    def test_a_kept_word_with_no_pdf_is_a_failure_that_stops_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, machine: _Machine
    ) -> None:
        """When the script exits with WORD_KEPT_EXIT and no PDF, it should fail and stop none.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        error = RenderFailedError(word.WORD, word.WORD_KEPT_EXIT, "lorem")

        # Act
        with pytest.raises(RenderFailedError) as caught:
            _run(tmp_path, monkeypatch, _Script("1234 5678", pdf=False, error=error))

        # Assert
        assert caught.value.exit_code == word.WORD_KEPT_EXIT
        assert machine.stops == []

    def test_a_work_folder_that_will_not_go_does_not_hide_the_pdf(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        machine: _Machine,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """When the work folder cannot be removed, word_to_pdf should still return the PDF.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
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

        monkeypatch.setattr(word, "work_folder", recording_work_folder)
        monkeypatch.setattr("songsheets.render.process._REMOVE_RETRY_S", 0.0)
        monkeypatch.setattr(shutil, "rmtree", refuse)

        # Act
        try:
            with caplog.at_level(logging.WARNING, logger="songsheets.render"):
                pdf = _run(tmp_path, monkeypatch, _Script("1234"))
        finally:
            monkeypatch.undo()
            for left in made:
                real_rmtree(left, ignore_errors=True)

        # Assert
        assert pdf.read_bytes() == _FAKE_PDF
        assert "work-folder-left" in [record.message for record in caplog.records]

    def test_several_strays_still_running_are_reported(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, machine: _Machine
    ) -> None:
        """When several strays are found, word_to_pdf should stop none and warn of the living.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange: 30 ended within the grace (ours, quitting); 40 and 50 still run.
        monkeypatch.setattr(word, "_WORD_QUIT_GRACE_S", 0.0)
        machine.after = {pid: ProcessInfo("", COM_WORD) for pid in (30, 40, 50)}
        machine.alive = {40, 50}

        # Act
        with pytest.warns(WordLeftRunningWarning, match="told apart") as warned:
            _run(tmp_path, monkeypatch, _Script(""))

        # Assert
        assert machine.stops == []
        assert [w.message.left_running for w in warned] == [(40, 50)]  # type: ignore[union-attr]

    def test_several_strays_that_end_are_not_reported(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, machine: _Machine
    ) -> None:
        """When several strays all end within the grace, word_to_pdf should not warn.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        monkeypatch.setattr(word, "_WORD_QUIT_GRACE_S", 0.0)
        machine.after = {pid: ProcessInfo("", COM_WORD) for pid in (30, 40)}

        # Act
        pdf = _run(tmp_path, monkeypatch, _Script(""))

        # Assert: a warning would have failed the run (the machine fixture).
        assert pdf.read_bytes() == _FAKE_PDF
        assert machine.stops == []

    def test_several_strays_after_a_time_limit_are_named_in_the_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, machine: _Machine
    ) -> None:
        """When the script timed out with no id and two strays run, the error should name them.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        machine.after = {pid: ProcessInfo("", COM_WORD) for pid in (30, 40)}
        machine.alive = {30, 40}
        script = _Script(None, pdf=False, error=RenderTimeoutError(word.WORD, 3))

        # Act
        with pytest.raises(RenderTimeoutError) as caught:
            _run(tmp_path, monkeypatch, script)

        # Assert
        assert caught.value.left_running == (30, 40)
        assert "told apart" in str(caught.value)
        assert machine.stops == []

    def test_a_kept_word_after_a_script_failure_is_noted_on_the_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, machine: _Machine
    ) -> None:
        """When the script failed with Word kept, the error should carry a note saying so.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        error = RenderFailedError(word.WORD, 1, "lorem")

        # Act
        with pytest.raises(RenderFailedError) as caught:
            _run(tmp_path, monkeypatch, _Script("keep 1234 5678", pdf=False, error=error))

        # Assert
        assert any("1234" in note and "Save it there" in note for note in caught.value.__notes__)
        assert machine.stops == []

    def test_a_script_failure_with_no_word_left_has_no_note(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, machine: _Machine
    ) -> None:
        """When the script failed and no Word was left running, the error should have no note.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        error = RenderFailedError(word.WORD, 1, "lorem")

        # Act
        with pytest.raises(RenderFailedError) as caught:
            _run(tmp_path, monkeypatch, _Script("none", pdf=False, error=error))

        # Assert
        assert not getattr(caught.value, "__notes__", [])
