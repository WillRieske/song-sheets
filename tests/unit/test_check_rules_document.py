"""Tests of songsheets.check against the rules document and the Lorem Ipsum samples.

The rules-document helpers are shared with the profile's own test.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from songsheets.check import Format, Kind, Sheet, allowed_formats, check_document, kind_from_name
from songsheets.docx_io import read_docx
from tests.rules_document import table_rows

FIXTURES = Path(__file__).parents[1] / "fixtures"

LARGE_PRINT_ONLY = "large print only"
"""Marks a section 4 row for large print alone, such as a cue's superscript ordinal ending."""

SAMPLES = (
    ("lorem-sample-numbers.docx", "Lorem Ipsum Sample - #.docx"),
    ("lorem-sample-keyed.docx", "Lorem Ipsum Sample - G.docx"),
    ("lorem-sample-lyrics.docx", "Lorem Ipsum Sample - lyrics.docx"),
    ("lorem-sample-congregation.docx", "Lorem Ipsum Sample - lyrics (congregation sheet).docx"),
)
"""Each sample's fixture, and the file name (rules document, section 5) that gives its kind."""


def _table_formats(
    *, large_print_only: bool = False, element_has: str | None = None
) -> set[Format]:
    """Return the format of every row of rules document section 4 that a run can have.

    The spacer row is a line break, not a run, and the two footer rows are the combined
    file's footer, which ``check_footer`` judges; all three are left out. Rows whose element
    says "large print only" are returned alone with ``large_print_only``, and left out
    otherwise. With ``element_has``, only rows whose element holds that text are returned.
    """
    found: set[Format] = set()
    for row in table_rows("4"):
        if len(row) < 5:
            pytest.fail(f"section 4 row {row!r} has fewer than five cells")
        element, bold, italic, size, other = row[:5]
        if element == "Spacer line break" or "footer" in element:
            continue
        if (LARGE_PRINT_ONLY in element.lower()) != large_print_only:
            continue
        if element_has is not None and element_has not in element:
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

    @pytest.mark.parametrize(
        "kind",
        [Kind(Sheet.KEYED_CHART), Kind(Sheet.SLIDE_LYRICS), Kind(Sheet.CONGREGATION_LYRICS)],
        ids=["chart", "slide lyrics", "congregation lyrics"],
    )
    def test_each_kind_stays_inside_the_table(self, kind: Kind) -> None:
        """When one kind's formats are read, allowed_formats should give only rows of section 4.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Arrange
        listed = _table_formats()

        # Act
        ours = allowed_formats(kind)

        # Assert
        assert ours <= listed

    def test_slide_only_rows(self) -> None:
        """When section 4's slide lyrics rows are read, only a slide lyrics sheet should allow them.

        A congregation sheet has no repeat marker and no blank-slide note.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Arrange
        slide_rows = _table_formats(element_has="slide lyrics sheet")
        slide = allowed_formats(Kind(Sheet.SLIDE_LYRICS))
        congregation = allowed_formats(Kind(Sheet.CONGREGATION_LYRICS))

        # Act
        only = slide_rows - congregation

        # Assert
        assert slide_rows <= slide
        assert only

    def test_the_large_print_only_rows(self) -> None:
        """When section 4's large print only rows are read, a large print chart should allow them.

        The rows are the ordinal ending in a cue (bold italic 12 superscript) and the chord rows:
        bold 13, bold superscript 14, 15 and 16.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Arrange
        listed = _table_formats(large_print_only=True)

        # Act
        ours = allowed_formats(Kind(Sheet.KEYED_CHART, large_print=True, keys=("G",)))

        # Assert
        assert listed == {
            Format(12, bold=True, italic=True, superscript=True),
            Format(13, bold=True),
            Format(14, bold=True, superscript=True),
            Format(15, bold=True, superscript=True),
            Format(16, bold=True, superscript=True),
        }
        assert listed <= ours


class TestTheSamples:
    """The four Lorem Ipsum samples, one of each kind of sheet."""

    @pytest.mark.parametrize(("fixture", "name"), SAMPLES)
    def test_sample_passes(self, fixture: str, name: str) -> None:
        """When a sample is checked, check_document should find nothing.

        Function under test: :func:`songsheets.check.check_document`
        """
        # Arrange
        path = FIXTURES / fixture

        # Act
        findings = check_document(read_docx(path), kind_from_name(name))

        # Assert
        assert findings == []
