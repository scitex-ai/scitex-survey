# SciTeX Survey

<p align="center">
  <a href="https://scitex.ai"><img src="https://raw.githubusercontent.com/scitex-ai/.github/7dcc33cc93d44983710e5e3b19a73853766c2483/profile/assets/scitex-icon.png" alt="SciTeX" width="80"></a>
</p>

A local Python toolkit for validating survey responses and tracing each
tabulated answer to a CSV row or a region on the source PDF.

## Quick start

### Try it first

Check one invented survey response against a small form definition.

```bash
pip install scitex-survey
```

Copy this into `example.py` and run `python example.py`.

```python
from pathlib import Path

from scitex_survey import load_schema, read_csv, validate

Path("survey.yaml").write_text(
    'id: practice\nversion: "1"\nquestions:\n  - id: minutes\n    kind: number\n',
    encoding="utf-8",
)
Path("responses.csv").write_text("response_id,minutes\nexample-1,12\n", encoding="utf-8")
schema = load_schema("survey.yaml")
responses = read_csv("responses.csv", schema)
print(f"Responses: {len(responses)}")
print(f"Validation issues: {len(validate(schema, responses))}")
```

It prints:

```text
Responses: 1
Validation issues: 0
```

Tested with 0.5.2.

```bash
pip install 'scitex-survey[all]'
scitex-survey validate survey.yaml --csv responses.csv
scitex-survey summarize survey.yaml follow_up --csv responses.csv
scitex-survey summarize survey.yaml follow_up --pdf completed.pdf --response-id paper-001
python -m scitex_survey._mcp --help
```

The CSV format is UTF-8 with a unique `response_id` and a column for each question.
Use `|` between selections or ranked choices, and leave missing answers empty.
The YAML schema identifies a survey and version and defines single, multiple,
numeric and rank questions. An optional `enabled_if` tests a code on an earlier
question. Quote YAML codes and the version to preserve their string forms.
`text` on a question holds its wording as printed, for tables and charts. A form of
ticks, strokes or circles needs lower thresholds than one of filled boxes; the form's
schema can state them: `reading: {blank_threshold: 0.012, marked_threshold: 0.03}`.

Scans are never quite straight. If every region of a form is the outline of a printed
box, say so with `reading: {boxes: printed}`: the reader then finds the boxes on each
page (turned, shifted up to 6 mm, a few percent larger or smaller) and leaves a page to
a reviewer when it cannot place them. Leave it out for forms without printed boxes.

A question of kind `written` is answered in words. Give its place as `region` and leave out
the printed question, since any ink there counts as writing:

```yaml
  - id: remarks
    kind: written
    text: Anything else you want to tell us
    region: [2, 60, 90, 535, 240]
```

An empty place is an empty answer. For a place with writing, pass a reader of your choice:
`read_pdf(path, schema, response_id="S01", read_writing=my_reader)`. It gets a PNG picture
of the place, straightened when the form has `boxes: printed`, and returns the text. The
package has no reader of its own and sends nothing anywhere. What was read stays in review
until a person confirms it: `correct(response, "remarks", (text,), reviewer=..., reason=...)`.
With `boxes: printed`, the page needs at least two boxes to tell where the place is on a
scan; otherwise it goes to a person unread.

Fixed-layout PDF support reads single/multiple-choice boxes in
`[page, x0, y0, x1, y1]` regions, with one-based pages and bottom-left PDF points.
It classifies interior ink as marked, blank or ambiguous. The reference reader
uses a 12.5% inset and rejects rotated pages. A pixel counts as ink when any
colour channel is dark, so red, green and blue pens are read like black. A
question read only because of coloured ink validates as `color_ink` and stays
out of tabulation until a reviewer confirms it with `correct`. Handwritten numbers and ranks
require manual entry for PDF inputs. Verify the thresholds against sample scans
before relying on automatic decisions.

```python
from scitex_survey import correct, load_schema, read_csv, read_pdf, summarize, validate

schema = load_schema("survey.yaml")
responses = read_csv("responses.csv", schema)
paper = read_pdf("completed.pdf", schema, response_id="paper-001")
paper = correct(paper, "follow_up", "yes", reviewer="demo", reason="Checked the original mark")
responses = (*responses, paper)
issues = validate(schema, responses)
summary = summarize(schema, responses, "follow_up")
```

The denominator is the number of valid, applicable answers for the question.
Returned evidence includes response IDs, source locations and file hashes.
Recorded PDF observations and human corrections are separate. The application
using this library owns persistent review records and access to originals.

When the same forms are read again, `carry_over` keeps the corrections people made.
A correction holds while the form has the same bytes and its question the same kind,
choices, regions and conditions; the others are returned with the reason:

```python
responses, left = carry_over(earlier, responses, earlier_schema=old_schema, schema=schema)
png = draw_reading("completed.pdf", paper.observations["follow_up"], page=1)
```

`draw_reading` outlines the boxes a reading rests on: green for marked, grey for blank,
orange where a person has to look.

MCP exposes read-only validation and summarization in its configured workspace.
Raw source paths and identifiers in output may be sensitive. Manage access in
the calling application. The initial package provides a Python API, CLI, MCP,
and discoverable skills. Web integration is planned through the SciTeX SDK.

See [the synthetic example](examples/01_synthetic). No external model or
network service is used for validation, tabulation, or fixed-layout mark reading.

License: AGPL-3.0-only.
