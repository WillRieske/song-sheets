"""Shared pytest setup: the testmon coverage core, the fail-closed hook, a `.docx` writer."""

from __future__ import annotations

import os
import zipfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from xml.sax.saxutils import escape

import pytest

from tests.fitness.fail_closed import FailClosedCollection

WORD_NAMESPACE = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

# pytest-testmon attributes coverage to each test through coverage.py dynamic contexts, which
# the `sysmon` core (coverage's default on Python 3.14) does not support: testmon then links
# most tests to nothing but their own file and misses most affected tests. testmon builds
# Coverage(config_file=False), so only the environment variable reaches it. It must be set
# before the first test; xdist workers inherit it. On 3.12, the version this project pins,
# `ctrace` is already the default: the line is kept so a move to 3.14 cannot silently break
# testmon's test selection.
os.environ.setdefault("COVERAGE_CORE", "ctrace")


def pytest_configure(config: pytest.Config) -> None:
    """Register the hook that fails a skip raised while collecting tests/fitness/.

    A module-level `pytest.skip(allow_module_level=True)` or `pytest.importorskip` never
    produces a test report, so the test-run hook in tests/fitness/conftest.py cannot see it.
    """
    config.pluginmanager.register(
        FailClosedCollection(Path(__file__).resolve().parent / "fitness", config.rootpath),
        name="fitness-fail-closed-collection",
    )


def word_part(root: str, inner: str) -> str:
    """Return a WordprocessingML part: an XML declaration, then `<w:root>inner</w:root>`."""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<w:{root} xmlns:w="{WORD_NAMESPACE}">{inner}</w:{root}>'
    )


def write_docx(
    path: Path, paragraphs: Sequence[str] = (), parts: Mapping[str, str] | None = None
) -> None:
    """Write a minimal `.docx`: one single-run paragraph per string in `paragraphs`.

    `parts` maps further zip member names to their text; a `word/document.xml` there
    replaces the one built from `paragraphs`.
    """
    body = "".join(f"<w:p><w:r><w:t>{escape(text)}</w:t></w:r></w:p>" for text in paragraphs)
    members = {"word/document.xml": word_part("document", f"<w:body>{body}</w:body>")}
    members.update(parts or {})
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in members.items():
            archive.writestr(name, text)
