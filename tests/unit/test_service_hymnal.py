"""Tests for choosing a service's hymnal and finding a song's number in it."""

from pathlib import Path

import pytest

from songsheets.chordpro import read
from songsheets.service.hymnal import (
    DEFAULTS_NAME,
    Choice,
    Hymnal,
    HymnalError,
    check_code,
    check_codes,
    choose,
    find_defaults,
    read_defaults,
    song_number,
    song_numbers,
)

LOREM_SOURCE = (
    "{title: Lorem Ipsum}\n"
    "{meta: hymnal TWC 133}\n"
    "{meta: hymnal abc 27}\n"
    "{start_of_verse: Verse 1}\nLorem ipsum\n{end_of_verse}\n"
)


def church(root: Path, value: str | None = "TWC") -> Path:
    """Make a church folder with a service folder two levels down; return the service folder.

    With ``value``, the church folder gets a defaults file holding ``hymnal: <value>``.
    """
    service = root / "Lorem Church" / "Worship" / "2026-01-04"
    service.mkdir(parents=True)
    if value is not None:
        (root / "Lorem Church" / DEFAULTS_NAME).write_text(f"hymnal: {value}\n", encoding="utf-8")
    return service


class TestChoose:
    """Tests of :func:`songsheets.service.hymnal.choose`."""

    @pytest.mark.parametrize(
        ("flag", "no_flag", "described", "defaults", "code", "source"),
        [
            # 1. the command line wins over everything
            ("ABC", False, "DEF", "TWC", "ABC", "--hymnal"),
            (None, True, "DEF", "TWC", "none", "--no-hymnal"),
            # 2. then the service description
            (None, False, "DEF", "TWC", "DEF", "the service description"),
            (None, False, "none", "TWC", "none", "the service description"),
            # 3. then the church's defaults file
            (None, False, None, "TWC", "TWC", DEFAULTS_NAME),
            (None, False, None, "none", "none", DEFAULTS_NAME),
            # 4. nothing says: no numbers
            (None, False, None, None, "none", "no hymnal is set"),
        ],
        ids=[
            "flag over description and defaults",
            "no-hymnal over description and defaults",
            "description over defaults",
            "description none over defaults",
            "defaults alone",
            "defaults none",
            "nothing set",
        ],
    )
    def test_the_first_place_that_says_anything_wins(
        self,
        tmp_path: Path,
        flag: str | None,
        no_flag: bool,
        described: str | None,
        defaults: str | None,
        code: str,
        source: str,
    ) -> None:
        """When several places name a hymnal, choose should take the first in the stated order.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, defaults)

        # Act
        choice = choose(flag=flag, no_flag=no_flag, described=described, folder=folder)

        # Assert
        assert choice.names == code
        assert source in choice.source

    def test_a_code_is_printed_in_capitals_whatever_its_case(self, tmp_path: Path) -> None:
        """When the code is typed in small letters, choose should return it in capitals.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, None)

        # Act
        choice = choose(flag="twc", no_flag=False, described=None, folder=folder)

        # Assert
        assert choice == Choice((Hymnal("TWC", "TWC"),), "--hymnal")

    def test_both_flags_together_are_refused(self, tmp_path: Path) -> None:
        """When --hymnal and --no-hymnal are both given, choose should raise HymnalError.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path)

        # Act & Assert
        with pytest.raises(HymnalError, match="--hymnal and --no-hymnal"):
            choose(flag="TWC", no_flag=True, described=None, folder=folder)

    @pytest.mark.parametrize("code", ["", "TWC!", "1TWC", "ABCDEFGHIJKLM"])
    def test_a_code_that_is_not_a_short_word_is_refused(self, tmp_path: Path, code: str) -> None:
        """When a hymnal code is not letters and digits, choose should raise HymnalError.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, None)

        # Act & Assert
        with pytest.raises(HymnalError, match="hymnal code"):
            choose(flag=code, no_flag=False, described=None, folder=folder)

    def test_the_source_names_the_defaults_file_it_read(self, tmp_path: Path) -> None:
        """When the choice comes from a defaults file, choose should say which file.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path)

        # Act
        choice = choose(flag=None, no_flag=False, described=None, folder=folder)

        # Assert
        assert choice.source == str(tmp_path / "Lorem Church" / DEFAULTS_NAME)

    @pytest.mark.parametrize(
        ("flag", "no_flag", "described", "code"),
        [("TWC", False, None, "TWC"), (None, True, None, "none"), (None, False, "DEF", "DEF")],
        ids=["--hymnal", "--no-hymnal", "description"],
    )
    def test_a_malformed_defaults_file_is_not_read_when_an_earlier_place_decides(
        self,
        tmp_path: Path,
        flag: str | None,
        no_flag: bool,
        described: str | None,
        code: str,
    ) -> None:
        """When an earlier place decides, choose should not fail on a malformed defaults file.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, None)
        (folder.parent.parent / DEFAULTS_NAME).write_text("color: red\n", encoding="utf-8")

        # Act
        choice = choose(flag=flag, no_flag=no_flag, described=described, folder=folder)

        # Assert
        assert choice.names == code

    def test_only_the_nearest_defaults_file_is_read(self, tmp_path: Path) -> None:
        """When a nearer file has no hymnal line, choose should not fall back to a farther one.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path)
        (folder.parent / DEFAULTS_NAME).write_text("# nothing yet\n", encoding="utf-8")

        # Act
        choice = choose(flag=None, no_flag=False, described=None, folder=folder)

        # Assert
        assert choice == Choice((), "no hymnal is set")

    def test_hymnal_none_on_the_command_line_says_to_use_no_hymnal(self, tmp_path: Path) -> None:
        """When --hymnal none is given, choose should raise HymnalError pointing at --no-hymnal.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, None)

        # Act & Assert
        with pytest.raises(HymnalError, match="use --no-hymnal"):
            choose(flag="none", no_flag=False, described=None, folder=folder)

    def test_hymnal_none_is_echoed_as_typed(self, tmp_path: Path) -> None:
        """When --hymnal NONE is given, choose should repeat it as typed in its message.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, None)

        # Act & Assert
        with pytest.raises(HymnalError, match="--hymnal NONE: use --no-hymnal"):
            choose(flag="NONE", no_flag=False, described=None, folder=folder)

    def test_a_nearer_defaults_file_wins_over_a_farther_one_with_another_code(
        self, tmp_path: Path
    ) -> None:
        """When two defaults files name different codes, choose should use the nearer one.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, "FAR")
        (folder.parent / DEFAULTS_NAME).write_text("hymnal: near\n", encoding="utf-8")

        # Act
        choice = choose(flag=None, no_flag=False, described=None, folder=folder)

        # Assert
        assert choice == Choice((Hymnal("NEAR", "NEAR"),), str(folder.parent / DEFAULTS_NAME))

    def test_a_bad_code_in_the_description_is_refused(self, tmp_path: Path) -> None:
        """When the description names a code that is not a short word, choose should raise.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, None)

        # Act & Assert
        with pytest.raises(HymnalError, match="the service description: the hymnal code"):
            choose(flag=None, no_flag=False, described="1TWC", folder=folder)

    @pytest.mark.parametrize("value", ["1TWC", ""], ids=["digit first", "empty value"])
    def test_a_bad_code_in_the_defaults_file_is_refused(self, tmp_path: Path, value: str) -> None:
        """When the defaults file holds a bad hymnal code, choose should raise naming the file.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, value)

        # Act & Assert
        with pytest.raises(HymnalError, match=rf"{DEFAULTS_NAME}: the hymnal code"):
            choose(flag=None, no_flag=False, described=None, folder=folder)

    def test_a_defaults_file_that_is_not_utf8_is_refused(self, tmp_path: Path) -> None:
        """When the defaults file is saved as UTF-16, choose should raise HymnalError.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, None)
        path = folder.parent.parent / DEFAULTS_NAME
        path.write_bytes("hymnal: TWC\n".encode("utf-16"))

        # Act & Assert
        with pytest.raises(HymnalError, match="cannot be read as UTF-8 text"):
            choose(flag=None, no_flag=False, described=None, folder=folder)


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


class TestFindDefaults:
    """Tests of :func:`songsheets.service.hymnal.find_defaults`."""

    def test_the_nearest_file_wins(self, tmp_path: Path) -> None:
        """When two folders above hold a defaults file, find_defaults should return the nearer.

        Function under test: :func:`songsheets.service.hymnal.find_defaults`
        """
        # Arrange
        folder = church(tmp_path)
        nearer = folder.parent / DEFAULTS_NAME
        nearer.write_text("hymnal: ABC\n", encoding="utf-8")

        # Act
        found = find_defaults(folder)

        # Assert
        assert found == nearer

    def test_no_file_anywhere_above_is_none(self, tmp_path: Path) -> None:
        """When no folder above holds a defaults file, find_defaults should return None.

        Function under test: :func:`songsheets.service.hymnal.find_defaults`
        """
        # Arrange
        folder = church(tmp_path, None)

        # Act
        found = find_defaults(folder)

        # Assert
        assert found is None

    def test_a_relative_folder_still_finds_a_file_above_it(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the folder is given as "." from inside it, find_defaults should look above it.

        Function under test: :func:`songsheets.service.hymnal.find_defaults`
        """
        # Arrange
        folder = church(tmp_path)
        monkeypatch.chdir(folder)

        # Act
        found = find_defaults(Path())

        # Assert
        assert found is not None
        assert found.samefile(folder.parent.parent / DEFAULTS_NAME)


