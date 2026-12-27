"""Fitness functions: the six pure modules import the standard library and lower layers only."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.fitness.import_rules import (
    LAYERS,
    NEVER_IMPORTS,
    NOT_YET_WRITTEN,
    PACKAGE,
    PACKAGE_ROOT,
    SRC,
    allowed_internal,
    load_rules,
    module_files,
    unchecked_files,
    violations,
)

REPO = Path(__file__).resolve().parents[2]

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
            ("", PACKAGE_ROOT),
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
            ("f = __import__\nf('yaml')\n", "profile", "__import__"),
            (
                "import importlib\nf = importlib.import_module\nf('yaml')\n",
                "chords",
                "import_module",
            ),
            ("exec('import yaml')\n", "chords", "exec"),
            ("eval(\"__import__('yaml')\")\n", "chords", "eval"),
            ("import importlib\n", "chords", "importlib"),
            ("from importlib import util\n", "chords", "importlib"),
            ("import runpy\n", "chords", "runpy"),
            ("from pkgutil import get_data\n", "chords", "pkgutil"),
            ("from songsheets.profile import SIZE\n", PACKAGE_ROOT, "songsheets.profile"),
            ("import builtins\n", "chords", "builtins"),
            ("import zipimport\n", "chords", "zipimport"),
            ("import _imp\n", "chords", "_imp"),
            ("import _frozen_importlib\n", "chords", "_frozen_importlib"),
            ("import _frozen_importlib_external\n", "chords", "_frozen_importlib_external"),
            ("import code\n", "chords", "code"),
            ("f = compile\n", "chords", "compile"),
            ("x = __builtins__['__import__']\n", "chords", "__builtins__"),
            ("x = getattr(b, '__import__')\n", "chords", "as a string"),
            ("x = getattr(b, 'exec')\n", "chords", "as a string"),
            ("x = getattr(b, 'import_module')\n", "chords", "as a string"),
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

    @pytest.mark.parametrize(
        "source",
        ["import re\nx = re.compile('a')\n", "x = 'import the words'\n"],
        ids=["re.compile is an attribute", "an ordinary string"],
    )
    def test_ordinary_uses_of_compile_and_strings_are_not_reported(self, source: str) -> None:
        """When `compile` is an attribute or a string is ordinary, violations should be quiet.

        Function under test: :func:`tests.fitness.import_rules.violations`
        """
        # Arrange & Act
        found = violations(source, (PACKAGE,), "chords")

        # Assert
        assert found == []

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


class TestLoadRules:
    """Tests of load_rules, which reads the layer rules from pyproject.toml."""

    def test_the_layers_and_the_forbidden_pair_are_read_from_the_contracts(self) -> None:
        """When pyproject.toml holds both contracts, load_rules should return their rules.

        Function under test: :func:`tests.fitness.import_rules.load_rules`
        """
        # Arrange
        pyproject = {
            "tool": {
                "importlinter": {
                    "contracts": [
                        {
                            "type": "layers",
                            "layers": ["songsheets.c | songsheets.d", "songsheets.b"],
                        },
                        {
                            "type": "forbidden",
                            "source_modules": ["songsheets.d"],
                            "forbidden_modules": ["songsheets.b"],
                        },
                    ]
                }
            }
        }

        # Act
        layers, never = load_rules(pyproject)

        # Assert
        assert layers == (frozenset({"b"}), frozenset({"c", "d"}))
        assert never == {"d": frozenset({"b"})}

    @pytest.mark.parametrize(
        "pyproject",
        [
            {},
            {"tool": {"importlinter": {"contracts": []}}},
            {"tool": {"importlinter": {"contracts": [{"type": "layers", "layers": []}]}}},
            {"tool": {"importlinter": {"contracts": [{"type": "layers", "layers": ["a.b"]}]}}},
            {
                "tool": {
                    "importlinter": {
                        "contracts": [
                            {"type": "layers", "layers": ["songsheets.a"]},
                            {"type": "layers", "layers": ["songsheets.b"]},
                        ]
                    }
                }
            },
            {
                "tool": {
                    "importlinter": {
                        "contracts": [{"type": "layers", "layers": ["songsheets.a.b"]}]
                    }
                }
            },
        ],
        ids=[
            "no tool table",
            "no contracts",
            "empty layers",
            "layer outside the package",
            "two layers contracts",
            "a dotted submodule",
        ],
    )
    def test_a_missing_or_malformed_contract_raises(self, pyproject: dict[str, object]) -> None:
        """When the contracts are missing or malformed, load_rules should raise, not return none.

        Function under test: :func:`tests.fitness.import_rules.load_rules`
        """
        # Arrange & Act & Assert
        with pytest.raises(ValueError, match="import-linter"):
            load_rules(pyproject)

    def test_the_real_rules_are_the_six_modules_and_the_placement_pair(self) -> None:
        """When the real pyproject.toml is read, LAYERS should hold every module.

        Rule under test: one source of truth for the layer order, with placement never
        importing metrics.
        """
        # Arrange & Act
        names = {name for layer in LAYERS for name in layer}

        # Assert
        assert names == {
            "profile",
            "metrics",
            "chords",
            "chordpro",
            "placement",
            "docx_io",
            "files",
            "render",
            "check",
            "importers",
            "notes",
            "service",
            "compose",
            "compare",
            "fit",
            "commands",
            "cli",
        }
        assert {
            "placement": frozenset({"metrics"}),
            "check": frozenset({"render", "commands", "cli"}),
        } == NEVER_IMPORTS


class TestModuleFiles:
    """Tests of module_files."""

    def test_a_single_file_module_is_found(self, tmp_path: Path) -> None:
        """When a module is one file, module_files should return that file.

        Function under test: :func:`tests.fitness.import_rules.module_files`
        """
        # Arrange
        (tmp_path / "chords.py").write_text("", encoding="utf-8")

        # Act
        files = module_files("chords", tmp_path)

        # Assert
        assert files == [tmp_path / "chords.py"]

    def test_a_package_module_returns_every_file_under_the_folder(self, tmp_path: Path) -> None:
        """When a module is a package folder, module_files should return every file in it.

        Function under test: :func:`tests.fitness.import_rules.module_files`
        """
        # Arrange
        package = tmp_path / "chordpro"
        (package / "deep").mkdir(parents=True)
        for relative in ("__init__.py", "reader.py", "deep/more.py"):
            (package / relative).write_text("", encoding="utf-8")
        (tmp_path / "other.py").write_text("", encoding="utf-8")

        # Act
        files = module_files("chordpro", tmp_path)

        # Assert
        assert files == [
            package / "__init__.py",
            package / "deep" / "more.py",
            package / "reader.py",
        ]

    def test_a_pyw_file_is_source_too(self, tmp_path: Path) -> None:
        """When a module has a `.pyw` file, module_files should return it, so it is scanned.

        Function under test: :func:`tests.fitness.import_rules.module_files`
        """
        # Arrange
        (tmp_path / "chords.pyw").write_text("", encoding="utf-8")
        package = tmp_path / "chordpro"
        package.mkdir()
        (package / "reader.pyw").write_text("", encoding="utf-8")
        (package / "notes.txt").write_text("", encoding="utf-8")

        # Act
        single = module_files("chords", tmp_path)
        folder = module_files("chordpro", tmp_path)

        # Assert
        assert single == [tmp_path / "chords.pyw"]
        assert folder == [package / "reader.pyw"]

    def test_an_absent_module_has_no_files(self, tmp_path: Path) -> None:
        """When a module has neither a file nor a folder, module_files should return nothing.

        Function under test: :func:`tests.fitness.import_rules.module_files`
        """
        # Arrange & Act
        files = module_files("chordpro", tmp_path)

        # Assert
        assert files == []


class TestUncheckedFiles:
    """Tests of unchecked_files."""

    @pytest.mark.parametrize("name", ["stray.pyw", "stray.py", "stray.pyc", "stray.pyd"])
    def test_an_importable_file_that_is_not_checked_is_listed(
        self, tmp_path: Path, name: str
    ) -> None:
        """When an importable file is not in `checked`, unchecked_files should list it.

        Function under test: :func:`tests.fitness.import_rules.unchecked_files`
        """
        # Arrange
        (tmp_path / name).write_text("", encoding="utf-8")

        # Act
        found = unchecked_files(tmp_path, set())

        # Assert
        assert found == [name]

    def test_checked_data_and_cache_files_are_not_listed(self, tmp_path: Path) -> None:
        """When a file is checked, not importable, or in `__pycache__`, it should not be listed.

        Function under test: :func:`tests.fitness.import_rules.unchecked_files`
        """
        # Arrange
        checked = tmp_path / "chords.py"
        checked.write_text("", encoding="utf-8")
        (tmp_path / "py.typed").write_text("", encoding="utf-8")
        (tmp_path / "__pycache__").mkdir()
        (tmp_path / "__pycache__" / "chords.cpython-312.pyc").write_text("", encoding="utf-8")

        # Act
        found = unchecked_files(tmp_path, {checked})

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
            ("files", {"profile", "metrics", "chords"}),
            ("render", {"profile", "metrics", "chords"}),
            (
                "check",
                {"profile", "metrics", "chords", "chordpro", "placement", "docx_io", "files"},
            ),
            (
                "importers",
                {
                    "profile",
                    "metrics",
                    "chords",
                    "chordpro",
                    "placement",
                    "docx_io",
                    "files",
                    "render",
                },
            ),
            (
                "notes",
                {
                    "profile",
                    "metrics",
                    "chords",
                    "chordpro",
                    "placement",
                    "docx_io",
                    "files",
                    "render",
                },
            ),
            (
                "service",
                {
                    "profile",
                    "metrics",
                    "chords",
                    "chordpro",
                    "placement",
                    "docx_io",
                    "files",
                    "render",
                },
            ),
            (
                "compose",
                {
                    "profile",
                    "metrics",
                    "chords",
                    "chordpro",
                    "placement",
                    "docx_io",
                    "files",
                    "render",
                    "check",
                    "importers",
                    "notes",
                    "service",
                },
            ),
            (
                "compare",
                {
                    "profile",
                    "metrics",
                    "chords",
                    "chordpro",
                    "placement",
                    "docx_io",
                    "files",
                    "render",
                    "check",
                    "importers",
                    "notes",
                    "service",
                },
            ),
            (
                "fit",
                {
                    "profile",
                    "metrics",
                    "chords",
                    "chordpro",
                    "placement",
                    "docx_io",
                    "files",
                    "render",
                    "check",
                    "importers",
                    "notes",
                    "service",
                    "compose",
                    "compare",
                },
            ),
            (
                "commands",
                {
                    "profile",
                    "metrics",
                    "chords",
                    "chordpro",
                    "placement",
                    "docx_io",
                    "files",
                    "render",
                    "check",
                    "importers",
                    "notes",
                    "service",
                    "compose",
                    "compare",
                    "fit",
                },
            ),
            (
                "cli",
                {
                    "profile",
                    "metrics",
                    "chords",
                    "chordpro",
                    "placement",
                    "docx_io",
                    "files",
                    "render",
                    "check",
                    "importers",
                    "notes",
                    "service",
                    "compose",
                    "compare",
                    "fit",
                    "commands",
                },
            ),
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

    def test_the_package_root_may_import_no_module(self) -> None:
        """When asked for the package root, allowed_internal should allow nothing.

        Function under test: :func:`tests.fitness.import_rules.allowed_internal`
        """
        # Arrange & Act
        allowed = allowed_internal(PACKAGE_ROOT)

        # Assert
        assert allowed == frozenset()

    def test_an_unknown_module_raises(self) -> None:
        """When asked for a name that is not in LAYERS, allowed_internal should raise KeyError.

        Function under test: :func:`tests.fitness.import_rules.allowed_internal`
        """
        # Arrange & Act & Assert
        with pytest.raises(KeyError, match="no_such_module"):
            allowed_internal("no_such_module")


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

    def test_the_package_init_imports_nothing_first_party(self) -> None:
        """When the package's __init__.py is read, it should import no first-party module.

        Rule under test: every module imports `songsheets/__init__.py` first, so it holds
        to the standard library only and may not pull in a layer.
        """
        # Arrange
        source = (SRC / "__init__.py").read_text(encoding="utf-8")

        # Act
        found = violations(source, (PACKAGE,), PACKAGE_ROOT)

        # Assert
        assert found == []

    def test_every_source_file_is_the_init_or_belongs_to_a_module(self) -> None:
        """When the source folder is listed, every importable file should be a checked one.

        Rule under test: a file under src/songsheets/ that is not `__init__.py` or part of a
        module in LAYERS would never be scanned, so it fails here. That includes a `.pyw`
        file, which Windows imports like a `.py` one.
        """
        # Arrange
        checked = {path for name in ALL_MODULES for path in module_files(name)}
        checked.add(SRC / "__init__.py")

        # Act
        unchecked = unchecked_files(SRC, checked)

        # Assert
        assert unchecked == []

    def test_no_local_test_lives_under_the_fitness_folder(self) -> None:
        """When the fitness tests are read, none of them should carry the `local` marker.

        Rule under test: CI and the gate's fitness line run tests/fitness/ without
        `-m "not local"`, so a `local` test there would run where the user's files are absent.
        """
        # Arrange
        fitness = REPO / "tests" / "fitness"
        marker = "pytest.mark." + "local"

        # Act
        offenders = sorted(
            path.name
            for path in fitness.glob("*.py")
            if path.name != Path(__file__).name and marker in path.read_text(encoding="utf-8")
        )

        # Assert
        assert offenders == []

    def test_the_source_folder_is_where_the_modules_live(self) -> None:
        """When the checks look for module files, the folder they read should exist.

        Rule under test: the SRC path the checks read exists, so a move cannot empty them.
        """
        # Arrange & Act
        exists = SRC.is_dir()

        # Assert
        assert exists
