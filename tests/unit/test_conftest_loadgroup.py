"""Unit tests for the xdist group suffix hook in tests/conftest.py."""

from __future__ import annotations

from types import SimpleNamespace
from typing import cast

import pytest

from tests.conftest import pytest_collection_modifyitems


class _NodeId:
    """A stand-in for pytest's node id type: a string that can be parsed back."""

    def __init__(self, value: str) -> None:
        self.value = value

    @classmethod
    def parse(cls, value: str) -> _NodeId:
        return cls(value)


class _Item:
    """A stand-in test item in one xdist group, whose id is ``_id`` (like pytest 9.2)."""

    def __init__(self, nodeid: str, group: str, *, stuck: bool = False) -> None:
        self._id = _NodeId(nodeid)
        self._stuck = nodeid
        self.stuck = stuck
        self.group = group

    @property
    def nodeid(self) -> str:
        return self._stuck if self.stuck else self._id.value

    def iter_markers(self, name: str) -> list[SimpleNamespace]:
        assert name == "xdist_group"
        return [SimpleNamespace(args=(self.group,), kwargs={})]


def _config(*, loadgroup: bool) -> SimpleNamespace:
    """Return a stand-in config whose --dist is loadgroup (or not)."""
    return SimpleNamespace(option=SimpleNamespace(loadgroup=loadgroup))


def _run(item: _Item, *, loadgroup: bool) -> None:
    """Run the hook on ``item`` alone."""
    pytest_collection_modifyitems(
        cast("pytest.Config", _config(loadgroup=loadgroup)), cast("list[pytest.Item]", [item])
    )


class TestAddGroupSuffix:
    """Tests of pytest_collection_modifyitems."""

    def test_a_missing_suffix_is_added(self) -> None:
        """When an item's id lacks its @group suffix, the hook should add it.

        Function under test: :func:`tests.conftest.pytest_collection_modifyitems`
        """
        # Arrange
        item = _Item("tests/lorem.py::test_a", "render")

        # Act
        _run(item, loadgroup=True)

        # Assert
        assert item.nodeid == "tests/lorem.py::test_a@render"

    def test_an_id_that_already_has_the_suffix_is_left_alone(self) -> None:
        """When xdist already added the suffix, the hook should not double it.

        Function under test: :func:`tests.conftest.pytest_collection_modifyitems`
        """
        # Arrange
        item = _Item("tests/lorem.py::test_a@render", "render")

        # Act
        _run(item, loadgroup=True)

        # Assert
        assert item.nodeid == "tests/lorem.py::test_a@render"

    def test_a_suffix_that_does_not_stick_is_a_usage_error(self) -> None:
        """When the id still lacks the suffix after it was set, the hook should fail loudly.

        Function under test: :func:`tests.conftest.pytest_collection_modifyitems`
        """
        # Arrange
        item = _Item("tests/lorem.py::test_a", "render", stuck=True)

        # Act & Assert
        with pytest.raises(pytest.UsageError, match="@render"):
            _run(item, loadgroup=True)

    def test_nothing_happens_without_loadgroup(self) -> None:
        """When --dist is not loadgroup, the hook should leave every id alone.

        Function under test: :func:`tests.conftest.pytest_collection_modifyitems`
        """
        # Arrange
        item = _Item("tests/lorem.py::test_a", "render", stuck=True)

        # Act
        _run(item, loadgroup=False)

        # Assert
        assert item.nodeid == "tests/lorem.py::test_a"
