"""Helpers that write minimal `.docx` files for tests (shared by tests/unit and tests/fitness)."""

from __future__ import annotations

import zipfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from xml.sax.saxutils import escape

__all__ = ["FIXTURES", "WORD_NAMESPACE", "copy_sample", "word_part", "write_body", "write_docx"]

FIXTURES = Path(__file__).parent / "fixtures"

WORD_NAMESPACE = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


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


def copy_sample(folder: Path, name: str, sample: str = "keyed") -> Path:
    """Copy the Lorem Ipsum fixture ``lorem-sample-<sample>.docx`` into ``folder`` as ``name``."""
    path = folder / name
    path.write_bytes((FIXTURES / f"lorem-sample-{sample}.docx").read_bytes())
    return path


def write_body(path: Path, body: str) -> None:
    """Write a minimal `.docx` whose `<w:body>` holds `body`, given as raw WordprocessingML."""
    write_docx(path, parts={"word/document.xml": word_part("document", f"<w:body>{body}</w:body>")})
