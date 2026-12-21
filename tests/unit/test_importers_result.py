"""Unit tests for :mod:`songsheets.importers.result`."""

import pytest

from songsheets.chordpro import Extra, Line, LineKind, Section, SectionKind, Song
from songsheets.importers.ccli import CcliLine
from songsheets.importers.result import (
    ImportOptions,
    Note,
    NoteKind,
    NoteList,
    SongImportError,
    SourceKind,
    checked_song,
    place_of,
)


class TestNote:
    """Tests of :class:`songsheets.importers.result.Note`."""

    def test_prints_its_kind_first(self) -> None:
        """When a note is printed, it should start with its kind.

        Function under test: :meth:`songsheets.importers.result.Note.__str__`
        """
        # Arrange
        note = Note(NoteKind.LEFT_OUT, "line 4: CCLI line not read")

        # Act
        text = str(note)

        # Assert
        assert text == "left out: line 4: CCLI line not read"


class TestImportOptionsSheetKind:
    """Tests of the ``sheet_kind`` check of :class:`songsheets.importers.result.ImportOptions`."""

    def test_a_kind_that_is_not_a_lyrics_sheet_is_refused(self) -> None:
        """When sheet_kind is a chart kind, making ImportOptions should raise ValueError.

        Function under test: :class:`songsheets.importers.result.ImportOptions`
        """
        # Act / Assert
        with pytest.raises(ValueError, match="sheet_kind"):
            ImportOptions(sheet_kind=SourceKind.HOUSE_CHART)

    @pytest.mark.parametrize("kind", [None, SourceKind.SLIDE_SHEET, SourceKind.CONGREGATION_SHEET])
    def test_a_lyrics_sheet_kind_or_none_is_accepted(self, kind: SourceKind | None) -> None:
        """When sheet_kind is a lyrics sheet kind or None, ImportOptions should keep it.

        Function under test: :class:`songsheets.importers.result.ImportOptions`
        """
        # Act
        options = ImportOptions(sheet_kind=kind)

        # Assert
        assert options.sheet_kind is kind


class TestLicenseNumberIsNotPrinted:
    """Tests that a church's license number never shows in a repr."""

    def test_import_options_do_not_show_the_license(self) -> None:
        """When ImportOptions are printed, the license number should not appear.

        Function under test: :class:`songsheets.importers.result.ImportOptions`
        """
        # Arrange
        options = ImportOptions(numbers_key="G", ccli_license="0012345")

        # Act
        text = repr(options)

        # Assert
        assert "0012345" not in text

    def test_a_ccli_line_does_not_show_its_license(self) -> None:
        """When a CcliLine is printed, the license number should not appear.

        Function under test: :class:`songsheets.importers.ccli.CcliLine`
        """
        # Arrange
        line = CcliLine("0000000", "0000 Lorem", None, "0012345")

        # Act
        text = repr(line)

        # Assert
        assert "0012345" not in text


class TestNoteList:
    """Tests of :class:`songsheets.importers.result.NoteList`."""

    def test_keeps_notes_in_the_order_made(self) -> None:
        """When notes of each kind are added, all should give them back in that order.

        Function under test: :meth:`songsheets.importers.result.NoteList.all`
        """
        # Arrange
        notes = NoteList()

        # Act
        notes.changed("one")
        notes.guessed("two")
        notes.left_out("three")

        # Assert
        assert notes.all() == (
            Note(NoteKind.CHANGED, "one"),
            Note(NoteKind.GUESSED, "two"),
            Note(NoteKind.LEFT_OUT, "three"),
        )


