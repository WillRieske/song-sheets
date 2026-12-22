"""Unit tests for :mod:`songsheets.importers.names` (spec sections 4.5 and 12.3)."""

import pytest

from songsheets.chords import ChordError
from songsheets.importers.names import (
    ChartName,
    capital_small_word,
    house_title,
    is_large_print,
    major_key,
    passed_over,
    read_chart_name,
    same_key,
    source_key,
    variant_note,
)

EN = chr(0x2013)
EM = chr(0x2014)


class TestReadChartName:
    """Tests of :func:`songsheets.importers.names.read_chart_name`."""

    @pytest.mark.parametrize(
        ("file_name", "keys", "numbers"),
        [
            ("Lorem Ipsum - #.docx", (), True),
            ("Lorem Ipsum - G.docx", ("G",), False),
            ("Lorem Ipsum - Bb.DOCX", ("Bb",), False),
            ("Lorem Ipsum - F#.Docx", ("F#",), False),
            ("Lorem Ipsum - D,E.docx", ("D", "E"), False),
            ("Lorem Ipsum - Bm.doc", ("Bm",), False),
            ("Lorem - Ipsum - G.txt", ("G",), False),
            ("Lorem Ipsum - G, A.docx", ("G", "A"), False),
            (f"Lorem Ipsum {EN} G.docx", ("G",), False),
            (f"Lorem {EM} Ipsum {EN} D,E.docx", ("D", "E"), False),
        ],
    )
    def test_a_plain_name_gives_its_keys(
        self, file_name: str, keys: tuple[str, ...], numbers: bool
    ) -> None:
        """When a chart's name is plain, read_chart_name should give its keys and no note.

        Function under test: :func:`songsheets.importers.names.read_chart_name`
        """
        # Arrange & Act
        name = read_chart_name(file_name)

        # Assert
        assert name == ChartName(keys=keys, numbers=numbers, capo=None, note=None)
        assert name.plain

    @pytest.mark.parametrize(
        ("file_name", "expected"),
        [
            ("Lorem - C alt. 2.docx", ChartName(("C",), False, None, "alt. 2")),
            ("Lorem - C compact.docx", ChartName(("C",), False, None, "compact")),
            ("Lorem - # chorus only.docx", ChartName((), True, None, "chorus only")),
            ("Lorem - G short.docx", ChartName(("G",), False, None, "short")),
            ("Lorem - G altered.docx", ChartName(("G",), False, None, "altered")),
            ("Lorem - G (no bridge).docx", ChartName(("G",), False, None, "no bridge")),
            ("Lorem - Bb (C capo 3).docx", ChartName(("Bb", "C"), False, 3, "C capo 3")),
            ("Lorem - D capo 3.docx", ChartName(("D",), False, 3, "capo 3")),
            ("Lorem - G (add capo 3).docx", ChartName(("G",), False, 3, "add capo 3")),
            ("Lorem - G (a capo 2).docx", ChartName(("G",), False, 2, "a capo 2")),
            ("Lorem - G (large print).docx", ChartName(("G",), False, None, "large print")),
            ("Lorem - C chords.txt", ChartName(("C",), False, None, "chords")),
            ("Lorem - G capo3.docx", ChartName(("G",), False, 3, "capo3")),
            (
                "Lorem - G (capo 2) (capo 3).docx",
                ChartName(("G",), False, 2, "capo 2; capo 3"),
            ),
            ("Lorem - D, E large.docx", ChartName(("D", "E"), False, None, "large")),
        ],
    )
    def test_a_name_with_a_note_is_not_plain(self, file_name: str, expected: ChartName) -> None:
        """When a chart's name has a note, read_chart_name should keep it and not call it plain.

        Function under test: :func:`songsheets.importers.names.read_chart_name`
        """
        # Arrange & Act
        name = read_chart_name(file_name)

        # Assert
        assert name == expected
        assert not name.plain

    @pytest.mark.parametrize(
        "file_name",
        [
            " - G.docx",
            "Lorem Ipsum.docx",
            "Lorem - lyrics.docx",
            "Lorem - PPT lyrics.docx",
            "Lorem - Gaudium.docx",
        ],
    )
    def test_a_name_with_no_key_gives_none(self, file_name: str) -> None:
        """When a file's name gives no key and no ``#``, read_chart_name should return None.

        Function under test: :func:`songsheets.importers.names.read_chart_name`
        """
        # Arrange & Act
        name = read_chart_name(file_name)

        # Assert
        assert name is None


