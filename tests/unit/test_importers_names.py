"""Unit tests for :mod:`songsheets.importers.names` (spec sections 4.5 and 12.3)."""

import pytest

from songsheets.chords import ChordError
from songsheets.importers.names import ChartName, major_key, read_chart_name, same_key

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
