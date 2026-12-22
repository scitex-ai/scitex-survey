"""The wording of a question and the reading thresholds of a form, kept in its schema."""

import pytest

from scitex_survey import load_schema, read_pdf

FORM = """
id: sample
version: "1"
{reading}
questions:
  - id: opinion
    kind: single
    {text}
    choices:
      - code: approved
        label: 承認
        region: [1, 38, 38, 70, 62]
"""


def _schema(folder, reading="", text=""):
    path = folder / "survey.yaml"
    path.write_text(FORM.format(reading=reading, text=text), encoding="utf-8")
    return load_schema(path)


@pytest.fixture
def ticked(tmp_path):
    """One stroke through the box: about an eighth of its inside, ambiguous for the defaults."""
    pymupdf = pytest.importorskip("pymupdf")
    path = tmp_path / "ticked.pdf"
    with pymupdf.open() as document:
        page = document.new_page(width=100, height=100)
        page.draw_line((52, 39), (52, 61), color=(0, 0, 0), width=4)
        document.save(path)
    return path


def test_a_question_carries_its_wording(tmp_path):
    # Arrange
    schema = _schema(tmp_path, text="text: 今の景気をどう感じますか。")
    # Act
    text = schema.question("opinion").text
    # Assert
    assert text == "今の景気をどう感じますか。"


def test_a_schema_without_the_new_fields_reads_as_before(tmp_path):
    # Arrange
    schema = _schema(tmp_path)
    # Act
    new = (
        schema.question("opinion").text,
        schema.blank_threshold,
        schema.marked_threshold,
    )
    # Assert
    assert new == (None, None, None)


def test_an_empty_wording_is_refused(tmp_path):
    # Arrange
    empty = 'text: "  "'
    # Act
    # Assert
    with pytest.raises(ValueError, match="opinion text"):
        _schema(tmp_path, text=empty)


@pytest.mark.parametrize(
    "reading",
    [
        "{blank_threshold: 0.3, marked_threshold: 0.2}",
        "{blank_threshold: 0.1}",
        "{blank_threshold: 0.1, marked_threshold: 1.5}",
        "{blank_threshold: false, marked_threshold: 0.2}",
    ],
)
def test_thresholds_that_make_no_sense_are_refused(tmp_path, reading):
    # Arrange
    line = f"reading: {reading}"
    # Act
    # Assert
    with pytest.raises(ValueError, match="blank_threshold < marked_threshold"):
        _schema(tmp_path, reading=line)


@pytest.mark.parametrize(
    ("reading", "arguments", "state"),
    [
        ("", {}, "ambiguous"),
        (
            "reading: {blank_threshold: 0.012, marked_threshold: 0.03}",
            {},
            "marked",
        ),
        (
            "reading: {blank_threshold: 0.012, marked_threshold: 0.03}",
            {"blank_threshold": 0.5, "marked_threshold": 0.6},
            "blank",
        ),
    ],
    ids=["defaults", "from-the-schema", "an-argument-goes-first"],
)
def test_a_form_is_read_with_its_own_thresholds(
    tmp_path, ticked, reading, arguments, state
):
    # Arrange
    schema = _schema(tmp_path, reading=reading)
    # Act
    response = read_pdf(ticked, schema, response_id="r1", **arguments)
    # Assert
    assert [mark.state for mark in response.observations["opinion"]] == [state]