class TestMajorKey:
    """Tests of :func:`songsheets.importers.names.major_key`."""

    @pytest.mark.parametrize(
        ("written", "expected"),
        [("G", ("G", False)), ("Bb", ("Bb", False)), ("Bm", ("D", True)), ("F#m", ("A", True))],
    )
    def test_gives_the_major_key(self, written: str, expected: tuple[str, bool]) -> None:
        """When given a written key, major_key should give its major key and say if it was minor.

        Function under test: :func:`songsheets.importers.names.major_key`
        """
        # Arrange & Act
        found = major_key(written)

        # Assert
        assert found == expected

    def test_rejects_a_key_the_chords_module_does_not_accept(self) -> None:
        """When given a key spelled another way (``C#``), major_key should raise.

        Function under test: :func:`songsheets.importers.names.major_key`
        """
        # Arrange & Act & Assert
        with pytest.raises(ChordError, match="Db"):
            major_key("C#")


class TestSameKey:
    """Tests of :func:`songsheets.importers.names.same_key`."""

    @pytest.mark.parametrize(
        ("first", "second", "expected"),
        [
            ("G", "G", True),
            ("F#", "Gb", True),
            ("Bm", "D", True),
            ("Em", "G", True),
            ("G", "A", False),
            ("Bm", "B", False),
            ("G#", "G#", True),
            ("G#", "Ab", False),
        ],
    )
    def test_compares_the_major_keys(self, first: str, second: str, expected: bool) -> None:
        """When two written keys are compared, same_key should compare their major keys.

        Function under test: :func:`songsheets.importers.names.same_key`
        """
        # Arrange & Act
        found = same_key(first, second)

        # Assert
        assert found is expected


class TestSourceKey:
    """Tests of :func:`songsheets.importers.names.source_key`."""

    @pytest.mark.parametrize(
        ("written", "expected"),
        [
            ("G", ("G", False)),
            ("Bm", ("D", True)),
            ("G#", ("Ab", True)),
            ("C#", ("Db", True)),
            ("Fb", ("E", True)),
        ],
    )
    def test_a_written_key_gives_the_key_a_source_holds(
        self, written: str, expected: tuple[str, bool]
    ) -> None:
        """When a key is written on a chart, source_key should give the source's key for it.

        Function under test: :func:`songsheets.importers.names.source_key`
        """
        assert source_key(written) == expected

    def test_a_name_that_is_no_key_is_refused(self) -> None:
        """When the text is no key, source_key should raise ChordError.

        Function under test: :func:`songsheets.importers.names.source_key`
        """
        with pytest.raises(ChordError):
            source_key("H")


class TestVariantNote:
    """Tests of :func:`songsheets.importers.names.variant_note`."""

    @pytest.mark.parametrize(
        ("file_name", "folder_name", "expected"),
        [
            ("Lorem (blues) - G.docx", "Lorem", "blues"),
            ("Lorem (Large Print) - #.docx", "Lorem", "Large Print"),
            (f"Lorem (blues) {EN} G.docx", "Lorem", "blues"),
            (f"Lorem (blues) {EM} G.docx", "Lorem", "blues"),
        ],
    )
    def test_a_note_before_the_key_is_given(
        self, file_name: str, folder_name: str, expected: str
    ) -> None:
        """When a name has parentheses before its key, variant_note should give their text.

        Function under test: :func:`songsheets.importers.names.variant_note`
        """
        assert variant_note(file_name, folder_name) == expected

    @pytest.mark.parametrize(
        ("file_name", "folder_name"),
        [
            ("Forever (Johnson) - G.docx", "Forever (Johnson)"),
            ("Forever (Johnson) - G.docx", "FOREVER (johnson)"),
            ("Lorem - G.docx", "Lorem"),
            ("Lorem.docx", "Lorem"),
        ],
    )
    def test_a_name_without_a_note_gives_none(self, file_name: str, folder_name: str) -> None:
        """When a name has no note of its own, variant_note should give None.

        Function under test: :func:`songsheets.importers.names.variant_note`
        """
        assert variant_note(file_name, folder_name) is None


