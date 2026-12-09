# Song Sheets Render Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Spec:** `2026-11-21-song-sheet-tooling-design.md`

**Status:** implemented 2026-12-08

**Goal:** Build the `render` library module of spec section 4.2: run LibreOffice and
Ghostscript (and Word, when asked) in their own processes with a time limit, to turn a
`.docx` into a PDF, a page count, page images and the position of every character.

**Architecture:** `songsheets.render` is a package of small files. `programs` finds each
external program and says where it looked when one is missing; `process` runs one program
inside a Windows job object with a time limit and gives it a temporary folder that is
removed afterward; `libreoffice`, `ghostscript` and `word` each drive one program;
`positions` turns Ghostscript's text output into characters with positions in millipoints;
`__init__` joins them in one `render()` call. Nothing is written next to the input file and
no existing file is replaced: results go only into the folder the caller names.

**Tech Stack:** Python 3.12 standard library only (`subprocess`, `ctypes` for the job
object, `tempfile`, `re`, `html`), LibreOffice 7.5.4 (`soffice.com`), Ghostscript 10.07.1
(`gswin64c.exe`), Windows PowerShell 5.1 and Word through COM for the optional second
opinion; pytest with xdist, mypy strict, ruff, import-linter.

## Global Constraints

- **Python 3.12** through `uv`. **No runtime dependencies**: `render` imports only the
  standard library. It imports no other `songsheets` module, and no other module of this
  plan's siblings is assumed.
- **Windows only** (spec section 10). `render` refuses to import elsewhere.
- **Every external program runs in its own process with a time limit** (spec section 4.2,
  decision D4, section 8 "Word automation hung"). Default limits: LibreOffice 150 s (the
  prototype's `Render-Docx.ps1`), Ghostscript 60 s, Word 120 s (the prototype's
  `Export-WordPdf.ps1`).
