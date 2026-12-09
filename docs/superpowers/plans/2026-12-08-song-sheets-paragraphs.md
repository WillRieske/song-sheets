# Song Sheets `sheets paragraphs` Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Spec:** `2026-11-21-song-sheet-tooling-design.md` (decision D18; section 4.3, the
`paragraphs` row; section 4.4, `paragraphs 4-6 @3f9a`; section 4.6, the `service-files`
row; section 12.4, the two `sheets paragraphs` rows; second-review decision 22).

**Goal:** Build `sheets paragraphs <notes file> [<paragraphs>]`, which numbers the paragraphs
of a service's notes file and prints each one's first two words and a four-digit hash, or the
one line a service description takes for a reading (`paragraphs 4-6 @3f9a`), and build the
`sheets` command line it is the first command of.

**Architecture:** A new pure module, `songsheets.notes`, holds the rules that `sheets
paragraphs` and the later `service` module must share: which paragraphs are numbered, how a
paragraph's text is normalized, the hash, and how a range such as `4-6` is read and checked.
A new `songsheets.cli` module is the `sheets` program: it builds an `argparse` parser from a
list of `Command` objects and dispatches to the one named. Each command lives in its own
module in a new `songsheets.commands` package; `commands/paragraphs.py` is the first. The
notes file is read by `notes.read_notes`: a `.docx` through the existing `docx_io.read_docx`
with a new opt-in keyword, `tab_text=" "`, so a tab inside a reading reads as a space
(`docx_io`'s default is unchanged); a `.txt` or `.md` file as UTF-8 plain text.

**Tech Stack:** Python 3.12, `uv`, the standard library only (`argparse`, `hashlib`, `re`),
pytest with hypothesis, ruff, mypy (strict), import-linter.

## Global Constraints

- **Python 3.12** through `uv`. **No runtime dependencies**: every module in this plan
  imports only the standard library and lower layers of `songsheets`, as the import-linter
  layers contract in `pyproject.toml` and `tests/fitness/test_pure_imports.py` enforce.
- **Running tests.** This machine lets one heavy test run happen at a time, so every command
  that runs tests is written
  `python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <test files> -q --no-testmon`
  (an unwrapped pytest command is blocked by a hook; `--no-testmon` makes every named test
  run, so a pass count is trustworthy). Inside a task, run only that task's test files and
  `tests/fitness`, never the whole suite; the whole suite runs once, in "After the last
  task". A wait on the machine-wide lock can be long, so run the command in
  the background when a tool call has a time limit. ruff, mypy, `lint-imports` and
  `pre-commit` commands need no wrapper.
- **No song words and no Scripture text** in any file of the repository: code, tests,
  fixtures, commit messages. Tests use Lorem Ipsum only (spec section 7.1). Never open the
  `prototype/` scripts. Notes files in tests are written by the test into its own temporary
  folder; this plan adds no fixture file.
- **The command prints structure, never text** (spec rule 7.1): a paragraph's number, at
  most its first two words, and hashes. No test or code path prints a third word.
- **No personal details** (spec section 7.1a): no user names, church names or home folder
  paths in any tracked file or commit message. Write `<Songs folder>` for the Songs folder.
- **The command reads the notes file and writes nothing**, anywhere (spec section 4.3).
- **The hash rule is fixed by spec section 4.4:** the first four hexadecimal digits of the
  SHA-256 of the named paragraphs' text, each paragraph trimmed, every run of white space
  turned into one space, the paragraphs joined by a line feed, encoded as UTF-8. A paragraph
  is one that is not empty or only white space; they are numbered from 1 in order.
- **Unit test style** is the one in `~/.claude/development-methodology.md`: a docstring
  `When ..., <function> should ....` and a `Function under test:` line, one
  `class Test<FunctionName>:` per function under test, `# Arrange` / `# Act` / `# Assert`,
  value-only variants as one parametrized test.
- **Commits**: conventional commits, `git add` and `git commit` in separate commands, no
  attribution lines. American spelling everywhere.
- **No release steps**: no task bumps the version or creates a tag.

## Scope

In this plan:

- `songsheets.notes`: reading a notes file (`.docx`, `.txt` or `.md`), numbering its
  paragraphs, the four-digit hash, reading and checking a paragraph range, and the service
  description's `paragraphs ... @....` option.
- `docx_io.read_docx(path, *, tab_text="")` and `from_bytes(..., *, tab_text="")`: an opt-in
  keyword that reads a tab in run text as `tab_text` instead of dropping it. The tab is still
  counted under `tabs` in `left_behind`, and the default (`""`) keeps today's behavior for
  every other reader (Task 1, Steps 1 to 4).
- The `sheets` command line: the `[project.scripts]` entry, `songsheets.cli` and the
  `songsheets.commands` package, built so later commands are one module and one line each.
- `sheets paragraphs <notes file>` and `sheets paragraphs <notes file> <range>`.
- The first half of the 12.4 row "`sheets paragraphs <notes file> 2-3`; the service line it
  prints, used in a service description": the command prints `paragraphs 2-3 @<hash>`.

Out of this plan:

- Reading a service description, checking a reading's hash when a service is built, and the
  second half of that 12.4 row ("`service` accepts it and uses those two paragraphs"): the
  sibling `service` plan. This plan gives it the functions to do so (see "For sibling
  plans").
- Every other command of section 4.3 (`import`, `build`, `catalog`, `service`, `check`,
  `meta`).
- The `service-files` skill (section 4.6), which runs `sheets paragraphs` and copies from its
  output. Skills are build step 9. This plan fixes the output it will copy from.
- Notes files of any kind other than `.docx`, `.txt` and `.md` (`.doc`, `.rtf`, `.odt`):
  `read_notes` refuses them with an error naming the kinds it reads.

## Dependencies

This plan assumes only what is on `main` today: `songsheets.docx_io` (`read_docx`,
`from_bytes`, `DocxError`, `Document`, `Paragraph`, `Line`, `Run`, `PageSetup`) and the test
helpers in `tests/docx_helpers.py` (`write_docx`, `word_part`). It needs nothing from the
other wave-1 plans. It edits `src/songsheets/docx_io.py` and `tests/unit/test_docx_io.py`
(Task 1, Steps 1 to 4), adding one keyword whose default keeps every existing caller's
result unchanged.

## For sibling plans

Six other plans for wave 1 are being written at the same time (`files`, `render`, `compose`,
`importers`, `service`, the rule checker), and may be carried out in parallel worktrees.

- **The `sheets` entry point.** This plan creates `[project.scripts] sheets`, `songsheets.cli`
  and the `songsheets.commands` package (Task 3). The rule checker plan (`sheets check`) may
  also need the entry point. **Whichever of the two runs second adds a subcommand instead of
  creating the entry point**: a module `src/songsheets/commands/<name>.py` exposing
  `COMMAND = Command(...)`, one import in `cli.py` and one entry in `cli.COMMANDS`, the
  commands in alphabetical order. The rule checker plan's Task 9 Step 3b writes
  `commands/__init__.py` and `cli.py` with the same text as Task 3 here (only its import line
  and `COMMANDS` line name `check`), so Task 3 Step 3 checks for them first and keeps them.
- **The `service` plan** checks a reading with this plan's `songsheets.notes`, so
  `sheets paragraphs` and `sheets service` can never disagree. The interface it should use:
  `read_notes(path).paragraphs` for the numbered paragraphs (`read_notes` reads `.docx`,
  `.txt` and `.md`, reads a tab as a space, and raises `NotesError` naming the file for any
  file it cannot read), `pick(paragraphs, ParagraphRange(first, last))` for the texts (it
  raises `NotesError` past the end) and `reading_hash(texts)` to compare with the `@3f9a`
  part (both are lowercase hexadecimal). It must not call `numbered_paragraphs(read_docx(path))`
  itself: that drops tabs and reads only `.docx`, so its hashes would differ from the ones
  `sheets paragraphs` prints. The `service` plan parses `paragraphs 4-6 @3f9a` itself;
  `parse_range` is there if it prefers one rule for both (this plan accepts the digits 0 to 9
  only). The module that calls `read_notes` goes in a layer above `songsheets.notes`.
- **Shared files that may conflict.** `pyproject.toml` (the layers contract and
  `[project.scripts]`), `tests/fitness/test_pure_imports.py` (the set of module names and the
  `allowed_internal` rows), `src/songsheets/cli.py` (the `COMMANDS` line),
  `src/songsheets/docx_io.py` and `tests/unit/test_docx_io.py` (the `tab_text` keyword and
  its test; no other wave-1 plan edits them) and `README.md`. Each edit is its own small step
  below. When merging with a sibling plan that also adds modules, follow "The wave-1 import
  layers" (above "File Structure"), which all seven plans share: `notes` shares the entry
  `"songsheets.check | songsheets.importers | songsheets.notes | songsheets.service"`,
  `songsheets.cli` and `songsheets.commands` stay the two highest entries, and each
  `TestAllowedInternal` row lists exactly the modules on the branch in the entries below its
  own. No task here edits `profile.py`.

## Design decisions this plan makes

The spec leaves these open; each is the simplest reading that keeps `sheets paragraphs` and
`service` in step.

- **A paragraph is a paragraph as `docx_io` reads it.** Its lines (ended by manual line
  breaks in Word) are joined by a line feed before normalizing, so the lines of one paragraph
  hash as one paragraph with spaces between them. A column break in the middle of a Word
  paragraph divides it in two, because `docx_io` does. A page break does not.
- **A tab reads as a space** (the user's answer, 2026-12-08: a real notes file has tabs
  inside a reading). `read_notes` calls `read_docx(path, tab_text=" ")`; `docx_io`'s default
  still drops a tab, so charts and the rule checker see no change, and the tab is still
  counted under `tabs`.
- **Text files.** A `.txt` or `.md` notes file is read as UTF-8 (a byte order mark is
  allowed); a file that is not UTF-8 is an error naming it. A paragraph is a run of lines
  that are not blank; blank lines (empty or only white space) separate paragraphs and take no
  number, so the numbering matches what a reader sees. The lines of one paragraph are joined
  with a space and normalized as a `.docx` paragraph is, so a reading hashes the same however
  it is wrapped, and the same as the same text in a `.docx`. **Markdown is read as plain
  text:** `#`, `*` and other markup are kept as typed, so a heading line followed by a blank
  line is a paragraph of its own and its first word shown is `#`. This keeps the reader
  simple and the hash stable. Any other suffix is an error naming the kinds read.
- **Text `docx_io` does not read is never numbered:** tables, text boxes, footnotes,
  comments. The command prints a note on standard error when the file holds tables or
  pictures and text boxes, so a reading inside one is not silently missing. The user
  answered (2026-12-08) that readings are never kept in tables; the note stays as a guard.
- **Ranges** are written with the digits 0 to 9 and one hyphen, no spaces: `4`, `4-6`.
  `4-4` is read as `4`, and the line printed is `paragraphs 4 @....`.
- **Output.** The list is one row per paragraph, `<number>  <first two words>  @<hash>`, with
  the columns padded so the hashes line up. The range form prints only the service line.
  Notes go to standard error.
- **Exit status.** 0 on success; 1 when the file cannot be read or the range is bad or past
  the end, with a message on standard error that starts with `sheets paragraphs:` and names the
  file or the range; 2 for a usage error (`argparse`).
- **Characters the console cannot show** print as `?` instead of stopping the program
  (`cli.run` sets `errors="replace"` on standard output and error). Hashes are hexadecimal and
  never affected.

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
| `src/songsheets/docx_io.py` (edit, shared) | The opt-in `tab_text` keyword of `read_docx` and `from_bytes` | 1 |
| `tests/unit/test_docx_io.py` (edit, shared) | One test of `tab_text`: dropped by default, read when given, counted both ways | 1 |
| `src/songsheets/notes.py` (create) | Reading a notes file (`.docx`, `.txt`, `.md`), numbered paragraphs, normalizing, the hash, ranges, the service option | 1, 2 |
| `tests/unit/test_notes.py` (create) | Unit tests of `notes` | 1, 2 |
| `src/songsheets/commands/__init__.py` (create) | `Command`, `CommandError` and the conventions every command keeps | 3 |
| `src/songsheets/cli.py` (create in 3, edit in 4) | The `sheets` program: parser, dispatch, errors, `main` | 3, 4 |
| `tests/unit/test_cli.py` (create) | Tests of the parser, dispatch and the installed script | 3 |
| `src/songsheets/commands/paragraphs.py` (create) | `sheets paragraphs` | 4 |
| `tests/unit/test_command_paragraphs.py` (create) | Tests of `sheets paragraphs`, including the two 12.4 rows | 4 |
| `pyproject.toml` (edit, shared) | Layers `notes`, `commands`, `cli`; `[project.scripts] sheets` | 1, 3 |
| `tests/fitness/test_pure_imports.py` (edit, shared) | The new module names and their allowed imports | 1, 3 |
| `README.md` (edit, shared) | A "Commands built so far" section | 4 |
| `gate-progress.log` (edit) | One line per task, if the plan executor writes it | 1 to 4 |

How the pieces fit:

```text
sheets (console script) -> cli.main -> cli.run(argv, COMMANDS)
  -> argparse picks a Command -> commands.paragraphs._run(args)
     -> notes.read_notes(path) -> NotesFile(paragraphs, left_behind)
          .docx: docx_io.read_docx(path, tab_text=" ") -> notes.numbered_paragraphs
          .txt / .md: UTF-8 text -> notes.text_paragraphs
     -> notes.rows(...) -> formatted rows      (no range)
     -> notes.service_option(..., parse_range("2-3")) -> "paragraphs 2-3 @8bad"
```

Layers after this plan on `main` (highest first), as the import-linter contract lists them;
with sibling plans on the branch, see "The wave-1 import layers" above:

```text
songsheets.cli
songsheets.commands
songsheets.notes
songsheets.chordpro | songsheets.placement | songsheets.docx_io
songsheets.chords
songsheets.metrics
songsheets.profile
```

---

### Task 1: Numbered paragraphs and their hashes (`notes`)

Spec section 4.4 and decision D18. The hashes in the tests were worked out once with
`hashlib` from the normalized Lorem text and are written as constants, so a change to the
rule fails the tests. For example `reading_hash(["Lorem ipsum", "Dolor sit"])` hashes
`Lorem ipsum` + line feed + `Dolor sit`, whose SHA-256 starts `61e9`.

Steps 1 to 4 first give `docx_io` the opt-in `tab_text` keyword and commit it on its own,
because `docx_io.py` is a shared file and no hash in this plan may be computed from a tab
dropped. Steps 5 to 10 write `notes`.

**Files:**

- Modify: `src/songsheets/docx_io.py` (shared; Steps 1 to 4 only)
- Modify: `tests/unit/test_docx_io.py` (shared; one test added)
- Create: `src/songsheets/notes.py`
- Test: `tests/unit/test_notes.py` (create)
- Modify: `pyproject.toml` (layers contract; shared, see "For sibling plans")
- Modify: `tests/fitness/test_pure_imports.py` (module names; shared)

**Interfaces:**

- Consumes: `songsheets.docx_io.Document` (`paragraphs: tuple[Paragraph, ...]`,
  `left_behind: dict[str, int]`), `Paragraph` (`lines: tuple[Line, ...]`), `Line`
  (`runs: tuple[Run, ...]`), `Run` (`text: str`), `DocxError`.
- Produces in `songsheets.docx_io` (Steps 1 to 4):
  - `def read_docx(path: Path, *, tab_text: str = "") -> Document`
  - `def from_bytes(data: bytes, name: str = "document", *, tab_text: str = "") -> Document`
  - A tab in a run's text is read as `tab_text` (dropped by default, as today) and counted
    under `left_behind["tabs"]` either way.
- Produces in `songsheets.notes` (Steps 5 to 10):
  - `HASH_DIGITS: int = 4`
  - `NOTES_SUFFIXES: tuple[str, ...] = (".docx", ".md", ".txt")`
  - `class NotesError(ValueError)`
  - `@dataclass(frozen=True) class ParagraphRow: number: int; first_words: str; hash: str`
  - `@dataclass(frozen=True) class NotesFile: paragraphs: tuple[str, ...];
    left_behind: dict[str, int] = {}` (what `read_docx` skipped; always empty for text)
  - `def normalize(text: str) -> str`
  - `def paragraph_text(paragraph: Paragraph) -> str`
  - `def numbered_paragraphs(document: Document) -> tuple[str, ...]` (paragraph 1 at index 0)
  - `def text_paragraphs(text: str) -> tuple[str, ...]` (plain text; markup kept)
  - `def read_notes(path: Path) -> NotesFile` (raises `NotesError` naming the file)
  - `def first_words(text: str, count: int = 2) -> str`
  - `def reading_hash(texts: Sequence[str]) -> str` (raises `NotesError` when empty)
  - `def rows(paragraphs: Sequence[str]) -> tuple[ParagraphRow, ...]`

- [x] **Step 1: Write the failing `docx_io` test (shared file)**

In `tests/unit/test_docx_io.py`, add this test at the end of `class TestReadDocx`, directly
above the module-level `def make_footer_docx(` (it uses the file's own `make_docx`, `para`
and `texts` helpers):

```python
    @pytest.mark.parametrize(
        ("tab_text", "expected"),
        [
            pytest.param(None, "Loremipsum", id="dropped by default"),
            pytest.param(" ", "Lorem ipsum", id="read as the text given"),
        ],
    )
    def test_when_a_run_holds_a_tab_read_docx_should_drop_it_unless_tab_text_is_given(
        self, tmp_path: Path, tab_text: str | None, expected: str
    ) -> None:
        """When a run holds a tab, read_docx should read it as tab_text, and count it.

        Function under test: :func:`songsheets.docx_io.read_docx`
        """
        # Arrange
        path = make_docx(
            tmp_path / "t.docx", para("<w:r><w:t>Lorem</w:t><w:tab/><w:t>ipsum</w:t></w:r>")
        )

        # Act
        document = read_docx(path) if tab_text is None else read_docx(path, tab_text=tab_text)

        # Assert
        assert texts(document.paragraphs[0].lines) == [[expected]]
        assert document.left_behind == {"tabs": 1}
```

- [x] **Step 2: Run it and see it fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_docx_io.py -q --no-testmon
```

Expected: one failure, `read as the text given`, with
`TypeError: read_docx() got an unexpected keyword argument 'tab_text'`; every other test
passes.

- [x] **Step 3: Add the `tab_text` keyword to `docx_io` (shared file)**

Five small edits to `src/songsheets/docx_io.py`; nothing else in the file changes.

1. In the module docstring, add this paragraph after the one that ends
   `A size of 0 is read as not given and is not counted.`:

   ```text
   A tab in a run's text is dropped and counted under ``tabs``. A reader that needs the gap
   (``notes``, where a reading may hold a tab) passes ``tab_text=" "`` to ``read_docx`` or
   ``from_bytes``; the tab is then read as that text and still counted.
   ```

2. In `class _Context`, add a last field after `left: Counter[str] = ...`:

   ```python
       tab_text: str = ""
   ```

   and add this sentence at the end of the class docstring:

   ```text
   A tab in a run is read as ``tab_text`` (nothing, by default).
   ```

3. In `_read_run`, replace

   ```python
           elif tag == _W + "tab":
               context.left["tabs"] += 1
   ```

   with

   ```python
           elif tag == _W + "tab":
               context.left["tabs"] += 1
               text += context.tab_text
   ```

4. Give `_read_archive` the keyword and pass it to `_Context`: its signature becomes
   `def _read_archive(archive: zipfile.ZipFile, name: str, *, tab_text: str = "") -> Document:`
   and its `_Context(...)` call gains the argument `tab_text=tab_text,` after `left=left,`.

5. Give `from_bytes` and `read_docx` the keyword and pass it down:
   - `def from_bytes(data: bytes, name: str = "document", *, tab_text: str = "") -> Document:`,
     its call becomes `return _read_archive(archive, name, tab_text=tab_text)`, and its
     docstring's first paragraph ends with the sentence below.
   - `def read_docx(path: Path, *, tab_text: str = "") -> Document:`, its last line becomes
     `return from_bytes(data, str(path), tab_text=tab_text)`, and its docstring's first
     paragraph ends with the same sentence.

   ```text
   A tab in run text is read as ``tab_text`` (dropped by default) and counted under
   ``tabs`` either way.
   ```

- [x] **Step 4: Run the tests and checks, then commit**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_docx_io.py -q --no-testmon
uv run ruff check src/songsheets/docx_io.py tests/unit/test_docx_io.py
uv run ruff format --check src/songsheets/docx_io.py tests/unit/test_docx_io.py
uv run mypy src/songsheets/docx_io.py tests/unit/test_docx_io.py
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness -q --no-testmon
```

Expected: every test passes, the two new cases included; ruff `All checks passed!` and
`2 files already formatted`; mypy `Success: no issues found in 2 source files`; every fitness
test passes.

```bash
git add src/songsheets/docx_io.py tests/unit/test_docx_io.py
```

```bash
git commit -m "feat(docx_io): read a tab as given text when asked, still counting it"
```

Then check it landed: `git log --oneline -1` shows the message above.

- [x] **Step 5: Write the failing `notes` tests**

Create `tests/unit/test_notes.py`:

```python
"""Unit tests for :mod:`songsheets.notes` (spec section 4.4, decision D18, test table 12.4).

The paragraphs are Lorem Ipsum. Each expected hash is the first four hexadecimal digits of the
SHA-256 of the normalized text, worked out once with :mod:`hashlib` and written here as a
constant, so a change to the hashing rule fails these tests.
"""

from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from songsheets.docx_io import Document, Line, PageSetup, Paragraph, Run
from songsheets.notes import (
    HASH_DIGITS,
    NotesError,
    NotesFile,
    ParagraphRow,
    first_words,
    normalize,
    numbered_paragraphs,
    paragraph_text,
    read_notes,
    reading_hash,
    rows,
    text_paragraphs,
)
from tests.docx_helpers import word_part, write_docx

SIX = (
    "Lorem ipsum dolor sit amet.",
    "Consectetur adipiscing elit sed.",
    "Eiusmod tempor incididunt ut.",
    "Labore et dolore magna.",
    "Aliqua enim minim veniam.",
    "Quis nostrud exercitation ullamco.",
)
"""Six numbered Lorem paragraphs, already normalized."""

SIX_HASHES = ("dd14", "da31", "93d4", "311e", "04f4", "9410")
"""The hash of each paragraph of ``SIX`` on its own."""

LOREM_WORDS = ("lorem", "ipsum", "dolor", "sit", "amet", "consectetur", "adipiscing", "elit")


def paragraph(*lines: str) -> Paragraph:
    """Return a paragraph of ``lines``, each one 12 pt run ended by a manual line break."""
    return Paragraph(lines=tuple(Line(runs=(Run(text, 12.0),), break_size=12.0) for text in lines))


def document(*paragraphs: Paragraph) -> Document:
    """Return a document holding ``paragraphs`` on the house page."""
    return Document(paragraphs=paragraphs, page=PageSetup())


class TestNormalize:
    """Tests of :func:`songsheets.notes.normalize`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param("Lorem ipsum", "Lorem ipsum", id="already normal"),
            pytest.param("  Lorem ipsum  ", "Lorem ipsum", id="trimmed"),
            pytest.param("Lorem   ipsum", "Lorem ipsum", id="a run of spaces"),
            pytest.param("Lorem\tipsum\ndolor", "Lorem ipsum dolor", id="tab and line feed"),
            pytest.param("Lorem\u00a0ipsum", "Lorem ipsum", id="no-break space"),
            pytest.param(" \t\n ", "", id="only white space"),
        ],
    )
    def test_white_space(self, text: str, expected: str) -> None:
        """When text has extra white space, normalize should trim it and collapse each run.

        Function under test: :func:`songsheets.notes.normalize`
        """
        assert normalize(text) == expected


class TestParagraphText:
    """Tests of :func:`songsheets.notes.paragraph_text`."""

    def test_lines_are_joined_by_one_space(self) -> None:
        """When a paragraph has several lines, paragraph_text should join them with one space.

        Function under test: :func:`songsheets.notes.paragraph_text`
        """
        assert paragraph_text(paragraph("Lorem ipsum ", " dolor sit")) == "Lorem ipsum dolor sit"

    def test_runs_of_one_line_are_joined_without_a_space(self) -> None:
        """When a word is split across two runs, paragraph_text should join the runs as typed.

        Function under test: :func:`songsheets.notes.paragraph_text`
        """
        # Arrange
        line = Line(runs=(Run("Lor", 12.0), Run("em ipsum", 12.0, bold=True)), break_size=12.0)

        # Act
        text = paragraph_text(Paragraph(lines=(line,)))

        # Assert
        assert text == "Lorem ipsum"


class TestNumberedParagraphs:
    """Tests of :func:`songsheets.notes.numbered_paragraphs`."""

    def test_blank_paragraphs_take_no_number(self) -> None:
        """When blank paragraphs sit between others, numbered_paragraphs should leave them out.

        Function under test: :func:`songsheets.notes.numbered_paragraphs`
        """
        # Arrange
        notes = document(
            paragraph(""),
            paragraph(SIX[0]),
            paragraph("   "),
            paragraph("", ""),
            paragraph(f"  {SIX[1]}  "),
        )

        # Act
        found = numbered_paragraphs(notes)

        # Assert
        assert found == (SIX[0], SIX[1])

    def test_a_document_with_no_text_has_no_paragraphs(self) -> None:
        """When no paragraph holds text, numbered_paragraphs should return none.

        Function under test: :func:`songsheets.notes.numbered_paragraphs`
        """
        assert numbered_paragraphs(document(paragraph(" "), paragraph(""))) == ()


class TestTextParagraphs:
    """Tests of :func:`songsheets.notes.text_paragraphs`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param("Lorem ipsum\n\nDolor sit\n", ("Lorem ipsum", "Dolor sit"), id="a blank"),
            pytest.param("Lorem ipsum\ndolor  sit\n", ("Lorem ipsum dolor sit",), id="wrapped"),
            pytest.param("\n \n\tLorem\n\n \t\n\nIpsum", ("Lorem", "Ipsum"), id="many blanks"),
            pytest.param("# Lorem\n\n*Ipsum* dolor\n", ("# Lorem", "*Ipsum* dolor"), id="markup"),
            pytest.param("", (), id="empty"),
        ],
    )
    def test_blank_lines_separate_paragraphs(self, text: str, expected: tuple[str, ...]) -> None:
        """When text has blank lines, text_paragraphs should split there and join the rest.

        Function under test: :func:`songsheets.notes.text_paragraphs`
        """
        assert text_paragraphs(text) == expected


class TestReadNotes:
    """Tests of :func:`songsheets.notes.read_notes`."""

    def test_a_tab_in_a_word_file_reads_as_a_space(self, tmp_path: Path) -> None:
        """When a .docx paragraph holds a tab, read_notes should read a space and keep the count.

        Function under test: :func:`songsheets.notes.read_notes`
        """
        # Arrange
        path = tmp_path / "tab.docx"
        body = "<w:p><w:r><w:t>Lorem</w:t><w:tab/><w:t>ipsum</w:t></w:r></w:p>"
        write_docx(
            path, parts={"word/document.xml": word_part("document", f"<w:body>{body}</w:body>")}
        )

        # Act
        notes = read_notes(path)

        # Assert
        assert notes == NotesFile(("Lorem ipsum",), {"tabs": 1})

    def test_markdown_is_read_as_plain_text(self, tmp_path: Path) -> None:
        """When a .md file has a heading and a wrapped paragraph, read_notes should keep markup.

        Function under test: :func:`songsheets.notes.read_notes`
        """
        # Arrange
        path = tmp_path / "lorem.md"
        path.write_text(
            "# Lorem ipsum\n\nDolor sit amet,\nconsectetur elit.\n\n\nSed do eiusmod.\n",
            encoding="utf-8",
        )

        # Act
        notes = read_notes(path)

        # Assert
        expected = ("# Lorem ipsum", "Dolor sit amet, consectetur elit.", "Sed do eiusmod.")
        assert notes == NotesFile(expected)

    def test_a_text_file_hashes_as_the_same_text_in_a_word_file(self, tmp_path: Path) -> None:
        """When a .txt holds a .docx's paragraphs wrapped, read_notes should give the same hash.

        Function under test: :func:`songsheets.notes.read_notes`
        """
        # Arrange
        text_file = tmp_path / "lorem.txt"
        text_file.write_text("Lorem ipsum\ndolor sit amet.\n\n" + SIX[1] + "\n", encoding="utf-8")
        word_file = tmp_path / "lorem.docx"
        write_docx(word_file, [SIX[0], "", SIX[1]])

        # Act
        from_text = read_notes(text_file).paragraphs
        from_word = read_notes(word_file).paragraphs

        # Assert
        assert from_text == from_word == SIX[:2]
        assert reading_hash(from_text) == reading_hash(from_word)

    def test_a_byte_order_mark_is_not_text(self, tmp_path: Path) -> None:
        """When a .txt file starts with a byte order mark, read_notes should leave it out.

        Function under test: :func:`songsheets.notes.read_notes`
        """
        # Arrange
        path = tmp_path / "lorem.txt"
        path.write_bytes(b"\xef\xbb\xbfLorem ipsum\r\n")

        # Act
        notes = read_notes(path)

        # Assert
        assert notes == NotesFile(("Lorem ipsum",))

    @pytest.mark.parametrize(
        ("name", "data", "message"),
        [
            pytest.param("lorem.txt", b"Lorem \xff ipsum\n", "not UTF-8 text", id="not UTF-8"),
            pytest.param("lorem.rtf", b"Lorem\n", "is .docx, .md or .txt", id="another kind"),
            pytest.param("missing.txt", None, "cannot be read", id="no text file"),
            pytest.param("missing.docx", None, "cannot be read", id="no Word file"),
        ],
    )
    def test_a_file_that_cannot_be_read_raises_naming_it(
        self, tmp_path: Path, name: str, data: bytes | None, message: str
    ) -> None:
        """When a notes file cannot be read, read_notes should raise NotesError naming it.

        Function under test: :func:`songsheets.notes.read_notes`
        """
        # Arrange
        path = tmp_path / name
        if data is not None:
            path.write_bytes(data)

        # Act & Assert
        with pytest.raises(NotesError, match=message) as raised:
            read_notes(path)
        assert str(path) in str(raised.value)


class TestFirstWords:
    """Tests of :func:`songsheets.notes.first_words`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param("Lorem ipsum dolor sit", "Lorem ipsum", id="two of four"),
            pytest.param("Lorem", "Lorem", id="only one word"),
            pytest.param("", "", id="no words"),
            pytest.param("  Lorem \t ipsum  dolor", "Lorem ipsum", id="extra white space"),
        ],
    )
    def test_first_two_words(self, text: str, expected: str) -> None:
        """When asked for a paragraph's first words, first_words should give at most two.

        Function under test: :func:`songsheets.notes.first_words`
        """
        assert first_words(text) == expected


class TestReadingHash:
    """Tests of :func:`songsheets.notes.reading_hash`."""

    @pytest.mark.parametrize(
        ("texts", "expected"),
        [
            pytest.param([SIX[0]], "dd14", id="one paragraph"),
            pytest.param(["Lorem ipsum", "Dolor sit"], "61e9", id="two joined by a line feed"),
            pytest.param(["  Lorem   ipsum ", "Dolor\tsit"], "61e9", id="normalized first"),
            pytest.param(["Lorem ipsum Dolor sit"], "545e", id="one paragraph is not two"),
        ],
    )
    def test_known_hashes(self, texts: list[str], expected: str) -> None:
        """When paragraphs are hashed, reading_hash should give the spec's four digits.

        Function under test: :func:`songsheets.notes.reading_hash`
        """
        assert reading_hash(texts) == expected

    def test_no_paragraphs_is_an_error(self) -> None:
        """When there is nothing to hash, reading_hash should raise NotesError.

        Function under test: :func:`songsheets.notes.reading_hash`
        """
        # Arrange & Act & Assert
        with pytest.raises(NotesError, match="no paragraphs"):
            reading_hash([])

    @given(
        words=st.lists(st.sampled_from(LOREM_WORDS), min_size=1, max_size=8),
        gaps=st.lists(st.sampled_from([" ", "  ", "\t", "\n", "\u00a0"]), min_size=8, max_size=8),
    )
    def test_white_space_never_changes_the_hash(self, words: list[str], gaps: list[str]) -> None:
        """When the same words are spaced differently, reading_hash should not change.

        Function under test: :func:`songsheets.notes.reading_hash`
        """
        # Arrange
        spaced = gaps[0] + "".join(word + gap for word, gap in zip(words, gaps, strict=False))

        # Act
        found = reading_hash([spaced])

        # Assert
        assert found == reading_hash([" ".join(words)])
        assert len(found) == HASH_DIGITS
        assert set(found) <= set("0123456789abcdef")


class TestRows:
    """Tests of :func:`songsheets.notes.rows`."""

    def test_one_row_per_paragraph(self) -> None:
        """When six paragraphs are listed, rows should number them with two words and a hash.

        Function under test: :func:`songsheets.notes.rows`
        """
        # Arrange & Act
        found = rows(SIX)

        # Assert
        assert [row.number for row in found] == [1, 2, 3, 4, 5, 6]
        assert [row.hash for row in found] == list(SIX_HASHES)
        assert found[1] == ParagraphRow(2, "Consectetur adipiscing", "da31")

    def test_no_row_holds_a_third_word(self) -> None:
        """When paragraphs are listed, no row should hold more than two words (rule 7.1).

        Function under test: :func:`songsheets.notes.rows`
        """
        # Arrange & Act
        found = rows(SIX)

        # Assert
        assert all(len(row.first_words.split()) == 2 for row in found)
```

- [x] **Step 6: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_notes.py -q --no-testmon
```

Expected: a collection error, `ModuleNotFoundError: No module named 'songsheets.notes'`.

- [x] **Step 7: Write the implementation**

Create `src/songsheets/notes.py`:

```python
"""A service's notes file: its paragraphs, numbered, and the short hash of a reading.

Spec section 4.4 and decision D18. A service description points at a reading by paragraph
numbers and a hash of their text, `paragraphs 4-6 @3f9a`, so a notes file edited after the line
was written is caught instead of printing the wrong passage. `sheets paragraphs` and the
`service` module both read a notes file with `read_notes`, so they always agree.

A notes file is a `.docx`, `.txt` or `.md` file. A **paragraph** is a paragraph of the file
that is not empty or only white space, numbered from 1 in the order they appear. In a `.docx`
it is a paragraph as `docx_io` reads it: its lines (ended by manual line breaks) are joined by
a line feed, a tab reads as a space, and a column break in the middle of a Word paragraph
divides it in two. Text in tables, text boxes, footnotes and comments is not read, so it is
never numbered. In a `.txt` or `.md` file (UTF-8) it is a run of lines that are not blank,
joined by a space; blank lines separate paragraphs. Markdown is read as plain text: its
markup is kept as typed.

The hash is the first four hexadecimal digits of the SHA-256 of the named paragraphs' text:
each paragraph trimmed, every run of white space turned into one space, the paragraphs joined
by a line feed, encoded as UTF-8. This module never prints text; it hands back at most the
first two words of a paragraph (spec rule 7.1).
"""

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from songsheets.docx_io import Document, DocxError, Paragraph, read_docx

HASH_DIGITS = 4
"""How many hexadecimal digits of the SHA-256 a service description keeps."""

NOTES_SUFFIXES = (".docx", ".md", ".txt")
"""The kinds of notes file ``read_notes`` reads."""

_WORD_BREAK = re.compile(r"[\s\u2014\u2013]+")


class NotesError(ValueError):
    """A notes file that cannot be read, or a paragraph range that is bad or does not fit it."""


@dataclass(frozen=True)
class ParagraphRow:
    """One line of `sheets paragraphs`: a paragraph's number, first two words and hash."""

    number: int
    first_words: str
    hash: str


@dataclass(frozen=True)
class NotesFile:
    """A notes file's numbered paragraphs (paragraph 1 at index 0), normalized.

    ``left_behind`` is what ``read_docx`` counted and did not read (tables, pictures, ...);
    it is always empty for a text file.
    """

    paragraphs: tuple[str, ...]
    left_behind: dict[str, int] = field(default_factory=dict)


def normalize(text: str) -> str:
    """Return ``text`` trimmed, with every run of white space turned into one space.

    White space is what ``str.split`` splits on: spaces, tabs, line feeds, no-break spaces.
    """
    return " ".join(text.split())


def paragraph_text(paragraph: Paragraph) -> str:
    """Return a paragraph's text, normalized: its lines joined, then white space collapsed."""
    return normalize("\n".join("".join(run.text for run in line.runs) for line in paragraph.lines))


def numbered_paragraphs(document: Document) -> tuple[str, ...]:
    """Return the normalized text of each paragraph that is not blank, in order.

    Paragraph 1 is at index 0. Blank paragraphs (empty or only white space) are left out, so
    they take no number.
    """
    texts = (paragraph_text(paragraph) for paragraph in document.paragraphs)
    return tuple(text for text in texts if text)


def text_paragraphs(text: str) -> tuple[str, ...]:
    """Return the paragraphs of plain text, normalized: runs of lines that are not blank.

    Blank lines (empty or only white space) separate paragraphs and take no number; the
    lines of one paragraph are joined by a space. Markup (Markdown's ``#`` or ``*``) is kept
    as typed, so a heading line with a blank line after it is a paragraph of its own.
    """
    paragraphs: list[str] = []
    lines: list[str] = []
    for line in [*text.split("\n"), ""]:
        if line.strip():
            lines.append(line)
        elif lines:
            paragraphs.append(normalize(" ".join(lines)))
            lines = []
    return tuple(paragraphs)


def read_notes(path: Path) -> NotesFile:
    """Read a notes file (``.docx``, ``.txt`` or ``.md``) into its numbered paragraphs.

    A ``.docx`` is read by ``read_docx`` with each tab read as a space, so a reading typed
    with a tab keeps the gap. A ``.txt`` or ``.md`` file is read as UTF-8 (a byte order mark
    is allowed) by ``text_paragraphs``. Raises ``NotesError`` naming the file for another
    kind of file, a file that cannot be read, and text that is not UTF-8.
    """
    suffix = path.suffix.lower()
    if suffix not in NOTES_SUFFIXES:
        raise NotesError(f"{path}: not a notes file; a notes file is .docx, .md or .txt")
    if suffix == ".docx":
        try:
            document = read_docx(path, tab_text=" ")
        except DocxError as error:
            raise NotesError(str(error)) from error
        return NotesFile(numbered_paragraphs(document), dict(document.left_behind))
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as error:
        raise NotesError(f"{path}: cannot be read ({error})") from error
    except UnicodeDecodeError as error:
        raise NotesError(f"{path}: not UTF-8 text (byte {error.start})") from error
    return NotesFile(text_paragraphs(text))


def first_words(text: str, count: int = 2) -> str:
    """Return the first ``count`` words of ``text``, one space apart (fewer if it has fewer).

    A word ends at white space, and also at an em dash or an en dash, so ``Lorem—ipsum dolor``
    gives ``Lorem ipsum`` (some Bible translations join words that way). A plain hyphen does
    not end a word. A paragraph of nothing but dashes has no such words, so its first
    white-space-separated words are used instead and the label shows the dashes.
    """
    words = [word for word in _WORD_BREAK.split(text) if word]
    if not words:
        words = text.split()
    return " ".join(words[:count])


def reading_hash(texts: Sequence[str]) -> str:
    """Return the short hash of these paragraphs together, as a service description keeps it.

    Each text is normalized first, so a text with extra white space hashes the same. Raises
    ``NotesError`` when ``texts`` is empty: there is nothing to point at.
    """
    if not texts:
        raise NotesError("no paragraphs to hash")
    joined = "\n".join(normalize(text) for text in texts)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:HASH_DIGITS]


def rows(paragraphs: Sequence[str]) -> tuple[ParagraphRow, ...]:
    """Return one row per paragraph: its number, its first two words and its own hash."""
    return tuple(
        ParagraphRow(number, first_words(text), reading_hash([text]))
        for number, text in enumerate(paragraphs, start=1)
    )
```

- [x] **Step 8: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_notes.py -q --no-testmon
uv run ruff check src/songsheets/notes.py tests/unit/test_notes.py
uv run ruff format --check src/songsheets/notes.py tests/unit/test_notes.py
uv run mypy src/songsheets/notes.py tests/unit/test_notes.py
```

Expected: `35 passed`; ruff `All checks passed!` and `2 files already formatted`; mypy
`Success: no issues found in 2 source files`.

- [x] **Step 9: Put `notes` in the layers contract (shared files)**

`tests/fitness/test_pure_imports.py` now fails: `src/songsheets/notes.py` belongs to no
layer, so it would never be checked. This step edits two files other wave-1 plans also edit;
keep it to exactly these lines, and keep every line a sibling plan already added.

In `pyproject.toml`, in the `[[tool.importlinter.contracts]]` whose `type = "layers"`, put
`songsheets.notes` in the entry "The wave-1 import layers" (above "File Structure") gives
it, `"songsheets.check | songsheets.importers | songsheets.notes | songsheets.service"`. If a
sibling already made that entry (it holds `songsheets.check`, `songsheets.importers` or
`songsheets.service`), add `songsheets.notes` to it, after `check` and `importers` and
before `service`. If not, add `"songsheets.notes",` as a new entry directly above the
`chordpro` entry, below `"songsheets.compose",` and the command entries if they are there.
On `main` the list then reads:

```toml
layers = [
    "songsheets.notes",
    "songsheets.chordpro | songsheets.placement | songsheets.docx_io",
    "songsheets.chords",
    "songsheets.metrics",
    "songsheets.profile",
]
```

In `tests/fitness/test_pure_imports.py`, in
`TestLoadRules.test_the_real_rules_are_the_six_modules_and_the_placement_pair`, change the
docstring's first line to
`"""When the real pyproject.toml is read, LAYERS should hold every module.` (every wave-1
plan writes the same line) and replace the one-line `assert names == {...}` with the set
below, keeping any name a sibling plan already added, in the canonical order of "The wave-1
import layers" (`"notes"` after `"importers"` and before `"service"`):

```python
        assert names == {
            "profile",
            "metrics",
            "chords",
            "chordpro",
            "placement",
            "docx_io",
            "notes",
        }
```

In the same file, in `TestAllowedInternal.test_each_module_may_import_the_lower_layers`, add
this row after the `("docx_io", ...)` row of the `parametrize` list (after the `files`,
`render`, `check` and `importers` rows and before the `service` row, if those are there):

```python
            ("notes", {"profile", "metrics", "chords", "chordpro", "placement", "docx_io"}),
```

With `files` or `render` on the branch, add them to this row after `"docx_io"` (they sit in
the `chordpro` entry, below `notes`). Add `"notes"`, after `"importers"` and before
`"service"`, to the row of each of `compose`, `commands` and `cli` that is on the branch;
the rows of `check`, `importers` and `service`, which share the entry, do not change. Write a
changed row on one line, then run `uv run ruff format tests/fitness/test_pure_imports.py`.

Run:

```bash
uv run ruff format --check tests/fitness/test_pure_imports.py
uv run lint-imports
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness -q --no-testmon
```

Expected: `1 file already formatted` (the `ruff format` above already ran);
`Contracts: 2 kept, 0 broken.`; every fitness test passes, with `notes`'s imports now
checked.

- [x] **Step 10: Commit**

```bash
git add src/songsheets/notes.py tests/unit/test_notes.py pyproject.toml tests/fitness/test_pure_imports.py
```

```bash
git commit -m "feat(notes): read a notes file, number its paragraphs and hash them"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`b48e84e`):** diverged — the `read_docx` and `from_bytes` docstrings put a blank line between the summary line and the new tab sentence; reason: ruff D205 rejects the sentence directly under the summary (implementer, review approved). Also diverged — the first two words also end at an em or en dash; reason: deep review Important 1, the user's decision of 2026-12-09 (no length cap) (`f9e5760`). Also diverged — `text_paragraphs` splits on `text.split("\n")` instead of `splitlines()`; reason: deep review (`06e8ef7`). Also diverged — `first_words` falls back to the white-space-split first words when the dash-aware split yields nothing, so a dashes-only paragraph shows its dashes; reason: an empty label for a divider line (`9cd01c9`).

### Task 2: Paragraph ranges and the service line (`notes`)

Spec section 4.4: `paragraphs 4` is one paragraph and `paragraphs 4-6` is three; a range
past the end of the file and one written backwards (`3-2`) are errors. The service line is
what `sheets paragraphs <notes file> 4-6` prints and the `service-files` skill copies.

**Files:**

- Modify: `src/songsheets/notes.py`
- Test: `tests/unit/test_notes.py`

**Interfaces:**

- Consumes: Task 1's `NotesError`, `reading_hash`.
- Produces:
  - `@dataclass(frozen=True) class ParagraphRange: first: int; last: int` (raises
    `NotesError` for `first < 1` or `last < first`); `str()` gives `"4"` or `"4-6"`
  - `def parse_range(text: str) -> ParagraphRange`
  - `def pick(paragraphs: Sequence[str], wanted: ParagraphRange) -> tuple[str, ...]`
    (raises `NotesError` past the end)
  - `def service_option(paragraphs: Sequence[str], wanted: ParagraphRange) -> str`, for
    example `"paragraphs 2-3 @8bad"`

- [x] **Step 1: Write the failing tests**

In `tests/unit/test_notes.py`, replace the `from songsheets.notes import (...)` block with:

```python
from songsheets.notes import (
    HASH_DIGITS,
    NotesError,
    NotesFile,
    ParagraphRange,
    ParagraphRow,
    first_words,
    normalize,
    numbered_paragraphs,
    paragraph_text,
    parse_range,
    pick,
    read_notes,
    reading_hash,
    rows,
    service_option,
    text_paragraphs,
)
```

Then add these classes at the end of the file:

```python
class TestParagraphRange:
    """Tests of :class:`songsheets.notes.ParagraphRange`."""

    @pytest.mark.parametrize(
        ("wanted", "expected"),
        [
            pytest.param(ParagraphRange(4, 4), "4", id="one paragraph"),
            pytest.param(ParagraphRange(4, 6), "4-6", id="a range"),
        ],
    )
    def test_str(self, wanted: ParagraphRange, expected: str) -> None:
        """When a range is written out, str should give the service description's form.

        Function under test: :meth:`songsheets.notes.ParagraphRange.__str__`
        """
        assert str(wanted) == expected

    @pytest.mark.parametrize(
        ("first", "last", "message"),
        [
            pytest.param(0, 2, "start at 1, not 0", id="zero"),
            pytest.param(3, 2, "3-2 runs backwards", id="backwards"),
        ],
    )
    def test_bad_ranges_are_refused(self, first: int, last: int, message: str) -> None:
        """When a range starts below 1 or runs backwards, ParagraphRange should raise.

        Function under test: :class:`songsheets.notes.ParagraphRange`
        """
        # Arrange & Act & Assert
        with pytest.raises(NotesError, match=message):
            ParagraphRange(first, last)


class TestParseRange:
    """Tests of :func:`songsheets.notes.parse_range`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param("4", ParagraphRange(4, 4), id="one number"),
            pytest.param("4-6", ParagraphRange(4, 6), id="a range"),
            pytest.param("4-4", ParagraphRange(4, 4), id="a range of one"),
            pytest.param("04", ParagraphRange(4, 4), id="a leading zero"),
            pytest.param("9-12", ParagraphRange(9, 12), id="two-digit numbers"),
        ],
    )
    def test_good_ranges(self, text: str, expected: ParagraphRange) -> None:
        """When a number or range is well written, parse_range should read it.

        Function under test: :func:`songsheets.notes.parse_range`
        """
        assert parse_range(text) == expected

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            pytest.param("", "not a paragraph number", id="empty"),
            pytest.param("a", "not a paragraph number", id="a letter"),
            pytest.param("4-", "not a paragraph number", id="no end"),
            pytest.param("-4", "not a paragraph number", id="no start"),
            pytest.param("4 - 6", "not a paragraph number", id="spaces"),
            pytest.param("4\u20136", "not a paragraph number", id="an en dash"),
            pytest.param("4-6-8", "not a paragraph number", id="two hyphens"),
            pytest.param("\u0664", "not a paragraph number", id="a digit that is not 0 to 9"),
            pytest.param("0", "start at 1", id="zero"),
            pytest.param("3-2", "runs backwards", id="backwards"),
        ],
    )
    def test_bad_ranges(self, text: str, message: str) -> None:
        """When a number or range is badly written, parse_range should raise NotesError.

        Function under test: :func:`songsheets.notes.parse_range`
        """
        # Arrange & Act & Assert
        with pytest.raises(NotesError, match=message):
            parse_range(text)


class TestPick:
    """Tests of :func:`songsheets.notes.pick`."""

    @pytest.mark.parametrize(
        ("wanted", "expected"),
        [
            pytest.param(ParagraphRange(1, 1), SIX[:1], id="the first"),
            pytest.param(ParagraphRange(2, 3), SIX[1:3], id="two in the middle"),
            pytest.param(ParagraphRange(6, 6), SIX[5:], id="the last"),
            pytest.param(ParagraphRange(1, 6), SIX, id="all six"),
        ],
    )
    def test_ranges_inside_the_file(
        self, wanted: ParagraphRange, expected: tuple[str, ...]
    ) -> None:
        """When the range fits the file, pick should return exactly those paragraphs.

        Function under test: :func:`songsheets.notes.pick`
        """
        assert pick(SIX, wanted) == expected

    @pytest.mark.parametrize(
        ("paragraphs", "wanted", "message"),
        [
            pytest.param(
                SIX, ParagraphRange(9, 12), "9-12 go past the end: the file has 6 ", id="past"
            ),
            pytest.param(SIX, ParagraphRange(6, 7), "6-7 go past the end", id="one past"),
            pytest.param(SIX[:1], ParagraphRange(2, 2), "has 1 paragraph with text", id="one"),
            pytest.param((), ParagraphRange(1, 1), "has no paragraphs with text", id="none"),
        ],
    )
    def test_ranges_past_the_end(
        self, paragraphs: tuple[str, ...], wanted: ParagraphRange, message: str
    ) -> None:
        """When the range goes past the last paragraph, pick should raise NotesError.

        Function under test: :func:`songsheets.notes.pick`
        """
        # Arrange & Act & Assert
        with pytest.raises(NotesError, match=message):
            pick(paragraphs, wanted)


class TestServiceOption:
    """Tests of :func:`songsheets.notes.service_option`."""

    @pytest.mark.parametrize(
        ("wanted", "expected"),
        [
            pytest.param(ParagraphRange(4, 4), "paragraphs 4 @311e", id="one paragraph"),
            pytest.param(ParagraphRange(2, 3), "paragraphs 2-3 @8bad", id="two paragraphs"),
            pytest.param(ParagraphRange(1, 6), "paragraphs 1-6 @2ad3", id="all six"),
        ],
    )
    def test_the_service_line(self, wanted: ParagraphRange, expected: str) -> None:
        """When a range fits, service_option should give the service description's option.

        Function under test: :func:`songsheets.notes.service_option`
        """
        assert service_option(SIX, wanted) == expected

    def test_a_range_past_the_end_is_an_error(self) -> None:
        """When the range goes past the end, service_option should raise NotesError.

        Function under test: :func:`songsheets.notes.service_option`
        """
        # Arrange & Act & Assert
        with pytest.raises(NotesError, match="past the end"):
            service_option(SIX, ParagraphRange(7, 7))
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_notes.py -q --no-testmon
```

Expected: a collection error, `ImportError: cannot import name 'ParagraphRange' from
'songsheets.notes'`.

- [x] **Step 3: Write the implementation**

Replace the whole of `src/songsheets/notes.py` with the file below. Compared with Task 1 it
adds `import re`, `_RANGE`, the `ParagraphRange` class after `ParagraphRow`, and
`parse_range`, `_paragraph_count`, `pick` and `service_option` at the end; nothing else
changes.

```python
"""A service's notes file: its paragraphs, numbered, and the short hash of a reading.

Spec section 4.4 and decision D18. A service description points at a reading by paragraph
numbers and a hash of their text, `paragraphs 4-6 @3f9a`, so a notes file edited after the line
was written is caught instead of printing the wrong passage. `sheets paragraphs` and the
`service` module both read a notes file with `read_notes`, so they always agree.

A notes file is a `.docx`, `.txt` or `.md` file. A **paragraph** is a paragraph of the file
that is not empty or only white space, numbered from 1 in the order they appear. In a `.docx`
it is a paragraph as `docx_io` reads it: its lines (ended by manual line breaks) are joined by
a line feed, a tab reads as a space, and a column break in the middle of a Word paragraph
divides it in two. Text in tables, text boxes, footnotes and comments is not read, so it is
never numbered. In a `.txt` or `.md` file (UTF-8) it is a run of lines that are not blank,
joined by a space; blank lines separate paragraphs. Markdown is read as plain text: its
markup is kept as typed.

The hash is the first four hexadecimal digits of the SHA-256 of the named paragraphs' text:
each paragraph trimmed, every run of white space turned into one space, the paragraphs joined
by a line feed, encoded as UTF-8. This module never prints text; it hands back at most the
first two words of a paragraph (spec rule 7.1).
"""

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from songsheets.docx_io import Document, DocxError, Paragraph, read_docx

HASH_DIGITS = 4
"""How many hexadecimal digits of the SHA-256 a service description keeps."""

NOTES_SUFFIXES = (".docx", ".md", ".txt")
"""The kinds of notes file ``read_notes`` reads."""

_WORD_BREAK = re.compile(r"[\s\u2014\u2013]+")

_RANGE = re.compile(r"([0-9]{1,6})(?:-([0-9]{1,6}))?")


class NotesError(ValueError):
    """A notes file that cannot be read, or a paragraph range that is bad or does not fit it."""


@dataclass(frozen=True)
class ParagraphRow:
    """One line of `sheets paragraphs`: a paragraph's number, first two words and hash."""

    number: int
    first_words: str
    hash: str


@dataclass(frozen=True)
class ParagraphRange:
    """Paragraphs ``first`` to ``last``, both included, numbered from 1.

    Raises ``NotesError`` for a number below 1 or a range written backwards.
    """

    first: int
    last: int

    def __post_init__(self) -> None:
        """Refuse a number below 1 and a range written backwards."""
        if self.first < 1:
            raise NotesError(f"paragraph numbers start at 1, not {self.first}")
        if self.last < self.first:
            raise NotesError(
                f"paragraphs {self.first}-{self.last} runs backwards; write the lower number first"
            )

    def __str__(self) -> str:
        """Return the range as a service description writes it: ``4``, or ``4-6``."""
        if self.first == self.last:
            return str(self.first)
        return f"{self.first}-{self.last}"


@dataclass(frozen=True)
class NotesFile:
    """A notes file's numbered paragraphs (paragraph 1 at index 0), normalized.

    ``left_behind`` is what ``read_docx`` counted and did not read (tables, pictures, ...);
    it is always empty for a text file.
    """

    paragraphs: tuple[str, ...]
    left_behind: dict[str, int] = field(default_factory=dict)


def normalize(text: str) -> str:
    """Return ``text`` trimmed, with every run of white space turned into one space.

    White space is what ``str.split`` splits on: spaces, tabs, line feeds, no-break spaces.
    """
    return " ".join(text.split())


def paragraph_text(paragraph: Paragraph) -> str:
    """Return a paragraph's text, normalized: its lines joined, then white space collapsed."""
    return normalize("\n".join("".join(run.text for run in line.runs) for line in paragraph.lines))


def numbered_paragraphs(document: Document) -> tuple[str, ...]:
    """Return the normalized text of each paragraph that is not blank, in order.

    Paragraph 1 is at index 0. Blank paragraphs (empty or only white space) are left out, so
    they take no number.
    """
    texts = (paragraph_text(paragraph) for paragraph in document.paragraphs)
    return tuple(text for text in texts if text)


def text_paragraphs(text: str) -> tuple[str, ...]:
    """Return the paragraphs of plain text, normalized: runs of lines that are not blank.

    Blank lines (empty or only white space) separate paragraphs and take no number; the
    lines of one paragraph are joined by a space. Markup (Markdown's ``#`` or ``*``) is kept
    as typed, so a heading line with a blank line after it is a paragraph of its own.
    """
    paragraphs: list[str] = []
    lines: list[str] = []
    for line in [*text.split("\n"), ""]:
        if line.strip():
            lines.append(line)
        elif lines:
            paragraphs.append(normalize(" ".join(lines)))
            lines = []
    return tuple(paragraphs)


def read_notes(path: Path) -> NotesFile:
    """Read a notes file (``.docx``, ``.txt`` or ``.md``) into its numbered paragraphs.

    A ``.docx`` is read by ``read_docx`` with each tab read as a space, so a reading typed
    with a tab keeps the gap. A ``.txt`` or ``.md`` file is read as UTF-8 (a byte order mark
    is allowed) by ``text_paragraphs``. Raises ``NotesError`` naming the file for another
    kind of file, a file that cannot be read, and text that is not UTF-8.
    """
    suffix = path.suffix.lower()
    if suffix not in NOTES_SUFFIXES:
        raise NotesError(f"{path}: not a notes file; a notes file is .docx, .md or .txt")
    if suffix == ".docx":
        try:
            document = read_docx(path, tab_text=" ")
        except DocxError as error:
            raise NotesError(str(error)) from error
        return NotesFile(numbered_paragraphs(document), dict(document.left_behind))
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as error:
        raise NotesError(f"{path}: cannot be read ({error})") from error
    except UnicodeDecodeError as error:
        raise NotesError(f"{path}: not UTF-8 text (byte {error.start})") from error
    return NotesFile(text_paragraphs(text))


def first_words(text: str, count: int = 2) -> str:
    """Return the first ``count`` words of ``text``, one space apart (fewer if it has fewer).

    A word ends at white space, and also at an em dash or an en dash, so ``Lorem—ipsum dolor``
    gives ``Lorem ipsum`` (some Bible translations join words that way). A plain hyphen does
    not end a word. A paragraph of nothing but dashes has no such words, so its first
    white-space-separated words are used instead and the label shows the dashes.
    """
    words = [word for word in _WORD_BREAK.split(text) if word]
    if not words:
        words = text.split()
    return " ".join(words[:count])


def reading_hash(texts: Sequence[str]) -> str:
    """Return the short hash of these paragraphs together, as a service description keeps it.

    Each text is normalized first, so a text with extra white space hashes the same. Raises
    ``NotesError`` when ``texts`` is empty: there is nothing to point at.
    """
    if not texts:
        raise NotesError("no paragraphs to hash")
    joined = "\n".join(normalize(text) for text in texts)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:HASH_DIGITS]


