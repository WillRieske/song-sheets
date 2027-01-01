# `sheets build` compares a chord's printed spelling: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Spec:** `2026-12-31-large-print-chord-sizes-design.md` (section 3.1; tests in section 9)

**Goal:** When an existing chart prints `6-9` and the build prints `69`, `sheets build` says the
chart differs, and `--overwrite` backs it up and replaces it.

**Architecture:** `compare.chart_rows` gets a keyword, `exact_spelling`, which keeps a chord's
mark as printed. Only `commands/build.py` passes it. `compare_files`, which the import round trip
and `sheets check --against` use, keeps reading `6-9` and `69` as one chord.

**Tech Stack:** Python 3.12 standard library; pytest, ruff, mypy, run with `uv run`.

## Global constraints

- The repo is public: test words are Lorem Ipsum only. No song words, church names or license
  numbers.
- Test docs are in the When/should form, name the function under test, and use
  Arrange/Act/Assert.
- Run pytest with `--no-testmon` on the files named in a step. The commit gate runs the rest.
- Stage and commit in separate commands. Commit messages follow conventional commits and carry
  no attribution line.
- Do not change which words are chords, which lines are chord lines, or where marks are measured.

The code blocks are unified diffs against `26fdcd4`. They were run in a scratch copy on
2027-01-01. If a diff does not apply, the file moved: stop and report it. A blank context line has
lost its leading space.

### Task 1: `chart_rows` can keep the printed spelling

**Files:**

- Modify: `src/songsheets/compare.py` (`_marks`, `chart_rows`)
- Test: `tests/unit/test_compare.py`

**Interfaces:**

- Consumes: nothing.
- Produces: `chart_rows(document: Document, pages: Sequence[Page], name: str, *, exact_spelling: bool = False) -> tuple[Row, ...]`

- [x] **Step 1: Write the failing tests**

