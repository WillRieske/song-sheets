"""Tests for songsheets.docx_io."""

import io
import random
import shutil
import threading
import time
import zipfile
from dataclasses import replace
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest
from hypothesis import given
from hypothesis import strategies as st

from songsheets import docx_io
from songsheets.docx_io import (
    Document,
    DocxError,
    Footer,
    Line,
    PageSetup,
    Paragraph,
    Run,
    from_bytes,
    normalize_blank_lines,
    read_docx,
    split_paragraph,
    to_bytes,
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


def with_encrypted_member(data: bytes) -> bytes:
    """Set the "encrypted" flag (bit 0) on word/document.xml, in its local and central headers."""
    name = b"word/document.xml"
    local = data.index(b"PK\x03\x04")
    while data[local + 30 : local + 30 + len(name)] != name:
        local = data.index(b"PK\x03\x04", local + 1)
    central = data.index(b"PK\x01\x02")
    while data[central + 46 : central + 46 + len(name)] != name:
        central = data.index(b"PK\x01\x02", central + 1)
    changed = bytearray(data)
    changed[local + 6] |= 1
    changed[central + 8] |= 1
    return bytes(changed)


def read_within(data: bytes, seconds: float = 5.0) -> Document:
    """Read ``data`` in a daemon thread; fail the test (not hang) if it takes over ``seconds``."""
    outcome: list[Document] = []
    errors: list[BaseException] = []

    def work() -> None:
        try:
            outcome.append(from_bytes(data))
        except BaseException as error:  # handed back to the test thread
            errors.append(error)

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    thread.join(seconds)
    assert not thread.is_alive(), f"from_bytes did not finish within {seconds} s (a loop?)"
    if errors:
        raise errors[0]
    return outcome[0]


def chart_bytes(body: str, *, styles: str | None = None, section: str = "") -> bytes:
    """Make the bytes of a minimal .docx from ``body`` and ``section`` (XML) and optional styles."""
    document = f"<w:document {NAMESPACE}><w:body>{body}{section}</w:body></w:document>"
    parts = {"word/document.xml": document}
    if styles is not None:
        parts["word/styles.xml"] = f"<w:styles {NAMESPACE}>{styles}</w:styles>"
    return zip_bytes(parts)


def style_chain(length: int, last: str) -> str:
    """Make ``length`` paragraph styles, each based on the next; the last one holds ``last``."""
    styles = []
    for index in range(length):
        parent = f"<w:basedOn w:val='S{index + 1}'/>" if index + 1 < length else ""
        content = last if index + 1 == length else ""
        styles.append(
            f"<w:style w:type='paragraph' w:styleId='S{index}'>{parent}{content}</w:style>"
        )
    return "".join(styles)


def read_or_error(data: bytes) -> Document | DocxError:
    """Read ``data``; give back the ``DocxError`` instead of raising it. Other errors escape."""
    try:
        return from_bytes(data, "Lorem Changed.docx")
    except DocxError as error:
        return error


def make_line(text: str = "", size: float = 12.0, break_size: float = 12.0) -> Line:
    """Make a line holding one run of ``text`` (no run if empty) and a break of ``break_size``."""
    runs = (Run(text=text, size=size),) if text else ()
    return Line(runs=runs, break_size=break_size)


def single(*lines: Line) -> Paragraph:
    """Make one paragraph of the given lines."""
    return Paragraph(lines=tuple(lines))


def make_document(*paragraphs: Paragraph, footer: Footer | None = None) -> Document:
    """Make a document of the given paragraphs on the house page."""
    return Document(paragraphs=paragraphs, page=PageSetup(), footer=footer)


def rewrite_part(data: bytes, part: str, text: str | bytes) -> bytes:
    """Copy a .docx held in ``data``, replacing the text of one part."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, "w") as target:
        for item in source.namelist():
            target.writestr(item, text if item == part else source.read(item))
    return out.getvalue()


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

    def test_when_a_run_names_only_a_theme_font_read_docx_should_read_the_fallback_font(
        self, tmp_path: Path
    ) -> None:
        """When a run names only a theme font, read_docx should give it the fallback font.

        The same fallback is used for the file's default font, so the two agree.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        rpr = '<w:rFonts w:asciiTheme="minorHAnsi"/>'
        styles = "<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii='Lorem Sans'/>"
        styles += "</w:rPr></w:rPrDefault></w:docDefaults>"
        path = make_docx(tmp_path / "t.docx", para(run("Lorem", rpr)), styles=styles)

        # Act
        runs = read_docx(path).paragraphs[0].lines[0].runs

        # Assert
        assert runs[0].font == "Calibri"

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

    def test_when_a_carriage_return_sits_inside_a_run_read_docx_should_end_the_line(
        self, tmp_path: Path
    ) -> None:
        """When a run holds a carriage return, read_docx should end the line there.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        content = "<w:r><w:t>Lorem</w:t><w:cr/><w:t>Ipsum</w:t></w:r>"
        path = make_docx(tmp_path / "t.docx", para(content))

        # Act
        lines = read_docx(path).paragraphs[0].lines

        # Assert
        assert texts(lines) == [["Lorem"], ["Ipsum"]]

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
            (para("<w:r><w:pict/></w:r>"), "pictures"),
            (para("<w:r><w:object/></w:r>"), "pictures"),
            (
                para(
                    "<w:r><mc:AlternateContent "
                    'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"/></w:r>'
                ),
                "pictures",
            ),
            (para("<w:r><w:ptab/></w:r>"), "symbols"),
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
            (para(run("Lorem", "<w:vanish/>")), "hidden text"),
            (para(run("Lorem", "<w:strike/>")), "strikethrough"),
            (para(run("Lorem", "<w:dstrike/>")), "strikethrough"),
            (para(run("Lorem", '<w:vertAlign w:val="subscript"/>')), "subscript"),
            (para(run("Lorem", "<w:caps/>")), "capitals"),
            (para(run("Lorem", "<w:smallCaps/>")), "capitals"),
            (para(run("Lorem"), '<w:jc w:val="center"/>'), "alignment"),
            (para(run("Lorem"), '<w:ind w:left="720"/>'), "indents"),
            (para(run("Lorem"), '<w:ind w:firstLine="360"/>'), "indents"),
            (para(run("Lorem"), '<w:spacing w:before="240"/>'), "space before"),
            (
                para(run("Lorem"), '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="3"/></w:numPr>'),
                "lists",
            ),
            (para(run("Lorem"), "<w:pageBreakBefore/>"), "page breaks"),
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
            pytest.param(
                para(run("Lorem"), '<w:pStyle w:val="Heading2"/>'),
                SIZED_STYLES
                + "<w:style w:type='paragraph' w:styleId='Heading2'><w:basedOn w:val='Big'/>"
                "</w:style>",
                id="paragraph style based on a sized style",
            ),
            pytest.param(
                para(run("Lorem", '<w:rStyle w:val="Huge2"/>')),
                SIZED_STYLES
                + "<w:style w:type='character' w:styleId='Huge2'><w:basedOn w:val='Huge'/>"
                "</w:style>",
                id="character style based on a sized style",
            ),
            pytest.param(
                para(run("Lorem"), '<w:pStyle w:val="Heading3"/>'),
                SIZED_STYLES
                + "<w:style w:type='paragraph' w:styleId='Heading2'><w:basedOn w:val='Big'/>"
                "</w:style>"
                "<w:style w:type='paragraph' w:styleId='Heading3'><w:basedOn w:val='Heading2'/>"
                "</w:style>",
                id="paragraph style two steps from a sized style",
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

    @pytest.mark.parametrize(
        ("ppr", "rpr"),
        [
            pytest.param('<w:jc w:val="left"/>', "", id="left alignment"),
            pytest.param('<w:jc w:val="start"/>', "", id="start alignment"),
            pytest.param('<w:ind w:left="0" w:firstLine="0"/>', "", id="zero indents"),
            pytest.param('<w:spacing w:before="0"/>', "", id="no space before"),
            pytest.param('<w:numPr><w:numId w:val="0"/></w:numPr>', "", id="list turned off"),
            pytest.param('<w:pageBreakBefore w:val="0"/>', "", id="no page break"),
            pytest.param("", '<w:vanish w:val="0"/>', id="hidden text turned off"),
            pytest.param("", '<w:strike w:val="false"/>', id="strikethrough turned off"),
            pytest.param("", '<w:vertAlign w:val="baseline"/>', id="baseline"),
            pytest.param("", '<w:caps w:val="off"/>', id="capitals turned off"),
            pytest.param("", '<w:color w:val="000000"/>', id="black text"),
        ],
    )
    def test_when_formatting_is_set_to_its_default_read_docx_should_not_count_it(
        self, tmp_path: Path, ppr: str, rpr: str
    ) -> None:
        """When paragraph or run formatting is written with its default value, it is not counted.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_docx(tmp_path / "t.docx", para(run("Lorem", rpr), ppr))

        # Act
        document = read_docx(path)

        # Assert
        assert document.left_behind == {}

    @pytest.mark.parametrize(
        ("body", "styles"),
        [
            pytest.param(
                para(run("Lorem"), '<w:pStyle w:val="Strong"/>'),
                "<w:style w:type='paragraph' w:styleId='Strong'><w:rPr><w:b/></w:rPr></w:style>",
                id="paragraph style that is bold",
            ),
            pytest.param(
                para(run("Lorem", '<w:rStyle w:val="Emph"/>')),
                "<w:style w:type='character' w:styleId='Emph'><w:rPr><w:i/></w:rPr></w:style>",
                id="character style that is italic",
            ),
            pytest.param(
                para(run("Lorem", '<w:rStyle w:val="Up"/>')),
                "<w:style w:type='character' w:styleId='Up'><w:rPr>"
                '<w:vertAlign w:val="superscript"/></w:rPr></w:style>',
                id="character style that is superscript",
            ),
            pytest.param(
                para(run("Lorem", '<w:rStyle w:val="Fancy"/>')),
                "<w:style w:type='character' w:styleId='Fancy'><w:rPr>"
                '<w:rFonts w:ascii="Lorem Serif"/></w:rPr></w:style>',
                id="character style with a font",
            ),
            pytest.param(
                para(run("Lorem", '<w:rStyle w:val="Emph2"/>')),
                "<w:style w:type='character' w:styleId='Emph'><w:rPr><w:b/></w:rPr></w:style>"
                "<w:style w:type='character' w:styleId='Emph2'><w:basedOn w:val='Emph'/></w:style>",
                id="character style based on a bold one",
            ),
            pytest.param(
                para(run("Lorem")),
                "<w:style w:type='paragraph' w:default='1' w:styleId='Normal'><w:rPr><w:b/>"
                "</w:rPr></w:style>",
                id="default paragraph style that is bold",
            ),
        ],
    )
    def test_when_a_named_style_sets_a_format_the_reader_skips_read_docx_should_count_it(
        self, tmp_path: Path, body: str, styles: str
    ) -> None:
        """When text uses a style that sets bold, italic, superscript or a font, it is counted.

        The reader reads those from the run only, so the count is the sign they may be wrong.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_docx(tmp_path / "t.docx", body, styles=styles)

        # Act
        document = read_docx(path)

        # Assert
        assert document.left_behind == {"style formatting": 1}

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
            pytest.param(
                with_encrypted_member(KEYED),
                "not a readable Word file (",
                id="encrypted member",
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

    def test_when_a_part_is_read_from_the_zip_read_docx_should_ask_for_no_more_than_the_cap(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a part is read, read_docx should never ask the zip for more than cap + 1 bytes.

        A read of the whole stream would unpack a zip bomb in memory before the size is compared.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        monkeypatch.setattr(docx_io, "MAX_PART_BYTES", 100)
        path = make_docx(tmp_path / "Lorem Bomb.docx", para(run("Lorem " * 100)))
        asked: list[int | None] = []
        real_open = zipfile.ZipFile.open

        class Recording:
            def __init__(self, stream: object) -> None:
                self._stream = stream

            def __enter__(self) -> "Recording":
                return self

            def __exit__(self, *_: object) -> None:
                self._stream.close()  # type: ignore[attr-defined]

            def read(self, size: int | None = None) -> bytes:
                asked.append(size)
                data: bytes = self._stream.read(size)  # type: ignore[attr-defined]
                return data

        monkeypatch.setattr(
            zipfile.ZipFile, "open", lambda self, *a, **k: Recording(real_open(self, *a, **k))
        )

        # Act
        with pytest.raises(DocxError):
            read_docx(path)

        # Assert
        assert asked == [101]

    def test_when_the_file_is_larger_than_the_cap_read_docx_should_raise_naming_the_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the file itself is larger than the cap, read_docx should refuse it unread.

        The cap is lowered for the test, so a small file stands in for a huge one.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        monkeypatch.setattr(docx_io, "MAX_FILE_BYTES", 100)
        path = make_docx(tmp_path / "Lorem Huge.docx", para(run("Lorem " * 100)))
        expected = f"{path}: the file is larger than 100 bytes, so it was not read"

        # Act
        with pytest.raises(DocxError) as caught:
            read_docx(path)

        # Assert
        assert str(caught.value) == expected

    def test_when_the_caps_are_read_docx_should_leave_room_over_every_real_part(self) -> None:
        """When the caps are set, they should be far above the four real samples.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        largest = 0
        for sample in FIXTURES.glob("lorem-sample-*.docx"):
            with zipfile.ZipFile(sample) as archive:
                largest = max(largest, *(info.file_size for info in archive.infolist()))

        # Act
        part_cap = docx_io.MAX_PART_BYTES

        # Assert
        assert part_cap == 8 * 1024 * 1024
        assert part_cap >= 100 * largest
        assert docx_io.MAX_FILE_BYTES == 32 * 1024 * 1024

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

    @pytest.mark.parametrize(
        ("tab_text", "expected"),
        [
            pytest.param(None, "Loremipsum", id="dropped by default"),
            pytest.param(" ", "Lorem ipsum", id="read as the text given"),
        ],
    )
    def test_when_a_run_holds_a_tab_read_docx_should_drop_it_unless_tab_text_is_given(
        self, tmp_path: Path, tab_text: str | None, expected: str
    ) -> None:
        """When a run holds a tab, read_docx should read it as tab_text, and count it.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_docx(
            tmp_path / "t.docx", para("<w:r><w:t>Lorem</w:t><w:tab/><w:t>ipsum</w:t></w:r>")
        )

        # Act
        document = read_docx(path) if tab_text is None else read_docx(path, tab_text=tab_text)

        # Assert
        assert texts(document.paragraphs[0].lines) == [[expected]]
        assert document.left_behind == {"tabs": 1}


def make_footer_docx(
    tmp_path: Path,
    footer_body: str,
    *,
    target: str = "footer1.xml",
    mode: str = "",
    with_part: bool = True,
    layout: str = "{}",
) -> Path:
    """Write a .docx whose section names a footer holding ``footer_body`` (a paragraph's XML).

    ``layout`` is the footer's XML with ``{}`` where the paragraph goes.
    """
    office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    package = "http://schemas.openxmlformats.org/package/2006/relationships"
    document = (
        f'<w:document {NAMESPACE} xmlns:r="{office}"><w:body>{para(run("Lorem"))}'
        '<w:sectPr><w:footerReference w:type="default" r:id="rId1"/></w:sectPr>'
        "</w:body></w:document>"
    )
    rels = (
        f'<Relationships xmlns="{package}"><Relationship Id="rId1" Type="footer" '
        f'Target="{target}"{mode}/></Relationships>'
    )
    parts = {"word/document.xml": document, "word/_rels/document.xml.rels": rels}
    if with_part:
        paragraph = f"<w:p>{footer_body}</w:p>"
        parts["word/footer1.xml"] = f"<w:ftr {NAMESPACE}>{layout.replace('{}', paragraph)}</w:ftr>"
    return make_zip(tmp_path / "Lorem Footer.docx", parts)


def make_sectioned_docx(tmp_path: Path, part: str, kinds: tuple[str, ...]) -> Path:
    """Write a .docx whose section names one ``part`` ("header" or "footer") per ``kinds``.

    Each reference has its own relationship and a part of its own holding a Lorem paragraph.
    """
    office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    package = "http://schemas.openxmlformats.org/package/2006/relationships"
    references = "".join(
        f'<w:{part}Reference w:type="{kind}" r:id="rId{number}"/>'
        for number, kind in enumerate(kinds, start=1)
    )
    document = (
        f'<w:document {NAMESPACE} xmlns:r="{office}"><w:body>{para(run("Lorem"))}'
        f"<w:sectPr>{references}</w:sectPr></w:body></w:document>"
    )
    relationships = "".join(
        f'<Relationship Id="rId{number}" Type="{part}" Target="{part}{number}.xml"/>'
        for number in range(1, len(kinds) + 1)
    )
    parts = {
        "word/document.xml": document,
        "word/_rels/document.xml.rels": (
            f'<Relationships xmlns="{package}">{relationships}</Relationships>'
        ),
    }
    root = "hdr" if part == "header" else "ftr"
    for number in range(1, len(kinds) + 1):
        parts[f"word/{part}{number}.xml"] = f"<w:{root} {NAMESPACE}>{para(run('Lorem'))}</w:{root}>"
    return make_zip(tmp_path / f"Lorem {part}.docx", parts)


def in_content_control(inner: str) -> str:
    """Wrap ``inner`` in a ``w:sdt``, as Word's page number gallery wraps a footer paragraph."""
    return (
        "<w:sdt><w:sdtPr><w:docPartObj>"
        '<w:docPartGallery w:val="Page Numbers (Bottom of Page)"/><w:docPartUnique/>'
        f"</w:docPartObj></w:sdtPr><w:sdtContent>{inner}</w:sdtContent></w:sdt>"
    )


FOOTER_TEXT = (
    '<w:r><w:tab/></w:r><w:r><w:rPr><w:sz w:val="14"/></w:rPr><w:t>Lorem Ipsum</w:t></w:r>'
    "<w:r><w:tab/></w:r>"
)
FOOTER_CENTER = Run(text="Lorem Ipsum", size=7.0, font="Calibri")
OTHER_FOOTER_PARAGRAPH = (
    "<w:p><w:r><w:tab/></w:r><w:r><w:t>Dolor</w:t></w:r><w:r><w:tab/></w:r></w:p>"
)


class TestReadDocxFooter:
    """Tests for the footers read_docx finds in files Word wrote."""

    @pytest.mark.parametrize(
        "layout",
        [
            pytest.param("{}", id="paragraph directly in the footer"),
            pytest.param(in_content_control("{}"), id="paragraph inside a content control"),
        ],
    )
    def test_when_the_footer_paragraph_is_in_a_content_control_read_docx_should_still_read_it(
        self, tmp_path: Path, layout: str
    ) -> None:
        """When the footer paragraph sits in a content control, read_docx should read it as usual.

        Word's page number gallery wraps the footer paragraph in a ``w:sdt``. The control is
        not counted: the model packet footer has one, so counting it would report the model.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        field_run = '<w:r><w:rPr><w:sz w:val="24"/></w:rPr>%s</w:r>'
        page = (
            field_run % '<w:fldChar w:fldCharType="begin"/>'
            + field_run % "<w:instrText> PAGE </w:instrText>"
            + field_run % '<w:fldChar w:fldCharType="separate"/>'
            + field_run % "<w:t>1</w:t>"
            + field_run % '<w:fldChar w:fldCharType="end"/>'
        )
        path = make_footer_docx(tmp_path, FOOTER_TEXT + page, layout=layout)

        # Act
        document = read_docx(path)

        # Assert
        assert document.footer == Footer(center=(FOOTER_CENTER,), page_number_size=12.0)
        assert document.left_behind == {}

    @pytest.mark.parametrize(
        "layout",
        [
            pytest.param(
                in_content_control("{}" + OTHER_FOOTER_PARAGRAPH),
                id="first of two paragraphs in a content control",
            ),
            pytest.param(
                "{}" + in_content_control(OTHER_FOOTER_PARAGRAPH),
                id="direct paragraph before a content control",
            ),
            pytest.param(
                f"<w:tbl><w:tr><w:tc>{OTHER_FOOTER_PARAGRAPH}</w:tc></w:tr></w:tbl>{{}}",
                id="direct paragraph after a table",
            ),
        ],
    )
    def test_when_the_footer_has_several_paragraphs_read_docx_should_read_the_first_outside_a_table(
        self, tmp_path: Path, layout: str
    ) -> None:
        """When the footer has several paragraphs, read_docx should read the first, skipping tables.

        A content control is looked into, as in the body; a table is not, as before.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_footer_docx(tmp_path, FOOTER_TEXT, layout=layout)

        # Act
        document = read_docx(path)

        # Assert
        assert document.footer == Footer(center=(FOOTER_CENTER,), page_number_size=None)

    def test_when_the_page_number_is_a_simple_field_read_docx_should_read_its_size(
        self, tmp_path: Path
    ) -> None:
        """When the page number is a w:fldSimple PAGE field, read_docx should read its size.

        Word writes this form as well as the three-run form, and its result text must not be
        mistaken for footer text.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        field = (
            '<w:fldSimple w:instr=" PAGE \\* MERGEFORMAT ">'
            '<w:r><w:rPr><w:sz w:val="16"/></w:rPr><w:t>1</w:t></w:r></w:fldSimple>'
        )
        path = make_footer_docx(tmp_path, FOOTER_TEXT + field)

        # Act
        document = read_docx(path)

        # Assert
        assert document.footer == Footer(center=(FOOTER_CENTER,), page_number_size=8.0)
        assert document.left_behind == {}

    @pytest.mark.parametrize(
        "field",
        [
            pytest.param(
                '<w:fldSimple w:instr=" DATE "><w:r><w:t>Lorem</w:t></w:r></w:fldSimple>',
                id="simple date",
            ),
            pytest.param(
                '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
                "<w:r><w:instrText> NUMPAGES </w:instrText></w:r>"
                '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>3</w:t></w:r>'
                '<w:r><w:fldChar w:fldCharType="end"/></w:r>',
                id="complex number of pages",
            ),
            pytest.param(
                '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
                "<w:r><w:instrText> DATE </w:instrText></w:r>"
                '<w:r><w:fldChar w:fldCharType="end"/></w:r>',
                id="complex date",
            ),
        ],
    )
    def test_when_a_footer_field_is_not_the_page_number_read_docx_should_count_it_instead(
        self, tmp_path: Path, field: str
    ) -> None:
        """When a footer field is not PAGE, read_docx should count it and give no page number.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_footer_docx(tmp_path, FOOTER_TEXT + field)

        # Act
        document = read_docx(path)

        # Assert
        assert document.footer == Footer(center=(FOOTER_CENTER,), page_number_size=None)
        assert document.left_behind == {"fields": 1}

    @pytest.mark.parametrize("target", ["../word/footer1.xml", "./footer1.xml"])
    def test_when_the_footer_target_needs_tidying_read_docx_should_still_find_the_footer(
        self, tmp_path: Path, target: str
    ) -> None:
        """When the footer target has a ``./`` or ``../word/`` step, read_docx should find it.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_footer_docx(tmp_path, FOOTER_TEXT, target=target)

        # Act
        document = read_docx(path)

        # Assert
        assert document.footer == Footer(center=(FOOTER_CENTER,), page_number_size=None)
        assert document.left_behind == {}

    @pytest.mark.parametrize(
        ("target", "mode", "with_part"),
        [
            pytest.param("footer1.xml", "", False, id="part missing"),
            pytest.param("footer9.xml", "", True, id="target names another part"),
            pytest.param("../../footer1.xml", "", True, id="target outside the file"),
            pytest.param(
                "https://example.test/f.xml", ' TargetMode="External"', True, id="external"
            ),
            pytest.param(
                "footer1.xml", ' TargetMode="External"', True, id="external named like a part"
            ),
        ],
    )
    def test_when_the_footer_part_cannot_be_found_read_docx_should_read_the_chart_without_it(
        self, tmp_path: Path, target: str, mode: str, with_part: bool
    ) -> None:
        """When the footer relationship points nowhere, read_docx should read the chart, no footer.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_footer_docx(
            tmp_path, FOOTER_TEXT, target=target, mode=mode, with_part=with_part
        )

        # Act
        document = read_docx(path)

        # Assert
        assert document.footer is None
        assert document.left_behind == {"footers": 1}
        assert document.paragraphs[0].lines[0].runs[0].text == "Lorem"

    def test_when_a_section_names_a_page_header_read_docx_should_count_it(
        self, tmp_path: Path
    ) -> None:
        """When a section names a page header, read_docx should count it under ``headers``.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        package = "http://schemas.openxmlformats.org/package/2006/relationships"
        document = (
            f'<w:document {NAMESPACE} xmlns:r="{office}"><w:body>{para(run("Lorem"))}'
            '<w:sectPr><w:headerReference w:type="default" r:id="rId1"/></w:sectPr>'
            "</w:body></w:document>"
        )
        rels = (
            f'<Relationships xmlns="{package}"><Relationship Id="rId1" Type="header" '
            'Target="header1.xml"/></Relationships>'
        )
        header = f"<w:hdr {NAMESPACE}>{para(run('Lorem Header'))}</w:hdr>"
        path = make_zip(
            tmp_path / "Lorem Header.docx",
            {
                "word/document.xml": document,
                "word/_rels/document.xml.rels": rels,
                "word/header1.xml": header,
            },
        )

        # Act
        result = read_docx(path)

        # Assert
        assert result.left_behind == {"headers": 1}
        assert result.paragraphs[0].lines[0].runs[0].text == "Lorem"

    @pytest.mark.parametrize(
        ("kinds", "counted"),
        [
            pytest.param(("default",), 1, id="one default header"),
            pytest.param(("default", "first"), 2, id="a default and a first-page header"),
            pytest.param(("default", "first", "even"), 3, id="all three kinds"),
        ],
    )
    def test_when_a_section_names_several_headers_read_docx_should_count_each(
        self, tmp_path: Path, kinds: tuple[str, ...], counted: int
    ) -> None:
        """When a section names several page headers, read_docx should count every one.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_sectioned_docx(tmp_path, "header", kinds)

        # Act
        result = read_docx(path)

        # Assert
        assert result.left_behind == {"headers": counted}

    @pytest.mark.parametrize(
        ("kinds", "counted"),
        [
            pytest.param(("default",), {}, id="only the default footer"),
            pytest.param(("default", "first"), {"footers": 1}, id="a first-page footer too"),
            pytest.param(
                ("default", "first", "even"), {"footers": 2}, id="first-page and even footers"
            ),
            pytest.param(("default", "default"), {"footers": 1}, id="a second default footer"),
            pytest.param(("first",), {"footers": 1}, id="only a first-page footer"),
        ],
    )
    def test_when_a_section_names_footers_beyond_the_default_read_docx_should_count_them(
        self, tmp_path: Path, kinds: tuple[str, ...], counted: dict[str, int]
    ) -> None:
        """When a section names footers beyond the default one, read_docx counts the others.

        The model holds one footer, so a first-page or even-page footer is left as it is.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_sectioned_docx(tmp_path, "footer", kinds)

        # Act
        result = read_docx(path)

        # Assert
        assert result.left_behind == counted

    @pytest.mark.parametrize(
        ("content", "key"),
        [
            pytest.param("<w:r><w:drawing/></w:r>", "pictures", id="picture"),
            pytest.param(
                "<w:hyperlink><w:r><w:t>Lorem</w:t></w:r></w:hyperlink>", "links", id="link"
            ),
            pytest.param(
                '<w:r><w:rPr><w:u w:val="single"/></w:rPr><w:t>Lorem</w:t></w:r>',
                "underlined text",
                id="underline",
            ),
        ],
    )
    def test_when_a_footer_holds_something_the_model_cannot_carry_read_docx_should_count_it(
        self, tmp_path: Path, content: str, key: str
    ) -> None:
        """When a footer holds a picture, link or underline, read_docx should count it.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_footer_docx(tmp_path, FOOTER_TEXT + content)

        # Act
        document = read_docx(path)

        # Assert
        assert document.left_behind == {key: 1}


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

    def test_when_single_bytes_of_the_xml_parts_change_from_bytes_should_only_ever_raise_docx_error(
        self,
    ) -> None:
        """When the unpacked XML of a real file is damaged, from_bytes should read it or raise.

        The zip is rebuilt around each damaged part, so the damage reaches the XML layer and the
        walk over unexpected shapes, which a change to the compressed bytes never does. Three
        kinds of damage are tried 300 times in all (the seed is fixed): one byte replaced, a
        few bytes cut out, and one markup character inserted. Only ``Document | DocxError`` may
        come back.

        Function under test: :func:`songsheets.docx_io.from_bytes`
        """
        # Arrange
        chooser = random.Random(11)
        with zipfile.ZipFile(io.BytesIO(KEYED)) as archive:
            sources = {
                part: archive.read(part) for part in ("word/document.xml", "word/styles.xml")
            }
        changed_files = []
        for turn in range(300):
            part = chooser.choice(sorted(sources))
            xml = bytearray(sources[part])
            at = chooser.randrange(len(xml))
            if turn % 3 == 0:
                xml[at] = chooser.randrange(256)
            elif turn % 3 == 1:
                del xml[at : at + chooser.randrange(1, 12)]
            else:
                xml[at:at] = chooser.choice(b"<>\"'/&= ").to_bytes(1, "big")
            changed_files.append(rewrite_part(KEYED, part, bytes(xml)))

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

    @pytest.mark.parametrize(
        ("styles", "style_id", "count"),
        [
            pytest.param(
                "<w:style w:type='paragraph' w:styleId='A'><w:basedOn w:val='B'/></w:style>"
                "<w:style w:type='paragraph' w:styleId='B'><w:basedOn w:val='A'/>"
                "<w:rPr><w:sz w:val='40'/></w:rPr></w:style>",
                "A",
                1,
                id="two styles based on each other",
            ),
            pytest.param(
                "<w:style w:type='paragraph' w:styleId='A'><w:basedOn w:val='A'/>"
                "<w:rPr><w:sz w:val='40'/></w:rPr></w:style>",
                "A",
                1,
                id="a style based on itself",
            ),
            pytest.param(
                "<w:style w:type='paragraph' w:default='1' w:styleId='N'><w:basedOn w:val='A'/>"
                "</w:style>"
                "<w:style w:type='paragraph' w:styleId='A'><w:basedOn w:val='N'/>"
                "<w:rPr><w:sz w:val='40'/></w:rPr></w:style>",
                "A",
                2,  # the default style inherits the size, and the paragraph names a sized style
                id="a loop through the default style",
            ),
        ],
    )
    def test_when_styles_are_based_on_each_other_in_a_loop_from_bytes_should_read_and_count(
        self, styles: str, style_id: str, count: int
    ) -> None:
        """When a style chain loops back on itself, from_bytes should finish and count the style.

        A loop must not hang the read; the loop's sized style is still seen from every style in it.

        Function under test: :func:`songsheets.docx_io.from_bytes`
        """
        # Arrange
        body = para(run("Lorem"), f'<w:pStyle w:val="{style_id}"/>')
        data = chart_bytes(body, styles=styles)

        # Act
        document = read_within(data)

        # Assert
        assert document.left_behind == {"styles": count}

    def test_when_the_spacing_style_chain_loops_from_bytes_should_give_each_style_the_loop(
        self,
    ) -> None:
        """When styles based on each other in a loop set spacing, each gets the nearest setting.

        Style A sets 100 after and B sets line 300, so a paragraph in A gets both, and a paragraph
        in B gets B's line and (round the loop) A's after.

        Function under test: :func:`songsheets.docx_io.from_bytes`
        """
        # Arrange
        styles = (
            "<w:style w:type='paragraph' w:styleId='A'><w:basedOn w:val='B'/>"
            "<w:pPr><w:spacing w:after='100'/></w:pPr></w:style>"
            "<w:style w:type='paragraph' w:styleId='B'><w:basedOn w:val='A'/>"
            "<w:pPr><w:spacing w:line='300'/></w:pPr></w:style>"
        )
        body = para(run("Lorem"), '<w:pStyle w:val="A"/>') + para(
            run("Ipsum"), '<w:pStyle w:val="B"/>'
        )

        # Act
        first, second = read_within(chart_bytes(body, styles=styles)).paragraphs

        # Assert
        assert [(p.spacing_after, p.line_spacing) for p in (first, second)] == [
            (100, 300),
            (100, 300),
        ]

    def test_when_a_style_chain_is_20000_deep_from_bytes_should_read_it_in_linear_time(
        self,
    ) -> None:
        """When a style chain is 20,000 styles deep, from_bytes should read it quickly.

        The chain ends in a sized style and one that sets spacing, and 200 paragraphs name styles
        along it. Reading used to grow with the square of the chain (minutes). The budget is
        generous, for a slow runner, and far below that.

        Function under test: :func:`songsheets.docx_io.from_bytes`
        """
        # Arrange
        last = "<w:rPr><w:sz w:val='40'/></w:rPr><w:pPr><w:spacing w:after='77'/></w:pPr>"
        body = "".join(
            para(run("Lorem"), f'<w:pStyle w:val="S{index * 100}"/>') for index in range(200)
        )
        data = chart_bytes(body, styles=style_chain(20_000, last))
        started = time.perf_counter()

        # Act
        document = from_bytes(data)

        # Assert
        assert time.perf_counter() - started < 5.0
        assert document.left_behind == {"styles": 200}
        assert {p.spacing_after for p in document.paragraphs} == {77}

    @pytest.mark.parametrize(
        ("body", "styles", "section"),
        [
            pytest.param(
                para(run("Lorem", f'<w:sz w:val="{"9" * 400}"/>')), None, "", id="huge run size"
            ),
            pytest.param(
                para(run("Lorem"), f'<w:rPr><w:sz w:val="{"9" * 400}"/></w:rPr>'),
                None,
                "",
                id="huge paragraph mark size",
            ),
            pytest.param(
                para(run("Lorem")),
                f'<w:docDefaults><w:rPrDefault><w:rPr><w:sz w:val="{"9" * 400}"/></w:rPr>'
                "</w:rPrDefault></w:docDefaults>",
                "",
                id="huge default size",
            ),
            pytest.param(
                para(run("Lorem", '<w:sz w:val="-24"/>')), None, "", id="negative run size"
            ),
            pytest.param(
                para(run("Lorem", '<w:sz w:val="3277"/>')), None, "", id="size past the maximum"
            ),
        ],
    )
    def test_when_a_size_is_out_of_range_from_bytes_should_read_the_default_and_count_it(
        self, body: str, styles: str | None, section: str
    ) -> None:
        """When a ``w:sz`` is negative or past the maximum, from_bytes should count it as not given.

        The text keeps the default size, ``sizes out of range`` counts the value, and the
        document can be written back.

        Function under test: :func:`songsheets.docx_io.from_bytes`
        """
        # Arrange
        data = chart_bytes(body, styles=styles, section=section)

        # Act
        document = from_bytes(data)

        # Assert
        assert document.left_behind == {"sizes out of range": 1}
        assert {run.size for p in document.paragraphs for ln in p.lines for run in ln.runs} == {
            document.default_size
        }
        assert from_bytes(to_bytes(document)) == document

    def test_when_a_size_is_the_largest_word_allows_from_bytes_should_read_it_uncounted(
        self,
    ) -> None:
        """When a ``w:sz`` is 3276 (1638 pt), from_bytes should read it and count nothing.

        Function under test: :func:`songsheets.docx_io.from_bytes`
        """
        # Arrange
        data = chart_bytes(para(run("Lorem", '<w:sz w:val="3276"/>')))

        # Act
        document = from_bytes(data)

        # Assert
        assert document.paragraphs[0].lines[0].runs[0].size == 1638.0
        assert document.left_behind == {}

    @pytest.mark.parametrize(
        ("section", "expected"),
        [
            pytest.param('<w:cols w:num="0"/>', {"columns": 1}, id="no columns"),
            pytest.param('<w:cols w:num="101"/>', {"columns": 1}, id="too many columns"),
            pytest.param('<w:cols w:num="2" w:space="-5"/>', {"column_gap": 720}, id="gap"),
            pytest.param(
                '<w:pgSz w:w="-100" w:h="0"/>',
                {"page_width": 12240, "page_height": 15840},
                id="page",
            ),
            pytest.param(
                '<w:pgMar w:top="-1" w:header="-1"/>',
                {"margin_top": 1440, "header_distance": 720},
                id="margins",
            ),
            pytest.param(
                '<w:pgSz w:w="99999999999999999999"/>', {"page_width": 12240}, id="huge page"
            ),
        ],
    )
    def test_when_a_page_value_is_out_of_range_from_bytes_should_use_the_default_and_count_it(
        self, section: str, expected: dict[str, int]
    ) -> None:
        """When a page or column value is not positive or too large, from_bytes should default it.

        Each value out of range is counted under ``page setup out of range``, and the document
        can be written back.

        Function under test: :func:`songsheets.docx_io.from_bytes`
        """
        # Arrange
        data = chart_bytes(para(run("Lorem")), section=f"<w:sectPr>{section}</w:sectPr>")

        # Act
        document = from_bytes(data)

        # Assert
        assert document.left_behind == {"page setup out of range": len(expected)}
        for name, value in expected.items():
            assert getattr(document.page, name) == value
        to_bytes(document)

    @pytest.mark.parametrize("part", ["word/document.xml", "word/styles.xml"])
    @pytest.mark.parametrize(
        "doctype",
        [
            pytest.param(
                "<!DOCTYPE w:document ["
                + "".join(
                    f'<!ENTITY e{n} "{f"&e{n - 1};" * 10 if n else "lorem"}">' for n in range(9)
                )
                + "]>",
                id="billion laughs",
            ),
            pytest.param(
                '<!DOCTYPE w:document [<!ENTITY big "' + "lorem" * 2000 + '">]>',
                id="quadratic blowup",
            ),
            pytest.param(
                '<!DOCTYPE w:document [<!ENTITY ext SYSTEM "file:///lorem/ipsum.txt">]>',
                id="external entity",
            ),
            pytest.param("<!DOCTYPE w:document>", id="doctype alone"),
        ],
    )
    def test_when_a_part_declares_a_doctype_from_bytes_should_refuse_it_before_parsing(
        self, doctype: str, part: str
    ) -> None:
        """When a part holds a DOCTYPE or entity declaration, from_bytes should raise DocxError.

        Word never writes one, and refusing it does not depend on the installed XML library's
        own limits.

        Function under test: :func:`songsheets.docx_io.from_bytes`
        """
        # Arrange
        parts = {
            "word/document.xml": f"<w:document {NAMESPACE}><w:body/></w:document>",
            "word/styles.xml": f"<w:styles {NAMESPACE}/>",
        }
        parts[part] = doctype + parts[part].replace("w:document>", "w:document>&e8;&big;&ext;", 1)
        expected = f"Lorem Bomb.docx: {part} holds a DOCTYPE or entity declaration"

        # Act
        with pytest.raises(DocxError) as caught:
            from_bytes(zip_bytes(parts), "Lorem Bomb.docx")

        # Assert
        assert str(caught.value).startswith(expected)

    @pytest.mark.parametrize("tag", ["hyperlink", "sdt"])
    def test_when_the_xml_is_nested_very_deeply_from_bytes_should_raise_docx_error(
        self, tag: str
    ) -> None:
        """When elements are nested thousands deep, from_bytes should raise DocxError.

        The reader recurses through links and content controls, so this runs it out of stack.

        Function under test: :func:`songsheets.docx_io.from_bytes`
        """
        # Arrange
        depth = 5000
        nested = f"{f'<w:{tag}>' * depth}{run('Lorem')}{f'</w:{tag}>' * depth}"
        document = f"<w:document {NAMESPACE}><w:body><w:p>{nested}</w:p></w:body></w:document>"
        data = zip_bytes({"word/document.xml": document})

        # Act
        outcome = read_or_error(data)

        # Assert
        assert isinstance(outcome, DocxError)

    def test_when_the_footer_is_named_by_an_absolute_target_from_bytes_should_find_it(self) -> None:
        """When the footer relationship has an absolute target, from_bytes should find the footer.

        Function under test: :func:`songsheets.docx_io.from_bytes`
        """
        # Arrange
        footer = Footer(center=(Run(text="Lorem", size=6.0),), page_number_size=12.0)
        data = to_bytes(make_document(single(make_line("Lorem")), footer=footer))
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            rels = archive.read("word/_rels/document.xml.rels").decode("utf-8")
        data = rewrite_part(
            data,
            "word/_rels/document.xml.rels",
            rels.replace('"footer1.xml"', '"/word/footer1.xml"'),
        )

        # Act
        result = from_bytes(data)

        # Assert
        assert result.footer == footer

    def test_when_the_footer_part_is_empty_from_bytes_should_give_no_footer(self) -> None:
        """When the footer part holds no paragraph, from_bytes should give no footer.

        Function under test: :func:`songsheets.docx_io.from_bytes`
        """
        # Arrange
        footer = Footer(center=(Run(text="Lorem", size=6.0),), page_number_size=12.0)
        data = to_bytes(make_document(single(make_line("Lorem")), footer=footer))
        data = rewrite_part(data, "word/footer1.xml", f"<w:ftr {NAMESPACE}/>")

        # Act
        result = from_bytes(data)

        # Assert
        assert result.footer is None


class TestToBytes:
    """Tests for writing a document as .docx bytes."""

    @pytest.mark.parametrize("sample", ["numbers", "keyed", "lyrics", "congregation"])
    def test_when_a_lorem_sample_is_written_and_read_again_to_bytes_should_keep_it_equal(
        self, sample: str
    ) -> None:
        """When a Lorem sample is written and read again, to_bytes should keep it equal.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        original = read_docx(FIXTURES / f"lorem-sample-{sample}.docx")

        # Act
        again = from_bytes(to_bytes(original))

        # Assert
        assert again == original

    def test_when_the_bytes_are_saved_to_a_file_to_bytes_should_give_a_file_read_docx_reads(
        self, tmp_path: Path
    ) -> None:
        """When the bytes are saved to a file, to_bytes should give a file read_docx reads.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        original = read_docx(FIXTURES / "lorem-sample-numbers.docx")
        path = tmp_path / "Lorem Round Trip.docx"

        # Act
        path.write_bytes(to_bytes(original))
        result = read_docx(path)

        # Assert
        assert result == original

    def test_when_a_run_is_bold_italic_superscript_symbol_to_bytes_should_keep_all(self) -> None:
        """When a run is bold, italic, superscript and Segoe UI Symbol, to_bytes should keep all.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        flat = Run(
            text=FLAT,
            size=11.5,
            bold=True,
            italic=True,
            superscript=True,
            font="Segoe UI Symbol",
        )
        line = Line(runs=(Run(text="G", size=12.0), flat), break_size=7.5, break_bold=True)
        document = make_document(single(line))

        # Act
        again = from_bytes(to_bytes(document))

        # Assert
        assert again == document

    def test_when_text_holds_xml_characters_and_edge_spaces_to_bytes_should_keep_them(self) -> None:
        """When text holds XML characters and edge spaces, to_bytes should keep them exactly.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        pieces = [
            '  G   & <C> "q" \'s  ',
            "      ",
            FLAT + chr(0x2019) + chr(0x00A9) + " x ",
            "]]>",
        ]
        line = Line(runs=tuple(Run(text=t, size=12.0) for t in pieces), break_size=12.0)
        document = make_document(single(line))

        # Act
        again = from_bytes(to_bytes(document))

        # Assert
        assert again == document

    def test_when_a_font_name_holds_a_quote_to_bytes_should_keep_it(self) -> None:
        """When a font name holds a quote, to_bytes should write it so it reads back unchanged.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        quoted = Run(text="G", size=12.0, font='Lorem "Ipsum" & Co')
        document = make_document(single(Line(runs=(quoted,), break_size=12.0)))

        # Act
        again = from_bytes(to_bytes(document))

        # Assert
        assert again == document

    def test_when_a_paragraph_starts_with_a_column_break_to_bytes_should_keep_the_break(
        self,
    ) -> None:
        """When paragraphs start with column breaks, to_bytes should keep the breaks.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        first = single(make_line("Lorem"), make_line())
        second = replace(first, column_break_before=True)
        document = make_document(first, second, second)

        # Act
        again = from_bytes(to_bytes(document))

        # Assert
        assert [p.column_break_before for p in again.paragraphs] == [False, True, True]
        assert again == document

    @pytest.mark.parametrize(
        ("spacing_after", "line_spacing", "expected"),
        [
            (0, 240, (0, 240)),
            (160, 259, (160, 259)),
            (120, None, (120, 240)),
            (None, 276, (0, 276)),
        ],
    )
    def test_when_a_paragraph_sets_spacing_to_bytes_should_keep_it(
        self, spacing_after: int | None, line_spacing: int | None, expected: tuple[int, int]
    ) -> None:
        """When a paragraph sets its spacing, to_bytes should keep it (None means 0 and 240).

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        paragraph = Paragraph(
            lines=(make_line("Lorem"),), spacing_after=spacing_after, line_spacing=line_spacing
        )

        # Act
        again = from_bytes(to_bytes(make_document(paragraph)))

        # Assert
        assert (again.paragraphs[0].spacing_after, again.paragraphs[0].line_spacing) == expected

    @pytest.mark.parametrize(
        "footer",
        [
            Footer(center=(Run(text="CCLI License # 00000", size=6.0),), page_number_size=12.0),
            Footer(
                center=(
                    Run(text="CCLI License # 00000", size=6.0),
                    Run(text=" & Co", size=6.0, bold=True),
                ),
                page_number_size=None,
            ),
            Footer(center=(), page_number_size=12.0),
        ],
    )
    def test_when_the_document_has_a_packet_footer_to_bytes_should_keep_page_and_footer(
        self, footer: Footer
    ) -> None:
        """When the document has a packet footer and page setup, to_bytes should keep both.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        page = PageSetup(margin_top=432, margin_bottom=720, margin_left=288, margin_right=288)
        document = Document(
            paragraphs=(single(make_line("Lorem")),), page=page, footer=footer, default_size=12.0
        )

        # Act
        again = from_bytes(to_bytes(document))

        # Assert
        assert again.page == page
        assert again.footer == footer
        assert again == document

    def test_when_the_document_has_no_footer_to_bytes_should_write_no_footer_part(self) -> None:
        """When the document has no footer, to_bytes should write no footer part.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        document = make_document(single(make_line("Lorem")))

        # Act
        data = to_bytes(document)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()

        # Assert
        assert "word/footer1.xml" not in names
        assert from_bytes(data).footer is None

    def test_when_the_default_size_is_12_to_bytes_should_write_it_to_styles(self) -> None:
        """When the default size is 12, to_bytes should write it so the file reads back as 12.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        document = Document(
            paragraphs=(single(make_line("Lorem")),), page=PageSetup(), default_size=12.0
        )

        # Act
        again = from_bytes(to_bytes(document))

        # Assert
        assert again.default_size == 12.0

    def test_when_the_same_document_is_written_twice_to_bytes_should_give_the_same_bytes(
        self,
    ) -> None:
        """When the same document is written twice, to_bytes should give the same bytes.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        document = read_docx(FIXTURES / "lorem-sample-keyed.docx")

        # Act
        first, second = to_bytes(document), to_bytes(document)

        # Assert
        assert first == second

    def test_when_the_document_has_left_behind_counts_to_bytes_should_not_write_them(self) -> None:
        """When the document has left-behind counts, to_bytes should not write them.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        document = Document(
            paragraphs=(single(make_line("Lorem")),),
            page=PageSetup(),
            left_behind={"pictures": 2, "tabs": 1},
        )

        # Act
        again = from_bytes(to_bytes(document))

        # Assert
        assert again.left_behind == {}
        assert again == document

    @pytest.mark.parametrize(
        "text",
        [
            "Lorem\nIpsum",
            "Lorem\tIpsum",
            "Lorem\fIpsum",
            chr(0),
            chr(0xD800),
            chr(0xFFFE),
            chr(0xFFFF),
        ],
    )
    def test_when_run_text_holds_a_character_xml_cannot_hold_to_bytes_should_raise(
        self, text: str
    ) -> None:
        """When run text holds a character XML cannot hold, to_bytes should raise a DocxError.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        document = make_document(single(Line(runs=(Run(text=text, size=12.0),), break_size=12.0)))

        # Act
        with pytest.raises(DocxError) as caught:
            to_bytes(document)

        # Assert
        assert "run text" in str(caught.value)
        assert "cannot hold" in str(caught.value)

    @pytest.mark.parametrize("font", ["Lorem\nIpsum", chr(0xD800), chr(0xFFFF)])
    def test_when_a_font_name_holds_a_character_xml_cannot_hold_to_bytes_should_raise(
        self, font: str
    ) -> None:
        """When a font name holds a character XML cannot hold, to_bytes should raise a DocxError.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        styled = Run(text="Lorem", size=12.0, font=font)
        document = make_document(single(Line(runs=(styled,), break_size=12.0)))

        # Act
        with pytest.raises(DocxError) as caught:
            to_bytes(document)

        # Assert
        assert "font name" in str(caught.value)
        assert "cannot hold" in str(caught.value)

    def test_when_a_font_name_is_empty_to_bytes_should_raise(self) -> None:
        """When a font name is empty, to_bytes should raise a DocxError naming the font.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        styled = Run(text="Lorem", size=12.0, font="")
        document = make_document(single(Line(runs=(styled,), break_size=12.0)))

        # Act
        with pytest.raises(DocxError) as caught:
            to_bytes(document)

        # Assert
        assert "font name is empty" in str(caught.value)

    @pytest.mark.parametrize("size", [10.3, 0.0, -1.0, 0.2, float("nan"), float("inf")])
    def test_when_a_size_is_not_a_whole_half_point_to_bytes_should_raise(self, size: float) -> None:
        """When a size is not a positive whole number of half-points, to_bytes should raise.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        line = Line(runs=(Run(text="Lorem", size=size),), break_size=12.0)
        document = make_document(single(line))

        # Act
        with pytest.raises(DocxError) as caught:
            to_bytes(document)

        # Assert
        assert "half-points" in str(caught.value)

    @pytest.mark.parametrize(
        "document",
        [
            pytest.param(make_document(single(Line(runs=(), break_size=10.3))), id="break size"),
            pytest.param(
                make_document(
                    single(make_line("Lorem")),
                    footer=Footer(center=(), page_number_size=10.3),
                ),
                id="page number size",
            ),
            pytest.param(
                Document(
                    paragraphs=(single(make_line("Lorem")),), page=PageSetup(), default_size=10.3
                ),
                id="default size",
            ),
        ],
    )
    def test_when_another_size_is_not_a_whole_half_point_to_bytes_should_raise(
        self, document: Document
    ) -> None:
        """When a break, page number or default size is not a whole half-point, to_bytes raises.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        # (the document is the parametrized value)

        # Act
        with pytest.raises(DocxError) as caught:
            to_bytes(document)

        # Assert
        assert "half-points" in str(caught.value)

    def test_when_a_paragraph_sets_no_spacing_to_bytes_should_write_no_gap_and_single_lines(
        self,
    ) -> None:
        """When a paragraph sets no spacing, to_bytes should write 0 pt after and single spacing.

        Only a paragraph built in code can hold `None`; a read always gives numbers.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        paragraph = Paragraph(lines=(make_line("Lorem"),), spacing_after=None, line_spacing=None)

        # Act
        data = to_bytes(make_document(paragraph))
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            styles = archive.read("word/styles.xml").decode("utf-8")
            body = archive.read("word/document.xml").decode("utf-8")

        # Assert
        assert '<w:spacing w:after="0" w:line="240" w:lineRule="auto"/>' in styles
        assert "<w:spacing" not in body

    def test_when_a_paragraph_has_no_lines_to_bytes_should_raise(self) -> None:
        """When a paragraph has no lines, to_bytes should raise a DocxError.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        document = make_document(Paragraph(lines=()))

        # Act
        with pytest.raises(DocxError) as caught:
            to_bytes(document)

        # Assert
        assert "at least one line" in str(caught.value)

    @given(
        text=st.text(
            alphabet=st.characters(
                min_codepoint=0x20,
                exclude_categories=["Cs"],
                exclude_characters=chr(0xFFFE) + chr(0xFFFF),
            ),
            min_size=1,
        )
    )
    def test_when_run_text_is_any_text_to_bytes_should_read_back_the_same_text(
        self, text: str
    ) -> None:
        """When run text holds only characters XML can hold, to_bytes should keep it.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        # (the text is the @given parameter, drawn by the strategy)
        line = Line(runs=(Run(text=text, size=12.0),), break_size=12.0)
        document = make_document(single(line))

        # Act
        again = from_bytes(to_bytes(document))

        # Assert
        assert again == document

    def test_when_the_document_is_written_to_bytes_should_fix_every_date_and_compression(
        self,
    ) -> None:
        """When a document is written, to_bytes should give every part the fixed date, deflated.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        footer = Footer(center=(Run(text="Lorem", size=6.0),), page_number_size=12.0)
        document = make_document(single(make_line("Lorem")), footer=footer)

        # Act
        with zipfile.ZipFile(io.BytesIO(to_bytes(document))) as archive:
            infos = archive.infolist()

        # Assert
        assert len(infos) == 7
        assert {info.date_time for info in infos} == {(1980, 1, 1, 0, 0, 0)}
        assert {info.compress_type for info in infos} == {zipfile.ZIP_DEFLATED}

    def test_when_a_document_is_written_to_bytes_should_give_the_same_container_everywhere(
        self,
    ) -> None:
        """When a document is written, to_bytes should record the same zip origin on every OS.

        ``zipfile`` would otherwise record the host system and file mode of the machine that
        wrote the file, so Windows and Linux would give different bytes.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        footer = Footer(center=(Run(text="Lorem", size=6.0),), page_number_size=12.0)
        document = make_document(single(make_line("Lorem")), footer=footer)

        # Act
        with zipfile.ZipFile(io.BytesIO(to_bytes(document))) as archive:
            infos = archive.infolist()

        # Assert
        assert {info.create_system for info in infos} == {3}
        assert {info.external_attr for info in infos} == {0o100644 << 16}

    @pytest.mark.parametrize("with_footer", [False, True], ids=["no footer", "footer"])
    def test_when_a_document_is_written_to_bytes_should_give_a_valid_word_package(
        self, with_footer: bool
    ) -> None:
        """When a document is written, to_bytes should give a package Word's rules accept.

        This reads the parts this module's own reader never opens: every part is XML, the
        content types and relationship types are the exact strings Word expects, every target
        exists in the zip, and the footer reference in the section matches a relationship.
        The expected strings are written out here, not taken from the module.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        word = "application/vnd.openxmlformats-officedocument.wordprocessingml"
        rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        footer = Footer(center=(Run(text="Lorem", size=6.0),), page_number_size=12.0)
        document = make_document(single(make_line("Lorem")), footer=footer if with_footer else None)
        expected_overrides = {
            "/word/document.xml": f"{word}.document.main+xml",
            "/word/styles.xml": f"{word}.styles+xml",
            "/word/settings.xml": f"{word}.settings+xml",
        }
        expected_rels = {
            "rId1": (f"{rel}/styles", "styles.xml"),
            "rId2": (f"{rel}/settings", "settings.xml"),
        }
        if with_footer:
            expected_overrides["/word/footer1.xml"] = f"{word}.footer+xml"
            expected_rels["rId3"] = (f"{rel}/footer", "footer1.xml")
        ns = {
            "ct": "http://schemas.openxmlformats.org/package/2006/content-types",
            "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
            "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
        }

        # Act
        with zipfile.ZipFile(io.BytesIO(to_bytes(document))) as archive:
            names = set(archive.namelist())
            roots = {name: ET.fromstring(archive.read(name)) for name in names}

        # Assert
        content_types = roots["[Content_Types].xml"]
        defaults = {
            e.get("Extension"): e.get("ContentType")
            for e in content_types.findall("ct:Default", ns)
        }
        overrides = {
            e.get("PartName"): e.get("ContentType")
            for e in content_types.findall("ct:Override", ns)
        }
        assert defaults == {
            "rels": "application/vnd.openxmlformats-package.relationships+xml",
            "xml": "application/xml",
        }
        assert overrides == expected_overrides
        assert {str(part).lstrip("/") for part in overrides} <= names
        root_rels = [
            (e.get("Id"), e.get("Type"), e.get("Target"))
            for e in roots["_rels/.rels"].findall("pr:Relationship", ns)
        ]
        assert root_rels == [("rId1", f"{rel}/officeDocument", "word/document.xml")]
        rels = {
            e.get("Id"): (e.get("Type"), e.get("Target"))
            for e in roots["word/_rels/document.xml.rels"].findall("pr:Relationship", ns)
        }
        assert rels == expected_rels
        assert {f"word/{target}" for _, target in rels.values()} <= names
        references = roots["word/document.xml"].findall(".//w:sectPr/w:footerReference", ns)
        reference_ids = [r.get(f"{{{rel}}}id") for r in references]
        assert reference_ids == (["rId3"] if with_footer else [])
        assert names == {f"word/{target}" for _, target in rels.values()} | {
            "[Content_Types].xml",
            "_rels/.rels",
            "word/document.xml",
            "word/_rels/document.xml.rels",
        }

    def test_when_a_footer_has_no_text_and_no_page_number_to_bytes_should_read_back_as_none(
        self,
    ) -> None:
        """When a footer has no text and no page number, it reads back as no footer at all.

        Such a footer has nothing to carry, so ``from_bytes`` gives ``None`` for it: the
        document does not round-trip equal, by design.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        footer = Footer(center=(), page_number_size=None)
        document = make_document(single(make_line("Lorem")), footer=footer)

        # Act
        again = from_bytes(to_bytes(document))

        # Assert
        assert again.footer is None
        assert again != document

    @given(
        font=st.text(
            alphabet=st.characters(
                min_codepoint=0x20,
                exclude_categories=["Cs"],
                exclude_characters=chr(0xFFFE) + chr(0xFFFF),
            ),
            min_size=1,
        )
    )
    def test_when_a_font_name_is_any_text_to_bytes_should_read_back_the_same_name(
        self, font: str
    ) -> None:
        """When a font name holds only characters XML can hold, to_bytes should keep it.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        # (the font is the @given parameter, drawn by the strategy)
        styled = Run(text="Lorem", size=12.0, font=font)
        document = make_document(single(Line(runs=(styled,), break_size=12.0)))

        # Act
        again = from_bytes(to_bytes(document))

        # Assert
        assert again == document

    @given(half_points=st.integers(min_value=1, max_value=3000))
    def test_when_a_size_is_any_whole_half_point_to_bytes_should_read_back_the_same_size(
        self, half_points: int
    ) -> None:
        """When a size is a positive whole number of half-points, to_bytes should keep it.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        # (the size is the @given parameter, drawn by the strategy)
        size = half_points / 2
        document = make_document(
            single(Line(runs=(Run(text="Lorem", size=size),), break_size=size))
        )

        # Act
        again = from_bytes(to_bytes(document))

        # Assert
        assert again == document

    @given(half_points=st.integers(min_value=1, max_value=3000))
    def test_when_a_size_is_between_half_points_to_bytes_should_raise(
        self, half_points: int
    ) -> None:
        """When a size falls between two half-points, to_bytes should raise a DocxError.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        # (the size is built from the @given parameter, drawn by the strategy)
        size = half_points / 2 + 0.25
        document = make_document(
            single(Line(runs=(Run(text="Lorem", size=size),), break_size=12.0))
        )

        # Act
        with pytest.raises(DocxError) as caught:
            to_bytes(document)

        # Assert
        assert "half-points" in str(caught.value)

    def test_when_a_run_has_no_text_to_bytes_should_write_nothing_for_it(self) -> None:
        """When a run has no text, to_bytes should write nothing for it.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        runs = (Run(text="", size=12.0), Run(text="Lorem", size=12.0))
        document = make_document(single(Line(runs=runs, break_size=12.0)))

        # Act
        result = from_bytes(to_bytes(document)).paragraphs[0].lines[0].runs

        # Assert
        assert result == (Run(text="Lorem", size=12.0),)

    def test_when_a_paragraph_has_100000_lines_to_bytes_should_write_it_in_linear_time(
        self,
    ) -> None:
        """When one paragraph holds 100,000 lines, to_bytes should write it quickly.

        Building the paragraph by growing one string took half a minute; the budget is generous,
        for a slow runner, and far below that.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        document = make_document(single(*[make_line() for _ in range(100_000)]))
        started = time.perf_counter()

        # Act
        data = to_bytes(document)

        # Assert
        assert time.perf_counter() - started < 10.0
        assert data[:2] == b"PK"


class TestSplitParagraph:
    """Tests for dividing a paragraph at a line."""

    def test_when_a_paragraph_is_divided_split_paragraph_should_start_the_second_with_a_break(
        self,
    ) -> None:
        """When a paragraph is divided, split_paragraph should start the second with a break.

        Function under test: :func:`songsheets.docx_io.split_paragraph`
        """
        # Arrange
        lines = (make_line("Lorem"), make_line("Ipsum"), make_line("Dolor"), make_line())
        paragraph = Paragraph(lines=lines, spacing_after=0, line_spacing=240)

        # Act
        first, second = split_paragraph(paragraph, 2)

        # Assert
        assert first == Paragraph(
            lines=lines[:2], column_break_before=False, spacing_after=0, line_spacing=240
        )
        assert second == Paragraph(
            lines=lines[2:], column_break_before=True, spacing_after=0, line_spacing=240
        )

    def test_when_the_paragraph_already_starts_a_column_split_paragraph_should_keep_that(
        self,
    ) -> None:
        """When the paragraph already starts a column, split_paragraph should keep its break.

        Function under test: :func:`songsheets.docx_io.split_paragraph`
        """
        # Arrange
        paragraph = Paragraph(
            lines=(make_line("Lorem"), make_line("Ipsum")), column_break_before=True
        )

        # Act
        first, second = split_paragraph(paragraph, 1)

        # Assert
        assert (first.column_break_before, second.column_break_before) == (True, True)

    def test_when_the_division_is_before_the_last_line_split_paragraph_should_divide_it(
        self,
    ) -> None:
        """When the division is before the last line, split_paragraph should divide it there.

        Function under test: :func:`songsheets.docx_io.split_paragraph`
        """
        # Arrange
        paragraph = single(make_line("Lorem"), make_line("Ipsum"), make_line())

        # Act
        first, second = split_paragraph(paragraph, 2)

        # Assert
        assert (len(first.lines), len(second.lines)) == (2, 1)

    @pytest.mark.parametrize("line_index", [-1, 0, 3, 9])
    def test_when_the_line_is_outside_the_paragraph_split_paragraph_should_raise(
        self, line_index: int
    ) -> None:
        """When the line is the first, past the last or outside, split_paragraph should raise.

        Function under test: :func:`songsheets.docx_io.split_paragraph`
        """
        # Arrange
        paragraph = single(make_line("Lorem"), make_line("Ipsum"), make_line())

        # Act
        with pytest.raises(ValueError, match="cannot divide") as caught:
            split_paragraph(paragraph, line_index)

        # Assert
        assert f"3 lines before line {line_index}" in str(caught.value)

    def test_when_the_parts_are_written_and_read_split_paragraph_should_give_a_leading_break(
        self,
    ) -> None:
        """When the divided parts are written and read, the second should start with a break.

        Function under test: :func:`songsheets.docx_io.split_paragraph`
        """
        # Arrange
        paragraph = single(make_line("Lorem"), make_line("Ipsum"), make_line())
        first, second = split_paragraph(paragraph, 1)

        # Act
        again = from_bytes(to_bytes(make_document(first, second)))

        # Assert
        assert [p.column_break_before for p in again.paragraphs] == [False, True]
        assert again.paragraphs == (first, second)


class TestNormalizeBlankLines:
    """Tests for removing padding blank lines."""

    @pytest.mark.parametrize(
        ("pattern", "expected"),
        [
            ("--x-", "x-"),
            ("-x", "x"),
            ("x---", "x-"),
            ("x--", "x-"),
            ("x---x-", "x-x-"),
            ("x-----x-", "x-x-"),
            ("x--x-", "x--x-"),
            ("x-x-", "x-x-"),
            ("x-x", "x-x"),
            ("---", "-"),
            ("-", "-"),
            ("x", "x"),
        ],
    )
    def test_when_a_paragraph_has_padding_normalize_blank_lines_should_remove_it(
        self, pattern: str, expected: str
    ) -> None:
        """When a paragraph has padding blank lines, normalize_blank_lines should remove it.

        In a pattern, ``x`` is a text line and ``-`` a blank line; the last character is the
        paragraph mark's line.

        Function under test: :func:`songsheets.docx_io.normalize_blank_lines`
        """
        # Arrange
        paragraph = single(*(make_line("Lorem" if mark == "x" else "") for mark in pattern))

        # Act
        result = normalize_blank_lines(paragraph)

        # Assert
        assert "".join("x" if line.runs else "-" for line in result.lines) == expected

    def test_when_a_run_of_blank_lines_is_cut_normalize_blank_lines_should_keep_the_first(
        self,
    ) -> None:
        """When a run of three blank lines is cut, normalize_blank_lines should keep the first.

        Function under test: :func:`songsheets.docx_io.normalize_blank_lines`
        """
        # Arrange
        paragraph = single(
            make_line("Lorem"),
            make_line(break_size=7.0),
            make_line(break_size=6.0),
            make_line(break_size=5.0),
            make_line("Ipsum"),
        )

        # Act
        result = normalize_blank_lines(paragraph)

        # Assert
        assert [line.break_size for line in result.lines] == [12.0, 7.0, 12.0]

    def test_when_a_line_holds_only_spaces_normalize_blank_lines_should_treat_it_as_blank(
        self,
    ) -> None:
        """When a line holds only spaces, normalize_blank_lines should treat it as blank.

        Function under test: :func:`songsheets.docx_io.normalize_blank_lines`
        """
        # Arrange
        paragraph = single(
            make_line("   "), make_line("Lorem"), make_line("  "), make_line("Ipsum"), make_line()
        )

        # Act
        result = normalize_blank_lines(paragraph)

        # Assert
        assert [line.runs[0].text if line.runs else "" for line in result.lines] == [
            "Lorem",
            "  ",
            "Ipsum",
            "",
        ]

    def test_when_a_paragraph_is_cleaned_normalize_blank_lines_should_keep_its_settings(
        self,
    ) -> None:
        """When a paragraph is cleaned, normalize_blank_lines should keep its break and spacing.

        Function under test: :func:`songsheets.docx_io.normalize_blank_lines`
        """
        # Arrange
        paragraph = Paragraph(
            lines=(make_line(), make_line("Lorem"), make_line()),
            column_break_before=True,
            spacing_after=0,
            line_spacing=240,
        )

        # Act
        result = normalize_blank_lines(paragraph)

        # Assert
        assert (result.column_break_before, result.spacing_after, result.line_spacing) == (
            True,
            0,
            240,
        )

    def test_when_a_paragraph_has_no_lines_normalize_blank_lines_should_give_it_back_unchanged(
        self,
    ) -> None:
        """When a paragraph has no lines, normalize_blank_lines should give it back unchanged.

        Function under test: :func:`songsheets.docx_io.normalize_blank_lines`
        """
        # Arrange
        paragraph = Paragraph(lines=())

        # Act
        result = normalize_blank_lines(paragraph)

        # Assert
        assert result == paragraph