class TestPassedOver:
    """Tests of :func:`songsheets.importers.names.passed_over`."""

    @pytest.mark.parametrize(
        "file_name",
        [
            "Lorem - G (large print).docx",
            "Lorem - G (LARGE PRINT).docx",
            "Lorem (large print) - G.docx",
        ],
    )
    def test_a_large_print_chart_is_passed_over(self, file_name: str) -> None:
        """When a chart is large print, passed_over should say its cuts go into the source.

        Function under test: :func:`songsheets.importers.names.passed_over`
        """
        assert (
            passed_over(file_name, "Lorem")
            == "a large print chart: its line cuts go into the source"
        )

    @pytest.mark.parametrize(
        "file_name",
        [
            "Lorem - # chorus only.docx",
            "Lorem - G short.docx",
            "Lorem - G (no bridge).docx",
            "Lorem - C compact.docx",
            "Lorem (Chorus Only) - G.docx",
            "Lorem - G (no key change).docx",
            "Lorem - G (blues, no key change, chorus repeated).docx",
        ],
    )
    def test_a_partial_chart_is_passed_over(self, file_name: str) -> None:
        """When a chart leaves out sections, passed_over should say the source lacks them.

        Function under test: :func:`songsheets.importers.names.passed_over`
        """
        assert (
            passed_over(file_name, "Lorem")
            == "a partial chart: the source lacks the sections it leaves out"
        )

    @pytest.mark.parametrize(
        "file_name",
        [
            "Lorem - G.docx",
            "Lorem - C alt. 2.docx",
            "Lorem - Bb (C capo 3).docx",
            "Lorem - lyrics.docx",
            "Lorem - G (shortcut).docx",
            "Lorem - G (chorus repeated).docx",
        ],
    )
    def test_any_other_chart_is_not_passed_over(self, file_name: str) -> None:
        """When a chart is neither large print nor partial, passed_over should give None.

        Function under test: :func:`songsheets.importers.names.passed_over`
        """
        assert passed_over(file_name, "Lorem") is None


class TestIsLargePrint:
    """Tests of :func:`songsheets.importers.names.is_large_print`."""

    @pytest.mark.parametrize(
        "file_name",
        [
            "Lorem - G (large print).docx",
            "Lorem - G (LARGE PRINT).docx",
            "Lorem (large print) - G.docx",
        ],
    )
    def test_a_large_print_name_is_found(self, file_name: str) -> None:
        """When the note after or before the key says large print, is_large_print should be true.

        Function under test: :func:`songsheets.importers.names.is_large_print`
        """
        assert is_large_print(file_name, "Lorem") is True

    @pytest.mark.parametrize(
        ("file_name", "folder_name"),
        [
            ("Lorem - G.docx", "Lorem"),
            ("Lorem - G (chorus only).docx", "Lorem"),
            ("Lorem (large print) - G.docx", "Lorem (large print)"),
        ],
    )
    def test_any_other_name_is_not_large_print(self, file_name: str, folder_name: str) -> None:
        """When no note says large print, or the words are the folder's own, it should be false.

        Function under test: :func:`songsheets.importers.names.is_large_print`
        """
        assert is_large_print(file_name, folder_name) is False