```diff
--- a/tests/unit/test_compare.py
+++ b/tests/unit/test_compare.py
@@ -73,11 +73,24 @@


 def rows_of(
-    document: Document, *, second_column_from: int | None = None, pitch: int = COLUMN_PITCH
+    document: Document,
+    *,
+    second_column_from: int | None = None,
+    pitch: int = COLUMN_PITCH,
+    exact_spelling: bool = False,
 ) -> tuple[Row, ...]:
     """Return a chart's rows, drawn by the helper instead of a renderer."""
     pages = drawn(document, second_column_from=second_column_from, pitch=pitch)
-    return chart_rows(document, pages, "Lorem - G.docx")
+    return chart_rows(document, pages, "Lorem - G.docx", exact_spelling=exact_spelling)
+
+
+def intro_line(chords_text: str) -> Line:
+    """Return a note line as a chart prints one: italic words, then bold chords."""
+    return Line(
+        runs=(Run("Intro: ", 11.0, italic=True), Run(chords_text, 12.0, bold=True)),
+        break_size=12.0,
+        break_bold=True,
+    )


 def words_row(
@@ -455,6 +468,71 @@
         # Assert
         words = [row for row in rows if row.kind is RowKind.WORDS]
         assert [mark.name for mark in words[0].marks] == expected
+
+    @pytest.mark.parametrize(
+        ("printed", "expected"),
+        [
+            ("C6-9  G", ["C6-9", "G"]),
+            ("C69  G", ["C69", "G"]),
+            ("C6-9/E  G", ["C6-9/E", "G"]),
+            ("16-9  5", ["16-9", "5"]),
+        ],
+    )
+    def test_exact_spelling_names_a_6_9_chord_as_printed(
+        self, printed: str, expected: list[str]
+    ) -> None:
+        """When exact_spelling is asked for, chart_rows should name a 6-9 chord as it is printed.
+
+        Function under test: :func:`songsheets.compare.chart_rows`
+        """
+        # Arrange
+        document = lorem(label("Verse 1"), chord_line(printed), lyric(WORDS))
+
+        # Act
+        rows = rows_of(document, exact_spelling=True)
+
+        # Assert
+        words = [row for row in rows if row.kind is RowKind.WORDS]
+        assert [(mark.name, mark.chord) for mark in words[0].marks] == [
+            (name, True) for name in expected
+        ]
+
+    def test_exact_spelling_makes_c6_9_and_c69_one_chord_added_and_one_removed(self) -> None:
+        """When exact_spelling is asked for, C6-9 over C69 should compare as two different chords.
+
+        Function under test: :func:`songsheets.compare.chart_rows`
+        """
+        # Arrange
+        build = lorem(label("Verse 1"), chord_line("C69   G"), lyric(WORDS))
+        existing = lorem(label("Verse 1"), chord_line("C6-9  G"), lyric(WORDS))
+
+        # Act
+        result = compare_rows(
+            rows_of(build, exact_spelling=True), rows_of(existing, exact_spelling=True)
+        )
+
+        # Assert
+        assert [note.name for note in result.added] == ["C6-9"]
+        assert [note.name for note in result.removed] == ["C69"]
+        assert result.over() == ()
+
+    @pytest.mark.parametrize("chords_text", ["C6-9", "C6-9 G"])
+    def test_exact_spelling_makes_a_note_with_a_6_9_chord_differ(self, chords_text: str) -> None:
+        """When a note line prints C6-9 and the build C69, exact_spelling should show a difference.
+
+        Function under test: :func:`songsheets.compare.chart_rows`
+        """
+        # Arrange
+        build = lorem(intro_line(chords_text.replace("6-9", "69")), lyric(WORDS))
+        existing = lorem(intro_line(chords_text), lyric(WORDS))
+
+        # Act
+        result = compare_rows(
+            rows_of(build, exact_spelling=True), rows_of(existing, exact_spelling=True)
+        )
+
+        # Assert
+        assert not result.same

     def test_only_a_chord_and_a_bar_outside_a_cue_are_chord_marks(self) -> None:
         """When a chord line has every kind of word, chart_rows should flag only chords as chords.
@@ -1853,3 +1931,18 @@
             CompareError, match=re.escape(f"{reference}: the file is larger than 10")
         ):
             compare_files(reference, sheet, chart=True, draw=_never_drawn)
+
+    def test_c6_9_and_c69_are_the_same_chord(self, tmp_path: Path) -> None:
+        """When one chart prints C6-9 and the other C69, compare_files should call them the same.
+
+        Function under test: :func:`songsheets.compare.compare_files`
+        """
+        # Arrange
+        old = _write_docx(tmp_path, "Lorem - old.docx", verse("C6-9  G"))
+        new = _write_docx(tmp_path, "Lorem - new.docx", verse("C69   G"))
+
+        # Act
+        result = compare_files(new, old, chart=True, draw=lambda path: drawn(read_docx(path)))
+
+        # Assert
+        assert result.same
```

- [x] **Step 2: Run them and see them fail**

Run: `uv run pytest --no-testmon -q tests/unit/test_compare.py`

Expected: every test that calls `rows_of` fails with `TypeError: chart_rows() got an unexpected
keyword argument 'exact_spelling'`. `test_c6_9_and_c69_are_the_same_chord` passes already: it
pins what must not change.

- [x] **Step 3: Add the keyword**