def rows(paragraphs: Sequence[str]) -> tuple[ParagraphRow, ...]:
    """Return one row per paragraph: its number, its first two words and its own hash."""
    return tuple(
        ParagraphRow(number, first_words(text), reading_hash([text]))
        for number, text in enumerate(paragraphs, start=1)
    )


def parse_range(text: str) -> ParagraphRange:
    """Read a paragraph number or range as a service description writes it: ``4`` or ``4-6``.

    Only the digits 0 to 9 and one hyphen are accepted, with no spaces. Raises ``NotesError``
    for anything else, for a number below 1 and for a range written backwards (``3-2``).
    """
    found = _RANGE.fullmatch(text)
    if found is None:
        raise NotesError(f'"{text}" is not a paragraph number or range, such as 4 or 4-6')
    first = int(found.group(1))
    last = int(found.group(2)) if found.group(2) is not None else first
    return ParagraphRange(first, last)


def _paragraph_count(count: int) -> str:
    """Return how many paragraphs with text a file has, in words."""
    if count == 0:
        return "no paragraphs with text"
    return f"{count} paragraph{'' if count == 1 else 's'} with text"


def pick(paragraphs: Sequence[str], wanted: ParagraphRange) -> tuple[str, ...]:
    """Return the paragraphs ``wanted`` names, from the numbered ``paragraphs``.

    Raises ``NotesError`` when the range goes past the last paragraph; it never returns
    fewer paragraphs than were asked for.
    """
    if wanted.last > len(paragraphs):
        if wanted.first == wanted.last:
            subject = f"paragraph {wanted} is"
        else:
            subject = f"paragraphs {wanted} go"
        raise NotesError(
            f"{subject} past the end: the file has {_paragraph_count(len(paragraphs))}"
        )
    return tuple(paragraphs[wanted.first - 1 : wanted.last])


