"""Song folder shortcuts: Windows ``.lnk`` files, made fresh for each service.

A shortcut is built from its target folder alone, never copied from an older shortcut: the
2019 service shortcuts point at a folder that no longer exists (design section 8). The bytes
follow Microsoft's Shell Link format (MS-SHLLINK): a header, the target's shell item list
from Windows itself, and a link-info block that holds the path as text. Windows needs the
item list to open the shortcut; this module reads the path back from the link-info block.
Windows only (design section 10).
"""

from __future__ import annotations

import ctypes
import enum
import re
import struct
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

_DRIVE_LETTER = re.compile(r"[A-Za-z]:")
_HEADER_SIZE = 0x4C
_LINK_CLSID = bytes.fromhex("0114020000000000C000000000000046")
_HAS_ITEM_LIST = 0x01
_HAS_LINK_INFO = 0x02
_IS_UNICODE = 0x80
_DIRECTORY = 0x10
_SHOW_NORMAL = 1
_HEADER = struct.Struct("<I16sIIQQQIiIHHII")
_INFO_HEADER_SIZE = 0x24
_INFO_FIELDS = struct.Struct("<IIIIIIIII")
_LOCAL_BASE_PATH = 0x01
_VOLUME_LABEL_OFFSET = 0x10
_ANSI = "mbcs"
"""Windows' own ANSI code page, which the link-info block's non-Unicode path is written in."""


def shortcut_name(number: int, folder_name: str) -> str:
    """Return a song shortcut's file name: ``<number>-<song folder name> - Shortcut.lnk``.

    The form is the rules document's (3A item 8). ``folder_name`` is the folder's own
    spelling, not the service description's.
    """
    return f"{number}-{folder_name} - Shortcut.lnk"


def shortcut_bytes(target: Path) -> bytes:
    """Return the bytes of a shortcut that opens the folder ``target``.

    Raises:
        ValueError: ``target`` is not an absolute path on a drive letter (``C:\\...``), or
            its shell item list is 64 KiB or more, too long for a shortcut.
        OSError: ``target`` is not a folder Windows can find.

    """
    path = PureWindowsPath(target)
    if not path.is_absolute() or _DRIVE_LETTER.fullmatch(path.drive) is None:
        raise ValueError(f"a shortcut needs a folder on a drive letter, not {str(target)!r}")
    if not Path(target).is_dir():
        raise OSError(f"no folder to point a shortcut at: {target}")
    text = str(path)
    items = _item_list(text)
    if len(items) > 0xFFFF:
        raise ValueError(f"the folder's shell item list is too long for a shortcut: {target}")
    header = _HEADER.pack(
        _HEADER_SIZE,
        _LINK_CLSID,
        _HAS_ITEM_LIST | _HAS_LINK_INFO | _IS_UNICODE,
        _DIRECTORY,
        0,
        0,
        0,
        0,
        0,
        _SHOW_NORMAL,
        0,
        0,
        0,
        0,
    )
    terminal_block = struct.pack("<I", 0)
    return (
        header
        + struct.pack("<H", len(items))
        + items
        + _link_info(text, _drive_type(path.drive))
        + terminal_block
    )


def _link_info(target: str, drive_type: int) -> bytes:
    """Return the link-info block: the volume, then the path as ANSI and as UTF-16 text."""
    volume = struct.pack("<IIII", 0x11, drive_type, 0, _VOLUME_LABEL_OFFSET) + b"\0"
    ansi = target.encode(_ANSI, errors="replace") + b"\0"
    wide = target.encode("utf-16-le") + b"\0\0"
    volume_at = _INFO_HEADER_SIZE
    base_at = volume_at + len(volume)
    suffix_at = base_at + len(ansi)
    wide_base_at = suffix_at + 1
    wide_suffix_at = wide_base_at + len(wide)
    size = wide_suffix_at + 2
    fields = _INFO_FIELDS.pack(
        size,
        _INFO_HEADER_SIZE,
        _LOCAL_BASE_PATH,
        volume_at,
        base_at,
        0,
        suffix_at,
        wide_base_at,
        wide_suffix_at,
    )
    return fields + volume + ansi + b"\0" + wide + b"\0\0"


