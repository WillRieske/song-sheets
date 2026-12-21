# Corrections after the first real service: design spec

**Date:** 2026-12-21

**Status:** draft

**Parent specs:** `2026-11-21-song-sheet-tooling-design.md` (sections 4.1, 4.3, 4.4, 4.5, 5,
7.2, 11, 12, 14), `2026-12-20-sheets-build-design.md` and `2026-12-21-sheets-import-design.md`.
Section 7 lists each sentence of theirs this spec changes.

## Summary

The tools built one real Sunday for the first time on 2026-12-21. They did the job, but every
one of its six songs needed its source edited by hand after the import, two songs needed a
second copy of their words only to play in one key, and several useful warnings were missed or
missing. This spec fixes the causes that belong to import, build and service:

1. **Import puts chords on syllables.** A chord typed over the gap before a word used to land
   one or two letters inside it. Import now moves a chord off a place where no syllable can
   start, and says where it did.
2. **Import reads more of what the charts say**: a key change written as a distance, authors who
   share a line with the tempo, a superscript written `5^7`, a verse that starts `3. ...`, and
   the credits at the foot of a text file. Where it cannot read something it says so plainly.
3. **A song can be played in one key for one Sunday**, and **a chorus written once can be
   printed after every verse**, each by one option, with no second source file.
4. **Smaller corrections**: chords inside a section's cue print as chords, a reading can stay
   out of the lyrics file, a chart written under a name of your own can be rebuilt, a sheet can
   be tried in another folder, a hymnal number can be set by command, and layout warnings are
   printed apart from the rest.

Column fitting, large print, the catalog conversion, the skills and the bulletin are separate
pieces with plans of their own, and stay out (section 8).

## Key terms

| Term | Meaning |
|---|---|
| Word piece | The letters of a word on one side of a chord. `r[D]ise` has the pieces `r` and `ise`. A word ends at a space or a hyphen. |
| Snap | Import moving a chord to the start of a word, because one of its word pieces has no vowel and so cannot be a syllable. |
| Distance cue | A key-change cue that says how far, not which key: `modulate up a step`. |
| Starred token | A road map token with a `*`, such as `C*`, for a section labeled `Chorus*`. |
| Numbered verse line | A line of words that starts with its verse number: `3. Lorem ipsum`. |
| Credits | The lines at the foot of a chart: CCLI number, authors, copyright. |
| Written-out copy | A section typed again in the source because it is sung again. |
| Layout warning | A note that a printed line is wider than its column, so Word will wrap it. |

## Evidence

A read-only probe of the user's Songs folder on 2026-12-21 (453 charts with chords that import
today):

| Question | Count |
|---|---|
| Chords inside a word whose place leaves a piece with no vowel | 4,755, in 420 charts |
| Chords inside a word that may be on a syllable start | 3,983 |
| Bars placed inside a word | 172 |
| Distance cues (`up a step`, `up a whole step`, `a step`, `one step`) | 30, 21 of them on numbers charts |
| Cues that say `modulate` and give neither a key nor a distance | 3 |
| Numbered verse lines read as a label or a note | over 100 different ones |

It also showed that a road map with a starred token is not read at all today: the whole line is
reported as text that was not read.

## 1. Import: where a chord lands

### Snapping (decision S1)

After a chord's letter is chosen as today (parent section 5 rule 8), and only for a chord strictly
inside a word (not at its first letter, and not past the words):

1. The piece before the chord has no vowel: the chord goes to the word's first letter.
   `r[D]ise` becomes `[D]rise`; `str[D]ength` becomes `[D]strength`.
2. Else the piece after the chord has no vowel: the chord goes to the first letter of the next
   word on the line. `loru[G]m ipsum` becomes `lorum [G]ipsum`. A piece that is only punctuation
   counts as having no vowel.
3. Else it stays. `a[G]men`, `lo[G]rem` and every other possible syllable start is untouched.

The vowels are a, e, i, o, u and y, in either case, with or without an accent; a digit counts as
one, since it is sung as a word. A chord is left where it is when:

