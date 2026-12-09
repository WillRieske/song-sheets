"""Unit tests for the pure parts of songsheets.render.word."""

from __future__ import annotations

from pathlib import Path

import pytest

from songsheets.render.word import (
    ProcessInfo,
    parse_process_list,
    pick_stray,
    read_pid_file,
    stray_pids,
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
        [("1234\r\n", (1234,)), ("1234,5678", (1234, 5678)), ("\r\n", ()), ("", ())],
    )
    def test_the_ids_are_read(
        self, tmp_path: Path, content: str, expected: tuple[int, ...]
    ) -> None:
        """When the file lists ids, or none, read_pid_file should return them.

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

    def test_a_damaged_file_is_none(self, tmp_path: Path) -> None:
        """When the file holds something other than ids, read_pid_file should return None.

        Function under test: :func:`songsheets.render.word.read_pid_file`
        """
        # Arrange
        path = tmp_path / "word.pid"
        path.write_text("lorem", encoding="ascii")

        # Act & Assert
        assert read_pid_file(path) is None
