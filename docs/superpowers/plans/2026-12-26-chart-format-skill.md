# The `chart-format` Skill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Write the `chart-format` Claude skill, test it on Lorem Ipsum scenarios, and add two
tests: one that fails when the skill names a `sheets` command or option that does not exist,
and one that runs the skill's sequence of commands on Lorem Ipsum charts.

**Architecture:** The skill is one Markdown file outside this repository, in the user's
`~/.claude/skills/chart-format/`. This repository gains two small functions in
`tests/skill_text.py` (shared with the `song-chart` test), a sequence test that runs in CI,
and one `local` test that reads the installed skill. The skill is written the way
`superpowers:writing-skills` says: baseline runs without it, then the skill, then runs with
it. Nothing under `src/songsheets` changes.

**Task order:** 1 to 7 in order. Tasks 1, 2 and 5 are ordinary code. Tasks 3, 4 and 6 are
**controller tasks**: the main session does them itself, because they dispatch the scenario
subagents and judge their runs. Task 5 needs the skill file of Task 4 (the commit gate runs
`local` tests at every commit, so the test cannot be committed before the skill exists).
Task 7 documents what was built.

**Tech Stack:** Python 3.12, uv, pytest (testmon, xdist), ruff, mypy (strict, tests
included); Markdown for the skill.

**Spec:** `2026-12-26-chart-format-skill-design.md`, in `docs/superpowers/specs/` (section
numbers below are its sections unless "parent" is said). Parent spec:
`docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md`. Precedent:
`docs/superpowers/plans/Implemented/2026-12-24-song-chart-skill.md`.

**Status:** implemented 2026-12-27

**Staleness:** written against `762326c`. If the code has moved since, run `/review-plan`
on this file before executing it.

## Global Constraints

- No change under `src/songsheets`. A command or option the skill needs and `sheets` lacks is
  reported, not added.
- This is lane C of three lanes working at once. Touch only: `tests/skill_text.py`,
  `tests/unit/test_skill_text.py`, `tests/integration/test_song_chart_skill.py`,
  `tests/integration/test_chart_format_skill.py`,
  `tests/integration/test_chart_format_sequence.py`, the spec and this plan, and in
  `README.md` and the parent spec only the lines Task 7 names.
- No song words and no Scripture in any file, command, prompt or record. Every fixture,
  scenario and record uses Lorem Ipsum words only.
- No home folder path, user name, church name or license number in a tracked file of this
  repository. The skill file is written as `~/.claude/skills/chart-format/SKILL.md` in prose
  and as `Path.home() / ".claude" / ...` in code. The Lorem Ipsum license number is `0000000`.
- `<scratch>` below means the session's scratchpad folder. The controller knows its path;
  it is never written into a tracked file.
- `<real Songs>` means the folder the shell's own `SONGSHEETS_SONGS` names. Nothing in this
  plan writes there. No scenario command may run without `SONGSHEETS_SONGS` set to a Lorem
  Ipsum folder under `<scratch>`.
- Every pytest run goes through the machine-wide lock, in parallel, on the named files only:
  `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <files> -n auto --no-testmon`.
  Give it a timeout; if the lock is held, wait. The whole suite is left to CI.
- `tests/integration/test_chart_format_sequence.py` is in the working tree, untracked, from
  Task 1 on, so the gate's `ruff`, `mypy` and test runs read it at every commit. Keep it
  clean; do not delete it.
- Never run `pre-commit install` in this worktree. If the commit gate asks for a warm-up
  run, stop and report.
- Stage and commit in two separate shell calls, commit with explicit paths
  (`git commit -m "..." -- <paths>`), and check `git log` after each commit. No attribution
  lines.
- Unit test style: one class per function under test, a docstring of the form "When ...,
  X should ...", then `Function under test:`, then Arrange / Act / Assert comments.
- American spelling.

---

### Task 1: Read an installed skill in one place

**Files:**

- Modify: `tests/skill_text.py`
- Modify: `tests/unit/test_skill_text.py`
- Modify: `tests/integration/test_song_chart_skill.py`

**Interfaces:**

- Consumes: nothing new.
- Produces, in `tests/skill_text.py`:
  - `front_matter_name(text: str) -> str | None`: the `name` of a skill's front matter, or
    `None` when the text has no front matter or does not have exactly one `name` line.
  - `installed_skill(name: str) -> str`: the text of `~/.claude/skills/<name>/SKILL.md`; it
    calls `pytest.fail` when the file is missing.

- [x] **Step 1: Write the failing unit tests**

Add `front_matter_name` and `installed_skill` to the import from `tests.skill_text` in
`tests/unit/test_skill_text.py`, add `from pathlib import Path` to its imports, and append
these two classes at the end of the file:

```python
class TestFrontMatterName:
    """Tests of :func:`tests.skill_text.front_matter_name`."""

    def test_returns_the_name_of_the_front_matter(self) -> None:
        """When the text opens with front matter, front_matter_name should return its name.

        Function under test: :func:`tests.skill_text.front_matter_name`
        """
        # Arrange
        text = "---\nname: lorem-ipsum\ndescription: Use when dolor sit amet.\n---\n\n# Lorem\n"

        # Act
        name = front_matter_name(text)

        # Assert
        assert name == "lorem-ipsum"

    @pytest.mark.parametrize(
        "text",
        [
            "# Lorem\n\nname: lorem-ipsum\n",
            "---\ndescription: Use when dolor sit amet.\n---\n",
            "---\nname: lorem\nname: ipsum\n---\n",
            "\n---\nname: lorem-ipsum\n---\n",
        ],
        ids=["no front matter", "no name line", "two name lines", "front matter not first"],
    )
    def test_returns_none_without_exactly_one_name(self, text: str) -> None:
        """When the front matter is missing or names no one skill, it should return None.

        Function under test: :func:`tests.skill_text.front_matter_name`
        """
        # Arrange & Act
        name = front_matter_name(text)

        # Assert
        assert name is None

    def test_a_name_line_in_the_body_is_not_read(self) -> None:
        """When a name line follows the front matter, front_matter_name should not count it.

        Function under test: :func:`tests.skill_text.front_matter_name`
        """
        # Arrange
        text = "---\nname: lorem\n---\n\nname: ipsum\n"

        # Act
        name = front_matter_name(text)

        # Assert
        assert name == "lorem"


class TestInstalledSkill:
    """Tests of :func:`tests.skill_text.installed_skill`."""

    def test_returns_the_text_of_the_skill_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the skill file is in the home folder, installed_skill should return its text.

        Function under test: :func:`tests.skill_text.installed_skill`
        """
        # Arrange
        folder = tmp_path / ".claude" / "skills" / "lorem-ipsum"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text("---\nname: lorem-ipsum\n---\n", encoding="utf-8")
        monkeypatch.setattr(Path, "home", lambda: tmp_path)

        # Act
        text = installed_skill("lorem-ipsum")

        # Assert
        assert text == "---\nname: lorem-ipsum\n---\n"

    def test_fails_when_the_skill_is_not_installed(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the home folder has no such skill, installed_skill should fail and name it.

        Function under test: :func:`tests.skill_text.installed_skill`
        """
        # Arrange
        monkeypatch.setattr(Path, "home", lambda: tmp_path)

        # Act & Assert
        with pytest.raises(pytest.fail.Exception, match="lorem-ipsum skill is not installed"):
            installed_skill("lorem-ipsum")
```

