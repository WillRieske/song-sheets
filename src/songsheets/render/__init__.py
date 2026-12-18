"""Run LibreOffice, Ghostscript and (when asked) Word or OnlyOffice on a ``.docx``.

The results are a PDF, a page count, page images and the position of every character
(spec section 4.2). Every program runs in its own process, inside a Windows job object
that ends it and everything it started when its time limit passes or this process ends,
and works in a temporary folder that is removed afterward. Nothing is written next to the
input file, and no existing file is replaced. LibreOffice is the reference renderer
(decision D4); Word and OnlyOffice are optional second opinions.
"""

from __future__ import annotations

import enum
import logging
from dataclasses import dataclass
from pathlib import Path

from .errors import (
    ProgramMissingError,
    RenderError,
    RenderFailedError,
    RenderTimeoutError,
    WordLeftRunningWarning,
)
from .ghostscript import (
    GHOSTSCRIPT_TIMEOUT_S,
    characters,
    check_image_dpi,
    page_count,
    page_images,
)
from .libreoffice import LIBREOFFICE_TIMEOUT_S, LibreOfficeProfile, convert, libreoffice_profile
from .onlyoffice import ONLYOFFICE_TIMEOUT_S, onlyoffice_to_pdf
from .positions import Char, Page
from .programs import GHOSTSCRIPT, LIBREOFFICE, ONLYOFFICE, POWERSHELL, Program, find_program
from .word import WORD_TIMEOUT_S, WordHost, default_word_host, word_to_pdf

_log = logging.getLogger("songsheets.render")

__all__ = [
    "GHOSTSCRIPT",
    "GHOSTSCRIPT_TIMEOUT_S",
    "LIBREOFFICE",
    "LIBREOFFICE_TIMEOUT_S",
    "ONLYOFFICE",
    "ONLYOFFICE_TIMEOUT_S",
    "POWERSHELL",
    "WORD_TIMEOUT_S",
    "Char",
    "Engine",
    "LibreOfficeProfile",
    "Page",
    "Program",
    "ProgramMissingError",
    "RenderError",
    "RenderFailedError",
    "RenderTimeoutError",
    "Rendering",
    "WordHost",
    "WordLeftRunningWarning",
    "characters",
    "convert",
    "default_word_host",
    "find_program",
    "libreoffice_profile",
    "onlyoffice_to_pdf",
    "page_count",
    "page_images",
    "render",
    "word_to_pdf",
]


class Engine(enum.Enum):
    """Which program turns the ``.docx`` into a PDF (decision D4).

    ``LIBREOFFICE`` is the reference renderer, ``ONLYOFFICE`` is where the church opens and
    prints the sheets, and ``WORD`` is Microsoft Word.
    """

    LIBREOFFICE = "LibreOffice"
    ONLYOFFICE = "OnlyOffice"
    WORD = "Microsoft Word"


@dataclass(frozen=True)
class Rendering:
    """What `render` made: the PDF, its page count, its characters, and any page images."""

    pdf: Path
    page_count: int
    pages: tuple[Page, ...]
    images: tuple[Path, ...]


def render(
    docx: Path,
    out_dir: Path,
    *,
    engine: Engine = Engine.LIBREOFFICE,
    image_dpi: int | None = None,
    profile: LibreOfficeProfile | None = None,
    word_host: WordHost | None = None,
) -> Rendering:
    """Render ``docx`` into ``out_dir``: the PDF, its pages and characters, and maybe images.

    ``out_dir`` gets ``<stem>.pdf`` and, when ``image_dpi`` is given, ``<stem>-<n>.png``;
    no existing file is replaced. ``profile`` is used by LibreOffice, ``word_host`` by
    Word. OnlyOffice needs neither; its page count is the one the user prints.
    Raises `RenderFailedError` when the page count and the pages of text disagree.
    When a step after the conversion fails, the PDF this call wrote is removed (and
    `page_images` removes its own images), so a retry does not hit `FileExistsError`; a PDF
    that cannot be removed is logged (``pdf-left``) and the original error is raised. A bad
    ``image_dpi`` raises `TypeError` or `ValueError` before any program runs.
    """
    if image_dpi is not None:
        check_image_dpi(image_dpi)
    if engine is Engine.LIBREOFFICE:
        pdf = convert(docx, out_dir, "pdf", profile=profile)
    elif engine is Engine.ONLYOFFICE:
        pdf = onlyoffice_to_pdf(docx, out_dir)
    else:
        pdf = word_to_pdf(docx, out_dir, host=word_host)
    try:
        count = page_count(pdf)
        pages = characters(pdf)
        if len(pages) != count:
            raise RenderFailedError(
                GHOSTSCRIPT.name,
                None,
                f"{pdf.name} has {count} pages but text was read from {len(pages)}",
            )
        images = () if image_dpi is None else page_images(pdf, out_dir, dpi=image_dpi)
    except BaseException:
        try:
            pdf.unlink(missing_ok=True)
        except OSError:
            _log.warning("pdf-left", extra={"pdf": str(pdf)})
        raise
    return Rendering(pdf, count, pages, images)
