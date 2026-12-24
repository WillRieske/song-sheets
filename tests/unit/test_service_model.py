"""Unit tests for songsheets.service.model (design section 4.4). Lorem Ipsum names only."""

from __future__ import annotations

from datetime import date

import pytest

from songsheets.chords import KEYS, Key, parse_key
from songsheets.service.model import (
    Reading,
    Service,
    ServiceError,
    ServiceSection,
    SongEntry,
    minor_key_problem,
)


def keys_of(*texts: str) -> tuple[Key, ...]:
    """Return the keys a service line writes as ``texts``."""
    return tuple(parse_key(text) for text in texts)


def song(number: int, keys: tuple[str, ...] = ("G",), capo: int | None = None) -> SongEntry:
    """Return song ``number`` of a service, on line ``number``, in ``keys``."""
    return SongEntry(
        line=number, number=number, name=f"Lorem {number}", keys=keys_of(*keys), capo=capo
    )


class TestServiceError:
    """Tests of :class:`songsheets.service.model.ServiceError`."""

    def test_message_lists_each_problem(self) -> None:
        """When made from two problems, ServiceError should keep both and list one per line.

        Function under test: :class:`songsheets.service.model.ServiceError`
        """
        # Arrange
        problems = ("line 2: lorem", "line 5: ipsum")

        # Act
        error = ServiceError(problems)

        # Assert
        assert error.problems == problems
        assert str(error) == "line 2: lorem\nline 5: ipsum"


class TestReadingName:
    """Tests of :attr:`songsheets.service.model.Reading.name`."""

    def test_reference_then_translation(self) -> None:
        """When a reading is named, name should give the reference, a space, the translation.

        Function under test: :attr:`songsheets.service.model.Reading.name`
        """
        # Arrange
        reading = Reading("Psalm 1:1-2", "ESV", text="Lorem ipsum.")

        # Act
        name = reading.name

        # Assert
        assert name == "Psalm 1:1-2 ESV"


class TestChartKeys:
    """Tests of :attr:`songsheets.service.model.SongEntry.chart_keys`."""

    @pytest.mark.parametrize(
        ("keys", "capo", "expected"),
        [
            pytest.param(("D",), None, ("D",), id="no capo: the service key"),
            pytest.param(("D", "E"), None, ("D", "E"), id="no capo: both keys"),
            pytest.param(("Bb",), 3, ("G",), id="key Bb, capo 3: a G chart"),
            pytest.param(("C",), 1, ("B",), id="below C wraps to B"),
            pytest.param(("A",), 3, ("F#",), id="F# before Gb, the KEYS order"),
            pytest.param(("Bb", "C"), 3, ("G", "A"), id="a key change moves both keys"),
            pytest.param(("Eb",), 1, ("D",), id="Eb, capo 1: D"),
            pytest.param(("Em",), None, ("G",), id="a minor key: its relative major"),
            pytest.param(("Em",), 2, ("F",), id="key Em, capo 2: an F chart"),
            pytest.param(("Em", "F#m"), 2, ("F", "G"), id="a minor key change with a capo"),
        ],
    )
    def test_chart_keys(
        self, keys: tuple[str, ...], capo: int | None, expected: tuple[str, ...]
    ) -> None:
        """When a song has a capo, chart_keys should be the service keys that many steps lower.

        Function under test: :attr:`songsheets.service.model.SongEntry.chart_keys`
        """
        # Arrange
        entry = song(1, keys=keys, capo=capo)

        # Act
        chart_keys = entry.chart_keys

        # Assert
        assert chart_keys == expected

    @pytest.mark.parametrize("key", KEYS)
    def test_every_key_and_fret_gives_an_accepted_key(self, key: str) -> None:
        """When any accepted key takes any capo, chart_keys should give an accepted key.

        Function under test: :attr:`songsheets.service.model.SongEntry.chart_keys`
        """
        # Arrange
        entries = [song(1, keys=(key,), capo=fret) for fret in range(1, 12)]

        # Act
        chart_keys = {entry.chart_keys[0] for entry in entries}

        # Assert
        assert chart_keys <= set(KEYS)
        assert len(chart_keys) == 11


class TestCapoCue:
    """Tests of :attr:`songsheets.service.model.SongEntry.capo_cue`."""

    @pytest.mark.parametrize(
        ("keys", "capo", "expected"),
        [
            pytest.param(("Bb",), 3, "capo 3 (Bb)", id="one key"),
            pytest.param(("Bb", "C"), 3, "capo 3 (Bb,C)", id="a key change"),
            pytest.param(("Bb",), None, None, id="no capo, no cue"),
            pytest.param(("Em",), 2, "capo 2 (Em)", id="a minor key"),
            pytest.param(("Em", "F#m"), 1, "capo 1 (Em,F#m)", id="a minor key change"),
        ],
    )
    def test_capo_cue(self, keys: tuple[str, ...], capo: int | None, expected: str | None) -> None:
        """When a song has a capo, capo_cue should name the fret and the service key.

        Function under test: :attr:`songsheets.service.model.SongEntry.capo_cue`
        """
        # Arrange
        entry = song(1, keys=keys, capo=capo)

        # Act
        cue = entry.capo_cue

        # Assert
        assert cue == expected


