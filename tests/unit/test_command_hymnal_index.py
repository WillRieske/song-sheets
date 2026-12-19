"""Tests for `sheets hymnal-index`: making a hymnal's index from saved listing pages."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

from songsheets import files
from songsheets.cli import build_parser
from songsheets.commands import CommandError
from songsheets.commands.hymnal_index import COMMAND, run_index
from songsheets.files import lock_path
from songsheets.profile import SONGS_ENV
from songsheets.service.hymnal_index import index_path, read_index
from tests.hymnal_pages import LOREM_ROWS, listing_page


def save_page(folder: Path, name: str, rows: Sequence[tuple[str, str, str]] = LOREM_ROWS) -> Path:
    """Write a Lorem listing page holding ``rows`` into ``folder``; return its path."""
    page = folder / name
    page.write_text(listing_page(rows), encoding="utf-8")
    return page


def run_lor(root: Path, pages: list[Path], *, overwrite: bool = False) -> tuple[int, list[str]]:
    """Make the LOR index under ``root`` from ``pages``; return the status and every message."""
    said: list[str] = []
    code = run_index("lor", pages, root, overwrite=overwrite, echo=said.append, warn=said.append)
    return code, said


def make_old_index(root: Path) -> Path:
    """Write a one-hymn LOR index that differs from the page's; return its path."""
    path = index_path(root, "LOR")
    path.parent.mkdir(parents=True)
    path.write_text("9\tLorem\tX\n", encoding="utf-8")
    return path


