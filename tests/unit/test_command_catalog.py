"""Tests of the dry run over every song folder: what it reads, compares, counts and hides."""

from __future__ import annotations

import builtins
import datetime
import io
import os
import shutil
import tempfile
import zipfile
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

import pytest

from songsheets import chordpro
from songsheets.chordpro import LineKind, Section
from songsheets.commands import CommandError
from songsheets.commands.catalog import run_dry_run
from songsheets.commands.catalog_folder import survey
from songsheets.commands.round_trip import not_run
from songsheets.importers import Imported, Note, NoteKind, import_file
from songsheets.importers.names import passed_over
from songsheets.render import Page, RenderError
from tests.build_tree import font_width_draw
from tests.catalog_tree import (
    changed_paths,
    sample,
    sample_text,
    song_folder,
    touch,
    tree_listing,
    with_chord_changed,
    write_chart,
)
from tests.compose_helpers import LICENSE
from tests.docx_helpers import FIXTURES
from tests.import_helpers import refuse_key

pytestmark = pytest.mark.usefixtures("lorem_license")

CHORDS_TEXT = "Lorem Ipsum\nDolor Sit\n\nVerse 1\nG         C\nLorem ipsum dolor sit\n"
"""A chords-over-words text file: a header and one verse of one line."""
NOTES_TEXT = "lorem ipsum\ndolor sit\n"
"""A text file of notes: no chord line."""
MAIN = "Lorem Ipsum - G.docx"
NUMBERS = "Lorem Ipsum - #.docx"
NOT_WORD = b"lorem ipsum, not a Word file"


def copy_as_docx(source: Path, folder: Path) -> Path:
    """Stand in for LibreOffice: copy the keyed Lorem chart into ``folder`` as a .docx."""
    path = folder / f"{source.stem}.docx"
    shutil.copy(FIXTURES / "lorem-sample-keyed.docx", path)
    return path


def copy_lyrics(folder: Path, name: str) -> Path:
    """Copy the Lorem lyrics sheet into ``folder`` as ``name``."""
    path = folder / name
    shutil.copy(FIXTURES / "lorem-sample-lyrics.docx", path)
    return path


def run(songs: Path, **changes: object) -> str:
    """Run the dry run on ``songs`` with LibreOffice stood in for."""
    settings: dict[str, object] = {
        "license_number": LICENSE,
        "draw": font_width_draw,
        "to_docx": copy_as_docx,
        "today": datetime.date(2026, 12, 26),
        "progress": lambda line: None,
    }
    settings.update(changes)
    return run_dry_run(songs, **settings)  # type: ignore[arg-type]


def details(report: str, folder: str) -> str:
    """Return the Details block of ``folder``."""
    start = report.index(f"\n### {folder}\n", report.index("\n## Details\n"))
    end = report.find("\n### ", start + 1)
    return report[start : end if end != -1 else len(report)]


def headings(report: str) -> list[str]:
    """Return the Details headings, in order."""
    after = report[report.index("\n## Details\n") :]
    return [line[4:] for line in after.splitlines() if line.startswith("### ")]


def one_song(tmp_path: Path, name: str = "Lorem Ipsum") -> tuple[Path, Path]:
    """Make a Songs folder with one empty song folder; return both."""
    songs = tmp_path / "Songs"
    return songs, song_folder(songs, name)


def block(tmp_path: Path, folder: Path, songs: Path, **changes: object) -> str:
    """Run the dry run on ``songs`` and return the Details block of ``folder``."""
    return details(run(songs, **changes), folder.relative_to(songs).as_posix())


def tally_row(report: str, *cells: str) -> bool:
    """Return whether the report holds a table row that starts with ``cells``."""
    return any(line.startswith("| " + " | ".join(cells)) for line in report.splitlines())


def text_with(**changes: str) -> chordpro.Song:
    """Return the sample song read from its text with each ``old=new`` pair replaced."""
    text = sample_text()
    for old, new in changes.items():
        text = text.replace(old.replace("__", " "), new)
    return chordpro.read(text)


VERSE_1 = "{start_of_verse:__Verse__1}"
VERSE_2 = "{start_of_verse:__Verse__2}"
ROADMAP = "V1-C-V2-C-V3-CC"
NO_ROADMAP = "{x_roadmap:__V1-C-V2-C-V3-CC}\n"


def patch_import(
    monkeypatch: pytest.MonkeyPatch, change: Callable[[Imported], Imported], only: str | None = None
) -> None:
    """Make every import (or the one of the file ``only``) pass through ``change``."""
    real = import_file

    def wrapper(path: Path, options: object = None) -> Imported:
        result = real(path, options)  # type: ignore[arg-type]
        return change(result) if only is None or path.name == only else result

    monkeypatch.setattr("songsheets.commands.catalog.import_file", wrapper)


def build_files(folder: Path, specs: Sequence[tuple[str, str, int]]) -> None:
    """Write each ``(name, kind, stamp)``: a keyed chart, junk, a text chart or a lyrics sheet."""
    for name, kind, stamp in specs:
        if kind == "keyed":
            write_chart(folder, name, sample(), stamp=stamp)
        elif kind == "junk":
            touch(folder, name, NOT_WORD, stamp=stamp)
        elif kind == "text":
            touch(folder, name, CHORDS_TEXT.encode(), stamp=stamp)
        else:
            os.utime(copy_lyrics(folder, name), (stamp, stamp))


NOT_CHOSEN = [
    pytest.param(
        [(NUMBERS, "keyed", 300), (MAIN, "keyed", 200)],
        f"{MAIN}: a keyed chart; the numbers chart is read first",
        id="keyed under numbers",
    ),
    pytest.param(
        [(MAIN, "keyed", 300), ("Lorem Ipsum - A.docx", "keyed", 200)],
        "Lorem Ipsum - A.docx: an older keyed chart",
        id="older keyed",
    ),
    pytest.param(
        [(MAIN, "keyed", 300), ("Lorem Ipsum - G.txt", "text", 200)],
        "Lorem Ipsum - G.txt: a text file; a chart is read first",
        id="text file",
    ),
    pytest.param(
        [(MAIN, "keyed", 300), ("Lorem Ipsum - lyrics.docx", "lyrics", 200)],
        "Lorem Ipsum - lyrics.docx: a lyrics sheet; a file with chords is read first",
        id="lyrics sheet",
    ),
    pytest.param(
        [(MAIN, "keyed", 300), ("Lorem Ipsum (blues) - G.docx", "keyed", 200)],
        "Lorem Ipsum (blues) - G.docx: has the variant note blues",
        id="variant note",
    ),
    pytest.param(
        [(MAIN, "keyed", 300), ("Lorem Ipsum - G (large print).docx", "keyed", 200)],
        "Lorem Ipsum - G (large print).docx: "
        + str(passed_over("Lorem Ipsum - G (large print).docx", "Lorem Ipsum")),
        id="passed over",
    ),
    pytest.param(
        [(MAIN, "junk", 300), ("Lorem Ipsum - A.docx", "keyed", 200)],
        "Lorem Ipsum - A.docx: not read, since Lorem Ipsum - G.docx could not be read",
        id="not tried",
    ),
]