class TestMinor:
    """Tests of :attr:`songsheets.service.model.SongEntry.minor`."""

    @pytest.mark.parametrize(
        ("texts", "expected"),
        [
            (("Em",), (True,)),
            (("G",), (False,)),
            (("Em", "G"), (True, False)),
        ],
    )
    def test_flags_each_key_written_minor(
        self, texts: tuple[str, ...], expected: tuple[bool, ...]
    ) -> None:
        """When a song line writes keys, SongEntry.minor should flag each minor one.

        Function under test: :attr:`songsheets.service.model.SongEntry.minor`
        """
        # Arrange & Act
        flags = song(1, keys=texts).minor

        # Assert
        assert flags == expected


class TestMinorKeyProblem:
    """Tests of :func:`songsheets.service.model.minor_key_problem`."""

    @pytest.mark.parametrize(
        ("texts", "expected"),
        [
            (("Em",), None),
            (("Em", "F#m"), None),
            (("E",), "this song is minor; write key Em or key C#m"),
            (("Db",), "this song is minor; write key C#m or key Bbm"),
            (("Em", "G"), "this song is minor, and G is a major key; write Gm or Em in its place"),
            (("D", "E"), "this song is minor, and D is a major key; write Dm or Bm in its place"),
        ],
    )
    def test_names_the_minor_keys_meant(self, texts: tuple[str, ...], expected: str | None) -> None:
        """When a minor song is given keys, minor_key_problem should flag the first major one.

        Function under test: :func:`songsheets.service.model.minor_key_problem`
        """
        # Arrange & Act
        problem = minor_key_problem(keys_of(*texts))

        # Assert
        assert problem == expected


class TestServiceSongs:
    """Tests of :attr:`songsheets.service.model.Service.songs`."""

    def test_songs_alone_in_order(self) -> None:
        """When songs and sections mix, songs should give the songs alone, in order.

        Function under test: :attr:`songsheets.service.model.Service.songs`
        """
        # Arrange
        first, second = song(1), song(2)
        prayer = ServiceSection(line=2, heading="Prayer")
        service = Service(date=date(2026, 1, 4), items=(first, prayer, second))

        # Act
        songs = service.songs

        # Assert
        assert songs == (first, second)


class TestServiceLyricsSongs:
    """Tests of :attr:`songsheets.service.model.Service.lyrics_songs`."""

    @pytest.mark.parametrize(
        ("lyrics_file", "skip_last", "expected"),
        [
            pytest.param(True, 0, (1, 2, 3), id="every song"),
            pytest.param(True, 2, (1,), id="skip last 2 songs"),
            pytest.param(True, 3, (), id="skip every song"),
            pytest.param(False, 0, (), id="lyrics-file: none"),
        ],
    )
    def test_lyrics_songs(
        self, lyrics_file: bool, skip_last: int, expected: tuple[int, ...]
    ) -> None:
        """When the lyrics file leaves songs off, lyrics_songs should hold the rest.

        Function under test: :attr:`songsheets.service.model.Service.lyrics_songs`
        """
        # Arrange
        service = Service(
            date=date(2026, 1, 4),
            items=(song(1), song(2), song(3)),
            lyrics_file=lyrics_file,
            skip_last=skip_last,
        )

        # Act
        numbers = tuple(entry.number for entry in service.lyrics_songs)

        # Assert
        assert numbers == expected


class TestOptionDefaults:
    """Tests of the options that default to off."""

    def test_a_song_entry_changes_nothing_unless_asked(self) -> None:
        """When a song entry is made without the chart options, both should be off.

        Function under test: :class:`songsheets.service.model.SongEntry`
        """
        # Arrange & Act
        entry = song(1)

        # Assert
        assert (entry.no_key_change, entry.repeat_chorus) == (False, False)

    def test_a_section_is_in_the_lyrics_unless_told_otherwise(self) -> None:
        """When a section is made without in_lyrics, its reading should be in the lyrics.

        Function under test: :class:`songsheets.service.model.ServiceSection`
        """
        # Arrange & Act
        section = ServiceSection(line=1, heading="Prayer")

        # Assert
        assert section.in_lyrics is True

    def test_a_service_has_a_lyrics_file_unless_told_otherwise(self) -> None:
        """When a service is made without lyrics_file, it should have a lyrics file of every song.

        Function under test: :class:`songsheets.service.model.Service`
        """
        # Arrange
        first, second = song(1), song(2)

        # Act
        service = Service(date=date(2026, 1, 4), items=(first, second))

        # Assert
        assert service.lyrics_file is True
        assert service.lyrics_songs == (first, second)
