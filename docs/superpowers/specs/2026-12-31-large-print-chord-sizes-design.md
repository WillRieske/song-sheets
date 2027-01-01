# Large print chord sizes, the `69` chord and the church name: design

Date: 2026-12-31. Status: approved in conversation, waiting for the written review.

## Summary

A large print chart is read from a music stand, and its chords are hard to take in at a
glance: the flat of `Ab` runs into the `maj7` after it, and the small words (`sus`, `add`)
sit low and small. This change gives each part of a chord its own size in large print, so the
chord's note, its minor `m`, its alteration and its bass note look different from each other.

Three smaller changes come with it:

- A 6-9 chord is written `69` on every sheet, and in every song source.
- A combined service file names the church after the date, when the church is known.
- Files that the tool reads, and that a person does not normally read, start with a short
  comment that says what the file is for.

Regular 12 pt charts look exactly as they do today, apart from `69`.

To make this possible the code stops deciding a chord's look at the moment it splits the chord
into parts. It first says what each part *is* (the root, the bass, an alteration), and a small
table for each kind of sheet then says how that part *looks*. This is the same division as
HTML and CSS.

"Welcome" is left out of service files by default. That is a rule for planning a service, not
for the tool, so it needs no code; it is recorded here in section 7.

## Key terms

| Term | Meaning |
|---|---|
| Root | The note a chord is named for: `A` in `Abmaj7`, `6` in `6m7`. |
| Accidental | A sharp or flat on a note: the `b` of `Ab`, the `#` of `F#`. |
| Alteration | Everything that changes the plain chord except the minor `m`: `7`, `sus4`, `add9`, `maj7`, `dim`, `69`. |
| Bass | The note after the slash: `B` in `G/B`. |
| Role | What one part of a chord is (root, minor, alteration, ...). The code's name for the idea. |
| Chord style | The table for one kind of sheet that gives each role its size and whether it is superscript. |
| Combined file | One of the three Sunday files: `<m-d-yy> chords.docx`, its large print copy, and `<m-d-yy> lyrics.docx`. |
| Packet converter | The `sheets large-print` command. It makes the large print chords file from the finished regular one, not from the song sources. |
| Defaults file | `service-defaults.txt`, kept in a church's folder above its service folders. |
| Service description | A Sunday's `<date> service.txt`, which `sheets service` reads. |

## 1. Scope

| Rule | Regular sheets | Large print |
|---|---|---|
| `69` spelling | yes | yes |
| Church name on the date line | yes | yes |
| Alteration words (`sus`, `add`, `maj`, `dim`, `aug`) superscript | no: on the line at 10 pt, as today | yes |
| New sizes (13, 14, 15, 16 pt) | no | yes |

"Large print" means both ways a large print chart is made: `sheets build --large-print` (one
chart, from its `.cho` source) and `sheets large-print` (the packet converter).

## 2. Chord roles and chord styles

### 2.1 Roles

`chords.typeset` returns a chord as pieces. Each piece has its text, a role, and whether it is
the flat sign from the symbol font. It holds no size and no superscript setting.

| Role | What it is | Example |
|---|---|---|
| `ROOT` | The root's letter or number | `A` in `Abmaj7` |
| `ROOT_ACCIDENTAL` | The root's sharp or flat | `b` in `Abmaj7` |
| `MINOR` | The minor `m` | `m` in `Am7` |
| `ALTERATION_WORD` | `sus`, `maj`, `add`, `dim`, `aug` | `maj` in `Abmaj7` |
| `ALTERATION_NUMBER` | An alteration's digits, and a sharp or flat among them | `7`, `69`, `7b9` |
| `SLASH` | The slash before a bass | `/` |
| `BASS` | The bass's letter or number | `B` in `G/B` |
| `BASS_ACCIDENTAL` | The bass's sharp or flat | `#` in `D/F#` |
| `NO_CHORD` | `N.C.` | |