```diff
--- a/src/songsheets/compare.py
+++ b/src/songsheets/compare.py
@@ -224,14 +224,14 @@
     return any(word != "|" for word in words) and all(_is_chord(word) for word in words)


-def _marks(line: Line, lefts: Sequence[int]) -> tuple[Mark, ...]:
+def _marks(line: Line, lefts: Sequence[int], *, exact_spelling: bool) -> tuple[Mark, ...]:
     """Return each word of a chord line with where its first character was drawn.

     A word that is not a chord, a bar, a repeat count or part of an italic run (a cue) is
     not named by its text, which may be a song word: its mark is ``word <n>``, ``n`` being its
     place among the line's words, counting from 1. A word counts as italic only when every
     character of it is. A repeat count is a chord's companion and never a song word, so it
-    keeps its text.
+    keeps its text. A chord printed ``6-9`` is named ``69``, unless ``exact_spelling`` keeps it.
     """
     text = _text_of(line)
     italic = [run.italic for run in line.runs for _ in run.text]
@@ -242,7 +242,7 @@
         cue = all(italic[found.start() : found.end()])
         printable = cue or _is_chord(word) or _REPEAT_COUNT.fullmatch(word)
         chord = _is_chord(word) and not cue
-        name = word.replace("6-9", "69") if chord else word
+        name = word.replace("6-9", "69") if chord and not exact_spelling else word
         marks.append(Mark(name if printable else f"word {number}", lefts[drawn], chord))
         drawn += len(word)
     return tuple(marks)
@@ -273,7 +273,9 @@
     return "".join(kept), tuple(places)


-def chart_rows(document: Document, pages: Sequence[Page], name: str) -> tuple[Row, ...]:
+def chart_rows(
+    document: Document, pages: Sequence[Page], name: str, *, exact_spelling: bool = False
+) -> tuple[Row, ...]:
     """Return a chart's rows: text lines, lyric lines with their chords, chord-only lines.

     ``pages`` are the characters of ``document`` as LibreOffice drew it, and ``name`` is the
@@ -284,7 +286,9 @@

     The marks of a chord line are named by their words, except that a word which is not a
     chord, a bar, a repeat count or italic is named ``word <n>`` (see ``_marks``), so a bold
-    phrase over a lyric never prints song words.
+    phrase over a lyric never prints song words. ``6-9`` and ``69`` are one chord in two
+    spellings, and both are named ``69``; with ``exact_spelling`` each is named as it is printed,
+    for a caller that asks whether two pages look the same.

     A chord line at the bottom of one column and its lyric at the top of the next are one
     row: lines are paired by their order in the file, and each position is measured from its
@@ -321,12 +325,11 @@
         index += 2 if joined is not None else 1
         if joined is not None:
             key, letters = _letters(joined.line, lefts[current + 1])
-            marks = _marks(numbered.line, lefts[current])
+            marks = _marks(numbered.line, lefts[current], exact_spelling=exact_spelling)
             rows.append(Row(RowKind.WORDS, line_place(joined), key, marks, letters))
         elif chord_line and _chords_only(plain.split()):
-            rows.append(
-                Row(RowKind.CHORDS, line_place(numbered), "", _marks(numbered.line, lefts[current]))
-            )
+            marks = _marks(numbered.line, lefts[current], exact_spelling=exact_spelling)
+            rows.append(Row(RowKind.CHORDS, line_place(numbered), "", marks))
         else:
             rows.append(Row(RowKind.TEXT, line_place(numbered), " ".join(text.split())))
     return tuple(rows)
```

- [x] **Step 4: Run the tests and see them pass**

Run: `uv run pytest --no-testmon -q tests/unit/test_compare.py`

Expected: all pass.

- [x] **Step 5: Commit**

```bash
git add src/songsheets/compare.py tests/unit/test_compare.py
```

```bash
git commit -m "feat(compare): let a caller keep a chord's printed spelling"
```

> **As built (`3ff7c10`):** diverged — the note line test and the `chart_rows` docstring were rewritten after the commit; reason: branch review finding, the test's note line sat directly over a lyric, so it was not a note line of its own.

### Task 2: `sheets build` uses it

**Files:**

- Modify: `src/songsheets/commands/build.py` (`_rows`)
- Modify: `README.md` (the `69` sentence of the status list, and the `sheets build` row)
- Test: `tests/unit/test_command_build_write.py`

**Interfaces:**

- Consumes: `chart_rows(..., exact_spelling=True)` from Task 1.
- Produces: nothing later tasks use.

- [x] **Step 1: Write the failing tests**

