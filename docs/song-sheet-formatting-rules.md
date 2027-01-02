# Song Sheet Formatting Rules

Rules for the four sheet types kept for each song: the Nashville numbers chord chart
(`<Song> - #.docx`), the keyed chord chart (`<Song> - <Key>.docx`, for example `- G.docx`),
the slide lyrics sheet (`<Song> - lyrics.docx`), and the older congregation lyrics sheet
(`<Song> - lyrics (congregation sheet).docx`). Older folders name the slide sheet
`- PPT lyrics` and the congregation sheet `- lyrics`; "PPT" is an old habit and is not part of
the format (section 5).

This is the master copy of the house format. The tests compare `src/songsheets/profile.py`
and `src/songsheets/check.py` with it, so a change here and the matching change there belong
in one commit. The examples use placeholder words, or name a song by its title only.

Sizes are in points. Word stores sizes in half-points and lengths in twentieths of a point,
so those raw values are given in parentheses where they help.

---

## 1. Rules shared by all three sheets

### 1.1 Page

| Setting | Value |
|---|---|
| Paper | US Letter, portrait, 8.5 x 11 in (12240 x 15840) |
| Top margin | 0.3 in (432) |
| Bottom margin | 0.2 in (288) |
| Left and right margins | 0.2 in (288) each |
| Columns | 2, equal width, 0.1 in gap (144), no line between |
| Header and footer | none; no page numbers |
| Sections | one section for the whole document |

Each column is therefore 4.0 in wide. Text flows from the first column to the second on its own.
A column break is used only to keep a section together (2.8, item 3) or at a key change
(2.4, item 1b). There are no page breaks.

### 1.2 Document structure

1. The whole sheet is **one paragraph** in the Normal style. Every line ends with a manual
   line break (Shift+Enter), never a paragraph mark (Enter). The one exception is a column
   break (1.1): it starts a second paragraph, because LibreOffice ignores a column break in
   the middle of a paragraph. The spacer before the break becomes the first paragraph's mark.
2. The paragraph is left-aligned, with no indents and no tab stops.
3. There are no tab characters, tables, text boxes, lists or named styles. Horizontal position
   comes only from space characters.
4. All formatting is applied directly to the text. Nothing depends on a style.
5. The paragraph mark at the very end is Arial 7 pt.

### 1.3 Type

1. Every character is **Arial**, in the automatic (black) color. The one exception is the
   flat sign in a numbers chart (2.4), which is the real flat glyph from Segoe UI Symbol.
2. Only bold, italic, size and superscript are used. No underline, color, highlight, caps or
   character spacing.
3. Straight or curly apostrophes are both acceptable in lyrics; nothing depends on them.

### 1.4 Vertical spacing

1. A **spacer line** is an empty line whose line break is Arial 7 pt, not bold. It is the only
   device used to separate blocks. One spacer line goes between blocks; never two.
2. A line with text on it is as tall as its largest text; the size of its line break does not
   add height (measured in Word: a 10 pt authors line with a 12 pt break is 10 pt tall). An
   **empty** line is as tall as its line break, which is why the spacer's break size matters.
   The tables below still give each break's size as found in the charts.

### 1.5 Copyright line

1. The last line of every sheet is the CCLI line, Arial **6 pt**, regular.
2. Its text follows this pattern, on one logical line that is allowed to wrap:
   `CCLI Song # <number> (c) <year> <publisher> (Admin. by <administrator>) ... CCLI License # <number>`
   with the real copyright sign in place of `(c)`.
3. One spacer line comes before it. One 6 pt line break comes after it.
4. In a combined file, chords (section 3A) or lyrics, the CCLI line stops before
   `CCLI License #`: every song in one file is used under the same church license, and the
   license does not require its number after each song, so the number is printed once per
   page in the footer instead. **Footer:** one line holding `CCLI License # <number>` centered
   in Arial 6 pt and the page number right-aligned in 12 pt (a center tab stop at half the
   text width, a right tab stop at the full text width). A song whose own sheet shows a
   different license number is flagged for a person to check; that number is never copied into
   the combined file.
5. **Public-domain songs** with no CCLI song number end with their credit and nothing after it,
   at the same size and spacing: `© <label>: Public Domain`, where the label is `Words/Music`
   or the like. No license applies to such a song, so `CCLI License #` is left out. The credit
   counts as the CCLI line everywhere these rules name it. Two kinds of song keep the whole
   line of item 2: a public-domain song with a CCLI song number, and a song only partly in the
   public domain, with or without a number. A chart made earlier that still ends with the
   license number is not wrong. (Added 2026-12-17; license number left out 2026-12-22.)

---

## 2. Chord charts (numbers and keyed)

Paragraph line spacing is **single** (exactly 1.0, `line=240`), with 0 pt before and after.

### 2.1 Line order

| # | Line | Text formatting | Line break after it |
|---|---|---|---|
| 1 | Song title | bold 16 pt | bold 14 pt |
| 2 | Authors, comma separated | italic 10 pt | regular 12 pt |
| 3 | Road map line (2.2) | see 2.2 | regular 7 pt |
| 4 | Spacer | | regular 7 pt |
| 5 | First section (2.3) | | |
| ... | Spacer, next section, repeated | | |
| n-2 | Spacer | | regular 7 pt |
| n-1 | CCLI line | regular 6 pt | regular 6 pt |