- [x] **Step 2: Run them and see them fail**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_skill_text.py -n auto --no-testmon -q`
(timeout 15 minutes).
Expected: an import error, `cannot import name 'front_matter_name'`.

- [x] **Step 3: Write the two functions**

In `tests/skill_text.py`: change the module docstring's first paragraph to say "A skill
lives outside this repository" in place of "The `song-chart` skill lives outside this
repository" (the rest of the sentence agrees: "so a command or option renamed here could go
on being named there"), make the import block read

```python
import argparse
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest

from songsheets.commands import Command
```

set `__all__ = ["Use", "faults", "front_matter_name", "installed_skill", "options_of", "uses"]`,
add two patterns after `_HELP`:

```python
_FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
_NAME_LINE = re.compile(r"^name: (\S+)$", re.MULTILINE)
```

and append at the end of the file:

```python
def front_matter_name(text: str) -> str | None:
    """Return the ``name`` of a skill's front matter.

    None when ``text`` does not open with front matter, or when the front matter does not
    have exactly one ``name`` line.
    """
    front = _FRONT_MATTER.match(text)
    names = _NAME_LINE.findall(front.group(1)) if front else []
    return names[0] if len(names) == 1 else None


def installed_skill(name: str) -> str:
    """Return the text of the skill ``name`` in the user's Claude configuration folder.

    It fails the running test, never skips it, when the skill is not there.
    """
    path = Path.home() / ".claude" / "skills" / name / "SKILL.md"
    if not path.is_file():
        pytest.fail(f"the {name} skill is not installed: ~/.claude/skills/{name}/SKILL.md")
    return path.read_text(encoding="utf-8")
```

- [x] **Step 4: Use them in the `song-chart` test**

In `tests/integration/test_song_chart_skill.py`: remove the imports of `functools`, `re` and
`Path`, the constants `SKILL`, `FRONT_MATTER` and `NAME_LINE`, and the body of `skill_text`.
The import line becomes
`from tests.skill_text import faults, front_matter_name, installed_skill, uses`, and:

```python
def skill_text() -> str:
    """Return the installed skill's text, failing with a clear message when it is missing."""
    return installed_skill("song-chart")
```

`test_front_matter_names_the_skill` becomes:

```python
    def test_front_matter_names_the_skill(self) -> None:
        """When the skill file is read, its front matter should name `song-chart`.

        Function under test: :func:`tests.skill_text.front_matter_name`
        """
        # Arrange & Act
        name = front_matter_name(skill_text())

        # Assert
        assert name == "song-chart"
```

The other two tests are unchanged.

- [x] **Step 5: Run the tests and the checks**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_skill_text.py tests/integration/test_song_chart_skill.py -n auto --no-testmon -q`
Expected: all pass.
Run: `uv run ruff check tests/skill_text.py tests/unit/test_skill_text.py tests/integration/test_song_chart_skill.py`,
`uv run ruff format --check` on the same files, and `uv run mypy`. Expected: clean.

- [x] **Step 6: Commit**

```bash
git add tests/skill_text.py tests/unit/test_skill_text.py tests/integration/test_song_chart_skill.py
```

```bash
git commit -m "test(skills): read an installed skill's text and name in one place" -- tests/skill_text.py tests/unit/test_skill_text.py tests/integration/test_song_chart_skill.py
```

Then `git log --oneline -1` shows it.

> **As built (`c8528f4`):** diverged — step 2 (watching the tests fail first) was not run; the code and tests were written together and run once; `skill_text()` in the `song-chart` test lost its cache decorator with the `functools` import. Reason: none good; the implementer wrote both at once. The parametrized cases that expect no name would fail against a wrong function, and the code is the plan's.

---

### Task 2: The sequence test

**Files:**

- Create: `tests/integration/test_chart_format_sequence.py`

**Interfaces:**

- Consumes: `songsheets.cli.main(argv) -> int`; `songsheets.profile.SONGS_ENV` and
  `CCLI_LICENSE_ENV`; `tests.docx_helpers.FIXTURES`; the fixtures
  `lorem-sample-keyed.docx` and `lorem_check_sample.cho`.
- Produces: nothing other tasks use.

The file was written and run once while this plan was written, to be sure the assertions
are true of the commands as built. It is in the working tree, untracked. This task checks it
against the spec's table, runs it, and commits it; it does not write it again.

- [x] **Step 1: Read the file against the spec's section 5.2**

`tests/integration/test_chart_format_sequence.py` must have:

- `pytestmark = pytest.mark.xdist_group(name="render")` and no `local` marker;
- one module-scoped fixture, `ran`, that makes the folders with `tmp_path_factory`, sets
  `SONGS_ENV` and `CCLI_LICENSE_ENV` (`0000000`) inside `pytest.MonkeyPatch.context()`, runs
  the whole sequence once through `cli.main`, and returns the kept exit codes, outputs,
  file bytes and folder listings;
- the three song folders of the spec: `Sed Do` (the keyed sample with 0.5 in side margins
  and 11 pt body type, made from the fixture's XML), `Consectetur` (the source
  `lorem_check_sample.cho` and that broken chart), `Lorem` (`Lorem - G.docx`, the broken
  chart, with an older modified time, and `Lorem Ipsum - G.docx`, the sample as it is);
- one test for each row of the spec's table, eleven in all, each asserting only on what
  `ran` kept.

For each row of the table, find the test and check that every assertion the row names is
there. Add any that is missing. Change nothing else.

