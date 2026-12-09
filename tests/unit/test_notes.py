"""Unit tests for :mod:`songsheets.notes` (spec section 4.4, decision D18, test table 12.4).

The paragraphs are Lorem Ipsum. Each expected hash is the first four hexadecimal digits of the
SHA-256 of the normalized text, worked out once with :mod:`hashlib` and written here as a
constant, so a change to the hashing rule fails these tests.
"""

from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from songsheets.docx_io import Document, Line, PageSetup, Paragraph, Run
from songsheets.notes import (
    HASH_DIGITS,
    NotesError,
    NotesFile,
    ParagraphRange,
    ParagraphRow,
    first_words,
    normalize,
    numbered_paragraphs,
    paragraph_text,
    parse_range,
    pick,
    read_notes,
    reading_hash,
    rows,
    service_option,
    text_paragraphs,
)
from tests.docx_helpers import write_body, write_docx
from tests.lorem_notes import SIX

SIX_HASHES = ("dd14", "da31", "93d4", "311e", "04f4", "9410")
"""The hash of each paragraph of ``SIX`` on its own."""

LOREM_WORDS = ("lorem", "ipsum", "dolor", "sit", "amet", "consectetur", "adipiscing", "elit")


def paragraph(*lines: str) -> Paragraph:
    """Return a paragraph of ``lines``, each one 12 pt run ended by a manual line break."""
    return Paragraph(lines=tuple(Line(runs=(Run(text, 12.0),), break_size=12.0) for text in lines))


def document(*paragraphs: Paragraph) -> Document:
    """Return a document holding ``paragraphs`` on the house page."""
    return Document(paragraphs=paragraphs, page=PageSetup())


class TestNormalize:
    """Tests of :func:`songsheets.notes.normalize`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param("Lorem ipsum", "Lorem ipsum", id="already normal"),
            pytest.param("  Lorem ipsum  ", "Lorem ipsum", id="trimmed"),
            pytest.param("Lorem   ipsum", "Lorem ipsum", id="a run of spaces"),
            pytest.param("Lorem\tipsum\ndolor", "Lorem ipsum dolor", id="tab and line feed"),
            pytest.param("Lorem\u00a0ipsum", "Lorem ipsum", id="no-break space"),
            pytest.param(" \t\n ", "", id="only white space"),
        ],
    )
    def test_white_space(self, text: str, expected: str) -> None:
        """When text has extra white space, normalize should trim it and collapse each run.

        Function under test: :func:`songsheets.notes.normalize`
        """
        assert normalize(text) == expected


class TestParagraphText:
    """Tests of :func:`songsheets.notes.paragraph_text`."""

    def test_lines_are_joined_by_one_space(self) -> None:
        """When a paragraph has several lines, paragraph_text should join them with one space.

        Function under test: :func:`songsheets.notes.paragraph_text`
        """
        assert paragraph_text(paragraph("Lorem ipsum", "dolor sit")) == "Lorem ipsum dolor sit"

    def test_runs_of_one_line_are_joined_without_a_space(self) -> None:
        """When a word is split across two runs, paragraph_text should join the runs as typed.

        Function under test: :func:`songsheets.notes.paragraph_text`
        """
        # Arrange
        line = Line(runs=(Run("Lor", 12.0), Run("em ipsum", 12.0, bold=True)), break_size=12.0)

        # Act
        text = paragraph_text(Paragraph(lines=(line,)))

        # Assert
        assert text == "Lorem ipsum"


class TestNumberedParagraphs:
    """Tests of :func:`songsheets.notes.numbered_paragraphs`."""

    def test_blank_paragraphs_take_no_number(self) -> None:
        """When blank paragraphs sit between others, numbered_paragraphs should leave them out.

        Function under test: :func:`songsheets.notes.numbered_paragraphs`
        """
        # Arrange
        notes = document(
            paragraph(""),
            paragraph(SIX[0]),
            paragraph("   "),
            paragraph("", ""),
            paragraph(f"  {SIX[1]}  "),
        )

        # Act
        found = numbered_paragraphs(notes)

        # Assert
        assert found == (SIX[0], SIX[1])

    def test_a_document_with_no_text_has_no_paragraphs(self) -> None:
        """When no paragraph holds text, numbered_paragraphs should return none.

        Function under test: :func:`songsheets.notes.numbered_paragraphs`
        """
        assert numbered_paragraphs(document(paragraph(" "), paragraph(""))) == ()


class TestTextParagraphs:
    """Tests of :func:`songsheets.notes.text_paragraphs`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param("Lorem ipsum\n\nDolor sit\n", ("Lorem ipsum", "Dolor sit"), id="a blank"),
            pytest.param("Lorem ipsum\ndolor  sit\n", ("Lorem ipsum dolor sit",), id="wrapped"),
            pytest.param("\n \n\tLorem\n\n \t\n\nIpsum", ("Lorem", "Ipsum"), id="many blanks"),
            pytest.param("# Lorem\n\n*Ipsum* dolor\n", ("# Lorem", "*Ipsum* dolor"), id="markup"),
            pytest.param("", (), id="empty"),
            pytest.param(
                "Lorem ipsum\x0c\ndolor sit\n", ("Lorem ipsum dolor sit",), id="form feed"
            ),
        ],
    )
    def test_blank_lines_separate_paragraphs(self, text: str, expected: tuple[str, ...]) -> None:
        """When text has blank lines, text_paragraphs should split there and join the rest.

        Function under test: :func:`songsheets.notes.text_paragraphs`
        """
        assert text_paragraphs(text) == expected


