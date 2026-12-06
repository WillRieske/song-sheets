"""Fitness functions: the six pure modules import the standard library and lower layers only."""

from __future__ import annotations

import pytest

from tests.fitness.import_rules import (
    LAYERS,
    NOT_YET_WRITTEN,
    PACKAGE,
    SRC,
    allowed_internal,
    module_files,
    violations,
)

ALL_MODULES = sorted(name for layer in LAYERS for name in layer)


class TestViolations:
    """Tests of the import rule itself, on small source strings."""

    @pytest.mark.parametrize(
        ("source", "owner"),
        [
            ("import json\nfrom pathlib import Path\n", "profile"),
            ("from __future__ import annotations\n", "metrics"),
            ("from songsheets.profile import SIZE\n", "chords"),
            ("from songsheets.profile import SIZE\n", "metrics"),
            ("from songsheets.metrics import width\n", "chords"),
            ("from songsheets.profile import SIZE\n", "placement"),
            ("from .chords import Chord\n", "chordpro"),
            ("from . import profile\n", "docx_io"),
            ("import songsheets.chords\n", "placement"),
        ],
    )
    def test_allowed_imports_are_not_reported(self, source: str, owner: str) -> None:
        """When an import is allowed, violations should report nothing.

        Function under test: :func:`tests.fitness.import_rules.violations`
        """
        # Arrange & Act
        found = violations(source, (PACKAGE,), owner)

        # Assert
        assert found == []

    @pytest.mark.parametrize(
        ("source", "owner", "fragment"),
        [
            ("import yaml\n", "profile", "yaml"),
            ("from fontTools import ttLib\n", "metrics", "fontTools"),
            ("from songsheets.placement import gap\n", "chords", "songsheets.placement"),
            ("from songsheets.chords import Chord\n", "profile", "songsheets.chords"),
            ("from songsheets.docx_io import read\n", "placement", "songsheets.docx_io"),
            ("from .chordpro import parse\n", "placement", "songsheets.chordpro"),
            ("from songsheets import metrics\n", "placement", "songsheets.metrics"),
            ("from songsheets.chords import Chord\n", "metrics", "songsheets.chords"),
            ("from songsheets.docx_io import read\n", "chordpro", "songsheets.docx_io"),
            ("from songsheets.metrics import width\n", "profile", "songsheets.metrics"),
            ("from . import compose\n", "chords", "songsheets.compose"),
            ("import songsheets\n", "chords", "songsheets"),
            ("x = __import__('yaml')\n", "profile", "dynamic import"),
            ("import importlib\nimportlib.import_module('yaml')\n", "profile", "dynamic import"),
        ],
    )
    def test_forbidden_imports_are_reported(self, source: str, owner: str, fragment: str) -> None:
        """When an import is not allowed, violations should name it.

        Function under test: :func:`tests.fitness.import_rules.violations`
        """
        # Arrange & Act
        found = violations(source, (PACKAGE,), owner)

        # Assert
        assert any(fragment in line for line in found), found

    def test_a_relative_import_inside_a_package_resolves_against_that_package(self) -> None:
        """When a file in songsheets/chordpro/ imports `..profile`, violations should allow it.

        Function under test: :func:`tests.fitness.import_rules.violations`
        """
        # Arrange
        source = "from ..profile import SIZE\nfrom . import reader\n"

        # Act
        found = violations(source, (PACKAGE, "chordpro"), "chordpro")

        # Assert
        assert found == []


class TestAllowedInternal:
    """Tests of allowed_internal."""

    @pytest.mark.parametrize(
        ("module", "expected"),
        [
            ("profile", set()),
            ("metrics", {"profile"}),
            ("chords", {"profile", "metrics"}),
            ("chordpro", {"profile", "metrics", "chords"}),
            ("placement", {"profile", "chords"}),
            ("docx_io", {"profile", "metrics", "chords"}),
        ],
    )
    def test_each_module_may_import_the_lower_layers(self, module: str, expected: set[str]) -> None:
        """When asked for a module, allowed_internal should give the layers below it.

        That is the lower layers it may import, less the ones it never imports.

        Function under test: :func:`tests.fitness.import_rules.allowed_internal`
        """
        # Arrange & Act
        allowed = allowed_internal(module)

        # Assert
        assert allowed == expected

    def test_an_unknown_module_raises(self) -> None:
        """When asked for a name that is not in LAYERS, allowed_internal should raise KeyError.

        Function under test: :func:`tests.fitness.import_rules.allowed_internal`
        """
        # Arrange & Act & Assert
        with pytest.raises(KeyError, match="compose"):
            allowed_internal("compose")


class TestModuleSources:
    """The real source tree, checked against the rules."""

    @pytest.mark.parametrize("module", ALL_MODULES)
    def test_module_imports_only_the_standard_library_and_lower_layers(self, module: str) -> None:
        """When a module's sources are read, they should import nothing it may not import.

        Rule under test: a pure module imports the standard library and lower layers only.
        A module with no file has nothing to check here; the next test covers that case.
        """
        # Arrange
        files = module_files(module)

        # Act
        found = {
            str(path.relative_to(SRC)): violations(
                path.read_text(encoding="utf-8"),
                (PACKAGE, *path.relative_to(SRC).parent.parts),
                module,
            )
            for path in files
        }

        # Assert
        assert {path: lines for path, lines in found.items() if lines} == {}

    @pytest.mark.parametrize("module", ALL_MODULES)
    def test_a_module_with_no_file_is_listed_as_not_yet_written(self, module: str) -> None:
        """When a module has no source file, NOT_YET_WRITTEN should list it.

        Rule under test: a module absent from the repository passes only while listed.
        """
        # Arrange & Act
        files = module_files(module)

        # Assert
        assert files or module in NOT_YET_WRITTEN, (
            f"{module} has no source file and is not listed in NOT_YET_WRITTEN "
            "(tests/fitness/import_rules.py)"
        )

    @pytest.mark.parametrize("module", ALL_MODULES)
    def test_a_module_listed_as_not_yet_written_has_no_file(self, module: str) -> None:
        """When a module has a source file, NOT_YET_WRITTEN should not list it.

        Rule under test: a module with a source file is taken off NOT_YET_WRITTEN.
        """
        # Arrange & Act
        files = module_files(module)

        # Assert
        assert module not in NOT_YET_WRITTEN or files == [], (
            f"{module} now exists ({[p.name for p in files]}): remove it from NOT_YET_WRITTEN "
            "in tests/fitness/import_rules.py so its imports are checked"
        )

    def test_every_listed_name_is_one_of_the_six_modules(self) -> None:
        """When NOT_YET_WRITTEN is read, every name in it should be one of the six modules.

        Rule under test: NOT_YET_WRITTEN names only modules that LAYERS knows.
        """
        # Arrange & Act
        unknown = NOT_YET_WRITTEN - set(ALL_MODULES)

        # Assert
        assert unknown == set()

    def test_the_source_folder_is_where_the_modules_live(self) -> None:
        """When the checks look for module files, the folder they read should exist.

        Rule under test: the SRC path the checks read exists, so a move cannot empty them.
        """
        # Arrange & Act
        exists = SRC.is_dir()

        # Assert
        assert exists