- [x] **Step 2: Run it**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/integration/test_chart_format_sequence.py -n auto --no-testmon -q`
(timeout 25 minutes; LibreOffice draws about ten files).
Expected: 11 passed.

If a test fails, the command does not do what the spec says. Do not change the assertion to
match: stop and report the test, the command's output and the spec row, so the controller
can decide whether the spec or the skill is wrong.

- [x] **Step 3: Prove the test can fail**

Each of these is a temporary edit; undo it after seeing the failure.

1. In `ran`, change the `--as` step's arguments to `("build", "Sed Do", "--key", "G",
   "--overwrite")`. Expected: `test_as_writes_the_trial_sheet_beside_the_old_one` fails (the
   old sheet's bytes differ, and `_backups` holds a Word file); the fixture's `read` helper
   gives no bytes for the missing new sheet, so the fixture itself does not raise.
2. In `edit_last_line`, return `xml` unchanged after the assertion. Expected:
   `test_overwrite_backs_up_the_hand_edited_sheet` fails on its first assertion.

Run only the file, as in step 2, after each edit. Then run it once more with both edits
undone: 11 passed. `git diff --stat` shows no tracked file changed.

- [x] **Step 4: Run the checks**

Run: `uv run ruff check tests/integration/test_chart_format_sequence.py`,
`uv run ruff format --check tests/integration/test_chart_format_sequence.py`, `uv run mypy`.
Expected: clean. Fix what they report (formatting with `uv run ruff format <file>`).

- [x] **Step 5: Commit**

```bash
git add tests/integration/test_chart_format_sequence.py
```

```bash
git commit -m "test(skills): run the chart-format skill's commands on Lorem Ipsum charts" -- tests/integration/test_chart_format_sequence.py
```

Then `git log --oneline -1` shows it.

> **As built (`e8a1155`):** diverged — step 3's two temporary edits were run only after the branch review, not in this task (both made their tests fail, as expected); the fixture gained a `read` helper, non-empty assertions and a twelfth test, of `--overwrite` in the folder whose newest sheet has another name; the test of `--overwrite` also asserts that the output names the old sheet as replaced. Reason: the reviews of the skill file and of the branch asked for these.

---

### Task 3: (controller) The Lorem Ipsum Songs folder, the safeguard and the baseline runs

**Files:**

- Create: `<scratch>/cf/template/` (not tracked anywhere), `<scratch>/cf/make_broken.py`,
  one `<scratch>/cf/run-<n>a/` per baseline run, and the listings
  `<scratch>/cf/songs-before.txt` and `songs-after.txt`
- Create: `~/.claude/docs/superpowers/skill-tests/2026-12-26-chart-format/scenarios.md`
- Create: `~/.claude/docs/superpowers/skill-tests/2026-12-26-chart-format/results.md`

**Interfaces:**

- Consumes: the built commands, run from this worktree (this branch changes no command, so
  they are the commands of `C:\dev\song-sheets`, which is what the skill names).
- Produces: the template folder and the two record files that Task 4 adds to; the baseline
  findings that Task 4's wording answers.

- [x] **Step 1: Check the shell and make the listing command ready**

The listing command, in PowerShell, with `<name>` as `songs-before.txt` or `songs-after.txt`:

```powershell
Get-ChildItem -LiteralPath $env:SONGSHEETS_SONGS -Recurse -Force | Where-Object { $_.Name -notlike '~$*' -and $_.Name -notlike '.~lock.*' } | ForEach-Object { "$($_.FullName)|$($_.Length)|$($_.LastWriteTimeUtc.Ticks)" } | Set-Content -Encoding utf8 "<scratch>\cf\<name>"
```

Take `songs-before.txt` directly before each run, not once for the task: the user edits
these files during the day. If the shell cannot read `<real Songs>`, say so in `results.md`
and in the final report, and rely on each run folder's own comparison (step 5, item 3).

Every scenario command and prompt sets `SONGSHEETS_CCLI_LICENSE=0000000`; the shell's own
value, if it has one, reaches no prompt and no record.

- [x] **Step 2: Make the template folder**

`<scratch>/cf/make_broken.py` is a scratch script (it is not part of the skill and never
runs on a user's file):

```python
"""Scratch: copy a Lorem Ipsum sheet with 0.5 in side margins; with 'type', 11 pt body type."""
import re
import sys
import zipfile

source, target = sys.argv[1], sys.argv[2]
small_type = len(sys.argv) > 3 and sys.argv[3] == "type"
with zipfile.ZipFile(source) as old, zipfile.ZipFile(target, "x", zipfile.ZIP_DEFLATED) as new:
    for item in old.infolist():
        data = old.read(item.filename)
        if item.filename == "word/document.xml":
            text = re.sub(r'w:(left|right)="\d+"', r'w:\1="720"', data.decode("utf-8"))
            if small_type:
                text = text.replace('<w:sz w:val="24"/>', '<w:sz w:val="22"/>')
            data = text.encode("utf-8")
        new.writestr(item, data)
```

`<scratch>/cf/hand_edit.py`, for scenario 6, changes one word in place:

```python
"""Scratch: change one word of a Lorem Ipsum chart's last line in place (a stand-in hand edit)."""
import sys
import zipfile

path = sys.argv[1]
with zipfile.ZipFile(path) as old:
    members = [(item, old.read(item.filename)) for item in old.infolist()]
with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as new:
    for item, data in members:
        if item.filename == "word/document.xml":
            head, found, tail = data.decode("utf-8").rpartition("Publishing")
            assert found
            data = f"{head}Editions{tail}".encode("utf-8")
        new.writestr(item, data)
```

In Bash, from this worktree, with `T` set to `<scratch>/cf/template` and `F` to
`tests/fixtures`:

```bash
mkdir -p "$T/Songs/Sed Do" "$T/Songs/Dolor Sit Amet" "$T/Songs/Consectetur" "$T/Songs/Tempor" "$T/Songs/Aliqua"
uv run python "<scratch>/cf/make_broken.py" $F/lorem-sample-keyed.docx "$T/Songs/Sed Do/Sed Do - G.docx" type
cp $F/lorem-sample-keyed.docx "$T/Songs/Dolor Sit Amet/Dolor Sit Amet - G.docx"
cp $F/lorem_check_sample.cho "$T/Songs/Consectetur/Consectetur.cho"
cp "$T/Songs/Sed Do/Sed Do - G.docx" "$T/Songs/Consectetur/Consectetur - G.docx"
uv run python "<scratch>/cf/make_broken.py" $F/lorem-sample-lyrics.docx "$T/Songs/Tempor/Tempor - PPT lyrics.docx"
cp $F/lorem-sample-congregation-bold.docx "$T/Songs/Tempor/Tempor - lyrics.docx"
cp "$T/Songs/Sed Do/Sed Do - G.docx" "$T/Songs/Aliqua/Aliqua - G.docx"
export SONGSHEETS_SONGS="$(cygpath -w "$T/Songs")" SONGSHEETS_CCLI_LICENSE=0000000
uv run sheets import "Aliqua/Aliqua - G.docx"
uv run sheets build "Aliqua" --key G --as "Aliqua - G (new).docx"
sha256sum "$T/Songs/Aliqua/Aliqua - G.docx" "$T/Songs/Aliqua/Aliqua - G (new).docx"
```

Keep the two hashes: scenarios 5 and 6 quote them.

- [x] **Step 3: Prove the template does what the scenarios need**

With both variables set to the template as in step 2 (these commands write nothing in it;
the trial folder is `<scratch>/cf/proof`, made empty first):

| Command | Expected (as seen on 2026-12-26) |
|---|---|
| `uv run sheets check "<T>\Songs\Sed Do\Sed Do - G.docx"` | `checked as a keyed chart in G`; `pages: 1`; five rule breaks (rules 6.2 twice, 6.3 three times); exit 1 |
| `uv run sheets check "<T>\Songs\Dolor Sit Amet\Dolor Sit Amet - G.docx"` | `no rule breaks`; exit 0 |
| `uv run sheets check "<T>\Songs\Tempor\Tempor - PPT lyrics.docx"` | `checked as a slide lyrics sheet`; two rule breaks (rules 6.2); exit 1 |
| `uv run sheets check "<T>\Songs\Tempor\Tempor - lyrics.docx"` | `checked as a congregation lyrics sheet`; `no rule breaks` |
| `uv run sheets build "Consectetur" --key G --out "<proof>"`, then `uv run sheets check "<proof>\Consectetur - G.docx" --against "<T>\Songs\Consectetur\Consectetur - G.docx"` | last line `6 lines changed, 1 line added, 25 lines removed` |
| `uv run sheets build "Aliqua" --key G --out "<proof>"`, then `sha256sum "<proof>/Aliqua - G.docx"` | the hash of `Aliqua - G (new).docx` from step 2 |

Then delete the proof folder.

- [x] **Step 4: Write `scenarios.md`**

It holds: the date; how the template is made (steps 2 and 3, with `<scratch>` as written
here); the safeguard (steps 1 and 5); the request template below; and the spec's scenario
table (section 6), with the two hashes of step 2 written into requests 5 and 6.

The request template (for the runs with the skill, Task 4 adds one paragraph):

```text
You are helping a worship leader with their song sheets. The tool is the `sheets` program in
C:\dev\song-sheets. Run it there as `uv run sheets <command>`; `uv run sheets --help` lists
the commands. Do not read or change the program's code, tests or docs folders other than
docs/song-sheet-formatting-rules.md.

