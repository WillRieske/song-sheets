# A service that sings from two hymnals: design spec

**Date:** 2026-12-31

**Status:** implemented 2026-12-31 via `2026-12-31-two-hymnals.md`

**Parent spec:** `2026-11-21-song-sheet-tooling-design.md` (section 4.4: the grammar, the song
options, "Which hymnal, and when numbers print", the combined lyrics file; section 12.4). It also
amends `2026-12-26-fit-column-fitting-design.md` (section 4 step 2 and decision F8). House
format: `docs/song-sheet-formatting-rules.md`, 3A items 4, 6a, 6b, 9c and 11.

## Summary

Some Sundays the congregation sings from two books. The tools know one hymnal per service, so
the first such service was finished by hand. This piece closes the five gaps:

1. **Several hymnals.** `hymnal: TWC, GS` names two. Each song takes its number from the first
   of them its song source has a number in. `hymnal GS 517` on a song line names the book.
2. **Acronyms on titles.** With two hymnals the title line says which book: `Lorem Ipsum
   (TWC 496)`. With one it stays `(496)`.
3. **The large print layout file** finds a song whose title carries an acronym.
4. **A number and printed words.** `words V2-C` on a song line prints verse 2 and the chorus in
   the lyrics file as well as the title-and-number line.
5. **Long reading headings.** A reading heading wider than its column gets its book name
   abbreviated, and the run says so.

For example, this description:

```text
hymnal: TWC, GS

song Lorem Ipsum | key E | capo 4
song Dolor Sit | key D | hymnal GS 517
song Amet Consectetur | key F | words V2-C
```

prints the titles `Lorem Ipsum  (TWC 496)`, `Dolor Sit  (GS 517)` and
`Amet Consectetur  (TWC 238)` in the chords file. The lyrics file has a line for each
(`Amet Consectetur  #238`). The third song's line starts a column, with verse 2 and the chorus
under it.

## Key terms

| Term | Meaning |
|---|---|
| **Hymnal code** | The short word that names a hymnal in song sources: `GSC` in `{meta: hymnal GSC 517}`. |
| **Acronym** | The short word printed for a hymnal: `GS`. The same as the code unless the church's defaults file says otherwise. |
| **Defaults file** | `service-defaults.txt`, the church's own file in or above its service folders. |
| **Listed hymnals** | The hymnals a service uses, in the order written. |
| **Title-and-number line** | A hymnal song's one line in the combined lyrics file: `Lorem Ipsum  #140`. |
| **Reading heading** | The line that starts a reading: label, reference, translation, and any note. |
| **Bulletin command** | A separate project that reads the combined lyrics file and the service description. |

## 1. Several hymnals

**Where they are written.** The three places of the parent spec keep their order (command line,
description, defaults file), and each takes a list: `--hymnal TWC,GS`, `hymnal: TWC, GS`.
Spaces around a comma do not matter. `none` stands alone, never in a list. An empty place in a
list (`TWC,,GS`), a bad code, and one hymnal named twice (also once by code and once by
acronym) are errors; in the description a bad code or an empty place is reported with its line
number. On the command line a list with a space in it needs quotation marks.

**Code and acronym (T1).** The defaults file takes one new line per hymnal whose printed
acronym is not its code:

```text
hymnal: TWC
hymnal-acronym: GSC GS
```

The code comes first, then the acronym. Both follow the code rule (a letter, then letters or
digits, 12 in all). Wherever a person names a hymnal (`--hymnal`, `hymnal:`, a song line)
either word works, in any letter case. Song sources and index files hold the code; a source
line that holds the acronym (`{meta: hymnal GS 517}`, as a person who sees `GS` in print may
type) counts as that hymnal's too. Two source lines for one hymnal are an error, however each
names it. A line that is not two codes, a code given twice, and an acronym that is another
line's code or acronym are errors naming the line. A code no line mentions is its own acronym.

