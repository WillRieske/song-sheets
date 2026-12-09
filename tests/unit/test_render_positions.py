"""Unit tests for songsheets.render.positions."""

from __future__ import annotations

import pytest

from songsheets.render.errors import RenderFailedError
from songsheets.render.positions import Char, Page, parse_txtwrite

# Shaped like real output (LibreOffice 7.5.4 and Ghostscript 10.07.1, 2026-12-08): a bold
# "A", a superscript "7" drawn at 7 pt above the baseline, then a second page.
TWO_PAGES = "\n".join(
    [
        "<page>",
        '<span bbox="1450 3455 2316 3455" font="BAAAAA+Arial-BoldMT" size="12.0000">',
        '<char bbox="1450 3455 2316 3455" c="A"/>',
        "</span>",
        '<span bbox="2315 2980 2704 2980" font="BAAAAA+Arial-BoldMT" size="7.0000">',
        '<char bbox="2315 2980 2704 2980" c="7"/>',
        "</span>",
        "</page>",
        "<page>",
        '<span bbox="1450 4880 2117 4880" font="DAAAAA+ArialMT" size="12.0000">',
        '<char bbox="1450 4880 2117 4880" c="L"/>',
        "</span>",
        "</page>",
        "",
    ]
)


def _one_char(c: str, font: str = "BAAAAA+ArialMT") -> str:
    """Return txtwrite output of one page holding one character ``c`` (as written in the XML)."""
    return "\n".join(
        [
            "<page>",
            f'<span bbox="0 100 50 100" font="{font}" size="12.0000">',
            f'<char bbox="0 100 50 100" c="{c}"/>',
            "</span>",
            "</page>",
        ]
    )


class TestParseTxtwrite:
    """Tests of parse_txtwrite."""

    def test_pages_and_characters_are_read_in_millipoints(self) -> None:
        """When given two pages, parse_txtwrite should return their characters in millipoints.

        Function under test: :func:`songsheets.render.positions.parse_txtwrite`
        """
        # Arrange & Act
        pages = parse_txtwrite(TWO_PAGES)

        # Assert
        assert pages == (
            Page(
                1,
                (
                    Char("A", 14_500, 23_160, 34_550, "Arial-BoldMT", 12.0),
                    Char("7", 23_150, 27_040, 29_800, "Arial-BoldMT", 7.0),
                ),
            ),
            Page(2, (Char("L", 14_500, 21_170, 48_800, "ArialMT", 12.0),)),
        )

    @pytest.mark.parametrize(
        ("written", "expected"),
        [
            ("&amp;", "&"),
            ("&lt;", "<"),
            ("&gt;", ">"),
            ("&quot;", '"'),
            ("&apos;", "'"),
            ("&#x266d;", chr(0x266D)),
        ],
    )
    def test_entities_are_decoded(self, written: str, expected: str) -> None:
        """When a character is an XML entity, parse_txtwrite should decode it.

        Function under test: :func:`songsheets.render.positions.parse_txtwrite`
        """
        # Arrange & Act
        pages = parse_txtwrite(_one_char(written))

        # Assert
        assert pages[0].chars[0].text == expected

    def test_a_font_with_no_subset_prefix_is_kept_whole(self) -> None:
        """When the font name has no subset prefix, parse_txtwrite should keep it as is.

        Function under test: :func:`songsheets.render.positions.parse_txtwrite`
        """
        # Arrange & Act
        pages = parse_txtwrite(_one_char("a", font="SegoeUISymbol"))

        # Assert
        assert pages[0].chars[0].font == "SegoeUISymbol"

    @pytest.mark.parametrize(
        ("font", "expected"),
        [
            ("ABCDEF+Arial", "Arial"),
            ("ABCDE+Arial", "ABCDE+Arial"),
            ("ABCDEFG+Arial", "ABCDEFG+Arial"),
            ("abcdef+Arial", "abcdef+Arial"),
            ("Arial-ABCDEF+Bold", "Arial-ABCDEF+Bold"),
        ],
    )
    def test_only_a_leading_six_capital_prefix_is_removed(self, font: str, expected: str) -> None:
        """When a font name has a plus sign, parse_txtwrite should strip only a leading prefix.

        Function under test: :func:`songsheets.render.positions.parse_txtwrite`
        """
        # Arrange & Act
        pages = parse_txtwrite(_one_char("a", font=font))

        # Assert
        assert pages[0].chars[0].font == expected

    def test_an_empty_page_is_kept(self) -> None:
        """When a page has no characters, parse_txtwrite should still return the page.

        Function under test: :func:`songsheets.render.positions.parse_txtwrite`
        """
        # Arrange
        text = "<page>\n</page>\n"

        # Act
        pages = parse_txtwrite(text)

        # Assert
        assert pages == (Page(1, ()),)

    def test_a_blank_page_between_pages_keeps_its_number(self) -> None:
        """When a blank page sits between two pages, parse_txtwrite should keep all three.

        Function under test: :func:`songsheets.render.positions.parse_txtwrite`
        """
        # Arrange: probed 2026-12-08, txtwrite writes an empty page pair for a blank page.
        text = _one_char("a") + "\n<page>\n</page>\n" + _one_char("b")

        # Act
        pages = parse_txtwrite(text)

        # Assert
        assert [page.number for page in pages] == [1, 2, 3]
        assert [[char.text for char in page.chars] for page in pages] == [["a"], [], ["b"]]

    def test_no_output_is_no_pages(self) -> None:
        """When the output is empty, parse_txtwrite should return no pages.

        Function under test: :func:`songsheets.render.positions.parse_txtwrite`
        """
        # Arrange
        text = ""

        # Act
        pages = parse_txtwrite(text)

        # Assert
        assert pages == ()

    @pytest.mark.parametrize(
        ("text", "line", "what"),
        [
            ('<page>\n<char bbox="0 1 2 1" c="a"/>\n</page>', 2, "outside a span"),
            ('<char bbox="0 1 2 1" c="a"/>', 1, "outside a page"),
            ("<page>\n<block>\n</page>", 2, "unexpected"),
            ("<page>\n<page>", 2, "starts inside"),
            ("</page>", 1, "never started"),
            ("<page>\n", 1, "never ended"),
            ('<page>\n<span bbox="0 1 2 1" font="F" size=".">', 2, "unexpected"),
            ('<page>\n<span bbox="0 1 2 1" font="F" size="1.2.3">', 2, "unexpected"),
            ("<page>\n" + '<span bbox="0 1 2 1" font="F" size="9">\n' * 2, 3, "inside a span"),
            ("<page>\n</span>", 2, "never started"),
            ('<page>\n<span bbox="0 1 2 1" font="F" size="9">\n</page>', 3, "inside a span"),
        ],
        ids=[
            "char outside span",
            "char outside page",
            "unknown line",
            "page inside page",
            "end without start",
            "page never ended",
            "size is a dot",
            "size has two dots",
            "span inside span",
            "span end without start",
            "page ends inside span",
        ],
    )
    def test_output_it_does_not_understand_is_an_error(
        self, text: str, line: int, what: str
    ) -> None:
        """When a line is out of place or unknown, parse_txtwrite should name the line.

        Function under test: :func:`songsheets.render.positions.parse_txtwrite`
        """
        # Arrange & Act
        with pytest.raises(RenderFailedError) as caught:
            parse_txtwrite(text)

        # Assert
        assert caught.value.program == "Ghostscript"
        assert f"line {line}" in str(caught.value)
        assert what in str(caught.value)
