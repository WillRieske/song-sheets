"""Unit tests for `sheets meta` (`sheets meta` spec; parent spec 12.4)."""

from __future__ import annotations

from pathlib import Path

import pytest

from songsheets.commands import CommandError
from songsheets.commands.meta import Details, Edit, plan_edits, read_details
from tests.service_tree import make_songs_tree, write_source


@pytest.fixture
def songs(tmp_path: Path) -> Path:
    """Return a fresh Lorem Ipsum Songs folder."""
    return make_songs_tree(tmp_path)


def write_text(path: Path, text: str) -> Path:
    """Write ``text`` to ``path`` as UTF-8 bytes, exactly as given; return the path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return path


def shown(edits: list[Edit]) -> list[tuple[str, str]]:
    """Return each edit's shown path and role."""
    return [(edit.shown, edit.role) for edit in edits]


class TestReadDetails:
    """Tests of :func:`songsheets.commands.meta.read_details`."""

    def test_no_option_is_refused(self) -> None:
        """When no option is given, read_details should name the three options.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act / Assert
        with pytest.raises(CommandError, match="give at least one of --ccli, --copyright"):
            read_details(None, None, None)

    @pytest.mark.parametrize("value", ["#1234", "12 34", "CCLI Song # 1234", ""])
    def test_a_ccli_that_is_not_digits_is_refused(self, value: str) -> None:
        """When --ccli is not digits alone, read_details should refuse it.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act / Assert
        with pytest.raises(CommandError, match="digits only"):
            read_details(value, None, None)

    @pytest.mark.parametrize("value", ["© 2001 Lorem", "(c) 2001 Lorem", "(C)2001 Lorem"])
    def test_a_leading_copyright_sign_is_left_off_with_a_note(self, value: str) -> None:
        """When --copyright starts with a copyright sign, read_details should drop it and say so.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act
        details = read_details(None, value, None)

        # Assert
        assert details == Details(
            changes={"copyright": "2001 Lorem"},
            notes=("the copyright sign was left off --copyright; the build adds it",),
        )

    def test_a_pasted_ccli_line_is_refused(self) -> None:
        """When --copyright holds CCLI, read_details should ask for the parts.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act / Assert
        with pytest.raises(CommandError, match="holds 'CCLI'"):
            read_details(None, "Lorem ccli License # 1", None)

    @pytest.mark.parametrize("value", ["", "©", " "])
    def test_an_empty_value_is_refused(self, value: str) -> None:
        """When --composer or --copyright is empty after the sign, read_details should refuse.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act / Assert
        with pytest.raises(CommandError, match="is empty; meta never removes a line"):
            read_details(None, value, None)

    def test_a_value_that_would_not_read_back_is_refused(self) -> None:
        """When --composer has a trailing space, read_details should refuse it.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act / Assert
        with pytest.raises(CommandError, match="--composer"):
            read_details(None, None, "Lorem ")

    def test_the_values_given_are_kept_in_house_order(self) -> None:
        """When all three are given, read_details should key them composer, copyright, ccli.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act
        details = read_details("1234567", "2001 Lorem", "Ipsum Dolor")

        # Assert
        assert list(details.changes.items()) == [
            ("composer", "Ipsum Dolor"),
            ("copyright", "2001 Lorem"),
            ("ccli", "1234567"),
        ]
        assert details.notes == ()


class TestPlanEdits:
    """Tests of :func:`songsheets.commands.meta.plan_edits`."""

    def test_the_source_first_then_arrangements_and_others(self, songs: Path) -> None:
        """When a folder holds a source, two arrangements and a stray copy, plan_edits sorts them.

        It adds a missing line to the source only, and changes the arrangements that hold the
        line. The source comes first, then the rest in ``source_files`` order, which on Windows
        ignores letter case (``blues.cho`` sorts before ``Dolor Sit 2.cho``).

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        arranged = "{title: Dolor}\n{copyright: Old}\n{x_arrangement: blues}\n"
        write_text(folder / "blues.cho", arranged)
        write_text(folder / "Lorem version" / "lorem.cho", "{title: Dolor}\n{x_arrangement: l}\n")
        write_text(folder / "Dolor Sit 2.cho", "{title: Dolor}\n")

        # Act
        edits = plan_edits(folder, {"copyright": "New"}, None)

        # Assert
        assert shown(edits) == [
            ("Dolor Sit.cho", "source"),
            ("blues.cho", "arrangement"),
            ("Dolor Sit 2.cho", "other"),
            ("Lorem version/lorem.cho", "arrangement"),
        ]
        source, blues, other, lorem = edits
        assert source.result is not None and source.result.added == ("copyright",)
        assert other.result is None and other.new == other.old
        assert blues.new == b"{title: Dolor}\n{copyright: New}\n{x_arrangement: blues}\n"
        assert lorem.result is not None and lorem.result.missing == ("copyright",)
        assert lorem.new == lorem.old

    def test_with_arrangement_only_that_file_and_a_missing_line_is_added(self, songs: Path) -> None:
        """When --arrangement is given, plan_edits should edit only that file, adding a line.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_text(folder / "blues.cho", "{title: Dolor}\n{x_arrangement: blues}\n")

        # Act
        edits = plan_edits(folder, {"ccli": "5"}, "Blues")

        # Assert
        assert shown(edits) == [("blues.cho", "arrangement")]
        assert edits[0].new == b"{title: Dolor}\n{meta: ccli 5}\n{x_arrangement: blues}\n"

    def test_a_folder_with_no_source_is_refused(self, songs: Path) -> None:
        """When the song folder has no source, plan_edits should say to import one first.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Lorem"
        (folder / "Lorem.cho").unlink()

        # Act / Assert
        with pytest.raises(CommandError, match="Lorem: no song source; import one first"):
            plan_edits(folder, {"ccli": "5"}, None)

    def test_an_unknown_arrangement_is_refused(self, songs: Path) -> None:
        """When no file holds the arrangement, plan_edits should list those found.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_source(folder, "blues", "blues")

        # Act / Assert
        with pytest.raises(CommandError, match="arrangements found: blues"):
            plan_edits(folder, {"ccli": "5"}, "jazz")

    @pytest.mark.parametrize("arrangement", [None, "blues"])
    def test_a_source_holding_an_arrangement_is_refused(
        self, songs: Path, arrangement: str | None
    ) -> None:
        """When the song's own source holds {x_arrangement}, plan_edits should refuse it.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Lorem"
        write_text(folder / "Lorem.cho", "{title: Lorem}\n{x_arrangement: blues}\n")

        # Act / Assert
        with pytest.raises(CommandError, match="own source may not hold"):
            plan_edits(folder, {"ccli": "5"}, arrangement)

    def test_two_files_with_one_arrangement_name_are_refused(self, songs: Path) -> None:
        """When two files hold the same arrangement name, plan_edits should name both.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_source(folder, "blues", "blues")
        write_source(folder / "Lorem version", "other", "Blues")

        # Act / Assert
        with pytest.raises(
            CommandError,
            match=r"two files hold the arrangement 'Blues': blues\.cho; Lorem version/other\.cho",
        ):
            plan_edits(folder, {"ccli": "5"}, None)

    def test_a_file_that_is_not_utf8_is_refused(self, songs: Path) -> None:
        """When a .cho is not UTF-8, plan_edits should name it.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        (folder / "stray.cho").write_bytes(b"{title: L\xf6rem}\n")

        # Act / Assert
        with pytest.raises(CommandError, match=r"stray\.cho: not UTF-8 text"):
            plan_edits(folder, {"ccli": "5"}, None)

    def test_a_file_that_does_not_read_is_refused(self, songs: Path) -> None:
        """When a .cho is not a song source, plan_edits should name it and the line.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_text(folder / "stray.cho", "{title: Lorem}\n{start_of_verse}\n")

        # Act / Assert
        with pytest.raises(CommandError, match=r"stray\.cho: line 2"):
            plan_edits(folder, {"ccli": "5"}, None)