- the piece after it holds an apostrophe with a letter on each side, or starts with an
  apostrophe and a letter (`could[G]n't`), or is `sm` or `thm` (`rhy[G]thm`): these are sung as
  syllables without a vowel;
- rule 2 applies and the line has no next word;
- the move would put it on or past the next mark, or on or before the mark before it.

Only chords snap. A cue on the chord line stays where it was typed.

Each line with a snap gets one note, `changed: Verse 1, line 12: 2 chords moved to the start of a
word`. The rule holds for Word charts and text files, house and loose. The round trip then lists
those chords as moved, which is right: the source is better than the chart. A chart the toolkit
built from a source with a chord in such a place (the Lorem sample has two, `l[G]orem` and
`l[Am]au`) no longer comes back exactly the same; the acceptance tests name those two.

### Bars (decision S2)

A bar inside the last word of a line is written past the words, and every mark after it with it,
by the existing rule for marks past the words. It is then an ordinary `|`, not `[*|]`, so it does
not cut a word in two. A bar inside any other word goes to the start of the next word, under the
same "never on or past another mark" rule. The note `a bar line over the words is kept as an
annotation` stays for that second case.

## 2. Import: key changes

A key-change cue is looked for where it is today: the cue of a label and a note's text. What
follows `modulate` (or `mod.`, `mod`) is one of:

| Cue | Keyed chart | Numbers chart |
|---|---|---|
| `to A` | `{key: A}`, as today | Not applied, and noted, as today: a number has no key to compare with |
| A distance (below) | The key that far from the key in force | The same; the numbers after it are read from the new key |
| Neither | Not applied; noted | Not applied; noted |

A distance is an optional `up` or `down` (up when missing), then `a`, `one` or a number, an
optional `half` or `whole`, and `step` or `steps`: `up a step`, `a step`, `one step`,
`up a half step`, `down a whole step`, `up 3 half steps`. A step with neither word is a whole
step, which is how the user's charts use it. Letter case is ignored.

- **The new key** is spelled as the first key of that pitch in `chords.KEYS`.
- **The file name's second key** (`- C,D`) is used for the first change of a keyed chart with a
  distance cue. If it is not the key the distance gives, the file name wins, since the chords
  are written in it, and a note says both.
- **What is left of the cue** is kept as a comment, as today: `modulate up a step; lorem` leaves
  `lorem`. The build prints its own cue.
- **The note when a cue is not applied** reads `left out: line 30: a key change that names no key
  or distance was not applied; add {key: ...} before the section that changes`. The cue stays in
  the source as a comment. `modulate & repeat ...` on a line of its own is such a cue.
- **A cue inside a line of words or chords** (an annotation) is not a place a key can change
  (parent 4.1). It gets the same kind of note, naming the section, and stays an annotation.

The existing note about a file name with two keys and no cue stays for that case only.

This replaces parent 4.5's rule that a numbers chart's key change is never carried over: a
distance cue gives everything the source needs. A numbers chart with no cue is unchanged.

## 3. Import: the header, verses and credits

- **Authors with the tempo.** A header line with a tempo or a `Key:`, no road map, and other text
  is the authors line plus those parts, when the line may be an authors line today (italic and
  not bold on a house chart; any on a loose one) and no authors were read yet. The other text,
  trimmed of spaces and `,;~`, becomes `{composer}`. A `capo N` in it is taken out and noted as
  not kept (a capo belongs to a Sunday). A road map line may still follow: each of road map,
  tempo and key is taken from the first header line that has it.
- **Starred tokens.** A road map token may end in `*`, so `V1-C-V2-C*` is read. `compose` already
  resolves such a token.
- **Numbered verse lines** (decision S3). A line that starts with a number, a period and words
  (not a CCLI line), directly under a chord line or a blank line, is words, however it is
  formatted. It starts the section `Verse <number>`, with the chord line above it as that
  section's first, and the number is left out of the words. One note per file says so. Its bold
  or italic type is ignored, so the line is not taken for a cue.
- **Trailing dots.** `...` or the one-character form, alone or straight after a chord on a chord
  line, no longer stops the line from being a chord line. The dots are left out and noted.
