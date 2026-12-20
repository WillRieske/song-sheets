# `sheets build`: design spec

**Date:** 2026-12-20

**Status:** approved for planning (one-shot run, 2026-12-20)

**Parent spec:** `2026-11-21-song-sheet-tooling-design.md` (sections 4.1, 4.3, 7.2, 11, 12.3,
12.4, 13, 14)

## Summary

`sheets build <song>` writes one song's Word sheets from its song source, next to the
source: a keyed chart (`--key G`, or `--key G,A` for a song that changes key), the numbers
chart (`--numbers`), the slide lyrics sheet (`--lyrics`) and the congregation lyrics sheet
(`--congregation`). Every piece it needs is already built: finding the song and its source
(`service/songs.py`), building each sheet (`compose`), writing safely (`files`) and comparing
an existing sheet with a new build (`compare`). This spec joins them and settles the four
things the parent spec left to this plan (parent section 14, "What to do next", items 2
and 3):

1. **A format change counts as a difference.** Until now the comparison looked at chords and
   words only, so a file that differed from the new build only in a size, bold or the page
   setup was called "the same" and kept forever. A new format check closes that gap.
2. **A chord after a line's last word is not placed differently.** The two sample chords
   that sit 3.14 pt and 2.75 pt from the rebuild stay a named exception (decision B2).
3. **An existing `- lyrics.docx` is not sorted into "slide sheet" or "congregation sheet" by
   its content.** A probe of the real lyrics sheets showed no reliable rule (decision B3).
   It is compared by its lines like any other lyrics sheet.
4. **The congregation lyrics sheet's chorus is no longer bold**, as the rules document has
   said since 2026-12-10 (3.2 rule 2). `build --congregation` must not write a sheet that
   breaks the final rules document, so the change is made here.

`--large-print` is refused for now ("large print is not built yet"), since large print is
build step 7 and has no layout code.

A build that would write over an existing file never does so silently. When the existing
file is the same, it is left alone. When it differs, the run prints how and proposes a
`(new)` name, unless `--overwrite` is given, which backs the old file up and replaces it.

## Key terms

