"""Command-line interface for survey validation and tabulation."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="scitex-survey")
    commands = parser.add_subparsers(dest="command", required=True)
    validation = commands.add_parser(
        "validate", help="Print validation issues as JSON. Exit 1 if any are found."
    )
    summary = commands.add_parser("summarize", help="Print a question summary as JSON.")
    for command in (validation, summary):
        command.add_argument("schema", type=Path, help="Survey schema file")
        if command is summary:
            command.add_argument("question_id", help="Question to summarize")
        inputs = command.add_mutually_exclusive_group(required=True)
        inputs.add_argument("--csv", type=Path, help="CSV response file")
        inputs.add_argument("--pdf", type=Path, help="PDF response form")
        command.add_argument(
            "--response-id", help="Response identifier required for PDF"
        )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the survey CLI and return its exit status."""
    parser = _parser()
    args = parser.parse_args(argv)
    if args.pdf is not None:
        if args.response_id is None or not args.response_id.strip():
            parser.error("--pdf requires a nonempty --response-id")
        if args.pdf.suffix.lower() != ".pdf":
            parser.error("--pdf requires a .pdf file")
    else:
        if args.response_id is not None:
            parser.error("--response-id can only be used with --pdf")
        if args.csv.suffix.lower() != ".csv":
            parser.error("--csv requires a .csv file")

    from . import load_schema, read_csv, read_pdf, summarize, validate

    status = 0
    try:
        schema = load_schema(args.schema)
        if args.pdf is None:
            responses = read_csv(args.csv, schema)
        else:
            responses = (read_pdf(args.pdf, schema, response_id=args.response_id),)

        if args.command == "validate":
            issues = validate(schema, responses)
            result = {"ok": not issues, "issues": [asdict(issue) for issue in issues]}
            status = int(bool(issues))
        else:
            result = summarize(schema, responses, args.question_id)
    except (csv.Error, ImportError, KeyError, OSError, TypeError, ValueError) as error:
        print(f"scitex-survey: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
