"""Unit tests for the header editing in songsheets.chordpro (`sheets meta` spec section 4)."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from songsheets.chordpro import (
    ChordProError,
    HeaderEdit,
    check_value,
    header_lines,
    parse_hymnal_line,
    read,
    set_header,
    set_hymnal,
)


class TestCheckValue:
    """Tests of :func:`songsheets.chordpro.check_value`."""

    @pytest.mark.parametrize("value", ["Lorem\nIpsum", " Lorem", "Lorem ", "Lorem } Ipsum"])
    def test_a_value_that_would_not_read_back_is_refused(self, value: str) -> None:
        """When a value has a line break, padding or a bare brace, check_value should raise.

        Function under test: :func:`songsheets.chordpro.check_value`
        """
        # Arrange
        what = "the copyright"

        # Act / Assert
        with pytest.raises(ChordProError, match="the copyright"):
            check_value(what, "copyright", value)

    def test_a_brace_before_a_bracket_pair_is_refused(self) -> None:
        """When a ``}`` comes before a ``]`` that no ``[`` opened, check_value should raise.

        Function under test: :func:`songsheets.chordpro.check_value`
        """
        # Arrange
        value = "Lorem} ipsum] dolor"

        # Act / Assert
        with pytest.raises(ChordProError, match="the copyright"):
            check_value("the copyright", "copyright", value)

    def test_a_brace_inside_square_brackets_is_accepted(self) -> None:
        """When a ``}`` sits inside square brackets, check_value should accept the value.

        Function under test: :func:`songsheets.chordpro.check_value`
        """
        # Arrange
        value = "Lorem [*}] Ipsum"

        # Act
        result = check_value("the copyright", "copyright", value)  # type: ignore[func-returns-value]

        # Assert
        assert result is None


class TestHeaderLines:
    """Tests of :func:`songsheets.chordpro.header_lines`."""

    def test_each_header_field_is_given_its_line(self) -> None:
        """When a source has header lines, header_lines should give each field's line number.

        Function under test: :func:`songsheets.chordpro.header_lines`
        """
        # Arrange
        text = (
            "{title: Lorem}\n"
            "# a note\n"
            "{ccli: 1234}\n"
            "{key: G}\n"
            "\n"
            "{start_of_verse}\n"
            "Lorem ipsum\n"
            "{end_of_verse}\n"
            "\n"
            "{key: A}\n"
            "{start_of_chorus}\n"
            "Dolor sit\n"
            "{end_of_chorus}\n"
        )

        # Act
        lines = header_lines(text)

        # Assert
        assert lines == {"title": 1, "ccli": 3, "key": 4}

    def test_a_meta_ccli_line_and_mixed_line_endings_count_as_read_counts(self) -> None:
        """When lines end in CR, CRLF and LF, header_lines should number them as read does.

        A commented ``#{copyright}`` line is not the copyright's line.

        Function under test: :func:`songsheets.chordpro.header_lines`
        """
        # Arrange
        text = "{title: Lorem}\r#{copyright: Ipsum}\r\n  {meta: ccli 99}\n{composer: Dolor}"

        # Act
        lines = header_lines(text)

        # Assert
        assert lines == {"title": 1, "ccli": 3, "composer": 4}

    def test_a_text_that_does_not_read_is_refused(self) -> None:
        """When the text is not a song source, header_lines should raise the reader's error.

        Function under test: :func:`songsheets.chordpro.header_lines`
        """
        # Arrange
        text = "{title: Lorem}\n{start_of_verse}\nLorem\n"

        # Act / Assert
        with pytest.raises(ChordProError, match="line 2"):
            header_lines(text)


_BOM = chr(0xFEFF)

_BODY = "\n{start_of_verse}\nLorem ipsum\n{end_of_verse}\n"


class TestSetHeader:
    """Tests of :func:`songsheets.chordpro.set_header`."""

    def test_only_the_changed_line_differs(self) -> None:
        """When ccli alone changes, set_header should leave every other byte the same.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}\r\n# kept\r\n{meta: ccli 7654321}\r\n\r\n{key: G}\n" + _BODY

        # Act
        edit = set_header(text, {"ccli": "1234567"}, add_missing=True)

        # Assert
        assert edit == HeaderEdit(
            text=text.replace("7654321", "1234567"), changed=("ccli",), added=(), missing=()
        )

    def test_the_short_form_is_written_long_and_indent_and_trailing_spaces_kept(self) -> None:
        """When ccli is short, indented and trailed by spaces, set_header should write it long.

        The indent and the trailing spaces are kept: the line is ``{meta: ccli N}`` between them.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}\n  {ccli: 1}  \n" + _BODY

        # Act
        edit = set_header(text, {"ccli": "2"}, add_missing=True)

        # Assert
        assert edit.text == "{title: Lorem}\n  {meta: ccli 2}  \n" + _BODY

    def test_a_line_already_holding_the_value_is_left_as_written(self) -> None:
        """When the value is already there, set_header should change nothing.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}\n{ccli: 1234567}\n" + _BODY

        # Act
        edit = set_header(text, {"ccli": "1234567"}, add_missing=True)

        # Assert
        assert edit == HeaderEdit(text=text, changed=(), added=(), missing=())

    def test_a_commented_line_is_not_changed(self) -> None:
        """When a ``#{copyright}`` comment is the only copyright, set_header should add one.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}\n#{copyright: Old}\n" + _BODY

        # Act
        edit = set_header(text, {"copyright": "Ipsum"}, add_missing=True)

        # Assert
        assert edit.text == "{title: Lorem}\n{copyright: Ipsum}\n#{copyright: Old}\n" + _BODY
        assert edit.added == ("copyright",)

    def test_two_fields_are_added_in_house_order_after_the_title(self) -> None:
        """When composer and copyright are both missing, set_header should add both after the title.

        Composer goes first, as in the house header order.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}\n{key: G}\n" + _BODY

        # Act
        edit = set_header(text, {"copyright": "Ipsum", "composer": "Dolor"}, add_missing=True)

        # Assert
        assert edit.text == (
            "{title: Lorem}\n{composer: Dolor}\n{copyright: Ipsum}\n{key: G}\n" + _BODY
        )
        assert edit.added == ("composer", "copyright")

    def test_with_no_earlier_field_the_line_goes_before_the_next_one(self) -> None:
        """When no field before ccli is there, set_header should put it before the key line.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{x_slides: 2}\n{key: G}\n" + _BODY

        # Act
        edit = set_header(text, {"ccli": "5"}, add_missing=True)

        # Assert
        assert edit.text == "{x_slides: 2}\n{meta: ccli 5}\n{key: G}\n" + _BODY

    def test_with_no_header_field_the_line_goes_first_after_the_byte_order_mark(self) -> None:
        """When the file has no header field, set_header should put the new line first.

        A byte order mark stays the file's first character.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = _BOM + "{start_of_verse}\r\nLorem\r\n{end_of_verse}\r\n"

        # Act
        edit = set_header(text, {"composer": "Dolor"}, add_missing=True)

        # Assert
        rest = "{start_of_verse}\r\nLorem\r\n{end_of_verse}\r\n"
        assert edit.text == _BOM + "{composer: Dolor}\r\n" + rest

    def test_a_change_and_an_add_in_one_call(self) -> None:
        """When ccli changes and composer is missing, set_header should do both in one call.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}\n{meta: ccli 1}\n{key: G}\n" + _BODY

        # Act
        edit = set_header(text, {"composer": "Dolor", "ccli": "2"}, add_missing=True)

        # Assert
        assert edit == HeaderEdit(
            text="{title: Lorem}\n{composer: Dolor}\n{meta: ccli 2}\n{key: G}\n" + _BODY,
            changed=("ccli",),
            added=("composer",),
            missing=(),
        )

    def test_a_file_whose_first_line_ends_in_cr_gets_a_cr_line(self) -> None:
        """When the first line ending is a CR, set_header should end the new line with a CR.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}\r{key: G}\r"

        # Act
        edit = set_header(text, {"ccli": "5"}, add_missing=True)

        # Assert
        assert edit.text == "{title: Lorem}\r{meta: ccli 5}\r{key: G}\r"

    def test_a_byte_order_mark_stays_first_when_the_line_goes_before_a_later_field(self) -> None:
        """When the new line goes before a first-line field, set_header should keep the mark first.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = _BOM + "{key: G}\n" + _BODY

        # Act
        edit = set_header(text, {"ccli": "5"}, add_missing=True)

        # Assert
        assert edit.text == _BOM + "{meta: ccli 5}\n{key: G}\n" + _BODY

    def test_several_leading_byte_order_marks_all_stay_first(self) -> None:
        """When a file starts with two byte order marks, set_header should keep both first.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = _BOM + _BOM + "{key: G}\n" + _BODY

        # Act
        edit = set_header(text, {"ccli": "5"}, add_missing=True)

        # Assert
        assert edit.text == _BOM + _BOM + "{meta: ccli 5}\n{key: G}\n" + _BODY

    def test_a_last_line_with_no_ending_gets_one_before_the_new_line(self) -> None:
        """When the field before is on a last line with no ending, set_header should end it first.

        The new line is added after the ending it gives that line.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}"

        # Act
        edit = set_header(text, {"composer": "Dolor"}, add_missing=True)

        # Assert
        assert edit.text == "{title: Lorem}\n{composer: Dolor}\n"

    def test_without_add_missing_a_missing_field_is_reported(self) -> None:
        """When add_missing is false, set_header should change what is there and name the rest.

        A field with no line is listed as missing and not added.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}\n{copyright: Old}\n" + _BODY

        # Act
        edit = set_header(text, {"ccli": "5", "copyright": "Ipsum"}, add_missing=False)

        # Assert
        assert edit == HeaderEdit(
            text="{title: Lorem}\n{copyright: Ipsum}\n" + _BODY,
            changed=("copyright",),
            added=(),
            missing=("ccli",),
        )

    @pytest.mark.parametrize("separator", [chr(0x2028), chr(0x85)])
    def test_a_unicode_line_separator_does_not_split_a_line(self, separator: str) -> None:
        """When a value holds a Unicode line separator, set_header should keep it on its line.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = f"{{title: Lorem{separator}Ipsum}}\n{{copyright: Old}}\n" + _BODY

        # Act
        edit = set_header(text, {"copyright": "New"}, add_missing=True)

        # Assert
        assert edit.text == f"{{title: Lorem{separator}Ipsum}}\n{{copyright: New}}\n" + _BODY

    def test_a_text_that_does_not_read_is_refused(self) -> None:
        """When the text is not a song source, set_header should raise the reader's error.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}\n{title: Ipsum}\n"

        # Act / Assert
        with pytest.raises(ChordProError, match="line 2"):
            set_header(text, {"ccli": "1"}, add_missing=True)

    def test_a_field_it_does_not_set_is_refused(self) -> None:
        """When asked to set the title, set_header should raise ValueError.

        Function under test: :func:`songsheets.chordpro.set_header`
        """
        # Arrange
        text = "{title: Lorem}\n"

        # Act / Assert
        with pytest.raises(ValueError, match="title"):
            set_header(text, {"title": "Ipsum"}, add_missing=True)


