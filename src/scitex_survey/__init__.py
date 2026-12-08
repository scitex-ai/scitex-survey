"""Survey intake, review and traceable tabulation."""

from importlib.metadata import PackageNotFoundError, version

from scitex_survey._answers import (
    Correction,
    MarkObservation,
    Response,
    Source,
    correct,
    read_csv,
    read_pdf,
)
from scitex_survey._review import Issue, summarize, validate
from scitex_survey._schema import Choice, Question, Schema, load_schema

try:
    __version__ = version("scitex-survey")
except PackageNotFoundError:
    __version__ = "0+unknown"

__all__ = [
    "Choice",
    "Correction",
    "Issue",
    "MarkObservation",
    "Question",
    "Response",
    "Schema",
    "Source",
    "correct",
    "load_schema",
    "read_csv",
    "read_pdf",
    "summarize",
    "validate",
]
