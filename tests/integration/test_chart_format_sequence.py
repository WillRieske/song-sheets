"""The `chart-format` skill's sequence of commands, on Lorem Ipsum charts LibreOffice draws.

The skill lives outside this repository; its safety rests on what these commands do in this
order (spec of 2026-12-26, section 5.2). The whole sequence runs once, in ``ran``; each test
reads what that run kept.
"""

from __future__ import annotations

import contextlib
import io
import os
import re
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

from songsheets.cli import main
from songsheets.profile import CCLI_LICENSE_ENV, SONGS_ENV
from tests.docx_helpers import FIXTURES

pytestmark = pytest.mark.xdist_group(name="render")

LICENSE = "0000000"
KEYED = FIXTURES / "lorem-sample-keyed.docx"
OTHER_SOURCE = FIXTURES / "lorem_check_sample.cho"
OLD = "Sed Do - G.docx"
NEW = "Sed Do - G (new).docx"
SUMMARY = re.compile(r"^\d+ chords? moved, 1 line changed$", re.MULTILINE)
ADDED_OR_REMOVED = re.compile(r"\d+ (?:lines?|chords?) (?:added|removed)")
BACKUP = re.compile(r"the old file is in _backups as (.+\.docx)")


@dataclass(frozen=True)
class Step:
    """One command of the sequence: its exit code and all it printed."""

    code: int
    out: str


@dataclass(frozen=True)
class Ran:
    """What the sequence kept: each step by name, file bytes by name, folder listings by name."""

    steps: dict[str, Step]
    files: dict[str, bytes]
    names: dict[str, list[str]]


def rewrite(source: Path, target: Path, change: Callable[[str], str]) -> None:
    """Write ``source``, a Word file, as ``target`` with ``change`` applied to its document XML."""
    with zipfile.ZipFile(source) as old:
        members = [(item, old.read(item.filename)) for item in old.infolist()]
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as new:
        for item, data in members:
            if item.filename == "word/document.xml":
                data = change(data.decode("utf-8")).encode("utf-8")
            new.writestr(item, data)


def break_rules(xml: str) -> str:
    """Give a chart 0.5 in side margins and 11 pt body type, which the house format forbids."""
    xml = re.sub(r'w:(left|right)="\d+"', r'w:\1="720"', xml)
    return xml.replace('<w:sz w:val="24"/>', '<w:sz w:val="22"/>')


def edit_last_line(xml: str) -> str:
    """Change one word of the chart's last line, as a hand edit would."""
    head, found, tail = xml.rpartition("Publishing")
    assert found, "the Lorem Ipsum sample's last line no longer holds the word edited here"
    return f"{head}Editions{tail}"


