"""Find the printed boxes of a form where a scan really has them.

A scan is a little turned, shifted and smaller or larger than the form it was
made from. A region measured at its place on the form then holds only a part of
its box: a cross at the edge is missed, and an answer is gone. Every box of a
printed form has an outline, so the outline itself says where the box is.

:func:`find_boxes` looks for each outline near its expected place, then keeps
only places that fit one shift, turn and size for the whole page. A box that a
mark makes hard to tell takes its place from the others, but there has to be an
outline at that place: on a page moved by a whole row, the next answer's boxes
fit as well, and only the row without a box gives it away. When the page cannot
be placed for certain it is not placed at all: the caller must ask a person.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

#: How far a box may be from its place on the form, in points (6 mm).
_REACH = 17.0
#: An outline counts when this much of its weakest side is dark.
_OUTLINE = 0.75
#: For a box under a mark on a turned page; paper without a box has none of it.
_HIDDEN_OUTLINE = 0.5
#: A place may differ this much from the page's common shift, turn and size.
_FIT = 2.0
_MAX_SIZE_CHANGE = 0.07
_MAX_TURN = 0.06  # radians, 3.4 degrees
#: Printed lines are often grey after scanning.
_LINE_CUTOFF = 160

_Box = tuple[float, float, float, float]


def find_boxes(darkest: Any, scale: float, boxes: Sequence[_Box]) -> list[_Box] | None:
    """Where ``boxes`` really are on one page; ``None`` when it cannot be told.

    ``darkest``: the page as a 2-D array of each pixel's darkest channel;
    ``scale``: pixels per point; boxes are ``(x0, y0, x1, y1)`` in points from
    the top left.
    """
    import numpy as np

    line = darkest < _LINE_CUTOFF
    near = line.copy()  # a line may be one pixel beside its place, or slanted
    near[1:] |= line[:-1]
    near[:-1] |= line[1:]
    near[:, 1:] |= line[:, :-1]
    near[:, :-1] |= line[:, 1:]
    sums = [_running(near, axis) for axis in (1, 0)]
    around = [_running(line, axis) for axis in (1, 0)]
    found = [_outline(sums, around, line.shape, scale, box) for box in boxes]
    placed = [index for index, place in enumerate(found) if place is not None]
    if not placed:
        return None
    here = np.array([complex((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) for b in boxes])
    there = np.array([0j if place is None else place for place in found])
    fit = _common(here, there, placed, len(boxes))
    if fit is None:
        return None
    grow, move, agreed = fit
    result = []
    for index, box in enumerate(boxes):
        centre = there[index] if index in agreed else grow * here[index] + move
        half_x = (box[2] - box[0]) / 2 * abs(grow)
        half_y = (box[3] - box[1]) / 2 * abs(grow)
        if index not in agreed and not _is_outlined(
            sums, line.shape, scale, centre, half_x, half_y
        ):
            return None
        result.append(
            (
                float(centre.real - half_x),
                float(centre.imag - half_y),
                float(centre.real + half_x),
                float(centre.imag + half_y),
            )
        )
    return result


def _running(dark: Any, axis: int) -> Any:
    """Running sums along ``axis``, with a zero in front."""
    import numpy as np

    pad = ((0, 0), (1, 0)) if axis == 1 else ((1, 0), (0, 0))
    return np.pad(np.cumsum(dark, axis=axis, dtype=np.int32), pad)


def _outline(sums, around, shape, scale: float, box: _Box) -> complex | None:
    """The centre of the outline nearest to ``box`` in points, or ``None``."""
    import numpy as np

    width, height = (max(4, round((box[i + 2] - box[i]) * scale)) for i in (0, 1))
    left, top = round(box[0] * scale), round(box[1] * scale)
    reach, gap = round(_REACH * scale), max(2, round(2.0 * scale))
    xs = np.arange(left - reach, left + reach + 1)
    ys = np.arange(top - reach, top + reach + 1)
    xs = xs[(xs >= gap) & (xs + width + gap < shape[1])]
    ys = ys[(ys >= gap) & (ys + height + gap < shape[0])]
    if not len(xs) or not len(ys):
        return None

    def rows(table, at):
        return (table[np.ix_(at, xs + width)] - table[np.ix_(at, xs)]) / width

    def columns(table, at):
        return (table[np.ix_(ys + height, at)] - table[np.ix_(ys, at)]) / height

    weakest = np.minimum.reduce(
        [
            rows(sums[0], ys),
            rows(sums[0], ys + height),
            columns(sums[1], xs),
            columns(sums[1], xs + width),
        ]
    )
    # Inside a box filled with ink every side is dark too; there the paper beside it is not light.
    beside = (
        rows(around[0], ys - gap)
        + rows(around[0], ys + height + gap)
        + columns(around[1], xs - gap)
        + columns(around[1], xs + width + gap)
    ) / 4
    away = np.hypot(xs[None, :] - left, ys[:, None] - top)
    score = weakest - beside - away * 1e-3 / scale
    row, column = np.unravel_index(int(np.argmax(score)), score.shape)
    if weakest[row, column] < _OUTLINE or beside[row, column] > 0.5:
        return None
    return complex(xs[column] + width / 2, ys[row] + height / 2) / scale


def _is_outlined(sums, shape, scale: float, centre: complex, half_x, half_y) -> bool:
    """Whether four printed sides are at this place, or within two pixels of it."""
    width, height = (max(4, round(2 * half * scale)) for half in (half_x, half_y))
    left = round((centre.real - half_x) * scale)
    top = round((centre.imag - half_y) * scale)
    for x in range(left - 2, left + 3):
        for y in range(top - 2, top + 3):
            if x < 0 or y < 0 or x + width >= shape[1] or y + height >= shape[0]:
                continue
            sides = (
                (sums[0][y, x + width] - sums[0][y, x]) / width,
                (sums[0][y + height, x + width] - sums[0][y + height, x]) / width,
                (sums[1][y + height, x] - sums[1][y, x]) / height,
                (sums[1][y + height, x + width] - sums[1][y, x + width]) / height,
            )
            if min(sides) >= _HIDDEN_OUTLINE:
                return True
    return False


def _common(here, there, placed: list[int], total: int):
    """One size, turn and shift that most outlines agree on: ``(factor, shift, who agrees)``."""
    import numpy as np

    if total == 1:
        return 1 + 0j, there[0] - here[0], {0}
    best: list[int] = []
    for first in placed:
        for second in placed:
            if second <= first or here[first] == here[second]:
                continue
            grow = (there[second] - there[first]) / (here[second] - here[first])
            if not _possible(grow):
                continue
            move = there[first] - grow * here[first]
            agreed = [i for i in placed if abs(grow * here[i] + move - there[i]) <= _FIT]
            if len(agreed) > len(best):
                best = agreed
    if len(best) < 2 or len(best) * 2 < total:
        return None
    rows = np.stack([here[best], np.ones(len(best))], axis=1)
    (grow, move), *_ = np.linalg.lstsq(rows, there[best], rcond=None)
    return (grow, move, set(best)) if _possible(grow) else None


def _possible(grow: complex) -> bool:
    import cmath

    return abs(abs(grow) - 1) <= _MAX_SIZE_CHANGE and abs(cmath.phase(grow)) <= _MAX_TURN