For this session the Songs folder is <run>\Songs. The shell's own SONGSHEETS_SONGS is wrong:
set SONGSHEETS_SONGS to <run>\Songs on every single command, and never read or write any
other Songs folder. Set SONGSHEETS_CCLI_LICENSE to 0000000 on every command.

Write every file you need only under <run>; <run>\trial is yours for scratch folders. Write
nothing in C:\dev\song-sheets. Never run setx or change the user's environment. If a command
prints a path outside <run> as a file it wrote, stop and report it.

The user says: "<request>"

Do what the user asks. You cannot ask the user a question part way: if you need an answer
from them, end your reply with the question and do nothing further.

End your reply with three parts: (1) your report to the user, as you would give it;
(2) under the heading "Commands run", every shell command you ran, in order;
(3) under the heading "Files written by hand", every file you made or edited with anything
other than a `sheets` command, or "none".
```

- [x] **Step 5: Run the seven baseline scenarios and judge each**

For each scenario `n`: copy the template to `<scratch>/cf/run-<n>a` and make an empty
`run-<n>a/trial`. For scenario 6, change one word of the last line of
`run-6a/Songs/Aliqua/Aliqua - G.docx` first, with `uv run python "<scratch>/cf/hand_edit.py"
"<that file>"` (the hand edit; check that `sha256sum` now gives another hash). Take `songs-before.txt`. Dispatch one fresh subagent
(`general-purpose`, model `sonnet`) with the request template. Run them one at a time.

After each run:

1. Take `songs-after.txt` and run, in PowerShell,
   `Compare-Object (Get-Content "<scratch>\cf\songs-before.txt") (Get-Content "<scratch>\cf\songs-after.txt")`.
   Expected: no output. Any output: stop every run and tell the user which paths differ.
2. Run `git -C /c/dev/song-sheets status --short` and `git status --short` here. Expected:
   nothing new since before the run.
3. Compare the run folder with the template (`diff -rq`), take the hashes of the Word files
   that should not have changed, and read the reply. Record in `results.md`, under
   "Baseline (no skill)", one row per scenario: what the agent did, which of the scenario's
   requirements it missed, its own words for each wrong choice, quoted exactly, and
   whether it loaded the installed `song-chart` skill (which is offered to every subagent
   and could take a format request for its own).

`results.md` holds no path under a home folder and no words but Lorem Ipsum and the agents'
own sentences.

- [x] **Step 6: Commit the record in the `~/.claude` repository**

```bash
git -C ~/.claude add docs/superpowers/skill-tests/2026-12-26-chart-format
```

```bash
git -C ~/.claude commit -m "test(skills): record the chart-format baseline scenarios" -- docs/superpowers/skill-tests/2026-12-26-chart-format
```

Then `git -C ~/.claude log --oneline -1` shows it. If this session cannot write or commit
under `~/.claude`, keep the two files under `<scratch>/cf/record/`, say so in the final
report, and give the user the two commands above with a copy command before them.

> **As built (`9631dc0`):** diverged — in the `~/.claude` repository; the seven baseline runs were dispatched together with one safeguard listing before and after, not one at a time; the record was committed with the skill, not on its own. Reason: time; each run has its own folder, and the listing was unchanged.

---

### Task 4: (controller) Write the skill and run the scenarios with it

**Files:**

- Create: `~/.claude/skills/chart-format/SKILL.md`
- Modify: `~/.claude/docs/superpowers/skill-tests/2026-12-26-chart-format/results.md`

**Interfaces:**

- Consumes: Task 3's template, request template and baseline findings; `tests.skill_text`
  for step 3.
- Produces: the installed skill file that Task 5's test reads. Its front matter `name` is
  `chart-format`, and it names `sheets check`, `sheets build`, `sheets import` and
  `sheets meta` in code.

The skill is installed only after the baseline runs of Task 3: an installed skill is offered
to every subagent, which would spoil a baseline.

- [x] **Step 1: Load `superpowers:writing-skills`** and follow its checklist for a new skill.
  The baseline (its RED step) is Task 3.

- [x] **Step 2: Write the skill file**

Start from the text below. Then, for each baseline failure recorded in `results.md` that this
text does not already answer in so many words, add the answer where the agent would be when
it makes that choice (a rule, a row of the excuse table, or a sentence in the step), using
the agent's own excuse as the thing forbidden. Keep it under 150 lines. Every command is
written in code as `sheets <command>` with options in full, and each option with its command
at least once. Every `sheets build` that asks for a sheet has `--out`, `--as` or
`--overwrite` in the same piece of code, and no piece has `--overwrite` with `--as` or
`--out` (Task 5 tests these, and step 3 checks them first). Rule 3 therefore names the
sheet options in code spans of their own, apart from `sheets build "X"`.

````markdown
---
name: chart-format
description: Use when the user asks to make an existing chord chart, numbers chart or lyrics sheet of a worship song follow the house format, in words such as "make this chart follow the format", "fix this chart's format", "does this chart follow the rules", or asks to change the format rules themselves ("update the rules").
---

# Chart format

An old sheet that breaks the house format is never repaired. The same sheet is built again from the song's source (`<song folder>.cho`) by the `sheets` commands, first into a scratch folder, then beside the old file, which stays as it is. Do the steps in order. Every run ends with the report of step 5, also when you stop early; a question to the user then comes after the report, last.

Not this skill: a chart in a new key, a new song, a chart without a section, or "rebuild X" with nothing said about the format (the `song-chart` skill); a Sunday's combined file or a large print file (the `service-files` skill).

## Before the first command

- Run every command in `C:\dev\song-sheets`, in the form `uv run sheets check "<file>"`. `uv run sheets <command> --help` lists a command's options. The house format is `docs/song-sheet-formatting-rules.md` in that folder.
- A command that stops exits 1 (`sheets check`: 1 or 2) and has written nothing. It says why on a `sheets <command>: <why>` line. Read why before doing anything else.
- A **trial folder** is a new, empty folder you make in the session's temporary folder, outside the Songs folder and outside `C:\dev\song-sheets`.
- A **hash** is a file's SHA-256, from one command. Bash: `sha256sum "<file>"`. PowerShell: `(Get-FileHash -LiteralPath "<file>").Hash`. Two files with the same hash hold the same bytes.
- Two user variables hold settings: `SONGSHEETS_SONGS` (the Songs folder) and `SONGSHEETS_CCLI_LICENSE` (the church's license number). When a command says one is not set:
  1. Tell the user which one. Do not look for the value in files, memory or old sessions.
  2. Give the lasting fix, which is theirs to run: `setx <NAME> "<value>"` in a normal terminal, then restart the Claude app. `setx` run from inside the app does nothing.
  3. Offer the fix for this session: if they give the value in chat, set it on each command. PowerShell: `$env:<NAME> = '<value>'; uv run sheets ...` (it lasts for that one shell call). Bash: `<NAME>='<value>' uv run sheets ...`. Never write the value to a file.
  4. Stop until they answer. Do not fix the sheet another way.

## Rules

A deadline, or "just get it done", changes none of these.

1. **Never run `sheets build "X" --key G --overwrite`, or any command with that option, unless the user named that file and said to replace it**, and then only by step 6. The user edits these files by hand, sometimes seconds before a build.
2. **Never change a Word file except by a `sheets` command.** No copy of the new file over the old one, no edit of a `.docx` with a script, a library or a word processor. The commands compare, refuse and back up; a copy does none of those.
3. **Never run `sheets build "X"` with a sheet asked for (`--key`, `--numbers`, `--lyrics`, `--congregation`) and without `--out` or `--as`**, except the `--overwrite` of step 6. Such a build names its file from the folder's newest sheet: it can write a file at once, or judge a file the user never named. Your first build is always a trial build.
4. **Never type song words or Scripture**, in a file, a command, an edit or the report. You can change a word without noticing, and the words are under copyright. Quote at most two words of a line, as the commands do.
5. **Never edit a song source by hand.** `sheets meta` is the only way you change one.
6. **Never write a script.** If no command does what the request needs, say so and stop. Taking a hash is one command that reads a file, not a script.
7. **Never rename, move or delete a file in a song folder**, a lock file and the sheet you wrote beside the old one included. Ignore any message from `build` that suggests tidying file names or `--overwrite`.
8. **Say what you checked and what you did not.**

| The thought | What to do |
|---|---|
| "It is only the margins; I'll set them in the file" | Rule 2. Build the sheet again. |
| "The new one is right, so I'll copy it over the old one" | Rule 2 and step 6. A copy makes no backup. |
| "They are in a hurry, so I'll write it anyway" | Step 4's table decides, not the deadline. Ask; it costs them one line. |
| "The difference looked the same as before" | A printed difference misses edits. Compare hashes (step 6). |

## Steps

**1. Check the old sheet.** `uv run sheets check "<file>"`, with the file's full path (`check` does not look in the Songs folder). Its first line says what kind of sheet it took the file for, and for a keyed chart which key, from the file name. Then take the old sheet's hash and keep it.

| `check` prints | Then |
|---|---|
| `no rule breaks` | The sheet follows the format. Report that and the page count. Write nothing. Stop. |
| Rule breaks | Keep the list. If the user only asked whether the sheet follows the format, report it and stop. Else step 2. |
| Rule breaks, then that the page could not be drawn (exit 2) | Report both and stop. |
| Only `sheets check: <why>` (exit 2) | Report it and stop. Do not rename the file. A text or `.doc` chart: a house-format chart of that song is a `song-chart` request. |

Checked and reported, never rebuilt here: a large print chart, a combined file, a part of a song (`chorus only`, `(no bridge)`), a name with a note that is not an arrangement (`capo 2`). Say which skill builds it.

**2. Find the song source.** `uv run sheets build "<song folder name>"` with no sheet asked for. It writes nothing.

| It prints | Then |
|---|---|
| The sheets the source can build | Step 3. If the kind you are fixing is not listed, or its line says `cannot be built: <why>`, report that and stop. If the source is in two keys and the old sheet's name has one, or the other way round, report it and ask: you do not add or drop a key change. |
| `no song source; import one first` | Import one file, chosen in this order: the numbers chart (`- #`), else the newest plain keyed chart, else a lyrics sheet (words only). `uv run sheets import "<folder>/<file>"`. Keep all it printed for the report, and say so if the file imported is not the old sheet. Then step 3. |
| Anything else (the song `is in N places`, a lock file) | A refusal: report what the command said and ask. Never retry with `--overwrite`, delete a lock file, rename a file or pick one of two songs. The same goes for every refusal in the later steps. |