def run(*argv: str) -> Step:
    """Run ``sheets`` with ``argv`` and return its exit code and output."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = main(list(argv))
    return Step(code, out.getvalue())


def read(path: Path) -> bytes:
    """Return the bytes of ``path``, or none when a step did not write it."""
    return path.read_bytes() if path.is_file() else b""


def word_files(folder: Path) -> list[str]:
    """Return the names of the Word files directly in ``folder``, sorted."""
    return sorted(path.name for path in folder.glob("*.docx"))


@pytest.fixture(scope="module")
def ran(tmp_path_factory: pytest.TempPathFactory) -> Ran:
    """Run the skill's sequence once on three Lorem Ipsum song folders and keep the results."""
    root = tmp_path_factory.mktemp("chart-format")
    songs = root / "Songs"
    sed, other, lorem = songs / "Sed Do", songs / "Consectetur", songs / "Lorem"
    trials = [root / f"trial {number}" for number in range(1, 5)]
    for folder in (sed, other, lorem, *trials):
        folder.mkdir(parents=True)
    old = sed / OLD
    rewrite(KEYED, old, break_rules)
    (other / "Consectetur.cho").write_bytes(OTHER_SOURCE.read_bytes())
    (other / "Consectetur - G.docx").write_bytes(old.read_bytes())
    (lorem / "Lorem - G.docx").write_bytes(old.read_bytes())
    (lorem / "Lorem Ipsum - G.docx").write_bytes(KEYED.read_bytes())
    os.utime(lorem / "Lorem - G.docx", (1_700_000_000, 1_700_000_000))
    steps: dict[str, Step] = {}
    files: dict[str, bytes] = {"old at the start": old.read_bytes()}
    names: dict[str, list[str]] = {}
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(SONGS_ENV, str(songs))
        patch.setenv(CCLI_LICENSE_ENV, LICENSE)

        steps["check old"] = run("check", str(old))
        steps["list, no source"] = run("build", "Sed Do")
        steps["import"] = run("import", str(old))
        files["old after import"] = old.read_bytes()

        steps["trial"] = run("build", "Sed Do", "--key", "G", "--out", str(trials[0]))
        trial = trials[0] / OLD
        names["trial 1"] = word_files(trials[0])
        names["song folder after trial"] = word_files(sed)
        files["trial"] = read(trial)
        files["old after trial"] = old.read_bytes()
        steps["check trial"] = run("check", str(trial))
        steps["against"] = run("check", str(trial), "--against", str(old))

        steps["as"] = run("build", "Sed Do", "--key", "G", "--as", NEW)
        files["new"] = read(sed / NEW)
        files["old after as"] = old.read_bytes()
        names["backups after as"] = word_files(sed / "_backups")

        steps["second trial"] = run("build", "Sed Do", "--key", "G", "--out", str(trials[1]))
        files["second trial"] = read(trials[1] / OLD)

        rewrite(old, old, edit_last_line)
        files["old, hand edited"] = old.read_bytes()
        steps["overwrite"] = run("build", "Sed Do", "--key", "G", "--overwrite")
        files["old after overwrite"] = old.read_bytes()
        files["new after overwrite"] = read(sed / NEW)
        backup = BACKUP.search(steps["overwrite"].out)
        files["backup"] = read(sed / "_backups" / backup.group(1)) if backup else b""

        other_old = other / "Consectetur - G.docx"
        steps["other trial"] = run("build", "Consectetur", "--key", "G", "--out", str(trials[2]))
        steps["other against"] = run(
            "check", str(trials[2] / "Consectetur - G.docx"), "--against", str(other_old)
        )

        lorem_before = {path.name: path.read_bytes() for path in lorem.glob("*.docx")}
        steps["other name import"] = run("import", str(lorem / "Lorem - G.docx"))
        steps["other name trial"] = run("build", "Lorem", "--key", "G", "--out", str(trials[3]))
        names["trial 4"] = word_files(trials[3])
        lorem_after = {path.name: path.read_bytes() for path in lorem.glob("*.docx")}
        names["Lorem sheets changed"] = sorted(
            name
            for name in lorem_before.keys() | lorem_after.keys()
            if lorem_before.get(name) != lorem_after.get(name)
        )
        steps["other name overwrite"] = run("build", "Lorem", "--key", "G", "--overwrite")
        files["named sheet at the start"] = lorem_before["Lorem - G.docx"]
        files["named sheet after overwrite"] = read(lorem / "Lorem - G.docx")
    return Ran(steps, files, names)