`typeset` no longer joins neighboring pieces; that depends on their look, so it moves to where
the look is applied (2.3).

### 2.2 Chord styles

A `ChordStyle` gives each role a size in points and a superscript setting. There are two, held
in `profile.py` beside the sheet profiles, and each `SheetProfile` for a chart or packet names
one. Every piece is bold, as today.

| Role | Regular (`CHART`, `PACKET`) | Large print (`CHART_LARGE_PRINT`, `PACKET_LARGE_PRINT`) |
|---|---|---|
| `ROOT` | 12 | 14 |
| `ROOT_ACCIDENTAL` | 12 superscript | 15 superscript |
| `ROOT_ACCIDENTAL`, made larger (2.4) | never | 16 superscript |
| `MINOR` | 12 | 13 |
| `ALTERATION_WORD` | 10, on the line | 15 superscript |
| `ALTERATION_NUMBER` | 12 superscript | 15 superscript |
| `SLASH` | 12 | 14 |
| `BASS` | 12 | 13 |
| `BASS_ACCIDENTAL` | 12 superscript | 14 superscript |
| `NO_CHORD` | 12 | 14 |

The regular column is today's output exactly. The large print profiles lose `small_word_pt`
(11 pt), which nothing uses any more; the regular profiles keep theirs as the regular style's
alteration word size.

**The flat sign of a numbers chart** (`♭7`, `5/♭7`) is an exception that stays as it is
today: it is on the line, not superscript, at the size of the number it stands before (14 pt
before a root, 13 pt before a bass in large print). Inside an alteration (`7♭9`) it is
superscript with the digits around it. (Rules document 2.4, item 0a.)

### 2.3 Applying a style

`compose.chordline.chord_runs` asks the sheet's chord style for each piece's size and
superscript setting, builds one run per piece, and joins neighboring runs that come out with
the same format and font. For a regular chart the runs are the same as today's.

### 2.4 The larger accidental

In large print only, a root's accidental is 16 pt in place of 15 pt when it would otherwise
run into the alteration after it:

- a **flat**, when a superscript alteration comes straight after it: `Ab7`, `Absus`, `Abmaj7`,
  `Abadd9`, `Ab69`, `Abdim`. Not in `Ab`, `Abm`, `Abm7` (the `m` is on the line between them)
  or `Ab/C`.
- a **sharp**, when the alteration straight after it starts with `4` or `9`: `F#9`, `F#4`,
  `F#9sus4`. `F#9` can be read as F sharp with a 9 or as F with a sharp 9; the larger sharp
  says it belongs to the root. Not in `F#7`, `F#sus4`, `F#11` or `F#m9`.

A bass's accidental is never made larger. In a numbers chart the accidental stands before the
root's number, away from the alteration, so the rule never applies there.

The rule is a function in `chords.py` beside `typeset`: it is about reading a chord, not
about a sheet. A chord style says only whether it uses the larger size, and what that size is.

### 2.5 Examples in large print

| Chord | Pieces (size; `^` = superscript) |
|---|---|
| `Abmaj7` | `A` 14, `b` ^16, `maj7` ^15 |
| `Ab` | `A` 14, `b` ^15 |
| `Abm7` | `A` 14, `b` ^15, `m` 13, `7` ^15 |
| `Am7` | `A` 14, `m` 13, `7` ^15 |
| `Dsus4` | `D` 14, `sus4` ^15 |
| `G/B` | `G/` 14, `B` 13 |
| `D/F#` | `D/` 14, `F` 13, `#` ^14 |
| `Eb/Bb` | `E` 14, `b` ^15, `/` 14, `B` 13, `b` ^14 |
| `F#9` | `F` 14, `#` ^16, `9` ^15 |
| `F#7` | `F` 14, `#7` ^15 |
| `C69` | `C` 14, `69` ^15 |
| `6m7` (numbers) | `6` 14, `m` 13, `7` ^15 |
| `5/♭7` (numbers) | `5/` 14, `♭7` 13 (the flat sign in the symbol font) |

