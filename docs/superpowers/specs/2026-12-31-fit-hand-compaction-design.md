# `fit`: compacting a file the way it is done by hand: design spec

**Date:** 2026-12-31

**Status:** implemented 2026-12-31 via `2026-12-31-fit-hand-compaction.md`

**Amends:** `2026-12-26-fit-column-fitting-design.md` (called "the fit spec" here): section 3
fix c, section 4 step 5 and the undone case, section 6, decision F14, and the bounds of
section 7. House format: `docs/song-sheet-formatting-rules.md`, 3A items 9 and 11.

## Summary

For one Sunday `sheets large-print` made six pages with a lot of empty space. The user laid
the same file out by hand on five. This piece teaches `fit` to do what the hand layout did.

The tool put every song at the top of a column and cut every long song at a section label.
Each cut left the rest of its column empty. By hand, the text was allowed to run on instead:
a song started right under the reading before it, and a long song flowed into the next column.
A column break stayed only where it cost no page.

For example: a reading fills a fifth of a column and a song of a column and a half follows it.
Today the song starts at the top of the next column, so four fifths of a column stay empty.
After this piece the song starts under the reading, and its second half flows into the next
column.

What is built:

1. **The column planner.** `fit` works out, without drawing, every sensible set of column
   breaks. It picks the best one by a fixed order of rules: fewest pages first, then the least
   harm to the songs. It then draws the file once to check the result.
2. **Blank lines above a song that starts under another item**, when its column has room.
3. **A reading that would split across two columns starts at the top of a column** instead.
4. **A report of header lines and cues that wrap**, so a person can shorten them.
5. **The combined lyrics file** gets the planner too, with one stricter rule: a song's words
   are never split.

When no layout saves a page, the roomy layout stays as it is today.

## Key terms

| Term | Meaning |
|---|---|
| **Roomy layout** | What the first pass gives: each song at the top of a column, a long song divided at section labels (rules 9a). |
| **Compact layout** | What the column planner gives: the text runs on, and a column break stays only where the plan wants one. |
| **Column planner** | The new pure function that chooses where each column starts. |
| **Strip** | One line of the file as the planner sees it: its height, how many drawn rows it takes, and whether a column may start at it. |
| **Column start** | The line a column begins with. It is *forced* (a column break is put there) or *natural* (the line before it was the last that fitted). |
| **Pair** | A chord line, or a line that is only a cue, and the lyric line directly under it. A chord line with no lyric line under it counts as a pair by itself. |
| **Crossing** | A song going on from one column into the next: at a label, or inside a section. |
| **Trim** | A change that shortens a reading or removes an edge blank line (the fit spec, section 4, steps 1 to 4). |

## 1. What the hand layout did

The first build and the hand-edited copy were compared paragraph by paragraph, and both were
drawn with OnlyOffice on 2026-12-31.

| Found | In the tool |
|---|---|
| The breaks before two songs that follow a reading were removed. The breaks before songs that follow a song stayed. The break before a song that follows a service section stayed too, where the page count allowed it. | Sections 2 and 3 |
| Two of the three breaks inside long songs were removed. One chorus went on in the next column between two pairs; one song's CCLI line went to the next page. The third break stayed: the column was full there anyway. | Sections 2 and 3 |
| When this layout was built again, one song's section label and first chord line were left at a column's foot, with the words in the next column. | Section 2, "never" |
| Three blank lines were added in one column: before the two items above a song and before the song's title. | Section 5 |
| A reading was given a column break where the tool had split it. | Section 6 |
| A reading's reference was abbreviated. A road map note and two cues were removed. | The reference is another piece of work. Section 7 reports the lines. |

**Why the second pass did not get there.** The large print copy never reached it: the last
page held 1.14 columns, and the pass runs only under half a page. The 12 pt file did reach it,
and it was undone. Two things stop it there. It keeps every break that the first pass put
inside a song, and those hold the pages apart. And its step 5 tries one song at a time and puts
a new break before a label when the song crosses a column's end, so it closes a space above
the song and opens one below it.

