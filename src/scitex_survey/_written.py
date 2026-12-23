"""Find and measure the places of a form where people write in words.

No text is read here. A place with ink becomes a picture for a reader the
caller chooses; a place without is an empty answer. When a scan is out of place
(``reading: {boxes: printed}``), the printed boxes of the same page say how, and
the picture is taken straight from where the writing is.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from os import PathLike

from scitex_survey._omr import _Region, _validate_region

#: Pixels per point of the pictures (200 dpi).
_SCALE = 200 / 72
#: Ink counts from here inwards, in points: a printed frame is not writing.
_FRAME = 4.0
#: Less ink than this, in square points, is dust. A full stop has about 1.5.
_DUST = 2.0
#: Darker than this part of the paper is ink: pencil is lighter than print.
_INK = 0.8


@dataclass(frozen=True)
class Area:
    """One place for writing: where it is, whether there is ink, its picture (PNG)."""

    region: _Region
    state: str
    ink: float
    picture: bytes


def read_areas(
    pdf_path: str | PathLike[str],
    places: Mapping[str, _Region],
    boxes: Sequence[tuple[_Region, _Region | None]] | None = None,
) -> dict[str, Area]:
    """Measure each of ``places`` (page and PDF points, as in a schema).

    ``boxes``: the printed boxes of the form with where they were found, or
    ``None`` for sheets that are not out of place. A place on a page whose boxes
    were not found, or that has fewer than two, is ``unplaced``, never blank.
    """
    import numpy as np
    import pymupdf

    areas: dict[str, Area] = {}
    sheets: dict[int, np.ndarray] = {}
    with pymupdf.open(pdf_path) as document:
        for name, place in places.items():
            number, (x0, y0, x1, y1) = _validate_region(name, place, len(document))
            page = document.load_page(number - 1)
            if page.rotation:
                raise ValueError(f"Region {name!r} is on a rotated page")
            if min(x1 - x0, y1 - y0) <= 4 * _FRAME:
                raise ValueError(f"Region {name!r} is too small for writing")
            lies = (1.0, 0j) if boxes is None else _placed(number, boxes)
            grow, shift = lies or (1.0, 0j)  # unplaced: a person sees it as described
            if number not in sheets:
                drawn = page.get_pixmap(
                    matrix=pymupdf.Matrix(_SCALE, _SCALE),
                    colorspace=pymupdf.csRGB,
                    alpha=False,
                )
                sheets[number] = np.frombuffer(drawn.samples, np.uint8).reshape(
                    drawn.height, drawn.width, 3
                )
            columns = np.arange(round((x1 - x0) * _SCALE))
            rows = np.arange(round((y1 - y0) * _SCALE))
            on_form = (x0 + (columns + 0.5) / _SCALE) + 1j * (
                y1 - (rows[:, None] + 0.5) / _SCALE
            )
            on_page = grow * on_form + shift
            to_picture = page.transformation_matrix * pymupdf.Matrix(_SCALE, _SCALE)
            across = on_page.real * to_picture.a + to_picture.e
            down = on_page.imag * to_picture.d + to_picture.f
            sheet = sheets[number]
            inside = (
                across.min() >= 0
                and down.min() >= 0
                and across.max() < sheet.shape[1]
                and down.max() < sheet.shape[0]
            )
            if boxes is None and not inside:
                raise ValueError(f"Region {name!r} is outside the visible page {number}")
            picture = sheet[
                down.clip(0, sheet.shape[0] - 1).astype(int),
                across.clip(0, sheet.shape[1] - 1).astype(int),
            ]
            ink = _ink(picture)
            state = "blank" if ink < _DUST else "written"
            areas[name] = Area(
                (
                    number,
                    *(
                        round(float(value), 2)
                        for value in (
                            on_page.real.min(),
                            on_page.imag.min(),
                            on_page.real.max(),
                            on_page.imag.max(),
                        )
                    ),
                ),
                state if inside and lies else "unplaced",
                round(ink, 2),
                _png(picture),
            )
    return areas


def _placed(number: int, boxes) -> tuple[complex, complex] | None:
    """How the page lies: a point ``z`` of the form is at ``grow * z + shift``."""
    of_page = [(here, there) for here, there in boxes if here[0] == number]
    if len(of_page) < 2 or any(there is None for _, there in of_page):
        return None
    here = [_centre(box) for box, _ in of_page]
    there = [_centre(box) for _, box in of_page]
    middle, moved = sum(here) / len(here), sum(there) / len(there)
    spread = sum(abs(z - middle) ** 2 for z in here)
    if not spread:
        return None
    grow = (
        sum((w - moved) * (z - middle).conjugate() for z, w in zip(here, there))
        / spread
    )
    return grow, moved - grow * middle


def _centre(region: _Region) -> complex:
    _, x0, y0, x1, y1 = region
    return complex(x0 + x1, y0 + y1) / 2


def _ink(picture) -> float:
    """The inked area in square points, without the frame around the place."""
    import numpy as np

    edge = round(_FRAME * _SCALE)
    inner = picture[edge:-edge, edge:-edge].min(axis=2)
    return float((inner < _INK * np.median(inner)).sum()) / _SCALE**2


def _png(picture) -> bytes:
    import pymupdf

    height, width, _ = picture.shape
    drawn = pymupdf.Pixmap(pymupdf.csRGB, width, height, picture.tobytes(), False)
    return drawn.tobytes("png")