class TestReadDefaults:
    """Tests of :func:`songsheets.service.hymnal.read_defaults`."""

    def test_reads_the_hymnal_line_among_comments_and_blank_lines(self, tmp_path: Path) -> None:
        """When the file has comments and a hymnal line, read_defaults should return its value.

        Function under test: :func:`songsheets.service.hymnal.read_defaults`
        """
        # Arrange
        path = tmp_path / DEFAULTS_NAME
        path.write_text("# Lorem Church\n\n  Hymnal :  TWC  \n", encoding="utf-8-sig")

        # Act
        value = read_defaults(path).hymnal

        # Assert
        assert value == "TWC"

    def test_a_file_with_no_hymnal_line_says_nothing(self, tmp_path: Path) -> None:
        """When the file has no hymnal line, read_defaults should return None.

        Function under test: :func:`songsheets.service.hymnal.read_defaults`
        """
        # Arrange
        path = tmp_path / DEFAULTS_NAME
        path.write_text("# nothing yet\n", encoding="utf-8")

        # Act
        value = read_defaults(path).hymnal

        # Assert
        assert value is None

    @pytest.mark.parametrize("text", ["hymnal TWC\n", "color: red\n", "hymnal: TWC\nhymnal: ABC\n"])
    def test_a_line_it_does_not_know_is_refused_with_its_number(
        self, tmp_path: Path, text: str
    ) -> None:
        """When a line is not a known setting, read_defaults should raise naming the line.

        Function under test: :func:`songsheets.service.hymnal.read_defaults`
        """
        # Arrange
        path = tmp_path / DEFAULTS_NAME
        path.write_text(text, encoding="utf-8")

        # Act & Assert
        with pytest.raises(HymnalError, match=r"line \d"):
            read_defaults(path)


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


