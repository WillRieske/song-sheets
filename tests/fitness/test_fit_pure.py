"""Fitness function: the passes of `fit` touch no file, process or renderer (spec section 7)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from tests.fitness.import_rules import SRC

_PURE = ("landing.py", "steps.py", "passes.py", "columns.py")
_FORBIDDEN = {"subprocess", "tempfile", "pathlib", "os", "shutil"}
_ALLOWED_RENDER = "songsheets.render.positions"


_OWN_PACKAGE = "songsheets.fit"


def _imported(source: str) -> set[str]:
    """Return the full dotted name of every module the source imports.

    ``from a import b`` gives ``a.b`` (``b`` may be a module, so the name is the longest one
    the line can mean; ``a`` alone only for ``*``), and a relative import is resolved against
    the package ``songsheets.fit`` the pure modules are in.
    """
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = _OWN_PACKAGE.split(".")
                base = ".".join(parts[: len(parts) - (node.level - 1)])
                module = f"{base}.{node.module}" if node.module else base
            else:
                module = node.module or ""
            names.update(
                module if alias.name == "*" else f"{module}.{alias.name}" for alias in node.names
            )
    return names


def _in_positions(name: str) -> bool:
    """Return whether ``name`` is the one module of ``render`` that ``fit`` may import, or in it."""
    return name == _ALLOWED_RENDER or name.startswith(_ALLOWED_RENDER + ".")


def _offending(names: set[str]) -> set[str]:
    """Return the imported modules a pure module of `fit` may not import."""
    bad: set[str] = set()
    for name in names:
        top = name.split(".")[0]
        render = name == "songsheets.render" or name.startswith("songsheets.render.")
        if top in _FORBIDDEN or (render and not _in_positions(name)):
            bad.add(name)
    return bad


class TestOffending:
    """Tests of the rule itself, on small source strings."""

    @pytest.mark.parametrize(
        "source",
        [
            "import subprocess\n",
            "import tempfile\n",
            "from pathlib import Path\n",
            "import os.path\n",
            "from shutil import rmtree\n",
            "from songsheets.render import render\n",
            "from songsheets.render.process import work_folder\n",
            "import songsheets.render\n",
            "from songsheets import render\n",
            "from .. import render\n",
            "from ..render.process import work_folder\n",
            "from ..render import render_measure\n",
        ],
    )
    def test_a_forbidden_import_is_reported(self, source: str) -> None:
        """When a source imports a program, a path or a renderer, _offending should say so.

        Function under test: :func:`tests.fitness.test_fit_pure._offending`
        """
        # Arrange & Act
        found = _offending(_imported(source))

        # Assert
        assert found

    @pytest.mark.parametrize(
        "source",
        [
            "from songsheets.render.positions import Char, Page\n",
            "from songsheets.render import positions\n",
            "from ..render.positions import Char\n",
            "import time\nfrom dataclasses import dataclass\n",
            "from songsheets.docx_io import Document\n",
        ],
    )
    def test_an_allowed_import_is_not_reported(self, source: str) -> None:
        """When a source imports only the standard library and positions, nothing is reported.

        Function under test: :func:`tests.fitness.test_fit_pure._offending`
        """
        # Arrange & Act
        found = _offending(_imported(source))

        # Assert
        assert found == set()


class TestThePureModulesOfFit:
    """The three modules of `fit` that hold the passes."""

    @pytest.mark.parametrize("name", _PURE)
    def test_the_module_imports_no_process_file_or_renderer(self, name: str) -> None:
        """When fit's passes are read, they should import no process, file or renderer module.

        Function under test: :func:`tests.fitness.test_fit_pure._offending`
        """
        # Arrange
        path: Path = SRC / "fit" / name

        # Act
        found = _offending(_imported(path.read_text(encoding="utf-8")))

        # Assert
        assert found == set(), name