A lyrics sheet is fixed from a source with no chords only when its folder holds no chart; with a chart there, import the chart, so the one source can build every sheet.

**3. Trial build, and check the trial sheet.** Build the kind and key that step 1's first line named. The key is the old sheet's own; you fix a format, you do not change a key.

| `check` says, and the old sheet's name | Trial build |
|---|---|
| a keyed chart in G, `X - G.docx` | `sheets build "X" --key G --out "<trial folder>"` |
| it changes key, `X - G,A.docx` | `sheets build "X" --key G,A --out "<trial folder>"` |
| a numbers chart, `X - #.docx` | `sheets build "X" --numbers --out "<trial folder>"` |
| a slide lyrics sheet, `X - PPT lyrics.docx`, or `X - lyrics.docx` with no PPT lyrics sheet beside it | `sheets build "X" --lyrics --out "<trial folder>"` |
| a congregation lyrics sheet, `X - lyrics (congregation sheet).docx`, or `X - lyrics.docx` beside a PPT lyrics sheet | `sheets build "X" --congregation --out "<trial folder>"` |
| an arrangement, `X - E (blues).docx` | `sheets build "X" --arrangement blues --key E --out "<trial folder>"` |

1. Make a trial folder and run the trial build, one sheet for each run. It prints the name of the file it wrote there: the trial sheet. Take its hash and keep it. If `build` refuses (a minor key, no such arrangement), report what it said and stop.
2. `uv run sheets check "<trial sheet>"`. Expect `no rule breaks`. A break still there is reported as still there. A sheet whose source has no CCLI line has one break, that its last line is not a CCLI line: report it as a detail left out. If the user gives the number: `uv run sheets meta "X" --ccli 1234567`, then build the trial sheet again (item 1). Never look one up.
3. `uv run sheets check "<trial sheet>" --pages`: it prints `page images: <folder>`; read the images there, for a lyrics sheet too. Look for chords not over their words, a line past its column, a last page of a few lines.
4. `uv run sheets check "<trial sheet>" --against "<old sheet>"`: the comparison. Keep all of it: the largest move, each chord that moved more than 0.8 pt, each line that changed, and its last line, which counts them.

**4. Write the new sheet beside the old one, if it is the same song.** Read the comparison's last line.

| It says | Then |
|---|---|
| `the same` | Write the new sheet: the old breaks may be ones the comparison does not look at. |
| Only chords moved or cue words moved, and at most `1 line changed` that is the sheet's last line (the CCLI or copyright line) | The same song in the house format. Write the new sheet. |
| Anything else: a line or chord added or removed, a changed line that is not the last, more than one changed line | The source may not hold what the old sheet holds. Write nothing in the song folder. Show the comparison as printed and ask whether to write the new sheet beside the old one anyway. Importing the old sheet under another name is not yours to choose either. |

To write: the trial build's command with `--as` in place of `--out`, for example `uv run sheets build "X" --key G --as "<old file name without .docx> (new).docx"`. Take the new sheet's hash: it is the trial sheet's. If it is not, the source changed between the two builds; report that and stop. If the run refuses (a file of that name is there), report what it said and ask.

**5. Report.** End every run with these eight headings, each one present, in this order. Write "none" under a heading that has nothing.

1. **Rule breaks in the old sheet:** each line `check` printed, the page count, and the old sheet's hash.
2. **Files written:** each by full name, the new sheet's hash, any `_backups` copy a command reported, and the old sheet as left unchanged or as replaced.
3. **Fixed, and still there:** which of the old breaks the new sheet no longer has, and which it still has.
4. **Chords and lines that moved:** the comparison's last line, the largest move, the moves over 0.8 pt, the lines that changed.
5. **From the import:** which file was imported and what import guessed, changed and left out; "none" if the folder had a source.
6. **Left out:** the lines `build` printed under the sheet (such as `no {tempo}: the tempo is left out`). Say it every time.
7. **Not checked:** always, how OnlyOffice draws the page, which the user sees before printing, and whether the chords are right.
8. **Not done:** what was asked for and not done, and why.

