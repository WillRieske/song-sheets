"""Tests of `sheets paragraphs` (spec section 4.3, decision D18, test table 12.4).

Each notes file is a small Lorem Ipsum `.docx` written into the test's own temporary folder.
"""

from pathlib import Path

import pytest

from songsheets.cli import main
from songsheets.commands.paragraphs import format_rows, unread_notes
from songsheets.notes import ParagraphRow
from tests.docx_helpers import write_body, write_docx
from tests.lorem_notes import SIX

SIX_LISTED = (
    "1  Lorem ipsum             @dd14\n"
    "2  Consectetur adipiscing  @da31\n"
    "3  Eiusmod tempor          @93d4\n"
    "4  Labore et               @311e\n"
    "5  Aliqua enim             @04f4\n"
    "6  Quis nostrud            @9410\n"
)
"""What `sheets paragraphs` prints for ``SIX``."""


def six_paragraph_notes(folder: Path) -> Path:
    """Write the notes file of spec table 12.4: six paragraphs, with two blank ones among them."""
    path = folder / "lorem notes.docx"
    write_docx(path, [SIX[0], "", SIX[1], SIX[2], "   ", SIX[3], SIX[4], SIX[5]])
    return path


class TestFormatRows:
    """Tests of :func:`songsheets.commands.paragraphs.format_rows`."""

    def test_columns_line_up(self) -> None:
        """When numbers and words differ in width, format_rows should line up the hashes.

        Function under test: :func:`songsheets.commands.paragraphs.format_rows`
        """
        # Arrange
        found = [ParagraphRow(9, "Lorem ipsum", "dd14"), ParagraphRow(10, "Dolor", "a9a6")]

        # Act
        lines = format_rows(found)

        # Assert
        assert lines == [" 9  Lorem ipsum  @dd14", "10  Dolor        @a9a6"]

    def test_no_rows_give_no_lines(self) -> None:
        """When there are no rows, format_rows should return no lines.

        Function under test: :func:`songsheets.commands.paragraphs.format_rows`
        """
        assert format_rows([]) == []


class TestUnreadNotes:
    """Tests of :func:`songsheets.commands.paragraphs.unread_notes`."""

    def test_tables_and_text_boxes_are_noted(self) -> None:
        """When the reader skipped tables and pictures, unread_notes should note each kind.

        Function under test: :func:`songsheets.commands.paragraphs.unread_notes`
        """
        # Arrange
        path = Path("lorem.docx")

        # Act
        notes = unread_notes(path, {"tables": 2, "pictures": 1, "tabs": 4})

        # Assert
        assert notes == [
            f"note: {path}: text in tables (2 in this file) is not numbered or listed",
            f"note: {path}: text in pictures and text boxes (1 in this file) is not numbered "
            "or listed",
        ]

    def test_nothing_skipped_gives_no_notes(self) -> None:
        """When nothing that can hold text was skipped, unread_notes should return none.

        Function under test: :func:`songsheets.commands.paragraphs.unread_notes`
        """
        assert unread_notes(Path("lorem.docx"), {"tabs": 3}) == []


