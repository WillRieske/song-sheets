"""Unit tests for :mod:`songsheets.importers.ccli` (spec sections 4.1 and 12.3)."""

import pytest

from songsheets.importers.ccli import CcliLine, credits_authors, read_ccli_line

SIGN = chr(0xA9)


class TestReadCcliLine:
    """Tests of :func:`songsheets.importers.ccli.read_ccli_line`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param(
                f"CCLI Song # 0000000 {SIGN} 0000 Lorem Ipsum Publishing CCLI License # 00000",
                CcliLine("0000000", "0000 Lorem Ipsum Publishing", None, "00000"),
                id="house shape",
            ),
            pytest.param(
                f"CCLI Song # 0000000 {SIGN} 0000 Lorem Ipsum CCLI License: #99999",
                CcliLine("0000000", "0000 Lorem Ipsum", None, "99999"),
                id="License: #",
            ),
            pytest.param(
                f"CCLI Song # 0000000 {SIGN} 0000 Lorem Ipsum CCLI License No. 00000",
                CcliLine("0000000", "0000 Lorem Ipsum", None, "00000"),
                id="License No.",
            ),
            pytest.param(
                f"CCLI Song # 0000000 w. by Lorem Ipsum, Dolor Sit {SIGN} 0000 Amet Music "
                "CCLI License # 00000",
                CcliLine("0000000", "0000 Amet Music", "Lorem Ipsum, Dolor Sit", "00000"),
                id="w. by authors",
            ),
            pytest.param(
                f"CCLI Song # 0000000: Lorem Ipsum {SIGN} 0000 Amet Music CCLI License # 00000",
                CcliLine("0000000", "0000 Amet Music", "Lorem Ipsum", "00000"),
                id="authors after a colon",
            ),
            pytest.param(
                f"{SIGN} 0000 Lorem Music - Ipsum Publishing",
                CcliLine(None, "0000 Lorem Music - Ipsum Publishing", None, None),
                id="copyright only, spaced hyphen kept",
            ),
            pytest.param(
                "CCLI Song # 0000000 CCLI License # 00000",
                CcliLine("0000000", None, None, "00000"),
                id="number only",
            ),
            pytest.param(
                "CCLI Song # 0000000   (c) 0000   Lorem   Ipsum",
                CcliLine("0000000", "0000 Lorem Ipsum", None, None),
                id="(c) and runs of spaces",
            ),
        ],
    )
    def test_reads_known_shapes(self, text: str, expected: CcliLine) -> None:
        """When a CCLI line is in a known shape, read_ccli_line should give its parts.

        Function under test: :func:`songsheets.importers.ccli.read_ccli_line`
        """
        # Arrange & Act
        found = read_ccli_line(text)

        # Assert
        assert found == expected

    @pytest.mark.parametrize(
        "text",
        [
            "CCLI Song # 0000000 Lorem Ipsum 0000 CCLI License # 00000",
            "Lorem ipsum dolor sit amet",
            "CCLI License # 00000",
            f"CCLI Song # 0000000 Lorem w. by Ipsum {SIGN} 0000 Dolor",
            f"CCLI Song # 0000000 {SIGN} 0000 Lorem Ipsum CCLI License # 00000.",
            f"CCLI Song # 0000000 {SIGN} 0000 Lorem Ipsum CCLI License #: 00000",
            f"CCLI Song # 0000000 {SIGN} 0000 Lorem Ipsum CCLI License # 00000 Dolor",
            f"CCLI Song # 0000000 {SIGN} 0000 Lorem Ipsum CCLI Licence # 00000",
            f"CCLI Song # 0000000 {SIGN} 0000 Lorem Ipsum CCLI # 00000",
            f"CCLI Song # 0000000 {SIGN} 0000 Lorem Ipsum License # 00000",
            f"CCLI Song # 0000000 {SIGN} 0000 Lorem Ipsum Streaming License # 00000",
            f"CCLI Song # 0000000 {SIGN} 0000 Lorem Ipsum CCLI-License # 00000",
            f"CCLI Song # 0000000 {SIGN} 0000 Lorem Ipsum CCLI Lic. # 00000",
        ],
    )
    def test_an_unknown_shape_gives_none(self, text: str) -> None:
        """When a CCLI line is in a shape not read, read_ccli_line should return None.

        Function under test: :func:`songsheets.importers.ccli.read_ccli_line`
        """
        # Arrange & Act
        found = read_ccli_line(text)

        # Assert
        assert found is None


class TestAuthorsOfCredits:
    """Tests of :func:`songsheets.importers.ccli.credits_authors`."""

    def test_a_name_line_is_the_authors(self) -> None:
        """When a credits line is a plain name, credits_authors should return it trimmed.

        Function under test: :func:`songsheets.importers.ccli.credits_authors`
        """
        assert credits_authors("  Lorem Ipsum, Dolor Sit ") == "Lorem Ipsum, Dolor Sit"

    @pytest.mark.parametrize(
        "text",
        [
            "Used by permission",
            "Lorem used with permission",
            "For use at Lorem Ipsum only",
            "Lorem Ipsum License # 00000",
            "CCLI Licence 00000",
            "Lorem Ipsum licensed to Dolor",
            "Lorem Ipsum licenced",
            "Lorem Ipsum 1234567",
            "Lorem Ipsum #00000",
            "",
        ],
    )
    def test_a_line_about_use_or_a_license_is_not_the_authors(self, text: str) -> None:
        """When a credits line speaks of use, permission or a license, it should give None.

        Function under test: :func:`songsheets.importers.ccli.credits_authors`
        """
        assert credits_authors(text) is None