class TestReadNotes:
    """Tests of :func:`songsheets.notes.read_notes`."""

    def test_a_tab_in_a_word_file_reads_as_a_space(self, tmp_path: Path) -> None:
        """When a .docx paragraph holds a tab, read_notes should read a space and keep the count.

        Function under test: :func:`songsheets.notes.read_notes`
        """
        # Arrange
        path = tmp_path / "tab.docx"
        body = "<w:p><w:r><w:t>Lorem</w:t><w:tab/><w:t>ipsum</w:t></w:r></w:p>"
        write_body(path, body)

        # Act
        notes = read_notes(path)

        # Assert
        assert notes == NotesFile(("Lorem ipsum",), {"tabs": 1})

    def test_markdown_is_read_as_plain_text(self, tmp_path: Path) -> None:
        """When a .md file has a heading and a wrapped paragraph, read_notes should keep markup.

        Function under test: :func:`songsheets.notes.read_notes`
        """
        # Arrange
        path = tmp_path / "lorem.md"
        path.write_text(
            "# Lorem ipsum\n\nDolor sit amet,\nconsectetur elit.\n\n\nSed do eiusmod.\n",
            encoding="utf-8",
        )

        # Act
        notes = read_notes(path)

        # Assert
        expected = ("# Lorem ipsum", "Dolor sit amet, consectetur elit.", "Sed do eiusmod.")
        assert notes == NotesFile(expected)

    def test_a_text_file_hashes_as_the_same_text_in_a_word_file(self, tmp_path: Path) -> None:
        """When a .txt holds a .docx's paragraphs wrapped, read_notes should give the same hash.

        Function under test: :func:`songsheets.notes.read_notes`
        """
        # Arrange
        text_file = tmp_path / "lorem.txt"
        text_file.write_text("Lorem ipsum\ndolor sit amet.\n\n" + SIX[1] + "\n", encoding="utf-8")
        word_file = tmp_path / "lorem.docx"
        write_docx(word_file, [SIX[0], "", SIX[1]])

        # Act
        from_text = read_notes(text_file).paragraphs
        from_word = read_notes(word_file).paragraphs

        # Assert
        assert from_text == from_word == SIX[:2]
        assert reading_hash(from_text) == reading_hash(from_word)

    @pytest.mark.parametrize("name", ["lorem.TXT", "lorem.Md"])
    def test_a_capitalized_suffix_is_still_a_notes_file(self, tmp_path: Path, name: str) -> None:
        """When a notes file's suffix is not in lower case, read_notes should still read it.

        Function under test: :func:`songsheets.notes.read_notes`
        """
        # Arrange
        path = tmp_path / name
        path.write_text("Lorem ipsum", encoding="utf-8")

        # Act
        notes = read_notes(path)

        # Assert
        assert notes == NotesFile(("Lorem ipsum",))

    def test_a_byte_order_mark_is_not_text(self, tmp_path: Path) -> None:
        """When a .txt file starts with a byte order mark, read_notes should leave it out.

        Function under test: :func:`songsheets.notes.read_notes`
        """
        # Arrange
        path = tmp_path / "lorem.txt"
        path.write_bytes(b"\xef\xbb\xbfLorem ipsum\r\n")

        # Act
        notes = read_notes(path)

        # Assert
        assert notes == NotesFile(("Lorem ipsum",))

    @pytest.mark.parametrize(
        ("name", "data", "message"),
        [
            pytest.param("lorem.txt", b"Lorem \xff ipsum\n", "not UTF-8 text", id="not UTF-8"),
            pytest.param("lorem.rtf", b"Lorem\n", "is .docx, .md or .txt", id="another kind"),
            pytest.param("missing.txt", None, "cannot be read", id="no text file"),
            pytest.param("missing.docx", None, "cannot be read", id="no Word file"),
        ],
    )
    def test_a_file_that_cannot_be_read_raises_naming_it(
        self, tmp_path: Path, name: str, data: bytes | None, message: str
    ) -> None:
        """When a notes file cannot be read, read_notes should raise NotesError naming it.

        Function under test: :func:`songsheets.notes.read_notes`
        """
        # Arrange
        path = tmp_path / name
        if data is not None:
            path.write_bytes(data)

        # Act & Assert
        with pytest.raises(NotesError, match=message) as raised:
            read_notes(path)
        assert str(path) in str(raised.value)


