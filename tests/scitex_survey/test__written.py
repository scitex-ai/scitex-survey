"""Written answers: an empty place stays empty, and nothing read counts before a person confirmed it."""

import io

import pymupdf
import pytest

from scitex_survey import carry_over, correct, load_schema, read_csv, read_pdf, summarize, validate

BOXES = [(80, 700), (80, 660), (400, 700), (400, 300)]
PLACE = (80, 400, 380, 500)  # points from the bottom left, as in a schema
SCHEMA = """id: form
version: "1"
READINGquestions:
  - id: q1
    kind: multiple
    required: false
    choices:
""" + "".join(
    f"      - {{code: c{n}, label: c{n}, region: [1, {x}, {y}, {x + 14}, {y + 14}]}}\n"
    for n, (x, y) in enumerate(BOXES)
) + """  - id: remark
    kind: written
    text: Remarks
    region: [1, 80, 400, 380, 500]
"""


@pytest.fixture
def schema(tmp_path):
    def load(reading=""):
        path = tmp_path / "schema.yaml"
        path.write_text(SCHEMA.replace("READING", reading), encoding="utf-8")
        return load_schema(path)

    return load


@pytest.fixture
def form(tmp_path):
    """One sheet with four boxes and a framed place for writing; ``scanned`` makes a picture of it."""

    def make(text="", *, size=12, grey=0.0, at=(90, 440), scanned=None, name="S01"):
        path = tmp_path / f"{name}.pdf"
        with pymupdf.open() as document:
            page = document.new_page(width=595, height=842)
            for x, y in BOXES:
                page.draw_rect(pymupdf.Rect(x, 842 - y - 14, x + 14, 842 - y), width=1)
            x0, y0, x1, y1 = PLACE
            page.draw_rect(pymupdf.Rect(x0, 842 - y1, x1, 842 - y0), width=1)
            if text:
                page.insert_text((at[0], 842 - at[1]), text, fontsize=size, color=(grey,) * 3)
            document.save(path)
        if scanned is not None:
            _scan(path, **scanned)
        return path

    return make


def _scan(path, turn=0.0, down=0.0, size=1.0):
    Image = pytest.importorskip("PIL.Image")
    with pymupdf.open(path) as document:
        drawn = document[0].get_pixmap(dpi=200)
    image = Image.frombytes("RGB", (drawn.width, drawn.height), drawn.samples)
    move = (1 / size, 0, 0, 0, 1 / size, -down * 200 / 72)
    image = image.transform(image.size, Image.Transform.AFFINE, move, fillcolor="white")
    image = image.rotate(turn, Image.Resampling.BICUBIC, fillcolor="white")
    data = io.BytesIO()
    image.save(data, "JPEG", quality=85)
    with pymupdf.open() as document:
        page = document.new_page(width=595, height=842)
        page.insert_image(page.rect, stream=data.getvalue())
        document.save(path)


class Reader:
    """Stands where a model would; keeps the pictures it was given."""

    def __init__(self, says="wages went up"):
        self.says, self.seen = says, []

    def __call__(self, picture):
        self.seen.append(picture)
        return self.says


def _problems(schema, response):
    return {issue.question_id: issue.code for issue in validate(schema, [response])}


def test_an_empty_place_is_an_empty_answer_and_never_reaches_the_reader(schema, form):
    form_schema, reader = schema(), Reader("something made up")
    response = read_pdf(form(), form_schema, response_id="S01", read_writing=reader)
    assert reader.seen == [] and "remark" not in response.answers
    assert response.written["remark"].state == "blank" and _problems(form_schema, response) == {}


def test_what_was_read_waits_for_a_person(schema, form):
    form_schema, reader = schema(), Reader("  wages went up\n")
    response = read_pdf(form("wages went up"), form_schema, response_id="S01", read_writing=reader)
    assert response.answers["remark"] == ("wages went up",) and len(reader.seen) == 1
    assert _problems(form_schema, response) == {"remark": "needs_review"}
    confirmed = correct(response, "remark", ("wages went up | and prices",), reviewer="aki", reason="seen")
    assert confirmed.answers["remark"] == ("wages went up | and prices",) and _problems(form_schema, confirmed) == {}
    nothing = correct(response, "remark", (), reviewer="aki", reason="only a stain")
    assert _problems(form_schema, nothing) == {}


@pytest.mark.parametrize("reader", [None, Reader(""), Reader(" \n")])
def test_writing_that_was_not_read_is_never_an_empty_answer(schema, form, reader):
    form_schema = schema()
    response = read_pdf(form("wages"), form_schema, response_id="S01", read_writing=reader)
    assert "remark" not in response.answers and _problems(form_schema, response) == {"remark": "needs_review"}


