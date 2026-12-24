"""Import and correct survey answers with references to source data."""

import csv
import hashlib
from collections.abc import Callable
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
class WrittenObservation:
    """The place for writing as found on the sheet.

    ``state`` is ``blank``, ``written``, or ``unplaced`` when the place could
    not be told on a scan. ``ink`` is the inked area in square points.
    """

    region: Region
    state: str
    ink: float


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
    written: dict[str, WrittenObservation] = field(default_factory=dict)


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
    written = {item.id for item in schema.questions if item.kind == "written"}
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
            values = {
                key: tuple(filter(None, [value.strip()]))
                if key in written
                else _value(value)
                for key, value in row.items()
            }
            responses.append(
                Response(response_id, values, replace(source, row=reader.line_num))
            )
    if _source(path) != source:
        raise ValueError("CSV changed while reading its answers")
    return tuple(responses)


#: Ink that is no speck: a pen tick or a thin circle fills 3 to 10 % of a box.
_FAINT = 0.02


def _light_marks(
    boxes: list[MarkObservation], several: bool, clean: bool
) -> list[MarkObservation]:
    """The "blank" boxes of a question that hold ink: a person looks at them.

    A tick is far lighter than a filled box. Read with the thresholds of filled boxes
    it is "blank", and the answer would be lost without a word.

    ``clean``: this sheet has boxes without any ink, so ink in a box was put there by
    somebody. Otherwise something is printed in every box, and only those count that have
    clearly more than all the others. Where one answer is asked for (not ``several``), a
    box read as marked wins over a light stroke beside it.
    """
    if not several and any(box.state != "blank" for box in boxes):
        return []
    inky = [box for box in boxes if box.state == "blank" and box.ink_fraction >= _FAINT]
    if clean or not inky:
        return inky
    ordered = sorted(boxes, key=lambda box: box.ink_fraction)
    for less, more in zip(ordered, ordered[1:]):
        if more.ink_fraction >= max(_FAINT, 2 * less.ink_fraction):
            return [box for box in inky if box.ink_fraction >= more.ink_fraction]
    return []


def read_pdf(
    path: str | Path,
    schema: Schema,
    *,
    response_id: str,
    blank_threshold: float | None = None,
    marked_threshold: float | None = None,
    read_writing: Callable[[bytes], str] | None = None,
) -> Response:
    """Read marks in a fixed-layout PDF and flag fields requiring review.

    Thresholds left as ``None`` come from the schema's ``reading``, else from
    the ``read_marks`` defaults. Questions
    whose marks were read only because of coloured ink are listed in
    ``Response.color_marked`` and validate as ``color_ink`` until corrected.

    A ``written`` question is answered in words. Its place is measured, and an
    empty one is an empty answer: it is never given to ``read_writing``. That
    function gets the picture of a place with writing (PNG) and returns the
    text; this package has none of its own. Whatever it returns validates as
    ``needs_review`` until a person has confirmed it with :func:`correct`, and
    so does writing without a reader, and a place that cannot be told on a scan.
    """
    from scitex_survey._omr import read_marks
    from scitex_survey._written import read_areas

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
    places = {
        item.id: item.region for item in schema.questions if item.region is not None
    }
    if not regions and not places:
        raise ValueError("Schema has no PDF regions for its questions")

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
        found = None
        if schema.printed_boxes:
            found = [(regions[key], mark.region) for key, mark in marks.items()]
        areas = read_areas(path, places, found) if places else {}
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

    several = {item.id for item in schema.questions if item.kind == "multiple"}
    clean = any(
        box.ink_fraction < _FAINT / 4 for boxes in observations.values() for box in boxes
    )
    for question_id, boxes in observations.items():
        for box in _light_marks(boxes, question_id in several, clean):
            boxes[boxes.index(box)] = replace(box, state="ambiguous")
            unresolved.add(question_id)

    written: dict[str, WrittenObservation] = {}
    for question_id, area in areas.items():
        written[question_id] = WrittenObservation(area.region, area.state, area.ink)
        question_regions[question_id] = [area.region]
        if area.state == "blank":
            continue
        unresolved.add(question_id)
        if area.state == "written" and read_writing is not None:
            if text := read_writing(area.picture).strip():
                marked[question_id] = [text]

    for question in schema.questions:
        if question.id in areas:
            continue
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
        written=written,
    )


def correct(
    response: Response,
    question_id: str,
    value: str | tuple[str, ...],
    *,
    reviewer: str,
    reason: str,
) -> Response:
    """Return a new response with an appended correction record.

    A string holds the answers separated by ``|``. A tuple is taken as it is:
    use ``(text,)`` for a written answer, and ``()`` for one with nothing in it.
    """
    if not question_id.strip() or not reviewer.strip() or not reason.strip():
        raise ValueError("Question ID, reviewer and reason are required")
    updated = _value(value) if isinstance(value, str) else tuple(value)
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
