"""The order hymnal settings are read in is written in three places; hold them together."""

from __future__ import annotations

from pathlib import Path

import pytest

from songsheets.commands.service import COMMAND

ROOT = Path(__file__).parents[2]
SPEC_NAME = "2026-11-21-song-sheet-tooling-design.md"
HEADINGS = {
    "spec": "#### Which hymnal, and when numbers print",
    "README": "## Hymnal numbers",
}
PLACES = ("--hymnal", "service description", "service-defaults.txt")


def described_from_the_first_flag(name: str) -> str:
    """Return the part of document ``name`` that starts at its first ``--hymnal``."""
    if name == "command help":
        text = COMMAND.description
    else:
        path = next((ROOT / "docs").rglob(SPEC_NAME)) if name == "spec" else ROOT / "README.md"
        whole = path.read_text(encoding="utf-8")
        assert HEADINGS[name] in whole, f"the {name} has no {HEADINGS[name]!r}"
        text = whole[whole.index(HEADINGS[name]) :]
    assert "--hymnal" in text, f"the {name} never names --hymnal"
    return text[text.index("--hymnal") :]


class TestHymnalPrecedenceDocumented:
    @pytest.mark.parametrize("name", ["spec", "README", "command help"])
    def test_each_document_names_the_places_in_the_order_the_code_reads_them(
        self, name: str
    ) -> None:
        """When a document describes the hymnal setting, it should list the places in order.

        Function under test: :func:`songsheets.service.hymnal.choose` (its documented order)
        """
        # Arrange
        lowered = described_from_the_first_flag(name).lower()

        # Act
        missing = [place for place in PLACES if place.lower() not in lowered]
        positions = [lowered.index(place.lower()) for place in PLACES if place not in missing]

        # Assert
        assert not missing, f"the {name} does not name {missing}"
        assert positions == sorted(positions), name