**Other Sundays.** The regular chords files of five earlier Sundays (2026-11-22 to
2027-01-03) were fitted as large print and compared with the large print copies that were
used. Three came out a page longer than the copy used. In all three the tool moved the first
song off the first column, where the copy used keeps it there and divides the song. A
prototype of the planner gave each of the five no more pages than the copy used.

## 2. Where a column may start

The planner takes a file's lines in order. For each line it knows whether a column may start
there:

| Line | May start a column | Counted as |
|---|---|---|
| The first line of an item (the date, a section, a reading, a hymn title, a song) | yes, forced | nothing |
| A section label after the song's first pair | yes, forced | a crossing at a label |
| A chord line or a cue with its words under it, when the pair is the first line that does not fit | yes, forced | a crossing inside a section |
| Any other line in a song: words with no chords, an instrumental line, the CCLI line | yes, natural | a crossing inside a section |
| A line of a reading longer than a whole column, after its second line | yes, natural | nothing |

**Never:**

- a lyric line under its chord line (rules 9d) or under its cue line;
- any line from a section label to the end of that section's first pair, so a label and its cues
  are never left at a column's foot without words. A label with nothing under it (`Chorus` sung
  again) is a whole section, and may end a column;
- a song's header lines, and all lines to the end of its first section's first pair, so a title
  is never left without its song;
- a `repeat to` cue, which stays with the line above it;
- a line of a reading that fits in one column.

A line of a song that takes two rows or more is never split either, except the CCLI line. In a
section with no chords, its first line with words stands for the first pair.

One function in `fit/steps.py` says whether two neighboring lines are a pair, and the planner
and `parted_pairs` both use it. Today `parted_pairs` also counts a chord line with a cue, a
label or a CCLI line under it.

**A blank line at a column's end.** When the first line that does not fit is blank and a crossing
there is natural, the renderer puts the blank line at the top of the next column. The planner
does the same: its height counts in the new column, and the place is that of the next line with
text.

When a pair does not fit at a column's foot, both a break before the section's label and a
break before the chord line are weighed. A crossing at a label harms less, so it wins unless a
higher rule of section 3 decides. When the pair is the section's first, only the label is
possible.

A forced start drops the blank lines above it: they would be the last lines of the column
before, or, when they do not fit there, leave a column empty. (The marks of
`large-print.json` do the same.) Nothing else is removed.

**A chart that came with its own column break** (the second half of a key change) starts at the
top of a column, so its halves stay lined up. Its own break is a forced start that counts as
nothing, and none of its blank lines is dropped.

**In the combined lyrics file** a column never starts inside a song. A song longer than a
column is the exception: it starts at the top of a column and runs on, as in the fit spec,
decision F16. Those crossings count as nothing.

## 3. Which layout is best

Of all layouts the "never" rules allow, with **at most two crossings inside a section** in the
file, the planner takes the best by this list. Each rule outranks every rule below it.

1. The fewest pages.
2. The fewest songs that start under another song.
3. The fewest crossings inside a section.
4. The fewest crossings at a label.
5. The fewest songs that start under an item that is not a song.
6. The fewest columns.
7. The fuller earlier columns: the layout whose first differing column goes on longer.

So a song goes back to the top of a column, and a long song back to a division at a label,
wherever that costs no page.

**How these rank against the rules that exist.** The order `fit` tries is:

1. The roomy layout (rules 9a).
2. The trims of rules 9c, one at a time, when the last page is less than half full and the
   pages before it have the room (`_second_pass_is_due`, unchanged).
3. The planner with no trims.
4. The planner with trims, as few as save a page.
5. The roomy layout as it was, with a report that says so.

Each of 2 to 4 is used only when it has fewer pages than the roomy layout (rules 9b), and the
first that does ends the search. When the first pass stopped at a bound, neither the trims nor
the planner run, and its notes stay as they are. The planner runs whatever the last page holds: whether a page
can be saved is worked out, so the "less than half full" of rules 9b is no longer needed as a
guess. It stays for the trims alone.

**The limit of two.** The hand layout has two crossings inside a section. One older service
could be pressed from five pages to four only with four such crossings and two songs under a
song, which is the "mangling" rules 9b warns of. The limit is one constant, `MAX_INSIDE`. A section
longer than a column cannot be printed without such a crossing, so when the roomy layout has
more than two, its number is the limit.