- **Nothing leaks** (the user's scratch-script rule). Every program runs inside a Windows
  job object made with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`, so it and everything it
  starts end when the time limit passes, when the call returns, or when Python dies. Every
  temporary folder is made by `process.work_folder()`, which removes it afterward, and
  LibreOffice and Ghostscript get that folder as their own `TMP` and `TEMP`
  (`run_limited(..., temp_dir=...)`), so the temporary files they make, even when stopped
  at a time limit, go with it instead of piling up in the user's `%TEMP%`. Word is
  started by COM outside any job, so `word` stops it by process id (Task 6). Tests start
  every process that `run_limited` does not start inside a kill-on-close job of their own
  (`render_helpers.contained`), so a test run that fails, is stopped or crashes still
  leaves nothing running.
- **The user's files are never touched.** The input file is copied into a temporary folder
  before any program sees it (LibreOffice can leave a `.~lock.` file next to a file it
  opens). Results are written only into the `out_dir` the caller names, never over an
  existing file (`FileExistsError`). Spec section 7.2's backups and `--overwrite` belong
  to the `files` module, not here.
- **Missing programs are reported clearly** (spec section 10): `ProgramMissingError` names
  the program, every place looked, and how to fix it. A missing program is a failure,
  never a skip, in tests too: CI installs both programs (`.github/workflows/ci.yml`).
- **Positions are integers in millipoints** (thousandths of a point), as everywhere in the
  library. Ghostscript's `txtwrite` at 7200 dpi gives 1/100 pt units, so a unit is 10
  millipoints (the 0.01 pt resolution of spec section 6).
- **Running tests.** Every command that runs tests is written
  `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <test files> -q --no-testmon`
  (an unwrapped pytest command is blocked by a hook; `pyproject.toml` turns testmon on by
  default, and testmon can deselect the very tests a step means to run, so every run
  whose result counts passes `--no-testmon`). Inside a task, run only that task's test files.
  A wait on the machine-wide lock can be long; run the command in the background when a
  tool call has a time limit. ruff, mypy and `lint-imports` need no wrapper.
- **Tests that start programs** live in `tests/integration/` and carry
  `pytestmark = pytest.mark.xdist_group(name="render")`, so under `-n auto` they run one at
  a time in one worker instead of starting several LibreOffice processes at once.
- **No song words and no Scripture text** anywhere: tests use Lorem Ipsum only, and never
  copy anything from `prototype/` except the program arguments named in this plan. No
  personal paths or names: the user's Songs folder is written `<Songs folder>`.
- **Unit test style** is the one in `~/.claude/development-methodology.md`: a docstring
  `When ..., <function> should ....` (one line, ending in a period) then a blank line and a
  `Function under test:` line; one `class Test<FunctionName>:` per function under test;
  `# Arrange` / `# Act` / `# Assert`; value-only variants as one parametrized test; helpers
  at module level.
- **Commits**: conventional commits; `git add` and `git commit` in separate commands; no
  attribution lines; American spelling. No task bumps the version or makes a tag.

## Scope

In this plan: the `render` package, its tests, the import-linter entry that places it, and
a short README section.

Out of this plan:

- `check --against` (spec section 6). It will compare chord positions using
  `render.characters()` and the `Char` records this plan produces; the line grouping,
  column split and pairing of chord and lyric lines are `check`'s job, not `render`'s.
- The rendered-positions acceptance test of section 12.4 (a Lorem chart built by `compose`,
  rendered, every chord within 0.8 pt). It needs `compose`; it belongs to the plan that
  builds `check --against`.
- Any `sheets` command, `fit`, `compose`, `files`, `importers`.
- Rendering with OnlyOffice (decision D4, option B was not chosen).

### Measured on this machine on 2026-12-08 (probes run while writing this plan)

These facts were checked with LibreOffice 7.5.4.2, Ghostscript 10.07.1 and Word 16 before
the plan was written; the tests pin the ones that matter.

| Fact | Evidence |
|---|---|
| `soffice.com --headless --norestore --convert-to pdf --outdir <dir> <file>` with `-env:UserInstallation=<file URI>` exits 0 and writes `<stem>.pdf`; no lock file is left next to the input | `lorem-sample-keyed.docx` converted; input folder listing unchanged |
| A fresh profile costs about 12 s: first conversion 14.5 s, second with the same profile 2.5 s | timed |
| Killing `soffice.com` through a job object at 0.5 s leaves no `soffice.bin` running | `tasklist` before and after |
| Ghostscript page count: `gswin64c -q -dNODISPLAY --permit-file-read=<path> -c "(<path>) (r) file runpdfbegin pdfpagecount = quit"` prints the count, with SAFER on; parentheses in the path work when escaped with a backslash; without `--permit-file-read` it fails with `/invalidfileaccess` | 1 and 3 pages counted; a folder named `a (b) c` |
| `txtwrite` with `-dTextFormat=0 -r7200` writes only `<page>`, `</page>`, `<span bbox=".." font=".." size="..">`, `</span>` and `<char bbox="x0 y x1 y" c=".."/>` lines; the two y values of a char are equal (the baseline, measured from the top of the page) | 1,957 chars, 86 spans, one page |
| Font names carry a six-letter subset prefix (`BAAAAA+Arial-BoldMT`); the flat sign comes out as `c="&#x266d;"` in font `SegoeUISymbol`; `&`, `<`, `>`, `"` and `'` come out as XML entities | a Lorem chart built with `docx_io` |
| A 12 pt superscript is drawn at 7 pt, 4.75 pt above the baseline | `size="7.0000"`, y 29.80 against 34.55 |
| A damaged PDF makes Ghostscript exit 1 with its error on standard output | `not a pdf` bytes |
| Word through PowerShell COM (`Documents.Open(path, $false, $true, $false)`, `ExportAsFixedFormat(pdf, 17)`, `Close([ref]$false)`, `Quit([ref]$false)`) exports a PDF in about 8 s and Word exits | the script of Task 6 |
| Passing plain `0` to `Close` or `Quit` fails ("should be a System.Management.Automation.PSReference") and **left WINWORD.EXE running**, so Word must be stopped by process id even when the script fails, not only on a time limit | first probe run |
| `Get-Process -Name WINWORD ... ; exit 0` lists each process id with its window title, and exits 0 when none run; a hidden Word has an empty title | PowerShell probe |
| Word's process id cannot be known before `New-Object -ComObject Word.Application` returns: starting `WINWORD.EXE /Automation -Embedding` first and then calling `New-Object` does not attach to it; COM started a second Word and the first was left running. So the pid file written right after `New-Object` stays the exact way to find the Word a run started | PowerShell probe, Word 16 |
| A Word started by COM has the command line `"...\WINWORD.EXE" /Automation -Embedding` and its parent is `svchost.exe` (the COM launcher), not the script; a Word the user opens has no `/Automation` in its command line | `Get-CimInstance Win32_Process` |
| A windowless `/Automation` Word started the day before by some other automation was still running; the "appeared during this run" test leaves such a process alone | `Get-CimInstance Win32_Process` |
| Joining `Get-CimInstance Win32_Process -Filter 'Name=''<name>.exe'''` (CommandLine) with `Get-Process -Name <name>` (MainWindowTitle) in one PowerShell call prints `<id><TAB><title><TAB><command line>` per process and nothing, with exit 0, when none run | the `_running` command of Task 6, run from Python for `python.exe`, `WINWORD.EXE` and a name with no process |
| `txtwrite` (`-dTextFormat=0 -r7200`) writes an empty `<page>` / `</page>` pair for a page with no text, and `pdfpagecount` counts that page | a LibreOffice 7.5.4 PDF of a `.docx` whose middle page is blank: count 3, three page elements, the middle one empty; a Ghostscript-made PDF of two blank pages: count 2, two empty page elements |

So the text pages and the page count agree for blank pages too. `render()` still checks
that they agree and fails loudly if not (Task 7), as a guard: a surprise there shows up as
an error, never as characters on the wrong page.

## Parallel plans and shared files

This plan is one of seven written at the same time for wave 1 (`files`, `compose`,
`importers`, `service`, `paragraphs`, the rule checker, and this one). They may be run in
parallel worktrees. This plan edits three shared files, each in its own small step so a
conflict is easy to resolve by hand:

| Shared file | Edit | Task, step |
|---|---|---|
| `pyproject.toml` | adds `songsheets.render` to the `chordpro` entry of the import-linter `layers` contract | Task 1, Step 5 |
| `tests/fitness/test_pure_imports.py` | adds `"render"` to the expected set in `test_the_real_rules_are_the_six_modules_and_the_placement_pair`, a `render` row to `TestAllowedInternal`, and `"render"` to the rows of the modules above it | Task 1, Step 5 |
| `README.md` | adds a short "Rendering" subsection at the end of "Development" | Task 7, Step 6 |

**Likely conflicts:** sibling plans that add their own modules edit the same `layers` line
and the same expected set. Resolve by keeping every module both sides added, as "The wave-1
import layers" (below) says: `render` sits in the `chordpro` entry, last, after
`songsheets.files`, so none of the pure modules can import it, and every module above that
entry (`check`, `importers`, `notes`, `service`, `compose`, `commands`, `cli`) has
`"render"` in its row. This plan does not touch `profile.py`, `cli.py` or
`.github/workflows/ci.yml`.

**Dependencies on sibling pieces:** none. `render` imports nothing from `songsheets`. What
it offers the others:

| Consumer (later or sibling plan) | Uses |
|---|---|
| `check --against` | `render(docx, out_dir)` or `convert` + `characters`; `Char`, `Page` |
| `sheets build`, `sheets service` (page count, "the file opens") | `render(...).page_count` |
| `fit` (render, read where each title landed, adjust, repeat) | `libreoffice_profile()` to keep one warm profile across many renders; `characters` |
| `importers` / `sheets catalog` (`.doc` charts, spec section 4.5) | `convert(doc_path, temp_dir, "docx")`; `ProgramMissingError` to report "LibreOffice missing" and skip the folder (section 12.3) |

## The wave-1 import layers (the same text in all seven wave-1 plans)

The `files`, `render`, `compose`, `importers`, `service`, `paragraphs` (`notes`, `commands`,
`cli`) and rule checker (`check`) plans each add modules to the import-linter `layers`
contract in `pyproject.toml` and to `tests/fitness/test_pure_imports.py`. They may run in
parallel worktrees and merge in any order, or one after another on `main`. They all aim at
one final layout, so any order gives the same two files.

Once all seven have landed, the `layers` list reads:

```toml
layers = [
    "songsheets.cli",
    "songsheets.commands",
    "songsheets.compose",
    "songsheets.check | songsheets.importers | songsheets.notes | songsheets.service",
    "songsheets.chordpro | songsheets.placement | songsheets.docx_io | songsheets.files | songsheets.render",
    "songsheets.chords",
    "songsheets.metrics",
    "songsheets.profile",
]
```

Why each sits where it does: `files` and `render` import no `songsheets` module, so they join
the `chordpro` entry. `check`, `importers`, `notes` and `service` import only the six core
modules and none of each other, so they share one entry (two independent modules stacked as
two entries would wrongly let the upper one import the lower). `compose` sits above `service`:
its later combined-files work reads `service`'s `ResolvedService`. `commands` imports `notes`,
`check` and `render` now and every module later; `cli` imports `commands`.

In `tests/fitness/test_pure_imports.py`, the finished state is:

- `TestLoadRules.test_the_real_rules_are_the_six_modules_and_the_placement_pair` keeps its
  name. Its docstring's first line is
  `"""When the real pyproject.toml is read, LAYERS should hold every module.` and its
  `assert names == {...}` set names every module on the branch, in this order (the
  canonical order): `profile`, `metrics`, `chords`, `chordpro`, `placement`, `docx_io`,
  `files`, `render`, `check`, `importers`, `notes`, `service`, `compose`, `commands`, `cli`.
- `TestAllowedInternal.test_each_module_may_import_the_lower_layers` has these rows after
  the `docx_io` row, in this order, each set's names in the canonical order. A row lists
  exactly the modules in the entries below its module's entry:

  ```python
  ("files", {"profile", "metrics", "chords"}),
  ("render", {"profile", "metrics", "chords"}),
  ("check", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io", "files", "render"}),
  ("importers", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io", "files", "render"}),
  ("notes", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io", "files", "render"}),
  ("service", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io", "files", "render"}),
  ("compose", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io", "files", "render", "check", "importers", "notes", "service"}),
  ("commands", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io", "files", "render", "check", "importers", "notes", "service", "compose"}),
  ("cli", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io", "files", "render", "check", "importers", "notes", "service", "compose", "commands"}),
  ```

- `TestAllowedInternal.test_an_unknown_module_raises` asks for `"no_such_module"`, not
  `"compose"` (the `compose` plan makes this change, since `compose` becomes a real module).

**Merge recipe.** On any branch, the `layers` list and the rows are the final ones above with
every module that is not on the branch left out, and an entry left empty dropped. A module is
on the branch when its source is there or the step being carried out adds it. So the step
that adds a module:

1. puts it in the `layers` list in the entry the final list gives it, after the modules the
   final list puts before it in that entry; if no module of that entry is on the branch yet,
   it makes the entry, between the entries the final list puts around it;
2. adds its name to the `assert names == {...}` set, at its place in the canonical order;
3. adds its own row, at its place in the row order, listing only the modules on the branch
   that its final row lists;
4. adds its name, at its place in the canonical order, to the row of every module on the
   branch whose final row holds it.

Write a new or changed row on one line, then run
`uv run ruff format tests/fitness/test_pure_imports.py`, which splits the long ones. On a merge
conflict in either file, keep both sides' modules and write the lines out again from the final
layout; never pick one side.

## File Structure

| File | Responsibility | Task |
|---|---|---|
| `src/songsheets/render/__init__.py` | Public names; `Engine`, `Rendering`, `render()` | 1, 3 to 7 |
| `src/songsheets/render/errors.py` | `RenderError` and its three kinds | 1 |
| `src/songsheets/render/programs.py` | `Program`, `LIBREOFFICE`, `GHOSTSCRIPT`, `POWERSHELL`, `find_program` | 1 |
| `src/songsheets/render/process.py` | `Job` (kill-on-close job object), `run_limited`, `work_folder`, `copy_to_new_file`, `pid_alive`, `terminate_process` | 2 |
| `src/songsheets/render/positions.py` | `Char`, `Page`, `parse_txtwrite` (pure) | 3 |
| `src/songsheets/render/libreoffice.py` | `convert`, `LibreOfficeProfile`, `libreoffice_profile` | 4 |
| `src/songsheets/render/ghostscript.py` | `page_count`, `page_images`, `characters` | 5 |
| `src/songsheets/render/word.py`, `src/songsheets/render/word_export.ps1` | `word_to_pdf`, `WordHost`; stopping Word afterward | 6 |
| `tests/unit/test_render_programs.py` | `find_program`; the messages of `ProgramMissingError` and `RenderTimeoutError` | 1 |
| `tests/unit/test_render_positions.py` | `parse_txtwrite` | 3 |
| `tests/unit/test_render_word.py` | `parse_process_list`, `stray_pids`, `pick_stray`, `read_pid_file` | 6 |
| `tests/integration/__init__.py`, `tests/integration/render_helpers.py` | Shared helpers: stand-in paths, process-id waits, `contained` (a test's own kill-on-close job), a Lorem chart document | 2, 5 |
| `tests/integration/stand_ins/__init__.py`, `tests/integration/stand_ins/sleeper.py`, `tests/integration/stand_ins/fake_word.py` | Stand-in programs | 2, 6 |
| `tests/integration/test_render_process.py` | `run_limited`, `work_folder`, `copy_to_new_file`, `pid_alive`, `terminate_process` | 2 |
| `tests/integration/test_render_libreoffice.py` | `convert`, profiles | 4 |
| `tests/integration/test_render_ghostscript.py` | `page_count`, `page_images`, `characters` | 5 |
| `tests/integration/test_render_word.py` | `word_to_pdf` with the stand-in host | 6 |
| `tests/integration/test_render.py` | `render()` | 7 |
| `pyproject.toml`, `tests/fitness/test_pure_imports.py`, `README.md` | Shared edits (see above) | 1, 7 |
| `gate-progress.log` | One line per task from the plan executor, if it keeps one | 1 to 7 |

How the pieces fit:

```text
render(docx, out_dir)
  -> libreoffice.convert(docx, out_dir, "pdf")   or   word.word_to_pdf(docx, out_dir)
  -> ghostscript.page_count(pdf)
  -> ghostscript.characters(pdf)  -> positions.parse_txtwrite(text) -> (Page(Char, ...), ...)
  -> ghostscript.page_images(pdf, out_dir, dpi)   (only when image_dpi is given)
each program: programs.find_program(...) -> process.run_limited(...) inside process.work_folder()
```

## Spec coverage

| Spec item | Task |
|---|---|
| 4.2 `render`: own processes, time limit | 2 (all programs go through `run_limited`) |
| 4.2 `render`: `.docx` to PDF | 4 (LibreOffice), 6 (Word) |
| 4.2 `render`: page count | 5 |
| 4.2 `render`: page images | 5 |
| 4.2 `render`: character positions | 3, 5 |
| D4: LibreOffice by default, Word as an optional second opinion | 4, 6, 7 (`Engine`) |
| 10: LibreOffice and Ghostscript reported clearly when missing | 1, 4, 5 |
| 10: Word optional, with a time limit | 6 |
| 10 / 4.5: LibreOffice converts `.doc` copies | 4 (`convert(..., "docx")`) |
| 12.4: Word does not answer (a stand-in that sleeps): stopped at the time limit and reported; no Word process left running | 6 |
| 6: 0.01 pt resolution | 3, 5 (`-r7200`, millipoints) |
| 4.2 shortcomings of `verify_pdf.py`: only 12 and 14 pt, fixed 306 pt column split, merged pages | 3, 5: every size and font is kept, no column is assumed, pages stay separate. Pairing lines within a column is `check`'s job |

---

### Task 1: The package, its errors, and finding the programs

`render` starts as a package with its error classes and `find_program`. `find_program`
looks in a fixed order and fails loudly: an environment variable naming the program's
full path wins when set (and is an error, not a hint, when it names no file); then `PATH`;
then the usual install folders, taking the highest version when there are several
(`gs10.07.1` beats `gs9.56.1`, which a plain text sort would get wrong). CI puts
LibreOffice on `PATH`; on this machine it is found in `C:\Program Files\LibreOffice\program`.

**Files:**

- Create: `src/songsheets/render/__init__.py`, `src/songsheets/render/errors.py`,
  `src/songsheets/render/programs.py`
- Test: `tests/unit/test_render_programs.py`
- Modify (shared): `pyproject.toml` (layers line), `tests/fitness/test_pure_imports.py`
  (expected module set)

**Interfaces:**

- Consumes: nothing from earlier tasks.
- Produces, in `songsheets.render.errors`:
  - `class RenderError(Exception)`
  - `class ProgramMissingError(RenderError)`: `__init__(self, program: str, looked_in: Sequence[str], hint: str)`; attributes `.program`, `.looked_in: tuple[str, ...]`, `.hint`
  - `class RenderTimeoutError(RenderError)`: `__init__(self, program: str, seconds: float, *, left_running: Sequence[int] = ())`; `.program`, `.seconds`, `.left_running: tuple[int, ...]` (ids of processes that may belong to the run but could not be told apart from others, so were not stopped; only Word's fallback in Task 6 fills it)
  - `class RenderFailedError(RenderError)`: `__init__(self, program: str, exit_code: int | None, detail: str)`; `.program`, `.exit_code`, `.detail`
- Produces, in `songsheets.render.programs`:
  - `@dataclass(frozen=True) class Program`: `name: str`, `env_var: str | None`, `path_names: tuple[str, ...]`, `install_folders: tuple[tuple[Path, str], ...]`, `hint: str`
  - constants `LIBREOFFICE` (env var `SONGSHEETS_SOFFICE`, `soffice.com`), `GHOSTSCRIPT` (env var `SONGSHEETS_GHOSTSCRIPT`, `gswin64c.exe`), `POWERSHELL` (`powershell.exe`)
  - `def find_program(program: Program, *, environ: Mapping[str, str] | None = None, search_path: str | None = None) -> Path` (`environ` defaults to `os.environ`; `search_path` to `PATH`)

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_render_programs.py`:

```python
"""Unit tests for songsheets.render.programs."""

from __future__ import annotations

from pathlib import Path

import pytest

from songsheets.render.errors import ProgramMissingError, RenderTimeoutError
from songsheets.render.programs import Program, find_program

ENV_VAR = "SONGSHEETS_TEST_LOREM"


def _program(tmp_path: Path, env_var: str | None = ENV_VAR) -> Program:
    """Return a stand-in program installed, if anywhere, under ``tmp_path / "gs"``."""
    return Program(
        name="Lorem",
        env_var=env_var,
        path_names=("lorem.exe",),
        install_folders=((tmp_path / "gs", "gs*/bin/lorem.exe"),),
        hint="Install Lorem.",
    )


def _touch(path: Path) -> Path:
    """Create an empty file at ``path``, with its folders, and return the path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")
    return path


class TestFindProgram:
    """Tests of find_program."""

    def test_the_environment_variable_wins(self, tmp_path: Path) -> None:
        """When the environment variable names a file, find_program should return it.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange
        given = _touch(tmp_path / "elsewhere" / "lorem.exe")
        on_path = _touch(tmp_path / "on-path" / "lorem.exe")

        # Act
        found = find_program(
            _program(tmp_path), environ={ENV_VAR: str(given)}, search_path=str(on_path.parent)
        )

        # Assert
        assert found == given

    def test_an_environment_variable_naming_no_file_is_an_error(self, tmp_path: Path) -> None:
        """When the environment variable names no file, find_program should raise.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange: the program is on the search path too, but a wrong setting is not ignored.
        on_path = _touch(tmp_path / "on-path" / "lorem.exe")
        missing = tmp_path / "missing.exe"

        # Act
        with pytest.raises(ProgramMissingError) as caught:
            find_program(
                _program(tmp_path), environ={ENV_VAR: str(missing)}, search_path=str(on_path.parent)
            )

        # Assert
        assert caught.value.program == "Lorem"
        assert ENV_VAR in str(caught.value)
        assert str(missing) in str(caught.value)

    @pytest.mark.parametrize("value", ["", "   "])
    def test_an_empty_environment_variable_is_ignored(self, tmp_path: Path, value: str) -> None:
        """When the environment variable is empty, find_program should search the path.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange
        on_path = _touch(tmp_path / "on-path" / "lorem.exe")

        # Act
        found = find_program(
            _program(tmp_path), environ={ENV_VAR: value}, search_path=str(on_path.parent)
        )

        # Assert
        assert found.samefile(on_path)

    def test_the_path_comes_before_the_install_folders(self, tmp_path: Path) -> None:
        """When the program is on the path and installed, find_program should take the path.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange
        on_path = _touch(tmp_path / "on-path" / "lorem.exe")
        _touch(tmp_path / "gs" / "gs10.07.1" / "bin" / "lorem.exe")

        # Act
        found = find_program(_program(tmp_path), environ={}, search_path=str(on_path.parent))

        # Assert
        assert found.samefile(on_path)

    def test_the_highest_installed_version_wins(self, tmp_path: Path) -> None:
        """When two versions are installed, find_program should take the higher number.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange: as text, "gs9.56.1" sorts after "gs10.07.1"; as numbers it is older.
        _touch(tmp_path / "gs" / "gs9.56.1" / "bin" / "lorem.exe")
        newest = _touch(tmp_path / "gs" / "gs10.07.1" / "bin" / "lorem.exe")

        # Act
        found = find_program(_program(tmp_path), environ={}, search_path=str(tmp_path / "none"))

        # Assert
        assert found == newest

    def test_a_program_with_no_environment_variable_is_still_found(self, tmp_path: Path) -> None:
        """When a program has no environment variable, find_program should search the path.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange
        on_path = _touch(tmp_path / "on-path" / "lorem.exe")

        # Act
        found = find_program(
            _program(tmp_path, env_var=None), environ={}, search_path=str(on_path.parent)
        )

        # Assert
        assert found.samefile(on_path)

    def test_a_missing_program_names_every_place_looked(self, tmp_path: Path) -> None:
        """When the program is nowhere, find_program should list each place and the fix.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange
        program = _program(tmp_path)

        # Act
        with pytest.raises(ProgramMissingError) as caught:
            find_program(program, environ={}, search_path=str(tmp_path / "none"))

        # Assert
        message = str(caught.value)
        assert message.startswith("Lorem was not found.")
        assert "PATH, for lorem.exe" in message
        assert str(tmp_path / "gs" / "gs*/bin/lorem.exe") in message
        assert message.endswith("Install Lorem.")
        assert caught.value.looked_in == (
            "PATH, for lorem.exe",
            str(tmp_path / "gs" / "gs*/bin/lorem.exe"),
        )


class TestProgramMissingError:
    """Tests of ProgramMissingError's message."""

    def test_no_places_reads_nowhere(self) -> None:
        """When nothing was searched, ProgramMissingError should say it looked nowhere.

        Function under test: :class:`songsheets.render.errors.ProgramMissingError`
        """
        assert str(ProgramMissingError("Lorem", [], "Ipsum.")) == (
            "Lorem was not found. Looked in: nowhere. Ipsum."
        )


class TestRenderTimeoutError:
    """Tests of RenderTimeoutError's message."""

    def test_no_processes_left_says_everything_was_stopped(self) -> None:
        """When nothing was left running, RenderTimeoutError should say all was stopped.

        Function under test: :class:`songsheets.render.errors.RenderTimeoutError`
        """
        # Arrange & Act
        error = RenderTimeoutError("Lorem", 2.5)

        # Assert
        assert error.left_running == ()
        assert str(error) == (
            "Lorem did not finish within 2.5 seconds and was stopped, "
            "with every process it started."
        )

    def test_processes_left_running_are_named(self) -> None:
        """When processes were left running, RenderTimeoutError should name their ids.

        Function under test: :class:`songsheets.render.errors.RenderTimeoutError`
        """
        # Arrange & Act
        error = RenderTimeoutError("Lorem", 120, left_running=[30, 40])

        # Assert
        assert error.left_running == (30, 40)
        assert str(error).startswith("Lorem did not finish within 120 seconds and was stopped;")
        assert "were not stopped: 30, 40. Check them in Task Manager." in str(error)
```

- [x] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_render_programs.py -q --no-testmon`
Expected: FAIL at collection with `ModuleNotFoundError: No module named 'songsheets.render'`.

- [x] **Step 3: Write the errors and the program finder**

Create `src/songsheets/render/errors.py`:

```python
"""The errors `render` raises: a program is missing, ran too long, or failed."""

from __future__ import annotations

from collections.abc import Sequence

__all__ = ["ProgramMissingError", "RenderError", "RenderFailedError", "RenderTimeoutError"]


class RenderError(Exception):
    """Something went wrong running LibreOffice, Ghostscript or Word."""


class ProgramMissingError(RenderError):
    """A program `render` needs is not installed where it looked."""

    def __init__(self, program: str, looked_in: Sequence[str], hint: str) -> None:
        self.program = program
        self.looked_in = tuple(looked_in)
        self.hint = hint
        places = "; ".join(self.looked_in) if self.looked_in else "nowhere"
        super().__init__(f"{program} was not found. Looked in: {places}. {hint}")


class RenderTimeoutError(RenderError):
    """A program ran past its time limit and was stopped, with every process it started.

    ``left_running`` lists processes that may belong to the run but could not be told
    apart from others, so were not stopped (Word's fallback, Task 6); the message names
    them so the user can check them.
    """

    def __init__(self, program: str, seconds: float, *, left_running: Sequence[int] = ()) -> None:
        self.program = program
        self.seconds = seconds
        self.left_running = tuple(left_running)
        if self.left_running:
            ids = ", ".join(str(pid) for pid in self.left_running)
            ending = (
                "; it may have left one of these processes running, which could not be told "
                f"apart from others and were not stopped: {ids}. Check them in Task Manager."
            )
        else:
            ending = ", with every process it started."
        super().__init__(
            f"{program} did not finish within {seconds:g} seconds and was stopped{ending}"
        )


class RenderFailedError(RenderError):
    """A program could not start, exited with an error, or did not write what it should."""

    def __init__(self, program: str, exit_code: int | None, detail: str) -> None:
        self.program = program
        self.exit_code = exit_code
        self.detail = detail
        how = "no exit code" if exit_code is None else f"exit code {exit_code}"
        super().__init__(f"{program} failed ({how}): {detail}")
```

Create `src/songsheets/render/programs.py`:

```python
"""Find the external programs `render` runs, and say where it looked when one is missing."""

from __future__ import annotations

import os
import re
import shutil
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .errors import ProgramMissingError

__all__ = ["GHOSTSCRIPT", "LIBREOFFICE", "POWERSHELL", "Program", "find_program"]


@dataclass(frozen=True)
class Program:
    """An external program and the places it may be installed.

    When ``env_var`` is set in the environment it must hold the program's full path, and
    nothing else is tried. Otherwise each of ``path_names`` is looked up on ``PATH``, then
    each ``(folder, glob pattern)`` of ``install_folders`` is tried. When a pattern matches
    more than one file, the one under the highest-numbered version folder wins.
    """

    name: str
    env_var: str | None
    path_names: tuple[str, ...]
    install_folders: tuple[tuple[Path, str], ...]
    hint: str


LIBREOFFICE = Program(
    name="LibreOffice",
    env_var="SONGSHEETS_SOFFICE",
    # soffice.com is the console launcher: it waits for the conversion and passes on what
    # LibreOffice prints. soffice.exe is a GUI program that returns at once.
    path_names=("soffice.com",),
    install_folders=(
        (Path("C:/Program Files/LibreOffice/program"), "soffice.com"),
        (Path("C:/Program Files (x86)/LibreOffice/program"), "soffice.com"),
    ),
    hint=(
        "Install LibreOffice from libreoffice.org, or set SONGSHEETS_SOFFICE to the full "
        "path of soffice.com."
    ),
)

GHOSTSCRIPT = Program(
    name="Ghostscript",
    env_var="SONGSHEETS_GHOSTSCRIPT",
    path_names=("gswin64c.exe",),
    install_folders=((Path("C:/Program Files/gs"), "gs*/bin/gswin64c.exe"),),
    hint=(
        "Install Ghostscript from ghostscript.com, or set SONGSHEETS_GHOSTSCRIPT to the full "
        "path of gswin64c.exe."
    ),
)

POWERSHELL = Program(
    name="Windows PowerShell",
    env_var=None,
    path_names=("powershell.exe",),
    install_folders=((Path("C:/Windows/System32/WindowsPowerShell/v1.0"), "powershell.exe"),),
    hint="Windows PowerShell ships with Windows; Word is driven through it.",
)


def _version_key(path: Path, root: Path) -> tuple[int, ...]:
    """Return the numbers in the name of the folder directly under ``root`` that holds ``path``."""
    first = path.relative_to(root).parts[0]
    return tuple(int(number) for number in re.findall(r"\d+", first))


def find_program(
    program: Program,
    *,
    environ: Mapping[str, str] | None = None,
    search_path: str | None = None,
) -> Path:
    """Return the path of ``program``, or raise `ProgramMissingError` naming every place looked.

    ``environ`` defaults to the process environment and ``search_path`` to ``PATH``; tests
    pass their own.
    """
    env: Mapping[str, str] = os.environ if environ is None else environ
    if program.env_var is not None:
        value = env.get(program.env_var, "").strip()
        if value:
            given = Path(value)
            if given.is_file():
                return given
            raise ProgramMissingError(
                program.name, [f"{program.env_var}={value}, which is not a file"], program.hint
            )
    looked: list[str] = []
    for name in program.path_names:
        looked.append(f"PATH, for {name}")
        found = shutil.which(name, path=search_path)
        if found is not None:
            return Path(found)
    for root, pattern in program.install_folders:
        looked.append(str(root / pattern))
        matches = [path for path in root.glob(pattern) if path.is_file()]
        if matches:
            return max(matches, key=lambda path: _version_key(path, root))
    raise ProgramMissingError(program.name, looked, program.hint)
```

Create `src/songsheets/render/__init__.py`:

```python
"""Run LibreOffice, Ghostscript and (when asked) Word on a ``.docx``.

The results are a PDF, a page count, page images and the position of every character
(spec section 4.2). Every program runs in its own process, inside a Windows job object
that ends it and everything it started when its time limit passes or this process ends,
and works in a temporary folder that is removed afterward. Nothing is written next to the
input file, and no existing file is replaced. LibreOffice is the reference renderer
(decision D4); Word is an optional second opinion.
"""

from __future__ import annotations

from .errors import ProgramMissingError, RenderError, RenderFailedError, RenderTimeoutError
from .programs import GHOSTSCRIPT, LIBREOFFICE, POWERSHELL, Program, find_program

__all__ = [
    "GHOSTSCRIPT",
    "LIBREOFFICE",
    "POWERSHELL",
    "Program",
    "ProgramMissingError",
    "RenderError",
    "RenderFailedError",
    "RenderTimeoutError",
    "find_program",
]
```

- [x] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_render_programs.py -q --no-testmon`
Expected: PASS (11 tests).

- [x] **Step 5: Place `render` in the import rules (shared files; may conflict with sibling plans)**

Follow "The wave-1 import layers" (above "File Structure"); on `main` the edits are these.
In `pyproject.toml`, add `| songsheets.render` at the end of the `chordpro` entry of the
`layers` contract (after `songsheets.files`, if the `files` plan already added it). On
`main` it changes from

```toml
    "songsheets.chordpro | songsheets.placement | songsheets.docx_io",
```

to

```toml
    "songsheets.chordpro | songsheets.placement | songsheets.docx_io | songsheets.render",
```

`render` imports no `songsheets` module. Putting it in that entry makes it independent
of `chordpro`, `placement` and `docx_io` and above the rest, so no pure module can import
it; the modules sibling plans add in higher entries may.

In `tests/fitness/test_pure_imports.py`, in
`test_the_real_rules_are_the_six_modules_and_the_placement_pair`, change the docstring
summary and the expected set:

```python
        """When the real pyproject.toml is read, LAYERS should hold every module.
```

```python
        assert names == {
            "profile",
            "metrics",
            "chords",
            "chordpro",
            "placement",
            "docx_io",
            "render",
        }
```

If a sibling plan has already added its own module to that set or that line, keep both,
with `"render"` after `"files"` and before any other sibling's name (the canonical order).

In `TestAllowedInternal.test_each_module_may_import_the_lower_layers`, add this row after
the `docx_io` row (after the `files` row, if there is one):

```python
            ("render", {"profile", "metrics", "chords"}),
```

and add `"render"`, after `"docx_io"` and `"files"`, to the row of each of `check`,
`importers`, `notes`, `service`, `compose`, `commands` and `cli` that is on the branch
(write a changed row on one line). Then run
`uv run ruff format tests/fitness/test_pure_imports.py`.

- [x] **Step 6: Run the fitness tests, the import rules and the checks**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness/test_pure_imports.py tests/unit/test_render_programs.py -q --no-testmon
uv run lint-imports
uv run ruff format --check .
uv run ruff check .
uv run mypy
```

Expected: all pass. `test_module_imports_only_the_standard_library_and_lower_layers[render]`
now runs on the three new files.

- [x] **Step 7: Commit**

```bash
git add src/songsheets/render/__init__.py src/songsheets/render/errors.py src/songsheets/render/programs.py tests/unit/test_render_programs.py pyproject.toml tests/fitness/test_pure_imports.py
```

```bash
git commit -m "feat(render): add the render package, its errors and the program finder"
```

> **As built (`c4cfef6`):** diverged — deep review (`1abda9a`): `find_program` no longer uses `shutil.which`, which on Windows searches the current folder first; it walks the absolute folders of `PATH` itself (relative and empty entries are ignored, one pair of quotes is stripped from an entry), `Program` has a new `install_first` field, and `POWERSHELL` sets it and looks in `%SystemRoot%\System32\WindowsPowerShell\v1.0` first; a quoted path in `SONGSHEETS_SOFFICE` or `SONGSHEETS_GHOSTSCRIPT` is accepted; reason: deep review part A Important 2 and Minor 11. Re-review (`1388817`): `find_program` refuses a `SONGSHEETS_SOFFICE` or `SONGSHEETS_GHOSTSCRIPT` value that is not an absolute path after one pair of quotes is stripped (`ProgramMissingError`, "which is not an absolute path"), since a relative one would be looked up from the current folder; `RenderTimeoutError` takes `left_reason` (a process may be left whose id is not known) and `WordLeftRunningWarning` takes `kept` (save the document and close Word, no Task Manager advice), both used by Task 6; new unit tests in `tests/unit/test_render_programs.py`; reason: re-review of the deep review fixes, 2026-12-09.

---

### Task 2: Running one program with a time limit, leaving nothing behind

`process.run_limited` is the only place a program is started. It puts the new process in
a job object made with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`; processes it starts join the
job by themselves (`soffice.com` starts `soffice.exe`, which starts `soffice.bin`). On a
time limit it ends the whole job; when the program finishes, closing the job ends anything
it left running. If the process cannot be put in the job, it is stopped and the call fails
(fail closed). The code follows the job-object helper the user's other tools use
(`proc_tree.TreeKiller`), cut down to what `render` needs and typed for mypy strict.
One gap is known and accepted, as there: a process the program starts in the instant
between `Popen` returning and joining the job is not in it.

`work_folder` makes each temporary folder and removes it afterward, retrying for a few
seconds because Windows keeps a file locked for a moment after its process is killed.
`run_limited(..., temp_dir=...)` points the program's `TMP` and `TEMP` into such a folder,
so what a stopped program leaves in its temporary folder is removed too. `Job` is public
so the test helper `contained` can hold a kill-on-close job of its own for the stand-ins a
test starts itself.
`pid_alive` and `terminate_process` are used by Task 6 to stop Word, which COM starts
outside any job. `terminate_process` checks the program file's name first, so a reused
process id never stops a stranger.

Log events are key/value (methodology: structured logging at boundaries) on the
`songsheets.render` logger: `program-finished` (program, exit_code, seconds) and
`program-timed-out` (program, timeout_s), as `extra` fields.

**Files:**

- Create: `src/songsheets/render/process.py`
- Create: `tests/integration/__init__.py`, `tests/integration/render_helpers.py`,
  `tests/integration/stand_ins/__init__.py`, `tests/integration/stand_ins/sleeper.py`
- Test: `tests/integration/test_render_process.py`

**Interfaces:**

- Consumes: `RenderFailedError`, `RenderTimeoutError` (Task 1).
- Produces, in `songsheets.render.process`:
  - `@dataclass(frozen=True) class Finished`: `stdout: str`, `stderr: str`, `seconds: float`
  - `class Job`: a job object made with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`; `add(pid: int) -> None` (raises `OSError`), `terminate() -> None`, `close() -> None`
  - `def run_limited(program: str, args: Sequence[str], *, timeout_s: float, cwd: Path | None = None, temp_dir: Path | None = None) -> Finished` (`temp_dir`, when given, becomes the program's `TMP` and `TEMP`)
  - `def output_tail(stdout: str, stderr: str) -> str` (last 20 non-blank lines joined with `" | "`, or `"no output"`)
  - `@contextlib.contextmanager def work_folder() -> Iterator[Path]` (prefix `songsheets-render-`, under `tempfile.gettempdir()`)
  - `def copy_to_new_file(source: Path, dest: Path) -> None` (`FileExistsError` when `dest` exists; no partial `dest` on failure)
  - `def pid_alive(pid: int) -> bool`
  - `def terminate_process(pid: int, image_name: str, *, grace_s: float = 0.0) -> bool`
- Produces, in `tests/integration/render_helpers.py`: `STAND_INS`, `SLEEPER`, `FAKE_WORD`
  (the path Task 6 fills), `FIXTURES`, `KEYED_SAMPLE`, `wait_for_pid(pid_file, timeout_s=30.0) -> int`,
  `wait_for_gone(pid, timeout_s=10.0) -> bool`, `stop_if_running(pid_file) -> None`,
  `@contextlib.contextmanager def contained(args: Sequence[str]) -> Iterator[subprocess.Popen[bytes]]`
  (starts `args` in a kill-on-close `Job` the test holds; ends it and everything it started
  when the block ends, and when the test process dies).

- [x] **Step 1: Write the stand-in program and the test helpers**

Create `tests/integration/__init__.py`:

```python
"""Tests that run real programs: LibreOffice, Ghostscript and stand-ins."""
```

Create `tests/integration/stand_ins/__init__.py`:

```python
"""Stand-in programs the render tests run in place of the real ones."""
```

Create `tests/integration/stand_ins/sleeper.py`:

```python
"""A stand-in program for the render tests.

It writes its own process id to ``--pid-file`` (the real interpreter's id, not that of the
virtual environment's launcher), may start a child copy of itself that sleeps ten minutes
and wait for that child's id to reach ``--child-pid-file``, prints ``--stdout`` and
``--stderr``, sleeps ``--seconds`` and exits with ``--exit-code``.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path


def _write_pid(path: Path) -> None:
    """Write this process's id to ``path`` in one step, so a reader never sees half of it."""
    partial = path.with_name(path.name + ".partial")
    partial.write_text(str(os.getpid()), encoding="ascii")
    partial.replace(path)


def main() -> int:
    """Run the stand-in and return its exit code."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=float, default=0.0)
    parser.add_argument("--exit-code", type=int, default=0)
    parser.add_argument("--stdout", default="")
    parser.add_argument("--stderr", default="")
    parser.add_argument("--pid-file", type=Path)
    parser.add_argument("--child-pid-file", type=Path)
    args = parser.parse_args()
    if args.pid_file is not None:
        _write_pid(args.pid_file)
    if args.child_pid_file is not None:
        subprocess.Popen(
            [sys.executable, __file__, "--seconds", "600", "--pid-file", str(args.child_pid_file)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + 30
        while not args.child_pid_file.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
    sys.stdout.write(args.stdout)
    sys.stderr.write(args.stderr)
    sys.stdout.flush()
    sys.stderr.flush()
    time.sleep(args.seconds)
    return int(args.exit_code)


if __name__ == "__main__":
    sys.exit(main())
```

Create `tests/integration/render_helpers.py`:

```python
"""Helpers for the render tests: stand-in programs, process ids, fixture paths."""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import time
from collections.abc import Iterator, Sequence
from pathlib import Path

from songsheets.render.process import Job, pid_alive

__all__ = [
    "FAKE_WORD",
    "FIXTURES",
    "KEYED_SAMPLE",
    "SLEEPER",
    "STAND_INS",
    "contained",
    "stop_if_running",
    "wait_for_gone",
    "wait_for_pid",
]

STAND_INS = Path(__file__).resolve().parent / "stand_ins"
SLEEPER = STAND_INS / "sleeper.py"
FAKE_WORD = STAND_INS / "fake_word.py"
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
KEYED_SAMPLE = FIXTURES / "lorem-sample-keyed.docx"


def wait_for_pid(pid_file: Path, timeout_s: float = 30.0) -> int:
    """Return the process id a stand-in wrote to ``pid_file``, waiting for it to appear."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        with contextlib.suppress(FileNotFoundError, ValueError):
            return int(pid_file.read_text(encoding="ascii"))
        time.sleep(0.05)
    raise AssertionError(f"no process id in {pid_file} after {timeout_s} seconds")


def wait_for_gone(pid: int, timeout_s: float = 10.0) -> bool:
    """Return True once process ``pid`` has ended; False if it still runs after ``timeout_s``."""
    deadline = time.monotonic() + timeout_s
    while pid_alive(pid):
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)
    return True


def stop_if_running(pid_file: Path) -> None:
    """Clean up: end the stand-in whose id is in ``pid_file``, if there is one and it runs.

    On Windows ``os.kill`` with SIGTERM calls TerminateProcess.
    """
    with contextlib.suppress(FileNotFoundError, ValueError):
        pid = int(pid_file.read_text(encoding="ascii"))
        if pid_alive(pid):
            with contextlib.suppress(OSError):
                os.kill(pid, signal.SIGTERM)


@contextlib.contextmanager
def contained(args: Sequence[str]) -> Iterator[subprocess.Popen[bytes]]:
    """Start ``args`` inside a kill-on-close job this test holds, and yield the process.

    When the block ends, closing the job ends the process and everything it started. If the
    test process dies first (a crash, a stopped run), Windows closes the job's handle and
    ends them too, so a ten-minute stand-in never outlives the test run.
    """
    job = Job()
    process = subprocess.Popen(list(args))
    try:
        job.add(process.pid)
        yield process
    finally:
        job.close()
        if process.poll() is None:
            process.kill()
        process.wait(timeout=30)
```

- [x] **Step 2: Write the failing tests**

Create `tests/integration/test_render_process.py`:

```python
"""Tests for songsheets.render.process: one program, a time limit, nothing left behind."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from songsheets.render.errors import RenderFailedError, RenderTimeoutError
from songsheets.render.process import (
    copy_to_new_file,
    pid_alive,
    run_limited,
    terminate_process,
    work_folder,
)
from tests.integration.render_helpers import (
    SLEEPER,
    contained,
    stop_if_running,
    wait_for_gone,
    wait_for_pid,
)

pytestmark = pytest.mark.xdist_group(name="render")


def _sleeper(*options: str) -> list[str]:
    """Return the command line that runs the sleeper stand-in with ``options``."""
    return [sys.executable, str(SLEEPER), *options]


class TestRunLimited:
    """Tests of run_limited."""

    def test_a_program_that_finishes_returns_its_output(self) -> None:
        """When the program exits with 0, run_limited should return what it printed.

        Function under test: :func:`songsheets.render.process.run_limited`
        """
        # Arrange
        args = _sleeper("--stdout", "lorem", "--stderr", "ipsum")

        # Act
        finished = run_limited("Stand-in", args, timeout_s=60)

        # Assert
        assert finished.stdout == "lorem"
        assert finished.stderr == "ipsum"
        assert finished.seconds >= 0

    def test_a_nonzero_exit_is_a_failure_that_shows_the_output(self) -> None:
        """When the program exits with 7, run_limited should raise with the code and output.

        Function under test: :func:`songsheets.render.process.run_limited`
        """
        # Arrange
        args = _sleeper("--exit-code", "7", "--stderr", "dolor sit")

        # Act
        with pytest.raises(RenderFailedError) as caught:
            run_limited("Stand-in", args, timeout_s=60)

        # Assert
        assert caught.value.exit_code == 7
        assert str(caught.value) == "Stand-in failed (exit code 7): dolor sit"

    def test_a_program_that_runs_too_long_is_stopped(self, tmp_path: Path) -> None:
        """When the program outlasts its limit, run_limited should stop it and raise.

        Function under test: :func:`songsheets.render.process.run_limited`
        """
        # Arrange
        pid_file = tmp_path / "sleeper.pid"
        args = _sleeper("--seconds", "600", "--pid-file", str(pid_file))
        started = time.monotonic()
        try:
            # Act
            with pytest.raises(RenderTimeoutError) as caught:
                run_limited("Stand-in", args, timeout_s=2)
            elapsed = time.monotonic() - started

            # Assert
            assert str(caught.value).startswith("Stand-in did not finish within 2 seconds")
            assert caught.value.seconds == 2
            assert elapsed < 30
            assert wait_for_gone(wait_for_pid(pid_file))
        finally:
            stop_if_running(pid_file)

    def test_a_timeout_also_stops_what_the_program_started(self, tmp_path: Path) -> None:
        """When the program times out, run_limited should stop its child processes too.

        Function under test: :func:`songsheets.render.process.run_limited`
        """
        # Arrange
        child_pid_file = tmp_path / "child.pid"
        args = _sleeper("--seconds", "600", "--child-pid-file", str(child_pid_file))
        try:
            # Act
            with pytest.raises(RenderTimeoutError):
                run_limited("Stand-in", args, timeout_s=5)

            # Assert
            assert wait_for_gone(wait_for_pid(child_pid_file))
        finally:
            stop_if_running(child_pid_file)

    def test_a_child_left_running_after_a_normal_finish_is_stopped(self, tmp_path: Path) -> None:
        """When the program exits but its child runs on, run_limited should stop the child.

        Function under test: :func:`songsheets.render.process.run_limited`
        """
        # Arrange
        child_pid_file = tmp_path / "child.pid"
        args = _sleeper("--child-pid-file", str(child_pid_file))
        try:
            # Act
            run_limited("Stand-in", args, timeout_s=60)

            # Assert
            assert wait_for_gone(wait_for_pid(child_pid_file))
        finally:
            stop_if_running(child_pid_file)

    def test_a_program_that_cannot_start_is_a_failure(self, tmp_path: Path) -> None:
        """When the program file does not exist, run_limited should raise RenderFailedError.

        Function under test: :func:`songsheets.render.process.run_limited`
        """
        # Arrange
        args = [str(tmp_path / "missing.exe")]

        # Act
        with pytest.raises(RenderFailedError, match="could not be started") as caught:
            run_limited("Stand-in", args, timeout_s=60)

        # Assert
        assert caught.value.exit_code is None

    @pytest.mark.parametrize("timeout_s", [0, -1])
    def test_a_limit_of_zero_or_less_is_refused(self, timeout_s: float) -> None:
        """When the time limit is not positive, run_limited should raise ValueError.

        Function under test: :func:`songsheets.render.process.run_limited`
        """
        with pytest.raises(ValueError, match="timeout_s"):
            run_limited("Stand-in", _sleeper(), timeout_s=timeout_s)

    def test_temp_dir_becomes_the_programs_temporary_folder(self, tmp_path: Path) -> None:
        """When temp_dir is given, run_limited should set the program's TMP and TEMP to it.

        Function under test: :func:`songsheets.render.process.run_limited`
        """
        # Arrange
        script = "import os; print(os.environ['TMP'], os.environ['TEMP'], sep='|')"

        # Act
        finished = run_limited(
            "Stand-in", [sys.executable, "-c", script], timeout_s=60, temp_dir=tmp_path
        )

        # Assert
        assert finished.stdout.strip() == f"{tmp_path}|{tmp_path}"

    def test_a_timeout_is_logged_with_its_program(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """When the program times out, run_limited should log program-timed-out.

        Function under test: :func:`songsheets.render.process.run_limited`
        """
        # Arrange
        pid_file = tmp_path / "sleeper.pid"
        args = _sleeper("--seconds", "600", "--pid-file", str(pid_file))
        try:
            # Act
            with (
                caplog.at_level(logging.WARNING, logger="songsheets.render"),
                pytest.raises(RenderTimeoutError),
            ):
                run_limited("Stand-in", args, timeout_s=2)

            # Assert
            events = [r for r in caplog.records if r.getMessage() == "program-timed-out"]
            assert len(events) == 1
            assert getattr(events[0], "program", None) == "Stand-in"
            assert getattr(events[0], "timeout_s", None) == 2
        finally:
            stop_if_running(pid_file)


class TestWorkFolder:
    """Tests of work_folder."""

    def test_the_folder_is_made_in_the_temporary_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When entered, work_folder should make a new empty songsheets-render- folder.

        Function under test: :func:`songsheets.render.process.work_folder`
        """
        # Arrange
        monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))

        # Act
        with work_folder() as folder:
            # Assert
            assert folder.parent == tmp_path
            assert folder.name.startswith("songsheets-render-")
            assert list(folder.iterdir()) == []

    def test_the_folder_and_its_files_are_removed(self) -> None:
        """When the block ends, work_folder should remove the folder and its files.

        Function under test: :func:`songsheets.render.process.work_folder`
        """
        # Arrange & Act
        with work_folder() as folder:
            (folder / "sub").mkdir()
            (folder / "sub" / "lorem.txt").write_text("lorem", encoding="ascii")

        # Assert
        assert not folder.exists()

    def test_the_folder_is_removed_when_the_block_raises(self) -> None:
        """When the block raises, work_folder should still remove the folder.

        Function under test: :func:`songsheets.render.process.work_folder`
        """
        # Arrange & Act
        with pytest.raises(RuntimeError, match="lorem"), work_folder() as folder:
            (folder / "lorem.txt").write_text("lorem", encoding="ascii")
            raise RuntimeError("lorem")

        # Assert
        assert not folder.exists()


class TestCopyToNewFile:
    """Tests of copy_to_new_file."""

    def test_the_bytes_are_copied(self, tmp_path: Path) -> None:
        """When the target does not exist, copy_to_new_file should copy the bytes.

        Function under test: :func:`songsheets.render.process.copy_to_new_file`
        """
        # Arrange
        source = tmp_path / "a.bin"
        source.write_bytes(b"lorem ipsum")
        dest = tmp_path / "b.bin"

        # Act
        copy_to_new_file(source, dest)

        # Assert
        assert dest.read_bytes() == b"lorem ipsum"

    def test_an_existing_target_is_refused_and_kept(self, tmp_path: Path) -> None:
        """When the target exists, copy_to_new_file should raise and leave it unchanged.

        Function under test: :func:`songsheets.render.process.copy_to_new_file`
        """
        # Arrange
        source = tmp_path / "a.bin"
        source.write_bytes(b"lorem")
        dest = tmp_path / "b.bin"
        dest.write_bytes(b"ipsum")

        # Act
        with pytest.raises(FileExistsError):
            copy_to_new_file(source, dest)

        # Assert
        assert dest.read_bytes() == b"ipsum"


class TestPidAlive:
    """Tests of pid_alive."""

    def test_this_process_is_alive(self) -> None:
        """When asked about this process, pid_alive should say it is alive.

        Function under test: :func:`songsheets.render.process.pid_alive`
        """
        assert pid_alive(os.getpid())

    def test_a_finished_process_is_not_alive(self) -> None:
        """When a process has exited, pid_alive should say it is not alive.

        Function under test: :func:`songsheets.render.process.pid_alive`
        """
        # Arrange: the Popen object keeps its handle open, so the id cannot be reused yet.
        process = subprocess.Popen([sys.executable, "-c", "pass"])
        process.wait(timeout=60)

        # Act
        alive = pid_alive(process.pid)

        # Assert
        assert not alive


class TestTerminateProcess:
    """Tests of terminate_process."""

    def test_a_running_process_with_the_right_name_is_stopped(self, tmp_path: Path) -> None:
        """When the process runs python.exe, terminate_process should stop it.

        Function under test: :func:`songsheets.render.process.terminate_process`
        """
        # Arrange
        pid_file = tmp_path / "sleeper.pid"
        with contained(_sleeper("--seconds", "600", "--pid-file", str(pid_file))):
            pid = wait_for_pid(pid_file)

            # Act
            stopped = terminate_process(pid, "PYTHON.EXE")

            # Assert: the image name is compared without regard to case.
            assert stopped
            assert wait_for_gone(pid)

    def test_a_process_with_another_name_is_left_alone(self, tmp_path: Path) -> None:
        """When the image name differs, terminate_process should not stop the process.

        Function under test: :func:`songsheets.render.process.terminate_process`
        """
        # Arrange
        pid_file = tmp_path / "sleeper.pid"
        with contained(_sleeper("--seconds", "600", "--pid-file", str(pid_file))):
            pid = wait_for_pid(pid_file)

            # Act
            stopped = terminate_process(pid, "WINWORD.EXE")

            # Assert
            assert not stopped
            assert pid_alive(pid)

    def test_a_process_that_ends_within_the_grace_is_not_stopped(self, tmp_path: Path) -> None:
        """When the process ends within the grace, terminate_process should return False.

        Function under test: :func:`songsheets.render.process.terminate_process`
        """
        # Arrange
        pid_file = tmp_path / "sleeper.pid"
        with contained(_sleeper("--seconds", "1", "--pid-file", str(pid_file))):
            pid = wait_for_pid(pid_file)

            # Act
            stopped = terminate_process(pid, "python.exe", grace_s=30)

            # Assert
            assert not stopped
            assert not pid_alive(pid)

    def test_a_finished_process_is_not_stopped(self) -> None:
        """When the process has already exited, terminate_process should return False.

        Function under test: :func:`songsheets.render.process.terminate_process`
        """
        # Arrange
        process = subprocess.Popen([sys.executable, "-c", "pass"])
        process.wait(timeout=60)

        # Act
        stopped = terminate_process(process.pid, "python.exe")

        # Assert
        assert not stopped
```

- [x] **Step 3: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/integration/test_render_process.py -q --no-testmon`
Expected: FAIL at collection with `ModuleNotFoundError: No module named 'songsheets.render.process'`.

- [x] **Step 4: Write `process.py`**

Create `src/songsheets/render/process.py`:

```python
"""Run one external program with a time limit, inside a job object, and leave nothing behind.

A Windows job object made with JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE ends every process in it
when its last handle closes. `run_limited` puts the program in a new job right after
starting it; processes the program starts join the same job by themselves. The job's
handle is closed when `run_limited` returns or raises, and Windows closes it if this
Python process dies, so neither a timed-out program nor a helper it left running
survives. Known gap: a process the program starts in the instant between `Popen`
returning and the program joining the job is not in it.
"""

from __future__ import annotations

import contextlib
import ctypes
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator, Sequence
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

from .errors import RenderFailedError, RenderTimeoutError

if sys.platform != "win32":
    raise ImportError("songsheets.render runs on Windows only (spec section 10)")

__all__ = [
    "Finished",
    "Job",
    "copy_to_new_file",
    "output_tail",
    "pid_alive",
    "run_limited",
    "terminate_process",
    "work_folder",
]

_log = logging.getLogger("songsheets.render")

_JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
_PROCESS_TERMINATE = 0x0001
_PROCESS_SET_QUOTA = 0x0100
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_SYNCHRONIZE = 0x0010_0000
_WAIT_OBJECT_0 = 0
_WAIT_TIMEOUT = 0x102
_ERROR_ACCESS_DENIED = 5
_KILL_WAIT_S = 10.0
_OUTPUT_TAIL_LINES = 20
_WORK_PREFIX = "songsheets-render-"
_REMOVE_RETRY_S = 5.0


class _IoCounters(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_ulonglong),
        ("WriteOperationCount", ctypes.c_ulonglong),
        ("OtherOperationCount", ctypes.c_ulonglong),
        ("ReadTransferCount", ctypes.c_ulonglong),
        ("WriteTransferCount", ctypes.c_ulonglong),
        ("OtherTransferCount", ctypes.c_ulonglong),
    ]


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BasicLimits),
        ("IoInfo", _IoCounters),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateJobObjectW.restype = wintypes.HANDLE
_kernel32.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
_kernel32.SetInformationJobObject.restype = wintypes.BOOL
_kernel32.SetInformationJobObject.argtypes = (
    wintypes.HANDLE,
    ctypes.c_int,
    wintypes.LPVOID,
    wintypes.DWORD,
)
_kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
_kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
_kernel32.TerminateJobObject.restype = wintypes.BOOL
_kernel32.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
_kernel32.TerminateProcess.restype = wintypes.BOOL
_kernel32.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
_kernel32.WaitForSingleObject.restype = wintypes.DWORD
_kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
_kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
_kernel32.QueryFullProcessImageNameW.argtypes = (
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
)
_kernel32.CloseHandle.restype = wintypes.BOOL
_kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)


class Job:
    """A job object whose processes all end when it is closed."""

    def __init__(self) -> None:
        handle = _kernel32.CreateJobObjectW(None, None)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        info = _ExtendedLimits()
        info.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not _kernel32.SetInformationJobObject(
            handle,
            _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
            ctypes.byref(info),
            ctypes.sizeof(info),
        ):
            error = ctypes.get_last_error()
            _kernel32.CloseHandle(handle)
            raise ctypes.WinError(error)
        self._handle: int | None = handle

    def add(self, pid: int) -> None:
        """Put process ``pid`` in the job; raise OSError if Windows refuses."""
        process = _kernel32.OpenProcess(_PROCESS_SET_QUOTA | _PROCESS_TERMINATE, False, pid)
        if not process:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if not _kernel32.AssignProcessToJobObject(self._handle, process):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            _kernel32.CloseHandle(process)

    def terminate(self) -> None:
        """End every process in the job now."""
        if self._handle is not None:
            _kernel32.TerminateJobObject(self._handle, 1)

    def close(self) -> None:
        """Close the job, which ends whatever is still in it."""
        if self._handle is not None:
            _kernel32.CloseHandle(self._handle)
            self._handle = None


@dataclass(frozen=True)
class Finished:
    """What a program that finished in time with exit code 0 printed, and how long it took."""

    stdout: str
    stderr: str
    seconds: float


def output_tail(stdout: str, stderr: str) -> str:
    """Return the last 20 non-blank lines a program printed, joined with `` | ``."""
    lines = [line.strip() for line in f"{stdout}\n{stderr}".splitlines() if line.strip()]
    return " | ".join(lines[-_OUTPUT_TAIL_LINES:]) or "no output"


def run_limited(
    program: str,
    args: Sequence[str],
    *,
    timeout_s: float,
    cwd: Path | None = None,
    temp_dir: Path | None = None,
) -> Finished:
    """Run ``args`` (the program file first) and return what it printed.

    ``program`` is the name that errors and log events use ("LibreOffice"). The program
    gets no input and no console window. ``temp_dir``, when given, becomes its ``TMP`` and
    ``TEMP``, so the temporary files it makes (even when it is stopped) are removed with the
    caller's work folder. Raises `RenderTimeoutError` when it runs longer
    than ``timeout_s`` seconds (it and every process it started are stopped first), and
    `RenderFailedError` when it cannot be started or put in the job, or exits with anything
    but 0 (the error holds the exit code and the last lines it printed). When it ends, any
    process it left running is stopped too.
    """
    if timeout_s <= 0:
        raise ValueError(f"timeout_s must be more than 0, not {timeout_s}")
    env = None
    if temp_dir is not None:
        env = {**os.environ, "TMP": str(temp_dir), "TEMP": str(temp_dir)}
    job = Job()
    started = time.monotonic()
    try:
        try:
            process = subprocess.Popen(
                list(args),
                cwd=cwd,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except OSError as error:
            raise RenderFailedError(program, None, f"could not be started: {error}") from error
        try:
            job.add(process.pid)
        except OSError as error:
            process.kill()
            process.communicate()
            raise RenderFailedError(
                program, None, f"could not be put in a job object, so it was stopped: {error}"
            ) from error
        try:
            out, err = process.communicate(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            job.terminate()
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.communicate(timeout=_KILL_WAIT_S)
            _log.warning(
                "program-timed-out", extra={"program": program, "timeout_s": timeout_s}
            )
            raise RenderTimeoutError(program, timeout_s) from None
    finally:
        job.close()
    seconds = time.monotonic() - started
    stdout = out.decode("utf-8", errors="replace")
    stderr = err.decode("utf-8", errors="replace")
    _log.info(
        "program-finished",
        extra={"program": program, "exit_code": process.returncode, "seconds": round(seconds, 2)},
    )
    if process.returncode != 0:
        raise RenderFailedError(program, process.returncode, output_tail(stdout, stderr))
    return Finished(stdout, stderr, seconds)


def _remove_folder(folder: Path, *, quiet: bool) -> None:
    """Remove ``folder``, retrying for a few seconds while Windows still holds a file open.

    ``quiet`` logs a folder that cannot be removed instead of raising, so the error that is
    already on its way out is the one the caller sees.
    """
    deadline = time.monotonic() + _REMOVE_RETRY_S
    while True:
        try:
            shutil.rmtree(folder)
            return
        except FileNotFoundError:
            return
        except OSError:
            if time.monotonic() < deadline:
                time.sleep(0.2)
                continue
            if not quiet:
                raise
            _log.warning("work-folder-left", extra={"folder": str(folder)})
            return


@contextlib.contextmanager
def work_folder() -> Iterator[Path]:
    """Yield a new empty folder in the temporary folder, and remove it and its files after."""
    folder = Path(tempfile.mkdtemp(prefix=_WORK_PREFIX))
    try:
        yield folder
    except BaseException:
        _remove_folder(folder, quiet=True)
        raise
    _remove_folder(folder, quiet=False)


def copy_to_new_file(source: Path, dest: Path) -> None:
    """Copy ``source`` to ``dest``, which must not exist (`FileExistsError` if it does).

    A copy that fails partway removes what it wrote, so no half file is left.
    """
    with source.open("rb") as reader, dest.open("xb") as writer:
        try:
            shutil.copyfileobj(reader, writer)
        except BaseException:
            writer.close()
            dest.unlink(missing_ok=True)
            raise


def pid_alive(pid: int) -> bool:
    """Return True when a process with id ``pid`` is running."""
    handle = _kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION | _SYNCHRONIZE, False, pid)
    if not handle:
        # Access denied means the process exists but belongs to someone else.
        return bool(ctypes.get_last_error() == _ERROR_ACCESS_DENIED)
    try:
        return bool(_kernel32.WaitForSingleObject(handle, 0) == _WAIT_TIMEOUT)
    finally:
        _kernel32.CloseHandle(handle)


def _image_name(handle: int) -> str:
    """Return the file name of the program a process handle runs, or "" if Windows won't say."""
    size = wintypes.DWORD(32_768)
    buffer = ctypes.create_unicode_buffer(size.value)
    if not _kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
        return ""
    return Path(buffer.value).name


def terminate_process(pid: int, image_name: str, *, grace_s: float = 0.0) -> bool:
    """Stop process ``pid`` if it still runs and its program file is named ``image_name``.

    Waits up to ``grace_s`` seconds for it to end by itself first. The name is compared
    without regard to case, so a process id that Windows has given to another program is
    never stopped. Returns True only when this call stopped the process.
    """
    access = _PROCESS_TERMINATE | _PROCESS_QUERY_LIMITED_INFORMATION | _SYNCHRONIZE
    handle = _kernel32.OpenProcess(access, False, pid)
    if not handle:
        return False
    try:
        if _image_name(handle).lower() != image_name.lower():
            return False
        if _kernel32.WaitForSingleObject(handle, int(grace_s * 1000)) == _WAIT_OBJECT_0:
            return False
        if not _kernel32.TerminateProcess(handle, 1):
            return False
        _kernel32.WaitForSingleObject(handle, int(_KILL_WAIT_S * 1000))
        return True
    finally:
        _kernel32.CloseHandle(handle)
```

- [x] **Step 5: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/integration/test_render_process.py -q --no-testmon`
Expected: PASS (21 tests). If `test_a_finished_process_is_not_alive` fails because the
venv's `python.exe` is a launcher whose child is still exiting, keep the assertion and add
`wait_for_gone(process.pid)` before it instead of weakening it.

- [x] **Step 6: Run the checks**

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run lint-imports
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness/test_pure_imports.py -q --no-testmon
```

Expected: all pass. If mypy reports an attribute of a ctypes function or structure as
untyped, add the narrowest `# type: ignore[<code>]` with a comment naming the typeshed gap;
do not loosen the mypy settings.

- [x] **Step 7: Commit**

```bash
git add src/songsheets/render/process.py tests/integration/__init__.py tests/integration/render_helpers.py tests/integration/stand_ins/__init__.py tests/integration/stand_ins/sleeper.py tests/integration/test_render_process.py
```

```bash
git commit -m "feat(render): run a program in a job object with a time limit"
```

> **As built (`db85cd8`):** diverged — `render_helpers.stop_if_running` stops the stand-in through `terminate_process(pid, "python.exe")` instead of `pid_alive` + `os.kill`; `run_limited` drains output with a bounded wait on the failed-job and timeout paths (`_drain`); `work_folder` clears read-only files; `terminate_process` clamps a negative grace and logs `process-terminate-failed`; `contained` closes its job when `Popen` fails; extra tests for these and for `output_tail`, `copy_to_new_file` and `cwd`; reason: task review (the plan text could stop a reused process id, against the rule never to stop a program the plan did not start), controller ruling. Deep review (`ff3a38b`, `2cf19b3`): `work_folder` takes `quiet_removal` (a folder that will not go is logged as `work-folder-left` instead of raised) and `run_limited`'s docstring says a child that keeps the output pipes open makes the call wait until the time limit; `stop_if_running` also ignores a `PermissionError`, and the xdist group hook in `tests/conftest.py` raises `pytest.UsageError` when the suffix still is missing; reason: deep review part A Minor 5, 6, 9 and 10. Deep review (`dd8bf13`): new `stop_process(pid, image_name, *, grace_s=0.0, created=None) -> StopResult` says what it did (stopped, not running, ended, another program, another process, start time unknown, refused); `terminate_process` takes the same optional `created` (a UTC FILETIME, as PowerShell's `StartTime.ToFileTimeUtc()` gives it) and returns `stop_process(...) is StopResult.STOPPED`, so callers that pass no `created` behave as before; when `created` is given, `GetProcessTimes` on the opened handle must match or nothing is stopped; an ended process is reported as ended before its name is read (Windows no longer gives the name of an ended process); reason: deep review part A Minor 3, the coordinator's decisions of 2026-12-09.

