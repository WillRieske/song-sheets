# `fit`: column fitting by render-and-adjust: design spec

**Date:** 2026-12-26

**Status:** implemented 2026-12-27 via `2026-12-26-fit-column-fitting.md`

**Amended 2026-12-31** by `2026-12-31-fit-hand-compaction-design.md`: the column planner takes the place of the
second pass's step 5, a reading that would split moves to the next column, the lyrics file is
compacted too, and the bounds are 45 and 29 renders. The places are marked below.

**Parent spec:** `2026-11-21-song-sheet-tooling-design.md` (section 4.4 "Fitting in two
passes", "Findings from the 2026-12-20 service" and "Laying out the combined lyrics file";
the `fit` row of section 4.2; the `sheets service` and `sheets large-print` rows of section
4.3; the "Column fitting" row of section 6; section 11 build step 6; the fitting rows of
section 12). House format: `docs/song-sheet-formatting-rules.md`, 3A items
9, 9a to 9e, 10 and 11a to 11b.

## Summary

Today `sheets service` puts a column break before every song after the first and stops there.
Nobody checks where the text really lands: a song longer than its column runs on into the
next one wherever the column happens to end, which can part a chord line from its words, and
a last page that holds three lines stays a page.

This piece adds `fit`. It draws the file with the program the user prints from, reads from
the drawn pages where every line landed, changes the layout, and draws it again, until the
layout holds the rules or a fixed number of tries is used up.

For example: a service's third song is two lines too long for its column. `fit` draws the
file and sees the song's CCLI line at the top of the next column. It removes the small blank
line under the song's header and the one above its CCLI line, draws the file again, and sees
the whole song in one column. The run prints `removed the blank lines at the edges of Lorem
Title Three`.

What is built:

1. **Reading a drawn file.** Where each line of the document landed: page, column, height.
2. **The first pass** (rules 9a): every column is checked. A column a line or two too long
   is closed up; a song that still does not fit moves to the next column, or is divided at a
   section label when it is alone in its column.
3. **The second pass** (rules 9b to 9d): when the last page is less than half full and the
   earlier pages have room for its text, space is trimmed one step at a time until the page
   count drops by one. If it never drops, the first-pass layout is put back.
4. **The lone last column** (rules 9e): a last page with text in only its left column gets one
   more column break, so the text sits on the right.
5. **The combined lyrics file** (rules 11a, 11b): the first pass, then blank lines are added
   before readings and hymn titles while the page count stays the same.
6. **The commands.** `sheets service` fits both files it builds. `sheets large-print` fits
   the large print copy when no `large-print.json` gives a layout. Both take `--no-fit`.

The one thing a person should check afterward is how the pages look.

## Key terms

| Term | Meaning |
|---|---|
| **Render** | One run of OnlyOffice (or LibreOffice) and Ghostscript on a file, giving its pages and where every character was drawn. About 4 to 5 seconds (measured 2026-12-26 on the example combined file). |
| **Block** | One item of a combined file: the date, a service section, a reading, a hymn title or a song. It is one paragraph or a few. Not the slide-sized block of a lyrics sheet (rules 3.1 item 1), which this spec calls a stanza. The class is `OutlineBlock`, since `compose.roadmap.Block` is the slide block. |
| **Outline** | A combined file as its blocks in order, with its page setup and footer. The document is made from it. |
| **Landing** | Where one line of the document was drawn: its page, its column, and how far down. |
| **Group** | The paragraphs from one column break to the next: whole blocks, or the part of a divided song after its break and the blocks under it. A group starts at the top of a column. |
| **Too long** | A group is too long when its last line lands in a later column than its first. |
| **Overflow** | The drawn lines of a group that land after its first column. |
| **Close-up** | A change that removes a line of white space without removing words (rules 9a). |
| **Division point** | A line a song may be divided before: a section label in a chart. A song of the lyrics file has none (decision F16). |
| **Parted pair** | A chord line that is the last line of a column with its lyric line at the top of the next. Never allowed (rules 9d). |
| **Step** | One change of the second pass, followed by one render. |

