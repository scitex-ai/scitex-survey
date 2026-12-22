"""The picture of a reading outlines the boxes that were measured."""

import hashlib

import pytest

from scitex_survey import MarkObservation, draw_reading

pymupdf = pytest.importorskip("pymupdf")

#: One box in the middle of a 100 x 100 point page, bottom-left coordinates.
BOX = (40, 60, 60, 80)


@pytest.fixture
def form(tmp_path):
    path = tmp_path / "form.pdf"
    with pymupdf.open() as document:
        document.new_page(width=100, height=100)
        document.new_page(width=100, height=100)
        document.save(path)
    return path


def _edge(png):
    """The colour in the middle of the box's left edge (its margin is 2 points)."""
    picture = pymupdf.Pixmap(png)
    return picture.pixel(38, 30)


@pytest.mark.parametrize(
    ("state", "color_only", "colour"),
    [
        ("marked", False, (0, 158, 64)),
        ("ambiguous", False, (242, 140, 0)),
        ("marked", True, (242, 140, 0)),
    ],
    ids=["marked", "ambiguous", "coloured-ink"],
)
def test_a_box_has_the_colour_of_its_state(form, state, color_only, colour):
    # Arrange
    mark = MarkObservation("a", (1, *BOX), state, 0.5, color_only)
    # Act
    edge = _edge(draw_reading(form, [mark], dpi=72))
    # Assert
    assert edge == pytest.approx(colour, abs=3)


def test_a_box_of_another_page_is_not_drawn(form):
    # Arrange
    mark = MarkObservation("a", (2, *BOX), "marked", 0.5)
    # Act
    edge = _edge(draw_reading(form, [mark], page=1, dpi=72))
    # Assert
    assert edge == (255, 255, 255)


def test_the_form_itself_is_not_changed(form):
    # Arrange
    before = hashlib.sha256(form.read_bytes()).hexdigest()
    # Act
    draw_reading(form, [MarkObservation("a", (1, *BOX), "marked", 0.5)])
    # Assert
    assert hashlib.sha256(form.read_bytes()).hexdigest() == before


@pytest.mark.parametrize("page", [0, 3])
def test_a_page_the_form_does_not_have_is_refused(form, page):
    # Arrange
    marks = []
    # Act
    # Assert
    with pytest.raises(IndexError, match="no page"):
        draw_reading(form, marks, page=page)