| Term | Meaning |
|---|---|
| Sheet | One Word file `build` writes: a keyed chart, the numbers chart, a slide lyrics sheet or a congregation lyrics sheet. |
| Target | The path a sheet would be written to: the folder of the song source it is built from, and the name of parent section 4.3, "Names for new files". |
| Name start | The part of a sheet's file name before ` - `: `Lorem Ipsum` in `Lorem Ipsum - G.docx`. Taken from the folder's existing sheets, else the folder's name. |
| Variant note | The words in parentheses after the key, `#` or `lyrics`: arrangement, skipped sections, `congregation sheet` (parent 4.3). |
| Judging | Deciding, for each target before anything is written, whether it is missing, there and the same, there and different, or blocked (a lock file, Read-only, a `_backups` that is a file). |
| Format difference | A difference between two Word files in how their text is set (size, bold, italic, superscript, font, a line's break size), in paragraph spacing, or in the page setup or footer, with the words and chords the same. |
| Own syllable | The letter of the lyric the song source puts a chord on. "Within 0.8 pt of its own syllable" is measured on the rendered page (parent 12.4). |

## 1. The command

```text
sheets build <song> [--arrangement <name>] [--key G | --key G,A] [--numbers] [--lyrics]
                    [--congregation] [--large-print] [--skip <names>] [--as <file name>]
                    [--overwrite]
```

- **Finding the song.** `<song>` is matched by `service.songs.find_song_folder` under
  `profile.songs_root()` (`SONGSHEETS_SONGS`, which must be a full path; no second reader
  is added). The source is `service.songs.song_source(folder, arrangement)`. Every error
  those raise is printed as it is and the run stops with status 1: "no such song", a name
  found in two places, "no song source; import one first", and an arrangement not found
  (the message lists the arrangements found).
- **Where sheets go.** Next to the source: the song folder, or the version subfolder that
  holds an arrangement's source.
- **Which sheets.** One run builds every sheet asked for: at most one keyed chart, the
  numbers chart, the slide lyrics sheet and the congregation lyrics sheet. `--key` takes one
  key or two, comma-separated; three or more is an error naming the option. A minor key in
  `--key` is refused as `compose` refuses it today (parent 4.1; minor keys are a service-line
  feature only).
- **No sheet flag.** With none of `--key`, `--numbers`, `--lyrics`, `--congregation` it
  prints the sheets it could build and the flag for each, and writes nothing (status 0). A
  source with no chords lists only the lyrics sheets; a source with no words lists only the
  charts. The keyed chart's line names the source's key or keys, so the user can see what
  `--key` will move from.
- **`--skip`** takes section names, comma-separated, in the `Chorus#2` form (decision D27),
  and passes them to every builder. A name that matches nothing, and a skip that leaves no
  section, are the errors `compose` already raises; nothing is written.
- **`--large-print`** stops the run: `--large-print: large print is not built yet`. Nothing
  is written. The large print plan (build step 7) replaces this.
- **`--as <file name>`** writes the one sheet asked for under that name, in the folder the
  sheet would go in. It is checked by `files.check_as_name(name, folder=..., suffix=".docx")`:
  a name with a folder, a name not ending in `.docx`, and a name that exists (with or
  without `--overwrite`) are refused. `--as` with more than one sheet asked for is refused
  before anything is built. Every refusal names the option.
- **`--overwrite`** replaces a target that differs from the new build, after a dated backup
  (section 3). It never applies to `--as`.

### Building

The source is read with `chordpro.read_file`. Each sheet is built by the existing
`compose` call: `keyed_chart(song, keys, skip=...)`, `numbers_chart(song, skip=...)`,
`slide_lyrics(song, skip=..., folder_charts=...)`, `congregation_lyrics(song, skip=...,
folder_charts=...)`. A `ComposeError` stops the run with its message, before anything is
written, so a lyrics sheet that cannot be built does not leave the charts of the same run
written either.

`folder_charts` (for the lyrics sheets' road map message, parent 4.1 step 2) is built only
when a lyrics sheet is asked for: each `.docx` in the source's folder whose name
`check.kind_from_name` reads as a chart (keyed or numbers, any variant note), most recently saved
first (ties: the later name in alphabetical order, parent 4.3), each as
`FolderChart(name, labels)` from the section labels of `importers.import_file(path).song`.
A chart that cannot be imported is passed over, and the run prints one note naming it
(`Lorem - G.docx: not read for the road map lookup (<reason>)`); it never stops the build.

### Names

The target names follow parent section 4.3, "Names for new files":

| Sheet | Name |
|---|---|
| Keyed chart, one key | `<start> - G.docx` |
| Keyed chart, two keys (from `--key G,A`, or `--key G` on a source with two `{key}`) | `<start> - G,A.docx` |
| Numbers chart | `<start> - #.docx` |
| Slide lyrics sheet | `<start> - lyrics.docx` |
| Congregation lyrics sheet | `<start> - lyrics (congregation sheet).docx` |

Variant notes go in one pair of parentheses, separated by commas, in the order congregation
sheet, arrangement, skipped sections: `- G (blues, no bridge).docx`,
`- lyrics (congregation sheet, blues, no bridge).docx`. A skipped section's note is "no",
a space and its name in lower case with `#` read as a space: `Bridge` gives `no bridge`, `Chorus#2`
gives `no chorus 2`. The arrangement's note is its `{x_arrangement}` value as written in the
source. Large print would come last, which this plan does not reach.

**The name start.** Among the `.docx` files directly in the target folder (Word's `~$`
owner files passed over) whose name `check.kind_from_name` reads as a chart or a lyrics sheet,
take the part before the first ` - ` of the most recently saved one (ties as above). Where
there is none: for the song's own source, the song folder's name; for an arrangement in a
version subfolder, the name start of the parent song folder, found the same way there, or
the song folder's name. A version subfolder's own name (`Karen version`) is never a name
start. Combined files (`<m-d-yy> chords.docx`) and files `kind_from_name` refuses are never read
for a name start.

## 2. Judging the targets

Every sheet is built in memory first. Then each target is judged, and nothing is written
until every target has been judged:

| State | How it is found | Without `--overwrite` | With `--overwrite` |
|---|---|---|---|
| missing | no file of that name | written | written |
| the same | section 2.1 says same | left alone; said to be the same | the same |
| different | section 2.1 says different | not written; the difference and a proposed name are printed; the run stops | printed the same way, then replaced after a backup (section 3) |
| blocked | a lock file beside the target (`files.find_lock`); with `--overwrite`, also `files.refusal(target)` (Read-only, `_backups` a file) | the run stops | the run stops |

If any target is different (without `--overwrite`) or blocked, the run writes nothing at all,
prints `nothing was written`, and exits 1. A run with everything missing or the same writes
the missing ones and exits 0. This mirrors `sheets service` (parent 4.3): one run never
leaves half its sheets written by its own refusal, and running it again finishes it.

A target that cannot be read (a permissions error, a file that is not a Word file) stops the
run with the error, naming the file, and nothing is written.

### 2.1 When an existing file is the same

1. Equal bytes: the same, with nothing drawn.
2. A chart: the new build is written into a work folder (`render.process.work_folder`)
   under the target's own name, and `compare.compare_files(existing, new, chart=True,
   draw=...)` compares the two as drawn by LibreOffice, with one LibreOffice profile for the
   whole run. A lyrics sheet: `compare_files(..., chart=False, ...)`, by its lines, with no
   drawing.
3. If the comparison says the same, the new format check (section 4) runs on the two
   documents. Any format difference makes the file different.

A render that fails (LibreOffice or Ghostscript missing or timed out) stops the run with the
error; nothing is written. A chart is never written over an existing one that could not be
compared.

### 2.2 What is printed

One block per sheet, in the order keyed chart, numbers chart, slide lyrics sheet,
congregation lyrics sheet, after one line naming the folder (relative to the Songs folder):

```text
Lorem Ipsum/
  Lorem Ipsum - G.docx: written
    no road map in the source, so none is printed
  Lorem Ipsum - #.docx: the same as the existing file; left alone
  Lorem Ipsum - lyrics.docx: the existing file differs from this build: 1 line changed
    line 7 changed
    to write this build beside it: --as "Lorem Ipsum - lyrics (new).docx"
nothing was written
```

- The notes each `compose` call returns (`Built.notes`: things left out, dropped sections
  with their first two words, chords not placed within the allowance) print under the
  sheet's line, every run, written or not.
- A difference prints `Comparison.summary()`, then the detail lines (`Comparison.lines()`
  for chords and words, then the format lines of section 4), at most 12, then `and N more`.
- The proposed name is `files.proposed_name(target)`, with its warning when it has one.
- The final line is `nothing was written` when the run stopped, and nothing when it did not.
- No line quotes more than two words of a lyric (parent 7.1); the comparison and format
  lines name lines by number.

## 3. Writing

After judging, each missing target is written with `files.write_new(target, data)`, and
each different target, under `--overwrite` only, with
`files.replace_with_backup(target, data, expected=<the bytes judged>)`, which makes the
dated backup in `_backups` first and refuses a file that changed since it was judged (parent
7.2). `--as` writes with `write_new` only.

A failure during the writes (a lock that appeared, a file changed since judging, a rename
Windows refused) stops the run there. The message says which sheets were already written and
which were not; status 1.

`build` does not record what it writes in `_backups/written.json`: that record is for
combined files, whose hand edits `--discard-edits` guards (parent 7.2). A single sheet's hand
edit is seen by the comparison, and `--overwrite` is the user's answer to it (decision D25).

## 4. The format check

`compare.format_difference(existing: Document, built: Document) -> tuple[str, ...]`, pure
(no drawing), returns one line per format difference, empty when there is none. It is
called only after the words and chords are found the same, so the two documents hold the
same text.

What it compares:

- **Each line, in order.** For each line, the formats of its runs that hold any character
  other than a space, in order, with neighbouring runs of the same format merged; and the
  line's break size, bold and italic. A run of spaces only is left out, because spaces set
  where a chord sits, and the drawn comparison already judged that (so a fine space of a
  different size is not a format difference). A line whose formats differ prints
  `line N: <existing formats> in your file, <built formats> in this build`, with formats
  named as `check.Format.describe()` names them (`bold 12 pt`, `regular 14 pt`). `N` counts
  the existing file's lines, as `compare` does.
- **Line count.** Two files with different numbers of lines (spacer lines included) print
  `the files have different spacer lines` once, and lines are not compared one by one.
- **Paragraphs.** Each paragraph's line spacing, space after and column break; one line per
  differing paragraph, `paragraph N: the spacing differs`.
- **Page setup** (`PageSetup`, every field) and **footer**: `the page setup differs`,
  `the page footer differs`.

`Document.default_size` is not compared: every run's size is already resolved.

`document_difference` (used by `sheets service`) is unchanged.

## 5. The congregation lyrics sheet's chorus

`compose.congregation_lyrics` prints a chorus in regular type like every other section
(rules document 3.2 rule 2, changed 2026-12-10). The slide lyrics sheet still bolds a
chorus. The fixture `tests/fixtures/lorem-sample-congregation.docx` is changed to match: its
chorus lines lose bold, and nothing else in it changes. The Template sample it was copied
from (`Songs/__About, Other/Template/Lorem Ipsum Sample - lyrics (congregation sheet).docx`)
is the user's file and is not edited by this plan; the final report hands the user that
change.

`check` accepts body text in bold or regular type on a congregation sheet
(`check.allowed_formats` holds both), so it neither requires nor forbids a bold chorus; and
the lyrics sheet importer does not tell the two kinds apart. Neither changes. A test pins each of those facts so a later change shows.

## 6. Placement and acceptance

- **Own-syllable test (parent 12.4, "Rendered positions").** A `local` integration test
  builds the Lorem keyed and numbers charts from `tests/fixtures/lorem_sample_source.cho`,
  renders each, and checks every chord over words lies within 0.8 pt of its own syllable:
  for chord `k` of source lyric line `L`, at letter `n` (the `n`-th character of the line's
  text that is not a space), `compare.chart_rows` gives the rendered row's `letters[n]` and
  the chord's `Mark.left`. Left out, and listed by the test: chords after the last word (no
  syllable) and chords the build's own notes report as not placed within the allowance
  (crowded, decisions D9 and D24). The key-change chart of parent 12.4 (`--key G,A`, only
  the last chorus after `{key: A}`) is checked the same way.
- **Chords after the last word (decision B2).** Not placed differently. The known exception
  in the samples row (parent 12.4: line 31, chord `4`; line 67, chord `1/3`) stays.

## 7. Decisions

| # | Question | Decided | Why |
|---|---|---|---|
| B1 | Does a format-only difference make an existing file "different"? | Yes, through `format_difference` (section 4), run only after the words and chords match | Otherwise a rules change of format (the congregation chorus, a size) never reaches an existing file: a rebuild calls it "the same" and leaves it. Spaces are left out so chord placement is judged once, by the drawn comparison |
| B2 | Place a chord after the last word differently? | No | `compose` places it as many spaces past the words as the source has characters past them, at least two spaces after the chord before it (rules 2.3 chord line item 5, D28). The two sample chords were spaced by hand in whole spaces at a distance a character count cannot express; the rebuild follows the rule, the sample does not need to |
| B3 | Tell an old congregation sheet named `- lyrics.docx` from a slide sheet by its content (parent decision D7)? | No; compare it by its lines like any lyrics sheet, detail capped at 12 lines | Probe of 2026-12-20 over the real Songs folder: of 13 sheets named `(congregation sheet)`, 1 has repeat markers and 4 have no bold chorus; most slide sheets (`PPT lyrics`, `- lyrics`) have no repeat marker, long blocks appear in both kinds, and line spacing (1.0, 1.08, 1.15) and body size (11 to 24 pt) are mixed in both. Since 2026-12-10 a new congregation sheet has no bold chorus either. No content rule separates them, and a wrong guess would hide a real difference. The old file is never written over without `--overwrite`, whatever its kind |
| B4 | Does one stopped sheet stop the whole run? | Yes: all targets are judged first; any different or blocked one means nothing is written | As `sheets service`: a run is all or nothing, and running it again finishes it |
| B5 | `--large-print` before large print exists | Refused with a message; nothing written | A chart scaled up is not a large print chart (rules 3A item 10: laid out again at 14 pt); writing a wrong one is worse than none |
| B6 | Record built sheets in `written.json`? | No | Parent 7.2 keeps that record for combined files; a single sheet's hand edit is seen by the comparison (D25) |
| B7 | Name start for an arrangement in a version subfolder with no sheets | The parent song folder's name start | The subfolder's name (`Karen version`) is not the song's name |
| B8 | Print page counts? | No | `sheets check` gives them and the `song-chart` skill runs it after a build; a build with no existing file draws nothing, so a page count would add a render to every build |
| B9 | Where the shared drawing helper lives | `commands/check.py`'s private `_Drawings` moves to `songsheets/commands/drawings.py` as `Drawings`, used by `check` and `build` | The comparison plan's "For sibling plans" says to do exactly this when a second command needs it |

## 8. Changes to the parent spec

- Status line and section 14: `sheets build` built; the congregation sheet change done;
  next is `sheets meta`, then `sheets import`.
- Key terms, "Congregation lyrics sheet": every section once, chorus not bold.
- 4.1: the Chorus row (bold on the slide lyrics sheet only) and the "Congregation lyrics
  sheet" row (no bold chorus).
- 4.3: the `build` row (`--large-print` refused until build step 7; `--congregation`
  without bold choruses); "When the file already exists": a format difference counts
  (section 4 here), and the lyrics-sheet paragraph says a `- lyrics.docx` is compared by its
  lines whatever its kind (decision B3), replacing the content rule.
- 11: the table's rows for `sheets build` and the congregation change say Built, with this
  spec and its plan; the child-plans comment gains the plan.
- 12.3 and 12.4: the rows that expect a bold chorus on a congregation sheet; the
  `build --lyrics` row about an old congregation sheet (2172) follows decision B3; the
  `--large-print` rows say they wait for build step 7; the samples row records decision B2.
- 13: the `Refrain` row (bold on the slide lyrics sheet only).
- README: `sheets build` joins "Commands built so far"; the status table and the planned
  commands sentence change.

## 9. Testing

Unit tests (no LibreOffice) cover, with Lorem Ipsum sources in a temporary Songs tree and
`SONGSHEETS_SONGS` set to it:

- names: every row of the names table, variant-note order, `Chorus#2` to `no chorus 2`, the
  name start from an existing chart, from the most recent of two, alphabetical tie, none
  (folder name), and an arrangement subfolder with and without sheets (decision B7);
- the parent 12.4 rows for `build` that need no render: no source, no such song, two places,
  container folders, mashups, letter case, arrangements, `--skip` errors, nothing left,
  `{key: Bm}`, `--key G,A,B`, no sheet flag, every `--as` refusal, lock files (beside the
  target, beside another chart), `--overwrite` with an unwritable `_backups`, Read-only
  target, a lyrics sheet that is the same, differs (proposed name printed, bytes unchanged),
  and `--overwrite` on it (backup first, then the new file), one blocked sheet stopping a
  two-sheet run with nothing written, and `--large-print` refused;
- `format_difference`: same documents; a bold change; a size change; a break size change; a
  spacer line added; paragraph spacing; page setup; footer; spaces of another size ignored;
- the congregation sheet: chorus regular, verse regular, the fixture equal to a fresh build;
  `check` passes the new fixture; the slide sheet still bolds its chorus;
- `Drawings` moved without a change in `check`'s behaviour (its existing tests pass).

Integration tests (`local`, LibreOffice) cover: a chart that is the same (built twice); a
chart with one chord moved 3 pt by hand (one chord named, `(new)` proposed, nothing
written); the same build with `--as`; a Template-style pre-toolkit chart compared (the
fixture samples); a chart differing only by a format change (a title size) called
different; the own-syllable test and the key-change chart (section 6).

A local run against the real Songs folder (the one-shot's "local installation" check) builds
one real song into a scratch copy of its folder, never into the real folder, and runs
`sheets check` on the result.

## 10. Not in scope

- Large print (build step 7), column fitting (`fit`, step 6).
- `sheets meta`, `sheets import`, `sheets catalog`.
- Minor keys in `--key`.
- The Template sample's change (handed to the user, section 5).