There is no spacer between the title, the authors and the road map line.

### 2.2 Road map line

Left to right, on one line:

1. **Road map**, bold 12 pt. Section initials joined by hyphens, no spaces: `V1-C-V2-C-V3-CC`.
   Initials: `V` verse (with its number; a bare `V` where the song has one verse), `C` chorus
   (`C1`, `C2` where a song has two; also the refrain, in a song labelled `Refrain`), `P`
   pre-chorus (`P1`, `P2` where numbered), `B` bridge, `I` intro or instrumental, `E` ending,
   `O` outro, `R` a reading placed inside the song (its text gets a slide of its own). A
   repeated letter means play it that many times: `CC` twice, `BBB` three times. The road map
   also sets the order of the slide lyrics sheet (3.1, rule 5): each section's words appear
   where the road map first sings it, and a section with no words (an intro, interlude or
   instrumental) makes no slide. An intro, ending or outro named in the road map (`I`, `E`,
   `O`) need not have a section of its own; it may be a one-line note (2.7).
2. Four spaces, then the **tempo**, regular 12 pt: `60 bpm`. A range is written `88-95 bpm`.
   Leave the tempo out if it is not known.
3. **Numbers chart only:** seven spaces (regular 12 pt), then `Key:` and a space in bold 12 pt, with nothing
   after them. The key is written in by hand for the day.
4. **Keyed chart:** no `Key:` field. The key is in the file name and in the chords.

### 2.3 A section

A section is a label line followed by lyric lines, each with its chord line above it if it has
chords. Every lyric line belongs
to a section, so a chart's first lyric line comes after a label. (Some older charts start with
words before any label; importing one puts those words in a `Verse` section and flags it.)

**Label line:**

1. The label, bold 12 pt: `Verse 1`, `Verse 2`, `Chorus`, `Bridge`, `Intro`, `Ending`,
   `Instrumental`, `Interlude`, `Pre-Chorus`, `Outro`, `Tag`, and the lesser-used `Refrain`
   (treated like a chorus) and `Reading` (item 4). Capitalize the first letter. Verses are
   always numbered; the others are not, unless a song has two that differ in their words
   (`Chorus 1`, `Chorus 2`). Use these spellings: an older chart's `Prechorus`, `End:` or
   lowercase label is rewritten to them when the chart is rebuilt.
2. If the section has a cue (2.5): two spaces in bold 12 pt, then the cue.
3. The line break is bold 12 pt.
4. A `Reading` section is a reading placed inside the song (`R` in the road map). It has no
   chords: the label, then the reading's text in regular 12 pt.

**Chord line:**

1. Bold 12 pt throughout, including its spaces and its line break.
2. It sits directly above the lyric line it belongs to. Every lyric line with a
   chord has a chord line, even when the chords repeat an earlier line. A lyric line with no
   chord of its own and no cue on a chord line (2.5 item 4), such as the second half of a line
   cut in two (2.9 item 7), has no chord line: it goes straight under the line before it,
   with no blank line held open above it.
   (Changed 2026-12-23.)
3. Each chord starts above the syllable where it changes. Get there by typing spaces before the
   chord. Because Arial is proportional, count by eye or by measured width, not by character
   count: a space is 0.278 of the type size wide, so 3.34 pt at 12 pt.
4. Use the whole number of 12 pt spaces that lands closest to the syllable.
4a. **Fine adjustment.** If whole spaces leave the chord visibly off (more than about a
   quarter of a space, 0.8 pt), use whole spaces plus **one smaller-font space** directly
   before the chord: a bold space at 2, 4, 6, 8 or 10 pt, which is 0.56 to 2.78 pt wide. Pick
   the combination that lands closest, which can mean one whole space fewer: a chord 5.5 pt in
   is one whole space and an 8 pt space, not two whole spaces and more. A smaller space never
   changes the height of the line. Use it only where needed; most chords need none.
5. Two chords are normally at least two spaces apart. In a very tight line they may be one
   space plus one smaller-font space apart, or one space, but never closer than one whole
   space. Where a line is packed (2.9) they may also be one space apart. A chord that falls
   after the last word of the lyric goes two spaces after the chord before it, except inside a
   run of chords played together after the last word, which is written like a chord-only line
   (2.4, item 3): chords one space apart, bars separated by ` | `, as in `A E | D`.
6. When the first syllable has a chord, that chord starts at the left edge, with no space
   in front.

**Lyric line:**

1. Regular 12 pt, including its line break.
2. One sung phrase per line, or two short ones in a packed line (2.9). Starts at the left edge.
3. If the first chord lands before the first word (a pickup), indent the lyric with spaces
   instead of moving the chord left.
4. **Lead-in chord (chord sheets only).** A chord that sounds just before a line's first word
   is sung, such as a passing chord at the end of the line before, may start the next line
   instead, with the lyric indented a few spaces so the chord sits ahead of the first word.
   It shows the performers where the chord falls. Example: `A7/C#` moves from the end of
   `Lorem ipsum dolor sit amet` to the start of the next line, over
   `Consectetur adipiscing elit`, which is indented two spaces. Lyrics sheets never
   indent a line.

**End of a section:** after the last lyric line's own 12 pt line break, one spacer line.

### 2.4 Writing chords

