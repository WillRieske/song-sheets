"""What each pure module may import (spec section 10): the standard library, and lower layers.

`tests/fitness/test_pure_imports.py` applies these rules to the module sources. The rules
are stated once, in the import-linter contracts in pyproject.toml (a `layers` contract and a
`forbidden` contract), and read from there by `load_rules`, so `lint-imports` and the fitness
test cannot drift apart. This module adds what import-linter cannot check: the standard
library only, and no dynamic imports.

"No dynamic imports" means the forms that arise by accident or in one line: a reference to
`__import__`, `import_module`, `exec`, `eval`, `__builtins__` or the name `compile`; a string
equal to one of those names (`getattr(builtins, "__import__")`); and an import of a module
that exists to load code (`importlib`, `runpy`, `pkgutil`, `zipimport`, `builtins`, `code`,
and the interpreter's own import machinery). Deliberate disguise stays accepted: a name built
from pieces, a `sys.modules[...]` lookup, and a subprocess. A reviewer catches those.
"""

from __future__ import annotations

import ast
import importlib.machinery
import sys
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

__all__ = [
    "LAYERS",
    "NEVER_IMPORTS",
    "NOT_YET_WRITTEN",
    "PACKAGE",
    "PACKAGE_ROOT",
    "SOURCE_SUFFIXES",
    "SRC",
    "allowed_internal",
    "load_rules",
    "module_files",
    "unchecked_files",
    "violations",
]

PACKAGE = "songsheets"
SRC = Path(__file__).resolve().parents[2] / "src" / PACKAGE

# Stands for `songsheets/__init__.py`, which every module import runs: it may import no
# first-party module.
PACKAGE_ROOT = ""

_PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"
_PREFIX = f"{PACKAGE}."


def _module_name(dotted: str) -> str:
    """Return the module name in an import-linter `songsheets.<name>` entry."""
    name = dotted.strip().removeprefix("(").removesuffix(")").strip()
    if not name.startswith(_PREFIX) or "." in name[len(_PREFIX) :]:
        raise ValueError(f"import-linter contract names {dotted!r}, not a {_PREFIX}<module>")
    return name[len(_PREFIX) :]


def load_rules(
    pyproject: Mapping[str, Any],
) -> tuple[tuple[frozenset[str], ...], dict[str, frozenset[str]]]:
    """Return `(layers, never_imports)` from the import-linter contracts in `pyproject`.

    `layers` is lowest layer first (the contract lists the highest first); `never_imports`
    maps a module to the lower-layer modules a `forbidden` contract bars it from importing.
    Raises `ValueError` when there is no layers contract, or an entry is not `songsheets.<name>`,
    so a damaged contract fails the fitness tests instead of emptying them.
    """
    contracts = pyproject.get("tool", {}).get("importlinter", {}).get("contracts", [])
    layered = [c for c in contracts if c.get("type") == "layers"]
    if len(layered) != 1 or not layered[0].get("layers"):
        raise ValueError("pyproject.toml needs exactly one non-empty import-linter layers contract")
    layers = tuple(
        frozenset(_module_name(part) for part in entry.split("|"))
        for entry in reversed(layered[0]["layers"])
    )
    never: dict[str, frozenset[str]] = {}
    for contract in contracts:
        if contract.get("type") != "forbidden":
            continue
        barred = frozenset(_module_name(name) for name in contract["forbidden_modules"])
        for source in contract["source_modules"]:
            owner = _module_name(source)
            never[owner] = never.get(owner, frozenset()) | barred
    return layers, never


# Lowest layer first. A module may import the standard library and any module in a lower
# layer. It may not import a module in its own layer or a higher one. NEVER_IMPORTS lists
# lower-layer modules a module must still never import: `placement` works on widths handed
# to it and never measures text itself (spec section 5), so it never imports `metrics`.
LAYERS, NEVER_IMPORTS = load_rules(tomllib.loads(_PYPROJECT.read_text(encoding="utf-8")))

# The modules whose source file does not exist yet. A module absent from the repository
# passes only while it is listed here; once its file exists it must be taken off this set, so
# a module cannot go unchecked by being listed, and cannot be missing by accident. The task
# that creates a module deletes its name from this set in the same commit.
NOT_YET_WRITTEN: frozenset[str] = frozenset()

# Names that load code the import statements do not show, and modules that exist to do it.
_DYNAMIC_NAMES = frozenset({"__import__", "import_module", "exec", "eval", "__builtins__"})
# `compile` is flagged as a bare name only: `re.compile` is an attribute and is fine.
_DYNAMIC_BARE_NAMES = _DYNAMIC_NAMES | {"compile"}
_LOADER_MODULES = frozenset(
    {
        "importlib",
        "runpy",
        "pkgutil",
        "zipimport",
        "builtins",
        "code",
        "_imp",
        "_frozen_importlib",
        "_frozen_importlib_external",
    }
)

