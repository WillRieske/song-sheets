"""Fitness functions: every `.cho` and `.docx` fixture holds only Lorem Ipsum words (spec 12.4)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from check_no_song_words import UncheckableFileError
from tests.docx_helpers import word_part, write_docx
from tests.fitness.lorem_check import (
    FIXTURES,
    LOREM_WORDS_FILE,
    UNCHECKED_KINDS,
    fixture_files,
    foreign_words,
    load_lorem_words,
)

COPYRIGHT_SIGN = chr(0xA9)
MATH_NAMESPACE = "http://schemas.openxmlformats.org/officeDocument/2006/math"
# The SHA-256 of tests/fixtures/lorem_words.txt as reviewed (LF line endings). A word added
# to the list changes it, so every addition is a reviewed change of this line too.
LOREM_WORDS_SHA256 = "418eb5d08c542a83694db6839a517ef0ba2241b08f30188b23e45e23661c1be1"


class TestForeignWords:
    """Tests of foreign_words."""

    def test_a_cho_lyric_word_not_on_the_list_is_named(self, tmp_path: Path) -> None:
        """When a `.cho` lyric holds a word that is not Lorem, foreign_words should name it.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """
        # Arrange
        path = tmp_path / "bad.cho"
        path.write_text("[G]Lorem ipsum\n[C]Dolor banana amet\n", encoding="utf-8")

        # Act
        found = foreign_words(path, load_lorem_words())

        # Assert
        assert found == [(2, "banana")]

    def test_structural_words_in_structure_are_allowed(self, tmp_path: Path) -> None:
        """When a `.cho` holds labels, cues, chords and road map tokens, it should pass.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """
        # Arrange
        path = tmp_path / "ok.cho"
        path.write_text(
            "{title: Lorem Ipsum}\n{start_of_verse: Pre-Chorus 2}\n{x_arrangement: lorem}\n"
            "{x_roadmap: V1-P-C-B2}\n{meta: ccli 0000000}\n{key: D}\n"
            "{comment_italic: modulate to D}\n{define: Gsus4 base-fret 1 frets 3 3 0 0 1 3}\n"
            "# capo 2\n[Am7]Lorem [D/F#]ipsum [*cresc.]dolor\n[G] [D] | [C] x2\n{end_of_verse}\n",
            encoding="utf-8",
        )

        # Act
        found = foreign_words(path, load_lorem_words())

        # Assert
        assert found == []

    def test_words_in_a_chord_definition_are_named_and_its_syntax_is_not(
        self, tmp_path: Path
    ) -> None:
        """When a `{define}` or `{chord}` holds a word, foreign_words should name only that word.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """
        # Arrange
        path = tmp_path / "bad.cho"
        path.write_text(
            "{define: Gsus4 base-fret 1 frets 3 x 0 0 1 3 fingers 1 - 2 N}\n"
            "{chord: Am banana frets 0 2 2 1 0 0}\n"
            "{define: Lorem frets 1 cherry}\n",
            encoding="utf-8",
        )

        # Act
        found = foreign_words(path, load_lorem_words())

        # Assert
        assert found == [(2, "banana"), (3, "cherry")]

    @pytest.mark.parametrize(
        "run",
        [
            "<w:del><w:r><w:delText>banana</w:delText></w:r></w:del>",
            "<w:r><w:instrText>banana</w:instrText></w:r>",
            f'<m:oMath xmlns:m="{MATH_NAMESPACE}"><m:r><m:t>banana</m:t></m:r></m:oMath>',
        ],
        ids=["deleted text", "field code", "equation"],
    )
    def test_a_word_in_hidden_docx_text_is_named(self, tmp_path: Path, run: str) -> None:
        """When a `.docx` holds a foreign word as deleted text, a field code or math, name it.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """
        # Arrange
        path = tmp_path / "bad.docx"
        body = f"<w:body><w:p>{run}</w:p></w:body>"
        write_docx(path, parts={"word/document.xml": word_part("document", body)})

        # Act
        found = foreign_words(path, load_lorem_words())

        # Assert
        assert found == [(1, "banana")]

    @pytest.mark.parametrize(
        ("name", "part"),
        [
            (
                "docProps/custom.xml",
                "<Properties><property><lpwstr>banana</lpwstr></property></Properties>",
            ),
            ("customXml/item1.xml", "<root><note>banana</note></root>"),
            (
                "word/glossary/document.xml",
                word_part("glossaryDocument", "<w:p><w:t>banana</w:t></w:p>"),
            ),
        ],
        ids=["custom properties", "custom xml", "building blocks"],
    )
    def test_a_word_in_a_hidden_docx_part_is_named(
        self, tmp_path: Path, name: str, part: str
    ) -> None:
        """When a `.docx` holds a foreign word in a hidden XML part, foreign_words should name it.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """
        # Arrange
        path = tmp_path / "bad.docx"
        write_docx(path, ["Lorem"], parts={name: part})

        # Act
        found = foreign_words(path, load_lorem_words())

        # Assert
        assert found == [(2, "banana")]

    def test_a_docx_that_cannot_be_read_in_full_is_refused(self, tmp_path: Path) -> None:
        """When a `.docx` is ISO Strict, foreign_words should raise instead of finding no word.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """
        # Arrange
        path = tmp_path / "strict.docx"
        strict = "http://purl.oclc.org/ooxml/wordprocessingml/main"
        part = (
            f'<w:document xmlns:w="{strict}"><w:body><w:p><w:r><w:t>banana</w:t></w:r></w:p>'
            "</w:body></w:document>"
        )
        write_docx(path, parts={"word/document.xml": part})

        # Act & Assert
        with pytest.raises(UncheckableFileError):
            foreign_words(path, load_lorem_words())

    def test_a_directive_value_that_is_words_is_checked(self, tmp_path: Path) -> None:
        """When a `{title}` holds a word that is not Lorem, foreign_words should name it.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """
        # Arrange
        path = tmp_path / "bad.cho"
        path.write_text("{title: Lorem Banana}\n", encoding="utf-8")

        # Act
        found = foreign_words(path, load_lorem_words())

        # Assert
        assert found == [(1, "Banana")]

    @pytest.mark.parametrize(
        ("line", "expected"),
        [
            ("[Banana split]Lorem ipsum", ["Banana", "split"]),
            ("[*banana split]Lorem ipsum", ["banana", "split"]),
            ("# banana split", ["banana", "split"]),
            ("{start_of_verse: banana split}", ["banana", "split"]),
            ("{meta: banana split}", ["banana", "split"]),
            ("{x_arrangement: banana split}", ["banana", "split"]),
            ("{x_roadmap: banana split}", ["banana", "split"]),
            ("{key: G}{title: banana split}", ["title", "banana", "split"]),
        ],
        ids=[
            "bracket text",
            "annotation",
            "comment",
            "section label",
            "meta value",
            "arrangement",
            "road map",
            "two directives on one line",
        ],
    )
    def test_words_hidden_in_structure_are_named(
        self, tmp_path: Path, line: str, expected: list[str]
    ) -> None:
        """When words that are not Lorem stand in a structural place, they should be named.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """
        # Arrange
        path = tmp_path / "bad.cho"
        path.write_text(line + "\n", encoding="utf-8")

        # Act
        found = foreign_words(path, load_lorem_words())

        # Assert
        assert found == [(1, word) for word in expected]

    def test_structural_words_are_not_allowed_in_a_lyric(self, tmp_path: Path) -> None:
        """When a `.cho` lyric holds structural words or capitals, foreign_words should name them.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """
        # Arrange
        path = tmp_path / "bad.cho"
        path.write_text("[G]Lorem of time THE V\n", encoding="utf-8")

        # Act
        found = foreign_words(path, load_lorem_words())

        # Assert
        assert found == [(1, "of"), (1, "time"), (1, "THE"), (1, "V")]

    def test_a_docx_word_not_on_the_list_is_named_and_chord_lines_are_skipped(
        self, tmp_path: Path
    ) -> None:
        """When a `.docx` holds a foreign word and a chord line, it should name only the word.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """
        # Arrange
        path = tmp_path / "bad.docx"
        write_docx(
            path,
            [
                "V1-C-V2-C  72 bpm  Key: G",
                "G   D/F#   Em7   C",
                "Lorem ipsum banana",
                f"CCLI Song # 0000000 {COPYRIGHT_SIGN} 0000 Lorem Ipsum Publishing CCLI License #",
            ],
        )

        # Act
        found = foreign_words(path, load_lorem_words())

        # Assert
        assert found == [(3, "banana")]

    def test_a_capital_word_in_a_docx_is_named(self, tmp_path: Path) -> None:
        """When a `.docx` holds capital words that are not road map or key letters, name them.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """
        # Arrange
        path = tmp_path / "bad.docx"
        write_docx(path, ["THE GOD I O A lorem"])

        # Act
        found = foreign_words(path, load_lorem_words())

        # Assert
        assert found == [(1, "THE"), (1, "GOD")]

    def test_a_repeated_road_map_initial_is_structure_and_other_repeats_are_not(
        self, tmp_path: Path
    ) -> None:
        """When a `.docx` holds `CC` and `BBB`, they pass; a repeat of another capital is named.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """
        # Arrange
        path = tmp_path / "bad.docx"
        write_docx(path, ["CC BBB ZZ CB lorem"])

        # Act
        found = foreign_words(path, load_lorem_words())

        # Assert
        assert found == [(1, "ZZ"), (1, "CB")]

    def test_a_repeat_mark_in_a_chord_line_or_after_a_lyric_is_not_a_word(
        self, tmp_path: Path
    ) -> None:
        """When a `.cho` holds `(2x)`, `(x2)` or `2x` marks, foreign_words should not name them.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """
        # Arrange
        path = tmp_path / "ok.cho"
        path.write_text("[G]Lorem ipsum (2x)\n[C]Dolor amet (x2) 2x\n", encoding="utf-8")

        # Act
        found = foreign_words(path, load_lorem_words())

        # Assert
        assert found == []

    def test_a_docx_header_comment_and_title_are_checked(self, tmp_path: Path) -> None:
        """When a `.docx` holds words outside its body, foreign_words should name them.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """
        # Arrange
        path = tmp_path / "bad.docx"
        core = (
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/'
            'metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">'
            "<dc:title>Lorem cherry</dc:title></cp:coreProperties>"
        )
        comment = "<w:comment><w:p><w:r><w:t>split</w:t></w:r></w:p></w:comment>"
        write_docx(
            path,
            ["Lorem"],
            parts={
                "word/header1.xml": word_part("hdr", "<w:p><w:r><w:t>banana</w:t></w:r></w:p>"),
                "word/comments.xml": word_part("comments", comment),
                "docProps/core.xml": core,
            },
        )

        # Act
        found = foreign_words(path, load_lorem_words())

        # Assert
        assert found == [(2, "split"), (3, "banana"), (4, "cherry")]

    def test_another_kind_of_file_is_refused(self, tmp_path: Path) -> None:
        """When given a file that is neither `.cho` nor `.docx`, foreign_words should raise.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """
        # Arrange
        path = tmp_path / "a.txt"
        path.write_text("Lorem", encoding="utf-8")

        # Act & Assert
        with pytest.raises(ValueError, match=r"only \.cho and \.docx"):
            foreign_words(path, load_lorem_words())


class TestFixtureFiles:
    """Tests of fixture_files."""

    def test_it_finds_cho_and_docx_files_in_subfolders_only(self, tmp_path: Path) -> None:
        """When a tree holds other files too, fixture_files should list only `.cho` and `.docx`.

        Function under test: :func:`tests.fitness.lorem_check.fixture_files`
        """
        # Arrange
        (tmp_path / "deep").mkdir()
        for name in ("a.cho", "deep/b.DOCX", "c.txt", "~$d.docx"):
            (tmp_path / name).write_bytes(b"")

        # Act
        found = fixture_files(tmp_path)

        # Assert
        assert [path.name for path in found] == ["a.cho", "b.DOCX"]


class TestRepositoryFixtures:
    """The real fixtures under tests/fixtures."""

    def test_the_scan_finds_the_fixtures(self) -> None:
        """When the fixtures are scanned, the scan should find the known sample.

        Rule under test: the fixture scan is not empty, so a moved folder cannot pass vacuously.
        """
        # Arrange & Act
        names = [path.name for path in fixture_files()]

        # Assert
        assert "lorem_check_sample.cho" in names

    def test_every_fixture_holds_only_lorem_words(self) -> None:
        """When every fixture is read, no word outside the Lorem list should be found.

        Rule under test: no `.cho` or `.docx` fixture holds a word that is not Lorem Ipsum.
        """
        # Arrange
        lorem = load_lorem_words()

        # Act
        problems = {
            str(path.relative_to(FIXTURES)): foreign_words(path, lorem) for path in fixture_files()
        }

        # Assert
        assert {name: words for name, words in problems.items() if words} == {}

    def test_every_fixture_file_is_of_a_checked_kind(self) -> None:
        """When a new kind of fixture file is added, this test should fail until it is decided.

        Rule under test: every file under tests/fixtures is read by the check or listed in
        UNCHECKED_KINDS with a reason.
        """
        # Arrange
        files = [
            path
            for path in FIXTURES.rglob("*")
            if path.is_file() and not path.name.startswith("~$")
        ]

        # Act
        unchecked = [
            str(path.relative_to(FIXTURES))
            for path in files
            if path.suffix.lower() not in {".cho", ".docx", *UNCHECKED_KINDS}
            and path != LOREM_WORDS_FILE
        ]

        # Assert
        assert unchecked == []

    def test_the_word_list_is_plain_sorted_lower_case_words(self) -> None:
        """When the word list is read, every line should be one lower-case Latin word.

        Rule under test: lorem_words.txt is one lower-case word per line, sorted, unique.
        """
        # Arrange
        lines = LOREM_WORDS_FILE.read_text(encoding="utf-8").splitlines()

        # Act
        bad = [line for line in lines if not (line.isascii() and line.isalpha() and line.islower())]

        # Assert
        assert bad == []
        assert lines == sorted(set(lines))
        assert len(lines) >= 100

    def test_the_word_list_is_the_reviewed_one(self) -> None:
        """When a word is added to the list, this test should fail until the hash is updated.

        Rule under test: lorem_words.txt changes only together with LOREM_WORDS_SHA256.
        """
        # Arrange & Act
        digest = hashlib.sha256(LOREM_WORDS_FILE.read_bytes()).hexdigest()

        # Assert
        assert digest == LOREM_WORDS_SHA256


EXAMPLES = Path(__file__).resolve().parents[2] / "docs" / "examples"
WRITTEN_BY_THE_TOOLKIT = {"january", "esv", "page"}
"""Words of the examples that `sheets service` writes: a month, a translation, a page field."""


class TestExamples:
    """The example files under docs/examples, which the repository publishes."""

    def test_every_word_file_holds_only_lorem(self) -> None:
        """When the example Word files are read, foreign_words should find only toolkit words.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """
        # Arrange
        paths = sorted(EXAMPLES.rglob("*.docx"))
        words = load_lorem_words()

        # Act
        found = {word.lower() for path in paths for _, word in foreign_words(path, words)}

        # Assert
        assert paths
        assert found <= WRITTEN_BY_THE_TOOLKIT
