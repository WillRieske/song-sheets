"""Stand-ins for the drawing helper, shared by the tests of ``check --against`` and ``build``.

The fixture ``draws`` replaces ``draw_file`` and the LibreOffice profile, so no test starts
LibreOffice or Ghostscript. Import it with ``Draws`` and ``fake_draw``.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from songsheets import render
from songsheets.commands import drawings as drawings_module
from songsheets.docx_io import read_docx
from tests.compare_helpers import drawn


@dataclass
class Draws:
    """What the stand-in renderer was asked for, and the profiles it was given."""

    calls: list[tuple[Path, Path | None, object]] = field(default_factory=list)
    profiles: list[object] = field(default_factory=list)

    @property
    def files(self) -> list[tuple[Path, Path | None]]:
        """Each file asked for and the folder its images were asked to go in, in order."""
        return [(docx, images_to) for docx, images_to, _ in self.calls]


def fake_draw(
    draws: Draws, error: Exception | None = None, fail_on: Path | None = None
) -> Callable[..., drawings_module.Drawn]:
    """Return a stand-in for ``draw_file`` that notes each call and draws with the helper.

    It writes one page image when asked for images. It raises ``error`` for every file, or,
    when ``fail_on`` is given, only for that file.
    """

    def draw_file(
        docx: Path, *, profile: object = None, images_to: Path | None = None
    ) -> drawings_module.Drawn:
        draws.calls.append((docx, images_to, profile))
        if error is not None and fail_on in (None, docx):
            raise error
        if images_to is not None:
            (images_to / f"{docx.stem}-1.png").write_bytes(b"png")
        return drawings_module.Drawn(1, drawn(read_docx(docx)))

    return draw_file


@pytest.fixture
def draws(monkeypatch: pytest.MonkeyPatch) -> Draws:
    """Replace the renderer and the LibreOffice profile; return what they were asked for."""
    recorded = Draws()
    sentinel = object()

    @contextlib.contextmanager
    def counting_profile() -> Iterator[object]:
        recorded.profiles.append(sentinel)
        yield sentinel

    monkeypatch.setattr(render, "libreoffice_profile", counting_profile)
    monkeypatch.setattr(drawings_module, "draw_file", fake_draw(recorded))
    return recorded
