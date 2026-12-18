"""Convert a ``.docx`` to PDF with OnlyOffice's converter, ``x2t.exe``.

The user reads and prints every sheet in OnlyOffice Desktop Editors, so its page count is
the one that matters: on 2026-12-17 a file LibreOffice drew on five pages took six there.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Mapping
from pathlib import Path
from xml.sax.saxutils import escape

from .errors import ProgramMissingError, RenderFailedError
from .process import copy_to_new_file, output_tail, run_limited, work_folder
from .programs import ONLYOFFICE, find_program

__all__ = ["ONLYOFFICE_TIMEOUT_S", "fonts_folder", "onlyoffice_to_pdf", "params_xml"]

ONLYOFFICE_TIMEOUT_S = 120.0
_PDF_FORMAT = 513  # x2t's format code for PDF output
_FONT_INDEX = "AllFonts.js"
_XML_HEADER = '<?xml version="1.0" encoding="utf-8"?>'


def fonts_folder(environ: Mapping[str, str] | None = None) -> Path:
    """Return the folder holding OnlyOffice's font index, which it writes on first start.

    Raises:
        ProgramMissingError: ``LOCALAPPDATA`` is not set to a full path, or the index is not
            there.

    """
    environ = os.environ if environ is None else environ
    local = environ.get("LOCALAPPDATA", "").strip()
    if not local or not Path(local).is_absolute():
        raise ProgramMissingError(
            "OnlyOffice's font index",
            [],
            "The LOCALAPPDATA environment variable is not set to a full path, so OnlyOffice's "
            "data folder cannot be found.",
        )
    base = Path(local)
    folder = base / "ONLYOFFICE" / "DesktopEditors" / "data" / "fonts"
    if not (folder / _FONT_INDEX).is_file():
        raise ProgramMissingError(
            "OnlyOffice's font index",
            [str(folder / _FONT_INDEX)],
            "Open OnlyOffice once so it writes the index.",
        )
    return folder


def params_xml(source: Path, target: Path, fonts: Path) -> str:
    """Return the parameter file ``x2t.exe`` takes: the files, the format and the fonts."""
    fields = {
        "m_sFileFrom": str(source),
        "m_sFileTo": str(target),
        "m_nFormatTo": str(_PDF_FORMAT),
        "m_sAllFontsPath": str(fonts / _FONT_INDEX),
        "m_sFontDir": str(fonts),
    }
    body = "".join(f"<{name}>{escape(value)}</{name}>" for name, value in fields.items())
    return f"{_XML_HEADER}<TaskQueueDataConvert>{body}</TaskQueueDataConvert>"


def onlyoffice_to_pdf(
    docx: Path, out_dir: Path, *, timeout_s: float = ONLYOFFICE_TIMEOUT_S
) -> Path:
    """Convert ``docx`` with OnlyOffice and return ``out_dir / <docx stem>.pdf``.

    OnlyOffice works on a copy in a temporary folder, so nothing is written next to
    ``docx``.

    Raises:
        FileNotFoundError: ``docx`` does not exist.
        NotADirectoryError: ``out_dir`` is not a folder.
        FileExistsError: The target already exists, before the converter runs or when it
            appeared during the run; render never replaces a file.
        ProgramMissingError: ``x2t.exe`` or its font index is not found.
        RenderTimeoutError: The converter did not finish in ``timeout_s``.
        RenderFailedError: The converter exited with an error, or exited 0 and wrote no PDF.

    """
    if not docx.is_file():
        raise FileNotFoundError(f"{docx} does not exist")
    if not out_dir.is_dir():
        raise NotADirectoryError(f"{out_dir} is not a folder")
    target = out_dir / f"{docx.stem}.pdf"
    if target.exists():
        raise FileExistsError(f"{target} already exists; render never replaces a file")
    converter = find_program(ONLYOFFICE)
    fonts = fonts_folder()
    with work_folder(quiet_removal=True) as work:
        copy = work / "input.docx"
        shutil.copyfile(docx, copy)
        made = work / "output.pdf"
        temp = work / "temp"
        temp.mkdir()
        params = work / "params.xml"
        params.write_text(params_xml(copy, made, fonts), encoding="utf-8")
        finished = run_limited(
            ONLYOFFICE.name,
            [str(converter), str(params)],
            timeout_s=timeout_s,
            cwd=work,
            temp_dir=temp,
        )
        if not made.is_file():
            raise RenderFailedError(
                ONLYOFFICE.name,
                0,
                f"wrote no PDF for {docx.name}: {output_tail(finished.stdout, finished.stderr)}",
            )
        copy_to_new_file(made, target)
    return target
