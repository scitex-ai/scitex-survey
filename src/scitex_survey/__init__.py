"""Survey intake, review and traceable tabulation."""

from importlib.metadata import PackageNotFoundError, version

from scitex_survey._answers import (
    Correction,
    MarkObservation,
    Response,
    Source,
    WrittenObservation,
    correct,
    read_csv,
    read_pdf,
)
from scitex_survey._carry import LeftBehind, carry_over, stale_reason
from scitex_survey._review import Issue, summarize, validate
from scitex_survey._schema import Choice, Question, Schema, load_schema
from scitex_survey._trace import draw_reading

try:
    __version__ = version("scitex-survey")
except PackageNotFoundError:
    __version__ = "0+unknown"

__all__ = [
    "Choice",
    "Correction",
    "Issue",
    "LeftBehind",
    "MarkObservation",
    "Question",
    "Response",
    "Schema",
    "Source",
    "WrittenObservation",
    "carry_over",
    "correct",
    "draw_reading",
    "load_schema",
    "read_csv",
    "read_pdf",
    "stale_reason",
    "summarize",
    "validate",
]
