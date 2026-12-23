"""Evaluate rules and tabulate valid answers with explicit denominators."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation

from scitex_survey._answers import Response
from scitex_survey._schema import Question, Schema


@dataclass(frozen=True)
class Issue:
    response_id: str
    question_id: str
    code: str


def _numeric(value: tuple[str, ...]) -> bool:
    if len(value) != 1:
        return False
    try:
        return Decimal(value[0]).is_finite()
    except InvalidOperation:
        return False


def _evaluate(schema: Schema, response: Response) -> dict[str, str]:
    statuses: dict[str, str] = {}
    for question in schema.questions:
        values = response.answers.get(question.id, ())
        statuses[question.id] = _evaluate_question(question, response, values, statuses)
    return statuses


def _evaluate_question(
    question: Question,
    response: Response,
    values: tuple[str, ...],
    statuses: dict[str, str],
) -> str:
    if question.enabled_if:
        dependency, code = question.enabled_if
        state = statuses[dependency]
        if state not in ("valid", "not_applicable"):
            return "condition_unresolved"
        if state == "not_applicable" or code not in response.answers.get(
            dependency, ()
        ):
            return "outside_branch" if values else "not_applicable"
    if question.id in response.unresolved:
        return "needs_review"
    if question.id in response.color_marked:
        return "color_ink"
    if not values:
        return "missing"
    if question.kind == "written":
        return "valid"
    if question.kind == "number":
        return "valid" if _numeric(values) else "invalid_number"
    if len(values) != 1 and question.kind == "single":
        return "multiple_marks"
    if len(set(values)) != len(values):
        return "duplicate_choice"
    return "valid" if set(values) <= question.codes else "invalid_choice"


def _checked(schema: Schema, responses: Iterable[Response]) -> Iterable[Response]:
    seen: set[str] = set()
    supported = {question.id for question in schema.questions}
    for response in responses:
        if not response.id.strip() or response.id in seen:
            raise ValueError(f"Missing or duplicate response ID: {response.id!r}")
        unknown = (
            response.answers.keys() | response.unresolved | response.color_marked
        ) - supported
        if unknown:
            raise ValueError(
                f"{response.id}: unknown questions {', '.join(sorted(unknown))}"
            )
        seen.add(response.id)
        yield response


def validate(schema: Schema, responses: Iterable[Response]) -> tuple[Issue, ...]:
    """Report fields for review, excluding optional empty and inactive fields."""
    required = {question.id for question in schema.questions if question.required}
    return tuple(
        Issue(response.id, key, status)
        for response in _checked(schema, responses)
        for key, status in _evaluate(schema, response).items()
        if status not in ("valid", "not_applicable")
        and (status != "missing" or key in required)
    )


def summarize(schema: Schema, responses: Iterable[Response], question_id: str) -> dict:
    """Tabulate a choice question with source references and exclusion reasons."""
    question = schema.question(question_id)
    if question.kind not in ("single", "multiple", "rank"):
        raise ValueError("Distributions require a single, multiple or rank question")
    counts: Counter[str] = Counter()
    excluded: Counter[str] = Counter()
    ranks: Counter[tuple[str, int]] = Counter()
    evidence = {choice.code: [] for choice in question.choices}
    denominator = 0
    for response in _checked(schema, responses):
        status = _evaluate(schema, response)[question_id]
        if status != "valid":
            excluded[status] += 1
            continue
        denominator += 1
        source = response.question_sources.get(question_id, response.source)
        record = {
            "response_id": response.id,
            **asdict(source),
            "observations": [
                asdict(item) for item in response.observations.get(question_id, ())
            ],
            "corrections": [
                asdict(item)
                for item in response.corrections
                if item.question_id == question_id
            ],
        }
        for rank, code in enumerate(response.answers[question_id], 1):
            counts[code] += 1
            ranks[code, rank] += 1
            evidence[code].append(record)
    result = {
        "question_id": question.id,
        "denominator": denominator,
        "options": [
            {
                "code": choice.code,
                "label": choice.label,
                "count": counts[choice.code],
                "share": counts[choice.code] / denominator if denominator else None,
                "evidence": evidence[choice.code],
            }
            for choice in question.choices
        ],
        "excluded": dict(sorted(excluded.items())),
    }
    if question.kind == "rank":
        result["rank_counts"] = {
            choice.code: [
                ranks[choice.code, position]
                for position in range(1, len(question.choices) + 1)
            ]
            for choice in question.choices
        }
    return result
