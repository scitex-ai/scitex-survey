"""Generate the example's fixed-layout PDF with one light checkbox mark."""

from pathlib import Path

import pymupdf

from scitex_survey import load_schema

EXAMPLE = Path(__file__).resolve().parent


def main() -> None:
    """Regenerate the marked form from the example schema."""
    schema = load_schema(EXAMPLE / "schema.yaml")
    with pymupdf.open() as document:
        page = document.new_page(width=340, height=170)
        page.insert_text((28, 30), "Synthetic workshop survey", fontsize=16)
        page.insert_text((28, 52), "Which session would you prefer?", fontsize=11)
        for choice in schema.question("session").choices:
            if choice.region is None:
                raise ValueError(f"Missing PDF region for {choice.code}")
            _, *coords = choice.region
            box = pymupdf.Rect(coords) * page.transformation_matrix
            page.draw_rect(box, width=0.75)
            page.insert_text((box.x1 + 12, box.y1 - 6), choice.label, fontsize=11)
            if choice.code == "morning":
                page.draw_polyline(
                    [
                        (box.x0 + 5, box.y0 + 10),
                        (box.x0 + 8.5, box.y0 + 13.5),
                        (box.x0 + 15, box.y0 + 5.5),
                    ],
                    width=2.5,
                )
        page.insert_text((28, 151), "Demonstration data", fontsize=9)
        document.save(EXAMPLE / "marked_response.pdf", no_new_id=True)


if __name__ == "__main__":
    main()