class TestParseHymnalLine:
    """Tests of :func:`songsheets.chordpro.parse_hymnal_line`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("{meta: hymnal TWC 77}", ("TWC", "77")),
            ("  {Meta : HYMNAL twc  7 }  ", ("twc", "7")),
            ("{meta: hymnal TWC 7x}", ("TWC", "7x")),
            ("{title: Lorem}", None),
            ("{meta: ccli 1234}", None),
            ("# {meta: hymnal TWC 77}", None),
        ],
    )
    def test_a_hymnal_line_gives_its_code_and_number_and_others_give_none(
        self, text: str, expected: tuple[str, str] | None
    ) -> None:
        """When given a line, parse_hymnal_line should return its code and number or None.

        Function under test: :func:`songsheets.chordpro.parse_hymnal_line`
        """
        # Act
        found = parse_hymnal_line(text)

        # Assert
        assert found == expected

    @pytest.mark.parametrize(
        "text", ["{meta: hymnal}", "{meta: hymnal TWC}", "{meta: hymnal A 1 2}"]
    )
    def test_a_hymnal_line_without_a_code_and_a_number_is_refused(self, text: str) -> None:
        """When a hymnal line lacks the code or the number, parse_hymnal_line should refuse it.

        Function under test: :func:`songsheets.chordpro.parse_hymnal_line`
        """
        # Act / Assert
        with pytest.raises(ChordProError, match=r"write it as \{meta: hymnal CODE number\}"):
            parse_hymnal_line(text)


class TestSetHymnal:
    """Tests of :func:`songsheets.chordpro.set_hymnal`."""

    def test_a_line_that_stands_after_a_section_is_changed(self) -> None:
        """When the code's line follows a section, set_hymnal should change its number.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        text = (
            "{title: Lorem}\n{start_of_verse}\nLorem ipsum\n{end_of_verse}\n{meta: hymnal TWC 7}\n"
        )

        # Act
        edit = set_hymnal(text, "TWC", "77", add_missing=True)

        # Assert
        assert edit.text == text.replace("TWC 7}", "TWC 77}")
        assert (edit.changed, edit.added, edit.missing) == (("hymnal",), (), ())

    @pytest.mark.parametrize(
        "replace",
        [
            pytest.param(lambda directive: directive + "\n{x_lorem: ipsum}", id="an added line"),
            pytest.param(lambda directive: directive.replace("77", "99"), id="another number"),
        ],
    )
    def test_an_edit_that_would_change_more_than_the_hymnal_line_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, replace: Callable[[str], str]
    ) -> None:
        """When the rewritten line would change more than the hymnal line, set_hymnal should raise.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        text = "{title: Lorem}\n{meta: hymnal TWC 7}\n"
        monkeypatch.setattr(
            "songsheets.chordpro._replace_directive", lambda _content, directive: replace(directive)
        )

        # Act / Assert
        with pytest.raises(ChordProError, match="would change more than the hymnal line"):
            set_hymnal(text, "TWC", "77", add_missing=True)

    @pytest.mark.parametrize("written", ["TWC", "twc", "Twc"])
    def test_the_line_of_that_code_is_changed_in_any_letter_case(self, written: str) -> None:
        """When the code's line is in any letter case, set_hymnal should rewrite its number.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        text = f"{{title: Lorem}}\n{{meta: hymnal {written} 7}}\n"

        # Act
        edit = set_hymnal(text, "TWC", "77", add_missing=True)

        # Assert
        assert edit.text == "{title: Lorem}\n{meta: hymnal TWC 77}\n"
        assert (edit.changed, edit.added, edit.missing) == (("hymnal",), (), ())

    def test_another_hymnals_line_is_kept(self) -> None:
        """When a song is in two hymnals, set_hymnal should change only the one named.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        text = "{title: Lorem}\n{meta: hymnal ABC 5}\n{meta: hymnal TWC 7}\n"

        # Act
        edit = set_hymnal(text, "TWC", "77", add_missing=True)

        # Assert
        assert edit.text == "{title: Lorem}\n{meta: hymnal ABC 5}\n{meta: hymnal TWC 77}\n"

    def test_spacing_line_endings_and_byte_order_mark_are_kept(self) -> None:
        """When the line has spacing, CRLF endings and a mark, set_hymnal should keep them.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        mark = chr(0xFEFF)
        text = f"{mark}{{title: Lorem}}\r\n  {{meta: hymnal TWC 7}}  \r\n{{key: G}}\r\n"

        # Act
        edit = set_hymnal(text, "TWC", "77", add_missing=True)

        # Assert
        assert (
            edit.text == f"{mark}{{title: Lorem}}\r\n  {{meta: hymnal TWC 77}}  \r\n{{key: G}}\r\n"
        )

    def test_a_new_line_goes_after_the_last_header_line(self) -> None:
        """When the song has no line for the code, set_hymnal should add one after the header.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        text = "{title: Lorem}\n{key: G}\n\n{start_of_verse}\nLorem\n{end_of_verse}\n"

        # Act
        edit = set_hymnal(text, "TWC", "77", add_missing=True)

        # Assert
        assert edit.text == (
            "{title: Lorem}\n{key: G}\n{meta: hymnal TWC 77}\n\n"
            "{start_of_verse}\nLorem\n{end_of_verse}\n"
        )
        assert (edit.changed, edit.added, edit.missing) == ((), ("hymnal",), ())

    def test_a_new_line_goes_after_the_last_hymnal_line(self) -> None:
        """When the song holds another hymnal's line last, set_hymnal should add after it.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        text = "{title: Lorem}\n{meta: hymnal ABC 5}\n{key: G}\n"

        # Act
        edit = set_hymnal(text, "TWC", "77", add_missing=True)

        # Assert
        assert (
            edit.text == "{title: Lorem}\n{meta: hymnal ABC 5}\n{key: G}\n{meta: hymnal TWC 77}\n"
        )

    @pytest.mark.parametrize(
        "text",
        [
            pytest.param("[G]Lorem ipsum\nDolor sit\n", id="no header lines"),
            pytest.param("{start_of_verse}\nLorem\n{end_of_verse}\n", id="a section on line 1"),
            pytest.param("# Lorem\n{start_of_verse}\nLorem\n{end_of_verse}\n", id="a comment"),
            pytest.param(
                "{comment: Lorem}\n{start_of_verse}\nLorem\n{end_of_verse}\n", id="a note"
            ),
        ],
    )
    def test_a_new_line_in_a_song_with_no_header_goes_first(self, text: str) -> None:
        """When the song has no header line, set_hymnal should add the line first in the file.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange & Act
        edit = set_hymnal(text, "TWC", "77", add_missing=True)

        # Assert
        assert edit.text == f"{{meta: hymnal TWC 77}}\n{text}"
        assert (edit.changed, edit.added, edit.missing) == ((), ("hymnal",), ())

    def test_a_new_line_keeps_the_byte_order_mark_first(self) -> None:
        """When the song starts with a byte order mark, a new first line should come after it.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        mark = chr(0xFEFF)
        text = f"{mark}{{start_of_verse}}\r\nLorem\r\n{{end_of_verse}}\r\n"

        # Act
        edit = set_hymnal(text, "TWC", "77", add_missing=True)

        # Assert
        assert (
            edit.text == f"{mark}{{meta: hymnal TWC 77}}\r\n{{start_of_verse}}\r\nLorem\r\n"
            f"{{end_of_verse}}\r\n"
        )

    def test_a_new_line_after_the_header_of_a_song_with_a_byte_order_mark(self) -> None:
        """When a marked song has a header, the new line should follow it, in its line ending.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        mark = chr(0xFEFF)
        text = f"{mark}{{title: Lorem}}\r\n{{key: G}}\r\n"

        # Act
        edit = set_hymnal(text, "TWC", "77", add_missing=True)

        # Assert
        assert edit.text == f"{mark}{{title: Lorem}}\r\n{{key: G}}\r\n{{meta: hymnal TWC 77}}\r\n"

    def test_a_missing_line_is_reported_when_not_to_be_added(self) -> None:
        """When add_missing is false and there is no line, set_hymnal should list it missing.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        text = "{title: Lorem}\n"

        # Act
        edit = set_hymnal(text, "TWC", "77", add_missing=False)

        # Assert
        assert edit == HeaderEdit(text=text, changed=(), added=(), missing=("hymnal",))

    def test_the_same_number_changes_nothing(self) -> None:
        """When the line already holds the number, set_hymnal should leave the text as written.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        text = "{title: Lorem}\n{meta:hymnal twc 77}\n"

        # Act
        edit = set_hymnal(text, "TWC", "77", add_missing=True)

        # Assert
        assert edit == HeaderEdit(text=text, changed=(), added=(), missing=())

    def test_two_lines_for_the_code_are_refused(self) -> None:
        """When two lines are for the code, set_hymnal should raise, as song_number does.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        text = "{title: Lorem}\n{meta: hymnal TWC 7}\n{meta: hymnal twc 8}\n"

        # Act / Assert
        with pytest.raises(ChordProError, match="second"):
            set_hymnal(text, "TWC", "77", add_missing=True)

    @pytest.mark.parametrize("line", ["{meta: hymnal TWC}", "{meta: hymnal ABC 5 6}"])
    def test_a_hymnal_line_of_the_wrong_shape_is_refused(self, line: str) -> None:
        """When a hymnal line is not CODE number, set_hymnal should raise, as song_number does.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        text = f"{{title: Lorem}}\n{line}\n"

        # Act / Assert
        with pytest.raises(ChordProError, match="CODE number"):
            set_hymnal(text, "TWC", "77", add_missing=True)

    def test_a_number_that_is_not_whole_is_refused(self) -> None:
        """When the code's line holds a number with a letter, set_hymnal should raise.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        text = "{title: Lorem}\n{meta: hymnal TWC 7a}\n"

        # Act / Assert
        with pytest.raises(ChordProError, match="whole number"):
            set_hymnal(text, "TWC", "77", add_missing=True)

    def test_a_commented_line_is_not_a_hymnal_line(self) -> None:
        """When the only line is commented out, set_hymnal should add a new one.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        text = "{title: Lorem}\n# {meta: hymnal TWC 7}\n"

        # Act
        edit = set_hymnal(text, "TWC", "77", add_missing=True)

        # Assert
        assert edit.text == "{title: Lorem}\n{meta: hymnal TWC 77}\n# {meta: hymnal TWC 7}\n"

    def test_everything_else_in_the_song_reads_the_same(self) -> None:
        """When the hymnal line is set, set_hymnal should leave the rest of the song as read.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        text = (
            "{title: Lorem}\n{meta: hymnal TWC 7}\n{x_other: a}\n{key: G}\n\n"
            "{start_of_verse}\n[G]Lorem\n{end_of_verse}\n"
        )
        before = read(text)

        # Act
        edit = set_hymnal(text, "TWC", "77", add_missing=True)

        # Assert
        after = read(edit.text)
        assert after.body == before.body
        assert [extra.text for extra in after.extras] == [
            "{meta: hymnal TWC 77}",
            "{x_other: a}",
        ]

    def test_a_new_line_stays_in_the_header_when_a_hymnal_line_follows_a_section(self) -> None:
        """When another hymnal's line comes after a section, set_hymnal should add in the header.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        text = (
            "{title: Lorem}\n{start_of_verse}\nLorem\n{end_of_verse}\n"
            "{meta: hymnal ABC 5}\n{start_of_verse}\nIpsum\n{end_of_verse}\n"
        )

        # Act
        edit = set_hymnal(text, "TWC", "77", add_missing=True)

        # Assert
        assert edit.text.startswith("{title: Lorem}\n{meta: hymnal TWC 77}\n{start_of_verse}\n")
        assert edit.text.count("{meta: hymnal") == 2

    def test_the_directive_name_may_be_in_any_letter_case(self) -> None:
        """When the line is written ``{META: Hymnal ...}``, set_hymnal should change that line.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        text = "{title: Lorem}\n{META: Hymnal twc 7}\n"

        # Act
        edit = set_hymnal(text, "TWC", "77", add_missing=True)

        # Assert
        assert edit.text == "{title: Lorem}\n{meta: hymnal TWC 77}\n"

    def test_a_new_line_goes_after_a_hymnal_line_that_is_the_last_header_line(self) -> None:
        """When another hymnal's line ends the header, set_hymnal should add right after it.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        text = "{title: Lorem}\n{meta: hymnal ABC 5}\n\n{start_of_verse}\nLorem\n{end_of_verse}\n"

        # Act
        edit = set_hymnal(text, "TWC", "77", add_missing=True)

        # Assert
        assert edit.text.startswith(
            "{title: Lorem}\n{meta: hymnal ABC 5}\n{meta: hymnal TWC 77}\n\n"
        )

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("{title: Lorem}\n{key: G}", "{title: Lorem}\n{key: G}\n{meta: hymnal TWC 77}\n"),
            (
                "{title: Lorem}\r\n{key: G}\r\n",
                "{title: Lorem}\r\n{key: G}\r\n{meta: hymnal TWC 77}\r\n",
            ),
        ],
    )
    def test_a_new_line_takes_the_file_s_ending(self, text: str, expected: str) -> None:
        """When the file has no final newline, or CRLF endings, set_hymnal should add cleanly.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Act
        edit = set_hymnal(text, "TWC", "77", add_missing=True)

        # Assert
        assert edit.text == expected

    def test_a_hymnal_line_inside_a_section_is_left_alone(self) -> None:
        """When a section holds a hymnal-shaped line, set_hymnal should not treat it as a line.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        text = "{title: Lorem}\n{start_of_verse}\n{meta: hymnal TWC 7}\nLorem\n{end_of_verse}\n"

        # Act
        edit = set_hymnal(text, "TWC", "77", add_missing=True)

        # Assert
        assert edit.text == (
            "{title: Lorem}\n{meta: hymnal TWC 77}\n"
            "{start_of_verse}\n{meta: hymnal TWC 7}\nLorem\n{end_of_verse}\n"
        )

    def test_a_wrong_shape_is_refused_with_its_line_number(self) -> None:
        """When a hymnal line has the wrong shape, set_hymnal's message should give its line.

        Function under test: :func:`songsheets.chordpro.set_hymnal`
        """
        # Arrange
        text = "{title: Lorem}\n\n{meta: hymnal TWC}\n"

        # Act / Assert
        with pytest.raises(ChordProError, match=r"^line 3: "):
            set_hymnal(text, "TWC", "77", add_missing=True)
