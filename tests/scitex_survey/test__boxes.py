"""Read real distorted scans of a form with printed boxes."""

import io
import math
from pathlib import Path

import pymupdf
import pytest

from scitex_survey import load_schema, read_pdf, validate
from scitex_survey._omr import read_marks

CODES = ["a", "b", "c"]
TOPS = {"wage": [120, 163, 206], "drivers": [340, 383, 426]}
SCHEMA = """
id: boxes
version: '1'
READINGquestions:
""" + "".join(
    f"- id: {question}\n  kind: {kind}\n  required: {required}\n  choices:\n"
    + "".join(
        f"  - {{code: {code}, label: {code}, region: [1, 55, {842 - top - 22}, 77, {842 - top}]}}\n"
        for code, top in zip(CODES, TOPS[question])
    )
    for question, kind, required in (
        ("wage", "single", "true"),
        ("drivers", "multiple", "false"),
    )
)


@pytest.fixture
def schema(tmp_path: Path):
    path = tmp_path / "schema.yaml"
    path.write_text(SCHEMA.replace("READING", "reading: {boxes: printed}\n"), encoding="utf-8")
    return load_schema(path)


@pytest.fixture
def scan(tmp_path: Path):
    """``scan(turn=, right=, down=, size=, boxes=, marks=)``: a picture of the filled form, as a PDF."""

    def make(turn=0.0, right=0.0, down=0.0, size=1.0, boxes=True, marks="cross") -> Path:
        with pymupdf.open() as form:
            page = form.new_page(width=595, height=842)
            page.insert_text((55, 90), "1. Wages next year", fontsize=12)
            for question, tops in TOPS.items():
                for code, top in zip(CODES, tops):
                    box = pymupdf.Rect(55, top, 77, top + 22)
                    if boxes:
                        page.draw_rect(box, width=1)
                    page.insert_text((90, top + 15), f"answer {code}", fontsize=11)
                    if (question, code) in (("wage", "b"), ("drivers", "a"), ("drivers", "c")):
                        _mark(page, box, marks)
            picture = page.get_pixmap(dpi=200).tobytes("jpeg", jpg_quality=80)
        path = tmp_path / "scan.pdf"
        with pymupdf.open() as document:
            page = document.new_page(width=595, height=842)
            turned = math.radians(turn)
            wide, high = 595 * size, 842 * size
            bound = (
                wide * math.cos(turned) + high * abs(math.sin(turned)),
                high * math.cos(turned) + wide * abs(math.sin(turned)),
            )
            pixels = pymupdf.Pixmap(io.BytesIO(picture))
            middle = (297.5 + right * 72 / 25.4, 421 + down * 72 / 25.4)
            _paste(page, pixels, middle, bound, turn, (wide, high))
            document.save(path)
        return path

    return make


def _mark(page, box, how):
    if how == "cross":
        page.draw_line(box.tl, box.br, width=3)
        page.draw_line(box.tr, box.bl, width=3)
    elif how == "filled":
        page.draw_rect(box, fill=(0, 0, 0))
    else:  # a scribble far over the edges
        for step in range(0, 30, 4):
            page.draw_line((box.x0 - 6, box.y0 - 4 + step), (box.x1 + 6, box.y0 + step), width=2)


def _paste(page, pixels, middle, bound, turn, size):
    """Put the picture on the page, turned about its middle: as a scanner does."""
    from PIL import Image

    image = Image.frombytes("RGB", (pixels.width, pixels.height), pixels.samples)
    image = image.rotate(turn, Image.BICUBIC, expand=True, fillcolor="white")
    data = io.BytesIO()
    image.save(data, "PNG")
    across = size[0] * image.width / pixels.width
    down = size[1] * image.height / pixels.height
    page.draw_rect(page.rect, color=None, fill=(1, 1, 1))
    rect = pymupdf.Rect(
        middle[0] - across / 2, middle[1] - down / 2, middle[0] + across / 2, middle[1] + down / 2
    )
    page.insert_image(rect, stream=data.getvalue())


ANSWERS = {"wage": ("b",), "drivers": ("a", "c")}
HOW = [
    {},
    {"turn": 1.0},
    {"turn": -2.0},
    {"right": 3.0, "down": 3.0},
    {"down": -5.0},
    {"size": 0.97},
    {"size": 1.03},
    {"turn": 0.8, "right": -2.0, "down": 1.5, "size": 0.98},
]


@pytest.mark.parametrize("how", HOW)
@pytest.mark.parametrize("marks", ["cross", "filled"])
def test_a_scan_out_of_place_is_read_like_the_form(schema, scan, how, marks):
    # Act
    response = read_pdf(scan(marks=marks, **how), schema, response_id="S01")

    # Assert
    assert (response.answers, response.unresolved) == (ANSWERS, frozenset())


@pytest.mark.parametrize("how", HOW)
def test_a_scribble_over_the_edges_is_read_right_or_asked_about(schema, scan, how):
    """It can hide its box; on a page turned by 2 degrees as well, a person is asked."""
    # Act
    response = read_pdf(scan(marks="scribble", **how), schema, response_id="S01")

    # Assert
    read = {key: value for key, value in response.answers.items() if key not in response.unresolved}
    assert all(ANSWERS[key] == value for key, value in read.items()) and (
        read.keys() | response.unresolved == ANSWERS.keys()
    )


def test_the_place_a_mark_was_measured_is_the_place_on_the_scan(schema, scan):
    # Act
    response = read_pdf(scan(right=3.0, down=3.0), schema, response_id="S01")

    # Assert
    moved = response.observations["wage"][0].region
    assert moved[1:] == pytest.approx((63.5, 691.5, 85.5, 713.5), abs=1.0)


def test_a_page_without_its_boxes_is_never_read_as_blank(schema, scan):
    # Act
    response = read_pdf(scan(boxes=False), schema, response_id="S01")

    # Assert
    assert {issue.question_id for issue in validate(schema, [response])} == {"wage", "drivers"}


@pytest.mark.parametrize("down", [-15.2, -11.0, 8.0, 11.0, 13.0, 15.2])
def test_a_page_too_far_away_goes_to_a_person(schema, scan, down):
    """15.2 mm is exactly one answer: the boxes of the next answers stand where these should be."""
    # Act
    response = read_pdf(scan(down=down), schema, response_id="S01")

    # Assert
    assert response.unresolved == {"wage", "drivers"}


def test_a_form_that_does_not_say_it_has_boxes_is_read_as_before(tmp_path, scan):
    # Arrange
    path = tmp_path / "old.yaml"
    path.write_text(SCHEMA.replace("READING", ""), encoding="utf-8")

    # Act
    response = read_pdf(scan(boxes=False), load_schema(path), response_id="S01")

    # Assert
    assert response.answers == ANSWERS


def test_marks_carry_no_place_unless_boxes_are_looked_for(scan):
    # Act
    marks = read_marks(scan(), {"x": (1, 55, 657, 77, 679)})

    # Assert
    assert marks["x"].region is None


@pytest.mark.parametrize("boxes", ["none", "true", "1"])
def test_another_word_for_boxes_is_refused(tmp_path, boxes):
    # Arrange
    path = tmp_path / "wrong.yaml"
    path.write_text(SCHEMA.replace("READING", f"reading: {{boxes: {boxes}}}\n"), encoding="utf-8")

    # Act / Assert
    with pytest.raises(ValueError, match="printed"):
        load_schema(path)