## 4. How the planner works

New module `fit/columns.py`, pure.

```python
class Place(enum.Enum):
    ITEM = "item"          # the first line of an item
    LABEL = "label"
    INSIDE = "inside"
    RUN_ON = "run on"      # a line of a reading or lyrics song longer than a column

@dataclass(frozen=True)
class Strip:
    block: int
    spot: Spot             # paragraph and line in the block
    height: int            # of one row, millipoints
    rows: int              # drawn rows, 1 for a blank line
    after: int             # space after, for a paragraph's last line
    blank: bool
    place: Place | None    # None: a column may not start here
    splits: bool           # a column may end between two rows of this line
    leads: bool            # its words are the line directly under it
    kept: bool = False     # the chart came with a column break here
    top: bool = False      # this song must start at the top of a column

Rows = Mapping[tuple[int, Spot], int]      # drawn rows by block and spot

class Harm(NamedTuple):    # rules 2 to 5 of section 3
    under_songs: int = 0
    inside: int = 0
    at_labels: int = 0
    under_items: int = 0

@dataclass(frozen=True)
class ColumnStart:
    strip: int
    row: int = 0           # rows of the strip already in the column before
    forced: bool = False

@dataclass(frozen=True)
class ColumnPlan:
    starts: tuple[ColumnStart, ...]   # of the second column and later
    harm: Harm
    pages: int

def rows_of(outline, measured) -> dict[tuple[int, Spot], int]
def own_breaks(outline) -> frozenset[tuple[int, int]]   # the breaks the charts came with
def strips(outline, rows, height, *, whole_songs, own=None) -> tuple[Strip, ...]
def plan_columns(outline, rows, height, columns, *, whole_songs, limit) -> ColumnPlan | None
def laid_out(outline, found, plan) -> Outline
def read_back(outline, measured, *, whole_songs, own) -> tuple[Harm, bool]   # False: a "never" is broken
```

