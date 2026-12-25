# Corrections after the first real service: design spec

**Date:** 2026-12-21

**Status:** implemented 2026-12-21 via `2026-12-21-first-service-corrections.md`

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
   printed each time the road map comes to it**, each by one option, with no second source file.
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
| Snap | Import moving a chord to the nearest syllable start, because one of its word pieces has no vowel and so cannot be a syllable. The place it goes to may be inside the word. |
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

There is no rule that a chord lands at the start of a word. Chords often belong to a syllable in
the middle of one, because of the rhythm of the song (the user, 2026-12-21), and every place where
a syllable can start is left alone. Only a place where none can is corrected, and the chord goes to
the **nearest syllable start**, which may be inside the word.

The rule is decided on the line **as typed**, before spaced hyphens are joined: in `lo - rem` each
typed syllable counts as a word here. After a chord's letter is chosen as today (parent section 5
rule 8), and only for a chord strictly inside a word (not past the words, and not at the word's
first letter; an opening quote mark or parenthesis is not a letter, so the chord in `([G]lorem` is
at the first letter)::

1. The piece before the chord has no vowel: the word's first syllable starts at its first letter.
   The chord goes to whichever is nearer to where it stands on the chart, by measured width (in a
   text file, by characters): that letter, or the first letter of the next word when no chord
   stands there and no punctuation stands between the two words (a tie goes to its own word).
   `r[D]ise` becomes `[D]rise`; `str[D]ength` becomes `[D]strength`; the chord in `th[D]e lorem`
   goes to `lorem` when it is drawn nearer that word (the user, 2026-12-22).
2. Else the piece after the chord cannot be a syllable: the chord is over the end of the word's
   last one. It goes to whichever is nearer to where it stands on the chart, by measured width:
   the start of that last syllable, or the start of the next word (a tie goes to the last
   syllable). In the line's last word there is no next word, and the chord goes to the start of
   its last syllable (of a one-syllable word, to the word's start): it never leaves the line
   (the user, 2026-12-22). A chord drawn past the last letter's right edge is past the words, as
   before. If another mark blocks the nearer place, the other is used.
3. Else it stays. `a[G]men`, `lo[G]rem` and every other possible syllable start is untouched.

A chord on a hyphen inside a word goes to the letter after it.

**A chord that holds the word** (the user, 2026-12-22). When a word starts on one chord and the
chord changes before the word is finished, the later chord stays exactly where it is, even where
no syllable can start: a held vowel takes a second chord (`[G]lor[D]m`, `[Dsus]lorst`, with the
second chord over the end of the word). It holds when the chord before it, with bars and cues
between them skipped, stands on the same word after its own placing, and it is over a letter of
that word or before the word's last letter or digit. A chord that starts within the drawn width of
the last letter stands over that letter, even when it is nearer a comma, a dash or a quote after
it; one that starts at or past the punctuation's own left edge is over the punctuation, past the
word, and the rules above apply to it. The first chord of a word follows the rules above
(`t[F#m7]o` still moves). With three chords on one word the second and third both stay. A chord on
a place where a syllable can start never moves, so none of what follows touches it (the last
letter of `holy` or `magna`).

A passing bass chord falls on the next short syllable, and tight spacing draws it over the end of
the word before. So a slash chord (`D/F#`, `4/2`) over a word's last letter, wherever on the
letter it starts, goes to the next word's first letter, when the line has a next word with no
chord on its first letter and no punctuation stands between the two words (a comma, a dash, a
closing quote or parenthesis: with one the chord falls in the breath between the words and stays;
an opening quote or parenthesis of the next word does not count). A plain chord there stays; from 0.4 of the letter's width on, when the next word has
no chord and no punctuation stands between, the line gets one note,
`guessed: Verse 1, line 4: a chord drawn at the end of a word was left there; it may belong to the
next word`. A text file can get that note too: a chord typed over the space after a word starts a
whole character past the letter. A bar before a held chord stays where it was typed when it has room
(after the mark before it, before the chord); with no room it goes with the chord. As the rule is
decided on the line as typed, each piece of a hyphenated word is a word of its own.

**Which pieces cannot be a syllable.** A piece with no vowel, a piece that is only punctuation, and
a last piece that is one silent `e` (`com[G]e`). The vowels are a, e, i, o, u and y, in either case,
with or without an accent. `y` is not a vowel at the start of a word before a vowel (`y[G]ou`), nor
as the whole last piece directly after a vowel (`da[G]y`). With a punctuation mark between the two
(`Lo.y`) the `y` is a syllable of its own, so a chord on the mark or on the `y` stays. A digit counts
as a vowel, since it is sung as a word. A last piece of `n't`, `sm`, `thm`, or `v'n` and its like
(`heav'n`) is sung as a syllable with no vowel, so a chord at its start stays.

**Where the last syllable starts**: at the consonant before the word's last run of vowels (both
letters of `ch`, `gh`, `ph`, `qu`, `sh`, `th`, `wh`), a silent final `e` not counted; at that run
when a vowel stands before it; at the word's first letter when it has only one run.