```diff
--- a/tests/unit/test_command_build_write.py
+++ b/tests/unit/test_command_build_write.py
@@ -55,6 +55,27 @@
     "{end_of_verse}",
 )
 """A source with no road map and a verse of six lines, for the notes every build gives."""
+SIX_NINE = (
+    "{key: C}",
+    "{start_of_verse: Verse 1}",
+    "[G]Lorem ipsum [C69]dolor",
+    "{end_of_verse}",
+)
+"""A source whose last chord is a 69 chord, so the wider ``6-9`` moves no other chord."""
+SIX_NINE_CHARTS = pytest.mark.parametrize(
+    ("options", "name", "chord"),
+    [
+        pytest.param({"keys": ("C",)}, f"{SONG} - C.docx", "C", id="keyed"),
+        pytest.param({"numbers": True}, f"{SONG} - #.docx", "1", id="numbers"),
+        pytest.param(
+            {"keys": ("C",), "large_print": True},
+            f"{SONG} - C (large print).docx",
+            "C",
+            id="large print",
+        ),
+    ],
+)
+"""Each kind of chart: the build's options, the chart's name and its 69 chord's root."""


 def build(sample_songs: Path, **options: object) -> tuple[int, list[str]]:
@@ -91,6 +112,22 @@
     document = read_docx(path)
     first = replace(document.paragraphs[0], lines=tuple(lines))
     path.write_bytes(to_bytes(replace(document, paragraphs=(first, *document.paragraphs[1:]))))
+
+
+def respelled_6_9(path: Path) -> None:
+    """Save the chart at ``path`` with its one ``69`` printed ``6-9``, as charts had it before."""
+    lines = lines_of(path)
+    found = [
+        (i, j)
+        for i, line in enumerate(lines)
+        for j, run in enumerate(line.runs)
+        if run.text == "69"
+    ]
+    ((index, place),) = found
+    runs = list(lines[index].runs)
+    runs[place] = replace(runs[place], text="6-9")
+    lines[index] = replace(lines[index], runs=tuple(runs))
+    rewrite_first_paragraph(path, lines)


 def with_footer(path: Path) -> None:
@@ -264,6 +301,33 @@
         start = f"  {KEYED}: the existing file differs from this build: 1 chord moved"
         assert any(line.startswith(start) for line in said)
         assert f'    to write this build beside it: --as "{SONG} - G (new).docx"' in said
+        assert said[-1] == "nothing was written"
+        assert folder_state(sample_songs) == before
+
+    @SIX_NINE_CHARTS
+    def test_a_chart_that_prints_6_9_stops_the_run(
+        self, sample_songs: Path, options: dict[str, object], name: str, chord: str
+    ) -> None:
+        """When the existing chart prints 6-9 for 69, run_build should say so and write nothing.
+
+        Function under test: :func:`songsheets.commands.build.run_build`
+        """
+        # Arrange
+        write_song(sample_songs, SONG, *SIX_NINE)
+        build(sample_songs, **options)
+        respelled_6_9(sample_songs / SONG / name)
+        before = folder_state(sample_songs)
+
+        # Act
+        code, said = build(sample_songs, **options)
+
+        # Assert
+        assert code == 1
+        start = f"  {name}: the existing file differs from this build: "
+        assert f"{start}1 chord added, 1 chord removed" in said
+        assert LEGEND in said
+        assert any(line.endswith(f": {chord}69 removed") for line in said)
+        assert any(line.endswith(f": {chord}6-9 added") for line in said)
         assert said[-1] == "nothing was written"
         assert folder_state(sample_songs) == before

@@ -679,6 +743,34 @@
         assert difference < replaced
         assert not any("--as" in line for line in said)

+    @SIX_NINE_CHARTS
+    def test_overwrite_replaces_a_chart_that_prints_6_9(
+        self, sample_songs: Path, options: dict[str, object], name: str, chord: str
+    ) -> None:
+        """When the existing chart prints 6-9 for 69, --overwrite should back it up and replace it.
+
+        Function under test: :func:`songsheets.commands.build.run_build`
+        """
+        # Arrange
+        write_song(sample_songs, SONG, *SIX_NINE)
+        build(sample_songs, **options)
+        target = sample_songs / SONG / name
+        built = target.read_bytes()
+        respelled_6_9(target)
+        old = target.read_bytes()
+
+        # Act
+        code, first = build(sample_songs, **options, overwrite=True)
+        again, said = build(sample_songs, **options, overwrite=True)
+
+        # Assert
+        assert (code, again) == (0, 0)
+        assert any(line.endswith(f": {chord}6-9 added") for line in first)
+        assert target.read_bytes() == built
+        backups = list((sample_songs / SONG / "_backups").iterdir())
+        assert [backup.read_bytes() for backup in backups] == [old]
+        assert f"  {name}: the same as the existing file; left alone" in said
+
     def test_overwrite_a_read_only_target_stops_before_any_write(self, sample_songs: Path) -> None:
         """When a differing target is Read-only, --overwrite should stop with nothing written.

```

- [x] **Step 2: Run them and see them fail**

