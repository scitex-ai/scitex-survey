"""Read black, red and green pen marks from real scanned test sheets.

The fixtures under ``fixtures/scans`` are 144 DPI crops of the Q1-Q4
checkbox block from blank-form test sheets that were filled in by hand and
scanned on a ScanSnap (A4). They hold no names or other personal data.
``schema.yaml`` there holds the sheet's regions, shifted into the crop.
"""

from pathlib import Path

import numpy as np
import pymupdf
import pytest

from scitex_survey import correct, load_schema, read_pdf, summarize, validate
from scitex_survey._omr import read_marks

SCANS = Path(__file__).parent / "fixtures" / "scans"
# Thresholds the sheet's application uses for these hand-drawn ticks.
THRESHOLDS = {"blank_threshold": 0.012, "marked_threshold": 0.03}
# Answers checked by eye on the original scans.
TRUTH = {
    "black_pen": {
        "store": ("drugstore",),
        "frequency": ("daily",),
        "transport": ("car", "transit"),
        "satisfaction": ("dissatisfied",),
    },
    "red_pen": {
        "store": ("convenience",),
        "frequency": ("weekly",),
        "transport": ("walk_bike",),
        "satisfaction": ("rather_dissatisfied",),
    },
    "green_pen": {
        "store": ("supermarket",),
        "frequency": ("daily",),
        "transport": ("delivery",),
        "satisfaction": ("dissatisfied",),
    },
}


@pytest.fixture(scope="module")
def schema():
    return load_schema(SCANS / "schema.yaml")


def _scan_pdf(name: str, directory: Path) -> Path:
    """Place a scan crop on a page of the crop's size, as a scanner PDF does."""
    path = directory / f"{name}.pdf"
    with pymupdf.open() as document:
        page = document.new_page(width=282, height=430)
        page.insert_image(page.rect, filename=str(SCANS / f"{name}.png"))
        document.save(path)
    return path


def _regions(schema) -> dict[str, tuple]:
    return {
        f"{question.id}:{choice.code}": choice.region
        for question in schema.questions
        for choice in question.choices
    }


def _grayscale_fractions(path: Path, regions: dict[str, tuple]) -> dict[str, float]:
    """Dark-pixel fractions by the earlier grayscale-only rule."""
    fractions = {}
    with pymupdf.open(path) as document:
        page = document[0]
        for key, (_, *rect) in regions.items():
            clip = pymupdf.Rect(rect) * page.transformation_matrix
            clip += (
                clip.width / 8,
                clip.height / 8,
                -clip.width / 8,
                -clip.height / 8,
            )
            pixmap = page.get_pixmap(
                dpi=144, clip=clip, colorspace=pymupdf.csGRAY, alpha=False
            )
            pixels = np.frombuffer(pixmap.samples, dtype=np.uint8)
            fractions[key] = float(np.mean(pixels < 128))
    return fractions


@pytest.mark.parametrize("name", ["red_pen", "green_pen"])
def test_coloured_pen_ticks_read_as_marks(name, schema, tmp_path):
    # Arrange
    path = _scan_pdf(name, tmp_path)
    expected = {
        f"{question}:{code}"
        for question, codes in TRUTH[name].items()
        for code in codes
    }

    # Act
    marks = read_marks(path, _regions(schema), **THRESHOLDS)

    # Assert
    assert {key for key, mark in marks.items() if mark.state == "marked"} == expected
    assert {key for key, mark in marks.items() if mark.state != "marked"} == (
        marks.keys() - expected
    )
    assert all(marks[key].color_only for key in expected)


@pytest.mark.parametrize("name", ["red_pen", "green_pen"])
def test_coloured_pen_ticks_were_blank_under_grayscale(name, schema, tmp_path):
    # Arrange
    path = _scan_pdf(name, tmp_path)

    # Act
    gray = _grayscale_fractions(path, _regions(schema))

    # Assert
    assert max(gray.values()) <= THRESHOLDS["blank_threshold"]


def test_black_pen_reading_is_unchanged(schema, tmp_path):
    # Arrange
    path = _scan_pdf("black_pen", tmp_path)
    regions = _regions(schema)

    # Act
    marks = read_marks(path, regions, **THRESHOLDS)

    # Assert
    assert {key: mark.ink_fraction for key, mark in marks.items()} == (
        _grayscale_fractions(path, regions)
    )
    assert not any(mark.color_only for mark in marks.values())


@pytest.mark.parametrize("name", ["black_pen", "red_pen", "green_pen"])
def test_read_pdf_returns_the_answers_on_the_sheet(name, schema, tmp_path):
    # Arrange
    path = _scan_pdf(name, tmp_path)

    # Act
    response = read_pdf(path, schema, response_id=name, **THRESHOLDS)

    # Assert
    assert response.answers == TRUTH[name]


def test_coloured_marks_need_review_before_tabulation(schema, tmp_path):
    # Arrange
    path = _scan_pdf("red_pen", tmp_path)

    # Act
    response = read_pdf(path, schema, response_id="red", **THRESHOLDS)
    issues = validate(schema, [response])
    summary = summarize(schema, [response], "store")

    # Assert
    assert {(issue.question_id, issue.code) for issue in issues} == {
        ("store", "color_ink"),
        ("frequency", "color_ink"),
        ("transport", "color_ink"),
        ("satisfaction", "color_ink"),
    }
    assert (summary["denominator"], summary["excluded"]) == (0, {"color_ink": 1})


def test_confirmed_coloured_mark_is_tabulated(schema, tmp_path):
    # Arrange
    path = _scan_pdf("green_pen", tmp_path)
    response = read_pdf(path, schema, response_id="green", **THRESHOLDS)

    # Act
    confirmed = correct(
        response,
        "store",
        "supermarket",
        reviewer="person",
        reason="Green tick checked on the original",
    )
    summary = summarize(schema, [confirmed], "store")

    # Assert
    assert (summary["denominator"], summary["options"][0]["count"]) == (1, 1)
    assert "store" not in confirmed.color_marked


def test_black_pen_sheet_has_no_colour_flags(schema, tmp_path):
    # Arrange
    path = _scan_pdf("black_pen", tmp_path)

    # Act
    response = read_pdf(path, schema, response_id="black", **THRESHOLDS)
    issues = validate(schema, [response])

    # Assert
    assert {(issue.question_id, issue.code) for issue in issues} == {
        ("transport", "multiple_marks")
    }


@pytest.mark.parametrize(
    ("fill", "color_only"),
    [
        ((0, 0, 0), False),
        # Dark red is already dark in grayscale, so nothing depends on colour.
        ((0.55, 0.0, 0.0), False),
        # Mean ink colours of the scanned red and green ticks.
        ((231 / 255, 101 / 255, 132 / 255), True),
        ((93 / 255, 167 / 255, 140 / 255), True),
    ],
)
def test_solid_ink_of_any_colour_is_marked(tmp_path, fill, color_only):
    # Arrange
    path = tmp_path / "solid.pdf"
    with pymupdf.open() as document:
        page = document.new_page(width=120, height=120)
        page.draw_rect(pymupdf.Rect(20, 20, 60, 60), fill=fill, color=None)
        document.save(path)

    # Act
    marks = read_marks(path, {"box": (1, 20, 60, 60, 100)})

    # Assert
    assert (marks["box"].state, marks["box"].color_only) == ("marked", color_only)