class TestChartFormatSequence:
    """Tests of the commands the `chart-format` skill runs, in its order."""

    def test_check_lists_the_old_sheets_rule_breaks(self, ran: Ran) -> None:
        """When the old chart has wide margins and small type, check should list both and exit 1.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange & Act
        step = ran.steps["check old"]

        # Assert
        assert step.code == 1
        assert "(rules 6.2)" in step.out
        assert "(rules 6.3)" in step.out

    def test_a_folder_with_no_source_is_refused(self, ran: Ran) -> None:
        """When the song folder has no source, build should say so and exit 1.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange & Act
        step = ran.steps["list, no source"]

        # Assert
        assert step.code == 1
        assert "no song source" in step.out

    def test_import_leaves_the_old_sheet_as_it_was(self, ran: Ran) -> None:
        """When the old chart is imported, import should write the source and change no sheet.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange & Act
        step = ran.steps["import"]

        # Assert
        assert step.code == 0
        assert "Sed Do.cho: written" in step.out
        assert ran.files["old after import"] == ran.files["old at the start"]

    def test_a_trial_build_writes_nothing_in_the_song_folder(self, ran: Ran) -> None:
        """When the build is given --out, build should write only in the trial folder.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange & Act
        step = ran.steps["trial"]

        # Assert
        assert step.code == 0
        assert ran.names["trial 1"] == [OLD]
        assert ran.names["song folder after trial"] == [OLD]
        assert ran.files["old after trial"] == ran.files["old at the start"]

    def test_the_trial_sheet_breaks_no_rule(self, ran: Ran) -> None:
        """When the trial sheet is checked, check should find no rule break and exit 0.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange & Act
        step = ran.steps["check trial"]

        # Assert
        assert step.code == 0
        assert "no rule breaks" in step.out

    def test_the_comparison_shows_only_moved_chords_and_the_last_line(self, ran: Ran) -> None:
        """When the trial is compared with the old sheet, check should count moves and one line.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange & Act
        step = ran.steps["against"]

        # Assert
        assert step.code == 1
        assert "largest move:" in step.out
        assert SUMMARY.search(step.out) is not None
        assert ADDED_OR_REMOVED.search(step.out) is None

    def test_as_writes_the_trial_sheet_beside_the_old_one(self, ran: Ran) -> None:
        """When the build is given --as, build should write the trial's bytes and back up nothing.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange & Act
        step = ran.steps["as"]

        # Assert
        assert step.code == 0
        assert ran.files["trial"]
        assert ran.files["new"] == ran.files["trial"]
        assert ran.files["old after as"] == ran.files["old at the start"]
        assert ran.names["backups after as"] == []

    def test_a_second_trial_build_gives_the_same_bytes(self, ran: Ran) -> None:
        """When the same build runs again, build should write the same bytes as the first time.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange & Act
        step = ran.steps["second trial"]

        # Assert
        assert step.code == 0
        assert ran.files["trial"]
        assert ran.files["second trial"] == ran.files["trial"]

    def test_overwrite_backs_up_the_hand_edited_sheet(self, ran: Ran) -> None:
        """When the old sheet was edited by hand, --overwrite should keep the edit in _backups.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange & Act
        step = ran.steps["overwrite"]

        # Assert
        assert ran.files["old, hand edited"] != ran.files["old at the start"]
        assert step.code == 0
        assert BACKUP.search(step.out) is not None
        assert f"{OLD}: replaced" in step.out
        assert ran.files["backup"] == ran.files["old, hand edited"]
        assert ran.files["old after overwrite"] == ran.files["trial"]
        assert ran.files["new"]
        assert ran.files["new after overwrite"] == ran.files["new"]

    def test_a_source_of_other_content_shows_lines_added_or_removed(self, ran: Ran) -> None:
        """When the source holds another song's lines, check should count lines added or removed.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange & Act
        trial, against = ran.steps["other trial"], ran.steps["other against"]

        # Assert
        assert trial.code == 0
        assert against.code == 1
        assert ADDED_OR_REMOVED.search(against.out) is not None

    def test_a_trial_build_takes_its_name_from_the_newest_sheet(self, ran: Ran) -> None:
        """When the folder's newest sheet has another name, build should not use the old sheet's.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange & Act
        step = ran.steps["other name trial"]

        # Assert
        assert ran.steps["other name import"].code == 0
        assert step.code == 0
        assert ran.names["trial 4"] == ["Lorem Ipsum - G.docx"]
        assert ran.names["Lorem sheets changed"] == []

    def test_overwrite_replaces_the_sheet_the_build_names_not_the_one_asked_about(
        self, ran: Ran
    ) -> None:
        """When the folder's newest sheet has another name, --overwrite should replace that one.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange & Act
        step = ran.steps["other name overwrite"]

        # Assert
        assert step.code == 0
        assert "Lorem Ipsum - G.docx: replaced" in step.out
        assert "Lorem - G.docx: replaced" not in step.out
        assert ran.files["named sheet at the start"]
        assert ran.files["named sheet after overwrite"] == ran.files["named sheet at the start"]
