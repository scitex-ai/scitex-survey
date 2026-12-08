# Synthetic survey example

This workshop survey combines three synthetic CSV responses and one fixed-layout PDF response. A thin mark in the PDF's Morning checkbox requires review. The example records a reviewer and reason before including that answer in the tabulation.

From the repository root, install the package with PDF support and run the example.

```sh
python -m pip install -e '.[all]'
cd examples/01_synthetic
python run_example.py
```

`build/summary.json` shows one initial review issue, one correction, and the final counts of two Morning responses and one Afternoon response. The unanswered CSV row is excluded from the denominator. Each counted answer retains a reference to its CSV row or its PDF checkbox regions.

Regenerate the included PDF from the schema with `python generate_pdf.py`. The schema's checkbox coordinates use PDF points and a bottom-left origin.

For an optional bar chart, install FigRecipe and render the saved JSON.

```sh
python -m pip install figrecipe
MPLBACKEND=Agg python plot_summary.py
```

The chart and its FigRecipe files appear in `build/`.
