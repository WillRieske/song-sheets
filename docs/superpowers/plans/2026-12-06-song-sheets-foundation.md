# Song Sheets Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Spec:** `2026-11-21-song-sheet-tooling-design.md`

**Goal:** Set up the `song-sheets` repository with its gates, and build the six core modules
(`profile`, `metrics`, `chords`, `chordpro`, `placement`, `docx_io`) with unit tests on Lorem
Ipsum, which is step 1 of the spec's build order (section 11).

**Architecture:** A Python package, `songsheets`, of small modules that import only the
standard library. `profile` holds every size and placement constant; `metrics` reads Arial
character widths from the Windows font files; `chords` parses and converts chord names and
says how each is typeset; `chordpro` reads and writes song source files; `placement` turns
"this chord sits over this syllable" into counts of spaces, working only on widths handed to
it; `docx_io` reads and writes the minimal Word files the house format uses. Nothing in this
plan renders a file or writes into a song folder: commands, the file-safety layer and the
renderer come in the next plan.

**Tech Stack:** Python 3.12, `uv`, hatchling, ruff, mypy (strict), pytest with xdist,
hypothesis and testmon, import-linter, pre-commit, gitlint, markdownlint-cli2, gitleaks,
GitHub Actions.

## Global Constraints

- **Python 3.12** through `uv` (`.python-version`); the machine's default Python is 3.14 and
  is not used. Commit `uv.lock`.
- **Package** `songsheets`, `src/` layout. **No runtime dependencies**: all six modules import
  only the standard library and each other, in the direction the import contracts allow
  (Task 1). `placement` never calls `metrics`.
- **Widths are integers in millipoints** (thousandths of a point). No floating-point number
  takes part in a width comparison (spec section 5, rule 2). Type sizes are points as `float`
  in half-point steps.
- **No song words and no Scripture text** in any file of the repository: code, tests,
  fixtures, examples, commit messages. Fixtures and examples use Lorem Ipsum only (spec
  section 7.1). Task 2 adds the two checks that enforce this.
- **The user's Songs folder is read-only.** The only files in it this plan reads are the
  rules document and the four `Lorem Ipsum Sample` files in its `Template` folder. Never open
  `prototype/build_songs.py` or `prototype/build_hosanna.py` (they hold typed song words);
  the `prototype/` folder is ignored by git and stays that way.
- **Windows only**: fonts are read from `C:\Windows\Fonts` (`arial.ttf`, `arialbd.ttf`,
  `ariali.ttf`, `arialbi.ttf`, `seguisym.ttf`).
- **Unit test style** is the one in `~/.claude/development-methodology.md`: a docstring
  `When ..., <function> should ....` and a `Function under test:` line, one
  `class Test<FunctionName>:` per function under test, `# Arrange` / `# Act` / `# Assert`,
  value-only variants as one parametrized test.
- **Tests that read the user's own files** carry the `local` marker, fail (never skip) when
  the files are missing, and do not run in CI.
- **Commits**: conventional commits, `git add` and `git commit` in separate commands, no
  attribution lines. American spelling everywhere.
- **No release steps**: no task bumps the version or creates a tag.

## Scope

The spec's build order has ten steps. This plan covers step 1 only. Each later step gets its
own plan, written once the step before it has landed, because each builds on the interfaces
the one before it actually produced:

| Build-order step | Plan |
|---|---|
| 1. Repository setup and the six core modules | this plan |
| 2. `files`, `render`, `compose`, `sheets build`, `check --against`, `meta` | not yet written |
| 3. `importers`, `sheets import`, the round trip | not yet written |
| 4. `sheets catalog --dry-run` | not yet written |
| 5. `service`, combined chords file, `sheets service`, `sheets paragraphs` | not yet written |
| 6. `fit` | not yet written |
| 7. Large print | not yet written |
| 8. Rule checker | not yet written |
| 9. The three skills | not yet written |
| 10. The real catalog run | not yet written |

Out of this plan, although the spec's placement section mentions them: cutting a line wider
than the column (rule 6, `fit`), placing chords when importing (rule 8, `importers`), and
everything about lyrics sheets (`compose`).

## File Structure

| File | Responsibility | Task |
|---|---|---|
| `pyproject.toml`, `.python-version`, `uv.lock` | Package, tools, import contracts | 1 |
| `.pre-commit-config.yaml`, `.gitlint`, `.markdownlint-cli2.jsonc`, `.claude/gate.json`, `.github/workflows/ci.yml`, `.gitignore`, `.worktreeinclude` | Gates, local and remote | 1 |
| `tests/fitness/conftest.py`, `tests/fitness/test_pure_imports.py` | Fitness tests fail closed; the six modules import only what they may | 1 |
| `scripts/check_no_song_words.py`, `tests/fitness/test_fixtures_lorem_only.py`, `tests/fixtures/lorem_words.txt` | The two song-word checks | 2 |
| `src/songsheets/profile.py` | Sizes, page setup, placement constants, labels, road map initials | 3 |
| `src/songsheets/metrics.py` | Character widths from the font files, in millipoints | 4 |
| `src/songsheets/chords.py` | Parse, convert, transpose and typeset chord names | 5, 6 |
| `src/songsheets/chordpro.py` | The song model; read and write ChordPro | 7, 8 |
| `src/songsheets/placement.py` | Gaps, crowded-chord fixes, lead-ins, runs | 9, 10, 11 |
| `src/songsheets/docx_io.py` | Read a `.docx` into paragraphs, lines and runs; build one as bytes | 12, 13 |
| `tests/unit/test_<module>.py` | One test file per module | 3 to 13 |
| `tests/fixtures/` | Lorem Ipsum `.cho` and `.docx` fixtures | 8, 12 |

How the modules fit together (later plans join them; nothing in this plan does):

```text
chordpro.read  ->  Song (sections, lines, chord marks at character positions)
chords.typeset ->  the pieces of one chord (normal, superscript, small)
metrics        ->  the width of each piece and of the lyric before each syllable
placement      ->  spaces before each chord, and the lyric with any spreads or hyphens
docx_io        ->  runs, lines and paragraphs written as a .docx
```

---

### Task 1: Repository setup

Builds the Python project, the commit and CI gates, and the structural tests the rest of the
plan relies on. Nothing in it touches song data. After it, `uv run pytest` runs 36 tests (all
in `tests/fitness/`), and every later task adds its own tests under `tests/unit/`.

**Files:**

- Create: `pyproject.toml`, `.python-version`, `.gitattributes`, `.worktreeinclude`,
  `.pre-commit-config.yaml`, `.gitlint`, `.markdownlint-cli2.jsonc`, `.claude/gate.json`,
  `.github/workflows/ci.yml`, `uv.lock` (generated by `uv sync`)
- Create: `src/songsheets/__init__.py`, `tests/__init__.py`, `tests/unit/__init__.py`,
  `tests/fitness/__init__.py`
- Create: `tests/conftest.py`, `tests/fitness/conftest.py`, `tests/fitness/fail_closed.py`,
  `tests/fitness/import_rules.py`
- Modify: `.gitignore` (replace the whole file)
- Test: `tests/fitness/test_fail_closed.py`, `tests/fitness/test_pure_imports.py`

**Interfaces:**

- Consumes: nothing. It needs `uv` on the PATH (Python 3.12 is fetched by `uv` when missing),
  `gitleaks` installed with `winget install gitleaks.gitleaks` from a normal terminal (not a
  Claude shell), and network access for `pre-commit` to fetch its hook repositories once.
- Produces:
  - Package `songsheets` (`src/songsheets/`, version `0.1.0`, no runtime dependencies).
  - Pytest marker `local`: a test that reads the user's own files on this machine; it must
    fail, never skip, when those files are missing, and is excluded from CI with
    `-m "not local"`. Declared in `pyproject.toml`; `--strict-markers` is on.
  - `tests.fitness.import_rules`: `PACKAGE: str`, `SRC: Path`,
    `LAYERS: tuple[frozenset[str], ...]` (lowest layer first),
    `NOT_YET_WRITTEN: frozenset[str]`, `allowed_internal(module: str) -> frozenset[str]`,
    `module_files(module: str, src: Path = SRC) -> list[Path]` and
    `violations(source: str, package_parts: tuple[str, ...], owner: str) -> list[str]`.
  - The rule every later module task must follow: the task that creates
    `src/songsheets/<module>.py` (or `<module>/`) for one of `profile`, `metrics`, `chords`,
    `chordpro`, `placement`, `docx_io` deletes that name from `NOT_YET_WRITTEN` in
    `tests/fitness/import_rules.py` in the same commit. Until it does, a fitness test fails
    with "now exists: remove it from NOT_YET_WRITTEN".
  - Layer direction (also in `pyproject.toml` for `lint-imports`, with each module marked
    optional so the contract holds before the module exists): `profile` at the bottom, `metrics`
    above it (it reads one constant from `profile`); `chords` above them; `chordpro`, `placement` and `docx_io` on top, none of the
    three importing another of the three. Every one of the six imports only the standard
    library and lower layers.
  - Hook types installed by `uv run pre-commit install`: `pre-commit` and `commit-msg`.
  - Commit gate (`.claude/gate.json`): format check, `ruff check` plus `lint-imports`, `mypy`,
    a testmon-scoped `pytest -m "not local"`, and `tests/fitness/` in full without testmon.

- [ ] **Step 1: Write the project files**

Create `pyproject.toml`. It pins `ruff` to the version `.pre-commit-config.yaml` pins, sets
mypy to strict over `src` and `tests`, turns testmon on by default for the developer's local
loop, and declares the `local` marker and the import-linter contract.

```toml
[project]
name = "song-sheets"
version = "0.1.0"
description = "Turns a worship leader's Word chord charts into ChordPro song files and builds Word sheets back"
requires-python = ">=3.12"
# No runtime dependencies: every module in this plan uses the standard library only.
dependencies = []

[dependency-groups]
dev = [
    "pytest>=8.3",
    "pytest-xdist>=3.8",  # 3.8 is where --loadscope-reorder defaults to True
    "pytest-testmon>=2.2.0",
    "hypothesis>=6.119",
    "import-linter>=2.1",
    "ruff==0.17.6",  # pre-commit pins the same version (.pre-commit-config.yaml)
    "mypy>=1.13",
    "pre-commit>=4.0",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/songsheets"]

[tool.ruff]
line-length = 100
target-version = "py312"
src = ["src", "tests", "scripts"]
# docs/ holds specs and plans with illustrative code fences, not code to lint.
extend-exclude = ["docs", "prototype"]

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B", "SIM", "PTH", "RUF", "D2", "D4"]
ignore = ["D401", "D203", "D213"]

[tool.mypy]
python_version = "3.12"
strict = true
files = ["src", "tests"]
# Tests of scripts/ import them as top-level modules (they put scripts/ on sys.path at
# run time, which mypy cannot see).
mypy_path = ["scripts"]

[[tool.mypy.overrides]]
module = "tests.*"
# pytest fixtures and hypothesis's @given are untyped at the library boundary; requiring
# a typed decorator would mean annotating third-party callables rather than our own code.
disallow_untyped_decorators = false

[tool.pytest.ini_options]
testpaths = ["tests"]
# A test class pytest refuses to collect is otherwise a warning line in a green run: a
# check that silently stopped running.
filterwarnings = ["error::pytest.PytestCollectionWarning"]
# The repository root lets tests import `tests.fitness...` helpers; scripts/ lets them import
# the scripts as top-level modules (`import check_no_song_words`).
pythonpath = [".", "scripts"]
# --testmon is a developer-invoked shortcut: bare `pytest` runs only the tests testmon
# believes the diff affects. Any run whose result is trusted as a safety net (the commit
# gate's fitness line, CI, "did the suite pass?") MUST pass `--no-testmon`; the fitness
# tests read source files as text, which testmon cannot track, so they always run in full.
addopts = "-ra --strict-markers --dist loadgroup --testmon"
markers = [
    "local: reads the user's own files on this machine; fails, never skips, when they are missing; not run in CI",
]

# The layer contracts of spec section 10, highest layer first. A name in parentheses is optional:
# import-linter checks it once the module exists and skips it before then. That is safe because
# tests/fitness/test_pure_imports.py fails when a module is missing without being listed as not
# yet written, and also asserts the same direction and the standard-library-only rule from the
# module sources; keep the two in step.
[tool.importlinter]
root_package = "songsheets"

[[tool.importlinter.contracts]]
name = "The pure modules form layers and never import upward"
type = "layers"
layers = [
    "(songsheets.chordpro) | (songsheets.placement) | (songsheets.docx_io)",
    "(songsheets.chords)",
    "(songsheets.metrics)",
    "(songsheets.profile)",
]
```

Create `.python-version`:

```text
3.12
```

Create `src/songsheets/__init__.py`:

```python
"""Song sheets: Word chord charts to ChordPro song files, and Word sheets built back."""
```

Create three empty files, `tests/__init__.py`, `tests/unit/__init__.py` and
`tests/fitness/__init__.py`. They make `tests` one package, so mypy and pytest agree on each
module's name.

```powershell
New-Item -ItemType Directory -Force tests/unit, tests/fitness, tests/fixtures | Out-Null
New-Item -ItemType File -Force tests/__init__.py, tests/unit/__init__.py, tests/fitness/__init__.py | Out-Null
```

Replace `.gitignore` with the following. It keeps `/prototype/`, `/reviews/`, `*.docx`, `*.pdf`
and `*.lnk` ignored, lets `tests/fixtures` hold `.docx` files, and ignores the testmon cache,
`/examples/` and `/.songwords-paths` (Task 2's list of the user's own song folders).

```gitignore
# Session prototypes: two of them hold song words and Scripture typed in from licensed
# files, so the whole folder stays out of version control (spec section 7.1, decision D17).
/prototype/

# Song and service documents never belong in this repository...
*.docx
*.pdf
*.lnk
# ...except Lorem Ipsum fixtures, which tests/fitness/test_fixtures_lorem_only.py checks.
!/tests/fixtures/**/*.docx

# Local scratch: example files the user dropped in, and the list of the user's own song
# folders that scripts/check_no_song_words.py reads (it holds paths on this machine).
/examples/
/.songwords-paths

# Python
__pycache__/
*.py[cod]
.venv/
.pytest_cache/
.mypy_cache/
.ruff_cache/
.hypothesis/
.coverage*
.import_linter_cache/
.testmondata*

# Local review notes
/reviews/
```

Create `.gitattributes` (a `.docx` fixture is a zip, so line-ending conversion must never touch
the fixtures):

```text
* text=auto
# Fixtures stay byte-for-byte as committed: a .docx is a zip, and a .cho is compared as written.
tests/fixtures/** -text
```

Create `.worktreeinclude` (Claude Code copies the testmon cache into each new worktree):

```text
# Copied into every worktree Claude Code creates (gitignored files only).
# The testmon cache: without it, a new worktree's first commit-gate run is the
# whole suite (see ~/.claude/development-methodology.md, "Testmon in worktrees").
.testmondata*
```

- [ ] **Step 2: Create the environment and lock file**

Run by hand: the first cold sync downloads Python 3.12 and every dev dependency, which can
outlast a commit gate's time limit.

```powershell
uv sync
```

Expected: `uv` prints `Resolved ... packages`, installs `song-sheets==0.1.0 (from file:///...)`,
and creates `uv.lock` and `.venv`. Then confirm the toolchain starts:

```powershell
uv run ruff --version
uv run lint-imports
```

Expected: `ruff 0.17.6`, and `Contracts: 1 kept, 0 broken.` (the contract passes because every
module in it is optional and none exists yet).

- [ ] **Step 3: Write the gate and CI files**

Create `.pre-commit-config.yaml`. The ruff `rev` equals the `ruff==` pin in `pyproject.toml`
and the version in `uv.lock`; move the three together.

```yaml
# Install both hook types once per clone: uv run pre-commit install
default_install_hook_types: [pre-commit, commit-msg]
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    # Pinned to the ruff version in pyproject.toml and uv.lock, so pre-commit and
    # `uv run ruff format` agree on formatting.
    rev: v0.17.6
    hooks:
      - id: ruff
        args: [--fix]
      - id: ruff-format
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v5.0.0
    hooks:
      - id: end-of-file-fixer
      - id: trailing-whitespace
      - id: check-yaml
      - id: check-json
      - id: check-merge-conflict
  - repo: https://github.com/jorisroovers/gitlint
    rev: v0.19.1
    hooks:
      - id: gitlint
  - repo: https://github.com/DavidAnson/markdownlint-cli2
    rev: v0.23.2
    hooks:
      - id: markdownlint-cli2
  - repo: local
    hooks:
      - id: mypy
        name: mypy
        entry: uv run mypy
        language: system
        pass_filenames: false
        types: [python]
      - id: lint-imports
        name: lint-imports
        entry: uv run lint-imports
        language: system
        pass_filenames: false
      - id: gitleaks
        name: gitleaks (staged changes)
        entry: gitleaks git --pre-commit --staged --redact --no-banner
        language: system
        pass_filenames: false
```

Create `.gitlint` (conventional commits, 100-character title, loose body rules):

```ini
[general]
# Agent commits explain what/why at length — keep body rules loose.
# body-max-line-length: agents write via -m flags / heredocs where
# hard-wrapping is fragile; git log wraps on display anyway.
ignore = body-min-length,body-is-missing,body-max-line-length
contrib = contrib-title-conventional-commits

[title-max-length]
# Conventional-commit prefix + scope eats ~15 chars before the subject.
# 72 is the git convention for human typing; 100 keeps subjects readable
# while giving agents room for a descriptive title.
line-length = 100

[title-min-length]
min-length = 12

[contrib-title-conventional-commits]
types = fix,feat,docs,refactor,test,chore,build,ci,perf,revert
```

Create `.markdownlint-cli2.jsonc`:

```jsonc
{
  "config": {
    "default": true,

    // MD013 line-length: specs and plans wrap prose at ~90 and contain long tables,
    // URLs, and code, so they are not reflowed.
    "MD013": false,

    // MD024 no-duplicate-headings: plans repeat "## Resume State" and similar shapes.
    "MD024": { "siblings_only": true },

    // MD025 single-title: plans may carry section banners under the title.
    "MD025": false,

    // MD033 inline HTML: <details>, <br>, <sub> appear in docs.
    "MD033": false,

    // MD041 first-line-heading: some fragments don't start with H1.
    "MD041": false,

    // MD029 ordered-list numbering: allow both "1. 1. 1." and "1. 2. 3.".
    "MD029": { "style": "one_or_ordered" },

    // MD060 table pipe padding: the docs use "| padded |" with "|---|---|" delimiter rows.
    "MD060": { "style": "leading_and_trailing" }
  },
  "ignores": [
    ".venv/**",
    "**/site-packages/**",
    ".superpowers/**",

    // Untracked scratch: the session prototypes and local review notes.
    "prototype/**",
    "reviews/**",

    // Archived planning artifacts, filed by /organize-docs: historical records, not
    // living docs. Active plans and specs are still linted.
    "docs/superpowers/plans/Implemented/**",
    "docs/superpowers/specs/Done/**",
    "docs/superpowers/specs/Plan written/**"
  ]
}
```

Create `.claude/gate.json`. The first test line is testmon-scoped for speed; the second runs
`tests/fitness/` in full every time, because those tests read source files as text, which
testmon cannot track.

```json
{
  "format_check": [["uv", "run", "ruff", "format", "--check", "."]],
  "lint": [["uv", "run", "ruff", "check", "."], ["uv", "run", "lint-imports"]],
  "typecheck": [["uv", "run", "mypy"]],
  "test": [
    ["uv", "run", "pytest", "--testmon", "-q", "-m", "not local"],
    ["uv", "run", "pytest", "tests/fitness/", "--no-testmon", "-n", "auto", "-q"]
  ]
}
```

Create `.github/workflows/ci.yml`. It has three jobs: `test` on `windows-latest` (installs
LibreOffice and Ghostscript, then runs lint, format check, layer contracts, mypy, the tests
with `--no-testmon -m "not local"` and the fitness folder in full), `secrets` (the
methodology's pinned, SHA-256-verified full-history gitleaks scan) and `version-tag` (a tag
must equal the `pyproject.toml` version).

```yaml
name: CI

on:
  push:
    branches: [main]
    tags: ["v*"]
  pull_request:

jobs:
  test:
    # Windows only, as designed (spec section 10): font widths come from C:\Windows\Fonts,
    # and the rendering tests need LibreOffice and Ghostscript.
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v4
        with:
          enable-cache: true
          # Pinned. Unpinned, CI runs whatever Python the runner image ships that week.
          python-version: "3.12"
      - name: Install LibreOffice and Ghostscript
        shell: powershell
        run: |
          choco install libreoffice-fresh ghostscript --yes --no-progress
          if ($LASTEXITCODE -ne 0) { throw "choco install failed ($LASTEXITCODE)" }
          # LibreOffice does not put itself on PATH.
          "C:\Program Files\LibreOffice\program" | Out-File -FilePath $env:GITHUB_PATH -Append -Encoding utf8
      - name: The external programs are present (a missing one is a failure, not a skip)
        shell: powershell
        run: |
          & "C:\Program Files\LibreOffice\program\soffice.exe" --version
          if ($LASTEXITCODE -ne 0) { throw "soffice not found" }
          $gs = Get-Command gswin64c -ErrorAction Stop
          & $gs.Source --version
          if (-not (Test-Path "C:\Windows\Fonts\arial.ttf")) { throw "Arial is missing" }
      - run: uv sync --frozen
      - name: Lint
        run: uv run ruff check .
      - name: Format check
        run: uv run ruff format --check .
      - name: Layer contracts
        run: uv run lint-imports
      - name: Type check
        run: uv run mypy
      - name: Tests
        # --no-testmon: CI answers "did it pass?", never "what changed?". `local` tests read
        # the user's own files, which CI does not have.
        run: uv run pytest -n auto --no-testmon -m "not local"
      - name: Fitness functions ran and none was skipped
        # tests/fitness/conftest.py turns a skip into a failure, so a green step means every
        # fitness function executed.
        run: uv run pytest tests/fitness/ -n auto --no-testmon -q

  secrets:
    # Full-history gitleaks scan on every run. It fails closed: gitleaks exits 0 with no
    # findings on a folder that is not a repo, so exit 0 counts only with the guards below.
    runs-on: ubuntu-latest
    permissions:
      contents: read                       # read-only token; the job writes nothing
    env:
      GITLEAKS_VERSION: "8.30.1"           # bump both values together, in one commit
      GITLEAKS_SHA256: "551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb"
      NO_COLOR: "1"                        # gitleaks colours its log even when redirected
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0                    # full history, every ref the clone has
      - name: Install pinned gitleaks
        run: |
          tarball="gitleaks_${GITLEAKS_VERSION}_linux_x64.tar.gz"
          curl -fsSL -o "$tarball" \
            "https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/${tarball}"
          echo "${GITLEAKS_SHA256}  ${tarball}" | sha256sum -c -
          tar -xzf "$tarball" gitleaks
          installed=$(./gitleaks version)
          if [ "$installed" != "${GITLEAKS_VERSION}" ] && [ "$installed" != "v${GITLEAKS_VERSION}" ]; then
            echo "gitleaks reports ${installed}, pinned ${GITLEAKS_VERSION}." >&2
            exit 1
          fi
      - name: Scan full history
        run: |
          git rev-parse --is-inside-work-tree > /dev/null
          test "$(git rev-list --all --count)" -gt 0
          ./gitleaks git --redact --no-banner --exit-code 1 . 2> gitleaks.log \
            || { cat gitleaks.log >&2; exit 1; }
          cat gitleaks.log >&2
          # Strip colour codes first: in "\e[31mERR\e[0m" no \b falls before ERR.
          plain=$(sed 's/\x1b\[[0-9;]*m//g' gitleaks.log)
          if grep -Eq '(^|[[:space:]])(ERR|FTL)([[:space:]]|$)' <<< "$plain"; then
            echo "gitleaks logged an error; the scan is not trusted." >&2
            exit 1
          fi
          if ! grep -Eq '(^|[[:space:]])[1-9][0-9]* commits scanned' <<< "$plain"; then
            echo "gitleaks reported no commits scanned; the scan is not trusted." >&2
            exit 1
          fi

  version-tag:
    # Release tags only: the tag must name the version pyproject.toml holds, so the two can't drift.
    if: startsWith(github.ref, 'refs/tags/v')
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Tag matches the pyproject.toml version
        run: |
          manifest=$(python3 -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')
          if [ "v${manifest}" != "${GITHUB_REF_NAME}" ]; then
            echo "Tag ${GITHUB_REF_NAME} does not match pyproject.toml version ${manifest}." >&2
            exit 1
          fi
```

- [ ] **Step 4: Write the failing test for the fail-closed hooks**

Create `tests/fitness/test_fail_closed.py`. Its first class tests the function that rewrites a
report; its second copies the real conftest files into a throwaway tree and runs a child pytest
to prove the hooks are wired (a marked skip, a runtime skip and a module-level skip under
`tests/fitness/` must fail; a skip elsewhere must stay a skip).

```python
"""Fitness functions: a skipped or xfail test under tests/fitness/ fails the run."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.fitness.fail_closed import fail_skipped_report

TESTS = Path(__file__).resolve().parents[1]


def _report(outcome: str, longrepr: object, *, wasxfail: str | None = None) -> pytest.TestReport:
    """Build a call-phase test report with the given outcome and long representation."""
    report = pytest.TestReport(
        nodeid="tests/fitness/test_x.py::test_x",
        location=("tests/fitness/test_x.py", 1, "test_x"),
        keywords={},
        outcome=outcome,  # type: ignore[arg-type]
        longrepr=longrepr,  # type: ignore[arg-type]
        when="call",
    )
    if wasxfail is not None:
        report.wasxfail = wasxfail
    return report


class TestFailSkippedReport:
    """Tests of fail_skipped_report."""

    def test_a_skipped_report_becomes_a_failure(self) -> None:
        """When a report is skipped, fail_skipped_report should mark it failed with the reason.

        Function under test: :func:`tests.fitness.fail_closed.fail_skipped_report`
        """
        # Arrange
        report = _report("skipped", ("test_x.py", 1, "Skipped: no database"))

        # Act
        fail_skipped_report(report)

        # Assert
        assert report.outcome == "failed"
        assert "no database" in str(report.longrepr)

    def test_an_xfail_report_becomes_a_failure(self) -> None:
        """When a report is an expected failure, fail_skipped_report should mark it failed.

        Function under test: :func:`tests.fitness.fail_closed.fail_skipped_report`
        """
        # Arrange
        report = _report("skipped", ("test_x.py", 1, "XFAIL"), wasxfail="known bug")

        # Act
        fail_skipped_report(report)

        # Assert
        assert report.outcome == "failed"
        assert not hasattr(report, "wasxfail")

    def test_a_passed_report_is_left_alone(self) -> None:
        """When a report passed, fail_skipped_report should not change it.

        Function under test: :func:`tests.fitness.fail_closed.fail_skipped_report`
        """
        # Arrange
        report = _report("passed", None)

        # Act
        fail_skipped_report(report)

        # Assert
        assert report.outcome == "passed"


class TestTheHooksAreWired:
    """A throwaway copy of the real hook files, run in a child pytest."""

    def test_skips_under_a_fitness_folder_fail_the_child_run(self, tmp_path: Path) -> None:
        """Rule under test: the two conftest files turn skips under tests/fitness/ into failures.

        The child run holds a marked skip, a runtime skip and a module-level skip there, and a
        marked skip elsewhere that must stay a skip.
        """
        # Arrange
        fitness = tmp_path / "tests" / "fitness"
        fitness.mkdir(parents=True)
        for name in ("conftest.py", "fitness/conftest.py", "fitness/fail_closed.py"):
            shutil.copy(TESTS / name, tmp_path / "tests" / name)
        (tmp_path / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (fitness / "__init__.py").write_text("", encoding="utf-8")
        (fitness / "test_marked.py").write_text(
            "import pytest\n\n\n@pytest.mark.skip(reason='x')\ndef test_marked() -> None: ...\n\n\n"
            "def test_runtime() -> None:\n    pytest.skip('y')\n",
            encoding="utf-8",
        )
        (fitness / "test_module.py").write_text(
            "import pytest\n\npytest.skip('z', allow_module_level=True)\n", encoding="utf-8"
        )
        (tmp_path / "tests" / "test_elsewhere.py").write_text(
            "import pytest\n\n\n@pytest.mark.skip(reason='kept')\ndef test_kept() -> None: ...\n",
            encoding="utf-8",
        )

        # Act
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-p",
                "no:cacheprovider",
                "-p",
                "no:testmon",
                "-q",
                "--continue-on-collection-errors",
            ],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )

        # Assert
        assert result.returncode == 1, result.stdout
        assert "1 skipped" in result.stdout  # the one outside tests/fitness/ keeps its skip
        assert "ERROR tests/fitness/test_marked.py::test_marked" in result.stdout
        assert "FAILED tests/fitness/test_marked.py::test_runtime" in result.stdout
        assert "ERROR tests/fitness/test_module.py" in result.stdout
        assert "do not skip it" in result.stdout
```

- [ ] **Step 5: Run the test and see it fail**

```powershell
uv run pytest tests/fitness/test_fail_closed.py --no-testmon -q
```

Expected: collection error `ModuleNotFoundError: No module named 'tests.fitness.fail_closed'`
and `1 error`.

- [ ] **Step 6: Write the fail-closed hooks**

Create `tests/fitness/fail_closed.py`:

```python
"""Fitness tests fail closed: a skip or xfail under tests/fitness/ is reported as a failure.

The commit gate and CI run tests/fitness/ in full every time, because those checks read
source files as data and are invisible to testmon. A skip there is a structural rule that
went unchecked while the run stayed green, which is the outcome the suite exists to prevent
(development methodology: "Fitness tests fail closed"). An xfail is the same thing under
another name: it either never runs the check or turns a violated rule green.

Two hooks hand reports here. The test-run hook in tests/fitness/conftest.py catches
`skip`/`skipif`/`xfail` markers and runtime `pytest.skip()` / `pytest.xfail()` calls. The
collection hook, `FailClosedCollection`, registered from tests/conftest.py, catches a
module-level `pytest.skip(allow_module_level=True)` or `pytest.importorskip`, which never
produce a test report. It is a registered plugin rather than a conftest hook because pytest
hides a folder-level skip from every conftest that is not yet loaded.
"""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest

__all__ = ["FailClosedCollection", "fail_skipped_report"]

_FAIL_CLOSED_TEXT = (
    "Fitness tests fail closed: a skip here means a structural rule went unchecked "
    "while the run stayed green. Make the test run, or remove it; do not skip it "
    "(see tests/fitness/fail_closed.py)."
)


def _skip_reason(report: pytest.TestReport | pytest.CollectReport) -> str:
    """Return the text of a skipped report's reason, without pytest's `Skipped: ` prefix."""
    longrepr = report.longrepr
    text = longrepr[2] if isinstance(longrepr, tuple) else str(longrepr)
    return text.removeprefix("Skipped: ")


def _fail(report: pytest.TestReport | pytest.CollectReport, what: str) -> None:
    """Fail `report` in place: drop its xfail mark, mark it failed, and add the guidance."""
    if hasattr(report, "wasxfail"):
        delattr(report, "wasxfail")  # pytest does not count a failed xfail report
    report.outcome = "failed"
    report.longrepr = f"{what}. {_FAIL_CLOSED_TEXT}"


def fail_skipped_report(report: pytest.TestReport | pytest.CollectReport) -> None:
    """Rewrite a skipped or xfail report into a failed one, in place.

    An xfail report, whether it skipped, failed as expected or passed unexpectedly, is
    always failed. No skip is tolerated.
    """
    xfail_reason = getattr(report, "wasxfail", None)
    if xfail_reason is not None:
        _fail(report, f"xfail during {report.when} ({xfail_reason or 'no reason'})")
    elif report.skipped:
        _fail(report, f"Skipped during {report.when}: {_skip_reason(report)}")


class FailClosedCollection:
    """Fails skipped collection reports that concern `fitness_dir`.

    That is a collector under it, or any collector whose skip was raised from a file under it.
    """

    def __init__(self, fitness_dir: Path, rootpath: Path) -> None:
        """Remember the fitness folder and the repository root the skip paths are relative to."""
        self.fitness_dir = fitness_dir.resolve()
        self.rootpath = rootpath

    def _concerns_fitness(self, collector: pytest.Collector, report: pytest.CollectReport) -> bool:
        """Return True when the collector, or the file that raised its skip, is a fitness one."""
        if collector.path.resolve().is_relative_to(self.fitness_dir):
            return True
        longrepr = report.longrepr
        if not isinstance(longrepr, tuple):
            return False
        return (self.rootpath / str(longrepr[0])).resolve().is_relative_to(self.fitness_dir)

    @pytest.hookimpl(wrapper=True)
    def pytest_make_collect_report(
        self, collector: pytest.Collector
    ) -> Generator[None, pytest.CollectReport, pytest.CollectReport]:
        """Fail a skipped collection report that concerns the fitness folder."""
        report = yield
        if report.skipped and self._concerns_fitness(collector, report):
            fail_skipped_report(report)
        return report
```

Create `tests/fitness/conftest.py` (the test-run hook):

```python
"""The fail-closed report hook for tests/fitness/ (see fail_closed.py)."""

from __future__ import annotations

from collections.abc import Generator

import pytest

from .fail_closed import fail_skipped_report

# pytest routes this hook through the node's path-scoped hook proxy, so a conftest under
# tests/fitness/ sees fitness items only; tests elsewhere keep their skips.


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item,
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    """Turn a skipped or xfail test (marker or runtime call) into a failure."""
    report = yield
    fail_skipped_report(report)
    return report
```

Create `tests/conftest.py` (registers the collection hook, and sets the coverage core testmon
needs on Python 3.14; harmless on 3.12):

```python
"""Shared pytest setup: the testmon coverage core, and the fail-closed collection hook."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from tests.fitness.fail_closed import FailClosedCollection

# pytest-testmon attributes coverage to each test through coverage.py dynamic contexts, which
# the `sysmon` core (coverage's default on Python 3.14) does not support: testmon then links
# most tests to nothing but their own file and misses most affected tests. testmon builds
# Coverage(config_file=False), so only the environment variable reaches it. It must be set
# before the first test; xdist workers inherit it.
os.environ.setdefault("COVERAGE_CORE", "ctrace")


def pytest_configure(config: pytest.Config) -> None:
    """Register the hook that fails a skip raised while collecting tests/fitness/.

    A module-level `pytest.skip(allow_module_level=True)` or `pytest.importorskip` never
    produces a test report, so the test-run hook in tests/fitness/conftest.py cannot see it.
    """
    config.pluginmanager.register(
        FailClosedCollection(Path(__file__).resolve().parent / "fitness", config.rootpath),
        name="fitness-fail-closed-collection",
    )
```

- [ ] **Step 7: Run the test and see it pass**

```powershell
uv run pytest tests/fitness/test_fail_closed.py --no-testmon -q
```

Expected: `4 passed`.

- [ ] **Step 8: Write the failing test for the import rules**

Create `tests/fitness/test_pure_imports.py`. `TestViolations` tests the rule on source strings;
`TestModuleSources` applies it to the real `src/songsheets` tree: a module with no file passes
only while `NOT_YET_WRITTEN` lists it, and a listed module that has a file fails.

```python
"""Fitness functions: the six pure modules import the standard library and lower layers only."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.fitness.import_rules import (
    LAYERS,
    NOT_YET_WRITTEN,
    PACKAGE,
    SRC,
    module_files,
    violations,
)

ALL_MODULES = sorted(name for layer in LAYERS for name in layer)


class TestViolations:
    """Tests of the import rule itself, on small source strings."""

    @pytest.mark.parametrize(
        ("source", "owner"),
        [
            ("import json\nfrom pathlib import Path\n", "profile"),
            ("from __future__ import annotations\n", "metrics"),
            ("from songsheets.profile import SIZE\n", "chords"),
            ("from songsheets import metrics\n", "placement"),
            ("from .chords import Chord\n", "chordpro"),
            ("from . import profile\n", "docx_io"),
            ("import songsheets.chords\n", "placement"),
        ],
    )
    def test_allowed_imports_are_not_reported(self, source: str, owner: str) -> None:
        """When an import is allowed, violations should report nothing.

        Function under test: :func:`tests.fitness.import_rules.violations`
        """
        # Arrange & Act
        found = violations(source, (PACKAGE,), owner)

        # Assert
        assert found == []

    @pytest.mark.parametrize(
        ("source", "owner", "fragment"),
        [
            ("import yaml\n", "profile", "yaml"),
            ("from fontTools import ttLib\n", "metrics", "fontTools"),
            ("from songsheets.placement import gap\n", "chords", "songsheets.placement"),
            ("from songsheets.chords import Chord\n", "profile", "songsheets.chords"),
            ("from songsheets.docx_io import read\n", "placement", "songsheets.docx_io"),
            ("from .chordpro import parse\n", "placement", "songsheets.chordpro"),
            ("from . import compose\n", "chords", "songsheets.compose"),
            ("import songsheets\n", "chords", "songsheets"),
            ("x = __import__('yaml')\n", "profile", "dynamic import"),
            ("import importlib\nimportlib.import_module('yaml')\n", "profile", "dynamic import"),
        ],
    )
    def test_forbidden_imports_are_reported(self, source: str, owner: str, fragment: str) -> None:
        """When an import is not allowed, violations should name it.

        Function under test: :func:`tests.fitness.import_rules.violations`
        """
        # Arrange & Act
        found = violations(source, (PACKAGE,), owner)

        # Assert
        assert any(fragment in line for line in found), found

    def test_a_relative_import_inside_a_package_resolves_against_that_package(self) -> None:
        """When a file in songsheets/chordpro/ imports `..profile`, violations should allow it.

        Function under test: :func:`tests.fitness.import_rules.violations`
        """
        # Arrange
        source = "from ..profile import SIZE\nfrom . import reader\n"

        # Act
        found = violations(source, (PACKAGE, "chordpro"), "chordpro")

        # Assert
        assert found == []


class TestModuleSources:
    """The real source tree, checked against the rules."""

    @pytest.mark.parametrize("module", ALL_MODULES)
    def test_module_imports_only_the_standard_library_and_lower_layers(self, module: str) -> None:
        """Rule under test: a pure module imports the standard library and lower layers only.

        A module with no file passes only while NOT_YET_WRITTEN lists it.
        """
        # Arrange
        files = module_files(module)
        if not files:
            assert module in NOT_YET_WRITTEN, (
                f"{module} has no source file and is not listed in NOT_YET_WRITTEN "
                "(tests/fitness/import_rules.py)"
            )
            return

        # Act
        found = {
            str(path.relative_to(SRC)): violations(
                path.read_text(encoding="utf-8"),
                (PACKAGE, *path.relative_to(SRC).parent.parts),
                module,
            )
            for path in files
        }

        # Assert
        assert {path: lines for path, lines in found.items() if lines} == {}

    @pytest.mark.parametrize("module", ALL_MODULES)
    def test_a_module_listed_as_not_yet_written_has_no_file(self, module: str) -> None:
        """Rule under test: a module with a source file is taken off NOT_YET_WRITTEN."""
        # Arrange & Act
        files = module_files(module)

        # Assert
        assert module not in NOT_YET_WRITTEN or files == [], (
            f"{module} now exists ({[p.name for p in files]}): remove it from NOT_YET_WRITTEN "
            "in tests/fitness/import_rules.py so its imports are checked"
        )

    def test_every_listed_name_is_one_of_the_six_modules(self) -> None:
        """Rule under test: NOT_YET_WRITTEN names only modules that LAYERS knows."""
        # Arrange & Act
        unknown = NOT_YET_WRITTEN - set(ALL_MODULES)

        # Assert
        assert unknown == set()

    def test_the_source_folder_is_where_the_modules_live(self) -> None:
        """Rule under test: the SRC path the checks read exists, so a move cannot empty them."""
        # Arrange & Act
        is_dir = Path(SRC).is_dir()

        # Assert
        assert is_dir
```

- [ ] **Step 9: Run the test and see it fail**

```powershell
uv run pytest tests/fitness/test_pure_imports.py --no-testmon -q
```

Expected: collection error `ModuleNotFoundError: No module named 'tests.fitness.import_rules'`
and `1 error`.

- [ ] **Step 10: Write the import rules**

Create `tests/fitness/import_rules.py`:

```python
"""What each pure module may import (spec section 10): the standard library, and lower layers.

`tests/fitness/test_pure_imports.py` applies these rules to the module sources. The same
direction is stated for import-linter in pyproject.toml; keep the two in step.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

__all__ = [
    "LAYERS",
    "NOT_YET_WRITTEN",
    "PACKAGE",
    "SRC",
    "allowed_internal",
    "module_files",
    "violations",
]

PACKAGE = "songsheets"
SRC = Path(__file__).resolve().parents[2] / "src" / PACKAGE

# Lowest layer first. A module may import the standard library and any module in a lower
# layer. It may not import a module in its own layer or a higher one.
LAYERS: tuple[frozenset[str], ...] = (
    frozenset({"profile"}),
    frozenset({"metrics"}),
    frozenset({"chords"}),
    frozenset({"chordpro", "placement", "docx_io"}),
)

# The modules whose source file does not exist yet. A module absent from the repository
# passes only while it is listed here; once its file exists it must be taken off this set, so
# a module cannot go unchecked by being listed, and cannot be missing by accident. The task
# that creates a module deletes its name from this set in the same commit.
NOT_YET_WRITTEN: frozenset[str] = frozenset(
    {"profile", "metrics", "chords", "chordpro", "placement", "docx_io"}
)

_DYNAMIC_IMPORTS = frozenset({"__import__", "import_module"})


def allowed_internal(module: str) -> frozenset[str]:
    """Return the first-party modules `module` may import: every module in a lower layer."""
    allowed: set[str] = set()
    for layer in LAYERS:
        if module in layer:
            return frozenset(allowed)
        allowed |= layer
    raise KeyError(f"{module} is not in LAYERS")


def module_files(module: str, src: Path = SRC) -> list[Path]:
    """Return the source files of `module`: `<module>.py` and/or every file in `<module>/`."""
    files: list[Path] = []
    single = src / f"{module}.py"
    if single.is_file():
        files.append(single)
    package = src / module
    if package.is_dir():
        files.extend(sorted(package.rglob("*.py")))
    return files


def _absolute_names(node: ast.Import | ast.ImportFrom, package_parts: tuple[str, ...]) -> list[str]:
    """Return the absolute dotted names a single import statement refers to."""
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if node.level == 0:
        base = (node.module or "").split(".")
    else:
        keep = len(package_parts) - (node.level - 1)
        base = list(package_parts[:keep]) + (node.module.split(".") if node.module else [])
    if node.module is None or base == [PACKAGE]:
        # `from . import x` and `from songsheets import x` name modules, not attributes.
        return [".".join([*base, alias.name]) for alias in node.names]
    return [".".join(base)]


def violations(source: str, package_parts: tuple[str, ...], owner: str) -> list[str]:
    """Return a description of every import in `source` that `owner` may not make.

    `package_parts` is the dotted package the file sits in, as a tuple (a file directly in
    `songsheets/` has `("songsheets",)`; one in `songsheets/chordpro/` has
    `("songsheets", "chordpro")`), used to resolve relative imports.
    """
    allowed = allowed_internal(owner)
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
            if name in _DYNAMIC_IMPORTS:
                found.append(f"line {node.lineno}: dynamic import `{name}` hides what is imported")
        if not isinstance(node, ast.Import | ast.ImportFrom):
            continue
        for dotted in _absolute_names(node, package_parts):
            parts = dotted.split(".")
            if parts[0] == PACKAGE:
                target = parts[1] if len(parts) > 1 else ""
                if target != owner and target not in allowed:
                    found.append(f"line {node.lineno}: `{dotted}` is not a lower layer")
            elif parts[0] not in sys.stdlib_module_names:
                found.append(f"line {node.lineno}: `{dotted}` is not in the standard library")
    return found
```

- [ ] **Step 11: Run the tests and see them pass**

```powershell
uv run pytest tests/fitness --no-testmon -q
```

Expected: `36 passed`.

- [ ] **Step 12: Run every gate command by hand**

```powershell
uv run ruff format --check .
uv run ruff check .
uv run lint-imports
uv run mypy
uv run pytest -q
uv run pytest tests/fitness/ --no-testmon -n auto -q
```

Expected: `10 files already formatted` (or whatever the count is: none to reformat),
`All checks passed!`, `Contracts: 1 kept, 0 broken.`, `Success: no issues found in 10 source files`, then
`36 passed` (a second bare `uv run pytest` prints `no tests ran`: testmon selected nothing
because nothing changed), and `36 passed`. If `ruff format --check` lists a file, run
`uv run ruff format .` and re-run the checks.

- [ ] **Step 13: Install the hooks and run them over the staged files**

```powershell
uv run pre-commit install
git add .gitattributes .gitignore .gitlint .markdownlint-cli2.jsonc .pre-commit-config.yaml .python-version .worktreeinclude .claude/gate.json .github/workflows/ci.yml pyproject.toml uv.lock src tests
uv run pre-commit run --files .gitattributes .gitignore .gitlint .markdownlint-cli2.jsonc .pre-commit-config.yaml .python-version .worktreeinclude .claude/gate.json .github/workflows/ci.yml pyproject.toml src/songsheets/__init__.py tests/conftest.py tests/fitness/conftest.py tests/fitness/fail_closed.py tests/fitness/import_rules.py tests/fitness/test_fail_closed.py tests/fitness/test_pure_imports.py
```

Expected: the first run prints `Installing environment for ...` for each hook repository,
then every hook is `Passed` or `Skipped` (markdownlint has no Markdown file to check).
`check yaml` passing is the only local validation of `ci.yml`; its jobs run for the first time
on GitHub, and the first run is the check of the `choco install` and LibreOffice path lines.

- [ ] **Step 14: Commit**

```powershell
git add .gitattributes .gitignore .gitlint .markdownlint-cli2.jsonc .pre-commit-config.yaml .python-version .worktreeinclude .claude/gate.json .github/workflows/ci.yml pyproject.toml uv.lock src tests
git commit -m "chore: set up the Python project, gates and CI"
```

Check afterward with `git log --oneline -1` that the commit landed (the gate output scrolls
past a failure).

### Task 2: The two song-word checks

Spec sections 7.1 and 12.4. Two guards keep song words and Scripture out of the repository.
(a) A local pre-commit hook compares every tracked file with the user's own song and service
folders. It cannot run in CI, which has no copy of those files. (b) A fitness test, which does
run in CI, checks that every `.cho` and `.docx` fixture holds only words from a fixed Lorem
Ipsum list. Neither prints song text.

**Files:**

- Create: `scripts/check_no_song_words.py`, `tests/fitness/lorem_check.py`,
  `tests/fixtures/lorem_words.txt`, `tests/fixtures/lorem_check_sample.cho`,
  `.songwords-paths` (untracked, by hand)
- Modify: `pyproject.toml` (mypy also checks `scripts`), `.pre-commit-config.yaml` (add the
  `no-song-words` hook)
- Test: `tests/unit/test_check_no_song_words.py`, `tests/fitness/test_fixtures_lorem_only.py`

**Interfaces:**

- Consumes: Task 1's package layout, `tests.fitness` fail-closed hooks, the `.gitignore` entries
  for `.songwords-paths` and `tests/fixtures/**/*.docx`, and the pytest `pythonpath` entry
  `scripts` (so tests write `import check_no_song_words`).
- Produces, in `scripts/check_no_song_words.py` (top-level module `check_no_song_words`):
  - Constants `MIN_WORDS = 4`, `PATHS_FILE_NAME = ".songwords-paths"`, and
    `class PathsConfig(NamedTuple)` with `folders: list[Path]` and `skip_names: list[str]`.
  - `normalize_line(text: str) -> str`, `is_chord_line(text: str) -> bool`,
    `is_road_map_line(text: str) -> bool`, `line_key(text: str) -> str | None`.
  - `docx_paragraphs(path: Path) -> list[str]` (reads `word/document.xml`; raises
    `zipfile.BadZipFile`, `KeyError` or `ElementTree.ParseError` for a bad file) and
    `read_lines(path: Path) -> list[str]` (`.docx`, and text files; `.cho` loses inline chords,
    directive lines and `#` comments).
  - `collect_song_lines(folders: Iterable[Path], skip_names: Sequence[str] = ()) -> tuple[set[str], int]`
    (the normalized lines, and how many files could not be read),
    `find_matches(lines: Iterable[str], known: set[str]) -> list[int]` (1-based line numbers),
    `read_paths_file(paths_file: Path) -> PathsConfig` and
    `main(argv: Sequence[str] | None = None) -> int` (exit 0 clean, 1 a tracked file holds a
    song line, 2 the setup is wrong).
- Produces, in `tests/fitness/lorem_check.py`: `FIXTURES: Path`, `LOREM_WORDS_FILE: Path`,
  `EXEMPT_WORDS: frozenset[str]`, `load_lorem_words(path: Path = LOREM_WORDS_FILE) -> frozenset[str]`,
  `fixture_files(root: Path = FIXTURES) -> list[Path]` and
  `foreign_words(path: Path, lorem: frozenset[str]) -> list[tuple[int, str]]`.
- Produces: `tests/fixtures/lorem_words.txt` (the fixed word list: one lower-case Latin word per
  line, sorted, unique) and `tests/fixtures/lorem_check_sample.cho` (a small known-good fixture
  that keeps the scan from passing on an empty folder). A later task whose fixture needs a
  structural word that `foreign_words` reports (the failure names it) adds the word to
  `EXEMPT_WORDS` only when the toolkit itself writes or reads that word; a fixture's own words
  must be Lorem Ipsum words from the list.
- Produces: the `.songwords-paths` file format: one folder per line; a line starting with `#` is
  a comment; a line starting with `!` is a file-name pattern to skip (case-insensitive,
  `fnmatch` style), used for the `Lorem Ipsum Sample*` files that the fixtures copy.

- [ ] **Step 1: Write the failing tests for the hook's comparison**

Create `tests/unit/test_check_no_song_words.py`. Every test builds its stand-in songs folder of
Lorem Ipsum text with `tmp_path`, so no real song is read. `TestMain` covers the spec's row: a
tracked file holding a four-word line with other capitals and curly apostrophes fails and is
named, and the output holds the file name and line number but none of the words.

```python
"""Tests of scripts/check_no_song_words.py, on a stand-in song folder of Lorem Ipsum text."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

import check_no_song_words as check

LOREM_LINE = "Lorem ipsum dolor sit amet"
RIGHT_QUOTE = chr(0x2019)  # a curly apostrophe
LEFT_QUOTE = chr(0x2018)  # the other curly one


def _write_docx(path: Path, paragraphs: list[str]) -> None:
    """Write a minimal `.docx` whose body holds one paragraph per string in `paragraphs`."""
    body = "".join(f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>" for text in paragraphs)
    document = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document)


def _make_song_folder(root: Path) -> Path:
    """Create a stand-in songs folder and a `.songwords-paths` file naming it; return the file."""
    songs = root / "songs"
    (songs / "Lorem Song").mkdir(parents=True)
    _write_docx(
        songs / "Lorem Song" / "Lorem Song.docx",
        ["Lorem Song", "G   D/F#   Em7   C", "Lorem ipsum dolor sit amet", "Sed do eiusmod"],
    )
    (songs / "Lorem Song" / "Lorem Song.cho").write_text(
        "{title: Lorem Song}\n[G]Consectetur adip[C]iscing elit sed\n", encoding="utf-8"
    )
    (songs / "notes.txt").write_text(
        "Ut enim ad minim veniam\nLorem ipsum don't sit amet\nshort line\n", encoding="utf-8"
    )
    paths_file = root / ".songwords-paths"
    paths_file.write_text(f"# the stand-in folder\n\n{songs}\n", encoding="utf-8")
    return paths_file


class TestNormalizeLine:
    """Tests of normalize_line."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("Lorem IPSUM", "lorem ipsum"),
            ("Lorem, ipsum; dolor-sit!", "lorem ipsum dolor sit"),
            ("don't", "dont"),
            ("don" + RIGHT_QUOTE + "t", "dont"),
            ("don" + LEFT_QUOTE + "t", "dont"),
            ("don`t", "dont"),
            ("  spaced   out  ", "spaced out"),
            ("", ""),
        ],
    )
    def test_it_ignores_capitals_punctuation_and_apostrophe_kind(
        self, text: str, expected: str
    ) -> None:
        """When a line differs by capitals, punctuation or apostrophe, normalize_line should agree.

        Function under test: :func:`check_no_song_words.normalize_line`
        """
        # Arrange & Act
        result = check.normalize_line(text)

        # Assert
        assert result == expected


class TestIsChordLine:
    """Tests of is_chord_line."""

    @pytest.mark.parametrize(
        "text",
        ["G  D/F#  Em7  C", "1  5/7  6m  4sus", "[G] | C", "Am7 Dsus4 | G x2", "Cmaj7(#11) F"],
    )
    def test_a_line_of_chords_is_a_chord_line(self, text: str) -> None:
        """When every token is a chord, bar or repeat mark, is_chord_line should be True.

        Function under test: :func:`check_no_song_words.is_chord_line`
        """
        # Arrange & Act
        result = check.is_chord_line(text.replace("[G]", "G"))

        # Assert
        assert result is True

    @pytest.mark.parametrize("text", ["Lorem ipsum dolor", "G Lorem", "", "Add Bad Dad"])
    def test_a_line_with_a_word_is_not_a_chord_line(self, text: str) -> None:
        """When a token is an ordinary word or the line is empty, is_chord_line should be False.

        Function under test: :func:`check_no_song_words.is_chord_line`
        """
        # Arrange & Act
        result = check.is_chord_line(text)

        # Assert
        assert result is False


class TestIsRoadMapLine:
    """Tests of is_road_map_line."""

    @pytest.mark.parametrize(
        "text", ["V1-C-V2-C  72 bpm  Key: G", "I - V1 - C 60 bpm", "PC-X-B2 4"]
    )
    def test_a_road_map_header_is_recognized(self, text: str) -> None:
        """When a line starts with hyphen-joined section tokens, is_road_map_line should be True.

        Function under test: :func:`check_no_song_words.is_road_map_line`
        """
        # Arrange & Act
        result = check.is_road_map_line(text)

        # Assert
        assert result is True

    @pytest.mark.parametrize("text", ["Lorem ipsum dolor sit", "Come-and-see the Lord", "V1"])
    def test_a_lyric_line_is_not_a_road_map(self, text: str) -> None:
        """When a line is ordinary words, is_road_map_line should be False.

        Function under test: :func:`check_no_song_words.is_road_map_line`
        """
        # Arrange & Act
        result = check.is_road_map_line(text)

        # Assert
        assert result is False


class TestLineKey:
    """Tests of line_key."""

    def test_four_words_count(self) -> None:
        """When a line has four words, line_key should return its normalized form.

        Function under test: :func:`check_no_song_words.line_key`
        """
        # Arrange & Act
        result = check.line_key("Lorem, ipsum dolor-sit!")

        # Assert
        assert result == "lorem ipsum dolor sit"

    def test_three_words_do_not_count(self) -> None:
        """When a line has three words, line_key should return None.

        Function under test: :func:`check_no_song_words.line_key`
        """
        # Arrange & Act
        result = check.line_key("Lorem ipsum dolor")

        # Assert
        assert result is None

    def test_a_chord_only_line_does_not_count(self) -> None:
        """When a line is only chords, line_key should return None even with four tokens.

        Function under test: :func:`check_no_song_words.line_key`
        """
        # Arrange & Act
        result = check.line_key("G D Em C")

        # Assert
        assert result is None

    def test_a_road_map_header_does_not_count(self) -> None:
        """When a line is a road map header with more than four words, line_key should return None.

        Function under test: :func:`check_no_song_words.line_key`
        """
        # Arrange & Act
        result = check.line_key("V1-C-V2-C  72 bpm  Key: G")

        # Assert
        assert result is None


class TestReadLines:
    """Tests of read_lines."""

    def test_docx_paragraphs_are_lines(self, tmp_path: Path) -> None:
        """When given a `.docx`, read_lines should return one line per paragraph.

        Function under test: :func:`check_no_song_words.read_lines`
        """
        # Arrange
        path = tmp_path / "a.docx"
        _write_docx(path, ["Lorem ipsum", "dolor sit amet"])

        # Act
        lines = check.read_lines(path)

        # Assert
        assert lines == ["Lorem ipsum", "dolor sit amet"]

    def test_cho_lines_lose_chords_directives_and_comments(self, tmp_path: Path) -> None:
        """When given a `.cho`, read_lines should return the sung words only.

        Function under test: :func:`check_no_song_words.read_lines`
        """
        # Arrange
        path = tmp_path / "a.cho"
        path.write_text("{title: X}\n# note\n[G]Lorem ip[C]sum dolor\n", encoding="utf-8")

        # Act
        lines = check.read_lines(path)

        # Assert
        assert lines == ["Lorem ipsum dolor"]

    def test_other_suffixes_are_ignored(self, tmp_path: Path) -> None:
        """When given a file of another kind, read_lines should return nothing.

        Function under test: :func:`check_no_song_words.read_lines`
        """
        # Arrange
        path = tmp_path / "a.png"
        path.write_bytes(b"Lorem ipsum dolor sit amet")

        # Act
        lines = check.read_lines(path)

        # Assert
        assert lines == []


class TestCollectSongLines:
    """Tests of collect_song_lines."""

    def test_it_collects_only_lines_of_four_or_more_words(self, tmp_path: Path) -> None:
        """When a folder holds three kinds of file, collect_song_lines should gather their lines.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        _make_song_folder(tmp_path)

        # Act
        known, unreadable = check.collect_song_lines([tmp_path / "songs"])

        # Assert
        assert known == {
            "lorem ipsum dolor sit amet",
            "consectetur adipiscing elit sed",
            "ut enim ad minim veniam",
            "lorem ipsum dont sit amet",
        }
        assert unreadable == 0

    def test_a_corrupt_docx_is_counted_not_fatal(self, tmp_path: Path) -> None:
        """When one `.docx` is not a zip, collect_song_lines should count it and go on.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        (tmp_path / "bad.docx").write_bytes(b"not a zip")
        (tmp_path / "good.txt").write_text("Lorem ipsum dolor sit\n", encoding="utf-8")

        # Act
        known, unreadable = check.collect_song_lines([tmp_path])

        # Assert
        assert known == {"lorem ipsum dolor sit"}
        assert unreadable == 1

    def test_files_matching_a_skip_pattern_are_not_read(self, tmp_path: Path) -> None:
        """When a file name matches a skip pattern in other letter case, collect_song_lines should skip it.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """  # noqa: E501
        # Arrange
        _write_docx(tmp_path / "Lorem Ipsum Sample - G.docx", ["Lorem ipsum dolor sit amet"])
        (tmp_path / "other.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")

        # Act
        known, _ = check.collect_song_lines([tmp_path], ["lorem IPSUM sample*"])

        # Assert
        assert known == {"ut enim ad minim veniam"}

    def test_word_lock_files_are_skipped(self, tmp_path: Path) -> None:
        """When a `~$` lock file sits in the folder, collect_song_lines should not read it.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        (tmp_path / "~$lock.docx").write_bytes(b"x")

        # Act
        known, unreadable = check.collect_song_lines([tmp_path])

        # Assert
        assert (known, unreadable) == (set(), 0)


class TestFindMatches:
    """Tests of find_matches."""

    def test_it_returns_one_based_numbers_of_matching_lines(self) -> None:
        """When two of three lines are known, find_matches should return their numbers.

        Function under test: :func:`check_no_song_words.find_matches`
        """
        # Arrange
        known = {"lorem ipsum dolor sit amet"}
        lines = ["LOREM IPSUM, dolor sit amet!", "Other words here too", LOREM_LINE]

        # Act
        matches = check.find_matches(lines, known)

        # Assert
        assert matches == [1, 3]

    def test_a_short_line_never_matches(self) -> None:
        """When a known line is shorter than four words, find_matches should ignore it.

        Function under test: :func:`check_no_song_words.find_matches`
        """
        # Arrange & Act
        matches = check.find_matches(["Lorem ipsum dolor"], {"lorem ipsum dolor"})

        # Assert
        assert matches == []


class TestReadPathsFile:
    """Tests of read_paths_file."""

    def test_folders_and_skip_patterns_are_separated(self, tmp_path: Path) -> None:
        """When the file lists folders, comments and patterns, read_paths_file should split them.

        Function under test: :func:`check_no_song_words.read_paths_file`
        """
        # Arrange
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text(f"# comment\n\n{tmp_path}\n!Lorem Ipsum Sample*\n", encoding="utf-8")

        # Act
        config = check.read_paths_file(paths_file)

        # Assert
        assert config == check.PathsConfig([tmp_path], ["Lorem Ipsum Sample*"])

    def test_a_missing_file_raises(self, tmp_path: Path) -> None:
        """When the paths file does not exist, read_paths_file should raise FileNotFoundError.

        Function under test: :func:`check_no_song_words.read_paths_file`
        """
        # Arrange & Act & Assert
        with pytest.raises(FileNotFoundError):
            check.read_paths_file(tmp_path / ".songwords-paths")

    def test_a_missing_folder_raises_naming_it(self, tmp_path: Path) -> None:
        """When a listed folder does not exist, read_paths_file should raise naming it.

        Function under test: :func:`check_no_song_words.read_paths_file`
        """
        # Arrange
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text(f"{tmp_path / 'nowhere'}\n", encoding="utf-8")

        # Act & Assert
        with pytest.raises(NotADirectoryError, match="nowhere"):
            check.read_paths_file(paths_file)

    def test_a_file_with_no_folders_raises(self, tmp_path: Path) -> None:
        """When the paths file lists nothing, read_paths_file should raise FileNotFoundError.

        Function under test: :func:`check_no_song_words.read_paths_file`
        """
        # Arrange
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text("# nothing\n\n", encoding="utf-8")

        # Act & Assert
        with pytest.raises(FileNotFoundError, match="lists no folders"):
            check.read_paths_file(paths_file)


class TestMain:
    """Tests of main, the whole check against a stand-in songs folder."""

    def test_a_tracked_file_with_a_song_line_fails_and_names_the_file(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a tracked file holds a song line with other capitals and curly apostrophes, main should fail naming it.

        Function under test: :func:`check_no_song_words.main`
        """  # noqa: E501
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        tracked = tmp_path / "tracked.md"
        tracked.write_text(
            f"Nothing here\nLOREM IPSUM, dolor sit amet!\nLOREM IPSUM DON{RIGHT_QUOTE}T SIT AMET\n",
            encoding="utf-8",
        )

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        output = capsys.readouterr().out
        assert status == 1
        assert f"{tracked}:2:" in output
        assert f"{tracked}:3:" in output

    def test_it_never_prints_the_matching_words(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When it fails, main should print the file and line number but no word of the line.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        tracked = tmp_path / "tracked.txt"
        tracked.write_text("Ut enim ad minim veniam\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        captured = capsys.readouterr()
        everything = (captured.out + captured.err).lower()
        assert status == 1
        assert not any(word in everything for word in ("minim", "veniam", "enim"))

    def test_a_tracked_docx_with_a_song_line_fails(self, tmp_path: Path) -> None:
        """When a tracked `.docx` holds a song line, main should fail.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        tracked = tmp_path / "fixture.docx"
        _write_docx(tracked, ["Heading", "lorem ipsum DOLOR sit amet."])

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 1

    def test_a_copy_of_a_skipped_sample_file_passes(self, tmp_path: Path) -> None:
        """When the paths file skips the Lorem sample by name, main should accept its copy.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        songs = tmp_path / "songs"
        songs.mkdir()
        _write_docx(songs / "Lorem Ipsum Sample.docx", ["Lorem ipsum dolor sit amet"])
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text(f"{songs}\n!Lorem Ipsum Sample*\n", encoding="utf-8")
        (songs / "Real Song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")
        copy = tmp_path / "fixture.docx"
        _write_docx(copy, ["Lorem ipsum dolor sit amet"])

        # Act
        status = check.main(["--paths-file", str(paths_file), str(copy)])

        # Assert
        assert status == 0

    def test_clean_files_pass(self, tmp_path: Path) -> None:
        """When no tracked file holds a song line, main should return 0.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        tracked = tmp_path / "clean.md"
        tracked.write_text("Lorem ipsum dolor\nSed ut perspiciatis unde omnis\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 0

    def test_a_missing_paths_file_stops_with_a_clear_message(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the paths file is missing, main should return 2 and say how to create it.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange & Act
        status = check.main(["--paths-file", str(tmp_path / ".songwords-paths")])

        # Assert
        assert status == 2
        assert "Create .songwords-paths" in capsys.readouterr().err

    def test_a_missing_folder_stops_with_a_clear_message(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a listed folder is missing, main should return 2 and name the folder.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text(f"{tmp_path / 'gone'}\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file)])

        # Assert
        assert status == 2
        assert "gone" in capsys.readouterr().err
```

- [ ] **Step 2: Run the tests and see them fail**

```powershell
uv run pytest tests/unit/test_check_no_song_words.py --no-testmon -q
```

Expected: collection error `ModuleNotFoundError: No module named 'check_no_song_words'` and
`1 error`.

- [ ] **Step 3: Write the check**

Create `scripts/check_no_song_words.py`:

```python
"""Pre-commit check: no tracked file holds a line from the user's own song files.

Spec sections 7.1 and 12.4. The user's song and service folders are listed, one per line, in
the untracked file `.songwords-paths` in the repository root; a line starting with `!` there
is a file name pattern to skip, for the Lorem Ipsum sample files that tests/fixtures copies
(`!Lorem Ipsum Sample*`). Every line of four or more words in a `.docx`, `.txt` or `.cho` file
under those folders is collected. A tracked file fails when one of its lines is the same,
compared without regard to capital letters, punctuation or the kind of apostrophe. Shorter
lines, chord-only lines and road map header lines are not checked.

The check never prints a matching word. It prints the tracked file's name and the line
number, and counts. It cannot run in CI, which has no copy of the user's files; CI checks the
fixtures against a fixed Lorem Ipsum word list instead (tests/fitness/test_fixtures_lorem_only.py).

Exit status: 0 clean, 1 a tracked file holds a song line, 2 the setup is wrong (the paths file
or one of its folders is missing), so a check that could not run never passes quietly.
"""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from collections.abc import Iterable, Iterator, Sequence
from fnmatch import fnmatchcase
from pathlib import Path
from typing import NamedTuple
from xml.etree import ElementTree

__all__ = [
    "MIN_WORDS",
    "PATHS_FILE_NAME",
    "PathsConfig",
    "collect_song_lines",
    "docx_paragraphs",
    "find_matches",
    "is_chord_line",
    "is_road_map_line",
    "line_key",
    "main",
    "normalize_line",
    "read_lines",
    "read_paths_file",
]

MIN_WORDS = 4
PATHS_FILE_NAME = ".songwords-paths"
REPO_ROOT = Path(__file__).resolve().parents[1]

# What is read from the user's folders: the song files themselves.
SOURCE_SUFFIXES = frozenset({".docx", ".txt", ".cho"})
# What is read from tracked files: the same, plus text a song line could be pasted into.
TRACKED_SUFFIXES = SOURCE_SUFFIXES | {
    ".md",
    ".py",
    ".json",
    ".jsonc",
    ".toml",
    ".yml",
    ".yaml",
    ".xml",
    ".csv",
}

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_APOSTROPHES = "".join(chr(code) for code in (0x2019, 0x2018, 0x02BC, 0x02B9, 0x2032, 0xB4)) + "`"
_APOSTROPHE_TABLE = str.maketrans(dict.fromkeys(_APOSTROPHES, "'"))
_CHORD_NAME = (
    r"(?:[A-G][#b]?|[#b]?[1-7])"  # root: a letter, or a number in a numbers chart
    r"(?:maj|min|m|M|dim|aug|sus|add|\+|-)*\d*(?:\(?[#b]?\d+\)?)*"  # quality and extensions
    r"(?:/(?:[A-G][#b]?|[#b]?[1-7]))?"  # bass note
)
_CHORD_TOKEN = re.compile(rf"^(?:{_CHORD_NAME}|\||[xX]\d+|\|\||/)$")
_CHORD_BRACKET = re.compile(r"\[[^\]]*\]")
# A road map header line: `V1-C-V2-C  72 bpm  Key: G`. It names the order of sections, not words.
_ROAD_MAP_LINE = re.compile(r"^\s*(?:[A-Z]{1,3}\d?\s*-\s*)+[A-Z]{1,3}\d?(?:\s|$)")


class PathsConfig(NamedTuple):
    """The contents of the `.songwords-paths` file."""

    folders: list[Path]
    skip_names: list[str]


def normalize_line(text: str) -> str:
    """Return `text` lower-cased, with every apostrophe removed and other punctuation as a space.

    Two lines that differ only in capital letters, punctuation or the kind of apostrophe
    (straight, curly, a grave accent) normalize to the same string.
    """
    folded = text.translate(_APOSTROPHE_TABLE).casefold().replace("'", "")
    return " ".join(re.sub(r"[\W_]+", " ", folded).split())


def is_chord_line(text: str) -> bool:
    """Return True when every token of `text` is a chord name, a bar line or a repeat mark.

    Such a line (`G  D/F#  Em7 | C`, `1  5/7  6m  4`) says nothing about song words, and a
    chord-only line of four chords would otherwise match any other chart's.
    """
    tokens = text.split()
    return bool(tokens) and all(_CHORD_TOKEN.match(token) for token in tokens)


def is_road_map_line(text: str) -> bool:
    """Return True when `text` starts with a road map (`V1-C-V2-C  72 bpm  Key: G`).

    The header line of a chart names the order of its sections and its tempo, not words, and
    the same header could stand in a fixture and in a real song.
    """
    return _ROAD_MAP_LINE.match(text) is not None


def line_key(text: str) -> str | None:
    """Return the normalized form of `text` when it counts as a song line, else None.

    A line counts when it has `MIN_WORDS` or more words and is neither a chord-only line nor
    a road map header line.
    """
    if is_chord_line(text) or is_road_map_line(text):
        return None
    normalized = normalize_line(text)
    if len(normalized.split()) < MIN_WORDS:
        return None
    return normalized


def docx_paragraphs(path: Path) -> list[str]:
    """Return the text lines of a `.docx` file's body, one per paragraph or line break.

    Reads `word/document.xml` from the zip. A tab becomes a space and a line break splits
    the paragraph. Raises `zipfile.BadZipFile`, `KeyError` or `ElementTree.ParseError` for a
    file that is not a readable Word document.
    """
    with zipfile.ZipFile(path) as archive:
        root = ElementTree.fromstring(archive.read("word/document.xml"))
    lines: list[str] = []
    for paragraph in root.iter(f"{_W}p"):
        parts: list[str] = []
        for element in paragraph.iter():
            if element.tag == f"{_W}t":
                parts.append(element.text or "")
            elif element.tag == f"{_W}tab":
                parts.append(" ")
            elif element.tag in (f"{_W}br", f"{_W}cr"):
                parts.append("\n")
        lines.extend("".join(parts).split("\n"))
    return lines


def read_lines(path: Path) -> list[str]:
    """Return the text lines of `path`, or an empty list for a suffix this check ignores.

    A `.cho` file has its inline chords (`[G]`) removed and its `{directive}` lines and `#`
    comment lines dropped, so what remains is the words as sung. Raises `OSError` and the
    errors of `docx_paragraphs` for an unreadable file.
    """
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return docx_paragraphs(path)
    if suffix not in TRACKED_SUFFIXES:
        return []
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    lines = text.splitlines()
    if suffix == ".cho":
        lines = [
            _CHORD_BRACKET.sub("", line)
            for line in lines
            if not line.lstrip().startswith(("{", "#"))
        ]
    return lines


def _is_skipped(name: str, skip_names: Sequence[str]) -> bool:
    """Return True when `name` matches one of the `skip_names` patterns, ignoring case."""
    return any(fnmatchcase(name.lower(), pattern.lower()) for pattern in skip_names)


def _song_files(folders: Iterable[Path], skip_names: Sequence[str]) -> Iterator[Path]:
    """Yield every song file under `folders`, skipping `~$` lock files and `skip_names`."""
    for folder in folders:
        for path in sorted(folder.rglob("*")):
            if (
                path.is_file()
                and path.suffix.lower() in SOURCE_SUFFIXES
                and not path.name.startswith("~$")
                and not _is_skipped(path.name, skip_names)
            ):
                yield path


def collect_song_lines(
    folders: Iterable[Path], skip_names: Sequence[str] = ()
) -> tuple[set[str], int]:
    """Return the normalized song lines under `folders`, and how many files could not be read.

    Files whose name matches a pattern in `skip_names` (`Lorem Ipsum Sample*`) are not read:
    they are the Lorem Ipsum samples that tests/fixtures holds copies of. An unreadable file
    (a corrupt `.docx`, a file another program has locked) is counted, not fatal: one broken
    old chart must not stop every commit. The count is reported by `main`.
    """
    known: set[str] = set()
    unreadable = 0
    for path in _song_files(folders, skip_names):
        try:
            lines = read_lines(path)
        except (OSError, zipfile.BadZipFile, KeyError, ElementTree.ParseError):
            unreadable += 1
            continue
        for line in lines:
            key = line_key(line)
            if key is not None:
                known.add(key)
    return known, unreadable


def find_matches(lines: Iterable[str], known: set[str]) -> list[int]:
    """Return the 1-based numbers of the `lines` whose normalized form is in `known`."""
    matches: list[int] = []
    for number, line in enumerate(lines, start=1):
        key = line_key(line)
        if key is not None and key in known:
            matches.append(number)
    return matches


def read_paths_file(paths_file: Path) -> PathsConfig:
    """Return the folders and the skipped file names listed in `paths_file`.

    One entry per line. A line starting with `#` is a comment; a line starting with `!` is a
    file name pattern to skip (`!Lorem Ipsum Sample*`); any other line is a folder. Raises
    `FileNotFoundError` when the file is missing or lists no folder, and `NotADirectoryError`
    naming the first listed folder that does not exist.
    """
    if not paths_file.is_file():
        raise FileNotFoundError(str(paths_file))
    folders: list[Path] = []
    skip_names: list[str] = []
    for raw in paths_file.read_text(encoding="utf-8-sig").splitlines():
        entry = raw.strip()
        if not entry or entry.startswith("#"):
            continue
        if entry.startswith("!"):
            skip_names.append(entry[1:].strip())
            continue
        folder = Path(entry)
        if not folder.is_dir():
            raise NotADirectoryError(entry)
        folders.append(folder)
    if not folders:
        raise FileNotFoundError(f"{paths_file} lists no folders")
    return PathsConfig(folders, skip_names)


def main(argv: Sequence[str] | None = None) -> int:
    """Check the tracked files named in `argv` against the user's song folders.

    Returns 0 when no file holds a song line, 1 when one does, 2 when the setup is wrong.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0] if __doc__ else None)
    parser.add_argument("files", nargs="*", type=Path, help="tracked files to check")
    parser.add_argument(
        "--paths-file",
        type=Path,
        default=REPO_ROOT / PATHS_FILE_NAME,
        help=f"file listing the user's song folders (default: {PATHS_FILE_NAME} in the repo root)",
    )
    args = parser.parse_args(argv)

    try:
        config = read_paths_file(args.paths_file)
    except FileNotFoundError as error:
        print(
            f"no-song-words: cannot run. {error} is missing or empty. Create {PATHS_FILE_NAME} "
            "in the repository root with one song or service folder per line.",
            file=sys.stderr,
        )
        return 2
    except NotADirectoryError as error:
        print(
            f"no-song-words: cannot run. The folder {error} listed in {args.paths_file} "
            "does not exist or is not a folder. Fix the line or remove it.",
            file=sys.stderr,
        )
        return 2

    known, unreadable = collect_song_lines(config.folders, config.skip_names)
    if unreadable:
        print(f"no-song-words: {unreadable} song file(s) could not be read and were skipped.")
    if not known:
        print(
            f"no-song-words: cannot run. No song lines found under the folders in "
            f"{args.paths_file}.",
            file=sys.stderr,
        )
        return 2

    failed = False
    for path in args.files:
        if path.suffix.lower() not in TRACKED_SUFFIXES or not path.is_file():
            continue
        try:
            lines = read_lines(path)
        except (OSError, zipfile.BadZipFile, KeyError, ElementTree.ParseError):
            print(f"{path}: could not be read, so it was not checked", file=sys.stderr)
            failed = True
            continue
        for number in find_matches(lines, known):
            print(f"{path}:{number}: this line is a line from your song files")
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run the tests and see them pass**

```powershell
uv run pytest tests/unit/test_check_no_song_words.py --no-testmon -q
```

Expected: `47 passed`.

- [ ] **Step 5: Let mypy and the hook cover `scripts`**

In `pyproject.toml`, under `[tool.mypy]`, change the line `files = ["src", "tests"]` to:

```toml
files = ["src", "tests", "scripts"]
```

In `.pre-commit-config.yaml`, under the `repo: local` hooks, insert this hook between the
`lint-imports` hook and the `gitleaks` hook:

```yaml
      # Spec sections 7.1 and 12.4: fails when a tracked file holds a line of four or more
      # words from the user's own song and service folders (listed in the untracked
      # .songwords-paths file; see scripts/check_no_song_words.py). It never prints the
      # words, only file and line number.
      - id: no-song-words
        name: no song words in tracked files
        entry: uv run python scripts/check_no_song_words.py
        language: system
        files: \.(docx|txt|cho|md|py|json|jsonc|toml|ya?ml|xml|csv)$
```

Run the checks:

```powershell
uv run ruff format --check .
uv run ruff check .
uv run mypy
```

Expected: `14 files already formatted`, `All checks passed!`, `Success: no issues found in 14 source files`.

- [ ] **Step 6: Write the failing test for the Lorem Ipsum fixtures**

Create `tests/fitness/test_fixtures_lorem_only.py`. `TestForeignWords` covers the spec rows: a
`.cho` lyric word that is not on the list is reported with its name, and structure (directive
names, section labels, chord names, annotations, road map tokens, the CCLI line's fixed
wording) is not. `TestRepositoryFixtures` is the real check over `tests/fixtures`.

```python
"""Fitness functions: every `.cho` and `.docx` fixture holds only Lorem Ipsum words (spec 12.4)."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from tests.fitness.lorem_check import (
    FIXTURES,
    LOREM_WORDS_FILE,
    fixture_files,
    foreign_words,
    load_lorem_words,
)

COPYRIGHT_SIGN = chr(0xA9)


def _write_docx(path: Path, paragraphs: list[str]) -> None:
    """Write a minimal `.docx` whose body holds one paragraph per string in `paragraphs`."""
    body = "".join(f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>" for text in paragraphs)
    document = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document)


class TestForeignWords:
    """Tests of foreign_words."""

    def test_a_cho_lyric_word_not_on_the_list_is_named(self, tmp_path: Path) -> None:
        """When a `.cho` lyric holds a word that is not Lorem, foreign_words should name it.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """
        # Arrange
        path = tmp_path / "bad.cho"
        path.write_text("[G]Lorem ipsum\n[C]Dolor banana amet\n", encoding="utf-8")

        # Act
        found = foreign_words(path, load_lorem_words())

        # Assert
        assert found == [(2, "banana")]

    def test_structure_is_not_checked(self, tmp_path: Path) -> None:
        """When a `.cho` holds directive names, labels, chords and annotations, foreign_words should be empty.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """  # noqa: E501
        # Arrange
        path = tmp_path / "ok.cho"
        path.write_text(
            "{title: Lorem Ipsum}\n{start_of_verse: Pre-Chorus 2}\n{x_arrangement: blues}\n"
            "{x_roadmap: V1-PC-X}\n{meta: ccli 0000000}\n{comment_italic: modulate to A}\n"
            "# a ChordPro comment\n[Am7]Lorem [D/F#]ipsum [*cresc.]dolor\n{end_of_verse}\n",
            encoding="utf-8",
        )

        # Act
        found = foreign_words(path, load_lorem_words())

        # Assert
        assert found == []

    def test_a_directive_value_that_is_words_is_checked(self, tmp_path: Path) -> None:
        """When a `{title}` holds a word that is not Lorem, foreign_words should name it.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """
        # Arrange
        path = tmp_path / "bad.cho"
        path.write_text("{title: Lorem Banana}\n", encoding="utf-8")

        # Act
        found = foreign_words(path, load_lorem_words())

        # Assert
        assert found == [(1, "Banana")]

    def test_a_docx_word_not_on_the_list_is_named_and_chord_lines_are_skipped(
        self, tmp_path: Path
    ) -> None:
        """When a `.docx` holds a foreign word and a chord line, foreign_words should name only the word.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """  # noqa: E501
        # Arrange
        path = tmp_path / "bad.docx"
        _write_docx(
            path,
            [
                "V1-C-V2-C  72 bpm  Key: G",
                "G   D/F#   Em7   C",
                "Lorem ipsum banana",
                f"CCLI Song # 0000000 {COPYRIGHT_SIGN} 0000 Lorem Ipsum Publishing CCLI License #",
            ],
        )

        # Act
        found = foreign_words(path, load_lorem_words())

        # Assert
        assert found == [(3, "banana")]

    def test_another_kind_of_file_is_refused(self, tmp_path: Path) -> None:
        """When given a file that is neither `.cho` nor `.docx`, foreign_words should raise.

        Function under test: :func:`tests.fitness.lorem_check.foreign_words`
        """
        # Arrange
        path = tmp_path / "a.txt"
        path.write_text("Lorem", encoding="utf-8")

        # Act & Assert
        with pytest.raises(ValueError, match=r"only \.cho and \.docx"):
            foreign_words(path, load_lorem_words())


class TestFixtureFiles:
    """Tests of fixture_files."""

    def test_it_finds_cho_and_docx_files_in_subfolders_only(self, tmp_path: Path) -> None:
        """When a tree holds `.cho`, `.docx`, `.txt` and lock files, fixture_files should list the first two.

        Function under test: :func:`tests.fitness.lorem_check.fixture_files`
        """  # noqa: E501
        # Arrange
        (tmp_path / "deep").mkdir()
        for name in ("a.cho", "deep/b.DOCX", "c.txt", "~$d.docx"):
            (tmp_path / name).write_bytes(b"")

        # Act
        found = fixture_files(tmp_path)

        # Assert
        assert [path.name for path in found] == ["a.cho", "b.DOCX"]


class TestRepositoryFixtures:
    """The real fixtures under tests/fixtures."""

    def test_the_scan_finds_the_fixtures(self) -> None:
        """Rule under test: the fixture scan is not empty, so a moved folder cannot pass it vacuously."""  # noqa: E501
        # Arrange & Act
        names = [path.name for path in fixture_files()]

        # Assert
        assert "lorem_check_sample.cho" in names

    def test_every_fixture_holds_only_lorem_words(self) -> None:
        """Rule under test: no `.cho` or `.docx` fixture holds a word outside the Lorem Ipsum list."""  # noqa: E501
        # Arrange
        lorem = load_lorem_words()

        # Act
        problems = {
            str(path.relative_to(FIXTURES)): foreign_words(path, lorem) for path in fixture_files()
        }

        # Assert
        assert {name: words for name, words in problems.items() if words} == {}

    def test_the_word_list_is_plain_sorted_lower_case_words(self) -> None:
        """Rule under test: lorem_words.txt is one lower-case Latin word per line, sorted, unique."""  # noqa: E501
        # Arrange
        lines = LOREM_WORDS_FILE.read_text(encoding="utf-8").splitlines()

        # Act
        bad = [line for line in lines if not (line.isascii() and line.isalpha() and line.islower())]

        # Assert
        assert bad == []
        assert lines == sorted(set(lines))
        assert len(lines) >= 100
```

- [ ] **Step 7: Run the test and see it fail**

```powershell
uv run pytest tests/fitness/test_fixtures_lorem_only.py --no-testmon -q
```

Expected: collection error `ModuleNotFoundError: No module named 'tests.fitness.lorem_check'`
and `1 error`.

- [ ] **Step 8: Write the fixtures and the checker**

Create `tests/fixtures/lorem_words.txt`. It is the standard Lorem Ipsum vocabulary (the public
domain Latin passages every Lorem Ipsum generator uses) plus `solum`; one word per line, sorted:

```text
a
ab
ac
accusantium
ad
adde
adipisci
adipiscing
aenean
aliqua
aliquam
aliquet
aliquid
aliquip
amet
anim
ante
aperiam
architecto
arcu
aspernatur
augue
aut
aute
autem
beatae
bibendum
blandit
cillum
commodi
commodo
condimentum
consectetur
consequat
consequatur
consequuntur
corporis
cras
culpa
cum
cupidatat
curabitur
cursus
dapibus
deserunt
dicta
dictum
dis
do
dolor
dolore
dolorem
doloremque
dolores
donec
dui
duis
ea
eaque
eget
eius
eiusmod
eleifend
elementum
elit
enim
eos
eros
error
esse
est
et
etiam
eu
eum
ex
excepteur
exercitation
exercitationem
explicabo
faucibus
felis
feugiat
fringilla
fugiat
fugit
hendrerit
ictus
id
illo
illum
imperdiet
in
incid
incididunt
incidunt
integer
inventore
ipsa
ipsam
ipsum
irure
iste
iure
justo
labore
laboriosam
laboris
laborum
laoreet
lau
laudantium
leo
libero
ligula
linea
lorem
luctus
maecenas
magna
magnam
magni
magnis
massa
mauris
metus
minim
minima
modi
molestiae
mollis
mollit
montes
mus
nam
nascetur
natoque
natus
nec
nemo
neque
nesciunt
nibh
nihil
nisi
non
nostrud
nostrum
nulla
nullam
numquam
nunc
occaecat
odio
odit
officia
om
omnes
omnis
orci
pariatur
parturient
pede
pellentesque
penatibus
perspiciatis
phasellus
porro
porttitor
pretium
proident
pulvinar
quae
quaerat
quam
quasi
qui
quia
quis
quisquam
quisque
quo
ratione
rem
repre
reprehenderit
rhoncus
ridiculus
rutrum
sagittis
sapien
sed
sem
semper
sequi
sint
sit
sociis
sodales
solum
sunt
suscipit
tellus
tempor
tempora
tempus
tincidunt
totam
ullam
ullamco
ullamcorper
ultricies
unde
unus
ut
varius
vel
velit
venenatis
veniam
veritatis
vitae
vivamus
viverra
voluptas
voluptat
voluptate
voluptatem
vulputate
```

Create `tests/fixtures/lorem_check_sample.cho`:

```text
{title: Lorem Ipsum Dolor Sit}
{composer: Consectetur Adipiscing, Tempor Incididunt}
{copyright: 0000 Lorem Ipsum Publishing}
{meta: ccli 0000000}
{key: G}
{tempo: 60}
{x_roadmap: I-V1-C-V1-C}

{comment_italic: intro: last line of Verse 1}

{start_of_verse: Verse 1}
{comment_italic: lorem solum}
[G]Lorem ipsum dolor [G/B]sit am[C]et
[C]Dolor [D]sit amet [G]lorem [*cresc.]
{end_of_verse}

{start_of_chorus}
[C]Dolor [D]sit amet [Em]lorem
{end_of_chorus}

{start_of_verse: Interlude}
[G] [D] | [C]
{end_of_verse}
```

Create `tests/fitness/lorem_check.py`:

```python
"""Finds words in `.cho` and `.docx` fixtures that are not Lorem Ipsum (spec section 12.4).

Everything a fixture holds must be a word from tests/fixtures/lorem_words.txt, except the
structure the toolkit itself writes or reads: directive names, section labels, chord names,
the cues of the rules document, road map tokens and the fixed wording of the CCLI line.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

from check_no_song_words import docx_paragraphs, is_chord_line

__all__ = [
    "EXEMPT_WORDS",
    "FIXTURES",
    "LOREM_WORDS_FILE",
    "fixture_files",
    "foreign_words",
    "load_lorem_words",
]

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
LOREM_WORDS_FILE = FIXTURES / "lorem_words.txt"

# Structural words, lower case: section labels (`Verse 1`, `Pre-Chorus`), the cues of the rules
# document (`modulate to`, `capo`, `intro: last line of Verse 1`), the labels of the header
# line (`bpm`, `Key`), the fixed wording of the CCLI line, and `music` / `publishing`, the
# two owner words of the spec's fixture copyright (`0000 Lorem Ipsum Publishing`). A word is
# added here only when the toolkit itself writes or reads it, never because a fixture happens
# to use it; a fixture's own words must be Lorem.
EXEMPT_WORDS = frozenset(
    {
        "verse",
        "chorus",
        "bridge",
        "pre",
        "intro",
        "ending",
        "outro",
        "tag",
        "interlude",
        "instrumental",
        "refrain",
        "reading",
        "modulate",
        "to",
        "capo",
        "last",
        "line",
        "of",
        "time",
        "times",
        "key",
        "bpm",
        "ccli",
        "song",
        "license",
        "admin",
        "by",
        "inc",
        "cresc",
        "x",
        "st",
        "music",
        "publishing",
    }
)

# Directives whose value is structure, not words: section labels, the key, tempo and time,
# the CCLI number, the road map, the arrangement name and chord definitions.
_STRUCTURAL_VALUE = re.compile(
    r"^(?:start_of_.*|end_of_.*|so[cvbt]|eo[cvbt]|key|tempo|time|capo|meta|define|chord"
    r"|x_roadmap|x_arrangement)$"
)
_DIRECTIVE = re.compile(r"^\s*\{\s*([\w-]+)\s*(?::\s*(.*?))?\s*\}\s*$")
_CHORD_BRACKET = re.compile(r"\[[^\]]*\]")
_WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)*")
_APOSTROPHE_TABLE = str.maketrans(dict.fromkeys((chr(0x2019), chr(0x2018), chr(0xB4), "`"), "'"))


def load_lorem_words(path: Path = LOREM_WORDS_FILE) -> frozenset[str]:
    """Return the Lorem Ipsum words in `path`, one lower-case word per line."""
    return frozenset(
        line.strip().lower()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    )


def fixture_files(root: Path = FIXTURES) -> list[Path]:
    """Return every `.cho` and `.docx` file under `root`, skipping Word's `~$` lock files."""
    return sorted(
        path
        for path in root.rglob("*")
        if path.is_file()
        and path.suffix.lower() in {".cho", ".docx"}
        and not path.name.startswith("~$")
    )


def _cho_texts(path: Path) -> Iterator[tuple[int, str]]:
    """Yield `(line number, text that must be Lorem)` for each line of a ChordPro file."""
    for number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        directive = _DIRECTIVE.match(line)
        if directive:
            name, value = directive.group(1), directive.group(2)
            if value and not _STRUCTURAL_VALUE.match(name):
                yield number, value
            continue
        yield number, _CHORD_BRACKET.sub("", line)


def _docx_texts(path: Path) -> Iterator[tuple[int, str]]:
    """Yield `(paragraph number, text that must be Lorem)` for each non-chord paragraph."""
    for number, line in enumerate(docx_paragraphs(path), start=1):
        if not is_chord_line(line):
            yield number, line


def _is_road_map_token(word: str) -> bool:
    """Return True for a road map token: one to three capital letters (`V`, `C`, `PC`, `X`)."""
    return word.isupper() and len(word) <= 3


def foreign_words(path: Path, lorem: frozenset[str]) -> list[tuple[int, str]]:
    """Return `(line number, word)` for each word in `path` that is neither Lorem nor structure.

    Raises `ValueError` for a file that is neither `.cho` nor `.docx`.
    """
    suffix = path.suffix.lower()
    if suffix == ".cho":
        texts = _cho_texts(path)
    elif suffix == ".docx":
        texts = _docx_texts(path)
    else:
        raise ValueError(f"{path.name}: only .cho and .docx fixtures are checked")
    found: list[tuple[int, str]] = []
    for number, text in texts:
        for word in _WORD.findall(text.translate(_APOSTROPHE_TABLE)):
            if word.lower() in lorem or word.lower() in EXEMPT_WORDS or _is_road_map_token(word):
                continue
            found.append((number, word))
    return found
```

- [ ] **Step 9: Run the tests and see them pass**

```powershell
uv run pytest tests/fitness/test_fixtures_lorem_only.py --no-testmon -q
```

Expected: `9 passed`.

- [ ] **Step 10: Run every gate command by hand**

```powershell
uv run ruff format --check .
uv run ruff check .
uv run lint-imports
uv run mypy
uv run pytest -q --no-testmon -m "not local"
uv run pytest tests/fitness/ --no-testmon -n auto -q
```

Expected: all clean, then `92 passed`, then `45 passed`.

- [ ] **Step 11: Create the untracked list of song folders and run the hook**

Ask the user for the full paths of the folders that hold their song files and service
documents (the Songs folder and the folder of service descriptions); do not guess them. Create
`.songwords-paths` in the repository root, one folder per line, then a skip line for the
Lorem Ipsum sample files that `tests/fixtures` copies. The file is gitignored; check that
`git status` does not list it.

```text
C:\path\to\the\songs\folder
C:\path\to\the\service\documents\folder
!Lorem Ipsum Sample*
```

Run the hook over every tracked file:

```powershell
git add pyproject.toml .pre-commit-config.yaml scripts tests
uv run pre-commit run no-song-words --all-files
```

Expected: `no song words in tracked files....Passed`, perhaps with a note that some song files
could not be read and were skipped. A failure lists `<tracked file>:<line number>: this line is
a line from your song files` and no words. Open that line in the named file and replace it
with Lorem Ipsum text; if the line is a Lorem Ipsum sample copy, make sure the `!` line above
matches the sample's file name. A message that starts `no-song-words: cannot run` means
`.songwords-paths` or one of its folders is missing, and the hook fails on purpose.

The hook reads every `.docx` under the listed folders each time it runs, so a commit takes a
few seconds longer. If that becomes slow, measure it before adding a cache.

- [ ] **Step 12: Commit**

```powershell
git add pyproject.toml .pre-commit-config.yaml scripts tests
git commit -m "feat: check that no song words reach the repository"
```

Check afterward with `git log --oneline -1` that the commit landed.

---

### Task 3: Sizes and placement constants (`profile`)

`profile` is the one place sizes, page setup and placement constants live. Every number in it
is copied from the rules document, and a `local` test reads the rules document and fails when
the two differ. Widths are integers in millipoints (thousandths of a point). Font sizes are in
points. Page lengths are in twentieths of a point (twips), as Word stores them, so
`column_width` converts: 1 twip is 50 millipoints.

Facts worked out from the rules document, which the tests below pin:

- A chart column is (12240 - 288 - 288 - 144) / 2 = 5760 twips = 288 pt = **288000**
  millipoints (rules 1.1: "4.0 in wide").
- A packet column is (12240 - 432 - 720 - 144) / 2 = 5472 twips = 273.6 pt = **273600**
  millipoints (rules 3A item 1 margins; item 10 calls it "the 3.8 in column").
- The rules document has no title-break or authors-break size for large print, so
  `CHART_LARGE_PRINT` and `PACKET_LARGE_PRINT` keep the regular chart's (14 and 12). The test
  does not check those two fields for large print because no row of the document gives them.
- The rules document says superscripts are "about two-thirds size"; the 65 percent in
  `SUPERSCRIPT_WIDTH_PERCENT` comes from the spec (section 5 rule 7), so the local test does
  not check it.
- `CCLI_LICENSE`, `CONTAINER_FOLDERS` and `MASHUP_PREFIX` come from the spec (sections 4.3 and
  1.5); the rules document does not hold them, so the local test does not check them.

**Files:**
- Create: `src/songsheets/profile.py`
- Test: `tests/unit/test_profile.py` (ordinary unit tests)
- Test: `tests/unit/test_profile_rules_document.py` (marked `local`; reads the rules document)

**Interfaces:**
- Consumes: nothing (standard library only). The pytest marker `local` is registered in
  `pyproject.toml` by the project scaffold task.
- Produces, all in `songsheets.profile`:
  - `ALLOWANCE: int = 800`, `MIN_CHORD_GAP_SPACES: int = 2`, `TIGHT_CHORD_GAP_SPACES: int = 1`,
    `FINE_SPACE_SIZES_PT: tuple[float, ...] = (2, 4, 6, 8, 10)`,
    `SUPERSCRIPT_WIDTH_PERCENT: int = 65`, `SPACED_HYPHEN: str = " - "`,
    `CCLI_LICENSE: str = "00000"`, `CONTAINER_FOLDERS = ("Christmas songs", "Psalms")`,
    `MASHUP_PREFIX = "mashup"`, `TWIPS_TO_MILLIPOINTS: int = 50`
  - `LABELS: tuple[str, ...]` (13 labels), `ROADMAP_TOKENS: dict[str, str]` (8 initials)
  - `@dataclass(frozen=True) class SheetProfile` with fields `name`, `title_pt`,
    `title_break_pt`, `authors_pt`, `authors_break_pt`, `body_pt`, `spacer_pt`, `ccli_pt`,
    `page_width`, `page_height`, `margin_top`, `margin_bottom`, `margin_left`, `margin_right`,
    `columns`, `column_gap` (all required), and optional (default `None`) `small_word_pt`,
    `cue_pt`, `repeat_marker_pt`, `repeat_marker_break_pt`, `blank_slide_note_pt`,
    `footer_license_pt`, `footer_page_number_pt`; property `column_width -> int` (millipoints)
  - Instances `CHART`, `CHART_LARGE_PRINT`, `SLIDE_LYRICS`, `CONGREGATION_LYRICS`, `PACKET`,
    `PACKET_LARGE_PRINT`

- [ ] **Step 1: Write the ordinary unit tests**

Create `tests/unit/test_profile.py`:

```python
"""Unit tests for songsheets.profile."""

from __future__ import annotations

import dataclasses

import pytest

from songsheets import profile
from songsheets.profile import (
    CHART,
    CHART_LARGE_PRINT,
    CONGREGATION_LYRICS,
    PACKET,
    PACKET_LARGE_PRINT,
    SLIDE_LYRICS,
    SheetProfile,
)

ALL_PROFILES = [
    CHART,
    CHART_LARGE_PRINT,
    SLIDE_LYRICS,
    CONGREGATION_LYRICS,
    PACKET,
    PACKET_LARGE_PRINT,
]


class TestColumnWidth:
    """Tests of the column_width property."""

    @pytest.mark.parametrize("sheet", [CHART, CHART_LARGE_PRINT, SLIDE_LYRICS, CONGREGATION_LYRICS])
    def test_chart_page_column_is_four_inches(self, sheet: SheetProfile) -> None:
        """When the page has 0.2 in side margins, column_width should be 4.0 in.

        Function under test: :attr:`songsheets.profile.SheetProfile.column_width`
        """
        assert sheet.column_width == 288_000

    @pytest.mark.parametrize("sheet", [PACKET, PACKET_LARGE_PRINT])
    def test_packet_column_is_three_point_eight_inches(self, sheet: SheetProfile) -> None:
        """When the page has 0.3 in left and 0.5 in right margins, column_width should be 3.8 in.

        Function under test: :attr:`songsheets.profile.SheetProfile.column_width`
        """
        # 12240 - 432 - 720 - 144 = 10944 twips, shared by two columns = 5472 twips = 273.6 pt
        assert sheet.column_width == 273_600

    def test_one_column_has_no_gap_to_subtract(self) -> None:
        """When the page has one column, column_width should be the whole text width.

        Function under test: :attr:`songsheets.profile.SheetProfile.column_width`
        """
        # Arrange
        one_column = dataclasses.replace(CHART, columns=1)

        # Act
        width = one_column.column_width

        # Assert
        assert width == (12240 - 288 - 288) * 50


class TestSheetProfile:
    """Tests of the SheetProfile instances as a whole."""

    @pytest.mark.parametrize("sheet", ALL_PROFILES)
    def test_every_profile_is_two_columns_on_us_letter(self, sheet: SheetProfile) -> None:
        """When any profile is read, SheetProfile should describe two columns on US Letter.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        assert (sheet.page_width, sheet.page_height, sheet.columns, sheet.column_gap) == (
            12240,
            15840,
            2,
            144,
        )

    def test_profile_is_immutable(self) -> None:
        """When a field of a profile is assigned, SheetProfile should raise.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        sheet = CHART

        # Act / Assert
        with pytest.raises(dataclasses.FrozenInstanceError):
            sheet.body_pt = 99  # type: ignore[misc]

    def test_large_print_chart_is_larger_than_the_regular_chart(self) -> None:
        """When the two chart profiles are compared, SheetProfile should give large print more.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        assert (CHART_LARGE_PRINT.body_pt, CHART_LARGE_PRINT.title_pt) == (14, 18)
        assert (CHART.body_pt, CHART.title_pt) == (12, 16)

    def test_only_the_slide_sheet_has_a_repeat_marker(self) -> None:
        """When every profile is read, SheetProfile should give a repeat marker to slides only.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        with_marker = [sheet.name for sheet in ALL_PROFILES if sheet.repeat_marker_pt]

        # Assert
        assert with_marker == ["slide-lyrics"]

    def test_only_the_packets_have_a_footer(self) -> None:
        """When every profile is read, SheetProfile should give a footer to the packets only.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        with_footer = [sheet.name for sheet in ALL_PROFILES if sheet.footer_license_pt]

        # Assert
        assert with_footer == ["packet", "packet-large-print"]


class TestConstants:
    """Tests of the module constants."""

    def test_placement_constants(self) -> None:
        """When the placement constants are read, profile should hold the house values.

        Function under test: :data:`songsheets.profile.ALLOWANCE`
        """
        assert profile.ALLOWANCE == 800
        assert profile.MIN_CHORD_GAP_SPACES == 2
        assert profile.TIGHT_CHORD_GAP_SPACES == 1
        assert profile.FINE_SPACE_SIZES_PT == (2, 4, 6, 8, 10)
        assert profile.SUPERSCRIPT_WIDTH_PERCENT == 65
        assert profile.SPACED_HYPHEN == " - "

    def test_folder_constants(self) -> None:
        """When the folder constants are read, profile should hold the catalog's names.

        Function under test: :data:`songsheets.profile.CONTAINER_FOLDERS`
        """
        assert profile.CONTAINER_FOLDERS == ("Christmas songs", "Psalms")
        assert profile.MASHUP_PREFIX == "mashup"
        assert profile.CCLI_LICENSE == "00000"

    def test_labels_include_refrain_and_reading(self) -> None:
        """When the label list is read, LABELS should hold the thirteen spellings.

        Function under test: :data:`songsheets.profile.LABELS`
        """
        assert len(profile.LABELS) == 13
        assert "Refrain" in profile.LABELS
        assert "Reading" in profile.LABELS

    def test_road_map_tokens_cover_the_eight_initials(self) -> None:
        """When the road map table is read, ROADMAP_TOKENS should map eight initials.

        Function under test: :data:`songsheets.profile.ROADMAP_TOKENS`
        """
        assert sorted(profile.ROADMAP_TOKENS) == ["B", "C", "E", "I", "O", "P", "R", "V"]
```

- [ ] **Step 2: Write the rules document test**

It reads the rules document from the path in the environment variable `SONGSHEETS_RULES_DOC`
and fails (never skips) with a clear message when the variable is unset or the file is missing.
It parses the markdown tables and lists of sections 1.1, 2.1, 2.2, 2.3, 2.6, 3.1, 3.2, 3A and 4,
so a renumbered or reworded rules document fails loudly instead of passing on nothing.

Create `tests/unit/test_profile_rules_document.py`:

```python
"""Tests that songsheets.profile equals the house rules document, read from the file itself."""

from __future__ import annotations

import functools
import os
import re
from pathlib import Path

import pytest

from songsheets import profile
from songsheets.profile import (
    CHART,
    CHART_LARGE_PRINT,
    CONGREGATION_LYRICS,
    PACKET,
    SLIDE_LYRICS,
    SheetProfile,
)

pytestmark = pytest.mark.local

RULES_DOC_ENV = "SONGSHEETS_RULES_DOC"
HEADING = re.compile(r"^#{2,3} (\d+A?(?:\.\d+)?)\.?\s")
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3}


@functools.cache
def _rules_text() -> str:
    """Return the rules document's text, failing with a clear message when it is not there."""
    value = os.environ.get(RULES_DOC_ENV)
    if not value:
        pytest.fail(
            f"{RULES_DOC_ENV} is not set. Set it to the path of "
            "'Song Sheet Formatting Rules.md' (in Songs/__About, Other/Template)."
        )
    path = Path(value)
    if not path.is_file():
        pytest.fail(f"{RULES_DOC_ENV} points at {path}, which is not a file.")
    return path.read_text(encoding="utf-8")


def _section(number: str) -> list[str]:
    """Return the lines under the heading numbered ``number`` (for example ``2.6``).

    Fails the test when the heading is not in the document, so a renumbered rules document
    is reported instead of read as empty.
    """
    lines: list[str] = []
    inside = False
    for line in _rules_text().splitlines():
        match = HEADING.match(line)
        if match:
            inside = match.group(1) == number
            continue
        if inside:
            lines.append(line)
    if not lines:
        pytest.fail(f"the rules document has no section {number}")
    return lines


def _flat(number: str) -> str:
    """Return the section's text on one line, with every run of whitespace made one space."""
    return re.sub(r"\s+", " ", "\n".join(_section(number)))


def _rows(number: str) -> list[list[str]]:
    """Return the body rows of the first table in a section, with bold and code marks removed."""
    rows: list[list[str]] = []
    for line in _section(number):
        if not line.startswith("|"):
            continue
        cells = [
            cell.strip().replace("`", "").replace("**", "") for cell in line.strip("|\n").split("|")
        ]
        rows.append(cells)
    return rows[2:]  # drop the header row and the |---| separator


def _cell(number: str, row_name: str, column: int, name_column: int) -> str:
    """Return one cell of the first row in a table whose name cell starts with ``row_name``."""
    for row in _rows(number):
        if row[name_column].startswith(row_name):
            return row[column]
    pytest.fail(f"section {number} has no row starting with {row_name!r}")


def _pt(cell: str) -> float:
    """Return the first size in points written in a cell, such as 16 from ``bold 16 pt``."""
    match = re.search(r"(\d+(?:\.\d+)?)(?: pt)?", cell)
    if not match:
        pytest.fail(f"no size in cell {cell!r}")
    return float(match.group(1))


def _numbers(cell: str, pattern: str) -> list[int]:
    """Return the integers captured by ``pattern`` in a cell, failing the test when it is absent."""
    match = re.search(pattern, cell)
    if not match:
        pytest.fail(f"cell {cell!r} does not match {pattern!r}")
    return [int(group) for group in match.groups()]


class TestSizeTables:
    """The size tables of the rules document against the profiles."""

    @pytest.mark.parametrize(
        ("row", "text_field", "break_field"),
        [
            ("Song title", "title_pt", "title_break_pt"),
            ("Authors", "authors_pt", "authors_break_pt"),
            ("Spacer", None, "spacer_pt"),
            ("CCLI line", "ccli_pt", "ccli_pt"),
        ],
    )
    def test_chart_line_order_table(
        self, row: str, text_field: str | None, break_field: str
    ) -> None:
        """When rules document 2.1 is read, the CHART profile should hold each size in it.

        Function under test: :data:`songsheets.profile.CHART`
        """
        # Arrange
        text_size = _pt(_cell("2.1", row, 2, 1)) if text_field else None
        break_size = _pt(_cell("2.1", row, 3, 1))

        # Act / Assert
        if text_field:
            assert getattr(CHART, text_field) == text_size
        assert getattr(CHART, break_field) == break_size

    @pytest.mark.parametrize(
        ("row", "field"),
        [
            ("Title", "title_pt"),
            ("Authors", "authors_pt"),
            ("Road map, labels, chords, lyrics", "body_pt"),
            ("sus / maj / add", "small_word_pt"),
            ("Cue", "cue_pt"),
            ("Spacer line break", "spacer_pt"),
            ("CCLI line", "ccli_pt"),
        ],
    )
    def test_large_print_table(self, row: str, field: str) -> None:
        """When rules document 2.6 is read, CHART and CHART_LARGE_PRINT should match its columns.

        Function under test: :data:`songsheets.profile.CHART_LARGE_PRINT`
        """
        # Arrange
        regular = _pt(_cell("2.6", row, 1, 0))
        large = _pt(_cell("2.6", row, 2, 0))

        # Act / Assert
        assert getattr(CHART, field) == regular
        assert getattr(CHART_LARGE_PRINT, field) == large

    @pytest.mark.parametrize(
        ("row", "text_field", "break_field"),
        [
            ("Song title", "title_pt", "title_break_pt"),
            ("Authors", "authors_pt", "authors_break_pt"),
            ("Spacer", None, "spacer_pt"),
            ("Verse or bridge slide", "body_pt", "body_pt"),
            ("Repeat marker", "repeat_marker_pt", "repeat_marker_break_pt"),
            ("CCLI line", "ccli_pt", "ccli_pt"),
        ],
    )
    def test_slide_lyrics_table(self, row: str, text_field: str | None, break_field: str) -> None:
        """When rules document 3.1 is read, the SLIDE_LYRICS profile should hold each size in it.

        Function under test: :data:`songsheets.profile.SLIDE_LYRICS`
        """
        # Arrange
        text_size = _pt(_cell("3.1", row, 2, 1)) if text_field else None
        break_size = _pt(_cell("3.1", row, 3, 1))

        # Act / Assert
        if text_field:
            assert getattr(SLIDE_LYRICS, text_field) == text_size
        assert getattr(SLIDE_LYRICS, break_field) == break_size

    @pytest.mark.parametrize(
        ("row", "text_field", "break_field"),
        [
            ("Song title", "title_pt", "title_break_pt"),
            ("Authors", "authors_pt", "authors_break_pt"),
            ("Spacer", None, "spacer_pt"),
            ("Verse lines", "body_pt", "body_pt"),
            ("CCLI line", "ccli_pt", "ccli_pt"),
        ],
    )
    def test_congregation_lyrics_table(
        self, row: str, text_field: str | None, break_field: str
    ) -> None:
        """When rules document 3.2 is read, CONGREGATION_LYRICS should hold each size in it.

        Function under test: :data:`songsheets.profile.CONGREGATION_LYRICS`
        """
        # Arrange
        text_size = _pt(_cell("3.2", row, 2, 1)) if text_field else None
        break_size = _pt(_cell("3.2", row, 3, 1))

        # Act / Assert
        if text_field:
            assert getattr(CONGREGATION_LYRICS, text_field) == text_size
        assert getattr(CONGREGATION_LYRICS, break_field) == break_size

    @pytest.mark.parametrize(
        ("element", "sheet", "field"),
        [
            ("Title, chord chart", CHART, "title_pt"),
            ("Title, either lyrics sheet", SLIDE_LYRICS, "title_pt"),
            ("Title, either lyrics sheet", CONGREGATION_LYRICS, "title_pt"),
            ("Authors", CHART, "authors_pt"),
            ("Road map", CHART, "body_pt"),
            ("Tempo", CHART, "body_pt"),
            ("Section label", CHART, "body_pt"),
            ("Chord", CHART, "body_pt"),
            ("sus / maj / add", CHART, "small_word_pt"),
            ("Lyric, chord chart", CHART, "body_pt"),
            ("Lyric, lyrics sheet verse", SLIDE_LYRICS, "body_pt"),
            ("Lyric, lyrics sheet chorus", SLIDE_LYRICS, "body_pt"),
            ("Repeat marker, slide lyrics sheet", SLIDE_LYRICS, "repeat_marker_pt"),
            ("Blank-slide note, slide lyrics sheet", SLIDE_LYRICS, "blank_slide_note_pt"),
            ("Cue", CHART, "cue_pt"),
            ("Spacer line break", CHART, "spacer_pt"),
            ("CCLI line", CHART, "ccli_pt"),
            ("CCLI license number, combined file footer", PACKET, "footer_license_pt"),
            ("Page number, combined file footer", PACKET, "footer_page_number_pt"),
        ],
    )
    def test_quick_reference_table(self, element: str, sheet: SheetProfile, field: str) -> None:
        """When rules document section 4 is read, each profile should hold the size it lists.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        listed = _pt(_cell("4", element, 3, 0))

        # Act / Assert
        assert getattr(sheet, field) == listed


class TestPageValues:
    """The page setup of the rules document against the profiles."""

    @pytest.mark.parametrize("sheet", [CHART, CHART_LARGE_PRINT, SLIDE_LYRICS, CONGREGATION_LYRICS])
    def test_chart_page_table(self, sheet: SheetProfile) -> None:
        """When rules document 1.1 is read, the chart and lyrics profiles should hold its page.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        paper = _numbers(_cell("1.1", "Paper", 1, 0), r"\((\d+) x (\d+)\)")
        columns_cell = _cell("1.1", "Columns", 1, 0)
        (gap,) = _numbers(columns_cell, r"\((\d+)\)")
        (top,) = _numbers(_cell("1.1", "Top", 1, 0), r"\((\d+)\)")
        (bottom,) = _numbers(_cell("1.1", "Bottom", 1, 0), r"\((\d+)\)")
        (sides,) = _numbers(_cell("1.1", "Left and right", 1, 0), r"\((\d+)\)")

        # Act / Assert
        assert (sheet.page_width, sheet.page_height) == tuple(paper)
        assert (sheet.margin_top, sheet.margin_bottom) == (top, bottom)
        assert (sheet.margin_left, sheet.margin_right) == (sides, sides)
        assert sheet.columns == int(columns_cell.split(",")[0])
        assert sheet.column_gap == gap

    def test_packet_page_item(self) -> None:
        """When rules document 3A item 1 is read, the PACKET profile should hold its margins.

        Function under test: :data:`songsheets.profile.PACKET`
        """
        # Arrange
        text = _flat("3A")
        margins = re.search(
            r"margins top ([\d.]+) in, left ([\d.]+) in, right ([\d.]+) in, bottom ([\d.]+) in",
            text,
        )
        gap = re.search(r"two columns with a ([\d.]+) in gap", text)
        assert margins is not None
        assert gap is not None
        top, left, right, bottom = (round(float(v) * 1440) for v in margins.groups())

        # Act / Assert
        assert (PACKET.margin_top, PACKET.margin_left) == (top, left)
        assert (PACKET.margin_right, PACKET.margin_bottom) == (right, bottom)
        assert PACKET.column_gap == round(float(gap.group(1)) * 1440)
        assert PACKET.columns == 2


class TestPlacementConstants:
    """The placement constants of the rules document against profile."""

    def test_allowance(self) -> None:
        """When rules document 2.3 item 4a is read, ALLOWANCE should be its 0.8 pt in millipoints.

        Function under test: :data:`songsheets.profile.ALLOWANCE`
        """
        # Arrange
        found = re.search(r"quarter of a space, ([\d.]+) pt", _flat("2.3"))
        assert found is not None

        # Act / Assert
        assert round(float(found.group(1)) * 1000) == profile.ALLOWANCE

    def test_chord_gap_in_spaces(self) -> None:
        """When rules document 2.3 item 5 is read, the two gap constants should be its numbers.

        Function under test: :data:`songsheets.profile.MIN_CHORD_GAP_SPACES`
        """
        # Arrange
        text = _flat("2.3")
        normal = re.search(r"normally at least (\w+) spaces apart", text)
        tight = re.search(r"never closer than (\w+) whole space", text)
        assert normal is not None
        assert tight is not None

        # Act / Assert
        assert NUMBER_WORDS[normal.group(1)] == profile.MIN_CHORD_GAP_SPACES
        assert NUMBER_WORDS[tight.group(1)] == profile.TIGHT_CHORD_GAP_SPACES

    def test_fine_space_sizes(self) -> None:
        """When rules document 2.3 item 4a is read, FINE_SPACE_SIZES_PT should be its sizes.

        Function under test: :data:`songsheets.profile.FINE_SPACE_SIZES_PT`
        """
        # Arrange
        found = re.search(r"bold space at ([\d, or]+) pt", _flat("2.3"))
        assert found is not None

        # Act / Assert
        assert (
            tuple(float(n) for n in re.findall(r"\d+", found.group(1)))
            == profile.FINE_SPACE_SIZES_PT
        )


class TestLabelsAndRoadMap:
    """The label list and road map initials of the rules document against profile."""

    def test_labels(self) -> None:
        """When rules document 2.3 item 1 is read, LABELS should be its list in its order.

        Function under test: :data:`songsheets.profile.LABELS`
        """
        # Arrange
        text = _flat("2.3")
        start = text.index("The label, bold 12 pt:")
        end = text.index("Capitalize the first letter", start)
        listed = tuple(re.findall(r"`([^`]+)`", text[start:end]))

        # Act / Assert
        assert listed == profile.LABELS

    def test_road_map_tokens(self) -> None:
        """When rules document 2.2 item 1 is read, ROADMAP_TOKENS should map its initials.

        Function under test: :data:`songsheets.profile.ROADMAP_TOKENS`
        """
        # Arrange
        text = _flat("2.2")
        start = text.index("Initials:")
        end = text.index("A repeated letter", start)
        listed: dict[str, str] = {}
        for initial, word in re.findall(r"`([A-Z])` ((?:a )?[A-Za-z-]+)", text[start:end]):
            listed.setdefault(initial, word.removeprefix("a "))  # the first mention defines it

        # Act
        ours = {initial: kind.lower() for initial, kind in profile.ROADMAP_TOKENS.items()}

        # Assert
        assert ours == listed
```

- [ ] **Step 3: Run the tests and see them fail**

Run: `uv run pytest tests/unit/test_profile.py tests/unit/test_profile_rules_document.py -q`

Expected: both files fail at collection with
`ModuleNotFoundError: No module named 'songsheets.profile'`.

- [ ] **Step 4: Write `profile`**

Create `src/songsheets/profile.py`:

```python
"""Sizes, page setup and placement constants: the one place they live.

Every number here is copied from the house format (``Song Sheet Formatting Rules.md``) and a
test reads both and fails when they differ. Widths are integers in millipoints (thousandths
of a point); font sizes are in points (Word's half-point sizes are written as floats); page
lengths are in twentieths of a point, as Word stores them.
"""

from __future__ import annotations

from dataclasses import dataclass

ALLOWANCE: int = 800
"""How far a chord may sit from its syllable, in millipoints (0.8 pt). A miss of exactly 800
gets no fine space."""

MIN_CHORD_GAP_SPACES: int = 2
"""Two chords are normally at least this many whole body-size spaces apart."""

TIGHT_CHORD_GAP_SPACES: int = 1
"""In a crowded line two chords may be this close, never closer."""

FINE_SPACE_SIZES_PT: tuple[float, ...] = (2, 4, 6, 8, 10)
"""Sizes of the one smaller bold space that may come before a chord."""

SUPERSCRIPT_WIDTH_PERCENT: int = 65
"""A superscript character is this percent of its full-size width."""

SPACED_HYPHEN: str = " - "
"""A hyphen between syllables that spreads a word so each chord sits over its syllable."""

CCLI_LICENSE: str = "00000"
"""The church's CCLI license number, printed once per page in a combined file's footer."""

CONTAINER_FOLDERS = ("Christmas songs", "Psalms")
"""Folders directly inside ``Songs`` that hold song folders and are not song folders."""

MASHUP_PREFIX = "mashup"
"""A folder whose name starts with this (any case) is a mashup, a song of its own."""

TWIPS_TO_MILLIPOINTS: int = 50
"""One twentieth of a point is 50 millipoints."""

LABELS: tuple[str, ...] = (
    "Verse 1",
    "Verse 2",
    "Chorus",
    "Bridge",
    "Intro",
    "Ending",
    "Instrumental",
    "Interlude",
    "Pre-Chorus",
    "Outro",
    "Tag",
    "Refrain",
    "Reading",
)
"""Section labels of the rules document (2.3), in its order."""

ROADMAP_TOKENS: dict[str, str] = {
    "V": "Verse",
    "C": "Chorus",
    "P": "Pre-Chorus",
    "B": "Bridge",
    "I": "Intro",
    "E": "Ending",
    "O": "Outro",
    "R": "Reading",
}
"""Road map initials (rules document 2.2) to the kind of section they stand for."""


@dataclass(frozen=True)
class SheetProfile:
    """Every size and page value for one kind of sheet.

    Font sizes are in points; ``None`` means the element does not occur on this sheet. Page
    values are in twentieths of a point (twips).
    """

    name: str
    title_pt: float
    title_break_pt: float
    authors_pt: float
    authors_break_pt: float
    body_pt: float
    spacer_pt: float
    ccli_pt: float
    page_width: int
    page_height: int
    margin_top: int
    margin_bottom: int
    margin_left: int
    margin_right: int
    columns: int
    column_gap: int
    small_word_pt: float | None = None
    cue_pt: float | None = None
    repeat_marker_pt: float | None = None
    repeat_marker_break_pt: float | None = None
    blank_slide_note_pt: float | None = None
    footer_license_pt: float | None = None
    footer_page_number_pt: float | None = None

    @property
    def column_width(self) -> int:
        """Width of one text column in millipoints.

        Page width, less both side margins and the gaps between columns, shared out equally.
        """
        text_width = self.page_width - self.margin_left - self.margin_right
        total = text_width - (self.columns - 1) * self.column_gap
        return total * TWIPS_TO_MILLIPOINTS // self.columns


_LETTER_WIDTH = 12240
_LETTER_HEIGHT = 15840

CHART = SheetProfile(
    name="chart",
    title_pt=16,
    title_break_pt=14,
    authors_pt=10,
    authors_break_pt=12,
    body_pt=12,
    small_word_pt=10,
    cue_pt=11,
    spacer_pt=7,
    ccli_pt=6,
    page_width=_LETTER_WIDTH,
    page_height=_LETTER_HEIGHT,
    margin_top=432,
    margin_bottom=288,
    margin_left=288,
    margin_right=288,
    columns=2,
    column_gap=144,
)
"""A numbers or keyed chord chart (rules document 1.1, 2.1, 2.6)."""

CHART_LARGE_PRINT = SheetProfile(
    name="chart-large-print",
    title_pt=18,
    title_break_pt=14,
    authors_pt=10,
    authors_break_pt=12,
    body_pt=14,
    small_word_pt=11,
    cue_pt=12,
    spacer_pt=8,
    ccli_pt=7,
    page_width=_LETTER_WIDTH,
    page_height=_LETTER_HEIGHT,
    margin_top=432,
    margin_bottom=288,
    margin_left=288,
    margin_right=288,
    columns=2,
    column_gap=144,
)
"""A large print chart (rules document 2.6). The break sizes after the title and authors are
not in the table; they stay as on the regular chart."""

SLIDE_LYRICS = SheetProfile(
    name="slide-lyrics",
    title_pt=14,
    title_break_pt=14,
    authors_pt=10,
    authors_break_pt=10,
    body_pt=14,
    repeat_marker_pt=12,
    repeat_marker_break_pt=7,
    blank_slide_note_pt=12,
    spacer_pt=7,
    ccli_pt=6,
    page_width=_LETTER_WIDTH,
    page_height=_LETTER_HEIGHT,
    margin_top=432,
    margin_bottom=288,
    margin_left=288,
    margin_right=288,
    columns=2,
    column_gap=144,
)
"""The slide lyrics sheet (rules document 3.1)."""

CONGREGATION_LYRICS = SheetProfile(
    name="congregation-lyrics",
    title_pt=14,
    title_break_pt=14,
    authors_pt=10,
    authors_break_pt=12,
    body_pt=14,
    spacer_pt=7,
    ccli_pt=6,
    page_width=_LETTER_WIDTH,
    page_height=_LETTER_HEIGHT,
    margin_top=432,
    margin_bottom=288,
    margin_left=288,
    margin_right=288,
    columns=2,
    column_gap=144,
)
"""The older congregation lyrics sheet (rules document 3.2)."""

PACKET = SheetProfile(
    name="packet",
    title_pt=16,
    title_break_pt=14,
    authors_pt=10,
    authors_break_pt=12,
    body_pt=12,
    small_word_pt=10,
    cue_pt=11,
    spacer_pt=7,
    ccli_pt=6,
    footer_license_pt=6,
    footer_page_number_pt=12,
    page_width=_LETTER_WIDTH,
    page_height=_LETTER_HEIGHT,
    margin_top=432,
    margin_bottom=720,
    margin_left=432,
    margin_right=720,
    columns=2,
    column_gap=144,
)
"""A service chord packet (rules document 3A items 1 and 6, 1.5 footer)."""

PACKET_LARGE_PRINT = SheetProfile(
    name="packet-large-print",
    title_pt=18,
    title_break_pt=14,
    authors_pt=10,
    authors_break_pt=12,
    body_pt=14,
    small_word_pt=11,
    cue_pt=12,
    spacer_pt=8,
    ccli_pt=7,
    footer_license_pt=6,
    footer_page_number_pt=12,
    page_width=_LETTER_WIDTH,
    page_height=_LETTER_HEIGHT,
    margin_top=432,
    margin_bottom=720,
    margin_left=432,
    margin_right=720,
    columns=2,
    column_gap=144,
)
"""A large print packet (rules document 3A item 10): packet page, large print sizes."""
```

- [ ] **Step 5: Run the ordinary tests and see them pass**

Run: `uv run pytest tests/unit/test_profile.py -q`

Expected: all pass.

- [ ] **Step 6: Run the rules document test against the real file and see it pass**

Run, in PowerShell (the path has an apostrophe and an ampersand, so keep the double quotes):

```powershell
$env:SONGSHEETS_RULES_DOC = "<Songs folder>\__About, Other\Template\Song Sheet Formatting Rules.md"
uv run pytest tests/unit/test_profile_rules_document.py -q
```

Expected: 51 passed. With `SONGSHEETS_RULES_DOC` unset the same command must fail every test
with `SONGSHEETS_RULES_DOC is not set` (a failure, not a skip).

- [ ] **Step 7: Run the lint and type gates**

Run: `uv run ruff format src tests; uv run ruff check src tests; uv run mypy src tests`

Expected: ruff reports `All checks passed!` and mypy `Success: no issues found`.

- [ ] **Step 8: Stage the files**

```bash
git add src/songsheets/profile.py tests/unit/test_profile.py tests/unit/test_profile_rules_document.py
```

- [ ] **Before this commit: take `profile` off `NOT_YET_WRITTEN`**

`src/songsheets/profile.py` now exists, so the fitness test of Task 1 fails until its name is
removed from the set of modules not yet written. In `tests/fitness/import_rules.py`, change
the `NOT_YET_WRITTEN` assignment so it reads:

```python
NOT_YET_WRITTEN: frozenset[str] = frozenset({"metrics", "chords", "chordpro", "placement", "docx_io"})
```

Run: `uv run ruff format tests/fitness/import_rules.py` and then
`uv run pytest tests/fitness -q --no-testmon`
Expected: PASS, with `profile`'s imports now checked. Stage it with this task's
other files before committing: `git add tests/fitness/import_rules.py`.

- [ ] **Step 9: Commit**

```bash
git commit -m "feat(profile): add sheet profiles and placement constants checked against the rules document"
```

### Task 4: Character widths from the font files (`metrics`)

`metrics` reads Arial's widths from the Windows font files with the standard library only
(`struct` over the `head`, `hhea`, `hmtx` and `cmap` tables). It replaces the prototype's
`build_samples.load_widths`.

**Why the rounding rule is per mille.** Arial's raw advance for a space is 569 of 2048 font
units, and `load_widths` returns floats in em (569/2048 = 0.27783). At 12 pt that is 3.3340 pt,
but the spec's numbers (a space is 3.336 pt, which is 3336 millipoints) are 278 per mille of
an em times 12. So `metrics` first rounds each advance to a whole **per mille of an em**
(569/2048 -> 277.83 -> 278; `7` is 1139/2048 -> 556.15 -> 556; `W` is 1933/2048 -> 943.8 -> 944),
then multiplies by the size: space 3336, `7` 6672, `W` 11328, exactly as the spec says.

**Superscript rule.** A superscript character is `SUPERSCRIPT_WIDTH_PERCENT` (65) of the
full-size width, rounded **half up, per character**, in integers:
`(permille * size_in_millipoints * 65 + 50_000) // 100_000`. A superscript `7` at 12 pt is
556 x 12 x 0.65 = 4336.8, which rounds to **4337** (not 4336; the spec allowed either, and
rounding rather than truncating keeps the error under half a millipoint for every character).

**Fallback.** A character missing from the Arial face file is measured from Segoe UI Symbol
(`seguisym.ttf`, regular, whatever the face; the flat sign U+266D is 451 per mille there).
A character in neither raises `UnknownCharacterError`, a `ValueError` carrying `.char`, never
a width of zero. The caller, which knows the song and line, adds them to its report.

Measured facts this task's tests pin (checked against the real files on 2026-12-06): in
Arial Bold a `W` is 944 per mille, the same as regular, so the "bold is measured from the bold
file" test uses `b` (556 regular, 611 bold) instead.

**Files:**
- Create: `src/songsheets/metrics.py`
- Test: `tests/unit/test_metrics.py`

**Interfaces:**
- Consumes: `songsheets.profile.SUPERSCRIPT_WIDTH_PERCENT` (Task 3). Environment variable
  `SONGSHEETS_FONT_DIR` (optional; default `C:\Windows\Fonts`), files `arial.ttf`,
  `arialbd.ttf`, `ariali.ttf`, `arialbi.ttf`, `seguisym.ttf`.
- Produces, in `songsheets.metrics`:
  - `class Face(enum.Enum)`: `REGULAR`, `BOLD`, `ITALIC`, `BOLD_ITALIC` (each value is its file name)
  - `class FontFileError(OSError)`: a font file is missing or unreadable (message names the file and `SONGSHEETS_FONT_DIR`)
  - `class UnknownCharacterError(ValueError)`: `__init__(self, char: str)`, attribute `.char`
  - `def text_width(text: str, size_pt: float, face: Face = Face.REGULAR, *, superscript: bool = False) -> int` (millipoints; `ValueError` when `size_pt <= 0`)
  - `def space_width(size_pt: float, face: Face = Face.REGULAR) -> int` (millipoints)
  - private `_load_font(path: Path) -> dict[int, int]` (cached; code point to per-mille advance), `_font_dir() -> Path`; constants `FONT_DIR_ENV`, `DEFAULT_FONT_DIR`, `SYMBOL_FONT_FILE`

- [ ] **Step 1: Write the tests**

Create `tests/unit/test_metrics.py`. The flat sign and the unknown character are written with
`chr(0x266D)` and `chr(0x378)`, not as escapes or literal characters, so that no editor or
tool turns them into invisible characters.

```python
"""Unit tests for songsheets.metrics."""

from __future__ import annotations

from pathlib import Path

import pytest

from songsheets import metrics
from songsheets.metrics import (
    Face,
    FontFileError,
    UnknownCharacterError,
    space_width,
    text_width,
)


class TestTextWidth:
    """Tests of text_width."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [(" ", 3336), ("7", 6672), ("W", 11328)],
    )
    def test_regular_arial_at_12_pt(self, text: str, expected: int) -> None:
        """When a space, a 7 or a W is measured at 12 pt, text_width should give the known width.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        assert text_width(text, 12) == expected

    def test_widths_are_added(self) -> None:
        """When a string is measured, text_width should add the widths of its characters.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        assert text_width("7 W", 12) == 6672 + 3336 + 11328

    def test_empty_text_is_zero_wide(self) -> None:
        """When the text is empty, text_width should return 0.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        assert text_width("", 12) == 0

    def test_superscript_is_65_percent_rounded_half_up(self) -> None:
        """When a 7 is measured as superscript at 12 pt, text_width should give 4337.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange: 556 per mille x 12 pt = 6672; x 65% = 4336.8, which rounds to 4337.
        # Act
        width = text_width("7", 12, superscript=True)

        # Assert
        assert width == 4337

    def test_half_point_size(self) -> None:
        """When a space is measured at 2.5 pt, text_width should give 278 per mille of 2.5 pt.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        assert text_width(" ", 2.5) == 695

    def test_bold_is_measured_from_the_bold_file(self) -> None:
        """When a b is measured in bold, text_width should differ from the regular b.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange: a W is the same width in both faces (944 per mille), a b is not (556, 611).
        regular = text_width("b", 12, Face.REGULAR)

        # Act
        bold = text_width("b", 12, Face.BOLD)

        # Assert
        assert regular == 6672
        assert bold == 7332

    @pytest.mark.parametrize("face", list(Face))
    def test_every_face_loads(self, face: Face) -> None:
        """When a space is measured in any face, text_width should read that face's file.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        assert text_width(" ", 12, face) == 3336

    def test_flat_sign_comes_from_segoe_ui_symbol(self) -> None:
        """When the flat sign is measured, text_width should use Segoe UI Symbol's width.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange: Arial has no U+266D, so the width comes from seguisym.ttf.
        arial = metrics._load_font(metrics._font_dir() / Face.REGULAR.value)
        symbol = metrics._load_font(metrics._font_dir() / metrics.SYMBOL_FONT_FILE)

        # Act
        width = text_width(chr(0x266D), 12)

        # Assert
        assert 0x266D not in arial
        assert width == symbol[0x266D] * 12
        assert width > 0

    def test_unknown_character_raises_and_names_it(self) -> None:
        """When a character is in neither font, text_width should raise UnknownCharacterError.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange: U+0378 is unassigned, so neither font maps it.
        unknown = chr(0x378)

        # Act / Assert
        with pytest.raises(UnknownCharacterError) as raised:
            text_width("a" + unknown + "b", 12)
        assert raised.value.char == unknown
        assert "U+0378" in str(raised.value)
        assert isinstance(raised.value, ValueError)

    @pytest.mark.parametrize("size", [0, -12])
    def test_size_must_be_positive(self, size: float) -> None:
        """When the size is zero or negative, text_width should raise ValueError.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        with pytest.raises(ValueError, match="size must be positive"):
            text_width("a", size)

    def test_missing_font_file_is_a_clear_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the font folder has no Arial, text_width should raise FontFileError naming it.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        monkeypatch.setenv(metrics.FONT_DIR_ENV, str(tmp_path))

        # Act / Assert
        with pytest.raises(FontFileError, match=r"arial\.ttf") as raised:
            text_width("a", 12)
        assert metrics.FONT_DIR_ENV in str(raised.value)

    def test_fonts_are_loaded_once(self) -> None:
        """When the same face is measured twice, text_width should read its file once.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        metrics._load_font.cache_clear()

        # Act
        text_width("a", 12, Face.ITALIC)
        text_width("b", 12, Face.ITALIC)

        # Assert
        assert metrics._load_font.cache_info().misses == 1


class TestSpaceWidth:
    """Tests of space_width."""

    @pytest.mark.parametrize(
        ("size", "face", "expected"),
        [
            (12, Face.REGULAR, 3336),
            (12, Face.BOLD, 3336),
            (10, Face.BOLD, 2780),
            (2, Face.BOLD, 556),
        ],
    )
    def test_space_widths(self, size: float, face: Face, expected: int) -> None:
        """When a space is measured, space_width should give 278 per mille of the size.

        Function under test: :func:`songsheets.metrics.space_width`
        """
        assert space_width(size, face) == expected
```

- [ ] **Step 2: Run the tests and see them fail**

Run: `uv run pytest tests/unit/test_metrics.py -q`

Expected: collection error `ImportError: cannot import name 'metrics' from 'songsheets'`.

- [ ] **Step 3: Write `metrics`**

Create `src/songsheets/metrics.py`:

```python
"""Character widths read from the Windows font files, with the standard library only.

Widths are integers in millipoints. A character's width in a font is its advance in
per-mille of an em, rounded once to a whole number (a space in Arial is 569/2048 em, which is
277.8 per mille and rounds to 278), then multiplied by the size. Rounding per mille first
makes the numbers the rules document gives (a space is 3.336 pt at 12 pt) come out exactly.
"""

from __future__ import annotations

import enum
import functools
import os
import struct
from pathlib import Path

from songsheets.profile import SUPERSCRIPT_WIDTH_PERCENT

FONT_DIR_ENV = "SONGSHEETS_FONT_DIR"
"""Environment variable that overrides the folder the font files are read from."""

DEFAULT_FONT_DIR = Path("C:/Windows/Fonts")
"""Where Windows keeps its fonts."""

SYMBOL_FONT_FILE = "seguisym.ttf"
"""Segoe UI Symbol: measures any character Arial lacks, such as the flat sign U+266D."""


class Face(enum.Enum):
    """The four Arial faces, each valued with the file it is read from."""

    REGULAR = "arial.ttf"
    BOLD = "arialbd.ttf"
    ITALIC = "ariali.ttf"
    BOLD_ITALIC = "arialbi.ttf"


class FontFileError(OSError):
    """A font file is missing or is not a TrueType file this module can read."""


class UnknownCharacterError(ValueError):
    """A character is in neither Arial nor Segoe UI Symbol, so it has no width.

    The caller adds where it was found (the song and line); this error carries the character.
    """

    def __init__(self, char: str) -> None:
        """Remember ``char`` and name it, with its code point, in the message."""
        super().__init__(
            f"no width for {char!r} (U+{ord(char):04X}): not in Arial or Segoe UI Symbol"
        )
        self.char = char


def _font_dir() -> Path:
    """Return the folder to read fonts from: the environment override, else Windows' own."""
    override = os.environ.get(FONT_DIR_ENV)
    return Path(override) if override else DEFAULT_FONT_DIR


def _permille(advance: int, units_per_em: int) -> int:
    """Convert a font-unit advance to per-mille of an em, rounded half up."""
    return (advance * 2000 + units_per_em) // (2 * units_per_em)


@functools.cache
def _load_font(path: Path) -> dict[int, int]:
    """Read a TrueType file and return code point -> advance in per-mille of an em.

    Parses the ``head``, ``hhea``, ``hmtx`` and ``cmap`` tables (Windows Unicode BMP,
    format 4). Cached, so each file is read once per process. Code points above U+FFFF are
    not covered.
    """
    try:
        data = path.read_bytes()
    except OSError as error:
        raise FontFileError(
            f"cannot read font file {path}: {error}. Set {FONT_DIR_ENV} to the folder that "
            f"holds Arial and Segoe UI Symbol."
        ) from error
    (table_count,) = struct.unpack_from(">H", data, 4)
    tables: dict[str, int] = {}
    for index in range(table_count):
        tag, _checksum, offset, _length = struct.unpack_from(">4sIII", data, 12 + 16 * index)
        tables[tag.decode("latin-1")] = offset
    for needed in ("head", "hhea", "hmtx", "cmap"):
        if needed not in tables:
            raise FontFileError(f"{path} has no '{needed}' table; it is not a TrueType font")
    (units_per_em,) = struct.unpack_from(">H", data, tables["head"] + 18)
    (metric_count,) = struct.unpack_from(">H", data, tables["hhea"] + 34)
    hmtx = tables["hmtx"]
    advances = [
        struct.unpack_from(">H", data, hmtx + 4 * index)[0] for index in range(metric_count)
    ]
    cmap = tables["cmap"]
    (subtable_count,) = struct.unpack_from(">H", data, cmap + 2)
    subtable = -1
    for index in range(subtable_count):
        platform, encoding, offset = struct.unpack_from(">HHI", data, cmap + 4 + 8 * index)
        if (platform, encoding) == (3, 1):
            subtable = cmap + offset
    if subtable < 0 or struct.unpack_from(">H", data, subtable)[0] != 4:
        raise FontFileError(f"{path} has no Windows Unicode format 4 character map")
    (segment_bytes,) = struct.unpack_from(">H", data, subtable + 6)
    segments = segment_bytes // 2
    ends = struct.unpack_from(f">{segments}H", data, subtable + 14)
    starts = struct.unpack_from(f">{segments}H", data, subtable + 16 + segment_bytes)
    deltas = struct.unpack_from(f">{segments}h", data, subtable + 16 + 2 * segment_bytes)
    range_base = subtable + 16 + 3 * segment_bytes
    range_offsets = struct.unpack_from(f">{segments}H", data, range_base)
    widths: dict[int, int] = {}
    for index in range(segments):
        for code in range(starts[index], ends[index] + 1):
            if code == 0xFFFF:
                continue
            if range_offsets[index] == 0:
                glyph = (code + deltas[index]) & 0xFFFF
            else:
                position = (
                    range_base + 2 * index + range_offsets[index] + 2 * (code - starts[index])
                )
                (raw,) = struct.unpack_from(">H", data, position)
                glyph = (raw + deltas[index]) & 0xFFFF if raw else 0
            if glyph:
                widths[code] = _permille(advances[min(glyph, metric_count - 1)], units_per_em)
    return widths


def _scaled(permille: int, size_millipoints: int, percent: int) -> int:
    """Return ``permille`` of an em at the given size, times ``percent``/100, rounded half up."""
    return (permille * size_millipoints * percent + 50_000) // 100_000


def text_width(
    text: str, size_pt: float, face: Face = Face.REGULAR, *, superscript: bool = False
) -> int:
    """Return the width of ``text`` in millipoints at ``size_pt`` in the given Arial face.

    Each character is measured from the face's own font file, rounded to a whole millipoint
    (half up), and the results are added. A character Arial lacks is measured from Segoe UI
    Symbol (regular, whatever the face). ``superscript`` takes 65% of full size per character
    (``SUPERSCRIPT_WIDTH_PERCENT``).

    Raises:
        ValueError: ``size_pt`` is not positive.
        UnknownCharacterError: a character is in neither font.
        FontFileError: a font file is missing or unreadable.

    """
    if size_pt <= 0:
        raise ValueError(f"size must be positive, got {size_pt}")
    size_millipoints = round(size_pt * 1000)
    percent = SUPERSCRIPT_WIDTH_PERCENT if superscript else 100
    primary = _load_font(_font_dir() / face.value)
    total = 0
    for char in text:
        permille = primary.get(ord(char))
        if permille is None:
            permille = _load_font(_font_dir() / SYMBOL_FONT_FILE).get(ord(char))
        if permille is None:
            raise UnknownCharacterError(char)
        total += _scaled(permille, size_millipoints, percent)
    return total


def space_width(size_pt: float, face: Face = Face.REGULAR) -> int:
    """Return the width of one space in millipoints at ``size_pt`` in the given face."""
    return text_width(" ", size_pt, face)
```

- [ ] **Step 4: Run the tests and see them pass**

Run: `uv run pytest tests/unit/test_metrics.py tests/unit/test_profile.py -q`

Expected: all pass. They need the Windows fonts; on a machine without them,
set `SONGSHEETS_FONT_DIR`.

- [ ] **Step 5: Run the lint and type gates**

Run: `uv run ruff format src tests; uv run ruff check src tests; uv run mypy src tests`

Expected: ruff reports `All checks passed!` and mypy `Success: no issues found`.

- [ ] **Step 6: Stage the files**

```bash
git add src/songsheets/metrics.py tests/unit/test_metrics.py
```

- [ ] **Before this commit: take `metrics` off `NOT_YET_WRITTEN`**

`src/songsheets/metrics.py` now exists, so the fitness test of Task 1 fails until its name is
removed from the set of modules not yet written. In `tests/fitness/import_rules.py`, change
the `NOT_YET_WRITTEN` assignment so it reads:

```python
NOT_YET_WRITTEN: frozenset[str] = frozenset({"chords", "chordpro", "placement", "docx_io"})
```

Run: `uv run ruff format tests/fitness/import_rules.py` and then
`uv run pytest tests/fitness -q --no-testmon`
Expected: PASS, with `metrics`'s imports now checked. Stage it with this task's
other files before committing: `git add tests/fitness/import_rules.py`.

- [ ] **Step 7: Commit**

```bash
git commit -m "feat(metrics): measure text widths from the Arial and Segoe UI Symbol font files"
```

---

### Task 5: Chord names, keys and letters-to-numbers conversion

**Files:**
- Create: `src/songsheets/chords.py`
- Test: `tests/unit/test_chords.py` (create)

**Interfaces:**
- Consumes: nothing from the package; standard library `re` and `dataclasses` only.
- Produces:
  - `class ChordError(ValueError)`: every rejection; the message names the chord or key (`'CM'`, `'Bm'`, `D# in Gb`).
  - `@dataclass(frozen=True) class Chord: root: str; quality: str = ""; bass: str | None = None`, with properties `is_numbers -> bool` and `is_no_chord -> bool`. `root` and `bass` are a letter note (`A`, `C#`, `Bb`) or a scale degree (`6`, `#4`, `b7`; a flat is always stored as `b`), keeping the accidental they were written with. `quality` is one of `QUALITIES`. Constructing an impossible chord raises `ChordError`.
  - `NO_CHORD: Chord` (root `N.C.`), `NO_CHORD_NAME = "N.C."`.
  - `KEYS: tuple[str, ...]` = `C Db D Eb E F F# Gb G Ab A Bb B`; `LETTERS = "CDEFGAB"`.
  - `QUALITIES: tuple[str, ...]` = `"" m 2 6 7 9 11 13 m2 m6 m7 m9 m11 maj maj7 maj9 sus sus2 sus4 7sus 7sus4 add add9 m7b5 dim dim7 aug`.
  - `def parse_letters(name: str) -> Chord` and `def parse_numbers(name: str) -> Chord`: `N.C.` gives `NO_CHORD`; the flat sign (U+266D) and sharp sign (U+266F) are read as `b` and `#`; the degree sign and `o` are stored as `dim` (`C°` is `Cdim`, `Co7` is `Cdim7`) and `+` as `aug`; a capital `M` alone (`CM`, `C#M`) is rejected, never read as minor.
  - `def format_chord(chord: Chord) -> str`: the one-line ChordPro name; `parse_letters(format_chord(c)) == c` for a letter chord, `parse_numbers(format_chord(c)) == c` for a numbers chord.
  - `def check_key(key: str) -> str`: returns a key in `KEYS`; a minor key raises with `write its relative major <X> instead`; anything else raises with `not a major key`.
  - `def to_numbers(chord: Chord, key: str) -> Chord`, `def to_letters(chord: Chord, key: str) -> Chord`, `def transpose(chord: Chord, from_key: str, to_key: str) -> Chord`. The degree comes from the letter name and the accidental from the pitch difference; a note that would need a double sharp or flat raises (`D#` in Gb, `#7` in F#). Quality digits are never transposed.

- [ ] **Step 1: Write the failing tests**

Create `tests/unit/test_chords.py`. The helpers `_pitch` and `_spellable` work out independently which spellings a key can number, so the property tests draw only chords that must round-trip; `test_numbers_every_pitch_in_some_spelling` checks that this still covers all 12 pitches in every key.

```python
"""Unit tests for :mod:`songsheets.chords`."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from songsheets.chords import (
    KEYS,
    LETTERS,
    NO_CHORD,
    QUALITIES,
    Chord,
    ChordError,
    check_key,
    format_chord,
    parse_letters,
    parse_numbers,
    to_letters,
    to_numbers,
    transpose,
)

FLAT_SIGN = chr(0x266D)
DEGREE_SIGN = chr(0xB0)
NOTE_NAMES = tuple(letter + accidental for letter in LETTERS for accidental in ("", "#", "b"))
NATURAL = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
MAJOR_STEPS = (0, 2, 4, 5, 7, 9, 11)


def _pitch(note: str) -> int:
    """Return the semitones above C of a letter note such as ``C#``, worked out independently."""
    return (NATURAL[note[0]] + {"": 0, "#": 1, "b": -1}[note[1:]]) % 12


def _spellable(note: str, key: str) -> bool:
    """Whether ``note`` is at most one sharp or flat from its letter's scale note in ``key``."""
    step = (LETTERS.index(note[0]) - LETTERS.index(key[0])) % 7
    return (_pitch(note) - _pitch(key) - MAJOR_STEPS[step]) % 12 in (0, 1, 11)


@st.composite
def _letter_chords_in_a_key(draw: st.DrawFn) -> tuple[Chord, str]:
    """Draw a key and a letter chord whose root and bass that key can number."""
    key = draw(st.sampled_from(KEYS))
    notes = [note for note in NOTE_NAMES if _spellable(note, key)]
    root = draw(st.sampled_from(notes))
    quality = draw(st.sampled_from(QUALITIES))
    bass = draw(st.none() | st.sampled_from(notes))
    return Chord(root, quality, bass), key


class TestChord:
    """Tests for :class:`songsheets.chords.Chord`."""

    @pytest.mark.parametrize(
        ("root", "quality", "bass"),
        [
            ("H", "", None),
            ("", "", None),
            ("C", "xyz", None),
            ("C", "", "3"),
            ("6", "", "E"),
            ("8", "", None),
            ("N.C.", "m", None),
        ],
    )
    def test_rejects_parts_no_chord_name_gives(
        self, root: str, quality: str, bass: str | None
    ) -> None:
        """When a part is not a root, quality or matching bass, Chord should raise ChordError.

        Function under test: :class:`songsheets.chords.Chord`
        """
        with pytest.raises(ChordError):
            Chord(root, quality, bass)

    @pytest.mark.parametrize(
        ("chord", "expected"),
        [(Chord("A", "7", "C#"), False), (Chord("b7", "add9"), True), (NO_CHORD, False)],
    )
    def test_tells_numbers_from_letters(self, chord: Chord, expected: bool) -> None:
        """When asked, Chord.is_numbers should say whether the chord is written in numbers.

        Function under test: :meth:`songsheets.chords.Chord.is_numbers`
        """
        assert chord.is_numbers is expected


class TestParseLetters:
    """Tests for :func:`songsheets.chords.parse_letters`."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("C", Chord("C")),
            ("A7/C#", Chord("A", "7", "C#")),
            ("Bbmaj7", Chord("Bb", "maj7")),
            ("F#m7", Chord("F#", "m7")),
            ("B" + FLAT_SIGN, Chord("Bb")),
            ("Dsus4", Chord("D", "sus4")),
            ("Dsus", Chord("D", "sus")),
            ("Asus", Chord("A", "sus")),
            ("C7/E", Chord("C", "7", "E")),
            ("Em7b5", Chord("E", "m7b5")),
            ("Bm7b5", Chord("B", "m7b5")),
            ("Cadd9", Chord("C", "add9")),
            ("Cmaj9", Chord("C", "maj9")),
            ("A2", Chord("A", "2")),
            ("Bbsus2", Chord("Bb", "sus2")),
            ("E7sus4", Chord("E", "7sus4")),
            ("Cdim", Chord("C", "dim")),
            ("Caug", Chord("C", "aug")),
            ("Fm6", Chord("F", "m6")),
            ("Am2", Chord("A", "m2")),
            ("C13", Chord("C", "13")),
            ("Cb", Chord("Cb")),
            ("E#", Chord("E#")),
        ],
    )
    def test_reads_root_quality_and_bass(self, name: str, expected: Chord) -> None:
        """When given a supported letter chord, parse_letters should split it into its parts.

        Function under test: :func:`songsheets.chords.parse_letters`
        """
        assert parse_letters(name) == expected

    def test_reads_no_chord(self) -> None:
        """When given N.C., parse_letters should return the no-chord value.

        Function under test: :func:`songsheets.chords.parse_letters`
        """
        assert parse_letters("N.C.") == NO_CHORD

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("C" + DEGREE_SIGN, "Cdim"),
            ("C" + DEGREE_SIGN + "7", "Cdim7"),
            ("Co", "Cdim"),
            ("Co7", "Cdim7"),
            ("C+", "Caug"),
        ],
    )
    def test_normalizes_other_ways_of_writing_a_quality(self, name: str, expected: str) -> None:
        """When given a degree sign, o or +, parse_letters should store dim, dim7 or aug.

        Function under test: :func:`songsheets.chords.parse_letters`
        """
        assert format_chord(parse_letters(name)) == expected

    @pytest.mark.parametrize("name", ["CM", "C#M"])
    def test_rejects_a_capital_m_alone(self, name: str) -> None:
        """When the quality is a capital M alone, parse_letters should reject the chord.

        Function under test: :func:`songsheets.chords.parse_letters`
        """
        # Act
        with pytest.raises(ChordError) as caught:
            parse_letters(name)

        # Assert
        assert repr(name) in str(caught.value)
        assert "capital M" in str(caught.value)

    @pytest.mark.parametrize("name", ["H", "", "A/", "Cxyz", "CM7", "A/H", "6m", "C/E/G"])
    def test_rejects_a_name_that_is_not_a_letter_chord(self, name: str) -> None:
        """When the name is not a supported letter chord, parse_letters should name it.

        Function under test: :func:`songsheets.chords.parse_letters`
        """
        # Act
        with pytest.raises(ChordError) as caught:
            parse_letters(name)

        # Assert
        assert repr(name) in str(caught.value)


class TestParseNumbers:
    """Tests for :func:`songsheets.chords.parse_numbers`."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("1", Chord("1")),
            ("6m7", Chord("6", "m7")),
            ("1/3", Chord("1", "", "3")),
            ("2/#4", Chord("2", "", "#4")),
            ("b7add9", Chord("b7", "add9")),
            (FLAT_SIGN + "7add9", Chord("b7", "add9")),
            ("5/" + FLAT_SIGN + "7", Chord("5", "", "b7")),
            ("#4m7b5", Chord("#4", "m7b5")),
            ("5sus4", Chord("5", "sus4")),
            ("111", Chord("1", "11")),
            ("1" + DEGREE_SIGN, Chord("1", "dim")),
        ],
    )
    def test_reads_root_quality_and_bass(self, name: str, expected: Chord) -> None:
        """When given a supported numbers chord, parse_numbers should split it into its parts.

        Function under test: :func:`songsheets.chords.parse_numbers`
        """
        assert parse_numbers(name) == expected

    def test_reads_no_chord(self) -> None:
        """When given N.C., parse_numbers should return the no-chord value.

        Function under test: :func:`songsheets.chords.parse_numbers`
        """
        assert parse_numbers("N.C.") == NO_CHORD

    @pytest.mark.parametrize("name", ["8", "0", "6M", "C", "1/8", "#", "x1"])
    def test_rejects_a_name_that_is_not_a_numbers_chord(self, name: str) -> None:
        """When the name is not a supported numbers chord, parse_numbers should name it.

        Function under test: :func:`songsheets.chords.parse_numbers`
        """
        # Act
        with pytest.raises(ChordError) as caught:
            parse_numbers(name)

        # Assert
        assert repr(name) in str(caught.value)


class TestFormatChord:
    """Tests for :func:`songsheets.chords.format_chord`."""

    @pytest.mark.parametrize(
        ("chord", "expected"),
        [
            (Chord("A", "7", "C#"), "A7/C#"),
            (Chord("6", "m7"), "6m7"),
            (Chord("b7", "add9"), "b7add9"),
            (Chord("2", "", "#4"), "2/#4"),
            (NO_CHORD, "N.C."),
        ],
    )
    def test_writes_the_plain_name(self, chord: Chord, expected: str) -> None:
        """When given a chord, format_chord should write its one-line ChordPro name.

        Function under test: :func:`songsheets.chords.format_chord`
        """
        assert format_chord(chord) == expected

    @given(_letter_chords_in_a_key())
    def test_reads_back_as_the_same_chord(self, chord_and_key: tuple[Chord, str]) -> None:
        """When a written chord is read again, format_chord should have kept every part.

        Function under test: :func:`songsheets.chords.format_chord`
        """
        # Arrange
        chord, key = chord_and_key
        numbers = to_numbers(chord, key)

        # Act
        letters_name = format_chord(chord)
        numbers_name = format_chord(numbers)

        # Assert
        assert parse_letters(letters_name) == chord
        assert parse_numbers(numbers_name) == numbers


class TestCheckKey:
    """Tests for :func:`songsheets.chords.check_key`."""

    @pytest.mark.parametrize("key", KEYS)
    def test_accepts_every_major_key(self, key: str) -> None:
        """When given one of the 12 major keys, check_key should return it unchanged.

        Function under test: :func:`songsheets.chords.check_key`
        """
        assert check_key(key) == key

    @pytest.mark.parametrize(
        ("key", "major"),
        [
            ("Bm", "D"),
            ("F#m", "A"),
            ("Bbm", "Db"),
            ("Em", "G"),
            ("D#m", "F#"),
            ("Ebm", "Gb"),
            ("A#m", "Db"),
            ("Abm", "B"),
        ],
    )
    def test_rejects_a_minor_key_naming_its_relative_major(self, key: str, major: str) -> None:
        """When given a minor key, check_key should name the relative major to write instead.

        Function under test: :func:`songsheets.chords.check_key`
        """
        # Act
        with pytest.raises(ChordError) as caught:
            check_key(key)

        # Assert
        assert repr(key) in str(caught.value)
        assert f"relative major {major} instead" in str(caught.value)

    @pytest.mark.parametrize("key", ["H", "", "C#", "Cb", "c", "Hm", "D/F#"])
    def test_rejects_a_name_that_is_not_a_key(self, key: str) -> None:
        """When given a name that is not an accepted key, check_key should name it.

        Function under test: :func:`songsheets.chords.check_key`
        """
        # Act
        with pytest.raises(ChordError) as caught:
            check_key(key)

        # Assert
        assert repr(key) in str(caught.value)
        assert "not a major key" in str(caught.value)


class TestToNumbers:
    """Tests for :func:`songsheets.chords.to_numbers`."""

    @pytest.mark.parametrize(
        ("name", "key", "expected"),
        [
            ("C#m", "E", Chord("6", "m")),
            ("A/C#", "D", Chord("5", "", "7")),
            ("A#", "D", Chord("#5")),
            ("Bb", "D", Chord("b6")),
            ("A7/C#", "C", Chord("6", "7", "#1")),
            ("Bm", "D", Chord("6", "m")),
            ("Em7b5", "C", Chord("3", "m7b5")),
            ("Bdim", "C", Chord("7", "dim")),
            ("Caug", "C", Chord("1", "aug")),
            ("F6", "C", Chord("4", "6")),
            ("Dsus", "F", Chord("6", "sus")),
            ("Am7", "F", Chord("3", "m7")),
            ("C9", "C", Chord("1", "9")),
            ("C11", "C", Chord("1", "11")),
            ("C13", "C", Chord("1", "13")),
            ("Cmaj9", "C", Chord("1", "maj9")),
            ("C#", "C", Chord("#1")),
            ("Db", "C", Chord("b2")),
            ("F", "D", Chord("b3")),
            ("Cb", "Gb", Chord("4")),
            ("E#", "F#", Chord("7")),
            ("Gm7", "Bb", Chord("6", "m7")),
            ("Ab/C", "Eb", Chord("4", "", "6")),
        ],
    )
    def test_numbers_from_the_written_spelling(self, name: str, key: str, expected: Chord) -> None:
        """When given a letter chord and key, to_numbers should keep the written spelling.

        Function under test: :func:`songsheets.chords.to_numbers`
        """
        assert to_numbers(parse_letters(name), key) == expected

    def test_keeps_no_chord(self) -> None:
        """When given N.C., to_numbers should return it unchanged.

        Function under test: :func:`songsheets.chords.to_numbers`
        """
        assert to_numbers(NO_CHORD, "G") == NO_CHORD

    @pytest.mark.parametrize("key", KEYS)
    @pytest.mark.parametrize("pitch", range(12))
    def test_numbers_every_pitch_in_some_spelling(self, key: str, pitch: int) -> None:
        """When a pitch is spelled every way, to_numbers should accept at least one spelling.

        Function under test: :func:`songsheets.chords.to_numbers`
        """
        # Arrange
        spellings = [note for note in NOTE_NAMES if _pitch(note) == pitch]
        numbered = []

        # Act
        for note in spellings:
            try:
                numbered.append(to_numbers(Chord(note), key))
            except ChordError:
                continue

        # Assert
        assert numbered

    @pytest.mark.parametrize(("name", "key"), [("D#", "Gb"), ("Fb", "D"), ("B#", "Gb")])
    def test_rejects_a_note_that_needs_a_double_accidental(self, name: str, key: str) -> None:
        """When a note is two half steps from its scale note, to_numbers should name it.

        Function under test: :func:`songsheets.chords.to_numbers`
        """
        # Act
        with pytest.raises(ChordError) as caught:
            to_numbers(parse_letters(name), key)

        # Assert
        assert f"{name} in {key}" in str(caught.value)

    def test_rejects_a_numbers_chord(self) -> None:
        """When the chord is already in numbers, to_numbers should raise ChordError.

        Function under test: :func:`songsheets.chords.to_numbers`
        """
        with pytest.raises(ChordError, match="already in numbers"):
            to_numbers(Chord("6", "m"), "C")

    @pytest.mark.parametrize(("key", "message"), [("Bm", "relative major D"), ("H", "'H'")])
    def test_rejects_a_key_that_is_not_accepted(self, key: str, message: str) -> None:
        """When the key is minor or not a key, to_numbers should raise ChordError.

        Function under test: :func:`songsheets.chords.to_numbers`
        """
        with pytest.raises(ChordError, match=message):
            to_numbers(parse_letters("Bm"), key)


class TestToLetters:
    """Tests for :func:`songsheets.chords.to_letters`."""

    @pytest.mark.parametrize(
        ("name", "key", "expected"),
        [
            ("1/3", "A", "A/C#"),
            ("2/#4", "G", "A/C#"),
            ("67", "A", "F#7"),
            ("b7add9", "C", "Bbadd9"),
            ("2m7", "G", "Am7"),
            ("5", "Bb", "F"),
            ("5", "Eb", "Bb"),
            ("#4", "G", "C#"),
            ("b7", "C", "Bb"),
            ("67/#1", "C", "A7/C#"),
            ("3m7b5", "C", "Em7b5"),
            ("7dim", "C", "Bdim"),
            ("1aug", "C", "Caug"),
            ("46", "C", "F6"),
            ("19", "C", "C9"),
            ("111", "C", "C11"),
            ("113", "C", "C13"),
            ("1maj9", "C", "Cmaj9"),
            ("4", "Gb", "Cb"),
            ("7", "F#", "E#"),
            ("b2", "F#", "G"),
            ("6m", "D", "Bm"),
        ],
    )
    def test_writes_letters_in_the_key(self, name: str, key: str, expected: str) -> None:
        """When given a numbers chord and key, to_letters should write the letter chord.

        Function under test: :func:`songsheets.chords.to_letters`
        """
        assert format_chord(to_letters(parse_numbers(name), key)) == expected

    @pytest.mark.parametrize("key", KEYS)
    def test_never_transposes_digits_in_the_quality(self, key: str) -> None:
        """When a quality holds digits, to_letters should leave them alone (the 7 stays a 7).

        Function under test: :func:`songsheets.chords.to_letters`
        """
        assert to_letters(parse_numbers("2m7"), key).quality == "m7"

    def test_keeps_no_chord(self) -> None:
        """When given N.C., to_letters should return it unchanged.

        Function under test: :func:`songsheets.chords.to_letters`
        """
        assert to_letters(NO_CHORD, "G") == NO_CHORD

    @pytest.mark.parametrize(("name", "key"), [("#7", "F#"), ("b4", "Gb")])
    def test_rejects_a_degree_that_needs_a_double_accidental(self, name: str, key: str) -> None:
        """When a degree would need a double sharp or flat, to_letters should name it.

        Function under test: :func:`songsheets.chords.to_letters`
        """
        # Act
        with pytest.raises(ChordError) as caught:
            to_letters(parse_numbers(name), key)

        # Assert
        assert f"{name} in {key}" in str(caught.value)

    def test_rejects_a_letter_chord(self) -> None:
        """When the chord is already in letters, to_letters should raise ChordError.

        Function under test: :func:`songsheets.chords.to_letters`
        """
        with pytest.raises(ChordError, match="already in letters"):
            to_letters(Chord("A", "m"), "C")

    def test_rejects_a_key_that_is_not_a_key(self) -> None:
        """When the key is not a key, to_letters should raise ChordError naming it.

        Function under test: :func:`songsheets.chords.to_letters`
        """
        with pytest.raises(ChordError, match="'H'"):
            to_letters(Chord("5"), "H")

    @given(_letter_chords_in_a_key())
    def test_gives_back_the_letter_chord_numbered_in_the_same_key(
        self, chord_and_key: tuple[Chord, str]
    ) -> None:
        """When a letter chord is numbered and written back in its key, it should be unchanged.

        Function under test: :func:`songsheets.chords.to_letters`
        """
        # Arrange
        chord, key = chord_and_key

        # Act
        result = to_letters(to_numbers(chord, key), key)

        # Assert
        assert result == chord


class TestTranspose:
    """Tests for :func:`songsheets.chords.transpose`."""

    @pytest.mark.parametrize(
        ("name", "from_key", "to_key", "expected"),
        [
            ("A7/C#", "C", "D", "B7/D#"),
            ("C#", "C", "G", "G#"),
            ("Db", "C", "D", "Eb"),
            ("Ab", "C", "Bb", "Gb"),
            ("F#m7", "D", "Eb", "Gm7"),
            ("Bm", "D", "F#", "D#m"),
            ("Bm", "D", "Gb", "Ebm"),
            ("N.C.", "C", "G", "N.C."),
        ],
    )
    def test_moves_the_chord_through_its_numbers(
        self, name: str, from_key: str, to_key: str, expected: str
    ) -> None:
        """When given two keys, transpose should keep the degree and accidental direction.

        Function under test: :func:`songsheets.chords.transpose`
        """
        assert format_chord(transpose(parse_letters(name), from_key, to_key)) == expected
```

- [ ] **Step 2: Run the tests and see them fail**

Run: `uv run pytest tests/unit/test_chords.py -q`

Expected: collection fails with `ModuleNotFoundError: No module named 'songsheets.chords'`.

- [ ] **Step 3: Write the implementation**

Create `src/songsheets/chords.py`:

```python
"""Chord names: read them, convert between letters and numbers, and write them back.

A chord is written either in letters (``A7/C#``) or in Nashville numbers counted from the 1 of
a major key (``6m7``, ``b7add9``). Conversion keeps the written spelling: the scale degree comes
from the letter name and the sharp or flat from the difference in pitch, never from a table of
preferred notes, so ``A7/C#`` in C is ``6`` with ``7`` over ``#1`` and goes back to ``A7/C#``.
Only major keys are keys here; a song in a minor mode names its relative major.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

LETTERS = "CDEFGAB"
"""The seven letter names in scale order from C."""

KEYS: tuple[str, ...] = ("C", "Db", "D", "Eb", "E", "F", "F#", "Gb", "G", "Ab", "A", "Bb", "B")
"""The accepted key names: the 12 major keys, with F# and Gb both accepted."""

QUALITIES: tuple[str, ...] = (
    "",
    "m",
    "2",
    "6",
    "7",
    "9",
    "11",
    "13",
    "m2",
    "m6",
    "m7",
    "m9",
    "m11",
    "maj",
    "maj7",
    "maj9",
    "sus",
    "sus2",
    "sus4",
    "7sus",
    "7sus4",
    "add",
    "add9",
    "m7b5",
    "dim",
    "dim7",
    "aug",
)
"""Every quality a chord may have, in the form a ChordPro file writes it."""

NO_CHORD_NAME = "N.C."
"""The name written for a bar with no chord."""

_FLAT_SIGN = chr(0x266D)
_SHARP_SIGN = chr(0x266F)
_DEGREE_SIGN = chr(0xB0)
_NATURAL = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_MAJOR_STEPS = (0, 2, 4, 5, 7, 9, 11)
_SHIFT = {"": 0, "#": 1, "b": -1}
_ACCIDENTAL = {-1: "b", 0: "", 1: "#"}
_ALIASES = {
    _DEGREE_SIGN: "dim",
    _DEGREE_SIGN + "7": "dim7",
    "o": "dim",
    "o7": "dim7",
    "+": "aug",
}
_LETTER_NOTE = re.compile(r"[A-G][#b]?")
_NUMBER_NOTE = re.compile(r"[#b]?[1-7]")
_LETTER_NAME = re.compile(r"(?P<root>[A-G][#b]?)(?P<quality>[^/]*)(?:/(?P<bass>[A-G][#b]?))?")
_NUMBER_NAME = re.compile(r"(?P<root>[#b]?[1-7])(?P<quality>[^/]*)(?:/(?P<bass>[#b]?[1-7]))?")


class ChordError(ValueError):
    """A chord name or key that cannot be read or converted; the message names it."""


@dataclass(frozen=True)
class Chord:
    """One chord, written in letters (``A7/C#``) or in numbers (``6m7``).

    Attributes:
        root: A letter note (``A``, ``C#``, ``Bb``) or a scale degree (``6``, ``#4``, ``b7``),
            with the accidental it was written with; ``N.C.`` for no chord.
        quality: One of :data:`QUALITIES`; digits here are never transposed.
        bass: The note after the slash, of the same kind as ``root``, or ``None``.

    """

    root: str
    quality: str = ""
    bass: str | None = None

    def __post_init__(self) -> None:
        """Reject a root, quality or bass that no chord name could give."""
        if self.is_no_chord:
            if self.quality or self.bass is not None:
                raise ChordError(f"{NO_CHORD_NAME} takes no quality or bass")
            return
        note = _NUMBER_NOTE if self.is_numbers else _LETTER_NOTE
        if note.fullmatch(self.root) is None:
            raise ChordError(f"{self.root!r} is not a chord root")
        if self.quality not in QUALITIES:
            raise ChordError(f"{self.quality!r} is not a chord quality")
        if self.bass is not None and note.fullmatch(self.bass) is None:
            raise ChordError(f"{self.bass!r} is not a bass for the root {self.root!r}")

    @property
    def is_numbers(self) -> bool:
        """Whether the chord is written in numbers rather than letters."""
        return self.root[-1:].isdigit()

    @property
    def is_no_chord(self) -> bool:
        """Whether this is the no-chord value ``N.C.``."""
        return self.root == NO_CHORD_NAME


NO_CHORD = Chord(NO_CHORD_NAME)
"""The no-chord value, read from and written as ``N.C.``."""


def parse_letters(name: str) -> Chord:
    """Read a letter chord such as ``A7/C#``, ``Bbmaj7`` or ``N.C.``.

    The degree sign and ``o`` are read as ``dim`` and ``+`` as ``aug``. A capital ``M`` alone
    is rejected rather than read as minor.

    Raises:
        ChordError: The name is not a supported chord; the message names it.

    """
    return _parse(name, _LETTER_NAME, "letter")


def parse_numbers(name: str) -> Chord:
    """Read a numbers chord such as ``6m7``, ``1/3``, ``2/#4`` or ``b7add9``.

    A flat is ``b`` or the flat sign; it is stored as ``b``.

    Raises:
        ChordError: The name is not a supported chord; the message names it.

    """
    return _parse(name, _NUMBER_NAME, "numbers")


def _parse(name: str, pattern: re.Pattern[str], kind: str) -> Chord:
    """Read ``name`` with ``pattern`` and check its quality; ``kind`` goes in error messages."""
    if name == NO_CHORD_NAME:
        return NO_CHORD
    text = name.replace(_FLAT_SIGN, "b").replace(_SHARP_SIGN, "#")
    match = pattern.fullmatch(text)
    if match is None:
        raise ChordError(f"cannot read {name!r} as a {kind} chord")
    quality = _ALIASES.get(match["quality"], match["quality"])
    if quality == "M":
        raise ChordError(
            f"{name!r}: a capital M is not read as minor; write m for minor or maj for major"
        )
    if quality not in QUALITIES:
        raise ChordError(f"{name!r} has a quality that is not supported: {quality!r}")
    return Chord(match["root"], quality, match["bass"])


def format_chord(chord: Chord) -> str:
    """Write ``chord`` as one plain name, as a ChordPro file holds it (``A7/C#``, ``6m7``)."""
    bass = "" if chord.bass is None else "/" + chord.bass
    return chord.root + chord.quality + bass


def check_key(key: str) -> str:
    """Return ``key`` when it is one of :data:`KEYS`.

    Raises:
        ChordError: ``key`` is a minor key (the message names the relative major to write
            instead) or is not a key at all.

    """
    if key in KEYS:
        return key
    tonic = key[:-1]
    if key.endswith("m") and _LETTER_NOTE.fullmatch(tonic) is not None:
        raise ChordError(
            f"{key!r} is a minor key; write its relative major {_relative_major(tonic)} instead"
        )
    raise ChordError(f"{key!r} is not a major key; use one of {', '.join(KEYS)}")


def _relative_major(tonic: str) -> str:
    """Name the major key a minor third above the minor ``tonic``, as one of :data:`KEYS`."""
    letter = LETTERS[(LETTERS.index(tonic[0]) + 2) % 7]
    pitch = (_pitch(tonic) + 3) % 12
    offset = _offset(pitch, _NATURAL[letter])
    if offset in _ACCIDENTAL and (spelled := letter + _ACCIDENTAL[offset]) in KEYS:
        return spelled
    return next(name for name in KEYS if _pitch(name) == pitch)


def to_numbers(chord: Chord, key: str) -> Chord:
    """Convert a letter chord to numbers in a major key, keeping its written spelling.

    The degree comes from the letter name, the sharp or flat from the pitch difference:
    ``A#`` in D is ``#5`` and ``Bb`` in D is ``b6``. ``N.C.`` is returned unchanged.

    Raises:
        ChordError: The key is not accepted, the chord is already numbers, or a note would
            need a double sharp or flat.

    """
    check_key(key)
    if chord.is_no_chord:
        return chord
    if chord.is_numbers:
        raise ChordError(f"{format_chord(chord)!r} is already in numbers")
    bass = None if chord.bass is None else _degree(chord.bass, key)
    return Chord(_degree(chord.root, key), chord.quality, bass)


def to_letters(chord: Chord, key: str) -> Chord:
    """Write a numbers chord in letters in a major key.

    A degree with an accidental keeps that accidental's direction: ``#4`` in G is ``C#`` and
    ``b7`` in C is ``Bb``. ``N.C.`` is returned unchanged.

    Raises:
        ChordError: The key is not accepted, the chord is already letters, or a note would
            need a double sharp or flat.

    """
    check_key(key)
    if chord.is_no_chord:
        return chord
    if not chord.is_numbers:
        raise ChordError(f"{format_chord(chord)!r} is already in letters")
    bass = None if chord.bass is None else _note(chord.bass, key)
    return Chord(_note(chord.root, key), chord.quality, bass)


def transpose(chord: Chord, from_key: str, to_key: str) -> Chord:
    """Move a letter chord from one major key to another through its numbers.

    Raises:
        ChordError: Either key is not accepted or a note would need a double sharp or flat.

    """
    return to_letters(to_numbers(chord, from_key), to_key)


def _pitch(note: str) -> int:
    """Return the semitones above C of a letter note such as ``C#`` or ``Bb``."""
    return (_NATURAL[note[0]] + _SHIFT[note[1:]]) % 12


def _offset(pitch: int, reference: int) -> int:
    """Return the signed semitones from ``reference`` to ``pitch``, from -6 to 5."""
    return (pitch - reference + 6) % 12 - 6


def _degree(note: str, key: str) -> str:
    """Return the degree of letter ``note`` in ``key``, with the accidental its spelling needs."""
    step = (LETTERS.index(note[0]) - LETTERS.index(key[0])) % 7
    offset = _offset(_pitch(note), _pitch(key) + _MAJOR_STEPS[step])
    if offset not in _ACCIDENTAL:
        raise ChordError(f"{note} in {key} would need a double sharp or flat")
    return _ACCIDENTAL[offset] + str(step + 1)


def _note(degree: str, key: str) -> str:
    """Return the letter note of a scale ``degree`` such as ``#4`` in ``key``."""
    step = int(degree[-1]) - 1
    letter = LETTERS[(LETTERS.index(key[0]) + step) % 7]
    pitch = _pitch(key) + _MAJOR_STEPS[step] + _SHIFT[degree[:-1]]
    offset = _offset(pitch, _NATURAL[letter])
    if offset not in _ACCIDENTAL:
        raise ChordError(f"{degree} in {key} would need a double sharp or flat")
    return letter + _ACCIDENTAL[offset]
```

- [ ] **Step 4: Run the tests and see them pass**

Run: `uv run pytest tests/unit/test_chords.py -q`

Expected: `337 passed`.

- [ ] **Step 5: Run the linters and type checker**

Run: `uv run ruff check src/songsheets/chords.py tests/unit/test_chords.py; uv run ruff format --check src/songsheets/chords.py tests/unit/test_chords.py; uv run mypy src/songsheets/chords.py tests/unit/test_chords.py`

Expected: `All checks passed!`, `2 files already formatted`, `Success: no issues found in 2 source files`.

- [ ] **Step 6: Stage the files**

Run: `git add src/songsheets/chords.py tests/unit/test_chords.py`

- [ ] **Before this commit: take `chords` off `NOT_YET_WRITTEN`**

`src/songsheets/chords.py` now exists, so the fitness test of Task 1 fails until its name is
removed from the set of modules not yet written. In `tests/fitness/import_rules.py`, change
the `NOT_YET_WRITTEN` assignment so it reads:

```python
NOT_YET_WRITTEN: frozenset[str] = frozenset({"chordpro", "placement", "docx_io"})
```

Run: `uv run ruff format tests/fitness/import_rules.py` and then
`uv run pytest tests/fitness -q --no-testmon`
Expected: PASS, with `chords`'s imports now checked. Stage it with this task's
other files before committing: `git add tests/fitness/import_rules.py`.

- [ ] **Step 7: Commit**

Run: `git commit -m "feat(chords): parse chord names and convert letters to numbers keeping spelling"`

Then check it landed: `git log -1 --oneline`.

### Task 6: Chord typesetting

**Files:**
- Modify: `src/songsheets/chords.py`
- Test: `tests/unit/test_chords.py` (modify)

**Interfaces:**
- Consumes (Task 5): `Chord`, `NO_CHORD`, `to_numbers`, `to_letters`, `parse_letters`, `parse_numbers`, `format_chord`, and the module's private `_SHIFT` and `_FLAT_SIGN`.
- Produces:
  - `class PieceStyle(enum.Enum)`: `NORMAL`, `SUPERSCRIPT`, `SMALL`.
  - `@dataclass(frozen=True) class Piece: text: str; style: PieceStyle; symbol_font: bool = False`.
  - `def typeset(chord: Chord) -> tuple[Piece, ...]`: the house typesetting of rules section 2.4. Extension numbers `SUPERSCRIPT`; `sus`, `maj`, `add` (and `dim`, `aug`, which the rules do not mention and which are typeset the same way as words) `SMALL`, with a number after them `SUPERSCRIPT`; a sharp or flat `SUPERSCRIPT`, before the number in a numbers chord; a numbers chord's flat is U+266D with `symbol_font=True`, a letter chord's a lowercase `b`; `m`, the slash and the bass's letter or number `NORMAL`. Neighboring runs with the same style and font are joined, so `A/C#` is `A/C` + superscript `#` and `F#7` is `F` + superscript `#7` (section 12.1). Joining the texts gives `format_chord(chord)`, with the flat sign in place of `b` in a numbers chord. "Two chords in one bar" in the 2.4 table is a line-layout rule, not a chord, and is not typeset here.

- [ ] **Step 1: Write the failing tests**

In `tests/unit/test_chords.py`, replace the `from songsheets.chords import (...)` block with:

```python
from songsheets.chords import (
    KEYS,
    LETTERS,
    NO_CHORD,
    QUALITIES,
    Chord,
    ChordError,
    Piece,
    PieceStyle,
    check_key,
    format_chord,
    parse_letters,
    parse_numbers,
    to_letters,
    to_numbers,
    transpose,
    typeset,
)
```

Then append to the end of the file:

```python
NORMAL = PieceStyle.NORMAL
SUPERSCRIPT = PieceStyle.SUPERSCRIPT
SMALL = PieceStyle.SMALL
FLAT_PIECE = Piece(FLAT_SIGN, SUPERSCRIPT, symbol_font=True)


class TestTypeset:
    """Tests for :func:`songsheets.chords.typeset`."""

    @pytest.mark.parametrize(
        ("chord", "expected"),
        [
            # Major chord
            (Chord("1"), (Piece("1", NORMAL),)),
            (Chord("G"), (Piece("G", NORMAL),)),
            # Minor chord
            (Chord("6", "m"), (Piece("6m", NORMAL),)),
            (Chord("E", "m"), (Piece("Em", NORMAL),)),
            # Slash chord (bass note)
            (Chord("1", "", "3"), (Piece("1/3", NORMAL),)),
            (Chord("5", "", "7"), (Piece("5/7", NORMAL),)),
            (Chord("G", "", "B"), (Piece("G/B", NORMAL),)),
            (Chord("D", "", "F#"), (Piece("D/F", NORMAL), Piece("#", SUPERSCRIPT))),
            # Extension number
            (Chord("2", "m7"), (Piece("2m", NORMAL), Piece("7", SUPERSCRIPT))),
            (Chord("A", "m7"), (Piece("Am", NORMAL), Piece("7", SUPERSCRIPT))),
            # sus, maj, add with no number
            (Chord("5", "sus"), (Piece("5", NORMAL), Piece("sus", SMALL))),
            (Chord("D", "sus"), (Piece("D", NORMAL), Piece("sus", SMALL))),
            (Chord("4", "maj"), (Piece("4", NORMAL), Piece("maj", SMALL))),
            (Chord("A", "add"), (Piece("A", NORMAL), Piece("add", SMALL))),
            # sus4, add9, maj7 and the like
            (
                Chord("5", "sus4"),
                (Piece("5", NORMAL), Piece("sus", SMALL), Piece("4", SUPERSCRIPT)),
            ),
            (
                Chord("4", "add9"),
                (Piece("4", NORMAL), Piece("add", SMALL), Piece("9", SUPERSCRIPT)),
            ),
            (
                Chord("4", "maj7"),
                (Piece("4", NORMAL), Piece("maj", SMALL), Piece("7", SUPERSCRIPT)),
            ),
            (
                Chord("D", "sus4"),
                (Piece("D", NORMAL), Piece("sus", SMALL), Piece("4", SUPERSCRIPT)),
            ),
            (
                Chord("A", "add9"),
                (Piece("A", NORMAL), Piece("add", SMALL), Piece("9", SUPERSCRIPT)),
            ),
            (
                Chord("F", "maj7"),
                (Piece("F", NORMAL), Piece("maj", SMALL), Piece("7", SUPERSCRIPT)),
            ),
            # A bare added number
            (Chord("6", "m2"), (Piece("6m", NORMAL), Piece("2", SUPERSCRIPT))),
            (Chord("A", "m2"), (Piece("Am", NORMAL), Piece("2", SUPERSCRIPT))),
            # Sharp or flat
            (Chord("F#"), (Piece("F", NORMAL), Piece("#", SUPERSCRIPT))),
            (Chord("Bb"), (Piece("B", NORMAL), Piece("b", SUPERSCRIPT))),
            # Raised or lowered scale number
            (
                Chord("2", "", "#4"),
                (Piece("2/", NORMAL), Piece("#", SUPERSCRIPT), Piece("4", NORMAL)),
            ),
            (Chord("b7"), (FLAT_PIECE, Piece("7", NORMAL))),
        ],
    )
    def test_follows_the_rules_table(self, chord: Chord, expected: tuple[Piece, ...]) -> None:
        """When given a chord from the rules' 2.4 table, typeset should style it as the table.

        Function under test: :func:`songsheets.chords.typeset`
        """
        assert typeset(chord) == expected

    @pytest.mark.parametrize(
        ("name", "key", "expected"),
        [
            (
                "A7/C#",
                "C",
                (
                    Piece("6", NORMAL),
                    Piece("7", SUPERSCRIPT),
                    Piece("/", NORMAL),
                    Piece("#", SUPERSCRIPT),
                    Piece("1", NORMAL),
                ),
            ),
            ("Bdim", "C", (Piece("7", NORMAL), Piece("dim", SMALL))),
            ("Caug", "C", (Piece("1", NORMAL), Piece("aug", SMALL))),
            ("F6", "C", (Piece("4", NORMAL), Piece("6", SUPERSCRIPT))),
            (
                "Em7b5",
                "C",
                (
                    Piece("3m", NORMAL),
                    Piece("7", SUPERSCRIPT),
                    FLAT_PIECE,
                    Piece("5", SUPERSCRIPT),
                ),
            ),
            ("Dsus", "F", (Piece("6", NORMAL), Piece("sus", SMALL))),
            ("Am7", "F", (Piece("3m", NORMAL), Piece("7", SUPERSCRIPT))),
            ("C9", "C", (Piece("1", NORMAL), Piece("9", SUPERSCRIPT))),
            ("C11", "C", (Piece("1", NORMAL), Piece("11", SUPERSCRIPT))),
            ("C13", "C", (Piece("1", NORMAL), Piece("13", SUPERSCRIPT))),
            (
                "Cmaj9",
                "C",
                (Piece("1", NORMAL), Piece("maj", SMALL), Piece("9", SUPERSCRIPT)),
            ),
        ],
    )
    def test_typesets_letters_read_as_numbers(
        self, name: str, key: str, expected: tuple[Piece, ...]
    ) -> None:
        """When a letter chord is read in a key, typeset should style its numbers chord.

        Function under test: :func:`songsheets.chords.typeset`
        """
        assert typeset(to_numbers(parse_letters(name), key)) == expected

    @pytest.mark.parametrize(
        ("name", "key", "expected"),
        [
            ("1/3", "A", (Piece("A/C", NORMAL), Piece("#", SUPERSCRIPT))),
            ("2/#4", "G", (Piece("A/C", NORMAL), Piece("#", SUPERSCRIPT))),
            ("67", "A", (Piece("F", NORMAL), Piece("#7", SUPERSCRIPT))),
            (
                "b7add9",
                "C",
                (
                    Piece("B", NORMAL),
                    Piece("b", SUPERSCRIPT),
                    Piece("add", SMALL),
                    Piece("9", SUPERSCRIPT),
                ),
            ),
            ("2m7", "G", (Piece("Am", NORMAL), Piece("7", SUPERSCRIPT))),
            ("5", "Bb", (Piece("F", NORMAL),)),
            ("5", "Eb", (Piece("B", NORMAL), Piece("b", SUPERSCRIPT))),
        ],
    )
    def test_typesets_numbers_written_in_letters(
        self, name: str, key: str, expected: tuple[Piece, ...]
    ) -> None:
        """When a numbers chord is written in a key, typeset should style its letter chord.

        Function under test: :func:`songsheets.chords.typeset`
        """
        assert typeset(to_letters(parse_numbers(name), key)) == expected

    @pytest.mark.parametrize(
        ("chord", "expected"),
        [
            (NO_CHORD, (Piece("N.C.", NORMAL),)),
            (Chord("E", "m7b5"), (Piece("Em", NORMAL), Piece("7b5", SUPERSCRIPT))),
            (
                Chord("C", "dim7"),
                (Piece("C", NORMAL), Piece("dim", SMALL), Piece("7", SUPERSCRIPT)),
            ),
            (
                Chord("E", "7sus4"),
                (
                    Piece("E", NORMAL),
                    Piece("7", SUPERSCRIPT),
                    Piece("sus", SMALL),
                    Piece("4", SUPERSCRIPT),
                ),
            ),
            (
                Chord("b7", "", "b6"),
                (FLAT_PIECE, Piece("7/", NORMAL), FLAT_PIECE, Piece("6", NORMAL)),
            ),
            (
                Chord("Bb", "", "Ab"),
                (
                    Piece("B", NORMAL),
                    Piece("b", SUPERSCRIPT),
                    Piece("/A", NORMAL),
                    Piece("b", SUPERSCRIPT),
                ),
            ),
        ],
    )
    def test_styles_qualities_the_table_leaves_out(
        self, chord: Chord, expected: tuple[Piece, ...]
    ) -> None:
        """When given no chord, m7b5, dim7, 7sus4 or two flats, typeset should style each run.

        Function under test: :func:`songsheets.chords.typeset`
        """
        assert typeset(chord) == expected

    @given(_letter_chords_in_a_key())
    def test_keeps_every_character_of_the_name(self, chord_and_key: tuple[Chord, str]) -> None:
        """When the runs are put back together, typeset should have kept the chord's name.

        Function under test: :func:`songsheets.chords.typeset`
        """
        # Arrange
        chord, key = chord_and_key
        numbers = to_numbers(chord, key)

        # Act
        letter_text = "".join(piece.text for piece in typeset(chord))
        numbers_text = "".join(piece.text for piece in typeset(numbers))

        # Assert
        assert letter_text == format_chord(chord)
        assert numbers_text.replace(FLAT_SIGN, "b") == format_chord(numbers)
```

- [ ] **Step 2: Run the tests and see them fail**

Run: `uv run pytest tests/unit/test_chords.py -q`

Expected: collection fails with `ImportError: cannot import name 'Piece' from 'songsheets.chords'`.

- [ ] **Step 3: Write the implementation**

In `src/songsheets/chords.py`, replace the import lines

```python
import re
from dataclasses import dataclass
```

with

```python
import enum
import re
from dataclasses import dataclass
```

Then append to the end of the file (two blank lines before `class PieceStyle`):

```python
class PieceStyle(enum.Enum):
    """How one piece of a typeset chord is printed (rules document, section 2.4)."""

    NORMAL = "normal"
    """On the line at the chord size."""
    SUPERSCRIPT = "superscript"
    """Word's superscript setting at the chord size."""
    SMALL = "small"
    """On the line at the small word size (``sus``, ``maj``, ``add``, ``dim``, ``aug``)."""


@dataclass(frozen=True)
class Piece:
    """A run of a typeset chord that shares one style.

    Attributes:
        text: The characters of the run.
        style: How the run is printed.
        symbol_font: Whether the run is the flat sign, drawn from the symbol font.

    """

    text: str
    style: PieceStyle
    symbol_font: bool = False


_QUALITY_TOKEN = re.compile(r"sus|maj|add|dim|aug|m|[#b]|\d+")
_SMALL_WORDS = frozenset({"sus", "maj", "add", "dim", "aug"})


def typeset(chord: Chord) -> tuple[Piece, ...]:
    """Split ``chord`` into the styled runs the house format prints.

    Extension numbers are superscript; ``sus``, ``maj``, ``add``, ``dim`` and ``aug`` are small
    words on the line, with any number after them superscript; a sharp or flat is superscript,
    before the number in a numbers chord. A numbers chord's flat is the flat sign in the symbol
    font, a letter chord's flat a lowercase ``b``. ``m``, the slash and the bass's letter or
    number are on the line. Neighboring runs of one style are joined.
    """
    if chord.is_no_chord:
        return (Piece(chord.root, PieceStyle.NORMAL),)
    numbers = chord.is_numbers
    pieces = _note_pieces(chord.root, numbers)
    for token in _QUALITY_TOKEN.findall(chord.quality):
        if token in _SMALL_WORDS:
            pieces.append(Piece(token, PieceStyle.SMALL))
        elif token == "m":
            pieces.append(Piece(token, PieceStyle.NORMAL))
        elif token in _SHIFT:
            pieces.append(_sign(token, numbers))
        else:
            pieces.append(Piece(token, PieceStyle.SUPERSCRIPT))
    if chord.bass is not None:
        pieces.append(Piece("/", PieceStyle.NORMAL))
        pieces.extend(_note_pieces(chord.bass, numbers))
    return _join(pieces)


def _note_pieces(note: str, numbers: bool) -> list[Piece]:
    """Return the runs of a root or bass: the accidental before a number, after a letter."""
    if numbers:
        accidental, base = note[:-1], note[-1]
        before = [_sign(accidental, numbers)] if accidental else []
        return [*before, Piece(base, PieceStyle.NORMAL)]
    accidental = note[1:]
    after = [_sign(accidental, numbers)] if accidental else []
    return [Piece(note[0], PieceStyle.NORMAL), *after]


def _sign(accidental: str, numbers: bool) -> Piece:
    """Return the superscript run for ``#`` or ``b``; a numbers flat is the flat sign."""
    if accidental == "b" and numbers:
        return Piece(_FLAT_SIGN, PieceStyle.SUPERSCRIPT, symbol_font=True)
    return Piece(accidental, PieceStyle.SUPERSCRIPT)


def _join(pieces: list[Piece]) -> tuple[Piece, ...]:
    """Join neighboring runs that have the same style and font."""
    joined: list[Piece] = []
    for piece in pieces:
        last = joined[-1] if joined else None
        if last is not None and (last.style, last.symbol_font) == (piece.style, piece.symbol_font):
            joined[-1] = Piece(last.text + piece.text, piece.style, piece.symbol_font)
        else:
            joined.append(piece)
    return tuple(joined)
```

- [ ] **Step 4: Run the tests and see them pass**

Run: `uv run pytest tests/unit/test_chords.py -q`

Expected: `388 passed`.

- [ ] **Step 5: Run the linters and type checker**

Run: `uv run ruff check src/songsheets/chords.py tests/unit/test_chords.py; uv run ruff format --check src/songsheets/chords.py tests/unit/test_chords.py; uv run mypy src/songsheets/chords.py tests/unit/test_chords.py`

Expected: `All checks passed!`, `2 files already formatted`, `Success: no issues found in 2 source files`.

- [ ] **Step 6: Stage the files**

Run: `git add src/songsheets/chords.py tests/unit/test_chords.py`

- [ ] **Step 7: Commit**

Run: `git commit -m "feat(chords): typeset chords in the house style"`

Then check it landed: `git log -1 --oneline`.

---

### Task 7: ChordPro model and `read`

**Files:**

- Create: `src/songsheets/chordpro.py`
- Test: `tests/unit/test_chordpro.py`

**Interfaces:**

- Consumes: nothing from the package (this module imports only the standard library; chord names stay plain strings). It assumes `src/songsheets/__init__.py` and `tests/unit/` already exist from the project setup.
- Produces, all in `songsheets.chordpro`:
  - `class ChordProError(ValueError)`: the message of a read error starts `line N:`.
  - `class LineKind(enum.Enum)`: `LYRIC`, `CHORDS_ONLY`, `COMMENT`, `DIRECTIVE`.
  - `class SectionKind(enum.Enum)`: `VERSE`, `CHORUS`, `BRIDGE`, `READING`.
  - `@dataclass(frozen=True) class ChordMark`: `index: int`, `text: str`, `annotation: bool = False`.
  - `@dataclass(frozen=True) class Line`: `kind: LineKind`, `lyric: str = ""`, `chords: tuple[ChordMark, ...] = ()`, `lead_in: ChordMark | None = None`, `tokens: tuple[str, ...] = ()`, `text: str = ""`, `style: str = "comment_italic"`.
  - `@dataclass(frozen=True) class Section`: `kind: SectionKind`, `label: str`, `lines: tuple[Line, ...]`, `key: str | None = None`.
  - `@dataclass(frozen=True) class Extra`: `text: str`, `position: int`.
  - `@dataclass(frozen=True) class Song`: `title`, `composer`, `copyright`, `ccli`, `key`, `tempo`, `time`, `roadmap`, `arrangement` (all `str | None = None`), `body: tuple[Section | Line, ...] = ()`, `extras: tuple[Extra, ...] = ()`.
  - `def read(text: str) -> Song`.

**How the model is shaped (read this before the steps).**

- A `Line` is one of four kinds. A `LYRIC` line has `lyric` (the words with the chords taken out) and `chords` (each mark's `index` is the character position in `lyric` it sits over). A `CHORDS_ONLY` line has `tokens`: chord names, `"|"` for a bar, and `"*words"` for an annotation, in the order written. A `COMMENT` line has `text`, kept raw (bracketed chords stay as typed), and `style`, either `comment_italic` (the house form) or `comment`. A `DIRECTIVE` line (only inside a section) has `text`: an unknown directive exactly as written, such as `{new_page}`, written back unchanged.
- A lead-in chord (`[A7/C#] Lorem ipsum`: a chord at the very start, then a space, then words) is in `Line.lead_in`, not in `chords`. The space is dropped from `lyric`, so `lyric` is `Lorem ipsum` and every index in `chords` counts from the first word.
- An annotation (`[*cresc.]`) is a `ChordMark` with `annotation=True` and the text after the star (`cresc.`). The repeat brace `[*} last time x3]` is the annotation `} last time x3`.
- `Song.body` holds `Section` items and top-level `Line` items (comments and notes between sections) in file order. A second `{key}` is not a body item: it is the `key` of the next `Section`. The song's first `{key}` is `Song.key`; sections after a key change are in the new key until the next change, and a consumer carries that forward.
- A directive the module does not know (`{capo: 2}`, `{album: x}`, `{x_other: 1}`, `{meta: album x}`) is an `Extra`: its text exactly as written and `position`, the number of body items before it. It is written just before `body[position]`, or after the last item when `position == len(body)`. An unknown directive inside a section is not an error: it is a `DIRECTIVE` line kept in place in that section's `lines`.
- Section kinds: `{start_of_verse}` is `VERSE` except that the label `Reading` makes it `READING` and the label `Refrain` makes it `CHORUS`; `{start_of_chorus}` is `CHORUS`; `{start_of_bridge}` is `BRIDGE`. A bare `{start_of_chorus}` is labeled `Chorus`, a bare bridge `Bridge`, a bare verse `Verse`. A chord inside a `READING` section is an error naming the line.

- [ ] **Step 1: Write the first failing tests (header directives, unknown directives, encoding)**

Create `tests/unit/test_chordpro.py`:

```python
"""Unit tests for songsheets.chordpro (Lorem Ipsum examples only)."""

import pytest

from songsheets.chordpro import ChordProError, Extra, Line, LineKind, read


def _cho(*lines: str) -> str:
    """Join lines into ChordPro text that ends with a newline."""
    return "\n".join(lines) + "\n"


class TestRead:
    """Tests for reading the header and the loose parts of a source."""

    def test_header_directives(self) -> None:
        """When a source has the header directives, read should fill the Song fields.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho(
            "{title: Lorem Ipsum Dolor Sit}",
            "{composer: Consectetur Adipiscing, Tempor Incididunt}",
            "{copyright: 0000 Lorem Ipsum Publishing}",
            "{meta: ccli 0000000}",
            "{key: G}",
            "{tempo: 60}",
            "{time: 4/4}",
            "{x_roadmap: I-V1-C-V1-C}",
            "{x_arrangement: blues}",
        )

        # Act
        song = read(text)

        # Assert
        assert (
            song.title,
            song.composer,
            song.copyright,
            song.ccli,
            song.key,
            song.tempo,
            song.time,
            song.roadmap,
            song.arrangement,
        ) == (
            "Lorem Ipsum Dolor Sit",
            "Consectetur Adipiscing, Tempor Incididunt",
            "0000 Lorem Ipsum Publishing",
            "0000000",
            "G",
            "60",
            "4/4",
            "I-V1-C-V1-C",
            "blues",
        )

    @pytest.mark.parametrize(
        "directive",
        ["{title: Lorem}", "{t: Lorem}", "{title Lorem}", "{ Title :  Lorem }", "{TITLE:Lorem}"],
    )
    def test_title_spellings(self, directive: str) -> None:
        """When the title is written in any accepted spelling, read should give the same title.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange & Act
        song = read(directive)

        # Assert
        assert song.title == "Lorem"

    def test_ccli_directive_alias(self) -> None:
        """When the number is written as ``{ccli: N}``, read should give the same ccli.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange & Act
        song = read("{ccli: 0000000}")

        # Assert
        assert song.ccli == "0000000"

    def test_missing_header_directives_are_none(self) -> None:
        """When a source has no header directives, read should leave every field None.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange & Act
        song = read("")

        # Assert
        assert (song.title, song.ccli, song.key, song.roadmap, song.body) == (
            None,
            None,
            None,
            None,
            (),
        )

    def test_unknown_directives_are_kept_in_order_with_their_position(self) -> None:
        """When a source has unknown directives, read should keep each with its position.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho(
            "{title: Lorem}",
            "{capo: 2}",
            "{album: Ipsum Dolor}",
            "{comment_italic: lorem solum}",
            "{x_other: 1}",
        )

        # Act
        song = read(text)

        # Assert
        assert song.extras == (
            Extra(text="{capo: 2}", position=0),
            Extra(text="{album: Ipsum Dolor}", position=0),
            Extra(text="{x_other: 1}", position=1),
        )

    def test_other_meta_names_are_unknown_directives(self) -> None:
        """When ``{meta}`` names something other than ccli, read should keep it as unknown.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange & Act
        song = read("{meta: album Lorem}")

        # Assert
        assert (song.ccli, song.extras) == (None, (Extra(text="{meta: album Lorem}", position=0),))

    def test_hash_lines_and_blank_lines_are_ignored(self) -> None:
        """When a source has ``#`` lines and blank lines, read should ignore them.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho("# lorem ipsum", "{title: Lorem}", "", "   ", "#{chord: G}", "{key: G}")

        # Act
        song = read(text)

        # Assert
        assert (song.title, song.key, song.body, song.extras) == ("Lorem", "G", (), ())

    def test_byte_order_mark_and_windows_line_endings(self) -> None:
        """When a source has a byte order mark and CRLF endings, read should not keep them.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = chr(0xFEFF) + "{title: Lorem}\r\n{key: G}\r\n{comment_italic: lorem solum}\r\n"

        # Act
        song = read(text)

        # Assert
        assert (song.title, song.key, song.body) == (
            "Lorem",
            "G",
            (Line(kind=LineKind.COMMENT, text="lorem solum"),),
        )

    @pytest.mark.parametrize(
        ("text", "line"),
        [
            ("{title: Lorem", "line 1"),
            (_cho("{title: Lorem}", "{title: Ipsum}"), "line 2"),
            (_cho("{key: G}", "", "{tempo: 60}", "{tempo: 70}"), "line 4"),
        ],
    )
    def test_bad_header_names_the_line(self, text: str, line: str) -> None:
        """When a directive is unclosed or repeated, read should raise an error naming the line.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange & Act & Assert
        with pytest.raises(ChordProError, match=line):
            read(text)
```

- [ ] **Step 2: Run the tests and see them fail**

Run: `uv run pytest tests/unit/test_chordpro.py -v`

Expected: collection error, `ModuleNotFoundError: No module named 'songsheets.chordpro'`.

- [ ] **Step 3: Write the model and a `read` that handles the header**

Create `src/songsheets/chordpro.py`. At this step `_content_line` is a stub that keeps a line as plain words; the next two cycles replace the stub and the `_Parser` class.

```python
"""Read and write ChordPro song sources (design section 4.1).

A song source is a standard ChordPro file with a few house conventions: chords sit in square
brackets inside the words, an annotation is a bracket that starts with a star, and the sections
are ``start_of_verse`` / ``start_of_chorus`` / ``start_of_bridge`` blocks. Chord names stay plain
strings here; this module imports nothing else from the package.

``write`` then ``read`` gives the same ``Song`` back, and ``read`` then ``write`` gives the same
text back for any text that ``write`` produced.
"""

import enum
import re
from dataclasses import dataclass


class ChordProError(ValueError):
    """A ChordPro text that cannot be read, or a song that cannot be written."""


class LineKind(enum.Enum):
    """What a ``Line`` holds."""

    LYRIC = "lyric"
    CHORDS_ONLY = "chords_only"
    COMMENT = "comment"
    DIRECTIVE = "directive"


class SectionKind(enum.Enum):
    """The kind of a section, which decides how a build prints it."""

    VERSE = "verse"
    CHORUS = "chorus"
    BRIDGE = "bridge"
    READING = "reading"


@dataclass(frozen=True)
class ChordMark:
    """A chord or annotation placed over a lyric.

    ``index`` is the character position in the lyric (with the marks removed) that the mark sits
    over. ``text`` is the chord name, or for an annotation the words without the leading star
    (``[*cresc.]`` is ``ChordMark(index, "cresc.", annotation=True)``).
    """

    index: int
    text: str
    annotation: bool = False


@dataclass(frozen=True)
class Line:
    """One line of a section or of the song body.

    A ``LYRIC`` line uses ``lyric`` and ``chords``. A lead-in chord (``[A7/C#] Lorem ipsum``: a
    chord at the very start followed by a space) is kept in ``lead_in`` and is not in ``chords``;
    ``lyric`` then holds only the words, and every index in ``chords`` counts from the first word.
    A ``CHORDS_ONLY`` line uses ``tokens``: chord names, annotations as ``"*words"``, and ``"|"``
    for a bar line, in the order written. A ``COMMENT`` line uses ``text`` (raw, including any
    bracketed chords) and ``style`` (``comment_italic`` or ``comment``). A ``DIRECTIVE`` line is a
    directive this module does not know, found inside a section: ``text`` holds it exactly as
    written, such as ``{new_page}``.
    """

    kind: LineKind
    lyric: str = ""
    chords: tuple[ChordMark, ...] = ()
    lead_in: ChordMark | None = None
    tokens: tuple[str, ...] = ()
    text: str = ""
    style: str = "comment_italic"


@dataclass(frozen=True)
class Section:
    """A verse, chorus, bridge or reading.

    ``key`` is the key named by a ``{key}`` directive written just before this section, other
    than the song's first ``{key}``. Sections after it are in that key until the next change.
    """

    kind: SectionKind
    label: str
    lines: tuple[Line, ...]
    key: str | None = None


@dataclass(frozen=True)
class Extra:
    """A directive this module does not know, kept as written.

    ``position`` is the number of body items before it: it is written just before
    ``body[position]``, or after the last item when it equals ``len(body)``.
    """

    text: str
    position: int


@dataclass(frozen=True)
class Song:
    """A song source: metadata, the body in file order, and the unknown directives."""

    title: str | None = None
    composer: str | None = None
    copyright: str | None = None
    ccli: str | None = None
    key: str | None = None
    tempo: str | None = None
    time: str | None = None
    roadmap: str | None = None
    arrangement: str | None = None
    body: tuple[Section | Line, ...] = ()
    extras: tuple[Extra, ...] = ()


_DIRECTIVE = re.compile(r"\{\s*([A-Za-z_][A-Za-z_0-9]*)\s*:?\s*(.*?)\s*\}", re.DOTALL)
_ALIASES = {
    "t": "title",
    "c": "comment",
    "ci": "comment_italic",
    "soc": "start_of_chorus",
    "eoc": "end_of_chorus",
    "sov": "start_of_verse",
    "eov": "end_of_verse",
    "sob": "start_of_bridge",
    "eob": "end_of_bridge",
}
_FIELDS = {
    "title": "title",
    "composer": "composer",
    "copyright": "copyright",
    "ccli": "ccli",
    "tempo": "tempo",
    "time": "time",
    "x_roadmap": "roadmap",
    "x_arrangement": "arrangement",
}


def _content_line(number: int, raw: str, *, reading: bool) -> Line:
    """Turn one line of words into a ``Line`` (chords are not read yet)."""
    return Line(kind=LineKind.LYRIC, lyric=raw)


class _Parser:
    """Reads one ChordPro text line by line and builds the ``Song``."""

    def __init__(self) -> None:
        """Start with an empty song."""
        self.fields: dict[str, str] = {}
        self.body: list[Section | Line] = []
        self.extras: list[Extra] = []

    def feed(self, number: int, raw: str) -> None:
        """Read line ``number`` (counted from 1)."""
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            return
        if stripped.startswith("{"):
            self._directive(number, stripped)
        else:
            self.body.append(_content_line(number, raw.rstrip(), reading=False))

    def finish(self) -> Song:
        """Return the song read so far."""
        return Song(
            title=self.fields.get("title"),
            composer=self.fields.get("composer"),
            copyright=self.fields.get("copyright"),
            ccli=self.fields.get("ccli"),
            key=self.fields.get("key"),
            tempo=self.fields.get("tempo"),
            time=self.fields.get("time"),
            roadmap=self.fields.get("roadmap"),
            arrangement=self.fields.get("arrangement"),
            body=tuple(self.body),
            extras=tuple(self.extras),
        )

    def _directive(self, number: int, stripped: str) -> None:
        """Read one ``{...}`` line."""
        match = _DIRECTIVE.fullmatch(stripped)
        if match is None:
            raise ChordProError(f"line {number}: directive has no closing brace")
        name = match.group(1).lower()
        name = _ALIASES.get(name, name)
        value = match.group(2)
        if name in ("comment", "comment_italic"):
            self.body.append(Line(kind=LineKind.COMMENT, text=value, style=name))
            return
        field = _FIELDS.get(name)
        if name == "meta":
            parts = value.split(None, 1)
            if parts and parts[0].lower() == "ccli":
                field, value = "ccli", (parts[1] if len(parts) > 1 else "")
        elif name == "key":
            field = "key"
        if field is None:
            self.extras.append(Extra(text=stripped, position=len(self.body)))
        elif field in self.fields:
            raise ChordProError(f"line {number}: {{{name}}} appears twice")
        else:
            self.fields[field] = value


def read(text: str) -> Song:
    """Read ChordPro text into a ``Song``.

    A leading byte order mark and Windows line endings are tolerated. Raises ``ChordProError``,
    naming the line, for text that is not a song source.
    """
    parser = _Parser()
    lines = text.removeprefix(chr(0xFEFF)).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    for number, raw in enumerate(lines, start=1):
        parser.feed(number, raw)
    return parser.finish()
```

- [ ] **Step 4: Run the tests and see them pass**

Run: `uv run pytest tests/unit/test_chordpro.py -v`

Expected: 15 passed.

- [ ] **Before this commit: take `chordpro` off `NOT_YET_WRITTEN`**

`src/songsheets/chordpro.py` now exists, so the fitness test of Task 1 fails until its name is
removed from the set of modules not yet written. In `tests/fitness/import_rules.py`, change
the `NOT_YET_WRITTEN` assignment so it reads:

```python
NOT_YET_WRITTEN: frozenset[str] = frozenset({"placement", "docx_io"})
```

Run: `uv run ruff format tests/fitness/import_rules.py` and then
`uv run pytest tests/fitness -q --no-testmon`
Expected: PASS, with `chordpro`'s imports now checked. Stage it with this task's
other files before committing: `git add tests/fitness/import_rules.py`.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/chordpro.py tests/unit/test_chordpro.py
```

```bash
git commit -m "feat(chordpro): add the song model and read the header directives"
```

- [ ] **Step 6: Write the failing tests for sections, labels and key changes**

In `tests/unit/test_chordpro.py`, replace everything above the `_cho` helper (the module docstring and the imports) with:

```python
"""Unit tests for songsheets.chordpro (Lorem Ipsum examples only)."""

import pytest

from songsheets.chordpro import ChordProError, Extra, Line, LineKind, Section, SectionKind, read
```

Then append to the end of the file:

```python
class TestReadSections:
    """Tests for reading sections, their labels and kinds, and key changes."""

    @pytest.mark.parametrize(
        "start",
        ["{start_of_verse: Verse 1}", '{start_of_verse label="Verse 1"}', "{sov: Verse 1}"],
    )
    def test_label_forms_read_the_same(self, start: str) -> None:
        """When a verse label is written in any accepted form, read should give one section.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho(start, "Lorem ipsum dolor sit amet", "{end_of_verse}")

        # Act
        song = read(text)

        # Assert
        assert song.body == (
            Section(
                kind=SectionKind.VERSE,
                label="Verse 1",
                lines=(Line(kind=LineKind.LYRIC, lyric="Lorem ipsum dolor sit amet"),),
            ),
        )

    @pytest.mark.parametrize(
        ("start", "end", "kind", "label"),
        [
            ("{start_of_chorus}", "{end_of_chorus}", SectionKind.CHORUS, "Chorus"),
            ("{soc}", "{eoc}", SectionKind.CHORUS, "Chorus"),
            ("{start_of_chorus: Chorus 2}", "{end_of_chorus}", SectionKind.CHORUS, "Chorus 2"),
            ("{start_of_chorus: Refrain}", "{end_of_chorus}", SectionKind.CHORUS, "Refrain"),
            ("{start_of_verse: Refrain}", "{end_of_verse}", SectionKind.CHORUS, "Refrain"),
            ("{start_of_bridge}", "{end_of_bridge}", SectionKind.BRIDGE, "Bridge"),
            ("{sob: Bridge 2}", "{eob}", SectionKind.BRIDGE, "Bridge 2"),
            ("{start_of_verse: Reading}", "{end_of_verse}", SectionKind.READING, "Reading"),
            ("{start_of_verse: Intro}", "{end_of_verse}", SectionKind.VERSE, "Intro"),
            ("{start_of_verse}", "{eov}", SectionKind.VERSE, "Verse"),
        ],
    )
    def test_section_kind_and_label(
        self, start: str, end: str, kind: SectionKind, label: str
    ) -> None:
        """When a section is opened in any form, read should give its kind and its label.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho(start, "Lorem ipsum", end)

        # Act
        song = read(text)

        # Assert
        section = song.body[0]
        assert isinstance(section, Section)
        assert (section.kind, section.label) == (kind, label)

    def test_second_key_belongs_to_the_next_section(self) -> None:
        """When a second ``{key}`` precedes a section, read should put it on that section.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho(
            "{key: G}",
            "{start_of_chorus}",
            "Lorem ipsum",
            "{end_of_chorus}",
            "{comment_italic: modulate}",
            "{key: A}",
            "{start_of_chorus}",
            "Lorem ipsum",
            "{end_of_chorus}",
        )

        # Act
        song = read(text)

        # Assert
        keys = [item.key for item in song.body if isinstance(item, Section)]
        assert (song.key, keys, len(song.body)) == ("G", [None, "A"], 3)

    def test_comments_and_notes_between_sections_stay_in_the_body(self) -> None:
        """When a comment sits between sections, read should keep it in file order in the body.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho(
            "{comment_italic: intro: last line of Verse 1}",
            "{start_of_verse: Verse 1}",
            "{end_of_verse}",
            "{c: lorem solum}",
        )

        # Act
        song = read(text)

        # Assert
        assert [type(item).__name__ for item in song.body] == ["Line", "Section", "Line"]
        assert song.body[2] == Line(kind=LineKind.COMMENT, text="lorem solum", style="comment")

    def test_unknown_directive_inside_a_section_is_kept_in_place(self) -> None:
        """When an unknown directive is inside a section, read should keep it as a line there.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho(
            "{start_of_verse: Verse 1}",
            "Lorem ipsum",
            "{new_page}",
            "{ textfont : Arial }",
            "{end_of_verse}",
        )

        # Act
        song = read(text)

        # Assert
        section = song.body[0]
        assert isinstance(section, Section)
        assert section.lines[1:] == (
            Line(kind=LineKind.DIRECTIVE, text="{new_page}"),
            Line(kind=LineKind.DIRECTIVE, text="{ textfont : Arial }"),
        )
        assert song.extras == ()

    def test_known_metadata_inside_a_section_is_an_error(self) -> None:
        """When a known header directive is inside a section, read should raise naming its line.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho("{start_of_verse: Verse 1}", "{title: Lorem}", "{end_of_verse}")

        # Act & Assert
        with pytest.raises(ChordProError, match="line 2"):
            read(text)

    @pytest.mark.parametrize(
        ("text", "line"),
        [
            (_cho("{title: Lorem}", "{start_of_verse: Verse 1}", "Lorem ipsum"), "line 2"),
            (_cho("{start_of_verse: Verse 1}", "{end_of_chorus}"), "line 2"),
            (_cho("{end_of_verse}"), "line 1"),
            (_cho("{start_of_verse: Verse 1}", "{start_of_chorus}"), "line 2"),
            (_cho("{key: G}", "", "{key: A}"), "line 3"),
            (_cho("{key: G}", "{key: A}", "{key: B}", "{start_of_verse}"), "line 3"),
            (_cho("{start_of_verse}", "{key: A}", "{end_of_verse}"), "line 2"),
        ],
    )
    def test_structure_errors_name_the_line(self, text: str, line: str) -> None:
        """When sections are unclosed, mismatched or a key change is stray, read should name it.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange & Act & Assert
        with pytest.raises(ChordProError, match=line):
            read(text)
```

- [ ] **Step 7: Run the tests and see them fail**

Run: `uv run pytest tests/unit/test_chordpro.py -v`

Expected: 23 failed, 16 passed. The section tests fail because `{start_of_verse}` and the other section directives are still read as unknown directives and the lines between them as body lines.

- [ ] **Step 8: Read sections, labels and key changes**

In `src/songsheets/chordpro.py`, replace the whole `_Parser` class (from `class _Parser:` down to, but not including, `def read(`) with the block below. It adds the section constants and helpers above the class, and the open-section handling, the key-change rule and the closing checks inside it.

```python
_DIRECTIVE_WORDS = ("verse", "chorus", "bridge")
_DEFAULT_LABELS = {"verse": "Verse", "chorus": "Chorus", "bridge": "Bridge"}
_LABEL = re.compile(r'label\s*=\s*(?:"([^"]*)"|(\S.*))')


def _label_of(value: str) -> str:
    """Return the label in a section directive, whether written plainly or as ``label="..."``."""
    match = _LABEL.fullmatch(value)
    if match is None:
        return value
    return match.group(1) if match.group(1) is not None else match.group(2)


def _kind_of(word: str, label: str) -> SectionKind:
    """Return the section kind for a directive word and label (``Reading``, ``Refrain``)."""
    if word == "verse" and label.casefold() == "reading":
        return SectionKind.READING
    if word == "verse" and label.casefold() == "refrain":
        return SectionKind.CHORUS
    return SectionKind(word)


@dataclass
class _Open:
    """A section whose closing directive has not been read yet."""

    word: str
    kind: SectionKind
    label: str
    key: str | None
    start: int
    lines: list[Line]


class _Parser:
    """Reads one ChordPro text line by line and builds the ``Song``."""

    def __init__(self) -> None:
        """Start with an empty song."""
        self.fields: dict[str, str] = {}
        self.body: list[Section | Line] = []
        self.extras: list[Extra] = []
        self.open: _Open | None = None
        self.pending_key: tuple[str, int] | None = None

    def feed(self, number: int, raw: str) -> None:
        """Read line ``number`` (counted from 1)."""
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            return
        if stripped.startswith("{"):
            self._directive(number, stripped)
        else:
            reading = self.open is not None and self.open.kind is SectionKind.READING
            self._add_line(_content_line(number, raw.rstrip(), reading=reading))

    def finish(self) -> Song:
        """Return the finished song, or raise if a section or a key change is left open."""
        if self.open is not None:
            raise ChordProError(
                f"line {self.open.start}: {{start_of_{self.open.word}}} is never closed"
            )
        if self.pending_key is not None:
            key, number = self.pending_key
            raise ChordProError(f"line {number}: {{key: {key}}} is not followed by a section")
        return Song(
            title=self.fields.get("title"),
            composer=self.fields.get("composer"),
            copyright=self.fields.get("copyright"),
            ccli=self.fields.get("ccli"),
            key=self.fields.get("key"),
            tempo=self.fields.get("tempo"),
            time=self.fields.get("time"),
            roadmap=self.fields.get("roadmap"),
            arrangement=self.fields.get("arrangement"),
            body=tuple(self.body),
            extras=tuple(self.extras),
        )

    def _add_line(self, line: Line) -> None:
        """Put a line in the open section, or in the body when none is open."""
        if self.open is not None:
            self.open.lines.append(line)
        else:
            self.body.append(line)

    def _directive(self, number: int, stripped: str) -> None:
        """Read one ``{...}`` line."""
        match = _DIRECTIVE.fullmatch(stripped)
        if match is None:
            raise ChordProError(f"line {number}: directive has no closing brace")
        name = match.group(1).lower()
        name = _ALIASES.get(name, name)
        value = match.group(2)
        word = name.removeprefix("start_of_").removeprefix("end_of_")
        if name.startswith("start_of_") and word in _DIRECTIVE_WORDS:
            self._start(number, word, value)
        elif name.startswith("end_of_") and word in _DIRECTIVE_WORDS:
            self._end(number, word)
        elif name in ("comment", "comment_italic"):
            self._add_line(Line(kind=LineKind.COMMENT, text=value, style=name))
        elif name == "key":
            self._key(number, value)
        else:
            self._metadata(number, name, value, stripped)

    def _start(self, number: int, word: str, value: str) -> None:
        """Open a section."""
        if self.open is not None:
            raise ChordProError(
                f"line {number}: {{start_of_{self.open.word}}} on line {self.open.start} "
                "is not closed"
            )
        label = _label_of(value) or _DEFAULT_LABELS[word]
        key = self.pending_key[0] if self.pending_key is not None else None
        self.pending_key = None
        self.open = _Open(word, _kind_of(word, label), label, key, number, [])

    def _end(self, number: int, word: str) -> None:
        """Close the open section."""
        if self.open is None or self.open.word != word:
            raise ChordProError(f"line {number}: {{end_of_{word}}} has no matching start")
        section = Section(
            kind=self.open.kind,
            label=self.open.label,
            lines=tuple(self.open.lines),
            key=self.open.key,
        )
        self.body.append(section)
        self.open = None

    def _key(self, number: int, value: str) -> None:
        """Read a ``{key}``: the first is the song's key, later ones belong to a section."""
        if self.open is not None:
            raise ChordProError(f"line {number}: {{key}} is not allowed inside a section")
        if "key" not in self.fields:
            self.fields["key"] = value
        elif self.pending_key is not None:
            raise ChordProError(f"line {number}: second {{key}} before the same section")
        else:
            self.pending_key = (value, number)

    def _metadata(self, number: int, name: str, value: str, stripped: str) -> None:
        """Read a metadata directive, or keep an unknown one as an ``Extra`` or a line."""
        field = _FIELDS.get(name)
        if name == "meta":
            parts = value.split(None, 1)
            if parts and parts[0].lower() == "ccli":
                field, value = "ccli", (parts[1] if len(parts) > 1 else "")
        if field is None and self.open is not None:
            self.open.lines.append(Line(kind=LineKind.DIRECTIVE, text=stripped))
        elif self.open is not None:
            raise ChordProError(f"line {number}: {{{name}}} is not allowed inside a section")
        elif field is None:
            self.extras.append(Extra(text=stripped, position=len(self.body)))
        elif field in self.fields:
            raise ChordProError(f"line {number}: {{{name}}} appears twice")
        else:
            self.fields[field] = value
```

- [ ] **Step 9: Run the tests and see them pass**

Run: `uv run pytest tests/unit/test_chordpro.py -v`

Expected: 39 passed.

- [ ] **Step 10: Commit**

```bash
git add src/songsheets/chordpro.py tests/unit/test_chordpro.py
```

```bash
git commit -m "feat(chordpro): read sections, labels and key changes"
```

- [ ] **Step 11: Write the failing tests for chords, annotations, lead-ins, chord-only lines and comments**

In `tests/unit/test_chordpro.py`, replace the module docstring and imports above `_cho` with:

```python
"""Unit tests for songsheets.chordpro (Lorem Ipsum examples only)."""

import pytest

from songsheets.chordpro import (
    ChordMark,
    ChordProError,
    Extra,
    Line,
    LineKind,
    Section,
    SectionKind,
    read,
)
```

Then append to the end of the file:

```python
def _only_line(*text_lines: str) -> Line:
    """Read the lines inside one verse and return the single line of the section."""
    song = read(_cho("{start_of_verse: Verse 1}", *text_lines, "{end_of_verse}"))
    section = song.body[0]
    assert isinstance(section, Section)
    assert len(section.lines) == 1
    return section.lines[0]


class TestReadLines:
    """Tests for reading chords, annotations, lead-ins, chord-only lines and comments."""

    def test_chords_sit_at_character_positions(self) -> None:
        """When chords are inside the words, read should place each at its letter.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange & Act
        line = _only_line("[G]Lorem ipsum dolor [G/B]sit am[C]et")

        # Assert
        assert line == Line(
            kind=LineKind.LYRIC,
            lyric="Lorem ipsum dolor sit amet",
            chords=(ChordMark(0, "G"), ChordMark(18, "G/B"), ChordMark(24, "C")),
        )

    def test_annotation_is_a_mark_with_the_flag(self) -> None:
        """When a bracket starts with a star, read should give an annotation mark.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange & Act
        line = _only_line("[C]Dolor [D]sit amet [G]lorem [*cresc.]")

        # Assert
        assert line.lyric == "Dolor sit amet lorem "
        assert line.chords[-1] == ChordMark(21, "cresc.", annotation=True)

    def test_repeat_brace_annotation_keeps_its_brace(self) -> None:
        """When an annotation is ``[*} last time x3]``, read should keep the brace in its text.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange & Act
        line = _only_line("[C]Lorem ipsum [*} last time x3]")

        # Assert
        assert line.chords == (ChordMark(0, "C"), ChordMark(12, "} last time x3", annotation=True))

    def test_lead_in_chord_is_split_off(self) -> None:
        """When a chord at the start is followed by a space, read should make it the lead-in.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange & Act
        line = _only_line("[A7/C#] Lorem [D]ipsum")

        # Assert
        assert line == Line(
            kind=LineKind.LYRIC,
            lyric="Lorem ipsum",
            chords=(ChordMark(6, "D"),),
            lead_in=ChordMark(0, "A7/C#"),
        )

    @pytest.mark.parametrize("written", ["[A]Lorem ipsum", "[*cresc.] Lorem ipsum"])
    def test_no_lead_in_without_the_space_or_for_an_annotation(self, written: str) -> None:
        """When the start mark has no space after it or is an annotation, read should not split it.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange & Act
        line = _only_line(written)

        # Assert
        assert line.lead_in is None
        assert line.chords[0].index == 0

    @pytest.mark.parametrize(
        ("written", "tokens"),
        [
            ("[A] [E] | [D]", ("A", "E", "|", "D")),
            ("[A][E]|[D]", ("A", "E", "|", "D")),
            ("| [G] [*cresc.] |", ("|", "G", "*cresc.", "|")),
            ("[G]", ("G",)),
        ],
    )
    def test_chord_only_line(self, written: str, tokens: tuple[str, ...]) -> None:
        """When a line holds only chords and bars, read should give a chord-only line.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange & Act
        line = _only_line(written)

        # Assert
        assert line == Line(kind=LineKind.CHORDS_ONLY, tokens=tokens)

    def test_comment_keeps_bracketed_chords_raw(self) -> None:
        """When a comment holds bracketed chords, read should keep its text raw.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange & Act
        line = _only_line("{ci: intro: [G] [C] [D] x2}")

        # Assert
        assert line == Line(kind=LineKind.COMMENT, text="intro: [G] [C] [D] x2")

    @pytest.mark.parametrize("written", ["Lorem [G ipsum", "Lorem [] ipsum", "Lorem [G[C]] ipsum"])
    def test_bad_brackets_name_the_line(self, written: str) -> None:
        """When a bracket has no end, is empty or is nested, read should raise naming the line.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho("{start_of_verse: Verse 1}", written, "{end_of_verse}")

        # Act & Assert
        with pytest.raises(ChordProError, match="line 2"):
            read(text)

    def test_chord_in_a_reading_is_an_error(self) -> None:
        """When a Reading section holds a chord, read should raise naming the line.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho("{start_of_verse: Reading}", "Lorem [G]ipsum", "{end_of_verse}")

        # Act & Assert
        with pytest.raises(ChordProError, match="line 2"):
            read(text)

    def test_plain_text_in_a_reading_is_kept(self) -> None:
        """When a Reading section holds plain text, read should keep it as lyric lines.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho("{start_of_verse: Reading}", "Lorem ipsum dolor", "{end_of_verse}")

        # Act
        song = read(text)

        # Assert
        section = song.body[0]
        assert isinstance(section, Section)
        assert section.lines == (Line(kind=LineKind.LYRIC, lyric="Lorem ipsum dolor"),)
```

- [ ] **Step 12: Run the tests and see them fail**

Run: `uv run pytest tests/unit/test_chordpro.py -v`

Expected: 14 failed, 41 passed. The failures are the lyric lines: `[G]` is still part of the words.

- [ ] **Step 13: Read chords, annotations, lead-ins and chord-only lines**

In `src/songsheets/chordpro.py`, replace the `_content_line` stub (from `def _content_line` down to, but not including, `_DIRECTIVE_WORDS = `) with the block below. It adds the bracket splitter and the real `_content_line`.

```python
_TOKEN = re.compile(r"\[[^\]]*\]|\|")


def _split_marks(number: int, raw: str) -> tuple[str, tuple[ChordMark, ...]]:
    """Split a line into its words and the chords and annotations placed over them."""
    lyric: list[str] = []
    marks: list[ChordMark] = []
    position = 0
    while position < len(raw):
        if raw[position] != "[":
            lyric.append(raw[position])
            position += 1
            continue
        end = raw.find("]", position + 1)
        if end == -1:
            raise ChordProError(f"line {number}: '[' has no closing ']'")
        inner = raw[position + 1 : end]
        if not inner or "[" in inner:
            raise ChordProError(f"line {number}: empty or nested brackets")
        if inner.startswith("*"):
            marks.append(ChordMark(len(lyric), inner[1:], annotation=True))
        else:
            marks.append(ChordMark(len(lyric), inner))
        position = end + 1
    return "".join(lyric), tuple(marks)


def _content_line(number: int, raw: str, *, reading: bool) -> Line:
    """Turn one line of words and chords into a ``Line``.

    A line of only chords, annotations and bars is a chord-only line. A chord at the very start
    followed by a space and words is a lead-in chord. A chord in a ``Reading`` section is an error.
    """
    lyric, marks = _split_marks(number, raw)
    if reading and any(not mark.annotation for mark in marks):
        raise ChordProError(f"line {number}: a Reading section carries no chords")
    if lyric.strip(" |") == "" and (marks or "|" in lyric):
        tokens = tuple(
            "|" if found.group(0) == "|" else found.group(0)[1:-1] for found in _TOKEN.finditer(raw)
        )
        return Line(kind=LineKind.CHORDS_ONLY, tokens=tokens)
    lead_in = None
    first = marks[0] if marks else None
    if (
        first is not None
        and not first.annotation
        and first.index == 0
        and lyric.startswith(" ")
        and lyric.strip()
        and all(mark.index >= 1 for mark in marks[1:])
    ):
        lead_in = first
        lyric = lyric[1:]
        marks = tuple(ChordMark(mark.index - 1, mark.text, mark.annotation) for mark in marks[1:])
    return Line(kind=LineKind.LYRIC, lyric=lyric, chords=marks, lead_in=lead_in)
```

- [ ] **Step 14: Run the tests and see them pass**

Run: `uv run pytest tests/unit/test_chordpro.py -v`

Expected: 55 passed.

- [ ] **Step 15: Run the type check and the linter**

Run: `uv run mypy`

Expected: `Success: no issues found`.

Run: `uv run ruff check src tests`

Expected: `All checks passed!`

Run: `uv run ruff format --check src tests`

Expected: all files already formatted.

- [ ] **Step 16: Commit**

```bash
git add src/songsheets/chordpro.py tests/unit/test_chordpro.py
```

```bash
git commit -m "feat(chordpro): read chords, annotations, lead-in chords and chord-only lines"
```

### Task 8: ChordPro `write`, round trips, `read_file` and the sample file

**Files:**

- Modify: `src/songsheets/chordpro.py`
- Create: `tests/fixtures/lorem_ipsum_sample.cho`
- Modify (Test): `tests/unit/test_chordpro.py`

**Interfaces:**

- Consumes: everything Task 7 produced (`Song`, `Section`, `Line`, `ChordMark`, `Extra`, `LineKind`, `SectionKind`, `ChordProError`, `read`).
- Produces, in `songsheets.chordpro`:
  - `def write(song: Song) -> str`: always the long directive forms; the header in the fixed order title, composer, copyright, `{meta: ccli N}`, key, tempo, time, `x_roadmap`, `x_arrangement`; unknown directives at their position; one blank line before each body item; text ends with a newline; an empty song gives `""`. Raises `ChordProError` for a section key when the song has no key, and for a chord whose index is outside its lyric.
  - `def read_file(path: Path) -> Song`: UTF-8, tolerates a byte order mark and Windows line endings. There is no `write_file` yet; file safety comes in a later plan.
- Guarantees: `read(write(song)) == song` for any song whose sections are consistent (a `READING` section holds no chords, a section `key` needs a song `key`, a chord's index lies inside its lyric, and a `VERSE` is not labeled `Reading` or `Refrain`), and `write(read(text)) == text` for any text that `write` produced.

- [ ] **Step 1: Write the failing tests for the header, body order, unknown directives and chord-only lines**

In `tests/unit/test_chordpro.py`, replace the module docstring and imports above `_cho` with:

```python
"""Unit tests for songsheets.chordpro (Lorem Ipsum examples only)."""

import pytest

from songsheets.chordpro import (
    ChordMark,
    ChordProError,
    Extra,
    Line,
    LineKind,
    Section,
    SectionKind,
    Song,
    read,
    write,
)
```

Then append to the end of the file:

```python
class TestWrite:
    """Tests for writing the header, the body and the unknown directives."""

    def test_header_in_fixed_order(self) -> None:
        """When a song has header fields, write should put them first in the house order.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = Song(
            title="Lorem Ipsum Dolor Sit",
            composer="Consectetur Adipiscing, Tempor Incididunt",
            copyright="0000 Lorem Ipsum Publishing",
            ccli="0000000",
            key="G",
            tempo="60",
            time="4/4",
            roadmap="I-V1-C-V1-C",
            arrangement="blues",
        )

        # Act
        text = write(song)

        # Assert
        assert text == _cho(
            "{title: Lorem Ipsum Dolor Sit}",
            "{composer: Consectetur Adipiscing, Tempor Incididunt}",
            "{copyright: 0000 Lorem Ipsum Publishing}",
            "{meta: ccli 0000000}",
            "{key: G}",
            "{tempo: 60}",
            "{time: 4/4}",
            "{x_roadmap: I-V1-C-V1-C}",
            "{x_arrangement: blues}",
        )

    def test_empty_song_is_empty_text(self) -> None:
        """When a song has nothing in it, write should give empty text.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange & Act & Assert
        assert write(Song()) == ""

    def test_sections_comments_and_extras_in_body_order(self) -> None:
        """When the body has comments and sections, write should keep their order and spacing.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = Song(
            title="Lorem",
            key="G",
            body=(
                Line(kind=LineKind.COMMENT, text="intro: last line of Verse 1"),
                Section(
                    kind=SectionKind.VERSE,
                    label="Verse 1",
                    lines=(
                        Line(kind=LineKind.COMMENT, text="lorem solum"),
                        Line(kind=LineKind.LYRIC, lyric="Lorem ipsum dolor"),
                    ),
                ),
                Section(kind=SectionKind.CHORUS, label="Chorus", lines=()),
                Section(kind=SectionKind.CHORUS, label="Refrain", lines=(), key="A"),
                Section(kind=SectionKind.BRIDGE, label="Bridge 2", lines=()),
                Section(kind=SectionKind.READING, label="Reading", lines=()),
                Line(kind=LineKind.COMMENT, text="lorem", style="comment"),
            ),
            extras=(
                Extra(text="{capo: 2}", position=0),
                Extra(text="{x_other: 1}", position=2),
                Extra(text="{album: Ipsum}", position=7),
            ),
        )

        # Act
        text = write(song)

        # Assert
        assert text == _cho(
            "{title: Lorem}",
            "{key: G}",
            "{capo: 2}",
            "",
            "{comment_italic: intro: last line of Verse 1}",
            "",
            "{start_of_verse: Verse 1}",
            "{comment_italic: lorem solum}",
            "Lorem ipsum dolor",
            "{end_of_verse}",
            "",
            "{x_other: 1}",
            "",
            "{start_of_chorus}",
            "{end_of_chorus}",
            "",
            "{key: A}",
            "{start_of_chorus: Refrain}",
            "{end_of_chorus}",
            "",
            "{start_of_bridge: Bridge 2}",
            "{end_of_bridge}",
            "",
            "{start_of_verse: Reading}",
            "{end_of_verse}",
            "",
            "{comment: lorem}",
            "",
            "{album: Ipsum}",
        )

    def test_section_key_without_song_key_is_an_error(self) -> None:
        """When a section has a key but the song has none, write should raise an error.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = Song(body=(Section(kind=SectionKind.VERSE, label="Verse 1", lines=(), key="A"),))

        # Act & Assert
        with pytest.raises(ChordProError, match="song's own key"):
            write(song)

    def test_chord_only_line(self) -> None:
        """When a line is chord-only, write should put one space between chords and bars.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        line = Line(kind=LineKind.CHORDS_ONLY, tokens=("A", "E", "|", "D", "*cresc."))
        song = Song(body=(line,))

        # Act
        text = write(song)

        # Assert
        assert text == "[A] [E] | [D] [*cresc.]\n"

    def test_unknown_directive_line_is_written_as_it_was(self) -> None:
        """When a section holds a directive line, write should give its text back unchanged.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        lines = (Line(kind=LineKind.DIRECTIVE, text="{ textfont : Arial }"),)
        song = Song(body=(Section(kind=SectionKind.VERSE, label="Verse 1", lines=lines),))

        # Act
        text = write(song)

        # Assert
        assert text == _cho("{start_of_verse: Verse 1}", "{ textfont : Arial }", "{end_of_verse}")
```

- [ ] **Step 2: Run the tests and see them fail**

Run: `uv run pytest tests/unit/test_chordpro.py -v`

Expected: collection error, `ImportError: cannot import name 'write' from 'songsheets.chordpro'`.

- [ ] **Step 3: Write `write`**

Append to the end of `src/songsheets/chordpro.py`. Chords inside lyric lines are not written yet: `_lyric_text` is a stub that writes only the words, and the next cycle replaces it.

```python
_WRITE_WORDS = {
    SectionKind.VERSE: "verse",
    SectionKind.CHORUS: "chorus",
    SectionKind.BRIDGE: "bridge",
    SectionKind.READING: "verse",
}
_BARE_LABELS = {SectionKind.CHORUS: "Chorus", SectionKind.BRIDGE: "Bridge"}


def _directive_text(name: str, value: str) -> str:
    """Return ``{name: value}``, or ``{name}`` when the value is empty."""
    return f"{{{name}}}" if value == "" else f"{{{name}: {value}}}"


def _mark_text(mark: ChordMark) -> str:
    """Return a chord or annotation as written in brackets."""
    return f"[*{mark.text}]" if mark.annotation else f"[{mark.text}]"


def _lyric_text(line: Line) -> str:
    """Return a lyric line as written (chords are not written yet)."""
    return line.lyric


def _line_text(line: Line) -> str:
    """Return one line as written."""
    if line.kind is LineKind.DIRECTIVE:
        return line.text
    if line.kind is LineKind.COMMENT:
        return _directive_text(line.style, line.text)
    if line.kind is LineKind.CHORDS_ONLY:
        return " ".join("|" if token == "|" else f"[{token}]" for token in line.tokens)
    return _lyric_text(line)


def _section_lines(song: Song, section: Section) -> list[str]:
    """Return the lines of one section: its key change, start, lines and end."""
    lines: list[str] = []
    if section.key is not None:
        if song.key is None:
            raise ChordProError("a section key needs the song's own key")
        lines.append(_directive_text("key", section.key))
    word = _WRITE_WORDS[section.kind]
    label = "" if _BARE_LABELS.get(section.kind) == section.label else section.label
    lines.append(_directive_text(f"start_of_{word}", label))
    lines.extend(_line_text(line) for line in section.lines)
    lines.append(_directive_text(f"end_of_{word}", ""))
    return lines


def write(song: Song) -> str:
    """Write a ``Song`` as ChordPro text, always in the long directive forms.

    The header comes first in a fixed order, then the body in order with one blank line before
    each item. Raises ``ChordProError`` for a section key with no song key, or a chord outside
    its lyric.
    """
    pairs = (
        ("title", song.title),
        ("composer", song.composer),
        ("copyright", song.copyright),
        ("meta", None if song.ccli is None else f"ccli {song.ccli}".rstrip()),
        ("key", song.key),
        ("tempo", song.tempo),
        ("time", song.time),
        ("x_roadmap", song.roadmap),
        ("x_arrangement", song.arrangement),
    )
    out = [_directive_text(name, value) for name, value in pairs if value is not None]
    extras: dict[int, list[str]] = {}
    for extra in song.extras:
        extras.setdefault(min(extra.position, len(song.body)), []).append(extra.text)
    out.extend(extras.get(0, []))
    for index in range(len(song.body) + 1):
        if index > 0:
            for text in extras.get(index, []):
                out.extend(["", text] if out else [text])
        if index < len(song.body):
            item = song.body[index]
            block = _section_lines(song, item) if isinstance(item, Section) else [_line_text(item)]
            out.extend(["", *block] if out else block)
    return "\n".join(out) + "\n" if out else ""
```

- [ ] **Step 4: Run the tests and see them pass**

Run: `uv run pytest tests/unit/test_chordpro.py -v`

Expected: 61 passed.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/chordpro.py tests/unit/test_chordpro.py
```

```bash
git commit -m "feat(chordpro): write the header, sections, comments and unknown directives"
```

- [ ] **Step 6: Write the failing tests for chords, annotations and lead-ins in lyric lines**

Append to the end of `tests/unit/test_chordpro.py`:

```python
class TestWriteLyricLines:
    """Tests for writing chords, annotations and lead-in chords inside lyric lines."""

    def test_chords_go_back_at_their_letters(self) -> None:
        """When a lyric line has chords, write should put each in brackets at its letter.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        line = Line(
            kind=LineKind.LYRIC,
            lyric="Lorem ipsum dolor sit amet",
            chords=(ChordMark(0, "G"), ChordMark(18, "G/B"), ChordMark(24, "C")),
        )

        # Act
        text = write(Song(body=(line,)))

        # Assert
        assert text == "[G]Lorem ipsum dolor [G/B]sit am[C]et\n"

    def test_annotation_and_lead_in(self) -> None:
        """When a line has a lead-in and an annotation, write should give both in brackets.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        line = Line(
            kind=LineKind.LYRIC,
            lyric="Lorem ipsum ",
            chords=(ChordMark(12, "} last time x3", annotation=True),),
            lead_in=ChordMark(0, "A7/C#"),
        )

        # Act
        text = write(Song(body=(line,)))

        # Assert
        assert text == "[A7/C#] Lorem ipsum [*} last time x3]\n"

    def test_marks_at_one_place_keep_their_order(self) -> None:
        """When two marks share an index, write should keep them in the order given.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        line = Line(
            kind=LineKind.LYRIC,
            lyric="Lorem",
            chords=(ChordMark(0, "C"), ChordMark(0, "cresc.", annotation=True)),
        )

        # Act
        text = write(Song(body=(line,)))

        # Assert
        assert text == "[C][*cresc.]Lorem\n"

    @pytest.mark.parametrize("index", [-1, 6])
    def test_chord_outside_the_lyric_is_an_error(self, index: int) -> None:
        """When a chord index is outside the lyric, write should raise an error.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        line = Line(kind=LineKind.LYRIC, lyric="Lorem", chords=(ChordMark(index, "G"),))

        # Act & Assert
        with pytest.raises(ChordProError, match="outside the lyric"):
            write(Song(body=(line,)))
```

- [ ] **Step 7: Run the tests and see them fail**

Run: `uv run pytest tests/unit/test_chordpro.py -v`

Expected: 5 failed, 61 passed. Each failing test shows the chords missing from the written line.

- [ ] **Step 8: Write chords, annotations and the lead-in**

In `src/songsheets/chordpro.py`, replace the `_lyric_text` stub function with:

```python
def _lyric_text(line: Line) -> str:
    """Return a lyric line as written: the lead-in chord, then the words with chords inside."""
    parts = [f"{_mark_text(line.lead_in)} "] if line.lead_in is not None else []
    position = 0
    for mark in sorted(line.chords, key=lambda found: found.index):
        if not 0 <= mark.index <= len(line.lyric):
            raise ChordProError(f"chord {mark.text!r} is outside the lyric {line.lyric!r}")
        parts.append(line.lyric[position : mark.index])
        parts.append(_mark_text(mark))
        position = mark.index
    parts.append(line.lyric[position:])
    return "".join(parts)
```

- [ ] **Step 9: Run the tests and see them pass**

Run: `uv run pytest tests/unit/test_chordpro.py -v`

Expected: 66 passed.

- [ ] **Step 10: Commit**

```bash
git add src/songsheets/chordpro.py tests/unit/test_chordpro.py
```

```bash
git commit -m "feat(chordpro): write chords, annotations and lead-in chords"
```

- [ ] **Step 11: Write the failing tests for `read_file`**

In `tests/unit/test_chordpro.py`, replace the module docstring and imports above `_cho` with:

```python
"""Unit tests for songsheets.chordpro (Lorem Ipsum examples only)."""

from pathlib import Path

import pytest

from songsheets.chordpro import (
    ChordMark,
    ChordProError,
    Extra,
    Line,
    LineKind,
    Section,
    SectionKind,
    Song,
    read,
    read_file,
    write,
)
```

Then append to the end of the file:

```python
class TestReadFile:
    """Tests for reading a source from a file."""

    def test_utf8_with_byte_order_mark_and_windows_line_endings(self, tmp_path: Path) -> None:
        """When a file has a byte order mark and CRLF endings, read_file should read it cleanly.

        Function under test: :func:`songsheets.chordpro.read_file`
        """
        # Arrange
        path = tmp_path / "Lorem.cho"
        path.write_bytes(
            b"\xef\xbb\xbf{title: Lorem}\r\n{start_of_verse: Verse 1}\r\n"
            b"[G]Lorem ipsum\r\n{end_of_verse}\r\n"
        )

        # Act
        song = read_file(path)

        # Assert
        assert song.title == "Lorem"
        section = song.body[0]
        assert isinstance(section, Section)
        assert section.lines[0].lyric == "Lorem ipsum"

    def test_non_ascii_text_is_read_as_utf8(self, tmp_path: Path) -> None:
        """When a file holds non-ASCII text, read_file should read it as UTF-8.

        Function under test: :func:`songsheets.chordpro.read_file`
        """
        # Arrange
        accented = chr(0xE9)
        path = tmp_path / "Lorem.cho"
        path.write_bytes(f"{{title: Lorem {accented}ipsum}}\n".encode())

        # Act
        song = read_file(path)

        # Assert
        assert song.title == f"Lorem {accented}ipsum"
```

- [ ] **Step 12: Run the tests and see them fail**

Run: `uv run pytest tests/unit/test_chordpro.py -v`

Expected: collection error, `ImportError: cannot import name 'read_file' from 'songsheets.chordpro'`.

- [ ] **Step 13: Write `read_file`**

In `src/songsheets/chordpro.py`, add `from pathlib import Path` to the imports so the block reads:

```python
import enum
import re
from dataclasses import dataclass
from pathlib import Path
```

Then append to the end of the file:

```python
def read_file(path: Path) -> Song:
    """Read a ChordPro file: UTF-8, with or without a byte order mark, any line endings."""
    return read(path.read_text(encoding="utf-8-sig"))
```

- [ ] **Step 14: Run the tests and see them pass**

Run: `uv run pytest tests/unit/test_chordpro.py -v`

Expected: 68 passed.

- [ ] **Step 15: Commit**

```bash
git add src/songsheets/chordpro.py tests/unit/test_chordpro.py
```

```bash
git commit -m "feat(chordpro): read a source file with read_file"
```

- [ ] **Step 16: Write the failing tests for the sample source file**

Append to the end of `tests/unit/test_chordpro.py`:

```python
_FIXTURE = Path(__file__).parent.parent / "fixtures" / "lorem_ipsum_sample.cho"


class TestSampleFile:
    """Tests for the Lorem Ipsum sample source in the fixtures folder."""

    def test_sample_file_reads_with_every_part(self) -> None:
        """When the sample source is read, read_file should give each part of the format.

        Function under test: :func:`songsheets.chordpro.read_file`
        """
        # Arrange & Act
        song = read_file(_FIXTURE)

        # Assert
        sections = [item for item in song.body if isinstance(item, Section)]
        verse = sections[0]
        assert (song.title, song.ccli, song.key, song.roadmap) == (
            "Lorem Ipsum Dolor Sit",
            "0000000",
            "G",
            "I-V1-C-V1-B-C",
        )
        assert song.extras == (Extra(text="{capo: 2}", position=0),)
        assert song.body[0] == Line(kind=LineKind.COMMENT, text="intro: [G] [C] [D] x2")
        assert [(s.kind, s.label, s.key) for s in sections] == [
            (SectionKind.VERSE, "Verse 1", None),
            (SectionKind.CHORUS, "Chorus", None),
            (SectionKind.BRIDGE, "Bridge", None),
            (SectionKind.CHORUS, "Chorus 2", "A"),
        ]
        assert verse.lines[0] == Line(kind=LineKind.COMMENT, text="lorem solum")
        assert len(verse.lines) == 9
        assert verse.lines[2].lead_in == ChordMark(0, "A7/C#")
        assert verse.lines[3].chords[-1] == ChordMark(33, "cresc.", annotation=True)
        assert sections[1].lines[1] == Line(kind=LineKind.CHORDS_ONLY, tokens=("A", "E", "|", "D"))

    def test_sample_file_is_what_write_produces(self) -> None:
        """When the sample source is read and written, write should give the file's text back.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        text = _FIXTURE.read_text(encoding="utf-8")

        # Act
        written = write(read_file(_FIXTURE))

        # Assert
        assert written == text
```

- [ ] **Step 17: Run the tests and see them fail**

Run: `uv run pytest tests/unit/test_chordpro.py -v`

Expected: 2 failed, 68 passed. Both fail with `FileNotFoundError` for `tests/fixtures/lorem_ipsum_sample.cho`.

- [ ] **Step 18: Create the sample source file**

Create `tests/fixtures/lorem_ipsum_sample.cho` with exactly this content (it must end with one newline and have no blank line at the end). It is also the text `write` produces for the song it holds, which the second test checks.

```text
{title: Lorem Ipsum Dolor Sit}
{composer: Consectetur Adipiscing, Tempor Incididunt}
{copyright: 0000 Lorem Ipsum Publishing}
{meta: ccli 0000000}
{key: G}
{tempo: 60}
{time: 4/4}
{x_roadmap: I-V1-C-V1-B-C}
{capo: 2}

{comment_italic: intro: [G] [C] [D] x2}

{start_of_verse: Verse 1}
{comment_italic: lorem solum}
[G]Lorem ipsum dolor [G/B]sit am[C]et
[A7/C#] Consectetur adipiscing [D]elit
[C]Sed do [D]eiusmod tempor [G]incididunt [*cresc.]
Ut labore et dolore magna aliqua
[Em]Ut enim ad [C]minim veniam
[G]Quis nostrud exercitation [D]ullamco
[C]Laboris nisi ut [D]aliquip ex [G]ea commodo
[C]Duis aute irure [D]dolor in [G]reprehenderit [*} last time x3]
{end_of_verse}

{start_of_chorus}
[C]Dolor [D]sit amet [Em]lorem
[A] [E] | [D]
{end_of_chorus}

{start_of_bridge}
[Am]Excepteur sint [F]occaecat
{end_of_bridge}

{key: A}
{start_of_chorus: Chorus 2}
[D]Dolor [E]sit amet [F#m]lorem
{end_of_chorus}
```

- [ ] **Step 19: Run the tests and see them pass**

Run: `uv run pytest tests/unit/test_chordpro.py -v`

Expected: 70 passed.

- [ ] **Step 20: Commit**

```bash
git add tests/fixtures/lorem_ipsum_sample.cho tests/unit/test_chordpro.py
```

```bash
git commit -m "test(chordpro): read and write back a Lorem Ipsum sample source"
```

- [ ] **Step 21: Write the round-trip tests and the property test**

These tests check behavior built in the steps above, so they pass as soon as they run. Step 23 shows they can fail.

In `tests/unit/test_chordpro.py`, replace the module docstring and imports above `_cho` with:

```python
"""Unit tests for songsheets.chordpro (Lorem Ipsum examples only)."""

from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from songsheets.chordpro import (
    ChordMark,
    ChordProError,
    Extra,
    Line,
    LineKind,
    Section,
    SectionKind,
    Song,
    read,
    read_file,
    write,
)
```

Then append to the end of the file:

```python
def _titled(*lines: str) -> str:
    """Join lines into a source with a title, a blank line, and then the given body lines."""
    return _cho("{title: Lorem}", "", *lines)


_ROWS = {
    "title": _cho("{title: Lorem Ipsum Dolor Sit}"),
    "authors": _cho("{composer: Consectetur Adipiscing, Tempor Incididunt}"),
    "ccli and copyright": _cho("{copyright: 0000 Lorem Ipsum Publishing}", "{meta: ccli 0000000}"),
    "road map": _cho("{x_roadmap: I-V1-C-V1-C}"),
    "tempo and time": _cho("{tempo: 60}", "{time: 4/4}"),
    "capo kept": _cho("{capo: 2}"),
    "unknown directives": _cho("{album: Lorem}", "{x_other: 1}"),
    "arrangement": _cho("{x_arrangement: blues}"),
    "bare chorus": _titled("{start_of_chorus}", "[C]Dolor [D]sit", "{end_of_chorus}"),
    "labeled chorus": _titled("{start_of_chorus: Chorus 2}", "Dolor sit", "{end_of_chorus}"),
    "refrain": _titled("{start_of_chorus: Refrain}", "Dolor sit", "{end_of_chorus}"),
    "bridge": _titled("{start_of_bridge}", "[Am]Dolor sit", "{end_of_bridge}"),
    "reading": _titled("{start_of_verse: Reading}", "Lorem ipsum dolor", "{end_of_verse}"),
    "verse and intro": _titled(
        "{start_of_verse: Verse 1}",
        "[G]Lorem",
        "{end_of_verse}",
        "",
        "{start_of_verse: Intro}",
        "[G] [C] | [D]",
        "{end_of_verse}",
    ),
    "cue after a label": _titled(
        "{start_of_verse: Verse 2}", "{comment_italic: piano only}", "{end_of_verse}"
    ),
    "cue in a chord line": _titled(
        "{start_of_verse: Verse 1}", "[G]Lorem [*one beat]ipsum", "{end_of_verse}"
    ),
    "cue at the end of a line": _titled(
        "{start_of_verse: Verse 1}", "[G]Lorem ipsum [*cresc.]", "{end_of_verse}"
    ),
    "note with chords": _titled("{comment_italic: intro: [G] [C] [D] x2}"),
    "unknown directive in a verse": _titled(
        "{start_of_verse: Verse 1}", "[G]Lorem", "{new_page}", "{textfont: Arial}", "{end_of_verse}"
    ),
    "chord-only line": _titled("{start_of_verse: Verse 1}", "[A] [E] | [D]", "{end_of_verse}"),
    "lead-in chord": _titled(
        "{start_of_verse: Verse 1}", "[A7/C#] Lorem [D]ipsum", "{end_of_verse}"
    ),
    "repeat brace": _titled(
        "{start_of_verse: Verse 1}", "[G]Lorem ipsum [*} last time x3]", "{end_of_verse}"
    ),
    "key change": _cho(
        "{key: G}",
        "",
        "{start_of_chorus}",
        "[C]Dolor",
        "{end_of_chorus}",
        "",
        "{key: A}",
        "{start_of_chorus}",
        "[D]Dolor",
        "{end_of_chorus}",
    ),
}


class TestRoundTrip:
    """Tests that read and write give each other's results back."""

    @pytest.mark.parametrize("text", _ROWS.values(), ids=_ROWS.keys())
    def test_every_row_of_the_format_table(self, text: str) -> None:
        """When a source has a row of the format table, read then write should give it back.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange & Act
        song = read(text)

        # Assert
        assert write(song) == text
        assert read(write(song)) == song

    def test_program_rewritten_form_reads_as_the_original(self) -> None:
        """When the ChordPro program's write-back is read, read should give the original song.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        original = _cho(
            "{title: Lorem}",
            "{meta: ccli 0000000}",
            "{key: G}",
            "{tempo: 60}",
            "",
            "{start_of_verse: Verse 1}",
            "[G]Lorem ipsum [*cresc.]",
            "{end_of_verse}",
        )
        rewritten = _cho(
            "{title: Lorem}",
            "{tempo: 60}",
            "{meta: ccli 0000000}",
            "{key: G}",
            "",
            '{start_of_verse label="Verse 1"}',
            "[G]Lorem ipsum [*cresc.]",
            "{end_of_verse}",
            "",
            "#{chord: G}",
            "#{chord: G}",
        )

        # Act
        song = read(rewritten)

        # Assert
        assert song == read(original)


_WORDS = ("Lorem", "ipsum", "dolor", "sit", "amet", "consectetur", "adipiscing", "elit")
_CHORDS = ("G", "C", "D", "Em", "A7/C#", "Dsus4", "F#m7", "Bbmaj7", "N.C.")
_NOTES = ("cresc.", "} last time x3", "one beat")
_KEYS = ("G", "A", "Bb")
_EXTRAS = ("{capo: 2}", "{album: Lorem}", "{x_other: 1}")
_INSIDE = ("{new_page}", "{column_break}", "{textfont: Arial}", "{ x_other : 1 }")
_SECTIONS = (
    (SectionKind.VERSE, "Verse 1"),
    (SectionKind.VERSE, "Intro"),
    (SectionKind.CHORUS, "Chorus"),
    (SectionKind.CHORUS, "Chorus 2"),
    (SectionKind.CHORUS, "Refrain"),
    (SectionKind.BRIDGE, "Bridge"),
    (SectionKind.READING, "Reading"),
)
_PHRASES = st.lists(st.sampled_from(_WORDS), min_size=1, max_size=6).map(" ".join)


@st.composite
def _lyric_lines(draw: st.DrawFn, *, chorded: bool) -> Line:
    """Draw a lyric line, with chords, annotations and maybe a lead-in when ``chorded``."""
    lyric = draw(_PHRASES)
    if not chorded:
        return Line(kind=LineKind.LYRIC, lyric=lyric)
    marks = draw(
        st.lists(
            st.one_of(
                st.builds(ChordMark, st.integers(0, len(lyric)), st.sampled_from(_CHORDS)),
                st.builds(
                    ChordMark, st.integers(0, len(lyric)), st.sampled_from(_NOTES), st.just(True)
                ),
            ),
            max_size=4,
        )
    )
    lead_in = draw(st.none() | st.builds(ChordMark, st.just(0), st.sampled_from(_CHORDS)))
    marks.sort(key=lambda mark: mark.index)
    return Line(kind=LineKind.LYRIC, lyric=lyric, chords=tuple(marks), lead_in=lead_in)


_CHORD_ONLY_LINES = st.builds(
    Line,
    st.just(LineKind.CHORDS_ONLY),
    tokens=st.lists(st.sampled_from([*_CHORDS, "|", "*cresc."]), min_size=1, max_size=6).map(tuple),
)
_DIRECTIVES = st.builds(Line, st.just(LineKind.DIRECTIVE), text=st.sampled_from(_INSIDE))
_COMMENTS = st.builds(
    Line,
    st.just(LineKind.COMMENT),
    text=_PHRASES,
    style=st.sampled_from(["comment", "comment_italic"]),
)


@st.composite
def _sections(draw: st.DrawFn) -> Section:
    """Draw a section; a reading carries no chords."""
    kind, label = draw(st.sampled_from(_SECTIONS))
    if kind is SectionKind.READING:
        lines = draw(
            st.lists(st.one_of(_lyric_lines(chorded=False), _COMMENTS, _DIRECTIVES), max_size=3)
        )
    else:
        lines = draw(
            st.lists(
                st.one_of(_lyric_lines(chorded=True), _CHORD_ONLY_LINES, _COMMENTS, _DIRECTIVES),
                max_size=4,
            )
        )
    key = draw(st.none() | st.sampled_from(_KEYS))
    return Section(kind=kind, label=label, lines=tuple(lines), key=key)


@st.composite
def _songs(draw: st.DrawFn) -> Song:
    """Draw a whole song: optional header fields, a body, and unknown directives."""
    body = tuple(draw(st.lists(st.one_of(_sections(), _COMMENTS), max_size=5)))
    placed = draw(
        st.lists(st.tuples(st.sampled_from(_EXTRAS), st.integers(0, len(body))), max_size=3)
    )
    extras = tuple(Extra(text, position) for text, position in sorted(placed, key=lambda e: e[1]))
    optional = st.none() | _PHRASES
    return Song(
        title=draw(optional),
        composer=draw(optional),
        copyright=draw(optional),
        ccli=draw(st.none() | st.sampled_from(["0000000", "1234567"])),
        key=draw(st.sampled_from(_KEYS)),
        tempo=draw(st.none() | st.sampled_from(["60", "72"])),
        time=draw(st.none() | st.sampled_from(["4/4", "3/4"])),
        roadmap=draw(st.none() | st.just("I-V1-C-V1-C")),
        arrangement=draw(st.none() | st.just("blues")),
        body=body,
        extras=extras,
    )


class TestRoundTripProperty:
    """Property tests for the round trip."""

    @settings(max_examples=200)
    @given(song=_songs())
    def test_any_song_survives_write_then_read(self, song: Song) -> None:
        """When any song is written and read, read should give back the same song.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange & Act
        text = write(song)

        # Assert
        assert read(text) == song
        assert write(read(text)) == text
```

- [ ] **Step 22: Run the tests and see them pass**

Run: `uv run pytest tests/unit/test_chordpro.py -v`

Expected: 95 passed.

- [ ] **Step 23: Check that the round-trip tests can fail**

In `src/songsheets/chordpro.py`, in `_content_line`, change `ChordMark(mark.index - 1, mark.text, mark.annotation)` to `ChordMark(mark.index, mark.text, mark.annotation)`.

Run: `uv run pytest tests/unit/test_chordpro.py -q`

Expected: 4 failed, 91 passed (the lead-in tests among them, and the property test). Then undo the change and run the same command again: 95 passed.

- [ ] **Step 24: Run the type check and the linter**

Run: `uv run mypy`

Expected: `Success: no issues found`.

Run: `uv run ruff check src tests`

Expected: `All checks passed!`

Run: `uv run ruff format --check src tests`

Expected: all files already formatted.

- [ ] **Step 25: Commit**

```bash
git add tests/unit/test_chordpro.py
```

```bash
git commit -m "test(chordpro): round trip every row of the format table and any generated song"
```

---

### Task 9: Gap filling: `Widths`, `Gap` and `fill_gap`

Spec section 5 rule 2. Every width is an `int` in millipoints (thousandths of a point), so "more
than 0.8 pt off" is the exact integer test `abs(miss) > ALLOWANCE` and a miss of exactly 800 gets
no fine space. Placement never calls `metrics`: callers hand it widths. The 12 pt numbers used in
the tests: a space is 3336; a bold fine space at s pt is 278 x s (2 pt 556, 4 pt 1112, 6 pt 1668,
8 pt 2224, 10 pt 2780); a spaced hyphen ` - ` is 10668. At 14 pt a space is 3892 and the spaced
hyphen 12446; fine spaces keep their own sizes.

**Files:**
- Create: `src/songsheets/placement.py`
- Test: `tests/unit/test_placement.py` (create)

**Interfaces:**
- Consumes: `songsheets.profile.ALLOWANCE: int` (800).
- Produces:
  - `@dataclass(frozen=True) class Widths: space: int; fine: tuple[tuple[float, int], ...]; hyphen: int`
  - `@dataclass(frozen=True) class Gap: spaces: int; fine_pt: float | None` with
    `def width(self, widths: Widths) -> int`
  - `def fill_gap(wanted: int, widths: Widths, *, min_spaces: int = 0) -> Gap`

How `fill_gap` decides (the arithmetic behind each test row, at 12 pt):

| Wanted | Closest whole count | Result |
|---|---|---|
| 0 | 0, exact | `Gap(0, None)` |
| 10000 | 3 = 10008, 8 off | `Gap(3, None)` |
| 5000 | 1 = 3336, 1664 off | 1 + 6 pt = 5004 (4 off): `Gap(1, 6)` |
| 4000 | 1 = 3336, 664 off | `Gap(1, None)` |
| 5500 | 2 = 6672, 1172 past | 1 + 8 pt = 5560 (60 off): `Gap(1, 8)`, one whole space fewer |
| 4136 | 1 = 3336, exactly 800 off | `Gap(1, None)`: 800 is not more than 800 |
| 4140 | 1 = 3336, 804 off | 1 + 2 pt = 3892 (248 off): `Gap(1, 2)` |
| 5004 | 1 and 2 both 1668 off | 1 + 6 pt = 5004 (exact): `Gap(1, 6)` |
| 8000, at least 2 | 2 = 6672, 1328 off | 2 + 4 pt = 7784 (216 off): `Gap(2, 4)` |
| 6417 at 14 pt | 2 = 7784, 1367 off | 1 + 10 pt = 6672 (255 off) beats 1 + 8 pt = 6116 (301 off): `Gap(1, 10)` |

Where the minimum already overshoots (for example 1000 wanted with at least two spaces), adding
a fine space only overshoots more, so the minimum alone is returned.

- [ ] **Step 1: Write the failing tests**

Create `tests/unit/test_placement.py`:

```python
"""Unit tests for :mod:`songsheets.placement` (spec section 5, test table 12.2).

All widths are in millipoints. The 12 pt widths are Arial's: a space is 3336, a bold fine space
at s pt is 278 x s, and a spaced hyphen ` - ` is 10668. The lines are Lorem Ipsum.
"""

import pytest

from songsheets.placement import Gap, Widths, fill_gap

_FINE = ((2, 556), (4, 1112), (6, 1668), (8, 2224), (10, 2780))
"""Bold fine spaces at 2 to 10 pt, the same at every body size."""


def widths_at_12pt() -> Widths:
    """Return the spacing widths of a 12 pt sheet."""
    return Widths(space=3336, fine=_FINE, hyphen=10668)


def widths_at_14pt() -> Widths:
    """Return the spacing widths of a 14 pt large print sheet."""
    return Widths(space=3892, fine=_FINE, hyphen=12446)


class TestGapWidth:
    """Tests of :meth:`songsheets.placement.Gap.width`."""

    @pytest.mark.parametrize(
        ("gap", "expected"),
        [
            (Gap(0, None), 0),
            (Gap(3, None), 10008),
            (Gap(1, 6), 5004),
            (Gap(2, 4), 7784),
        ],
    )
    def test_width(self, gap: Gap, expected: int) -> None:
        """When a gap is measured at 12 pt, width should add its spaces and its fine space.

        Function under test: :meth:`songsheets.placement.Gap.width`
        """
        assert gap.width(widths_at_12pt()) == expected


class TestFillGap:
    """Tests of :func:`songsheets.placement.fill_gap`."""

    @pytest.mark.parametrize(
        ("wanted", "expected"),
        [
            pytest.param(0, Gap(0, None), id="position 0: no spaces"),
            pytest.param(10000, Gap(3, None), id="10.0 pt: 3 spaces, 10.01 pt"),
            pytest.param(5000, Gap(1, 6), id="5.0 pt: 1 space + 6 pt, 5.00 pt"),
            pytest.param(4000, Gap(1, None), id="4.0 pt: 1 space, 0.66 pt off"),
            pytest.param(5500, Gap(1, 8), id="5.5 pt: 1 space + 8 pt, not 2 spaces"),
            pytest.param(4136, Gap(1, None), id="4.136 pt: exactly 0.8 pt off, no fine"),
            pytest.param(4140, Gap(1, 2), id="4.14 pt: 0.804 pt off, 1 space + 2 pt"),
            pytest.param(5004, Gap(1, 6), id="5.004 pt: midway, the fine step decides"),
        ],
    )
    def test_first_chord(self, wanted: int, expected: Gap) -> None:
        """When a first chord's gap is filled at 12 pt, fill_gap should land closest.

        Function under test: :func:`songsheets.placement.fill_gap`
        """
        assert fill_gap(wanted, widths_at_12pt()) == expected

    def test_midway_twice(self) -> None:
        """When the midway gap is filled twice, fill_gap should give the same gap both times.

        Function under test: :func:`songsheets.placement.fill_gap`
        """
        # Arrange
        widths = widths_at_12pt()

        # Act
        first = fill_gap(5004, widths)
        second = fill_gap(5004, widths)

        # Assert
        assert first == second == Gap(1, 6)

    @pytest.mark.parametrize(
        ("wanted", "min_spaces", "expected"),
        [
            pytest.param(-5000, 1, Gap(1, None), id="past the syllable: the minimum"),
            pytest.param(1000, 2, Gap(2, None), id="short gap: the minimum, no fine space"),
            pytest.param(5000, 2, Gap(2, None), id="5.0 pt with two: the minimum"),
            pytest.param(5000, 1, Gap(1, 6), id="5.0 pt with one: 1 space + 6 pt"),
            pytest.param(8000, 2, Gap(2, 4), id="8.0 pt with two: 2 spaces + 4 pt"),
        ],
    )
    def test_min_spaces(self, wanted: int, min_spaces: int, expected: Gap) -> None:
        """When a minimum is given, fill_gap should never use fewer whole spaces.

        Function under test: :func:`songsheets.placement.fill_gap`
        """
        assert fill_gap(wanted, widths_at_12pt(), min_spaces=min_spaces) == expected

    @pytest.mark.parametrize(
        ("widths", "wanted", "expected"),
        [
            pytest.param(widths_at_12pt(), 5500, Gap(1, 8), id="12 pt: 1 space + 8 pt"),
            pytest.param(widths_at_14pt(), 6417, Gap(1, 10), id="14 pt: 1 space + 10 pt"),
        ],
    )
    def test_large_print(self, widths: Widths, wanted: int, expected: Gap) -> None:
        """When the same gap is filled at 12 and 14 pt, fill_gap may pick another fine space.

        Function under test: :func:`songsheets.placement.fill_gap`
        """
        assert fill_gap(wanted, widths) == expected
```

- [ ] **Step 2: Run the tests and see them fail**

```bash
uv run pytest tests/unit/test_placement.py -v
```

Expected: a collection error, `ModuleNotFoundError: No module named 'songsheets.placement'`.

- [ ] **Step 3: Write the implementation**

Create `src/songsheets/placement.py`:

```python
"""Chord placement: turn "this chord sits over this syllable" into counts of spaces.

Section 5 of the design spec, rules 1, 2, 3, 9, 10 and 11. Every width is a whole number of
millipoints (thousandths of a point), so every comparison is exact. This module never measures
text: the caller hands it widths, which keeps it testable with exact numbers.
"""

from dataclasses import dataclass

from songsheets.profile import ALLOWANCE


@dataclass(frozen=True)
class Widths:
    """Widths of the spacing pieces at one sheet's type size, in millipoints.

    ``space`` is a body-size space on the chord line; ``fine`` holds each fine space as
    (size in pt, width), smallest first; ``hyphen`` is the spaced hyphen ` - ` on the lyric line.
    """

    space: int
    fine: tuple[tuple[float, int], ...]
    hyphen: int


@dataclass(frozen=True)
class Gap:
    """The spaces typed before a chord: whole body spaces, then at most one fine space."""

    spaces: int
    fine_pt: float | None

    def width(self, widths: Widths) -> int:
        """Return how far this gap advances, in millipoints."""
        fine = 0 if self.fine_pt is None else dict(widths.fine)[self.fine_pt]
        return self.spaces * widths.space + fine


def fill_gap(wanted: int, widths: Widths, *, min_spaces: int = 0) -> Gap:
    """Return the gap that lands closest to ``wanted`` millipoints (rule 2).

    The whole number of spaces that lands closest is used when it is no more than
    ``ALLOWANCE`` off. Otherwise the closest of some whole spaces plus one fine space is used,
    which can mean one whole space fewer. Never fewer than ``min_spaces`` whole spaces: where
    that minimum already overshoots, the minimum alone is the closest.
    """
    space = widths.space
    nearest = Gap(max(min_spaces, (2 * wanted + space) // (2 * space)), None)
    if abs(nearest.width(widths) - wanted) <= ALLOWANCE:
        return nearest
    candidates = [nearest]
    for size, fine in widths.fine:
        below = max(min_spaces, (wanted - fine) // space)
        candidates.extend([Gap(below, size), Gap(below + 1, size)])
    return min(candidates, key=lambda gap: (abs(gap.width(widths) - wanted), gap.width(widths)))
```

- [ ] **Step 4: Run the tests and checks and see them pass**

```bash
uv run pytest tests/unit/test_placement.py -v
uv run ruff check src/songsheets/placement.py tests/unit/test_placement.py
uv run ruff format --check src/songsheets/placement.py tests/unit/test_placement.py
uv run mypy src/songsheets/placement.py tests/unit/test_placement.py
```

Expected: `20 passed`; ruff `All checks passed!` and `2 files already formatted`; mypy
`Success: no issues found in 2 source files`.

- [ ] **Before this commit: take `placement` off `NOT_YET_WRITTEN`**

`src/songsheets/placement.py` now exists, so the fitness test of Task 1 fails until its name is
removed from the set of modules not yet written. In `tests/fitness/import_rules.py`, change
the `NOT_YET_WRITTEN` assignment so it reads:

```python
NOT_YET_WRITTEN: frozenset[str] = frozenset({"docx_io"})
```

Run: `uv run ruff format tests/fitness/import_rules.py` and then
`uv run pytest tests/fitness -q --no-testmon`
Expected: PASS, with `placement`'s imports now checked. Stage it with this task's
other files before committing: `git add tests/fitness/import_rules.py`.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/placement.py tests/unit/test_placement.py
```

```bash
git commit -m "feat(placement): fill chord gaps with whole and fine spaces"
```

Then check it landed: `git log --oneline -1` shows the message above.

### Task 10: Laying out a lyric line: spreads, tightening, spaced hyphens and room

Spec section 5 rules 1, 2, 3, 9 and 10, and the "Room" paragraph. For each chord in line order,
the gap is first filled by rule 2 with a minimum of two whole spaces (none for the first chord).
A chord that would then sit more than 800 past its syllable is crowded, and is fixed in this
order:

1. Chords over different words, with room: add the fewest regular spaces before the crowded
   chord's word for which the chord, one whole space after the chord before it, is no more than
   800 past its syllable; then fill the gap by rule 2 with a minimum of one whole space.
2. Otherwise tighten: rule 2 with a minimum of one whole space.
3. Both chords over one word, tightening not enough, with room: one spaced hyphen at the
   syllable break, padded with the fewest regular spaces, alternately after and before
   (`lo -  rem`, then `lo  -  rem`); then rule 2 with a minimum of one whole space.

Room is all or nothing: the line is laid out with every spread and hyphen it needs, and if the
wider of its chord line and lyric line is wider than the column, it is laid out again with none
(only tightening), and every chord still more than 800 off is reported. `has_room=True` keeps
the spreads whatever the column (the caller is going to cut the line, rule 6 step 1);
`has_room=False` never uses them. Reports quote at most the first two words of the line.

The arithmetic behind the rows (12 pt; "x" is where the first chord ends):

| Row | Working | Result |
|---|---|---|
| Next word, 5.0 pt | two spaces 1672 past: crowded; one space is 1664 short, so no space added; rule 2 (min 1) on 5000 | `Gap(1, 6)`, 4 past; same with no room |
| Next word, 0.5 pt | one space 2836 past; one added space puts it 500 short | lyric `lorem  ipsum`, `Gap(1, None)`, miss -500 |
| Next word, 1.0 pt | one added space: 4336 wanted, one space 1000 short | `Gap(1, 4)` = 4448, 112 past |
| Next word, -5.0 pt | two added spaces leave one space 1664 past; three leave it 1672 short | lyric `lorem    ipsum`, 5008 wanted, `Gap(1, 6)` = 5004, 4 short |
| Next word, 0.5 pt, no room | one space | `Gap(1, None)`, reported 2836 past ("2.84 pt") |
| Next word, 8.0 pt | not crowded | `Gap(2, 4)` = 7784, 216 short |
| Same word, 5.0 / 3.5 / 4.0 pt | tightening is enough | `Gap(1, 6)` 4 past / `Gap(1, None)` 164 short / `Gap(1, None)` 664 short |
| Same word, 2.0 pt | one space 1336 past; hyphen: 12668 wanted | `lo - rem`, `Gap(4, None)` = 13344, 676 past |
| Same word, -9.0 pt | hyphen alone leaves one space 1668 past; one space after it | `lo -  rem`, 5004 wanted, `Gap(1, 6)`, exact |
| Same word, no room | one space | reported 1336 ("1.34 pt") and 12336 ("12.34 pt") past |
| `Fmaj7` (32345 wide) on `rem` of `lorem,`, `G7` on `ipsum` (36672) | `Fmaj7` at 3 spaces (10008), ends 42353; one space 9017 past; three added spaces | `lorem,    ipsum`, 4327 wanted, `Gap(1, 4)`, 121 past |

The "after any spread" property test runs gaps wanted from -20 pt to 2.5 pt: every one ends one
space apart (never two), within 800, with the fewest spaces added. The "any uncrowded layout"
property test builds lines whose chords all have room for two spaces and checks every chord is
within 800, positions strictly increase, every gap is two spaces or more, and the lyric is
unchanged.

**Files:**
- Modify: `src/songsheets/placement.py` (replace the whole file)
- Test: `tests/unit/test_placement.py` (modify)

**Interfaces:**
- Consumes: Task 9's `Widths`, `Gap`, `fill_gap`; `songsheets.profile.ALLOWANCE: int`,
  `MIN_CHORD_GAP_SPACES: int` (2), `TIGHT_CHORD_GAP_SPACES: int` (1), `SPACED_HYPHEN: str`
  (`" - "`).
- Produces:
  - `@dataclass(frozen=True) class ChordSpot: width: int; offset: int; word: int | None; break_at: int | None = None`
  - `@dataclass(frozen=True) class LineSpec: lyric: str; chords: tuple[ChordSpot, ...]; word_starts: tuple[int, ...]; lyric_width: int; space_lyric: int; column: int`
    (Task 11 adds `lead_in` and `trailing_run`)
  - `@dataclass(frozen=True) class Placed: gap: Gap; position: int; miss: int`
  - `@dataclass(frozen=True) class LineLayout: lyric: str; chords: tuple[Placed, ...]; reports: tuple[str, ...]; width: int`
    (Task 11 adds `indent` and `run_gaps`)
  - `def layout_line(spec: LineSpec, widths: Widths, *, has_room: bool | None = None) -> LineLayout`

- [ ] **Step 1: Write the failing tests**

In `tests/unit/test_placement.py`, replace the import block

```python
import pytest

from songsheets.placement import Gap, Widths, fill_gap
```

with

```python
import pytest
from hypothesis import given
from hypothesis import strategies as st

from songsheets.placement import ChordSpot, Gap, LineSpec, Widths, fill_gap, layout_line
from songsheets.profile import ALLOWANCE
```

and append to the end of the file:

```python
ROOMY = 1_000_000
"""A column wide enough for any test line."""

FULL = 65_340
"""A column exactly as wide as `lorem ipsum` at 12 pt."""


def _at(size_pt: int, at_12pt: int) -> int:
    """Return a 12 pt width scaled to ``size_pt``, in whole millipoints."""
    return at_12pt * size_pt // 12


def _next_word(gap_wanted: int, *, column: int = ROOMY, size_pt: int = 12) -> LineSpec:
    """Return `lorem ipsum`, its second chord wanted ``gap_wanted`` after the first ends.

    At 12 pt `lorem` is 30000 wide, a space 3336 and `ipsum` 32004; `ipsum` starts at 33336.
    The first chord is on `lorem`, the second (9336 wide) on `ipsum`.
    """
    return LineSpec(
        lyric="lorem ipsum",
        chords=(
            ChordSpot(width=_at(size_pt, 33336 - gap_wanted), offset=0, word=0),
            ChordSpot(width=_at(size_pt, 9336), offset=_at(size_pt, 33336), word=1),
        ),
        word_starts=(0, 6),
        lyric_width=_at(size_pt, 65340),
        space_lyric=_at(size_pt, 3336),
        column=column,
    )


def _same_word(gap_wanted: int, *, column: int = ROOMY, size_pt: int = 12) -> LineSpec:
    """Return `lo[..]rem ipsum`, its second chord wanted ``gap_wanted`` after the first ends.

    Both chords are over `lorem`: the first on `lo`, the second (9336 wide) on `rem`, which
    starts at character 2 and, at 12 pt, 9336 from the line start.
    """
    return LineSpec(
        lyric="lorem ipsum",
        chords=(
            ChordSpot(width=_at(size_pt, 9336 - gap_wanted), offset=0, word=0),
            ChordSpot(width=_at(size_pt, 9336), offset=_at(size_pt, 9336), word=0, break_at=2),
        ),
        word_starts=(0, 6),
        lyric_width=_at(size_pt, 65340),
        space_lyric=_at(size_pt, 3336),
        column=column,
    )


class TestLayoutLine:
    """Tests of :func:`songsheets.placement.layout_line`."""

    def test_first_chord_at_start(self) -> None:
        """When the only chord is on the first letter, layout_line should put no space before it.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = LineSpec(
            lyric="lorem ipsum",
            chords=(ChordSpot(width=9336, offset=0, word=0),),
            word_starts=(0, 6),
            lyric_width=65340,
            space_lyric=3336,
            column=ROOMY,
        )

        # Act
        layout = layout_line(spec, widths_at_12pt())

        # Assert
        assert layout.chords[0].gap == Gap(0, None)
        assert layout.chords[0].position == 0

    @pytest.mark.parametrize(
        ("gap_wanted", "column", "lyric", "gap", "miss"),
        [
            pytest.param(5000, ROOMY, "lorem ipsum", Gap(1, 6), 4, id="5.0 pt, room"),
            pytest.param(5000, FULL, "lorem ipsum", Gap(1, 6), 4, id="5.0 pt, full line"),
            pytest.param(500, ROOMY, "lorem  ipsum", Gap(1, None), -500, id="0.5 pt: spread 1"),
            pytest.param(1000, ROOMY, "lorem  ipsum", Gap(1, 4), 112, id="1.0 pt: spread + 4 pt"),
            pytest.param(-5000, ROOMY, "lorem    ipsum", Gap(1, 6), -4, id="-5.0 pt: spread 3"),
            pytest.param(8000, ROOMY, "lorem ipsum", Gap(2, 4), -216, id="8.0 pt: uncrowded"),
        ],
    )
    def test_next_word(self, gap_wanted: int, column: int, lyric: str, gap: Gap, miss: int) -> None:
        """When the second chord is on the next word, layout_line should spread only if needed.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _next_word(gap_wanted, column=column)

        # Act
        layout = layout_line(spec, widths_at_12pt())

        # Assert
        assert layout.lyric == lyric
        assert layout.chords[1].gap == gap
        assert layout.chords[1].miss == miss
        assert layout.reports == ()

    def test_next_word_full_line(self) -> None:
        """When a spread would not fit the column, layout_line should tighten and report.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _next_word(500, column=FULL)

        # Act
        layout = layout_line(spec, widths_at_12pt())

        # Assert
        assert layout.lyric == "lorem ipsum"
        assert layout.chords[1].gap == Gap(1, None)
        assert layout.chords[1].miss == 2836
        assert layout.reports == ('Chord 2 on "lorem ipsum" sits 2.84 pt past its syllable',)

    @given(gap_wanted=st.integers(min_value=-20_000, max_value=2_500))
    def test_after_any_spread(self, gap_wanted: int) -> None:
        """When a gap from -20 to 2.5 pt is spread, layout_line should add the fewest spaces.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _next_word(gap_wanted)
        first_end = 33336 - gap_wanted

        # Act
        layout = layout_line(spec, widths_at_12pt())

        # Assert
        added = layout.lyric.count(" ") - 1
        second = layout.chords[1]
        assert second.gap.spaces == 1
        assert abs(second.miss) <= ALLOWANCE
        assert first_end + 3336 - (33336 + added * 3336) <= ALLOWANCE
        assert added == 0 or first_end + 3336 - (33336 + (added - 1) * 3336) > ALLOWANCE

    @pytest.mark.parametrize(
        ("gap_wanted", "lyric", "gap", "miss"),
        [
            pytest.param(5000, "lorem ipsum", Gap(1, 6), 4, id="5.0 pt: tighten, 5.00 pt"),
            pytest.param(3500, "lorem ipsum", Gap(1, None), -164, id="3.5 pt: 1 space"),
            pytest.param(4000, "lorem ipsum", Gap(1, None), -664, id="4.0 pt: 1 space"),
            pytest.param(2000, "lo - rem ipsum", Gap(4, None), 676, id="2.0 pt: hyphen"),
            pytest.param(-9000, "lo -  rem ipsum", Gap(1, 6), 0, id="-9.0 pt: padded hyphen"),
        ],
    )
    def test_same_word(self, gap_wanted: int, lyric: str, gap: Gap, miss: int) -> None:
        """When both chords are inside one word, layout_line should hyphenate only as last resort.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _same_word(gap_wanted)

        # Act
        layout = layout_line(spec, widths_at_12pt())

        # Assert
        assert layout.lyric == lyric
        assert layout.chords[0].miss == 0
        assert layout.chords[1].gap == gap
        assert layout.chords[1].miss == miss
        assert layout.reports == ()

    @pytest.mark.parametrize(
        ("gap_wanted", "past"),
        [
            pytest.param(2000, "1.34", id="2.0 pt"),
            pytest.param(-9000, "12.34", id="-9.0 pt"),
        ],
    )
    def test_same_word_full_line(self, gap_wanted: int, past: str) -> None:
        """When a hyphen would not fit the column, layout_line should use one space and report.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _same_word(gap_wanted, column=FULL)

        # Act
        layout = layout_line(spec, widths_at_12pt())

        # Assert
        assert layout.lyric == "lorem ipsum"
        assert layout.chords[1].gap == Gap(1, None)
        assert layout.reports == (f'Chord 2 on "lorem ipsum" sits {past} pt past its syllable',)

    def test_letter_and_number_chords(self) -> None:
        """When the same word has wide or narrow chords, layout_line should decide hyphens apart.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        letter_chart = _same_word(2000)
        numbers_chart = _same_word(4000)

        # Act
        letters = layout_line(letter_chart, widths_at_12pt())
        numbers = layout_line(numbers_chart, widths_at_12pt())

        # Assert
        assert letters.lyric == "lo - rem ipsum"
        assert numbers.lyric == "lorem ipsum"

    def test_packed_chart_line(self) -> None:
        """When `Fmaj7` is too wide to end before the next word, layout_line should spread.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = LineSpec(
            lyric="lorem, ipsum",
            chords=(
                ChordSpot(width=32345, offset=9336, word=0, break_at=2),
                ChordSpot(width=13673, offset=36672, word=1),
            ),
            word_starts=(0, 7),
            lyric_width=68676,
            space_lyric=3336,
            column=ROOMY,
        )

        # Act
        layout = layout_line(spec, widths_at_12pt())

        # Assert
        assert layout.lyric == "lorem,    ipsum"
        assert layout.chords[1].gap == Gap(1, 4)
        assert abs(layout.chords[1].miss) <= ALLOWANCE
        assert layout.reports == ()
        assert layout.width == 78684

    def test_room_with_every_spread(self) -> None:
        """When each spread fits alone but not both, layout_line should use neither.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = LineSpec(
            lyric="lorem ipsum dolor",
            chords=(
                ChordSpot(width=32836, offset=0, word=0),
                ChordSpot(width=35340, offset=33336, word=1),
                ChordSpot(width=9336, offset=68676, word=2),
            ),
            word_starts=(0, 6, 12),
            lyric_width=95352,
            space_lyric=3336,
            column=100_000,
        )

        # Act
        layout = layout_line(spec, widths_at_12pt())

        # Assert
        assert layout.lyric == "lorem ipsum dolor"
        assert layout.reports == (
            'Chord 2 on "lorem ipsum ..." sits 2.84 pt past its syllable',
            'Chord 3 on "lorem ipsum ..." sits 6.17 pt past its syllable',
        )

    @pytest.mark.parametrize(
        ("column", "has_room", "lyric"),
        [
            pytest.param(FULL, True, "lorem  ipsum", id="forced room on a full line"),
            pytest.param(ROOMY, False, "lorem ipsum", id="forced no room on a roomy line"),
        ],
    )
    def test_has_room(self, column: int, has_room: bool, lyric: str) -> None:
        """When the caller decides the room, layout_line should follow it, not the column.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _next_word(500, column=column)

        # Act
        layout = layout_line(spec, widths_at_12pt(), has_room=has_room)

        # Assert
        assert layout.lyric == lyric

    @given(
        steps=st.lists(
            st.tuples(st.integers(0, 50_000), st.integers(1_000, 40_000)), min_size=1, max_size=8
        )
    )
    def test_any_uncrowded_layout(self, steps: list[tuple[int, int]]) -> None:
        """When no chord is crowded, layout_line should place each one two spaces or more apart.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        chords: list[ChordSpot] = []
        offset = 0
        for index, (extra, width) in enumerate(steps):
            if index == 0:
                offset = extra
            else:
                offset += chords[-1].width + ALLOWANCE + 2 * 3336 + extra
            chords.append(ChordSpot(width=width, offset=offset, word=index))
        spec = LineSpec(
            lyric=" ".join(["lorem"] * len(steps)),
            chords=tuple(chords),
            word_starts=tuple(6 * index for index in range(len(steps))),
            lyric_width=offset + 30000,
            space_lyric=3336,
            column=ROOMY,
        )

        # Act
        layout = layout_line(spec, widths_at_12pt())

        # Assert
        positions = [placed.position for placed in layout.chords]
        assert all(abs(placed.miss) <= ALLOWANCE for placed in layout.chords)
        assert positions == sorted(set(positions))
        assert all(placed.gap.spaces >= 2 for placed in layout.chords[1:])
        assert layout.lyric == spec.lyric
        assert layout.reports == ()

    def test_past_the_words(self) -> None:
        """When a chord is 3 spaces past the words, layout_line should keep that distance.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = LineSpec(
            lyric="lorem ipsum",
            chords=(
                ChordSpot(width=9336, offset=33336, word=1),
                ChordSpot(width=9336, offset=65340 + 3 * 3336, word=None),
            ),
            word_starts=(0, 6),
            lyric_width=65340,
            space_lyric=3336,
            column=ROOMY,
        )

        # Act
        layout = layout_line(spec, widths_at_12pt())

        # Assert
        assert abs(layout.chords[1].position - (65340 + 3 * 3336)) <= ALLOWANCE
        assert layout.reports == ()
```

- [ ] **Step 2: Run the tests and see them fail**

```bash
uv run pytest tests/unit/test_placement.py -v
```

Expected: a collection error, `ImportError: cannot import name 'ChordSpot' from
'songsheets.placement'`.

- [ ] **Step 3: Write the implementation**

Replace the whole of `src/songsheets/placement.py` with:

```python
"""Chord placement: turn "this chord sits over this syllable" into counts of spaces.

Section 5 of the design spec, rules 1, 2, 3, 9, 10 and 11. Every width is a whole number of
millipoints (thousandths of a point), so every comparison is exact. This module never measures
text: the caller hands it widths, which keeps it testable with exact numbers.
"""

from dataclasses import dataclass

from songsheets.profile import (
    ALLOWANCE,
    MIN_CHORD_GAP_SPACES,
    SPACED_HYPHEN,
    TIGHT_CHORD_GAP_SPACES,
)


@dataclass(frozen=True)
class Widths:
    """Widths of the spacing pieces at one sheet's type size, in millipoints.

    ``space`` is a body-size space on the chord line; ``fine`` holds each fine space as
    (size in pt, width), smallest first; ``hyphen`` is the spaced hyphen ` - ` on the lyric line.
    """

    space: int
    fine: tuple[tuple[float, int], ...]
    hyphen: int


@dataclass(frozen=True)
class Gap:
    """The spaces typed before a chord: whole body spaces, then at most one fine space."""

    spaces: int
    fine_pt: float | None

    def width(self, widths: Widths) -> int:
        """Return how far this gap advances, in millipoints."""
        fine = 0 if self.fine_pt is None else dict(widths.fine)[self.fine_pt]
        return self.spaces * widths.space + fine


def fill_gap(wanted: int, widths: Widths, *, min_spaces: int = 0) -> Gap:
    """Return the gap that lands closest to ``wanted`` millipoints (rule 2).

    The whole number of spaces that lands closest is used when it is no more than
    ``ALLOWANCE`` off. Otherwise the closest of some whole spaces plus one fine space is used,
    which can mean one whole space fewer. Never fewer than ``min_spaces`` whole spaces: where
    that minimum already overshoots, the minimum alone is the closest.
    """
    space = widths.space
    nearest = Gap(max(min_spaces, (2 * wanted + space) // (2 * space)), None)
    if abs(nearest.width(widths) - wanted) <= ALLOWANCE:
        return nearest
    candidates = [nearest]
    for size, fine in widths.fine:
        below = max(min_spaces, (wanted - fine) // space)
        candidates.extend([Gap(below, size), Gap(below + 1, size)])
    return min(candidates, key=lambda gap: (abs(gap.width(widths) - wanted), gap.width(widths)))


@dataclass(frozen=True)
class ChordSpot:
    """One chord of a lyric line, as the caller measured it.

    ``width`` is the chord's own typeset width. ``offset`` is the width of the lyric text before
    its syllable (rule 1), or for a chord after the last word its wanted distance from the line
    start. ``word`` is the index of the word it sits over, None for a chord after the last word.
    ``break_at`` is, for a chord inside a word, the character index where its syllable starts.
    """

    width: int
    offset: int
    word: int | None
    break_at: int | None = None


@dataclass(frozen=True)
class LineSpec:
    """One lyric line and its chords, measured at the sheet's own type size.

    ``lyric`` holds plain words with single spaces and ``word_starts`` the character index of
    each word. ``chords`` are in line order. ``space_lyric`` is the width of a regular space in
    the lyric's font, used for spreads and hyphen padding.
    """

    lyric: str
    chords: tuple[ChordSpot, ...]
    word_starts: tuple[int, ...]
    lyric_width: int
    space_lyric: int
    column: int


@dataclass(frozen=True)
class Placed:
    """Where one chord landed: its gap, its position, and its miss (positive is past)."""

    gap: Gap
    position: int
    miss: int


@dataclass(frozen=True)
class LineLayout:
    """A laid-out line of a chord sheet.

    ``lyric`` is the lyric as printed, with its spreads and spaced hyphens. ``chords`` match
    ``LineSpec.chords`` one for one. ``reports`` has one line per chord still more than
    ``ALLOWANCE`` off its syllable. ``width`` is the wider of the chord line and the lyric line.
    """

    lyric: str
    chords: tuple[Placed, ...]
    reports: tuple[str, ...]
    width: int


@dataclass(frozen=True)
class _Insert:
    """Text added to the lyric before a character index, and its width."""

    at: int
    text: str
    width: int


def layout_line(spec: LineSpec, widths: Widths, *, has_room: bool | None = None) -> LineLayout:
    """Lay out one lyric line and its chords (rules 1 to 3, 9 and 10).

    A crowded chord is fixed by spreading the lyric between words, else by tightening the gap,
    else by a spaced hyphen inside the word. Spreads and hyphens need room: the line with every
    one of them on it must fit the column, or none is used. ``has_room=True`` uses them anyway
    (the caller is going to cut the line); ``has_room=False`` never uses them.
    """
    if has_room is not False:
        fixed = _arrange(spec, widths, may_insert=True)
        if has_room or fixed.width <= spec.column:
            return fixed
    return _arrange(spec, widths, may_insert=False)


def _arrange(spec: LineSpec, widths: Widths, *, may_insert: bool) -> LineLayout:
    """Lay the line out, adding spreads and spaced hyphens only when ``may_insert``."""
    inserts: list[_Insert] = []
    placed: list[Placed] = []
    reports: list[str] = []
    x = 0
    has_previous = False
    previous_word: int | None = None
    for number, chord in enumerate(spec.chords, start=1):
        char = _syllable_char(spec, chord)
        syllable = chord.offset + sum(i.width for i in inserts if i.at <= char)
        minimum = MIN_CHORD_GAP_SPACES if has_previous else 0
        gap = fill_gap(syllable - x, widths, min_spaces=minimum)
        if x + gap.width(widths) - syllable > ALLOWANCE:
            gap = fill_gap(syllable - x, widths, min_spaces=TIGHT_CHORD_GAP_SPACES)
            overrun = x + widths.space - syllable
            insert = _fix(spec, widths, chord, previous_word, overrun) if may_insert else None
            if insert is not None:
                inserts.append(insert)
                syllable += insert.width
                gap = fill_gap(syllable - x, widths, min_spaces=TIGHT_CHORD_GAP_SPACES)
        position = x + gap.width(widths)
        miss = position - syllable
        placed.append(Placed(gap, position, miss))
        if chord.word is not None and abs(miss) > ALLOWANCE:
            reports.append(
                f'Chord {number} on "{_quote(spec.lyric)}" sits {miss / 1000:.2f} pt past'
                " its syllable"
            )
        x = position + chord.width
        has_previous = True
        previous_word = chord.word
    lyric = spec.lyric
    for insert in sorted(inserts, key=lambda item: item.at, reverse=True):
        lyric = lyric[: insert.at] + insert.text + lyric[insert.at :]
    lyric_width = spec.lyric_width + sum(i.width for i in inserts)
    return LineLayout(
        lyric=lyric,
        chords=tuple(placed),
        reports=tuple(reports),
        width=max(x, lyric_width),
    )


def _fix(
    spec: LineSpec, widths: Widths, chord: ChordSpot, previous_word: int | None, overrun: int
) -> _Insert | None:
    """Return the spread or spaced hyphen that brings a crowded chord within the allowance.

    ``overrun`` is how far past its syllable the chord would sit one whole space after the chord
    before it. A spread (rule 3 step 1) adds the fewest regular spaces before the chord's word;
    a spaced hyphen (step 3) goes at the syllable break, padded alternately after and before
    with the fewest regular spaces. None when tightening alone is enough or neither applies.
    """
    beyond = overrun - ALLOWANCE
    if beyond <= 0 or chord.word is None:
        return None
    if chord.word != previous_word:
        count = -(-beyond // spec.space_lyric)
        return _Insert(spec.word_starts[chord.word], " " * count, count * spec.space_lyric)
    if chord.break_at is None:
        return None
    count = max(0, -(-(beyond - widths.hyphen) // spec.space_lyric))
    text = " " * (count // 2) + SPACED_HYPHEN + " " * (count - count // 2)
    return _Insert(chord.break_at, text, widths.hyphen + count * spec.space_lyric)


def _syllable_char(spec: LineSpec, chord: ChordSpot) -> int:
    """Return the character index of a chord's syllable; past the end for no word."""
    if chord.break_at is not None:
        return chord.break_at
    if chord.word is not None:
        return spec.word_starts[chord.word]
    return len(spec.lyric)


def _quote(lyric: str) -> str:
    """Return the first two words of a lyric, with an ellipsis when it has more."""
    words = lyric.split()
    return " ".join(words[:2]) + (" ..." if len(words) > 2 else "")
```

- [ ] **Step 4: Run the tests and checks and see them pass**

```bash
uv run pytest tests/unit/test_placement.py -v
uv run ruff check src/songsheets/placement.py tests/unit/test_placement.py
uv run ruff format --check src/songsheets/placement.py tests/unit/test_placement.py
uv run mypy src/songsheets/placement.py tests/unit/test_placement.py
```

Expected: `43 passed`; ruff `All checks passed!` and `2 files already formatted`; mypy
`Success: no issues found in 2 source files`.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/placement.py tests/unit/test_placement.py
```

```bash
git commit -m "feat(placement): lay out lyric lines with spreads, tightening and hyphens"
```

Then check it landed: `git log --oneline -1` shows the message above.

### Task 11: Lead-in chords, chords past the words, chord-only lines and large print

Spec section 5 rule 11 (lead-in chords), the run and past-the-words rules at the end of rule 3
(decision D28), rule 2.4 item 3 of the rules document (chord-only lines), and rule 5 (large
print laid out again at 14 pt with the same functions).

- **Lead-in:** the lead-in chord sits at the left edge with no gap. The lyric is indented by the
  fewest regular spaces, at least two, for which the line's first chord follows the lead-in
  chord by the normal two-space gap of rule 2 and sits within 800 of its syllable. With
  `A7/C#` 31673 wide and `D` on the first letter, eleven spaces (36696) leave a 5023 gap that two
  spaces overshoot by 1649; twelve (40032) leave 8359, filled as 2 spaces + 6 pt = 8340, 19
  short. With no chord on the first word (`D` on `ipsum` at 37344), two spaces leave 12343,
  filled as 3 spaces + 8 pt = 12232, 111 short.
- **Trailing run:** `trailing_run` holds the widths of the chords and bar lines that follow the
  line's last chord one space apart (`[A] [E] | [D]`: `A` is the last `ChordSpot`, the run is
  `E`, `|`, `D`). Each gets `Gap(1, None)`, and the chord line's width includes them. A run with
  no chord to head it is refused with `ValueError`.
- **After a chord past the last letter:** a chord after the last word (`word=None`) follows the
  chord before it by exactly one space when that chord sits over the last word and ends past the
  last letter. Chords after the last word are never reported: they have no syllable.
- **Chord-only line:** `layout_chord_only` gives the first chord no gap and every later chord or
  bar one body space.
- **14 pt:** the 12 pt rows' lines, scaled to 14 pt, laid out with 14 pt widths: every chord
  within 800 and nothing reported. A spread that fits a 78 pt column at 12 pt (lyric 68676) does
  not at 14 pt (80122), so at 14 pt the same line is tightened (lyric 76230 fits) and reported.
  These 14 pt tests exercise Task 10's code and pass as soon as the import resolves; the lead-in,
  run, past-the-last-letter and chord-only tests are the ones the new code makes pass.

**Files:**
- Modify: `src/songsheets/placement.py` (replace the whole file)
- Test: `tests/unit/test_placement.py` (modify)

**Interfaces:**
- Consumes: Tasks 9 and 10.
- Produces (final shapes the `compose` plan uses):
  - `@dataclass(frozen=True) class LineSpec: lyric: str; chords: tuple[ChordSpot, ...]; word_starts: tuple[int, ...]; lyric_width: int; space_lyric: int; column: int; lead_in: int | None = None; trailing_run: tuple[int, ...] = ()`
  - `@dataclass(frozen=True) class LineLayout: lyric: str; indent: int; chords: tuple[Placed, ...]; run_gaps: tuple[Gap, ...]; reports: tuple[str, ...]; width: int`
  - `def layout_chord_only(chord_widths: tuple[int, ...], widths: Widths) -> tuple[Gap, ...]`
  - `layout_line` raises `ValueError` for a `trailing_run` on a line with no chords.

- [ ] **Step 1: Write the failing tests**

In `tests/unit/test_placement.py`, replace the import block

```python
import pytest
from hypothesis import given
from hypothesis import strategies as st

from songsheets.placement import ChordSpot, Gap, LineSpec, Widths, fill_gap, layout_line
from songsheets.profile import ALLOWANCE
```

with

```python
from collections.abc import Callable

import pytest
from hypothesis import given
from hypothesis import strategies as st

from songsheets.placement import (
    ChordSpot,
    Gap,
    LineSpec,
    Widths,
    fill_gap,
    layout_chord_only,
    layout_line,
)
from songsheets.profile import ALLOWANCE
```

and append to the end of the file (the indented methods continue `class TestLayoutLine`, which
is the last class in the file; then a new class follows):

```python
    @pytest.mark.parametrize(
        ("line", "gap_wanted"),
        [
            *[pytest.param(_next_word, g, id=f"next word {g}") for g in (5000, 500, 1000, -5000)],
            *[pytest.param(_same_word, g, id=f"same word {g}") for g in (5000, 3500, 2000, -9000)],
        ],
    )
    def test_large_print(self, line: Callable[..., LineSpec], gap_wanted: int) -> None:
        """When a 12 pt row's line is laid out at 14 pt, layout_line should keep every chord close.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = line(gap_wanted, size_pt=14)

        # Act
        layout = layout_line(spec, widths_at_14pt())

        # Assert
        assert all(abs(placed.miss) <= ALLOWANCE for placed in layout.chords)
        assert layout.reports == ()

    @pytest.mark.parametrize(
        ("size_pt", "widths", "lyric", "reported"),
        [
            pytest.param(12, widths_at_12pt(), "lorem  ipsum", False, id="12 pt keeps its spread"),
            pytest.param(14, widths_at_14pt(), "lorem ipsum", True, id="14 pt is tightened"),
        ],
    )
    def test_spread_that_fits_only_at_12pt(
        self, size_pt: int, widths: Widths, lyric: str, reported: bool
    ) -> None:
        """When a spread fits the column at 12 pt but not 14 pt, layout_line should tighten at 14.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _next_word(500, column=78_000, size_pt=size_pt)

        # Act
        layout = layout_line(spec, widths)

        # Assert
        assert layout.lyric == lyric
        assert layout.chords[1].gap.spaces == 1
        assert bool(layout.reports) is reported
        assert layout.width <= 78_000

    @pytest.mark.parametrize(
        ("first_chord", "indent"),
        [
            pytest.param(ChordSpot(width=8664, offset=37344, word=1), 2, id="no chord on Lorem"),
            pytest.param(ChordSpot(width=8664, offset=0, word=0), 12, id="D on Lorem"),
        ],
    )
    def test_lead_in(self, first_chord: ChordSpot, indent: int) -> None:
        """When a line has a lead-in chord, layout_line should indent the lyric to clear it.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        lead_in = 31673
        spec = LineSpec(
            lyric="Lorem ipsum",
            chords=(first_chord,),
            word_starts=(0, 6),
            lyric_width=69348,
            space_lyric=3336,
            column=ROOMY,
            lead_in=lead_in,
        )

        # Act
        layout = layout_line(spec, widths_at_12pt())

        # Assert
        assert layout.indent == indent
        assert layout.lyric == " " * indent + "Lorem ipsum"
        assert abs(layout.chords[0].miss) <= ALLOWANCE
        assert layout.chords[0].position >= lead_in + 3336
        assert layout.reports == ()

    def test_after_a_chord_past_the_last_letter(self) -> None:
        """When the chord on the last word runs past it, layout_line should follow by one space.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = LineSpec(
            lyric="lorem ipsum",
            chords=(
                ChordSpot(width=25000, offset=42672, word=1, break_at=8),
                ChordSpot(width=9336, offset=65340 + 3 * 3336, word=None),
            ),
            word_starts=(0, 6),
            lyric_width=65340,
            space_lyric=3336,
            column=ROOMY,
        )

        # Act
        layout = layout_line(spec, widths_at_12pt())

        # Assert
        first, second = layout.chords
        assert second.gap == Gap(1, None)
        assert second.position == first.position + 25000 + 3336
        assert layout.reports == ()

    def test_trailing_run(self) -> None:
        """When chords and a bar are typed one space apart after the words, layout_line should keep them so.

        Function under test: :func:`songsheets.placement.layout_line`
        """  # noqa: E501
        # Arrange
        spec = LineSpec(
            lyric="lorem ipsum",
            chords=(
                ChordSpot(width=8664, offset=0, word=0),
                ChordSpot(width=8664, offset=65340 + 3336, word=None),
            ),
            word_starts=(0, 6),
            lyric_width=65340,
            space_lyric=3336,
            column=ROOMY,
            trailing_run=(8004, 3360, 8664),
        )

        # Act
        layout = layout_line(spec, widths_at_12pt())

        # Assert
        assert layout.run_gaps == (Gap(1, None), Gap(1, None), Gap(1, None))
        assert layout.width == layout.chords[1].position + 8664 + 3 * 3336 + 8004 + 3360 + 8664

    def test_trailing_run_without_chords(self) -> None:
        """When a line has a trailing run but no chord to head it, layout_line should refuse it.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = LineSpec(
            lyric="lorem ipsum",
            chords=(),
            word_starts=(0, 6),
            lyric_width=65340,
            space_lyric=3336,
            column=ROOMY,
            trailing_run=(8004,),
        )

        # Act & Assert
        with pytest.raises(ValueError, match="trailing run"):
            layout_line(spec, widths_at_12pt())


class TestLayoutChordOnly:
    """Tests of :func:`songsheets.placement.layout_chord_only`."""

    def test_one_space_apart(self) -> None:
        """When `A E | D` is laid out, layout_chord_only should put one body space between each.

        Function under test: :func:`songsheets.placement.layout_chord_only`
        """
        # Arrange
        widths = widths_at_12pt()

        # Act
        gaps = layout_chord_only((8664, 8004, 3360, 8664), widths)

        # Assert
        assert gaps == (Gap(0, None), Gap(1, None), Gap(1, None), Gap(1, None))
        assert [gap.width(widths) for gap in gaps[1:]] == [3336, 3336, 3336]
```

- [ ] **Step 2: Run the tests and see them fail**

```bash
uv run pytest tests/unit/test_placement.py -v
```

Expected: a collection error, `ImportError: cannot import name 'layout_chord_only' from
'songsheets.placement'`.

- [ ] **Step 3: Write the implementation**

Replace the whole of `src/songsheets/placement.py` with:

```python
"""Chord placement: turn "this chord sits over this syllable" into counts of spaces.

Section 5 of the design spec, rules 1, 2, 3, 9, 10 and 11. Every width is a whole number of
millipoints (thousandths of a point), so every comparison is exact. This module never measures
text: the caller hands it widths, which keeps it testable with exact numbers.
"""

from dataclasses import dataclass

from songsheets.profile import (
    ALLOWANCE,
    MIN_CHORD_GAP_SPACES,
    SPACED_HYPHEN,
    TIGHT_CHORD_GAP_SPACES,
)

_MIN_LEAD_IN_INDENT = 2
"""Fewest regular spaces a line with a lead-in chord is indented by (rule 11)."""


@dataclass(frozen=True)
class Widths:
    """Widths of the spacing pieces at one sheet's type size, in millipoints.

    ``space`` is a body-size space on the chord line; ``fine`` holds each fine space as
    (size in pt, width), smallest first; ``hyphen`` is the spaced hyphen ` - ` on the lyric line.
    """

    space: int
    fine: tuple[tuple[float, int], ...]
    hyphen: int


@dataclass(frozen=True)
class Gap:
    """The spaces typed before a chord: whole body spaces, then at most one fine space."""

    spaces: int
    fine_pt: float | None

    def width(self, widths: Widths) -> int:
        """Return how far this gap advances, in millipoints."""
        fine = 0 if self.fine_pt is None else dict(widths.fine)[self.fine_pt]
        return self.spaces * widths.space + fine


def fill_gap(wanted: int, widths: Widths, *, min_spaces: int = 0) -> Gap:
    """Return the gap that lands closest to ``wanted`` millipoints (rule 2).

    The whole number of spaces that lands closest is used when it is no more than
    ``ALLOWANCE`` off. Otherwise the closest of some whole spaces plus one fine space is used,
    which can mean one whole space fewer. Never fewer than ``min_spaces`` whole spaces: where
    that minimum already overshoots, the minimum alone is the closest.
    """
    space = widths.space
    nearest = Gap(max(min_spaces, (2 * wanted + space) // (2 * space)), None)
    if abs(nearest.width(widths) - wanted) <= ALLOWANCE:
        return nearest
    candidates = [nearest]
    for size, fine in widths.fine:
        below = max(min_spaces, (wanted - fine) // space)
        candidates.extend([Gap(below, size), Gap(below + 1, size)])
    return min(candidates, key=lambda gap: (abs(gap.width(widths) - wanted), gap.width(widths)))


@dataclass(frozen=True)
class ChordSpot:
    """One chord of a lyric line, as the caller measured it.

    ``width`` is the chord's own typeset width. ``offset`` is the width of the lyric text before
    its syllable (rule 1), or for a chord after the last word its wanted distance from the line
    start. ``word`` is the index of the word it sits over, None for a chord after the last word.
    ``break_at`` is, for a chord inside a word, the character index where its syllable starts.
    """

    width: int
    offset: int
    word: int | None
    break_at: int | None = None


@dataclass(frozen=True)
class LineSpec:
    """One lyric line and its chords, measured at the sheet's own type size.

    ``lyric`` holds plain words with single spaces and ``word_starts`` the character index of
    each word. ``chords`` are in line order. ``space_lyric`` is the width of a regular space in
    the lyric's font, used for spreads, hyphen padding and the lead-in indent. ``lead_in`` is the
    width of a lead-in chord (rule 11), or None. ``trailing_run`` holds the widths of the chords
    and bar lines typed one space apart after the line's last chord, which heads the run
    (decision D28).
    """

    lyric: str
    chords: tuple[ChordSpot, ...]
    word_starts: tuple[int, ...]
    lyric_width: int
    space_lyric: int
    column: int
    lead_in: int | None = None
    trailing_run: tuple[int, ...] = ()


@dataclass(frozen=True)
class Placed:
    """Where one chord landed: its gap, its position, and its miss (positive is past)."""

    gap: Gap
    position: int
    miss: int


@dataclass(frozen=True)
class LineLayout:
    """A laid-out line of a chord sheet.

    ``lyric`` is the lyric as printed, with its lead-in indent, spreads and spaced hyphens;
    ``indent`` is the number of regular spaces of that indent. A lead-in chord sits at the left
    edge with no gap; ``chords`` match ``LineSpec.chords`` one for one, the first measured from
    the lead-in chord's end when there is one. ``run_gaps`` is the gap before each item of the
    trailing run. ``reports`` has one line per chord still more than ``ALLOWANCE`` off its
    syllable. ``width`` is the wider of the chord line and the lyric line.
    """

    lyric: str
    indent: int
    chords: tuple[Placed, ...]
    run_gaps: tuple[Gap, ...]
    reports: tuple[str, ...]
    width: int


@dataclass(frozen=True)
class _Insert:
    """Text added to the lyric before a character index, and its width."""

    at: int
    text: str
    width: int


def layout_line(spec: LineSpec, widths: Widths, *, has_room: bool | None = None) -> LineLayout:
    """Lay out one lyric line and its chords (rules 1 to 3, 9, 10 and 11).

    A crowded chord is fixed by spreading the lyric between words, else by tightening the gap,
    else by a spaced hyphen inside the word. Spreads and hyphens need room: the line with every
    one of them on it must fit the column, or none is used. ``has_room=True`` uses them anyway
    (the caller is going to cut the line); ``has_room=False`` never uses them.
    """
    if spec.trailing_run and not spec.chords:
        raise ValueError("a trailing run follows the line's last chord, and this line has none")
    if has_room is not False:
        fixed = _arrange(spec, widths, may_insert=True)
        if has_room or fixed.width <= spec.column:
            return fixed
    return _arrange(spec, widths, may_insert=False)


def layout_chord_only(chord_widths: tuple[int, ...], widths: Widths) -> tuple[Gap, ...]:
    """Return the gap before each chord or bar of a chord-only line.

    The first starts at the left edge; each one after it follows by one body space, whatever
    the widths, so ``widths`` only fixes the sheet size the gaps belong to.
    """
    return tuple(
        Gap(0 if index == 0 else TIGHT_CHORD_GAP_SPACES, None) for index in range(len(chord_widths))
    )


def _arrange(spec: LineSpec, widths: Widths, *, may_insert: bool) -> LineLayout:
    """Lay the line out, adding spreads and spaced hyphens only when ``may_insert``."""
    indent = _lead_in_indent(spec, widths)
    indent_width = indent * spec.space_lyric
    inserts: list[_Insert] = []
    placed: list[Placed] = []
    reports: list[str] = []
    x = 0 if spec.lead_in is None else spec.lead_in
    has_previous = spec.lead_in is not None
    previous_word: int | None = None
    last_word = len(spec.word_starts) - 1
    for number, chord in enumerate(spec.chords, start=1):
        char = _syllable_char(spec, chord)
        syllable = chord.offset + indent_width + sum(i.width for i in inserts if i.at <= char)
        lyric_end = spec.lyric_width + indent_width + sum(i.width for i in inserts)
        if chord.word is None and previous_word == last_word and x > lyric_end:
            gap = Gap(TIGHT_CHORD_GAP_SPACES, None)
        else:
            minimum = MIN_CHORD_GAP_SPACES if has_previous else 0
            gap = fill_gap(syllable - x, widths, min_spaces=minimum)
            if x + gap.width(widths) - syllable > ALLOWANCE:
                gap = fill_gap(syllable - x, widths, min_spaces=TIGHT_CHORD_GAP_SPACES)
                overrun = x + widths.space - syllable
                insert = _fix(spec, widths, chord, previous_word, overrun) if may_insert else None
                if insert is not None:
                    inserts.append(insert)
                    syllable += insert.width
                    gap = fill_gap(syllable - x, widths, min_spaces=TIGHT_CHORD_GAP_SPACES)
        position = x + gap.width(widths)
        miss = position - syllable
        placed.append(Placed(gap, position, miss))
        if chord.word is not None and abs(miss) > ALLOWANCE:
            reports.append(
                f'Chord {number} on "{_quote(spec.lyric)}" sits {miss / 1000:.2f} pt past'
                " its syllable"
            )
        x = position + chord.width
        has_previous = True
        previous_word = chord.word
    run_gaps = tuple(Gap(TIGHT_CHORD_GAP_SPACES, None) for _ in spec.trailing_run)
    x += sum(widths.space + width for width in spec.trailing_run)
    lyric = spec.lyric
    for insert in sorted(inserts, key=lambda item: item.at, reverse=True):
        lyric = lyric[: insert.at] + insert.text + lyric[insert.at :]
    lyric_width = spec.lyric_width + indent_width + sum(i.width for i in inserts)
    return LineLayout(
        lyric=" " * indent + lyric,
        indent=indent,
        chords=tuple(placed),
        run_gaps=run_gaps,
        reports=tuple(reports),
        width=max(x, lyric_width),
    )


def _fix(
    spec: LineSpec, widths: Widths, chord: ChordSpot, previous_word: int | None, overrun: int
) -> _Insert | None:
    """Return the spread or spaced hyphen that brings a crowded chord within the allowance.

    ``overrun`` is how far past its syllable the chord would sit one whole space after the chord
    before it. A spread (rule 3 step 1) adds the fewest regular spaces before the chord's word;
    a spaced hyphen (step 3) goes at the syllable break, padded alternately after and before
    with the fewest regular spaces. None when tightening alone is enough or neither applies.
    """
    beyond = overrun - ALLOWANCE
    if beyond <= 0 or chord.word is None:
        return None
    if chord.word != previous_word:
        count = -(-beyond // spec.space_lyric)
        return _Insert(spec.word_starts[chord.word], " " * count, count * spec.space_lyric)
    if chord.break_at is None:
        return None
    count = max(0, -(-(beyond - widths.hyphen) // spec.space_lyric))
    text = " " * (count // 2) + SPACED_HYPHEN + " " * (count - count // 2)
    return _Insert(chord.break_at, text, widths.hyphen + count * spec.space_lyric)


def _lead_in_indent(spec: LineSpec, widths: Widths) -> int:
    """Return the regular spaces a lead-in chord's line is indented by (rule 11).

    The fewest, at least two, that let the first chord over a word follow the lead-in chord by
    the normal gap and sit within the allowance. Zero for a line with no lead-in chord.
    """
    if spec.lead_in is None:
        return 0
    indent = _MIN_LEAD_IN_INDENT
    if not spec.chords or spec.chords[0].word is None:
        return indent
    first = spec.chords[0]
    while True:
        syllable = first.offset + indent * spec.space_lyric
        gap = fill_gap(syllable - spec.lead_in, widths, min_spaces=MIN_CHORD_GAP_SPACES)
        if abs(spec.lead_in + gap.width(widths) - syllable) <= ALLOWANCE:
            return indent
        indent += 1


def _syllable_char(spec: LineSpec, chord: ChordSpot) -> int:
    """Return the character index of a chord's syllable; past the end for no word."""
    if chord.break_at is not None:
        return chord.break_at
    if chord.word is not None:
        return spec.word_starts[chord.word]
    return len(spec.lyric)


def _quote(lyric: str) -> str:
    """Return the first two words of a lyric, with an ellipsis when it has more."""
    words = lyric.split()
    return " ".join(words[:2]) + (" ..." if len(words) > 2 else "")
```

- [ ] **Step 4: Run the tests and checks and see them pass**

```bash
uv run pytest tests/unit/test_placement.py -v
uv run ruff check src/songsheets/placement.py tests/unit/test_placement.py
uv run ruff format --check src/songsheets/placement.py tests/unit/test_placement.py
uv run mypy src/songsheets/placement.py tests/unit/test_placement.py
```

Expected: `59 passed`; ruff `All checks passed!` and `2 files already formatted`; mypy
`Success: no issues found in 2 source files`.

- [ ] **Step 5: Commit**

```bash
git add src/songsheets/placement.py tests/unit/test_placement.py
```

```bash
git commit -m "feat(placement): add lead-in chords, trailing runs and chord-only lines"
```

Then check it landed: `git log --oneline -1` shows the message above.

---

### Task 12: The document model and `read_docx`

**Files:**
- Create: `src/songsheets/docx_io.py`
- Create: `tests/unit/test_docx_io.py`
- Create: `tests/fixtures/lorem-sample-numbers.docx`, `tests/fixtures/lorem-sample-keyed.docx`, `tests/fixtures/lorem-sample-lyrics.docx`, `tests/fixtures/lorem-sample-congregation.docx` (copies of the four Lorem Ipsum sample files)
- Test: `tests/unit/test_docx_io.py`

**Interfaces:**
- Consumes: nothing from the package. `docx_io` imports only the standard library (`io`, `posixpath`, `zipfile`, `zlib`, `collections`, `dataclasses`, `pathlib`, `xml.etree.ElementTree`).
- Produces (all in `songsheets.docx_io`):
  - `class DocxError(ValueError)`
  - `@dataclass(frozen=True) class Run: text: str; size: float; bold: bool = False; italic: bool = False; superscript: bool = False; font: str = "Arial"`
  - `@dataclass(frozen=True) class Line: runs: tuple[Run, ...]; break_size: float; break_bold: bool = False; break_italic: bool = False`
  - `@dataclass(frozen=True) class Paragraph: lines: tuple[Line, ...]; column_break_before: bool = False; spacing_after: int | None = None; line_spacing: int | None = None`
  - `@dataclass(frozen=True) class PageSetup: page_width: int = 12240; page_height: int = 15840; margin_top: int = 432; margin_bottom: int = 288; margin_left: int = 288; margin_right: int = 288; columns: int = 2; column_gap: int = 144; header_distance: int = 720; footer_distance: int = 720` (twentieths of a point; the defaults are the house page)
  - `@dataclass(frozen=True) class Footer: center: tuple[Run, ...]; page_number_size: float | None`
  - `@dataclass(frozen=True) class Document: paragraphs: tuple[Paragraph, ...]; page: PageSetup; footer: Footer | None = None; default_size: float = 11.0; left_behind: dict[str, int] = {}` (`left_behind` is left out of `==`, so a document and the one read back from its bytes compare equal)
  - `def read_docx(path: Path) -> Document`
  - `def from_bytes(data: bytes, name: str = "document") -> Document` (the same reading for a file already in memory; `name` is what an error message calls it)
- Model notes the later plans rely on:
  - A paragraph's **last line is the one the paragraph mark ends**. A chart that ends `CCLI line<br/>` then the paragraph mark therefore ends with an empty line whose `break_size` is the mark's size (7 pt in the house format). Every other line is ended by a manual line break whose size, bold and italic are the break run's.
  - A run with no size of its own takes the file's default: the `w:docDefaults` size, overridden by the default paragraph style's size. With no `styles.xml`, 10 pt (Word's own default). The Lorem lyrics sample reads as 12 pt this way.
  - `left_behind` keys (only keys with a count above zero appear): `pictures`, `comments`, `footnotes`, `highlights`, `underlined text`, `colored text`, `links`, `tabs`, `tables`, `page breaks`, `section breaks`, `fixed line heights`. Text inside a link is kept; tabs, tables and the rest are only counted.
  - A column break in the middle of a paragraph is read as the end of one paragraph and the start of a new one with `column_break_before=True`.

- [ ] **Step 1: Copy the four Lorem Ipsum sample files into `tests/fixtures/`**

These four files hold only placeholder text, so they may be copied. Run from the repository root (`C:\dev\song-sheets`) in Git Bash. The source folder also holds a real song's charts; copy exactly these four names and nothing else, and never open the others.

```bash
SRC="<Songs folder>/__About, Other/Template"
mkdir -p tests/fixtures
cp "$SRC/Lorem Ipsum Sample - #.docx" tests/fixtures/lorem-sample-numbers.docx
cp "$SRC/Lorem Ipsum Sample - G.docx" tests/fixtures/lorem-sample-keyed.docx
cp "$SRC/Lorem Ipsum Sample - lyrics.docx" tests/fixtures/lorem-sample-lyrics.docx
cp "$SRC/Lorem Ipsum Sample - lyrics (congregation sheet).docx" tests/fixtures/lorem-sample-congregation.docx
ls -l tests/fixtures
```

Expected: four `.docx` files listed, each between 10,000 and 13,000 bytes.

- [ ] **Step 2: Confirm each copied file's text holds only Lorem Ipsum words**

The command reads `word/document.xml` of each fixture, strips the tags and prints every word that is neither a Lorem Ipsum word nor a structural word (section label, chord letter, `bpm`, `CCLI` wording). Run it from the repository root:

```bash
uv run python -I - tests/fixtures <<'PY'
import re
import sys
import zipfile
from pathlib import Path

LOREM = set(
    "accusantium ad adde adipiscing aliqua amet anim aperiam aute deserunt do dolor dolore "
    "doloremque duis eaque eiusmod elit enim error esse est et eu excepteur exercitation fugiat "
    "ictus id in incid incididunt ipsum irure iste labore laboris lau linea lorem magna minim "
    "mollit natus nisi non nostrud nulla occaecat officia om omnes pariatur perspiciatis proident "
    "qui quis rem repre sed sint sit solum sunt tempor totam ullamco unde unus ut velit veniam "
    "voluptat voluptate consectetur cillum culpa cupidatat".split()
)
STRUCTURAL = set(
    "am amp b bpm by c cc ccli chorus cresc d em f g inc intro key license m music publishing "
    "song st v verse x admin".split()
)
unexpected = {}
for path in sorted(Path(sys.argv[1]).glob("lorem-sample-*.docx")):
    xml = zipfile.ZipFile(path).read("word/document.xml").decode("utf-8")
    words = {w.lower() for w in re.findall(r"[A-Za-z]+", re.sub(r"<[^>]+>", " ", xml))}
    unexpected[path.name] = sorted(words - LOREM - STRUCTURAL)
print(unexpected)
sys.exit(1 if any(unexpected.values()) else 0)
PY
```

Expected output, and exit code 0: `{'lorem-sample-congregation.docx': [], 'lorem-sample-keyed.docx': [], 'lorem-sample-lyrics.docx': [], 'lorem-sample-numbers.docx': []}`. A non-empty list means a word that is not placeholder text: stop, delete that fixture and tell the owner.

- [ ] **Step 3: Check git does not ignore the fixtures, then commit them**

```bash
git check-ignore -v tests/fixtures/lorem-sample-keyed.docx
```

Expected: no output (exit code 1). If it prints a `.gitignore` rule, the exception for `tests/fixtures/**` is missing: add it before going on.

```bash
git add tests/fixtures/lorem-sample-numbers.docx tests/fixtures/lorem-sample-keyed.docx tests/fixtures/lorem-sample-lyrics.docx tests/fixtures/lorem-sample-congregation.docx
```

```bash
git commit -m "test(docx_io): add the four Lorem Ipsum sample files as fixtures"
```

- [ ] **Step 4: Write the failing tests for `read_docx`**

Create `tests/unit/test_docx_io.py`. The hand-built files in these tests use small helpers (`make_docx`, `para`, `run`, `doc_defaults`) that write a minimal zip, so each test shows the XML it reads. Characters that editors and format-on-save hooks mangle (the flat sign) are written with `chr(...)`.

```python
"""Tests for songsheets.docx_io."""

import re
import shutil
import zipfile
from pathlib import Path

import pytest

from songsheets.docx_io import DocxError, Line, PageSetup, Run, read_docx

FIXTURES = Path(__file__).parent.parent / "fixtures"
NAMESPACE = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
FLAT = chr(0x266D)


def make_docx(path: Path, body: str, *, styles: str | None = None) -> Path:
    """Write a minimal .docx whose body holds ``body`` (XML text) and return ``path``."""
    document = f"<w:document {NAMESPACE}><w:body>{body}</w:body></w:document>"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document)
        if styles is not None:
            archive.writestr("word/styles.xml", f"<w:styles {NAMESPACE}>{styles}</w:styles>")
    return path


def para(content: str, ppr: str = "") -> str:
    """Wrap run XML in a paragraph, with optional paragraph properties."""
    return f"<w:p>{'<w:pPr>' + ppr + '</w:pPr>' if ppr else ''}{content}</w:p>"


def run(text: str, rpr: str = "") -> str:
    """Make a run holding ``text`` (already XML-escaped), keeping its spaces."""
    return f'<w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{text}</w:t></w:r>'


def doc_defaults(half_points: int) -> str:
    """Make the styles.xml part that gives text with no size of its own ``half_points``."""
    return (
        "<w:docDefaults><w:rPrDefault><w:rPr>"
        f'<w:sz w:val="{half_points}"/>'
        "</w:rPr></w:rPrDefault></w:docDefaults>"
    )


class TestReadDocx:
    """Tests for reading a .docx into paragraphs, lines and runs."""

    @pytest.mark.parametrize(
        ("sample", "line_count", "default_size"),
        [
            ("numbers", 70, 11.0),
            ("keyed", 70, 11.0),
            ("lyrics", 42, 12.0),
            ("congregation", 37, 11.0),
        ],
    )
    def test_when_file_is_a_lorem_sample_read_docx_should_give_one_paragraph(
        self, sample: str, line_count: int, default_size: float
    ) -> None:
        """When the file is a Lorem sample, read_docx should give one paragraph of its lines.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = FIXTURES / f"lorem-sample-{sample}.docx"

        # Act
        document = read_docx(path)

        # Assert
        assert len(document.paragraphs) == 1
        assert len(document.paragraphs[0].lines) == line_count
        assert document.default_size == default_size
        assert document.left_behind == {}

    def test_when_file_is_the_numbers_sample_read_docx_should_keep_the_title_and_its_break(
        self,
    ) -> None:
        """When the file is the numbers sample, read_docx should keep the title and its break.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = FIXTURES / "lorem-sample-numbers.docx"

        # Act
        first = read_docx(path).paragraphs[0].lines[0]

        # Assert
        title = Run("Lorem Ipsum Dolor Sit", 16.0, bold=True)
        assert first == Line((title,), break_size=14.0, break_bold=True)

    def test_when_file_is_the_numbers_sample_read_docx_should_end_with_the_paragraph_mark_line(
        self,
    ) -> None:
        """When the file is the numbers sample, read_docx should end with the 7 pt mark line.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = FIXTURES / "lorem-sample-numbers.docx"

        # Act
        lines = read_docx(path).paragraphs[0].lines

        # Assert
        assert lines[-1] == Line((), break_size=7.0)
        assert lines[-2].break_size == 6.0

    def test_when_file_is_the_numbers_sample_read_docx_should_find_superscript_runs(self) -> None:
        """When the file is the numbers sample, read_docx should find superscript runs.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = FIXTURES / "lorem-sample-numbers.docx"

        # Act
        lines = read_docx(path).paragraphs[0].lines

        # Assert
        assert any(run.superscript for line in lines for run in line.runs)

    def test_when_file_is_a_lorem_sample_read_docx_should_give_the_house_page_setup(self) -> None:
        """When the file is a Lorem sample, read_docx should give the house page setup.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = FIXTURES / "lorem-sample-keyed.docx"

        # Act
        page = read_docx(path).page

        # Assert
        assert page == PageSetup(
            page_width=12240,
            page_height=15840,
            margin_top=432,
            margin_bottom=288,
            margin_left=288,
            margin_right=288,
            columns=2,
            column_gap=144,
            header_distance=720,
            footer_distance=720,
        )

    def test_when_the_sample_has_single_line_spacing_read_docx_should_report_it(self) -> None:
        """When the sample sets single line spacing, read_docx should report 240 and no gap.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = FIXTURES / "lorem-sample-numbers.docx"

        # Act
        paragraph = read_docx(path).paragraphs[0]

        # Assert
        assert (paragraph.line_spacing, paragraph.spacing_after) == (240, None)

    @pytest.mark.parametrize(
        ("styles", "expected"),
        [
            (
                doc_defaults(24),
                12.0,
            ),
            (
                "<w:docDefaults><w:rPrDefault><w:rPr><w:sz w:val='22'/></w:rPr></w:rPrDefault>"
                "</w:docDefaults><w:style w:type='paragraph' w:default='1' w:styleId='Normal'>"
                "<w:rPr><w:sz w:val='26'/></w:rPr></w:style>",
                13.0,
            ),
        ],
    )
    def test_when_text_has_no_size_read_docx_should_use_the_default_from_styles(
        self, tmp_path: Path, styles: str, expected: float
    ) -> None:
        """When body text has no size of its own, read_docx should use the styles.xml default.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_docx(tmp_path / "t.docx", para(run("Lorem")), styles=styles)

        # Act
        document = read_docx(path)

        # Assert
        assert document.paragraphs[0].lines[0].runs[0].size == expected
        assert document.default_size == expected

    def test_when_the_file_has_no_styles_part_read_docx_should_use_ten_points(
        self, tmp_path: Path
    ) -> None:
        """When the file has no styles.xml, read_docx should read unsized text as 10 pt.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_docx(tmp_path / "t.docx", para(run("Lorem")))

        # Act
        document = read_docx(path)

        # Assert
        assert document.paragraphs[0].lines[0].runs[0].size == 10.0

    def test_when_a_run_is_bold_italic_superscript_symbol_read_docx_should_keep_all(
        self, tmp_path: Path
    ) -> None:
        """When a run is bold, italic, superscript and in Segoe UI Symbol, read_docx keeps all.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        rpr = (
            '<w:rFonts w:ascii="Segoe UI Symbol" w:hAnsi="Segoe UI Symbol"/><w:b/><w:i/>'
            '<w:sz w:val="23"/><w:vertAlign w:val="superscript"/>'
        )
        path = make_docx(tmp_path / "t.docx", para(run(FLAT, rpr)))

        # Act
        runs = read_docx(path).paragraphs[0].lines[0].runs

        # Assert
        expected = Run(FLAT, 11.5, bold=True, italic=True, superscript=True, font="Segoe UI Symbol")
        assert runs == (expected,)

    def test_when_a_toggle_is_switched_off_read_docx_should_read_it_as_off(
        self, tmp_path: Path
    ) -> None:
        """When bold is written as off, read_docx should read the run as not bold.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_docx(tmp_path / "t.docx", para(run("Lorem", '<w:b w:val="0"/>')))

        # Act
        runs = read_docx(path).paragraphs[0].lines[0].runs

        # Assert
        assert runs[0].bold is False

    def test_when_text_holds_xml_characters_and_edge_spaces_read_docx_should_keep_them(
        self, tmp_path: Path
    ) -> None:
        """When text holds XML characters and edge spaces, read_docx should keep them exactly.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        content = run("  G   &amp; &lt;C&gt; &quot;q&quot;  ") + run("      ")
        path = make_docx(tmp_path / "t.docx", para(content))

        # Act
        runs = read_docx(path).paragraphs[0].lines[0].runs

        # Assert
        assert [r.text for r in runs] == ['  G   & <C> "q"  ', "      "]

    def test_when_a_break_sits_inside_a_run_read_docx_should_end_the_line_with_its_format(
        self, tmp_path: Path
    ) -> None:
        """When a break sits inside a run, read_docx should end the line with that run's format.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        rpr = '<w:b/><w:sz w:val="28"/>'
        content = f"<w:r><w:rPr>{rpr}</w:rPr><w:t>Lorem</w:t><w:br/><w:t>Ipsum</w:t></w:r>"
        path = make_docx(tmp_path / "t.docx", para(content))

        # Act
        lines = read_docx(path).paragraphs[0].lines

        # Assert
        assert [(line.runs[0].text, line.break_size, line.break_bold) for line in lines[:1]] == [
            ("Lorem", 14.0, True)
        ]
        assert lines[1].runs[0].text == "Ipsum"

    def test_when_a_break_run_has_no_properties_read_docx_should_size_it_from_the_default(
        self, tmp_path: Path
    ) -> None:
        """When a break run has no properties, read_docx should size the break from the default.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        styles = doc_defaults(24)
        path = make_docx(tmp_path / "t.docx", para("<w:r><w:br/></w:r>"), styles=styles)

        # Act
        lines = read_docx(path).paragraphs[0].lines

        # Assert
        assert [line.break_size for line in lines] == [12.0, 12.0]

    def test_when_a_paragraph_starts_with_a_column_break_read_docx_should_flag_it(
        self, tmp_path: Path
    ) -> None:
        """When a paragraph starts with a column break, read_docx should flag the paragraph.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        content = '<w:r><w:br w:type="column"/></w:r>' + run("Lorem")
        path = make_docx(tmp_path / "t.docx", para(content))

        # Act
        paragraph = read_docx(path).paragraphs[0]

        # Assert
        assert paragraph.column_break_before is True
        assert [r.text for r in paragraph.lines[0].runs] == ["Lorem"]

    def test_when_a_column_break_is_mid_paragraph_read_docx_should_divide_the_paragraph(
        self, tmp_path: Path
    ) -> None:
        """When a column break is mid-paragraph, read_docx should divide the paragraph there.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        content = (
            run("Lorem")
            + "<w:r><w:br/></w:r>"
            + '<w:r><w:br w:type="column"/></w:r>'
            + run("Ipsum")
        )
        path = make_docx(tmp_path / "t.docx", para(content))

        # Act
        first, second = read_docx(path).paragraphs

        # Assert
        assert first.column_break_before is False
        assert [[r.text for r in line.runs] for line in first.lines] == [["Lorem"], []]
        assert second.column_break_before is True
        assert [[r.text for r in line.runs] for line in second.lines] == [["Ipsum"]]

    def test_when_paragraph_sets_spacing_read_docx_should_report_after_and_line(
        self, tmp_path: Path
    ) -> None:
        """When a paragraph sets spacing, read_docx should report the after and line values.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        ppr = '<w:spacing w:after="0" w:line="240" w:lineRule="auto"/>'
        path = make_docx(tmp_path / "t.docx", para(run("Lorem"), ppr))

        # Act
        paragraph = read_docx(path).paragraphs[0]

        # Assert
        assert (paragraph.spacing_after, paragraph.line_spacing) == (0, 240)

    @pytest.mark.parametrize(
        ("body", "key"),
        [
            (para("<w:r><w:drawing/></w:r>"), "pictures"),
            (para('<w:r><w:commentReference w:id="0"/></w:r>'), "comments"),
            (para(run("Lorem", '<w:highlight w:val="yellow"/>')), "highlights"),
            (para(run("Lorem", '<w:u w:val="single"/>')), "underlined text"),
            (para(run("Lorem", '<w:color w:val="FF0000"/>')), "colored text"),
            (para("<w:hyperlink>" + run("Lorem") + "</w:hyperlink>"), "links"),
            (para("<w:r><w:tab/></w:r>"), "tabs"),
            (para("") + "<w:tbl><w:tr/></w:tbl>", "tables"),
            (para('<w:r><w:br w:type="page"/></w:r>'), "page breaks"),
            (para('<w:r><w:footnoteReference w:id="1"/></w:r>'), "footnotes"),
            (
                para(run("Lorem"), '<w:spacing w:line="240" w:lineRule="exact"/>'),
                "fixed line heights",
            ),
            (para(run("Lorem"), "<w:sectPr/>"), "section breaks"),
        ],
    )
    def test_when_file_holds_something_the_model_cannot_carry_read_docx_should_count_it(
        self, tmp_path: Path, body: str, key: str
    ) -> None:
        """When the file holds something the model cannot carry, read_docx should count it.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_docx(tmp_path / "t.docx", body)

        # Act
        document = read_docx(path)

        # Assert
        assert document.left_behind == {key: 1}

    def test_when_text_sits_inside_a_link_read_docx_should_keep_the_text(
        self, tmp_path: Path
    ) -> None:
        """When text sits inside a link, read_docx should keep the text.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_docx(
            tmp_path / "t.docx", para("<w:hyperlink>" + run("Lorem") + "</w:hyperlink>")
        )

        # Act
        runs = read_docx(path).paragraphs[0].lines[0].runs

        # Assert
        assert [r.text for r in runs] == ["Lorem"]

    def test_when_formatting_is_written_as_none_read_docx_should_not_count_it(
        self, tmp_path: Path
    ) -> None:
        """When underline, color and highlight are written as none or auto, read_docx ignores them.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        rpr = '<w:u w:val="none"/><w:color w:val="auto"/><w:highlight w:val="none"/>'
        path = make_docx(tmp_path / "t.docx", para(run("Lorem", rpr)))

        # Act
        document = read_docx(path)

        # Assert
        assert document.left_behind == {}

    @pytest.mark.parametrize("suffix", [".DOCX", ".Docx", ".docx"])
    def test_when_file_type_is_in_any_letter_case_read_docx_should_read_it(
        self, tmp_path: Path, suffix: str
    ) -> None:
        """When the file type is in any letter case, read_docx should read the file.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = tmp_path / f"Lorem{suffix}"
        shutil.copy(FIXTURES / "lorem-sample-keyed.docx", path)

        # Act
        document = read_docx(path)

        # Assert
        assert len(document.paragraphs[0].lines) == 70

    @pytest.mark.parametrize("name", ["Lorem.doc", "Lorem.txt", "Lorem"])
    def test_when_file_is_not_a_docx_read_docx_should_raise_naming_the_file(
        self, tmp_path: Path, name: str
    ) -> None:
        """When the file is not a .docx, read_docx should raise an error naming the file.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = tmp_path / name
        path.write_bytes(b"Lorem ipsum")

        # Act / Assert
        with pytest.raises(DocxError, match=re.escape(name)):
            read_docx(path)

    def test_when_zip_is_damaged_read_docx_should_raise_naming_the_file(
        self, tmp_path: Path
    ) -> None:
        """When the zip is damaged, read_docx should raise an error naming the file.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = tmp_path / "Lorem Damaged.docx"
        path.write_bytes(b"this is not a zip file")

        # Act / Assert
        with pytest.raises(DocxError, match=re.escape("Lorem Damaged.docx")):
            read_docx(path)

    def test_when_document_part_is_missing_read_docx_should_raise_naming_the_file(
        self, tmp_path: Path
    ) -> None:
        """When the zip has no word/document.xml, read_docx should raise naming the file.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = tmp_path / "Lorem Empty.docx"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("readme.txt", "Lorem")

        # Act / Assert
        with pytest.raises(DocxError, match=re.escape("Lorem Empty.docx")):
            read_docx(path)

    def test_when_document_xml_is_damaged_read_docx_should_raise_naming_the_file(
        self, tmp_path: Path
    ) -> None:
        """When word/document.xml is not valid XML, read_docx should raise naming the file.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = tmp_path / "Lorem Broken.docx"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml", "<w:document")

        # Act / Assert
        with pytest.raises(DocxError, match=re.escape("Lorem Broken.docx")):
            read_docx(path)

    def test_when_file_does_not_exist_read_docx_should_raise_naming_the_file(
        self, tmp_path: Path
    ) -> None:
        """When the file does not exist, read_docx should raise an error naming the file.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = tmp_path / "Lorem Missing.docx"

        # Act / Assert
        with pytest.raises(DocxError, match=re.escape("Lorem Missing.docx")):
            read_docx(path)

    def test_when_document_xml_has_no_body_read_docx_should_raise_naming_the_file(
        self, tmp_path: Path
    ) -> None:
        """When word/document.xml has no body, read_docx should raise naming the file.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = tmp_path / "Lorem Bodiless.docx"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml", f"<w:document {NAMESPACE}/>")

        # Act / Assert
        with pytest.raises(DocxError, match=re.escape("Lorem Bodiless.docx")):
            read_docx(path)
```

- [ ] **Step 5: Run the tests and see them fail**

```bash
uv run pytest tests/unit/test_docx_io.py -q
```

Expected: a collection error, `ModuleNotFoundError: No module named 'songsheets.docx_io'`, and no tests run.

- [ ] **Step 6: Write `src/songsheets/docx_io.py` (the model and the reader)**

```python
"""Read house-format Word chord charts into paragraphs, lines and formatted runs.

A house chart is one paragraph whose lines end in manual line breaks, with every format set
directly on the runs. This module keeps exactly what the house format uses (font, size, bold,
italic, superscript, the format of each line break, column breaks, page setup, the packet
footer) and counts what it cannot carry. It imports nothing else from the package.
"""

import io
import posixpath
import zipfile
import zlib
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
_PACKAGE_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_OFF_VALUES = ("0", "false", "off")
_BUILT_IN_SIZE = 10.0  # Word's size when a file names none anywhere
_FALLBACK_FONT = "Calibri"  # a run whose font comes from a theme we do not read


class DocxError(ValueError):
    """A Word file cannot be read, or a document cannot be written as one."""


@dataclass(frozen=True)
class Run:
    """A stretch of text with one format. ``size`` is in points and always resolved."""

    text: str
    size: float
    bold: bool = False
    italic: bool = False
    superscript: bool = False
    font: str = "Arial"


@dataclass(frozen=True)
class Line:
    """One line of a paragraph and the format of the break (or paragraph mark) that ends it.

    An empty line is as tall as its break, so the break's size is kept.
    """

    runs: tuple[Run, ...]
    break_size: float
    break_bold: bool = False
    break_italic: bool = False


@dataclass(frozen=True)
class Paragraph:
    """Lines ended by manual breaks; the last line is ended by the paragraph mark.

    A column break is only ever the first thing in a paragraph, because LibreOffice ignores
    one in the middle. ``spacing_after`` and ``line_spacing`` are twentieths of a point (a
    ``line_spacing`` of 240 is single); ``None`` means the file sets none.
    """

    lines: tuple[Line, ...]
    column_break_before: bool = False
    spacing_after: int | None = None
    line_spacing: int | None = None


@dataclass(frozen=True)
class PageSetup:
    """Page size, margins and columns in twentieths of a point (the house format by default)."""

    page_width: int = 12240
    page_height: int = 15840
    margin_top: int = 432
    margin_bottom: int = 288
    margin_left: int = 288
    margin_right: int = 288
    columns: int = 2
    column_gap: int = 144
    header_distance: int = 720
    footer_distance: int = 720


@dataclass(frozen=True)
class Footer:
    """The packet footer: text centered, the page number right-aligned (rules 1.5 item 4).

    ``page_number_size`` is ``None`` for a footer with no page number.
    """

    center: tuple[Run, ...]
    page_number_size: float | None


@dataclass(frozen=True)
class Document:
    """A whole file. ``left_behind`` counts what the file holds that this model cannot carry.

    ``left_behind`` is information about the file that was read, so it is left out of
    equality: a document and the document read back from its bytes compare equal.
    """

    paragraphs: tuple[Paragraph, ...]
    page: PageSetup
    footer: Footer | None = None
    default_size: float = 11.0
    left_behind: dict[str, int] = field(default_factory=dict, compare=False)


@dataclass(frozen=True)
class _Format:
    """The resolved format of one run element."""

    size: float
    bold: bool
    italic: bool
    superscript: bool
    font: str


@dataclass
class _Context:
    """What reading needs from the whole file: its defaults and the running left-behind counts."""

    default_size: float
    default_font: str
    left: Counter[str] = field(default_factory=Counter)

    def format_of(self, rpr: ET.Element | None, *, count: bool) -> _Format:
        """Resolve a run's properties; ``count`` also tallies formatting that cannot be kept."""
        half = _int_attr(rpr.find(_W + "sz"), "val") if rpr is not None else None
        fonts = rpr.find(_W + "rFonts") if rpr is not None else None
        font = (fonts.get(_W + "ascii") or fonts.get(_W + "hAnsi")) if fonts is not None else None
        vert = rpr.find(_W + "vertAlign") if rpr is not None else None
        if count and rpr is not None:
            self._count_unsupported(rpr)
        return _Format(
            size=half / 2 if half else self.default_size,
            bold=_is_on(rpr, "b"),
            italic=_is_on(rpr, "i"),
            superscript=vert is not None and vert.get(_W + "val") == "superscript",
            font=font or self.default_font,
        )

    def _count_unsupported(self, rpr: ET.Element) -> None:
        """Tally underline, color and highlight, which the house format never uses."""
        underline = rpr.find(_W + "u")
        if underline is not None and underline.get(_W + "val", "single") != "none":
            self.left["underlined text"] += 1
        color = rpr.find(_W + "color")
        if color is not None and color.get(_W + "val") not in (None, "auto", "000000"):
            self.left["colored text"] += 1
        highlight = rpr.find(_W + "highlight")
        if highlight is not None and highlight.get(_W + "val") != "none":
            self.left["highlights"] += 1


def _int_attr(element: ET.Element | None, name: str) -> int | None:
    """Read a ``w:`` attribute as a whole number, or ``None`` if absent or not a number."""
    if element is None:
        return None
    try:
        return int(element.get(_W + name) or "")
    except ValueError:
        return None


def _number(element: ET.Element | None, name: str, default: int) -> int:
    """Read a ``w:`` attribute as a whole number, or return ``default``."""
    value = _int_attr(element, name)
    return default if value is None else value


def _is_on(rpr: ET.Element | None, tag: str) -> bool:
    """Whether a toggle such as bold is on in these run properties."""
    element = rpr.find(_W + tag) if rpr is not None else None
    return element is not None and element.get(_W + "val") not in _OFF_VALUES


def _iter_runs(parent: ET.Element) -> Iterator[ET.Element]:
    """Yield every run under a paragraph, including those inside links, in document order."""
    for child in parent:
        if child.tag == _W + "r":
            yield child
        elif child.tag != _W + "pPr":
            yield from _iter_runs(child)


def _font_name(fonts: ET.Element | None) -> str | None:
    """Return the font a fonts element names for ordinary letters (a fallback for a theme font)."""
    if fonts is None:
        return None
    named = fonts.get(_W + "ascii") or fonts.get(_W + "hAnsi")
    if named:
        return named
    return _FALLBACK_FONT if any(key.endswith("Theme") for key in fonts.attrib) else None


def _style_defaults(styles: ET.Element | None) -> tuple[float, str]:
    """Return the size and font text gets when it names none: defaults, then Normal's."""
    size, font = _BUILT_IN_SIZE, _FALLBACK_FONT
    if styles is None:
        return size, font
    defaults = styles.find(f"{_W}docDefaults/{_W}rPrDefault/{_W}rPr")
    sources = [] if defaults is None else [defaults]
    for style in styles.iter(_W + "style"):
        if style.get(_W + "type") == "paragraph" and style.get(_W + "default") == "1":
            normal = style.find(_W + "rPr")
            if normal is not None:
                sources.append(normal)
    for rpr in sources:
        half = _int_attr(rpr.find(_W + "sz"), "val")
        if half:
            size = half / 2
        font = _font_name(rpr.find(_W + "rFonts")) or font
    return size, font


class _ParagraphReader:
    """Builds the paragraphs held by one ``w:p`` element (several if it holds column breaks)."""

    def __init__(self, context: _Context, spacing_after: int | None, line_spacing: int | None):
        self._context = context
        self._spacing = (spacing_after, line_spacing)
        self.paragraphs: list[Paragraph] = []
        self._lines: list[Line] = []
        self._runs: list[Run] = []
        self._column_first = False

    def add_text(self, text: str, fmt: _Format) -> None:
        """Add text to the current line."""
        if text:
            self._runs.append(Run(text, fmt.size, fmt.bold, fmt.italic, fmt.superscript, fmt.font))

    def end_line(self, fmt: _Format) -> None:
        """End the current line with a break of the given format."""
        self._lines.append(Line(tuple(self._runs), fmt.size, fmt.bold, fmt.italic))
        self._runs = []

    def column_break(self, fmt: _Format) -> None:
        """Start a new column here: a break at the very start, or a split of the paragraph."""
        if not self._lines and not self._runs:
            self._column_first = True
            return
        self.end_line(fmt)
        self._finish()
        self._column_first = True

    def finish(self, mark: _Format) -> None:
        """End the paragraph: its last line is ended by the paragraph mark."""
        self.end_line(mark)
        self._finish()

    def _finish(self) -> None:
        """Store the lines collected so far as one paragraph."""
        after, line = self._spacing
        self.paragraphs.append(Paragraph(tuple(self._lines), self._column_first, after, line))
        self._lines = []
        self._column_first = False


def _read_run(run: ET.Element, reader: _ParagraphReader, context: _Context) -> None:
    """Feed one run's text, breaks and unsupported content to the paragraph reader."""
    fmt = context.format_of(run.find(_W + "rPr"), count=True)
    text = ""
    for child in run:
        tag = child.tag
        if tag == _W + "t":
            text += child.text or ""
        elif tag in (_W + "br", _W + "cr"):
            kind = child.get(_W + "type", "textWrapping") if tag == _W + "br" else "textWrapping"
            if kind == "page":
                context.left["page breaks"] += 1
                continue
            reader.add_text(text, fmt)
            text = ""
            if kind == "column":
                reader.column_break(fmt)
            else:
                reader.end_line(fmt)
        elif tag == _W + "tab":
            context.left["tabs"] += 1
        elif tag in (_W + "drawing", _W + "pict", _W + "object", _MC + "AlternateContent"):
            context.left["pictures"] += 1
        elif tag == _W + "commentReference":
            context.left["comments"] += 1
        elif tag == _W + "footnoteReference":
            context.left["footnotes"] += 1
    reader.add_text(text, fmt)


def _read_paragraph(paragraph: ET.Element, context: _Context) -> list[Paragraph]:
    """Read one ``w:p`` into paragraphs, resolving every size against the file's default."""
    ppr = paragraph.find(_W + "pPr")
    spacing = ppr.find(_W + "spacing") if ppr is not None else None
    line_spacing = _int_attr(spacing, "line")
    if spacing is not None and spacing.get(_W + "lineRule", "auto") != "auto":
        context.left["fixed line heights"] += 1
        line_spacing = None
    if ppr is not None and ppr.find(_W + "sectPr") is not None:
        context.left["section breaks"] += 1
    for _ in paragraph.iter(_W + "hyperlink"):
        context.left["links"] += 1
    reader = _ParagraphReader(context, _int_attr(spacing, "after"), line_spacing)
    for run in _iter_runs(paragraph):
        _read_run(run, reader, context)
    mark = ppr.find(_W + "rPr") if ppr is not None else None
    reader.finish(context.format_of(mark, count=False))
    return reader.paragraphs


def _read_page(sect: ET.Element | None) -> PageSetup:
    """Read the page setup from the body's section properties (Word's defaults if absent)."""
    if sect is None:
        return PageSetup()
    size, margin, cols = sect.find(_W + "pgSz"), sect.find(_W + "pgMar"), sect.find(_W + "cols")
    return PageSetup(
        page_width=_number(size, "w", 12240),
        page_height=_number(size, "h", 15840),
        margin_top=_number(margin, "top", 1440),
        margin_bottom=_number(margin, "bottom", 1440),
        margin_left=_number(margin, "left", 1440),
        margin_right=_number(margin, "right", 1440),
        columns=_number(cols, "num", 1),
        column_gap=_number(cols, "space", 720),
        header_distance=_number(margin, "header", 720),
        footer_distance=_number(margin, "footer", 720),
    )


def _read_footer(footer: ET.Element, context: _Context) -> Footer | None:
    """Read a packet footer: text between the first and second tab, and a page number field."""
    paragraph = footer.find(_W + "p")
    if paragraph is None:
        return None
    pieces: dict[int, list[Run]] = {}
    tabs, depth = 0, 0
    page_size: float | None = None
    for run in _iter_runs(paragraph):
        fmt = context.format_of(run.find(_W + "rPr"), count=False)
        in_field = depth > 0
        for child in run:
            if child.tag == _W + "fldChar":
                in_field = True
                kind = child.get(_W + "fldCharType")
                depth += 1 if kind == "begin" else -1 if kind == "end" else 0
            elif child.tag == _W + "instrText":
                in_field = True
            elif child.tag == _W + "tab":
                tabs += 1
            elif child.tag == _W + "t" and child.text and not in_field:
                pieces.setdefault(tabs, []).append(
                    Run(child.text, fmt.size, fmt.bold, fmt.italic, fmt.superscript, fmt.font)
                )
        if in_field and page_size is None:
            page_size = fmt.size
    center = tuple(pieces.get(1 if tabs else 0, []))
    return Footer(center, page_size) if center or page_size is not None else None


def _parse_part(archive: zipfile.ZipFile, part: str, name: str) -> ET.Element:
    """Read one XML part of the file, or raise a ``DocxError`` naming the file."""
    try:
        data = archive.read(part)
    except KeyError:
        raise DocxError(f"{name}: the file has no {part}, so it is not a Word document") from None
    try:
        return ET.fromstring(data)
    except ET.ParseError as error:
        raise DocxError(f"{name}: {part} is damaged ({error})") from error


def _footer_part(archive: zipfile.ZipFile, sect: ET.Element | None, name: str) -> ET.Element | None:
    """Find the default footer of the section through the document's relationships."""
    if sect is None or "word/_rels/document.xml.rels" not in archive.namelist():
        return None
    refs = [
        r
        for r in sect.findall(_W + "footerReference")
        if r.get(_W + "type", "default") == "default"
    ]
    if not refs:
        return None
    rels = _parse_part(archive, "word/_rels/document.xml.rels", name)
    for rel in rels.findall(_PACKAGE_REL + "Relationship"):
        if rel.get("Id") == refs[0].get(_R + "id"):
            target = rel.get("Target", "")
            part = target.lstrip("/") if target.startswith("/") else posixpath.join("word", target)
            return _parse_part(archive, posixpath.normpath(part), name)
    return None


def from_bytes(data: bytes, name: str = "document") -> Document:
    """Read a Word document held in memory; ``name`` is what an error message calls it."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return _read_archive(archive, name)
    except (zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError, EOFError) as error:
        raise DocxError(f"{name}: not a readable Word file ({error})") from error


def _read_archive(archive: zipfile.ZipFile, name: str) -> Document:
    """Read the parts of an opened .docx into a ``Document``."""
    names = archive.namelist()
    styles = _parse_part(archive, "word/styles.xml", name) if "word/styles.xml" in names else None
    default_size, default_font = _style_defaults(styles)
    context = _Context(default_size, default_font)
    body = _parse_part(archive, "word/document.xml", name).find(_W + "body")
    if body is None:
        raise DocxError(f"{name}: word/document.xml has no body")
    paragraphs: list[Paragraph] = []
    sect: ET.Element | None = None
    for child in body:
        if child.tag == _W + "p":
            paragraphs.extend(_read_paragraph(child, context))
        elif child.tag == _W + "tbl":
            context.left["tables"] += 1
        elif child.tag == _W + "sectPr":
            sect = child
    footer_root = _footer_part(archive, sect, name)
    return Document(
        paragraphs=tuple(paragraphs),
        page=_read_page(sect),
        footer=_read_footer(footer_root, context) if footer_root is not None else None,
        default_size=default_size,
        left_behind=dict(context.left),
    )


def read_docx(path: Path) -> Document:
    """Read a .docx file; any letter case of the file type is accepted."""
    if path.suffix.lower() != ".docx":
        raise DocxError(f"{path}: not a .docx file")
    try:
        data = path.read_bytes()
    except OSError as error:
        raise DocxError(f"{path}: cannot be read ({error})") from error
    return from_bytes(data, str(path))
```

- [ ] **Step 7: Run the tests and see them pass**

```bash
uv run pytest tests/unit/test_docx_io.py -q
```

Expected: `45 passed`.

- [ ] **Step 8: Run the static checks**

```bash
uv run ruff format --check src tests
```

```bash
uv run ruff check src tests
```

```bash
uv run mypy src tests
```

Expected: `N files already formatted`, `All checks passed!`, and `Success: no issues found`. Fix anything they report before committing.

- [ ] **Before this commit: take `docx_io` off `NOT_YET_WRITTEN`**

`src/songsheets/docx_io.py` now exists, so the fitness test of Task 1 fails until its name is
removed from the set of modules not yet written. In `tests/fitness/import_rules.py`, change
the `NOT_YET_WRITTEN` assignment so it reads:

```python
NOT_YET_WRITTEN: frozenset[str] = frozenset()
```

Run: `uv run ruff format tests/fitness/import_rules.py` and then
`uv run pytest tests/fitness -q --no-testmon`
Expected: PASS, with `docx_io`'s imports now checked. Stage it with this task's
other files before committing: `git add tests/fitness/import_rules.py`.

- [ ] **Step 9: Commit**

```bash
git add src/songsheets/docx_io.py tests/unit/test_docx_io.py
```

```bash
git commit -m "feat(docx_io): read .docx files into paragraphs, lines and formatted runs"
```

---

### Task 13: `to_bytes`, round trips, `split_paragraph` and `normalize_blank_lines`

**Files:**
- Modify: `src/songsheets/docx_io.py`
- Modify: `tests/unit/test_docx_io.py`
- Test: `tests/unit/test_docx_io.py`

**Interfaces:**
- Consumes (from Task 12, same module): `Document`, `Paragraph`, `Line`, `Run`, `PageSetup`, `Footer`, `DocxError`, `read_docx`, `from_bytes`; the four fixtures in `tests/fixtures/`.
- Produces (in `songsheets.docx_io`):
  - `def to_bytes(document: Document) -> bytes`: a complete minimal `.docx` (content types, relationships, `document.xml`, `styles.xml`, `settings.xml`, and `footer1.xml` when `document.footer` is set). The same document always gives the same bytes (fixed zip dates). It raises `DocxError` for run text holding a control character (`\n`, `\t`, `\f` and the rest below U+0020, which XML cannot hold), for a size that is not a positive whole number of half-points, and for a paragraph with no lines. **Nothing in this module writes to a path**: the file-safety layer of a later plan does every write; the tests write `to_bytes` output under `tmp_path` themselves.
  - `def split_paragraph(paragraph: Paragraph, line_index: int) -> tuple[Paragraph, Paragraph]`: lines before `line_index` stay in the first paragraph; the rest go to a second paragraph with `column_break_before=True`; both keep the spacing. `line_index` must be at least 1 and less than the line count, else `ValueError`.
  - `def normalize_blank_lines(paragraph: Paragraph) -> Paragraph`: leading and trailing blank lines removed, a run of three or more becomes its first line, one or two in a row kept. A line is blank when its text is empty or only spaces. The paragraph's last line is its paragraph mark (Task 12 model notes): a blank last line stays, and is not counted in the blank run before it.
- Writing notes: every run is written with direct formatting (font, bold, italic, size, superscript) and `xml:space="preserve"`; each line's break is its own run carrying the break's format; the paragraph mark's format is the last line's break; the footer is one paragraph with a center tab at half the text width, a right tab at the full text width, the centered runs, and a `PAGE` field in `page_number_size`. `styles.xml` holds `default_size` as the document default and a Normal style with no spacing, so a `spacing_after` or `line_spacing` of `None` writes nothing and means 0 pt after, single spacing.

- [ ] **Step 1: Make sure `hypothesis` is installed**

```bash
uv run python -c "import hypothesis"
```

Expected: no output. If it prints `ModuleNotFoundError`, run `uv add --dev hypothesis` and re-run the line above.

- [ ] **Step 2: Write the failing tests for `to_bytes` and the round trips**

In `tests/unit/test_docx_io.py`, replace the whole import block at the top of the file (from `import re` through the `from songsheets.docx_io import ...` line) with:

```python
import io
import re
import shutil
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from songsheets.docx_io import (
    Document,
    DocxError,
    Footer,
    Line,
    PageSetup,
    Paragraph,
    Run,
    from_bytes,
    read_docx,
    to_bytes,
)
```

Then append the following to the end of the file (after the last test of `TestReadDocx`). `rewrite_part` is a helper for the two `TestFromBytes` tests that need a changed copy of a file:

```python
def make_line(text: str = "", size: float = 12.0, break_size: float = 12.0) -> Line:
    """Make a line holding one run of ``text`` (no run if empty) and a break of ``break_size``."""
    return Line((Run(text, size),) if text else (), break_size)


def make_document(*paragraphs: Paragraph, page: PageSetup | None = None) -> Document:
    """Make a document of the given paragraphs, on the house page unless ``page`` is given."""
    return Document(paragraphs, page or PageSetup())


def single(*lines: Line) -> Paragraph:
    """Make one paragraph of the given lines."""
    return Paragraph(tuple(lines))


def rewrite_part(data: bytes, part: str, text: str) -> bytes:
    """Copy a .docx held in ``data``, replacing the text of one part."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, "w") as target:
        for item in source.namelist():
            target.writestr(item, text if item == part else source.read(item))
    return out.getvalue()


class TestToBytes:
    """Tests for writing a document as .docx bytes."""

    @pytest.mark.parametrize("sample", ["numbers", "keyed", "lyrics", "congregation"])
    def test_when_a_lorem_sample_is_written_and_read_again_to_bytes_should_keep_it_equal(
        self, sample: str
    ) -> None:
        """When a Lorem sample is written and read again, to_bytes should keep it equal.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        original = read_docx(FIXTURES / f"lorem-sample-{sample}.docx")

        # Act
        again = from_bytes(to_bytes(original))

        # Assert
        assert again == original

    def test_when_the_bytes_are_saved_to_a_file_to_bytes_should_give_a_file_read_docx_reads(
        self, tmp_path: Path
    ) -> None:
        """When the bytes are saved to a file, to_bytes should give a file read_docx reads.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        original = read_docx(FIXTURES / "lorem-sample-numbers.docx")
        path = tmp_path / "Lorem Round Trip.docx"

        # Act
        path.write_bytes(to_bytes(original))

        # Assert
        assert read_docx(path) == original

    def test_when_a_run_is_bold_italic_superscript_symbol_to_bytes_should_keep_all(self) -> None:
        """When a run is bold, italic, superscript and Segoe UI Symbol, to_bytes should keep all.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        flat = Run(FLAT, 11.5, bold=True, italic=True, superscript=True, font="Segoe UI Symbol")
        document = make_document(single(Line((Run("G", 12.0), flat), break_size=7.5)))

        # Act
        again = from_bytes(to_bytes(document))

        # Assert
        assert again == document

    def test_when_text_holds_xml_characters_and_edge_spaces_to_bytes_should_keep_them(self) -> None:
        """When text holds XML characters and edge spaces, to_bytes should keep them exactly.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        texts = ['  G   & <C> "q" \'s  ', "      ", FLAT + chr(0x2019) + chr(0x00A9) + " x ", "]]>"]
        document = make_document(single(Line(tuple(Run(t, 12.0) for t in texts), 12.0)))

        # Act
        again = from_bytes(to_bytes(document))

        # Assert
        assert again == document

    def test_when_a_font_name_holds_a_quote_to_bytes_should_keep_it(self) -> None:
        """When a font name holds a quote, to_bytes should write it so it reads back unchanged.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        document = make_document(single(Line((Run("G", 12.0, font='Lorem "Ipsum" & Co'),), 12.0)))

        # Act
        again = from_bytes(to_bytes(document))

        # Assert
        assert again == document

    def test_when_a_paragraph_starts_with_a_column_break_to_bytes_should_keep_the_break(
        self,
    ) -> None:
        """When paragraphs start with column breaks, to_bytes should keep the breaks.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        first = single(make_line("Lorem"), make_line())
        second = replace(first, column_break_before=True)
        document = make_document(first, second, second)

        # Act
        again = from_bytes(to_bytes(document))

        # Assert
        assert [p.column_break_before for p in again.paragraphs] == [False, True, True]
        assert again == document

    @pytest.mark.parametrize(
        ("spacing_after", "line_spacing"), [(None, None), (0, 240), (120, None), (None, 276)]
    )
    def test_when_a_paragraph_sets_spacing_to_bytes_should_keep_it(
        self, spacing_after: int | None, line_spacing: int | None
    ) -> None:
        """When a paragraph sets its spacing, to_bytes should keep it.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        paragraph = Paragraph((make_line("Lorem"),), False, spacing_after, line_spacing)

        # Act
        again = from_bytes(to_bytes(make_document(paragraph)))

        # Assert
        assert again.paragraphs == (paragraph,)

    @pytest.mark.parametrize(
        "footer",
        [
            Footer((Run("CCLI License # 00000", 6.0),), 12.0),
            Footer((Run("CCLI License # 00000", 6.0), Run(" & Co", 6.0, bold=True)), None),
            Footer((), 12.0),
        ],
    )
    def test_when_the_document_has_a_packet_footer_to_bytes_should_keep_page_and_footer(
        self, footer: Footer
    ) -> None:
        """When the document has a packet footer and page setup, to_bytes should keep both.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        page = PageSetup(margin_top=432, margin_bottom=720, margin_left=288, margin_right=288)
        document = Document((single(make_line("Lorem")),), page, footer, default_size=12.0)

        # Act
        again = from_bytes(to_bytes(document))

        # Assert
        assert again.page == page
        assert again.footer == footer
        assert again == document

    def test_when_the_document_has_no_footer_to_bytes_should_write_no_footer_part(self) -> None:
        """When the document has no footer, to_bytes should write no footer part.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        document = make_document(single(make_line("Lorem")))

        # Act
        data = to_bytes(document)

        # Assert
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            assert "word/footer1.xml" not in archive.namelist()
        assert from_bytes(data).footer is None

    def test_when_the_default_size_is_12_to_bytes_should_write_it_to_styles(self) -> None:
        """When the default size is 12, to_bytes should write it so the file reads back as 12.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        document = Document((single(make_line("Lorem")),), PageSetup(), default_size=12.0)

        # Act
        again = from_bytes(to_bytes(document))

        # Assert
        assert again.default_size == 12.0

    def test_when_the_same_document_is_written_twice_to_bytes_should_give_the_same_bytes(
        self,
    ) -> None:
        """When the same document is written twice, to_bytes should give the same bytes.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        document = read_docx(FIXTURES / "lorem-sample-keyed.docx")

        # Act
        first, second = to_bytes(document), to_bytes(document)

        # Assert
        assert first == second

    def test_when_the_document_has_left_behind_counts_to_bytes_should_not_write_them(self) -> None:
        """When the document has left-behind counts, to_bytes should not write them.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        document = Document(
            (single(make_line("Lorem")),), PageSetup(), left_behind={"pictures": 2, "tabs": 1}
        )

        # Act
        again = from_bytes(to_bytes(document))

        # Assert
        assert again.left_behind == {}
        assert again == document

    @pytest.mark.parametrize("text", ["Lorem\nIpsum", "Lorem\tIpsum", "Lorem\fIpsum", "\x00"])
    def test_when_run_text_holds_a_control_character_to_bytes_should_raise(self, text: str) -> None:
        """When run text holds a control character, to_bytes should raise a DocxError.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        document = make_document(single(Line((Run(text, 12.0),), 12.0)))

        # Act / Assert
        with pytest.raises(DocxError, match="control character"):
            to_bytes(document)

    @pytest.mark.parametrize("size", [10.3, 0.0, -1.0, 0.2])
    def test_when_a_size_is_not_a_whole_half_point_to_bytes_should_raise(self, size: float) -> None:
        """When a size is not a positive whole number of half-points, to_bytes should raise.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        document = make_document(single(Line((Run("Lorem", size),), 12.0)))

        # Act / Assert
        with pytest.raises(DocxError, match="half-points"):
            to_bytes(document)

    def test_when_a_paragraph_has_no_lines_to_bytes_should_raise(self) -> None:
        """When a paragraph has no lines, to_bytes should raise a DocxError.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        document = make_document(Paragraph(()))

        # Act / Assert
        with pytest.raises(DocxError, match="at least one line"):
            to_bytes(document)

    @given(text=st.text(alphabet=st.characters(exclude_categories=("Cc", "Cs", "Cn")), min_size=1))
    def test_when_run_text_is_any_text_to_bytes_should_read_back_the_same_text(
        self, text: str
    ) -> None:
        """When run text is any text without control characters, to_bytes should keep it.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        document = make_document(single(Line((Run(text, 12.0),), 12.0)))

        # Act
        again = from_bytes(to_bytes(document))

        # Assert
        assert again == document

    def test_when_a_run_has_no_text_to_bytes_should_write_nothing_for_it(self) -> None:
        """When a run has no text, to_bytes should write nothing for it.

        Function under test: :func:`songsheets.docx_io.to_bytes`
        """
        # Arrange
        document = make_document(single(Line((Run("", 12.0), Run("Lorem", 12.0)), 12.0)))

        # Act
        runs = from_bytes(to_bytes(document)).paragraphs[0].lines[0].runs

        # Assert
        assert runs == (Run("Lorem", 12.0),)


class TestFromBytes:
    """Tests for reading a document held in memory."""

    def test_when_the_bytes_are_not_a_zip_from_bytes_should_raise_naming_the_document(self) -> None:
        """When the bytes are not a zip, from_bytes should raise an error naming the document.

        Function under test: :func:`songsheets.docx_io.from_bytes`
        """
        # Arrange / Act / Assert
        with pytest.raises(DocxError, match="Lorem Memory"):
            from_bytes(b"not a zip", "Lorem Memory")

    def test_when_the_footer_is_named_by_an_absolute_target_from_bytes_should_find_it(self) -> None:
        """When the footer relationship has an absolute target, from_bytes should find the footer.

        Function under test: :func:`songsheets.docx_io.from_bytes`
        """
        # Arrange
        footer = Footer((Run("Lorem", 6.0),), 12.0)
        data = to_bytes(Document((single(make_line("Lorem")),), PageSetup(), footer))
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            rels = archive.read("word/_rels/document.xml.rels").decode()
        rels = rels.replace('"footer1.xml"', '"/word/footer1.xml"')
        data = rewrite_part(data, "word/_rels/document.xml.rels", rels)

        # Act
        document = from_bytes(data)

        # Assert
        assert document.footer == footer

    def test_when_the_footer_part_is_empty_from_bytes_should_give_no_footer(self) -> None:
        """When the footer part holds no paragraph, from_bytes should give no footer.

        Function under test: :func:`songsheets.docx_io.from_bytes`
        """
        # Arrange
        footer = Footer((Run("Lorem", 6.0),), 12.0)
        data = to_bytes(Document((single(make_line("Lorem")),), PageSetup(), footer))
        data = rewrite_part(data, "word/footer1.xml", f"<w:ftr {NAMESPACE}/>")

        # Act
        document = from_bytes(data)

        # Assert
        assert document.footer is None
```

- [ ] **Step 3: Run the tests and see them fail**

```bash
uv run pytest tests/unit/test_docx_io.py -q
```

Expected: a collection error, `ImportError: cannot import name 'to_bytes' from 'songsheets.docx_io'`, and no tests run.

- [ ] **Step 4: Write `to_bytes`**

In `src/songsheets/docx_io.py`, add `import re` after `import posixpath`, and `from xml.sax.saxutils import escape` after `from xml.etree import ElementTree as ET`, so the import block reads:

```python
import io
import posixpath
import re
import zipfile
import zlib
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape
```

Then append the following to the end of the module:

```python
# ---------- writing ----------

_NAMESPACES = (
    'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
)
_XML_HEADER = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_CONTROL_CHARACTERS = re.compile("[\x00-\x1f]")
_ZIP_DATE = (1980, 1, 1, 0, 0, 0)  # a fixed date, so the same document gives the same bytes
_HOUSE_FONT = "Arial"
_NS_PACKAGE_RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
_NS_OFFICE_RELS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_WORD_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml"

_CONTENT_TYPES_HEAD = (
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" '
    'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    f'<Override PartName="/word/document.xml" ContentType="{_WORD_TYPE}.document.main+xml"/>'
    f'<Override PartName="/word/styles.xml" ContentType="{_WORD_TYPE}.styles+xml"/>'
    f'<Override PartName="/word/settings.xml" ContentType="{_WORD_TYPE}.settings+xml"/>'
)
_CONTENT_TYPES_FOOTER = (
    f'<Override PartName="/word/footer1.xml" ContentType="{_WORD_TYPE}.footer+xml"/>'
)
_ROOT_RELS = (
    f'<Relationships xmlns="{_NS_PACKAGE_RELS}">'
    f'<Relationship Id="rId1" Type="{_NS_OFFICE_RELS}/officeDocument" Target="word/document.xml"/>'
    "</Relationships>"
)
_SETTINGS = (
    f"<w:settings {_NAMESPACES}><w:compat>"
    '<w:compatSetting w:name="compatibilityMode" '
    'w:uri="http://schemas.microsoft.com/office/word" w:val="15"/>'
    "</w:compat></w:settings>"
)


def _half_points(size: float) -> int:
    """Convert points to Word's half-points, refusing a size that is not a whole half-point."""
    half = round(size * 2)
    if half < 1 or abs(half - size * 2) > 1e-9:
        raise DocxError(f"size {size} pt is not a positive number of half-points")
    return half


def _rpr(
    size: float, *, bold: bool, italic: bool, superscript: bool = False, font: str = _HOUSE_FONT
) -> str:
    """Write run properties in the order Word expects them."""
    name = escape(font, {'"': "&quot;"})
    parts = [f'<w:rFonts w:ascii="{name}" w:hAnsi="{name}" w:cs="{name}"/>']
    if bold:
        parts.append("<w:b/>")
    if italic:
        parts.append("<w:i/>")
    parts.append(f'<w:sz w:val="{_half_points(size)}"/>')
    if superscript:
        parts.append('<w:vertAlign w:val="superscript"/>')
    return f"<w:rPr>{''.join(parts)}</w:rPr>"


def _run_xml(run: Run) -> str:
    """Write one run; its text keeps every space and is escaped."""
    if _CONTROL_CHARACTERS.search(run.text):
        raise DocxError(f"run text {run.text!r} holds a control character, which XML cannot hold")
    if not run.text:
        return ""
    rpr = _rpr(
        run.size, bold=run.bold, italic=run.italic, superscript=run.superscript, font=run.font
    )
    return f'<w:r>{rpr}<w:t xml:space="preserve">{escape(run.text)}</w:t></w:r>'


def _paragraph_xml(paragraph: Paragraph) -> str:
    """Write one paragraph: a column break if asked, each line's runs then its break."""
    if not paragraph.lines:
        raise DocxError("a paragraph needs at least one line")
    attributes = ""
    if paragraph.spacing_after is not None:
        attributes += f' w:after="{paragraph.spacing_after}"'
    if paragraph.line_spacing is not None:
        attributes += f' w:line="{paragraph.line_spacing}" w:lineRule="auto"'
    spacing = f"<w:spacing{attributes}/>" if attributes else ""
    *breaking, last = paragraph.lines
    mark = _rpr(last.break_size, bold=last.break_bold, italic=last.break_italic)
    body = '<w:r><w:br w:type="column"/></w:r>' if paragraph.column_break_before else ""
    for line in breaking:
        body += "".join(_run_xml(run) for run in line.runs)
        line_break = _rpr(line.break_size, bold=line.break_bold, italic=line.break_italic)
        body += f"<w:r>{line_break}<w:br/></w:r>"
    body += "".join(_run_xml(run) for run in last.runs)
    return f"<w:p><w:pPr>{spacing}{mark}</w:pPr>{body}</w:p>"


def _section_xml(page: PageSetup, *, footer: bool) -> str:
    """Write the section properties: page size, margins, columns and the footer reference."""
    reference = '<w:footerReference w:type="default" r:id="rId3"/>' if footer else ""
    return (
        f"<w:sectPr>{reference}"
        f'<w:pgSz w:w="{page.page_width}" w:h="{page.page_height}"/>'
        f'<w:pgMar w:top="{page.margin_top}" w:right="{page.margin_right}" '
        f'w:bottom="{page.margin_bottom}" w:left="{page.margin_left}" '
        f'w:header="{page.header_distance}" w:footer="{page.footer_distance}" w:gutter="0"/>'
        f'<w:cols w:num="{page.columns}" w:space="{page.column_gap}"/>'
        "</w:sectPr>"
    )


def _footer_xml(footer: Footer, page: PageSetup) -> str:
    """Write the footer: a center tab, the centered text, a right tab, then a PAGE field."""
    width = page.page_width - page.margin_left - page.margin_right
    tabs = (
        f'<w:tabs><w:tab w:val="center" w:pos="{width // 2}"/>'
        f'<w:tab w:val="right" w:pos="{width}"/></w:tabs>'
    )
    mark_size = footer.page_number_size or (footer.center[0].size if footer.center else 12.0)
    body = "<w:r><w:tab/></w:r>" + "".join(_run_xml(run) for run in footer.center)
    if footer.page_number_size is not None:
        rpr = _rpr(footer.page_number_size, bold=False, italic=False)
        body += "<w:r><w:tab/></w:r>"
        body += f'<w:r>{rpr}<w:fldChar w:fldCharType="begin"/></w:r>'
        body += f'<w:r>{rpr}<w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
        body += f'<w:r>{rpr}<w:fldChar w:fldCharType="separate"/></w:r>'
        body += f"<w:r>{rpr}<w:t>1</w:t></w:r>"
        body += f'<w:r>{rpr}<w:fldChar w:fldCharType="end"/></w:r>'
    mark = _rpr(mark_size, bold=False, italic=False)
    spacing = '<w:spacing w:after="0" w:line="240" w:lineRule="auto"/>'
    return (
        f"{_XML_HEADER}<w:ftr {_NAMESPACES}>"
        f"<w:p><w:pPr>{tabs}{spacing}{mark}</w:pPr>{body}</w:p></w:ftr>"
    )


def _styles_xml(default_size: float) -> str:
    """Write the one style part: the default size, and Normal with no spacing."""
    half = _half_points(default_size)
    return (
        f"{_XML_HEADER}<w:styles {_NAMESPACES}><w:docDefaults><w:rPrDefault><w:rPr>"
        f'<w:rFonts w:ascii="{_HOUSE_FONT}" w:hAnsi="{_HOUSE_FONT}" w:cs="{_HOUSE_FONT}"/>'
        f'<w:sz w:val="{half}"/><w:szCs w:val="{half}"/></w:rPr></w:rPrDefault>'
        '<w:pPrDefault><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>'
        "</w:pPrDefault></w:docDefaults>"
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/>'
        "<w:qFormat/></w:style></w:styles>"
    )


def _document_rels(*, footer: bool) -> str:
    """Write the relationships from document.xml to its styles, settings and footer."""
    rels = (
        f'<Relationship Id="rId1" Type="{_NS_OFFICE_RELS}/styles" Target="styles.xml"/>'
        f'<Relationship Id="rId2" Type="{_NS_OFFICE_RELS}/settings" Target="settings.xml"/>'
    )
    if footer:
        rels += f'<Relationship Id="rId3" Type="{_NS_OFFICE_RELS}/footer" Target="footer1.xml"/>'
    return f'{_XML_HEADER}<Relationships xmlns="{_NS_PACKAGE_RELS}">{rels}</Relationships>'


def to_bytes(document: Document) -> bytes:
    """Write a complete minimal .docx that LibreOffice and Word open.

    The same document always gives the same bytes. ``left_behind`` is not written.
    """
    has_footer = document.footer is not None
    body = "".join(_paragraph_xml(paragraph) for paragraph in document.paragraphs)
    body += _section_xml(document.page, footer=has_footer)
    parts = [
        (
            "[Content_Types].xml",
            f"{_XML_HEADER}{_CONTENT_TYPES_HEAD}"
            f"{_CONTENT_TYPES_FOOTER if has_footer else ''}</Types>",
        ),
        ("_rels/.rels", f"{_XML_HEADER}{_ROOT_RELS}"),
        (
            "word/document.xml",
            f"{_XML_HEADER}<w:document {_NAMESPACES}><w:body>{body}</w:body></w:document>",
        ),
        ("word/_rels/document.xml.rels", _document_rels(footer=has_footer)),
        ("word/styles.xml", _styles_xml(document.default_size)),
        ("word/settings.xml", f"{_XML_HEADER}{_SETTINGS}"),
    ]
    if document.footer is not None:
        parts.append(("word/footer1.xml", _footer_xml(document.footer, document.page)))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, text in parts:
            info = zipfile.ZipInfo(name, date_time=_ZIP_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, text.encode("utf-8"))
    return buffer.getvalue()
```

- [ ] **Step 5: Run the tests and see them pass**

```bash
uv run pytest tests/unit/test_docx_io.py -q
```

Expected: `79 passed`. The round-trip tests read each of the four Lorem samples, write them with `to_bytes`, read the bytes again, and compare the two `Document` values for equality.

- [ ] **Step 6: Run the static checks**

```bash
uv run ruff format --check src tests
```

```bash
uv run ruff check src tests
```

```bash
uv run mypy src tests
```

Expected: formatted, `All checks passed!`, `Success: no issues found`.

- [ ] **Step 7: Commit**

```bash
git add src/songsheets/docx_io.py tests/unit/test_docx_io.py
```

```bash
git commit -m "feat(docx_io): write a document as a minimal .docx with to_bytes"
```

- [ ] **Step 8: Write the failing tests for `split_paragraph`**

In `tests/unit/test_docx_io.py`, replace the import block (the lines from `import io` through the closing `)` of the `from songsheets.docx_io import (...)` statement) with:

```python
import io
import re
import shutil
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from songsheets.docx_io import (
    Document,
    DocxError,
    Footer,
    Line,
    PageSetup,
    Paragraph,
    Run,
    from_bytes,
    read_docx,
    split_paragraph,
    to_bytes,
)
```

Then append to the end of the file:

```python
class TestSplitParagraph:
    """Tests for dividing a paragraph at a line."""

    def test_when_a_paragraph_is_divided_split_paragraph_should_start_the_second_with_a_break(
        self,
    ) -> None:
        """When a paragraph is divided, split_paragraph should start the second with a break.

        Function under test: :func:`songsheets.docx_io.split_paragraph`
        """
        # Arrange
        paragraph = Paragraph(
            (make_line("Lorem"), make_line("Ipsum"), make_line("Dolor"), make_line()),
            spacing_after=0,
            line_spacing=240,
        )

        # Act
        first, second = split_paragraph(paragraph, 2)

        # Assert
        assert first == Paragraph(paragraph.lines[:2], False, 0, 240)
        assert second == Paragraph(paragraph.lines[2:], True, 0, 240)

    def test_when_the_paragraph_already_starts_a_column_split_paragraph_should_keep_that(
        self,
    ) -> None:
        """When the paragraph already starts a column, split_paragraph should keep its break.

        Function under test: :func:`songsheets.docx_io.split_paragraph`
        """
        # Arrange
        paragraph = Paragraph((make_line("Lorem"), make_line("Ipsum")), column_break_before=True)

        # Act
        first, second = split_paragraph(paragraph, 1)

        # Assert
        assert (first.column_break_before, second.column_break_before) == (True, True)

    @pytest.mark.parametrize("line_index", [-1, 0, 3, 9])
    def test_when_the_line_is_outside_the_paragraph_split_paragraph_should_raise(
        self, line_index: int
    ) -> None:
        """When the line is the first, past the last or outside, split_paragraph should raise.

        Function under test: :func:`songsheets.docx_io.split_paragraph`
        """
        # Arrange
        paragraph = single(make_line("Lorem"), make_line("Ipsum"), make_line())

        # Act / Assert
        with pytest.raises(ValueError, match="cannot divide"):
            split_paragraph(paragraph, line_index)

    def test_when_the_parts_are_written_and_read_split_paragraph_should_give_a_leading_break(
        self,
    ) -> None:
        """When the divided parts are written and read, the second should start with a break.

        Function under test: :func:`songsheets.docx_io.split_paragraph`
        """
        # Arrange
        paragraph = single(make_line("Lorem"), make_line("Ipsum"), make_line())
        first, second = split_paragraph(paragraph, 1)

        # Act
        again = from_bytes(to_bytes(make_document(first, second)))

        # Assert
        assert [p.column_break_before for p in again.paragraphs] == [False, True]
        assert again.paragraphs == (first, second)
```

- [ ] **Step 9: Run the tests and see them fail**

```bash
uv run pytest tests/unit/test_docx_io.py -q
```

Expected: a collection error, `ImportError: cannot import name 'split_paragraph' from 'songsheets.docx_io'`.

- [ ] **Step 10: Write `split_paragraph`**

In `src/songsheets/docx_io.py`, change the line `from dataclasses import dataclass, field` to:

```python
from dataclasses import dataclass, field, replace
```

Then append to the end of the module:

```python
# ---------- editing ----------


def split_paragraph(paragraph: Paragraph, line_index: int) -> tuple[Paragraph, Paragraph]:
    """Divide a paragraph before ``line_index`` so a column break can start the second part.

    The second paragraph begins with a column break; both keep the original spacing. The line
    before the division keeps its break's format, which becomes the first paragraph's mark.
    """
    if not 0 < line_index < len(paragraph.lines):
        raise ValueError(
            f"cannot divide a paragraph of {len(paragraph.lines)} lines before line {line_index}"
        )
    first = replace(paragraph, lines=paragraph.lines[:line_index])
    second = replace(paragraph, lines=paragraph.lines[line_index:], column_break_before=True)
    return first, second
```

- [ ] **Step 11: Run the tests and see them pass**

```bash
uv run pytest tests/unit/test_docx_io.py -q
```

Expected: `86 passed`.

- [ ] **Step 12: Commit**

```bash
git add src/songsheets/docx_io.py tests/unit/test_docx_io.py
```

```bash
git commit -m "feat(docx_io): divide a paragraph at a line for a column break"
```

- [ ] **Step 13: Write the failing tests for `normalize_blank_lines`**

In `tests/unit/test_docx_io.py`, replace the import block (from `import io` through the closing `)` of the `from songsheets.docx_io import (...)` statement) with:

```python
import io
import re
import shutil
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from songsheets.docx_io import (
    Document,
    DocxError,
    Footer,
    Line,
    PageSetup,
    Paragraph,
    Run,
    from_bytes,
    normalize_blank_lines,
    read_docx,
    split_paragraph,
    to_bytes,
)
```

Then insert these two helpers after the `rewrite_part` helper (before `class TestToBytes`):

```python
def pattern_paragraph(pattern: str) -> Paragraph:
    """Make a paragraph from a pattern: ``x`` is a text line, ``-`` a blank line."""
    return single(*(make_line("Lorem" if mark == "x" else "") for mark in pattern))


def paragraph_pattern(paragraph: Paragraph) -> str:
    """Write a paragraph's lines as a pattern: ``x`` is a text line, ``-`` a blank line."""
    return "".join("x" if line.runs else "-" for line in paragraph.lines)
```

Then append to the end of the file. In the tests below a pattern such as `x---x-` reads: text line, three blank lines, text line, then the blank last line that is the paragraph mark.

```python
class TestNormalizeBlankLines:
    """Tests for removing padding blank lines."""

    @pytest.mark.parametrize(
        ("pattern", "expected"),
        [
            ("--x-", "x-"),
            ("-x", "x"),
            ("x---", "x-"),
            ("x--", "x-"),
            ("x---x-", "x-x-"),
            ("x-----x-", "x-x-"),
            ("x--x-", "x--x-"),
            ("x-x-", "x-x-"),
            ("x-x", "x-x"),
            ("---", "-"),
            ("-", "-"),
            ("x", "x"),
        ],
    )
    def test_when_a_paragraph_has_padding_normalize_blank_lines_should_remove_it(
        self, pattern: str, expected: str
    ) -> None:
        """When a paragraph has padding blank lines, normalize_blank_lines should remove it.

        Function under test: :func:`songsheets.docx_io.normalize_blank_lines`
        """
        # Arrange
        paragraph = pattern_paragraph(pattern)

        # Act
        result = normalize_blank_lines(paragraph)

        # Assert
        assert paragraph_pattern(result) == expected

    def test_when_a_run_of_blank_lines_is_cut_normalize_blank_lines_should_keep_the_first(
        self,
    ) -> None:
        """When a run of three blank lines is cut, normalize_blank_lines should keep the first.

        Function under test: :func:`songsheets.docx_io.normalize_blank_lines`
        """
        # Arrange
        paragraph = single(
            make_line("Lorem"),
            make_line(break_size=7.0),
            make_line(break_size=6.0),
            make_line(break_size=5.0),
            make_line("Ipsum"),
        )

        # Act
        result = normalize_blank_lines(paragraph)

        # Assert
        assert [line.break_size for line in result.lines] == [12.0, 7.0, 12.0]

    def test_when_a_line_holds_only_spaces_normalize_blank_lines_should_treat_it_as_blank(
        self,
    ) -> None:
        """When a line holds only spaces, normalize_blank_lines should treat it as blank.

        Function under test: :func:`songsheets.docx_io.normalize_blank_lines`
        """
        # Arrange
        paragraph = single(
            make_line("   "), make_line("Lorem"), make_line("  "), make_line("Ipsum"), make_line()
        )

        # Act
        result = normalize_blank_lines(paragraph)

        # Assert
        assert [line.runs[0].text if line.runs else "" for line in result.lines] == [
            "Lorem",
            "  ",
            "Ipsum",
            "",
        ]

    def test_when_a_paragraph_is_cleaned_normalize_blank_lines_should_keep_its_settings(
        self,
    ) -> None:
        """When a paragraph is cleaned, normalize_blank_lines should keep its break and spacing.

        Function under test: :func:`songsheets.docx_io.normalize_blank_lines`
        """
        # Arrange
        paragraph = Paragraph(
            (make_line(), make_line("Lorem"), make_line()), True, spacing_after=0, line_spacing=240
        )

        # Act
        result = normalize_blank_lines(paragraph)

        # Assert
        assert (result.column_break_before, result.spacing_after, result.line_spacing) == (
            True,
            0,
            240,
        )
```

- [ ] **Step 14: Run the tests and see them fail**

```bash
uv run pytest tests/unit/test_docx_io.py -q
```

Expected: a collection error, `ImportError: cannot import name 'normalize_blank_lines' from 'songsheets.docx_io'`.

- [ ] **Step 15: Write `normalize_blank_lines`**

Append to the end of `src/songsheets/docx_io.py`:

```python
def _is_blank(line: Line) -> bool:
    """Whether a line has no text beyond spaces."""
    return not "".join(run.text for run in line.runs).strip()


def normalize_blank_lines(paragraph: Paragraph) -> Paragraph:
    """Remove padding blank lines: at the edges, and a run of three or more becomes one.

    One or two blank lines in a row are kept. The last line of a paragraph is its paragraph
    mark, so a blank last line stays and is not counted among the blank lines before it.
    """
    lines = paragraph.lines
    mark = lines[-1:] if lines and _is_blank(lines[-1]) else ()
    body = lines[: len(lines) - len(mark)]
    kept: list[Line] = []
    pending: list[Line] = []
    for line in body:
        if _is_blank(line):
            pending.append(line)
            continue
        if kept:
            kept.extend(pending[:1] if len(pending) >= 3 else pending)
        pending = []
        kept.append(line)
    return replace(paragraph, lines=(*kept, *mark))
```

- [ ] **Step 16: Run the tests and the static checks**

```bash
uv run pytest tests/unit/test_docx_io.py -q
```

Expected: `101 passed`.

```bash
uv run ruff format --check src tests
```

```bash
uv run ruff check src tests
```

```bash
uv run mypy src tests
```

Expected: formatted, `All checks passed!`, `Success: no issues found`.

- [ ] **Step 17: Commit**

```bash
git add src/songsheets/docx_io.py tests/unit/test_docx_io.py
```

```bash
git commit -m "feat(docx_io): remove padding blank lines from a paragraph"
```

- [ ] **Step 18: Open `to_bytes` output in LibreOffice (one-time check, nothing to commit)**

The round trip proves our reader accepts our writer; this step proves a real word processor accepts it. The script writes two documents to a temporary folder, converts each to PDF with LibreOffice in its own temporary profile, kills the whole process tree if it runs past 2 minutes, and counts the PDF pages. It writes nothing into the repository. The `short` chart has 10 lines, so three of them fit in one column; with column breaks they take column one, column two and page two.

```bash
uv run python - <<'PY'
import re
import subprocess
import tempfile
from dataclasses import replace
from pathlib import Path

from songsheets.docx_io import Document, Footer, PageSetup, Run, read_docx, to_bytes

keyed = read_docx(Path("tests/fixtures/lorem-sample-keyed.docx"))
short = replace(keyed.paragraphs[0], lines=keyed.paragraphs[0].lines[:10])
page = PageSetup(margin_bottom=720)
footer = Footer((Run("CCLI License # 00000", 6.0),), 12.0)
broken = replace(short, column_break_before=True)
cases = [
    ("single", keyed, 1),
    ("no-breaks", Document((short, short, short), page, footer), 1),
    ("column-breaks", Document((short, broken, broken), page, footer), 2),
]
soffice = r"C:\Program Files\LibreOffice\program\soffice.exe"
with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder)
    profile = (folder / "profile").as_uri()
    for name, document, expected in cases:
        source = folder / f"{name}.docx"
        source.write_bytes(to_bytes(document))
        command = [soffice, f"-env:UserInstallation={profile}", "--headless",
                   "--convert-to", "pdf", "--outdir", str(folder), str(source)]
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            process.communicate(timeout=120)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
            raise
        pdf = (folder / f"{name}.pdf").read_bytes()
        pages = len(re.findall(rb"/Type\s*/Page\b", pdf))
        print(name, "pages", pages, "expected", expected)
PY
```

Expected output:

```text
single pages 1 expected 1
no-breaks pages 1 expected 1
column-breaks pages 2 expected 2
```

If a count differs, or the script prints a LibreOffice error, the file is not valid: fix `to_bytes` and rerun. When it ends, no `soffice.exe` should be left running (`tasklist | grep -i soffice` prints nothing).

---

## After the last task

- [ ] **Run the whole gate once, by hand, without testmon**

```bash
uv run ruff format --check .
uv run ruff check .
uv run lint-imports
uv run mypy
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest --no-testmon -n auto -q
```

Expected: every command passes. `tests/fitness/import_rules.py` reads
`NOT_YET_WRITTEN: frozenset[str] = frozenset()`. The `local` tests need
`SONGSHEETS_RULES_DOC` set to the rules document's path; unset, they fail by design.

This plan was assembled from six separately drafted parts. Before it was committed, the code
of all thirteen tasks was joined in one scratch project and passed this same gate
(829 tests on 2026-12-06).

## Notes for the next plan

- `docx_io` writes a paragraph with no spacing set as single spacing with 0 pt after, so the
  first three Lorem samples lose the 8 pt-after they inherit from Word's default style when
  rewritten. `compose` must set spacing explicitly for the congregation lyrics sheet, which
  keeps Word's default (rules document 3.2).
- `docx_io` reads back only a footer in its own layout (two tab stops and a page field).
- In `chordpro`, a `{key}` change sets `Section.key` on the next section only; the code that
  walks a song carries the key forward.
- `placement` never reports a chord after the last word, since it has no syllable.
- Arial's bold and regular `W` have the same width, so the bold-font test uses `b`.

## Resume State

- Last task completed: none (plan written 2026-12-06, not yet started).
- Next task: Task 1.
- Caveats: the first `uv sync` is a cold run and is done by hand; `.songwords-paths` must be
  created on this machine before the pre-commit song-word check can pass (Task 2).
