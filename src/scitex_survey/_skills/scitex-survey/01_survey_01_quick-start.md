---
description: Read a survey schema, review CSV or marked PDF inputs, and tabulate valid answers.
---

# Survey intake and tabulation

Run `scitex-survey validate SCHEMA --csv RESPONSES` to find invalid or missing
answers. Run `scitex-survey summarize SCHEMA QUESTION --csv RESPONSES` to get
counts, the valid-answer denominator, exclusions, and source references.

For paper inputs, put each checkbox region in the schema as
`[page, x0, y0, x1, y1]`. Use one-based pages and bottom-left PDF points.
Specify `--pdf FILE --response-id ID` in place of `--csv`. Review ambiguous
boxes and correct them through the Python API with a reviewer and reason.
Coloured-pen marks are read but reported as `color_ink`; confirm them the
same way before they count.

For answers in words, use a question of kind `written` with one `region`, and
pass `read_writing` to `read_pdf`: a function that gets a PNG picture and returns
the text. Answers on paper are often confidential, so choose a reader that may see
them. Tell people that text read this way is unconfirmed until someone has
compared it with the original; never fill in an empty answer.

The share for a multiple-choice question uses valid respondents as its
denominator. The ranked distribution also reports counts by position.