## 1. Where `fit` sits

A new package, `songsheets.fit`, in a layer of its own between `commands` and
`compose | compare` (one line added to the import-linter layers contract in `pyproject.toml`).
It imports `compose`, `check` (for `is_chord_line`, `is_ccli_line`, `is_label`), `docx_io`,
`metrics`, `profile` and `render`.

| Module | Job | Pure |
|---|---|---|
| `compose/model.py` (added to) | `OutlineBlock`, `BlockKind`, `Outline`; `is_layout_note` also accepts a note that ends in `check the layout` | yes |
| `compose/combined.py` (changed) | `chords_outline`, `lyrics_outline`; `combined_chords` and `combined_lyrics` build their document from them | yes |
| `compose/large_print.py` (changed) | `large_print_outline(packet, layout) -> tuple[Outline, notes]`; `large_print_copy` becomes `Built(outline.document(), notes)` | yes |
| `fit/landing.py` | `Landing`, `Measured`, `measured(document, pages)` | yes |
| `fit/steps.py` | The changes to an outline: close-ups, dividing, breaks, joining a reading's lines, abbreviating a book, blank lines | yes |
| `fit/passes.py` | `fit_chords`, `fit_lyrics`: the passes, working through a `Measure` function they are handed | yes |
| `fit/rendering.py` | `render_measure`: writes the document into a work folder, renders it, returns `Measured` | no |

"Pure" means no file and no program: the passes take `measure: Callable[[Document],
Measured]`, so every rule of the passes is tested with a simulated renderer, and the real one
is one small function.

### Blocks and the outline

```python
class BlockKind(enum.Enum):
    DATE = "date"
    SECTION = "section"   # chords file: a service section, with its reading when it has one
    READING = "reading"   # lyrics file: [section heading,] reference, text
    HYMN = "hymn"         # lyrics file: a hymnal song's title-and-number line
    SONG = "song"

@dataclass(frozen=True)
class OutlineBlock:
    kind: BlockKind
    name: str                          # for reports: a title, a heading; never words of a song
    paragraphs: tuple[Paragraph, ...]

@dataclass(frozen=True)
class Outline:
    blocks: tuple[OutlineBlock, ...]
    page: PageSetup
    footer: Footer | None
    default_size: float
    sheet: SheetProfile                # sizes and column width

    def document(self) -> Document: ...  # the blocks' paragraphs in order
```

`chords_outline(day, parts, sheet)` returns exactly the paragraphs `combined_chords` makes
today, grouped; `combined_chords` becomes `Built(chords_outline(...).document(), ())`, so the
files are byte for byte what they were when nothing is fitted. The same holds for
`lyrics_outline` and `large_print_outline`. `large_print_outline(packet, layout)` does all
that `large_print_copy` does today, the layout's marks included, and returns the notes
beside the outline; with no layout file the command passes `Layout()`, as today. A song's
`name` is its title without the hymnal number; a section's is its heading (`CTW`); a
reading's is its reference; the date's is `the date`.

`fit` reads a block's structure from its lines with the predicates the checker already has:

- A **section label** line of a chart: `compose.large_print._label_of` gives a label. That
  function moves to `compose/text.py` as `label_of`, so both users share it.
- A song's **header blank line**: its first blank line. Its **CCLI blank line**: the blank
  line directly above its last line with text, when that line is a CCLI line
  (`check.is_ccli_line`).
- A section's **heading** is its first line and its **text** the lines after it
  (`readings.section_lines` builds it so).
- A **stanza start** in a lyrics song: a line with text directly after a blank line, other
  than its CCLI line (which has a blank line above it, and is never a place to divide).

## 2. Reading a drawn file

