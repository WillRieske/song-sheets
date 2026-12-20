"""Draw Word files with LibreOffice for a command, each file once and one profile per run.

Shared by `sheets check --against` and `sheets build`, which compare a chart as it is drawn.
"""

import contextlib
import logging
from dataclasses import dataclass
from pathlib import Path

from songsheets import render
from songsheets.render.process import work_folder

_log = logging.getLogger(__name__)

PAGES_DPI = 100
"""The resolution of a ``--pages`` image: a letter page is 850 by 1100 pixels."""


@dataclass(frozen=True)
class Drawn:
    """One file as LibreOffice drew it: its page count and where every character is."""

    page_count: int
    pages: tuple[render.Page, ...]


def draw_file(
    docx: Path,
    *,
    profile: render.LibreOfficeProfile | None = None,
    images_to: Path | None = None,
) -> Drawn:
    """Render ``docx`` once and return its page count and characters.

    The PDF is made in a new work folder, which is removed afterward (a folder Windows will
    not let go of is logged, not raised). With ``images_to``, an existing folder, one image
    of each page is written there as ``<file name without .docx>-<page>.png``.

    Raises:
        render.RenderError: LibreOffice or Ghostscript is missing, timed out or failed.
        OSError: The work folder could not be made, or an image name is already taken.

    """
    with work_folder(quiet_removal=True) as folder:
        rendering = render.render(docx, folder, profile=profile)
        if images_to is not None:
            render.page_images(rendering.pdf, images_to, dpi=PAGES_DPI)
    return Drawn(rendering.page_count, rendering.pages)


class Drawings:
    """Draws each file at most once in one run, all with one LibreOffice profile.

    The profile is made at the first draw and removed by :meth:`close`. A draw that failed
    is kept too, and raised again when the same file is asked for, so a missing program or a
    time limit is met once, not once per use.
    """

    def __init__(self) -> None:
        """Start with nothing drawn and no profile."""
        self._stack = contextlib.ExitStack()
        self._profile: render.LibreOfficeProfile | None = None
        self._done: dict[Path, Drawn | Exception] = {}

    def draw(self, docx: Path, *, images_to: Path | None = None) -> Drawn:
        """Return ``docx`` as drawn; ``images_to`` counts only the first time it is asked for.

        Raises:
            render.RenderError: The render failed, now or when the file was first asked for.
            OSError: The same, for a failure on the disk.

        """
        if docx not in self._done:
            try:
                if self._profile is None:
                    self._profile = self._stack.enter_context(render.libreoffice_profile())
                self._done[docx] = draw_file(docx, profile=self._profile, images_to=images_to)
            except (render.RenderError, OSError) as error:
                self._done[docx] = error
        result = self._done[docx]
        if isinstance(result, Exception):
            raise result
        return result

    def close(self) -> None:
        """Remove the profile; a folder Windows will not let go of is logged, not raised."""
        try:
            self._stack.close()
        except OSError as error:
            _log.warning("profile-folder-left", extra={"error": str(error)})