- **The title** (decision S4). When the title and the song folder's name have the same letters
  and digits, ignoring case, spaces and punctuation, the source takes the folder's spelling, and
  a note says so if they differ. The title is kept when it holds a character a folder name cannot
  (`? : " / \ | < > *`), since the folder then has less. The first line of a **text file** that is
  wholly in parentheses is not a title: the folder's name is used and the line is noted as left
  out, as is each line after it up to the first blank line. `sheets import` passes the name in a
  new `ImportOptions.song_name`; with none given nothing changes.
- **Unlabeled verses.** When a chart has two or more blocks of words with no label, or one beside
  a labeled verse, they are named `Verse 1`, `Verse 2`, ... in order, passing over numbers
  already used. A single one stays `Verse`, which road map token `V` names.
- **Credits.** Today the body ends at the last CCLI line. It now ends at the first CCLI line that
  has no chord line or label after it. The credits' CCLI lines are read together: the first song
  number and the first copyright found are used. Other lines there: when no authors were read, the
  first becomes `{composer}` with a note; the rest are noted as not placed. So `CCLI Song # N`,
  then the authors, then `© ...` is read whole.

## 4. Import: text files and the command

- **`^` inside a chord** marks a superscript in the user's text files. `5^7` is read as `57`, and
  `6^7/#1` as `67/#1`, wherever chords are read: a `^` with something before it is dropped if the
  result is a chord. A `^` that starts a word still starts a cue.
- **A line that looks like chords but was kept as words** is noted: on a chart read by its
  content, a line of words of at least two words, half or more of them chord-line words.
  `guessed: line 7: looks like a chord line but was read as words; an item on it is not a chord
  this tool knows`.
- **`<file>` and `--words` may be relative to the Songs folder.** A relative path is looked for
  where the command runs, then in the Songs folder. When neither has it the message says both
  places were tried.
- **A title in Title Case** gets a note when a small word inside it (`a an and as at but by for in
  of on or the to`) starts with a capital: `guessed: the title capitals "The"; tidy {title} if
  that is not wanted`. The words quoted are at most two.

## 5. Build and service: two chart options

Both options are a change to the song before it is built: a function that takes a `Song` and
gives a new `Song`. They live in a new module, `compose/arrange.py`, so every builder works on the
result unchanged and large print will get them for nothing.

### One key throughout (decision S5)

`sheets build <song> --key A --no-key-change`, and `song Lorem | key A | no-key-change`.

- Every section after a later `{key}` is rewritten into the song's first key by its numbers (as
  `chords.transpose` does), its chords, chord-only lines, lead-ins and chords in comments alike,
  and the later `{key}` is dropped. So no cue is printed and there is no second column.
- It is refused with two keys (`--no-key-change: give one key`) and on a source with no key
  change (`the song source has no key change`).
- With `--numbers` it leaves the cue out. With lyrics sheets only it changes nothing and is
  accepted.
- The file name's note is `no key change`, after the arrangement and before the skipped sections:
  `Lorem - A (no key change, no verse 2).docx`. Lyrics sheets do not carry it.
- `build --key A,A` is refused, as `key A,A` already is on a service line, with a message that
  names this option. So is the service line's message.

### The chorus after every verse (decision S6)

`--repeat-chorus`, and `| repeat-chorus` on a song line. The chart prints its sections in road map
order: a section of the chorus kind each time the road map comes to it, every other section the
first time only.

- `skip` is applied first, and its sections are gone from both the chart and the road map.
- A chorus due twice running (`CC`, or `C-C`) is printed once; the road map line says how often.
- A section the road map never names is printed after the section written before it, or first.
- A note between sections stays after the section it was written after.
- A source whose chorus is already written out after each verse gives the same chart as before.
  Two copies with different chords are both kept: each is printed at its own turn, and when the
  copies run out the last one is repeated.
- Refused: a source with no road map; a road map token that names no section (except `I`, `E`,
  `O`); a source that changes key, unless `no-key-change` is given too, since the key a repeated
  chorus belongs in would be a guess.
- Only charts change. Lyrics sheets already follow the road map. The file name's note is
  `chorus repeated`, after `no key change`.