## 3. The `69` chord

- `QUALITIES` holds `69` in place of `6-9`. Every sheet prints `69`.
- A song source must write `69`. `6-9` is refused, with a message that says to write `69`, so
  there is one spelling. (`6/9` was never accepted: the slash starts a bass.)
- The two `.cho` files in the Songs folder that hold a `6-9` chord are changed to `69` by hand
  as part of this work, and every sheet built from them is rebuilt with the house's safe
  install step, which checks for hand edits first.
- The importers, which read old charts and text files, read `6-9` as `69` and say so in their
  notes, so an old chart can still be brought in.

## 4. Large print, both ways

### 4.1 `sheets build --large-print`

It already builds from the song source through `chord_runs`, so it follows the large print
chord style with no other change.

### 4.2 The packet converter (`sheets large-print`)

Today it maps sizes run by run (bold 12 pt to 14, bold 10 pt to 11). A chord part's size now
depends on its place in the chord, so the converter has to see each chord whole:

1. For each chord on a chord line (`_marks` already groups a line's runs into chords, bars and
   cues), join the chord's runs into its name, read it with the chord reader (letters first,
   then numbers), and build its runs from the large print chord style.
2. Do the same for each chord inside a one-line note such as `Interlude: G | D`: a stretch of
   bold, not italic runs between the note's italic words.
3. A chord that cannot be read (something typed by hand that is no chord) keeps today's size
   mapping, and the build's notes name the line, so nothing is lost and nothing is hidden.
4. A note line set at 12 pt because it was too wide at 14 pt keeps the regular chord style,
   as it keeps the regular sizes today.

Each chord's place over its syllable is worked out again from the new widths, as it is today.
Superscript width stays 65% of the character's width at its size.

### 4.3 Line height

A chord line that holds a 15 or 16 pt run is a little taller than a 14 pt one. Column fitting
measures a rendered file, so it sees the real heights and needs no change. A chord line's line
break stays bold at the body size.

## 5. The church name on the date line

### 5.1 Where the name comes from

The first of these that gives a name:

1. a `church:` line in the service description;
2. a `church:` line in the nearest defaults file at or above the service folder.

With neither, the date line is as it is today. The value is the name as it is to be printed
(`Lorem Ipsum Church`). An empty value, or `church:` given twice in one file, is an
error that names the line, as for `hymnal:`.

Reading the defaults file moves from `service/hymnal.py` to a new module,
`service/defaults.py`, which returns every setting the file holds (`hymnal`, `church`);
`hymnal.choose` and the new church lookup both use it. `Service` gains `church: str | None`.

### 5.2 How it prints

In all three combined files the first line is the date, then two spaces and the name:

`January 10, 2027  Lorem Ipsum Church`

The date is at the sheet's date size (14 pt in large print, 12 pt in the other two). The two
spaces and the name are 12 pt (`church_pt` in the profiles that have a `date_pt`).

### 5.3 A line too wide for the column

When the line is wider than the column, both sizes go down 1 pt together (14 and 12, then 13
and 11, and so on) until it fits, and the build's notes say what sizes were used. The name is
never set below 8 pt: if the line is still too wide there, it is left at that size and the
notes report it as too wide.

### 5.4 The packet converter

The converter works from the regular file, where the date and the name are one 12 pt line. It
takes the first line of the file when it reads as `Month D, YYYY`, with or without two spaces
and more text after it, and builds the line again from scratch at the large print sizes (5.2,
then 5.3). A line that was set smaller in the regular file is therefore not carried over
small.

## 6. A comment at the top of tool files

Files the tool reads, which a person does not normally open, start with a short comment: what
the file is for, what made it, and how it is used.

| File | Comment form | Change needed |
|---|---|---|
| `service-defaults.txt` | lines starting with `#` | none: already ignored |
| `<date> service.txt` | lines starting with `#` | the description reader learns to ignore a line whose first character is `#` |
| `large-print.json` | a `"comment"` entry at the top | the layout reader accepts and ignores it |

