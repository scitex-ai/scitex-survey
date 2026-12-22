"""Corrections people made survive a second reading of the same forms."""

import pytest

from scitex_survey import (
    Response,
    Source,
    carry_over,
    correct,
    load_schema,
    stale_reason,
)

FORM = """
id: shops
version: "{version}"
questions:
  - id: store
    kind: single
    {text}
    choices:
      - {{code: super, label: スーパー, region: [1, 10, 10, 20, 20]}}
      - {{code: conveni, label: {label}, region: [1, 30, 10, 40, 20]}}
{more}
"""


def _schema(folder, *, version="1", text="", label="コンビニ", more=""):
    path = folder / "schema.yaml"
    path.write_text(
        FORM.format(version=version, text=text, label=label, more=more),
        encoding="utf-8",
    )
    return load_schema(path)


def _read(name="S02", sha256="a" * 64):
    return Response(
        name,
        {"store": ("super", "conveni")},
        Source(f"{name}.pdf", sha256),
        unresolved=frozenset({"store"}),
    )


def _corrected(**kwargs):
    return correct(
        _read(**kwargs), "store", "conveni", reviewer="渡辺", reason="原票を確認"
    )


def test_a_correction_is_applied_to_the_new_reading(tmp_path):
    # Arrange
    schema = _schema(tmp_path)
    # Act
    (response,), _ = carry_over(
        [_corrected()], [_read()], earlier_schema=schema, schema=schema
    )
    # Assert
    assert response == _corrected()


def test_nothing_is_left_behind_when_all_applies(tmp_path):
    # Arrange
    schema = _schema(tmp_path)
    # Act
    _, left = carry_over(
        [_corrected()], [_read()], earlier_schema=schema, schema=schema
    )
    # Assert
    assert left == ()


@pytest.mark.parametrize(
    "change",
    [
        {"text": "text: ふだん使うお店はどこですか。"},
        {"version": "2"},
        {"more": "  - {id: age, kind: number}"},
    ],
    ids=["wording", "version", "another-question"],
)
def test_a_change_that_does_not_touch_the_answer_keeps_the_correction(tmp_path, change):
    # Arrange
    earlier = _schema(tmp_path)
    now = _schema(tmp_path, **change)
    # Act
    (response,), _ = carry_over(
        [_corrected()], [_read()], earlier_schema=earlier, schema=now
    )
    # Assert
    assert response.answers["store"] == ("conveni",)


@pytest.mark.parametrize(
    ("now_read", "change", "reason"),
    [
        ([], {}, "form_missing"),
        ([_read(sha256="b" * 64)], {}, "form_changed"),
        ([_read()], {"label": "ドラッグストア"}, "question_changed"),
    ],
    ids=["missing", "changed", "choice-renamed"],
)
def test_a_correction_that_no_longer_applies_is_returned_with_its_reason(
    tmp_path, now_read, change, reason
):
    # Arrange
    earlier = _schema(tmp_path)
    now = _schema(tmp_path, **change)
    # Act
    _, left = carry_over([_corrected()], now_read, earlier_schema=earlier, schema=now)
    # Assert
    assert [(item.response_id, item.reason) for item in left] == [("S02", reason)]


def test_an_answer_left_behind_still_needs_a_person(tmp_path):
    # Arrange
    schema = _schema(tmp_path)
    # Act
    (response,), _ = carry_over(
        [_corrected()], [_read(sha256="b" * 64)], earlier_schema=schema, schema=schema
    )
    # Assert
    assert response == _read(sha256="b" * 64)


def test_a_new_correction_is_not_overwritten(tmp_path):
    # Arrange
    schema = _schema(tmp_path)
    new = correct(_read(), "store", "super", reviewer="鈴木", reason="再確認")
    # Act
    (response,), _ = carry_over(
        [_corrected()], [new], earlier_schema=schema, schema=schema
    )
    # Assert
    assert response == new


def test_two_corrections_of_one_answer_keep_their_order(tmp_path):
    # Arrange
    schema = _schema(tmp_path)
    twice = correct(_corrected(), "store", "super", reviewer="鈴木", reason="再確認")
    # Act
    (response,), _ = carry_over(
        [twice], [_read()], earlier_schema=schema, schema=schema
    )
    # Assert
    assert response == twice


def test_a_question_that_was_removed_is_a_changed_question(tmp_path):
    # Arrange
    schema = _schema(tmp_path)
    # Act
    reason = stale_reason(
        "gone", earlier_sha256="a", sha256="a", earlier_schema=schema, schema=schema
    )
    # Assert
    assert reason == "question_changed"
