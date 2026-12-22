"""Show where the reader looked: a form's page with every measured box outlined."""

from collections.abc import Iterable
from os import PathLike

from scitex_survey._answers import MarkObservation

#: Green: read as marked. Grey: read as blank. Orange: a person has to look.
_COLOURS = {"marked": (0.0, 0.62, 0.25), "blank": (0.6, 0.6, 0.6)}
_REVIEW = (0.95, 0.55, 0.0)
_MARGIN = (-2, -2, 2, 2)


def draw_reading(
    path: str | PathLike[str],
    observations: Iterable[MarkObservation],
    *,
    page: int = 1,
    dpi: int = 110,
) -> bytes:
    """Return a PNG of one page (from 1) with the boxes of ``observations``.

    The boxes are the regions that were measured, so the picture shows what a
    reading rests on: green for marked, grey for blank, orange for ambiguous
    marks and for marks read only because of coloured ink. The PDF is not
    changed.
    """
    try:
        import pymupdf
    except ImportError as error:
        raise ImportError("Drawing a reading requires PyMuPDF.") from error

    with pymupdf.open(path) as document:
        if not 1 <= page <= len(document):
            raise IndexError(f"The form has no page {page}")
        sheet = document[page - 1]
        for item in observations:
            if item.region[0] != page:
                continue
            state = "review" if item.color_only else item.state
            sheet.draw_rect(
                pymupdf.Rect(item.region[1:]) * sheet.transformation_matrix + _MARGIN,
                color=_COLOURS.get(state, _REVIEW),
                width=1.2 if state == "blank" else 2.4,
            )
        return sheet.get_pixmap(dpi=dpi).tobytes("png")