def service_option(paragraphs: Sequence[str], wanted: ParagraphRange) -> str:
    """Return the option a service description takes for these paragraphs: ``paragraphs 4-6 @3f9a``.

    Raises ``NotesError`` as ``pick`` does.
    """
    return f"paragraphs {wanted} @{reading_hash(pick(paragraphs, wanted))}"
```

- [x] **Step 4: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_notes.py -q --no-testmon
uv run ruff check src/songsheets/notes.py tests/unit/test_notes.py
uv run ruff format --check src/songsheets/notes.py tests/unit/test_notes.py
uv run mypy src/songsheets/notes.py tests/unit/test_notes.py
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness -q --no-testmon
```

Expected: `66 passed`; ruff `All checks passed!` and `2 files already formatted`; mypy
`Success: no issues found in 2 source files`; every fitness test passes.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/notes.py tests/unit/test_notes.py
```

```bash
git commit -m "feat(notes): read paragraph ranges and write the service line"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`1d36f69`):** diverged — range numbers are limited to six digits and a one-paragraph range past the end has its own wording; reason: deep review Minor 2 and 3 (`06e8ef7`).

### Task 3: The `sheets` command line (`cli`, `commands`)

Spec section 4.3. No `sheets` program exists yet. This task makes it with no commands at all,
so it can be reviewed on its own: `sheets --help` works and `sheets` with no command is a
usage error. The tests use made-up commands. Task 4 adds the first real one.

