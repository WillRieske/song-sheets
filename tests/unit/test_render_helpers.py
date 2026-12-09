"""Unit tests for the render test helpers in tests/integration/render_helpers.py."""

from __future__ import annotations

from pathlib import Path

from tests.integration.render_helpers import stop_if_running


class TestStopIfRunning:
    """Tests of stop_if_running."""

    def test_a_pid_file_that_cannot_be_opened_is_skipped(self, tmp_path: Path) -> None:
        """When the pid file cannot be opened (a folder stands in), nothing should be raised.

        Function under test: :func:`tests.integration.render_helpers.stop_if_running`
        """
        # Arrange: on Windows, reading a folder raises PermissionError, as a file still being
        # moved into place does.
        pid_file = tmp_path / "lorem.pid"
        pid_file.mkdir()

        # Act & Assert
        stop_if_running(pid_file)

    def test_a_missing_or_empty_pid_file_is_skipped(self, tmp_path: Path) -> None:
        """When the pid file is missing or empty, stop_if_running should do nothing.

        Function under test: :func:`tests.integration.render_helpers.stop_if_running`
        """
        # Arrange
        empty = tmp_path / "empty.pid"
        empty.write_text("", encoding="ascii")

        # Act & Assert
        stop_if_running(tmp_path / "missing.pid")
        stop_if_running(empty)
