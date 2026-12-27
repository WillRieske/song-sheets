"""The real ``measure``: draw a document with OnlyOffice or LibreOffice and read the pages.

This is the one module of ``fit`` that reaches a renderer (spec section 7). It starts no
process of its own: ``render`` runs each program inside its job object, with its time limit,
and the work folder is removed when a measurement is returned or fails.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from songsheets import render
from songsheets.docx_io import Document, DocxError, to_bytes
from songsheets.fit.landing import FitError, Measured, measured
from songsheets.fit.passes import Measure
from songsheets.render.onlyoffice import fonts_folder
from songsheets.render.process import work_folder

_FALLBACK_NOTE = (
    "fitted with LibreOffice, because OnlyOffice was not found; "
    "OnlyOffice may break pages differently"
)
_FILE_NAME = "fit.docx"


def pick_engine() -> tuple[render.Engine, str | None]:
    """Return the program to fit with, and a note when it is not OnlyOffice.

    OnlyOffice is used when its converter and its font index are both found; else LibreOffice,
    with a note for the reports.

    Raises:
        FitError: Neither OnlyOffice nor LibreOffice was found.

    """
    try:
        render.find_program(render.ONLYOFFICE)
        fonts_folder()
    except render.ProgramMissingError:
        pass
    else:
        return render.Engine.ONLYOFFICE, None
    try:
        render.find_program(render.LIBREOFFICE)
    except render.ProgramMissingError as missing:
        raise FitError("neither OnlyOffice nor LibreOffice was found") from missing
    return render.Engine.LIBREOFFICE, _FALLBACK_NOTE


def render_measure(
    engine: render.Engine, profile: render.LibreOfficeProfile | None = None
) -> Measure:
    """Return a ``measure`` that draws a document with ``engine`` and reads the pages.

    With a ``profile``, LibreOffice draws every document with it (see :func:`measuring`);
    without one each drawing makes and removes a profile of its own.
    """

    def measure(document: Document) -> Measured:
        """Draw ``document`` and say where each of its lines landed.

        Raises:
            FitError: The file could not be written or drawn, or its text is not the
                document's.

        """
        try:
            data = to_bytes(document)
            with work_folder(quiet_removal=True) as folder:
                docx = folder / _FILE_NAME
                docx.write_bytes(data)
                rendering = render.render(docx, folder, engine=engine, profile=profile)
                return measured(document, rendering.pages)
        except (render.RenderError, OSError, DocxError) as error:
            raise FitError(f"{engine.value} could not draw the file: {error}") from error

    return measure


@contextmanager
def measuring(engine: render.Engine) -> Iterator[Measure]:
    """Yield a ``measure`` whose drawings all share one LibreOffice profile.

    A fresh LibreOffice profile costs about 12 s on each drawing, and a fit draws many times,
    so the profile lives as long as the block. OnlyOffice needs no profile.
    """
    if engine is render.Engine.LIBREOFFICE:
        with render.libreoffice_profile() as profile:
            yield render_measure(engine, profile)
    else:
        yield render_measure(engine)