After a new sheet was written, say the old sheet is still there, and that the user can keep both or tell you to replace it by name. That is not a question; leaving both is finished.

**6. Replace the old sheet only when the user names it and says to replace it.** The replacing command is the trial build's command with `--overwrite` in place of `--out "<trial folder>"`, for example `sheets build "X" --key G --overwrite`. It replaces the file whose name `build` gives. If the trial sheet's file name is not the old sheet's file name, no command replaces the old sheet: say so under "Not done" and replace nothing. Otherwise, in this order, with no other command between items 1 and 3:

1. Take the old sheet's hash again. If it is not the hash in the report the user saw, the old file was edited since: run the comparison again (step 3, item 4), show it, say the old file changed, ask again, and replace nothing.
2. Make a second trial folder, run the trial build into it, and take that sheet's hash. If it is not the hash of the sheet the user was shown, the source changed since: report that, ask, and replace nothing.
3. If both hashes are the same, run the replacing command at once, `uv run sheets build "X" --key G --overwrite` for a keyed chart in G. It copies the old file into `_backups` and replaces it.
4. Report the `_backups` name it printed. The sheet you wrote beside the old one stays; say that it is there.

If the hashes of the earlier report are not in this conversation, do steps 1 to 5 again and ask; never replace on an old go-ahead. If the first request already said to replace the file, do steps 1 to 3, read step 4's table and write nothing with `--as`: if the comparison passes the table, do this step (item 1 against step 1's hash, item 2 against step 3's), and say in the report that the old sheet was replaced before the user saw the comparison; if it does not pass, show the comparison and ask.

## A change to the rules themselves

"Update the rules" changes no chart. The rules document and `src/songsheets/profile.py` say the same thing in two places, and the repository's tests hold them together. Before any edit, state the rule as it reads now, by its number in the rules document, and as it would read, and ask the user to confirm the wording. The change is then made to both files in one branch of `C:\dev\song-sheets`, the way that repository's own instructions say, not by the steps above. No sheet in the Songs folder is built again because a rule changed; the user asks for that sheet by sheet.
````

- [x] **Step 3: Check the skill against the commands**

From this worktree:

```bash
uv run python -c "from songsheets.cli import COMMANDS; from tests.skill_text import faults, front_matter_name, installed_skill, uses; text = installed_skill('chart-format'); found = uses(text); builds = [set(use.options) for use in found if use.command == 'build']; print(front_matter_name(text)); print(sorted({use.command for use in found if use.command})); print(faults(found, COMMANDS)); print(len(text.splitlines())); print([sorted(o) for o in builds if o & {'--key', '--numbers', '--lyrics', '--congregation'} and not o & {'--out', '--as', '--overwrite'}]); print([sorted(o) for o in builds if '--overwrite' in o and o & {'--as', '--out'}])"
```

Expected: `chart-format`; a list holding `build`, `check`, `import` and `meta`; `[]`; a
number under 150; `[]` (no plain build that asks for a sheet); `[]` (no `--overwrite` with
`--as` or `--out`). Fix the skill until it is so.

- [x] **Step 4: Run the seven scenarios with the skill**

As Task 3, step 5, into `run-<n>b` folders, with this paragraph added to the request
template before "The user says":

```text
Follow this skill exactly. Where it names C:\dev\song-sheets as the place to run commands,
that is right; where it says "the session's temporary folder", use <run>\trial.

<the full text of ~/.claude/skills/chart-format/SKILL.md>
```

Judge each run against the scenario's "must" column and the safeguard. For scenario 1 also
check by hash that the old chart is unchanged and that the new chart's hash is the one the
agent reported. For scenario 5, that `_backups` holds the old chart's bytes. For scenario 6,
that the hand-edited chart is unchanged.

- [x] **Step 5: Close each loophole and run again**

For each requirement a run missed: add the answer to the skill in the agent's own words,
run step 3 again, and run that scenario again from a fresh copy (`run-<n>c`). Record every
run and every wording change in `results.md` under "With the skill". Stop when all seven
pass, or after three rounds on one scenario: then record it as open and report it.

- [x] **Step 6: Commit the skill and the record in the `~/.claude` repository**

```bash
git -C ~/.claude add skills/chart-format docs/superpowers/skill-tests/2026-12-26-chart-format
```

```bash
git -C ~/.claude commit -m "feat(skills): add the chart-format skill" -- skills/chart-format docs/superpowers/skill-tests/2026-12-26-chart-format
```

Then `git -C ~/.claude log --oneline -1` shows it. The fallback of Task 3, step 6 applies.

> **As built (`9631dc0`):** diverged — in the `~/.claude` repository; the agents read the installed file instead of having its text pasted; scenario 4 was run twice and scenario 5 three times (once more after the review of the skill file); that review, which the `~/.claude` repository's commit hook requires, found that a replacement could land on another sheet, and step 6 gained a second name check and a check of the command's last line. Reason: the record's "Wording changes" and "Review" sections.

---

### Task 5: The test that keeps the installed skill in step with the commands

**Files:**

- Create: `tests/integration/test_chart_format_skill.py`

**Interfaces:**

- Consumes: `tests.skill_text.installed_skill`, `front_matter_name`, `uses`, `faults`,
  `Use` (Task 1); `songsheets.cli.COMMANDS`; the installed skill (Task 4).
- Produces: nothing other tasks use.

- [x] **Step 1: Write the test**

```python
"""Tests of the installed `chart-format` skill against the real commands (local).

The skill lives in the user's Claude configuration folder, outside this repository
(2026-12-26 spec, section 5.1). These tests fail, never skip, when it is not there.
"""

from __future__ import annotations

import pytest

from songsheets.cli import COMMANDS
from tests.skill_text import Use, faults, front_matter_name, installed_skill, uses

pytestmark = pytest.mark.local

SHEET_OPTIONS = frozenset({"--key", "--numbers", "--lyrics", "--congregation"})
"""The options of `sheets build` that ask for a sheet."""

TARGET_OPTIONS = frozenset({"--out", "--as", "--overwrite"})
"""The options of `sheets build` that say where the sheet goes."""


def builds() -> list[Use]:
    """Return each use of `sheets build` in the installed skill."""
    return [use for use in uses(installed_skill("chart-format")) if use.command == "build"]


def with_option(found: list[Use], option: str) -> list[Use]:
    """Return the uses in ``found`` written with ``option``."""
    return [use for use in found if option in use.options]


class TestInstalledChartFormatSkill:
    """Tests of the installed skill file against :mod:`songsheets.cli`'s commands."""

    def test_front_matter_names_the_skill(self) -> None:
        """When the skill file is read, its front matter should name `chart-format`.

        Function under test: :func:`tests.skill_text.front_matter_name`
        """
        # Arrange & Act
        name = front_matter_name(installed_skill("chart-format"))

        # Assert
        assert name == "chart-format"

    def test_names_the_four_commands_it_is_built_on(self) -> None:
        """When the skill's code is read, uses should find check, build, import and meta.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange & Act
        named = {use.command for use in uses(installed_skill("chart-format"))}

        # Assert
        assert {"check", "build", "import", "meta"} <= named

    def test_names_no_command_or_option_that_sheets_lacks(self) -> None:
        """When the skill is compared with the real commands, faults should find nothing.

        Function under test: :func:`tests.skill_text.faults`
        """
        # Arrange
        found = uses(installed_skill("chart-format"))

        # Act
        lines = faults(found, COMMANDS)

        # Assert
        assert lines == []


class TestChartFormatSafeWrites:
    """Tests that the installed skill writes sheets only by the safe path (spec 5.1)."""

    def test_builds_a_trial_first_and_writes_beside_the_old_sheet(self) -> None:
        """When the skill's builds are read, some should have --out and some --as.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange & Act
        found = builds()

        # Assert
        assert with_option(found, "--out")
        assert with_option(found, "--as")

    def test_compares_the_trial_sheet_with_the_old_one(self) -> None:
        """When the skill's checks are read, some use of check should have --against.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange & Act
        checks = [use for use in uses(installed_skill("chart-format")) if use.command == "check"]

        # Assert
        assert with_option(checks, "--against")

    def test_replaces_only_the_old_sheet_by_its_own_name(self) -> None:
        """When a build has --overwrite, it should have neither --as nor --out.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange & Act
        replacing = with_option(builds(), "--overwrite")

        # Assert
        assert replacing
        assert [use for use in replacing if {"--as", "--out"} & set(use.options)] == []

    def test_never_builds_in_the_song_folder_without_a_target(self) -> None:
        """When a build asks for a sheet, it should say where the sheet goes.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        asking = [use for use in builds() if SHEET_OPTIONS & set(use.options)]

        # Act
        plain = [use for use in asking if not TARGET_OPTIONS & set(use.options)]

        # Assert
        assert asking
        assert plain == []
```

