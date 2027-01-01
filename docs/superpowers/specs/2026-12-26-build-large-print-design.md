# `build --large-print`: large print laid out from a song source: design spec

**Date:** 2026-12-26

**Status:** implemented 2026-12-27 via `2026-12-26-build-large-print.md`

**Parent spec:** `2026-11-21-song-sheet-tooling-design.md` (section 4.3, the `sheets build`
row and the file names; section 4.4 "Large print from the finished file"; section 5 rules 5
and 6; decision D11; section 11 build step 7 and the row "Large print laid out from a song
source"; the large print rows of section 12). House format:
`docs/song-sheet-formatting-rules.md`, 2.6, 2.7 item 1, 2.9 item 7. It builds on
`2026-12-20-sheets-build-design.md` (the build command) and is stacked on
`2026-12-26-fit-column-fitting-design.md`.

## Summary

`sheets build --large-print` is refused today with "large print is not built yet". This piece
builds it. A large print chart is the same chart at 14 pt, and it is not the 12 pt chart made
bigger: every line is laid out again from the song source at the large sizes, so each chord
sits over its syllable at that size, and a line that is now too wide for its column is cut
in two.

For example: at 12 pt the line `[G]Lorem ipsum dolor sit, [C]consectetur adipiscing
[D]elit` fits its 4.0 in column (259 pt of 288). At 14 pt it is 302 pt, about 0.2 in too
wide. The build cuts it after the comma, prints `Consectetur adipiscing elit` as a second
line with a capital, and puts `C` and `D` over their syllables on that second line. The run
prints `Verse 1, line 2: cut in two for the column`.

What is built:

1. **The large print chart**, keyed or numbers, from the song source, at the sizes of rules
   2.6.
2. **Line cuts from the source** (parent section 5 rule 6): a line too wide is laid out with
   its spreads, cut at a natural place, and each half is laid out again as a line of its own.
3. **Chords past the words that do not fit** are closed up first; if that is not enough they
   move to a chord-only line under the lyric line (2.1, amended 2027-01-01).
4. **The three large print details** of the rules document: a passage note too wide at 14 pt
   is set at 12 pt; a cue's ordinal ending (`1st`) is superscript; the sizes come from
   `profile.CHART_LARGE_PRINT`.
5. **The command**: `--large-print` with `--key` or `--numbers`, the file name
   `<Song> - G (large print).docx`, and the existing judging, comparing and writing.

`sheets large-print`, which makes the large print copy of a finished combined file, is not
changed. Section 3 says what the two share.

## Key terms

| Term | Meaning |
|---|---|
| **Large print chart** | A keyed or numbers chart at the sizes of rules 2.6: body 14 pt, title 18 pt, cue 12 pt, small chord words 11 pt (each part of a chord now has its own size: see sections 2.2 and 4.2 of `2026-12-31-large-print-chord-sizes-design.md`), spacer 8 pt, CCLI line 7 pt. (Changed 2026-12-31, large print chord sizes design.) |
| **Laid out again** | Each chord is placed over its syllable from the song source with the widths of the large sizes; nothing is scaled from the 12 pt chart. |
| **Column** | One of the page's two text columns; 4.0 in (288 pt) wide on a chart, regular or large print (rules 1.1; `profile.CHART_LARGE_PRINT.column_width`). The 3.8 in column is the combined packet's. |
| **Too wide** | A printed chord line or lyric line wider than the column. |
| **Cut** | Printing one source line as two chord/lyric pairs, the second starting with a capital (rules 2.9 item 7). |
| **Half** | One of the two lines a cut makes. |
| **Trailing run** | The chords and bars after a line's last word. |
| **Chord-only line** | A line of chords with no words under it; the house format already has them for intros. |
| **Spread** | Extra spaces between two words so the next chord fits over its syllable (rules 2.9 item 2). |

## 1. The chart

`compose.keyed_chart` and `compose.numbers_chart` gain `large_print: bool = False`. With it,
`_chart` is given `profile.CHART_LARGE_PRINT` in place of `profile.CHART`. Everything in the
chart builder already takes its sizes and its column width from the sheet profile it is
handed (`title_lines`, `roadmap_line`, `lyric_lines`, `chords_only_line`, `note_line`,
`closing_lines`, `page_setup`), so the header, the labels, the spacers, the CCLI line and the
placement of every chord follow at once: `placement.layout_line` is called with the 14 pt
widths, and its room test uses the same 4.0 in column. (Checked against the code: the only
fixed sizes on the way are the fine space sizes, which are the same at every size, and
`header._SMALL_TITLE_PT`, which only `with_hymnal` uses, on a packet.)

Three things are particular to large print. `compose/text.py` gains
`is_large_print(sheet) -> bool`, true for `CHART_LARGE_PRINT` and `PACKET_LARGE_PRINT`, and
they hang on it:

1. **A wide line is cut** (section 2). On a regular chart a wide line is still reported and
   left whole, as today (decision L2).
2. **A passage note** (rules 2.7: every line `chordline.note_line` builds, such as
   `intro: [G] [C]`, and a comment outside the sections) wider than the column at 14 pt is
   built again as on the regular chart: with `profile.CHART`'s sizes, so its words and
   chords are 12 pt and its small chord words 10 pt. If it is still wider, it stays so and
   is reported. `note_line` reports no width today, so it gains an optional `notes` list and the note
   `<where>: the note is wider than the column and is not cut`, which ends in
   `model.TOO_WIDE` and so prints under `check the layout:`. The 12 pt note itself is a
   build note: `<where>: note set at 12 pt to stay on one line`. Every other line of a large
   print chart takes the chord style of 2.2 and the fallback mapping of 4.2 in
   `2026-12-31-large-print-chord-sizes-design.md`. (Changed 2026-12-31, large print chord sizes design.)
3. **A cue's ordinal ending** is superscript (`cue_runs(..., superscript_ordinals=True)`)
   wherever a chart prints a cue: the cue after a section label (`chart._section`), a cue
   line, a cue on a chord line, a cue on a chord-only line and a cue at the end of a lyric
   line (rules 2.5 item 3). `sheets check` reports an ordinal left on the line on any line
   of a large print chart; the Lorem sample's `Verse 1  ... intro: 1st linea x2` is a label
   cue.

Not changed by size: the CCLI line is 7 pt and is not set smaller to fit; like the 6 pt
line of a regular chart, a long one wraps. Rules 2.6 allows "7, or smaller to fit", and
`sheets check` accepts a smaller CCLI line in large print (`check_runs`). But a real line
with two publishers, as in the Lorem sample, is 491 pt at 7 pt, 1.7 times the column, so
fitting it would need 4 pt (decision L4). A title wider than the column wraps, as on a
regular chart.

A song that changes key keeps its two-column layout (rules 2.4 item 1b); nothing about it
depends on the size.

## 2. Lines too wide for the column (parent section 5 rule 6)

All of this is in `compose/chordline.py`, in `lyric_lines`, and runs only on a large print
sheet. A source line is first laid out as today (`layout_line` with `has_room=None`, so a
spread is used only when the spread line fits). If neither its chord line nor its lyric
line (lead-in indent and end-of-line cues included) is wider than the column, nothing more
happens. "Fits" means no wider than `sheet.column_width`, the same test as the room test.

How the source shows the parts (`chordline._lyric_lines` today): the *words* are the lyric
with its trailing spaces and bars stripped; a bar after the words is a `|` character of the
lyric; a chord after the words is a mark whose index is past the words; an annotation past
the words is an end-of-line cue, printed on the lyric line after the spaces typed before
it, counted from the last chord or bar before it; an annotation over the words is a cue on
the chord line, and `[*|]` there is a bar. A lead-in chord is `Line.lead_in`, and it indents
the lyric.

### 2.1 The trailing run moves under the line

Tried first, when the line has a trailing run: lay the line out again without the trailing
run. If that fits the column, the result is three lines: the chord line without the run, the
lyric line, and a chord-only line of the run's chords and bars one space apart, bold, as
`chords_only_line` prints them. The whole run moves, not only the part past the column, so
the run still reads as one. Note: `<where>: chords after the last word moved under the line`.
If the chord-only line is itself wider than the column, it keeps `chords_only_line`'s
"the chord line is wider than the column" note.

**Amended 2027-01-01: close up first, and move only from a chord.** The words and the chord
line of a *tail* are judged apart. The tail is the chords and bars after the last word.
When the words fit and only the chord line is too wide:

- *Where the tail starts.* In the source path the tail is every mark at or past the end of
  the words; the syllables are known, so a chord over the last word is never in it. In the
  converter, which has only a finished chord line, the *anchor* is the first chord that
  starts at the last word or within one word-space past the words. When the mark right
  after the anchor is a bar, the tail is every mark from that bar on, even when that bar
  starts before the end of the words: a bar after the last word's chord closes the measure.
  Otherwise (no anchor, or a chord or a cue follows it) the tail is the marks that start
  past that edge, so a second chord over the last word stays over it, and a line whose last
  chord sits at the end of the words, with no bar anywhere, is cut in two as before.
  *Known limit:* a bar written inside the last word, followed by another chord over that
  word, reads as the start of the tail in the converter; the source path does not.
- *Close up.* The tail is laid out again with the fewest spaces: two before each bar and
  one after it (how the owner closed up two real lines by hand), or, if that is still too
  wide, the fewest the rules allow. Chords over the words do not move. The first mark of the
  tail keeps two spaces after the chord before it when it is a chord, in both passes (a bar
  keeps two in the first pass, the least in the second). A tail that starts with a chord
  never starts before the end of the words. A tail that starts with a bar is wanted at the
  end of the words (or at its own place, if that is earlier) but may slide left, before the
  end of the words: it starts at the later of the earliest place the gap rules allow after
  the chord before it, and the smaller of its wanted place and the place that makes the line
  end exactly at the column limit, so it moves left only as far as the column needs. Example
  (14 pt, millipoints): the words end at 263760, the column limit is 272600, the last
  word's chord `A` is 10108 wide, then a bar, then another `A`; with the bar held at the end
  of the words the line is over the limit and the last `A` went under the line; slid left,
  the bar starts before the end of the words and one chord line fits. If the chord line now
  fits, one chord line is printed over the words and nothing under. Note:
  `<where>: chords after the last word closed up`.
- *Else move the tail as a group.* The chord line keeps the chords over the words, plus
  every bar that starts the tail, in order, while the chord line still fits with it (so
  `| |` then chords keeps both bars up). Everything after goes to one chord-only line under
  the words, which starts with a chord, never a bar. Exceptions: a leading bar that does not
  fit on the chord line goes under with the rest, so nothing is lost, and the chord-only line
  then starts with that bar; and a tail of bars only has no chord to start with (below).
  Note as before.

A tail with no chord in it (bars only) keeps the behavior it had before this change: the
source path puts all of it under the words, and the converter keeps the bars that fit on
the chord line and puts the rest under. The two paths differ in one more way: in the
fewest-spaces pass the converter keeps one space (`TIGHT_CHORD_GAP_SPACES`) between the
last word's chord and a bar, and the source path keeps two. Both `_lyric_lines`
(`chordline.py`) and `_fitted_pair` (`large_print.py`) do this; they cannot share one
helper, because one works on source marks laid out by `layout_line` and the other on
measured marks of a finished file, so the two are kept in step by their tests (one of them
feeds the same line to both paths and compares the printed chord lines). They share only the
test for a bar (`compose.text.is_bar`).

An end-of-line cue stays on the lyric line, with the spaces it had in the full line (they
are counted before the run is taken out). When the lyric line with its cue is itself too
wide, this case does not apply and the line is cut.

### 2.2 The cut

1. **Candidates.** Every run of spaces between two words of the source lyric. Not before the
   first word, and not after the last: the cut never falls before or inside a cue at the end
   of the line, nor inside the trailing run.
2. **Each candidate's halves** are made from the source line as two new `chordpro.Line`
   values, then laid out by the same code as any line:
   - the first half has the words before the gap, every mark over them (chords, cues on
     the chord line, `[*|]` bars), and the lead-in chord if the line has one;
   - the second half has the rest of the lyric from the word after the gap (its trailing
     bars included), with its first letter made a capital (past an opening quotation
     mark), every mark over it with its index less the gap's end, the chords after the
     words and the end-of-line cues; it has no lead-in chord;
   - a mark written in the gap itself belongs to the word after it, as `_settle` already
     places it.
   Each half is laid out as a line of its own with `layout_line` (`has_room=None`, its own
   room test), and its width is the wider of its chord line and its lyric line, the lyric
   line with its indent and end-of-line cues.
3. **Which candidate.** Only candidates whose two halves both fit the column count. `whole`
   is the width of the line laid out with every spread it calls for
   (`layout_line(..., has_room=True)`): the wider of that chord line and its lyric line with
   end-of-line cues. A candidate is *punctuated* when the first half ends in one of
   `, ; : . ! ?`, an en dash or an em dash, a closing quotation mark after it allowed; it is
   *long enough* when the narrower half is at least 35% of `whole`. The cut is the
   punctuated, long enough candidate whose halves are most nearly equal in width; with none,
   the candidate whose halves are most nearly equal. Of two that rank the same, the earlier
   gap wins, as in `large_print._cut_place`.

   A worked example: `[A7] Lorem [D]ipsum, [*|] dolor [G]sit amet [E] |  [*x2]`. The lead-in
   is `A7`; the words are `Lorem ipsum, dolor sit amet`; `[*|]` sits in the gap and settles
   on `dolor`; `E` and the bar are the trailing run; `x2` is an end-of-line cue. Cut after
   the comma, the first half is `A7` and `D` over `Lorem ipsum,`. The second half is the bar
   over `Dolor`, `G` over `sit`, then `E |` after `amet`, and `x2` at the end of its lyric
   line.
4. **The result** is each half's printed lines, first half first. A half with no chord and
   no chord-line cue prints its lyric line alone. Notes from laying a half out name it:
   `Verse 1, line 2 (first half): ...`. One note says the line was cut: `<where>: cut in two
   for the column`.
5. **A line is cut once.** With no candidate whose halves both fit, the line is printed
   whole, as laid out the first time, with today's note `<where>: the line is wider than the
   column and is not cut`.

A lyric line with no chords, no cue on its chord line and no lead-in is cut by the same
rule: its halves are lyric lines alone (parent section 12.3, "Wide lyric line with no
chords"; `sheets large-print` cuts such a line too). A chord-only line too wide is not cut;
it keeps today's note. A reading's lines (`chart._section`, a `Reading` section) are not
lyric lines and are not cut.

### 2.3 What the two charts of a song may do

Because widths include the chords, the keyed chart and the numbers chart of one song may cut
the same line at different words, and a large print line may be spread or tightened
differently from the same line at 12 pt (parent section 5 rule 5). Both are expected.

## 3. What `build --large-print` and `sheets large-print` share

The two make large print from different things: one from a song source, where every chord's
syllable is known, the other from a finished Word file, where a chord's place is read back
from spaces. Their mechanics stay apart. They share the rules:

| Shared | Where it lives after this piece |
|---|---|
| The rule for choosing a cut: punctuation marks, closing quotation marks, the 35% share, "most nearly equal" | `compose/cut.py`: `PUNCTUATION`, `CLOSING_QUOTES`, `SHORTEST_HALF`, `cut_rank(left, right, whole, punctuated) -> tuple[bool, int]` (lower is better) and `ends_punctuated(text) -> bool` |
| Where a capital goes in a second half | `compose/cut.py`: `capital_at(text) -> int \| None`, the index of the first letter |
| The sizes | `profile.CHART_LARGE_PRINT` and `profile.PACKET_LARGE_PRINT`, as today |
| How wide a line may be | Not shared, as today: `sheets large-print` keeps its `_WIDEST`, the column less 1 pt, for the difference between a measured line and a drawn one; the build uses `sheet.column_width`, the room test of parent section 5 rule 3 |
| "A note too wide at 14 pt is set at 12 pt" and "a cue's ordinal is superscript" | Each path keeps its own few lines; both follow rules 2.7 item 1 and 2.5 item 3 |

`compose/large_print.py` is changed only to use `cut.py` for those constants and the two
small functions; its results are the same, and its tests and mutation pardons stay as they
are (a pardon comment moves with its line when the line moves).

Not shared: `sheets large-print` keeps reading a finished file, and `sheets service` still
makes no large print file itself. Building the large print combined file from the song
sources is not this piece (section 7).

## 4. The command

`sheets build <song> --large-print` with `--key`, `--numbers` or both.

- **Refused:** `--large-print` with `--lyrics` or `--congregation` in the same run
  (`--large-print: large print is for charts only; build the lyrics sheets in a run of their
  own`), and `--large-print` with no chart asked for (`--large-print: give --key or
  --numbers`). The old refusal, "large print is not built yet", goes.
- **Name.** The plain name with `large print` as the last note in the parentheses (parent
  decision 28): `<Song> - G (large print).docx`, `<Song> - # (large print).docx`,
  `<Song> - G (blues, no bridge, large print).docx`. `commands/sheet_names.py` belongs to
  another lane, so `build.py` adds the note to the name `sheet_name` returns
  (`_large_print_name`): a space and `(large print)` before `.docx` when the name has no
  notes, else `, large print` before its closing parenthesis. `sheet_name` puts the notes in the order
  arrangement, `no key change` / `chorus repeated`, skipped sections, so large print is
  last, as decision 28 wants. `_check_built_name` is run on the name with the note added.
  Moving the note into `sheet_name` is a follow-up (section 7).
- **With `--as`** the name is the one given. When `check.kind_from_name` reads it, and not as
  a large print chart, the build adds a note (a name it cannot read at all already gets the
  build command's own "will not know what kind of sheet" note, and no second one): `sheets check will judge this name as a
  regular chart; a name like "Lorem - G (large print).docx" is judged as large print`.
- **Everything else is the build command's own**: `--skip`, `--arrangement`,
  `--no-key-change`, `--repeat-chorus`, `--out`, `--overwrite`, the comparison with a chart
  already there, the record of what was written. The comparison needs no kind: it compares
  the two files' drawn rows and formats (`_rows`, `format_difference`). `check.kind_from_name`
  already reads `(large print)` and picks `CHART_LARGE_PRINT`, so `sheets check` judges a
  built large print chart with the right sizes.
- **Output.** The notes of section 2 print with the build's other notes; the "wider than the
  column" notes print under `check the layout:` as today.

The help text of `--large-print` becomes `the chart in large print (14 pt), laid out again`.

## 5. Decisions

| # | Decision | Why |
|---|---|---|
| L1 | Large print is a flag on the two chart builders, not a new builder. | The builder is already written against a sheet profile; a second builder would be a copy. |
| L2 | Lines are cut only in large print. A regular chart keeps reporting a wide line and leaving it whole. | Parent rule 6 reads as general, but build step 7 gives the cuts to large print, and cutting at 12 pt would change charts that are built and checked today. Turning it on for regular charts is one line and a decision for the user. |
| L3 | A cut is chosen by laying each candidate's halves out, not by measuring the uncut line's two parts. | Each half gets its own spreads and room test once it is a line of its own, so only its real width says whether it fits. |
| L4 | The CCLI line stays 7 pt and wraps when it is long. | `sheets check` would accept a smaller one, but a real two-publisher line needs about 4 pt to fit, which is too small to read; the regular chart's 6 pt line wraps the same way. |
| L5 | The whole trailing run moves under the line, not only the chords past the column. | A run is read as one phrase of chords; parted, its bar lines lose their meaning. |
| L6 | Lyrics sheets have no large print. | Rules 2.6 is for charts; `check` refuses a lyrics sheet named `(large print)`. |
| L7 | The two large print paths share the cut rule and the capital rule in `compose/cut.py`, and nothing else. | One reads a source, the other a finished file; the rules are what must not drift. |
| L8 | A passage note set at 12 pt in a large print chart follows rules 2.7 item 1 even though `sheets check` allows a note only at the body size. | The rules document is the house format. The checker's list is in another lane; the report names it as a change needed there. Until it changes, `sheets check` reports such a chart under 6.3. |
| L9 | A too-wide lyric line with no chords is cut too; a too-wide chord-only line is not. | Parent section 12.3 asks for the first, and `sheets large-print` does it. Nothing asks for the second, and a chord-only line has no word to capitalize or place a chord over. |
| L10 | The drawn check of a large print chart allows 0.85 pt in OnlyOffice, with at most the measured 6 keyed and 1 numbers chords past 0.8 pt. Decided by the user on 2026-12-27, over placing large print to a tighter target (about 0.68 pt by the font's widths) so that every drawn chord is within 0.8 pt. | Parent section 5 rule 5 says the 0.8 pt allowance is the same at every size, and it is, by the font's widths. The 0.01 to 0.02 pt over is the renderer's, too small to see; a tighter target would change the placement of many large print lines and add fine spaces. The user made the matching choice for the regular charts on 2026-12-26 (pull request 17). |

## 6. Testing

Unit tests (`tests/unit/test_compose_chordline.py`, `test_compose_chart.py`, a new
`test_compose_cut.py`, `test_command_build.py`, `test_command_build_names.py`):

| What | Test |
|---|---|
| `cut.py` | `cut_rank` orders a punctuated, long enough candidate before a more even one that is not; `ends_punctuated` with each mark and with a closing quote after it; `capital_at` past an opening quote, and `None` for no letter |
| `compose.large_print` | its existing tests pass unchanged |
| A line that fits at 14 pt | two lines, as at 12 pt but at the large sizes; a space is 3.892 pt; every chord within 0.8 pt of its syllable by the measured widths |
| A line with a spread that just fits at 12 pt and not at 14 pt | at 14 pt the gap is tightened, not spread, when the line fits that way (the parent's section 12 row) |
| A line too wide, with a comma near the middle | cut after the comma; the second half starts with a capital; each chord is in the half its syllable is in, over its syllable; the note |
| A line too wide with no punctuation | cut at the most even word gap |
| A comma that leaves a half under 35% | not used; the most even gap is |
| A chord written in the gap | goes to the second half |
| A lead-in chord | stays with the first half |
| A half with no chords | prints its lyric line alone |
| A cue over the words, and a `[*\|]` bar, of a wide line | each in the half it sits over; one in the gap goes to the second half |
| Two candidates that rank the same | the earlier gap |
| An end-of-line cue | on the second half's lyric line, never cut off |
| A wide lyric line with no chords | cut by the same rule; neither half has a chord line |
| Words that fit with a trailing run that does not | three lines, the run under the lyric; the note |
| A trailing run moved under the line, with an end-of-line cue | the cue stays on the lyric line with its typed spaces |
| No candidate fits | printed whole with the "not cut" note |
| The same wide line on a regular chart | reported and left whole, as today |
| A passage note too wide at 14 pt | words and chords at 12 pt, small chord words at 10 pt; the "set at 12 pt" note; one that fits stays 14 pt; one too wide even at 12 pt also gets the "wider than the column" note |
| A cue with `1st` after a label, on a cue line, on a chord line, on a chord-only line, at the end of a lyric line | the `st` is a superscript run on a large print chart, on the line on a regular one |
| `keyed_chart(..., large_print=True)` on the Lorem sample | title 18 pt, body 14 pt, small words 11 pt (now each part of a chord has its own size: sections 2.2 and 4.2 of `2026-12-31-large-print-chord-sizes-design.md`), cue 12 pt, spacer 8 pt, CCLI 7 pt; the page setup of `CHART_LARGE_PRINT` |
| `check_options` | the two refusals; `--large-print --key G` accepted |
| Names | `- G (large print)`, `- # (large print)`, `- G (blues, no bridge, large print)`, `- G (no key change, large print)`; `_check_built_name` runs on the name with the note added (it has no length limit) |
| `--as` with a name that has no `(large print)` | written under that name, with the note that `sheets check` judges it as a regular chart |
| `plan_sheets` on the Lorem sample (no passage note) | the planned document is the large print chart, and `check_document` under its name's kind returns no finding |
| A regular chart | the same bytes as before this piece, for the Lorem keyed and numbers samples |

Integration tests, in `tests/integration/test_command_build_rendered.py` (LibreOffice, run in
CI), beside the existing own-syllable tests and using their helpers:

- The Lorem keyed and numbers samples built with `large_print=True`: by the font's own
  widths every chord is placed within 0.8 pt of its syllable (the unit tests hold that). As
  drawn, a renderer's small error per space grows with the type size, so the drawn checks
  have bounds of their own (decision L10; the regular charts' bounds are unchanged). Every
  chord is within `LARGE_PRINT_LIBREOFFICE_BOUND` (1.2 pt) of its syllable as drawn by
  LibreOffice, and no more chords are past 0.8 pt than were measured on 2026-12-27 (10 keyed,
  6 numbers; the worst are 1.14 pt and 1.09 pt), pinned in the test as
  `LARGE_PRINT_OVER_ALLOWANCE`, as `LIBREOFFICE_OVER_ALLOWANCE` is for the regular samples.
  No lyric line of the Lorem sample is wider than 247 pt at 14 pt (the widest, `Dolor sit amet
  lorem  adde dolor, sit amet`, is 246.4 pt; the label line of Verse 1 with its cue is 285.7
  pt and is not a lyric line), so these build no cut and no note.
- A Lorem source with one line too wide at 14 pt and a trailing run that does not fit
  (parent section 12.4, the `build --large-print --key G` row), built in large print:
  every chord of both halves and of the moved run within `LARGE_PRINT_LIBREOFFICE_BOUND`
  of its syllable. `own_syllable_misses` pairs one source line with one drawn row of the same
  letters, and `sample_chart` asserts no build note; neither holds for a cut line. So the
  helper learns to pair a source line with the two rows its halves make (their letters
  joined, the second half's first letter compared without its letter case), and this test
  builds through `compose` and checks the cut notes itself.
- `sheets build <song> --key G --large-print --out <tmp>` writes `<Song> - G (large
  print).docx`, and `sheets check` on it (`check_file` with no page count asked for)
  reports no rule broken.
- One `local` test: the same samples in OnlyOffice, every chord within
  `LARGE_PRINT_ONLYOFFICE_BOUND` (0.85 pt). Measured 2026-12-27: 6 keyed chords at 0.81 to
  0.82 pt and 1 numbers chord at 0.81 pt, and every other chord of the 91 in each chart
  within 0.8 pt (at regular size the worst is 0.70 pt); the counts are pinned as
  `LARGE_PRINT_ONLYOFFICE_OVER_ALLOWANCE`.

The existing rendered tests of the regular samples pass unchanged.

## 7. Not in scope

- The large print combined file built from the song sources. `sheets large-print` keeps
  making it from the finished regular file.
- Cutting wide lines on regular charts (decision L2).
- Fitting a large print chart to one page. A large print chart of a long song runs to two
  pages; `sheets check` reports the page count, and what to leave out is the user's choice
  (rules 2.8 item 2).
- The large print note in `commands/sheet_names.sheet_name`, and a 12 pt passage note in
  `check.allowed_formats` (both in other lanes; named in the report).
- The import round trip of a large print chart. `commands/import_song.py` skips it with "a
  large print chart is laid out at 14 pt, which is not built yet"; after this piece it can
  run, but that file is in another lane (named in the report).
- Line cuts chosen by hand and kept in the song source (parent decision D11, option B).

## 8. Changes to the parent spec

- Section 11 table, row "Large print laid out from a song source (`build --large-print`)":
  the plan's file name and its state.
- Section 4.3, the `sheets build` row: `--large-print` builds the chart in large print; not
  with the lyrics options.
- Section 5 rule 6: a dated sentence that the cut is built for large print only (L2), and
  that the whole trailing run moves under the line, not only the chords past the column
  (L5).
- Section 12.4: the three `--large-print` rows lose "waits for build step 7; refused until
  then".
- README: the `sheets build` row and the status line.

## 9. Amendments

| Date | Section | Change |
|---|---|---|
| 2027-01-01 | 2.1, summary item 3 | Chords after the last word are closed up before they move under the line. A tail that starts with a bar may slide left, before the end of the words, as far as the column needs. A tail that moves keeps every leading bar that fits on the chord line, so the chord-only line starts with a chord. In the converter the tail starts at a bar right after the last word's chord, else past the edge (known limit in 2.1). |