**Heights.** A row is as tall as its largest text times 1.149 (Arial's line height); a blank
line is as tall as its break. A paragraph's last line has the paragraph's space after it. Checked
against OnlyOffice's own baselines on six real files: no line was off by more than 0.5 pt,
apart from one title line that differed by 1 pt. How many rows a line takes comes from the
first drawing of the first pass, so nothing about line wrapping is guessed. `_State` keeps that
drawing in a new field, `first`; a function turns its landings, keyed by document paragraph,
into `Rows`. A line with no landing has one row.

**The search.** Column by column: from each line a column can start at, find every line the
next column can start at, with its harm. For each count of columns keep the best way to reach
each line, once per number of inside crossings so the limit can be held. The files measured
have about 450 lines and are planned in under 0.1 s.

**The outline it starts from** is the one the first pass started from, with the break before
each song removed: no close-ups, no divisions. A break that a chart brought with it inside a
song (the second half of a key change) is a forced start the planner must keep.

**Checking.** The plan is worked out for a column 2 pt shorter than the real one, laid out and
drawn. `read_back` reads the drawn columns back through the same table of section 2. The layout
is used when it has fewer pages than the roomy one, starts no column at a "never" line, and
is within the limit of inside crossings. Otherwise the plan is worked out again for a column 8 pt and
then 14 pt shorter than the real one. After three drawings the attempt is given up.

**With trims.** One drawing of the starting outline with every trim made gives the rows of the
trimmed blocks. An item gets all its trims or none, because only those two forms were drawn. The
items are taken in this order: the sections, then the songs, each in file order. The shortest
run of them, from the start, whose plan has fewer pages than the roomy layout is used, then
checked as above. When the check fails, the next longer run is taken, until three drawings are
used.

**What is reported.** The first pass's notes are dropped, since the compact layout does not
have those changes. First come the trims' own notes, then, in file order:

- `<song> starts under the item before it`
- `divided <song> before <label>`
- `divided <song> inside a section, before a chord line` (or `before a cue`)
- `<song> runs on into the next column inside a section`
- `<song> is too long for one column; check the layout` (lyrics file) and
  `<reading> runs on into the next column; check the layout`, for an item longer than a column
- last, `compacted the columns: <n> pages to <m>`

When nothing saves a page and the file has two pages or more, the roomy layout's own notes stay
and one is added: `no column layout saves a page: the page count stayed at <n>`. It replaces
`the second pass was tried and undone`.

## 5. Blank lines above a song under an item

After a compact chords layout is used, each column that has room is looked at once. It must
hold a song that the planner let start under an item that is not a song, and must end at a forced
start or at the end of the file. (The file's first song never had a break, and the hand layout
left it as it was.) The items of that column are taken from that song upward, the column's
first item left out. Each gets one blank line at the body size in front of it while the
column's free height holds one more. The free height is what lies under the last baseline, less
a quarter of a row for that row's own foot and less 2 pt. When two such songs are in one column, the
lower one is where the taking starts. One drawing checks all of them: the page count
and the line each column starts with are the same, or all are taken out again. Report:
`added <k> blank lines above songs that start under an item`.

Taking them from the song upward gives the hand layout's order: the title first.

In the lyrics file the spreading of the fit spec, section 6, goes on as it is. A song that
starts under another item becomes one of its candidates.

## 6. A reading that would split

In the first pass, fix c: when the block that crosses the column's end is a section or a
reading, is not the first of its group, and is no taller than a column, it gets a column break
(tried once for each block):
`moved <name> to the next column`. If the next drawing has more pages, the break is taken out
and today's fix c goes on: a later song of the group is moved, or the group is given up. This
applies to both combined files.

## 7. Lines that wrap

`fit` never removes a word of a road map line or a cue: which words can go is a musical
judgment. When the planner ran, whether or not it saved a page, the report names each road map
line, label line and cue line of a song in the chords file that takes two rows or more:

- `<song>: the road map line takes <n> lines; shorter words would save space`
- `<song>: the cue at <label> takes <n> lines; shorter words would save space`
- `<song>: a cue line takes <n> lines; shorter words would save space`

## 8. A song divided by an empty column

`compose.large_print._rejoined` puts a divided song back together, but not when the regular
file has the empty column of rules 9e inside the song: the blank paragraph that makes the empty
column stands between the two halves. The second half was then taken for a service section, and
the second pass ran its chords and words together as if it were a reading. The blank paragraph
is now dropped before the halves are joined.

## 9. Bounds

| Part | Drawings at most |
|---|---|
| First pass | 20 |
| Trims, the drawing with all of them included | 16 |
| Planner, both tries, and the blank lines | 3 + 1 + 3 + 1 = 8 |
| Lone last column | 1 |

A chords file takes at most 45. A lyrics file has no trims and no blank-line drawing of
section 5: at most 20 + 3 + 6 = 29. The time limit of 300 s is unchanged. When a bound or the
time limit is reached in the planner, the roomy layout is kept, with the first pass's note that
fitting stopped. Before the trims are tried one
at a time, one drawing with all of them made tells whether they can save a page at all; when
they cannot, none is tried.

**The lone last column** (rules 9e) runs last, after the blank lines of section 5. A last page
may now start inside a section, so the step also accepts a page that starts at a chord line:
`right_column` divides the song there, and `_rejoined` can already put such a part back.

## 10. Decisions

| # | Decision | Why |
|---|---|---|
| H1 | A planner that weighs every layout, checked by one drawing. | Taking breaks out one at a time, with a drawing each, cannot see that two removals save a page only together, and costs about 3 s a try. |
| H2 | Compact only when it saves a page. | Rules 9b. With no page to save, a song at the top of a column reads better. |
| H3 | The trims still come before the planner. | Rules 9c names them first, and they part no song. |
| H4 | A crossing inside a section is a break only before a pair, and only at the column's foot. | The text falls where it would run on by itself, as in the hand layout. The break keeps the pair whole when another program or printer puts the column's end one line lower. |
| H5 | `fit` may now part a section. This replaces decision F14. | The hand layout does it to save a page, and rules 9d allows it. A break goes before a chord line, and not before the label above it, only when a higher rule of section 3 decides so. |
| H6 | A song under another song outranks inside crossings as a harm. | The hand layout kept every break between two songs and accepted two inside crossings. |
| H7 | A cue or a road map note is reported, never removed. | Section 7. |
| H8 | The combined lyrics file is compacted, and songs stay whole. | For the January service page 2 held one song of 30 % of a column, and page 1 had room for it. The bulletin command tells a song by its paragraph, so a song must not be divided (F16), and it skips blank paragraphs. |
| H9 | A layout file still wins (F11). | A person's layout is not second-guessed. |
| H10 | The reading abbreviations are not changed. | Another piece of work. |

## 11. Changes to other documents

- Rules document, 3A item 9: 9a names a reading that would split; 9b drops "less than half
  full" for compacting; 9c gains the running on of a song; 9d gains the label rule and the
  limit of two; a new 9f holds the order of section 3 and the blank lines. Item 11a: a song
  starts at the top of a column unless a page is saved by starting it under the item before it.
- The fit spec: a dated line under its status, and at section 3 fix c, section 4 step 5,
  section 6 and F14.
- The parent spec (`2026-11-21-song-sheet-tooling-design.md`): the row of this piece in
  section 11, and a dated sentence that points here at its text on the second pass, at its rule
  that a lyrics song starts a column, and at the test rows on the undone second pass.
- README: the `sheets service` and `sheets large-print` rows.

## 12. Testing

Unit tests use Lorem Ipsum blocks and the simulated renderer of `tests/fit_helpers.py`. It gives
every row the same height today, and no space after a paragraph. It gains a second mode that
lays lines out by height: the size times 1.149, a blank line by its break, and the space after a
paragraph. Tests of the planner use it, with the column's height in points; the first pass's
tests keep the rows.

| What | Test |
|---|---|
| Strips | the place of each kind of line; the header, first label and first pair; a label's next line; a song with no label; a song with no chords; a long reading; the lyrics file |
| More strips | a label with nothing under it; a section of chord lines only; a label, a cue and then a pair; a cue above words; a `repeat to` cue; a natural start on a blank line; a chart with its own break |
| Each rule of section 3 | one file for each rule where two layouts tie on every rule above it |
| Never | no plan parts a pair, leaves a label or a title at a column's foot, or splits a short reading; random files, checked with `read_back` |
| A pair at a column's foot | the break goes before the label; before the chord line when the label would cost a page |
| The limit | a file that needs three inside crossings to save a page keeps the roomy layout |
| Laying out | two breaks in one song; the blank line above a label is dropped; every other line is kept, in order; a chart's own break is kept |
| Checking | a renderer whose columns are shorter than planned makes a second try; three misses keep the roomy layout; the bound; the time limit |
| Trims | the shortest run of trims that saves a page is used; none when the plan needs none; none tried one at a time when all together save nothing |
| Blank lines | from the song upward; only as many as fit; taken out when a column start moves |
| First pass | a split reading moves, in both files; when that adds a page, today's fix goes on |
| Reports | the order of the notes; the roomy layout's notes and the new one when nothing saves a page; a stopped first pass adds none |
| Lone last column | a last page that starts at a chord line moves to the right |
| Layout file | with one, `sheets large-print` draws nothing to fit (H9) |
| Lines that wrap | each of the three kinds is named, without its words |
| Lyrics | two short songs share a column when a page is saved; not when none is; no song is split; a song longer than a column starts at the top; a song under an item gets a blank line when there is room |
| `_rejoined` | a song divided by an empty column comes back as one song |
| With LibreOffice and OnlyOffice | a Lorem service that needs compacting: fewer pages, no parted pair |

**Tests that change.** Step 5 of the second pass and `_divide_loose_song` are removed, and their
tests with them. The tests of the undone note, of the bound of 16 and of a page and a half that
is not due take the new behavior. `TestFitChordsRandomFiles` asserts no parted pair and the limit
of inside crossings, and at most 45 drawings; `MAX_RENDERS` in `test_fit_rendered.py` is 45.
`_PURE` in `tests/fitness/test_fit_pure.py` gains `columns.py`.

**On the user's files,** on scratch copies with OnlyOffice: the January 10 large print is five
pages with no parted pair; the page counts of the five earlier Sundays, beside those of the
copies used; the lyrics file is read by the bulletin command as before.