| Thing | Numbers chart | Keyed chart | Formatting | Large print |
|---|---|---|---|---|
| Major chord | `1` `4` `5` | `G` `C` `D` | bold 12 pt | bold 14 pt |
| Minor chord | `6m` `2m` | `Em` `Am` | lowercase `m`, bold 12 pt | the `m` bold 13 pt |
| Slash chord (bass note) | `1/3` `5/7` | `G/B` `D/F#` | no spaces around `/` | the slash bold 14 pt, the bass note bold 13 pt |
| Extension number | `2m` + `7` | `Am` + `7` | the number is **superscript**, bold 12 pt | superscript, bold 15 pt |
| `sus`, `maj`, `add`, `dim`, `aug` with no number | `5sus` | `Dsus` | the word is bold **10 pt**, on the line, not superscript | the word is **superscript**, bold 15 pt |
| `sus4`, `add9`, `maj7` and the like | `5sus` + `4`, `4add` + `9`, `4maj` + `7` | `Dsus` + `4`, `Aadd` + `9`, `Fmaj` + `7` | the word bold 10 pt on the line, then the number **superscript** at 12 pt | the word and the number both **superscript**, bold 15 pt |
| 6-9 chord | `1` + `69` | `C` + `69` | the `69` is **superscript**, bold 12 pt | superscript, bold 15 pt |
| 6#4 chord | `4` + `6#4` | `F` + `6#4` | the `6#4`, sharp included, is **one superscript run**, bold 12 pt | superscript, bold 15 pt |
| A bare added number | `6m` + `2` | `Am` + `2` | the number **superscript** at 12 pt | superscript, bold 15 pt |
| Two chords in one bar | `2m \| 6m  4` | `Am \| Em  C` | a bar line with one space each side | the same |
| Sharp or flat | n/a | `F` + `#`, `B` + `b` | the `#` or lowercase `b` is **superscript**, bold 12 pt | superscript, bold 15 pt (16 pt when set apart, item 0b) |
| Raised or lowered scale number | `2/` + `#` + `4`, flat sign + `7` | `D/F` + `#`, `B` + `b` | the `#` or flat sign goes **before** the number, bold 12 pt; the `#` is **superscript**, the flat sign is **full size** (0a) | the flat sign is bold 14 pt before a root number and 13 pt before a bass number; a root `#` is superscript, bold 15 pt; a bass `#` or `b` is superscript, bold 14 pt |

0. Superscript means Word's superscript setting on a character of the same 12 pt size. Word
   draws it raised and at about two-thirds size. No smaller font size is set. In large print a
   superscript is one size above the character it belongs to (15 pt on a 14 pt chord, 14 pt on
   a 13 pt bass).
0a. **The flat sign in a numbers chart is full size, not superscript.** It comes from Segoe UI
   Symbol, whose flat sign is small and thin already; made superscript it is too small to read
   at a glance. At full size it sits about level with the number after it. This is the flat
   before a root or bass number (`♭7`, `5/♭7`); a flat inside a superscript extension, as in
   `7♭9`, stays superscript with the numbers around it. A keyed chart's lowercase `b` stays
   superscript, like the `#`. (Changed 2026-12-07.) In large print the flat sign is bold 14 pt
   before a root number and 13 pt before a bass number, and a numbers chart's root `#` is
   superscript, bold 15 pt.
0b. **An accidental that is set apart** is larger in large print (16 pt superscript), so it
   reads with the root and not with the alteration after it. A letter chord's **flat** is set
   apart when an alteration word or number follows it directly (`Ab7`, `Absus`, `Abmaj7`,
   `Abadd9`, `Ab69`); not before the `m` or a slash (`Abm7`, `Ab/C`). A **sharp** is set apart
   before a number that starts with 4 or 9 (`F#9`, which could be read as F with a sharp 9);
   not before `7`, `11`, `13` or a word (`F#7`, `F#sus4`). A bass accidental and a numbers
   chart's accidental are never set apart. A regular chart shows no difference.
1. The numbers chart and the keyed chart of one song are the **same document** with the chord
   symbols swapped. Lines, lyrics and cues are otherwise identical.
1a. **Changing key changes the spacing.** Chord symbols have different widths (`C#m` is wider
   than `Bm`, `G/B` is wider than `1/3`), so a transposed chord line must be respaced, never
   just find-and-replaced. Each chord must start at the same horizontal position it had in the
   source chart, to the nearest space. This is the step most likely to go wrong. Check it by
   comparing each chord's position against the source, not by counting spaces.
1b. **A chart that changes key** prints each section in the key it is played in. A section
   that returns in the new key is written out again in place, even if it was already printed
   in the old key, and a note such as `last time skip last line` is dropped in favor of
   writing out exactly what is played. The first section in the new key carries the cue
   `modulate to <key>`. A column break goes before that section, so the two keys sit side by
   side. (The only other use of a column break is to keep a section together, 2.8 item 3.)
1c. **Lining up the two columns.** After that column break, add empty lines so the first
   section label of column two sits level with the first section label of column one: one
   empty line for each header line (title, authors, road map, and any intro note), each at
   that line's text size, plus one spacer. Do this only when it does not push the chart onto
   another page.
2. In a numbers chart the slash chord's bass is also a scale number: `1/3` is the 1 chord over
   the third of the scale, which is `G/B` in G.