**Order.** Marks are taken left to right. A move is not made when it would put a chord on or before
the mark before it (at its new place) or on or past the mark after it (at its typed place). A
chord with no free place stays where it was.

Only chords move by this rule. A cue on the chord line stays where it was typed.

Each line with a move gets one note, `changed: Verse 1, line 12: 2 chords moved to the nearest
syllable`. The rule holds for Word charts and text files, house and loose. The round trip then
lists those chords as moved, which is right: the source is better than the chart. A chart the
toolkit built from a source with a chord in such a place (the Lorem sample has four, `l[G]orem`,
`m[G/B]inim`, `i[G/B]n` and `l[Am]au`) no longer comes back exactly the same; the acceptance tests name those
four. The hand-made numbers sample has a fifth, over the last letter of a word.

### Bars (decision S2)

A bar inside a word goes with the chord after it, when that chord is in the same word or at the
start of the next word or just past the words: it is written on the same letter, before the chord.
So a measure that starts on a syllable in the middle of a word stays there (`lo[*|][G]rem`), and
when the chord moves the bar moves with it. The source already allows `[*|][C]ipsum`, and it
builds as `|` then `C`. With no such chord, the bar goes to the start of the next word, or past the
words, unless another mark is in the way; then it stays. A bar past the words is an ordinary `|`.
So a bar and a chord typed over the end of a line's last word come out as the word, then the bar and the chord, which
does not cut the word in two. The note `a bar line over the words is kept as an annotation` stays
for bars still over the words.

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
- **Where it starts.** The new key, for reading numbers as well, starts at the next section, or at
  the section whose label carries the cue. When chords follow the cue in its own section, a note
  says they were read in the old key.