class TestFirstWords:
    """Tests of :func:`songsheets.notes.first_words`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param("Lorem ipsum dolor sit", "Lorem ipsum", id="two of four"),
            pytest.param("Lorem", "Lorem", id="only one word"),
            pytest.param("", "", id="no words"),
            pytest.param("  Lorem \t ipsum  dolor", "Lorem ipsum", id="extra white space"),
            pytest.param("Lorem—ipsum dolor sit", "Lorem ipsum", id="em dash after the first"),
            pytest.param("Lorem\u2013ipsum dolor sit", "Lorem ipsum", id="en dash after the first"),
            pytest.param("Lorem ipsum—dolor sit", "Lorem ipsum", id="dash after the second"),
            pytest.param("Lorem — ipsum dolor sit", "Lorem ipsum", id="dash with spaces around"),
            pytest.param("Lorem-ipsum dolor", "Lorem-ipsum dolor", id="plain hyphen is kept"),
            pytest.param("———", "———", id="dashes only"),
            pytest.param("—Lorem ipsum dolor", "Lorem ipsum", id="starts with a dash"),
            pytest.param("Lorem——ipsum dolor", "Lorem ipsum", id="two dashes in a row"),
        ],
    )
    def test_first_two_words(self, text: str, expected: str) -> None:
        """When asked for a paragraph's first words, first_words should give at most two.

        Function under test: :func:`songsheets.notes.first_words`
        """
        assert first_words(text) == expected


class TestReadingHash:
    """Tests of :func:`songsheets.notes.reading_hash`."""

    @pytest.mark.parametrize(
        ("texts", "expected"),
        [
            pytest.param([SIX[0]], "dd14", id="one paragraph"),
            pytest.param(["Lorem ipsum", "Dolor sit"], "61e9", id="two joined by a line feed"),
            pytest.param(["  Lorem   ipsum ", "Dolor\tsit"], "61e9", id="normalized first"),
            pytest.param(["Lorem ipsum Dolor sit"], "545e", id="one paragraph is not two"),
        ],
    )
    def test_known_hashes(self, texts: list[str], expected: str) -> None:
        """When paragraphs are hashed, reading_hash should give the spec's four digits.

        Function under test: :func:`songsheets.notes.reading_hash`
        """
        assert reading_hash(texts) == expected

    def test_no_paragraphs_is_an_error(self) -> None:
        """When there is nothing to hash, reading_hash should raise NotesError.

        Function under test: :func:`songsheets.notes.reading_hash`
        """
        # Arrange & Act & Assert
        with pytest.raises(NotesError, match="no paragraphs"):
            reading_hash([])

    @given(
        words=st.lists(st.sampled_from(LOREM_WORDS), min_size=1, max_size=8),
        gaps=st.lists(st.sampled_from([" ", "  ", "\t", "\n", "\u00a0"]), min_size=8, max_size=8),
    )
    def test_white_space_never_changes_the_hash(self, words: list[str], gaps: list[str]) -> None:
        """When the same words are spaced differently, reading_hash should not change.

        Function under test: :func:`songsheets.notes.reading_hash`
        """
        # Arrange
        spaced = gaps[0] + "".join(word + gap for word, gap in zip(words, gaps, strict=False))

        # Act
        found = reading_hash([spaced])

        # Assert
        assert found == reading_hash([" ".join(words)])
        assert len(found) == HASH_DIGITS
        assert set(found) <= set("0123456789abcdef")


class TestRows:
    """Tests of :func:`songsheets.notes.rows`."""

    def test_one_row_per_paragraph(self) -> None:
        """When six paragraphs are listed, rows should number them with two words and a hash.

        Function under test: :func:`songsheets.notes.rows`
        """
        # Arrange & Act
        found = rows(SIX)

        # Assert
        assert [row.number for row in found] == [1, 2, 3, 4, 5, 6]
        assert [row.hash for row in found] == list(SIX_HASHES)
        assert found[1] == ParagraphRow(2, "Consectetur adipiscing", "da31")

    def test_no_row_holds_a_third_word(self) -> None:
        """When paragraphs are listed, no row should hold more than two words (rule 7.1).

        Function under test: :func:`songsheets.notes.rows`
        """
        # Arrange & Act
        found = rows(SIX)

        # Assert
        assert all(len(row.first_words.split()) == 2 for row in found)


class TestParagraphRange:
    """Tests of :class:`songsheets.notes.ParagraphRange`."""

    @pytest.mark.parametrize(
        ("wanted", "expected"),
        [
            pytest.param(ParagraphRange(4, 4), "4", id="one paragraph"),
            pytest.param(ParagraphRange(4, 6), "4-6", id="a range"),
        ],
    )
    def test_str(self, wanted: ParagraphRange, expected: str) -> None:
        """When a range is written out, str should give the service description's form.

        Function under test: :meth:`songsheets.notes.ParagraphRange.__str__`
        """
        assert str(wanted) == expected

    @pytest.mark.parametrize(
        ("first", "last", "message"),
        [
            pytest.param(0, 2, "start at 1, not 0", id="zero"),
            pytest.param(3, 2, "3-2 runs backwards", id="backwards"),
        ],
    )
    def test_bad_ranges_are_refused(self, first: int, last: int, message: str) -> None:
        """When a range starts below 1 or runs backwards, ParagraphRange should raise.

        Function under test: :class:`songsheets.notes.ParagraphRange`
        """
        # Arrange & Act & Assert
        with pytest.raises(NotesError, match=message):
            ParagraphRange(first, last)


class TestParseRange:
    """Tests of :func:`songsheets.notes.parse_range`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param("4", ParagraphRange(4, 4), id="one number"),
            pytest.param("4-6", ParagraphRange(4, 6), id="a range"),
            pytest.param("4-4", ParagraphRange(4, 4), id="a range of one"),
            pytest.param("04", ParagraphRange(4, 4), id="a leading zero"),
            pytest.param("9-12", ParagraphRange(9, 12), id="two-digit numbers"),
        ],
    )
    def test_good_ranges(self, text: str, expected: ParagraphRange) -> None:
        """When a number or range is well written, parse_range should read it.

        Function under test: :func:`songsheets.notes.parse_range`
        """
        assert parse_range(text) == expected

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            pytest.param("", "not a paragraph number", id="empty"),
            pytest.param("a", "not a paragraph number", id="a letter"),
            pytest.param("4-", "not a paragraph number", id="no end"),
            pytest.param("-4", "not a paragraph number", id="no start"),
            pytest.param("4 - 6", "not a paragraph number", id="spaces"),
            pytest.param("4\u20136", "not a paragraph number", id="an en dash"),
            pytest.param("4-6-8", "not a paragraph number", id="two hyphens"),
            pytest.param("\u0664", "not a paragraph number", id="a digit that is not 0 to 9"),
            pytest.param("0", "start at 1", id="zero"),
            pytest.param("3-2", "runs backwards", id="backwards"),
            pytest.param("1" * 7, "not a paragraph number", id="seven digits"),
            pytest.param("1" * 5000, "not a paragraph number", id="thousands of digits"),
        ],
    )
    def test_bad_ranges(self, text: str, message: str) -> None:
        """When a number or range is badly written, parse_range should raise NotesError.

        Function under test: :func:`songsheets.notes.parse_range`
        """
        # Arrange & Act & Assert
        with pytest.raises(NotesError, match=message):
            parse_range(text)