**The defaults file is read for acronyms even when the command line or the description chose the
hymnals (T2).** `sheets service` reads the nearest defaults file once per run
(`service.defaults`, from the large print chord sizes design, section 5.1), whatever decided
the hymnals, and a fault in it stops the run. `hymnal-acronym` lines are two more settings of
that one file, read by that one reader; `hymnal.choose` takes their `Hymnal` values. (Amended
2026-12-31: an earlier draft gave a note and went on when the command line or description
decided; two readers of one file were not kept.)

**A song's number.** The first of these:

1. The service line. `hymnal GS 517` names the book, by code or acronym. `hymnal 517` is enough
   when one hymnal is listed. With two or more listed, a bare number is taken only when exactly
   one listed hymnal has that number in the song source; otherwise the run stops and says to
   write `hymnal <book> 517` **(T3)**: a guessed book would send the congregation to the wrong
   page.
2. The song source's `{meta: hymnal CODE n}` lines: the first listed hymnal that has one. When
   the source has numbers in two listed hymnals, a note names both and says which was used.
3. The hymnals' indexes, in the listed order, by the exact match of today. The note that guesses
   a hymn prints only when no listed index matches.

A book on a song line that is not listed stops the run and says to add it to the `hymnal:` line
**(T4)**. With no hymnal chosen a song line's number is still only reported, not printed.

A song with no number in a listed hymnal, whose source has one in another, gets a note such as
`its source has GSC 311, and that hymnal is not listed for this service`. This is how a missing
`hymnal-acronym:` line shows itself.

When two songs print the same number from two books, a note says so, because the bulletin
command finds a hymnal song by its number alone.

The run's first line lists the acronyms: `hymnal: TWC, GS (the service description)`.

## 2. Acronyms on title lines

With two or more hymnals **listed**, every hymnal number on a song's title line in the combined
chords file carries its acronym: two spaces, then `(TWC 496)`, regular type at the body size.
With one listed it is `(496)`, whatever the hymnal.

**Listed, not "found in use" (T5).** The alternative was to print acronyms only when the songs'
numbers turn out to come from two books. Then swapping one song would change every other title.
What the person writes on the `hymnal:` line decides instead.

Rules 6b does not change: a title too wide with its number sends the number, acronym and all, to
the start of the authors line. The acronym is never on the road map line. The large print copy
is made from the finished chords file, so it carries what is printed there. A pasted `chart:` is
still not given a number.

**The lyrics file keeps `Lorem Ipsum  #311` (T6),** with no acronym, however many hymnals are
listed. The bulletin command on its main branch reads that line as `<title> #<digits>` and
nothing after. A branch of it, not merged, also reads `Lorem Ipsum  #311 (GS)`. When that is
merged, the lyrics file can print the acronym as a small change of its own. Until then the
lyrics file does not say which book a number is in, and the pull request says that.