- **The file name's second key** (`- C,D`) is used for the first change of a keyed chart with a
  distance cue, through `source_key`, and never when the name has a capo (its second key is then
  the capo's shape). If it is not the key the distance gives, the file name wins, since the chords
  are written in it, and a note says both.
- **What is left of the cue** is kept as a comment, as today: `modulate up a step; lorem` leaves
  `lorem`. The build prints its own cue.
- **The note when a cue is not applied** reads `left out: line 30: a key change that names no key
  or distance was not applied; add {key: ...} before the section that changes`. The cue stays in
  the source as a comment. `modulate & repeat ...` on a line of its own is such a cue.
- **A cue that lands on the key already in force** is not applied: the build refuses such a `{key}`. It
  stays as a comment, with a note: `left out: line 8: a key change to D, the key already in force,
  was not applied`. When it is a distance and the file name's key is the key in force, one note
  says so and agrees with the cue: `left out: line 8: the cue gives D and the file name C, the key
  already in force; no key change was applied`. A cue and a file name that differ, with the cue
  applied, give the guessed note `the file name's key was used`.
- **A cue inside a line of words or chords** (an annotation) is not a place a key can change
  (parent 4.1). It gets the same kind of note, naming the section, and stays an annotation.

The existing note about a file name with two keys and no cue stays for that case only, and now says
`no key change cue was found`.

This replaces parent 4.5's rule that a numbers chart's key change is never carried over: a
distance cue gives everything the source needs. A numbers chart with no cue is unchanged.

## 3. Import: the header, verses and credits

- **Authors with the tempo.** A header line with a tempo or a `Key:`, no road map, and other text
  is the authors line plus those parts, when the line may be an authors line today (italic and
  not bold on a house chart; any on a loose one) and no authors were read yet. The other text,
  trimmed of spaces and `,;~`, becomes `{composer}` when it still holds a word. A `capo N`, a time
  signature (`3/4`) and text in parentheses are taken out first, and text that starts with `tune:`
  or `vv.` is not authors; whatever is not kept is noted. On a house chart the authors end at the
  line's first bold character, since cues and keys there are bold. A road map line may still follow: each of road map,
  tempo and key is taken from the first header line that has it.
- **Starred tokens and labels.** A road map token may end in `*`, so `V1-C-V2-C*` is read. A `*`
  straight after a label word belongs to the label, even in italic type (most of the user's charts
  set it so): `Chorus*`, not `Chorus` with a cue `*`. In `compose`, a token that mixes one letter
  plain and starred is read letter by letter, `CC*` as `C` then `C*`, but is printed as written
  unless one of its sections is skipped. A starred token with no starred section means the plain
  section, with a note. Without these three, a road map that is read for the first time would stop
  lyrics sheets that build today.
- **Numbered verse lines** (decision S3). A line that starts with a number, a period and words
  (not a CCLI line), directly under a chord line, a blank line or a note that is not itself
  numbered, is words, however it is formatted. It starts the section `Verse <number>`, with the
  chord line above it as that section's first. A note directly above, outside any section, becomes
  the verse's first comment. Under a label `Verse <the same number>` with no words yet, the line
  continues that section and starts none. The number is left out of the words, and a chord typed
  over it goes to the first letter. One note per file says so. Its bold or italic type is ignored,
  so the line is not taken for a cue.
- **Trailing dots.** `...` or the one-character form, alone or straight after a chord on a chord
  line, no longer stops the line from being a chord line. The dots are left out and noted.
- **The title** (decision S4). When the title and the song folder's name have the same letters and
  digits, ignoring case, spaces and punctuation, one of the two spellings is chosen: the one with
  more punctuation marks (apostrophes not counted), else the one with fewer capital small words,
  else the title as it is. A note says when the folder's was taken. The title is kept when it holds
  a character a folder name cannot (`? : " / \ | < > *`). A text file's title may be a Markdown
  heading (`# Lorem`). When a **text file**'s first line
  opens a parenthesis, the lines up to the one that closes it are a remark, not a title, and never
  run past a blank, chord, label or CCLI line. They are noted as left out, the folder's name is the
  title, and the header is read from the next line as usual. `sheets import` passes the name in a
  new `ImportOptions.song_name`; with none given nothing changes.
- **Unlabeled verses.** In a chart with no label at all and two or more blocks of words, the blocks
  are named `Verse 1`, `Verse 2`, ... and the note calls it a guess. Any other unlabeled block stays
  `Verse`, as today: beside labels it is more often the rest of a chorus.
- **Credits.** Today the body ends at the last CCLI line. It now ends at the first CCLI line that
  has no chord line or label after it. The credits' CCLI lines are read together: the first song
  number and the first copyright found are used; a later credits line that names a second song
  number, copyright or authors is noted as not kept. When no authors were read and exactly one other
  line stands there that does not speak of use or permission, hold license text or hold six digits
  running, it becomes `{composer}` with a note; otherwise each is noted as not placed. In a text
  file, a block of one line straight above the credits is the authors in the same way. When the
  only CCLI line has chords or labels after it, it is read and the body goes on to the end.

## 4. Import: text files and the command

- **`^` inside a chord** marks a superscript in the user's text files. `5^7` is read as `57`, and
  `6^7/#1` as `67/#1`, wherever chords are read: a `^` with something before it is dropped if the
  result is a chord. A `^` that starts a word still starts a cue.
- **A line that looks like chords but was kept as words** is noted: on a chart read by its
  content, a line of words below the header, of at least two words, half or more of them chord-line words and at least one a chord.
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
gives a new `Song`. They live in a new module, `compose/arrange.py` (the join of section S8 is in
`compose/join.py`), so large print will get them for nothing.
`--repeat-chorus` also takes the skip names, which refer to the source as written: it gives back
the arranged song, with the skipped sections and their tokens gone, and the notes on what was
dropped, worded as today; the builder is then given no skip. File names use the skip as asked, and
lyrics sheets built in the same run use the song as written. `service` keeps replacing the dropped
notes for its road map.

### One key throughout (decision S5)

`sheets build <song> --key A --no-key-change`, and `song Lorem | key A | no-key-change`.

- Every section, and every line outside the sections, after a later `{key}` is rewritten into the song's first key by its numbers (as
  `chords.transpose` does), its chords, chord-only lines, lead-ins and chords in comments alike,
  and the later `{key}` is dropped. So no cue is printed and there is no second column.
