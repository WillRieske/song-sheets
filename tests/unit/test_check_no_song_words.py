"""Tests of scripts/check_no_song_words.py, on a stand-in song folder of Lorem Ipsum text."""

from __future__ import annotations

import re
import time
import zipfile
from pathlib import Path

import pytest

import check_no_song_words as check
from tests.docx_helpers import word_part, write_docx

LOREM_LINE = "Lorem ipsum dolor sit amet"
RIGHT_QUOTE = chr(0x2019)  # a curly apostrophe
LEFT_QUOTE = chr(0x2018)  # the other curly one
BACKSLASH = chr(92)
ZERO_WIDTH_SPACE = chr(0x200B)
COMBINING_ACUTE = chr(0x0301)


def _make_song_folder(root: Path) -> Path:
    """Create a stand-in songs folder and a `.songwords-paths` file naming it; return the file."""
    songs = root / "songs"
    (songs / "Lorem Song").mkdir(parents=True)
    write_docx(
        songs / "Lorem Song" / "Lorem Song.docx",
        ["Lorem Song", "G   D/F#   Em7   C", "Lorem ipsum dolor sit amet", "Sed do eiusmod"],
    )
    (songs / "Lorem Song" / "Lorem Song.cho").write_text(
        "{title: Lorem Song}\n[G]Consectetur adip[C]iscing elit sed\n", encoding="utf-8"
    )
    (songs / "notes.txt").write_text(
        "Ut enim ad minim veniam\nLorem ipsum don't sit amet\nshort line\n", encoding="utf-8"
    )
    paths_file = root / ".songwords-paths"
    paths_file.write_text(f"# the stand-in folder\n\n{songs}\n", encoding="utf-8")
    return paths_file


def _words(text: str) -> set[str]:
    """Return the lower-case words of `text`."""
    return set(re.findall(r"[a-z]+", text.lower()))


