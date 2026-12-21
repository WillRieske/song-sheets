"""Fixtures the unit tests share."""

import pytest

from songsheets.profile import CCLI_LICENSE_ENV
from tests.build_tree import sample_songs  # noqa: F401  (a fixture shared by build tests)
from tests.compose_helpers import LICENSE
from tests.drawing_helpers import draws  # noqa: F401  (a fixture shared by command tests)


@pytest.fixture
def lorem_license(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the CCLI license variable to the Lorem number for one test."""
    monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)