`measured(document, pages) -> Measured` walks the document's lines and the drawn characters
together, as `compare._line_lefts` does: Ghostscript gives the characters in the order of the
file's own text (measured again on 2026-12-26 on a combined file: true of LibreOffice for all
902 characters; OnlyOffice writes each page's footer first, LibreOffice last).

1. **The footer is set aside.** A character is the footer's when its baseline is lower than
   `page_height - footer_distance - <the footer's largest size>` (in the measured file the
   footer's baseline is 753.5 pt and the lowest body line 541 pt; no body line can be drawn
   in the footer's own band). A document with no footer skips this.
2. **Each line gets a landing.** White space is skipped on both sides. A line with no text
   (a blank line) has no landing. A line's landing is

   ```python
   @dataclass(frozen=True)
   class Row:
       page: int          # from 1
       column: int        # from 0
       baseline: int      # millipoints from the page top

   @dataclass(frozen=True)
   class Landing:
       rows: tuple[Row, ...]   # the drawn lines its characters are on, first to last
   ```

   A character starts a new row when its page or column differs from the row's, or its
   baseline is more than 5.5 pt below the row's; a superscript, which sits higher than its
   line, stays in its row. A line that wraps has two rows or more.

   The column comes from the character's left edge and the page setup, worked out as
   `compare._Columns` does. `fit/landing.py` has its own few lines for it. The layers would
   let `fit` import `compare`, but `_Columns` is private and `compare` is not changed by
   this piece, so it cannot be made public.
3. **A mismatch is an error.** If the drawn characters are not the document's, in number or
   order, `measured` raises `FitError` naming the paragraph and line numbers, never the text
   (rule 7.1). So does a superscript or symbol the renderer drew as other characters.

`Measured` holds the page count, the landings keyed by `(paragraph, line)`, and the height
of a column's text area in millipoints. That height comes from the page setup: from the top
margin down to the bottom margin, or down to the footer's top (`footer_distance` plus the
footer's line height) when that is higher, as it is in both combined files. From them `fit`
works out:

- where a block or a group starts and ends;
- a group's **overflow**: the count of distinct `(page, column, baseline)` of its characters'
  lines that are after the group's first column (a wrapped line counts once per drawn line);
- **parted pairs**: a chord line (`check.is_chord_line`) whose landing column differs from
  the next text line's;
- how **full** a column is: the lowest baseline in it, less the top margin;
- whether the last page has text in its right column.

## 3. The first pass (rules 9a)

The pass first makes sure the layout is the roomy one of decision D5. In `fit_chords`, the
first paragraph of every `SONG` block after the first gets a column break. The chords
outline already has these breaks, so this changes nothing there; the large print outline has
none (`large_print_outline` drops the regular file's breaks), so it gets them here. In
`fit_lyrics` nothing is added: `combined_lyrics` already starts every song printed in full
with a column break, the first one too. Then, in a loop, each round starting with one render (a round that changed nothing, because it gave a group up, does not draw
again):

1. Measure. Find the first **problem** in file order: a group that is too long, or a parted
   pair. With none, the pass is done.
2. Fix it with the first of these that applies, then go to 1. Each is tried at most once per
   group:

   | # | When | What | Report |
   |---|---|---|---|
   | a | The overflow is 1 or 2 drawn lines and the group has a section whose text starts on the line under its heading | In every such section of the group, the text starts on the heading's line (the two lines become one, a space between) | `started the text on the heading's line: <heading>` per section |
   | b | The overflow is 1 or 2 drawn lines and the group has a song with a header blank line or a CCLI blank line | Those two blank lines are removed from every song of the group | `removed the blank lines at the edges of <song>` per song |
   | c | Otherwise, or a and b were used and the group is still too long | See below | |

   For c, the changes a and b made to this group are put back first when they did not make
   it fit (they are kept when the group fits). Then the block that holds the group's first
   drawn line after its first column decides (the block the column's end falls in):

   - **A song that is not the first block of its group** (the first song, under the date and
     the call to worship): it gets a column break, `moved <song> to the next column`.
   - **A song that starts its group**: it is divided before the last division point at or
     before its first line in the next column. It is never divided before its first line,
     nor before its first division point, so the title and header lines are never left
     alone at the bottom of a column; a song whose only such point is its first one is
     treated as having no division point to use (below). The paragraph is
     split there and the second part starts with a column break; the blank line above the
     label stays at the bottom of the first column, as rules 2.8 item 3 has it for a single
     chart. `divided <song> before <label>`. The second part is a group of its own and is
     checked like any other, so a song three columns long is divided twice.
   - **A song with no division point to use** (one section longer than a column): if a pair
     is parted, the column break goes before that chord line, `divided <song> inside a
     section, before a chord line`; otherwise the song is left to run on and the report says
     `<song> is too long for one column and has no section label to divide at; check the
     layout`. That group is not looked at again.
   - **A section, a reading or the date**: (2026-12-31: a section or reading that fits in one
     column and is not first in its group moves to the next column first, unless that adds a
     page.) Text that wraps into the next column is allowed.
     The group is left as it is, with `<name> runs on into the next column; check the
     layout`, and not looked at again.
3. A **parted pair** inside a group that is otherwise not too long cannot happen (a group
   that is not too long is in one column); it is always fixed through c.

Every report that ends in `check the layout` is a layout note, so the command prints it under
its `check the layout:` heading. Today `compose.is_layout_note` accepts only a note that ends
in `wider than the column and is not cut` (`compose/model.py`); this piece makes it accept
both endings. No note of `sheets build` ends in `check the layout`, so its output is unchanged.

**Bound.** The first pass uses at most `FIRST_PASS_RENDERS = 20`. When they are used up, the
layout of the last render is kept, with `column fitting stopped after 20 renders; check the
layout`. When the time limit of section 7 ends it instead, the report is `column fitting
stopped after <s> seconds; check the layout`.

## 4. The second pass (rules 9b to 9d): the chords file and the large print copy

It runs only when all three hold in the first pass's last measurement:

1. The file has two pages or more.
2. **The last page is less than half full**: the text heights of its two columns together
   are less than one column's height.
3. **There is white space earlier**: the free height of the columns on the earlier pages,
   added up, is at least the text height on the last page.

Otherwise nothing is trimmed and nothing is reported.

The steps are tried in this order. Each is one change and one render. After each render:
if a pair is parted or a song crosses a column's end anywhere but directly before a division
point, the step is undone (for a song whose break was just removed, the song is first divided
as a song that starts its group is in 3c, and drawn once more; if a limit is still broken,
both changes are undone). Only a parted pair or a crossing that the first pass's result did
not have counts: a song the first pass left to run on, or divided inside a section, does not
make every step fail. If the page count is lower and the limits hold, the pass stops and
keeps every step made so far.

| Order | Step (one per item, in file order) | Report |
|---|---|---|
| 1 | **A reading is run together.** Neighboring text lines of one reading become one line, a space between, verse numbers kept as superscripts. A line that starts with `All:` is never joined to the line before it and no line is joined onto it, so each change of speaker still starts a line. A reading with nothing to join is no step. | `ran the reading together: <heading>` |
| 2 | **A book name is abbreviated** in a reading heading that is wider than the column (measured with `metrics`): the first book name in its reference that the table below abbreviates, then the next, until it fits or none is left. Since 2026-12-31 the build does this before fitting (`2026-12-31-two-hymnals-design.md` section 5), so this step seldom finds anything to do. | `abbreviated the reference of <heading>` |
| 3 | **Close-up a** of the first pass, for each section not yet closed. | as in the first pass |
| 4 | **Close-up b**, for each song whose edge blank lines are still there. | as in the first pass |
| 5 | (2026-12-31: replaced by the column planner.) **A song starts under the item before it**: its column break is removed. Songs are taken from the last to the first, since the last page is the one to empty. The first song has no break to remove. | `<song> starts under the item before it` |

The second step of the parent's list, "where a song's CCLI song line and license line are
printed apart, join them with a semicolon", has nothing to act on in these files: a combined
file prints the license number once, in the footer, and every song's CCLI line already stops
before it (rules 1.5 item 4). It is not built (decision F6).

**When the count does not drop.** After the last step, or when the bound is reached, every
step is undone and the first-pass layout is the result, with `the second pass was tried and
undone: the page count stayed at <n>`. When it drops: `the second pass saved a page: <n> pages
to <n-1>`, after the steps' own reports.

**Limits** (rules 9d). No step removes or changes a line inside a song's sections. A verse
may be split across pages only at a division point.

**Bound.** `SECOND_PASS_RENDERS = 16`.

### Book abbreviations

`compose/references.py` (until 2026-12-31 `fit/steps.py`) holds one table, the traditional
abbreviations with a period, which the rules
document's own example follows (`2 Cor.`): Gen., Ex., Lev., Num., Deut., Josh., Judg.,
1 Sam., 2 Sam., 1 Chron., 2 Chron., Neh., Esth., Ps. (for `Psalm` and `Psalms`), Prov.,
Eccles., Song of Sol. (for `Song of Solomon`), Isa., Jer., Lam., Ezek., Dan., Hos., Obad.,
Mic., Nah., Hab., Zeph., Hag., Zech., Mal., Matt., Rom., 1 Cor., 2 Cor., Gal., Eph., Phil.,
Col., 1 Thess., 2 Thess., 1 Tim., 2 Tim., Philem., Heb., Jas., 1 Pet., 2 Pet., Rev. A book
not in the table (Ruth, Job, Mark, Luke, John, Acts and the other short names) is left as
it is. A name is matched as a whole word at the
start of the reference or after `;` and a space.

## 5. The lone last column (rules 9e)

After the passes, when the file has two pages or more and the last page has text only in its
left column: the first line of that page must be the first line of a paragraph or a division
point. Then a paragraph holding one blank line at the spacer size, with a column break, is
put in front of it, and the line's own paragraph starts with a column break too (it is split
there when the line is a division point). This is the form `sheets large-print` already
writes for `"right_column": true`. One render checks it: the page count is the same and the
line is now in the right column, or the change is undone. Report: `the last page's one column
was moved to the right`. When the page starts at any other line: `the last page holds one
column; check the layout`.

**Bound.** 1 render.

## 6. The combined lyrics file (rules 11a, 11b)

**First pass.** As section 3, with the lyrics file's blocks. Fix a never applies (a reading's
heading is a paragraph of its own there). Fix b applies as in the chords file: a slide lyrics
sheet has a spacer after its header lines and one before its CCLI line
(`compose/lyrics.py`), and rules 11a asks for the first pass of item 9. The spacers between
stanzas are never removed: they mark the slides (rules 3.1 item 2).

A lyrics song is never divided (decision F16). A song that is not the first block of its
group is still moved to the next column, which changes no paragraph. A song that starts its
group and is longer than a column is left to run on, with `<song> is too long for one
column; check the layout`, and its group is not looked at again.

(2026-12-31: before the spreading, the column planner of `2026-12-31-fit-hand-compaction-design.md`
may start a song under the item before it when that saves a page.)

**Spreading the page.** There is no trimming pass and no lone-last-column step. After the
first pass, the candidates are every `READING` and `HYMN` block that is not the first line of
a column in that layout. Each can get one blank line in front of it: a paragraph of its own
holding one empty line at the text size, with no space after it. (It is a paragraph of its
own, not a line of the heading's paragraph, because the bulletin command tells a reading's
heading by its being a one-line paragraph.)

1. Add all of them and render. If the page count is the same and every block still starts in
   the page and column it did, keep them.
2. Otherwise search for the largest number `k` of candidates, taken from the top of the file,
   that passes the same test, by halving. With `n` candidates `k` is one of `0` to `n - 1`,
   so that is at most `ceil(log2(n))` renders more: 6 in all for 32 candidates.

Report: `added <k> blank lines to spread the page` when `k` is 1 or more; nothing when it is
0 or there are no candidates.

**Bound.** `FIRST_PASS_RENDERS` for the first pass and `SPREAD_RENDERS = 6` for the
spreading; with more than 32 candidates the search stops at the best `k` found.

## 7. The renderer, the bounds and cleaning up

**Which program.** OnlyOffice, because the user prints from it and its page breaks are the
ones that count (finding 2 of the 2026-12-20 service). When OnlyOffice or its font index is
not found, LibreOffice is used and the reports start with `fitted with LibreOffice, because
OnlyOffice was not found; OnlyOffice may break pages differently`. When neither is found, or
a render fails, times out or cannot be matched to the document, the file is written
unfitted, exactly as today, with `column fitting was not done: <reason>`. Fitting never stops
a build.

**Bounds, per file.**

| File | Renders at most |
|---|---|
| Combined chords file, large print copy | 20 + 16 + 1 = 37 |
| Combined lyrics file | 20 + 6 = 26 |

A second bound is time: when `FIT_TIME_LIMIT_S = 300` seconds have passed since a file's
fitting began, no further render is started; the pass in hand ends as it does when its render
bound is reached. A typical service needs 1 to 4 renders per file.

**Cleaning up.** `render_measure` writes the document's bytes into `render.process.
work_folder()` and renders it there; the folder is removed when the measurement is returned
or fails. Every program runs through `render`, inside its job object with its time limit, so
none outlives the command. `fit` starts no process of its own.

## 8. The commands

### `sheets service`

`plan_service` gains `measure: Measure | None = None`. With one, the chords outline goes
through `fit_chords` and the lyrics outline through `fit_lyrics` before the bytes are made;
with none it builds as today. `run_service` passes the real one unless `--no-fit` is given.
`Plan` gains one entry per fitted Word file: its name, the renders used and its reports.
The reports of each file go to `warn`, with the notes, after the hymnal line, under a
heading:

```text
column fitting, 1-4-26 chords.docx (3 renders):
  removed the blank lines at the edges of Lorem Title Three
```

A file with no report prints `column fitting, <file> (1 render): nothing to change`.
Layout notes join the existing `check the layout:` list. Everything else about the command
(judging, backups, page counts) is unchanged; a fitted file is judged against the file on
disk like any other build.

### `sheets large-print`

With a layout file (`--layout`, or `large-print.json` beside the packet) the command works as
today and nothing is fitted: a person's layout wins. With none, the copy's outline goes
through `fit_chords` (all three parts), and the reports print the same way. `--no-fit` builds
the unfitted copy, as today's run without a layout file does.

Rules 10 says the large print fitting starts again from the first pass, with the regular
file's blank lines and column breaks removed. `large_print_outline` drops the breaks, the
lone-last-column spacer and runs of three or more blank lines (`normalize_blank_lines`), and
`_rejoined` puts a divided song back together. What the regular file's fitting removed or
joined is not put back, because the command reads the finished file: a heading closed up
onto its text, a song's removed edge spacers, a reading run together, an abbreviated book.

`large_print_outline` marks a paragraph as a `SONG` when its first line is a title (the
`titles` set `_enlarged` already returns), the first paragraph as the `DATE`, and any other as
a `SECTION`.

### Not changed

`sheets build` (a single chart has no column fitting; `build --large-print` is the next
piece). `cli.py` (no new command).

## 9. Decisions

| # | Decision | Why |
|---|---|---|
| F1 | `fit` is a package above `compose`, with pure passes and one rendering function. | The passes are rules; they must be testable without a renderer, and CI has no OnlyOffice. |
| F2 | The composers hand over an outline of blocks; `fit` does not guess what a paragraph is from its looks. | A pasted chart or a large print size would fool a guess. |
| F3 | Fitting is on by default in `sheets service`, with `--no-fit`. | The parent's build step 6 makes it part of the build; the flag is for a quick rebuild. |
| F4 | A render that fails never stops the build; the file is written unfitted with a note. | A Sunday's files must still come out on a machine with a broken renderer. |
| F5 | "A line or two" is an overflow of 1 or 2 drawn lines. "Less than half full" and "white space earlier" are the two measures of section 4. | The parent names the conditions and gives no numbers. |
| F6 | The CCLI semicolon join is not built. | Nothing in a combined file has the two lines to join (section 4). |
| F7 | A responsive reading's lines are joined only between changes of speaker, and a first text line that starts with `All:` is never moved onto the heading's line. | The parent says its short lines "may" be joined; joining across an `All:` would hide who reads. |
| F8 | Book abbreviations are the traditional ones with a period, in one table. | The rules document's one example (`2 Cor.`) follows that style; the user can correct a row. |
| F9 | In the lyrics file the page count after the first pass is taken as the lowest. | The parent gives the lyrics file no trimming pass. |
| F10 | A blank line of the lyrics file is a paragraph of its own. | The bulletin command reads a one-line bold paragraph as a reading's heading. |
| F11 | `sheets large-print` fits only when no layout file is found. | The parent keeps the layout file "until `fit` can choose"; a layout a person wrote must still win. |
| F12 | Findings 3 to 6 of the 2026-12-20 service are not built here: (3) is what the passes do after every change; (4) and (6) are already in `compose.large_print`; (5), a blank line one point smaller, is left to the layout file. | Named so nobody takes them as forgotten. |
| F13 | The column starts of the 2026-11-22 and 2026-12-06 services in the parent's section 12 are not measured again here. | They need the user's own service files; the rows get a dated remark instead. |
| F14 | (Replaced 2026-12-31 by H5 of the compaction spec.) `fit` never splits a verse: a song crosses a column or a page only directly before a section label. | The parent and rules 9d allow a verse split across a page when that is what saves the page. That is a judgment about how a verse reads, so it is left to a person; `fit` is stricter than the rule, not against it. |
| F15 | The large print copy of a fitted regular file keeps that file's close-ups: a heading closed onto its text, removed edge blank lines, a reading run together, an abbreviated book. | `sheets large-print` reads the finished file by design, so that an edit made there carries over; it cannot tell a close-up from an edit. |
| F16 | In the combined lyrics file `fit` never divides a song. A song longer than a column runs on and is reported. | Dividing makes the song two paragraphs. The bulletin command tells a song by a paragraph whose first line is all bold, so it would not read the second part as the song's words (found in the review of the build, 2026-12-27). Rules 11a asks that a song not be split across columns; when a song is longer than a column that cannot be had without a change to the bulletin command, which is the user's call. |

## 10. Changes to the parent spec

- Section 11 table, row "`fit` (column fitting)": the plan's file name, and its state.
- Section 4.4, "Fitting in two passes": a dated sentence pointing at this spec for the
  numbers (F5), the bounds, and what is not built (F6).
- Section 4.4, "Large print from the finished file": `large-print.json` is used when it is
  there; without it `fit` chooses.
- Section 4.3 rows of `sheets service` and `sheets large-print`: `--no-fit`.
- Section 4.2, the `fit` row: the package `songsheets.fit` and its modules; splitting wide
  lines and keeping a title on one line are already done in `compose` (`placement`,
  `compose.header.with_hymnal`, `compose.large_print`).
- Section 6, the "Column fitting" row: `fit` reads where every line landed, not only each
  title, and the row points at this spec.
- Section 12, the two column-start rows: the remark of F13.
- README: the `sheets service` and `sheets large-print` rows and the status line.

## 11. Testing

Unit tests need no program. They use a **simulated renderer** in `tests/fit_helpers.py`:
it lays a document's lines into columns of a given number of lines (a line wraps by its
measured width against the column width; a paragraph's space after counts as a fraction of
a line; a column break starts a column) and returns the `Page` and `Char` values a render
would, footer included. `measured` reads those, so the passes are tested through the same
code that reads a real render.

| What | Test |
|---|---|
| `measured` | landings of a two-column, two-page simulated file; a wrapped line across a column; a blank line has none; the footer before or after the body is set aside; a missing or changed character raises `FitError` without the text |
| Outlines | `chords_outline(...).document()` equals what `combined_chords` returned before, on the existing combined tests' inputs; the same for lyrics and large print |
| Each step of `fit/steps.py` | the lines before and after; a reading with `All:` lines; a heading that fits is not abbreviated; dividing keeps the blank line at the bottom of the first part |
| First pass | the parent's rows: one line too long with a section heading, fixed by a, no song moved; still too long, fixed by b, no line inside a section removed; a and b put back when c is needed; first song moved to the next column; a long song divided before a label, twice when three columns long; a song whose first section alone is longer than a column is not divided before that section, so its title is not left alone; a parted pair with no label to divide at; a section that runs on is reported and left; the render bound and the time limit each stop the loop with their report; the large print outline gets a break before every song after the first, and the chords outline is unchanged by that |
| Second pass | not run when the last page is half full or more, on one page, or with no white space earlier; a reading run together first and the pass stops as soon as the count drops; later steps used when that is not enough; undone with the report when nothing drops the count; a step that parts a pair is undone alone; a song whose break is removed is divided at a label; a song the first pass left to run on does not make the steps fail; the bound undoes every step |
| Lone last column | moved right and kept; undone when the page count changes; not tried on one page |
| Lyrics file | fix b removes a song's header and CCLI spacers and no spacer between stanzas; every candidate gets a blank line when the count holds; more than 32 candidates stop at 6 renders; only `k` when more would add a page; none when one would; a candidate at the top of a column gets none; the count is reported |
| After either pass, on every test above | no parted pair in the result |
| `plan_service` | with a simulated `measure`: the reports, the fitted bytes; with none: bytes as before |
| Renderer and failures (`render_measure` with stand-in programs) | OnlyOffice missing: LibreOffice is used and the first report says so; neither found, a render that fails, times out or does not match: the unfitted bytes, with `column fitting was not done: <reason>`; the work folder is gone afterward |
| `is_layout_note` | true for a note ending in `check the layout` and for one ending in `wider than the column and is not cut`; false for others |
| Commands | `--no-fit`; the printed reports; `large-print` with and without a layout file |

Integration tests (`xdist_group("render")`, LibreOffice, run in CI):

- `measured` on a real render of a Lorem combined file, and of a Lorem lyrics file.
- A Lorem service with one song longer than a column: after `sheets service`, the song is
  divided before a label, there is no parted pair, and `sheets check` reports nothing.
- A Lorem lyrics file with readings and room to spare: blank lines are added and the page
  count is the same.
- `tests/integration/test_command_service_rendered.py` and
  `test_command_build_rendered.py` pass unchanged.

One `local` test: the Lorem service fitted with OnlyOffice gives a file with no parted pair.

A fitness test: `fit/landing.py`, `fit/steps.py` and `fit/passes.py` import neither `render`'s
programs nor `subprocess`, `tempfile` or `pathlib`.

## 12. Not in scope

- `build --large-print` (the next piece).
- The `service-files` skill, which runs `fit` and looks at the pages.
- Finding 5 of the 2026-12-20 service (a blank line one point smaller) as an automatic step.
- Measuring the real 2026-11-22 and 2026-12-06 services (F13).
- Any change to how a single chart is fitted to its page (rules 2.8).
