"""Render the synthetic example's JSON summary through FigRecipe."""

import json
from pathlib import Path

import figrecipe as fr


def main() -> None:
    """Write an example bar chart and its FigRecipe companions."""
    summary_path = Path("build/summary.json")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))["summary"]
    options = summary["options"]

    fr.load_style("MATPLOTLIB")
    fig, ax = fr.subplots()
    ax.bar(
        [option["label"] for option in options], [option["count"] for option in options]
    )
    ax.set_xyt("Preferred session", "Responses", "Synthetic workshop survey")
    ax.set_yticks(range(summary["denominator"] + 1))
    fr.save(fig, str(summary_path.with_name("synthetic_summary.png")))


if __name__ == "__main__":
    main()
