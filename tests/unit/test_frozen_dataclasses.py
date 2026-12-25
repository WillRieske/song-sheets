"""Every dataclass of the pure core is frozen, except the two named here.

One test covers them all: mutation testing turns each ``@dataclass(frozen=True)`` into
``frozen=False``, and nothing else notices that. The classes are found by looking, never by
their own ``frozen`` flag, which is the thing under test.
"""

from __future__ import annotations

import dataclasses
import importlib
import importlib.util
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DRIVER_PATH = REPO_ROOT / "scripts" / "mutation_run.py"

NOT_FROZEN = frozenset(
    {
        "songsheets.chordpro._Open",
        "songsheets.service.description._Reader",
    }
)
"""The dataclasses that are not frozen. Everything else in the pure core must be."""

MODULES_WITH_FROZEN_CLASSES = (
    "songsheets.chordpro",
    "songsheets.compose.arrange",
    "songsheets.compose.chordline",
    "songsheets.compose.combined",
    "songsheets.compose.large_print",
    "songsheets.compose.model",
    "songsheets.compose.roadmap",
    "songsheets.service.model",
)
"""Modules known to hold a frozen dataclass: the search must find one in each."""


def _pure_core_modules() -> tuple[str, ...]:
    """Return the module names the mutation driver calls the pure core."""
    spec = importlib.util.spec_from_file_location("mutation_run_pure_core", DRIVER_PATH)
    assert spec is not None and spec.loader is not None
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    return tuple(driver.PURE_CORE)


def _full_name(cls: type) -> str:
    """Return a class's module and name, as ``NOT_FROZEN`` writes it."""
    return f"{cls.__module__}.{cls.__qualname__}"


def _dataclasses_of(module_name: str) -> list[type]:
    """Return every dataclass defined in a module, frozen or not.

    It finds only dataclasses defined at module level, not ones nested in a function or class.
    """
    module = importlib.import_module(module_name)
    return [
        value
        for value in vars(module).values()
        if isinstance(value, type)
        and dataclasses.is_dataclass(value)
        and value.__module__ == module_name
    ]


EVERY_DATACLASS = [cls for name in _pure_core_modules() for cls in _dataclasses_of(name)]
MEANT_FROZEN = [cls for cls in EVERY_DATACLASS if _full_name(cls) not in NOT_FROZEN]


def _assign_first_field(cls: type) -> None:
    """Assign to the first field of a bare instance of a dataclass."""
    instance: object = object.__new__(cls)  # no constructor arguments are needed this way
    setattr(instance, dataclasses.fields(cls)[0].name, None)


class TestFrozenDataclasses:
    """Tests that the pure core's dataclasses cannot be changed after they are made."""

    @pytest.mark.parametrize("cls", MEANT_FROZEN, ids=_full_name)
    def test_a_field_cannot_be_assigned(self, cls: type) -> None:
        """When a field of a pure-core dataclass is assigned, the assignment should raise.

        Rule under test: each dataclass of the pure core that ``NOT_FROZEN`` does not name
        is frozen.
        """
        # Act / Assert
        with pytest.raises(dataclasses.FrozenInstanceError):
            _assign_first_field(cls)

    def test_the_search_finds_the_known_classes(self) -> None:
        """When the pure core is searched, the search should find a class in each known module.

        Rule under test: ``MEANT_FROZEN`` holds a class from every module that has one.

        An empty search would make the test above a skipped one, which nobody reads.
        """
        # Act
        found = {cls.__module__ for cls in MEANT_FROZEN}

        # Assert
        assert MEANT_FROZEN
        assert set(MODULES_WITH_FROZEN_CLASSES) <= found

    def test_every_exception_is_still_not_frozen(self) -> None:
        """When a class is listed as not frozen, the list should name a class that takes it.

        Rule under test: each ``NOT_FROZEN`` class exists and takes an assignment.

        A listed class that was frozen or removed must leave the list.
        """
        # Arrange
        by_name = {_full_name(cls): cls for cls in EVERY_DATACLASS}

        # Act / Assert
        assert set(by_name) >= NOT_FROZEN
        for name in sorted(NOT_FROZEN):
            _assign_first_field(by_name[name])  # raises FrozenInstanceError if frozen
