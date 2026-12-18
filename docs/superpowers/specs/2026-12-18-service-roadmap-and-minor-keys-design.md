# Service line road map and minor keys: design spec

**Status:** approved 2026-12-18

**Parent spec:** `2026-11-21-song-sheet-tooling-design.md` (sections 4.1, 4.4, 12.4)

## Summary

Two new things a song line in a service description can say, both for one Sunday only and
neither touching the song source:

1. **`roadmap V1-V1-C`** plays the song in a different order. The new road map replaces the
   source's `{x_roadmap}` for that service. Sections it never names drop out of the chart
   and the lyrics file, and the run says which. Before this, a service line could only
   `skip` sections, so a road map that repeats a verse could not be asked for.
2. **`key Em`** asks for a minor key. Until now every key was major, and a minor song was
   asked for by its relative major. That is ambiguous: "a minor carol in E" can
   mean E minor or C♯ minor. Now `key Em` means E minor and `key C#m` means C♯ minor. The
   chart is still built in the relative major (G or E), so its chords are unchanged, but
   the cues it prints name the minor key: `capo 2 (Em)`, `modulate to F#m`.

A song source can be marked minor with `{meta: mode minor}`. A marked song given a major
key on a service line stops the run and asks which minor key was meant.

## Key terms

| Term | Meaning |
|---|---|
| Service line | One song's line in a service description: `Song name \| key D \| skip Bridge` (parent spec 4.4). |
| Road map | The order sections are played, written as tokens such as `V1-C-V2-C-B-C` (`{x_roadmap}` in a source). |
| Token | One part of a road map: `V1`, `C`, `VV` (verse twice). |
| Relative major | The major key that shares a minor key's notes: G for E minor, E for C♯ minor. |
| Written key | The key as the service line writes it (`Em`). It is what the cues print. |
| Chart key | The major key the chart's chords are built in: the written key's relative major for a minor key, then moved down by any capo. |
| Mode marker | `{meta: mode minor}` in a song source: says the song is minor. |

## 1. Road map option

- **Syntax:** `Song name | key D | roadmap V1-V1-C-B-C`. The value uses the `{x_roadmap}`
  notation of parent spec 4.1 unchanged, so `VV`, `C2`, `B*` and repeat counts work as in a
  source. It is a song option like `key` and `capo`: no colon.
- **Effect:** for this service only, the song is composed as if its `{x_roadmap}` were the
  given road map. The source file is not changed. The service command builds a copy of the
  parsed song with the road map replaced (`dataclasses.replace`) and passes that copy to the
  existing chart and lyrics builders; they gain no new setting.
- **Sections it never names** are added to the song's `skip` list, so the chart and the
  lyrics file both leave them out. The run notes each one:
  `song 3, Morning Song: the road map leaves out Verse 3`.
- **The chart's road map line** prints the new road map (after `skip`, as today).
- **Lyrics order** follows the road map, as it already does: `V1-V1` gives Verse 1 and a
  repeat marker.
- **With `skip`:** both may be given. `skip` applies after the road map, so
  `roadmap V1-C-V2-C | skip Chorus` leaves Verse 1 and Verse 2 (a bare `Chorus` still means
  the first written chorus, decision D27).
- **No `{x_roadmap}` in the source:** the service road map supplies one, and the
  "no `{x_roadmap}`" note is not printed.
- **With `chart:`:** a pasted chart is not rebuilt, so `roadmap` changes only the song's
  words in the lyrics file (as `skip` does today). The run notes:
  `song 4, Evening Hymn: the pasted chart keeps its own road map`.
- **Errors** (each names the song number and line, gathered with the description's other
  problems):
  - an empty value (`roadmap` alone);
  - a token that names no section of the song (`V5` in a three-verse song). A source's own
    road map keeps an unknown token as written (parent spec 4.1, D10); a service line's is
    checked strictly, because there it is almost always a typo;
  - a road map that, with `skip`, leaves no section.

  Token checking needs the song source, so it happens when the service command resolves
  the song, not when the description is read. A `chart:` song with no source has its road
  map checked against nothing; it applies to no words and the note above is printed.

## 2. Minor keys

- **Syntax:** a trailing `m` makes a key minor: `key Em`, `key C#m`, `key Bbm`. `key E`
  stays E major. In a key change each key is read on its own: `key Em,F#m`, `key Em,G`.
  The tonic spellings are those `chords.check_key` accepts today, plus the `m`.
- **The `Key` value** (new, in `chords.py`): a frozen dataclass holding `name` (the written
  key, `Em`) and `major` (the relative major, `G`, from the existing `relative_major`; for a
  major key, the key itself). `parse_key(text) -> Key` raises `ChordError` with the existing
  messages for a bad spelling. `check_key` is unchanged and still refuses a minor key, so
  every other caller keeps the 4.1 rule.