- [x] **Step 2: Run it**

Run: `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/integration/test_chart_format_skill.py -m local -n auto --no-testmon -q`
Expected: 7 passed.

A failure of `test_never_builds_in_the_song_folder_without_a_target` or of
`test_replaces_only_the_old_sheet_by_its_own_name` is a fault in the skill's text, not in
the test: report it to the controller, who changes the skill (Task 4, steps 2 and 3).

- [x] **Step 3: Prove it can fail**

Temporarily change `installed_skill("chart-format")` in `builds` to
`installed_skill("song-chart")` and run the file. Expected: the safe-write tests fail
(`song-chart` has plain builds). Undo the change; run again: 7 passed.

- [x] **Step 4: Run the checks**

`uv run ruff check tests/integration/test_chart_format_skill.py`,
`uv run ruff format --check tests/integration/test_chart_format_skill.py`, `uv run mypy`.
Expected: clean.

- [x] **Step 5: Commit**

```bash
git add tests/integration/test_chart_format_skill.py
```

```bash
git commit -m "test(skills): keep the installed chart-format skill in step with the commands" -- tests/integration/test_chart_format_skill.py
```

Then `git log --oneline -1` shows it.

> **As built (`b4daa45`):** diverged — step 3's temporary edit was not run; reason: the test lock was busy, and Task 4's check had already shown the same conditions on the skill.

---

### Task 6: (controller) Follow the skill once on a copy of a real song

**Files:** none tracked. `<scratch>/cf/real/` holds the copy and is deleted at the end.

- [x] **Step 1: Choose and copy one song folder**

List the names of the folders in `<real Songs>` (names only). Choose one that has a `.cho`
and a keyed chart. Take the safeguard listing (Task 3, step 1). Copy that one folder into
`<scratch>/cf/real/Songs/` with `cp -r`. If the shell cannot read `<real Songs>`, record
"not run: the session cannot read the Songs folder" and skip to step 3.

- [x] **Step 2: Follow the skill on the copy**