def forbid_files(monkeypatch: pytest.MonkeyPatch, *, names: Sequence[str]) -> None:
    """Make any attempt to open a lock file, or a file called one of ``names``, fail the test."""

    def check(path: object) -> None:
        name = Path(str(path)).name
        if name.startswith(("~$", ".~lock.")) or name in names:
            raise AssertionError(f"opened {name}")

    def guard_method(real: Callable[..., object]) -> Callable[..., object]:
        def wrapper(self: Path, *args: object, **kwargs: object) -> object:
            check(self)
            return real(self, *args, **kwargs)

        return wrapper

    for method in ("open", "read_bytes", "read_text"):
        monkeypatch.setattr(Path, method, guard_method(getattr(Path, method)))
    real_copy = shutil.copyfile
    real_zip = zipfile.ZipFile.__init__

    def copyfile(source: object, *args: object, **kwargs: object) -> object:
        check(source)
        return real_copy(source, *args, **kwargs)  # type: ignore[arg-type, type-var]

    def zip_init(self: zipfile.ZipFile, file: object, *args: object, **kwargs: object) -> None:
        if isinstance(file, str | os.PathLike):
            check(file)
        real_zip(self, file, *args, **kwargs)  # type: ignore[call-overload]

    def guard_open(real: Callable[..., object]) -> Callable[..., object]:
        def wrapper(file: object, *args: object, **kwargs: object) -> object:
            if isinstance(file, str | os.PathLike):
                check(file)
            return real(file, *args, **kwargs)

        return wrapper

    monkeypatch.setattr(builtins, "open", guard_open(builtins.open))
    monkeypatch.setattr(io, "open", guard_open(io.open))
    monkeypatch.setattr(shutil, "copyfile", copyfile)
    monkeypatch.setattr(zipfile.ZipFile, "__init__", zip_init)