@pytest.mark.parametrize("text, more", [("no", {}), ("-", {"size": 20}), ("wages", {"grey": 0.6}), ("ok", {"at": (350, 408), "size": 8})])
def test_short_and_faint_writing_is_seen(schema, form, text, more):
    assert read_pdf(form(text, **more), schema(), response_id="S01").written["remark"].state == "written"


def test_a_reader_that_fails_is_not_hidden(schema, form):
    def down(picture):
        raise ConnectionError("the model is not running")

    with pytest.raises(ConnectionError):
        read_pdf(form("wages"), schema(), response_id="S01", read_writing=down)


@pytest.mark.parametrize("scanned", [{"turn": 2.0}, {"turn": -1.5, "size": 0.98}, {"down": 11.0}, {"size": 0.97}])
def test_a_crooked_scan_gives_the_same_place_straight(schema, form, scanned):
    form_schema = schema("reading: {boxes: printed}\n")
    empty = read_pdf(form(scanned=scanned), form_schema, response_id="S01")
    assert empty.written["remark"].state == "blank"
    straight, crooked = Reader(), Reader()
    read_pdf(form("wages went up", size=24), form_schema, response_id="S01", read_writing=straight)
    read_pdf(form("wages went up", size=24, scanned=scanned), form_schema, response_id="S01", read_writing=crooked)
    here, there = (pymupdf.Pixmap(one.seen[0]) for one in (straight, crooked))
    assert (here.width, here.height) == (there.width, there.height)
    dark = [_dark(picture) for picture in (here, there)]
    assert all(abs(a - b) <= 8 for a, b in zip(*dark))  # the writing's own edges, within 3 pt


def _dark(picture):
    """Left, top, right, bottom of the writing in pixels, the frame left out."""
    import numpy as np

    seen = np.frombuffer(picture.samples, np.uint8).reshape(picture.height, picture.width, 3).min(axis=2)
    rows, columns = np.nonzero(seen[12:-12, 12:-12] < 128)
    return columns.min(), rows.min(), columns.max(), rows.max()


def test_a_place_that_cannot_be_told_goes_to_a_person_unread(schema, form):
    form_schema, reader = schema("reading: {boxes: printed}\n"), Reader()
    response = read_pdf(form(scanned={"down": 60.0}), form_schema, response_id="S01", read_writing=reader)
    assert response.written["remark"].state == "unplaced" and reader.seen == []
    assert _problems(form_schema, response)["remark"] == "needs_review"


def test_a_confirmed_answer_is_kept_when_the_forms_are_read_again(schema, form):
    form_schema, path = schema(), form("wages")
    first = correct(read_pdf(path, form_schema, response_id="S01", read_writing=Reader("wage")), "remark", ("wages",), reviewer="aki", reason="seen")
    again = read_pdf(path, form_schema, response_id="S01", read_writing=Reader("wagon"))
    (kept,), left = carry_over([first], [again], earlier_schema=form_schema, schema=form_schema)
    assert kept.answers["remark"] == ("wages",) and left == () and _problems(form_schema, kept) == {}


def test_the_choices_count_as_without_a_written_question(schema, form):
    form_schema = schema()
    response = read_pdf(form("wages"), form_schema, response_id="S01")
    assert summarize(form_schema, [response], "q1")["excluded"] == {"missing": 1}
    with pytest.raises(ValueError, match="Distributions"):
        summarize(form_schema, [response], "remark")


def test_a_table_holds_the_text_as_it_is(schema, tmp_path):
    path = tmp_path / "answers.csv"
    path.write_text("response_id,q1,remark\nA,c1|c2,up | down\nB,,\n", encoding="utf-8")
    first, second = read_csv(path, schema())
    assert first.answers == {"q1": ("c1", "c2"), "remark": ("up | down",)} and second.answers["remark"] == ()


@pytest.mark.parametrize("question", [
    "{id: q, kind: written, choices: [{code: a, label: a}]}", "{id: q, kind: number, region: [1, 0, 0, 90, 90]}", "{id: q, kind: written, region: [0, 0, 0, 90, 90]}"])
def test_a_definition_that_makes_no_sense_is_refused(tmp_path, question):
    path = tmp_path / "schema.yaml"
    path.write_text(f"id: f\nversion: '1'\nquestions:\n  - {question}\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_schema(path)


def test_a_place_too_small_for_writing_is_refused(tmp_path, form):
    path = tmp_path / "small.yaml"
    path.write_text("id: f\nversion: '1'\nquestions:\n  - {id: q, kind: written, region: [1, 80, 400, 380, 412]}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="too small"):
        read_pdf(form(), load_schema(path), response_id="S01")