3. A chord-only line (an intro or instrumental with no lyric) is one bold 12 pt line: chords
   one space apart, bars separated by ` | `. A chord-only line may also sit under a lyric
   line: when the words fit the column but a run of chords after the last word does not, the
   chords that don't fit move to a chord-only line directly under that lyric line.
   **In large print, close up first** (added 2027-01-01). The chords and bars after the chord
   of the last word (the tail) are first brought together, two spaces before each bar and one
   after it, or the fewest spaces the rules allow; the first chord of the tail keeps two
   spaces after the chord before it. A tail that starts with a chord never starts before the
   end of the words. A tail that starts with a bar may start before the end of the words, as
   far left as the line needs to fit the column and no further. If the chord line then fits,
   it stays one line over the words. If not, the chord line keeps the chords over the words
   and every bar that starts the tail, while they fit; the rest moves as one group to the line
   under the words, and that line starts with a chord. Only a bar that does not fit on top
   goes under with the rest, so nothing is lost, and that line then starts with the bar. A
   tail of bars only has no chord to start with: when a chart is built from the song source,
   all of it goes under the words; when a finished file is converted, the bars that fit stay
   on the chord line and the rest go under. In the fewest-spaces pass a converted file keeps
   one space between the last word's chord and a bar, where a chart built from the source
   keeps two. A bar after the last word's chord closes the
   measure, so it starts the tail; a second chord over the last word stays over it. When a
   finished file is converted, a bar written inside the last word and followed by another
   chord over that word also reads as the start of the tail. Example, with `Lorem ipsum dolor`
   over `A | A`:

   ```text
   D          G         Bm        A     |                  (too wide: the last A
   Lorem ipsum dolor sit amet, sed elit dolore                went alone under)
   A

   D          G         Bm        A  | A                    (closed up: it fits)
   Lorem ipsum dolor sit amet, sed elit dolore
   ```

   and a turnaround that still does not fit keeps its leading bars on the chord line and
   moves the chords after them together under the words:

   ```text
   D          G         Bm        A   |  |
   Lorem ipsum dolor sit amet, sed elit dolore
   Fmaj | G6 | A | D | A | D
   ```

### 2.5 Cues (performance notes)

A cue tells the band what to do: who plays, dynamics, repeats.

1. Cues are **bold italic 11 pt**. 11 pt is the document's default size, so these characters
   carry no size setting of their own.
2. Cues are written in lowercase, as fragments, with no period at the end. Separate two cues
   with a semicolon or comma: `guitar only; build to the bridge`.
3. Ordinal endings inside a cue are on the line in a regular chart, and superscript bold italic
   in a large print chart: 1 + superscript `st`.
4. A cue goes in one of two places:
   - **after a section label**, two spaces after it, when it applies from the start of the
     section;
   - **at the end of a lyric line**, at least two spaces after the last word, when it applies
     from the next line on;
   - **at the end of a chord line**, at least two spaces after the last chord, when it applies
     at that point in the line (`cresc.`, `no chorus`).
5. A cue that points at one chord starts with `^` and is spaced to sit under that chord:
   `^one beat`.
6. Cues share a line with a label or a lyric wherever possible, so they add no height to the
   page.

### 2.6 Large print charts

Files named `(large print)` follow every rule above with these sizes instead:

| Element | Regular chart | Large print |
|---|---|---|
| Title | 16 | 18 |
| Authors | 10 | 10 |
| Road map, labels, chords, lyrics | 12 | 14 |
| Root accidental (`b` of `Ab`), superscript | 12 | 15 |
| Root accidental set apart (2.4 item 0b), superscript | 12 | 16 |
| Minor `m` | 12 | 13 |
| `sus` / `maj` / `add` / `dim` / `aug` | 10 | 15, superscript |
| Extension number, superscript | 12 | 15 |
| Bass note | 12 | 13 |
| Bass accidental, superscript | 12 | 14 |
| Cue | 11 | 12 |
| Spacer line break | 7 | 8 |
| CCLI line | 6 | 7, or smaller to fit |
| Date, first paragraph of a combined packet (3A item 3) | 12 | 14 |
| Church name after the date (3A item 3) | 12 | 12 |
| Reading translation in a combined packet (3A item 4) | 10 | 10 |

The last two rows were added 2026-12-18. The translation stays 10 pt
in large print; the reference and every other heading line go to 14 pt with the body.

A large print chart is laid out again at these sizes, not just enlarged: each chord is placed
over its syllable afresh, and each line gets the fix its width at 14 pt calls for (2.9), so
a line may be spaced or cut differently from the regular chart.

### 2.7 Instrumental and intro notes

A passage with no lyric of its own (an intro, an instrumental, an outro that reuses chords
printed elsewhere) is written as a one-line note instead of a section, such as
`instrumental: guitar, last line of Bridge`.

1. The note is one line, at the body size (12 pt; 14 pt in large print). In large print, a
   note too wide for the column at 14 pt is set at 12 pt so it stays on one line.
2. It starts with a lowercase label and a colon in **bold italic**: `instrumental:`, `intro:`,
   `outro:`.
3. The description after it is *italic, not bold*: `guitar, last line of`.
4. A section name inside the description is bold italic and capitalized: `Bridge`.
5. One spacer line goes before the note. The next section's label follows on the very next
   line, with no spacer between.