---

### Task 3: Character positions from Ghostscript's text output (`positions`)

`parse_txtwrite` turns the output of Ghostscript's `txtwrite` device (run with
`-dTextFormat=0 -r7200`, Task 5) into pages of characters. It is pure: no program runs.
Each character keeps everything `check` will need and nothing is decided for it: the
text, left and right edges and baseline in millipoints from the page's left and top edges,
the font name with its six-letter subset prefix removed (`BAAAAA+Arial-BoldMT` becomes
`Arial-BoldMT`), and the size Ghostscript drew it at (a 12 pt superscript reads 7.0).
Unlike `verify_pdf.py` it keeps every size, assumes no column edge and keeps pages apart
(spec section 4.2's list of that prototype's shortcomings). Any line it does not recognize
fails loudly with its line number.

**Files:**

- Create: `src/songsheets/render/positions.py`
- Modify: `src/songsheets/render/__init__.py` (export `Char`, `Page`)
- Test: `tests/unit/test_render_positions.py`

**Interfaces:**

- Consumes: `RenderFailedError` (Task 1).
- Produces, in `songsheets.render.positions`:
  - `@dataclass(frozen=True) class Char`: `text: str`, `left: int`, `right: int`, `baseline: int` (millipoints), `font: str`, `size: float` (points)
  - `@dataclass(frozen=True) class Page`: `number: int` (from 1), `chars: tuple[Char, ...]` (in Ghostscript's order)
  - `def parse_txtwrite(text: str) -> tuple[Page, ...]`
  - constant `UNIT_MILLIPOINTS = 10`

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_render_positions.py`:

```python
"""Unit tests for songsheets.render.positions."""

from __future__ import annotations

import pytest

from songsheets.render.errors import RenderFailedError
from songsheets.render.positions import Char, Page, parse_txtwrite

# Shaped like real output (LibreOffice 7.5.4 and Ghostscript 10.07.1, 2026-12-08): a bold
# "A", a superscript "7" drawn at 7 pt above the baseline, then a second page.
TWO_PAGES = "\n".join(
    [
        "<page>",
        '<span bbox="1450 3455 2316 3455" font="BAAAAA+Arial-BoldMT" size="12.0000">',
        '<char bbox="1450 3455 2316 3455" c="A"/>',
        "</span>",
        '<span bbox="2315 2980 2704 2980" font="BAAAAA+Arial-BoldMT" size="7.0000">',
        '<char bbox="2315 2980 2704 2980" c="7"/>',
        "</span>",
        "</page>",
        "<page>",
        '<span bbox="1450 4880 2117 4880" font="DAAAAA+ArialMT" size="12.0000">',
        '<char bbox="1450 4880 2117 4880" c="L"/>',
        "</span>",
        "</page>",
        "",
    ]
)


def _one_char(c: str, font: str = "BAAAAA+ArialMT") -> str:
    """Return txtwrite output of one page holding one character ``c`` (as written in the XML)."""
    return "\n".join(
        [
            "<page>",
            f'<span bbox="0 100 50 100" font="{font}" size="12.0000">',
            f'<char bbox="0 100 50 100" c="{c}"/>',
            "</span>",
            "</page>",
        ]
    )


class TestParseTxtwrite:
    """Tests of parse_txtwrite."""

    def test_pages_and_characters_are_read_in_millipoints(self) -> None:
        """When given two pages, parse_txtwrite should return their characters in millipoints.

        Function under test: :func:`songsheets.render.positions.parse_txtwrite`
        """
        # Arrange & Act
        pages = parse_txtwrite(TWO_PAGES)

        # Assert
        assert pages == (
            Page(
                1,
                (
                    Char("A", 14_500, 23_160, 34_550, "Arial-BoldMT", 12.0),
                    Char("7", 23_150, 27_040, 29_800, "Arial-BoldMT", 7.0),
                ),
            ),
            Page(2, (Char("L", 14_500, 21_170, 48_800, "ArialMT", 12.0),)),
        )

    @pytest.mark.parametrize(
        ("written", "expected"),
        [
            ("&amp;", "&"),
            ("&lt;", "<"),
            ("&gt;", ">"),
            ("&quot;", '"'),
            ("&apos;", "'"),
            ("&#x266d;", chr(0x266D)),
        ],
    )
    def test_entities_are_decoded(self, written: str, expected: str) -> None:
        """When a character is an XML entity, parse_txtwrite should decode it.

        Function under test: :func:`songsheets.render.positions.parse_txtwrite`
        """
        # Arrange & Act
        pages = parse_txtwrite(_one_char(written))

        # Assert
        assert pages[0].chars[0].text == expected

    def test_a_font_with_no_subset_prefix_is_kept_whole(self) -> None:
        """When the font name has no subset prefix, parse_txtwrite should keep it as is.

        Function under test: :func:`songsheets.render.positions.parse_txtwrite`
        """
        # Arrange & Act
        pages = parse_txtwrite(_one_char("a", font="SegoeUISymbol"))

        # Assert
        assert pages[0].chars[0].font == "SegoeUISymbol"

    def test_an_empty_page_is_kept(self) -> None:
        """When a page has no characters, parse_txtwrite should still return the page.

        Function under test: :func:`songsheets.render.positions.parse_txtwrite`
        """
        assert parse_txtwrite("<page>\n</page>\n") == (Page(1, ()),)

    def test_a_blank_page_between_pages_keeps_its_number(self) -> None:
        """When a blank page sits between two pages, parse_txtwrite should keep all three.

        Function under test: :func:`songsheets.render.positions.parse_txtwrite`
        """
        # Arrange: probed 2026-12-08, txtwrite writes an empty page pair for a blank page.
        text = _one_char("a") + "\n<page>\n</page>\n" + _one_char("b")

        # Act
        pages = parse_txtwrite(text)

        # Assert
        assert [page.number for page in pages] == [1, 2, 3]
        assert [[char.text for char in page.chars] for page in pages] == [["a"], [], ["b"]]

    def test_no_output_is_no_pages(self) -> None:
        """When the output is empty, parse_txtwrite should return no pages.

        Function under test: :func:`songsheets.render.positions.parse_txtwrite`
        """
        assert parse_txtwrite("") == ()

    @pytest.mark.parametrize(
        ("text", "line", "what"),
        [
            ('<page>\n<char bbox="0 1 2 1" c="a"/>\n</page>', 2, "outside a span"),
            ('<char bbox="0 1 2 1" c="a"/>', 1, "outside a page"),
            ("<page>\n<block>\n</page>", 2, "unexpected"),
            ("<page>\n<page>", 2, "starts inside"),
            ("</page>", 1, "never started"),
            ("<page>\n", 1, "never ended"),
        ],
        ids=[
            "char outside span",
            "char outside page",
            "unknown line",
            "page inside page",
            "end without start",
            "page never ended",
        ],
    )
    def test_output_it_does_not_understand_is_an_error(
        self, text: str, line: int, what: str
    ) -> None:
        """When a line is out of place or unknown, parse_txtwrite should name the line.

        Function under test: :func:`songsheets.render.positions.parse_txtwrite`
        """
        # Arrange & Act
        with pytest.raises(RenderFailedError) as caught:
            parse_txtwrite(text)

        # Assert
        assert caught.value.program == "Ghostscript"
        assert f"line {line}" in str(caught.value)
        assert what in str(caught.value)
```

- [x] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_render_positions.py -q --no-testmon`
Expected: FAIL at collection with `ModuleNotFoundError: No module named 'songsheets.render.positions'`.

- [x] **Step 3: Write `positions.py`**

Create `src/songsheets/render/positions.py`:

```python
"""Character positions from the output of Ghostscript's ``txtwrite`` device.

Ghostscript is run with ``-dTextFormat=0 -r7200`` (see `ghostscript.characters`). It then
writes only five kinds of line: ``<page>``, ``</page>``,
``<span bbox=".." font=".." size="..">``, ``</span>`` and
``<char bbox="x0 y x1 y" c=".."/>``. At 7200 dots per inch a unit is 1/100 pt, which is 10
millipoints. The two y values of a character are equal: the baseline, measured down from
the top of the page. Font names carry a six-letter subset prefix (``BAAAAA+``), which is
removed. Anything else fails loudly, naming the line.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

from .errors import RenderFailedError

__all__ = ["UNIT_MILLIPOINTS", "Char", "Page", "parse_txtwrite"]

UNIT_MILLIPOINTS = 10
"""Millipoints in one unit of txtwrite output at 7200 dots per inch."""

_SPAN = re.compile(r'<span bbox="[-\d ]+" font="([^"]*)" size="([\d.]+)">')
_CHAR = re.compile(r'<char bbox="(-?\d+) (-?\d+) (-?\d+) (-?\d+)" c="([^"]*)"/>')
_SUBSET_PREFIX = re.compile(r"^[A-Z]{6}\+")


@dataclass(frozen=True)
class Char:
    """One character as drawn on the page.

    ``left``, ``right`` and ``baseline`` are millipoints from the page's left and top
    edges. ``font`` is the PDF font name without its subset prefix (``Arial-BoldMT``).
    ``size`` is the size it was drawn at, in points: a 12 pt superscript reads 7.0.
    """

    text: str
    left: int
    right: int
    baseline: int
    font: str
    size: float


@dataclass(frozen=True)
class Page:
    """The characters of one page, in the order Ghostscript wrote them; ``number`` from 1."""

    number: int
    chars: tuple[Char, ...]


def _bad(line: int, what: str) -> RenderFailedError:
    """Return the error for text output Ghostscript wrote that this module does not expect."""
    return RenderFailedError("Ghostscript", None, f"text output line {line}: {what}")


def parse_txtwrite(text: str) -> tuple[Page, ...]:
    """Return the pages and characters in ``txtwrite`` output (``-dTextFormat=0 -r7200``)."""
    pages: list[Page] = []
    chars: list[Char] | None = None
    font: str | None = None
    size: float | None = None
    number = 0
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        if line == "<page>":
            if chars is not None:
                raise _bad(number, "a page starts inside a page")
            chars = []
        elif line == "</page>":
            if chars is None:
                raise _bad(number, "a page ends that never started")
            pages.append(Page(len(pages) + 1, tuple(chars)))
            chars, font, size = None, None, None
        elif span := _SPAN.fullmatch(line):
            if chars is None:
                raise _bad(number, "a span outside a page")
            font = _SUBSET_PREFIX.sub("", span.group(1), count=1)
            size = float(span.group(2))
        elif line == "</span>":
            font, size = None, None
        elif char := _CHAR.fullmatch(line):
            if chars is None:
                raise _bad(number, "a character outside a page")
            if font is None or size is None:
                raise _bad(number, "a character outside a span")
            left, baseline, right = (int(char.group(i)) for i in (1, 2, 3))
            chars.append(
                Char(
                    html.unescape(char.group(5)),
                    left * UNIT_MILLIPOINTS,
                    right * UNIT_MILLIPOINTS,
                    baseline * UNIT_MILLIPOINTS,
                    font,
                    size,
                )
            )
        else:
            raise _bad(number, f"unexpected line {line[:60]!r}")
    if chars is not None:
        raise _bad(number, "the last page never ended")
    return tuple(pages)
```

The prefix pattern has its own `^`: without it, `sub` would strip six capitals and a `+`
found anywhere in a font name.

Then replace the export block of `src/songsheets/render/__init__.py`: add the import line

```python
from .positions import Char, Page
```

and add `"Char"` and `"Page"` to `__all__`, keeping it sorted.

- [x] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_render_positions.py -q --no-testmon`
Expected: PASS (17 tests).

- [x] **Step 5: Run the checks**

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness/test_pure_imports.py -q --no-testmon
```

Expected: all pass.

- [x] **Step 6: Commit**

```bash
git add src/songsheets/render/positions.py src/songsheets/render/__init__.py tests/unit/test_render_positions.py
```

```bash
git commit -m "feat(render): read character positions from Ghostscript text output"
```

> **As built (`cd9372b`):** diverged — `parse_txtwrite` is stricter than the plan text: the size pattern is `\d+(?:\.\d+)?`, and a `<span>` inside an open span, a `</span>` with no open span and a `</page>` inside an open span each raise `RenderFailedError` naming the line; extra tests for these and for the leading-only subset-prefix strip; `__all__` in `render/__init__.py` follows ruff RUF022 order (constants first) instead of plain alphabetical; reason: task review minors (controller ruling) and ruff. Deep review (`3b65cb6`): the `c` attribute is decoded as XML by `_decode` instead of `html.unescape` (the five named entities and numeric references; an unknown entity, a stray `&`, a code point of 0 or past U+10FFFF raise), and the two UTF-16 halves of a character outside the Basic Plane, which Ghostscript writes on two consecutive `<char>` lines, are joined into one `Char` (an unpaired half raises); the two y values of a `<char>` must be equal; new tests also pin the font reset at `</span>` and fractional sizes; reason: deep review part B Important 1, Minor 1 and 2.

---

### Task 4: LibreOffice conversion (`convert`, profiles)

`convert` copies the source into a work folder as `input.docx` (or `input.doc`), runs
`soffice.com --headless --norestore --convert-to <extension> --outdir <work>/out`, and
copies the result into `out_dir` as `<source stem>.<extension>`. It checks everything it
can before LibreOffice starts: the source's kind, the target extension, that the target
does not exist yet. LibreOffice exits 0 even when it cannot read a file, so a missing
output file is a `RenderFailedError` that quotes what LibreOffice printed.

Each conversion needs a LibreOffice user profile. A fresh one costs about 12 s (measured
2026-12-08: 14.5 s against 2.5 s with a warm one), and two LibreOffice processes sharing
one get in each other's way. So, by default, each call gets its own profile inside its own
work folder; callers that render many times (`fit`, the tests) open one with
`libreoffice_profile()` and pass it in. Calls that share a profile take turns on its lock.
A separate profile also keeps a conversion apart from any LibreOffice the user has open.

`.doc` to `.docx` is the same call (spec sections 4.5 and 10): `convert(doc, dir, "docx")`.

**Files:**

- Create: `src/songsheets/render/libreoffice.py`
- Modify: `src/songsheets/render/__init__.py` (exports)
- Test: `tests/integration/test_render_libreoffice.py`

**Interfaces:**

- Consumes: `LIBREOFFICE`, `find_program` (Task 1); `run_limited`, `output_tail`,
  `work_folder`, `copy_to_new_file` (Task 2); `RenderFailedError` (Task 1).
- Produces, in `songsheets.render.libreoffice`:
  - `LIBREOFFICE_TIMEOUT_S = 150.0`
  - `@dataclass(frozen=True) class LibreOfficeProfile`: `folder: Path`, `lock: threading.Lock` (not compared)
  - `@contextlib.contextmanager def libreoffice_profile() -> Iterator[LibreOfficeProfile]`
  - `def convert(source: Path, out_dir: Path, extension: str, *, profile: LibreOfficeProfile | None = None, timeout_s: float = LIBREOFFICE_TIMEOUT_S) -> Path` (sources `.docx`, `.doc`, any case; extensions `"pdf"`, `"docx"`, `"doc"`, not the source's own)

- [x] **Step 1: Write the failing tests**

Create `tests/integration/test_render_libreoffice.py`:

```python
"""Tests for songsheets.render.libreoffice: LibreOffice conversions with a time limit."""

from __future__ import annotations

import shutil
import tempfile
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest

from songsheets.render.errors import ProgramMissingError, RenderTimeoutError
from songsheets.render.libreoffice import LibreOfficeProfile, convert, libreoffice_profile
from songsheets.render.programs import LIBREOFFICE, find_program
from tests.integration.render_helpers import KEYED_SAMPLE

pytestmark = pytest.mark.xdist_group(name="render")


@pytest.fixture(scope="module")
def shared_profile() -> Iterator[LibreOfficeProfile]:
    """One warm LibreOffice profile for the module's conversions (a fresh one costs ~12 s)."""
    with libreoffice_profile() as profile:
        yield profile


def _folder(path: Path) -> Path:
    """Make folder ``path`` and return it."""
    path.mkdir(parents=True)
    return path


def _snapshot(folder: Path) -> dict[str, bytes]:
    """Return every file in ``folder`` with its bytes."""
    return {path.name: path.read_bytes() for path in sorted(folder.iterdir())}


class TestFindProgram:
    """LibreOffice is installed here and in CI; a missing one fails, never skips."""

    def test_libreoffice_is_found(self) -> None:
        """When LibreOffice is installed, find_program should find soffice.com.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        assert find_program(LIBREOFFICE).name.lower() == "soffice.com"


class TestConvert:
    """Tests of convert."""

    def test_a_docx_becomes_a_pdf_and_its_folder_is_untouched(
        self, tmp_path: Path, shared_profile: LibreOfficeProfile
    ) -> None:
        """When a .docx is converted to PDF, convert should write it and touch nothing else.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange
        source_dir = _folder(tmp_path / "in")
        source = source_dir / KEYED_SAMPLE.name
        shutil.copyfile(KEYED_SAMPLE, source)
        before = _snapshot(source_dir)
        out_dir = _folder(tmp_path / "out")

        # Act
        pdf = convert(source, out_dir, "pdf", profile=shared_profile)

        # Assert
        assert pdf == out_dir / "lorem-sample-keyed.pdf"
        assert pdf.read_bytes().startswith(b"%PDF-")
        assert list(out_dir.iterdir()) == [pdf]
        assert _snapshot(source_dir) == before

    def test_a_fresh_profile_leaves_no_work_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When no profile is given, convert should remove its work folder and profile.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange
        temp = _folder(tmp_path / "temp")
        monkeypatch.setattr(tempfile, "tempdir", str(temp))
        out_dir = _folder(tmp_path / "out")

        # Act
        convert(KEYED_SAMPLE, out_dir, "pdf")

        # Assert
        assert list(temp.iterdir()) == []

    def test_a_doc_round_trip_gives_a_docx(
        self, tmp_path: Path, shared_profile: LibreOfficeProfile
    ) -> None:
        """When a .doc is converted to .docx, convert should write a Word 2007 file.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange
        doc = convert(KEYED_SAMPLE, _folder(tmp_path / "doc"), "doc", profile=shared_profile)

        # Act
        docx = convert(doc, _folder(tmp_path / "docx"), "docx", profile=shared_profile)

        # Assert
        assert doc.name == "lorem-sample-keyed.doc"
        assert docx.name == "lorem-sample-keyed.docx"
        with zipfile.ZipFile(docx) as archive:
            assert b"Lorem" in archive.read("word/document.xml")

    def test_an_existing_target_is_refused_before_libreoffice_runs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the target exists, convert should raise FileExistsError and keep it.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange: LibreOffice is made unfindable, so reaching it would raise something else.
        monkeypatch.setenv("SONGSHEETS_SOFFICE", str(tmp_path / "missing.com"))
        out_dir = _folder(tmp_path / "out")
        existing = out_dir / "lorem-sample-keyed.pdf"
        existing.write_bytes(b"lorem")

        # Act
        with pytest.raises(FileExistsError):
            convert(KEYED_SAMPLE, out_dir, "pdf")

        # Assert
        assert existing.read_bytes() == b"lorem"

    @pytest.mark.parametrize(
        ("name", "extension"),
        [("lorem.docx", "html"), ("lorem.txt", "pdf"), ("lorem.docx", "docx")],
        ids=["unsupported target", "unsupported source", "same kind"],
    )
    def test_an_unsupported_conversion_is_refused(
        self, tmp_path: Path, name: str, extension: str
    ) -> None:
        """When the source or target kind is not supported, convert should raise ValueError.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange
        source = tmp_path / name
        source.write_bytes(b"lorem")

        # Act & Assert
        with pytest.raises(ValueError, match=r"\."):
            convert(source, tmp_path, extension)

    def test_a_missing_source_is_refused(self, tmp_path: Path) -> None:
        """When the source does not exist, convert should raise FileNotFoundError.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        with pytest.raises(FileNotFoundError):
            convert(tmp_path / "missing.docx", tmp_path, "pdf")

    def test_a_missing_output_folder_is_refused(self, tmp_path: Path) -> None:
        """When the output folder does not exist, convert should raise NotADirectoryError.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        with pytest.raises(NotADirectoryError):
            convert(KEYED_SAMPLE, tmp_path / "missing", "pdf")

    def test_missing_libreoffice_is_reported(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When SONGSHEETS_SOFFICE names no file, convert should raise ProgramMissingError.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange
        monkeypatch.setenv("SONGSHEETS_SOFFICE", str(tmp_path / "missing.com"))

        # Act & Assert
        with pytest.raises(ProgramMissingError, match="SONGSHEETS_SOFFICE"):
            convert(KEYED_SAMPLE, tmp_path, "pdf")

    def test_a_conversion_past_its_limit_is_stopped(self, tmp_path: Path) -> None:
        """When LibreOffice outlasts its limit, convert should raise and write nothing.

        Function under test: :func:`songsheets.render.libreoffice.convert`
        """
        # Arrange: a fresh profile alone takes over ten seconds to build.
        out_dir = _folder(tmp_path / "out")

        # Act
        with pytest.raises(RenderTimeoutError, match="LibreOffice"):
            convert(KEYED_SAMPLE, out_dir, "pdf", timeout_s=0.5)

        # Assert
        assert list(out_dir.iterdir()) == []


class TestLibreofficeProfile:
    """Tests of libreoffice_profile."""

    def test_the_profile_is_reused_then_removed(self, tmp_path: Path) -> None:
        """When the block ends, libreoffice_profile should remove the profile it made.

        Function under test: :func:`songsheets.render.libreoffice.libreoffice_profile`
        """
        # Arrange & Act
        with libreoffice_profile() as profile:
            first = convert(KEYED_SAMPLE, _folder(tmp_path / "a"), "pdf", profile=profile)
            second = convert(KEYED_SAMPLE, _folder(tmp_path / "b"), "pdf", profile=profile)
            built = profile.folder.is_dir()

        # Assert
        assert first.is_file()
        assert second.is_file()
        assert built
        assert not profile.folder.parent.exists()
```

- [x] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/integration/test_render_libreoffice.py -q --no-testmon`
Expected: FAIL at collection with `ModuleNotFoundError: No module named 'songsheets.render.libreoffice'`.

- [x] **Step 3: Write `libreoffice.py`**

Create `src/songsheets/render/libreoffice.py`:

```python
"""LibreOffice, the reference renderer (decision D4): ``.docx`` to PDF, and ``.doc`` to ``.docx``."""

from __future__ import annotations

import contextlib
import shutil
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from .errors import RenderFailedError
from .process import copy_to_new_file, output_tail, run_limited, work_folder
from .programs import LIBREOFFICE, find_program

__all__ = ["LIBREOFFICE_TIMEOUT_S", "LibreOfficeProfile", "convert", "libreoffice_profile"]

LIBREOFFICE_TIMEOUT_S = 150.0
"""The prototype's limit (``Render-Docx.ps1``). A conversion with a fresh profile took
14.5 s on 2026-12-08, one with a warm profile 2.5 s."""

_SOURCES = frozenset({".docx", ".doc"})
_TARGETS = frozenset({"pdf", "docx", "doc"})


@dataclass(frozen=True)
class LibreOfficeProfile:
    """A LibreOffice user profile that several conversions share, to save ~12 s on each.

    Make one with `libreoffice_profile`. Conversions that share it take turns on ``lock``,
    because two LibreOffice processes on one profile get in each other's way.
    """

    folder: Path
    lock: threading.Lock = field(default_factory=threading.Lock, compare=False, repr=False)


@contextlib.contextmanager
def libreoffice_profile() -> Iterator[LibreOfficeProfile]:
    """Yield a profile in a temporary folder; the folder is removed when the block ends."""
    with work_folder() as folder:
        yield LibreOfficeProfile(folder / "profile")


def convert(
    source: Path,
    out_dir: Path,
    extension: str,
    *,
    profile: LibreOfficeProfile | None = None,
    timeout_s: float = LIBREOFFICE_TIMEOUT_S,
) -> Path:
    """Convert ``source`` with LibreOffice and return ``out_dir / <source stem>.<extension>``.

    ``source`` is a ``.docx`` or ``.doc`` (any case); ``extension`` is ``"pdf"``,
    ``"docx"`` or ``"doc"``, not the source's own kind. LibreOffice works on a copy in a
    temporary folder, so nothing is written next to ``source``. Raises `FileExistsError`
    when the target exists (before LibreOffice runs), `ProgramMissingError`,
    `RenderTimeoutError`, or `RenderFailedError` when LibreOffice wrote nothing.
    Without ``profile`` the call builds and removes a profile of its own.
    """
    suffix = source.suffix.lower()
    if suffix not in _SOURCES:
        raise ValueError(f"LibreOffice converts .docx and .doc files here, not {source.name}")
    if extension not in _TARGETS or f".{extension}" == suffix:
        raise ValueError(f"cannot convert {source.name} to .{extension}")
    if not source.is_file():
        raise FileNotFoundError(f"{source} does not exist")
    if not out_dir.is_dir():
        raise NotADirectoryError(f"{out_dir} is not a folder")
    target = out_dir / f"{source.stem}.{extension}"
    if target.exists():
        raise FileExistsError(f"{target} already exists; render never replaces a file")
    soffice = find_program(LIBREOFFICE)
    with work_folder() as work, contextlib.ExitStack() as turn:
        if profile is None:
            profile = LibreOfficeProfile(work / "profile")
        else:
            turn.enter_context(profile.lock)
        copy = work / f"input{suffix}"
        shutil.copyfile(source, copy)
        out = work / "out"
        out.mkdir()
        # LibreOffice's own temporary files (lu*.tmp), left behind when it is stopped.
        temp = work / "temp"
        temp.mkdir()
        finished = run_limited(
            LIBREOFFICE.name,
            [
                str(soffice),
                f"-env:UserInstallation={profile.folder.as_uri()}",
                "--headless",
                "--norestore",
                "--convert-to",
                extension,
                "--outdir",
                str(out),
                str(copy),
            ],
            timeout_s=timeout_s,
            temp_dir=temp,
        )
        produced = out / f"input.{extension}"
        if not produced.is_file():
            raise RenderFailedError(
                LIBREOFFICE.name,
                0,
                f"wrote no .{extension} file for {source.name}: "
                f"{output_tail(finished.stdout, finished.stderr)}",
            )
        copy_to_new_file(produced, target)
    return target
```

Add to `src/songsheets/render/__init__.py`:

```python
from .libreoffice import LIBREOFFICE_TIMEOUT_S, LibreOfficeProfile, convert, libreoffice_profile
```

and add `"LIBREOFFICE_TIMEOUT_S"`, `"LibreOfficeProfile"`, `"convert"` and
`"libreoffice_profile"` to `__all__`, keeping it sorted.

- [x] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/integration/test_render_libreoffice.py -q --no-testmon`
Expected: PASS (13 tests), in about a minute (two fresh profiles, several warm conversions).

- [x] **Step 5: Run the checks**

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness/test_pure_imports.py -q --no-testmon
```

Expected: all pass. Then check by hand that nothing was left running:
`powershell -NoProfile -Command "Get-Process soffice* -ErrorAction SilentlyContinue"`
prints nothing (unless the user has LibreOffice open).

- [x] **Step 6: Commit**

```bash
git add src/songsheets/render/libreoffice.py src/songsheets/render/__init__.py tests/integration/test_render_libreoffice.py
```

```bash
git commit -m "feat(render): convert .docx and .doc files with LibreOffice"
```

> **As built (`146b287`):** diverged — `convert` raises `ValueError` when given a profile whose `libreoffice_profile()` block has ended (its folder is gone), before running anything; the docstrings of `LibreOfficeProfile` and `convert` say that waiting for a shared profile lock does not count toward `timeout_s` and that a failed work-folder removal after the copy leaves the target behind; extra tests: the silent no-output failure, a closed profile, a shared profile after a timeout, per-check messages for refused extensions; the module docstring first line lost its backticks (line length); reason: task review minors (controller ruling) and ruff. Deep review (`a5c81cf`): `convert` checks again, after taking a shared profile's lock, that the profile's folder still exists (`ValueError`, no program run), and uses `work_folder(quiet_removal=True)`, so a work folder that will not go is logged and the PDF is returned instead of raising; new unit tests (`tests/unit/test_render_libreoffice.py`) with a stubbed `run_limited` pin both and that conversions on one profile take turns; reason: deep review part B Minor 5 and 7, part A Minor 6.

---

### Task 5: Ghostscript: page count, page images, character positions

Three functions, each one Ghostscript run:

- `page_count` asks Ghostscript's PDF interpreter for the page tree's count. SAFER stays
  on; `--permit-file-read=<path>` lets it open the one file. The path is written inside a
  PostScript string, so `\`, `(` and `)` are escaped (a folder like `a (b) c` was probed).
- `page_images` writes `page-%d.png` in a work folder with the `png16m` device, then copies
  them into `out_dir` as `<pdf stem>-<n>.png`. It first checks that none of those names is
  taken, so it writes all or nothing. A `%` in the work folder's path is doubled, since
  Ghostscript reads `%d` in an output name as the page number.
- `characters` runs the `txtwrite` device at 7200 dpi into a work folder file and parses it
  with `parse_txtwrite` (Task 3).

**Files:**

- Create: `src/songsheets/render/ghostscript.py`
- Modify: `src/songsheets/render/__init__.py` (exports),
  `tests/integration/render_helpers.py` (add `FLAT`, `lorem_chart`)
- Test: `tests/integration/test_render_ghostscript.py`

**Interfaces:**

- Consumes: `GHOSTSCRIPT`, `find_program`, `RenderFailedError` (Task 1); `run_limited`,
  `work_folder`, `copy_to_new_file` (Task 2); `Page`, `parse_txtwrite` (Task 3); in tests,
  `convert`, `libreoffice_profile` (Task 4) and `songsheets.docx_io`
  (`Document`, `Line`, `PageSetup`, `Paragraph`, `Run`, `to_bytes`, already on `main`).
- Produces, in `songsheets.render.ghostscript`:
  - `GHOSTSCRIPT_TIMEOUT_S = 60.0`, `POSITION_DPI = 7200`, `MIN_IMAGE_DPI = 10`, `MAX_IMAGE_DPI = 600`
  - `def page_count(pdf: Path, *, timeout_s: float = GHOSTSCRIPT_TIMEOUT_S) -> int`
  - `def page_images(pdf: Path, out_dir: Path, *, dpi: int = 50, timeout_s: float = GHOSTSCRIPT_TIMEOUT_S) -> tuple[Path, ...]`
  - `def characters(pdf: Path, *, timeout_s: float = GHOSTSCRIPT_TIMEOUT_S) -> tuple[Page, ...]`
- Produces, in `tests/integration/render_helpers.py`: `FLAT = chr(0x266D)`,
  `def lorem_chart(paragraph_count: int) -> Document`.

- [x] **Step 1: Add the Lorem chart helper**

Add to `tests/integration/render_helpers.py`, with the import
`from songsheets.docx_io import Document, Line, PageSetup, Paragraph, Run` at the top and
`"FLAT"` and `"lorem_chart"` in `__all__`:

```python
FLAT = chr(0x266D)


def lorem_chart(paragraph_count: int) -> Document:
    """Return a chart-like document: each paragraph a chord line over a Lorem lyric line.

    The chord line holds a bold A, a superscript 7, a flat sign in Segoe UI Symbol, and the
    characters txtwrite writes as entities. 120 paragraphs fill three pages in LibreOffice
    7.5.4 with the house page setup (measured 2026-12-08).
    """
    chords = Line(
        runs=(
            Run("A", 12, bold=True),
            Run("7", 12, bold=True, superscript=True),
            Run("  B", 12, bold=True),
            Run(FLAT, 12, bold=True, font="Segoe UI Symbol"),
            Run("  C&D <x> \"q\" 'a'", 12, bold=True),
        ),
        break_size=12,
        break_bold=True,
    )
    lyric = Line(runs=(Run("Lorem ipsum dolor sit amet", 12),), break_size=12)
    return Document(
        paragraphs=tuple(Paragraph(lines=(chords, lyric)) for _ in range(paragraph_count)),
        page=PageSetup(),
        default_size=12,
    )
```

- [x] **Step 2: Write the failing tests**

Create `tests/integration/test_render_ghostscript.py`:

```python
"""Tests for songsheets.render.ghostscript: page count, page images, character positions."""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

from songsheets.docx_io import to_bytes
from songsheets.render.errors import ProgramMissingError, RenderFailedError
from songsheets.render.ghostscript import characters, page_count, page_images
from songsheets.render.libreoffice import LibreOfficeProfile, convert, libreoffice_profile
from songsheets.render.programs import GHOSTSCRIPT, find_program
from tests.integration.render_helpers import FLAT, KEYED_SAMPLE, lorem_chart

pytestmark = pytest.mark.xdist_group(name="render")

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
LETTER_WIDTH = 612_000  # millipoints
LETTER_HEIGHT = 792_000


@pytest.fixture(scope="module")
def profile() -> Iterator[LibreOfficeProfile]:
    """One warm LibreOffice profile for the module's PDFs."""
    with libreoffice_profile() as shared:
        yield shared


@pytest.fixture(scope="module")
def sample_pdf(tmp_path_factory: pytest.TempPathFactory, profile: LibreOfficeProfile) -> Path:
    """The keyed Lorem sample as a one-page PDF."""
    return convert(KEYED_SAMPLE, tmp_path_factory.mktemp("sample"), "pdf", profile=profile)


@pytest.fixture(scope="module")
def chart_pdf(tmp_path_factory: pytest.TempPathFactory, profile: LibreOfficeProfile) -> Path:
    """A three-page Lorem chart (see `lorem_chart`) as a PDF."""
    folder = tmp_path_factory.mktemp("chart")
    docx = folder / "chart.docx"
    docx.write_bytes(to_bytes(lorem_chart(120)))
    out = folder / "out"
    out.mkdir()
    return convert(docx, out, "pdf", profile=profile)


def _not_a_pdf(tmp_path: Path) -> Path:
    """Write a file named .pdf that holds no PDF, and return it."""
    path = tmp_path / "lorem.pdf"
    path.write_bytes(b"lorem ipsum")
    return path


class TestFindProgram:
    """Ghostscript is installed here and in CI; a missing one fails, never skips."""

    def test_ghostscript_is_found(self) -> None:
        """When Ghostscript is installed, find_program should find gswin64c.exe.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        assert find_program(GHOSTSCRIPT).name.lower() == "gswin64c.exe"


class TestPageCount:
    """Tests of page_count."""

    def test_the_sample_has_one_page(self, sample_pdf: Path) -> None:
        """When given the keyed sample, page_count should return 1.

        Function under test: :func:`songsheets.render.ghostscript.page_count`
        """
        assert page_count(sample_pdf) == 1

    def test_the_chart_has_three_pages(self, chart_pdf: Path) -> None:
        """When given the 120-paragraph chart, page_count should return 3.

        Function under test: :func:`songsheets.render.ghostscript.page_count`
        """
        assert page_count(chart_pdf) == 3

    def test_parentheses_in_the_path_are_escaped(self, tmp_path: Path, sample_pdf: Path) -> None:
        """When the folder name holds parentheses, page_count should still read the file.

        Function under test: :func:`songsheets.render.ghostscript.page_count`
        """
        # Arrange
        folder = tmp_path / "lorem (ipsum) dolor"
        folder.mkdir()
        pdf = folder / "x.pdf"
        shutil.copyfile(sample_pdf, pdf)

        # Act
        count = page_count(pdf)

        # Assert
        assert count == 1

    def test_a_damaged_pdf_is_a_failure(self, tmp_path: Path) -> None:
        """When the file is not a PDF, page_count should raise RenderFailedError.

        Function under test: :func:`songsheets.render.ghostscript.page_count`
        """
        with pytest.raises(RenderFailedError, match="Ghostscript"):
            page_count(_not_a_pdf(tmp_path))

    def test_a_missing_file_is_refused(self, tmp_path: Path) -> None:
        """When the PDF does not exist, page_count should raise FileNotFoundError.

        Function under test: :func:`songsheets.render.ghostscript.page_count`
        """
        with pytest.raises(FileNotFoundError):
            page_count(tmp_path / "missing.pdf")

    def test_missing_ghostscript_is_reported(
        self, tmp_path: Path, sample_pdf: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When SONGSHEETS_GHOSTSCRIPT names no file, page_count should say so.

        Function under test: :func:`songsheets.render.ghostscript.page_count`
        """
        # Arrange
        monkeypatch.setenv("SONGSHEETS_GHOSTSCRIPT", str(tmp_path / "missing.exe"))

        # Act & Assert
        with pytest.raises(ProgramMissingError, match="SONGSHEETS_GHOSTSCRIPT"):
            page_count(sample_pdf)


class TestPageImages:
    """Tests of page_images."""

    def test_one_png_per_page_is_written(self, tmp_path: Path, chart_pdf: Path) -> None:
        """When given a three-page PDF, page_images should write three PNG files in order.

        Function under test: :func:`songsheets.render.ghostscript.page_images`
        """
        # Arrange & Act
        images = page_images(chart_pdf, tmp_path, dpi=20)

        # Assert
        assert images == tuple(tmp_path / f"chart-{n}.png" for n in (1, 2, 3))
        assert all(image.read_bytes().startswith(PNG_SIGNATURE) for image in images)

    def test_a_taken_name_stops_every_image(self, tmp_path: Path, chart_pdf: Path) -> None:
        """When one image name is taken, page_images should write no image at all.

        Function under test: :func:`songsheets.render.ghostscript.page_images`
        """
        # Arrange
        taken = tmp_path / "chart-2.png"
        taken.write_bytes(b"lorem")

        # Act
        with pytest.raises(FileExistsError, match="chart-2.png"):
            page_images(chart_pdf, tmp_path, dpi=20)

        # Assert
        assert sorted(path.name for path in tmp_path.iterdir()) == ["chart-2.png"]
        assert taken.read_bytes() == b"lorem"

    @pytest.mark.parametrize("dpi", [9, 601])
    def test_a_resolution_out_of_range_is_refused(
        self, tmp_path: Path, sample_pdf: Path, dpi: int
    ) -> None:
        """When the resolution is below 10 or above 600, page_images should raise ValueError.

        Function under test: :func:`songsheets.render.ghostscript.page_images`
        """
        with pytest.raises(ValueError, match="dpi"):
            page_images(sample_pdf, tmp_path, dpi=dpi)

    def test_a_percent_sign_in_the_temporary_folder_is_safe(
        self, tmp_path: Path, sample_pdf: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the temporary folder's path holds %d, page_images should still work.

        Function under test: :func:`songsheets.render.ghostscript.page_images`
        """
        # Arrange
        temp = tmp_path / "lorem%dipsum"
        temp.mkdir()
        monkeypatch.setattr(tempfile, "tempdir", str(temp))
        out_dir = tmp_path / "out"
        out_dir.mkdir()

        # Act
        images = page_images(sample_pdf, out_dir, dpi=20)

        # Assert
        assert [image.name for image in images] == [f"{sample_pdf.stem}-1.png"]
        assert list(temp.iterdir()) == []


class TestCharacters:
    """Tests of characters."""

    def test_each_page_is_read_separately(self, chart_pdf: Path) -> None:
        """When given a three-page PDF, characters should return pages 1, 2 and 3.

        Function under test: :func:`songsheets.render.ghostscript.characters`
        """
        # Arrange & Act
        pages = characters(chart_pdf)

        # Assert
        assert [page.number for page in pages] == [1, 2, 3]
        assert all(page.chars for page in pages)

    def test_the_first_character_is_the_bold_a(self, chart_pdf: Path) -> None:
        """When the chart is read, characters should give the first A in bold Arial 12.

        Function under test: :func:`songsheets.render.ghostscript.characters`
        """
        # Arrange & Act
        first = characters(chart_pdf)[0].chars[0]

        # Assert: the left margin is 0.2 in (14.4 pt); LibreOffice drew the A at 14.50 pt.
        assert first.text == "A"
        assert first.font == "Arial-BoldMT"
        assert first.size == 12.0
        assert 14_400 <= first.left <= 14_600

    def test_a_superscript_is_smaller_and_higher(self, chart_pdf: Path) -> None:
        """When a superscript 7 follows the A, characters should show it smaller and higher.

        Function under test: :func:`songsheets.render.ghostscript.characters`
        """
        # Arrange & Act
        a, seven = characters(chart_pdf)[0].chars[:2]

        # Assert
        assert seven.text == "7"
        assert seven.size < a.size
        assert seven.baseline < a.baseline
        assert seven.left >= a.right - 100

    def test_the_flat_sign_and_escaped_characters_come_through(self, chart_pdf: Path) -> None:
        """When the chord line is read, characters should decode the flat and the entities.

        Function under test: :func:`songsheets.render.ghostscript.characters`
        """
        # Arrange & Act
        chars = characters(chart_pdf)[0].chars
        flats = [char for char in chars if char.text == FLAT]
        text = "".join(char.text for char in chars)

        # Assert
        assert flats
        assert flats[0].font == "SegoeUISymbol"
        assert "C&D <x> \"q\" 'a'" in text
        assert "Lorem ipsum dolor sit amet" in text

    def test_every_character_is_on_the_page(self, chart_pdf: Path) -> None:
        """When the chart is read, characters should place every character on the page.

        Function under test: :func:`songsheets.render.ghostscript.characters`
        """
        # Arrange & Act
        chars = [char for page in characters(chart_pdf) for char in page.chars]

        # Assert
        assert all(0 <= c.left <= c.right <= LETTER_WIDTH for c in chars)
        assert all(0 < c.baseline < LETTER_HEIGHT for c in chars)

    def test_a_damaged_pdf_is_a_failure(self, tmp_path: Path) -> None:
        """When the file is not a PDF, characters should raise RenderFailedError.

        Function under test: :func:`songsheets.render.ghostscript.characters`
        """
        with pytest.raises(RenderFailedError, match="Ghostscript"):
            characters(_not_a_pdf(tmp_path))
```

- [x] **Step 3: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/integration/test_render_ghostscript.py -q --no-testmon`
Expected: FAIL at collection with `ModuleNotFoundError: No module named 'songsheets.render.ghostscript'`.

- [x] **Step 4: Write `ghostscript.py`**

Create `src/songsheets/render/ghostscript.py`:

```python
"""Ghostscript: a PDF's page count, page images and the position of every character."""

from __future__ import annotations

from pathlib import Path

from .errors import RenderFailedError
from .positions import Page, parse_txtwrite
from .process import copy_to_new_file, run_limited, work_folder
from .programs import GHOSTSCRIPT, find_program

__all__ = [
    "GHOSTSCRIPT_TIMEOUT_S",
    "MAX_IMAGE_DPI",
    "MIN_IMAGE_DPI",
    "POSITION_DPI",
    "characters",
    "page_count",
    "page_images",
]

GHOSTSCRIPT_TIMEOUT_S = 60.0
"""Each run took under half a second on 2026-12-08; the limit only stops a hang."""

POSITION_DPI = 7200
"""At 7200 dots per inch a unit of txtwrite output is 1/100 pt (spec section 6: 0.01 pt)."""

MIN_IMAGE_DPI = 10
MAX_IMAGE_DPI = 600


def _require_pdf(pdf: Path) -> None:
    """Raise FileNotFoundError when ``pdf`` is not a file."""
    if not pdf.is_file():
        raise FileNotFoundError(f"{pdf} does not exist")


def _postscript_string(text: str) -> str:
    """Return ``text`` escaped to sit inside a PostScript string in parentheses."""
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _output_name(folder: Path, name: str) -> str:
    """Return ``folder / name`` for ``-sOutputFile``, with each ``%`` of the folder doubled.

    Ghostscript reads ``%d`` in an output name as the page number, so a ``%`` that is part
    of the folder's own name must be written ``%%``. ``name`` may hold a real ``%d``.
    """
    return folder.as_posix().replace("%", "%%") + "/" + name


def page_count(pdf: Path, *, timeout_s: float = GHOSTSCRIPT_TIMEOUT_S) -> int:
    """Return the number of pages in ``pdf``, from its page tree."""
    _require_pdf(pdf)
    gs = find_program(GHOSTSCRIPT)
    path = pdf.resolve().as_posix()
    finished = run_limited(
        GHOSTSCRIPT.name,
        [
            str(gs),
            "-q",
            "-dNODISPLAY",
            f"--permit-file-read={path}",
            "-c",
            f"({_postscript_string(path)}) (r) file runpdfbegin pdfpagecount = quit",
        ],
        timeout_s=timeout_s,
    )
    text = finished.stdout.strip()
    if not text.isdigit():
        raise RenderFailedError(GHOSTSCRIPT.name, 0, f"gave {text!r} as the page count")
    return int(text)


def page_images(
    pdf: Path, out_dir: Path, *, dpi: int = 50, timeout_s: float = GHOSTSCRIPT_TIMEOUT_S
) -> tuple[Path, ...]:
    """Write one PNG per page into ``out_dir`` as ``<pdf stem>-<page>.png``; return them in order.

    Writes all or nothing: when any of the names is taken, `FileExistsError` names them
    and no image is written.
    """
    _require_pdf(pdf)
    if not MIN_IMAGE_DPI <= dpi <= MAX_IMAGE_DPI:
        raise ValueError(f"dpi must be {MIN_IMAGE_DPI} to {MAX_IMAGE_DPI}, not {dpi}")
    if not out_dir.is_dir():
        raise NotADirectoryError(f"{out_dir} is not a folder")
    count = page_count(pdf, timeout_s=timeout_s)
    targets = [out_dir / f"{pdf.stem}-{number}.png" for number in range(1, count + 1)]
    taken = [target.name for target in targets if target.exists()]
    if taken:
        raise FileExistsError(
            f"{', '.join(taken)} already exist in {out_dir}; render never replaces a file"
        )
    gs = find_program(GHOSTSCRIPT)
    with work_folder() as work:
        run_limited(
            GHOSTSCRIPT.name,
            [
                str(gs),
                "-q",
                "-dNOPAUSE",
                "-dBATCH",
                "-dSAFER",
                "-sDEVICE=png16m",
                f"-r{dpi}",
                f"-sOutputFile={_output_name(work, 'page-%d.png')}",
                str(pdf),
            ],
            timeout_s=timeout_s,
            temp_dir=work,
        )
        made = [work / f"page-{number}.png" for number in range(1, count + 1)]
        if not all(image.is_file() for image in made) or (work / f"page-{count + 1}.png").exists():
            raise RenderFailedError(
                GHOSTSCRIPT.name, 0, f"did not make exactly {count} page images"
            )
        for image, target in zip(made, targets, strict=True):
            copy_to_new_file(image, target)
    return tuple(targets)


def characters(pdf: Path, *, timeout_s: float = GHOSTSCRIPT_TIMEOUT_S) -> tuple[Page, ...]:
    """Return every page of ``pdf`` with the position of each character on it."""
    _require_pdf(pdf)
    gs = find_program(GHOSTSCRIPT)
    with work_folder() as work:
        run_limited(
            GHOSTSCRIPT.name,
            [
                str(gs),
                "-q",
                "-dNOPAUSE",
                "-dBATCH",
                "-dSAFER",
                "-sDEVICE=txtwrite",
                "-dTextFormat=0",
                f"-r{POSITION_DPI}",
                f"-sOutputFile={_output_name(work, 'text.xml')}",
                str(pdf),
            ],
            timeout_s=timeout_s,
            temp_dir=work,
        )
        output = work / "text.xml"
        if not output.is_file():
            raise RenderFailedError(GHOSTSCRIPT.name, 0, "wrote no text output")
        text = output.read_text(encoding="utf-8")
    return parse_txtwrite(text)
```

Add to `src/songsheets/render/__init__.py`:

```python
from .ghostscript import GHOSTSCRIPT_TIMEOUT_S, characters, page_count, page_images
```

and add `"GHOSTSCRIPT_TIMEOUT_S"`, `"characters"`, `"page_count"` and `"page_images"` to
`__all__`, keeping it sorted.

- [x] **Step 5: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/integration/test_render_ghostscript.py -q --no-testmon`
Expected: PASS (18 tests). If the chart does not come out at exactly three pages on this
machine, record the measured count in `lorem_chart`'s docstring and the test together;
do not loosen the assertion to a range.

- [x] **Step 6: Run the checks**

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness/test_pure_imports.py -q --no-testmon
```

Expected: all pass.

- [x] **Step 7: Commit**

```bash
git add src/songsheets/render/ghostscript.py src/songsheets/render/__init__.py tests/integration/render_helpers.py tests/integration/test_render_ghostscript.py
```

```bash
git commit -m "feat(render): page count, page images and character positions from Ghostscript"
```

> **As built (`c085579`):** diverged — `page_count` runs Ghostscript inside its own `work_folder()` with `temp_dir=` (the plan code had none, against the Global Constraint); `page_images` removes the images it already copied when a later copy fails, then re-raises, and raises `TypeError` for a non-int or bool `dpi`; `page_images` and `characters` pass the input as `str(pdf.resolve())`; extra tests for these and for a non-ASCII folder name (Ghostscript reads it); a test regex escapes its dot (`chart-2\.png`, ruff RUF043); reason: task review (the Global Constraint governs over the task code), controller ruling, and ruff. Deep review (`e4b6f9b`): `page_count` copies the PDF into its work folder as `in.pdf`, runs Ghostscript there (`cwd`) and permits only that relative name, so a `;` in the PDF's folder (or the temporary folder) no longer breaks it and `_postscript_string` is gone; a count of 0 is a `RenderFailedError`; `check_image_dpi` is split out of `page_images`; every work folder here uses `quiet_removal=True`; new stubbed unit tests (`tests/unit/test_render_ghostscript.py`) cover the temp folder, the exact image count and the 0-page case; reason: deep review part B Minor 2, 3, 4, 6 and 8, part A Minor 6.

---

### Task 6: Word as an optional second opinion, with a time limit

Word is driven through COM by `word_export.ps1` in Windows PowerShell. The script was run
against Word 16 while this plan was written. COM starts `WINWORD.EXE` itself, outside the
job object, so the job alone cannot stop it, and the probe showed that a script error
leaves Word running. So:

1. The script writes the process id and start time of the Word it started to a pid file
   **right after `New-Object` returns, before it opens anything**. That is the earliest
   the id can be known: a probe that started `WINWORD.EXE /Automation -Embedding` first
   found that `New-Object` does not attach to it but starts a second Word. It names a
   Word only when it is the single new, windowless one with `/Automation` as a whole
   argument; otherwise it writes an empty file. Because `New-Object` always starts a new
   Word, the script always quits it in its `finally`, unless that Word holds a document
   this run did not open: then it makes Word visible with its alerts on, writes `keep`,
   and exits 4 if it cannot write that. When `New-Object` fails it writes `none` only if
   no new COM Word is running (otherwise an empty file).
2. Whatever happens (success, failure, time limit, interrupt), `word_to_pdf` then stops
   the named Word if it still runs and its start time matches, after a short grace for
   Word to finish quitting (none after a time limit). A kept Word (`keep` or exit 4) is
   never stopped: the user is told to save their document and close Word.
3. When the pid file names no Word (missing, empty, damaged or unreadable),
   `word_to_pdf` looks for the stray Word. A process is a candidate when it (a) was not
   running when the run began, (b) has no window title, and (c) has `/Automation` as a
   whole argument on its command line (any case). A Word started by COM is run as
   `WINWORD.EXE /Automation -Embedding` by `svchost.exe`; one the user opens has a window
   and no `/Automation`; one that ran before (the probe found a windowless `/Automation`
   Word left over from the day before) is left alone. A candidate is stopped **only when
   the script did not get to run its `finally`** (a time limit or an interrupt, when our
   Word may be hung), and only when it is the only one: with several, another program may
   be automating Word at the same moment, and stopping its Word would be worse than
   leaving ours. Once the script has finished (any exit code) it has quit or kept its own
   Word, so the candidates only get the grace to end and those still running are
   reported, never stopped. After a time limit the ids left running go into the
   `RenderTimeoutError`, or a reason when the listing or search failed, so the user can
   check in Task Manager; after a successful export they go into a
   `WordLeftRunningWarning`. When `New-Object` failed and no new COM Word is running
   (`none`), nothing is looked for.

   In the tests, the stand-in host's process name is `python.exe`. The hang test reaches
   the fallback only if the stand-in is slower than its 3 s limit to write its pid file.
   With the `/Automation` rule the fallback can no longer stop an unrelated `python.exe`
   (hooks, other tools), so the stub is no longer needed for safety; the integration
   tests' `host` fixture still replaces `word.stray_pids` with one that finds none,
   because a stand-in host's processes never have `/Automation`, so the real fallback
   could only ever find nothing there and would prove nothing while adding a
   machine-dependent step to a rare path. The fallback's pure parts
   (`parse_process_list`, `stray_pids`, `pick_stray`) are unit-tested instead, and the
   listing command itself runs in every integration test (`word_to_pdf` takes the
   "before" list on each call).

`word_to_pdf` takes a `WordHost`: the command that runs the script and the program name of
Word's process. Tests pass a stand-in host, a Python script that sleeps or writes a PDF,
with `python.exe` as the name. That is the spec's "stand-in program that sleeps" (section
12.4). The real script is not run in CI (Word is optional and not installed there); Step 7
runs it once by hand.

**Files:**

- Create: `src/songsheets/render/word.py`, `src/songsheets/render/word_export.ps1`,
  `tests/integration/stand_ins/fake_word.py`
- Modify: `src/songsheets/render/__init__.py` (exports)
- Test: `tests/unit/test_render_word.py`, `tests/integration/test_render_word.py`

**Interfaces:**

- Consumes: `POWERSHELL`, `find_program`, `ProgramMissingError`, `RenderFailedError`,
  `RenderTimeoutError` with its `left_running` keyword, which names the candidates the
  fallback did not stop (Task 1); `run_limited`, `work_folder`, `copy_to_new_file`, `terminate_process` (Task 2);
  `FAKE_WORD`, `SLEEPER`, `contained`, `wait_for_pid`, `wait_for_gone` (Task 2's
  helpers).
- Produces, in `songsheets.render.word`:
  - `WORD = "Microsoft Word"`, `WORD_TIMEOUT_S = 120.0`, `WORD_SCRIPT: Path`, `WORD_MISSING_EXIT = 3`
  - `@dataclass(frozen=True) class WordHost`: `command: tuple[str, ...]`, `image_name: str = "WINWORD.EXE"`
  - `def default_word_host() -> WordHost`
  - `def word_to_pdf(docx: Path, out_dir: Path, *, timeout_s: float = WORD_TIMEOUT_S, host: WordHost | None = None) -> Path`
  - `def read_pid_file(path: Path) -> tuple[int, ...] | None` (`None` when there is no file)
  - `@dataclass(frozen=True) class ProcessInfo`: `title: str` (window title, empty when hidden), `command_line: str` (empty when Windows does not give it)
  - `def parse_process_list(text: str) -> dict[int, ProcessInfo]` (process id to title and command line)
  - `def stray_pids(before: Mapping[int, ProcessInfo], after: Mapping[int, ProcessInfo]) -> list[int]` (new, windowless, `/Automation`; sorted)
  - `def pick_stray(candidates: Sequence[int]) -> int | None` (the one candidate; `None` when there are none or more than one)

- [x] **Step 1: Write the failing unit tests**

Create `tests/unit/test_render_word.py`:

```python
"""Unit tests for the pure parts of songsheets.render.word."""

from __future__ import annotations

from pathlib import Path

import pytest

from songsheets.render.word import (
    ProcessInfo,
    parse_process_list,
    pick_stray,
    read_pid_file,
    stray_pids,
)

COM_WORD = r'"C:\Program Files\Microsoft Office\Root\Office16\WINWORD.EXE" /Automation -Embedding'
USER_WORD = r'"C:\Program Files\Microsoft Office\Root\Office16\WINWORD.EXE" /n "Lorem.docx"'


class TestParseProcessList:
    """Tests of parse_process_list."""

    def test_ids_titles_and_command_lines_are_read(self) -> None:
        """When PowerShell lists two processes, parse_process_list should read all three fields.

        Function under test: :func:`songsheets.render.word.parse_process_list`
        """
        # Arrange
        text = f"36396\t\t{COM_WORD}\r\n1204\tLorem.docx - Word\t{USER_WORD}\r\n"

        # Act
        processes = parse_process_list(text)

        # Assert
        assert processes == {
            36396: ProcessInfo("", COM_WORD),
            1204: ProcessInfo("Lorem.docx - Word", USER_WORD),
        }

    @pytest.mark.parametrize("text", ["36396\t\t\r\n", "36396\t\r\n", "36396\r\n"])
    def test_a_missing_command_line_is_empty(self, text: str) -> None:
        """When Windows gives no command line, parse_process_list should read it as empty.

        Function under test: :func:`songsheets.render.word.parse_process_list`
        """
        assert parse_process_list(text) == {36396: ProcessInfo("", "")}

    @pytest.mark.parametrize("text", ["", "\r\n", "lorem\tipsum\r\n"])
    def test_no_process_lines_give_nothing(self, text: str) -> None:
        """When no line starts with a process id, parse_process_list should return nothing.

        Function under test: :func:`songsheets.render.word.parse_process_list`
        """
        assert parse_process_list(text) == {}


class TestStrayPids:
    """Tests of stray_pids."""

    def test_only_new_windowless_automation_processes_are_strays(self) -> None:
        """When processes came and went, stray_pids should pick new hidden COM-started ones.

        Function under test: :func:`songsheets.render.word.stray_pids`
        """
        # Arrange: 10 ran before (left alone though hidden and started by COM); 20 is the
        # user's new Word with a window; 25 is new and hidden but not started by COM;
        # 30 and 40 are new, hidden and started by COM (40 with the switch in lower case).
        before = {10: ProcessInfo("", COM_WORD)}
        after = {
            10: ProcessInfo("", COM_WORD),
            20: ProcessInfo("Lorem.docx - Word", USER_WORD),
            25: ProcessInfo("", USER_WORD),
            40: ProcessInfo("", COM_WORD.lower()),
            30: ProcessInfo("", COM_WORD),
        }

        # Act
        strays = stray_pids(before, after)

        # Assert
        assert strays == [30, 40]

    def test_a_process_with_no_command_line_is_not_a_stray(self) -> None:
        """When a new hidden process has no command line, stray_pids should leave it alone.

        Function under test: :func:`songsheets.render.word.stray_pids`
        """
        assert stray_pids({}, {30: ProcessInfo("", "")}) == []


class TestPickStray:
    """Tests of pick_stray."""

    @pytest.mark.parametrize(
        ("candidates", "expected"),
        [([], None), ([30], 30), ([30, 40], None)],
        ids=["none", "exactly one", "more than one stops none"],
    )
    def test_only_a_single_candidate_is_picked(
        self, candidates: list[int], expected: int | None
    ) -> None:
        """When given candidates, pick_stray should return one only when it is the only one.

        Function under test: :func:`songsheets.render.word.pick_stray`
        """
        assert pick_stray(candidates) == expected


class TestReadPidFile:
    """Tests of read_pid_file."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [("1234\r\n", (1234,)), ("1234,5678", (1234, 5678)), ("\r\n", ()), ("", ())],
    )
    def test_the_ids_are_read(
        self, tmp_path: Path, content: str, expected: tuple[int, ...]
    ) -> None:
        """When the file lists ids, or none, read_pid_file should return them.

        Function under test: :func:`songsheets.render.word.read_pid_file`
        """
        # Arrange
        path = tmp_path / "word.pid"
        path.write_text(content, encoding="ascii")

        # Act & Assert
        assert read_pid_file(path) == expected

    def test_no_file_is_none(self, tmp_path: Path) -> None:
        """When there is no file, read_pid_file should return None.

        Function under test: :func:`songsheets.render.word.read_pid_file`
        """
        assert read_pid_file(tmp_path / "word.pid") is None

    def test_a_damaged_file_is_none(self, tmp_path: Path) -> None:
        """When the file holds something other than ids, read_pid_file should return None.

        Function under test: :func:`songsheets.render.word.read_pid_file`
        """
        # Arrange
        path = tmp_path / "word.pid"
        path.write_text("lorem", encoding="ascii")

        # Act & Assert
        assert read_pid_file(path) is None
```

- [x] **Step 2: Write the stand-in host and the failing integration tests**

Create `tests/integration/stand_ins/fake_word.py`:

```python
"""A stand-in for word_export.ps1 in the render tests; it never starts Word.

It takes the script's arguments (-Docx, -Pdf, -PidFile). SONGSHEETS_TEST_FAKE_WORD picks
what it does:

- ``export``: copy the file named by SONGSHEETS_TEST_FAKE_WORD_PDF to -Pdf, exit 0
- ``nothing``: exit 0 without writing a PDF
- ``missing``: exit 3, as the script does when Word is not installed
- ``hang``: sleep for ten minutes

In every mode but ``missing`` it first writes SONGSHEETS_TEST_FAKE_WORD_PID (the id of a
process the test started, standing in for WINWORD.EXE) to -PidFile, or nothing when unset.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import time
from pathlib import Path


def main() -> int:
    """Run the stand-in and return its exit code."""
    parser = argparse.ArgumentParser()
    parser.add_argument("-Docx", required=True, type=Path)
    parser.add_argument("-Pdf", required=True, type=Path)
    parser.add_argument("-PidFile", required=True, type=Path)
    args = parser.parse_args()
    mode = os.environ["SONGSHEETS_TEST_FAKE_WORD"]
    if mode == "missing":
        sys.stderr.write("Word could not be started: stand-in\n")
        return 3
    args.PidFile.write_text(os.environ.get("SONGSHEETS_TEST_FAKE_WORD_PID", ""), encoding="ascii")
    if mode == "export":
        shutil.copyfile(os.environ["SONGSHEETS_TEST_FAKE_WORD_PDF"], args.Pdf)
    elif mode == "hang":
        time.sleep(600)
    elif mode != "nothing":
        sys.stderr.write(f"unknown mode {mode}\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

Create `tests/integration/test_render_word.py`:

```python
"""Tests for songsheets.render.word, with a stand-in for Word that never starts Word."""

from __future__ import annotations

import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from songsheets.render import word
from songsheets.render.errors import ProgramMissingError, RenderFailedError, RenderTimeoutError
from songsheets.render.word import WordHost, word_to_pdf
from tests.integration.render_helpers import (
    FAKE_WORD,
    KEYED_SAMPLE,
    SLEEPER,
    contained,
    wait_for_gone,
    wait_for_pid,
)

pytestmark = pytest.mark.xdist_group(name="render")

FAKE_PDF = b"%PDF-1.4\n% lorem ipsum stand-in\n"


@pytest.fixture
def host(monkeypatch: pytest.MonkeyPatch) -> WordHost:
    """The stand-in host: fake_word.py run by this Python, with python.exe as Word's name.

    The stray-Word fallback is switched off: the stand-in's processes never have
    ``/Automation`` in their command line, so the real fallback could only find nothing
    here, and the stub keeps a slow hang test from depending on what else runs on the
    machine. The fallback's rules are unit-tested in ``tests/unit/test_render_word.py``.
    """
    monkeypatch.setattr(word, "stray_pids", lambda before, after: [])
    return WordHost(command=(sys.executable, str(FAKE_WORD)), image_name="python.exe")


@pytest.fixture
def fake_word_process(tmp_path: Path) -> Iterator[int]:
    """Start a sleeping stand-in for WINWORD.EXE and yield its id.

    It runs in the test's own kill-on-close job (`contained`), not in the job `run_limited`
    makes, so only `word_to_pdf`'s own stopping can end it during the test.
    """
    pid_file = tmp_path / "fake-word.pid"
    args = [sys.executable, str(SLEEPER), "--seconds", "600", "--pid-file", str(pid_file)]
    with contained(args):
        yield wait_for_pid(pid_file)


def _out(tmp_path: Path) -> Path:
    """Make and return the output folder."""
    folder = tmp_path / "out"
    folder.mkdir()
    return folder


class TestWordToPdf:
    """Tests of word_to_pdf."""

    def test_the_exported_pdf_is_copied_out(
        self, tmp_path: Path, host: WordHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When Word exports, word_to_pdf should copy the PDF to the output folder.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        made = tmp_path / "made.pdf"
        made.write_bytes(FAKE_PDF)
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "export")
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD_PDF", str(made))
        out_dir = _out(tmp_path)

        # Act
        pdf = word_to_pdf(KEYED_SAMPLE, out_dir, host=host)

        # Assert
        assert pdf == out_dir / "lorem-sample-keyed.pdf"
        assert pdf.read_bytes() == FAKE_PDF

    def test_word_that_does_not_answer_is_stopped(
        self,
        tmp_path: Path,
        host: WordHost,
        fake_word_process: int,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """When Word hangs, word_to_pdf should stop at the limit and leave no Word running.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "hang")
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD_PID", str(fake_word_process))
        out_dir = _out(tmp_path)
        started = time.monotonic()

        # Act
        with pytest.raises(RenderTimeoutError, match="Microsoft Word did not finish within 3"):
            word_to_pdf(KEYED_SAMPLE, out_dir, host=host, timeout_s=3)

        # Assert
        assert time.monotonic() - started < 60
        assert wait_for_gone(fake_word_process)
        assert list(out_dir.iterdir()) == []

    def test_word_left_running_after_an_export_is_stopped(
        self,
        tmp_path: Path,
        host: WordHost,
        fake_word_process: int,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """When Word is still running after the export, word_to_pdf should stop it.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        made = tmp_path / "made.pdf"
        made.write_bytes(FAKE_PDF)
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "export")
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD_PDF", str(made))
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD_PID", str(fake_word_process))
        monkeypatch.setattr(word, "_WORD_QUIT_GRACE_S", 0.5)

        # Act
        word_to_pdf(KEYED_SAMPLE, _out(tmp_path), host=host)

        # Assert
        assert wait_for_gone(fake_word_process)

    def test_missing_word_is_reported(
        self, tmp_path: Path, host: WordHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When Word is not installed, word_to_pdf should raise ProgramMissingError.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "missing")

        # Act & Assert
        with pytest.raises(ProgramMissingError, match="Word is optional"):
            word_to_pdf(KEYED_SAMPLE, _out(tmp_path), host=host)

    def test_no_pdf_written_is_a_failure(
        self, tmp_path: Path, host: WordHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When Word exits 0 but writes no PDF, word_to_pdf should raise RenderFailedError.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "nothing")

        # Act & Assert
        with pytest.raises(RenderFailedError, match="wrote no PDF"):
            word_to_pdf(KEYED_SAMPLE, _out(tmp_path), host=host)

    def test_an_existing_target_is_refused_before_word_runs(
        self, tmp_path: Path, host: WordHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the target exists, word_to_pdf should raise FileExistsError and keep it.

        Function under test: :func:`songsheets.render.word.word_to_pdf`
        """
        # Arrange: "hang" would take ten minutes if the host were started.
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "hang")
        out_dir = _out(tmp_path)
        existing = out_dir / "lorem-sample-keyed.pdf"
        existing.write_bytes(b"lorem")

        # Act
        with pytest.raises(FileExistsError):
            word_to_pdf(KEYED_SAMPLE, out_dir, host=host)

        # Assert
        assert existing.read_bytes() == b"lorem"
```

- [x] **Step 3: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_render_word.py tests/integration/test_render_word.py -q --no-testmon`
Expected: FAIL at collection with `ModuleNotFoundError: No module named 'songsheets.render.word'`.

- [x] **Step 4: Write the PowerShell script**

Create `src/songsheets/render/word_export.ps1` (this is the script probed on 2026-12-08;
note `[ref]$false` in `Close` and `Quit`, which plain `0` does not satisfy):

```powershell
# Exports one .docx to PDF through a hidden Word, read-only. Run by songsheets.render.word,
# which gives it a time limit and stops the Word it started. Exit 3: Word is not installed
# (its COM class is not registered). Any other failure to start Word exits 1. Exit 4: Word
# was left running because it holds a document this run did not open, but "keep" could
# not be written to the pid file (WORD_KEPT_EXIT in word.py; the caller keeps Word).
# -ProgId exists so a test can ask for a class that is not registered, without Word.
#
# The pid file holds one of: "<id> <start time>" (or "<id>" when the start time cannot be
# read), naming the Word this run started; nothing, when no single Word can be named;
# "none", when New-Object failed and no new COM Word is running; or "keep" followed by
# what it held before, when Word holds a document this run did not open and was left
# running.
param(
    [Parameter(Mandatory = $true)][string]$Docx,
    [Parameter(Mandatory = $true)][string]$Pdf,
    [Parameter(Mandatory = $true)][string]$PidFile,
    [string]$ProgId = 'Word.Application'
)
$ErrorActionPreference = 'Stop'
$classNotRegistered = -2147221164  # 0x80040154 REGDB_E_CLASSNOTREG
$keptExit = 4
$before = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object Id)

# The Words that were not running at the start, have no window, and were started by COM
# (/Automation as a whole argument): the same rule as stray_pids in word.py, so a Word the
# user opens meanwhile is never counted.
function Get-NewComWord {
    $commandLines = @{}
    Get-CimInstance Win32_Process -Filter "Name='WINWORD.EXE'" -ErrorAction SilentlyContinue |
        ForEach-Object { $commandLines[[int]$_.ProcessId] = [string]$_.CommandLine }
    Get-Process WINWORD -ErrorAction SilentlyContinue | Where-Object {
        ($before -notcontains $_.Id) -and (-not $_.MainWindowTitle) -and
        ($commandLines[$_.Id] -match '(?i)(^|\s)/automation(\s|$)')
    }
}

try {
    $word = New-Object -ComObject $ProgId
} catch {
    $cause = $_.Exception
    $registered = $true
    while ($null -ne $cause) {
        if ($cause.HResult -eq $classNotRegistered) { $registered = $false }
        $cause = $cause.InnerException
    }
    [Console]::Error.WriteLine("Word could not be started: $($_.Exception.Message)")
    # "none" tells the caller that no Word was started, so it looks for none. Say so only
    # when no Word that was not running at the start is running at all (New-Object may
    # fail after starting one, and it may not yet show a window or its /Automation switch,
    # so those filters are not used here); otherwise, or when that cannot be told, leave
    # the file empty. A failure here must not change the exit code.
    $marker = ''
    try {
        $started = @(Get-Process WINWORD -ErrorAction SilentlyContinue |
            Where-Object { $before -notcontains $_.Id })
        if ($started.Count -eq 0) { $marker = 'none' }
    } catch { }
    try { Set-Content -LiteralPath $PidFile -Value $marker -Encoding ascii } catch { }
    if ($registered) { exit 1 }
    exit 3
}
# From here on the finally block always runs. $named is the id and start time of the
# Word this run started, or empty when it cannot be told from the rest: a Word is named
# only when it is the single new COM Word.
$named = ''
$doc = $null
$keepUnrecorded = $false
try {
    $candidates = @(Get-NewComWord)
    if ($candidates.Count -eq 1) {
        $named = [string]$candidates[0].Id
        # The start time lets the caller refuse a reused id; without it the id alone is used.
        try { $named += ' ' + $candidates[0].StartTime.ToFileTimeUtc() } catch { }
    }
    # Written before anything is opened, so the caller can stop that Word if anything below
    # hangs or fails. Empty when no single Word can be named: the caller then looks for it.
    Set-Content -LiteralPath $PidFile -Value $named -Encoding ascii
    $word.Visible = $false
    $word.DisplayAlerts = 0
    # FileName, ConfirmConversions, ReadOnly, AddToRecentFiles
    $doc = $word.Documents.Open($Docx, $false, $true, $false)
    try { $doc.ExportAsFixedFormat($Pdf, 17) } finally { $doc.Close([ref]$false); $doc = $null }
} finally {
    # $word is the Word New-Object started, always a new one, so quitting it closes only
    # ours, unless Office handed it a document the user opened meanwhile. So count the
    # documents that are not ours ($doc is still set if closing it failed).
    $others = $word.Documents.Count
    if ($null -ne $doc) { $others -= 1 }
    if ($others -le 0) {
        $word.Quit([ref]$false)
    } else {
        # The user's document must be seen and saved: show this Word and turn its alerts
        # back on (wdAlertsAll), each on its own so one failure does not skip the other.
        try { $word.Visible = $true } catch { }
        try { $word.DisplayAlerts = -1 } catch { }
        try {
            Set-Content -LiteralPath $PidFile -Value ("keep $named".Trim()) -Encoding ascii
        } catch {
            # Without "keep" the caller could stop this Word: say so by the exit code.
            $keepUnrecorded = $true
        }
        [Console]::Error.WriteLine(
            "Word holds $others document(s) this run did not open, so it was left running.")
    }
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($word)
    # An exit here replaces any error on its way out: keeping Word matters more.
    if ($keepUnrecorded) { exit $keptExit }
}
exit 0
```

The block above is the script as built after the deep review of 2026-12-09 and its
re-review (see the as-built note at the end of this task).

- [x] **Step 5: Write `word.py`**

Create `src/songsheets/render/word.py`:

```python
"""Word as an optional second opinion on a layout (decision D4), run with a time limit.

Word is driven through COM by ``word_export.ps1`` in Windows PowerShell. COM starts
WINWORD.EXE itself, outside the job object `run_limited` uses, so the job cannot stop it.
The Word ``New-Object`` returns is always a new one (a probe on 2026-12-08 found that it
does not attach to a Word started beforehand but starts another), so the script always
quits it when it is done, unless that Word holds a document this run did not open (Office
can hand a document the user opens to a running hidden Word): then it leaves it running,
makes it visible with its alerts back on so the document can be seen and saved, and
writes ``keep`` to its pid file (or exits `WORD_KEPT_EXIT` when it cannot), and nothing
here stops it.

Before it opens anything, the script also writes to that file the id and start time of
the Word it started, when it can name it: the single new, windowless Word with
``/Automation`` as a whole argument on its command line. `word_to_pdf` stops that process
if it still runs once the script has ended or been stopped (after a short grace, since
Word may still be quitting; none after a time limit), and only if its start time still
matches, so a reused id is never stopped. When ``New-Object`` itself failed and no new
windowless ``/Automation`` Word is running, the script writes ``none``, and nothing is
looked for; when one is, it leaves the file empty.

If the script left no id (Word hung inside ``New-Object``, the run was interrupted, or
it could not name exactly one Word because another program started a COM Word at the
same moment), the stray Word is looked for with the same rule: a candidate was not
running when the run began, has no window title, and has ``/Automation`` as a whole
argument. COM starts Word as ``WINWORD.EXE /Automation -Embedding``, a Word the user
opens has a window and no such switch, and one that ran before is left alone. A stray is
stopped only when the script did not get to run its ``finally`` (a time limit or an
interrupt, when our Word may be hung), and only when it is the one candidate. Several are
all left running, since another program may be automating Word at the same moment. Once
the script has finished, with any exit code, it has already quit or kept its own Word, so
a candidate is most likely another program's (or another render's) and is never stopped:
the candidates get the grace to end, and those still running are reported.

A Word of this run that may still be running is never silent: after a time limit its id
goes into the `RenderTimeoutError` (or, when it could not be looked for, the reason);
after a successful export a `WordLeftRunningWarning` is issued (the PDF is good, so it
is not an error); for a kept Word it asks the user to save their document and close
Word. Each Word stopped or not stopped is logged (``word-stopped``, ``word-not-stopped``).
Word automation hung three times on 2026-11-21 (spec section 6); a probe on 2026-12-08
showed a script error leaving Word running too.
"""

from __future__ import annotations

import enum
import logging
import re
import shutil
import time
import warnings
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from .errors import (
    ProgramMissingError,
    RenderFailedError,
    RenderTimeoutError,
    WordLeftRunningWarning,
)
from .process import (
    StopResult,
    copy_to_new_file,
    pid_alive,
    run_limited,
    stop_process,
    work_folder,
)
from .programs import POWERSHELL, find_program

__all__ = [
    "WORD",
    "WORD_KEPT_EXIT",
    "WORD_MISSING_EXIT",
    "WORD_SCRIPT",
    "WORD_TIMEOUT_S",
    "PidFile",
    "PidFileKind",
    "ProcessInfo",
    "WordHost",
    "default_word_host",
    "parse_process_list",
    "pick_stray",
    "read_pid_file",
    "stray_pids",
    "word_to_pdf",
]

WORD = "Microsoft Word"
WORD_TIMEOUT_S = 120.0
"""The prototype's limit (``Export-WordPdf.ps1``). An export took about 8 s on 2026-12-08."""
WORD_SCRIPT = Path(__file__).with_name("word_export.ps1")
WORD_MISSING_EXIT = 3
"""The script's exit code when Word cannot be started."""
WORD_KEPT_EXIT = 4
"""The script's exit code when it left Word running (it holds a document this run did not
open) but could not write ``keep`` to its pid file. Word is then kept, never stopped."""

_log = logging.getLogger("songsheets.render")
_WORD_HINT = "Word is optional (decision D4): render with LibreOffice, the default."
_WORD_QUIT_GRACE_S = 10.0
_LIST_TIMEOUT_S = 60.0
_IMAGE = re.compile(r"[A-Za-z0-9_]+\.exe", re.IGNORECASE)
_AUTOMATION = re.compile(r"(?i)(^|\s)/automation(\s|$)")
"""The switch COM puts on the command line of a Word it starts, as a whole argument in any
case, so a path such as ``/sites/Automation/`` does not match. ``word_export.ps1`` uses the
same pattern."""
_POLL_S = 0.2
_FROM_PID_FILE = "pid file"
_FROM_STRAY_SEARCH = "stray search"
_KEPT = "it holds a document this run did not open, so it was left running"
_UNTOLD = "it could not be told apart from a Word another program started"
_NOT_LISTED = "the Words running before it could not be listed, so it was not looked for"
_SEARCH_FAILED = "the search for it failed"
_MAY_STILL_RUN = frozenset({StopResult.FAILED, StopResult.START_UNKNOWN})
"""What `stop_process` returns when the Word it was asked about may still be running."""


@dataclass(frozen=True)
class ProcessInfo:
    """A running process: its window title (empty when hidden) and its command line.

    The command line is empty when Windows does not give it (another user's process).
    """

    title: str
    command_line: str


@dataclass(frozen=True)
class WordHost:
    """How Word is driven: the command that runs the export script, and Word's program name.

    The command is given ``-Docx``, ``-Pdf`` and ``-PidFile`` after its own arguments.
    Tests use a stand-in that never starts Word.
    """

    command: tuple[str, ...]
    image_name: str = "WINWORD.EXE"


def default_word_host() -> WordHost:
    """Return the host that runs ``word_export.ps1`` in Windows PowerShell."""
    powershell = find_program(POWERSHELL)
    return WordHost(
        command=(
            str(powershell),
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(WORD_SCRIPT),
        )
    )


class PidFileKind(enum.Enum):
    """What the script's pid file says about the Word it started."""

    NAMED = "named"
    """The id of the Word it started, and maybe that Word's start time."""
    UNNAMED = "unnamed"
    """Empty: no single new, windowless ``/Automation`` Word could be named."""
    NO_WORD = "none"
    """``New-Object`` failed, so no Word was started."""
    KEPT = "keep"
    """Word holds a document this run did not open, so the script left it running."""


@dataclass(frozen=True)
class PidFile:
    """What the script wrote to its pid file.

    ``pid`` and ``created`` (the start time as a UTC FILETIME) are given only when known,
    for `PidFileKind.NAMED` and `PidFileKind.KEPT`.
    """

    kind: PidFileKind
    pid: int | None = None
    created: int | None = None


def read_pid_file(path: Path) -> PidFile | None:
    """Return what the script's pid file says; None when the file is missing or damaged.

    The file holds ``<id>`` or ``<id> <start time>``, nothing, ``none``, or ``keep``
    followed by what the file held before (an id and start time, or nothing).
    """
    try:
        words = path.read_text(encoding="ascii").split()
    except (FileNotFoundError, UnicodeDecodeError):
        return None
    if not words:
        return PidFile(PidFileKind.UNNAMED)
    if words == [PidFileKind.NO_WORD.value]:
        return PidFile(PidFileKind.NO_WORD)
    kind = PidFileKind.NAMED
    if words[0] == PidFileKind.KEPT.value:
        kind = PidFileKind.KEPT
        words = words[1:]
    if len(words) > 2 or (kind is PidFileKind.NAMED and not words):
        return None
    if not all(part.isdigit() for part in words):
        return None
    pid = int(words[0]) if words else None
    created = int(words[1]) if len(words) > 1 else None
    return PidFile(kind, pid, created)


def parse_process_list(text: str) -> dict[int, ProcessInfo]:
    """Return process id to title and command line from ``<id><TAB><title><TAB><command line>``.

    A missing title or command line reads as empty.
    """
    processes: dict[int, ProcessInfo] = {}
    for line in text.splitlines():
        pid, _, rest = line.partition("\t")
        title, _, command_line = rest.partition("\t")
        if pid.strip().isdigit():
            processes[int(pid)] = ProcessInfo(title.strip(), command_line.strip())
    return processes


def stray_pids(before: Mapping[int, ProcessInfo], after: Mapping[int, ProcessInfo]) -> list[int]:
    """Return the ids in ``after`` that may be a Word this run's COM call started, sorted.

    Each was not in ``before``, has no window title, and has ``/Automation`` (any case) as a
    whole argument in its command line.
    """
    return sorted(
        pid
        for pid, info in after.items()
        if pid not in before and not info.title and _AUTOMATION.search(info.command_line)
    )


def pick_stray(candidates: Sequence[int]) -> int | None:
    """Return the one candidate to stop; None when there are none or more than one.

    With more than one, another program may be automating Word at the same moment, and
    stopping its Word would be worse than leaving ours, so none is stopped.
    """
    return candidates[0] if len(candidates) == 1 else None


def _running(image_name: str) -> dict[int, ProcessInfo]:
    """Return id to title and command line of every running process named ``image_name``."""
    if not _IMAGE.fullmatch(image_name):
        raise ValueError(f"not a program file name: {image_name!r}")
    name = image_name[: -len(".exe")]
    # One call: command lines from CIM by id, then one line per process from Get-Process.
    # The WQL filter is in single quotes, with its own quotes doubled, so that no double
    # quote has to pass through the command line.
    script = (
        "$commandLines = @{}; "
        f"Get-CimInstance Win32_Process -Filter 'Name=''{image_name}''' "
        "-ErrorAction SilentlyContinue | "
        "ForEach-Object { $commandLines[[int]$_.ProcessId] = $_.CommandLine }; "
        f"Get-Process -Name {name} -ErrorAction SilentlyContinue | "
        "ForEach-Object { [string]$_.Id + [char]9 + $_.MainWindowTitle + [char]9 + "
        "$commandLines[$_.Id] }; exit 0"
    )
    finished = run_limited(
        POWERSHELL.name,
        [str(find_program(POWERSHELL)), "-NoProfile", "-NonInteractive", "-Command", script],
        timeout_s=_LIST_TIMEOUT_S,
    )
    return parse_process_list(finished.stdout)


@dataclass(frozen=True)
class _LeftRunning:
    """Words this run may have left running: their ids (empty when not known), and why.

    ``kept`` is True when the script left Word running on purpose (it holds a document
    this run did not open).
    """

    pids: tuple[int, ...]
    reason: str
    kept: bool = False


def _stop_one(
    pid: int, image_name: str, *, grace_s: float, created: int | None, source: str
) -> str | None:
    """Stop one Word of this run and log what happened (``word-stopped``/``word-not-stopped``).

    ``source`` says how the id was found. Return why it may still be running, or None when
    it is not: stopped, ended, or its id now belongs to another process.
    """
    result = stop_process(pid, image_name, grace_s=grace_s, created=created)
    if result is StopResult.STOPPED:
        _log.info("word-stopped", extra={"pid": pid, "source": source})
        return None
    reason = str(result.value)
    extra = {"pid": pid, "source": source, "reason": reason}
    if result in _MAY_STILL_RUN:
        _log.warning("word-not-stopped", extra=extra)
        return reason
    _log.info("word-not-stopped", extra=extra)
    return None


def _still_running(pids: Sequence[int], seconds: float) -> tuple[int, ...]:
    """Return those of ``pids`` still running after waiting up to ``seconds`` for them to end."""
    deadline = time.monotonic() + seconds
    while True:
        alive = tuple(pid for pid in pids if pid_alive(pid))
        if not alive or time.monotonic() >= deadline:
            return alive
        time.sleep(_POLL_S)


def _stop_word(
    pid_file: Path,
    before: Mapping[int, ProcessInfo] | None,
    image_name: str,
    *,
    timed_out: bool,
    script_finished: bool,
    kept: bool = False,
) -> _LeftRunning | None:
    """Stop the Word this run started, if it still runs (see the module docstring).

    ``script_finished`` is False only after a time limit or an interrupt, when the script
    may not have run its ``finally``. Only then is a stray the search finds stopped: once
    the script has finished, it has quit or kept its own Word, so a candidate is waited for
    and reported, never stopped. ``kept`` is True when the script exited with
    `WORD_KEPT_EXIT`: Word is kept as for ``keep`` in the pid file. Return what may have
    been left running, or None; after a time limit that includes a Word that could not be
    looked for. Never raises an `Exception`: this runs while another error may be on its
    way out, and a failure to look for a stray must not replace it.
    """
    try:
        written = read_pid_file(pid_file)
    except OSError as error:
        _log.warning("word-pid-file-unreadable", extra={"error": repr(error)})
        written = None  # unknown, like a missing file
    # After a time limit or an interrupt the script was stopped before it could Quit, and
    # Word will not quit by itself, so waiting for it would only delay the stop.
    grace_s = 0.0 if (timed_out or not script_finished) else _WORD_QUIT_GRACE_S
    if kept or (written is not None and written.kind is PidFileKind.KEPT):
        pid = None if written is None else written.pid
        _log.warning(
            "word-not-stopped",
            extra={"pid": pid, "source": _FROM_PID_FILE, "reason": _KEPT},
        )
        return _LeftRunning(() if pid is None else (pid,), _KEPT, kept=True)
    if written is not None and written.kind is PidFileKind.NO_WORD:
        return None  # New-Object failed: no Word was started, so none is looked for
    if written is not None and written.pid is not None:
        reason = _stop_one(
            written.pid,
            image_name,
            grace_s=grace_s,
            created=written.created,
            source=_FROM_PID_FILE,
        )
        return None if reason is None else _LeftRunning((written.pid,), reason)
    # No file, a damaged one, or an empty one (the script could name no single Word).
    if before is None:
        # No list of the Words that ran before: a stray cannot be told. A Word of ours
        # that the script did not get to quit may still run, so say so.
        return None if script_finished else _LeftRunning((), _NOT_LISTED)
    try:
        candidates = stray_pids(before, _running(image_name))
        # Once the script has finished, its own Word was quit (or kept) and has usually
        # ended, so a lone candidate is most likely another program's or another run's.
        stray = None if script_finished else pick_stray(candidates)
        if stray is not None:
            reason = _stop_one(
                stray, image_name, grace_s=grace_s, created=None, source=_FROM_STRAY_SEARCH
            )
            return None if reason is None else _LeftRunning((stray,), reason)
        # Ours, if among them, was quit by the script and may still be ending.
        left = _still_running(candidates, grace_s)
    except Exception as error:
        _log.warning(
            "word-stray-search-failed", extra={"image_name": image_name, "error": repr(error)}
        )
        return None if script_finished else _LeftRunning((), _SEARCH_FAILED)
    for pid in left:
        _log.warning(
            "word-not-stopped",
            extra={"pid": pid, "source": _FROM_STRAY_SEARCH, "reason": _UNTOLD},
        )
    return _LeftRunning(left, _UNTOLD) if left else None


def _note_left_running(error: RenderFailedError, left: _LeftRunning | None) -> None:
    """Add a note to ``error`` naming the Word this run may have left running, if any."""
    if left is not None:
        warning = WordLeftRunningWarning(left.pids, left.reason, kept=left.kept)
        error.add_note(str(warning))


def word_to_pdf(
    docx: Path,
    out_dir: Path,
    *,
    timeout_s: float = WORD_TIMEOUT_S,
    host: WordHost | None = None,
) -> Path:
    """Export ``docx`` to PDF with Word and return ``out_dir / <docx stem>.pdf``.

    Word opens a copy, read-only, in a temporary folder. Raises `FileExistsError` when the
    target exists (before Word runs), `ProgramMissingError` when Word is not installed,
    `RenderTimeoutError`, or `RenderFailedError`. The script quits the Word it started;
    on every path (success, failure, time limit, or an exception such as a keyboard
    interrupt) that Word is then stopped if it still runs and its id and start time are
    known from the script's pid file. When the script named no Word, the new hidden
    ``/Automation`` Words are looked for. That search cannot tell this run's Word from one
    that another program started through COM during the same run, so a candidate is
    stopped only after a time limit or an interrupt (the script did not reach its
    ``finally``), and `pick_stray` requires exactly one; with several, or once the script
    has finished, none is stopped and those still running are reported. A Word that holds a
    document this run did not open is never stopped. A Word of this run that may still be
    running is named in the `RenderTimeoutError` after a time limit, in a note on the
    `RenderFailedError` after a script failure, and in a `WordLeftRunningWarning` after a
    successful export.
    """
    if not docx.is_file():
        raise FileNotFoundError(f"{docx} does not exist")
    if not out_dir.is_dir():
        raise NotADirectoryError(f"{out_dir} is not a folder")
    target = out_dir / f"{docx.stem}.pdf"
    if target.exists():
        raise FileExistsError(f"{target} already exists; render never replaces a file")
    word_host = default_word_host() if host is None else host
    try:
        before: dict[int, ProcessInfo] | None = _running(word_host.image_name)
    except Exception as error:
        _log.warning(
            "word-list-failed", extra={"image_name": word_host.image_name, "error": repr(error)}
        )
        before = None  # unknown: no stray search later, but the export still runs
    # A work folder Windows still holds once the PDF is copied out is logged, not raised.
    with work_folder(quiet_removal=True) as work:
        copy = work / f"input{docx.suffix.lower()}"
        shutil.copyfile(docx, copy)
        pdf = work / "output.pdf"
        pid_file = work / "word.pid"
        timeout: RenderTimeoutError | None = None
        failure: RenderFailedError | None = None
        kept_exit: RenderFailedError | None = None
        # Stays False after a time limit or an interrupt: the script may not have run its
        # finally, so a hung Word of ours may be left and a lone stray may be stopped.
        script_finished = False
        try:
            run_limited(
                WORD,
                [
                    *word_host.command,
                    "-Docx",
                    str(copy),
                    "-Pdf",
                    str(pdf),
                    "-PidFile",
                    str(pid_file),
                ],
                timeout_s=timeout_s,
            )
            script_finished = True
        except RenderTimeoutError as error:
            timeout = error  # raised below, once Word is stopped and what was left is known
        except RenderFailedError as error:
            script_finished = True  # it ended by itself (or never started)
            if error.exit_code == WORD_MISSING_EXIT:
                raise ProgramMissingError(
                    WORD, ["the Word.Application COM class"], _WORD_HINT
                ) from error
            if error.exit_code != WORD_KEPT_EXIT:
                failure = error  # raised below, once what was left running is known
            else:
                kept_exit = error  # Word was kept; the PDF may still be good (checked below)
        finally:
            left = _stop_word(
                pid_file,
                before,
                word_host.image_name,
                timed_out=timeout is not None,
                script_finished=script_finished,
                kept=kept_exit is not None,
            )
        if timeout is not None:
            if left is not None:
                raise RenderTimeoutError(
                    timeout.program,
                    timeout.seconds,
                    left_running=left.pids,
                    left_reason=left.reason,
                    kept=left.kept,
                ) from timeout
            raise timeout
        if failure is not None:
            _note_left_running(failure, left)
            raise failure
        if not pdf.is_file() or not pdf.read_bytes().startswith(b"%PDF-"):
            if kept_exit is not None:
                _note_left_running(kept_exit, left)
                raise kept_exit
            raise RenderFailedError(WORD, 0, f"wrote no PDF for {docx.name}")
        copy_to_new_file(pdf, target)
    if left is not None:
        warnings.warn(WordLeftRunningWarning(left.pids, left.reason, kept=left.kept), stacklevel=2)
    return target
```

The block above is the code as built after the deep review of 2026-12-09 and its
re-review (see the as-built note at the end of this task); `ruff format` leaves it as it
is.

Add to `src/songsheets/render/__init__.py`:

```python
from .word import WORD_TIMEOUT_S, WordHost, default_word_host, word_to_pdf
```

and add `"WORD_TIMEOUT_S"`, `"WordHost"`, `"default_word_host"` and `"word_to_pdf"` to
`__all__`, keeping it sorted.

- [x] **Step 6: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_render_word.py tests/integration/test_render_word.py -q --no-testmon`
Expected: PASS (24 tests).

- [x] **Step 7: Run the real script once by hand (only on a machine with Word)**

Word is optional and not in CI, so this is a manual check, not a test. Skip it, and say so
in the task report, when `reg query HKCR\Word.Application\CurVer` finds nothing. Otherwise
run, from the repository root:

```bash
uv run python -c "import pathlib, tempfile; from songsheets.render import word_to_pdf; d = pathlib.Path(tempfile.mkdtemp()); print(word_to_pdf(pathlib.Path('tests/fixtures/lorem-sample-keyed.docx'), d))"
```

Expected: it prints a path ending in `lorem-sample-keyed.pdf` in about 10 s, and
`powershell -NoProfile -Command "Get-Process WINWORD -ErrorAction SilentlyContinue"`
lists no Word process that was not running before. Delete the printed folder afterward.

- [x] **Step 8: Run the checks**

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness/test_pure_imports.py -q --no-testmon
```

Expected: all pass.

- [x] **Step 9: Commit**

```bash
git add src/songsheets/render/word.py src/songsheets/render/word_export.ps1 src/songsheets/render/__init__.py tests/integration/stand_ins/fake_word.py tests/unit/test_render_word.py tests/integration/test_render_word.py
```

```bash
git commit -m "feat(render): export with Word as an optional second opinion, with a time limit"
```

> **As built (`2fbabfa`):** diverged — `word_export.ps1` names only the single new, windowless `/Automation` Word in the pid file (an empty file when it cannot name exactly one), opens its try/finally right after `New-Object` and writes the pid file inside it, calls `Quit` only on the Word it started, exits `WORD_MISSING_EXIT` only for REGDB_E_CLASSNOTREG (other `New-Object` failures exit 1, so `RenderFailedError`), and takes an optional `-ProgId` (default `Word.Application`, for a test); `word.py` runs the exactly-one stray search whenever the pid file is missing, empty or unreadable (not only after a time limit), never lets a cleanup or listing error replace the original error (logged instead), uses grace 0 after a time limit, and goes on exporting when the first process listing fails; stand-in modes `fail` and `hang-early` and tests for these paths; reason: task review (the plan code could name and stop a Word the user opened during the run, or leave a COM Word running), controller ruling under the user rules never to stop a program the plan did not start and that nothing leaks. Deep review (`ca43343`, `54b0815`; the Step 4 and Step 5 code blocks above are now the code as built): `word_export.ps1` always quits the Word `New-Object` created (the "exactly one new Word" gate on `Quit` is gone), unless that Word still holds a document this run did not open, counted in its `finally` after closing ours (one less if closing ours failed); then it leaves Word running and writes `keep` plus what the pid file held; it writes `none` when `New-Object` failed, and `<id> <start time>` (`StartTime.ToFileTimeUtc()`) when it names a Word, still only the single new windowless one, with `/Automation` now matched as a whole argument (`(?i)(^|\s)/automation(\s|$)`), as in `stray_pids`; `read_pid_file` returns a `PidFile` (`PidFileKind` NAMED, UNNAMED, NO_WORD, KEPT; the comma-separated list of ids is gone and reads as damaged); `word.py` stops nothing and searches nothing for `keep` and `none`, stops a named Word through `stop_process` with its start time, gives a single stray the grace when the script was not stopped, and waits the grace for several strays before reporting those still running; each Word is logged as `word-stopped` (pid, source `pid file` or `stray search`) or `word-not-stopped` (pid, source, reason; warning level when it may still run, info when it ended or its id moved on), replacing `word-strays-left`; after a successful export a Word that may still run (kept, several strays, or one Windows refused to stop) raises no error but issues a `WordLeftRunningWarning` (new in `errors.py`, exported by `render`), since the PDF is good and the module had no other way to tell its caller; after a time limit its ids still go into the `RenderTimeoutError`; the stand-in writes `none` in `missing` mode; the hang test sets a 120 s grace and must return in under 60 s; new unit tests (`tests/unit/test_render_word.py`) drive `word_to_pdf` with `run_limited`, the listing and `stop_process` stubbed; reason: deep review part A Important 1 and 3, Minor 1, 2, 3, 4, 7 and 8, the coordinator's decisions of 2026-12-09. Re-review (`4867dfb`, `1388817`; the Step 4 and Step 5 code blocks above are again the code as built): `_stop_word` takes `script_finished` (False only after a time limit or an interrupt) and stops a stray from the search only then; once the script has finished, with any exit code, the candidates get the grace and those still running are reported (a `WordLeftRunningWarning` on success, a note on the `RenderFailedError` after a script failure, logs), never stopped, since the script has already quit or kept its own Word and a lone candidate is most likely another program's or another render's; the integration test `test_a_single_stray_is_stopped_when_the_pid_file_is_empty` became `test_a_single_stray_is_left_running_when_the_script_finished_with_an_empty_pid_file`; `word_to_pdf` uses `work_folder(quiet_removal=True)`, so a work folder Windows holds after the PDF is written is logged (`work-folder-left`), not raised; in the keep branch the script sets `$word.Visible = $true` and `$word.DisplayAlerts = -1`, each in its own try/catch, and exits 4 (`WORD_KEPT_EXIT`, new in `word.py`) when writing `keep` fails, which `word_to_pdf` treats as kept (never stopped; the PDF is returned with a warning when good, else the exit-4 `RenderFailedError` is raised); in its `New-Object` catch the script writes `none` only when no new windowless `/Automation` Word is running (the rule is now one function, `Get-NewComWord`, used in both places), else an empty file; `WordLeftRunningWarning` takes `kept`, whose message tells the user a document of theirs is open in a Word window started for a conversion and to save it and close Word, with no Task Manager advice (kept only for a Word that may be hung); `RenderTimeoutError` takes `left_reason`, so after a time limit a failed first listing or a failed stray search still says a Word may have been left running; `find_program` refuses a `SONGSHEETS_SOFFICE` or `SONGSHEETS_GHOSTSCRIPT` value that is not an absolute path (Task 1); new unit tests for each; reason: re-review of the deep review fixes, 2026-12-09.
>
> **As built (re-review fixes):** diverged — `_stop_word` gives no grace after an interrupt either (`grace_s` is 0 unless the script finished), since the script was killed and Word will not quit by itself; in its `New-Object` catch `word_export.ps1` now writes `none` only when a plain `Get-Process WINWORD` listing shows no Word that was not in `$before` (the window and command-line filters of `Get-NewComWord` no longer apply to that one decision; it cannot be tested without Word, so the integration test is for the owner to run); `RenderTimeoutError` takes `kept`, and after a time limit `word_to_pdf` passes `kept` and the reason through, so a kept Word gets the save-and-close message and a named Word the reason it was left, and the "could not be told apart ... Task Manager" wording appears only when that is the reason; on a script failure (exit 1) or a kept Word with no PDF, the Word left running is added to the `RenderFailedError` with `add_note` (the text of `WordLeftRunningWarning`) before it is raised; the tests changed accordingly; reason: re-review of the Word-stopping fixes, 2026-12-09.

---

### Task 7: `render()`, one call for PDF, page count, positions and images

`render` joins the pieces for its callers (`check --against`, `sheets build`, `fit`).
It converts with LibreOffice by default or with Word when asked (`Engine.WORD`), counts the
pages, reads the character positions, and, only when `image_dpi` is given, writes page
images. It checks that the text output has as many pages as the page tree; a difference
fails loudly rather than shifting every later page's characters onto the wrong page.

**Files:**

- Modify: `src/songsheets/render/__init__.py` (`Engine`, `Rendering`, `render`)
- Modify (shared): `README.md`
- Test: `tests/integration/test_render.py`

**Interfaces:**

- Consumes: everything above.
- Produces, in `songsheets.render`:
  - `class Engine(enum.Enum)`: `LIBREOFFICE = "LibreOffice"`, `WORD = "Microsoft Word"`
  - `@dataclass(frozen=True) class Rendering`: `pdf: Path`, `page_count: int`, `pages: tuple[Page, ...]`, `images: tuple[Path, ...]`
  - `def render(docx: Path, out_dir: Path, *, engine: Engine = Engine.LIBREOFFICE, image_dpi: int | None = None, profile: LibreOfficeProfile | None = None, word_host: WordHost | None = None) -> Rendering`

- [x] **Step 1: Write the failing tests**

Create `tests/integration/test_render.py`:

```python
"""Tests for songsheets.render.render: PDF, page count, positions and images in one call."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

import songsheets.render as render_package
from songsheets.render import (
    Engine,
    LibreOfficeProfile,
    RenderFailedError,
    WordHost,
    convert,
    libreoffice_profile,
    render,
)
from tests.integration.render_helpers import FAKE_WORD, KEYED_SAMPLE

pytestmark = pytest.mark.xdist_group(name="render")


@pytest.fixture(scope="module")
def profile() -> Iterator[LibreOfficeProfile]:
    """One warm LibreOffice profile for the module."""
    with libreoffice_profile() as shared:
        yield shared


def _out(tmp_path: Path, name: str = "out") -> Path:
    """Make and return an output folder."""
    folder = tmp_path / name
    folder.mkdir()
    return folder


class TestRender:
    """Tests of render."""

    def test_the_sample_renders_to_one_page_of_text(
        self, tmp_path: Path, profile: LibreOfficeProfile
    ) -> None:
        """When the keyed sample is rendered, render should give one page with its text.

        Function under test: :func:`songsheets.render.render`
        """
        # Arrange
        out_dir = _out(tmp_path)

        # Act
        rendering = render(KEYED_SAMPLE, out_dir, profile=profile)

        # Assert
        assert rendering.pdf == out_dir / "lorem-sample-keyed.pdf"
        assert rendering.page_count == 1
        assert [page.number for page in rendering.pages] == [1]
        assert "Lorem" in "".join(char.text for char in rendering.pages[0].chars)
        assert rendering.images == ()
        assert sorted(path.name for path in out_dir.iterdir()) == ["lorem-sample-keyed.pdf"]

    def test_images_are_written_when_asked(
        self, tmp_path: Path, profile: LibreOfficeProfile
    ) -> None:
        """When image_dpi is given, render should write one image per page.

        Function under test: :func:`songsheets.render.render`
        """
        # Arrange
        out_dir = _out(tmp_path)

        # Act
        rendering = render(KEYED_SAMPLE, out_dir, image_dpi=20, profile=profile)

        # Assert
        assert rendering.images == (out_dir / "lorem-sample-keyed-1.png",)
        assert rendering.images[0].is_file()

    def test_word_can_be_asked_for(
        self, tmp_path: Path, profile: LibreOfficeProfile, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When engine is WORD, render should use the Word host's PDF.

        Function under test: :func:`songsheets.render.render`
        """
        # Arrange: the stand-in "exports" a PDF LibreOffice made, so Ghostscript can read it.
        made = convert(KEYED_SAMPLE, _out(tmp_path, "made"), "pdf", profile=profile)
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD", "export")
        monkeypatch.setenv("SONGSHEETS_TEST_FAKE_WORD_PDF", str(made))
        host = WordHost(command=(sys.executable, str(FAKE_WORD)), image_name="python.exe")

        # Act
        rendering = render(KEYED_SAMPLE, _out(tmp_path), engine=Engine.WORD, word_host=host)

        # Assert
        assert rendering.page_count == 1
        assert rendering.pdf.read_bytes() == made.read_bytes()

    def test_page_counts_that_disagree_are_a_failure(
        self, tmp_path: Path, profile: LibreOfficeProfile, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the page tree and the text pages disagree, render should raise.

        Function under test: :func:`songsheets.render.render`
        """
        # Arrange
        monkeypatch.setattr(render_package, "page_count", lambda pdf, **_: 2)

        # Act & Assert
        with pytest.raises(RenderFailedError, match="2 pages"):
            render(KEYED_SAMPLE, _out(tmp_path), profile=profile)
```

- [x] **Step 2: Run the tests to verify they fail**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/integration/test_render.py -q --no-testmon`
Expected: FAIL at collection with `ImportError: cannot import name 'Engine' from 'songsheets.render'`.

- [x] **Step 3: Write `render()`**

Replace `src/songsheets/render/__init__.py` with its final form:

```python
"""Run LibreOffice, Ghostscript and (when asked) Word on a ``.docx``.

The results are a PDF, a page count, page images and the position of every character
(spec section 4.2). Every program runs in its own process, inside a Windows job object
that ends it and everything it started when its time limit passes or this process ends,
and works in a temporary folder that is removed afterward. Nothing is written next to the
input file, and no existing file is replaced. LibreOffice is the reference renderer
(decision D4); Word is an optional second opinion.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from pathlib import Path

from .errors import ProgramMissingError, RenderError, RenderFailedError, RenderTimeoutError
from .ghostscript import GHOSTSCRIPT_TIMEOUT_S, characters, page_count, page_images
from .libreoffice import LIBREOFFICE_TIMEOUT_S, LibreOfficeProfile, convert, libreoffice_profile
from .positions import Char, Page
from .programs import GHOSTSCRIPT, LIBREOFFICE, POWERSHELL, Program, find_program
from .word import WORD_TIMEOUT_S, WordHost, default_word_host, word_to_pdf

__all__ = [
    "GHOSTSCRIPT",
    "GHOSTSCRIPT_TIMEOUT_S",
    "LIBREOFFICE",
    "LIBREOFFICE_TIMEOUT_S",
    "POWERSHELL",
    "WORD_TIMEOUT_S",
    "Char",
    "Engine",
    "LibreOfficeProfile",
    "Page",
    "Program",
    "ProgramMissingError",
    "RenderError",
    "RenderFailedError",
    "RenderTimeoutError",
    "Rendering",
    "WordHost",
    "characters",
    "convert",
    "default_word_host",
    "find_program",
    "libreoffice_profile",
    "page_count",
    "page_images",
    "render",
    "word_to_pdf",
]


class Engine(enum.Enum):
    """Which program turns the ``.docx`` into a PDF (decision D4)."""

    LIBREOFFICE = "LibreOffice"
    WORD = "Microsoft Word"


@dataclass(frozen=True)
class Rendering:
    """What `render` made: the PDF, its page count, its characters, and any page images."""

    pdf: Path
    page_count: int
    pages: tuple[Page, ...]
    images: tuple[Path, ...]


def render(
    docx: Path,
    out_dir: Path,
    *,
    engine: Engine = Engine.LIBREOFFICE,
    image_dpi: int | None = None,
    profile: LibreOfficeProfile | None = None,
    word_host: WordHost | None = None,
) -> Rendering:
    """Render ``docx`` into ``out_dir``: the PDF, its pages and characters, and maybe images.

    ``out_dir`` gets ``<stem>.pdf`` and, when ``image_dpi`` is given, ``<stem>-<n>.png``;
    no existing file is replaced. ``profile`` is used by LibreOffice, ``word_host`` by
    Word. Raises `RenderFailedError` when the page count and the pages of text disagree.
    """
    if engine is Engine.LIBREOFFICE:
        pdf = convert(docx, out_dir, "pdf", profile=profile)
    else:
        pdf = word_to_pdf(docx, out_dir, host=word_host)
    count = page_count(pdf)
    pages = characters(pdf)
    if len(pages) != count:
        raise RenderFailedError(
            GHOSTSCRIPT.name,
            None,
            f"{pdf.name} has {count} pages but text was read from {len(pages)}",
        )
    images = () if image_dpi is None else page_images(pdf, out_dir, dpi=image_dpi)
    return Rendering(pdf, count, pages, images)
```

`render` looks up `page_count` in this module's namespace at call time, which is what the
mismatch test replaces; keep the call unqualified.

- [x] **Step 4: Run the tests to verify they pass**

Run: `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/integration/test_render.py -q --no-testmon`
Expected: PASS (4 tests).

- [x] **Step 5: Run the checks**

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run lint-imports
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness/ -q --no-testmon
```

Expected: all pass.

- [x] **Step 6: Add the README section (shared file; may conflict with sibling plans)**

In `README.md`, add this subsection at the **end** of the `## Development` section: after
the paragraph that ends "not from inside the Claude desktop app." and directly before
`## Converting the existing Songs folder to ChordPro`. (Not after the "runs on Windows
only." paragraph: a heading there would put the `uv sync` block, the gate line and the
local-settings table under "Rendering".) If a sibling plan has already added its own
subsection at the end of that section, add this one after it.

```markdown
### Rendering

`songsheets.render` runs LibreOffice and Ghostscript to turn a `.docx` into a PDF, a page
count, page images and the position of every character. Each program runs with a time
limit, in a Windows job object, so nothing it starts is left running. It finds them in
this order:

| Program | First, if set | Then |
|---|---|---|
| LibreOffice (`soffice.com`) | `SONGSHEETS_SOFFICE`, the full path | `PATH`, then `C:\Program Files\LibreOffice\program` |
| Ghostscript (`gswin64c.exe`) | `SONGSHEETS_GHOSTSCRIPT`, the full path | `PATH`, then the newest `C:\Program Files\gs\gs*\bin` |

Word is optional: `render` can use it for a second look at a layout, but no command needs
it. Rendering tests start real programs and fail, never skip, when one is missing.
```

Then run `uv run pre-commit run markdownlint-cli2 --files README.md` and fix anything it
reports.

- [x] **Step 7: Commit**

```bash
git add src/songsheets/render/__init__.py tests/integration/test_render.py README.md
```

```bash
git commit -m "feat(render): render a .docx to PDF, page count, positions and images in one call"
```

> **As built (`cc4cadd`):** diverged — `render()` removes the PDF it wrote when a later step (`page_count`, `characters`, the agreement guard or `page_images`) fails, then re-raises (docstring says so); extra test: rendering twice into one folder raises `FileExistsError` and leaves the first result untouched; the mismatch test also checks that `out_dir` is left empty; the code was written by an implementer cut off by a usage limit and committed unchanged by a second one after checking it against the brief (the guard test was shown failing by a temporary mutation); reason: task review minor (controller ruling, consistent with `page_images` rolling back its own images). Deep review (`5f4c606`, `3b65cb6`): `render()` checks `image_dpi` (with `check_image_dpi`) before converting, and a PDF it cannot remove after a later failure is logged as `pdf-left` while the original error is raised; two tests got explicit Act and Assert sections; reason: deep review part B Minor 9, 10 and 12.

---

## After the last task

- [x] **Run the whole gate once, by hand, without testmon**

```bash
uv run ruff format --check .
uv run ruff check .
uv run lint-imports
uv run mypy
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest --no-testmon -n auto -q -m "not local"
```

Expected: every command passes. The render tests run in one xdist worker (the `render`
group) and take a few minutes in all.

> **As run (`2508f1a`):** the first two runs were red (LibreOffice aborted with exit
> 0xC0000409 in several workers at once; one pid-file read hit `PermissionError`): the
> `render` group did not hold, because xdist 3.8 adds the `@group` suffix through
> `item._nodeid`, which pytest 9.2 no longer reads. Fixed in `e0cb38a` (a trylast
> `pytest_collection_modifyitems` in `tests/conftest.py` adds the suffix where missing) and
> `2508f1a` (`wait_for_pid` also waits out `PermissionError`); the third run passed:
> `2019 passed`; ruff, mypy and lint-imports clean.

- [x] **Check that nothing was left behind**

```bash
powershell -NoProfile -Command "Get-Process soffice*,gswin64c,WINWORD -ErrorAction SilentlyContinue | Select-Object Id,ProcessName,StartTime"
powershell -NoProfile -Command 'Get-ChildItem $env:TEMP -Directory -Filter songsheets-render-*'
powershell -NoProfile -Command 'Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "python.exe" -and $_.CommandLine -like "*stand_ins*" } | Select-Object ProcessId,CommandLine'
```

(Single quotes: inside bash double quotes, `$env` would be expanded by bash to nothing
and PowerShell would list the wrong folder.)

Expected: no process started during the run, no `songsheets-render-*` folder, and no
stand-in (`sleeper.py`, `fake_word.py`) still running. A Word
process that was running before the run started is the user's; leave it.

## Notes for the next plans

- `check --against` gets characters, not lines. Group them into lines per page and per
  column itself: chars whose baselines are within a point or two of each other, with a
  superscript (smaller `size`, baseline up to about 5 pt higher) attached to the line
  below it. Column edges come from the document's `PageSetup` (`docx_io`), not a fixed
  306 pt. Bold is in the font name (`Arial-BoldMT`), not a flag.
- Ghostscript splits a word across spans at times (`Lor` then `em` in two spans), and
  the right edge of one character can sit a little past the left of the next. Compare
  left edges only.
- `fit` should hold one `libreoffice_profile()` for its whole loop: about 2.5 s per render
  instead of about 15 s.
- The `importers` plan converts `.doc` charts with `convert(doc, temp_dir, "docx")`, and
  reports `ProgramMissingError` for the folder and goes on (spec section 12.3).
- When Ghostscript or LibreOffice is upgraded on this machine, bump the versions in
  `.github/workflows/ci.yml` in the same commit (the comment there says so) and re-run the
  render tests: the 14.50 pt left edge and the three-page chart are measured values.

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 1 | `c4cfef6` | deep review (`1abda9a`): `find_program` no longer uses `shutil.which`, which on Windows searches the current folder first; it walks the absolute folders of `PATH` itself (relative and empty entries are ignored, one pair of quotes is stripped from an entry), `Program` has a new `install_first` field, and `POWERSHELL` sets it and looks in `%SystemRoot%\System32\WindowsPowerShell\v1.0` first; a quoted path in `SONGSHEETS_SOFFICE` or `SONGSHEETS_GHOSTSCRIPT` is accepted; reason: deep review part A Important 2 and Minor 11. Re-review (`1388817`): `find_program` refuses a `SONGSHEETS_SOFFICE` or `SONGSHEETS_GHOSTSCRIPT` value that is not an absolute path after one pair of quotes is stripped (`ProgramMissingError`, "which is not an absolute path"), since a relative one would be looked up from the current folder; `RenderTimeoutError` takes `left_reason` (a process may be left whose id is not known) and `WordLeftRunningWarning` takes `kept` (save the document and close Word, no Task Manager advice), both used by Task 6; new unit tests in `tests/unit/test_render_programs.py`; reason: re-review of the deep review fixes, 2026-12-09. |
| 2 | `db85cd8` | `render_helpers.stop_if_running` stops the stand-in through `terminate_process(pid, "python.exe")` instead of `pid_alive` + `os.kill`; `run_limited` drains output with a bounded wait on the failed-job and timeout paths (`_drain`); `work_folder` clears read-only files; `terminate_process` clamps a negative grace and logs `process-terminate-failed`; `contained` closes its job when `Popen` fails; extra tests for these and for `output_tail`, `copy_to_new_file` and `cwd`; reason: task review (the plan text could stop a reused process id, against the rule never to stop a program the plan did not start), controller ruling. Deep review (`ff3a38b`, `2cf19b3`): `work_folder` takes `quiet_removal` (a folder that will not go is logged as `work-folder-left` instead of raised) and `run_limited`'s docstring says a child that keeps the output pipes open makes the call wait until the time limit; `stop_if_running` also ignores a `PermissionError`, and the xdist group hook in `tests/conftest.py` raises `pytest.UsageError` when the suffix still is missing; reason: deep review part A Minor 5, 6, 9 and 10. Deep review (`dd8bf13`): new `stop_process(pid, image_name, *, grace_s=0.0, created=None) -> StopResult` says what it did (stopped, not running, ended, another program, another process, start time unknown, refused); `terminate_process` takes the same optional `created` (a UTC FILETIME, as PowerShell's `StartTime.ToFileTimeUtc()` gives it) and returns `stop_process(...) is StopResult.STOPPED`, so callers that pass no `created` behave as before; when `created` is given, `GetProcessTimes` on the opened handle must match or nothing is stopped; an ended process is reported as ended before its name is read (Windows no longer gives the name of an ended process); reason: deep review part A Minor 3, the coordinator's decisions of 2026-12-09. |
| 3 | `cd9372b` | `parse_txtwrite` is stricter than the plan text: the size pattern is `\d+(?:\.\d+)?`, and a `<span>` inside an open span, a `</span>` with no open span and a `</page>` inside an open span each raise `RenderFailedError` naming the line; extra tests for these and for the leading-only subset-prefix strip; `__all__` in `render/__init__.py` follows ruff RUF022 order (constants first) instead of plain alphabetical; reason: task review minors (controller ruling) and ruff. Deep review (`3b65cb6`): the `c` attribute is decoded as XML by `_decode` instead of `html.unescape` (the five named entities and numeric references; an unknown entity, a stray `&`, a code point of 0 or past U+10FFFF raise), and the two UTF-16 halves of a character outside the Basic Plane, which Ghostscript writes on two consecutive `<char>` lines, are joined into one `Char` (an unpaired half raises); the two y values of a `<char>` must be equal; new tests also pin the font reset at `</span>` and fractional sizes; reason: deep review part B Important 1, Minor 1 and 2. |
| 4 | `146b287` | `convert` raises `ValueError` when given a profile whose `libreoffice_profile()` block has ended (its folder is gone), before running anything; the docstrings of `LibreOfficeProfile` and `convert` say that waiting for a shared profile lock does not count toward `timeout_s` and that a failed work-folder removal after the copy leaves the target behind; extra tests: the silent no-output failure, a closed profile, a shared profile after a timeout, per-check messages for refused extensions; the module docstring first line lost its backticks (line length); reason: task review minors (controller ruling) and ruff. Deep review (`a5c81cf`): `convert` checks again, after taking a shared profile's lock, that the profile's folder still exists (`ValueError`, no program run), and uses `work_folder(quiet_removal=True)`, so a work folder that will not go is logged and the PDF is returned instead of raising; new unit tests (`tests/unit/test_render_libreoffice.py`) with a stubbed `run_limited` pin both and that conversions on one profile take turns; reason: deep review part B Minor 5 and 7, part A Minor 6. |
| 5 | `c085579` | `page_count` runs Ghostscript inside its own `work_folder()` with `temp_dir=` (the plan code had none, against the Global Constraint); `page_images` removes the images it already copied when a later copy fails, then re-raises, and raises `TypeError` for a non-int or bool `dpi`; `page_images` and `characters` pass the input as `str(pdf.resolve())`; extra tests for these and for a non-ASCII folder name (Ghostscript reads it); a test regex escapes its dot (`chart-2\.png`, ruff RUF043); reason: task review (the Global Constraint governs over the task code), controller ruling, and ruff. Deep review (`e4b6f9b`): `page_count` copies the PDF into its work folder as `in.pdf`, runs Ghostscript there (`cwd`) and permits only that relative name, so a `;` in the PDF's folder (or the temporary folder) no longer breaks it and `_postscript_string` is gone; a count of 0 is a `RenderFailedError`; `check_image_dpi` is split out of `page_images`; every work folder here uses `quiet_removal=True`; new stubbed unit tests (`tests/unit/test_render_ghostscript.py`) cover the temp folder, the exact image count and the 0-page case; reason: deep review part B Minor 2, 3, 4, 6 and 8, part A Minor 6. |
| 6 | `2fbabfa` | `word_export.ps1` names only the single new, windowless `/Automation` Word in the pid file (an empty file when it cannot name exactly one), opens its try/finally right after `New-Object` and writes the pid file inside it, calls `Quit` only on the Word it started, exits `WORD_MISSING_EXIT` only for REGDB_E_CLASSNOTREG (other `New-Object` failures exit 1, so `RenderFailedError`), and takes an optional `-ProgId` (default `Word.Application`, for a test); `word.py` runs the exactly-one stray search whenever the pid file is missing, empty or unreadable (not only after a time limit), never lets a cleanup or listing error replace the original error (logged instead), uses grace 0 after a time limit, and goes on exporting when the first process listing fails; stand-in modes `fail` and `hang-early` and tests for these paths; reason: task review (the plan code could name and stop a Word the user opened during the run, or leave a COM Word running), controller ruling under the user rules never to stop a program the plan did not start and that nothing leaks. Deep review (`ca43343`, `54b0815`; the Step 4 and Step 5 code blocks above are now the code as built): `word_export.ps1` always quits the Word `New-Object` created (the "exactly one new Word" gate on `Quit` is gone), unless that Word still holds a document this run did not open, counted in its `finally` after closing ours (one less if closing ours failed); then it leaves Word running and writes `keep` plus what the pid file held; it writes `none` when `New-Object` failed, and `<id> <start time>` (`StartTime.ToFileTimeUtc()`) when it names a Word, still only the single new windowless one, with `/Automation` now matched as a whole argument (`(?i)(^\|\s)/automation(\s\|$)`), as in `stray_pids`; `read_pid_file` returns a `PidFile` (`PidFileKind` NAMED, UNNAMED, NO_WORD, KEPT; the comma-separated list of ids is gone and reads as damaged); `word.py` stops nothing and searches nothing for `keep` and `none`, stops a named Word through `stop_process` with its start time, gives a single stray the grace when the script was not stopped, and waits the grace for several strays before reporting those still running; each Word is logged as `word-stopped` (pid, source `pid file` or `stray search`) or `word-not-stopped` (pid, source, reason; warning level when it may still run, info when it ended or its id moved on), replacing `word-strays-left`; after a successful export a Word that may still run (kept, several strays, or one Windows refused to stop) raises no error but issues a `WordLeftRunningWarning` (new in `errors.py`, exported by `render`), since the PDF is good and the module had no other way to tell its caller; after a time limit its ids still go into the `RenderTimeoutError`; the stand-in writes `none` in `missing` mode; the hang test sets a 120 s grace and must return in under 60 s; new unit tests (`tests/unit/test_render_word.py`) drive `word_to_pdf` with `run_limited`, the listing and `stop_process` stubbed; reason: deep review part A Important 1 and 3, Minor 1, 2, 3, 4, 7 and 8, the coordinator's decisions of 2026-12-09. Re-review (`4867dfb`, `1388817`; the Step 4 and Step 5 code blocks above are again the code as built): `_stop_word` takes `script_finished` (False only after a time limit or an interrupt) and stops a stray from the search only then; once the script has finished, with any exit code, the candidates get the grace and those still running are reported (a `WordLeftRunningWarning` on success, a note on the `RenderFailedError` after a script failure, logs), never stopped, since the script has already quit or kept its own Word and a lone candidate is most likely another program's or another render's; the integration test `test_a_single_stray_is_stopped_when_the_pid_file_is_empty` became `test_a_single_stray_is_left_running_when_the_script_finished_with_an_empty_pid_file`; `word_to_pdf` uses `work_folder(quiet_removal=True)`, so a work folder Windows holds after the PDF is written is logged (`work-folder-left`), not raised; in the keep branch the script sets `$word.Visible = $true` and `$word.DisplayAlerts = -1`, each in its own try/catch, and exits 4 (`WORD_KEPT_EXIT`, new in `word.py`) when writing `keep` fails, which `word_to_pdf` treats as kept (never stopped; the PDF is returned with a warning when good, else the exit-4 `RenderFailedError` is raised); in its `New-Object` catch the script writes `none` only when no new windowless `/Automation` Word is running (the rule is now one function, `Get-NewComWord`, used in both places), else an empty file; `WordLeftRunningWarning` takes `kept`, whose message tells the user a document of theirs is open in a Word window started for a conversion and to save it and close Word, with no Task Manager advice (kept only for a Word that may be hung); `RenderTimeoutError` takes `left_reason`, so after a time limit a failed first listing or a failed stray search still says a Word may have been left running; `find_program` refuses a `SONGSHEETS_SOFFICE` or `SONGSHEETS_GHOSTSCRIPT` value that is not an absolute path (Task 1); new unit tests for each; reason: re-review of the deep review fixes, 2026-12-09. |
| 7 | `cc4cadd` | `render()` removes the PDF it wrote when a later step (`page_count`, `characters`, the agreement guard or `page_images`) fails, then re-raises (docstring says so); extra test: rendering twice into one folder raises `FileExistsError` and leaves the first result untouched; the mismatch test also checks that `out_dir` is left empty; the code was written by an implementer cut off by a usage limit and committed unchanged by a second one after checking it against the brief (the guard test was shown failing by a temporary mutation); reason: task review minor (controller ruling, consistent with `page_images` rolling back its own images). Deep review (`5f4c606`, `3b65cb6`): `render()` checks `image_dpi` (with `check_image_dpi`) before converting, and a PDF it cannot remove after a later failure is logged as `pdf-left` while the original error is raised; two tests got explicit Act and Assert sections; reason: deep review part B Minor 9, 10 and 12. |

## Resume State

- Last completed task: Task 7: `render()`, one call for PDF, page count, positions and images
- Commit SHA: 2508f1a
- Checkboxes: 51/51 ticked
- Next task: none (plan complete)
- Known-failing tests / caveats: all 7 tasks and both After-the-last-task steps done; final gate 2019 passed (after fixing xdist group scheduling in e0cb38a and the pid-file wait in 2508f1a). No scripts/plan_end_gate.py in this repo: the plan's After-the-last-task gate served as the plan-boundary backstop. Spec Status left unchanged: sibling wave-1 plans are not complete on this branch. Shared files (pyproject.toml layers, tests/fitness/test_pure_imports.py, README.md, tests/conftest.py) meet sibling edits at merge: follow The wave-1 import layers recipe. Next: /review-will on this branch.
