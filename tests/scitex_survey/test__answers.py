"""An answer given with a light mark is never lost without a word."""

import pytest

pymupdf = pytest.importorskip("pymupdf")

from scitex_survey import load_schema, read_pdf  # noqa: E402

SCHEMA = """id: form
version: "1"
{reading}questions:
  - id: plan
    kind: {kind}
    choices:
      - {{code: up, label: up, region: [1, 80, 700, 102, 722]}}
      - {{code: same, label: same, region: [1, 80, 660, 102, 682]}}
      - {{code: down, label: down, region: [1, 80, 620, 102, 642]}}
"""
TOPS = {"up": 120, "same": 160, "down": 200}  # from the top of an 842 pt page


def _read(tmp_path, draw, *, kind="single", reading=""):
    schema = tmp_path / "schema.yaml"
    schema.write_text(SCHEMA.format(kind=kind, reading=reading), encoding="utf-8")
    form = tmp_path / "S01.pdf"
    with pymupdf.open() as document:
        page = document.new_page(width=595, height=842)
        for top in TOPS.values():
            page.draw_rect((80, top, 102, top + 22), width=0.8)
        draw(page)
        document.save(form)
    return read_pdf(form, load_schema(schema), response_id="S01")


def _tick(page, choice, width=1.0):
    top = TOPS[choice]
    page.draw_polyline([(85, top + 11), (89, top + 16), (97, top + 5)], width=width)


def _fill(page, choice):
    top = TOPS[choice]
    page.draw_rect((83, top + 3, 99, top + 19), fill=(0, 0, 0))


@pytest.mark.parametrize("kind", ["single", "multiple"])
def test_a_tick_too_light_for_a_filled_box_goes_to_a_person(tmp_path, kind):
    response = _read(tmp_path, lambda page: _tick(page, "same"), kind=kind)
    states = {box.choice_code: box.state for box in response.observations["plan"]}
    ink = {box.choice_code: box.ink_fraction for box in response.observations["plan"]}
    assert 0.02 < ink["same"] < 0.10  # what used to be "blank"
    assert response.answers == {} and response.unresolved == {"plan"}
    assert states == {"up": "blank", "same": "ambiguous", "down": "blank"}


def test_with_the_thresholds_of_ticks_it_is_simply_read(tmp_path):
    reading = "reading: {blank_threshold: 0.012, marked_threshold: 0.03}\n"
    response = _read(tmp_path, lambda page: _tick(page, "same"), reading=reading)
    assert response.answers == {"plan": ("same",)} and not response.unresolved


def test_an_unanswered_question_stays_unanswered(tmp_path):
    response = _read(tmp_path, lambda page: None)
    assert response.answers == {} and not response.unresolved


def test_a_speck_is_no_answer(tmp_path):
    response = _read(tmp_path, lambda page: page.draw_circle((91, 171), 0.8, fill=(0, 0, 0)))
    assert response.answers == {} and not response.unresolved


def test_ink_that_is_in_every_box_is_no_answer(tmp_path):
    def printed(page):
        for top in TOPS.values():
            page.insert_text((88, top + 14), "8", fontsize=9)

    response = _read(tmp_path, printed)
    ink = [box.ink_fraction for box in response.observations["plan"]]
    assert all(0.02 < fraction < 0.10 for fraction in ink)
    assert response.answers == {} and not response.unresolved


def test_a_filled_box_is_read_beside_a_light_stroke_as_before(tmp_path):
    def both(page):
        _fill(page, "up")
        _tick(page, "down")

    response = _read(tmp_path, both)
    assert response.answers == {"plan": ("up",)} and not response.unresolved
