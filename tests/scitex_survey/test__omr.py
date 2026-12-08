"""Exercise mark detection with real generated PDFs."""

from pathlib import Path

import pymupdf
import pytest

from scitex_survey._omr import Mark, read_marks


@pytest.fixture
def marked_pdf(tmp_path: Path) -> Path:
    """Create two off-centre pages, including outlined checkbox regions."""
    path = tmp_path / "marked.pdf"
    with pymupdf.open() as document:
        first = document.new_page(width=260, height=180)
        first.draw_rect(pymupdf.Rect(38, 18, 70, 42), fill=(0, 0, 0))
        first.draw_rect(pymupdf.Rect(38, 138, 70, 162), width=1.5)

        second = document.new_page(width=280, height=210)
        second.draw_rect(pymupdf.Rect(168, 132, 200, 156), width=1.5)
        second.draw_line((182, 133), (182, 155), color=(0, 0, 0), width=4)
        document.save(path)
    return path


def test_read_marks_locates_regions_on_each_page(marked_pdf: Path) -> None:
    # Arrange
    regions = {
        "opt-in": (1, 38, 138, 70, 162),
        "氏名 checkbox": (1, 38, 18, 70, 42),
        "partial / 第二頁": (2, 168, 54, 200, 78),
    }

    # Act
    marks = read_marks(marked_pdf, regions)

    # Assert
    assert {key: mark.state for key, mark in marks.items()} == {
        "opt-in": "marked",
        "氏名 checkbox": "blank",
        "partial / 第二頁": "ambiguous",
    }


def test_read_marks_excludes_printed_checkbox_outline(marked_pdf: Path) -> None:
    # Arrange
    regions = {"outlined": (1, 38, 18, 70, 42)}

    # Act
    marks = read_marks(marked_pdf, regions)

    # Assert
    assert marks["outlined"] == Mark(state="blank", ink_fraction=0.0)


def test_read_marks_honors_configured_marked_threshold(marked_pdf: Path) -> None:
    # Arrange
    regions = {"partial": (2, 168, 54, 200, 78)}

    # Act
    marks = read_marks(marked_pdf, regions, blank_threshold=0.05, marked_threshold=0.15)

    # Assert
    assert marks["partial"].state == "marked"


def test_read_marks_maps_coordinates_inside_cropbox(tmp_path: Path) -> None:
    # Arrange
    path = tmp_path / "cropped.pdf"
    with pymupdf.open() as document:
        page = document.new_page(width=240, height=160)
        page.draw_rect(pymupdf.Rect(70, 110, 100, 130), fill=(0, 0, 0))
        page.set_cropbox(pymupdf.Rect(30, 20, 220, 140))
        document.save(path)

    # Act
    marks = read_marks(path, {"cropped": (1, 70, 30, 100, 50)})

    # Assert
    assert marks["cropped"] == Mark(state="marked", ink_fraction=1.0)


def test_read_marks_rejects_rotated_pdf_pages(tmp_path: Path) -> None:
    # Arrange
    path = tmp_path / "rotated.pdf"
    with pymupdf.open() as document:
        document.new_page(width=240, height=160).set_rotation(90)
        document.save(path)

    # Act / Assert
    with pytest.raises(ValueError, match="rotated page 1"):
        read_marks(path, {"rotated": (1, 20, 30, 70, 60)})


@pytest.mark.parametrize(
    ("region", "error"),
    [
        ((0, 1, 1, 10, 10), "one-based page number"),
        ((3, 1, 1, 10, 10), "one-based page number"),
        ((1, 10, 1, 1, 10), "positive width and height"),
        ((1, 1, 1, 10, float("inf")), "finite numbers"),
        ((1, 245, 1, 275, 10), "outside the visible page"),
    ],
)
def test_read_marks_rejects_invalid_regions(
    marked_pdf: Path, region: tuple[int, float, float, float, float], error: str
) -> None:
    # Arrange
    regions = {"invalid": region}

    # Act / Assert
    with pytest.raises(ValueError, match=error):
        read_marks(marked_pdf, regions)
