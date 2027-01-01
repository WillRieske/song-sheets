"""Tests for choosing a service's hymnal and finding a song's number in it."""

import pytest

from songsheets.chordpro import read
from songsheets.service.hymnal import Choice, HymnalError, check_code, choose, song_number

LOREM_SOURCE = (
    "{title: Lorem Ipsum}\n"
    "{meta: hymnal TWC 133}\n"
    "{meta: hymnal abc 27}\n"
    "{start_of_verse: Verse 1}\nLorem ipsum\n{end_of_verse}\n"
)


SOURCE = "Lorem Church/service-defaults.txt"


class TestChoose:
    """Tests of :func:`songsheets.service.hymnal.choose`."""

    @pytest.mark.parametrize(
        ("flag", "no_flag", "described", "default", "code", "source"),
        [
            # 1. the command line wins over everything
            ("ABC", False, "DEF", "TWC", "ABC", "--hymnal"),
            (None, True, "DEF", "TWC", None, "--no-hymnal"),
            # 2. then the service description
            (None, False, "DEF", "TWC", "DEF", "the service description"),
            (None, False, "none", "TWC", None, "the service description"),
            # 3. then the church's defaults file
            (None, False, None, "TWC", "TWC", SOURCE),
            (None, False, None, "none", None, SOURCE),
            # 4. nothing says: no numbers
            (None, False, None, None, None, "no hymnal is set"),
        ],
        ids=[
            "flag over description and default",
            "no-hymnal over description and default",
            "description over default",
            "description none over default",
            "default alone",
            "default none",
            "nothing set",
        ],
    )
    def test_the_first_place_that_says_anything_wins(
        self,
        flag: str | None,
        no_flag: bool,
        described: str | None,
        default: str | None,
        code: str | None,
        source: str,
    ) -> None:
        """When several places name a hymnal, choose should take the first in the stated order.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Act
        choice = choose(
            flag=flag,
            no_flag=no_flag,
            described=described,
            default=default,
            default_source=SOURCE,
        )

        # Assert
        assert choice.code == code
        assert choice.source == source

    def test_a_code_is_printed_in_capitals_whatever_its_case(self) -> None:
        """When the code is typed in small letters, choose should return it in capitals.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Act
        choice = choose(
            flag="twc", no_flag=False, described=None, default=None, default_source=SOURCE
        )

        # Assert
        assert choice == Choice("TWC", "--hymnal")

    def test_both_flags_together_are_refused(self) -> None:
        """When --hymnal and --no-hymnal are both given, choose should raise HymnalError.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Act & Assert
        with pytest.raises(HymnalError, match="--hymnal and --no-hymnal"):
            choose(flag="TWC", no_flag=True, described=None, default="ABC", default_source=SOURCE)

    @pytest.mark.parametrize("code", ["", "T W C", "TWC!", "1TWC", "ABCDEFGHIJKLM"])
    def test_a_code_that_is_not_a_short_word_is_refused(self, code: str) -> None:
        """When a hymnal code is not letters and digits, choose should raise HymnalError.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Act & Assert
        with pytest.raises(HymnalError, match="hymnal code"):
            choose(flag=code, no_flag=False, described=None, default=None, default_source=SOURCE)

    def test_hymnal_none_on_the_command_line_says_to_use_no_hymnal(self) -> None:
        """When --hymnal none is given, choose should raise HymnalError pointing at --no-hymnal.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Act & Assert
        with pytest.raises(HymnalError, match="use --no-hymnal"):
            choose(flag="none", no_flag=False, described=None, default=None, default_source=SOURCE)

    def test_hymnal_none_is_echoed_as_typed(self) -> None:
        """When --hymnal NONE is given, choose should repeat it as typed in its message.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Act & Assert
        with pytest.raises(HymnalError, match="--hymnal NONE: use --no-hymnal"):
            choose(flag="NONE", no_flag=False, described=None, default=None, default_source=SOURCE)

    def test_a_bad_code_in_the_description_is_refused(self) -> None:
        """When the description names a code that is not a short word, choose should raise.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Act & Assert
        with pytest.raises(HymnalError, match="the service description: the hymnal code"):
            choose(
                flag=None,
                no_flag=False,
                described="T W C",
                default=None,
                default_source=SOURCE,
            )

    def test_a_bad_code_in_the_defaults_file_is_refused_naming_the_file(self) -> None:
        """When the defaults file holds a bad hymnal code, choose should raise naming the file.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Act & Assert
        with pytest.raises(HymnalError, match=rf"{SOURCE}: the hymnal code"):
            choose(
                flag=None,
                no_flag=False,
                described=None,
                default="T W C",
                default_source=SOURCE,
            )

    def test_a_bad_default_is_not_checked_when_an_earlier_place_decides(self) -> None:
        """When the command line decides, choose should not check the default's code.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Act
        choice = choose(
            flag="TWC", no_flag=False, described=None, default="T W C", default_source=SOURCE
        )

        # Assert
        assert choice.code == "TWC"


class TestCheckCode:
    """Tests for the one rule every hymnal code must meet."""

    @pytest.mark.parametrize(
        ("value", "code"), [("twc", "TWC"), (" Twc ", "TWC"), ("a1", "A1")], ids=str
    )
    def test_a_short_word_is_returned_in_capitals(self, value: str, code: str) -> None:
        """When a code is a short word, check_code should return it in capitals.

        Function under test: :func:`songsheets.service.hymnal.check_code`
        """
        # Act
        checked = check_code(value, "the code")

        # Assert
        assert checked == code

    @pytest.mark.parametrize(
        "value",
        ["", "T W C", "1TWC", "..\\..\\evil", "../x", "TWC:x", "ABCDEFGHIJKLM", "none", "NONE"],
        ids=repr,
    )
    def test_anything_else_is_refused_naming_where(self, value: str) -> None:
        """When a code is not a short word, or is ``none``, check_code should raise HymnalError.

        Function under test: :func:`songsheets.service.hymnal.check_code`
        """
        # Act & Assert
        with pytest.raises(HymnalError, match="the code: "):
            check_code(value, "the code")


class TestSongNumber:
    """Tests of :func:`songsheets.service.hymnal.song_number`."""

    @pytest.mark.parametrize(("code", "number"), [("TWC", "133"), ("ABC", "27"), ("XYZ", None)])
    def test_reads_the_number_for_the_chosen_hymnal(self, code: str, number: str | None) -> None:
        """When the source lists hymnals, song_number should return the chosen one's number.

        Function under test: :func:`songsheets.service.hymnal.song_number`
        """
        # Arrange
        song = read(LOREM_SOURCE)

        # Act
        found = song_number(song, code)

        # Assert
        assert found == number

    @pytest.mark.parametrize("number", ["13b", "-3", "1.5", "\u0663"])
    def test_a_number_that_is_not_digits_is_refused(self, number: str) -> None:
        """When a hymnal line's number is not a whole number, song_number should raise.

        Function under test: :func:`songsheets.service.hymnal.song_number`
        """
        # Arrange
        song = read(f"{{title: Lorem}}\n{{meta: hymnal TWC {number}}}\n")

        # Act & Assert
        with pytest.raises(HymnalError, match="hymnal TWC"):
            song_number(song, "TWC")

    def test_a_second_line_for_the_same_hymnal_is_refused(self) -> None:
        """When two lines name the same hymnal, song_number should raise HymnalError.

        Function under test: :func:`songsheets.service.hymnal.song_number`
        """
        # Arrange
        song = read("{title: Lorem}\n{meta: hymnal TWC 133}\n{meta: hymnal twc 134}\n")

        # Act & Assert
        with pytest.raises(HymnalError, match=r"a second .* line for TWC"):
            song_number(song, "TWC")

    @pytest.mark.parametrize("line", ["{meta: hymnal TWC}", "{meta: hymnal}"])
    def test_a_hymnal_line_with_no_number_is_refused(self, line: str) -> None:
        """When a hymnal line has no number, song_number should raise HymnalError.

        Function under test: :func:`songsheets.service.hymnal.song_number`
        """
        # Arrange
        song = read(f"{{title: Lorem}}\n{line}\n")

        # Act & Assert
        with pytest.raises(HymnalError, match="write it as"):
            song_number(song, "TWC")

    def test_a_hymnal_line_inside_a_verse_is_not_found(self) -> None:
        """When a hymnal line sits inside a verse, song_number should not find it.

        ChordPro keeps a directive inside a section as a line of that section, not as one of
        the song's extras, so the number is looked for only among the lines before the first
        section.

        Function under test: :func:`songsheets.service.hymnal.song_number`
        """
        # Arrange
        song = read(
            "{title: Lorem}\n{start_of_verse: Verse 1}\n{meta: hymnal TWC 133}\n"
            "Lorem ipsum\n{end_of_verse}\n"
        )

        # Act
        found = song_number(song, "TWC")

        # Assert
        assert found is None