6. If the passage has its own chords, they follow the label in bold, not italic:
   `outro:  A E | D`.

### 2.8 Fitting the page

1. A chart is one page. About 54 lines of 12 pt type fit in each column.
2. If a chart runs long, leave out sections that repeat exactly (print the chorus once and let
   the road map say when it returns) before shrinking anything.
3. Word decides where the column breaks. It may fall inside a section, and that is accepted.
   The one thing to check by eye is that a chord line is not left at the bottom of column one
   with its lyric at the top of column two.
   **Keeping a section together.** A column break before a section's label, so the whole
   section starts at the top of column two, is allowed whenever it causes no knock-on
   problems: the chart still fits one page, column two still holds everything after the
   break, and no spacing elsewhere has to change to make room. It is the fix for a chord line
   stranded at the bottom of column one. The spacer before the label stays where it is, at
   the bottom of column one. (Added 2026-12-17.)

### 2.9 Packing lines (chord sheets only)

Chord charts and combined chords files may use unusual spacing to fit more on a line, as long
as every chord still sits over its syllable. Lyrics sheets never do: they are projected, so
their words stay evenly spaced and their lines follow the phrases.

1. Two short phrases may share one lyric line (`Lorem ipsum, lorem ipsum`), rather than taking a
   line each.
2. When a chord is too wide to fit before the next chord's syllable, spread the lyric instead
   of moving the chord or starting a new line: add regular spaces after the word before that
   syllable (`Lorem,` then ten spaces, then `lorem`) until the next chord fits.
3. At that spot the two chords are one space apart (`Fmaj7 G7`), plus one smaller-font space
   (2.3, chord line item 4a) when whole spaces alone leave the second chord off its syllable.
4. When chords crowd **inside one word**, break the word with spaced hyphens (`Do - lo - rem`)
   until each chord sits over its syllable. If a chord is wider than the syllable under it and
   one hyphen is not enough, add spaces around the hyphen. Add them only where the chords would
   otherwise be off by more than about a quarter of a space, and judge each sheet by its own
   chords: a numbers chart may need fewer than the letter chart of the same song.
5. None of this reaches a lyrics sheet or a combined lyrics file: those print the word whole
   (`Dolorem`), with normal single spaces.
6. **Which fix first.** More space between words is better than a hyphenated word. So when two
   chords crowd: first spread the lyric between words (item 2), if the chords are over
   different words and the line has room in the column. If the line is too full for that, or
   the chords are inside one word, bring the chords closer: one space plus one smaller-font
   space, then one space, never less (2.3, chord line item 5). Hyphenate inside a word (item 4)
   only as the last resort, and only if the line has room.
7. **A line too wide for the column.** Space the line first, spreads included, then cut it
   at a natural place: after punctuation (a closing quote or a dash counts) if both halves are at least 35% of the line,
   otherwise at the most even gap between words. Capitalize the second half, and place
   each half's chords over their syllables again. A half with no chords and no
   chord-line cue gets no chord line (2.3, chord line item 2). A cue at the end of
   the line is never cut off or cut into. A line that fits as typed, but would not
   fit once spread, is not spread and cut: its chords are brought closer instead (item 6).
   The letter chart and the numbers chart of a song may be cut at different words.

---

## 3. Lyrics sheets

### 3.1 Slide lyrics sheet (`- lyrics`)

This sheet is the script for the projected slides: the words in the order they are shown, cut
into slide-sized blocks. It has no chords, section labels, road map or cues.

Paragraph line spacing is **single** (exactly 1.0), as on the chord charts.

| # | Line | Text formatting | Line break after it |
|---|---|---|---|
| 1 | Song title | bold 14 pt | bold 14 pt |
| 2 | Authors, comma separated | italic 10 pt | italic 10 pt |
| 3 | Spacer | | regular 7 pt |
| 4... | Verse or bridge slide, one line per sung phrase | regular 14 pt | regular 14 pt |
| | Spacer between slides | | regular 7 pt |
| | Chorus slide | **bold** 14 pt | bold 14 pt |
| | Repeat marker (rule 5) | bold 12 pt | regular 7 pt |
| n-2 | Spacer | | regular 7 pt |
| n-1 | CCLI line | regular 6 pt | regular 6 pt |

1. **One block is one slide.** A block is normally **four lines**. A section longer than four
   lines is split into blocks of four with a spacer between them (an eight-line verse becomes
   two slides). Three to six lines is acceptable where the phrasing needs it.
2. Blocks are separated by exactly one spacer line. Nothing else marks a slide boundary.
3. The chorus is bold 14 pt and is printed in full **once**, at the point it is first sung.
   Everything else is regular 14 pt.
4. Lines are broken exactly as on the chord chart.
5. When the chorus comes round again it is not reprinted. A **repeat marker** in bold 12 pt
   goes on its own line directly under the last line of the slide before it, with no spacer in
   between: `(Chorus)`. Sung twice: `(Chorus x2)`. To repeat the block just shown: `(x2)`.
   The marker's line break is 7 pt and one spacer line follows. The same goes for any other
   section that is sung again: `(Verse 1)`, `(Bridge)`, `(Bridge x2)`.
6. A slide with no words is written as a block of its own in italic 12 pt, in square brackets:
   `[instrumental: blank slide]`.

