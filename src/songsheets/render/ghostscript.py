"""Ghostscript: a PDF's page count, page images and the position of every character."""

from __future__ import annotations

import shutil
from pathlib import Path

from .errors import RenderFailedError
from .positions import Page, parse_txtwrite
from .process import copy_to_new_file, run_limited, work_folder
from .programs import GHOSTSCRIPT, find_program

__all__ = [
    "GHOSTSCRIPT_TIMEOUT_S",
    "MAX_IMAGE_DPI",
    "MIN_IMAGE_DPI",
    "POSITION_DPI",
    "characters",
    "check_image_dpi",
    "page_count",
    "page_images",
]

GHOSTSCRIPT_TIMEOUT_S = 60.0
"""Each run took under half a second on 2026-12-08; the limit only stops a hang."""

POSITION_DPI = 7200
"""At 7200 dots per inch a unit of txtwrite output is 1/100 pt (spec section 6: 0.01 pt)."""

MIN_IMAGE_DPI = 10
MAX_IMAGE_DPI = 600


def _require_pdf(pdf: Path) -> None:
    """Raise FileNotFoundError when ``pdf`` is not a file."""
    if not pdf.is_file():
        raise FileNotFoundError(f"{pdf} does not exist")


def check_image_dpi(dpi: int) -> None:
    """Raise `TypeError` unless ``dpi`` is an int (not a bool), `ValueError` unless 10 to 600."""
    if isinstance(dpi, bool) or not isinstance(dpi, int):
        raise TypeError(f"dpi must be an int, not {type(dpi).__name__}")
    if not MIN_IMAGE_DPI <= dpi <= MAX_IMAGE_DPI:
        raise ValueError(f"dpi must be {MIN_IMAGE_DPI} to {MAX_IMAGE_DPI}, not {dpi}")


def _output_name(folder: Path, name: str) -> str:
    """Return ``folder / name`` for ``-sOutputFile``, with each ``%`` of the folder doubled.

    Ghostscript reads ``%d`` in an output name as the page number, so a ``%`` that is part
    of the folder's own name must be written ``%%``. ``name`` may hold a real ``%d``.
    """
    return folder.as_posix().replace("%", "%%") + "/" + name


def page_count(pdf: Path, *, timeout_s: float = GHOSTSCRIPT_TIMEOUT_S) -> int:
    """Return the number of pages in ``pdf``, from its page tree.

    Ghostscript reads a copy named ``in.pdf`` in a work folder it runs in, and is permitted
    to read only that name: it splits ``--permit-file-read`` at every ``;``, so the PDF's own
    path (which may hold one) cannot be passed. Raises `RenderFailedError` when the answer
    is not a number or is 0 (Ghostscript exits 0 for a file that is not a PDF).
    """
    _require_pdf(pdf)
    gs = find_program(GHOSTSCRIPT)
    with work_folder(quiet_removal=True) as work:
        shutil.copyfile(pdf, work / "in.pdf")
        finished = run_limited(
            GHOSTSCRIPT.name,
            [
                str(gs),
                "-q",
                "-dNODISPLAY",
                "--permit-file-read=in.pdf",
                "-c",
                "(in.pdf) (r) file runpdfbegin pdfpagecount = quit",
            ],
            timeout_s=timeout_s,
            cwd=work,
            temp_dir=work,
        )
    text = finished.stdout.strip()
    if not text.isdigit():
        raise RenderFailedError(GHOSTSCRIPT.name, 0, f"gave {text!r} as the page count")
    if int(text) == 0:
        raise RenderFailedError(GHOSTSCRIPT.name, 0, f"found no pages in {pdf.name}")
    return int(text)


def page_images(
    pdf: Path, out_dir: Path, *, dpi: int = 50, timeout_s: float = GHOSTSCRIPT_TIMEOUT_S
) -> tuple[Path, ...]:
    """Write one PNG per page into ``out_dir`` as ``<pdf stem>-<page>.png``; return them in order.

    Writes all or nothing: when any of the names is taken, `FileExistsError` names them
    and no image is written; when a copy fails partway, the images this call already
    wrote are removed.
    """
    _require_pdf(pdf)
    check_image_dpi(dpi)
    if not out_dir.is_dir():
        raise NotADirectoryError(f"{out_dir} is not a folder")
    count = page_count(pdf, timeout_s=timeout_s)
    targets = [out_dir / f"{pdf.stem}-{number}.png" for number in range(1, count + 1)]
    taken = [target.name for target in targets if target.exists()]
    if taken:
        raise FileExistsError(
            f"{', '.join(taken)} already exist in {out_dir}; render never replaces a file"
        )
    gs = find_program(GHOSTSCRIPT)
    with work_folder(quiet_removal=True) as work:
        run_limited(
            GHOSTSCRIPT.name,
            [
                str(gs),
                "-q",
                "-dNOPAUSE",
                "-dBATCH",
                "-dSAFER",
                "-sDEVICE=png16m",
                f"-r{dpi}",
                f"-sOutputFile={_output_name(work, 'page-%d.png')}",
                str(pdf.resolve()),
            ],
            timeout_s=timeout_s,
            temp_dir=work,
        )
        made = [work / f"page-{number}.png" for number in range(1, count + 1)]
        if not all(image.is_file() for image in made) or (work / f"page-{count + 1}.png").exists():
            raise RenderFailedError(
                GHOSTSCRIPT.name, 0, f"did not make exactly {count} page images"
            )
        written: list[Path] = []
        try:
            for image, target in zip(made, targets, strict=True):
                copy_to_new_file(image, target)
                written.append(target)
        except BaseException:
            for target in written:
                target.unlink(missing_ok=True)
            raise
    return tuple(targets)


def characters(pdf: Path, *, timeout_s: float = GHOSTSCRIPT_TIMEOUT_S) -> tuple[Page, ...]:
    """Return every page of ``pdf`` with the position of each character on it."""
    _require_pdf(pdf)
    gs = find_program(GHOSTSCRIPT)
    with work_folder(quiet_removal=True) as work:
        run_limited(
            GHOSTSCRIPT.name,
            [
                str(gs),
                "-q",
                "-dNOPAUSE",
                "-dBATCH",
                "-dSAFER",
                "-sDEVICE=txtwrite",
                "-dTextFormat=0",
                f"-r{POSITION_DPI}",
                f"-sOutputFile={_output_name(work, 'text.xml')}",
                str(pdf.resolve()),
            ],
            timeout_s=timeout_s,
            temp_dir=work,
        )
        output = work / "text.xml"
        if not output.is_file():
            raise RenderFailedError(GHOSTSCRIPT.name, 0, "wrote no text output")
        text = output.read_text(encoding="utf-8")
    return parse_txtwrite(text)
