# Public domain songs without a CCLI number: design spec

**Status:** design written 2026-12-16; amends the main design spec
(`2026-11-21-song-sheet-tooling-design.md`), section 4.1's CCLI line row, and adds decision
D29 to its section 9.

## Summary

Some hymns are in the public domain. CCLI does not give them a song number, and the user
decided on 2026-12-15 that a chart of such a song does not need one. Today two things go
wrong for a song source with `{copyright: Lorem Ipsum: Public Domain}` and no
`{meta: ccli N}`:

- the build prints `© Lorem Ipsum: Public Domain CCLI License # <license>`, adding the
  church's license number to a song that needs no license, and says the source lacks a
  CCLI song number;
- `sheets check` reports that the last line does not start with `CCLI` (rules 6.6), because
  the line starts with the copyright sign.

The user chose (2026-12-16, option B) that such a song's last line is the copyright alone:
`© Lorem Ipsum: Public Domain`. A public domain song that does have a CCLI song number keeps
today's full line, `CCLI Song # <number> © <copyright> CCLI License # <license>`. The checker
accepts a last line that starts with the copyright sign when its copyright says Public
Domain, and still reports any other line that does not start with `CCLI`. The rules
document (outside the repository) says the same in sections 1.5 and 6.

## Key terms

| Term | Meaning |
|---|---|
| **CCLI line** | The last line with text on a chart or lyrics sheet: song number, copyright and license number (rules document 1.5). |
| **Public domain copyright** | A `{copyright}` value holding the words `public domain`, in any capitals, with any spacing between the two words. |
| **Public domain line** | The CCLI line of a public domain song with no CCLI song number: `© <copyright>`, nothing before or after. |
| **License number** | The church's CCLI license number, read from `SONGSHEETS_CCLI_LICENSE` by `profile.ccli_license()`. |

## Decisions

**D29. A public domain song with no CCLI song number prints only its copyright.**

1. **Recognizing one.** `profile.is_public_domain(copyright_text)` is true when the text
   holds `public` and `domain` as two words, separated by spaces, in any capitals
   (`\bpublic\s+domain\b`, case ignored). `None` is not public domain. It lives in
   `profile` because it is a house-format rule both the builder and the checker use, and
   `check` already imports `profile` but nothing from `compose`.
2. **Building.** `compose.header.ccli_line`: with no CCLI number and a public domain
   copyright, it returns `© <copyright>` and does not read the license number, so a machine
   without `SONGSHEETS_CCLI_LICENSE` set can still build such a song. With a CCLI number, or
   a copyright that is not public domain, nothing changes. `with_license=False` (combined
   files) is unaffected: such a line already stops before the license, and the footer still
   prints the license number on every page.
3. **Notes.** `compose.header.missing_notes` does not say "the CCLI line has no song
   number" for a public domain song, because nothing is missing. The other notes are
   unchanged.
4. **Checking.** `check._is_ccli(line)` is true for a line that starts with `CCLI`, as
   today, or that starts with the copyright sign and whose text after it is a public domain
   copyright. Every check that uses it follows: the last-line check (6.6), the large print
   CCLI size allowance (2.6), and the chart line checks (a chord line directly above the
   CCLI line has no lyric under it, 6.7; the CCLI line is not words before the first label).
   The 6.6 message stays `the last line with text does not start with CCLI`; a copyright
   line that is not public domain is still reported with it.
5. **Old charts.** A public domain chart built before this change ends with
   `CCLI License # <license>`. The checker does not report it: rule 6.6 checks how the
   last line starts, and the extra license number breaks no license term. Building the song
   again gives the new line.
6. **Import.** Unchanged. The importer already classifies a line starting with `©` as the
   CCLI line (`importers.classify`) and reads `© <copyright>` into `{copyright}` alone
   (`importers.ccli.read_ccli_line`), so a public domain line round-trips.

## Documents to change

- **Rules document** (`Songs/__About, Other/Template/Song Sheet Formatting Rules.md`, not
  in the repository): section 1.5 gains an item saying a public domain song with no CCLI
  song number ends with `© <copyright>` alone, no `CCLI License #`; section 6 item 6 says the
  last non-empty line starts with `CCLI`, or with `©` for such a song.
- **Main design spec**, section 4.1 CCLI line row: the public domain case. Section 9 gains
  D29, pointing here.
- README: no change; it describes commands, not the line's wording.

## Testing

Unit tests, Lorem Ipsum only (`Lorem Ipsum: Public Domain` stands in for a real copyright):

- `profile.is_public_domain`: the two words in any capitals and spacing; a publisher; the
  words run together; `None`.
- `ccli_line`: public domain with no number gives `© <copyright>`; public domain with a
  number keeps the license; no license number needs to be set for the first.
- `missing_notes`: a public domain song with no number gets no note about the number.
- `check_ends`: a public domain line passes; a `©` line that is not public domain is
  reported under 6.6.
- `check_chart_lines`: a chord line directly above a public domain line is reported (6.7).

Done when the full gate passes, and `uv run sheets check` passes on the two real charts
that prompted this (two public domain hymns for the 2026-12-20 service) as they
are (item 5). The toolkit has no `build` command yet, so giving those two charts the new
line means rebuilding them with the library and replacing the user's files, which is done
only with the user's go-ahead and with a dated backup first.
