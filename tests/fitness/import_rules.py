"""What each pure module may import (spec section 10): the standard library, and lower layers.

`tests/fitness/test_pure_imports.py` applies these rules to the module sources. The same
direction is stated for import-linter in pyproject.toml; keep the two in step. NEVER_IMPORTS
is checked here only: an import-linter `forbidden` contract fails while a module it names
does not exist.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

__all__ = [
    "LAYERS",
    "NEVER_IMPORTS",
    "NOT_YET_WRITTEN",
    "PACKAGE",
    "SRC",
    "allowed_internal",
    "module_files",
    "violations",
]

PACKAGE = "songsheets"
SRC = Path(__file__).resolve().parents[2] / "src" / PACKAGE

# Lowest layer first. A module may import the standard library and any module in a lower
# layer. It may not import a module in its own layer or a higher one.
LAYERS: tuple[frozenset[str], ...] = (
    frozenset({"profile"}),
    frozenset({"metrics"}),
    frozenset({"chords"}),
    frozenset({"chordpro", "placement", "docx_io"}),
)

# Lower-layer modules a module must still never import. `placement` works on widths handed
# to it and never measures text itself (spec section 5), so it never imports `metrics`.
NEVER_IMPORTS: dict[str, frozenset[str]] = {"placement": frozenset({"metrics"})}

# The modules whose source file does not exist yet. A module absent from the repository
# passes only while it is listed here; once its file exists it must be taken off this set, so
# a module cannot go unchecked by being listed, and cannot be missing by accident. The task
# that creates a module deletes its name from this set in the same commit.
NOT_YET_WRITTEN: frozenset[str] = frozenset(
    {"profile", "metrics", "chords", "chordpro", "placement", "docx_io"}
)

_DYNAMIC_IMPORTS = frozenset({"__import__", "import_module"})


def allowed_internal(module: str) -> frozenset[str]:
    """Return the first-party modules `module` may import.

    That is every module in a lower layer, less the ones NEVER_IMPORTS names for `module`.
    Raises `KeyError` for a name that is not in LAYERS.
    """
    allowed: set[str] = set()
    for layer in LAYERS:
        if module in layer:
            return frozenset(allowed) - NEVER_IMPORTS.get(module, frozenset())
        allowed |= layer
    raise KeyError(f"{module} is not in LAYERS")


def module_files(module: str, src: Path = SRC) -> list[Path]:
    """Return the source files of `module`: `<module>.py` and/or every file in `<module>/`."""
    files: list[Path] = []
    single = src / f"{module}.py"
    if single.is_file():
        files.append(single)
    package = src / module
    if package.is_dir():
        files.extend(sorted(package.rglob("*.py")))
    return files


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
        if isinstance(node, ast.Call):
            func = node.func
            name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
            if name in _DYNAMIC_IMPORTS:
                found.append(f"line {node.lineno}: dynamic import `{name}` hides what is imported")
        if not isinstance(node, ast.Import | ast.ImportFrom):
            continue
        for dotted in _absolute_names(node, package_parts):
            parts = dotted.split(".")
            if parts[0] == PACKAGE:
                target = parts[1] if len(parts) > 1 else ""
                if target != owner and target not in allowed:
                    found.append(f"line {node.lineno}: `{dotted}` is not a lower layer")
            elif parts[0] not in sys.stdlib_module_names:
                found.append(f"line {node.lineno}: `{dotted}` is not in the standard library")
    return found
