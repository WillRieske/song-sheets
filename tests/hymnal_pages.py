"""A hymnary.org listing page, built in Lorem Ipsum, in the shape the parser assumes."""

from __future__ import annotations

from collections.abc import Sequence

LOREM_ROWS = (
    ("1", "Lorem ipsum dolor sit amet", "AMET"),
    ("2", "Consectetur adipiscing elit! Sed do", "ELIT"),
    ("3", "Lorem ipsum dolor sit elit", "ELIT"),
)
"""Number, first line and tune of three made-up hymns."""


def listing_page(rows: Sequence[tuple[str, str, str]], code: str = "LOR") -> str:
    """Return a listing page holding ``rows`` (number, first line, tune).

    Two rows of editor and publisher come above the column headings, as on the real page,
    and each number cell is a link to ``/hymn/<code>/<number>``.
    """
    body = "".join(
        f'<tr><td><a href="/hymn/{code}/{number}">{number}</a></td>'
        f"<td>{line}</td><td>{tune}</td></tr>"
        for number, line, tune in rows
    )
    return (
        "<html><body><table>"
        "<tr><th>Editor:</th><td>Lorem Ipsum</td></tr>"
        "<tr><th>Publisher:</th><td>Dolor, 1990</td></tr>"
        "<tr><th>#</th><th>Text</th><th>Tune</th></tr>"
        f"{body}</table></body></html>"
    )
