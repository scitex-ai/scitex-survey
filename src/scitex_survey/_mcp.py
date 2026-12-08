"""Optional, read-only survey MCP tools."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fastmcp import FastMCP

    from . import Response, Schema


def _scoped_file(base: Path, name: str, suffixes: tuple[str, ...]) -> Path:
    path = Path(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("Use a relative path within the survey workspace.")
    resolved = (base / path).resolve()
    if not resolved.is_relative_to(base):
        raise ValueError("File resolves outside the survey workspace.")
    if resolved.suffix.lower() not in suffixes:
        raise ValueError(f"Expected a file ending in {', '.join(suffixes)}.")
    if not resolved.is_file():
        raise ValueError("File does not exist in the survey workspace.")
    return resolved


def create_server(root: str | Path | None = None) -> FastMCP:
    """Register the survey tools with the supplied root or current directory."""
    from fastmcp import FastMCP

    from . import load_schema, read_csv, read_pdf, summarize, validate

    workspace = (Path(root) if root is not None else Path.cwd()).resolve()
    if not workspace.is_dir() or workspace == workspace.parent:
        raise ValueError(
            "Select a survey workspace directory below the filesystem root."
        )
    server = FastMCP("scitex-survey")

    def load_responses(
        schema_path: str,
        csv_path: str | None,
        pdf_path: str | None,
        response_id: str | None,
    ) -> tuple[Schema, tuple[Response, ...]]:
        if (csv_path is None) == (pdf_path is None):
            raise ValueError("Supply exactly one of csv_path and pdf_path.")
        schema_file = _scoped_file(workspace, schema_path, (".yaml", ".yml", ".json"))
        if csv_path is not None:
            if response_id is not None:
                raise ValueError("response_id can only be used with pdf_path.")
            schema = load_schema(schema_file)
            return schema, read_csv(
                _scoped_file(workspace, csv_path, (".csv",)), schema
            )
        if pdf_path is None or response_id is None or not response_id.strip():
            raise ValueError("pdf_path requires a nonempty response_id.")

        schema = load_schema(schema_file)
        response = read_pdf(
            _scoped_file(workspace, pdf_path, (".pdf",)),
            schema,
            response_id=response_id,
        )
        return schema, (response,)

    @server.tool()
    def scitex_survey_validate_responses(
        schema_path: str,
        csv_path: str | None = None,
        pdf_path: str | None = None,
        response_id: str | None = None,
    ) -> dict[str, Any]:
        """Validate survey responses using workspace-relative input files."""
        schema, responses = load_responses(schema_path, csv_path, pdf_path, response_id)
        issues = validate(schema, responses)
        return {"ok": not issues, "issues": [asdict(issue) for issue in issues]}

    @server.tool()
    def scitex_survey_summarize_responses(
        schema_path: str,
        question_id: str,
        csv_path: str | None = None,
        pdf_path: str | None = None,
        response_id: str | None = None,
    ) -> dict[str, Any]:
        """Summarize one survey question using workspace-relative input files."""
        schema, responses = load_responses(schema_path, csv_path, pdf_path, response_id)
        return summarize(schema, responses, question_id)

    return server


def main() -> None:
    """Run the optional survey MCP server over stdio."""
    create_server().run(transport="stdio")


if __name__ == "__main__":
    main()
