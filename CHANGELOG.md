# Changelog

## Unreleased

## 0.5.2

- No light tick is lost without a word any more. 0.5.1 sent a question to a person when exactly
  one of its boxes stood out. Two light ticks, or a light one beside a strong one where several
  answers are asked for, still counted as blank. Now every box with ink goes to a person when the
  sheet has boxes without any; on forms with something printed in every box, those that clearly
  stand out. Where one answer is asked for, a filled box still wins over a light stroke.

## 0.5.1

- A question that would count as unanswered goes to a person when one of its boxes
  has clearly more ink than the others: with the thresholds of filled boxes, a
  pen tick (3 to 10 % ink) was read as blank and the answer was lost silently.
  Forms of ticks and circles still read best with their own `reading` thresholds.

## 0.5.0

- Read answers in words. A question of kind `written` has a `region`; `read_pdf(..., read_writing=...)` gives a picture of each place with writing to a reader the caller chooses. An empty place never reaches the reader, and whatever it returns stays in review (`needs_review`) until a person confirms it. On a scan that is out of place the picture is taken straight, from where the writing is; a place that cannot be told goes to a person. `Response.written` holds what was found.
- `correct` also takes a tuple, so that a text may contain `|`.

## 0.4.0

- Read scans that are turned, shifted or resized. When a schema says that its regions are printed boxes (`reading: {boxes: printed}`), the reader looks for their outlines on each page, up to 6 mm away, and measures the marks there. Before, a scan at 97 % of its size could lose an answer to an optional question without a review item. A page whose boxes cannot be placed for certain, for example one moved by a whole row, goes to a reviewer; it is never read as blank. `Mark.region` and `MarkObservation.region` give the place on the scan. Schemas without `boxes` read as before.

## 0.3.0

- `carry_over` applies people's corrections to a new reading of the same forms and returns every correction that no longer applies with its reason. A changed wording or another question does not cost a correction (`stale_reason`).
- `draw_reading` shows a form's page with every measured box outlined.

## 0.2.0

- Publish to PyPI when a `v*` tag on a commit on main is pushed; no manual dispatch is needed. Tests, the tag/version check and the tag-on-main check still run first; `workflow_dispatch` remains an optional re-run path.
- Read red, green and other coloured-pen marks: a pixel is ink when any RGB channel is dark. Black-ink fractions are unchanged.
- Report a question whose marks were read only because of coloured ink as `color_ink` (`Mark.color_only`, `MarkObservation.color_only`, `Response.color_marked`) until a reviewer confirms it.
- Accept `blank_threshold` and `marked_threshold` in `read_pdf`.
- A question may carry its wording (`text`), and a schema the thresholds that suit its form (`reading: {blank_threshold, marked_threshold}`). `read_pdf` uses them unless an argument says otherwise. Schemas without these fields read as before.

## 0.1.0

- Validate CSV and fixed-layout PDF responses against versioned survey definitions.
- Tabulate valid answers with explicit exclusions, source references, and correction history.
- Provide Python, CLI, MCP, and agent skills with a reproducible synthetic example.
