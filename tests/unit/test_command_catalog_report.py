"""Tests of the dry-run report: its entries, its Markdown, its cleaning and its file."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from songsheets import files
from songsheets.commands import CommandError
from songsheets.commands.catalog_folder import Step
from songsheets.commands.catalog_report import (
    FIRST_LINE,
    UNKNOWN_LABEL_ROW,
    UNKNOWN_SECTION,
    Entry,
    FileRead,
    Report,
    State,
    Subfolder,
    SubfolderKind,
    Variant,
    VariantOutcome,
    check_report_path,
    clean_labels,
    clean_paths,
    is_catalog_report,
    is_house,
    render,
    shown_label,
    write_report,
)
from tests.docx_helpers import copy_sample

BOM = b"\xef\xbb\xbf"


def make_read(name: str = "Lorem Ipsum - #.docx", **changes: object) -> FileRead:
    """Return a FileRead of a numbers chart, with ``changes`` applied."""
    fields: dict[str, object] = {
        "name": name,
        "step": Step.NUMBERS,
        "kind": "house chart",
        "key": "G",
        "lines": ("read: lorem", "key: G"),
    }
    fields.update(changes)
    return FileRead(**fields)  # type: ignore[arg-type]


def make_report(*entries: Entry) -> Report:
    """Return a report of ``entries`` dated 2026-12-26."""
    return Report(date="2026-12-26", entries=tuple(entries))


def make_songs(tmp_path: Path) -> Path:
    """Make and return an empty Songs folder."""
    songs = tmp_path / "Songs"
    songs.mkdir()
    return songs


def section(text: str, heading: str) -> list[str]:
    """Return the lines of ``text`` from ``heading`` to the next heading of any level."""
    lines = text.splitlines()
    start = lines.index(heading) + 1
    end = start
    while end < len(lines) and not lines[end].startswith("#"):
        end += 1
    return lines[start:end]


class TestShownLabel:
    """Tests of :func:`songsheets.commands.catalog_report.shown_label`."""

    def test_a_house_label_is_kept(self) -> None:
        """When the label is on the house list, shown_label should return it.

        Function under test: :func:`songsheets.commands.catalog_report.shown_label`
        """
        assert shown_label("Verse 1", 3) == "Verse 1"

    @pytest.mark.parametrize(
        ("label", "words"),
        [("Lorem ipsum dolor", "3 words"), ("Lorem", "1 word")],
    )
    def test_another_label_is_counted_not_printed(self, label: str, words: str) -> None:
        """When the label is not on the house list, shown_label should count its words.

        Function under test: :func:`songsheets.commands.catalog_report.shown_label`
        """
        # Act
        shown = shown_label(label, 3)

        # Assert
        assert shown == f"section 3: a label not on the house list ({words}, not printed)"


class TestIsHouse:
    """Tests of :func:`songsheets.commands.catalog_report.is_house`."""

    @pytest.mark.parametrize("label", ["Chorus", "Verse 2", "Chorus#2"])
    def test_house_labels(self, label: str) -> None:
        """When the label is a house label, is_house should be true, ``#2`` ending or not.

        Function under test: :func:`songsheets.commands.catalog_report.is_house`
        """
        assert is_house(label)

    @pytest.mark.parametrize("label", ["Lorem ipsum", "Lorem#2"])
    def test_other_labels(self, label: str) -> None:
        """When the label is not a house label, is_house should be false.

        Function under test: :func:`songsheets.commands.catalog_report.is_house`
        """
        assert not is_house(label)


class TestCleanLabels:
    """Tests of :func:`songsheets.commands.catalog_report.clean_labels`."""

    def test_an_unknown_label_is_replaced_and_a_house_label_kept(self) -> None:
        """When the text holds both kinds of label, clean_labels should replace only the unknown.

        Function under test: :func:`songsheets.commands.catalog_report.clean_labels`
        """
        # Act
        cleaned = clean_labels(
            "token X is taken to mean Lorem ipsum, not Verse 1", ["Verse 1", "Lorem ipsum"]
        )

        # Assert
        assert cleaned == f"token X is taken to mean {UNKNOWN_SECTION}, not Verse 1"

    def test_a_label_that_holds_another_is_replaced_whole(self) -> None:
        """When one label holds another, clean_labels should replace the longer one whole.

        Function under test: :func:`songsheets.commands.catalog_report.clean_labels`
        """
        # Act
        cleaned = clean_labels("see Lorem ipsum dolor", ["Lorem ipsum", "Lorem ipsum dolor"])

        # Assert
        assert cleaned == f"see {UNKNOWN_SECTION}"

    def test_a_label_inside_a_longer_word_is_replaced_all_the_same(self) -> None:
        """When a label is part of a longer word, clean_labels should still replace it plainly.

        Function under test: :func:`songsheets.commands.catalog_report.clean_labels`
        """
        # Act
        cleaned = clean_labels("Loremipsumdolor", ["ipsum"])

        # Assert
        assert cleaned == f"Lorem{UNKNOWN_SECTION}dolor"


class TestCleanPaths:
    """Tests of :func:`songsheets.commands.catalog_report.clean_paths`."""

    @pytest.mark.parametrize("spelling", ["backslash", "slash", "upper"])
    def test_each_spelling_of_the_path_is_replaced(self, tmp_path: Path, spelling: str) -> None:
        """When the text holds the path in any spelling, clean_paths should replace it.

        Function under test: :func:`songsheets.commands.catalog_report.clean_paths`
        """
        # Arrange
        songs = tmp_path / "Songs"
        shown = {
            "backslash": str(songs),
            "slash": songs.as_posix(),
            "upper": str(songs).upper(),
        }[spelling]

        # Act
        cleaned = clean_paths(f"could not read {shown}\\Lorem", {"<Songs>": songs})

        # Assert
        assert cleaned == "could not read <Songs>\\Lorem"

    def test_the_longer_path_is_replaced_first(self, tmp_path: Path) -> None:
        """When one folder is inside another, clean_paths should use the inner stand-in.

        Function under test: :func:`songsheets.commands.catalog_report.clean_paths`
        """
        # Arrange
        home = tmp_path / "home"
        temp = home / "temp"

        # Act
        cleaned = clean_paths(
            f"{temp / 'report.md'} and {home / 'other'}", {"<home>": home, "<temp>": temp}
        )

        # Assert
        assert cleaned == f"<temp>{os.sep}report.md and <home>{os.sep}other"

    def test_a_path_with_pattern_characters_is_replaced_literally(self, tmp_path: Path) -> None:
        """When the path holds ``(``, ``+`` and ``.``, clean_paths should match it literally.

        Function under test: :func:`songsheets.commands.catalog_report.clean_paths`
        """
        # Arrange
        songs = tmp_path / "Lorem (1) + ipsum.v2"

        # Act
        cleaned = clean_paths(f"in {songs} and {tmp_path / 'LoremX'}", {"<Songs>": songs})

        # Assert
        assert cleaned == f"in <Songs> and {tmp_path / 'LoremX'}"

    def test_a_stand_in_with_a_backslash_is_used_as_written(self, tmp_path: Path) -> None:
        """When the stand-in holds a backslash, clean_paths should not read it as an escape.

        Function under test: :func:`songsheets.commands.catalog_report.clean_paths`
        """
        # Act
        cleaned = clean_paths(f"in {tmp_path}", {"<a\\1b>": tmp_path})

        # Assert
        assert cleaned == "in <a\\1b>"


class TestIsCatalogReport:
    """Tests of :func:`songsheets.commands.catalog_report.is_catalog_report`."""

    @pytest.mark.parametrize(
        "content",
        [
            FIRST_LINE.encode(),
            BOM + FIRST_LINE.encode() + b"\n",
            FIRST_LINE.encode() + b"\r\nlorem\r\n",
            FIRST_LINE.encode() + b"\n\nmore text\n",
        ],
    )
    def test_a_report_is_recognized(self, tmp_path: Path, content: bytes) -> None:
        """When the first line is the report's, is_catalog_report should be true.

        Function under test: :func:`songsheets.commands.catalog_report.is_catalog_report`
        """
        # Arrange
        path = tmp_path / "report.md"
        path.write_bytes(content)

        assert is_catalog_report(path)

    @pytest.mark.parametrize("content", [FIRST_LINE.encode() + b" 2\n", b""])
    def test_another_file_is_not(self, tmp_path: Path, content: bytes) -> None:
        """When the first line differs or the file is empty, is_catalog_report should be false.

        Function under test: :func:`songsheets.commands.catalog_report.is_catalog_report`
        """
        # Arrange
        path = tmp_path / "report.md"
        path.write_bytes(content)

        assert not is_catalog_report(path)

    def test_a_folder_is_not(self, tmp_path: Path) -> None:
        """When the path is a folder, is_catalog_report should be false.

        Function under test: :func:`songsheets.commands.catalog_report.is_catalog_report`
        """
        assert not is_catalog_report(tmp_path)

    def test_a_first_line_longer_than_the_bytes_read_is_not_a_report(self, tmp_path: Path) -> None:
        """When the first line runs past 200 bytes, is_catalog_report should be false.

        Function under test: :func:`songsheets.commands.catalog_report.is_catalog_report`
        """
        # Arrange
        path = tmp_path / "report.md"
        path.write_bytes(FIRST_LINE.encode() + b" " * 300 + b"\n")

        # Act
        result = is_catalog_report(path)

        # Assert
        assert not result

    def test_an_unreadable_file_is_not_a_report(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the file cannot be opened, is_catalog_report should be false.

        Function under test: :func:`songsheets.commands.catalog_report.is_catalog_report`
        """
        # Arrange
        path = tmp_path / "report.md"
        path.write_bytes(FIRST_LINE.encode())

        def refuse(self: Path, *args: object, **kwargs: object) -> None:
            raise PermissionError(13, "Access is denied")

        monkeypatch.setattr(Path, "open", refuse)

        # Act
        result = is_catalog_report(path)

        # Assert
        assert not result


class TestCheckReportPath:
    """Tests of :func:`songsheets.commands.catalog_report.check_report_path`."""

    def test_refuses_a_path_inside_the_songs_folder(self, tmp_path: Path) -> None:
        """When the report would go inside the Songs folder, check_report_path should refuse.

        Function under test: :func:`songsheets.commands.catalog_report.check_report_path`
        """
        # Arrange
        songs = make_songs(tmp_path)

        # Act
        with pytest.raises(CommandError) as raised:
            check_report_path(songs / "report.md", songs)

        # Assert
        assert str(raised.value) == (
            "--report report.md: a dry run writes nothing in the Songs folder; "
            "name a report file outside it"
        )

    def test_refuses_a_relative_path_when_the_working_folder_is_in_songs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a relative name lands in the Songs folder, check_report_path should refuse.

        Function under test: :func:`songsheets.commands.catalog_report.check_report_path`
        """
        # Arrange
        songs = make_songs(tmp_path)
        monkeypatch.chdir(songs)

        # Act
        with pytest.raises(CommandError) as raised:
            check_report_path(Path("report.md"), songs)

        # Assert
        assert "writes nothing in the Songs folder" in str(raised.value)

    @pytest.mark.skipif(sys.platform != "win32", reason="needs a case-blind file system")
    def test_refuses_the_songs_folder_in_another_letter_case(self, tmp_path: Path) -> None:
        """When the Songs folder is named in other letter case, check_report_path should refuse.

        Function under test: :func:`songsheets.commands.catalog_report.check_report_path`
        """
        # Arrange
        songs = make_songs(tmp_path)
        shouted = songs.parent / songs.name.upper() / "report.md"

        # Act
        with pytest.raises(CommandError) as raised:
            check_report_path(shouted, songs)

        # Assert
        assert "writes nothing in the Songs folder" in str(raised.value)

    def test_refuses_the_songs_folder_itself(self, tmp_path: Path) -> None:
        """When the path is the Songs folder, check_report_path should refuse.

        Function under test: :func:`songsheets.commands.catalog_report.check_report_path`
        """
        # Arrange
        songs = make_songs(tmp_path)

        # Act
        with pytest.raises(CommandError) as raised:
            check_report_path(songs, songs)

        # Assert
        assert "writes nothing in the Songs folder" in str(raised.value)

    def test_refuses_a_folder_that_does_not_exist(self, tmp_path: Path) -> None:
        """When the report's folder is missing, check_report_path should refuse.

        Function under test: :func:`songsheets.commands.catalog_report.check_report_path`
        """
        # Arrange
        songs = make_songs(tmp_path)

        # Act
        with pytest.raises(CommandError) as raised:
            check_report_path(tmp_path / "missing" / "report.md", songs)

        # Assert
        assert str(raised.value) == "--report report.md: the folder does not exist"

    def test_refuses_a_folder(self, tmp_path: Path) -> None:
        """When the path names a folder, check_report_path should refuse.

        Function under test: :func:`songsheets.commands.catalog_report.check_report_path`
        """
        # Arrange
        songs = make_songs(tmp_path)
        (tmp_path / "out").mkdir()

        # Act
        with pytest.raises(CommandError) as raised:
            check_report_path(tmp_path / "out", songs)

        # Assert
        assert str(raised.value) == "--report out: is a folder"

    def test_refuses_a_chart_and_leaves_its_bytes(self, tmp_path: Path) -> None:
        """When the path is a .docx chart, check_report_path should refuse and not touch it.

        Function under test: :func:`songsheets.commands.catalog_report.check_report_path`
        """
        # Arrange
        songs = make_songs(tmp_path)
        chart = copy_sample(tmp_path, "Lorem Ipsum - G.docx")
        before = chart.read_bytes()

        # Act
        with pytest.raises(CommandError) as raised:
            check_report_path(chart, songs)

        # Assert
        assert str(raised.value) == (
            "--report Lorem Ipsum - G.docx: exists and is not a catalog report; nothing was written"
        )
        assert chart.read_bytes() == before

    def test_refuses_a_text_file_of_notes_and_leaves_its_bytes(self, tmp_path: Path) -> None:
        """When the path is a notes file, check_report_path should refuse and not touch it.

        Function under test: :func:`songsheets.commands.catalog_report.check_report_path`
        """
        # Arrange
        songs = make_songs(tmp_path)
        notes = tmp_path / "notes.md"
        notes.write_bytes(b"# Lorem notes\n")

        # Act
        with pytest.raises(CommandError) as raised:
            check_report_path(notes, songs)

        # Assert
        assert "is not a catalog report" in str(raised.value)
        assert notes.read_bytes() == b"# Lorem notes\n"

    @pytest.mark.parametrize(
        "content",
        [
            FIRST_LINE.encode() + b"\n",
            BOM + FIRST_LINE.encode() + b"\n",
            FIRST_LINE.encode() + b"\r\nlorem\r\n",
        ],
    )
    def test_accepts_an_existing_report(self, tmp_path: Path, content: bytes) -> None:
        """When the path is an earlier report, check_report_path should return it.

        Function under test: :func:`songsheets.commands.catalog_report.check_report_path`
        """
        # Arrange
        songs = make_songs(tmp_path)
        report = tmp_path / "report.md"
        report.write_bytes(content)

        # Act
        checked = check_report_path(report, songs)

        # Assert
        assert checked == report.resolve()

    def test_accepts_a_new_name_in_an_existing_folder(self, tmp_path: Path) -> None:
        """When the name is new and its folder exists, check_report_path should return it.

        Function under test: :func:`songsheets.commands.catalog_report.check_report_path`
        """
        # Arrange
        songs = make_songs(tmp_path)

        # Act
        checked = check_report_path(tmp_path / "report.md", songs)

        # Assert
        assert checked == (tmp_path / "report.md").resolve()

    def test_refuses_a_path_through_a_link_into_the_songs_folder(self, tmp_path: Path) -> None:
        """When a folder link leads into the Songs folder, check_report_path should refuse.

        Function under test: :func:`songsheets.commands.catalog_report.check_report_path`
        """
        # Arrange
        songs = make_songs(tmp_path)
        try:
            (tmp_path / "link").symlink_to(songs, target_is_directory=True)
        except OSError:
            pytest.skip("this account may not make links")

        # Act
        with pytest.raises(CommandError) as raised:
            check_report_path(tmp_path / "link" / "report.md", songs)

        # Assert
        assert "writes nothing in the Songs folder" in str(raised.value)

    def test_a_relative_name_goes_under_the_working_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a same-named file sits in Songs, a relative name should still use the cwd.

        Function under test: :func:`songsheets.commands.catalog_report.check_report_path`
        """
        # Arrange
        songs = make_songs(tmp_path)
        (songs / "report.md").write_bytes(b"# Lorem notes\n")
        work = tmp_path / "work"
        work.mkdir()
        monkeypatch.chdir(work)

        # Act
        checked = check_report_path(Path("report.md"), songs)

        # Assert
        assert checked == (work / "report.md").resolve()

    def test_a_sibling_folder_with_a_longer_name_is_not_inside_songs(self, tmp_path: Path) -> None:
        """When a folder named like the Songs folder plus a suffix is used, it should be allowed.

        Function under test: :func:`songsheets.commands.catalog_report.check_report_path`
        """
        # Arrange
        songs = make_songs(tmp_path)
        (tmp_path / "Songs2").mkdir()
        target = tmp_path / "Songs2" / "report.md"

        # Act
        checked = check_report_path(target, songs)

        # Assert
        assert checked == target.resolve()


class TestWriteReport:
    """Tests of :func:`songsheets.commands.catalog_report.write_report`."""

    def test_a_new_file_holds_the_text_as_utf8(self, tmp_path: Path) -> None:
        """When the target is new, write_report should write the text as UTF-8.

        Function under test: :func:`songsheets.commands.catalog_report.write_report`
        """
        # Arrange
        target = tmp_path / "report.md"

        # Act
        write_report(target, f"{FIRST_LINE}\nlorem \u00e9\n")

        # Assert
        assert target.read_bytes() == f"{FIRST_LINE}\nlorem \u00e9\n".encode()

    @pytest.mark.parametrize(
        "old",
        [FIRST_LINE.encode() + b"\nold\n", BOM + FIRST_LINE.encode() + b"\r\nold\r\n"],
    )
    def test_an_existing_report_is_replaced_and_nothing_else_is_left(
        self, tmp_path: Path, old: bytes
    ) -> None:
        """When the target is an earlier report, write_report should replace it alone.

        Function under test: :func:`songsheets.commands.catalog_report.write_report`
        """
        # Arrange
        folder = tmp_path / "out"
        folder.mkdir()
        target = folder / "report.md"
        target.write_bytes(old)

        # Act
        write_report(target, f"{FIRST_LINE}\nnew\n")

        # Assert
        assert target.read_bytes() == f"{FIRST_LINE}\nnew\n".encode()
        assert [item.name for item in folder.iterdir()] == ["report.md"]

    def test_a_file_that_is_not_a_report_is_refused_and_unchanged(self, tmp_path: Path) -> None:
        """When the target is not a report, write_report should refuse and leave its bytes.

        Function under test: :func:`songsheets.commands.catalog_report.write_report`
        """
        # Arrange
        target = tmp_path / "notes.md"
        target.write_bytes(b"# Lorem notes\n")

        # Act
        with pytest.raises(CommandError) as raised:
            write_report(target, f"{FIRST_LINE}\n")

        # Assert
        assert "is not a catalog report" in str(raised.value)
        assert target.read_bytes() == b"# Lorem notes\n"

    def test_a_failed_move_leaves_the_old_report_and_no_temporary_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the move into place fails, write_report should raise and clean up.

        Function under test: :func:`songsheets.commands.catalog_report.write_report`
        """
        # Arrange
        folder = tmp_path / "out"
        folder.mkdir()
        target = folder / "report.md"
        old = FIRST_LINE.encode() + b"\nold\n"
        target.write_bytes(old)

        def refuse(self: Path, destination: object) -> Path:
            raise PermissionError(13, "Access is denied")

        monkeypatch.setattr(Path, "replace", refuse)

        # Act
        with pytest.raises(CommandError) as raised:
            write_report(target, f"{FIRST_LINE}\nnew\n")

        # Assert
        assert str(raised.value) == "--report report.md: could not be written: Access is denied"
        assert target.read_bytes() == old
        assert [item.name for item in folder.iterdir()] == ["report.md"]

    def test_a_lock_file_beside_the_report_stops_the_replacement(self, tmp_path: Path) -> None:
        """When a lock file sits beside an existing report, write_report should refuse.

        Function under test: :func:`songsheets.commands.catalog_report.write_report`
        """
        # Arrange
        target = tmp_path / "report.md"
        old = FIRST_LINE.encode() + b"\nold\n"
        target.write_bytes(old)
        (tmp_path / ".~lock.report.md#").write_bytes(b"")

        # Act
        with pytest.raises(CommandError) as raised:
            write_report(target, f"{FIRST_LINE}\nnew\n")

        # Assert
        assert "--report report.md: could not be written:" in str(raised.value)
        assert target.read_bytes() == old

    def test_a_target_that_appears_meanwhile_becomes_a_command_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When write_new reports the name taken, write_report should raise CommandError.

        Function under test: :func:`songsheets.commands.catalog_report.write_report`
        """

        # Arrange
        def taken(target: Path, data: bytes) -> None:
            raise files.TargetExistsError("report.md already exists")

        monkeypatch.setattr(files, "write_new", taken)

        # Act
        with pytest.raises(CommandError) as raised:
            write_report(tmp_path / "report.md", f"{FIRST_LINE}\n")

        # Assert
        assert str(raised.value) == (
            "--report report.md: could not be written: report.md already exists"
        )

    def test_a_failed_write_of_the_temporary_file_leaves_none(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When writing the temporary file fails, write_report should remove it and raise.

        Function under test: :func:`songsheets.commands.catalog_report.write_report`
        """
        # Arrange
        folder = tmp_path / "out"
        folder.mkdir()
        target = folder / "report.md"
        old = FIRST_LINE.encode() + b"\nold\n"
        target.write_bytes(old)

        def fail(descriptor: int) -> None:
            raise OSError(28, "No space left on device")

        monkeypatch.setattr(os, "fsync", fail)

        # Act
        with pytest.raises(CommandError) as raised:
            write_report(target, f"{FIRST_LINE}\nnew\n")

        # Assert
        assert "No space left on device" in str(raised.value)
        assert [item.name for item in folder.iterdir()] == ["report.md"]
        assert target.read_bytes() == old


class TestRender:
    """Tests of :func:`songsheets.commands.catalog_report.render`."""

    def test_the_text_starts_with_the_title_and_the_date_line(self) -> None:
        """When a report is rendered, render should start with the title and the date line.

        Function under test: :func:`songsheets.commands.catalog_report.render`
        """
        # Act
        lines = render(make_report()).splitlines()

        # Assert
        assert lines[:3] == [
            FIRST_LINE,
            "",
            "Dry run of 2026-12-26. Nothing was written in the Songs folder.",
        ]

    def test_the_text_ends_with_exactly_one_newline(self) -> None:
        """When a report is rendered, render should end with one newline.

        Function under test: :func:`songsheets.commands.catalog_report.render`
        """
        # Act
        text = render(make_report(Entry("Lorem Ipsum", State.READ, read=make_read())))

        # Assert
        assert text.endswith("\n")
        assert not text.endswith("\n\n")

    def test_the_totals_count_the_entries(self) -> None:
        """When entries of every state are rendered, render should total each line.

        Function under test: :func:`songsheets.commands.catalog_report.render`
        """
        # Arrange
        variants = (
            Variant("a.docx", VariantOutcome.SAME, "a", arrangement="a.cho"),
            Variant("b.docx", VariantOutcome.UNREADABLE, "b"),
            Variant("c.docx", VariantOutcome.SAME, "c", arrangement="c.cho"),
        )
        subfolders = (
            Subfolder("One", SubfolderKind.VERSION, "one", arrangement="one.cho"),
            Subfolder("Two", SubfolderKind.OWN_SONG, "two"),
            Subfolder("Three", SubfolderKind.NOT_READ, "three"),
        )
        report = make_report(
            Entry(
                "A",
                State.READ,
                read=make_read(key_change_lost=True),
                would_write="A.cho",
                variants=variants,
                subfolders=subfolders,
            ),
            Entry(
                "B",
                State.READ,
                read=make_read(step=Step.KEYED),
                would_write="B.cho",
            ),
            Entry("C", State.HAS_SOURCE),
            Entry("D", State.NOTHING),
            Entry("E", State.UNREADABLE),
            Entry("F", State.UNLISTABLE),
        )

        # Act
        totals = section(render(report), "## Totals")

        # Assert
        assert "- Song folders: 6" in totals
        assert "- Already have a song source: 1" in totals
        assert "- Song sources the real run would write: 2" in totals
        assert "  - from a numbers chart: 1" in totals
        assert "  - from a keyed chart: 1" in totals
        assert "  - from a lyrics sheet: 0" in totals
        assert "- Nothing to import: 1" in totals
        assert "- Could not be read, or holds no chords: 1" in totals
        assert "- Could not be listed: 1" in totals
        assert "- Key change not in the source: 1" in totals
        assert (
            "- Arrangements the real run would write: 3 "
            "(2 from variants, 1 from version subfolders)" in totals
        )
        assert "- Variants with the same chords: 2" in totals
        assert "- Variants that could not be read: 1" in totals
        assert (
            "- Subfolders: 3 (own song folder: 1, version: 1, version with a source: 0, "
            "version that could not be read: 0, not read: 1)"
        ) in totals

    def test_a_label_counts_once_per_folder_and_the_unknown_row_is_last(self) -> None:
        """When labels repeat, render should count folders and put the unknown row last.

        Function under test: :func:`songsheets.commands.catalog_report.render`
        """
        # Arrange
        report = make_report(
            Entry(
                "A",
                State.READ,
                read=make_read(house_labels=("Verse 1", "Verse 1", "Chorus"), unknown_labels=2),
            ),
            Entry("B", State.READ, read=make_read(house_labels=("Verse 1",))),
        )

        # Act
        rows = section(render(report), "### Section labels")

        # Assert
        assert rows[-4:] == [
            "| Verse 1 | 2 |",
            "| Chorus | 1 |",
            f"| {UNKNOWN_LABEL_ROW} | 1 |",
            "",
        ]

    def test_the_notes_are_joined_by_their_digits(self) -> None:
        """When notes differ only in digits, render should tally them as one note.

        Function under test: :func:`songsheets.commands.catalog_report.render`
        """
        # Arrange
        report = make_report(
            Entry("A", State.READ, read=make_read(notes=("Verse 1, line 4: lorem",))),
            Entry("B", State.READ, read=make_read(notes=("Verse 2, line 9: lorem",))),
        )

        # Act
        rows = section(render(report), "### Importer notes")

        # Assert
        assert "| Verse N, line N: lorem | 2 |" in rows

    def test_the_tokens_header_details_and_other_types_are_tallied(self) -> None:
        """When entries hold tokens, missing details and other files, render should tally them.

        Function under test: :func:`songsheets.commands.catalog_report.render`
        """
        # Arrange
        report = make_report(
            Entry(
                "A",
                State.READ,
                read=make_read(tokens=(("C", "Chorus"),), header_missing=("CCLI song number",)),
                other_types=((".pdf", 2),),
            ),
            Entry(
                "B",
                State.READ,
                read=make_read(tokens=(("C", "Chorus"),), header_missing=("CCLI song number",)),
                other_types=((".pdf", 1),),
            ),
        )

        # Act
        text = render(report)

        # Assert
        assert "| C | Chorus | 2 |" in section(text, "### Road map tokens")
        assert "| CCLI song number | 2 |" in section(text, "### Header details not found")
        assert "| .pdf | 2 | 3 |" in section(text, "### Other file types")

    def test_an_empty_tally_prints_none(self) -> None:
        """When a tally has no row, render should print None. in its place.

        Function under test: :func:`songsheets.commands.catalog_report.render`
        """
        # Act
        text = render(make_report(Entry("A", State.NOTHING)))

        # Assert
        assert section(text, "### Section labels") == ["", "None.", ""]
        assert section(text, "### Importer notes") == ["", "None.", ""]

    def test_a_pipe_in_a_folder_name_is_escaped_in_the_table(self) -> None:
        """When a folder name holds a pipe, render should escape it in the Folders table.

        Function under test: :func:`songsheets.commands.catalog_report.render`
        """
        # Act
        text = render(make_report(Entry("Lorem | Ipsum", State.NOTHING)))

        # Assert
        assert "| Lorem \\| Ipsum | - | - | - | nothing to import |" in text

    def test_the_last_cell_says_what_would_be_written(self) -> None:
        """When entries are rendered, render should word the last cell by state.

        Function under test: :func:`songsheets.commands.catalog_report.render`
        """
        # Arrange
        report = make_report(
            Entry(
                "A",
                State.READ,
                read=make_read(),
                would_write="A.cho",
                variants=(Variant("v.docx", VariantOutcome.SAME, "v", arrangement="v.cho"),),
            ),
            Entry(
                "B",
                State.READ,
                read=make_read(key=None),
                would_write="B.cho",
                subfolders=(
                    Subfolder("x", SubfolderKind.VERSION, "x", arrangement="x.cho"),
                    Subfolder("y", SubfolderKind.VERSION, "y", arrangement="y.cho"),
                ),
            ),
            Entry(
                "C",
                State.UNREADABLE,
                reason="lorem",
                subfolders=(Subfolder("x", SubfolderKind.VERSION, "x", arrangement="x.cho"),),
            ),
        )

        # Act
        rows = section(render(report), "## Folders")

        # Assert
        assert "| A | Lorem Ipsum - #.docx | house chart | G | A.cho and 1 arrangement |" in rows
        assert "| B | Lorem Ipsum - #.docx | house chart | - | B.cho and 2 arrangements |" in rows
        assert "| C | - | - | - | could not be read: lorem (1 arrangement) |" in rows

    def test_the_details_hold_their_lines_in_order(self) -> None:
        """When an entry has every part, render should list them in the order given.

        Function under test: :func:`songsheets.commands.catalog_report.render`
        """
        # Arrange
        entry = Entry(
            "Lorem Ipsum",
            State.READ,
            reason="dolor",
            read=make_read(),
            would_write="Lorem Ipsum.cho",
            not_chosen=("lorem: first",),
            variants=(Variant("v.docx", VariantOutcome.SAME, "v: same chords"),),
            subfolders=(
                Subfolder(
                    "Sub",
                    SubfolderKind.VERSION,
                    "Sub: version",
                    read=make_read("Sub.docx", lines=("sub read",)),
                ),
            ),
            listed=("sit.txt",),
            other_types=((".pdf", 2), (".lnk", 1)),
        )

        # Act
        details = section(render(make_report(entry)), "### Lorem Ipsum")

        # Assert
        assert details == [
            "",
            "- state: read: dolor",
            "- read: lorem",
            "- key: G",
            "- would write: Lorem Ipsum.cho",
            "- not chosen:",
            "  - lorem: first",
            "- variants:",
            "  - v: same chords",
            "- subfolders:",
            "  - Sub: version",
            "    - sub read",
            "- also in the folder:",
            "  - sit.txt",
            "- other files: 2 .pdf, 1 .lnk",
        ]

    def test_entries_appear_in_the_order_given(self) -> None:
        """When entries are rendered, render should keep their order in table and details.

        Function under test: :func:`songsheets.commands.catalog_report.render`
        """
        # Arrange
        report = make_report(Entry("Zeta", State.NOTHING), Entry("Alpha", State.NOTHING))

        # Act
        text = render(report)

        # Assert
        assert text.index("| Zeta |") < text.index("| Alpha |")
        assert text.index("### Zeta") < text.index("### Alpha")

    def test_the_totals_block_is_complete_and_in_order(self) -> None:
        """When entries are rendered, render should print the whole Totals block in order.

        Function under test: :func:`songsheets.commands.catalog_report.render`
        """
        # Arrange
        steps = list(Step)
        entries = [
            Entry(f"F{index}", State.READ, read=make_read(step=step), would_write=f"F{index}.cho")
            for index, step in enumerate(steps)
        ]
        entries.append(Entry("Unwritten", State.READ, read=make_read(step=Step.NUMBERS)))
        entries.append(Entry("Own", State.HAS_SOURCE))

        # Act
        totals = section(render(make_report(*entries)), "## Totals")

        # Assert
        assert [line for line in totals if line] == [
            "- Song folders: 8",
            "- Already have a song source: 1",
            "- Song sources the real run would write: 6",
            "  - from a numbers chart: 1",
            "  - from a keyed chart: 1",
            "  - from a text file: 1",
            "  - from a chart with a variant note: 1",
            "  - from a large print or partial chart: 1",
            "  - from a lyrics sheet: 1",
            "- Nothing to import: 0",
            "- Could not be read, or holds no chords: 0",
            "- Could not be listed: 0",
            "- Key change not in the source: 0",
            "- Arrangements the real run would write: 0 "
            "(0 from variants, 0 from version subfolders)",
            "- Variants with the same chords: 0",
            "- Variants that could not be read: 0",
            "- Subfolders: 0 (own song folder: 0, version: 0, version with a source: 0, "
            "version that could not be read: 0, not read: 0)",
        ]

    def test_equal_counts_are_sorted_ignoring_case_then_by_the_second_column(self) -> None:
        """When counts tie, render should sort by first column ignoring case, then second.

        Function under test: :func:`songsheets.commands.catalog_report.render`
        """
        # Arrange
        report = make_report(
            Entry(
                "A",
                State.READ,
                read=make_read(
                    house_labels=("Verse 2", "Chorus", "bridge"),
                    tokens=(("C", "zeta"), ("C", "Alpha")),
                ),
            ),
            Entry("B", State.READ, read=make_read(house_labels=("Chorus",))),
        )

        # Act
        text = render(report)

        # Assert
        assert [line for line in section(text, "### Section labels") if line.startswith("| ")][
            1:
        ] == ["| Chorus | 2 |", "| bridge | 1 |", "| Verse 2 | 1 |"]
        assert [line for line in section(text, "### Road map tokens") if line.startswith("| ")][
            1:
        ] == ["| C | Alpha | 1 |", "| C | zeta | 1 |"]

    def test_a_pipe_is_escaped_in_every_table(self) -> None:
        """When names, notes, tokens and types hold a pipe, render should escape each.

        Function under test: :func:`songsheets.commands.catalog_report.render`
        """
        # Arrange
        report = make_report(
            Entry(
                "A",
                State.READ,
                read=make_read(
                    "Lorem | Ipsum.docx",
                    notes=("lorem | dolor",),
                    tokens=(("C", "sit | amet"),),
                ),
                would_write="A.cho",
                other_types=((".p|f", 1),),
            )
        )

        # Act
        text = render(report)

        # Assert
        assert "| A | Lorem \\| Ipsum.docx |" in text
        assert "| lorem \\| dolor | 1 |" in text
        assert "| C | sit \\| amet | 1 |" in text
        assert "| .p\\|f | 1 | 1 |" in text

    def test_one_folder_counts_a_note_once_when_only_its_digits_differ(self) -> None:
        """When one folder holds two notes that differ in digits, render should count it once.

        Function under test: :func:`songsheets.commands.catalog_report.render`
        """
        # Arrange
        read = make_read(notes=("Verse 1: lorem", "Verse 2: lorem"))

        # Act
        rows = section(render(make_report(Entry("A", State.READ, read=read))), "### Importer notes")

        # Assert
        assert "| Verse N: lorem | 1 |" in rows

    def test_an_entry_with_only_a_state_prints_only_its_state_line(self) -> None:
        """When an entry has nothing but a state, render should print only that line.

        Function under test: :func:`songsheets.commands.catalog_report.render`
        """
        # Act
        details = section(render(make_report(Entry("A", State.NOTHING))), "### A")

        # Assert
        assert details == ["", "- state: nothing to import"]

    def test_the_last_cell_counts_arrangements_of_a_folder_that_was_not_read(self) -> None:
        """When a non-read entry has two arrangements, render should say so; a read one plainly.

        Function under test: :func:`songsheets.commands.catalog_report.render`
        """
        # Arrange
        report = make_report(
            Entry(
                "A",
                State.UNREADABLE,
                subfolders=(
                    Subfolder("x", SubfolderKind.VERSION, "x", arrangement="x.cho"),
                    Subfolder("y", SubfolderKind.VERSION, "y", arrangement="y.cho"),
                ),
            ),
            Entry("B", State.READ, read=make_read(), would_write="B.cho"),
        )

        # Act
        rows = section(render(report), "## Folders")

        # Assert
        assert "| A | - | - | - | could not be read (2 arrangements) |" in rows
        assert "| B | Lorem Ipsum - #.docx | house chart | G | B.cho |" in rows