### 3.2 Congregation lyrics sheet (`- lyrics (congregation sheet)`)

This is the older handout format. It is kept but no longer printed for the team. It is words
only: no chords, labels, road map, cues or repeat markers.

Paragraph spacing is left at Word's default for Normal (line spacing multiple 1.08,
8 pt after). It is the only one of the three sheets that does not set single spacing.

| # | Line | Text formatting | Line break after it |
|---|---|---|---|
| 1 | Song title | bold 14 pt | bold 14 pt |
| 2 | Authors, comma separated | italic 10 pt | regular 12 pt |
| 3 | Spacer | | regular 7 pt |
| 4... | Verse lines | regular 14 pt | regular 14 pt |
| | Spacer between blocks | | regular 7 pt |
| | Chorus lines | regular 14 pt | regular 14 pt |
| n-2 | Spacer | | regular 7 pt |
| n-1 | CCLI line | regular 6 pt | regular 6 pt |

1. Blocks appear in singing order, each printed once: the order in which the road map first
   sings each section, or the order written where a song has no road map. A chorus is
   therefore printed after the first verse and not repeated. A reading placed inside the song
   (2.3, label line item 4) is printed in its place, in regular type.
2. The chorus is **not bold** (rule changed 2026-12-10). Only the slide lyrics sheet (3.1)
   bolds a chorus. Anywhere else that song words are printed for the congregation, such as
   this sheet, a service's combined lyrics file (3A item 11) or the words of a song in the
   church bulletin, the chorus is set in regular
   type like a verse, and nothing marks it. Sheets made before this date still have a bold
   chorus.
3. Lines are broken exactly as on the chord chart: one sung phrase per line.
4. Sections are not split into slide-sized blocks: an eight-line verse stays one block.
5. Both lyrics sheets use the same two-column Letter layout as the charts, even when the words
   fit in the first column.

---

## 3A. Service chord packet (`<m-d-yy> chords.docx`)

One document for a whole service: the readings and the song charts in order.

1. **Page:** US Letter, two columns with a 0.1 in gap; margins top 0.3 in, left 0.3 in,
   right 0.5 in, bottom 0.5 in. **Footer:** the license number and page number line of 1.5.
2. **Paragraphs:** unlike a single chart, the packet has many paragraphs. Each reading
   heading, each reading text and each song chart is its own paragraph, single spaced with
   Word's default 8 pt after it, which is what separates the items.
3. **First paragraph:** the date written out (`November 22, 2026`), regular 12 pt. When the
   church is known, two spaces and its name follow on the same line, in regular 12 pt. If the
   line is wider than the column, the date and the name are both set 1 pt smaller at a time
   until it fits, the name never below 8 pt. Then an empty line, then the first heading.
4. **Service sections.** `CTW`, `Prayer`, `Communion`, `Sermon` and `Benediction` are all
   service sections: a bold 12 pt heading, one per line. A heading may be followed on its
   line by supplemental text in regular 12 pt (the presenter's name, the sermon's text or
   title, a timing note). A section that has a Scripture reading prints as a **reading
   heading**: the bold 12 pt label with a colon (`CTW:`, `Benediction:`, or `Reading:` for a
   reading with no section of its own), then the reference in regular 12 pt with the book
   name spelled out (`Psalm 97:10, 12`; abbreviated only where the heading is wider than
   its column, item 9c), then
   the translation in 10 pt (`CSB`), then any
   reader or timing note in regular 12 pt. A reading that has a part for the congregation
   (a line starting with `All:`, item 5) is called a **responsive reading**: with no section
   of its own its label is `Responsive Reading:`, in the packet, the service plan and the
   bulletin alike (added 2026-12-21).
5. **Reading text:** regular 12 pt. Each verse starts on a new line with its number in
   superscript. Lines the congregation reads have a bold `All:` in front. Their text may
   be bold or regular: regular is allowed when the leader reads one part and everyone reads
   the next, so only the `All:` label marks the change.
6. **Songs:** each chart is pasted in whole, title through CCLI line, in the key for that
   service, at regular (12 pt) size, with no column break inside it. The CCLI line leaves
   out `CCLI License # <number>`, which is in the footer (1.5).
6a. **Hymnal number.** When the congregation sings from a hymnal, the song's number follows
   its title in regular 12 pt, two spaces after it: `Lorem Ipsum  (140)`. In a service that
   uses two hymnals the number carries the hymnal's acronym, in this packet and in its
   large print copy: `Lorem Ipsum  (TWC 496)`, `Dolor Sit  (GS 517)`. The acronym goes on
   the title line, never on the road map line. (Acronym added 2026-12-31.)
6b. **Keeping the title on one line.** A title never wraps. If the title and hymnal number
   don't fit on one line, move the number to the start of the authors line, `(130)` in
   regular 12 pt and a space before the authors; an acronym moves with its number,
   `(TWC 130)`. If the title alone still doesn't fit, set
   it in bold 14 pt instead of 16.
7. **Sections with no reading** (`Prayer`, `Communion`, `Sermon`): the bold 12 pt heading of
   item 4, one per line, with any supplemental text after it.
8. **Folder:** next to the packet, one shortcut per song to its song folder, named
   `<order>-<song folder name> - Shortcut.lnk`.

