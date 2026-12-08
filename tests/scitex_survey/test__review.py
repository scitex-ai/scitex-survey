"""Integration tests for validation and traceable survey tabulation."""

import pytest

from scitex_survey import correct, load_schema, read_csv, summarize, validate


@pytest.fixture
def schema(tmp_path):
    path = tmp_path / "form.yml"
    path.write_text(
        """
id: baseline
version: "1"
questions:
  - id: contact
    kind: single
    choices:
      - {code: "yes", label: Yes}
      - {code: "no", label: No}
  - id: method
    kind: multiple
    required: false
    enabled_if: {question: contact, equals: "yes"}
    choices:
      - {code: email, label: Email}
      - {code: phone, label: Phone}
""".replace("label: Yes", 'label: "Yes"').replace("label: No", 'label: "No"'),
        encoding="utf-8",
    )
    return load_schema(path)


def test_summary_uses_only_valid_applicable_responses(tmp_path, schema):
    # Arrange
    path = tmp_path / "responses.csv"
    path.write_text(
        "response_id,contact,method\nr1,yes,email|phone\nr2,no,\nr3,no,email\n"
        "r4,yes,unknown\nr5,yes,\nr6,yes|no,email\nr7,yes,email|email\n",
        encoding="utf-8",
    )
    responses = read_csv(path, schema)
    # Act
    result = summarize(schema, responses, "method")
    # Assert
    assert (
        result["denominator"],
        [option["share"] for option in result["options"]],
        result["excluded"],
    ) == (
        1,
        [1.0, 1.0],
        {
            "condition_unresolved": 1,
            "duplicate_choice": 1,
            "invalid_choice": 1,
            "missing": 1,
            "not_applicable": 1,
            "outside_branch": 1,
        },
    )


def test_optional_blank_does_not_require_review(tmp_path, schema):
    # Arrange
    path = tmp_path / "responses.csv"
    path.write_text("response_id,contact,method\nr1,yes,\n", encoding="utf-8")
    # Act
    issues = validate(schema, read_csv(path, schema))
    # Assert
    assert issues == ()


def test_correction_keeps_original_source_and_values(tmp_path, schema):
    # Arrange
    path = tmp_path / "responses.csv"
    path.write_text("response_id,contact,method\nr1,yes,email\n", encoding="utf-8")
    (original,) = read_csv(path, schema)
    # Act
    amended = correct(
        original, "method", "phone", reviewer="person", reason="Checked source"
    )
    result = summarize(schema, [amended], "method")
    # Assert
    assert (original.answers["method"], result["options"][1]["evidence"][0]) == (
        ("email",),
        {
            "response_id": "r1",
            "path": str(path),
            "sha256": original.source.sha256,
            "row": 2,
            "regions": (),
            "observations": [],
            "corrections": [
                {
                    "question_id": "method",
                    "before": ("email",),
                    "after": ("phone",),
                    "reviewer": "person",
                    "reason": "Checked source",
                }
            ],
        },
    )


def test_duplicate_response_ids_fail_before_tabulation(tmp_path, schema):
    # Arrange
    path = tmp_path / "responses.csv"
    path.write_text(
        "response_id,contact,method\nr1,yes,email\nr1,yes,phone\n", encoding="utf-8"
    )
    # Act / Assert
    with pytest.raises(ValueError, match="duplicate response_id"):
        read_csv(path, schema)
