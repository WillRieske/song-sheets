"""Fixtures the unit tests share."""

import pytest

from songsheets.profile import CCLI_LICENSE_ENV
from tests.compose_helpers import LICENSE


@pytest.fixture
def lorem_license(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the CCLI license variable to the Lorem number for one test."""
    monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)