class TestRunIndex:
    """Tests of :func:`songsheets.commands.hymnal_index.run_index`."""

    def test_writes_the_index_in_number_order(self, tmp_path: Path) -> None:
        """When pages are given, run_index should write the hymnal's index and say how many.

        The Songs folder here is a bare folder: run_index makes ``__About, Other/Hymnals``.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        page = save_page(tmp_path, "page0.html")

        # Act
        code, said = run_lor(tmp_path, [page])

        # Assert
        assert code == 0
        numbers = [hymn.number for hymn in read_index(index_path(tmp_path, "LOR"))]
        assert numbers == ["1", "2", "3"]
        assert any("3 hymns" in line for line in said)

    def test_pages_in_any_order_give_a_sorted_index_with_each_hymn_once(
        self, tmp_path: Path
    ) -> None:
        """When pages come in reverse order and share a hymn, run_index should sort and dedupe.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        later = save_page(tmp_path, "page1.html", LOREM_ROWS[1:])
        earlier = save_page(tmp_path, "page0.html", LOREM_ROWS[:2])

        # Act
        code, _ = run_lor(tmp_path, [later, earlier])

        # Assert
        assert code == 0
        numbers = [hymn.number for hymn in read_index(index_path(tmp_path, "LOR"))]
        assert numbers == ["1", "2", "3"]

    def test_numbers_sort_as_numbers_not_as_text(self, tmp_path: Path) -> None:
        """When numbers have different lengths, run_index should sort them by value.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        rows = (("10", "Lorem ipsum", "A"), ("9", "Dolor sit", "B"))
        page = save_page(tmp_path, "page0.html", rows)

        # Act
        run_lor(tmp_path, [page])

        # Assert
        numbers = [hymn.number for hymn in read_index(index_path(tmp_path, "LOR"))]
        assert numbers == ["9", "10"]

    def test_says_how_many_rows_it_skipped(self, tmp_path: Path) -> None:
        """When a row's number is not all digits, run_index should say how many it skipped.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        rows = (*LOREM_ROWS, ("133a", "Dolor sit amet elit", "AMET"))
        page = save_page(tmp_path, "page0.html", rows)

        # Act
        code, said = run_lor(tmp_path, [page])

        # Assert
        assert code == 0
        assert any("skipped 1" in line for line in said)

    def test_an_existing_index_is_kept_without_overwrite(self, tmp_path: Path) -> None:
        """When the index exists and differs, run_index should keep it and exit 1.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        path = make_old_index(tmp_path)
        page = save_page(tmp_path, "page0.html")

        # Act
        code, said = run_lor(tmp_path, [page])

        # Assert
        assert code == 1
        assert path.read_text(encoding="utf-8") == "9\tLorem\tX\n"
        assert any("--overwrite" in line for line in said)

    def test_overwrite_backs_the_old_index_up(self, tmp_path: Path) -> None:
        """When --overwrite is given, run_index should copy the old index into _backups first.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        path = make_old_index(tmp_path)
        page = save_page(tmp_path, "page0.html")

        # Act
        code, _ = run_lor(tmp_path, [page], overwrite=True)

        # Assert
        assert code == 0
        assert len(list((path.parent / "_backups").glob("LOR *.tsv"))) == 1

    @pytest.mark.parametrize("overwrite", [False, True], ids=["plain", "overwrite"])
    def test_the_same_index_again_changes_nothing(self, tmp_path: Path, overwrite: bool) -> None:
        """When the index already holds exactly what would be written, run_index should say so.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        page = save_page(tmp_path, "page0.html")
        run_lor(tmp_path, [page])
        path = index_path(tmp_path, "LOR")
        before = path.read_bytes()

        # Act
        code, said = run_lor(tmp_path, [page], overwrite=overwrite)

        # Assert
        assert code == 0
        assert path.read_bytes() == before
        assert not (path.parent / "_backups").exists()
        assert any("the same" in line for line in said)

    def test_pages_with_no_hymns_write_nothing(self, tmp_path: Path) -> None:
        """When the pages hold no hymn rows, run_index should write nothing and exit 1.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        empty = tmp_path / "empty.html"
        empty.write_text("<html></html>", encoding="utf-8")

        # Act
        code, _ = run_lor(tmp_path, [empty])

        # Assert
        assert code == 1
        assert not index_path(tmp_path, "LOR").exists()

    def test_a_page_that_is_not_there_is_named(self, tmp_path: Path) -> None:
        """When a page cannot be read, run_index should name it and exit 1.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        missing = tmp_path / "nowhere.html"

        # Act
        code, said = run_lor(tmp_path, [missing])

        # Assert
        assert code == 1
        assert any("nowhere.html" in line for line in said)

    def test_a_songs_folder_that_is_not_there_is_refused(self, tmp_path: Path) -> None:
        """When the Songs folder is not a folder, run_index should refuse and make nothing.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        page = save_page(tmp_path, "page0.html")
        elsewhere = tmp_path / "no Songs here"

        # Act
        code, said = run_lor(elsewhere, [page])

        # Assert
        assert code == 1
        assert not elsewhere.exists()
        assert any("Songs folder" in line for line in said)

    def test_a_lock_file_stops_the_write_without_a_traceback(self, tmp_path: Path) -> None:
        """When a lock file sits beside the index, run_index should say so and exit 1.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        target = index_path(tmp_path, "LOR")
        target.parent.mkdir(parents=True)
        lock_path(target).write_text("", encoding="utf-8")
        page = save_page(tmp_path, "page0.html")

        # Act
        code, said = run_lor(tmp_path, [page])

        # Assert
        assert code == 1
        assert not target.exists()
        assert said

    @pytest.mark.parametrize(
        "code", ["../x", "..\\\\..\\\\evil", "TWC:x", "1TWC", "none", ""], ids=repr
    )
    def test_a_code_that_is_not_a_short_word_writes_nothing(
        self, tmp_path: Path, code: str
    ) -> None:
        """When the hymnal code is not a short word, run_index should warn, exit 1, write nothing.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        page = save_page(tmp_path, "page0.html")
        said: list[str] = []

        # Act
        status = run_index(
            code, [page], tmp_path, overwrite=False, echo=said.append, warn=said.append
        )

        # Assert
        assert status == 1
        assert any("hymnal code" in line for line in said)
        assert not (tmp_path / "__About, Other").exists()
        assert sorted(path.name for path in tmp_path.iterdir()) == ["page0.html"]

    def test_the_unchanged_message_still_says_how_many_rows_were_skipped(
        self, tmp_path: Path
    ) -> None:
        """When the index is unchanged and a row was skipped, run_index should still say so.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        rows = (*LOREM_ROWS, ("133a", "Dolor sit amet elit", "AMET"))
        page = save_page(tmp_path, "page0.html", rows)
        run_lor(tmp_path, [page])

        # Act
        code, said = run_lor(tmp_path, [page])

        # Assert
        assert code == 0
        assert any("the same" in line and "skipped 1" in line for line in said)

    def test_a_page_that_is_not_utf8_text_is_named_and_writes_nothing(self, tmp_path: Path) -> None:
        """When a page holds bytes that are not UTF-8, run_index should name it and write nothing.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        page = tmp_path / "latin.html"
        page.write_bytes(
            listing_page(LOREM_ROWS).replace("Lorem ipsum dolor", "Lor\xe9m").encode("latin-1")
        )

        # Act
        code, said = run_lor(tmp_path, [page])

        # Assert
        assert code == 1
        assert any("latin.html" in line and "UTF-8" in line for line in said)
        assert not index_path(tmp_path, "LOR").exists()

    def test_two_pages_giving_a_number_different_first_lines_warn_once_and_keep_the_first(
        self, tmp_path: Path
    ) -> None:
        """When two pages give one number two first lines, run_index should warn and keep the first.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        first = save_page(tmp_path, "page0.html", (("1", "Lorem ipsum dolor", "A"),))
        second = save_page(tmp_path, "page1.html", (("1", "Sit amet elit", "B"),))
        third = save_page(tmp_path, "page2.html", (("1", "Sed do eiusmod", "C"),))

        # Act
        code, said = run_lor(tmp_path, [first, second, third])

        # Assert
        assert code == 0
        assert [hymn.first_line for hymn in read_index(index_path(tmp_path, "LOR"))] == [
            "Lorem ipsum dolor"
        ]
        warned = [line for line in said if "hymn 1" in line and "different" in line]
        assert len(warned) == 1

    def test_a_file_changed_after_it_was_read_is_not_replaced(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the index changes between the read and the replace, run_index should refuse.

        Function under test: :func:`songsheets.commands.hymnal_index.run_index`
        """
        # Arrange
        old = make_old_index(tmp_path)
        page = save_page(tmp_path, "page0.html")
        real = files.replace_with_backup

        def edited_first(target: Path, data: bytes, **kwargs: bytes | None) -> Path | None:
            target.write_text("9\tEdited by hand\tX\n", encoding="utf-8")
            return real(target, data, **kwargs)  # type: ignore[arg-type]

        monkeypatch.setattr(files, "replace_with_backup", edited_first)

        # Act
        code, said = run_lor(tmp_path, [page], overwrite=True)

        # Assert
        assert code == 1
        assert old.read_text(encoding="utf-8") == "9\tEdited by hand\tX\n"
        assert said


