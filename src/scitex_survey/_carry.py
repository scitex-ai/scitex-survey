"""Keep people's corrections when the same forms are read again."""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Literal

from scitex_survey._answers import Correction, Response
from scitex_survey._schema import Schema

StaleReason = Literal["form_missing", "form_changed", "question_changed"]


@dataclass(frozen=True)
class LeftBehind:
    """A correction the new reading could not take over, and why."""

    response_id: str
    correction: Correction
    reason: StaleReason


def stale_reason(
    question_id: str,
    *,
    earlier_sha256: str | None,
    sha256: str | None,
    earlier_schema: Schema,
    schema: Schema,
) -> StaleReason | None:
    """Why a decision on one answer no longer applies, or ``None`` when it does.

    A person decided by looking at one form under one definition of the
    question. The decision holds while the form has the same bytes
    (``sha256``, ``None`` for a form that is not there) and the question the
    same kind, choices, regions and conditions. Its wording (``text``) and the
    other questions may change.
    """
    if sha256 is None:
        return "form_missing"
    if earlier_sha256 != sha256:
        return "form_changed"
    before, now = (
        {question.id: replace(question, text=None) for question in item.questions}
        for item in (earlier_schema, schema)
    )
    if question_id not in now or before.get(question_id) != now[question_id]:
        return "question_changed"
    return None


def carry_over(
    earlier: Iterable[Response],
    responses: Iterable[Response],
    *,
    earlier_schema: Schema,
    schema: Schema,
) -> tuple[tuple[Response, ...], tuple[LeftBehind, ...]]:
    """Apply the corrections of an earlier reading to a new one.

    Returns the responses with every correction that still applies, in its
    order and with its reviewer and reason, and the corrections left behind
    with theirs. A question the new response already has a correction for keeps
    the new one. Nothing is dropped without being returned.
    """
    updated = {response.id: response for response in responses}
    settled = {
        (response.id, item.question_id)
        for response in updated.values()
        for item in response.corrections
    }
    left: list[LeftBehind] = []
    for old in earlier:
        for item in old.corrections:
            if (old.id, item.question_id) in settled:
                continue
            new = updated.get(old.id)
            reason = stale_reason(
                item.question_id,
                earlier_sha256=old.source.sha256,
                sha256=new.source.sha256 if new else None,
                earlier_schema=earlier_schema,
                schema=schema,
            )
            if reason or new is None:
                left.append(LeftBehind(old.id, item, reason or "form_missing"))
                continue
            updated[old.id] = replace(
                new,
                answers={**new.answers, item.question_id: item.after},
                unresolved=new.unresolved - {item.question_id},
                color_marked=new.color_marked - {item.question_id},
                corrections=(
                    *new.corrections,
                    replace(item, before=new.answers.get(item.question_id, ())),
                ),
            )
    return tuple(updated.values()), tuple(left)
