"""Tests for finding and reading a church's defaults file."""

from pathlib import Path

import pytest

from songsheets.service.defaults import DEFAULTS_NAME, Defaults, DefaultsError, find, read
from songsheets.service.hymnal import Hymnal


def church(root: Path, text: str | None = "hymnal: TWC\n") -> Path:
    """Make a church folder with a service folder two levels down; return the service folder.

    With ``text``, the church folder gets a defaults file holding it.
    """
    service = root / "Lorem Church" / "Worship" / "2026-01-04"
    service.mkdir(parents=True)
    if text is not None:
        (root / "Lorem Church" / DEFAULTS_NAME).write_text(text, encoding="utf-8")
    return service


class TestFind:
    """Tests of :func:`songsheets.service.defaults.find`."""

    def test_the_nearest_file_wins(self, tmp_path: Path) -> None:
        """When two folders above hold a defaults file, find should return the nearer.

        Function under test: :func:`songsheets.service.defaults.find`
        """
        # Arrange
        folder = church(tmp_path)
        nearer = folder.parent / DEFAULTS_NAME
        nearer.write_text("hymnal: ABC\n", encoding="utf-8")

        # Act
        found = find(folder)

        # Assert
        assert found == nearer

    def test_a_file_in_a_folder_above_is_found(self, tmp_path: Path) -> None:
        """When only a folder above holds a defaults file, find should return it.

        Function under test: :func:`songsheets.service.defaults.find`
        """
        # Arrange
        folder = church(tmp_path)

        # Act
        found = find(folder)

        # Assert
        assert found == tmp_path / "Lorem Church" / DEFAULTS_NAME

    def test_a_file_in_the_folder_itself_is_found(self, tmp_path: Path) -> None:
        """When the folder itself holds a defaults file, find should return it.

        Function under test: :func:`songsheets.service.defaults.find`
        """
        # Arrange
        folder = church(tmp_path, None)
        here = folder / DEFAULTS_NAME
        here.write_text("hymnal: TWC\n", encoding="utf-8")

        # Act
        found = find(folder)

        # Assert
        assert found == here

    def test_no_file_anywhere_above_is_none(self, tmp_path: Path) -> None:
        """When no folder above holds a defaults file, find should return None.

        Function under test: :func:`songsheets.service.defaults.find`
        """
        # Arrange
        folder = church(tmp_path, None)

        # Act
        found = find(folder)

        # Assert
        assert found is None

    def test_a_relative_folder_still_finds_a_file_above_it(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the folder is given as "." from inside it, find should look above it.

        Function under test: :func:`songsheets.service.defaults.find`
        """
        # Arrange
        folder = church(tmp_path)
        monkeypatch.chdir(folder)

        # Act
        found = find(Path())

        # Assert
        assert found is not None
        assert found.samefile(folder.parent.parent / DEFAULTS_NAME)


class TestRead:
    """Tests of :func:`songsheets.service.defaults.read`."""

    @pytest.mark.parametrize(
        ("text", "wanted"),
        [
            ("hymnal: TWC\nchurch: Lorem Ipsum Church\n", Defaults("TWC", "Lorem Ipsum Church")),
            ("hymnal: TWC\n", Defaults("TWC", None)),
            ("church: Lorem Ipsum Church\n", Defaults(None, "Lorem Ipsum Church")),
            ("# nothing yet\n", Defaults(None, None)),
        ],
        ids=["both", "hymnal only", "church only", "neither"],
    )
    def test_gives_each_setting_the_file_holds(
        self, tmp_path: Path, text: str, wanted: Defaults
    ) -> None:
        """When the file holds some of the settings, read should give them and None for the rest.

        Function under test: :func:`songsheets.service.defaults.read`
        """
        # Arrange
        path = tmp_path / DEFAULTS_NAME
        path.write_text(text, encoding="utf-8")

        # Act
        defaults = read(path)

        # Assert
        assert defaults == wanted

    def test_blank_lines_and_comment_lines_are_ignored(self, tmp_path: Path) -> None:
        """When the file has blank and # lines among its settings, read should skip them.

        Function under test: :func:`songsheets.service.defaults.read`
        """
        # Arrange
        path = tmp_path / DEFAULTS_NAME
        path.write_text(
            "# Lorem Ipsum\n\n  Hymnal :  TWC  \n   # church: Dolor\nchurch: Lorem Ipsum Church\n",
            encoding="utf-8",
        )

        # Act
        defaults = read(path)

        # Assert
        assert defaults == Defaults("TWC", "Lorem Ipsum Church")

    def test_a_byte_order_mark_is_accepted(self, tmp_path: Path) -> None:
        """When the file starts with a byte order mark, read should read it as text.

        Function under test: :func:`songsheets.service.defaults.read`
        """
        # Arrange
        path = tmp_path / DEFAULTS_NAME
        path.write_text("church: Lorem Ipsum Church\n", encoding="utf-8-sig")

        # Act
        defaults = read(path)

        # Assert
        assert defaults.church == "Lorem Ipsum Church"

    @pytest.mark.parametrize(
        ("text", "number", "why"),
        [
            ("hymnal TWC\n", 1, "not a setting"),
            ("\nlorem ipsum\n", 2, "not a setting"),
            ("color: red\n", 1, "not a setting"),
            ("hymnal: TWC\nhymnal: ABC\n", 2, "hymnal is set twice"),
            ("church: Lorem\n# x\nchurch: Ipsum\n", 3, "church is set twice"),
            ("church:\n", 1, "church has no value"),
            ("hymnal:  \n", 1, "hymnal has no value"),
        ],
        ids=[
            "no colon",
            "no colon after a blank line",
            "unknown name",
            "hymnal twice",
            "church twice",
            "church empty",
            "hymnal empty",
        ],
    )
    def test_a_fault_names_the_file_and_the_line(
        self, tmp_path: Path, text: str, number: int, why: str
    ) -> None:
        """When a line cannot be used, read should raise DefaultsError with the path and line.

        Function under test: :func:`songsheets.service.defaults.read`
        """
        # Arrange
        path = tmp_path / DEFAULTS_NAME
        path.write_text(text, encoding="utf-8")

        # Act & Assert
        with pytest.raises(DefaultsError) as caught:
            read(path)
        assert str(caught.value).startswith(f"{path}, line {number}: ")
        assert why in str(caught.value)

    def test_two_acronym_lines_are_read(self, tmp_path: Path) -> None:
        """When the file has two hymnal-acronym lines, read should return both.

        Function under test: :func:`songsheets.service.defaults.read`
        """
        # Arrange
        path = tmp_path / DEFAULTS_NAME
        path.write_text("hymnal-acronym: GSC GS\nhymnal-acronym: twc TW\n", encoding="utf-8")

        # Act
        defaults = read(path)

        # Assert
        assert defaults.acronyms == (Hymnal("GSC", "GS"), Hymnal("TWC", "TW"))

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
        """When an acronym line is faulty, read should raise naming the file and the line.

        Function under test: :func:`songsheets.service.defaults.read`
        """
        # Arrange
        path = tmp_path / DEFAULTS_NAME
        path.write_text(text, encoding="utf-8")

        # Act & Assert
        with pytest.raises(DefaultsError, match=rf"line {line}\b"):
            read(path)