- **`ServiceSong.keys`** holds `Key` values.
  - `chart_keys` returns the major keys, moved down by any capo:
    `key Em | capo 2` gives an F chart.
  - `capo_cue` prints the written names: `capo 2 (Em)`, `capo 1 (Em,F#m)`.
- **Key-change cue:** a keyed chart's `modulate to <key>` names the written key of the
  second key: `modulate to F#m`. The chart builder takes an optional tuple of printed key
  names alongside the chart keys; without it (every caller but the service command) it
  prints the chart key as today. With a capo the cue names the sounding key, as the capo cue
  does.
- **Run messages** that name a song's key use the written key.
- **Mode marker:** `{meta: mode minor}` in a source marks the song minor.
  - It is read like `{meta: ccli ...}`: a new `mode` field on `Song`, and it round-trips
    when a source is rewritten. `{meta: mode major}` is allowed and changes nothing. Any
    other value, or `mode` with no value, is a `ChordProError` naming the line.
  - Its `{key}` stays the relative major (4.1), so numbers charts, `build`, `check` and
    the importers are unchanged.
  - When a service line gives a marked song a key that is not minor, the run stops:
    `song 2, Advent Carol: this song is minor; write key Em or key C#m`. The two
    suggestions are the minor key on the written letter and the minor key whose relative
    major is the written key. In a key change every key must be minor; the message names
    the first major one.
  - An unmarked song takes `key Em` as written. The marker is a check, not a requirement.
- **Where minor keys are accepted:** only on a service line. A source's `{key: Bm}` and
  `build --key Bm` are still refused with the message naming the relative major.

## 3. Changes to the parent spec

| Parent section | Change |
|---|---|
| 4.1, the `{key}` rules | Add: a source may carry `{meta: mode minor}`; `{key}` stays the relative major; the service line is the one place a minor key is written (this spec, section 2). |
| 4.4, song options table | Add the `roadmap V1-V1-C` row. Extend the `key` row: `key Em` is minor; the chart is built in the relative major and cues print `Em`. Extend `capo` with `capo 2 (Em)`. Extend `chart:`: `roadmap` and `skip` change only the lyrics file's words. |
| 12.4, tests | Add the rows of section 5 below. |

The parent spec's child-plans marker gets this feature's plan when it is written.

## 4. Decisions

| # | Question | Choice |
|---|---|---|
| 1 | Sections a new road map never names | Dropped automatically, and the run lists them (not an error, not kept). |
| 2 | How the road map override reaches the builders | A copy of the song with the road map replaced; builders unchanged. |
| 3 | How minor keys are represented | A `Key` value (written name + major), not plain strings converted at each print site. |
| 4 | Catching `key E` on a minor song | Opt-in mode marker `{meta: mode minor}`; marked songs given a major key stop the run. |
| 5 | Unknown road map token on a service line | An error (stricter than a source's road map). |
| 6 | `roadmap` on a `chart:` song | Applies to the lyrics file only, with a note, matching `skip`. |

## 5. Testing

Unit and end-to-end tests, in the house test style:

- **Description reading:** `roadmap V1-V1-C` is read; an empty `roadmap` is a fault;
  `key Em`, `key C#m`, `key Em,F#m`, `key Em,G` read to the right `Key` values; `key Hm`
  is refused with the existing spelling message.
- **`Key` and `ServiceSong`:** `parse_key("Em")` has major `G`; `parse_key("C#m")` has
  major `E`; `key Em | capo 2` gives chart key `F` and cue `capo 2 (Em)`; a major key's
  `Key` is unchanged from today's behavior.
- **Road map override:** `V1-V1-C` on a two-verse song drops Verse 2, notes it, prints
  `V1-V1-C` on the road map line, and the lyrics file shows Verse 1, a repeat marker, then
  the chorus; `roadmap` plus `skip` applies `skip` after; a `V5` token stops the run with
  the song number; a song with no `{x_roadmap}` takes the service one with no missing-road-map
  note; a `chart:` song's lyrics follow the road map and the pasted-chart note prints.
- **Minor cues:** a key change `key Em,F#m` prints `modulate to F#m`; with a capo, the
  sounding key; a chart built without printed names (`sheets build`) still prints the
  chart key.
- **Mode marker:** `{meta: mode minor}` reads and round-trips; `{meta: mode dorian}` and
  `{meta: mode}` are refused; a marked song given `key E` stops with the
  `write key Em or key C#m` message; given `key Em` it builds; given `key Em,G` the message
  names `G`; an unmarked song given `key Em` builds.
- **Unchanged rules:** `{key: Bm}` in a source and `build --key Bm` are still refused with
  the relative-major message.

## 6. Not in scope

- Minor keys in a song source's `{key}` or in `sheets build --key`.
- A `sheets meta` command to set the mode marker (it is added by hand until that command
  exists).
- A road map override on `sheets build` (only the service line gets one).
