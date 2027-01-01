"""Tests for choosing a service's hymnals and finding a song's number in them."""

import pytest

from songsheets.chordpro import read
from songsheets.service.hymnal import (
    Choice,
    Hymnal,
    HymnalError,
    check_code,
    check_codes,
    choose,
    song_number,
    song_numbers,
)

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
            (None, True, "DEF", "TWC", "none", "--no-hymnal"),
            # 2. then the service description
            (None, False, "DEF", "TWC", "DEF", "the service description"),
            (None, False, "none", "TWC", "none", "the service description"),
            # 3. then the church's defaults file
            (None, False, None, "TWC", "TWC", SOURCE),
            (None, False, None, "none", "none", SOURCE),
            # 4. nothing says: no numbers
            (None, False, None, None, "none", "no hymnal is set"),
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
        assert choice.names == code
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
        assert choice == Choice((Hymnal("TWC", "TWC"),), "--hymnal")

    def test_both_flags_together_are_refused(self) -> None:
        """When --hymnal and --no-hymnal are both given, choose should raise HymnalError.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Act & Assert
        with pytest.raises(HymnalError, match="--hymnal and --no-hymnal"):
            choose(flag="TWC", no_flag=True, described=None, default="ABC", default_source=SOURCE)

    @pytest.mark.parametrize("code", ["", "TWC!", "1TWC", "ABCDEFGHIJKLM"])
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
                described="TWC!",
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
                default="TWC!",
                default_source=SOURCE,
            )

    def test_a_bad_default_is_not_checked_when_an_earlier_place_decides(self) -> None:
        """When the command line decides, choose should not check the default's code.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Act
        choice = choose(
            flag="TWC", no_flag=False, described=None, default="TWC!", default_source=SOURCE
        )

        # Assert
        assert choice.names == "TWC"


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
        found = song_number(song, Hymnal(code, code))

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
            song_number(song, Hymnal("TWC", "TWC"))

    def test_a_second_line_for_the_same_hymnal_is_refused(self) -> None:
        """When two lines name the same hymnal, song_number should raise HymnalError.

        Function under test: :func:`songsheets.service.hymnal.song_number`
        """
        # Arrange
        song = read("{title: Lorem}\n{meta: hymnal TWC 133}\n{meta: hymnal twc 134}\n")

        # Act & Assert
        with pytest.raises(HymnalError, match=r"a second .* line for TWC"):
            song_number(song, Hymnal("TWC", "TWC"))

    @pytest.mark.parametrize("line", ["{meta: hymnal TWC}", "{meta: hymnal}"])
    def test_a_hymnal_line_with_no_number_is_refused(self, line: str) -> None:
        """When a hymnal line has no number, song_number should raise HymnalError.

        Function under test: :func:`songsheets.service.hymnal.song_number`
        """
        # Arrange
        song = read(f"{{title: Lorem}}\n{line}\n")

        # Act & Assert
        with pytest.raises(HymnalError, match="write it as"):
            song_number(song, Hymnal("TWC", "TWC"))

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
        found = song_number(song, Hymnal("TWC", "TWC"))

        # Assert
        assert found is None


GSC = Hymnal("GSC", "GS")
TWO = (Hymnal("TWC", "TWC"), Hymnal("GS", "GS"))


