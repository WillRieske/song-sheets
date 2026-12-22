"""What every builder in :mod:`songsheets.compose` returns, takes and raises."""

from dataclasses import dataclass

from songsheets.docx_io import Document


class ComposeError(ValueError):
    """A song source that cannot be built as the sheet asked for; the message says why."""


TOO_WIDE = "wider than the column and is not cut"
"""The end of both notes about a printed line that is wider than its column."""


def is_layout_note(note: str) -> bool:
    """Whether ``note`` is about the layout of a printed line, not about the song source.

    The notes that a lyric line or a chord line is wider than its column.
    """
    return note.endswith(TOO_WIDE)


@dataclass(frozen=True)
class Built:
    """A built sheet and what the build has to tell the user.

    ``notes`` holds one line per thing left out, guessed, dropped or not placed within the
    allowance (spec decision D10, D27 and section 5 rule 3). A note quotes no more than the
    first two words of any line (spec section 7.1).
    """

    document: Document
    notes: tuple[str, ...]


@dataclass(frozen=True)
class FolderChart:
    """The section labels of one chord chart in the song's folder, read by the caller.

    The lyrics sheets use these to say where a road map token's section can be found when the
    song source lacks it (spec section 4.1, "A token that is not in the table", step 2).
    ``name`` is the chart's file name. The caller lists the charts most recently saved first.
    """

    name: str
    labels: tuple[str, ...]


@dataclass(frozen=True)
class PacketOptions:
    """What a chart gains when it is printed inside a combined chords file (rules 3A)."""

    hymnal: str | None = None
    """The hymnal number, printed after the title: ``Lorem  (140)`` (3A item 6a)."""
    cues: tuple[str, ...] = ()
    """Cues for the road map line, such as ``capo 3 (Bb)``, printed in bold italic."""
    minor: tuple[bool, ...] = ()
    """One flag per key asked for: a minor one prints its key-change cue as the relative
    minor of the chart key (``modulate to F#m``). Empty prints the chart key."""
