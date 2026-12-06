"""Tests for songsheets.docx_io."""

import io
import random
import shutil
import zipfile
from pathlib import Path

import pytest

from songsheets import docx_io
from songsheets.docx_io import (
    Document,
    DocxError,
    Footer,
    Line,
    PageSetup,
    Run,
    from_bytes,
    read_docx,
)
from songsheets.profile import CHART

FIXTURES = Path(__file__).parent.parent / "fixtures"
NAMESPACE = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
FLAT = chr(0x266D)
KEYED = (FIXTURES / "lorem-sample-keyed.docx").read_bytes()


def make_docx(path: Path, body: str, *, styles: str | None = None) -> Path:
    """Write a minimal .docx whose body holds ``body`` (XML text) and return ``path``."""
    document = f"<w:document {NAMESPACE}><w:body>{body}</w:body></w:document>"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document)
        if styles is not None:
            archive.writestr("word/styles.xml", f"<w:styles {NAMESPACE}>{styles}</w:styles>")
    return path


def zip_bytes(parts: dict[str, str]) -> bytes:
    """Make a zip holding exactly ``parts`` (name to text) and return its bytes."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, text in parts.items():
            archive.writestr(name, text)
    return buffer.getvalue()


def make_zip(path: Path, parts: dict[str, str]) -> Path:
    """Write a zip holding exactly ``parts`` (name to text) and return ``path``."""
    path.write_bytes(zip_bytes(parts))
    return path


def para(content: str, ppr: str = "") -> str:
    """Wrap run XML in a paragraph, with optional paragraph properties."""
    return f"<w:p>{'<w:pPr>' + ppr + '</w:pPr>' if ppr else ''}{content}</w:p>"


def run(text: str, rpr: str = "") -> str:
    """Make a run holding ``text`` (already XML-escaped), keeping its spaces."""
    return f'<w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{text}</w:t></w:r>'


def doc_defaults(half_points: int) -> str:
    """Make the styles.xml part that gives text with no size of its own ``half_points``."""
    return (
        "<w:docDefaults><w:rPrDefault><w:rPr>"
        f'<w:sz w:val="{half_points}"/>'
        "</w:rPr></w:rPrDefault></w:docDefaults>"
    )


SIZED_STYLES = (
    doc_defaults(22)
    + "<w:style w:type='paragraph' w:styleId='Big'><w:rPr><w:sz w:val='26'/></w:rPr></w:style>"
    + "<w:style w:type='character' w:styleId='Huge'><w:rPr><w:sz w:val='40'/></w:rPr></w:style>"
)


PPR_DEFAULT = (
    "<w:docDefaults><w:pPrDefault><w:pPr>"
    '<w:spacing w:after="160" w:line="259" w:lineRule="auto"/>'
    "</w:pPr></w:pPrDefault></w:docDefaults>"
)
STYLE_SPACING = (
    "<w:style w:type='paragraph' w:default='1' w:styleId='Normal'>"
    "<w:pPr><w:spacing w:after='0' w:line='300' w:lineRule='auto'/></w:pPr></w:style>"
    "<w:style w:type='paragraph' w:styleId='Tight'><w:basedOn w:val='Normal'/>"
    "<w:pPr><w:spacing w:after='20'/></w:pPr></w:style>"
    "<w:style w:type='paragraph' w:styleId='Child'><w:basedOn w:val='Tight'/></w:style>"
)


def truncated(data: bytes) -> bytes:
    """Cut a file in half, so the zip's end record is gone."""
    return data[: len(data) // 2]


def with_far_directory_offset(data: bytes) -> bytes:
    """Point the end record's offset of the central directory 20000 bytes too far."""
    end = data.rfind(b"PK" + bytes((5, 6)))
    offset = int.from_bytes(data[end + 16 : end + 20], "little") + 20000
    return data[: end + 16] + offset.to_bytes(4, "little") + data[end + 20 :]


def with_unsupported_method(data: bytes) -> bytes:
    """Name a compression method that does not exist (99) for word/document.xml."""
    start = data.rfind(b"word/document.xml") - 46 + 10  # the method field of its directory entry
    return data[:start] + (99).to_bytes(2, "little") + data[start + 2 :]


def with_corrupt_deflate_stream(data: bytes) -> bytes:
    """Overwrite the start of word/document.xml's compressed bytes with an impossible block."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        header = archive.getinfo("word/document.xml").header_offset
    name_length = int.from_bytes(data[header + 26 : header + 28], "little")
    extra_length = int.from_bytes(data[header + 28 : header + 30], "little")
    start = header + 30 + name_length + extra_length
    return data[:start] + bytes((255,)) * 16 + data[start + 16 :]


def read_or_error(data: bytes) -> Document | DocxError:
    """Read ``data``; give back the ``DocxError`` instead of raising it. Other errors escape."""
    try:
        return from_bytes(data, "Lorem Changed.docx")
    except DocxError as error:
        return error


def texts(lines: tuple[Line, ...]) -> list[list[str]]:
    """Give the text of each run of each line."""
    return [[r.text for r in line.runs] for line in lines]


class TestPageSetup:
    """Tests for the page setup defaults."""

    def test_when_a_page_setup_has_no_arguments_it_should_equal_the_chart_profile_page(
        self,
    ) -> None:
        """When a PageSetup is made with no arguments, it should equal the chart profile's page.

        The house page is written once in `songsheets.profile`. This test is the only thing
        that ties the copy in `docx_io` to it.

        Function under test: :class:`songsheets.docx_io.PageSetup`
        """
        # Arrange
        names = (
            "page_width",
            "page_height",
            "margin_top",
            "margin_bottom",
            "margin_left",
            "margin_right",
            "columns",
            "column_gap",
        )

        # Act
        page = PageSetup()

        # Assert
        assert {name: getattr(page, name) for name in names} == {
            name: getattr(CHART, name) for name in names
        }


class TestReadDocx:
    """Tests for reading a .docx into paragraphs, lines and runs."""

    @pytest.mark.parametrize(
        ("sample", "line_count", "default_size"),
        [
            ("numbers", 70, 11.0),
            ("keyed", 70, 11.0),
            ("lyrics", 42, 12.0),
            ("congregation", 37, 11.0),
        ],
    )
    def test_when_file_is_a_lorem_sample_read_docx_should_give_one_paragraph(
        self, sample: str, line_count: int, default_size: float
    ) -> None:
        """When the file is a Lorem sample, read_docx should give one paragraph of its lines.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = FIXTURES / f"lorem-sample-{sample}.docx"

        # Act
        document = read_docx(path)

        # Assert
        assert len(document.paragraphs) == 1
        assert len(document.paragraphs[0].lines) == line_count
        assert document.default_size == default_size
        assert document.left_behind == {}

    def test_when_file_is_the_numbers_sample_read_docx_should_keep_the_title_and_its_break(
        self,
    ) -> None:
        """When the file is the numbers sample, read_docx should keep the title and its break.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = FIXTURES / "lorem-sample-numbers.docx"

        # Act
        first = read_docx(path).paragraphs[0].lines[0]

        # Assert
        title = Run(text="Lorem Ipsum Dolor Sit", size=16.0, bold=True)
        assert first == Line(runs=(title,), break_size=14.0, break_bold=True)

    def test_when_file_is_the_numbers_sample_read_docx_should_end_with_the_paragraph_mark_line(
        self,
    ) -> None:
        """When the file is the numbers sample, read_docx should end with the 7 pt mark line.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = FIXTURES / "lorem-sample-numbers.docx"

        # Act
        lines = read_docx(path).paragraphs[0].lines

        # Assert
        assert lines[-1] == Line(runs=(), break_size=7.0)
        assert lines[-2].break_size == 6.0

    def test_when_file_is_the_numbers_sample_read_docx_should_find_superscript_runs(self) -> None:
        """When the file is the numbers sample, read_docx should find superscript runs.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = FIXTURES / "lorem-sample-numbers.docx"

        # Act
        lines = read_docx(path).paragraphs[0].lines

        # Assert
        assert any(r.superscript for line in lines for r in line.runs)

    def test_when_file_is_a_lorem_sample_read_docx_should_give_the_house_page_setup(self) -> None:
        """When the file is a Lorem sample, read_docx should give the house page setup.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = FIXTURES / "lorem-sample-keyed.docx"

        # Act
        page = read_docx(path).page

        # Assert
        assert page == PageSetup(
            page_width=12240,
            page_height=15840,
            margin_top=432,
            margin_bottom=288,
            margin_left=288,
            margin_right=288,
            columns=2,
            column_gap=144,
            header_distance=720,
            footer_distance=720,
        )

    @pytest.mark.parametrize(
        ("sample", "spacing_after", "line_spacing"),
        [
            ("numbers", 160, 240),
            ("keyed", 160, 240),
            ("lyrics", 0, 240),
            ("congregation", 160, 259),
        ],
    )
    def test_when_a_sample_gets_spacing_from_its_styles_read_docx_should_resolve_it(
        self, sample: str, spacing_after: int, line_spacing: int
    ) -> None:
        """When a sample gets spacing from its styles, read_docx should report what is in force.

        Three samples inherit an 8 pt gap after the paragraph from the document defaults (the
        congregation sample also inherits 1.08 line spacing); the lyrics sample sets 0 pt after
        and single spacing in its Normal style.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = FIXTURES / f"lorem-sample-{sample}.docx"

        # Act
        paragraph = read_docx(path).paragraphs[0]

        # Assert
        assert (paragraph.spacing_after, paragraph.line_spacing) == (spacing_after, line_spacing)

    @pytest.mark.parametrize(
        ("styles", "ppr", "expected"),
        [
            pytest.param("", "", (0, 240), id="empty styles part"),
            pytest.param(PPR_DEFAULT, "", (160, 259), id="document defaults"),
            pytest.param(
                PPR_DEFAULT + STYLE_SPACING,
                "",
                (0, 300),
                id="default paragraph style over the defaults",
            ),
            pytest.param(
                PPR_DEFAULT + STYLE_SPACING,
                '<w:pStyle w:val="Tight"/>',
                (20, 300),
                id="named style over the default style",
            ),
            pytest.param(
                PPR_DEFAULT + STYLE_SPACING,
                '<w:pStyle w:val="Child"/>',
                (20, 300),
                id="style based on another",
            ),
            pytest.param(
                PPR_DEFAULT + STYLE_SPACING,
                '<w:pStyle w:val="Tight"/><w:spacing w:after="40"/>',
                (40, 300),
                id="own attribute over the style",
            ),
            pytest.param(
                PPR_DEFAULT,
                '<w:spacing w:line="400" w:lineRule="exact"/>',
                (160, 259),
                id="fixed line height is not used",
            ),
            pytest.param(
                PPR_DEFAULT,
                '<w:spacing w:after="0" w:line="240" w:lineRule="auto"/>',
                (0, 240),
                id="own after and line",
            ),
        ],
    )
    def test_when_spacing_is_set_in_several_places_read_docx_should_use_the_nearest(
        self, tmp_path: Path, styles: str, ppr: str, expected: tuple[int, int]
    ) -> None:
        """When spacing is set in several places, read_docx should use the nearest one.

        Order, nearest first: the paragraph itself, its named style and the styles that style
        is based on, the default paragraph style, the document defaults, then 0 pt and single.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_docx(tmp_path / "t.docx", para(run("Lorem"), ppr), styles=styles)

        # Act
        paragraph = read_docx(path).paragraphs[0]

        # Assert
        assert (paragraph.spacing_after, paragraph.line_spacing) == expected

    @pytest.mark.parametrize(
        ("styles", "expected"),
        [
            pytest.param(doc_defaults(24), 12.0, id="document defaults"),
            pytest.param(
                "<w:docDefaults><w:rPrDefault><w:rPr><w:sz w:val='22'/></w:rPr></w:rPrDefault>"
                "</w:docDefaults><w:style w:type='paragraph' w:default='1' w:styleId='Normal'>"
                "<w:rPr><w:sz w:val='26'/></w:rPr></w:style>",
                13.0,
                id="default paragraph style over the defaults",
            ),
        ],
    )
    def test_when_text_has_no_size_read_docx_should_use_the_default_from_styles(
        self, tmp_path: Path, styles: str, expected: float
    ) -> None:
        """When body text has no size of its own, read_docx should use the styles.xml default.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_docx(tmp_path / "t.docx", para(run("Lorem")), styles=styles)

        # Act
        document = read_docx(path)

        # Assert
        assert document.paragraphs[0].lines[0].runs[0].size == expected
        assert document.default_size == expected

    def test_when_the_file_has_no_styles_part_read_docx_should_use_ten_points(
        self, tmp_path: Path
    ) -> None:
        """When the file has no styles.xml, read_docx should read unsized text as 10 pt.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_docx(tmp_path / "t.docx", para(run("Lorem")))

        # Act
        document = read_docx(path)

        # Assert
        assert document.paragraphs[0].lines[0].runs[0].size == 10.0

    def test_when_other_styles_set_a_size_nothing_uses_read_docx_should_ignore_them(
        self, tmp_path: Path
    ) -> None:
        """When styles that no text names set sizes, read_docx should ignore them.

        A default character style and a paragraph style that is not the default set sizes here.
        Only the document defaults and the default paragraph style give the size of text that
        names no style, and an unused style is not counted.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        styles = SIZED_STYLES + (
            "<w:style w:type='character' w:default='1' w:styleId='Plain'>"
            "<w:rPr><w:sz w:val='44'/></w:rPr></w:style>"
        )
        path = make_docx(tmp_path / "t.docx", para(run("Lorem")), styles=styles)

        # Act
        document = read_docx(path)

        # Assert
        assert document.paragraphs[0].lines[0].runs[0].size == 11.0
        assert document.left_behind == {}

    def test_when_a_run_is_bold_italic_superscript_symbol_read_docx_should_keep_all(
        self, tmp_path: Path
    ) -> None:
        """When a run is bold, italic, superscript and Segoe UI Symbol, read_docx should keep all.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        rpr = (
            '<w:rFonts w:ascii="Segoe UI Symbol" w:hAnsi="Segoe UI Symbol"/><w:b/><w:i/>'
            '<w:sz w:val="23"/><w:vertAlign w:val="superscript"/>'
        )
        path = make_docx(tmp_path / "t.docx", para(run(FLAT, rpr)))

        # Act
        runs = read_docx(path).paragraphs[0].lines[0].runs

        # Assert
        expected = Run(
            text=FLAT, size=11.5, bold=True, italic=True, superscript=True, font="Segoe UI Symbol"
        )
        assert runs == (expected,)

    @pytest.mark.parametrize("value", ["0", "false", "off"])
    def test_when_a_toggle_is_switched_off_read_docx_should_read_it_as_off(
        self, tmp_path: Path, value: str
    ) -> None:
        """When bold is written as off, read_docx should read the run as not bold.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_docx(tmp_path / "t.docx", para(run("Lorem", f'<w:b w:val="{value}"/>')))

        # Act
        runs = read_docx(path).paragraphs[0].lines[0].runs

        # Assert
        assert runs[0].bold is False

    def test_when_text_holds_xml_characters_and_edge_spaces_read_docx_should_keep_them(
        self, tmp_path: Path
    ) -> None:
        """When text holds XML characters and edge spaces, read_docx should keep them exactly.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        content = run("  G   &amp; &lt;C&gt; &quot;q&quot;  ") + run("      ")
        path = make_docx(tmp_path / "t.docx", para(content))

        # Act
        runs = read_docx(path).paragraphs[0].lines[0].runs

        # Assert
        assert [r.text for r in runs] == ['  G   & <C> "q"  ', "      "]

    def test_when_a_break_sits_inside_a_run_read_docx_should_end_the_line_with_its_format(
        self, tmp_path: Path
    ) -> None:
        """When a break sits inside a run, read_docx should end the line with that run's format.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        rpr = '<w:b/><w:sz w:val="28"/>'
        content = f"<w:r><w:rPr>{rpr}</w:rPr><w:t>Lorem</w:t><w:br/><w:t>Ipsum</w:t></w:r>"
        path = make_docx(tmp_path / "t.docx", para(content))

        # Act
        lines = read_docx(path).paragraphs[0].lines

        # Assert
        first = lines[0]
        assert (first.runs[0].text, first.break_size, first.break_bold) == ("Lorem", 14.0, True)
        assert lines[1].runs[0].text == "Ipsum"

    def test_when_a_break_run_has_no_properties_read_docx_should_size_it_from_the_default(
        self, tmp_path: Path
    ) -> None:
        """When a break run has no properties, read_docx should size the break from the default.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        styles = doc_defaults(24)
        path = make_docx(tmp_path / "t.docx", para("<w:r><w:br/></w:r>"), styles=styles)

        # Act
        lines = read_docx(path).paragraphs[0].lines

        # Assert
        assert [line.break_size for line in lines] == [12.0, 12.0]

    def test_when_a_paragraph_starts_with_a_column_break_read_docx_should_flag_it(
        self, tmp_path: Path
    ) -> None:
        """When a paragraph starts with a column break, read_docx should flag the paragraph.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        content = '<w:r><w:br w:type="column"/></w:r>' + run("Lorem")
        path = make_docx(tmp_path / "t.docx", para(content))

        # Act
        paragraph = read_docx(path).paragraphs[0]

        # Assert
        assert paragraph.column_break_before is True
        assert texts(paragraph.lines) == [["Lorem"]]

    def test_when_a_column_break_is_mid_paragraph_read_docx_should_divide_the_paragraph(
        self, tmp_path: Path
    ) -> None:
        """When a column break is mid-paragraph, read_docx should divide the paragraph there.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        content = (
            run("Lorem")
            + "<w:r><w:br/></w:r>"
            + '<w:r><w:br w:type="column"/></w:r>'
            + run("Ipsum")
        )
        path = make_docx(tmp_path / "t.docx", para(content))

        # Act
        first, second = read_docx(path).paragraphs

        # Assert
        assert first.column_break_before is False
        assert texts(first.lines) == [["Lorem"], []]
        assert second.column_break_before is True
        assert texts(second.lines) == [["Ipsum"]]

    def test_when_two_column_breaks_follow_each_other_read_docx_should_keep_both(
        self, tmp_path: Path
    ) -> None:
        """When two column breaks follow each other, read_docx should keep both.

        The first break starts an empty paragraph, so a whole column is left empty.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        column_break = '<w:r><w:br w:type="column"/></w:r>'
        path = make_docx(tmp_path / "t.docx", para(column_break + column_break + run("Lorem")))

        # Act
        first, second = read_docx(path).paragraphs

        # Assert
        assert (first.column_break_before, second.column_break_before) == (True, True)
        assert texts(first.lines) == [[]]
        assert texts(second.lines) == [["Lorem"]]

    @pytest.mark.parametrize(
        ("body", "key"),
        [
            (para("<w:r><w:drawing/></w:r>"), "pictures"),
            (para('<w:r><w:commentReference w:id="0"/></w:r>'), "comments"),
            (para(run("Lorem", '<w:highlight w:val="yellow"/>')), "highlights"),
            (para(run("Lorem", '<w:u w:val="single"/>')), "underlined text"),
            (para(run("Lorem", '<w:color w:val="FF0000"/>')), "colored text"),
            (para("<w:hyperlink>" + run("Lorem") + "</w:hyperlink>"), "links"),
            (para("<w:r><w:tab/></w:r>"), "tabs"),
            (para("") + "<w:tbl><w:tr/></w:tbl>", "tables"),
            (para('<w:r><w:br w:type="page"/></w:r>'), "page breaks"),
            (para('<w:r><w:footnoteReference w:id="1"/></w:r>'), "footnotes"),
            (
                para(run("Lorem"), '<w:spacing w:line="240" w:lineRule="exact"/>'),
                "fixed line heights",
            ),
            (para(run("Lorem"), "<w:sectPr/>"), "section breaks"),
            (para('<w:r><w:sym w:font="Segoe UI Symbol" w:char="266D"/></w:r>'), "symbols"),
            (para("<w:r><w:noBreakHyphen/></w:r>"), "symbols"),
            (para("<w:r><w:softHyphen/></w:r>"), "symbols"),
            (
                "<w:sdt><w:sdtContent>" + para(run("Lorem")) + "</w:sdtContent></w:sdt>",
                "content controls",
            ),
            (
                para("<w:sdt><w:sdtContent>" + run("Lorem") + "</w:sdtContent></w:sdt>"),
                "content controls",
            ),
        ],
    )
    def test_when_file_holds_something_the_model_cannot_carry_read_docx_should_count_it(
        self, tmp_path: Path, body: str, key: str
    ) -> None:
        """When the file holds something the model cannot carry, read_docx should count it.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_docx(tmp_path / "t.docx", body)

        # Act
        document = read_docx(path)

        # Assert
        assert document.left_behind == {key: 1}

    def test_when_the_file_holds_the_same_thing_twice_read_docx_should_count_each(
        self, tmp_path: Path
    ) -> None:
        """When the file holds two pictures, read_docx should count two.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_docx(tmp_path / "t.docx", para("<w:r><w:drawing/></w:r>" * 2))

        # Act
        document = read_docx(path)

        # Assert
        assert document.left_behind == {"pictures": 2}

    def test_when_a_paragraph_is_inside_a_content_control_read_docx_should_keep_its_text(
        self, tmp_path: Path
    ) -> None:
        """When a paragraph sits inside a content control, read_docx should keep its text.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        body = "<w:sdt><w:sdtContent>" + para(run("Lorem")) + "</w:sdtContent></w:sdt>"
        path = make_docx(tmp_path / "t.docx", body + para(run("Ipsum")))

        # Act
        paragraphs = read_docx(path).paragraphs

        # Assert
        assert [p.lines[0].runs[0].text for p in paragraphs] == ["Lorem", "Ipsum"]

    @pytest.mark.parametrize(
        ("body", "styles"),
        [
            pytest.param(
                para(run("Lorem"), '<w:pStyle w:val="Big"/>'), SIZED_STYLES, id="paragraph style"
            ),
            pytest.param(
                para(run("Lorem", '<w:rStyle w:val="Huge"/>')), SIZED_STYLES, id="character style"
            ),
            pytest.param(
                para(run("Lorem")),
                SIZED_STYLES + "<w:style w:type='paragraph' w:default='1' w:styleId='Normal'>"
                "<w:basedOn w:val='Big'/></w:style>",
                id="default style based on a sized style",
            ),
        ],
    )
    def test_when_text_gets_its_size_from_a_named_style_read_docx_should_count_the_style(
        self, tmp_path: Path, body: str, styles: str
    ) -> None:
        """When text gets its size from a named style, read_docx should count the style.

        The text is read at the file's default size, so the count is the only sign that the
        size may be wrong.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_docx(tmp_path / "t.docx", body, styles=styles)

        # Act
        document = read_docx(path)

        # Assert
        assert document.left_behind == {"styles": 1}
        assert document.paragraphs[0].lines[0].runs[0].size == 11.0

    @pytest.mark.parametrize(
        "ppr",
        [
            pytest.param('<w:pStyle w:val="Normal"/>', id="the default style by name"),
            pytest.param('<w:pStyle w:val="Plain"/>', id="a style with no size"),
        ],
    )
    def test_when_text_names_a_style_that_sets_no_size_read_docx_should_not_count_it(
        self, tmp_path: Path, ppr: str
    ) -> None:
        """When text names the default style or a style with no size, read_docx should not count it.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        styles = (
            SIZED_STYLES + "<w:style w:type='paragraph' w:default='1' w:styleId='Normal'>"
            "<w:rPr><w:sz w:val='26'/></w:rPr></w:style>"
            "<w:style w:type='paragraph' w:styleId='Plain'/>"
        )
        path = make_docx(tmp_path / "t.docx", para(run("Lorem"), ppr), styles=styles)

        # Act
        document = read_docx(path)

        # Assert
        assert document.left_behind == {}

    @pytest.mark.parametrize(
        "body",
        [
            pytest.param("", id="no section properties"),
            pytest.param("<w:sectPr/>", id="empty section properties"),
        ],
    )
    def test_when_the_file_sets_no_page_read_docx_should_give_words_own_page(
        self, tmp_path: Path, body: str
    ) -> None:
        """When the file sets no page, read_docx should give Word's own page, not the house page.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_docx(tmp_path / "t.docx", para(run("Lorem")) + body)

        # Act
        page = read_docx(path).page

        # Assert
        assert page == PageSetup(
            margin_top=1440,
            margin_bottom=1440,
            margin_left=1440,
            margin_right=1440,
            columns=1,
            column_gap=720,
        )

    def test_when_text_sits_inside_a_link_read_docx_should_keep_the_text(
        self, tmp_path: Path
    ) -> None:
        """When text sits inside a link, read_docx should keep the text.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_docx(
            tmp_path / "t.docx", para("<w:hyperlink>" + run("Lorem") + "</w:hyperlink>")
        )

        # Act
        runs = read_docx(path).paragraphs[0].lines[0].runs

        # Assert
        assert [r.text for r in runs] == ["Lorem"]

    def test_when_formatting_is_written_as_none_read_docx_should_not_count_it(
        self, tmp_path: Path
    ) -> None:
        """When underline, color and highlight are none or auto, read_docx should not count them.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        rpr = '<w:u w:val="none"/><w:color w:val="auto"/><w:highlight w:val="none"/>'
        path = make_docx(tmp_path / "t.docx", para(run("Lorem", rpr)))

        # Act
        document = read_docx(path)

        # Assert
        assert document.left_behind == {}

    @pytest.mark.parametrize("suffix", [".DOCX", ".Docx", ".docx"])
    def test_when_file_type_is_in_any_letter_case_read_docx_should_read_it(
        self, tmp_path: Path, suffix: str
    ) -> None:
        """When the file type is in any letter case, read_docx should read the file.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = tmp_path / f"Lorem{suffix}"
        shutil.copy(FIXTURES / "lorem-sample-keyed.docx", path)

        # Act
        document = read_docx(path)

        # Assert
        assert len(document.paragraphs[0].lines) == 70

    @pytest.mark.parametrize("name", ["Lorem.doc", "Lorem.txt", "Lorem"])
    def test_when_file_is_not_a_docx_read_docx_should_raise_naming_the_file(
        self, tmp_path: Path, name: str
    ) -> None:
        """When the file is not a .docx, read_docx should raise an error naming the file.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = tmp_path / name
        path.write_bytes(b"Lorem ipsum")
        expected = f"{path}: not a .docx file"

        # Act
        with pytest.raises(DocxError) as caught:
            read_docx(path)

        # Assert
        assert str(caught.value) == expected

    def test_when_file_does_not_exist_read_docx_should_raise_naming_the_file(
        self, tmp_path: Path
    ) -> None:
        """When the file does not exist, read_docx should raise an error naming the file.

        The operating system's own wording after the prefix is not asserted.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = tmp_path / "Lorem Missing.docx"
        expected_start = f"{path}: cannot be read ("

        # Act
        with pytest.raises(DocxError) as caught:
            read_docx(path)

        # Assert
        assert str(caught.value).startswith(expected_start)

    @pytest.mark.parametrize(
        ("contents", "own_text"),
        [
            pytest.param(b"this is not a zip file", "not a readable Word file (", id="not a zip"),
            pytest.param(
                zip_bytes({"readme.txt": "Lorem"}),
                "the file has no word/document.xml, so it is not a Word document",
                id="no document part",
            ),
            pytest.param(
                zip_bytes({"word/document.xml": "<w:document"}),
                "word/document.xml is damaged (",
                id="document is not XML",
            ),
            pytest.param(
                zip_bytes({"word/document.xml": f"<w:document {NAMESPACE}/>"}),
                "word/document.xml has no body",
                id="no body",
            ),
            pytest.param(
                zip_bytes({"word/document.xml": '<?xml version="1.0" encoding="UTF-9"?><a/>'}),
                "not a readable Word file (",
                id="unknown encoding",
            ),
            pytest.param(truncated(KEYED), "not a readable Word file (", id="truncated"),
            pytest.param(
                with_far_directory_offset(KEYED),
                "not a readable Word file (",
                id="far directory offset",
            ),
            pytest.param(
                with_unsupported_method(KEYED),
                "not a readable Word file (",
                id="unsupported compression method",
            ),
            pytest.param(
                with_corrupt_deflate_stream(KEYED),
                "not a readable Word file (",
                id="corrupt compressed data",
            ),
        ],
    )
    def test_when_file_cannot_be_read_as_word_read_docx_should_raise_naming_the_file(
        self, tmp_path: Path, contents: bytes, own_text: str
    ) -> None:
        """When the file is not a readable Word file, read_docx should raise naming the file.

        Only this module's own wording is asserted, after the file name. The wording of the zip,
        zlib and XML libraries that follows it in parentheses differs between versions.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = tmp_path / "Lorem Unreadable.docx"
        path.write_bytes(contents)
        expected_start = f"{path}: {own_text}"

        # Act
        with pytest.raises(DocxError) as caught:
            read_docx(path)

        # Assert
        assert str(caught.value).startswith(expected_start)

    def test_when_a_part_unpacks_past_the_cap_read_docx_should_raise_naming_file_and_part(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a part unpacks to more than the cap, read_docx should raise naming file and part.

        The cap is lowered for the test, so a small file stands in for a zip bomb.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        monkeypatch.setattr(docx_io, "MAX_PART_BYTES", 100)
        path = make_docx(tmp_path / "Lorem Bomb.docx", para(run("Lorem " * 100)))
        expected = (
            f"{path}: word/document.xml is larger than 100 bytes when unpacked, so it was not read"
        )

        # Act
        with pytest.raises(DocxError) as caught:
            read_docx(path)

        # Assert
        assert str(caught.value) == expected

    def test_when_the_file_has_a_footer_read_docx_should_read_its_text_and_page_number_size(
        self, tmp_path: Path
    ) -> None:
        """When the file has a footer, read_docx should read its centered text and number size.

        The footer is hand-built here in Word's layout: a tab, the centered text, a tab, then
        the page number field.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        package = "http://schemas.openxmlformats.org/package/2006/relationships"
        body = (
            f'<w:document {NAMESPACE} xmlns:r="{office}"><w:body>{para(run("Lorem"))}'
            '<w:sectPr><w:footerReference w:type="default" r:id="rId1"/></w:sectPr>'
            "</w:body></w:document>"
        )
        rels = (
            f'<Relationships xmlns="{package}">'
            '<Relationship Id="rId1" Type="footer" Target="footer1.xml"/></Relationships>'
        )
        fonts = '<w:rFonts w:ascii="Arial" w:hAnsi="Arial"/>'
        field_run = f'<w:r><w:rPr>{fonts}<w:sz w:val="16"/></w:rPr>%s</w:r>'
        footer = (
            f"<w:ftr {NAMESPACE}><w:p><w:r><w:tab/></w:r>"
            f'<w:r><w:rPr>{fonts}<w:i/><w:sz w:val="14"/></w:rPr><w:t>Lorem Ipsum</w:t></w:r>'
            "<w:r><w:tab/></w:r>"
            + field_run % '<w:fldChar w:fldCharType="begin"/>'
            + field_run % "<w:instrText>PAGE</w:instrText>"
            + field_run % '<w:fldChar w:fldCharType="end"/>'
            + "</w:p></w:ftr>"
        )
        path = make_zip(
            tmp_path / "Lorem Footer.docx",
            {
                "word/document.xml": body,
                "word/_rels/document.xml.rels": rels,
                "word/footer1.xml": footer,
            },
        )

        # Act
        result = read_docx(path).footer

        # Assert
        centered = Run(text="Lorem Ipsum", size=7.0, italic=True, font="Arial")
        assert result == Footer(center=(centered,), page_number_size=8.0)


class TestFromBytes:
    """Tests for reading a .docx held in memory."""

    def test_when_single_bytes_of_a_file_change_from_bytes_should_only_ever_raise_docx_error(
        self,
    ) -> None:
        """When one byte of a real file is changed, from_bytes should read it or raise DocxError.

        The same 300 changes are tried every run (the seed is fixed). No other exception may
        escape, because a catalog run reads about 200 files and must report a bad one, not stop.

        Function under test: :func:`songsheets.docx_io.from_bytes`
        """
        # Arrange
        chooser = random.Random(7)
        changed_files = []
        for _ in range(300):
            changed = bytearray(KEYED)
            changed[chooser.randrange(len(changed))] = chooser.randrange(256)
            changed_files.append(bytes(changed))

        # Act
        outcomes = [read_or_error(data) for data in changed_files]

        # Assert
        assert len(outcomes) == 300
        assert all(isinstance(outcome, Document | DocxError) for outcome in outcomes)

    @pytest.mark.parametrize(
        ("arguments", "expected_start"),
        [
            pytest.param(("Lorem Memory",), "Lorem Memory: not a readable Word file (", id="named"),
            pytest.param((), "document: not a readable Word file (", id="default name"),
        ],
    )
    def test_when_file_is_unreadable_from_bytes_should_call_it_by_the_name_given(
        self, arguments: tuple[str, ...], expected_start: str
    ) -> None:
        """When the data is unreadable, from_bytes should call the file by its name, or "document".

        Function under test: :func:`songsheets.docx_io.from_bytes`
        """
        # Arrange
        data = b"Lorem ipsum"

        # Act
        with pytest.raises(DocxError) as caught:
            from_bytes(data, *arguments)

        # Assert
        assert str(caught.value).startswith(expected_start)