# The file suffixes Python runs as source. The project is Windows only, where `.pyw` is
# importable as well as `.py` (importlib.machinery.SOURCE_SUFFIXES there); named here so the
# checks do not depend on the platform they run on.
SOURCE_SUFFIXES = (".py", ".pyw")
# Everything Python can import from a folder: source, bytecode and extension modules.
_IMPORTABLE_SUFFIXES = frozenset(importlib.machinery.all_suffixes()) | set(SOURCE_SUFFIXES)


def allowed_internal(module: str) -> frozenset[str]:
    """Return the first-party modules `module` may import.

    That is every module in a lower layer, less the ones NEVER_IMPORTS names for `module`.
    `PACKAGE_ROOT` stands for the package's `__init__.py` and allows none. Raises `KeyError`
    for a name that is not in LAYERS.
    """
    if module == PACKAGE_ROOT:
        return frozenset()
    allowed: set[str] = set()
    for layer in LAYERS:
        if module in layer:
            return frozenset(allowed) - NEVER_IMPORTS.get(module, frozenset())
        allowed |= layer
    raise KeyError(f"{module} is not in LAYERS")


def module_files(module: str, src: Path = SRC) -> list[Path]:
    """Return the source files of `module`: `<module>.py` and/or every file in `<module>/`.

    A `.pyw` file counts as source, as it is importable on Windows.
    """
    files: list[Path] = []
    for suffix in SOURCE_SUFFIXES:
        single = src / f"{module}{suffix}"
        if single.is_file():
            files.append(single)
    package = src / module
    if package.is_dir():
        files.extend(
            sorted(
                path
                for path in package.rglob("*")
                if path.is_file() and path.suffix in SOURCE_SUFFIXES
            )
        )
    return files


def unchecked_files(src: Path, checked: set[Path]) -> list[str]:
    """Return the files under `src` Python could import that are not in `checked`.

    Any importable suffix counts (source, bytecode or extension module), not only `.py`;
    `__pycache__` folders are skipped. Paths are relative to `src`, sorted.
    """
    return sorted(
        str(path.relative_to(src))
        for path in src.rglob("*")
        if path.is_file()
        and "__pycache__" not in path.parts
        and path.suffix in _IMPORTABLE_SUFFIXES
        and path not in checked
    )


def _absolute_names(node: ast.Import | ast.ImportFrom, package_parts: tuple[str, ...]) -> list[str]:
    """Return the absolute dotted names a single import statement refers to."""
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if node.level == 0:
        base = (node.module or "").split(".")
    else:
        keep = len(package_parts) - (node.level - 1)
        base = list(package_parts[:keep]) + (node.module.split(".") if node.module else [])
    if node.module is None or base == [PACKAGE]:
        # `from . import x` and `from songsheets import x` name modules, not attributes.
        return [".".join([*base, alias.name]) for alias in node.names]
    return [".".join(base)]


def violations(source: str, package_parts: tuple[str, ...], owner: str) -> list[str]:
    """Return a description of every import in `source` that `owner` may not make.

    `package_parts` is the dotted package the file sits in, as a tuple (a file directly in
    `songsheets/` has `("songsheets",)`; one in `songsheets/chordpro/` has
    `("songsheets", "chordpro")`), used to resolve relative imports.
    """
    allowed = allowed_internal(owner)
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        # Any reference, not only a call: `f = importlib.import_module; f("x")` is the same hole.
        name = node.id if isinstance(node, ast.Name) else getattr(node, "attr", "")
        if (isinstance(node, ast.Name) and name in _DYNAMIC_BARE_NAMES) or (
            isinstance(node, ast.Attribute) and name in _DYNAMIC_NAMES
        ):
            found.append(f"line {node.lineno}: dynamic import `{name}` hides what is imported")
        # The same names reached through a string: `getattr(builtins, "__import__")`.
        if isinstance(node, ast.Constant) and node.value in _DYNAMIC_NAMES:
            found.append(f"line {node.lineno}: dynamic import `{node.value}` named as a string")
        if not isinstance(node, ast.Import | ast.ImportFrom):
            continue
        for dotted in _absolute_names(node, package_parts):
            parts = dotted.split(".")
            if parts[0] == PACKAGE:
                target = parts[1] if len(parts) > 1 else ""
                if target != owner and target not in allowed:
                    found.append(f"line {node.lineno}: `{dotted}` is not a lower layer")
            elif parts[0] in _LOADER_MODULES:
                found.append(f"line {node.lineno}: `{dotted}` loads code the imports do not show")
            elif parts[0] not in sys.stdlib_module_names:
                found.append(f"line {node.lineno}: `{dotted}` is not in the standard library")
    return found
