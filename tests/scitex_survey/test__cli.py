"""Exercise the survey commands with their public file formats."""

import json

import pytest

from scitex_survey._cli import main


@pytest.fixture
def schema_path(tmp_path):
    path = tmp_path / "survey.yaml"
    path.write_text(
        """
id: sample
version: "1"
questions:
  - id: opinion
    kind: single
    choices:
      - code: approved
        label: 承認
        region: [1, 10, 10, 20, 20]
""",
        encoding="utf-8",
    )
    return path


def test_csv_summary_uses_unicode_json(schema_path, tmp_path, capsys):
    responses = tmp_path / "responses.csv"
    responses.write_text("response_id,opinion\nr1,approved\n", encoding="utf-8")

    status = main(["summarize", str(schema_path), "opinion", "--csv", str(responses)])

    output = capsys.readouterr()
    payload = json.loads(output.out)
    assert status == 0
    assert output.err == ""
    assert payload["question_id"] == "opinion"
    assert payload["denominator"] == 1
    assert "承認" in output.out


def test_validation_reports_findings_as_json(schema_path, tmp_path, capsys):
    responses = tmp_path / "responses.csv"
    responses.write_text("response_id,opinion\nr1,unknown\n", encoding="utf-8")

    status = main(["validate", str(schema_path), "--csv", str(responses)])

    output = capsys.readouterr()
    payload = json.loads(output.out)
    assert status == 1
    assert output.err == ""
    assert payload["ok"] is False
    assert len(payload["issues"]) == 1


def test_pdf_summary_uses_the_explicit_response_id(schema_path, tmp_path, capsys):
    pymupdf = pytest.importorskip("pymupdf")
    pytest.importorskip("numpy")
    path = tmp_path / "response.pdf"
    with pymupdf.open() as document:
        page = document.new_page(width=100, height=100)
        page.draw_rect(pymupdf.Rect(10, 80, 20, 90), fill=(0, 0, 0))
        document.save(path)

    status = main(
        [
            "summarize",
            str(schema_path),
            "opinion",
            "--pdf",
            str(path),
            "--response-id",
            "r1",
        ]
    )

    assert status == 0
    assert json.loads(capsys.readouterr().out)["denominator"] == 1


def test_corrupt_pdf_returns_a_read_error(schema_path, tmp_path, capsys):
    pytest.importorskip("pymupdf")
    pytest.importorskip("numpy")
    path = tmp_path / "response.pdf"
    path.write_bytes(b"This is not a valid PDF.")

    status = main(
        ["validate", str(schema_path), "--pdf", str(path), "--response-id", "r1"]
    )

    output = capsys.readouterr()
    assert status == 1
    assert output.out == ""
    assert "Could not read PDF" in output.err


@pytest.mark.parametrize(
    ("arguments", "diagnostic"),
    [
        (["--pdf", "form.pdf"], "--pdf requires a nonempty --response-id"),
        (["--csv", "form.pdf"], "--csv requires a .csv file"),
        (["--csv", "responses.csv", "--response-id", "r1"], "--response-id can only"),
        (["--csv", "responses.csv", "--pdf", "form.pdf"], "not allowed"),
    ],
)
def test_rejects_ambiguous_response_input(arguments, diagnostic, capsys):
    with pytest.raises(SystemExit) as error:
        main(["validate", "schema.yaml", *arguments])

    output = capsys.readouterr()
    assert error.value.code == 2
    assert output.out == ""
    assert diagnostic in output.err
