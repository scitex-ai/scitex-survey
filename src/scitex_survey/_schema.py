"""Versioned definitions of survey questions and fixed-layout answer regions."""

from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any

import yaml

Region = tuple[int, float, float, float, float]


@dataclass(frozen=True)
class Choice:
    code: str
    label: str
    region: Region | None = None


@dataclass(frozen=True)
class Question:
    id: str
    kind: str
    choices: tuple[Choice, ...]
    required: bool
    enabled_if: tuple[str, str] | None

    @property
    def codes(self) -> set[str]:
        return {choice.code for choice in self.choices}


@dataclass(frozen=True)
class Schema:
    id: str
    version: str
    questions: tuple[Question, ...]

    def question(self, question_id: str) -> Question:
        for question in self.questions:
            if question.id == question_id:
                return question
        raise ValueError(f"Unknown question: {question_id}")


def load_schema(path: str | Path) -> Schema:
    """Read a YAML schema and validate its choices, regions and conditions."""
    with Path(path).open(encoding="utf-8") as stream:
        try:
            document = yaml.safe_load(stream)
        except yaml.YAMLError as error:
            raise ValueError(f"Invalid YAML schema: {error}") from error
    root = _mapping(document, "schema", {"id", "version", "questions"})
    questions: list[Question] = []
    for raw in _list(root.get("questions"), "questions"):
        question = _question(raw)
        previous = {item.id: item for item in questions}
        if question.id in previous or question.id == "response_id":
            raise ValueError(f"Duplicate or reserved question ID: {question.id}")
        if question.enabled_if:
            dependency, code = question.enabled_if
            if dependency not in previous or code not in previous[dependency].codes:
                raise ValueError(
                    f"{question.id}: enabled_if must reference an earlier choice"
                )
        questions.append(question)
    return Schema(
        _text(root.get("id"), "schema id"),
        _text(root.get("version"), "version"),
        tuple(questions),
    )


def _question(raw: Any) -> Question:
    entry = _mapping(
        raw, "question", {"id", "kind", "choices", "required", "enabled_if"}
    )
    question_id = _text(entry.get("id"), "question id")
    kind = entry.get("kind")
    if kind not in ("single", "multiple", "number", "rank"):
        raise ValueError(f"{question_id}: unknown question kind {kind!r}")
    required = entry.get("required", True)
    if not isinstance(required, bool):
        raise TypeError(f"{question_id}: required must be a boolean")
    choices = (
        ()
        if kind == "number"
        else tuple(
            _choice(item)
            for item in _list(entry.get("choices"), f"{question_id} choices")
        )
    )
    if kind == "number" and "choices" in entry:
        raise ValueError(f"{question_id}: numeric questions do not have choices")
    if len({choice.code for choice in choices}) != len(choices):
        raise ValueError(f"{question_id}: duplicate choice codes")
    condition = None
    if "enabled_if" in entry:
        value = _mapping(entry["enabled_if"], "enabled_if", {"question", "equals"})
        condition = (
            _text(value.get("question"), "condition question"),
            _text(value.get("equals"), "condition code"),
        )
    return Question(question_id, kind, choices, required, condition)


def _choice(raw: Any) -> Choice:
    choice = _mapping(raw, "choice", {"code", "label", "region"})
    code = _text(choice.get("code"), "choice code")
    if "|" in code:
        raise ValueError("Choice codes cannot contain the CSV separator '|'")
    return Choice(
        code,
        _text(choice.get("label"), "choice label"),
        _region(choice["region"]) if "region" in choice else None,
    )


def _region(raw: Any) -> Region:
    if (
        not isinstance(raw, list)
        or len(raw) != 5
        or type(raw[0]) is not int
        or raw[0] < 1
    ):
        raise ValueError("Region must be [page, x0, y0, x1, y1] with a one-based page")
    page, *values = raw
    if any(type(value) not in (float, int) or not isfinite(value) for value in values):
        raise ValueError("Region coordinates must be finite numbers")
    x0, y0, x1, y1 = map(float, values)
    if not (0 <= x0 < x1 and 0 <= y0 < y1):
        raise ValueError("Region must be a positive rectangle in PDF points")
    return page, x0, y0, x1, y1


def _mapping(raw: Any, label: str, allowed: set[str]) -> dict:
    if not isinstance(raw, dict) or raw.keys() - allowed:
        raise ValueError(
            f"{label} must be a mapping with fields from {sorted(allowed)}"
        )
    return raw


def _list(raw: Any, label: str) -> list:
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"{label} must be a nonempty list")
    return raw


def _text(raw: Any, label: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(f"{label} must be a nonempty string")
    return raw.strip()
