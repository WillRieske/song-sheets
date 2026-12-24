"""Tests for the record of what the tool last wrote, and for judging a file against it."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from songsheets.files import (
    RECORD_NAME,
    WriteError,
    Written,
    judge_written,
    record_written,
)

DATA = b"lorem ipsum"


def written_file(folder: Path, name: str = "1-4-26 chords.docx", data: bytes = DATA) -> Path:
    """Write ``data`` as ``name`` in ``folder`` and record it, as a command does."""
    target = folder / name
    target.write_bytes(data)
    record_written(target, data)
    return target


class TestRecordWritten:
    def test_keeps_the_record_in_the_backups_folder(self, tmp_path: Path) -> None:
        """When a file is recorded, record_written should write the record under _backups.

        Function under test: :func:`songsheets.files.record_written`
        """
        # Arrange & Act
        written_file(tmp_path)

        # Assert
        assert (tmp_path / "_backups" / RECORD_NAME).is_file()

    def test_keeps_the_other_files_of_the_folder(self, tmp_path: Path) -> None:
        """When a second file is recorded, record_written should keep the first one's entry.

        Function under test: :func:`songsheets.files.record_written`
        """
        # Arrange
        first = written_file(tmp_path, "1-4-26 chords.docx")

        # Act
        written_file(tmp_path, "1-4-26 lyrics.docx", b"dolor")

        # Assert
        assert judge_written(first) is Written.UNCHANGED

    def test_a_second_record_covers_the_newer_bytes(self, tmp_path: Path) -> None:
        """When a file is recorded again, record_written should record the newer bytes.

        Function under test: :func:`songsheets.files.record_written`
        """
        # Arrange
        target = written_file(tmp_path)
        target.write_bytes(b"dolor sit")

        # Act
        record_written(target, b"dolor sit")

        # Assert
        assert judge_written(target) is Written.UNCHANGED

    def test_a_second_record_forgets_the_older_bytes(self, tmp_path: Path) -> None:
        """When a file is recorded again, record_written should no longer cover the old bytes.

        Function under test: :func:`songsheets.files.record_written`
        """
        # Arrange
        target = written_file(tmp_path)
        record_written(target, b"dolor sit")
        target.write_bytes(DATA)

        # Act
        judged = judge_written(target)

        # Assert
        assert judged is Written.EDITED

    def test_a_corrupt_record_is_replaced_by_the_next_record(self, tmp_path: Path) -> None:
        """When the record cannot be read, record_written should write a good one.

        Function under test: :func:`songsheets.files.record_written`
        """
        # Arrange
        target = written_file(tmp_path)
        (tmp_path / "_backups" / RECORD_NAME).write_text("{not json", encoding="utf-8")

        # Act
        record_written(target, DATA)

        # Assert
        assert judge_written(target) is Written.UNCHANGED

    def test_a_file_in_the_way_of_the_backups_folder_raises_write_error(
        self, tmp_path: Path
    ) -> None:
        """When _backups cannot be made, record_written should raise WriteError.

        Function under test: :func:`songsheets.files.record_written`
        """
        # Arrange
        (tmp_path / "_backups").write_text("lorem", encoding="utf-8")
        target = tmp_path / "1-4-26 chords.docx"
        target.write_bytes(DATA)

        # Act & Assert
        with pytest.raises(WriteError, match="could not be saved"):
            record_written(target, DATA)

    def test_a_failed_rename_leaves_no_temporary_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the record cannot be renamed into place, record_written should clean up.

        Function under test: :func:`songsheets.files.record_written`
        """
        # Arrange
        target = tmp_path / "1-4-26 chords.docx"
        target.write_bytes(DATA)

        def refuse(move: object, destination: Path, before_try: object = None) -> None:
            raise PermissionError("lorem")

        monkeypatch.setattr("songsheets.files._rename_patiently", refuse)

        # Act
        with pytest.raises(WriteError):
            record_written(target, DATA)

        # Assert
        assert list((tmp_path / "_backups").iterdir()) == []

    def test_an_unreadable_record_raises_write_error_and_is_kept(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the record cannot be read, record_written should raise WriteError, not wipe it.

        Function under test: :func:`songsheets.files.record_written`
        """
        # Arrange
        target = written_file(tmp_path)
        record = tmp_path / "_backups" / RECORD_NAME
        before = record.read_bytes()
        real_read_text = Path.read_text

        def refuse(self: Path, *args: object, **kwargs: object) -> str:
            if self.name == RECORD_NAME:
                raise PermissionError("lorem")
            return real_read_text(self, *args, **kwargs)  # type: ignore[arg-type]

        monkeypatch.setattr(Path, "read_text", refuse)

        # Act & Assert
        with pytest.raises(WriteError, match="could not be saved"):
            record_written(target, b"dolor")
        assert record.read_bytes() == before

    def test_an_interrupted_rename_leaves_no_temporary_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the rename is interrupted, record_written should clean up and let it propagate.

        Function under test: :func:`songsheets.files.record_written`
        """
        # Arrange
        target = tmp_path / "1-4-26 chords.docx"
        target.write_bytes(DATA)

        def interrupt(move: object, destination: Path, before_try: object = None) -> None:
            raise KeyboardInterrupt

        monkeypatch.setattr("songsheets.files._rename_patiently", interrupt)

        # Act
        with pytest.raises(KeyboardInterrupt):
            record_written(target, DATA)

        # Assert
        assert list((tmp_path / "_backups").iterdir()) == []


class TestJudgeWritten:
    def test_a_file_as_it_was_written_is_unchanged(self, tmp_path: Path) -> None:
        """When the file holds the recorded bytes, judge_written should say UNCHANGED.

        Function under test: :func:`songsheets.files.judge_written`
        """
        # Arrange
        target = written_file(tmp_path)

        # Act
        judged = judge_written(target)

        # Assert
        assert judged is Written.UNCHANGED

    def test_a_file_changed_afterward_is_edited(self, tmp_path: Path) -> None:
        """When the file was changed after it was recorded, judge_written should say EDITED.

        Function under test: :func:`songsheets.files.judge_written`
        """
        # Arrange
        target = written_file(tmp_path)
        target.write_bytes(DATA + b" dolor")

        # Act
        judged = judge_written(target)

        # Assert
        assert judged is Written.EDITED

    def test_a_file_with_no_record_was_never_written(self, tmp_path: Path) -> None:
        """When the folder has no record of the file, judge_written should say NEVER.

        Function under test: :func:`songsheets.files.judge_written`
        """
        # Arrange
        target = tmp_path / "1-4-26 chords.docx"
        target.write_bytes(DATA)

        # Act
        judged = judge_written(target)

        # Assert
        assert judged is Written.NEVER

    @pytest.mark.parametrize(
        "text",
        ["{not json", "[1, 2]", '"lorem"', "null"],
        ids=["not json", "a list", "a string", "null"],
    )
    def test_a_record_that_cannot_be_read_counts_as_no_record(
        self, tmp_path: Path, text: str
    ) -> None:
        """When the record is not valid JSON or not an object, judge_written should say NEVER.

        Function under test: :func:`songsheets.files.judge_written`
        """
        # Arrange
        target = written_file(tmp_path)
        (tmp_path / "_backups" / RECORD_NAME).write_text(text, encoding="utf-8")

        # Act
        judged = judge_written(target)

        # Assert
        assert judged is Written.NEVER

    def test_a_record_that_cannot_be_opened_counts_as_no_record_and_is_logged(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """When the record cannot be read, judge_written should say NEVER and log why.

        Function under test: :func:`songsheets.files.judge_written`
        """
        # Arrange
        target = written_file(tmp_path)
        real_read_text = Path.read_text

        def refuse(self: Path, *args: object, **kwargs: object) -> str:
            if self.name == RECORD_NAME:
                raise PermissionError("lorem held")
            return real_read_text(self, *args, **kwargs)  # type: ignore[arg-type]

        monkeypatch.setattr(Path, "read_text", refuse)

        # Act
        with caplog.at_level(logging.WARNING, logger="songsheets.files"):
            judged = judge_written(target)

        # Assert
        assert judged is Written.NEVER
        assert any("lorem held" in record.getMessage() for record in caplog.records)

    def test_the_letter_case_of_a_name_does_not_matter(self, tmp_path: Path) -> None:
        """When a file is named in other letter case, judge_written should find its record.

        Function under test: :func:`songsheets.files.judge_written`
        """
        # Arrange
        target = written_file(tmp_path)
        record_written(target, DATA)

        # Act
        found = judge_written(target.with_name(target.name.upper()))

        # Assert
        assert found is Written.UNCHANGED

    def test_a_record_nested_too_deep_counts_as_no_record(self, tmp_path: Path) -> None:
        """When the record is nested past what can be read, judge_written should say NEVER.

        Function under test: :func:`songsheets.files.judge_written`
        """
        # Arrange
        target = written_file(tmp_path)
        folder = tmp_path / "_backups"
        folder.mkdir(exist_ok=True)
        (folder / "written.json").write_text("[" * 200_000, encoding="utf-8")

        # Act
        found = judge_written(target)

        # Assert
        assert found is Written.NEVER

    def test_a_missing_file_raises_oserror(self, tmp_path: Path) -> None:
        """When a recorded file is gone, judge_written should raise OSError.

        Function under test: :func:`songsheets.files.judge_written`
        """
        # Arrange
        target = written_file(tmp_path)
        target.unlink()

        # Act & Assert
        with pytest.raises(OSError):
            judge_written(target)

    def test_a_record_entry_that_is_not_a_hash_is_edited(self, tmp_path: Path) -> None:
        """When the record's entry for the file is null, judge_written should say EDITED.

        Function under test: :func:`songsheets.files.judge_written`
        """
        # Arrange
        target = written_file(tmp_path)
        (tmp_path / "_backups" / RECORD_NAME).write_text(
            '{"1-4-26 chords.docx": null}', encoding="utf-8"
        )

        # Act
        judged = judge_written(target)

        # Assert
        assert judged is Written.EDITED
