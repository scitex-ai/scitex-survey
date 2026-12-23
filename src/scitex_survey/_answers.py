"""Import and correct survey answers with references to source data."""

import csv
import hashlib
from dataclasses import dataclass, field, replace
from pathlib import Path

from scitex_survey._schema import Region, Schema


@dataclass(frozen=True)
class Source:
    path: str
    sha256: str
    row: int | None = None
    regions: tuple[Region, ...] = ()


@dataclass(frozen=True)
class Correction:
    question_id: str
    before: tuple[str, ...]
    after: tuple[str, ...]
    reviewer: str
    reason: str


@dataclass(frozen=True)
class MarkObservation:
    choice_code: str
    region: Region
    state: str
    ink_fraction: float
    color_only: bool = False


@dataclass(frozen=True)
class Response:
    id: str
    answers: dict[str, tuple[str, ...]]
    source: Source
    question_sources: dict[str, Source] = field(default_factory=dict)
    unresolved: frozenset[str] = frozenset()
    corrections: tuple[Correction, ...] = ()
    observations: dict[str, tuple[MarkObservation, ...]] = field(default_factory=dict)
    color_marked: frozenset[str] = frozenset()


def _source(path: Path) -> Source:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return Source(str(path), digest.hexdigest())


def _value(raw: str) -> tuple[str, ...]:
    raw = raw.strip()
    return tuple(item.strip() for item in raw.split("|")) if raw else ()


def read_csv(path: str | Path, schema: Schema) -> tuple[Response, ...]:
    """Read UTF-8 CSV with response_id and one column per schema question."""
    path = Path(path)
    source = _source(path)
    expected = {"response_id", *(question.id for question in schema.questions)}
    responses: list[Response] = []
    seen: set[str] = set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        columns = reader.fieldnames or []
        if set(columns) != expected or len(columns) != len(expected):
            raise ValueError(
                f"CSV columns must appear exactly once: {sorted(expected)}"
            )
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError(
                    f"Wrong number of CSV fields near line {reader.line_num}"
                )
            response_id = row.pop("response_id").strip()
            if not response_id or response_id in seen:
                raise ValueError(
                    f"Missing or duplicate response_id near line {reader.line_num}"
                )
            seen.add(response_id)
            values = {key: _value(value) for key, value in row.items()}
            responses.append(
                Response(response_id, values, replace(source, row=reader.line_num))
            )
    if _source(path) != source:
        raise ValueError("CSV changed while reading its answers")
    return tuple(responses)


def read_pdf(
    path: str | Path,
    schema: Schema,
    *,
    response_id: str,
    blank_threshold: float | None = None,
    marked_threshold: float | None = None,
) -> Response:
    """Read marks in a fixed-layout PDF and flag fields requiring review.

    Thresholds left as ``None`` come from the schema's ``reading``, else from
    the ``read_marks`` defaults. Questions
    whose marks were read only because of coloured ink are listed in
    ``Response.color_marked`` and validate as ``color_ink`` until corrected.
    """
    from scitex_survey._omr import read_marks

    if not response_id.strip():
        raise ValueError("response_id cannot be empty")
    source = _source(Path(path))
    regions: dict[str, Region] = {}
    keys: dict[str, tuple[str, str]] = {}
    for question in schema.questions:
        if question.kind not in ("single", "multiple"):
            continue
        for choice in question.choices:
            if choice.region is not None:
                mark_id = str(len(regions))
                regions[mark_id] = choice.region
                keys[mark_id] = (question.id, choice.code)
    if not regions:
        raise ValueError("Schema has no PDF regions for single or multiple choices")

    marked: dict[str, list[str]] = {}
    question_regions: dict[str, list[Region]] = {}
    observations: dict[str, list[MarkObservation]] = {}
    unresolved: set[str] = set()
    color_marked: set[str] = set()
    try:
        thresholds = {
            key: value
            for key, value in (
                ("blank_threshold", schema.blank_threshold),
                ("marked_threshold", schema.marked_threshold),
                ("blank_threshold", blank_threshold),
                ("marked_threshold", marked_threshold),
            )
            if value is not None
        }
        marks = read_marks(
            path, regions, printed_boxes=schema.printed_boxes, **thresholds
        )
    except RuntimeError as error:
        raise ValueError(f"Could not read PDF: {error}") from error
    if _source(Path(path)) != source:
        raise ValueError("PDF changed while reading its marks")
    for mark_id, mark in marks.items():
        question_id, code = keys[mark_id]
        region = mark.region or regions[mark_id]
        question_regions.setdefault(question_id, []).append(region)
        observations.setdefault(question_id, []).append(
            MarkObservation(
                code, region, mark.state, mark.ink_fraction, mark.color_only
            )
        )
        if mark.color_only and mark.state != "blank":
            # Coloured ink is read, but a person confirms it before tabulation.
            color_marked.add(question_id)
        if mark.state == "marked":
            marked.setdefault(question_id, []).append(code)
        elif mark.state == "ambiguous":
            unresolved.add(question_id)

    for question in schema.questions:
        if question.kind not in ("single", "multiple") or any(
            choice.region is None for choice in question.choices
        ):
            unresolved.add(question.id)
    return Response(
        response_id.strip(),
        {key: tuple(values) for key, values in marked.items()},
        source,
        {
            key: replace(source, regions=tuple(values))
            for key, values in question_regions.items()
        },
        frozenset(unresolved),
        observations={key: tuple(values) for key, values in observations.items()},
        color_marked=frozenset(color_marked),
    )


def correct(
    response: Response, question_id: str, value: str, *, reviewer: str, reason: str
) -> Response:
    """Return a new response with an appended correction record."""
    if not question_id.strip() or not reviewer.strip() or not reason.strip():
        raise ValueError("Question ID, reviewer and reason are required")
    updated = _value(value)
    entry = Correction(
        question_id,
        response.answers.get(question_id, ()),
        updated,
        reviewer.strip(),
        reason.strip(),
    )
    return replace(
        response,
        answers={**response.answers, question_id: updated},
        unresolved=response.unresolved - {question_id},
        color_marked=response.color_marked - {question_id},
        corrections=(*response.corrections, entry),
    )