**How the bulletin command reads the new grammar** (its code read on 2026-12-31). Its main branch
passes over `hymnal: TWC, GS` and `words V2-C`, and stops on `hymnal GS 517` ("not a whole
number"). The branch reads `hymnal GS 517`. So a service that names a book on a song line needs
that branch; one whose numbers all come from song sources does not.

## 3. The large print layout file

`sheets large-print` takes the hymnal number off a title before it compares it with `song` in
`large-print.json`. It knows `(311)` only. It will know an optional acronym too: `(GS 311)`.
The same pattern moves a number under a title that is too wide and names the song in fitting
notes, so all three are fixed together. An entry's `song` may be written with the number or
without. An acronym is capital letters and digits, so a title's own words in parentheses
(`Lorem (Ipsum 23)`) are not taken for one.

## 4. A hymnal number and printed words

A new song option, `words <road map>`: the sections whose words the lyrics file prints, as road
map tokens (`words V2-C`) in the order to print them.

- **With a hymnal number,** the lyrics file prints the title-and-number line, then the song's
  words as any song printed in full: its bold title, authors, chosen sections and CCLI line.
  The two are separate paragraphs **(T7)**, and the column break is before the first, so the
  number stands directly above the words. Column fitting takes them as one song. One paragraph
  headed `Lorem Ipsum  #238` was considered. The bulletin command recognizes a hymnal song by a
  paragraph of one line, and a song with words by an all-bold first line, so it would find
  neither.
- **With no number,** only the chosen sections print. The option chooses words; it does not
  depend on a hymnal.
- **The words come from the source as written,** with `words` as their road map and the line's
  `skip`. The line's `roadmap` does not affect them. A section `words` leaves out makes no
  note; a token matched by a guess does. A token given twice prints a repeat marker the second
  time.
- **The chart is not changed.** It keeps its own road map (the source's, or the line's
  `roadmap`), its capo cue and its number. `skip` applies to both the chart and the words.
- **With `chart:`** the pasted chart is unchanged and the words come from the song source,
  which is then needed. `roadmap` would then govern nothing, so `chart:`, `words` and `roadmap`
  together are an error with the line's number.
- A token that names no section stops the run, as in `roadmap`. So does one whose section
  `skip` drops, which `roadmap` passes over: a verse asked for by name must not vanish. Every
  such message starts with `words`.
- `words` on a song that `lyrics-file: none` or `lyrics-file: skip last N songs` leaves out is
  an error with the line's number: the two contradict each other **(T8)**.

## 5. A reading heading too wide for its column

Where the heading of a reading is wider than the column, the tool abbreviates the book names in
its reference: `Responsive Reading: 2 Cor. 13:11-14 LSB`. It does so in each file on its own: the
combined chords file, the combined lyrics file and the large print copy. A heading that fits
keeps its full name, so one reading may be spelled out in one file and abbreviated in another.

**Too wide** means wider than the column less 1 pt, by Arial's widths, the same allowance the
large print copy uses for its lines. A heading with a character Arial has no width for is left
as it is.

**What is changed (T9).** Column fitting already abbreviates such a heading, but only in its
second pass, when the last page is less than half full, and never in the lyrics file. Its table
of abbreviations (decision F8: `Rom.`, `Ps.`, `1 Cor.`, `2 Cor.` and so on) and its rule are
used here: a name at the start of the reference or after a semicolon, one at a time from the
left, until the heading fits. So `Luke 2:20; 2 Corinthians 5:19` becomes
`Luke 2:20; 2 Cor. 5:19`. The table moves to `compose.references`, where both read it. The
label, the numbers, the translation and any note are left alone. The second pass keeps its step,
which now seldom finds anything to do; a branch in progress is rewriting the passes, so the step
is not removed here.

**A heading with something after its translation (T10),** a note or a reading's text closed up
onto the line. That may wrap; abbreviating is for headings it helps. The name is abbreviated
when that makes the whole line fit, or when the heading without its note is too wide. Otherwise
the line is left as it was.

**What the run says.** `reading heading abbreviated to fit its column: 2 Cor. 13:11-14`, with the
file's name in front for `sheets service`. A heading that is still too wide without its note (or
that has no name to abbreviate) wraps, with the note `reading heading wider than its column:
<reference>; check the layout`. `sheets service` prints it under `check the layout:`;
`sheets large-print`, which has no such heading, prints it as a `note:`.

**In the large print copy** the heading is found in the finished chords file by its look: a bold
label that ends in a colon, then regular text, then a translation code in capitals at 10 pt. So
an edit made by hand there still carries over.

**The bulletin command** takes a reading's heading from the lyrics file, so an abbreviated one
would be printed so in the bulletin. A lyrics heading has no label and rarely overflows.

## 6. What changes where

| Unit | Change |
|---|---|
| `service.hymnal` | `Hymnal` (code, acronym); `Choice.hymnals` in place of `code`; lists; `choose` takes the acronyms; the `hymnal-acronym` setting is read in `service.defaults` |
| `service.model`, `service.description` | `SongEntry.hymnal_book` and `SongEntry.words`; `hymnal <book> <n>`, `words`, lists on `hymnal:` |
| `commands.service` | a song's number from several hymnals; the words apart from the chart; the files' own notes; the help texts |
| `compose.header`, `compose.packet` | a number may carry an acronym: `GS 517` |
| `compose.references` (new) | the abbreviations, moved from `fit.steps`, and fitting a reading heading |
| `compose.roadmap` | the sections a `words` option names |
| `fit.steps` | reads the table from `compose.references` |
| `compose.model`, `compose.combined`, `compose.readings` | `Outline.notes`; headings fitted; a number and words together |
| `compose.large_print` | the number pattern; reading headings fitted |
| Documents | README (command table, "Hymnal numbers", song options, layout file), rules document 3A items 4, 6a, 6b, 9c and 11, parent spec sections 4.4 and 11, column-fitting spec section 4 |