def _item_list(target: str) -> bytes:
    """Return Windows' shell item list for ``target``, as stored in a shortcut."""
    shell32 = ctypes.WinDLL("shell32")
    ole32 = ctypes.WinDLL("ole32")
    shell32.SHParseDisplayName.argtypes = [
        wintypes.LPCWSTR,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
        wintypes.ULONG,
        ctypes.POINTER(wintypes.ULONG),
    ]
    shell32.SHParseDisplayName.restype = ctypes.c_long
    shell32.ILGetSize.argtypes = [ctypes.c_void_p]
    shell32.ILGetSize.restype = wintypes.UINT
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    item_list = ctypes.c_void_p()
    result = shell32.SHParseDisplayName(target, None, ctypes.byref(item_list), 0, None)
    if result != 0 or not item_list.value:
        raise OSError(f"Windows could not find {target} (error {result & 0xFFFFFFFF:#010x})")
    try:
        return ctypes.string_at(item_list.value, shell32.ILGetSize(item_list))
    finally:
        ole32.CoTaskMemFree(item_list)


def _drive_type(drive: str) -> int:
    """Return Windows' drive type for ``C:`` and the like (3 is a fixed disk)."""
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetDriveTypeW.restype = wintypes.UINT
    return int(kernel32.GetDriveTypeW(f"{drive}\\"))


def read_shortcut_target(data: bytes) -> str | None:
    """Return the path a shortcut's link-info block points at.

    Works on shortcuts Windows made as well as on :func:`shortcut_bytes`'s. Returns ``None``
    for a shortcut that holds no local path (one to a network share, or one with no
    link-info block).

    Raises:
        ValueError: ``data`` is not a shortcut, or is cut short.

    """
    try:
        return _read_target(data)
    except (struct.error, IndexError, ValueError) as error:
        raise ValueError(f"not a readable shortcut: {error}") from error


def _read_target(data: bytes) -> str | None:
    """Do the work of :func:`read_shortcut_target`.

    May raise ``struct.error``, ``IndexError`` or ``ValueError``, which the caller turns into
    one ``ValueError``.
    """
    size, clsid, flags = struct.unpack_from("<I16sI", data, 0)
    if size != _HEADER_SIZE or clsid != _LINK_CLSID:
        raise ValueError("not a shortcut: the header is not a Shell Link header")
    at = _HEADER_SIZE
    if flags & _HAS_ITEM_LIST:
        (length,) = struct.unpack_from("<H", data, at)
        at += 2 + length
    if not flags & _HAS_LINK_INFO:
        return None
    info = data[at:]
    _, header_size, info_flags, _, base_at, _, suffix_at = struct.unpack_from("<7I", info, 0)
    if not info_flags & _LOCAL_BASE_PATH:
        return None
    if header_size >= _INFO_HEADER_SIZE:
        wide_base_at, wide_suffix_at = struct.unpack_from("<II", info, 28)
        if wide_base_at != 0:
            return _wide_text(info, wide_base_at) + _wide_text(info, wide_suffix_at)
    return _ansi_text(info, base_at) + _ansi_text(info, suffix_at)


def _ansi_text(data: bytes, start: int) -> str:
    """Return the zero-ended ANSI text at ``start``; ``ValueError`` if it never ends."""
    end = data.index(b"\0", start)
    return data[start:end].decode(_ANSI, errors="replace")


def _wide_text(data: bytes, start: int) -> str:
    """Return the zero-ended UTF-16 text at ``start``; ``IndexError`` if it never ends."""
    for end in range(start, len(data) - 1, 2):
        if data[end : end + 2] == b"\0\0":
            return data[start:end].decode("utf-16-le")
    raise IndexError("the UTF-16 text runs past the end of the shortcut")


class ShortcutState(enum.Enum):
    """How a shortcut already in the service folder compares with the one to be made."""

    MISSING = "missing"
    SAME = "same"
    DIFFERENT = "different"


@dataclass(frozen=True)
class ShortcutJudgment:
    """A judged shortcut. ``points_at`` is where a different one points, when it can be read."""

    state: ShortcutState
    points_at: str | None = None


def judge_shortcut(path: Path, target: Path) -> ShortcutJudgment:
    """Judge the shortcut at ``path`` against one that would open ``target``.

    Missing when there is no file; the same when it points at ``target`` (Windows paths, so
    letter case does not count); otherwise different, with where it points if that can be
    read.

    Raises:
        OSError: ``path`` exists but cannot be read (a folder sits there, say).

    """
    if not path.exists():
        return ShortcutJudgment(ShortcutState.MISSING)
    try:
        points_at = read_shortcut_target(path.read_bytes())
    except ValueError:
        return ShortcutJudgment(ShortcutState.DIFFERENT)
    if points_at is not None and PureWindowsPath(points_at) == PureWindowsPath(target):
        return ShortcutJudgment(ShortcutState.SAME)
    return ShortcutJudgment(ShortcutState.DIFFERENT, points_at)