- It is refused with two keys (`--no-key-change: give one key`), on a source with no key
  change (`the song source has no key change`), and when no sheet is asked for.
- With `--numbers` it leaves the cue out. It is refused whatever the sheets when the source has
  no key change; a lyrics sheet is the same with it as without.
- The file name's note is `no key change`, after the arrangement and before the skipped sections:
  `Lorem - A (no key change, no verse 2).docx`. Lyrics sheets do not carry it.
- `build --key A,A` is refused, as `key A,A` already is on a service line, with a message that
  names this option. So is the service line's message, and both give it for two spellings of one
  key (`F#,Gb`).

### A key change in the middle of a verse (decision S8)

The source writes the rest of the verse as a second section with the same label and its own `{key}`:

```text
{start_of_verse: Verse 3}
[C]Lorem ipsum
{end_of_verse}
{key: D}
{start_of_verse: Verse 3}
[D]Dolor sit
{end_of_verse}
```

A section is **the rest of the section before it** when it comes straight after it with nothing but a
`{key}` between them, is of the same kind and has the same label (not none: a label that is only the kind's default, `Verse` on a verse or `Chorus` on a chorus, counts as none, so such parts are never joined), changes the key, both hold
words, and has no line of words in common with it or with an earlier part of the
same verse. An interlude of chords alone played again in the new key is therefore never joined.
(A last chorus written again in a new key with a changed line shares its other lines, so it is not
one; it stops the lyrics sheets as today.)

- A keyed or numbers chart prints it as today: its label again, with the key-change cue.
- Lyrics sheets, and a chart with `no-key-change`, join the two into one section, words and chords
  in order. So the label prints once. Each join is noted, since two sections given one label by
  mistake look the same: `Verse 3 is printed as one: it changes key half way`. A service whose chart
  keeps both keys prints the join once for its lyrics sheet: `Verse 3 is printed as one on the lyrics
  sheet: it changes key half way`.
- A chord line whose only words are a repeat count (`[C] | [G] x2`) holds no words, so it prints
  nothing on the lyrics sheets, and a section of such lines alone is not joined.
- One road map token, `V3`, stands for both parts, and `skip Verse 3` drops both. `Verse 3#2` still
  names the second part alone; a chart with `no-key-change` refuses it and says to write
  `skip Verse 3`, since one section cannot lose half of itself.
- Import's note about a key change inside a line now ends `; to write it, end the section there, add
  {key: ...}, and give the rest the same label`.

### The chorus each time the road map comes to it (decision S6)

`--repeat-chorus`, and `| repeat-chorus` on a song line. The chart prints its sections in road map
order: a section of the chorus kind each time the road map comes to it, every other section the
first time only.

- `skip` is applied first, and its sections are gone from both the chart and the road map.
- A chorus is not printed when the section printed just before it is that same chorus (`CC`, `C-C`,
  or `C-B-C` the second time, when the bridge is not printed again); the road map line says how
  often it is sung.
- Other sections print once, a pre-chorus included.
- A section the road map never names, and a line between sections, stays after the section it was
  written after, at that section's first printing; if that one is not printed, after the nearest
  earlier one that is, else first.
- **Written-out copies.** The nth turn of a section takes its nth written copy, for every kind of
  section. When the copies run out, a chorus repeats its last one and any other section is not
  printed again. A copy whose turn never comes is kept, placed like a section the road map never
  names, unless it is the same, chords included, as a copy that is printed. "That same chorus" in
  the rule above means the same chords too. So nothing written is lost, and a source whose chorus is already
  written out after each verse gives the same chart as before.
- Refused: no chart asked for (no sheet, or lyrics sheets alone); a source with no road map; a road map token that names no section (except `I`, `E`,
  `O`); a source that changes key, unless `no-key-change` is given too, since the key a repeated
  chorus belongs in would be a guess.
- Only charts change. Lyrics sheets already follow the road map. The file name's note is
  `chorus repeated`, after `no key change`. A chart named `no key change` joins the partial charts
  that `passed_over` lists, since it lacks its key change.

On a `chart:` line (a pasted chart) either option is an error naming the line.

## 6. Build, service, meta: smaller corrections

- **Chords in a cue inside a section.** A comment inside a section that holds chords in square
  brackets prints them as a note between sections already does: transposed or numbered, bold,
  typeset, the rest in italic. It is printed on a line of its own, a section's first comment
  included: on the label's line, `check` would read it as neither a label nor chords and import
  would lose the brackets. A bracket that is not a chord is an error naming the
  section and line, as it is between sections. Import never writes one.
- **A skip that doubles the chorus.** When skipping a section leaves the same token twice running
  where the source's road map did not, the road map is printed as it is and a note says `skipping
  Verse 4 leaves C twice running in the road map (V3-C-C-V5); to change it, give the whole road
  map (roadmap ... on the service line)`. Only a chorus is
  noted, with how many times running, and in how many places when more than one. It is not closed up: after a skipped bridge the user may
  want the chorus twice.
- **`not-in-lyrics`** on an `item` line with a reading, or a `reading` line, keeps that reading out
  of the combined lyrics file. The chords file still prints it. With `lyrics-heading` it is an
  error, and so it is on an `item` with no reading.
- **Rebuilding an `--as` sheet** (decision S7). `build --as` records the file it wrote in
  `_backups/written.json`, as `service` does for combined files; so does an `--as` file that is
  already the build byte for byte. `--as <name> --overwrite` is then
  allowed for a name that exists when the file still holds what the tool wrote there; it is
  judged, backed up and replaced like any sheet. A file edited since, or not written by the tool,
  is refused, and the message says which. `check_as_name` is shared with `import`, so `build` words
  its own refusal. Without `--overwrite`, `--as` on an existing name is
  refused as today. `import --as` is unchanged: a source is never replaced.
- **An `--as` name `sheets check` cannot read** is accepted with a note: `sheets check will not
  know what kind of sheet this name is; a name like "Lorem - G (one key).docx" can be checked`.
- **`build --out <folder>`** writes the sheets there instead of beside the source, under the names
  they would have, for a trial. The folder is refused when it cannot be read, is not an existing
  folder, is the Songs folder or inside it, or is the song's own folder. The test is made on resolved
  paths. The start of the names and the older-folder rule come from
  the source's folder; judging, `--as` and `--overwrite` work on the `--out` folder.
- **`sheets meta --hymnal "TWC 77"`** sets the `{meta: hymnal TWC 77}` line: changes the line of
  that hymnal, or adds one after the other header lines, keeping other hymnals' lines. The code is
  checked by `check_code` and the number is digits only. Two lines for one hymnal are refused, as
  `song_number` refuses them. `chordpro.set_header` is left as it is (it sets the three header fields); the hymnal line is set by a separate `chordpro.set_hymnal`. Arrangement files that hold a line for
  that hymnal get the same change.
- **A public domain song** (its copyright text is a public domain credit, the words rule 6.6 of `check`
  accepts, without the sign the source leaves off) no longer gets the note that it has no `{meta: ccli}`.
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
| Parent 4.1, token table and label rows | Mixed starred tokens; a starred token with no starred section; an italic `*` in a label |
| Parent 4.1, hymnal row | `sheets meta --hymnal` sets it |
| Parent 4.1, "Key change" row, and the lyrics rules | A verse that changes key half way (S8); a chord line of a repeat count alone prints nothing on lyrics sheets |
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
| Import reading a key change in the middle of a verse | One song, whose cue stands over a chord line. Import says plainly that it saw one and how to write it. |
| Renumbering verses to match a hymnal; hiding one place's cues; the name a new chart takes from its folder | Low value, or the specified rule |
| The bulletin | Another project |

## 9. Decisions

- **S1. A chord moves only off a place where no syllable can start, and to the nearest syllable, not
  to the start of a word.** The user's rule: rhythm often puts a chord on a syllable inside a word.
  The log suggested "within
  about one letter of a word start". That would move `a[G]men` and `a[G]gain`, which are right.
  The vowel test fixes the reported cases and cannot touch a chord on a true syllable start,
  apart from the few vowelless syllables listed. It leaves some misplaced chords
  (`wande[D]red`) for a person. A later chord on a word an earlier chord started is never moved
  (the user, 2026-12-22): the word is held on a vowel that changes chord. A first chord before a
  word's first vowel goes to the nearer of its own word's start and the next word's, and a chord
  over the end of the line's last word goes to that word's last syllable (the user, 2026-12-22).
  These rules follow 19 real chords the user judged. Writing a held vowel with a hyphen
  (`lo-[D]rem`) was raised and deferred.
- **S2. A bar goes with its chord.** A measure can start on a syllable inside a word.
- **S3. A numbered line is a verse.** The number is the label the chart has.
- **S4. The fuller spelling of a title wins** when the letters are the same. The first rule, "the
  folder's spelling wins", took commas and parentheses away from half of the titles it changed on
  the real folders (2026-12-21).
- **S5. An option, not `key A,A`.** A key given twice is more often a slip, and is refused today
  for that reason.
- **S6. Road map order, not a rule about verses.** The road map already says when the chorus is
  sung, so a song with a bridge or a tag needs no rule of its own.
- **S8. The rest of a verse is a second section, not a `{key}` inside one.** It was left out at first.
  Building the 2027-01-03 service with the new options (2026-12-21) showed that without it one of the
  two songs that began this work still needed its second file: its own source has this shape, and the
  lyrics sheets refused it. The source format needs no change.
- **S7. `--as` files, and own-name sheets the record already names, are recorded.** Sheets under their usual names already have
  `--overwrite`, which compares and backs up; recording them would add a `_backups` folder to
  every song folder. A sheet under its own name is recorded when it is written or
  replaced and the record already names it (a deleted sheet built again included), under the name
  the file has on disk, so that record stays true.

## 10. Test cases

All on Lorem Ipsum. Unit tests for each rule and each refusal above, and these in particular:

| Case | Expected |
|---|---|
| `l[G]orem`, `str[G]orem`, `loru[G]m ipsum`, `lorem[G], ipsum` | Moved to `[G]lorem`, `[G]strorem`, `lorum [G]ipsum`, `lorem, [G]ipsum`; one note a line |
| `a[G]men`, `ip[G]sum`, `couldn't` with the chord on `n` | Not moved |
| A chord over the last letter of a word's last syllable: next word nearer; last syllable nearer; no next word | The next word; the last syllable, inside the word; the last syllable |
| Two chords that would land on one letter | The first keeps its place |
| A later chord on a word an earlier chord started (Lorem words): over an end consonant, a silent `e`, or before the first vowel; three chords on a word; a cue between; an earlier chord moved to this word's start | Every later chord stays where it is; the earlier chord is placed as before |
| A bar before the second chord: with room; on the chord's own letter | The bar stays where it was typed; the bar goes with the chord |
| A held chord drawn over the last letter nearer a comma; one starting at the comma's left edge | Stays over the letter; moves by the rules above |
| A slash chord over a last letter: with a free next word; a comma or dash between; the next word with a chord or a cue on its first letter; the end of the line; `holy`, `magna` | Goes to the next word's first letter; stays; stays; stays; stays |
| A plain chord over a last letter from 0.4 on: free next word; chord on it; punctuation; a text file's chord over the space after the word | One note a line; no note; no note; one note |
| The first chord before a word's first vowel: nearer the next word; a tie; punctuation between; a chord on the next word; the last word | The next word's first letter; its own word; its own word; its own word; its own word |
| A chord over the end of the last word: drawn past the last letter; over the last letter | Past the words; the start of its last syllable, or the word's start for one syllable |
| The same with the later chord over the punctuation after the word; the earlier chord on the word before; the first chord of the word; the other piece of a hyphenated word | The later chord is moved by the rules above |
| A bar then a chord over the end of the last word | Both past the words, and a rebuild with no hyphen in the word |
| A bar then a chord on a syllable inside a word; a bar before the next word's chord | Both on that syllable; the bar on the chord's letter |
| `y[G]ou`, `da[G]y`, `com[G]e`, a chord on a hyphen, chords in `lo - rem` | As section 1 says |
| `Chorus*` with an italic star; `CC*` with and without a starred section | The label; both sections, or the plain one with a note |
| A text file whose first line is a remark, then a label with no blank line; a remark over two lines | Every verse read; the folder's name as title |
| `Tune: lorem  72 bpm`; authors, `3/4` and a tempo | No authors; the authors alone |
| A numbered line under an italic cue | The cue is the verse's first comment |
| A distance cue inside a section, chords after it | Those chords in the old key, noted; the next section in the new one |
| A keyed chart named with a capo, with a distance cue | The key the distance gives |
| `modulate up a step` on a numbers chart in C | `{key: D}`; the same numbers rebuild; the cue reads `modulate up a whole step` |
| The same on a `- C,D` keyed chart; on a `- C,Eb` one | `{key: D}`; `{key: Eb}` and a note |
| `modulate & repeat` | Kept as a comment and noted |
| Authors with a tempo, then a road map line | All three read |
| `3. Lorem ipsum`, bold italic, under chords | `Verse 3` with its words and chords |
| A text chart with `5^7`, a lone CCLI number, authors and a copyright line | Every chord line read; number, authors and copyright in the header |
| `--no-key-change` on a source in D then E, built in A | Every chord as in an A chart; no cue; one column; the name's note |
| `--repeat-chorus` with `V1-C-V2-C-V3-CC` | The three verses in order, the chorus once after each |
| Two `Verse 3` sections, the second with a `{key}` and other words | One verse on both lyrics sheets; two parts on a two-key chart; one section with `--no-key-change`; `V3` and `skip Verse 3` take both |
| Two `Chorus` sections, the second with a `{key}` and one changed line | Refused by the lyrics sheets, as today |
| `--no-key-change` with an outro note of chords after the change | The note's chords in the one key |
| `--repeat-chorus` with `V1-C-B-C-B-C`; a note after the chorus | The chorus not printed twice running; the note once |
| `--repeat-chorus` with `skip` | The skipped verse gone, and its chorus printed at each remaining turn |
| A cue with `[Bb]` in a section, keyed and numbers | Chords typeset, no brackets |
| `--as X --overwrite`: as written; edited since; never written by the tool | Replaced after a backup; refused; refused |
| `--out` in the Songs folder; not there; the song's own folder; elsewhere; with no sheet asked for | Refused; refused; refused; written, song folder untouched; refused |
| Output closed after one line | Every file still written, usual exit status |

**Against the local installation** (read-only on the user's files, results never committed): the
probe of the Evidence section is run again, before and after. No chart that imports today may
stop importing, no snap may land on a place with a vowelless piece, and the count of chords per
chart may only grow (a chord line that was read as words). A copy of the Sunday's six songs is
imported and built in a scratch Songs folder.
