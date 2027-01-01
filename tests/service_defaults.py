"""A fixture for the service command tests: no real ``service-defaults.txt`` reaches a result."""

from __future__ import annotations

from pathlib import Path

import pytest

from songsheets.service import defaults as defaults_module


@pytest.fixture
def defaults_only_inside_the_temp_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Ignore a ``service-defaults.txt`` found outside ``tmp_path``; keep the ones inside it.

    Import it into a test module and name it in the module's ``pytestmark``, so it applies to
    that module only.
    """
    real = defaults_module.find
    inside = tmp_path.resolve()

    def find(folder: Path) -> Path | None:
        found = real(folder)
        return found if found is not None and inside in found.resolve().parents else None

    monkeypatch.setattr(defaults_module, "find", find)
