"""Tabulate a synthetic response set before and after a documented review."""

import json
from dataclasses import asdict
from pathlib import Path

from scitex_survey import correct, load_schema, read_csv, read_pdf, summarize, validate

QUESTION_ID = "session"


def main() -> None:
    """Save the validation issues, reviewer decision, and summary as JSON."""
    schema = load_schema("schema.yaml")
    csv_responses = read_csv("responses.csv", schema)
    pdf_response = read_pdf("marked_response.pdf", schema, response_id="pdf-001")
    initial_responses = (*csv_responses, pdf_response)

    reviewed = correct(
        pdf_response,
        QUESTION_ID,
        "morning",
        reviewer="example-reviewer",
        reason="Visual inspection found a mark inside the Morning checkbox.",
    )
    reviewed_responses = (*csv_responses, reviewed)
    report = {
        "initial_issues": [
            asdict(issue) for issue in validate(schema, initial_responses)
        ],
        "corrections": [asdict(correction) for correction in reviewed.corrections],
        "remaining_issues": [
            asdict(issue) for issue in validate(schema, reviewed_responses)
        ],
        "summary": summarize(schema, reviewed_responses, QUESTION_ID),
    }
    output = Path("build/summary.json")
    output.parent.mkdir(exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
