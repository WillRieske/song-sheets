"""Unit tests for songsheets.service.shortcuts (design sections 4.3 and 8, test table 12.4).

Windows only, like the module. A few tests ask Windows itself, through PowerShell's
``WScript.Shell``, where a shortcut points, so the bytes are checked against the real reader
and not only against this module's own.
"""

from __future__ import annotations

import os
import struct
import subprocess
from pathlib import Path

import pytest

from songsheets.service import shortcuts
from songsheets.service.shortcuts import (
    ShortcutJudgment,
    ShortcutState,
    judge_shortcut,
    read_shortcut_target,
    shortcut_bytes,
    shortcut_name,
)

_POWERSHELL_TIMEOUT_S = 60
_READ_TARGET = (
    "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
    "(New-Object -ComObject WScript.Shell).CreateShortcut($env:SONGSHEETS_LNK).TargetPath"
)
_MAKE_SHORTCUT = (
    "$link = (New-Object -ComObject WScript.Shell).CreateShortcut($env:SONGSHEETS_LNK); "
    "$link.TargetPath = $env:SONGSHEETS_TARGET; $link.Save()"
)


def powershell(script: str, **env: str) -> str:
    """Run ``script`` in Windows PowerShell with ``env`` added; return its output, trimmed."""
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        env={**os.environ, **env},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=True,
        timeout=_POWERSHELL_TIMEOUT_S,
    )
    return result.stdout.decode("utf-8").strip()


def folder(tmp_path: Path, relative: str) -> Path:
    """Make the folder ``relative`` under ``tmp_path`` and return it."""
    path = tmp_path / relative
    path.mkdir(parents=True)
    return path


class TestShortcutName:
    """Tests of :func:`songsheets.service.shortcuts.shortcut_name`."""

    @pytest.mark.parametrize(
        ("number", "folder_name", "expected"),
        [
            pytest.param(1, "Lorem Ipsum", "1-Lorem Ipsum - Shortcut.lnk", id="plain"),
            pytest.param(
                12, "Lorem's Ipsum (Dolor)", "12-Lorem's Ipsum (Dolor) - Shortcut.lnk", id="two"
            ),
        ],
    )
    def test_shortcut_name(self, number: int, folder_name: str, expected: str) -> None:
        """When a song is named, shortcut_name should give the rules document's form.

        Function under test: :func:`songsheets.service.shortcuts.shortcut_name`
        """
        # Arrange & Act
        name = shortcut_name(number, folder_name)

        # Assert
        assert name == expected