class TestNormalizeLine:
    """Tests of normalize_line."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("Lorem IPSUM", "lorem ipsum"),
            ("Lorem, ipsum; dolor-sit!", "lorem ipsum dolor sit"),
            ("don't", "dont"),
            ("don" + RIGHT_QUOTE + "t", "dont"),
            ("don" + LEFT_QUOTE + "t", "dont"),
            ("don`t", "dont"),
            ("don" + chr(0x02BB) + "t", "dont"),
            ("don" + chr(0x201B) + "t", "dont"),
            ("don" + chr(0xFF07) + "t", "dont"),
            ("don" + chr(0xB4) + "t", "dont"),
            ("don" + BACKSLASH + "u2019t", "dont"),
            ("don&rsquo;t and don&#8217;t", "dont and dont"),
            ("lorem" + BACKSLASH + "nipsum", "lorem ipsum"),
            ("e" + COMBINING_ACUTE + "t", chr(0xE9) + "t"),
            ("lo" + ZERO_WIDTH_SPACE + "rem", "lorem"),
            ("  spaced   out  ", "spaced out"),
            ("", ""),
        ],
    )
    def test_it_ignores_capitals_punctuation_apostrophes_and_escapes(
        self, text: str, expected: str
    ) -> None:
        """When lines differ only in letter case, punctuation or escapes, they should agree.

        Function under test: :func:`check_no_song_words.normalize_line`
        """
        # Arrange & Act
        result = check.normalize_line(text)

        # Assert
        assert result == expected


class TestIsChordName:
    """Tests of is_chord_name."""

    @pytest.mark.parametrize(
        ("token", "expected"),
        [
            ("G", True),
            ("D/F#", True),
            ("Cmaj7(#11)", True),
            ("4sus", True),
            ("b7", True),
            ("N.C.", True),
            ("Banana split", False),
            ("Lorem", False),
            ("H", False),
        ],
    )
    def test_it_tells_a_chord_from_a_word(self, token: str, expected: bool) -> None:
        """When given a token, is_chord_name should say whether it is one chord name.

        Function under test: :func:`check_no_song_words.is_chord_name`
        """
        # Arrange & Act
        result = check.is_chord_name(token)

        # Assert
        assert result is expected


class TestIsChordLine:
    """Tests of is_chord_line."""

    @pytest.mark.parametrize(
        "text",
        ["G  D/F#  Em7  C", "1  5/7  6m  4sus", "G | C", "Am7 Dsus4 | G x2", "Cmaj7(#11) F"],
    )
    def test_a_line_of_chords_is_a_chord_line(self, text: str) -> None:
        """When every token is a chord, bar or repeat mark, is_chord_line should be True.

        Function under test: :func:`check_no_song_words.is_chord_line`
        """
        # Arrange & Act
        result = check.is_chord_line(text)

        # Assert
        assert result is True

    @pytest.mark.parametrize("text", ["Lorem ipsum dolor", "G Lorem", "", "Add Bad Dad"])
    def test_a_line_with_a_word_is_not_a_chord_line(self, text: str) -> None:
        """When a token is an ordinary word or the line is empty, is_chord_line should be False.

        Function under test: :func:`check_no_song_words.is_chord_line`
        """
        # Arrange & Act
        result = check.is_chord_line(text)

        # Assert
        assert result is False

    def test_a_long_number_is_decided_quickly(self) -> None:
        """When a token is a long run of digits, is_chord_line should answer within seconds.

        Function under test: :func:`check_no_song_words.is_chord_line`
        """
        # Arrange
        text = "G 1" + "2" * 40 + "x"

        # Act
        started = time.perf_counter()
        result = check.is_chord_line(text)
        elapsed = time.perf_counter() - started

        # Assert
        assert result is False
        assert elapsed < 5.0


class TestIsRoadMapLine:
    """Tests of is_road_map_line."""

    @pytest.mark.parametrize(
        "text", ["V1-C-V2-C  72 bpm  Key: G", "I - V1 - C 60 bpm", "P-C-B2 4", "V-C-E Capo 2"]
    )
    def test_a_road_map_header_is_recognized(self, text: str) -> None:
        """When a line is road map initials, then tempo or key, is_road_map_line should be True.

        Function under test: :func:`check_no_song_words.is_road_map_line`
        """
        # Arrange & Act
        result = check.is_road_map_line(text)

        # Assert
        assert result is True

    @pytest.mark.parametrize(
        "text",
        [
            "Lorem ipsum dolor sit",
            "Come-and-see the Lord",
            "V1",
            "ALL-IN-ONE Lorem ipsum dolor sit amet",
            "I - O - U lorem ipsum dolor sit",
            "V-C lorem ipsum dolor sit",
            "X-C 72 bpm",
            "PC-X-B2 4",
        ],
    )
    def test_a_lyric_line_is_not_a_road_map(self, text: str) -> None:
        """When a line holds other capitals or words after the road map, it should be False.

        Function under test: :func:`check_no_song_words.is_road_map_line`
        """
        # Arrange & Act
        result = check.is_road_map_line(text)

        # Assert
        assert result is False


class TestLineKey:
    """Tests of line_key."""

    def test_four_words_count(self) -> None:
        """When a line has four words, line_key should return its normalized form.

        Function under test: :func:`check_no_song_words.line_key`
        """
        # Arrange & Act
        result = check.line_key("Lorem, ipsum dolor-sit!")

        # Assert
        assert result == "lorem ipsum dolor sit"

    def test_three_words_do_not_count(self) -> None:
        """When a line has three words, line_key should return None.

        Function under test: :func:`check_no_song_words.line_key`
        """
        # Arrange & Act
        result = check.line_key("Lorem ipsum dolor")

        # Assert
        assert result is None

    def test_a_chord_only_line_does_not_count(self) -> None:
        """When a line is only chords, line_key should return None even with four tokens.

        Function under test: :func:`check_no_song_words.line_key`
        """
        # Arrange & Act
        result = check.line_key("G D Em C")

        # Assert
        assert result is None

    def test_a_road_map_header_does_not_count(self) -> None:
        """When a line is a road map header of more than four words, line_key should be None.

        Function under test: :func:`check_no_song_words.line_key`
        """
        # Arrange & Act
        result = check.line_key("V1-C-V2-C  72 bpm  Key: G")

        # Assert
        assert result is None


class TestDocxParagraphs:
    """Tests of docx_paragraphs."""

    def test_a_paragraph_split_into_runs_is_one_line(self, tmp_path: Path) -> None:
        """When a paragraph's words are split over runs, docx_paragraphs should join them.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        body = (
            "<w:body><w:p><w:r><w:t>Lorem ip</w:t></w:r><w:r><w:t>sum dolor</w:t></w:r>"
            "<w:r><w:br/><w:t>sit amet</w:t></w:r></w:p></w:body>"
        )
        write_docx(path, parts={"word/document.xml": word_part("document", body)})

        # Act
        lines = check.docx_paragraphs(path)

        # Assert
        assert lines == ["Lorem ipsum dolor", "sit amet"]

    @pytest.mark.parametrize(
        ("run", "expected"),
        [
            ("<w:t>Lorem</w:t><w:tab/><w:t>ipsum</w:t>", "Lorem ipsum"),
            ("<w:t>Lorem</w:t><w:noBreakHyphen/><w:t>ipsum</w:t>", "Lorem-ipsum"),
            ("<w:t>Lor</w:t><w:softHyphen/><w:t>em</w:t>", "Lorem"),
        ],
    )
    def test_tabs_and_hyphens_are_read(self, tmp_path: Path, run: str, expected: str) -> None:
        """When a run holds a tab or a Word hyphen mark, docx_paragraphs should read it as text.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        body = f"<w:body><w:p><w:r>{run}</w:r></w:p></w:body>"
        write_docx(path, parts={"word/document.xml": word_part("document", body)})

        # Act
        lines = check.docx_paragraphs(path)

        # Assert
        assert lines == [expected]

    def test_headers_footers_comments_and_properties_are_read(self, tmp_path: Path) -> None:
        """When words sit outside the body, docx_paragraphs should read them after the body.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        core = (
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/'
            'metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">'
            "<dc:title>Lorem title</dc:title><dc:creator>Ipsum creator</dc:creator>"
            "</cp:coreProperties>"
        )
        comment = "<w:comment><w:p><w:r><w:t>Lorem comment</w:t></w:r></w:p></w:comment>"
        write_docx(
            path,
            ["Lorem body"],
            parts={
                "word/header1.xml": word_part(
                    "hdr", "<w:p><w:r><w:t>Lorem header</w:t></w:r></w:p>"
                ),
                "word/footer2.xml": word_part(
                    "ftr", "<w:p><w:r><w:t>Lorem footer</w:t></w:r></w:p>"
                ),
                "word/comments.xml": word_part("comments", comment),
                "docProps/core.xml": core,
            },
        )

        # Act
        lines = check.docx_paragraphs(path)

        # Assert
        assert lines == [
            "Lorem body",
            "Lorem comment",
            "Lorem footer",
            "Lorem header",
            "Lorem title",
            "Ipsum creator",
        ]

    def test_a_zip_without_a_document_raises_key_error(self, tmp_path: Path) -> None:
        """When the zip has no word/document.xml, docx_paragraphs should raise KeyError.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("other.xml", "<x/>")

        # Act & Assert
        with pytest.raises(KeyError):
            check.docx_paragraphs(path)


class TestWriteDocx:
    """Tests of the `write_docx` test helper."""

    def test_markup_characters_in_a_paragraph_are_escaped(self, tmp_path: Path) -> None:
        """When a paragraph holds `<` or `&`, write_docx should store it as text.

        Function under test: :func:`tests.conftest.write_docx`
        """
        # Arrange
        path = tmp_path / "a.docx"

        # Act
        write_docx(path, ["Lorem <ipsum> & dolor"])

        # Assert
        assert check.docx_paragraphs(path) == ["Lorem <ipsum> & dolor"]


class TestReadText:
    """Tests of read_text."""

    @pytest.mark.parametrize(
        ("data", "expected"),
        [
            ("Lorem ipsum".encode("utf-16"), "Lorem ipsum"),
            (b"don" + bytes((0x92,)) + b"t", "don" + RIGHT_QUOTE + "t"),
            (("don" + RIGHT_QUOTE + "t").encode("utf-8"), "don" + RIGHT_QUOTE + "t"),
        ],
        ids=["utf-16", "windows-1252", "utf-8"],
    )
    def test_utf16_utf8_and_windows_text_are_decoded(
        self, tmp_path: Path, data: bytes, expected: str
    ) -> None:
        """When a file is UTF-16 with a byte order mark, UTF-8 or Windows-1252, it should decode.

        Function under test: :func:`check_no_song_words.read_text`
        """
        # Arrange
        path = tmp_path / "a.txt"
        path.write_bytes(data)

        # Act
        text = check.read_text(path)

        # Assert
        assert text == expected

    @pytest.mark.parametrize(
        "data",
        [b"Lorem" + bytes(1) + b"ipsum", b"PK" + bytes((3, 4)) + b"Lorem ipsum"],
        ids=["nul bytes", "a zip"],
    )
    def test_a_file_that_is_not_text_raises(self, tmp_path: Path, data: bytes) -> None:
        """When a file holds NUL bytes or is a zip, read_text should raise UncheckableFileError.

        Function under test: :func:`check_no_song_words.read_text`
        """
        # Arrange
        path = tmp_path / "a.bin"
        path.write_bytes(data)

        # Act & Assert
        with pytest.raises(check.UncheckableFileError, match=r"a\.bin"):
            check.read_text(path)


class TestReadLines:
    """Tests of read_lines."""

    def test_docx_paragraphs_are_lines(self, tmp_path: Path) -> None:
        """When given a `.docx`, read_lines should return one line per paragraph.

        Function under test: :func:`check_no_song_words.read_lines`
        """
        # Arrange
        path = tmp_path / "a.docx"
        write_docx(path, ["Lorem ipsum", "dolor sit amet"])

        # Act
        lines = check.read_lines(path)

        # Assert
        assert lines == ["Lorem ipsum", "dolor sit amet"]

    def test_cho_lines_keep_their_words_and_lose_their_chords(self, tmp_path: Path) -> None:
        """When given a `.cho`, read_lines should keep every word and drop only the chords.

        Function under test: :func:`check_no_song_words.read_lines`
        """
        # Arrange
        path = tmp_path / "a.cho"
        path.write_text(
            "{title: Lorem ipsum}\n# dolor sit amet\n[G]Lorem ip[C]sum dolor\n"
            "[Sed ut perspiciatis]Lorem [*cresc.]ipsum\n{start_of_verse}\n",
            encoding="utf-8",
        )

        # Act
        lines = check.read_lines(path)

        # Assert
        assert [check.normalize_line(line) for line in lines] == [
            "lorem ipsum",
            "dolor sit amet",
            "lorem ipsum dolor",
            "sed ut perspiciatis lorem cresc ipsum",
            "",
        ]

    def test_a_file_of_any_other_kind_is_read_as_text(self, tmp_path: Path) -> None:
        """When given a file of a kind not listed anywhere, read_lines should read it as text.

        Function under test: :func:`check_no_song_words.read_lines`
        """
        # Arrange
        path = tmp_path / "a.ps1"
        path.write_text("# Lorem ipsum dolor sit amet\n", encoding="utf-8")

        # Act
        lines = check.read_lines(path)

        # Assert
        assert lines == ["# Lorem ipsum dolor sit amet"]


class TestCollectSongLines:
    """Tests of collect_song_lines."""

    def test_it_collects_only_lines_of_four_or_more_words(self, tmp_path: Path) -> None:
        """When a folder holds three kinds of file, collect_song_lines should gather their lines.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        _make_song_folder(tmp_path)

        # Act
        found = check.collect_song_lines([tmp_path / "songs"])

        # Assert
        assert found == check.SongLines(
            known={
                "lorem ipsum dolor sit amet",
                "consectetur adipiscing elit sed",
                "ut enim ad minim veniam",
                "lorem ipsum dont sit amet",
            },
            unreadable=0,
            unsupported={},
            empty_folders=[],
        )

    def test_a_markdown_file_is_read_as_text(self, tmp_path: Path) -> None:
        """When a folder holds a `.md` file, collect_song_lines should read its lines.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        (tmp_path / "notes.md").write_text("# Ut enim ad minim veniam" + chr(10), encoding="utf-8")

        # Act
        found = check.collect_song_lines([tmp_path])

        # Assert
        assert (found.known, found.unsupported) == ({"ut enim ad minim veniam"}, {})

    def test_a_file_that_is_not_a_zip_is_counted_not_fatal(self, tmp_path: Path) -> None:
        """When one `.docx` is not a zip, collect_song_lines should count it and go on.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        (tmp_path / "bad.docx").write_bytes(b"not a zip")
        (tmp_path / "good.txt").write_text("Lorem ipsum dolor sit\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([tmp_path])

        # Assert
        assert (found.known, found.unreadable) == ({"lorem ipsum dolor sit"}, 1)

    def test_a_damaged_compressed_part_is_counted_not_fatal(self, tmp_path: Path) -> None:
        """When a `.docx` part's compressed data is damaged, it should be counted, not fatal.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        bad = tmp_path / "bad.docx"
        with zipfile.ZipFile(bad, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("word/document.xml", "<w:document>" + "Lorem " * 500 + "</w:document>")
        with zipfile.ZipFile(bad) as archive:
            info = archive.getinfo("word/document.xml")
        data = bytearray(bad.read_bytes())
        start = info.header_offset + 30 + len(info.filename)
        data[start : start + 20] = bytes(range(200, 220))
        bad.write_bytes(bytes(data))
        (tmp_path / "good.txt").write_text("Lorem ipsum dolor sit\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([tmp_path])

        # Assert
        assert (found.known, found.unreadable) == ({"lorem ipsum dolor sit"}, 1)

    def test_files_matching_a_skip_pattern_are_not_read(self, tmp_path: Path) -> None:
        """When a file name matches a skip pattern in other letter case, it should be skipped.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        write_docx(tmp_path / "Lorem Ipsum Sample - G.docx", ["Lorem ipsum dolor sit amet"])
        (tmp_path / "other.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([tmp_path], ["lorem IPSUM sample*"])

        # Assert
        assert found.known == {"ut enim ad minim veniam"}

    def test_word_lock_files_are_skipped(self, tmp_path: Path) -> None:
        """When a `~$` lock file sits beside a song, collect_song_lines should not read it.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        (tmp_path / "~$lock.docx").write_bytes(b"x")
        (tmp_path / "song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([tmp_path])

        # Assert
        assert (found.known, found.unreadable) == ({"ut enim ad minim veniam"}, 0)

    def test_a_file_of_an_unlisted_kind_is_counted_by_its_suffix(self, tmp_path: Path) -> None:
        """When a folder holds files of kinds listed nowhere, collect_song_lines should count them.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        for name in (
            "a.pub",
            "b.PUB",
            "c.zip",
            "README",
            "d.jpg",
            "e.mp3",
            "f.ini",
            "g.au",
            "h.wlmp",
        ):
            (tmp_path / name).write_bytes(b"x")
        (tmp_path / "song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([tmp_path])

        # Assert
        assert found.unsupported == {".pub": 2, ".zip": 1, "(no extension)": 1}

    def test_a_skip_line_acknowledges_a_file_of_an_unlisted_kind(self, tmp_path: Path) -> None:
        """When a skip pattern names an unlisted kind, collect_song_lines should not count it.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        (tmp_path / "a.pub").write_bytes(b"x")
        (tmp_path / "song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([tmp_path], ["*.pub"])

        # Assert
        assert found.unsupported == {}

    def test_files_it_cannot_read_are_counted_by_kind(self, tmp_path: Path) -> None:
        """When a folder holds `.doc` and `.pdf` songs, collect_song_lines should count them.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        for name in ("a.doc", "b.DOC", "c.pdf", "d.png"):
            (tmp_path / name).write_bytes(b"x")
        (tmp_path / "song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([tmp_path])

        # Assert
        assert found.unsupported == {".doc": 2, ".pdf": 1}

    def test_a_skip_line_acknowledges_files_it_cannot_read(self, tmp_path: Path) -> None:
        """When a skip pattern names the `.doc` files, collect_song_lines should not count them.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        (tmp_path / "a.doc").write_bytes(b"x")
        (tmp_path / "song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([tmp_path], ["*.doc"])

        # Assert
        assert found.unsupported == {}

    def test_a_folder_with_no_song_file_is_named(self, tmp_path: Path) -> None:
        """When one listed folder holds no song file, collect_song_lines should name it.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        full, empty = tmp_path / "full", tmp_path / "empty"
        full.mkdir()
        empty.mkdir()
        (full / "song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")
        (empty / "picture.png").write_bytes(b"x")

        # Act
        found = check.collect_song_lines([full, empty])

        # Assert
        assert found.empty_folders == [empty]

    def test_a_folder_it_cannot_list_is_counted(self, tmp_path: Path) -> None:
        """When a listed folder cannot be listed, collect_song_lines should count it.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        not_a_folder = tmp_path / "song.txt"
        not_a_folder.write_text("Ut enim ad minim veniam\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([not_a_folder])

        # Assert
        assert found.unreadable == 1


class TestFindMatches:
    """Tests of find_matches (with index_song_lines, which builds its index)."""

    @pytest.mark.parametrize(
        ("lines", "expected"),
        [
            (["LOREM IPSUM, dolor sit amet!", "Other words here too", LOREM_LINE], [1, 3]),
            ([f'x = "{LOREM_LINE}"'], [1]),
            (['"title": "Lorem ipsum dolor sit amet",'], [1]),
            ([f"1. {LOREM_LINE}"], [1]),
            ([f"Sed {LOREM_LINE} consectetur"], [1]),
            (["Sed ut Lorem ipsum", "dolor sit amet. Ut enim"], [1, 2]),
            (['x = ("Lorem ipsum "', '     "dolor sit amet")'], [1, 2]),
            (["Lorem ipsum dolor sit"], []),
            (["Lorem ipsum dolor", "Sed ut perspiciatis sit amet"], []),
        ],
        ids=[
            "whole lines",
            "inside a string",
            "a json value",
            "after a list number",
            "inside a sentence",
            "wrapped over two lines",
            "split over two string literals",
            "only part of the line",
            "words apart",
        ],
    )
    def test_a_known_line_is_found_anywhere_in_the_text(
        self, lines: list[str], expected: list[int]
    ) -> None:
        """When a known line appears in the text as a run of words, find_matches should find it.

        Function under test: :func:`check_no_song_words.find_matches`
        """
        # Arrange
        index = check.index_song_lines({"lorem ipsum dolor sit amet"})

        # Act
        matches = check.find_matches(lines, index)

        # Assert
        assert matches == expected

    def test_a_short_line_never_matches(self) -> None:
        """When a known line is shorter than four words, find_matches should ignore it.

        Function under test: :func:`check_no_song_words.find_matches`
        """
        # Arrange
        index = check.index_song_lines({"lorem ipsum dolor"})

        # Act
        matches = check.find_matches(["Lorem ipsum dolor"], index)

        # Assert
        assert matches == []


class TestReadPathsFile:
    """Tests of read_paths_file."""

    def test_folders_and_skip_patterns_are_separated(self, tmp_path: Path) -> None:
        """When the file lists folders, comments and patterns, read_paths_file should split them.

        Function under test: :func:`check_no_song_words.read_paths_file`
        """
        # Arrange
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text(f"# comment\n\n{tmp_path}\n!Lorem Ipsum Sample*\n", encoding="utf-8")

        # Act
        config = check.read_paths_file(paths_file)

        # Assert
        assert config == check.PathsConfig([tmp_path], ["Lorem Ipsum Sample*"])

    @pytest.mark.parametrize("encoding", ["utf-16", "utf-8-sig"])
    def test_a_quoted_path_in_a_windows_text_file_is_read(
        self, tmp_path: Path, encoding: str
    ) -> None:
        """When a folder is in quotes in a UTF-16 or UTF-8 file, read_paths_file should read it.

        Function under test: :func:`check_no_song_words.read_paths_file`
        """
        # Arrange
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text(f'"{tmp_path}"\n', encoding=encoding)

        # Act
        config = check.read_paths_file(paths_file)

        # Assert
        assert config.folders == [tmp_path]

    def test_a_missing_file_raises(self, tmp_path: Path) -> None:
        """When the paths file does not exist, read_paths_file should raise FileNotFoundError.

        Function under test: :func:`check_no_song_words.read_paths_file`
        """
        # Arrange & Act & Assert
        with pytest.raises(FileNotFoundError):
            check.read_paths_file(tmp_path / ".songwords-paths")

    def test_a_missing_folder_raises_naming_it(self, tmp_path: Path) -> None:
        """When a listed folder does not exist, read_paths_file should raise naming it.

        Function under test: :func:`check_no_song_words.read_paths_file`
        """
        # Arrange
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text(f"{tmp_path / 'nowhere'}\n", encoding="utf-8")

        # Act & Assert
        with pytest.raises(NotADirectoryError, match="nowhere"):
            check.read_paths_file(paths_file)

    def test_a_file_with_no_folders_raises(self, tmp_path: Path) -> None:
        """When the paths file lists nothing, read_paths_file should raise FileNotFoundError.

        Function under test: :func:`check_no_song_words.read_paths_file`
        """
        # Arrange
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text("# nothing\n\n", encoding="utf-8")

        # Act & Assert
        with pytest.raises(FileNotFoundError, match="lists no folders"):
            check.read_paths_file(paths_file)


class TestMain:
    """Tests of main, the whole check against a stand-in songs folder."""

    def test_a_tracked_file_with_a_song_line_fails_and_names_the_line(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a file holds a song line in other capitals and apostrophes, main should fail.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        tracked = tmp_path / "tracked.md"
        tracked.write_text(
            f"Nothing here\nLOREM IPSUM, dolor sit amet!\nLOREM IPSUM DON{RIGHT_QUOTE}T SIT AMET\n",
            encoding="utf-8",
        )

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        output = capsys.readouterr().out
        assert status == 1
        assert f"{tracked}:1:" not in output
        assert f"{tracked}:2:" in output
        assert f"{tracked}:3:" in output

    def test_it_never_prints_the_matching_words(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When it fails, main should print the file and line number but no word of the lines.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        tracked = tmp_path / "tracked.txt"
        song_lines = ["Ut enim ad minim veniam", LOREM_LINE]
        tracked.write_text("\n".join(song_lines) + "\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        captured = capsys.readouterr()
        assert status == 1
        assert _words(captured.out + captured.err) & _words(" ".join(song_lines)) == set()

    def test_a_tracked_docx_with_a_song_line_fails(self, tmp_path: Path) -> None:
        """When a tracked `.docx` holds a song line, main should fail.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        tracked = tmp_path / "fixture.docx"
        write_docx(tracked, ["Heading", "lorem ipsum DOLOR sit amet."])

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 1

    def test_a_commit_message_with_a_song_line_fails(self, tmp_path: Path) -> None:
        """When the commit message file holds a song line, main should fail.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        message = tmp_path / "COMMIT_EDITMSG"
        message.write_text("feat: add a sample\n\nUt enim ad minim veniam\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(message)])

        # Assert
        assert status == 1

    def test_a_tracked_file_that_cannot_be_read_fails(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a file to check is not text, main should fail and say it was not checked.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        tracked = tmp_path / "data.bin"
        tracked.write_bytes(b"Lorem" + bytes(1))

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 1
        assert f"{tracked}: could not be read" in capsys.readouterr().err

    def test_a_copy_of_a_skipped_sample_file_passes(self, tmp_path: Path) -> None:
        """When the paths file skips the Lorem sample by name, main should accept its copy.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        songs = tmp_path / "songs"
        songs.mkdir()
        write_docx(songs / "Lorem Ipsum Sample.docx", ["Lorem ipsum dolor sit amet"])
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text(f"{songs}\n!Lorem Ipsum Sample*\n", encoding="utf-8")
        (songs / "Real Song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")
        copy = tmp_path / "fixture.docx"
        write_docx(copy, ["Lorem ipsum dolor sit amet"])

        # Act
        status = check.main(["--paths-file", str(paths_file), str(copy)])

        # Assert
        assert status == 0

    def test_clean_files_pass(self, tmp_path: Path) -> None:
        """When no tracked file holds a song line, main should return 0.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        tracked = tmp_path / "clean.md"
        tracked.write_text("Lorem ipsum dolor\nSed ut perspiciatis unde omnis\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 0

    def test_no_files_to_check_pass_once_the_paths_file_is_valid(self, tmp_path: Path) -> None:
        """When no file is named, main should return 0 once the paths file is valid.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text(f"{tmp_path}\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file)])

        # Assert
        assert status == 0

    def test_a_few_unreadable_song_files_are_reported_and_the_check_goes_on(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When up to MAX_UNREADABLE song files cannot be read, main should warn and go on.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        (tmp_path / "songs" / "broken.docx").write_bytes(b"not a zip")
        tracked = tmp_path / "clean.md"
        tracked.write_text("Lorem ipsum\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 0
        assert "1 song file(s) or folder(s) could not be read" in capsys.readouterr().err

    def test_too_many_unreadable_song_files_stop_with_status_2(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When more than MAX_UNREADABLE song files cannot be read, main should return 2.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        for number in range(check.MAX_UNREADABLE + 1):
            (tmp_path / "songs" / f"broken {number}.docx").write_bytes(b"not a zip")
        tracked = tmp_path / "clean.md"
        tracked.write_text("Lorem ipsum\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 2
        assert "could not be read (more than" in capsys.readouterr().err

    def test_song_files_of_a_kind_it_cannot_read_stop_with_status_2(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a song folder holds a `.doc` no skip line names, main should return 2.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        (tmp_path / "songs" / "old.doc").write_bytes(b"x")
        tracked = tmp_path / "clean.md"
        tracked.write_text("Lorem ipsum\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        error = capsys.readouterr().err
        assert status == 2
        assert "(1 .doc)" in error
        assert "`!*.doc`" in error

    def test_a_skip_line_for_a_kind_it_cannot_read_lets_the_check_run(self, tmp_path: Path) -> None:
        """When `!*.doc` acknowledges the `.doc` songs, main should check the files.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        (tmp_path / "songs" / "old.doc").write_bytes(b"x")
        paths_file.write_text(f"{tmp_path / 'songs'}\n!*.doc\n", encoding="utf-8")
        tracked = tmp_path / "clean.md"
        tracked.write_text("Lorem ipsum\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 0

    def test_a_song_file_of_an_unlisted_kind_stops_with_status_2_naming_it(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a song folder holds a `.pub` no skip line names, main should return 2 naming it.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        (tmp_path / "songs" / "chart.pub").write_bytes(b"x")
        tracked = tmp_path / "clean.md"
        tracked.write_text("Lorem ipsum\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 2
        assert "(1 .pub)" in capsys.readouterr().err

    def test_an_argument_that_is_not_a_file_fails_naming_it(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a named path is not a file, main should return 1 and name it, not skip it.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        missing = tmp_path / "missing.md"

        # Act
        status = check.main(["--paths-file", str(paths_file), str(missing)])

        # Assert
        assert status == 1
        assert f"{missing}: is not a file" in capsys.readouterr().err

    def test_a_listed_folder_with_no_song_file_stops_with_status_2(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When one listed folder holds no song file, main should return 2 and name it.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        (tmp_path / "typo").mkdir()
        paths_file.write_text(f"{tmp_path / 'songs'}\n{tmp_path / 'typo'}\n", encoding="utf-8")
        tracked = tmp_path / "clean.md"
        tracked.write_text("Lorem ipsum\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 2
        assert f"{tmp_path / 'typo'} listed in" in capsys.readouterr().err

    def test_folders_with_no_song_lines_stop_with_status_2(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the song files hold no line of four words, main should return 2.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        (tmp_path / "songs").mkdir()
        (tmp_path / "songs" / "short.txt").write_text("Lorem ipsum\n", encoding="utf-8")
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text(f"{tmp_path / 'songs'}\n", encoding="utf-8")
        tracked = tmp_path / "clean.md"
        tracked.write_text("Lorem ipsum\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 2
        assert "No song lines found" in capsys.readouterr().err

    def test_a_missing_paths_file_stops_with_a_clear_message(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the paths file is missing, main should return 2 and say how to create it.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange & Act
        status = check.main(["--paths-file", str(tmp_path / ".songwords-paths")])

        # Assert
        assert status == 2
        assert "Create .songwords-paths" in capsys.readouterr().err

    def test_a_missing_folder_stops_with_a_clear_message(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a listed folder is missing, main should return 2 and name the folder.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text(f"{tmp_path / 'gone'}\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file)])

        # Assert
        assert status == 2
        assert "gone" in capsys.readouterr().err

    def test_a_paths_file_that_is_not_text_stops_with_a_clear_message(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the paths file is not text, main should return 2 and say so.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_bytes(b"C:" + bytes(1))

        # Act
        status = check.main(["--paths-file", str(paths_file)])

        # Assert
        assert status == 2
        assert "is not a text file" in capsys.readouterr().err
