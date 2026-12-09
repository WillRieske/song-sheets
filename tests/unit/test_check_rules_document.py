"""Tests of songsheets.check against the user's rules document and the samples beside it.

They read the user's own files (found through ``SONGSHEETS_RULES_DOC``), so they are
``local``: they fail, never skip, when the files are missing, and CI does not run them. The
rules-document helpers are shared with the profile's own local test.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from songsheets.check import Format, Kind, Sheet, allowed_formats, check_document, kind_from_name
from songsheets.docx_io import read_docx
from tests.unit.test_profile_rules_document import RULES_DOC_ENV, _rules_text, _section

pytestmark = pytest.mark.local

LARGE_PRINT_ONLY = "large print only"
"""Marks a section 4 row for large print alone, such as a cue's superscript ordinal ending."""

SAMPLES = (
    "Lorem Ipsum Sample - #.docx",
    "Lorem Ipsum Sample - G.docx",
    "Lorem Ipsum Sample - lyrics.docx",
    "Lorem Ipsum Sample - lyrics (congregation sheet).docx",
)


def _table_formats(*, large_print_only: bool = False) -> set[Format]:
    """Return the format of every row of rules document section 4 that a run can have.

    The spacer row is a line break, not a run, and the two footer rows are the combined
    file's footer, which ``check_footer`` judges; all three are left out. Rows whose element
    says "large print only" are returned alone with ``large_print_only``, and left out
    otherwise.
    """
    rows = [line for line in _section("4") if line.startswith("|")][2:]
    found: set[Format] = set()
    for row in rows:
        cells = [cell.strip().replace("`", "") for cell in row.strip().strip("|").split("|")]
        if len(cells) < 5:
            pytest.fail(f"section 4 row {row!r} has fewer than five cells")
        element, bold, italic, size, other = cells[:5]
        if element == "Spacer line break" or "footer" in element:
            continue
        if (LARGE_PRINT_ONLY in element.lower()) != large_print_only:
            continue
        found.add(
            Format(
                float(size),
                bold=bold == "yes",
                italic=italic == "yes",
                superscript="superscript" in other,
            )
        )
    return found


class TestAllowedFormatsAgainstTheRules:
    """allowed_formats against the quick reference table of the rules document."""

    def test_section_four(self) -> None:
        """When section 4 is read, allowed_formats should give its rows for regular sheets.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Arrange
        listed = _table_formats()
        kinds = [Kind(Sheet.KEYED_CHART), Kind(Sheet.SLIDE_LYRICS), Kind(Sheet.CONGREGATION_LYRICS)]

        # Act
        ours = set().union(*(allowed_formats(kind) for kind in kinds))

        # Assert
        assert ours == listed

    def test_the_large_print_only_row(self) -> None:
        """When section 4's large print only row is read, a large print chart should allow it.

        The row the user is adding (2026-12-08) reads
        ``| Ordinal ending in a cue, large print only | yes | yes | 12 | superscript |``.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Arrange
        listed = _table_formats(large_print_only=True)

        # Act
        ours = allowed_formats(Kind(Sheet.KEYED_CHART, large_print=True, keys=("G",)))

        # Assert
        assert listed == {Format(12, bold=True, italic=True, superscript=True)}
        assert listed <= ours


class TestTheUsersSamples:
    """The four Lorem Ipsum samples beside the rules document (rules document, Samples)."""

    @pytest.mark.parametrize("name", SAMPLES)
    def test_sample_passes(self, name: str) -> None:
        """When a sample in the Template folder is checked, check_document should find nothing.

        Function under test: :func:`songsheets.check.check_document`
        """
        # Arrange
        _rules_text()  # fails the test with a clear message when the variable is not set
        path = Path(os.environ[RULES_DOC_ENV]).parent / name
        if not path.is_file():
            pytest.fail(f"the sample {name!r} is not beside the rules document")

        # Act
        findings = check_document(read_docx(path), kind_from_name(name))

        # Assert
        assert findings == []