class TestShortcutBytes:
    """Tests of :func:`songsheets.service.shortcuts.shortcut_bytes`."""

    @pytest.mark.parametrize(
        "relative",
        [
            pytest.param("Songs/Lorem Ipsum", id="plain"),
            pytest.param("Songs/Christmas songs/Lorem, Ipsum", id="in a container"),
            pytest.param("Songs/Dolor/mashup- Lorem + Ipsum", id="a mashup"),
            pytest.param("Songs/L" + chr(0xF6) + "rem's Ipsum (Dolor)", id="an accent"),
        ],
    )
    def test_windows_reads_the_target(self, tmp_path: Path, relative: str) -> None:
        """When Windows reads the shortcut, it should find the folder it was made for.

        Function under test: :func:`songsheets.service.shortcuts.shortcut_bytes`
        """
        # Arrange
        target = folder(tmp_path, relative)
        link = tmp_path / "1-Lorem - Shortcut.lnk"

        # Act
        link.write_bytes(shortcut_bytes(target))

        # Assert
        assert powershell(_READ_TARGET, SONGSHEETS_LNK=str(link)) == str(target)

    def test_reads_back(self, tmp_path: Path) -> None:
        """When the bytes are read back, read_shortcut_target should give the folder.

        Function under test: :func:`songsheets.service.shortcuts.shortcut_bytes`
        """
        # Arrange
        target = folder(tmp_path, "Songs/L" + chr(0xF6) + "rem (Ipsum)")

        # Act
        data = shortcut_bytes(target)

        # Assert
        assert read_shortcut_target(data) == str(target)

    @pytest.mark.parametrize(
        "target",
        [
            pytest.param(Path("Songs/Lorem"), id="relative"),
            pytest.param(Path("//server/share/Lorem"), id="a network share"),
        ],
    )
    def test_refuses_a_path_not_on_a_drive(self, target: Path) -> None:
        """When the target is not on a drive letter, shortcut_bytes should refuse it.

        Function under test: :func:`songsheets.service.shortcuts.shortcut_bytes`
        """
        # Arrange & Act & Assert
        with pytest.raises(ValueError, match="needs a folder on a drive letter"):
            shortcut_bytes(target)

    def test_refuses_a_missing_folder(self, tmp_path: Path) -> None:
        """When the folder does not exist, shortcut_bytes should raise OSError.

        Function under test: :func:`songsheets.service.shortcuts.shortcut_bytes`
        """
        # Arrange & Act & Assert
        with pytest.raises(OSError, match="no folder to point a shortcut at"):
            shortcut_bytes(tmp_path / "Lorem")

    def test_refuses_a_huge_item_list(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the item list is 64 KiB or more, shortcut_bytes should raise ValueError.

        Function under test: :func:`songsheets.service.shortcuts.shortcut_bytes`
        """
        # Arrange
        target = folder(tmp_path, "Songs/Lorem")
        monkeypatch.setattr(shortcuts, "_item_list", lambda _text: bytes(65536))

        # Act & Assert
        with pytest.raises(ValueError, match="too long"):
            shortcut_bytes(target)


class TestReadShortcutTarget:
    """Tests of :func:`songsheets.service.shortcuts.read_shortcut_target`."""

    @pytest.mark.parametrize(
        "relative",
        [
            pytest.param("Songs/Lorem Ipsum", id="plain"),
            pytest.param("Songs/L" + chr(0xF6) + "rem (Ipsum)", id="an accent"),
        ],
    )
    def test_a_shortcut_windows_made(self, tmp_path: Path, relative: str) -> None:
        """When Windows made the shortcut, read_shortcut_target should give its folder.

        Windows may write the path as ANSI text only, so the accented name checks that
        reading too.

        Function under test: :func:`songsheets.service.shortcuts.read_shortcut_target`
        """
        # Arrange
        target = folder(tmp_path, relative)
        link = tmp_path / "old.lnk"
        powershell(_MAKE_SHORTCUT, SONGSHEETS_LNK=str(link), SONGSHEETS_TARGET=str(target))

        # Act
        points_at = read_shortcut_target(link.read_bytes())

        # Assert
        assert points_at == str(target)

    def test_no_link_info(self) -> None:
        """When a shortcut holds no link-info block, read_shortcut_target should give None.

        Function under test: :func:`songsheets.service.shortcuts.read_shortcut_target`
        """
        # Arrange
        clsid = bytes.fromhex("0114020000000000C000000000000046")
        data = struct.pack("<I16sI", 0x4C, clsid, 0x80) + bytes(0x4C - 24)

        # Act
        points_at = read_shortcut_target(data)

        # Assert
        assert points_at is None

    def test_no_local_path_flag(self, tmp_path: Path) -> None:
        """When the link-info block says it holds no local path, read_shortcut_target gives None.

        Function under test: :func:`songsheets.service.shortcuts.read_shortcut_target`
        """
        # Arrange
        data = bytearray(shortcut_bytes(folder(tmp_path, "Songs/Lorem")))
        (items_length,) = struct.unpack_from("<H", data, 0x4C)
        flags_at = 0x4C + 2 + items_length + 8
        struct.pack_into("<I", data, flags_at, 0)

        # Act
        points_at = read_shortcut_target(bytes(data))

        # Assert
        assert points_at is None

    @pytest.mark.parametrize(
        "data",
        [
            pytest.param(b"Lorem ipsum dolor sit amet", id="not a shortcut"),
            pytest.param(b"", id="empty"),
            pytest.param(
                struct.pack("<I16sI", 0x4C, bytes(16), 0) + bytes(0x4C - 24),
                id="the right size and the wrong class id",
            ),
        ],
    )
    def test_not_a_shortcut(self, data: bytes) -> None:
        """When the bytes are not a shortcut, read_shortcut_target should raise ValueError.

        Function under test: :func:`songsheets.service.shortcuts.read_shortcut_target`
        """
        # Arrange & Act & Assert
        with pytest.raises(ValueError, match="not a"):
            read_shortcut_target(data)

    def test_cut_short(self, tmp_path: Path) -> None:
        """When a shortcut is cut short, read_shortcut_target should raise ValueError.

        Function under test: :func:`songsheets.service.shortcuts.read_shortcut_target`
        """
        # Arrange
        data = shortcut_bytes(folder(tmp_path, "Songs/Lorem"))

        # Act & Assert
        with pytest.raises(ValueError, match="not a readable shortcut"):
            read_shortcut_target(data[: len(data) - 40])

    @pytest.mark.parametrize(
        ("section", "into"),
        [
            pytest.param("length", 1, id="inside the item-list length"),
            pytest.param("items", 3, id="inside the item list"),
            pytest.param("info", 10, id="inside the link-info header"),
        ],
    )
    def test_cut_short_in_the_front_parts(self, tmp_path: Path, section: str, into: int) -> None:
        """When a shortcut is cut short early, read_shortcut_target should raise ValueError.

        Function under test: :func:`songsheets.service.shortcuts.read_shortcut_target`
        """
        # Arrange
        data = shortcut_bytes(folder(tmp_path, "Songs/Lorem"))
        (items_length,) = struct.unpack_from("<H", data, 0x4C)
        starts = {"length": 0x4C, "items": 0x4C + 2, "info": 0x4C + 2 + items_length}
        cut = data[: starts[section] + into]

        # Act & Assert
        with pytest.raises(ValueError, match="not a readable shortcut"):
            read_shortcut_target(cut)

    def test_no_wide_path_offset(self, tmp_path: Path) -> None:
        """When the wide-path offset is zero, read_shortcut_target should use the ANSI path.

        Function under test: :func:`songsheets.service.shortcuts.read_shortcut_target`
        """
        # Arrange
        target = folder(tmp_path, "Songs/Lorem")
        data = bytearray(shortcut_bytes(target))
        (items_length,) = struct.unpack_from("<H", data, 0x4C)
        info_at = 0x4C + 2 + items_length
        struct.pack_into("<I", data, info_at + 28, 0)

        # Act
        points_at = read_shortcut_target(bytes(data))

        # Assert
        assert points_at == str(target)


class TestJudgeShortcut:
    """Tests of :func:`songsheets.service.shortcuts.judge_shortcut`."""

    def test_missing(self, tmp_path: Path) -> None:
        """When there is no shortcut, judge_shortcut should say it is missing.

        Function under test: :func:`songsheets.service.shortcuts.judge_shortcut`
        """
        # Arrange
        target = folder(tmp_path, "Songs/Lorem")

        # Act
        judgment = judge_shortcut(tmp_path / "1-Lorem - Shortcut.lnk", target)

        # Assert
        assert judgment == ShortcutJudgment(ShortcutState.MISSING)

    def test_same_in_any_letter_case(self, tmp_path: Path) -> None:
        """When the shortcut points at the folder, judge_shortcut should say it is the same.

        Windows paths ignore letter case, so a shortcut made to ``lorem`` is the same.

        Function under test: :func:`songsheets.service.shortcuts.judge_shortcut`
        """
        # Arrange
        target = folder(tmp_path, "Songs/Lorem")
        link = tmp_path / "1-Lorem - Shortcut.lnk"
        link.write_bytes(shortcut_bytes(tmp_path / "Songs" / "lorem"))

        # Act
        judgment = judge_shortcut(link, target)

        # Assert
        assert judgment == ShortcutJudgment(ShortcutState.SAME)

    def test_points_elsewhere(self, tmp_path: Path) -> None:
        """When the shortcut points at another folder, judge_shortcut should say where.

        The other folder may no longer exist, like the 2019 shortcuts (design section 8).

        Function under test: :func:`songsheets.service.shortcuts.judge_shortcut`
        """
        # Arrange
        target = folder(tmp_path, "Songs/Lorem")
        old = folder(tmp_path, "Old Drive/Lorem")
        link = tmp_path / "1-Lorem - Shortcut.lnk"
        link.write_bytes(shortcut_bytes(old))
        old.rmdir()

        # Act
        judgment = judge_shortcut(link, target)

        # Assert
        assert judgment == ShortcutJudgment(ShortcutState.DIFFERENT, str(old))

    def test_unreadable(self, tmp_path: Path) -> None:
        """When the file is not a readable shortcut, judge_shortcut should say it differs.

        Function under test: :func:`songsheets.service.shortcuts.judge_shortcut`
        """
        # Arrange
        target = folder(tmp_path, "Songs/Lorem")
        link = tmp_path / "1-Lorem - Shortcut.lnk"
        link.write_bytes(b"Lorem ipsum")

        # Act
        judgment = judge_shortcut(link, target)

        # Assert
        assert judgment == ShortcutJudgment(ShortcutState.DIFFERENT)

    def test_a_folder_at_the_path(self, tmp_path: Path) -> None:
        """When a folder sits at the shortcut path, judge_shortcut should raise OSError.

        Function under test: :func:`songsheets.service.shortcuts.judge_shortcut`
        """
        # Arrange
        target = folder(tmp_path, "Songs/Lorem")
        link = folder(tmp_path, "1-Lorem - Shortcut.lnk")

        # Act & Assert
        with pytest.raises(OSError):
            judge_shortcut(link, target)