Run: `uv run pytest --no-testmon -q tests/unit/test_command_build_write.py -k 6_9`

Expected: 6 failed. The run says `the same as the existing file; left alone`.

- [x] **Step 3: Pass the keyword**

```diff
--- a/src/songsheets/commands/build.py
+++ b/src/songsheets/commands/build.py
@@ -587,6 +587,9 @@
 ) -> tuple[tuple[Row, ...], tuple[Row, ...], str]:
     """Return the build's rows, the existing file's rows, and what a changed line is called.

+    A chart's chords are named as they are printed (``exact_spelling``), so a chart that prints
+    ``6-9`` where the build prints ``69`` differs from it.
+
     Raises:
         CompareError: the existing chart has a page footer (refused before anything is drawn,
             so a missing LibreOffice is not reported for a file that cannot be compared), or
@@ -600,8 +603,10 @@
     with work_folder(quiet_removal=True) as folder:
         old = _copy(folder / "existing", target.name, existing_bytes)
         new = _copy(folder / "build", target.name, planned.data)
-        existing_rows = chart_rows(existing, draw(old), str(target))
-        built_rows = chart_rows(planned.document, draw(new), f"this build of {target.name}")
+        existing_rows = chart_rows(existing, draw(old), str(target), exact_spelling=True)
+        built_rows = chart_rows(
+            planned.document, draw(new), f"this build of {target.name}", exact_spelling=True
+        )
     return built_rows, existing_rows, _CHART_CHANGED


```

- [x] **Step 4: Run the tests and see them pass**

Run: `uv run pytest --no-testmon -q -n auto tests/unit/test_command_build_write.py tests/unit/test_command_build_large_print.py tests/unit/test_compare.py tests/unit/test_importers_round_trip.py`

Expected: all pass.

- [x] **Step 5: Update the README**

Replace "A 6-9 chord is written `69` on every sheet (`6-9` is still read from a source or a
chart)." with "A 6-9 chord is written `69` on every sheet (`6-9` is still read from a source or a
chart; `sheets build` counts an existing chart that prints it as different).", wrapped as the
lines around it are. In the `sheets build` row, replace "(a chart as LibreOffice draws it; a
difference of format counts)" with "(a chart as LibreOffice draws it; a difference of format
counts, and so does a chord printed `6-9` where the build prints `69`)".

- [x] **Step 6: Commit**

```bash
git add src/songsheets/commands/build.py tests/unit/test_command_build_write.py README.md
```

```bash
git commit -m "fix(build): replace a chart that prints 6-9 where the build prints 69"
```

> **As built (`0fa617d`):** matches plan.

### Task 3: Try it on a real chart, then close the plan

**Files:**

- Modify: `docs/superpowers/specs/2026-12-31-large-print-chord-sizes-design.md` (Status)
- Modify: `docs/superpowers/plans/2027-01-01-build-chord-spelling.md` (checkboxes)

**Interfaces:**

- Consumes: the `sheets build` of Task 2.
- Produces: nothing.

- [x] **Step 1: Build over a copy of an old chart**

Never run this step on the real Songs folder. Make a temporary Songs folder outside the repo. Copy
into it the one song folder whose `_backups` holds charts named `... before 69.docx`. Put the
keyed one back under the chart's own name. Set `SONGSHEETS_SONGS` to the temporary folder for
these commands only.

Run `uv run sheets build "<song>" --key D`.

Expected: exit status 1, `1 chord added, 1 chord removed`, `nothing was written`.

Run `uv run sheets build "<song>" --key D --overwrite`.

Expected: exit status 0, `replaced; the old file is in _backups as ...`.

Run it once more.

Expected: `the same as the existing file; left alone`.

- [x] **Step 2: Set the spec's Status and tick this plan**

Set the spec's Status line to exactly this, and leave its `child-plans` comment as it is:

```text
**Status:** implemented 2027-01-01 via `2027-01-01-build-chord-spelling.md`
```

Tick this plan's boxes. Commit as `docs(plan): close the build spelling plan`.

> **As built (`0fa617d`):** matches plan.

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 1 | `3ff7c10` | the note line test and the `chart_rows` docstring were rewritten after the commit; reason: branch review finding, the test's note line sat directly over a lyric, so it was not a note line of its own. |