The conventions every command keeps are written once, in the `songsheets.commands` package
docstring: results on standard output, notes and errors on standard error, a `CommandError`
naming the file for anything that cannot be done (exit status 1) unless the command
documents statuses of its own (the rule checker's `sheets check` returns 2 for "could not
check"), usage errors from `argparse` (exit status 2), and never more than the first two
words of a line of song words or Scripture.

**Files:**

- Create: `src/songsheets/commands/__init__.py`
- Create: `src/songsheets/cli.py`
- Test: `tests/unit/test_cli.py` (create)
- Modify: `pyproject.toml` (`[project.scripts]` and the layers contract; shared)
- Modify: `tests/fitness/test_pure_imports.py` (module names; shared)

**Interfaces:**

- Consumes: nothing from earlier tasks.
- Produces:
  - In `songsheets.commands`: `class CommandError(Exception)`, and
    `@dataclass(frozen=True) class Command: name: str; summary: str; description: str;
    add_arguments: Callable[[argparse.ArgumentParser], None];
    run: Callable[[argparse.Namespace], int]`
  - In `songsheets.cli`: `COMMANDS: tuple[Command, ...]` (empty after this task),
    `PROGRAM = "sheets"`,
    `def build_parser(commands: Sequence[Command]) -> argparse.ArgumentParser` (raises
    `ValueError` when two commands share a name),
    `def run(argv: Sequence[str] | None, commands: Sequence[Command]) -> int`,
    `def main(argv: Sequence[str] | None = None) -> int`
  - The console script `sheets = "songsheets.cli:main"`.

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_cli.py`:

```python
"""Unit tests for :mod:`songsheets.cli`, the `sheets` command line (spec section 4.3).

The commands here are made up for the tests (`lorem`, `ipsum`); the real ones have their own
test files.
"""

import argparse
import io
import shutil
import subprocess
import sys
from collections.abc import Callable
from importlib import metadata

import pytest

from songsheets.cli import build_parser, main, run
from songsheets.commands import Command, CommandError


def add_word(parser: argparse.ArgumentParser) -> None:
    """Give a test command one positional argument, ``word``."""
    parser.add_argument("word")


def echo_word(args: argparse.Namespace) -> int:
    """Print the word given and succeed."""
    print(args.word)
    return 0


def refuse(args: argparse.Namespace) -> int:
    """Fail with a message naming the word given, as a command naming a file would."""
    raise CommandError(f"{args.word}: cannot be read")


def command(name: str, run_it: Callable[[argparse.Namespace], int] = echo_word) -> Command:
    """Return a test command called ``name`` that takes one word and runs ``run_it``."""
    return Command(
        name=name,
        summary=f"the {name} summary",
        description=f"The {name} description.",
        add_arguments=add_word,
        run=run_it,
    )


class TestBuildParser:
    """Tests of :func:`songsheets.cli.build_parser`."""

    def test_help_lists_every_command(self) -> None:
        """When the parser's help is printed, build_parser should list each command's summary.

        Function under test: :func:`songsheets.cli.build_parser`
        """
        # Arrange
        parser = build_parser([command("lorem"), command("ipsum")])

        # Act
        text = parser.format_help()

        # Assert
        assert text.startswith("usage: sheets ")
        assert "the lorem summary" in text
        assert "the ipsum summary" in text

    def test_two_commands_with_one_name_are_refused(self) -> None:
        """When two commands share a name, build_parser should raise ValueError naming it.

        Function under test: :func:`songsheets.cli.build_parser`
        """
        # Arrange & Act & Assert
        with pytest.raises(ValueError, match="share a name: lorem"):
            build_parser([command("lorem"), command("ipsum"), command("lorem")])


class TestRun:
    """Tests of :func:`songsheets.cli.run`."""

    def test_the_named_command_runs(self, capsys: pytest.CaptureFixture[str]) -> None:
        """When argv names a command, run should run that command and return its status.

        Function under test: :func:`songsheets.cli.run`
        """
        # Arrange
        commands = [command("lorem"), command("ipsum", refuse)]

        # Act
        status = run(["lorem", "dolor"], commands)

        # Assert
        assert status == 0
        assert capsys.readouterr().out == "dolor\n"

    def test_a_command_error_is_printed_with_status_1(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a command raises CommandError, run should print it to stderr and return 1.

        Function under test: :func:`songsheets.cli.run`
        """
        # Arrange & Act
        status = run(["ipsum", "dolor.docx"], [command("ipsum", refuse)])

        # Assert
        captured = capsys.readouterr()
        assert status == 1
        assert captured.out == ""
        assert captured.err == "sheets ipsum: dolor.docx: cannot be read\n"

    @pytest.mark.parametrize(
        "argv",
        [
            pytest.param([], id="no command"),
            pytest.param(["amet"], id="an unknown command"),
            pytest.param(["lorem"], id="a missing argument"),
        ],
    )
    def test_usage_errors_exit_with_status_2(self, argv: list[str]) -> None:
        """When argv is not a valid command line, run should exit with status 2.

        Function under test: :func:`songsheets.cli.run`
        """
        # Arrange & Act & Assert
        with pytest.raises(SystemExit) as stopped:
            run(argv, [command("lorem")])
        assert stopped.value.code == 2

    def test_a_character_the_console_lacks_prints_as_a_question_mark(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the console cannot show a character, run should print ? and not stop.

        Function under test: :func:`songsheets.cli.run`
        """
        # Arrange
        raw = io.BytesIO()
        console = io.TextIOWrapper(raw, encoding="cp1252", newline="\n")
        monkeypatch.setattr(sys, "stdout", console)

        # Act
        status = run(["lorem", "Lorem\u2603"], [command("lorem")])

        # Assert
        console.flush()
        assert status == 0
        assert raw.getvalue() == b"Lorem?\n"


class TestMain:
    """Tests of :func:`songsheets.cli.main` and the installed `sheets` script."""

    def test_help_exits_with_status_0(self, capsys: pytest.CaptureFixture[str]) -> None:
        """When asked for help, main should print the usage and exit with status 0.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange & Act
        with pytest.raises(SystemExit) as stopped:
            main(["--help"])

        # Assert
        assert stopped.value.code == 0
        assert capsys.readouterr().out.startswith("usage: sheets ")

    def test_the_sheets_script_calls_main(self) -> None:
        """When the package is installed, its `sheets` console script should name main.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange & Act
        found = metadata.entry_points(group="console_scripts", name="sheets")

        # Assert
        assert [entry.value for entry in found] == ["songsheets.cli:main"]

    def test_the_installed_script_runs(self) -> None:
        """When `sheets --help` is run as a program, it should print the usage and succeed.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        program = shutil.which("sheets")
        assert program is not None, "no `sheets` program on PATH: run `uv sync`"

        # Act
        finished = subprocess.run(
            [program, "--help"], capture_output=True, text=True, timeout=60, check=False
        )

        # Assert
        assert finished.returncode == 0, finished.stderr
        assert finished.stdout.startswith("usage: sheets ")
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_cli.py -q --no-testmon
```

Expected: a collection error, `ModuleNotFoundError: No module named 'songsheets.cli'`. If
the rule checker plan's Task 9 already ran on this branch, the files exist and the tests pass
already; go on.

- [x] **Step 3: Write the `commands` package**

First check whether the rule checker plan's Task 9 already wrote the two files:

```bash
test -f src/songsheets/commands/__init__.py && echo "commands: present" || echo "commands: absent"
test -f src/songsheets/cli.py && echo "cli: present" || echo "cli: absent"
```

If both are present, do not recreate them: compare them with the text in this step and
Step 4. They must match it exactly, except that `cli.py`'s import line and `COMMANDS` line
also name `check`. Record any other difference in the as-built note and stop to ask before
changing either file. Then skip to Step 5. If only one of the two is present, stop and
report it: the branch is half-merged.

If both are absent, create `src/songsheets/commands/__init__.py`:

```python
"""The `sheets` subcommands, one module each, and the shape every one of them has.

A command is a ``Command``: its name, a one-line summary for ``sheets --help``, a longer
description for ``sheets <name> --help``, a function that adds its arguments to its parser,
and a function that runs it. ``songsheets.cli`` lists every command and dispatches to it.

Conventions every command keeps (spec section 4.3):

- Results go to standard output; notes and errors go to standard error.
- A command that cannot do what was asked either raises ``CommandError`` with a message
  that names the file or option at fault (``sheets`` prints it and exits with status 1), or,
  when the command documents exit statuses of its own, prints such a message itself and
  returns its own status (``sheets check`` returns 2 for "could not check").
- A command never prints song words or Scripture beyond the first two words of a line
  (spec rule 7.1), and never edits the file it reads.
"""

import argparse
from collections.abc import Callable
from dataclasses import dataclass


class CommandError(Exception):
    """A command could not do what was asked; the message says why and names the file."""


@dataclass(frozen=True)
class Command:
    """One `sheets` subcommand.

    ``run`` returns the exit status (0 for success) or raises ``CommandError``.
    """

    name: str
    summary: str
    description: str
    add_arguments: Callable[[argparse.ArgumentParser], None]
    run: Callable[[argparse.Namespace], int]
```

- [x] **Step 4: Write `cli`**

Create `src/songsheets/cli.py`:

```python
"""The `sheets` command line: one program, one subcommand per job (spec section 4.3).

``main`` is the entry point ``pyproject.toml`` names in ``[project.scripts]``. Each
subcommand is a ``Command`` in its own module under ``songsheets.commands``; adding one is an
import and an entry in ``COMMANDS``.
"""

import argparse
import sys
from collections.abc import Sequence

from songsheets.commands import Command, CommandError

COMMANDS: tuple[Command, ...] = ()
"""Every `sheets` subcommand, in the order ``sheets --help`` lists them."""

PROGRAM = "sheets"


def build_parser(commands: Sequence[Command]) -> argparse.ArgumentParser:
    """Return the parser for ``sheets``, with one subparser per command.

    Raises ``ValueError`` when two commands share a name.
    """
    names = [command.name for command in commands]
    repeated = sorted({name for name in names if names.count(name) > 1})
    if repeated:
        raise ValueError(f"two sheets commands share a name: {', '.join(repeated)}")
    parser = argparse.ArgumentParser(
        prog=PROGRAM, description="Build and check a worship leader's song sheets."
    )
    subparsers = parser.add_subparsers(
        title="commands", dest="command_name", metavar="<command>", required=True
    )
    for command in commands:
        subparser = subparsers.add_parser(
            command.name, help=command.summary, description=command.description
        )
        command.add_arguments(subparser)
        subparser.set_defaults(command=command)
    return parser


def _replace_unprintable(stream: object) -> None:
    """Print a character the console cannot show as ``?`` instead of stopping with an error.

    A Windows console or pipe often uses a code page that lacks some characters a file can
    hold; a hash or a file name must still print.
    """
    reconfigure = getattr(stream, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(errors="replace")


def run(argv: Sequence[str] | None, commands: Sequence[Command]) -> int:
    """Parse ``argv`` (the process arguments when ``None``) and run the command it names.

    Returns the command's exit status, or 1 after printing a ``CommandError`` to standard
    error as ``sheets <command>: <message>``. A usage error or ``--help`` exits through
    ``argparse`` (``SystemExit`` with status 2 or 0).
    """
    _replace_unprintable(sys.stdout)
    _replace_unprintable(sys.stderr)
    args = build_parser(commands).parse_args(argv)
    command: Command = args.command
    try:
        return command.run(args)
    except CommandError as error:
        print(f"{PROGRAM} {command.name}: {error}", file=sys.stderr)
        return 1


def main(argv: Sequence[str] | None = None) -> int:
    """Run ``sheets`` with every command in ``COMMANDS``; the console script calls this."""
    return run(argv, COMMANDS)


if __name__ == "__main__":
    sys.exit(main())
```

- [x] **Step 5: Add the console script and the layers (shared files)**

These edits touch files other wave-1 plans also edit; keep them to exactly these lines. If
`[project.scripts]` already exists with `sheets = "songsheets.cli:main"` (the rule checker
plan ran first), leave it and add only the layers and fitness lines that are missing.

In `pyproject.toml`, add this table directly above `[dependency-groups]`:

```toml
[project.scripts]
sheets = "songsheets.cli:main"
```

In the same file, add two entries at the top of the layers contract's `layers` list, unless
the rule checker plan already added them (Task 1 then already put `notes` below them; leave
the list), so it starts:

```toml
layers = [
    "songsheets.cli",
    "songsheets.commands",
    "songsheets.notes",
```

In `tests/fitness/test_pure_imports.py`, add `"commands",` and `"cli",` as the last two
entries of the `assert names == {...}` set that Task 1 wrote (if they are not there already),
and add these two rows as the last two rows of `TestAllowedInternal`'s `parametrize` list.
If the rule checker plan already added `commands` and `cli` rows, Task 1 already gave them
`"notes"`; leave them. Each row lists every module on the branch in a lower entry, as "The
wave-1 import layers" gives it (with `check`, `render`, ... on the branch, add those, in the
canonical order). Write each row on one line, then run
`uv run ruff format tests/fitness/test_pure_imports.py`. On `main` the formatted rows are:

```python
            (
                "commands",
                {"profile", "metrics", "chords", "chordpro", "placement", "docx_io", "notes"},
            ),
            (
                "cli",
                {
                    "profile",
                    "metrics",
                    "chords",
                    "chordpro",
                    "placement",
                    "docx_io",
                    "notes",
                    "commands",
                },
            ),
```

Then install the script into the environment and check the lock file did not change:

```bash
uv sync
git diff --stat uv.lock
uv run sheets --help
```

Expected: `git diff --stat uv.lock` prints nothing (a console script is not part of the lock);
`uv run sheets --help` prints `usage: sheets [-h] <command> ...` and an empty `commands:`
list (or one listing `check`, when the rule checker plan ran first).

- [x] **Step 6: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_cli.py -q --no-testmon
uv run ruff check src/songsheets/cli.py src/songsheets/commands tests/unit/test_cli.py tests/fitness/test_pure_imports.py
uv run ruff format --check src/songsheets/cli.py src/songsheets/commands tests/unit/test_cli.py tests/fitness/test_pure_imports.py
uv run mypy src/songsheets/cli.py src/songsheets/commands tests/unit/test_cli.py
uv run lint-imports
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness -q --no-testmon
```

Expected: `11 passed`; ruff `All checks passed!` and `4 files already formatted`; mypy
`Success: no issues found in 3 source files` (4 when the rule checker's
`commands/check.py` is there); `Contracts: 2 kept, 0 broken.`; every fitness test passes,
with `cli` and `commands` now checked.

- [x] **Step 7: Commit**

```bash
git add src/songsheets/cli.py src/songsheets/commands/__init__.py tests/unit/test_cli.py pyproject.toml tests/fitness/test_pure_imports.py
```

```bash
git commit -m "feat(cli): add the sheets command line"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`ac61c5f`):** diverged — reconfigures any stream that offers reconfigure; reason: deep review Minor 6 (`06e8ef7`).

### Task 4: `sheets paragraphs`

Spec section 4.3 (the `paragraphs` row) and the two `sheets paragraphs` rows of section
12.4. The 12.4 notes file has six paragraphs with two blank ones among them; the test writes
it as eight Word paragraphs, one empty and one of spaces only. Their listing, worked out from
Task 1's hashes, is:

```text
1  Lorem ipsum             @dd14
2  Consectetur adipiscing  @da31
3  Eiusmod tempor          @93d4
4  Labore et               @311e
5  Aliqua enim             @04f4
6  Quis nostrud            @9410
```

**Files:**

- Create: `src/songsheets/commands/paragraphs.py`
- Test: `tests/unit/test_command_paragraphs.py` (create)
- Modify: `src/songsheets/cli.py` (register the command; shared)
- Modify: `README.md` (shared)

**Interfaces:**

- Consumes: `songsheets.notes.read_notes(path: Path) -> NotesFile` (`paragraphs`,
  `left_behind`), `rows`, `parse_range`, `service_option`, `NotesError`, `ParagraphRow`
  (Tasks 1 and 2); `songsheets.commands.Command`, `CommandError` and `songsheets.cli.main`
  (Task 3).
- Produces:
  - `songsheets.commands.paragraphs.COMMAND: Command` (name `"paragraphs"`)
  - `def format_rows(found: Sequence[ParagraphRow]) -> list[str]`
  - `def unread_notes(path: Path, left_behind: Mapping[str, int]) -> list[str]`
  - `cli.COMMANDS` holds `paragraphs.COMMAND` (`(paragraphs.COMMAND,)` on `main`;
    `(check.COMMAND, paragraphs.COMMAND)` with the rule checker plan)
  - The output the `service-files` skill copies from: rows `<n>  <two words>  @<hash>`, and
    for a range the one line `paragraphs <range> @<hash>`.

- [x] **Step 1: Write the failing tests**

Create `tests/unit/test_command_paragraphs.py`:

```python
"""Tests of `sheets paragraphs` (spec section 4.3, decision D18, test table 12.4).

Each notes file is a small Lorem Ipsum `.docx` written into the test's own temporary folder.
"""

from pathlib import Path

import pytest

from songsheets.cli import main
from songsheets.commands.paragraphs import format_rows, unread_notes
from songsheets.notes import ParagraphRow
from tests.docx_helpers import word_part, write_docx

SIX = (
    "Lorem ipsum dolor sit amet.",
    "Consectetur adipiscing elit sed.",
    "Eiusmod tempor incididunt ut.",
    "Labore et dolore magna.",
    "Aliqua enim minim veniam.",
    "Quis nostrud exercitation ullamco.",
)
"""The six paragraphs with text in the notes file of spec table 12.4."""

SIX_LISTED = (
    "1  Lorem ipsum             @dd14\n"
    "2  Consectetur adipiscing  @da31\n"
    "3  Eiusmod tempor          @93d4\n"
    "4  Labore et               @311e\n"
    "5  Aliqua enim             @04f4\n"
    "6  Quis nostrud            @9410\n"
)
"""What `sheets paragraphs` prints for ``SIX``."""


def six_paragraph_notes(folder: Path) -> Path:
    """Write the notes file of spec table 12.4: six paragraphs, with two blank ones among them."""
    path = folder / "lorem notes.docx"
    write_docx(path, [SIX[0], "", SIX[1], SIX[2], "   ", SIX[3], SIX[4], SIX[5]])
    return path


class TestFormatRows:
    """Tests of :func:`songsheets.commands.paragraphs.format_rows`."""

    def test_columns_line_up(self) -> None:
        """When numbers and words differ in width, format_rows should line up the hashes.

        Function under test: :func:`songsheets.commands.paragraphs.format_rows`
        """
        # Arrange
        found = [ParagraphRow(9, "Lorem ipsum", "dd14"), ParagraphRow(10, "Dolor", "a9a6")]

        # Act
        lines = format_rows(found)

        # Assert
        assert lines == [" 9  Lorem ipsum  @dd14", "10  Dolor        @a9a6"]

    def test_no_rows_give_no_lines(self) -> None:
        """When there are no rows, format_rows should return no lines.

        Function under test: :func:`songsheets.commands.paragraphs.format_rows`
        """
        assert format_rows([]) == []


class TestUnreadNotes:
    """Tests of :func:`songsheets.commands.paragraphs.unread_notes`."""

    def test_tables_and_text_boxes_are_noted(self) -> None:
        """When the reader skipped tables and pictures, unread_notes should note each kind.

        Function under test: :func:`songsheets.commands.paragraphs.unread_notes`
        """
        # Arrange
        path = Path("lorem.docx")

        # Act
        notes = unread_notes(path, {"tables": 2, "pictures": 1, "tabs": 4})

        # Assert
        assert notes == [
            f"note: {path}: text in tables (2 in this file) is not numbered or listed",
            f"note: {path}: text in pictures and text boxes (1 in this file) is not numbered "
            "or listed",
        ]

    def test_nothing_skipped_gives_no_notes(self) -> None:
        """When nothing that can hold text was skipped, unread_notes should return none.

        Function under test: :func:`songsheets.commands.paragraphs.unread_notes`
        """
        assert unread_notes(Path("lorem.docx"), {"tabs": 3}) == []


class TestMain:
    """`sheets paragraphs`, run through :func:`songsheets.cli.main`."""

    def test_six_paragraphs_are_listed(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the notes file has six paragraphs and two blanks, main should list six rows.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = six_paragraph_notes(tmp_path)

        # Act
        status = main(["paragraphs", str(path)])

        # Assert
        captured = capsys.readouterr()
        assert status == 0
        assert captured.out == SIX_LISTED
        assert captured.err == ""

    def test_no_third_word_is_printed(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the paragraphs are listed, main should print no paragraph's third word.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = six_paragraph_notes(tmp_path)

        # Act
        main(["paragraphs", str(path)])

        # Assert
        printed = set(capsys.readouterr().out.split())
        later_words = {word for text in SIX for word in text.split()[2:]}
        assert printed & later_words == set()

    @pytest.mark.parametrize(
        "extra",
        [pytest.param([], id="the list"), pytest.param(["2-3"], id="a range")],
    )
    def test_the_file_is_not_changed(self, tmp_path: Path, extra: list[str]) -> None:
        """When the paragraphs are read, main should leave the folder and the file as they were.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = six_paragraph_notes(tmp_path)
        before = path.read_bytes()
        modified = path.stat().st_mtime_ns

        # Act
        main(["paragraphs", str(path), *extra])

        # Assert
        assert path.read_bytes() == before
        assert path.stat().st_mtime_ns == modified
        assert sorted(tmp_path.iterdir()) == [path]

    @pytest.mark.parametrize(
        ("wanted", "expected"),
        [
            pytest.param("2-3", "paragraphs 2-3 @8bad\n", id="two paragraphs"),
            pytest.param("4", "paragraphs 4 @311e\n", id="after both blanks"),
            pytest.param("1-6", "paragraphs 1-6 @2ad3\n", id="all six"),
        ],
    )
    def test_a_range_prints_the_service_line(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], wanted: str, expected: str
    ) -> None:
        """When given a range, main should print only the service description's option.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = six_paragraph_notes(tmp_path)

        # Act
        status = main(["paragraphs", str(path), wanted])

        # Assert
        assert status == 0
        assert capsys.readouterr().out == expected

    @pytest.mark.parametrize(
        ("wanted", "message"),
        [
            pytest.param("9-12", "9-12 go past the end: the file has 6 paragraphs", id="past"),
            pytest.param("3-2", "3-2 runs backwards", id="backwards"),
            pytest.param("0", "start at 1", id="zero"),
            pytest.param("4 to 6", '"4 to 6" is not a paragraph number', id="badly written"),
        ],
    )
    def test_a_bad_range_fails_and_says_why(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], wanted: str, message: str
    ) -> None:
        """When the range is bad or past the end, main should print why and return 1.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = six_paragraph_notes(tmp_path)

        # Act
        status = main(["paragraphs", str(path), wanted])

        # Assert
        captured = capsys.readouterr()
        assert status == 1
        assert captured.out == ""
        assert captured.err.startswith("sheets paragraphs: ")
        assert message in captured.err

    def test_a_range_past_the_end_names_the_file(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the range goes past the end, main's message should name the notes file.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = six_paragraph_notes(tmp_path)

        # Act
        main(["paragraphs", str(path), "7"])

        # Assert
        assert str(path) in capsys.readouterr().err

    @pytest.mark.parametrize(
        ("name", "message"),
        [
            pytest.param("missing.docx", "cannot be read", id="no such file"),
            pytest.param("lorem.rtf", "a notes file is .docx, .md or .txt", id="another kind"),
        ],
    )
    def test_a_file_that_cannot_be_read_fails_and_names_it(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str, message: str
    ) -> None:
        """When the notes file cannot be read, main should name it and return 1.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = tmp_path / name
        if path.suffix == ".rtf":
            path.write_text("Lorem ipsum\n", encoding="utf-8")

        # Act
        status = main(["paragraphs", str(path)])

        # Assert
        captured = capsys.readouterr()
        assert status == 1
        assert str(path) in captured.err
        assert message in captured.err

    def test_a_file_with_no_text_says_so(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When no paragraph holds text, main should say so and succeed.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = tmp_path / "empty.docx"
        write_docx(path, ["", "  "])

        # Act
        status = main(["paragraphs", str(path)])

        # Assert
        assert status == 0
        assert capsys.readouterr().out == f"{path}: no paragraphs with text\n"

    def test_a_table_is_noted_and_its_text_not_numbered(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the notes file holds a table, main should note it and number only the rest.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = tmp_path / "table.docx"
        body = (
            f"<w:p><w:r><w:t>{SIX[0]}</w:t></w:r></w:p>"
            f"<w:tbl><w:tr><w:tc><w:p><w:r><w:t>{SIX[1]}</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
        )
        write_docx(
            path, parts={"word/document.xml": word_part("document", f"<w:body>{body}</w:body>")}
        )

        # Act
        status = main(["paragraphs", str(path)])

        # Assert
        captured = capsys.readouterr()
        assert status == 0
        assert captured.out == "1  Lorem ipsum  @dd14\n"
        assert captured.err == (
            f"note: {path}: text in tables (1 in this file) is not numbered or listed\n"
        )

    @pytest.mark.parametrize(
        "gap",
        [pytest.param("<w:br/>", id="a line break"), pytest.param("<w:tab/>", id="a tab")],
    )
    def test_a_line_break_or_a_tab_reads_as_a_space(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], gap: str
    ) -> None:
        """When words are split by a line break or a tab, main should hash one paragraph.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = tmp_path / "gap.docx"
        body = f"<w:p><w:r><w:t>Lorem ipsum</w:t>{gap}<w:t>dolor</w:t></w:r></w:p>"
        write_docx(
            path, parts={"word/document.xml": word_part("document", f"<w:body>{body}</w:body>")}
        )

        # Act
        main(["paragraphs", str(path)])

        # Assert
        assert capsys.readouterr().out == "1  Lorem ipsum  @9b3e\n"

    def test_a_markdown_notes_file_is_listed_as_typed(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the notes file is Markdown, main should list its paragraphs with markup kept.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        path = tmp_path / "lorem notes.md"
        path.write_text("# Lorem ipsum\n\nDolor sit amet,\nconsectetur elit.\n", encoding="utf-8")

        # Act
        status = main(["paragraphs", str(path)])

        # Assert
        assert status == 0
        assert capsys.readouterr().out == "1  # Lorem    @5e5e\n2  Dolor sit  @522a\n"
```

- [x] **Step 2: Run the tests and see them fail**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_paragraphs.py -q --no-testmon
```

Expected: a collection error, `ModuleNotFoundError: No module named
'songsheets.commands.paragraphs'`.

- [x] **Step 3: Write the command**

Create `src/songsheets/commands/paragraphs.py`:

```python
"""`sheets paragraphs <notes file> [<paragraphs>]`: number a notes file's paragraphs.

Spec section 4.3 and decision D18. Without a range it prints one row per paragraph: its
number, its first two words and its hash, and nothing more of its text (spec rule 7.1). With
a range it prints the one line a service description takes, ``paragraphs 4-6 @3f9a``, for the
`service-files` skill to copy. The notes file is a `.docx`, `.txt` or `.md` file, read by
``notes.read_notes``. It reads the file and writes nothing.
"""

import argparse
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from songsheets.commands import Command, CommandError
from songsheets.notes import (
    NotesError,
    ParagraphRow,
    parse_range,
    read_notes,
    rows,
    service_option,
)

_UNREAD = {"tables": "tables", "pictures": "pictures and text boxes"}
"""What ``read_docx`` leaves out that can hold a reading's text, and what to call it."""


def format_rows(found: Sequence[ParagraphRow]) -> list[str]:
    """Return one line per row: the number right-aligned, the two words, then ``@`` and the hash.

    The columns are padded so the hashes line up.
    """
    if not found:
        return []
    number_width = len(str(found[-1].number))
    words_width = max(len(row.first_words) for row in found)
    return [
        f"{row.number:>{number_width}}  {row.first_words:<{words_width}}  @{row.hash}"
        for row in found
    ]


def unread_notes(path: Path, left_behind: Mapping[str, int]) -> list[str]:
    """Return a note for each kind of content the reader skipped whose text is never numbered."""
    return [
        f"note: {path}: text in {what} ({left_behind[key]} in this file) is not numbered or listed"
        for key, what in _UNREAD.items()
        if left_behind.get(key, 0) > 0
    ]


def _add_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the notes file and the optional range."""
    parser.add_argument(
        "notes_file",
        type=Path,
        metavar="<notes file>",
        help="the service's notes file: .docx, .md or .txt (Markdown is read as plain text)",
    )
    parser.add_argument(
        "range",
        nargs="?",
        metavar="<paragraphs>",
        help="a paragraph number or range, such as 4 or 4-6: print the service description's line",
    )


def _run(args: argparse.Namespace) -> int:
    """List the paragraphs, or print the service line for a range."""
    path: Path = args.notes_file
    try:
        wanted = None if args.range is None else parse_range(args.range)
    except NotesError as error:
        raise CommandError(str(error)) from error
    try:
        notes = read_notes(path)
    except NotesError as error:
        raise CommandError(str(error)) from error
    for note in unread_notes(path, notes.left_behind):
        print(note, file=sys.stderr)
    paragraphs = notes.paragraphs
    if wanted is not None:
        try:
            print(service_option(paragraphs, wanted))
        except NotesError as error:
            raise CommandError(f"{path}: {error}") from error
    elif paragraphs:
        print("\n".join(format_rows(rows(paragraphs))))
    else:
        print(f"{path}: no paragraphs with text")
    return 0


COMMAND = Command(
    name="paragraphs",
    summary="number a service notes file's paragraphs and print their hashes",
    description=(
        "List the paragraphs of a service's notes file (.docx, .md or .txt): each one's "
        "number, first two words and hash. Blank paragraphs are not numbered; in a text file "
        "a paragraph is a run of lines that are not blank, and Markdown is read as plain "
        "text. A tab reads as a space. With a paragraph number or range, print "
        "the line a service description takes for that reading, such as 'paragraphs 4-6 @3f9a'. "
        "Reads the file and writes nothing."
    ),
    add_arguments=_add_arguments,
    run=_run,
)
```

- [x] **Step 4: Register the command in `cli` (shared file)**

In `src/songsheets/cli.py`, change the import line and the `COMMANDS` line to these two
lines:

```python
from songsheets.commands import Command, CommandError, paragraphs
```

```python
COMMANDS: tuple[Command, ...] = (paragraphs.COMMAND,)
```

If another plan's command is already there, it stays, with the commands in alphabetical
order. With the rule checker plan's `check`, the two lines are:

```python
from songsheets.commands import Command, CommandError, check, paragraphs
```

```python
COMMANDS: tuple[Command, ...] = (check.COMMAND, paragraphs.COMMAND)
```

- [x] **Step 5: Run the tests and checks and see them pass**

```bash
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_command_paragraphs.py tests/unit/test_cli.py -q --no-testmon
uv run ruff check src/songsheets/cli.py src/songsheets/commands tests/unit/test_command_paragraphs.py
uv run ruff format --check src/songsheets/cli.py src/songsheets/commands tests/unit/test_command_paragraphs.py
uv run mypy src/songsheets/cli.py src/songsheets/commands tests/unit/test_command_paragraphs.py
uv run lint-imports
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness -q --no-testmon
uv run sheets paragraphs --help
```

Expected: `34 passed`; ruff `All checks passed!` and `4 files already formatted`; mypy
`Success: no issues found in 4 source files` (one more each with the rule checker's
`commands/check.py`); `Contracts: 2 kept, 0 broken.`; every fitness test passes; the help
starts `usage: sheets paragraphs [-h] <notes file> [<paragraphs>]`.

- [x] **Step 6: Say in the README that the command exists (shared file)**

In `README.md`, add this section directly above `## Rules the toolkit keeps`. If the rule
checker plan already added the section (the same heading, the same sentence and the same
table header), add only this plan's row, keeping the rows in alphabetical order of command
(its `sheets check` row first, then this one). On a merge with that branch, keep the one
section and both rows in that order:

```markdown
## Commands built so far

Run them with `uv run sheets <command>`; `uv run sheets --help` lists them.

| Command | What it does |
|---|---|
| `sheets paragraphs <notes file> [4-6]` | Numbers the paragraphs of a service's notes file (`.docx`, `.md` or `.txt`; blank ones are skipped; Markdown is read as plain text) and prints each one's number, first two words and a short hash. With a paragraph number or range, prints the line a service description takes, such as `paragraphs 4-6 @3f9a`. Reads the file and changes nothing |
```

Run:

```bash
uv run pre-commit run markdownlint-cli2 --files README.md
```

Expected: `Passed`.

- [x] **Step 7: Commit**

```bash
git add src/songsheets/commands/paragraphs.py tests/unit/test_command_paragraphs.py src/songsheets/cli.py README.md
```

```bash
git commit -m "feat(paragraphs): add sheets paragraphs"
```

Then check it landed: `git log --oneline -1` shows the message above.

> **As built (`9f49e9b`):** matches plan.

## After the last task

- [x] Run the whole gate once, each line as `.claude/gate.json` lists it:

```bash
uv run ruff format --check .
uv run ruff check .
uv run lint-imports
uv run mypy
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest --no-testmon -q -m "not local"
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/fitness/ --no-testmon -n auto -q
python "$HOME/.claude/hooks/run_lock.py" -- uv run pytest -m local --no-testmon -q
```

Expected: every line passes. The `local` line needs the user's own settings
(`SONGSHEETS_RULES_DOC`) and fails, never skips, without them; this plan adds no `local`
test.

- [x] Try it once by hand on Lorem notes files in a new temporary folder (never on the
  user's own files, and never in the repository, so nothing is left to commit):

```bash
tmp="$(mktemp -d)"
uv run python -c "import sys; from pathlib import Path; from tests.docx_helpers import write_docx; write_docx(Path(sys.argv[1]), ['Lorem ipsum dolor sit.', '', 'Amet consectetur elit.'])" "$tmp/lorem notes.docx"
printf '# Lorem ipsum

Dolor sit amet,
consectetur elit.
' > "$tmp/lorem notes.md"
uv run sheets paragraphs "$tmp/lorem notes.docx"
uv run sheets paragraphs "$tmp/lorem notes.docx" 1-2
uv run sheets paragraphs "$tmp/lorem notes.md"
ls "$tmp"
rm -r "$tmp"
```

Expected: two rows, `1  Lorem ipsum ...` and `2  Amet consectetur ...`, each with a hash;
then one line `paragraphs 1-2 @....`; then `1  # Lorem    @5e5e` and `2  Dolor sit  @522a`;
`ls` lists only the two files written, so the command wrote nothing.

## Spec coverage

| Spec requirement | Where |
|---|---|
| D18 A: paragraph numbers and a hash of their text in the service description | Tasks 1, 2 (`reading_hash`, `service_option`) |
| 4.3: each paragraph's number, first two words and hash, nothing more (rule 7.1) | Task 1 (`rows`), Task 4 (`format_rows`; no-third-word test) |
| 4.3: with a range, the one hash in the service description's form | Task 2 (`service_option`), Task 4 (range tests) |
| 4.3: reads the file and writes nothing | Task 4 (`test_the_file_is_not_changed`) |
| 4.4: a paragraph is not empty or only white space, numbered from 1 | Task 1 (`numbered_paragraphs`, `text_paragraphs`) |
| User answers of 2026-12-08: a tab reads as a space; notes files may be `.txt` or `.md` (Markdown read as plain text) | Task 1 (`docx_io` `tab_text`, `read_notes`), Task 4 (tab and Markdown tests) |
| 4.4: `paragraphs 4` is one, `paragraphs 4-6` is three | Task 2 (`parse_range`, `pick`) |
| 4.4: a range past the end and a range written backwards are errors | Task 2, Task 4 |
| 4.4: the hash rule (trim, collapse white space, join by line feed, UTF-8, SHA-256, four digits) | Task 1 (`normalize`, `reading_hash`, with a hypothesis test) |
| 4.4: `paragraphs` with no hash is an error | Not here: it is a service description rule, in the `service` plan |
| 4.6 `service-files`: runs `sheets paragraphs` and copies numbers and hash | Task 4 fixes the output; the skill itself is build step 9 |
| 12.4: six paragraphs with two blanks: six rows, four-digit hashes, no third word, bytes unchanged | Task 4 |
| 12.4: `2-3` prints `paragraphs 2-3 @<hash>` | Task 4; "`service` accepts it" is the `service` plan's |
| 4.3: one `sheets` program; errors name the file, with a failing exit code | Task 3 (`cli.run`), Task 4 |
| Second review, decision 22 | Tasks 1 to 4 |

## Open questions for the user

1. **Tabs in notes files.** Answered 2026-12-08: read a tab as a space, now, before any
   service description is written (a real notes file has tabs inside a reading). Folded in:
   the opt-in `tab_text` keyword of `docx_io` (Task 1, Steps 1 to 4), which `read_notes`
   passes as `" "`; the default is unchanged for charts and the rule checker.
2. **Readings in tables.** Answered 2026-12-08: readings are never kept in tables. Table text
   stays unnumbered, and the command's note on standard error stays as a guard.
3. **Notes files that are not `.docx`.** Answered 2026-12-08: notes files are sometimes
   `.txt` or `.md`. Folded in: `read_notes` reads `.docx`, `.txt` and `.md` (UTF-8, Markdown
   as plain text) and refuses other kinds with an error naming the three (Task 1, Task 4).

No open questions remain.

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 1 | `b48e84e` | the `read_docx` and `from_bytes` docstrings put a blank line between the summary line and the new tab sentence; reason: ruff D205 rejects the sentence directly under the summary (implementer, review approved). Also diverged — the first two words also end at an em or en dash; reason: deep review Important 1, the user's decision of 2026-12-09 (no length cap) (`f9e5760`). Also diverged — `text_paragraphs` splits on `text.split("\n")` instead of `splitlines()`; reason: deep review (`06e8ef7`). Also diverged — `first_words` falls back to the white-space-split first words when the dash-aware split yields nothing, so a dashes-only paragraph shows its dashes; reason: an empty label for a divider line (`9cd01c9`). |
| 2 | `1d36f69` | range numbers are limited to six digits and a one-paragraph range past the end has its own wording; reason: deep review Minor 2 and 3 (`06e8ef7`). |
| 3 | `ac61c5f` | reconfigures any stream that offers reconfigure; reason: deep review Minor 6 (`06e8ef7`). |

## Resume State

- Last completed task: Task 4: `sheets paragraphs`
- Commit SHA: 48d39ef
- Checkboxes: 31/31 ticked
- Next task: none (plan complete)
- Known-failing tests / caveats: none. Final gate at 48d39ef: ruff format/check, lint-imports (2 kept), mypy clean; pytest not-local 1986 passed, fitness 162 passed, local 51 passed. scripts/plan_end_gate.py does not exist in this repo, so the plan's "After the last task" gate served as the plan-boundary backstop. The hand try matched the expected output.
