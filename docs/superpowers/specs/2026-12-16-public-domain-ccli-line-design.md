# Public domain songs print no license number: design spec

**Status:** implemented 2026-12-22 (option B, chosen by the user on 2026-12-16)

**Amends:** the main design spec (`2026-11-21-song-sheet-tooling-design.md`): section 4.1's
CCLI line row, section 9 (decision D29 and review table row 27), section 12's test row for a
source with one CCLI part, and section 13.

## Summary

A public domain song needs no CCLI song number and no license. `sheets check` has accepted
its credit as the last line since 2026-12-17, but the build still ends that line with the
church's license number: `© Lorem/Ipsum: Public Domain CCLI License # <license>`. The user
chose that the line stop after the credit: `© Lorem/Ipsum: Public Domain`.

A song that has a CCLI song number keeps its full line, public domain or not. A song only
partly in the public domain keeps the license number too, because it still needs the license.
Charts already printed with the license number still pass the check.

## Key terms

| Term | Meaning |
|---|---|
| **CCLI line** | The last line with text on a sheet: song number, copyright and license number (rules document 1.5). |
| **Credit** | An optional label, such as `Lorem/Ipsum:`, then `Public Domain`. |
| **Public domain copyright** | A copyright text made of one or more credits and nothing else, apart from a `;`, `,` or `.` after each. |

## Decision D29. The last line of a public domain song with no CCLI song number

| Option | What it leads to |
|---|---|
| A. Keep the license number | Every sheet's last line ends the same way, but a song that needs no license prints one. |
| **B. The credit alone (chosen)** | The line says only what is true of the song. Older charts keep the license number until they are built again. |

1. **The whole text must be credits.** `check.is_public_domain` matched only the start of
   the text. The catalog holds lines such as `Lorem: Public Domain Ipsum: 0000 <publisher>`,
   where one half is under copyright; matching the start would drop a license number that
   song needs. It now matches the whole text, and accepts several credits
   (`Lorem: Public Domain; Ipsum: Public Domain`).
2. **Building.** With no song number and a public domain copyright, `ccli_line` returns
   `© <copyright>` and does not read the license number. This covers every single-song sheet.
   Combined files already leave the number out of the line and print it in the footer.
3. **Checking.** `check.is_public_domain_line` is true for `©`, then a public domain
   copyright, then an optional `CCLI License ...`. `_is_ccli` uses it, so a chart with
   either form passes rule 6.6, and a partly copyrighted `©` line is reported.
4. **Pasting a chart into a combined file.** `pasted_chart` notes a last line with no
   license number. It no longer does so for a public domain line, which is meant to have none.
5. **Existing charts.** Building such a song again gives a sheet that differs from the one on
   disk in its last line, so `sheets build` keeps the old file unless told to overwrite, as
   for any other difference.

Importing is unchanged: the importer reads `© <copyright>` with or without a license number.

## Testing

Unit tests, with Lorem Ipsum labels written inline:

- `is_public_domain`: several credits, trailing punctuation; not a credit followed by a year,
  a publisher or an arranger.
- `ccli_line`: the credit alone with no number, without the license setting; the full line
  with a number; the license kept for a partly copyrighted song.
- `check_ends`: both forms of the line pass; a partly copyrighted one is reported.
- `pasted_chart`: no note for a public domain line, and the chart is unchanged.
