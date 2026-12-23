"""Read checkbox marks from caller-supplied PDF regions."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite
from numbers import Integral, Real
from os import PathLike
from typing import Literal

__all__ = ["Mark", "read_marks"]

_Region = tuple[int, float, float, float, float]
_MarkState = Literal["marked", "blank", "ambiguous"]
_BORDER_INSET_FRACTION = 0.125
_DARK_PIXEL_CUTOFF = 128


@dataclass(frozen=True)
class Mark:
    """A mark classification and the ink fraction that supports it.

    ``color_only`` is true when the classification depends on coloured
    ink: the same pixels judged by grayscale lightness alone would have
    been classified differently, so the mark needs a human check.
    ``region`` is where the mark was measured when printed boxes were looked
    for (``read_marks(printed_boxes=True)``); it is ``None`` otherwise.
    """

    state: _MarkState
    ink_fraction: float
    color_only: bool = False
    region: _Region | None = None


def read_marks(
    pdf_path: str | PathLike[str],
    regions: Mapping[str, _Region],
    *,
    dpi: int = 144,
    marked_threshold: float = 0.22,
    blank_threshold: float = 0.10,
    printed_boxes: bool = False,
) -> dict[str, Mark]:
    """Measure mark ink in named regions of an unrotated PDF.

    Each region is ``(one_based_page, x0, y0, x1, y1)`` in the PDF's
    bottom-left coordinate system, in points. A 12.5% inset on each edge
    removes typical printed checkbox outlines. ``ink_fraction`` is the
    proportion of pixels inside that inset with any RGB channel darker
    than 128, so red, green and blue pens count like black ink; for
    neutral (gray) pixels this equals the grayscale cutoff. Fractions at
    or below ``blank_threshold`` mean blank, fractions at or above
    ``marked_threshold`` mean marked, and the remainder are ambiguous.
    ``Mark.color_only`` reports a classification that grayscale lightness
    alone would not have reached. Regions on rotated pages raise
    ``ValueError``.

    With ``printed_boxes`` every region is the outline of a printed box, and it
    is looked for on the page first, up to 6 mm away: scans are a little turned,
    shifted and resized. When the outlines of a page cannot be found, all its
    marks are ``ambiguous``, never blank.
    """
    if not isinstance(dpi, Integral) or isinstance(dpi, bool) or dpi <= 0:
        raise ValueError("dpi must be a positive integer")
    thresholds = (blank_threshold, marked_threshold)
    if not all(
        isinstance(value, Real) and not isinstance(value, bool) for value in thresholds
    ):
        raise ValueError("mark thresholds must be real numbers")
    if not 0 <= blank_threshold < marked_threshold <= 1:
        raise ValueError(
            "thresholds must satisfy 0 <= blank_threshold < marked_threshold <= 1"
        )
    if not regions:
        return {}
    try:
        import numpy as np
        import pymupdf
    except ImportError as error:
        raise ImportError("Reading PDF marks requires PyMuPDF and NumPy.") from error

    marks: dict[str, Mark] = {}
    with pymupdf.open(pdf_path) as document:
        if not document.is_pdf:
            raise ValueError("Reading PDF marks requires a PDF document")
        seen = _seen(document, regions) if printed_boxes else {}
        for region_id, region in regions.items():
            page_number, rect = _validate_region(region_id, region, len(document))
            page = document.load_page(page_number - 1)
            if page.rotation:
                raise ValueError(
                    f"Region {region_id!r} uses rotated page {page_number}"
                )
            clip = pymupdf.Rect(rect) * page.transformation_matrix
            where = seen.get(region_id)
            if where is not None:
                clip = pymupdf.Rect(where)
            if not page.rect.contains(clip):
                raise ValueError(
                    f"Region {region_id!r} is outside the visible page {page_number}"
                )
            # Measure the interior so a printed outline does not count as a mark.
            inset_x = clip.width * _BORDER_INSET_FRACTION
            inset_y = clip.height * _BORDER_INSET_FRACTION
            clip += (inset_x, inset_y, -inset_x, -inset_y)
            pixmap = page.get_pixmap(
                dpi=int(dpi), clip=clip, colorspace=pymupdf.csRGB, alpha=False
            )
            rgb = np.frombuffer(pixmap.samples, dtype=np.uint8)
            if rgb.size == 0:
                raise ValueError(f"Region {region_id!r} is too small at {dpi} DPI")
            rgb = rgb.reshape(-1, 3).astype(np.uint32)
            # Ink of any colour absorbs strongly in at least one channel.
            fraction = float(np.mean(rgb.min(axis=1) < _DARK_PIXEL_CUTOFF))
            # Rec. 601 lightness, exact for neutral pixels (R == G == B).
            lightness = (rgb @ np.array([299, 587, 114], dtype=np.uint32)) // 1000
            gray_fraction = float(np.mean(lightness < _DARK_PIXEL_CUTOFF))
            state = _classify(fraction, blank_threshold, marked_threshold)
            if printed_boxes and where is None:
                marks[region_id] = Mark(state="ambiguous", ink_fraction=fraction)
                continue
            gray_state = _classify(gray_fraction, blank_threshold, marked_threshold)
            marks[region_id] = Mark(
                state=state,
                ink_fraction=fraction,
                color_only=state != gray_state,
                region=None if where is None else _back(page, page_number, where),
            )
    return marks


def _seen(document, regions: Mapping[str, _Region]) -> dict[str, tuple]:
    """Region id -> its printed box on the page, from the top left; pages that cannot be placed are left out."""
    import numpy as np
    import pymupdf

    from scitex_survey._boxes import find_boxes

    pages: dict[int, dict[str, tuple]] = {}
    for region_id, region in regions.items():
        number, rect = _validate_region(region_id, region, len(document))
        page = document.load_page(number - 1)
        if not page.rotation:
            place = tuple(pymupdf.Rect(rect) * page.transformation_matrix)
            pages.setdefault(number, {})[region_id] = place
    seen: dict[str, tuple] = {}
    for number, boxes in pages.items():
        page = document.load_page(number - 1)
        picture = page.get_pixmap(dpi=144, colorspace=pymupdf.csRGB, alpha=False)
        rgb = np.frombuffer(picture.samples, dtype=np.uint8)
        rgb = rgb.reshape(picture.height, picture.width, 3)
        found = find_boxes(rgb.min(axis=2), 2.0, list(boxes.values()))
        for region_id, place in zip(boxes, found or ()):
            if page.rect.contains(pymupdf.Rect(place)):
                seen[region_id] = place
    return seen


def _back(page, number: int, place: tuple) -> _Region:
    """A place from the top left as a region of the PDF (from the bottom left)."""
    import pymupdf

    rect = pymupdf.Rect(place) * ~page.transformation_matrix
    return (number, *(round(value, 2) for value in tuple(rect)))


def _classify(fraction: float, blank: float, marked: float) -> _MarkState:
    """Classify an ink fraction against the blank and marked thresholds."""
    if fraction >= marked:
        return "marked"
    if fraction <= blank:
        return "blank"
    return "ambiguous"


def _validate_region(
    region_id: str,
    region: _Region,
    page_count: int,
) -> tuple[int, tuple[float, float, float, float]]:
    """Validate a region before passing it to the PDF rasterizer."""
    try:
        page_number, x0, y0, x1, y1 = region
    except (TypeError, ValueError) as error:
        raise ValueError(
            f"Region {region_id!r} must contain a page and four coordinates"
        ) from error
    if (
        not isinstance(page_number, Integral)
        or isinstance(page_number, bool)
        or not 1 <= page_number <= page_count
    ):
        raise ValueError(f"Region {region_id!r} requires a valid one-based page number")
    rect = (x0, y0, x1, y1)
    if not all(
        isinstance(value, Real) and not isinstance(value, bool) and isfinite(value)
        for value in rect
    ):
        raise ValueError(f"Region {region_id!r} coordinates must be finite numbers")
    if x0 >= x1 or y0 >= y1:
        raise ValueError(f"Region {region_id!r} must have positive width and height")
    return int(page_number), rect