class TestChooseSeveral:
    """Tests of :func:`songsheets.service.hymnal.choose` with several hymnals."""

    @pytest.mark.parametrize("value", ["TWC, GS", "twc,gs", "TWC ,GS"])
    @pytest.mark.parametrize("place", ["flag", "description", "defaults"])
    def test_a_list_gives_the_hymnals_in_order(self, place: str, value: str) -> None:
        """When a place lists two hymnals, choose should return both in the order written.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Act
        choice = choose(
            flag=value if place == "flag" else None,
            no_flag=False,
            described=value if place == "description" else None,
            default=value if place == "defaults" else None,
            default_source=SOURCE,
        )

        # Assert
        assert choice.hymnals == TWO
        assert choice.names == "TWC, GS"

    @pytest.mark.parametrize("place", ["flag", "description", "defaults"])
    def test_an_acronym_line_gives_the_acronym_printed(self, place: str) -> None:
        """When the church has a hymnal-acronym line, choose should print that acronym.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        value = "TWC, GSC"

        # Act
        choice = choose(
            flag=value if place == "flag" else None,
            no_flag=False,
            described=value if place == "description" else None,
            default=value if place == "defaults" else None,
            default_source=SOURCE,
            acronyms=(GSC,),
        )

        # Assert
        assert choice.hymnals[1] == GSC

    @pytest.mark.parametrize("value", ["TWC,,GS", "TWC,", "TWC,twc", "TWC, none"])
    def test_a_faulty_list_is_refused(self, value: str) -> None:
        """When a list has an empty place, a repeat or none, choose should raise HymnalError.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Act & Assert
        with pytest.raises(HymnalError):
            choose(flag=value, no_flag=False, described=None, default=None, default_source=SOURCE)

    def test_a_hymnal_named_by_code_and_by_acronym_is_named_twice(self) -> None:
        """When a list names one hymnal by code and by acronym, choose should raise.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Act & Assert
        with pytest.raises(HymnalError, match="named twice"):
            choose(
                flag="GS, GSC",
                no_flag=False,
                described=None,
                default=None,
                default_source=SOURCE,
                acronyms=(GSC,),
            )

    def test_a_default_of_none_gives_no_hymnals(self) -> None:
        """When the defaults file says none, choose should return no hymnals from that place.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Act
        choice = choose(
            flag=None, no_flag=False, described=None, default="none", default_source=SOURCE
        )

        # Assert
        assert choice == Choice((), SOURCE)


class TestSongNumberSeveral:
    """Tests of :func:`songsheets.service.hymnal.song_number` and ``song_numbers``."""

    def test_finds_the_line_by_code_or_by_acronym(self) -> None:
        """When a source has a GSC line and a GS line, song_number should find each.

        Function under test: :func:`songsheets.service.hymnal.song_number`
        """
        # Arrange
        by_code = read("{title: Lorem}\n{meta: hymnal GSC 5}\n")
        by_acronym = read("{title: Lorem}\n{meta: hymnal gs 6}\n")

        # Act
        found = (song_number(by_code, GSC), song_number(by_acronym, GSC))

        # Assert
        assert found == ("5", "6")

    def test_refuses_a_line_for_each(self) -> None:
        """When a source has a GSC line and a GS line, song_number should raise.

        Function under test: :func:`songsheets.service.hymnal.song_number`
        """
        # Arrange
        song = read("{title: Lorem}\n{meta: hymnal GSC 5}\n{meta: hymnal GS 6}\n")

        # Act & Assert
        with pytest.raises(HymnalError, match="a second"):
            song_number(song, GSC)

    def test_song_numbers_returns_every_line_as_written(self) -> None:
        """When a source has several hymnal lines, song_numbers should return them in order.

        Function under test: :func:`songsheets.service.hymnal.song_numbers`
        """
        # Arrange
        song = read("{title: Lorem}\n{meta: hymnal gsc 5}\n{meta: hymnal TWC 7}\n")

        # Act
        found = song_numbers(song)

        # Assert
        assert found == (("gsc", "5"), ("TWC", "7"))


class TestChoiceNames:
    """Tests of :attr:`songsheets.service.hymnal.Choice.names`."""

    def test_names_lists_the_acronyms_or_none(self) -> None:
        """When a choice has hymnals or none, names should list acronyms or say none.

        Function under test: :attr:`songsheets.service.hymnal.Choice.names`
        """
        # Arrange
        some = Choice((Hymnal("TWC", "TWC"), GSC), "x")
        nothing = Choice((), "x")

        # Act & Assert
        assert some.names == "TWC, GS"
        assert nothing.names == "none"


class TestChoiceNamed:
    """Tests of :meth:`songsheets.service.hymnal.Choice.named`."""

    def test_named_finds_by_code_or_acronym(self) -> None:
        """When a word is a hymnal's code or acronym, named should return that hymnal.

        Function under test: :meth:`songsheets.service.hymnal.Choice.named`
        """
        # Arrange
        choice = Choice((GSC,), "x")

        # Act & Assert
        assert choice.named("gsc") == GSC
        assert choice.named("GS") == GSC
        assert choice.named("ABC") is None


class TestCheckCodes:
    """Tests of :func:`songsheets.service.hymnal.check_codes`."""

    def test_a_list_is_returned_in_capitals(self) -> None:
        """When a list holds two codes, check_codes should return them in capitals.

        Function under test: :func:`songsheets.service.hymnal.check_codes`
        """
        # Arrange & Act
        codes = check_codes("twc , gs", "the list")

        # Assert
        assert codes == ("TWC", "GS")


class TestCheckCodesRefusals:
    """Tests of the refusals of :func:`songsheets.service.hymnal.check_codes`."""

    @pytest.mark.parametrize(
        ("value", "fragment"),
        [
            ("TWC,", "empty place"),
            ("TWC,,GS", "empty place"),
            ("TWC, twc", "named twice"),
            ("TWC, none", "is not a hymnal code"),
            ("TWC GS", "separate its hymnals with commas"),
        ],
        ids=["trailing comma", "middle gap", "written twice", "none in a list", "no comma"],
    )
    def test_a_faulty_list_is_refused(self, value: str, fragment: str) -> None:
        """When a list has an empty place, a repeat or none, check_codes should raise.

        Function under test: :func:`songsheets.service.hymnal.check_codes`
        """
        # Arrange & Act & Assert
        with pytest.raises(HymnalError, match=fragment):
            check_codes(value, "the list")