class TestHouseTitle:
    """Tests of :func:`songsheets.importers.names.house_title`."""

    @pytest.mark.parametrize(
        ("title", "folder", "expected"),
        [
            ("Lorem, Ipsum", "Lorem Ipsum", "Lorem, Ipsum"),
            ("Lorem Ipsum", "Lorem, Ipsum", "Lorem, Ipsum"),
            ("(Lorem Ipsum) Dolor", "Lorem Ipsum Dolor", "(Lorem Ipsum) Dolor"),
            ("Lorem Of Ipsum", "Lorem of Ipsum", "Lorem of Ipsum"),
            ("Lorem Is Ipsum", "Lorem is Ipsum", "Lorem Is Ipsum"),
            ("LOREM IPSUM", "Lorem Ipsum", "LOREM IPSUM"),
            ("Lorem-Ipsum 2", "Lorem Ipsum 2", "Lorem-Ipsum 2"),
        ],
        ids=[
            "title has more marks",
            "folder has more marks",
            "title has more parentheses",
            "same marks, folder has fewer capital small words",
            "same marks, a capital word that is not small",
            "same marks, case alone",
            "a hyphen only the title has",
        ],
    )
    def test_the_spelling_with_more_marks_or_fewer_capital_small_words_wins(
        self, title: str, folder: str, expected: str
    ) -> None:
        """When the letters match, house_title should pick the spelling the rule prefers.

        Function under test: :func:`songsheets.importers.names.house_title`
        """
        assert house_title(title, folder) == expected

    @pytest.mark.parametrize(
        ("title", "folder"),
        [
            ("Lorem Ipsum", "Lorem Dolor"),
            ("Lorem Ipsum 2", "Lorem Ipsum 3"),
            ("Lorem Ipsum?", "Lorem, Ipsum"),
            ("Lorem: Ipsum", "Lorem, Ipsum"),
        ],
    )
    def test_other_letters_or_a_character_a_folder_lacks_keep_the_title(
        self, title: str, folder: str
    ) -> None:
        """When the letters differ or the title holds ? or :, house_title should keep the title.

        Function under test: :func:`songsheets.importers.names.house_title`
        """
        assert house_title(title, folder) == title

    def test_a_straight_against_a_curly_apostrophe_keeps_the_title(self) -> None:
        """When only the apostrophe differs, house_title should keep the title as it is.

        Function under test: :func:`songsheets.importers.names.house_title`
        """
        # Arrange
        title = f"Lorem{chr(0x2019)}s Ipsum"

        # Act
        kept = house_title(title, "Lorem's Ipsum")

        # Assert
        assert kept == title

    def test_the_folders_straight_apostrophe_is_written_curly_when_it_wins(self) -> None:
        """When the folder wins and has a straight apostrophe, house_title should write it curly.

        Function under test: :func:`songsheets.importers.names.house_title`
        """
        assert house_title("Lorems Of Ipsum", "Lorem's of Ipsum") == f"Lorem{chr(0x2019)}s of Ipsum"


class TestCapitalSmallWord:
    """Tests of :func:`songsheets.importers.names.capital_small_word`."""

    def test_a_small_word_inside_the_title_with_a_capital_is_found(self) -> None:
        """When a small word inside the title starts with a capital, it should be returned.

        Function under test: :func:`songsheets.importers.names.capital_small_word`
        """
        assert capital_small_word("Lorem To The Ipsum") == "To"

    @pytest.mark.parametrize("title", ["The Lorem", "Lorem to the Ipsum", "Lorem Ipsum"])
    def test_no_such_word_gives_none(self, title: str) -> None:
        """When the first word is small or the small words are lower case, it should give None.

        Function under test: :func:`songsheets.importers.names.capital_small_word`
        """
        assert capital_small_word(title) is None

    @pytest.mark.parametrize(
        ("title", "expected"),
        [("LOREM TO IPSUM", None), ("Lorem (To) Ipsum", "To"), ('Lorem "Of" Ipsum', "Of")],
        ids=["no lowercase letter", "in parentheses", "in quotes"],
    )
    def test_capitals_everywhere_give_none_and_punctuation_is_ignored(
        self, title: str, expected: str | None
    ) -> None:
        """When a title is all capitals, it should give None; punctuation around a word is ignored.

        Function under test: :func:`songsheets.importers.names.capital_small_word`
        """
        assert capital_small_word(title) == expected
