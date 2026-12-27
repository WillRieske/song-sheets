"""Fixtures the unit tests share."""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager

import pytest

from songsheets.commands import large_print as large_print_module
from songsheets.commands import service as service_module
from songsheets.fit import Measure
from songsheets.profile import CCLI_LICENSE_ENV
from tests.build_tree import sample_songs  # noqa: F401  (a fixture shared by build tests)
from tests.compose_helpers import LICENSE
from tests.drawing_helpers import draws  # noqa: F401  (a fixture shared by command tests)


@pytest.fixture
def lorem_license(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the CCLI license variable to the Lorem number for one test."""
    monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)


_REAL_CHOSEN_MEASURE = service_module.chosen_measure


@contextmanager
def _no_measure(warn: Callable[[str], None]) -> Iterator[tuple[Measure | None, str | None]]:
    """Stand in for ``chosen_measure``: yield no measure, so the files are built unfitted."""
    yield None, None


@pytest.fixture
def real_chosen_measure() -> Callable[
    [Callable[[str], None]], AbstractContextManager[tuple[Measure | None, str | None]]
]:
    """Return the real ``chosen_measure``, and keep ``no_real_fitting`` from replacing it.

    A test that asks for this fixture chooses a program itself (by stubbing ``pick_engine``).
    """
    return _REAL_CHOSEN_MEASURE


@pytest.fixture(autouse=True)
def no_real_fitting(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep every command from choosing a program, so no unit test draws a page.

    ``sheets service`` and ``sheets large-print`` fit by default; with this stand-in they build
    unfitted unless a test passes a ``SimMeasure`` itself. Ask for ``real_chosen_measure`` to
    run the real choice.
    """
    if "real_chosen_measure" in request.fixturenames:
        return
    monkeypatch.setattr(service_module, "chosen_measure", _no_measure)
    monkeypatch.setattr(large_print_module, "chosen_measure", _no_measure)