9. **Fitting the columns.** Fit in two passes: lay the packet out roomy first, then shorten
   it only if that saves a page. (Refined 2026-12-09.)
   - **9a. First pass: every song at the top of a column.** Start each song at the top of a
     column and keep it in one column where it can. Push it there with a column break first;
     blank lines (small ones for fine adjustment) are also allowed. Close up gaps (a spacer,
     the space between paragraphs) when a song is a line or two too long for its column. A
     song too long for one column is divided at a section label. A reading that would split
     across two columns starts at the top of a column too, unless that adds a page. (Added
     2026-12-31.)
   - **9b. Second pass: decide whether to shorten.** If the last page is less than half full
     and there is white space earlier in the document, trim space a little at a time to try
     to bring the page count down by one. If that cannot be done without mangling the sheet,
     stop and keep the first-pass layout. Whatever the last page holds, the columns may be
     compacted as 9f says when that saves a page. (Added 2026-12-31.)
   - **9c. What to trim.** Line breaks inside readings are the prime candidates: run a
     reading's lines together as prose, and put a lead-in sentence on the same line as the
     quotation. A reading the congregation reads together may have its short lines joined
     too. After that, as needed: let a song start under the item before it instead of at the
     top of a column, and let a long song run on into the next column instead of breaking the
     column at a label (9f); close the line between a service section's heading and its text (the
     reading or note then starts on the heading's own line); and close the small blank lines
     at the edges of a song's chart (the spacer after its header lines and the spacer before
     its CCLI line). **Two short lines joined with a semicolon:** where a song's CCLI song
     line and its `CCLI License # <number>` line are printed on separate lines, put them on
     one line, joined with a semicolon and a space (`... (Admin. by <administrator>); CCLI
     License # <number>`). This saves a line under every such song. It also works in the
     bulletin's Scripture and song panel. (Added 2026-12-21.)
     **Abbreviated Scripture reference:** where a reading heading is too long for one line,
     abbreviate a book name in its reference (`Luke 2:20; 2 Cor. 5:19` for
     `Luke 2:20; 2 Corinthians 5:19`) so it stays on one line. (Added 2026-12-23.) This is
     done in every file where the heading is too long, whether or not it saves a page: the
     packet, its large print copy and the lyrics file (item 11). A heading that fits keeps
     the full name, so one reading may be spelled out in the packet and abbreviated in large
     print: `Responsive Reading: 2 Cor. 13:11-14 LSB`. With several books, abbreviate only
     as many as it takes. (Added 2026-12-31.)
   - **9d. Limits.** A chord line is never separated from the lyric line under it, by a
     column or a page. Try not to split a verse across a page boundary; it is allowed when
     that is what saves the page. No line inside a song's sections is removed.
     **Also never** (added 2026-12-31): a section label, with its cue, at the foot of a column
     without its first line of words; when a chord line would be parted from its words there,
     the column breaks before the label. A song's title and header without its first section's
     first line. Songs run on inside a section at most twice in one file.
   - **9e. One column on the last page goes on the right.** When the last page holds only
     one column of text, and that text cannot reasonably be compacted into the page before
     it, the preferred layout puts it in the right-hand column: add one more column break in
     front of it, so the left column is empty. It sits better on the music stand there.
     Look for this after the second pass: tidying earlier pages (9c) can be what brings the
     last page down to one column. (Added 2026-12-17.)
   - **9f. Compacting the columns.** When it saves a page, a song does not have to start at the
     top of a column and a long song does not have to be divided at a label. Of the layouts 9d
     allows, take the best by this order, each rule before all those under it: the fewest pages;
     the fewest songs that start under another song; the fewest places where a song runs on
     inside a section; the fewest places where a song is divided at a label; the fewest songs
     that start under a reading or a service section. So a column break stays wherever it costs
     no page. Where such a column has room left, put a blank line at the text size above the
     song's title, then above the items before it, from the song upward. A road map note or a
     cue that wraps onto a second line is worth shortening by hand. (Added 2026-12-31, from
     the user's hand layout of a large print packet.)
10. **Large print packet** (`<m-d-yy> chords (large print).docx`): the same document at the
   large print sizes of 2.6, with the same page setup. Every chart in it is laid out again
   at 14 pt (2.6), not just enlarged. A chord/lyric pair wider than the 3.8 in column
   at 14 pt is cut into two pairs as 2.9 item 7 says, with the second half capitalized and
   each chord kept over its own syllable. The blank lines and column breaks that fitted the
   regular packet are removed and the column fitting is redone from the first pass of
   item 9, because everything falls differently.
11. **Combined lyrics file** (`<m-d-yy> lyrics.docx`): the readings and each song's slide
    lyrics in order, for whoever builds the slides. A reading is printed with its reference
    and translation and no service section heading (`CTW`, `Benediction`). A heading is
    printed only where it tells the congregation what to do, such as `Responsive Reading`.
    Sections with no reading (`Prayer`, `Sermon`) are left out. The chorus is **not bold**
    here (rule changed 2026-12-10, see 3.2 rule 2): every line of a song's words is regular
    type, and only the song title stays bold. **Page:** US Letter, two
    columns with a 0.1 in gap; margins top 0.3 in, left 0.2 in, right 0.2 in, bottom 0.3 in.
    **Footer:** as the packet's (item 1).

    - **11a. A song printed in full starts at the top of a column** and is not split across
      columns, as in the first pass of item 9. Use a column break. When it saves a page, a song
      may start under the item before it, as 9f says, so long as the whole song stays in that
      column. (Added 2026-12-31.)
    - **11b. Use the page evenly.** When the file's page count is already as low as it can
      go and there is room to spare, spread the items out instead of leaving the white space
      in one block at the end: put one blank line (at the text size) before each reading
      heading and each hymn title. This is the opposite of item 9's second pass, which trims
      space to save a page; here space is added because no page can be saved.
    - **11c. No slide-only notes.** A lyrics file handed to the congregation leaves out notes
      meant for whoever builds the slides, such as `[instrumental: blank slide]` (3.1 item 6).
    - **11d. A hymnal song.** A song sung from a hymnal is one line, its title and number
      (`Lorem Ipsum  #140`), with no words. Where the congregation sings part of it from the
      sheet, those sections are printed under that line as a song printed in full (11a); the
      title-and-number line then starts the column. (Added 2026-12-31.)

    (11a to 11c added 2026-12-09.)

---

## 4. Quick reference: every formatting used

| Element | Bold | Italic | Size | Other |
|---|---|---|---|---|
| Title, chord chart | yes | | 16 | |
| Title, either lyrics sheet | yes | | 14 | |
| Authors | | yes | 10 | |
| Road map | yes | | 12 | |
| Tempo | | | 12 | |
| `Key:` (numbers chart) | yes | | 12 | |
| Section label | yes | | 12 | |
| Chord | yes | | 12 | |
| Chord extension number, sharp, keyed chart's flat (`b`) | yes | | 12 | superscript |
| Numbers chart's flat sign (Segoe UI Symbol) | yes | | 12 | |
| `sus` / `maj` / `add` | yes | | 10 | |
| Instrumental note label, section name in a note | yes | yes | 12 | |
| Instrumental note description | | yes | 12 | |
| Lyric, chord chart | | | 12 | |
| Lyric, lyrics sheet verse | | | 14 | |
| Lyric, lyrics sheet chorus | yes | | 14 | |
| Repeat marker, slide lyrics sheet | yes | | 12 | |
| Blank-slide note, slide lyrics sheet | | yes | 12 | |
| Cue | yes | yes | 11 | |
| Ordinal ending in a cue, large print only | yes | yes | 12 | superscript |
| Chord's minor `m` and bass, large print only | yes | | 13 | |
| Superscript on a chord, large print only | yes | | 15 | superscript |
| Root accidental set apart, large print only | yes | | 16 | superscript |
| Bass accidental, large print only | yes | | 14 | superscript |
| `sus` / `maj` / `add` in large print, large print only | yes | | 15 | superscript |
| Spacer line break | | | 7 | |
| CCLI line | | | 6 | |
| Church name after the date, combined file (3A item 3) | | | 12 | after two spaces; 1 pt smaller at a time to fit, never below 8 |
| CCLI license number, combined file footer (chords or lyrics) | | | 6 | centered |
| Page number, combined file footer (chords or lyrics) | | | 12 | right-aligned, same line |

---

## 5. File naming

| Sheet | Name |
|---|---|
| Numbers chart | `<Song Title> - #.docx` |
| Keyed chart | `<Song Title> - <Key>.docx`, e.g. `- G.docx`, `- Bb.docx` |
| Keyed chart with a key change | both keys, comma separated: `- G,A.docx` |
| Slide lyrics sheet | `<Song Title> - lyrics.docx` |
| Congregation lyrics sheet | `<Song Title> - lyrics (congregation sheet).docx` |
| A variant | a note in parentheses after the key: `- G (single-page).docx`, `- # (altered).docx`, `- C (large print).docx` |

Older song folders use `- PPT lyrics` for the slide sheet and `- lyrics` for the congregation
sheet. Leave those files as they are; use the names above for new files. Before writing a
`- lyrics.docx`, check whether an old congregation sheet already has that name.

---

## 6. How to check a sheet against these rules

A sheet passes if all of these are true. Items 1 and 4 are for a single chart or lyrics
sheet. A chart that changes key has one column break (2.4, item 1b), a chart may have one
column break before a section label to keep that section together (2.8, item 3), and a
service chord packet has many paragraphs and may have column breaks between songs (3A,
items 2 and 9); none of these fails for that.

1. It has exactly one paragraph and one section.
2. Page size, margins and columns match 1.1.
3. Every text run is Arial, and every run's bold / italic / size / superscript combination is a
   row of the table in section 4.
4. It contains no tab characters, tables, or column or page breaks.
5. Every empty line's line break is 7 pt.
6. The first line is the title and the last non-empty line starts with `CCLI`, or, for a
   public-domain song, is its credit: `©`, an optional label such as `Words/Music:`, then
   `Public Domain` (1.5, item 5). Words and music may each have their own credit
   (`Words: Public Domain; Music: Public Domain`). A `©` line that only mentions the public
   domain, such as a copyrighted arrangement of an old hymn, does not count, nor does one
   where only the words or only the music are in the public domain.
7. Chord charts only: every bold 12 pt line that is not a label is followed by a regular 12 pt
   line, except a chord-only line (2.4, item 3), which may stand alone or sit under a lyric
   line.