class TestRunDryRun:
    """Tests of :func:`songsheets.commands.catalog.run_dry_run`."""

    def test_reads_the_numbers_chart_and_takes_the_key_from_the_newest_keyed_chart(
        self, tmp_path: Path
    ) -> None:
        """When a folder has a numbers chart, run_dry_run should read it first.

        The key comes from the newer keyed chart, and both keyed charts are variants with
        the same chords.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs = tmp_path / "Songs"
        folder = song_folder(songs, "Lorem Ipsum")
        write_chart(folder, "Lorem Ipsum - #.docx", sample(), stamp=100)
        write_chart(folder, "Lorem Ipsum - G.docx", sample(), stamp=300)
        write_chart(folder, "Lorem Ipsum - A.docx", sample(), keys=("A",), stamp=200)

        # Act
        text = details(run(songs), "Lorem Ipsum")

        # Assert
        assert "read: Lorem Ipsum - #.docx" in text
        key_line = "key: G, from Lorem Ipsum - G.docx (the folder's newest plain keyed chart)"
        assert key_line in text
        assert "Lorem Ipsum - G.docx: same chords" in text
        assert "Lorem Ipsum - A.docx: same chords" in text
        assert "would write: Lorem Ipsum.cho" in text

    def test_reads_the_newest_keyed_chart_and_lists_the_other_as_a_variant(
        self, tmp_path: Path
    ) -> None:
        """When a folder has keyed charts only, run_dry_run should read the newest.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, "Lorem Ipsum - G.docx", sample(), stamp=100)
        write_chart(folder, "Lorem Ipsum - A.docx", sample(), keys=("A",), stamp=200)

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert "read: Lorem Ipsum - A.docx" in text
        assert "chosen as the keyed chart" in text
        assert "Lorem Ipsum - G.docx: same chords" in text

    def test_says_when_a_keyed_chart_gives_no_key_to_a_numbers_chart(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the newest keyed chart's key is refused, a numbers chart's block should say so.

        With a keyed chart read instead, the same refusal is not printed.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        monkeypatch.setattr("songsheets.commands.import_song.source_key", refuse_key())
        songs, folder = one_song(tmp_path, "Lorem Ipsum")
        write_chart(folder, NUMBERS, sample(), stamp=100)
        write_chart(folder, "Lorem Ipsum - A.docx", sample(), keys=("A",), stamp=200)
        other_songs, other = one_song(tmp_path / "other", "Lorem Ipsum")
        write_chart(other, "Lorem Ipsum - A.docx", sample(), keys=("A",), stamp=200)

        # Act
        with_numbers = block(tmp_path, folder, songs)
        without = block(tmp_path, other, other_songs)

        # Assert
        assert "key: not used for the key:" in with_numbers
        assert "key: not used for the key:" not in without

    def test_reads_a_plain_chart_before_a_large_print_chart(self, tmp_path: Path) -> None:
        """When a folder has a plain and a large print chart, run_dry_run should read the plain.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, MAIN, sample(), stamp=100)
        write_chart(folder, "Lorem Ipsum - G (large print).docx", sample(), stamp=200)

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert f"read: {MAIN}" in text
        assert "Lorem Ipsum - G (large print).docx:" in text

    def test_reads_a_large_print_chart_when_it_is_the_only_one(self, tmp_path: Path) -> None:
        """When a folder has only a large print chart, run_dry_run should read it and say so.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, "Lorem Ipsum - G (large print).docx", sample())

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert "read: Lorem Ipsum - G (large print).docx" in text
        assert "the source is from a large print chart (its line cuts)" in text
        assert "not run: a large print chart is laid out at 14 pt, which is not built yet" in text

    def test_reads_a_chart_with_a_variant_note_when_it_is_the_only_one(
        self, tmp_path: Path
    ) -> None:
        """When a folder has only a chart with a variant note, run_dry_run should read it.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, "Lorem Ipsum (blues) - G.docx", sample())

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert "read: Lorem Ipsum (blues) - G.docx" in text
        assert "chosen as the chart with a variant note" in text

    @pytest.mark.parametrize(
        "name", ["Lorem Ipsum (blues) - G.docx", "Lorem Ipsum - G (large print).docx"]
    )
    def test_reads_a_text_chart_before_a_noted_or_large_print_chart(
        self, tmp_path: Path, name: str
    ) -> None:
        """When a text chart and another chart are in a folder, the text file should be read.

        The other chart is a variant, and its line is in the ``variants:`` list.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        touch(folder, "Lorem Ipsum - G.txt", CHORDS_TEXT.encode())
        write_chart(folder, name, sample())

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert "read: Lorem Ipsum - G.txt" in text
        assert "chosen as the text file" in text
        assert f"  - {name}:" in text[text.index("- variants:") :]

    def test_reads_the_lyrics_sheet_when_a_text_file_has_no_chords(self, tmp_path: Path) -> None:
        """When a text file of notes is beside a lyrics sheet, run_dry_run should read the sheet.

        The text file is listed in ``not chosen`` with the importer's reason.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        touch(folder, "Lorem Ipsum - notes.txt", NOTES_TEXT.encode())
        copy_lyrics(folder, "Lorem Ipsum - lyrics.docx")

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert "read: Lorem Ipsum - lyrics.docx" in text
        assert "Lorem Ipsum - notes.txt: no chord lines" in text
        assert "key: none (words only)" in text
        assert "round trip: not run: the source has no chords" in text

    def test_reads_the_ppt_lyrics_sheet_and_lists_the_other_sheet(self, tmp_path: Path) -> None:
        """When a folder has two lyrics sheets and no chart, run_dry_run should read the PPT one.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        copy_lyrics(folder, "Lorem Ipsum - PPT lyrics.docx")
        copy_lyrics(folder, "Lorem Ipsum - lyrics.docx")

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert "read: Lorem Ipsum - PPT lyrics.docx" in text
        sheet = "lyrics sheet, not read: Lorem Ipsum - lyrics.docx (congregation lyrics sheet)"
        assert sheet in text

    def test_says_nothing_to_import_for_files_that_are_not_charts(self, tmp_path: Path) -> None:
        """When a folder holds a PDF and a link only, run_dry_run should say there is nothing.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        touch(folder, "a.pdf")
        touch(folder, "b.lnk")

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert "state: nothing to import: no chart, text chart or lyrics sheet" in text
        assert "other files: 1 .lnk, 1 .pdf" in text

    def test_says_an_empty_folder_is_empty(self, tmp_path: Path) -> None:
        """When a song folder is empty, run_dry_run should say so.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert "state: nothing to import: the folder is empty" in text

    def test_leaves_a_folder_with_a_source_alone_and_never_reads_its_charts(
        self, tmp_path: Path
    ) -> None:
        """When a folder has its source, run_dry_run should read no chart and convert nothing.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        touch(folder, "Lorem Ipsum.cho")
        write_chart(folder, NUMBERS, sample())
        write_chart(folder, MAIN, sample())
        touch(folder, "Lorem Ipsum - A.doc")

        def refuse(*args: object) -> object:
            raise AssertionError("called")

        # Act
        text = block(tmp_path, folder, songs, draw=refuse, to_docx=refuse)

        # Assert
        assert "state: already has a song source: Lorem Ipsum.cho: left alone" in text
        assert f"chart, not read: {NUMBERS}" in text
        assert f"chart, not read: {MAIN}" in text
        assert "- read:" not in text

    def test_lists_another_source_and_the_arrangement_it_holds(self, tmp_path: Path) -> None:
        """When a folder has other .cho files, run_dry_run should list them.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, MAIN, sample())
        touch(folder, "Lorem - Copy.cho", b"{title: Lorem Ipsum}\n")
        touch(folder, "Lorem - Blues.cho", b"{title: Lorem Ipsum}\n{x_arrangement: blues}\n")

        # Act
        lines = block(tmp_path, folder, songs).splitlines()

        # Assert
        assert "  - other .cho: Lorem - Copy.cho" in lines
        assert "  - other .cho: Lorem - Blues.cho (arrangement: blues)" in lines

    def test_lists_lock_files_and_unrecognized_word_files_without_opening_them(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When lock files and an unrecognized Word file are in a folder, none is opened.

        The chart beside them is read.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        lock_names = ["~$rem Ipsum - G.docx", ".~lock.Lorem Ipsum - G.docx#", "~$rem.cho"]
        songs, folder = one_song(tmp_path)
        write_chart(folder, MAIN, sample())
        for name in lock_names:
            touch(folder, name)
        touch(folder, "Lorem notes.docx")
        forbid_files(monkeypatch, names=["Lorem notes.docx"])

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert f"read: {MAIN}" in text
        for name in lock_names:
            assert f"lock file, not opened: {name}" in text
        notice = "Word file with a name the catalog does not recognize, not read: Lorem notes.docx"
        assert notice in text

    def test_says_a_lyrics_doc_is_not_something_to_import(self, tmp_path: Path) -> None:
        """When a folder holds only an old .doc lyrics file, run_dry_run should find nothing.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        touch(folder, "Lorem - lyrics.doc")

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert "state: nothing to import" in text

    def test_reports_an_unexpected_error_in_one_folder_without_its_message(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When one folder raises an unexpected error, only its entry should say so.

        The error's message is not printed, and the other folder's entry is complete.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs = tmp_path / "Songs"
        write_chart(song_folder(songs, "Dolor Sit"), "Dolor Sit - G.docx", sample())
        write_chart(song_folder(songs, "Lorem Ipsum"), MAIN, sample())
        real = import_file

        def failing(path: Path, options: object = None) -> object:
            if path.name == "Dolor Sit - G.docx":
                raise IndexError("lorem ipsum dolor")
            return real(path, options)  # type: ignore[arg-type]

        monkeypatch.setattr("songsheets.commands.catalog.import_file", failing)

        # Act
        report = run(songs)

        # Assert
        assert "internal error: IndexError (message not printed)" in details(report, "Dolor Sit")
        assert "lorem ipsum dolor" not in report
        assert f"read: {MAIN}" in details(report, "Lorem Ipsum")

    def test_converts_a_doc_chart_from_a_copy_outside_the_songs_folder(
        self, tmp_path: Path
    ) -> None:
        """When the chart is an old .doc, run_dry_run should convert a copy of it.

        The converter is never given the file in the Songs folder.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        touch(folder, "Lorem Ipsum - G.doc")
        given: list[Path] = []
        targets: list[Path] = []

        def to_docx(source: Path, target: Path) -> Path:
            given.append(source)
            targets.append(target)
            return copy_as_docx(source, target)

        # Act
        text = block(tmp_path, folder, songs, to_docx=to_docx)

        # Assert
        assert [path.name for path in given] == ["Lorem Ipsum - G.doc"]
        assert songs not in given[0].parents
        assert songs not in targets[0].parents
        assert "converted from .doc" in text

    def test_says_a_doc_that_cannot_be_converted_could_not_be_read(self, tmp_path: Path) -> None:
        """When the conversion of a .doc fails, run_dry_run should give the reason.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        touch(folder, "Lorem Ipsum - G.doc")

        def to_docx(source: Path, target: Path) -> Path:
            raise RenderError("lorem")

        # Act
        text = block(tmp_path, folder, songs, to_docx=to_docx)

        # Assert
        assert "state: could not be read" in text
        assert "could not be converted from .doc: lorem" in text

    def test_says_a_doc_whose_conversion_raises_value_error_by_type_name_only(
        self, tmp_path: Path
    ) -> None:
        """When the conversion of a .doc raises ValueError, run_dry_run should name its type only.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        touch(folder, "Lorem Ipsum - G.doc")

        def to_docx(source: Path, target: Path) -> Path:
            raise ValueError("lorem secret message")

        # Act
        text = block(tmp_path, folder, songs, to_docx=to_docx)

        # Assert
        assert "state: could not be read" in text
        assert "could not be converted from .doc: ValueError" in text
        assert "lorem secret message" not in text
        assert "internal error" not in text

    def test_runs_the_round_trip_on_a_copy_outside_the_songs_folder(self, tmp_path: Path) -> None:
        """When a chart is read, run_dry_run should draw only files outside the Songs folder.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, MAIN, sample())
        drawn: list[Path] = []

        def draw(path: Path) -> Sequence[Page]:
            drawn.append(path)
            return font_width_draw(path)

        # Act
        text = block(tmp_path, folder, songs, draw=draw)

        # Assert
        assert drawn
        assert all(songs not in path.parents for path in drawn)
        assert "round trip: built again as" in text

    def test_reports_a_chart_the_importer_refuses_and_does_not_read_the_next(
        self, tmp_path: Path
    ) -> None:
        """When the chosen chart is refused, run_dry_run should stop there and total it.

        The next chart is listed in ``not chosen``.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        touch(folder, "Lorem Ipsum - G.docx", NOT_WORD, stamp=200)
        write_chart(folder, "Lorem Ipsum - A.docx", sample(), keys=("A",), stamp=100)

        # Act
        report = run(songs)

        # Assert
        text = details(report, "Lorem Ipsum")
        assert "state: could not be read: Lorem Ipsum - G.docx:" in text
        assert "Lorem Ipsum - A.docx: not read" in text
        assert "- Could not be read, or holds no chords: 1" in report

    def test_says_a_chart_with_no_chord_lines_holds_no_chords(self, tmp_path: Path) -> None:
        """When a chart by name holds no chord line, run_dry_run should say what it was read as.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        copy_lyrics(folder, MAIN)

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert "holds no chords (read as a" in text

    def test_counts_a_key_change_the_numbers_chart_lacks(self, tmp_path: Path) -> None:
        """When a numbers chart has no key cue beside a two-key chart, run_dry_run should count it.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, NUMBERS, sample(), stamp=200)
        write_chart(folder, "Lorem Ipsum - D,E.docx", sample(), keys=("D",), stamp=100)

        # Act
        report = run(songs)

        # Assert
        line = "key change: the key change of Lorem Ipsum - D,E.docx is not in the source"
        assert line in details(report, "Lorem Ipsum")
        assert "- Key change not in the source: 1" in report

    def test_totals_arrangements_from_variants_and_version_subfolders_and_writes_nothing(
        self, tmp_path: Path
    ) -> None:
        """When variants differ and a version subfolder has a chart, the totals should add them.

        No song source is written anywhere.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs = tmp_path / "Songs"
        first = song_folder(songs, "Dolor Sit")
        write_chart(first, "Dolor Sit - #.docx", sample(), stamp=300)
        changed = with_chord_changed(sample(), "Chorus", "Em")
        write_chart(first, "Dolor Sit - A.docx", changed, keys=("A",), stamp=200)
        write_chart(first, "Dolor Sit (blues) - G.docx", changed, stamp=100)
        second = song_folder(songs, "Lorem Ipsum")
        write_chart(second, MAIN, sample())
        version = song_folder(second, "Sit version")
        write_chart(version, MAIN, sample())

        # Act
        report = run(songs)

        # Assert
        total = (
            "Arrangements the real run would write: 3 (2 from variants, 1 from version subfolders)"
        )
        assert total in report
        assert list(songs.rglob("*.cho")) == []

    def test_a_capo_name_makes_a_variant_with_the_same_shapes_equal(self, tmp_path: Path) -> None:
        """When a capo variant has the main chart's shapes, run_dry_run should call it the same.

        The same file without the capo in its name has different chords.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        shapes = text_with(**{"{key:__G}": "{key: A}"})
        songs, folder = one_song(tmp_path, "Lorem Ipsum")
        write_chart(folder, MAIN, sample(), stamp=300)
        write_chart(folder, "Lorem Ipsum - A (G capo 2).docx", shapes, stamp=100)
        other_songs, other = one_song(tmp_path / "other", "Lorem Ipsum")
        write_chart(other, MAIN, sample(), stamp=300)
        write_chart(other, "Lorem Ipsum - A.docx", shapes, stamp=100)

        # Act
        capo = run(songs)
        plain = run(other_songs)

        # Assert
        assert "Lorem Ipsum - A (G capo 2).docx: same chords" in capo
        assert "Arrangements the real run would write: 0" in capo
        assert "Lorem Ipsum - A.docx: different chords" in plain

    @pytest.mark.parametrize(
        ("name", "keys", "arrangement"),
        [
            ("Lorem Ipsum - A.docx", ("A",), "Lorem Ipsum - A.cho"),
            ("Lorem Ipsum (blues) - G.docx", None, "Lorem Ipsum - blues.cho"),
        ],
    )
    def test_says_how_many_chords_differ_and_names_the_arrangement(
        self, tmp_path: Path, name: str, keys: tuple[str, ...] | None, arrangement: str
    ) -> None:
        """When one chord of the chorus differs, run_dry_run should name it and the file.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, MAIN, sample(), stamp=300)
        changed = with_chord_changed(sample(), "Chorus", "Em")
        write_chart(folder, name, changed, keys=keys, stamp=100)

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert f"{name}: different chords: 1 chord in Chorus; would write {arrangement}" in text

    def test_counts_the_name_of_a_second_arrangement_with_the_same_note(
        self, tmp_path: Path
    ) -> None:
        """When two differing variants have one note, the second should be named ``blues 2``.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, MAIN, sample(), stamp=300)
        changed = with_chord_changed(sample(), "Chorus", "Em")
        write_chart(folder, "Lorem Ipsum (blues) - G.docx", changed, stamp=200)
        write_chart(folder, "Lorem Ipsum (blues) - A.docx", changed, keys=("A",), stamp=100)

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        first = "Lorem Ipsum (blues) - G.docx: different chords: 1 chord in Chorus; would write"
        assert f"{first} Lorem Ipsum - blues.cho" in text
        assert "would write Lorem Ipsum - blues 2.cho (the name blues was taken)" in text

    @pytest.mark.parametrize("taken_by", ["subfolder", "source"])
    def test_counts_the_name_of_an_arrangement_a_version_or_source_already_holds(
        self, tmp_path: Path, taken_by: str
    ) -> None:
        """When a version subfolder or a .cho already holds ``Blues``, the name should be counted.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, MAIN, sample(), stamp=300)
        changed = with_chord_changed(sample(), "Chorus", "Em")
        write_chart(folder, "Lorem Ipsum (blues) - G.docx", changed, stamp=100)
        if taken_by == "subfolder":
            write_chart(song_folder(folder, "Blues"), MAIN, sample())
        else:
            touch(folder, "Lorem - Other.cho", b"{title: Lorem Ipsum}\n{x_arrangement: Blues}\n")

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert "would write Lorem Ipsum - blues 2.cho (the name blues was taken)" in text

    def test_refuses_an_arrangement_whose_file_exists_and_counts_none(self, tmp_path: Path) -> None:
        """When the arrangement's file exists without a name in it, run_dry_run should refuse it.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, MAIN, sample(), stamp=300)
        changed = with_chord_changed(sample(), "Chorus", "Em")
        write_chart(folder, "Lorem Ipsum (blues) - G.docx", changed, stamp=100)
        touch(folder, "Lorem Ipsum - blues.cho", b"{title: Lorem Ipsum}\n")

        # Act
        report = run(songs)

        # Assert
        assert "would be refused: Lorem Ipsum - blues.cho exists" in details(report, "Lorem Ipsum")
        assert "Arrangements the real run would write: 0" in report

    def test_counts_a_variant_with_no_section_in_common_as_different(self, tmp_path: Path) -> None:
        """When no section of a variant has a name of the main chart, it should count as different.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, MAIN, sample(), stamp=300)
        other = text_with(
            **{
                "Verse__1}": "Verse 4}",
                "Verse__2}": "Verse 5}",
                "Verse__3}": "Verse 6}",
                "{start_of_chorus}": "{start_of_chorus: Bridge}",
                "{x_roadmap:__V1-C-V2-C-V3-CC}\n": "",
            }
        )
        write_chart(folder, "Lorem Ipsum - A.docx", other, keys=("A",), stamp=100)

        # Act
        report = run(songs)

        # Assert
        text = details(report, "Lorem Ipsum")
        assert "Lorem Ipsum - A.docx: no section in common" in text
        assert "Arrangements the real run would write: 1 (1 from variants" in report

    def test_counts_a_variant_that_cannot_be_read(self, tmp_path: Path) -> None:
        """When a variant is not a Word file, run_dry_run should say it could not be read.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, MAIN, sample(), stamp=300)
        touch(folder, "Lorem Ipsum - A.docx", NOT_WORD, stamp=100)

        # Act
        report = run(songs)

        # Assert
        assert "Lorem Ipsum - A.docx: could not be read:" in details(report, "Lorem Ipsum")
        assert "- Variants that could not be read: 1" in report

    def test_does_not_compare_variants_when_the_file_read_gives_no_key(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the file read has no key, every variant should be left uncompared.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        touch(folder, "Lorem Ipsum - G.txt", CHORDS_TEXT.encode())
        write_chart(folder, "Lorem Ipsum (blues) - G.docx", sample())
        real = import_file

        def keyless(path: Path, options: object = None) -> Imported:
            result = real(path, options)  # type: ignore[arg-type]
            return replace(result, song=replace(result.song, key=None))

        monkeypatch.setattr("songsheets.commands.catalog.import_file", keyless)

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        line = "Lorem Ipsum (blues) - G.docx: not compared: the file read gives no key"
        assert line in text

    def test_lists_each_kind_of_subfolder_with_its_wording(self, tmp_path: Path) -> None:
        """When a folder has mashup, hidden and version subfolders, its block should list all.

        Each mashup folder has a Details block of its own.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, MAIN, sample())
        mashup = song_folder(folder, "mashup- Lorem + Ipsum")
        write_chart(mashup, "mashup- Lorem + Ipsum - G.docx", sample())
        write_chart(song_folder(folder, "Mashup of Dolor"), "Mashup of Dolor - G.docx", sample())
        song_folder(folder, "__MACOSX")
        touch(song_folder(folder, "thumbnail"), "a.png")
        write_chart(song_folder(folder, "Dolor version"), MAIN, sample())

        # Act
        report = run(songs)

        # Assert
        assert "Lorem Ipsum/mashup- Lorem + Ipsum" in headings(report)
        assert "Lorem Ipsum/Mashup of Dolor" in headings(report)
        text = details(report, "Lorem Ipsum")
        assert "mashup- Lorem + Ipsum: a song folder of its own (see its entry)" in text
        assert "Mashup of Dolor: a song folder of its own (see its entry)" in text
        assert "__MACOSX: not read: on the never-read list" in text
        assert "thumbnail: not read: on the never-read list" in text
        assert (
            "Dolor version: version: would write Dolor version/Dolor version.cho"
            " as the arrangement Dolor version" in text
        )

    def test_describes_a_folder_inside_a_mashup_and_versions_that_cannot_be_used(
        self, tmp_path: Path
    ) -> None:
        """When subfolders are in a mashup, unreadable or without a chart, each should say so.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs = tmp_path / "Songs"
        mashup = song_folder(songs, "mashup- Lorem + Ipsum")
        write_chart(mashup, "mashup- Lorem + Ipsum - G.docx", sample())
        song_folder(mashup, "Inner")
        folder = song_folder(songs, "Lorem Ipsum")
        write_chart(folder, MAIN, sample())
        touch(song_folder(folder, "Dolor version"), MAIN, NOT_WORD)
        touch(song_folder(folder, "Extras"), "a.pdf")

        # Act
        report = run(songs)

        # Assert
        assert "Inner: not read: a folder inside a mashup folder" in details(
            report, "mashup- Lorem + Ipsum"
        )
        text = details(report, "Lorem Ipsum")
        assert "Dolor version: version: could not be read:" in text
        assert "Extras: not read: holds no chart (1 .pdf)" in text
        assert "(0 from variants, 0 from version subfolders)" in report

    def test_still_reads_a_version_subfolder_when_the_folder_has_a_source(
        self, tmp_path: Path
    ) -> None:
        """When a folder has its source, a version subfolder should still give an arrangement.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        touch(folder, "Lorem Ipsum.cho")
        write_chart(song_folder(folder, "Blues"), MAIN, sample())

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert "state: already has a song source" in text
        assert "Blues: version: would write Blues/Blues.cho as the arrangement Blues" in text

    def test_lists_the_song_folders_and_not_the_containers_or_hidden_folders(
        self, tmp_path: Path
    ) -> None:
        """When the Songs folder has a container and hidden folders, only songs get a block.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs = tmp_path / "Songs"
        song_folder(songs, "Psalms/Lorem")
        song_folder(songs, "Lorem Ipsum")
        song_folder(songs, "__About")
        song_folder(songs, "__MACOSX")

        # Act
        report = run(songs)

        # Assert
        assert headings(report) == ["Lorem Ipsum", "Psalms/Lorem"]

    def test_reports_a_folder_that_cannot_be_listed_and_goes_on(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When one song folder cannot be listed, its entry should say so and the rest go on.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs = tmp_path / "Songs"
        song_folder(songs, "Dolor Sit")
        write_chart(song_folder(songs, "Lorem Ipsum"), MAIN, sample())
        real = survey

        def failing(folder: Path, song_name: str) -> object:
            if folder.name == "Dolor Sit":
                raise PermissionError(13, "Permission denied")
            return real(folder, song_name)

        monkeypatch.setattr("songsheets.commands.catalog.survey", failing)

        # Act
        report = run(songs)

        # Assert
        assert "state: could not be listed: Permission denied" in details(report, "Dolor Sit")
        assert f"read: {MAIN}" in details(report, "Lorem Ipsum")

    def test_raises_when_the_walk_fails(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the Songs folder cannot be walked, run_dry_run should raise CommandError.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, _ = one_song(tmp_path)

        def failing(root: Path) -> object:
            raise PermissionError(13, "Permission denied")

        monkeypatch.setattr("songsheets.commands.catalog.song_folders", failing)

        # Act / Assert
        with pytest.raises(CommandError, match="could not be listed"):
            run(songs)

    def test_says_how_each_road_map_token_was_matched(self, tmp_path: Path) -> None:
        """When a road map has a token that names a section and one that does not, both are said.

        Both tokens are in the tally.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        source = text_with(
            **{
                "{start_of_verse:__Verse__2}": "{start_of_verse: Pre-Chorus}",
                "V1-C-V2-C-V3-CC": "V1-PC-C-X",
            }
        )
        write_chart(folder, MAIN, source)

        # Act
        report = run(songs)

        # Assert
        text = details(report, "Lorem Ipsum")
        assert "PC = Pre-Chorus" in text
        assert "X = road map token X" in text
        assert tally_row(report, "PC | ")
        assert tally_row(report, "X | ")

    def test_lists_the_details_in_walk_order_with_a_mashup_after_its_song(
        self, tmp_path: Path
    ) -> None:
        """When a song folder holds a mashup, its block should come straight after the song's.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs = tmp_path / "Songs"
        song_folder(songs, "Sit Amet")
        folder = song_folder(songs, "Lorem Ipsum")
        song_folder(folder, "mashup- Lorem + Ipsum")
        song_folder(songs, "Dolor Sit")

        # Act
        report = run(songs)

        # Assert
        assert headings(report) == [
            "Dolor Sit",
            "Lorem Ipsum",
            "Lorem Ipsum/mashup- Lorem + Ipsum",
            "Sit Amet",
        ]

    def test_lists_the_labels_in_order_and_tallies_one_folder_per_label(
        self, tmp_path: Path
    ) -> None:
        """When two folders hold the sample, the labels line and the tally should show them.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs = tmp_path / "Songs"
        write_chart(song_folder(songs, "Dolor Sit"), "Dolor Sit - G.docx", sample())
        write_chart(song_folder(songs, "Lorem Ipsum"), MAIN, sample())

        # Act
        report = run(songs)

        # Assert
        assert "labels: Verse 1, Chorus, Verse 2, Verse 3" in details(report, "Lorem Ipsum")
        assert "| Verse 1 | 2 |" in report
        assert "| Chorus | 2 |" in report

    def test_never_prints_a_label_that_is_not_on_the_house_list(self, tmp_path: Path) -> None:
        """When a section's label is three words, the report should count them and print none.

        The report holds none of the source's lyric lines either, and a road map token that
        matched the label by a guess shows the section by its number.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        source = text_with(
            **{
                "{start_of_verse:__Verse__1}": "{start_of_verse: Lorem ipsum dolor}",
                "V1-C-V2-C-V3-CC": "Lo-C",
            }
        )
        write_chart(folder, MAIN, source)
        lyrics = [
            line.lyric
            for item in source.body
            if isinstance(item, Section)
            for line in item.lines
            if line.kind is LineKind.LYRIC and line.lyric.strip()
        ]

        # Act
        report = run(songs)

        # Assert
        assert "Lorem ipsum dolor" not in report
        assert all(lyric not in report for lyric in lyrics)
        text = details(report, "Lorem Ipsum")
        assert "a label not on the house list (3 words, not printed)" in text
        assert "Lo = section 1 (matched by a guess)" in text

    def test_never_prints_the_songs_temporary_or_home_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When an error text holds those folders, the report should hold their stand-ins.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
        songs, folder = one_song(tmp_path)
        touch(folder, "Lorem Ipsum - G.doc")
        home = tmp_path / "home"
        message = f"{tempfile.gettempdir()}\\lorem\\x.doc failed; {home}\\y; {songs}\\z"

        def to_docx(source: Path, target: Path) -> Path:
            raise RenderError(message)

        # Act
        report = run(songs, to_docx=to_docx)

        # Assert
        assert str(songs) not in report
        assert tempfile.gettempdir() not in report
        assert str(home) not in report
        assert "<temp>" in report
        assert "<home>" in report
        assert "<Songs>" in report

    def test_shows_every_part_of_an_entry(self, tmp_path: Path) -> None:
        """When a folder has a numbers chart, every outcome of variant and a subfolder, all show.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, NUMBERS, sample(), stamp=900)
        write_chart(folder, "Lorem Ipsum - A.docx", sample(), keys=("A",), stamp=800)
        changed = with_chord_changed(sample(), "Chorus", "Em")
        write_chart(folder, "Lorem Ipsum - Bb.docx", changed, keys=("Bb",), stamp=700)
        touch(folder, "Lorem Ipsum - D.docx", NOT_WORD, stamp=600)
        copy_lyrics(folder, "Lorem Ipsum - E.docx")
        other = text_with(
            **{
                "Verse__1}": "Verse 4}",
                "Verse__2}": "Verse 5}",
                "Verse__3}": "Verse 6}",
                "{start_of_chorus}": "{start_of_chorus: Bridge}",
                "{x_roadmap:__V1-C-V2-C-V3-CC}\n": "",
            }
        )
        write_chart(folder, "Lorem Ipsum (bridge) - G.docx", other, stamp=500)
        write_chart(folder, "Lorem Ipsum - G (large print).docx", sample(), stamp=400)
        write_chart(song_folder(folder, "Blues"), MAIN, sample())
        touch(folder, "Lorem - Copy.cho", b"{title: Lorem Ipsum}\n")

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        for wanted in (
            "read:",
            "not chosen:",
            "key:",
            "sections:",
            "round trip:",
            "largest move",
            "notes:",
            "same chords",
            "different chords",
            "no section in common",
            "holds no chords",
            "could not be read",
            "would write",
            "subfolders:",
            "other .cho",
        ):
            assert wanted in text

    def test_calls_progress_once_per_song_folder(self, tmp_path: Path) -> None:
        """When the run starts a folder, progress should be told its place and name.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs = tmp_path / "Songs"
        song_folder(songs, "Lorem Ipsum")
        song_folder(songs, "Dolor Sit")
        told: list[str] = []

        # Act
        run(songs, progress=told.append)

        # Assert
        assert told == ["[1/2] Dolor Sit", "[2/2] Lorem Ipsum"]

    def test_starts_with_the_title_and_the_day(self, tmp_path: Path) -> None:
        """When the report is made, it should begin with its title and the day of the run.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, _ = one_song(tmp_path)

        # Act
        report = run(songs)

        # Assert
        assert report.startswith("# ChordPro catalog report")
        assert "Dry run of 2026-12-26." in report

    def test_changes_nothing_under_the_songs_folder(self, tmp_path: Path) -> None:
        """When a tree has a folder of each kind, a run should leave every path as it was.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs = tmp_path / "Songs"
        numbers = song_folder(songs, "Lorem Ipsum")
        write_chart(numbers, NUMBERS, sample(), stamp=300)
        write_chart(numbers, MAIN, with_chord_changed(sample(), "Chorus", "Em"), stamp=200)
        write_chart(song_folder(numbers, "Blues"), MAIN, sample())
        song_folder(numbers, "mashup- Lorem + Ipsum")
        touch(song_folder(songs, "Dolor Sit"), "Dolor Sit.cho")
        touch(song_folder(songs, "Sit Amet"), "Sit Amet - G.doc")
        song_folder(songs, "Amet Sit")
        before = tree_listing(songs)

        # Act
        run(songs)

        # Assert
        assert changed_paths(before, tree_listing(songs)) == 0

    def test_keeps_the_file_name_in_the_round_trip_heading_when_a_label_is_a_word_of_it(
        self, tmp_path: Path
    ) -> None:
        """When a label is a word of the folder's name, the round trip heading should keep the name.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path, "Dolor Sit")
        source = text_with(**{VERSE_1: "{start_of_verse: Dolor}", NO_ROADMAP: ""})
        write_chart(folder, "Dolor Sit - G.docx", source)

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert "a label not on the house list (1 word, not printed)" in text
        assert "compared with Dolor Sit - G.docx" in text

    def test_does_not_print_two_labels_that_one_road_map_token_matches(
        self, tmp_path: Path
    ) -> None:
        """When a token matches two labels, the message should be printed without either.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        source = text_with(
            **{
                VERSE_1: "{start_of_verse: Lorem ipsum dolor}",
                VERSE_2: "{start_of_verse: Lorem ipsum sit}",
                ROADMAP: "Lo-C",
            }
        )
        write_chart(folder, MAIN, source)

        # Act
        report = run(songs)

        # Assert
        assert "Lorem ipsum dolor" not in report
        assert "Lorem ipsum sit" not in report
        assert "matches more than one section" in report

    def test_does_not_print_a_label_or_path_of_a_round_trip_that_was_not_run(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the build refuses, the reason should be printed without label or Songs path.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, MAIN, text_with(**{VERSE_1: "{start_of_verse: Lorem ipsum dolor}"}))
        reason = f"Lorem ipsum dolor refused at {songs}\\x"
        monkeypatch.setattr(
            "songsheets.commands.catalog.round_trip",
            lambda imported, original, *, draw: not_run(reason),
        )

        # Act
        report = run(songs)

        # Assert
        assert "round trip: not run:" in report
        assert "Lorem ipsum dolor" not in report
        assert str(songs) not in report

    def test_does_not_print_a_label_held_by_an_importer_note(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When an importer note names a label off the house list, the report should not.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, MAIN, text_with(**{VERSE_1: "{start_of_verse: Lorem ipsum dolor}"}))
        note = Note(NoteKind.GUESSED, "Lorem ipsum dolor, line 2: lorem")
        patch_import(monkeypatch, lambda result: replace(result, notes=(*result.notes, note)))

        # Act
        report = run(songs)

        # Assert
        assert "note: guessed:" in report
        assert "Lorem ipsum dolor" not in report

    def test_cleans_the_songs_path_from_a_failed_copy(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the copy of a chart fails, the reason should not hold the Songs path.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, MAIN, sample())

        def failing(source: object, target: object) -> object:
            raise OSError(f"{songs}\\y failed")

        monkeypatch.setattr("songsheets.commands.catalog.shutil.copyfile", failing)

        # Act
        report = run(songs)

        # Assert
        assert str(songs) not in report
        assert "<Songs>" in report

    def test_cleans_the_songs_path_from_a_folder_that_cannot_be_surveyed(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a song folder or a version subfolder cannot be surveyed, no Songs path is printed.

        The song folder's entry says so; a failing subfolder is "not read" and the song folder
        keeps the file it read.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs = tmp_path / "Songs"
        write_chart(song_folder(songs, "Dolor Sit"), "Dolor Sit - G.docx", sample())
        lorem = song_folder(songs, "Lorem Ipsum")
        write_chart(lorem, MAIN, sample())
        song_folder(lorem, "Blues")
        real = survey

        def failing(folder: Path, song_name: str) -> object:
            if folder.name in ("Dolor Sit", "Blues"):
                raise PermissionError(f"{songs}\\z")
            return real(folder, song_name)

        monkeypatch.setattr("songsheets.commands.catalog.survey", failing)

        # Act
        report = run(songs)

        # Assert
        assert str(songs) not in report
        assert "state: could not be listed: <Songs>" in details(report, "Dolor Sit")
        text = details(report, "Lorem Ipsum")
        assert "Blues: not read: could not be listed: <Songs>" in text
        assert f"read: {MAIN}" in text

    def test_cleans_the_songs_path_from_a_key_echo_and_from_the_walk(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the key echo or the walk's error holds the Songs path, it should be replaced.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, NUMBERS, sample())

        def echoing(folder: Path, name: str, echo: Callable[[str], None]) -> None:
            echo(f"not used for the key: {songs}\\x")

        monkeypatch.setattr("songsheets.commands.catalog.reference_key", echoing)

        # Act
        report = run(songs)

        # Assert
        assert "key: not used for the key: <Songs>" in report
        assert str(songs) not in report

    def test_cleans_the_songs_path_from_the_walk_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the walk fails on a path in the Songs folder, the error should not print it.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, _ = one_song(tmp_path)

        def failing(root: Path) -> object:
            raise PermissionError(13, "denied", str(songs / "x"))

        monkeypatch.setattr("songsheets.commands.catalog.song_folders", failing)

        # Act
        with pytest.raises(CommandError) as raised:
            run(songs)

        # Assert
        assert str(songs) not in str(raised.value)
        assert "<Songs>" in str(raised.value)

    @pytest.mark.parametrize(("specs", "expected"), NOT_CHOSEN)
    def test_words_why_each_candidate_was_not_chosen(
        self, tmp_path: Path, specs: list[tuple[str, str, int]], expected: str
    ) -> None:
        """When a candidate is not the file read, its ``not chosen`` line should say why.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        build_files(folder, specs)

        # Act
        lines = block(tmp_path, folder, songs).splitlines()

        # Assert
        assert f"  - {expected}" in lines

    def test_says_none_for_a_missing_road_map_and_lists_the_header_details(
        self, tmp_path: Path
    ) -> None:
        """When a chart has no road map, its block should say none and name what the header lacks.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, MAIN, text_with(**{NO_ROADMAP: ""}))

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert "road map: none" in text
        found = (
            "header: found composer, copyright, CCLI song number, tempo; not found time, road map"
        )
        assert found in text

    def test_says_none_for_a_song_with_no_sections_and_lists_what_was_left_behind(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a lyrics sheet gives no section, its block should say so, and what was left behind.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        copy_lyrics(folder, "Lorem Ipsum - lyrics.docx")
        patch_import(
            monkeypatch,
            lambda result: replace(
                result, song=replace(result.song, body=()), left_behind={"images": 2, "tabs": 1}
            ),
        )

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert "labels: none" in text
        assert "sections: 0; no chords" in text
        assert "left behind: images 2" in text
        assert "tabs" not in text

    def test_says_where_a_numbers_chart_takes_its_key_from(self, tmp_path: Path) -> None:
        """When a keyed chart is named for a minor key, the key line should say what it was.

        With no keyed chart, the line says so.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, NUMBERS, sample(), stamp=100)
        write_chart(folder, "Lorem Ipsum - Em.docx", sample(), stamp=200)
        other_songs, other = one_song(tmp_path / "other")
        write_chart(other, NUMBERS, sample())

        # Act
        respelled = block(tmp_path, folder, songs)
        alone = block(tmp_path, other, other_songs)

        # Assert
        line = (
            "key: G, from Em, the key of Lorem Ipsum - Em.docx "
            "(the folder's newest plain keyed chart)"
        )
        assert line in respelled
        assert "key: C (the folder has no plain keyed chart)" in alone

    def test_says_a_partial_chart_is_the_source(self, tmp_path: Path) -> None:
        """When the only chart is a partial chart, its block should say sections are missing.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, "Lorem Ipsum - G (chorus only).docx", sample())

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert "the source is from a partial chart (sections missing)" in text

    def test_names_the_other_charts_and_folders_of_a_version_subfolder(
        self, tmp_path: Path
    ) -> None:
        """When a version subfolder has more charts and folders, its line should count them.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        version = song_folder(folder, "Blues")
        write_chart(version, MAIN, sample(), stamp=300)
        write_chart(version, "Lorem Ipsum - A.docx", sample(), keys=("A",), stamp=100)
        song_folder(version, "Inner")

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        line = (
            "Blues: version: would write Blues/Blues.cho as the arrangement Blues; "
            "other charts, not compared: Lorem Ipsum - A.docx; 1 folders inside, not read"
        )
        assert line in text

    def test_counts_several_differing_chords(self, tmp_path: Path) -> None:
        """When two chords differ, the line should say ``2 chords`` and both sections.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        write_chart(folder, MAIN, sample(), stamp=300)
        changed = with_chord_changed(with_chord_changed(sample(), "Chorus", "Em"), "Verse 1", "Em")
        write_chart(folder, "Lorem Ipsum - A.docx", changed, keys=("A",), stamp=100)

        # Act
        text = block(tmp_path, folder, songs)

        # Assert
        assert "different chords: 2 chords in Verse 1, Chorus" in text

    @pytest.mark.parametrize("case", ["capo", "section key"])
    def test_does_not_count_a_key_change_that_is_not_lost(self, tmp_path: Path, case: str) -> None:
        """When the two-key name is a capo name, or a section has a key, nothing is lost.

        Function under test: :func:`songsheets.commands.catalog.run_dry_run`
        """
        # Arrange
        songs, folder = one_song(tmp_path)
        if case == "capo":
            write_chart(folder, NUMBERS, sample(), stamp=200)
            write_chart(folder, "Lorem Ipsum - A (G capo 2).docx", sample(), stamp=100)
        else:
            with_key = text_with(
                **{"{start_of_verse:__Verse__3}": "{key: A}\n{start_of_verse: Verse 3}"}
            )
            write_chart(folder, NUMBERS, with_key, stamp=200)
            write_chart(folder, "Lorem Ipsum - D,E.docx", sample(), keys=("D",), stamp=100)

        # Act
        report = run(songs)

        # Assert
        assert "key change:" not in details(report, "Lorem Ipsum")
        assert "- Key change not in the source: 0" in report