def lorem_defaults(folder: Path, text: str) -> None:
    """Write a defaults file with ``text`` in the church folder above the service folder."""
    (folder.parent.parent / DEFAULTS_NAME).write_text(text, encoding="utf-8")


GSC = Hymnal("GSC", "GS")
TWO = (Hymnal("TWC", "TWC"), Hymnal("GS", "GS"))


class TestChooseSeveral:
    """Tests of :func:`songsheets.service.hymnal.choose` with several hymnals."""

    @pytest.mark.parametrize("value", ["TWC, GS", "twc,gs", "TWC ,GS"])
    @pytest.mark.parametrize("place", ["flag", "description", "defaults"])
    def test_a_list_gives_the_hymnals_in_order(
        self, tmp_path: Path, place: str, value: str
    ) -> None:
        """When a place lists two hymnals, choose should return both in the order written.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, value if place == "defaults" else None)

        # Act
        choice = choose(
            flag=value if place == "flag" else None,
            no_flag=False,
            described=value if place == "description" else None,
            folder=folder,
        )

        # Assert
        assert choice.hymnals == TWO
        assert choice.names == "TWC, GS"

    @pytest.mark.parametrize(
        ("flag", "described", "defaults_hymnal"),
        [("TWC, GS", None, None), (None, "TWC, GS", None), (None, None, "TWC, GSC")],
        ids=["flag", "description", "defaults"],
    )
    def test_the_defaults_file_gives_an_acronym(
        self, tmp_path: Path, flag: str | None, described: str | None, defaults_hymnal: str | None
    ) -> None:
        """When the defaults file has a hymnal-acronym line, choose should print that acronym.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, None)
        lines = ["hymnal-acronym: GSC GS"]
        if defaults_hymnal is not None:
            lines.insert(0, f"hymnal: {defaults_hymnal}")
        lorem_defaults(folder, "\n".join(lines) + "\n")

        # Act
        choice = choose(flag=flag, no_flag=False, described=described, folder=folder)

        # Assert
        assert choice.hymnals[1] == GSC
        assert choice.notes == ()

    @pytest.mark.parametrize("value", ["TWC,,GS", "TWC,", "TWC,twc", "TWC, none"])
    def test_a_faulty_list_is_refused(self, tmp_path: Path, value: str) -> None:
        """When a list has an empty place, a repeat or none, choose should raise HymnalError.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, None)

        # Act & Assert
        with pytest.raises(HymnalError):
            choose(flag=value, no_flag=False, described=None, folder=folder)

    def test_a_hymnal_named_by_code_and_by_acronym_is_named_twice(self, tmp_path: Path) -> None:
        """When a list names one hymnal by code and by acronym, choose should raise.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, None)
        lorem_defaults(folder, "hymnal-acronym: GSC GS\n")

        # Act & Assert
        with pytest.raises(HymnalError, match="named twice"):
            choose(flag="GS, GSC", no_flag=False, described=None, folder=folder)

    @pytest.mark.parametrize(
        "content", ["color: red\n", b"\xff\xfe\x00bad"], ids=["bad", "not-utf8"]
    )
    def test_an_unreadable_defaults_file_is_a_note_when_an_earlier_place_decides(
        self, tmp_path: Path, content: str | bytes
    ) -> None:
        """When the defaults file is faulty, choose should use the acronym as the code, with a note.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, None)
        path = folder.parent.parent / DEFAULTS_NAME
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")

        # Act
        choice = choose(flag="TWC, GS", no_flag=False, described=None, folder=folder)

        # Assert
        assert choice.hymnals == TWO
        assert len(choice.notes) == 1
        assert DEFAULTS_NAME in choice.notes[0]
        assert "were not read" in choice.notes[0]

    def test_no_note_when_the_numbers_are_turned_off(self, tmp_path: Path) -> None:
        """When hymnals are turned off, choose should not read the defaults file or add a note.

        Function under test: :func:`songsheets.service.hymnal.choose`
        """
        # Arrange
        folder = church(tmp_path, None)
        lorem_defaults(folder, "color: red\n")

        # Act
        by_flag = choose(flag=None, no_flag=True, described=None, folder=folder)
        by_word = choose(flag=None, no_flag=False, described="none", folder=folder)

        # Assert
        assert by_flag.notes == ()
        assert by_word.notes == ()


class TestReadDefaultsAcronyms:
    """Tests of :func:`songsheets.service.hymnal.read_defaults` for acronym lines."""

    def test_two_acronym_lines_are_read(self, tmp_path: Path) -> None:
        """When the file has two hymnal-acronym lines, read_defaults should return both.

        Function under test: :func:`songsheets.service.hymnal.read_defaults`
        """
        # Arrange
        path = tmp_path / DEFAULTS_NAME
        path.write_text("hymnal-acronym: GSC GS\nhymnal-acronym: twc TW\n", encoding="utf-8")

        # Act
        defaults = read_defaults(path)

        # Assert
        assert defaults.acronyms == (GSC, Hymnal("TWC", "TW"))

    @pytest.mark.parametrize(
        ("text", "line"),
        [
            ("hymnal-acronym: GSC\n", 1),
            ("hymnal-acronym: GSC GS X\n", 1),
            ("hymnal-acronym: GSC G-S\n", 1),
            ("hymnal-acronym: GSC GS\nhymnal-acronym: GSC GX\n", 2),
            ("hymnal-acronym: GSC GS\nhymnal-acronym: TWC GSC\n", 2),
            ("hymnal-acronym: GSC GS\nhymnal-acronym: GS TWC\n", 2),
        ],
        ids=["one word", "three words", "bad acronym", "same code", "acronym is a code", "reused"],
    )
    def test_a_faulty_acronym_line_is_refused_with_its_number(
        self, tmp_path: Path, text: str, line: int
    ) -> None:
        """When an acronym line is faulty, read_defaults should raise naming the line.

        Function under test: :func:`songsheets.service.hymnal.read_defaults`
        """
        # Arrange
        path = tmp_path / DEFAULTS_NAME
        path.write_text(text, encoding="utf-8")

        # Act & Assert
        with pytest.raises(HymnalError, match=rf"line {line}\b"):
            read_defaults(path)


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
