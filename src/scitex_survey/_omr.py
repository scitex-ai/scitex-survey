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
    """A mark classification and the dark-pixel fraction that supports it."""

    state: _MarkState
    ink_fraction: float


def read_marks(
    pdf_path: str | PathLike[str],
    regions: Mapping[str, _Region],
    *,
    dpi: int = 144,
    marked_threshold: float = 0.22,
    blank_threshold: float = 0.10,
) -> dict[str, Mark]:
    """Measure mark ink in named regions of an unrotated PDF.

    Each region is ``(one_based_page, x0, y0, x1, y1)`` in the PDF's
    bottom-left coordinate system, in points. A 12.5% inset on each edge
    removes typical printed checkbox outlines. ``ink_fraction`` is the
    proportion of grayscale pixels inside that inset darker than 128.
    Fractions at or below ``blank_threshold`` mean blank, fractions at
    or above ``marked_threshold`` mean marked, and the remainder are
    ambiguous. Regions on rotated pages raise ``ValueError``.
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
        for region_id, region in regions.items():
            page_number, rect = _validate_region(region_id, region, len(document))
            page = document.load_page(page_number - 1)
            if page.rotation:
                raise ValueError(
                    f"Region {region_id!r} uses rotated page {page_number}"
                )
            clip = pymupdf.Rect(rect) * page.transformation_matrix
            if not page.rect.contains(clip):
                raise ValueError(
                    f"Region {region_id!r} is outside the visible page {page_number}"
                )
            # Measure the interior so a printed outline does not count as a mark.
            inset_x = clip.width * _BORDER_INSET_FRACTION
            inset_y = clip.height * _BORDER_INSET_FRACTION
            clip += (inset_x, inset_y, -inset_x, -inset_y)
            pixmap = page.get_pixmap(
                dpi=int(dpi), clip=clip, colorspace=pymupdf.csGRAY, alpha=False
            )
            pixels = np.frombuffer(pixmap.samples, dtype=np.uint8)
            if pixels.size == 0:
                raise ValueError(f"Region {region_id!r} is too small at {dpi} DPI")
            fraction = float(np.mean(pixels < _DARK_PIXEL_CUTOFF))
            state: _MarkState
            if fraction >= marked_threshold:
                state = "marked"
            elif fraction <= blank_threshold:
                state = "blank"
            else:
                state = "ambiguous"
            marks[region_id] = Mark(state=state, ink_fraction=fraction)
    return marks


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