On a `chart:` line (a pasted chart) either option is an error naming the line.

## 6. Build, service, meta: smaller corrections

- **Chords in a cue inside a section.** A comment inside a section that holds chords in square
  brackets prints them as a note between sections already does: transposed or numbered, bold,
  typeset, the rest in the cue's type. This holds for a section's first comment, which stays on
  the label's line, and for any other. A bracket that is not a chord is an error naming the
  section and line, as it is between sections. Import never writes one.
- **A skip that doubles the chorus.** When skipping a section leaves the same token twice running
  where the source's road map did not, the road map is printed as it is and a note says `skipping
  Verse 4 leaves C twice running in the road map (V3-C-C-V5); to change it, give the whole road
  map (roadmap ... on the service line)`. It is not closed up: after a skipped bridge the user may
  want the chorus twice.
- **`not-in-lyrics`** on an `item` line with a reading, or a `reading` line, keeps that reading out
  of the combined lyrics file. The chords file still prints it. With `lyrics-heading` it is an
  error, and so it is on an `item` with no reading.
- **Rebuilding an `--as` sheet** (decision S7). `build --as` records the file it wrote in
  `_backups/written.json`, as `service` does for combined files. `--as <name> --overwrite` is then
  allowed for a name that exists when the file still holds what the tool wrote there; it is
  judged, backed up and replaced like any sheet. A file edited since, or not written by the tool,
  is refused, and the message says which. Without `--overwrite`, `--as` on an existing name is
  refused as today. `import --as` is unchanged: a source is never replaced.
- **An `--as` name `sheets check` cannot read** is accepted with a note: `sheets check will not
  know what kind of sheet this name is; a name like "Lorem - G (one key).docx" can be checked`.
- **`build --out <folder>`** writes the sheets there instead of beside the source, under the names
  they would have, for a trial. The folder must exist and may not be in the Songs folder.
  Everything else (judging, `--as`, `--overwrite`) works on that folder.
- **`sheets meta --hymnal "TWC 77"`** sets the `{meta: hymnal TWC 77}` line: changes the line of
  that hymnal, or adds one after the other header lines, keeping other hymnals' lines. The code is
  checked by `check_code` and the number is digits only. Arrangement files that hold a line for
  that hymnal get the same change.
- **A public domain song** (its copyright text is a public domain credit, as rule 6.6 of `check`
  reads it) no longer gets the note that it has no `{meta: ccli}`.
- **Layout warnings** are printed last, under a line `check the layout:`, after a sheet's other
  notes in `build` and after all other notes in `service`. They are the notes that a line or chord
  line is wider than its column.
- **A reader that closes early.** When a command's output goes to a program that stops reading,
  the command goes on without printing, finishes its writes and gives its usual exit status.
  Today the error can end a run between two files.

## 7. Changes to the parent specs

| Where | Change |
|---|---|
| Parent 4.1, "Key change" row | Add what import reads (section 2) and `--no-key-change` |
| Parent 4.1, "Intro, outro" row | A note's chords print as chords inside a section too |
| Parent 4.1, "A first line holding road map" row | Authors with the tempo; starred tokens |
| Parent 4.1, hymnal row | `sheets meta --hymnal` sets it |
| Parent 4.1, `--skip Bridge` bullet | The doubled-token note |
| Parent 4.3, `import`, `build`, `meta` rows | The new options; `--as` with `--overwrite` |
| Parent 4.4, song and item tables | `no-key-change`, `repeat-chorus`, `not-in-lyrics` |
| Parent 4.5, reference key | A numbers chart's distance cue is carried into the source |
| Parent 5, rule 8 | Snapping, and bars inside a word |
| Parent 7.2, `--as` bullet | `build --as --overwrite` on a file the tool wrote and nobody edited |
| Parent 11 and 14 | A row for this piece; the state |
| Build spec 1 | The options, the notes in names, `--as` with `--overwrite` |
| Import spec 1, 2 and 6 | Relative paths, `song_name`, the corrections above |

The README's command table and the service options change with them.

## 8. Not in scope

| Item of the friction log | Why, and where it goes |
|---|---|
| Column fitting; poetry keeping its lines; carrying hand edits into a rebuild | The `fit` and large print plans (parent section 11) |
| Importing a chart in a version subfolder | The catalog plan, which defines the arrangement file it writes |
| Setup paragraph for agents; environment variables in the desktop app | The `song-chart` skill |
| **Repeating verse 1's chords over later verses** | Needs a way to count English syllables with no dependency, and a wrong count puts chords on wrong words. It wants a design of its own. |
| A key change in the middle of a verse | One song; the source format would have to allow `{key}` inside a section. Import now says plainly that it saw one. |
| Renumbering verses to match a hymnal; hiding one place's cues; the name a new chart takes from its folder | Low value, or the specified rule |
| The bulletin | Another project |

## 9. Decisions

- **S1. A chord moves only off a place where no syllable can start.** The log suggested "within
  about one letter of a word start". That would move `a[G]men` and `a[G]gain`, which are right.
  The vowel test fixes the reported cases and cannot touch a chord on a true syllable start,
  apart from the few vowelless syllables listed. It leaves some misplaced chords
  (`wande[D]red`) for a person.
- **S2. A bar never stands inside a word.** It marks a measure, not a syllable.
- **S3. A numbered line is a verse.** The number is the label the chart has.
- **S4. The folder's spelling of a title wins** when the letters are the same. The user names
  folders with care, and old charts often lack the commas.
- **S5. An option, not `key A,A`.** A key given twice is more often a slip, and is refused today
  for that reason.
- **S6. Road map order, not a rule about verses.** The road map already says when the chorus is
  sung, so a song with a bridge or a tag needs no rule of its own.
- **S7. Only `--as` files are recorded.** Sheets under their usual names already have
  `--overwrite`, which compares and backs up; recording them would add a `_backups` folder to
  every song folder.

## 10. Test cases

All on Lorem Ipsum. Unit tests for each rule and each refusal above, and these in particular:

| Case | Expected |
|---|---|
| `l[G]orem`, `str[G]orem`, `loru[G]m ipsum`, `lorem[G], ipsum` | Moved to `[G]lorem`, `[G]strorem`, `lorum [G]ipsum`, `lorem, [G]ipsum`; one note a line |
| `a[G]men`, `ip[G]sum`, `couldn't` with the chord on `n`, last word of a line | Not moved |
| Two chords that would land on one letter | The first keeps its place |
| A bar inside the last word, then a chord | The bar and the chord past the words, and a rebuild with no hyphen in the word |
| `modulate up a step` on a numbers chart in C | `{key: D}`; the same numbers rebuild; the cue reads `modulate up a whole step` |
| The same on a `- C,D` keyed chart; on a `- C,Eb` one | `{key: D}`; `{key: Eb}` and a note |
| `modulate & repeat` | Kept as a comment and noted |
| Authors with a tempo, then a road map line | All three read |
| `3. Lorem ipsum`, bold italic, under chords | `Verse 3` with its words and chords |
| A text chart with `5^7`, a lone CCLI number, authors and a copyright line | Every chord line read; number, authors and copyright in the header |
| `--no-key-change` on a source in D then E, built in A | Every chord as in an A chart; no cue; one column; the name's note |
| `--repeat-chorus` with `V1-C-V2-C-V3-CC` | The three verses in order, the chorus once after each |
| `--repeat-chorus` with `skip` | The skipped verse gone, and its chorus printed at each remaining turn |
| A cue with `[Bb]` in a section, keyed and numbers | Chords typeset, no brackets |
| `--as X --overwrite`: as written; edited since; never written by the tool | Replaced after a backup; refused; refused |
| `--out` in the Songs folder; not there; elsewhere | Refused; refused; written, song folder untouched |
| Output closed after one line | Every file still written, usual exit status |

**Against the local installation** (read-only on the user's files, results never committed): the
probe of the Evidence section is run again, before and after. No chart that imports today may
stop importing, no snap may land on a place with a vowelless piece, and the count of chords per
chart may only grow (a chord line that was read as words). A copy of the Sunday's six songs is
imported and built in a scratch Songs folder.
