"""Run LibreOffice, Ghostscript and (when asked) Word on a ``.docx``.

The results are a PDF, a page count, page images and the position of every character
(spec section 4.2). Every program runs in its own process, inside a Windows job object
that ends it and everything it started when its time limit passes or this process ends,
and works in a temporary folder that is removed afterward. Nothing is written next to the
input file, and no existing file is replaced. LibreOffice is the reference renderer
(decision D4); Word is an optional second opinion.
"""

from __future__ import annotations

from .errors import ProgramMissingError, RenderError, RenderFailedError, RenderTimeoutError
from .ghostscript import GHOSTSCRIPT_TIMEOUT_S, characters, page_count, page_images
from .libreoffice import LIBREOFFICE_TIMEOUT_S, LibreOfficeProfile, convert, libreoffice_profile
from .positions import Char, Page
from .programs import GHOSTSCRIPT, LIBREOFFICE, POWERSHELL, Program, find_program
from .word import WORD_TIMEOUT_S, WordHost, default_word_host, word_to_pdf

__all__ = [
    "GHOSTSCRIPT",
    "GHOSTSCRIPT_TIMEOUT_S",
    "LIBREOFFICE",
    "LIBREOFFICE_TIMEOUT_S",
    "POWERSHELL",
    "WORD_TIMEOUT_S",
    "Char",
    "LibreOfficeProfile",
    "Page",
    "Program",
    "ProgramMissingError",
    "RenderError",
    "RenderFailedError",
    "RenderTimeoutError",
    "WordHost",
    "characters",
    "convert",
    "default_word_host",
    "find_program",
    "libreoffice_profile",
    "page_count",
    "page_images",
    "word_to_pdf",
]