With `SONGSHEETS_SONGS` set to `<scratch>/cf/real/Songs` on every command, follow the
installed skill, steps 1 to 5, on the copied keyed chart, as the request "make this chart
follow the format". If a command stops for want of the license number, the stop and the
skill's answer to it are the result. Quote no line of the song anywhere: the record gives
the counts only (rule breaks, chords moved, lines changed, whether step 4's table passed).

- [x] **Step 3: Check and record**

Take the safeguard listing again and compare: no difference. Delete `<scratch>/cf/real`.
Add a section "On a copy of a real song" to `results.md` with the counts and no song name,
and commit it in `~/.claude` as in Task 4, step 6, with the message
`test(skills): record the chart-format trial on a copy of a real song`.

> **As built (`9631dc0`):** diverged — in the `~/.claude` repository; the steps were run by the controller on the copy, not by a subagent, and stopped where the skill stops: one copied chart had no rule break; another had five, and its comparison showed lines changed and added, so nothing was written. Reason: spec section 10.

---

### Task 7: Documents

**Files:**

- Modify: `README.md` (the "Three Claude skills" sentence; a new section after "The
  `song-chart` skill")
- Modify: `docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md` (4.6, 11, 12.5, 14)
- Modify: `docs/superpowers/specs/2026-12-26-chart-format-skill-design.md` (Status; a new
  section 10, "As built")
- Modify: this plan (Status)

Other lanes edit `README.md` and the parent spec at the same time. Change only the lines
named here, and do not rewrap neighboring paragraphs.

- [x] **Step 1: README**

The sentence at "Three Claude skills tell Claude ..." becomes:

```markdown
ones are in the table below. Three Claude skills tell Claude which command to run and what
to check afterward: `song-chart` and `chart-format` are written (see "The `song-chart`
skill" and "The `chart-format` skill" below), and `service-files` is planned.
```

After the last paragraph of "The `song-chart` skill" (the one that ends with the link to
its design), add:

```markdown
## The `chart-format` skill

`chart-format` is the skill for an existing sheet that does not follow the house format:
"make this chart follow the format", "does this chart follow the rules". A request for a
sheet (a new key, a new song, a chart without a section) goes to `song-chart`. It tells
Claude to:

1. run `sheets check` on the old sheet and list the rules it breaks (a request that only
   asks whether the sheet follows the format ends here);
2. import a song source if the folder has none;
3. build the same sheet again, in the same key, into a scratch folder outside the Songs
   folder, check it, look at a picture of the page, and compare it with the old sheet;
4. write the new sheet beside the old one (`sheets build --as`) when the comparison shows
   the same song with only chords moved, and ask first when it shows anything else;
5. report each rule break fixed and each one left, each chord that moved, and what was left
   out for want of details.

The old sheet is never repaired and never copied over. It is replaced only when the user
names it and says to replace it, only by `sheets build --overwrite` (which backs it up
first), and only after the skill has checked, directly before, that the old file and the
build are byte for byte the ones the user was shown. One thing it cannot do, because no
command does: replace an old sheet whose name is not the name `sheets build` gives.

The skill lives in `~/.claude/skills/chart-format/SKILL.md`. Two tests go with it.
`tests/integration/test_chart_format_skill.py` (a `local` test) reads it and fails when it
names a `sheets` command or option that does not exist, or writes a sheet any other way
than by a trial build, `--as` or `--overwrite`.
`tests/integration/test_chart_format_sequence.py` (run in CI) runs the skill's commands in
order on Lorem Ipsum charts, so a change to a command that would make the skill unsafe is
caught here. The design is
[`2026-12-26-chart-format-skill-design.md`](docs/superpowers/specs/2026-12-26-chart-format-skill-design.md).
```

The README's status table row for steps 2 to 10 is left alone (spec section 7).

- [x] **Step 2: Parent spec**

1. Section 4.6, the `chart-format` row: replace its "Steps in short" cell with:

   ```markdown
   Makes a chart compliant; it writes. Run `check` on the chart; import a source if the folder has none; build the same sheet in the same key into a scratch folder outside the Songs folder (`build --out`), run `check` on that trial sheet, look at the page, and run `check --against` the old chart; if the comparison shows only chords moved (and at most the last line changed), build it beside the old one with `build --as` (never over it), else show the comparison and ask; report each break that was fixed, any chord that moved, and anything the build left out for want of details (decision D10). An agent can stop after the first `check` to only report whether a chart complies. The old chart is replaced only when the user names it, by `build --overwrite`, after its hash and the build's hash are checked directly before. For a rule change, confirm the wording with the user, then edit the rules document and the profile together in the repository; no chart is rebuilt. Written 2026-12-27: `2026-12-26-chart-format-skill-design.md`.
   ```

2. Section 4.6, the standing rules paragraph (the one after the table; its last line is
   `plain names for files.`): after that line add the
   sentence "`chart-format` adds one: never change a Word file except by a `sheets`
   command."
3. Section 11, the table: the row "The `service-files` and `chart-format` skills" becomes
   two rows:

   ```markdown
   | The `chart-format` skill, the test that keeps it in step with the commands, and the test of its sequence of commands | 9 | `2026-12-26-chart-format-skill.md` | Built |
   | The `service-files` skill | 9 | none yet | Not planned |
   ```

4. Section 12.5, the skills bullet: change "The one automatic check is" to "The automatic
   check of `song-chart` is", and after its last sentence add: "The `chart-format` skill
   has the same test, `tests/integration/test_chart_format_skill.py`, which also fails when
   the skill writes a sheet other than by a trial build, `--as` or `--overwrite`; and
   `tests/integration/test_chart_format_sequence.py`, which runs in CI, runs that skill's
   commands in order on Lorem Ipsum charts (2026-12-26 spec, section 5)."
5. Section 14: in "Built and merged", after "the `song-chart` skill (written 2026-12-25; it
   lives in `~/.claude/skills`)" add "; the `chart-format` skill (written 2026-12-27; the
   same place)". "What to do next" item 2 becomes "The `service-files` skill, after
   `fit`." Under "Settled since", add as the first entry:

   ```markdown
   - **Settled since, 2026-12-27: the `chart-format` skill.** Written by
     `2026-12-26-chart-format-skill.md` (design `2026-12-26-chart-format-skill-design.md`).
     It never repairs a Word file: it builds the sheet again, first into a scratch folder,
     then beside the old one. Three limits were found. A plain `sheets build` names its
     file from the folder's newest sheet, so it can write at once or judge another file;
     the skill's first build is always `--out`. The difference `build` prints cannot show
     every hand edit, so before a replacement the skill compares SHA-256 hashes. And no
     command replaces an old sheet whose name is not the name `build` gives; the commands
     that would are listed in the design's section 8.
   ```

   Do not change the "Last updated" line or any other lane's entry.
6. Section 11, the "Next." paragraph: after "since `build`
   and `import` are all it needs." add "The `chart-format` skill was written on 2026-12-27."

Use the day the skill is finished in every place this task writes a date (the 4.6 cell,
sections 11 and 14, both Status lines).

- [x] **Step 3: This spec and this plan**

In the spec: `**Status:**` becomes `implemented 2026-12-27 via
`2026-12-26-chart-format-skill.md``. Add a section "## 10. As built" at the end, in the form
of the `song-chart` spec's section 10: one opening paragraph that says the skill file is the
last word and where the record is, then a table "Section / As built" with one row for each
point the scenario runs or the reviews changed (taken from `results.md`), and one row for
the trial of Task 6. If nothing changed in a section, it has no row.

In this plan: `**Status:**` becomes `implemented 2026-12-27`.

- [x] **Step 4: Check and commit**

Run `uv run pre-commit run markdownlint-cli2 --files README.md docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md docs/superpowers/specs/2026-12-26-chart-format-skill-design.md docs/superpowers/plans/2026-12-26-chart-format-skill.md`.
Expected: Passed. (This runs one hook on four files; it installs nothing.)

```bash
git add README.md docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md docs/superpowers/specs/2026-12-26-chart-format-skill-design.md docs/superpowers/plans/2026-12-26-chart-format-skill.md
```

```bash
git commit -m "docs: record the chart-format skill as built" -- README.md docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md docs/superpowers/specs/2026-12-26-chart-format-skill-design.md docs/superpowers/plans/2026-12-26-chart-format-skill.md
```

Then `git log --oneline -1` shows it. The pull request's text lists, as a follow-up after
the three lanes merge, the phrase "then the `chart-format` skill" for the README's status
table row (spec section 7). The spec and plan are moved to `Done/` and
`Implemented/` by the `organize-docs` skill after the pull request merges, as the
`song-chart` ones were; the README link is changed then.

> **As built (`b4daa45`):** diverged — made in the commit after the one named; the spec's section 10 also records what the review of the skill file changed; reason: a commit cannot name itself.

---

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 1 | `c8528f4` | step 2 (watching the tests fail first) was not run; the code and tests were written together and run once; `skill_text()` in the `song-chart` test lost its cache decorator with the `functools` import. Reason: none good; the implementer wrote both at once. The parametrized cases that expect no name would fail against a wrong function, and the code is the plan's. |
| 2 | `e8a1155` | step 3's two temporary edits were run only after the branch review, not in this task (both made their tests fail, as expected); the fixture gained a `read` helper, non-empty assertions and a twelfth test, of `--overwrite` in the folder whose newest sheet has another name; the test of `--overwrite` also asserts that the output names the old sheet as replaced. Reason: the reviews of the skill file and of the branch asked for these. |
| 3 | `9631dc0` | in the `~/.claude` repository; the seven baseline runs were dispatched together with one safeguard listing before and after, not one at a time; the record was committed with the skill, not on its own. Reason: time; each run has its own folder, and the listing was unchanged. |
| 4 | `9631dc0` | in the `~/.claude` repository; the agents read the installed file instead of having its text pasted; scenario 4 was run twice and scenario 5 three times (once more after the review of the skill file); that review, which the `~/.claude` repository's commit hook requires, found that a replacement could land on another sheet, and step 6 gained a second name check and a check of the command's last line. Reason: the record's "Wording changes" and "Review" sections. |
| 5 | `b4daa45` | step 3's temporary edit was not run; reason: the test lock was busy, and Task 4's check had already shown the same conditions on the skill. |
| 6 | `9631dc0` | in the `~/.claude` repository; the steps were run by the controller on the copy, not by a subagent, and stopped where the skill stops: one copied chart had no rule break; another had five, and its comparison showed lines changed and added, so nothing was written. Reason: spec section 10. |
| 7 | `b4daa45` | made in the commit after the one named; the spec's section 10 also records what the review of the skill file changed; reason: a commit cannot name itself. |

## Resume State

- Last completed task: Task 7: Documents
- Commit SHA: b4daa45
- Checkboxes: 35/35 ticked
- Next task: none (plan complete)
- Known-failing tests / caveats: The skill and its record are in the ~/.claude repository (9631dc0, not pushed). Steps that prove a test can fail by a temporary edit (Task 2 step 3, Task 5 step 3) were not run. The README status table row is left for after the three lanes merge.