class TestCheckedSong:
    """Tests of :func:`songsheets.importers.result.checked_song`."""

    def test_a_song_that_writes_and_reads_back_is_returned(self) -> None:
        """When a song writes and reads back the same, checked_song should return it.

        Function under test: :func:`songsheets.importers.result.checked_song`
        """
        # Arrange
        song = Song(
            title="Lorem",
            key="G",
            body=(Section(SectionKind.VERSE, "Verse 1", (Line(LineKind.LYRIC, "Lorem"),)),),
        )

        # Act
        found = checked_song(song)

        # Assert
        assert found is song

    def test_a_song_chordpro_refuses_is_an_import_error(self) -> None:
        """When chordpro.write refuses the song, checked_song should raise SongImportError.

        Function under test: :func:`songsheets.importers.result.checked_song`
        """
        # Arrange
        song = Song(title="Lorem {ipsum}")

        # Act & Assert
        with pytest.raises(SongImportError, match="could not be written"):
            checked_song(song)

    def test_the_error_for_a_bracket_in_a_lyric_names_the_place_and_not_the_words(self) -> None:
        """When a lyric holds a bracket, the error should name the section, line and kind only.

        Function under test: :func:`songsheets.importers.result.checked_song`
        """
        # Arrange
        song = Song(
            title="Lorem",
            body=(
                Section(
                    SectionKind.VERSE,
                    "Verse 1",
                    (Line(LineKind.LYRIC, "Dolor"), Line(LineKind.LYRIC, "Ipsum [sit] amet")),
                ),
            ),
        )

        # Act
        with pytest.raises(SongImportError) as caught:
            checked_song(song)

        # Assert
        message = str(caught.value)
        assert "Verse 1, line 2" in message
        assert "square bracket" in message
        assert not {"Ipsum", "sit", "amet", "Dolor", "Lorem"} & set(message.split())

    @pytest.mark.parametrize(
        ("song", "place"),
        [
            (Song(title="Lorem}ipsum"), "title"),
            (Song(title="Lorem", composer="Dolor Sit}"), "composer"),
            (Song(title="Lorem", copyright="Dolor {sit}"), "copyright"),
        ],
    )
    def test_the_error_for_a_brace_in_a_header_value_names_the_field_only(
        self, song: Song, place: str
    ) -> None:
        """When a header value holds a brace, the error should name the field, not its value.

        Function under test: :func:`songsheets.importers.result.checked_song`
        """
        # Arrange
        words = {"Lorem}ipsum", "Dolor", "Sit}", "{sit}", "Lorem", "ipsum", "sit"}

        # Act
        with pytest.raises(SongImportError) as caught:
            checked_song(song)

        # Assert
        message = str(caught.value)
        assert f"the {place} line" in message
        assert "curly brace" in message
        assert not words & set(message.split())

    def test_the_error_for_a_bracket_in_a_cue_names_the_section_and_line(self) -> None:
        """When a comment line holds a brace, the error should name its section and line.

        Function under test: :func:`songsheets.importers.result.checked_song`
        """
        # Arrange
        song = Song(
            body=(
                Section(
                    SectionKind.CHORUS,
                    "Chorus",
                    (Line(LineKind.COMMENT, text="Lorem } ipsum"),),
                ),
            ),
        )

        # Act
        with pytest.raises(SongImportError) as caught:
            checked_song(song)

        # Assert
        message = str(caught.value)
        assert "Chorus, line 1" in message
        assert "curly brace" in message
        assert "Lorem" not in message
        assert "ipsum" not in message

    def test_a_song_that_writes_but_reads_back_changed_is_an_import_error(self) -> None:
        """When a song writes but would read back changed, checked_song should refuse it.

        Function under test: :func:`songsheets.importers.result.checked_song`
        """
        # Arrange
        song = Song(
            title="Lorem",
            body=(Section(SectionKind.VERSE, "Verse 1", (Line(LineKind.LYRIC, "Lorem"),)),),
            extras=(Extra("{x_note: Lorem}", 5),),
        )

        # Act & Assert
        with pytest.raises(SongImportError, match="would not read back"):
            checked_song(song)


class TestPlaceOf:
    """Tests of :func:`songsheets.importers.result.place_of`."""

    @pytest.mark.parametrize("label", ["Chorus", "Verse 1", "Pre-Chorus", "Chorus 2*", "Ending"])
    def test_a_house_label_is_printed_in_full(self, label: str) -> None:
        """When the label is a house label, place_of should print it before the line number.

        Function under test: :func:`songsheets.importers.result.place_of`
        """
        # Act
        found = place_of(label, 6)

        # Assert
        assert found == f"{label}, line 6"

    @pytest.mark.parametrize("label", ["Lorem ipsum dolor", "Turn", "Verse of lorem ipsum"])
    def test_an_unknown_label_is_never_printed(self, label: str) -> None:
        """When the label is not a house label, place_of should name the line alone.

        Function under test: :func:`songsheets.importers.result.place_of`
        """
        # Act
        found = place_of(label, 6)

        # Assert
        assert found == "line 6"

    def test_an_unknown_label_with_a_section_number_names_the_section_by_number(self) -> None:
        """When the line counts within its section, place_of should name the section by number.

        Function under test: :func:`songsheets.importers.result.place_of`
        """
        # Act
        found = place_of("Lorem ipsum", 2, section=3)

        # Assert
        assert found == "section 3, line 2"

    def test_no_label_names_the_line_alone(self) -> None:
        """When there is no section, place_of should name the line alone.

        Function under test: :func:`songsheets.importers.result.place_of`
        """
        # Act
        found = place_of(None, 4)

        # Assert
        assert found == "line 4"