class TestRun:
    """Tests for the command's entry point, which reads the Songs folder from the environment."""

    def test_a_songs_folder_that_is_not_set_is_a_command_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When SONGSHEETS_SONGS is not set, the command should raise CommandError.

        Function under test: :data:`songsheets.commands.hymnal_index.COMMAND`
        """
        # Arrange
        monkeypatch.delenv(SONGS_ENV, raising=False)
        args = build_parser([COMMAND]).parse_args(["hymnal-index", "lor", "--from", "a.html"])

        # Act & Assert
        with pytest.raises(CommandError, match=SONGS_ENV):
            COMMAND.run(args)


class TestCommand:
    """Tests of the ``hymnal-index`` command's arguments."""

    def test_takes_a_code_pages_and_overwrite(self) -> None:
        """When the command's arguments are parsed, COMMAND should read the code and pages.

        Function under test: :data:`songsheets.commands.hymnal_index.COMMAND`
        """
        # Arrange
        parser = build_parser([COMMAND])

        # Act
        line = ["hymnal-index", "lor", "--from", "a.html", "b.html", "--overwrite"]
        args = parser.parse_args(line)

        # Assert
        assert args.code == "lor"
        assert args.pages == [Path("a.html"), Path("b.html")]
        assert args.overwrite is True

    def test_the_pages_are_required(self) -> None:
        """When --from is missing, COMMAND's parser should refuse the command line.

        Function under test: :data:`songsheets.commands.hymnal_index.COMMAND`
        """
        # Arrange
        parser = build_parser([COMMAND])

        # Act & Assert
        with pytest.raises(SystemExit):
            parser.parse_args(["hymnal-index", "lor"])