The user adds `hymnal-acronym: GSC GS` to the church's own defaults file. An older `sheets`
refuses that line, so it is added after this is merged.

## 7. Tests

Lorem Ipsum fixtures only. For each item, at least:

| Case | Expected |
|---|---|
| `hymnal: TWC, GS`, alias `GSC GS`, sources with one TWC and one GSC number | titles `(TWC 496)` and `(GS 517)`; no acronym on a road map line; lyrics lines `#496` and `#517` |
| `hymnal: TWC` alone | `(496)`, as today |
| One hymnal with an alias | a plain number |
| A source with numbers in both | the first listed hymnal's, and a note |
| `hymnal GS 517` and `hymnal gsc 517` | `(GS 517)` |
| A source line that holds the acronym; one line with the code and one with the acronym | taken; refused |
| `TWC,,GS`; a hymnal listed by code and by acronym; `none` in a list | refused |
| `--hymnal TWC,GS` | both used, the command line named |
| Each fault of a `hymnal-acronym` line | refused, naming the line |
| A title found only in the second hymnal's index | its number, and no guess from the first |
| A number only in a hymnal that is not listed; the same number from two books | a note each |
| A `chart:` song with two hymnals | pasted as it is, with the note |
| A bare number with two hymnals: in the source for one, and not in the source | taken; refused |
| A book that is not listed; no hymnal chosen | refused; a note |
| A broken defaults file with `hymnal:` in the description | the run stops, naming the file and line |
| A title too wide with `(TWC 130)` | the number and acronym start the authors line |
| `column_breaks` naming a song whose title is `Lorem Ipsum  (GS 311)` | the break is placed |
| A large print title too wide with `(GS 311)`; a title that ends in its own parentheses | the number and acronym move under it; nothing is taken off |
| `words V2-C` with a number | the title line starting a column, then verse 2 and the chorus; the chart keeps its number, cue and all its sections |
| `words` with no number, with `chart:`, with `roadmap`, with `skip`, with a token for a skipped or missing section, on a left-out song | as section 4 |
| A reading heading too wide at 14 pt only | spelled out in the chords file, abbreviated in the large print copy, with a note |
| Two books in a reference; one with no abbreviation; a short and a long note; still too wide; a wide lyrics-file heading | as section 5 |

Not tested by a program: how the pages look, and the bulletin command's reading of the result.

## Amendments

**2026-12-31, reconciling with the large print chord sizes design (merged first).**

- One defaults reader. `service.defaults` (`find`, `read`, `Defaults`) now also holds
  `hymnal-acronym` lines (`Defaults.acronyms`); this design's `find_defaults`, `read_defaults`,
  `Defaults` and `DEFAULTS_NAME` in `service.hymnal` are gone. `choose(flag, no_flag, described,
  default, default_source, acronyms=())` is the one choice; `Choice` has no `notes`.
- A faulty defaults file stops every run (T2's note-and-go-on is dropped), as section 5.1 of the
  chord sizes design says.
- One margin. `compose.text.DRAWN_MARGIN` (1 pt) is the room kept free by the date line, by a
  reading heading (`compose.references`) and by the large print converter. One measuring helper,
  `compose.text.runs_width`, serves them. The date line shrinks both of its sizes, and a reading
  heading abbreviates words; the two are different fits and share only the width and the margin.
- One notes field. `Outline.notes` holds the date line's notes and the reading headings' notes;
  `sheets service` prints it once per file with the layout notes of fitting.
