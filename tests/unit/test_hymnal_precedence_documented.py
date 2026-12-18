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


def _section(whole: str, heading: str) -> str:
    """Return the part of ``whole`` from ``heading`` to the next heading of its level or higher."""
    level = len(heading) - len(heading.lstrip("#"))
    lines = whole[whole.index(heading) :].splitlines(keepends=True)
    kept = [lines[0]]
    in_code = False
    for line in lines[1:]:
        if line.startswith("```"):
            in_code = not in_code
        elif not in_code and line.startswith("#"):
            marks = len(line) - len(line.lstrip("#"))
            if marks <= level and line[marks : marks + 1] == " ":
                break
        kept.append(line)
    return "".join(kept)


def _document_text(name: str) -> str:
    """Return the text of document ``name`` that describes the hymnal setting.

    The command help is the command's description; the spec and the README give the section
    that holds the rule, found by its heading.
    """
    if name == "command help":
        return COMMAND.description
    if name == "spec":
        found = next((ROOT / "docs").rglob(SPEC_NAME), None)
        assert found is not None, f"no {SPEC_NAME} under docs/"
        path = found
    else:
        path = ROOT / "README.md"
    whole = path.read_text(encoding="utf-8")
    assert HEADINGS[name] in whole, f"the {name} has no {HEADINGS[name]!r}"
    return _section(whole, HEADINGS[name])


def described_from_the_first_flag(name: str) -> str:
    """Return the part of document ``name`` that starts at its first ``--hymnal``."""
    text = _document_text(name)
    assert "--hymnal" in text, f"the {name} never names --hymnal"
    return text[text.index("--hymnal") :]


class TestHymnalPrecedenceDocumented:
    """Tests that the documents and the command help agree with ``choose`` on the order."""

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