class TestMain:
    """`sheets paragraphs`, run through :func:`songsheets.cli.main`."""

    def test_six_paragraphs_are_listed(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the notes file has six paragraphs and two blanks, main should list six rows.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = six_paragraph_notes(tmp_path)

        # Act
        status = main(["paragraphs", str(path)])

        # Assert
        captured = capsys.readouterr()
        assert status == 0
        assert captured.out == SIX_LISTED
        assert captured.err == ""

    def test_no_third_word_is_printed(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the paragraphs are listed, main should print no paragraph's third word.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = six_paragraph_notes(tmp_path)

        # Act
        main(["paragraphs", str(path)])

        # Assert
        printed = set(capsys.readouterr().out.split())
        later_words = {word for text in SIX for word in text.split()[2:]}
        assert printed & later_words == set()

    @pytest.mark.parametrize(
        "extra",
        [pytest.param([], id="the list"), pytest.param(["2-3"], id="a range")],
    )
    def test_the_file_is_not_changed(self, tmp_path: Path, extra: list[str]) -> None:
        """When the paragraphs are read, main should leave the folder and the file as they were.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = six_paragraph_notes(tmp_path)
        before = path.read_bytes()
        modified = path.stat().st_mtime_ns

        # Act
        status = main(["paragraphs", str(path), *extra])

        # Assert
        assert status == 0
        assert path.read_bytes() == before
        assert path.stat().st_mtime_ns == modified
        assert sorted(tmp_path.iterdir()) == [path]

    @pytest.mark.parametrize(
        ("wanted", "expected"),
        [
            pytest.param("2-3", "paragraphs 2-3 @8bad\n", id="two paragraphs"),
            pytest.param("4", "paragraphs 4 @311e\n", id="after both blanks"),
            pytest.param("1-6", "paragraphs 1-6 @2ad3\n", id="all six"),
        ],
    )
    def test_a_range_prints_the_service_line(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], wanted: str, expected: str
    ) -> None:
        """When given a range, main should print only the service description's option.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = six_paragraph_notes(tmp_path)

        # Act
        status = main(["paragraphs", str(path), wanted])

        # Assert
        assert status == 0
        assert capsys.readouterr().out == expected

    @pytest.mark.parametrize(
        ("wanted", "message"),
        [
            pytest.param("9-12", "9-12 go past the end: the file has 6 paragraphs", id="past"),
            pytest.param("3-2", "3-2 runs backwards", id="backwards"),
            pytest.param("0", "start at 1", id="zero"),
            pytest.param("4 to 6", '"4 to 6" is not a paragraph number', id="badly written"),
        ],
    )
    def test_a_bad_range_fails_and_says_why(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], wanted: str, message: str
    ) -> None:
        """When the range is bad or past the end, main should print why and return 1.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = six_paragraph_notes(tmp_path)

        # Act
        status = main(["paragraphs", str(path), wanted])

        # Assert
        captured = capsys.readouterr()
        assert status == 1
        assert captured.out == ""
        assert captured.err.startswith("sheets paragraphs: ")
        assert message in captured.err

    def test_a_range_past_the_end_names_the_file(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the range goes past the end, main's message should name the notes file.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = six_paragraph_notes(tmp_path)

        # Act
        main(["paragraphs", str(path), "7"])

        # Assert
        assert str(path) in capsys.readouterr().err

    @pytest.mark.parametrize(
        ("name", "message"),
        [
            pytest.param("missing.docx", "cannot be read", id="no such file"),
            pytest.param("lorem.rtf", "a notes file is .docx, .md or .txt", id="another kind"),
        ],
    )
    def test_a_file_that_cannot_be_read_fails_and_names_it(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str, message: str
    ) -> None:
        """When the notes file cannot be read, main should name it and return 1.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = tmp_path / name
        if path.suffix == ".rtf":
            path.write_text("Lorem ipsum\n", encoding="utf-8")

        # Act
        status = main(["paragraphs", str(path)])

        # Assert
        captured = capsys.readouterr()
        assert status == 1
        assert str(path) in captured.err
        assert message in captured.err

    def test_a_file_with_no_text_says_so(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When no paragraph holds text, main should say so and succeed.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = tmp_path / "empty.docx"
        write_docx(path, ["", "  "])

        # Act
        status = main(["paragraphs", str(path)])

        # Assert
        assert status == 0
        assert capsys.readouterr().out == f"{path}: no paragraphs with text\n"

    def test_a_table_is_noted_and_its_text_not_numbered(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the notes file holds a table, main should note it and number only the rest.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = tmp_path / "table.docx"
        body = (
            f"<w:p><w:r><w:t>{SIX[0]}</w:t></w:r></w:p>"
            f"<w:tbl><w:tr><w:tc><w:p><w:r><w:t>{SIX[1]}</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
        )
        write_body(path, body)

        # Act
        status = main(["paragraphs", str(path)])

        # Assert
        captured = capsys.readouterr()
        assert status == 0
        assert captured.out == "1  Lorem ipsum  @dd14\n"
        assert captured.err == (
            f"note: {path}: text in tables (1 in this file) is not numbered or listed\n"
        )

    @pytest.mark.parametrize(
        "gap",
        [pytest.param("<w:br/>", id="a line break"), pytest.param("<w:tab/>", id="a tab")],
    )
    def test_a_line_break_or_a_tab_reads_as_a_space(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], gap: str
    ) -> None:
        """When words are split by a line break or a tab, main should hash one paragraph.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = tmp_path / "gap.docx"
        body = f"<w:p><w:r><w:t>Lorem ipsum</w:t>{gap}<w:t>dolor</w:t></w:r></w:p>"
        write_body(path, body)

        # Act
        main(["paragraphs", str(path)])

        # Assert
        assert capsys.readouterr().out == "1  Lorem ipsum  @9b3e\n"

    def test_a_markdown_notes_file_is_listed_as_typed(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the notes file is Markdown, main should list its paragraphs with markup kept.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = tmp_path / "lorem notes.md"
        path.write_text("# Lorem ipsum\n\nDolor sit amet,\nconsectetur elit.\n", encoding="utf-8")

        # Act
        status = main(["paragraphs", str(path)])

        # Assert
        assert status == 0
        assert capsys.readouterr().out == "1  # Lorem    @5e5e\n2  Dolor sit  @522a\n"

    def test_a_text_notes_file_is_listed_like_a_word_one(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the notes file is plain text, main should list the same rows as for a .docx.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = tmp_path / "lorem notes.txt"
        path.write_text("\n\n".join(SIX) + "\n", encoding="utf-8")

        # Act
        status = main(["paragraphs", str(path)])

        # Assert
        assert status == 0
        assert capsys.readouterr().out == SIX_LISTED
