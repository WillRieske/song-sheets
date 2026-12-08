"""Unit tests for :mod:`songsheets.importers.result`."""

import pytest

from songsheets.chordpro import Line, LineKind, Section, SectionKind, Song
from songsheets.importers.result import Note, NoteKind, NoteList, SongImportError, checked_song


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
