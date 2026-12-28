"""Tests of `sheets catalog` from the command line, and the proof that it writes no file."""

from __future__ import annotations

import contextlib
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import ClassVar

import pytest

from songsheets import cli, profile
from songsheets.commands import CommandError, catalog
from tests.build_tree import NoDrawings
from tests.catalog_tree import sample, sample_text, song_folder, touch, tree_listing, write_chart
from tests.docx_helpers import FIXTURES

pytestmark = pytest.mark.usefixtures("lorem_license")

FIRST_LINE = "# ChordPro catalog report"
KEYED = "Lorem Ipsum - G.docx"
NUMBERS = "Lorem Ipsum - #.docx"
NOTES = "lorem ipsum notes, not a report\n"


def copy_as_docx(source: Path, folder: Path) -> Path:
    """Stand in for LibreOffice: copy the keyed Lorem chart into ``folder`` as a .docx."""
    path = folder / f"{source.stem}.docx"
    shutil.copy(FIXTURES / "lorem-sample-keyed.docx", path)
    return path


@pytest.fixture(autouse=True)
def stand_ins(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stand in for LibreOffice in the command: font-width drawings and a copying conversion."""
    monkeypatch.setattr(catalog, "Drawings", NoDrawings)
    monkeypatch.setattr(
        catalog, "convert", lambda source, folder, _kind, **_: copy_as_docx(source, folder)
    )


@pytest.fixture
def songs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A Songs folder with one numbers chart, one keyed chart and a text chart; a work folder."""
    root = tmp_path / "Songs"
    both = song_folder(root, "Lorem Ipsum")
    write_chart(both, NUMBERS, sample())
    write_chart(both, KEYED, sample())
    text = song_folder(root, "Dolor Sit")
    (text / "Dolor Sit.txt").write_text(
        "Dolor Sit\n\nVerse 1\nG         C\nLorem ipsum dolor sit\n", encoding="utf-8"
    )
    (tmp_path / "work").mkdir()
    monkeypatch.setenv(profile.SONGS_ENV, str(root))
    monkeypatch.chdir(tmp_path / "work")
    return root


def every_kind(root: Path) -> None:
    """Add one folder of each kind of spec section 4 to ``root``."""
    write_chart(song_folder(root, "Numbers"), "Numbers - #.docx", sample())
    keyed = song_folder(root, "Keyed")
    write_chart(keyed, "Keyed - G.docx", sample())
    write_chart(keyed, "Keyed - A.docx", sample(), keys=("A",), stamp=1_700_000_100)
    text = song_folder(root, "Text")
    (text / "Text.txt").write_text(
        "Text\n\nVerse 1\nG         C\nLorem ipsum dolor sit\n", encoding="utf-8"
    )
    write_chart(song_folder(root, "Noted"), "Noted (blues) - G.docx", sample())
    write_chart(song_folder(root, "Large"), "Large - G (large print).docx", sample())
    lyrics = song_folder(root, "Words")
    shutil.copy(FIXTURES / "lorem-sample-lyrics.docx", lyrics / "Words - lyrics.docx")
    touch(song_folder(root, "Pdf"), "Pdf.pdf")
    own = song_folder(root, "Source")
    (own / "Source.cho").write_text(sample_text(), encoding="utf-8")


class TestCatalogCommand:
    """Tests of `sheets catalog` from the command line."""

    def test_refuses_without_dry_run_before_reading_any_setting(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --dry-run is not given, sheets catalog should refuse, even with no settings.

        Function under test: :func:`songsheets.commands.catalog._run`
        """
        # Arrange
        monkeypatch.delenv("SONGSHEETS_SONGS", raising=False)

        # Act
        status = cli.main(["catalog"])

        # Assert
        assert status == 1
        assert "--dry-run" in capsys.readouterr().err

    def test_prints_the_report_and_one_progress_line_per_folder(
        self, songs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --dry-run is given with no --report, the command should print the report.

        Standard output holds the report, standard error one ``[i/n]`` line per song folder,
        and neither the Songs folder nor the working folder changes.

        Function under test: :func:`songsheets.commands.catalog._run`
        """
        # Arrange
        before = tree_listing(songs)
        work_before = tree_listing(tmp_path / "work")

        # Act
        status = cli.main(["catalog", "--dry-run"])

        # Assert
        out, err = capsys.readouterr()
        assert status == 0
        assert out.startswith(FIRST_LINE)
        assert [line[:6] for line in err.splitlines()] == ["[1/2] ", "[2/2] "]
        assert tree_listing(songs) == before
        assert tree_listing(tmp_path / "work") == work_before

    def test_writes_the_report_to_the_file_and_changes_nothing_in_the_songs_folder(
        self, songs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --report names a file outside the Songs folder, the command should write it there.

        The tree holds one folder of each kind of spec section 4; each gets a Details heading.

        Function under test: :func:`songsheets.commands.catalog._run`
        """
        # Arrange
        every_kind(songs)
        before = tree_listing(songs)
        report = tmp_path / "report.md"

        # Act
        status = cli.main(["catalog", "--dry-run", "--report", str(report)])

        # Assert
        text = report.read_text(encoding="utf-8")
        details = text[text.index("\n## Details\n") :]
        assert status == 0
        assert capsys.readouterr().out == "report.md: written\n"
        assert text.startswith(FIRST_LINE)
        for name in ("Numbers", "Keyed", "Text", "Noted", "Large", "Words", "Pdf", "Source"):
            assert f"\n### {name}\n" in details
        assert tree_listing(songs) == before

    @pytest.mark.parametrize("where", ["in full", "relative"])
    def test_refuses_a_report_inside_the_songs_folder(
        self,
        songs: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        where: str,
    ) -> None:
        """When --report is inside the Songs folder, the command should refuse before the run.

        Function under test: :func:`songsheets.commands.catalog._run`
        """
        # Arrange
        before = tree_listing(songs)

        def fail(*_: object, **__: object) -> str:
            raise AssertionError("the dry run must not start")

        monkeypatch.setattr(catalog, "run_dry_run", fail)
        if where == "in full":
            argument = str(songs / "report.md")
        else:
            monkeypatch.chdir(songs)
            argument = "report.md"

        # Act
        status = cli.main(["catalog", "--dry-run", "--report", argument])

        # Assert
        assert status == 1
        assert "writes nothing in the Songs folder" in capsys.readouterr().err
        assert tree_listing(songs) == before

    def test_refuses_to_replace_a_notes_file(
        self, songs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --report names an existing notes file, the command should refuse and keep it.

        Function under test: :func:`songsheets.commands.catalog._run`
        """
        # Arrange
        notes = tmp_path / "notes.md"
        notes.write_text(NOTES, encoding="utf-8")

        # Act
        status = cli.main(["catalog", "--dry-run", "--report", str(notes)])

        # Assert
        assert status == 1
        assert "notes.md" in capsys.readouterr().err
        assert notes.read_text(encoding="utf-8") == NOTES

    def test_replaces_a_report_of_an_earlier_run(self, songs: Path, tmp_path: Path) -> None:
        """When --report names a report of an earlier run, the command should replace it.

        Function under test: :func:`songsheets.commands.catalog._run`
        """
        # Arrange
        reports = tmp_path / "reports"
        reports.mkdir()
        report = reports / "report.md"
        assert cli.main(["catalog", "--dry-run", "--report", str(report)]) == 0
        report.write_text(report.read_text(encoding="utf-8") + "\nlorem\n", encoding="utf-8")

        # Act
        status = cli.main(["catalog", "--dry-run", "--report", str(report)])

        # Assert
        text = report.read_text(encoding="utf-8")
        assert status == 0
        assert text.startswith(FIRST_LINE)
        assert not text.endswith("\nlorem\n")
        assert [path.name for path in reports.iterdir()] == ["report.md"]

    def test_refuses_a_report_in_a_folder_that_does_not_exist(
        self, songs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --report is in a missing folder, the command should refuse.

        Function under test: :func:`songsheets.commands.catalog._run`
        """
        # Arrange
        report = tmp_path / "missing" / "report.md"

        # Act
        status = cli.main(["catalog", "--dry-run", "--report", str(report)])

        # Assert
        assert status == 1
        assert "the folder does not exist" in capsys.readouterr().err

    def test_keeps_a_notes_file_that_appears_during_the_run(
        self,
        songs: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When a file of the report's name appears during the run, the command should keep it.

        Function under test: :func:`songsheets.commands.catalog._run`
        """
        # Arrange
        report = tmp_path / "report.md"

        def appear(*_: object, **__: object) -> str:
            report.write_text(NOTES, encoding="utf-8")
            return f"{FIRST_LINE}\n"

        monkeypatch.setattr(catalog, "run_dry_run", appear)

        # Act
        status = cli.main(["catalog", "--dry-run", "--report", str(report)])

        # Assert
        assert status == 1
        assert "report.md" in capsys.readouterr().err
        assert report.read_text(encoding="utf-8") == NOTES

    def test_names_the_songs_variable_when_it_is_not_set(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When SONGSHEETS_SONGS is not set, --dry-run should refuse and name the variable.

        Function under test: :func:`songsheets.commands.catalog._run`
        """
        # Arrange
        monkeypatch.delenv("SONGSHEETS_SONGS", raising=False)

        # Act
        status = cli.main(["catalog", "--dry-run"])

        # Assert
        assert status == 1
        assert "SONGSHEETS_SONGS" in capsys.readouterr().err

    def test_help_lists_both_options(self, capsys: pytest.CaptureFixture[str]) -> None:
        """When --help is given, sheets catalog should list --dry-run and --report.

        Function under test: :func:`songsheets.commands.catalog._add_arguments`
        """
        # Arrange & Act
        with pytest.raises(SystemExit) as stopped:
            cli.main(["catalog", "--help"])

        # Assert
        out = capsys.readouterr().out
        assert stopped.value.code == 0
        assert "--dry-run" in out
        assert "--report" in out


class RecordingDrawings(NoDrawings):
    """A ``Drawings`` stand-in that records whether it was closed."""

    closed = 0

    def close(self) -> None:
        """Count the close."""
        type(self).closed += 1


class TestCatalogCommandSettingsAndOutput:
    """More tests of `sheets catalog`: the order of refusals, cleanup and the output streams."""

    def test_refuses_without_dry_run_before_checking_the_report_path(
        self, songs: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --report is inside the Songs folder but --dry-run is missing, it should say so.

        Function under test: :func:`songsheets.commands.catalog._run`
        """
        # Arrange
        report = songs / "report.md"

        # Act
        status = cli.main(["catalog", "--report", str(report)])

        # Assert
        err = capsys.readouterr().err
        assert status == 1
        assert "not built yet" in err
        assert "writes nothing in the Songs folder" not in err

    def test_names_the_license_variable_when_it_is_not_set(
        self,
        songs: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When SONGSHEETS_CCLI_LICENSE is not set, --dry-run should refuse and name it.

        Function under test: :func:`songsheets.commands.catalog._run`
        """
        # Arrange
        monkeypatch.delenv("SONGSHEETS_CCLI_LICENSE", raising=False)

        # Act
        status = cli.main(["catalog", "--dry-run"])

        # Assert
        assert status == 1
        assert "SONGSHEETS_CCLI_LICENSE" in capsys.readouterr().err

    def test_closes_the_drawings_when_the_run_fails(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When run_dry_run raises CommandError, the command should still close the drawings.

        Function under test: :func:`songsheets.commands.catalog._run`
        """
        # Arrange
        RecordingDrawings.closed = 0
        monkeypatch.setattr(catalog, "Drawings", RecordingDrawings)

        def fail(*_: object, **__: object) -> str:
            raise CommandError("lorem")

        monkeypatch.setattr(catalog, "run_dry_run", fail)

        # Act
        status = cli.main(["catalog", "--dry-run"])

        # Assert
        assert status == 1
        assert RecordingDrawings.closed == 1

    def test_prints_exactly_the_report_on_standard_output(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When no --report is given, standard output should be the report text and nothing else.

        Function under test: :func:`songsheets.commands.catalog._run`
        """

        # Arrange
        def fake(*_: object, progress: object, **__: object) -> str:
            progress("[1/1] lorem")  # type: ignore[operator]
            return f"{FIRST_LINE}\nlorem"

        monkeypatch.setattr(catalog, "run_dry_run", fake)

        # Act
        status = cli.main(["catalog", "--dry-run"])

        # Assert
        out, err = capsys.readouterr()
        assert status == 0
        assert out == f"{FIRST_LINE}\nlorem"
        assert err == "[1/1] lorem\n"

    def test_prints_the_report_when_it_cannot_be_written(
        self,
        songs: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When write_report fails, the command should print the report, then refuse.

        Function under test: :func:`songsheets.commands.catalog._run`
        """

        # Arrange
        def fail(*_: object) -> None:
            raise CommandError("--report report.md: could not be written: lorem")

        monkeypatch.setattr(catalog, "write_report", fail)

        # Act
        status = cli.main(["catalog", "--dry-run", "--report", str(tmp_path / "report.md")])

        # Assert
        out, err = capsys.readouterr()
        assert status == 1
        assert out.startswith(FIRST_LINE)
        assert "could not be written: lorem" in err


class RecordingProfile:
    """A stand-in for a LibreOffice profile that records its opening and closing."""

    opened: ClassVar[list[RecordingProfile]] = []
    closed: ClassVar[list[RecordingProfile]] = []


@contextlib.contextmanager
def recording_profile() -> Iterator[RecordingProfile]:
    """Yield a ``RecordingProfile`` and note when the block ends."""
    found = RecordingProfile()
    RecordingProfile.opened.append(found)
    try:
        yield found
    finally:
        RecordingProfile.closed.append(found)


class TestSharedProfile:
    """The `.doc` conversions of one run share one LibreOffice profile."""

    def test_converts_two_doc_charts_with_one_profile(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When two .doc charts are converted in one run, they should share one profile.

        Function under test: :func:`songsheets.commands.catalog._run`
        """
        # Arrange
        RecordingProfile.opened, RecordingProfile.closed = [], []
        used: list[object] = []

        def convert(source: Path, folder: Path, _kind: str, *, profile: object) -> Path:
            used.append(profile)
            return copy_as_docx(source, folder)

        monkeypatch.setattr(catalog, "convert", convert)
        monkeypatch.setattr(catalog, "libreoffice_profile", recording_profile)
        touch(song_folder(songs, "Amet One"), "Amet One - G.doc")
        touch(song_folder(songs, "Amet Two"), "Amet Two - G.doc")

        # Act
        status = cli.main(["catalog", "--dry-run"])

        # Assert
        capsys.readouterr()
        assert status == 0
        assert len(used) == 2
        assert used[0] is used[1]
        assert len(RecordingProfile.opened) == 1
        assert RecordingProfile.closed == RecordingProfile.opened

    def test_closes_the_profile_when_the_run_fails(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When run_dry_run raises after a conversion, the profile should be closed.

        Function under test: :func:`songsheets.commands.catalog._run`
        """
        # Arrange
        RecordingProfile.opened, RecordingProfile.closed = [], []
        monkeypatch.setattr(catalog, "libreoffice_profile", recording_profile)

        def fail(*_: object, to_docx: object, **__: object) -> str:
            to_docx(songs / "x.doc", songs)  # type: ignore[operator]
            raise CommandError("lorem")

        monkeypatch.setattr(catalog, "run_dry_run", fail)

        # Act
        status = cli.main(["catalog", "--dry-run"])

        # Assert
        assert status == 1
        assert len(RecordingProfile.opened) == 1
        assert RecordingProfile.closed == RecordingProfile.opened