Not included: `readings.txt` already opens with a sentence for its reader, and is text a
person reads; the hymnal index `.csv` is opened in a spreadsheet, where a comment line would
become a row of data.

A file the tool writes gets its comment from the tool. A file written by hand or in planning
(the service description, the defaults file) gets it from whoever writes it; the wording for
each is given in the README's section on that file, so it is the same every time.

As part of this work, a `service-defaults.txt` is created in the church's own folder, above
its service folders, with the church's real name:

```text
# Defaults for every service planned in the folders under this one.
# Written by hand; read by `sheets service` (song-sheets), which looks for the
# nearest file of this name at or above a service folder.
# A line in a service's own description overrides the same setting here.
church: Lorem Ipsum Church
```

## 7. Welcome (a planning rule, no code)

- A new service description has no `item Welcome` line. To print the heading, write the line.
- `services-notes.md` has no Welcome row in its order table or its sharable order, unless
  asked for. Its `### Welcome` script section stays: it holds what is said at the start.
- Older service folders are not changed.

This is recorded in the user-level planning notes (the memory file on service notes), not in
this repository.

## 8. Rules document and checker

`docs/song-sheet-formatting-rules.md`:

- 2.4: the chord table gains a large print column and the `69` row; item 0 and 0a say what
  large print does; the larger accidental (2.4 of this design) is a new item.
- 2.6: the large print size table gains the chord sizes and loses the 11 pt small word.
- 3A item 3: the date line with the church name, and what happens when it is too wide.
- 3A: a note that Welcome is not a section by default.
- Section 4, the quick reference: the new rows.

The test that reads the rules document and `profile.py` and fails when they differ covers the
new sizes.

`sheets check`, for a large print chart: allows bold 13 pt, and bold superscript 14, 15 and
16 pt; no longer allows bold 11 pt. The regular chart's allowed formats do not change.

## 9. Tests

Written first, in the house style (When/should, one group per method, Arrange/Act/Assert).

- `typeset`: the role of each piece, for letters and numbers, with and without a bass.
- The larger accidental: `Ab7`, `Absus`, `Abmaj7`, `Ab69` yes; `Ab`, `Abm7`, `Ab/C` no;
  `F#9`, `F#4` yes; `F#7`, `F#sus4`, `F#m9` no; never for a bass; never in numbers.
- `chord_runs` with the regular style: the same runs as before this change, pinned for a
  list of chords that covers every role.
- `chord_runs` with the large print style: every row of 2.5.
- `69`: read, printed, converted to numbers and back; `6-9` refused with its message; the
  importers read `6-9` as `69` with a note.
- The packet converter: chords on a chord line and in a note are restyled; an unreadable
  chord keeps the old mapping and is named in the notes; a 12 pt note keeps the regular style.
- The date line: no church, a church, a line made smaller, a line still too wide at the
  floor; the converter rebuilding it.
- The defaults file and the description: `church:` read, overridden, empty, given twice; a
  `#` line ignored in a description; `"comment"` ignored in a layout file.
- `sheets check`: the new large print formats pass, bold 11 pt fails.
- Rendered (integration): one large print packet builds, fits and passes `sheets check`.

The pure core (`chords.py`, the chord style lookup) stays in the mutation run.

## 10. Rollout

1. Land the code, rules document and tests.
2. Change the two `.cho` files to `69`; rebuild their sheets with the safe install step.
3. Create the church's `service-defaults.txt` (section 6).
4. Rebuild the example in `docs/examples/large-print`.
5. Update the planning notes for Welcome (section 7).

Existing Sunday files are not rebuilt. The next service built picks the rules up.

## 11. Not in this change

- Regular charts' chord sizes.
- A command argument for Welcome.
- A comment at the top of `readings.txt` or the hymnal index.
