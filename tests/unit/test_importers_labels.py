"""Unit tests for :mod:`songsheets.importers.labels` (spec sections 4.1 and 12.3)."""

import pytest

from songsheets.chordpro import SectionKind
from songsheets.importers.labels import Label, looks_like_label, read_label, split_cue


class TestReadLabel:
    """Tests of :func:`songsheets.importers.labels.read_label`."""

    @pytest.mark.parametrize(
        ("written", "expected"),
        [
            ("Chorus 2", Label("Chorus 2", SectionKind.CHORUS, known=True, changed=False)),
            ("Chorus*", Label("Chorus*", SectionKind.CHORUS, known=True, changed=False)),
            ("Refrain", Label("Refrain", SectionKind.CHORUS, known=True, changed=False)),
            ("Prechorus", Label("Pre-Chorus", SectionKind.VERSE, known=True, changed=True)),
            ("pre-chorus 2", Label("Pre-Chorus 2", SectionKind.VERSE, known=True, changed=True)),
            ("verse 1", Label("Verse 1", SectionKind.VERSE, known=True, changed=True)),
            ("Verse1", Label("Verse 1", SectionKind.VERSE, known=True, changed=True)),
            ("Verse", Label("Verse", SectionKind.VERSE, known=True, changed=False)),
            ("Bridge 2", Label("Bridge 2", SectionKind.BRIDGE, known=True, changed=False)),
            (
                "Interlude 2 (guitar lead)",
                Label("Interlude 2 (guitar lead)", SectionKind.VERSE, known=True, changed=False),
            ),
            ("End:", Label("Ending", SectionKind.VERSE, known=True, changed=True)),
            ("Reading", Label("Reading", SectionKind.READING, known=True, changed=False)),
            ("Turn", Label("Turn", SectionKind.VERSE, known=False, changed=False)),
            ("Turn:", Label("Turn", SectionKind.VERSE, known=False, changed=True)),
        ],
    )
    def test_gives_kind_and_house_spelling(self, written: str, expected: Label) -> None:
        """When a chart's label is read, read_label should give its kind and house spelling.

        Function under test: :func:`songsheets.importers.labels.read_label`
        """
        # Arrange & Act
        label = read_label(written)

        # Assert
        assert label == expected


class TestSplitCue:
    """Tests of :func:`songsheets.importers.labels.split_cue`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("Verse 2  lorem solum", ("Verse 2", "lorem solum")),
            ("Chorus   adde lorem, ipsum  dolor", ("Chorus", "adde lorem, ipsum  dolor")),
            ("Bridge", ("Bridge", "")),
            ("  Verse 1 ", ("Verse 1", "")),
        ],
    )
    def test_splits_at_two_spaces(self, text: str, expected: tuple[str, str]) -> None:
        """When a label line holds a cue after two or more spaces, split_cue should split there.

        Function under test: :func:`songsheets.importers.labels.split_cue`
        """
        # Arrange & Act
        found = split_cue(text)

        # Assert
        assert found == expected


class TestLooksLikeLabel:
    """Tests of :func:`songsheets.importers.labels.looks_like_label`."""

    @pytest.mark.parametrize(
        "text",
        ["Verse 1", "CHORUS:", "Chorus 2  lorem solum", "Pre-Chorus", "Bridge (x2)", "Verse*"],
    )
    def test_a_label_line(self, text: str) -> None:
        """When a loose chart's line is a known label, looks_like_label should say so.

        Function under test: :func:`songsheets.importers.labels.looks_like_label`
        """
        assert looks_like_label(text)

    @pytest.mark.parametrize(
        "text", ["Verse lorem ipsum dolor", "Lorem ipsum", "Turn", "Chorus lorem"]
    )
    def test_not_a_label_line(self, text: str) -> None:
        """When a loose chart's line holds words after a label word, it should not be a label.

        Function under test: :func:`songsheets.importers.labels.looks_like_label`
        """
        assert not looks_like_label(text)