class TestPick:
    """Tests of :func:`songsheets.notes.pick`."""

    @pytest.mark.parametrize(
        ("wanted", "expected"),
        [
            pytest.param(ParagraphRange(1, 1), SIX[:1], id="the first"),
            pytest.param(ParagraphRange(2, 3), SIX[1:3], id="two in the middle"),
            pytest.param(ParagraphRange(6, 6), SIX[5:], id="the last"),
            pytest.param(ParagraphRange(1, 6), SIX, id="all six"),
        ],
    )
    def test_ranges_inside_the_file(
        self, wanted: ParagraphRange, expected: tuple[str, ...]
    ) -> None:
        """When the range fits the file, pick should return exactly those paragraphs.

        Function under test: :func:`songsheets.notes.pick`
        """
        assert pick(SIX, wanted) == expected

    @pytest.mark.parametrize(
        ("paragraphs", "wanted", "message"),
        [
            pytest.param(
                SIX, ParagraphRange(9, 12), "9-12 go past the end: the file has 6 ", id="past"
            ),
            pytest.param(SIX, ParagraphRange(6, 7), "6-7 go past the end", id="one past"),
            pytest.param(SIX, ParagraphRange(7, 7), "paragraph 7 is past the end", id="a single"),
            pytest.param(SIX[:1], ParagraphRange(2, 2), "has 1 paragraph with text", id="one"),
            pytest.param((), ParagraphRange(1, 1), "has no paragraphs with text", id="none"),
        ],
    )
    def test_ranges_past_the_end(
        self, paragraphs: tuple[str, ...], wanted: ParagraphRange, message: str
    ) -> None:
        """When the range goes past the last paragraph, pick should raise NotesError.

        Function under test: :func:`songsheets.notes.pick`
        """
        # Arrange & Act & Assert
        with pytest.raises(NotesError, match=message):
            pick(paragraphs, wanted)


class TestServiceOption:
    """Tests of :func:`songsheets.notes.service_option`."""

    @pytest.mark.parametrize(
        ("wanted", "expected"),
        [
            pytest.param(ParagraphRange(4, 4), "paragraphs 4 @311e", id="one paragraph"),
            pytest.param(ParagraphRange(2, 3), "paragraphs 2-3 @8bad", id="two paragraphs"),
            pytest.param(ParagraphRange(1, 6), "paragraphs 1-6 @2ad3", id="all six"),
        ],
    )
    def test_the_service_line(self, wanted: ParagraphRange, expected: str) -> None:
        """When a range fits, service_option should give the service description's option.

        Function under test: :func:`songsheets.notes.service_option`
        """
        assert service_option(SIX, wanted) == expected

    def test_a_range_past_the_end_is_an_error(self) -> None:
        """When the range goes past the end, service_option should raise NotesError.

        Function under test: :func:`songsheets.notes.service_option`
        """
        # Arrange & Act & Assert
        with pytest.raises(NotesError, match="past the end"):
            service_option(SIX, ParagraphRange(7, 7))
